#!/usr/bin/env python3
"""Validate a versioned PlasBench benchmark submission bundle.

Validation confirms file/schema/provenance consistency only. It does not
recompute biological scores or establish ranking eligibility.

Every problem is reported twice: as text in `errors`, and in `issues` as
{"code", "message", "fix"} (the fixes come from submission_help.py). The codes
are part of contract 1.0 and do not change when a message is reworded.

Exit status: 0 accepted, 3 rejected (2 is argparse's wrong-option status).
"""
import argparse
import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import posterior_graph  # noqa: E402
import strict_json  # noqa: E402
import submission_help  # noqa: E402
from benchmark_panels import ROOT, load_manifest, read_tsv, validate as validate_panel  # noqa: E402

SCHEMA_VERSION = "1.0"
REJECTED_EXIT = 3
TASKS = {"binning_reconstruction", "sequence_reassembly", "classification"}
TRACKS = {"short_read", "long_read", "hybrid"}
STATUSES = {"completed", "failed", "skipped", "not_applicable"}
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
VERSION_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")
MANIFEST_FIELDS = {"schema_version", "submission_id", "panel_id", "panel_release", "task", "analysis_track", "evaluation",
                   "tool", "parameters", "databases", "runtime_environment", "submitted_at", "results"}
OPTIONAL_FIELDS = {"citation", "contact", "license"}
OUTPUT_FIELDS = {"path", "role", "media_type", "producer", "sha256", "size_bytes", "empty_prediction"}
OUTPUT_TEXT_FIELDS = ("path", "role", "media_type", "producer", "sha256")
IMMUTABLE_SOURCE = re.compile(r"^(commit:[0-9a-f]{7,64}|release:(?!(?:latest|main|master|head|dev)$)[A-Za-z0-9._+/-]*[0-9][A-Za-z0-9._+/-]*"
                              r"|container:\S+@sha256:[0-9a-f]{64})$", re.IGNORECASE)
NON_FINITE = {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}
MAX_CONTENT_ISSUES = 5


class Issues(list):
    """The error messages, with a stable code kept beside each one."""

    def __init__(self):
        super().__init__()
        self.records = []

    def add(self, code, message):
        self.append(message)
        self.records.append({"code": code, "message": message, "fix": submission_help.fix_for(code)})


from plasbench_common import sha256 as sha256  # noqa: E402


def _check_table(path, delimiter):
    problems = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle, delimiter=delimiter, strict=True)
        header = None
        for row in reader:
            if header is None:
                header = row
                if any(not name.strip() for name in header) or len(header) != len(set(header)):
                    return ["header has blank or duplicated column names"]
                continue
            if len(row) != len(header):
                problems.append(f"line {reader.line_num}: {len(row)} columns, header has {len(header)}")
            elif any(cell.strip().lower() in NON_FINITE for cell in row):
                problems.append(f"line {reader.line_num}: non-finite number")
            if len(problems) >= MAX_CONTENT_ISSUES:
                break
    return problems if header is not None else ["no header row"]


def _check_fasta(path):
    seen, name, length = set(), None, 0
    with open(path, encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            if line.startswith(">"):
                if name is not None and not length:
                    return [f"record '{name}' has no sequence"]
                words = line[1:].split()
                if not words:
                    return [f"line {number}: record without a name"]
                name, length = words[0], 0
                if name in seen:
                    return [f"line {number}: duplicated record name '{name}'"]
                seen.add(name)
            elif name is None:
                return [f"line {number}: sequence before the first '>' line"]
            elif not re.fullmatch(r"[ACGTUNRYSWKMBDHVacgtunryswkmbdhv.*-]+", line):
                return [f"line {number}: characters that are not nucleotide codes"]
            else:
                length += len(line)
    if name is None:
        return ["no FASTA records"]
    return [] if length else [f"record '{name}' has no sequence"]


def content_check(path, media_type):
    """Problems in a recognised text format; None when the format is not one this validator reads."""
    suffix = Path(path).suffix.lower()
    media = media_type.lower() if isinstance(media_type, str) else ""
    try:
        if suffix == ".tsv" or media == "text/tab-separated-values":
            return _check_table(path, "\t")
        if suffix == ".csv" or media == "text/csv":
            return _check_table(path, ",")
        if suffix == ".json" or media == "application/json":
            strict_json.loads(Path(path).read_text(encoding="utf-8-sig"))
            return []
        if suffix in {".fasta", ".fa", ".fna"} or media == "text/x-fasta":
            return _check_fasta(path)
    except (OSError, UnicodeError, ValueError, csv.Error, RecursionError) as exc:
        return [str(exc)]
    return None


def posterior_problems(path, sample_id):
    """Problems in a posterior_graph output (docs/POSTERIOR_GRAPH.md). The graph itself is not in a bundle, so ids, links and the digest are
    checked later, by whoever scores it with the graph (posterior-graph-score); here only the contract and the sample are."""
    try:
        doc = strict_json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        return [str(exc)]
    found = posterior_graph.validate(doc, None)
    if not found and isinstance(sample_id, str) and doc.get("sample_id") != sample_id:
        found = [f"sample_id is {doc.get('sample_id')!r}, the result is for {sample_id!r}"]
    return found[:3]


def output_contracts():
    """{output_unit: row} from config/output_contracts.tsv."""
    rows, _columns = read_tsv(ROOT / "config" / "output_contracts.tsv")
    return {row["output_unit"]: row for row in rows}


def _fasta_names(path):
    with open(path, encoding="utf-8-sig", errors="replace") as handle:
        return {line[1:].split()[0] for line in handle if line.startswith(">") and line[1:].split()}


def contract_problems(unit, primary, others):
    """What the main output of this unit lacks; `others` are the sample's other output files. [] for a unit without a contract."""
    contract = output_contracts().get(unit)
    if not contract:
        return []
    suffix = primary.suffix.lower()
    kind = "fasta" if suffix in (".fasta", ".fa", ".fna") else "tsv" if suffix == ".tsv" else suffix.lstrip(".") or "unknown"
    allowed = contract["formats"].split(",")
    if kind not in allowed:
        return [f"the main output of {unit} must be {' or '.join(allowed)}, not {kind}"]
    wanted = [c for c in (contract.get("table_columns") or "").split(",") if c]
    if kind != "tsv" or not wanted:
        return []
    with open(primary, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        absent = [c for c in wanted if c not in (reader.fieldnames or [])]
        if absent:
            return [f"the {unit} table lacks column(s): {', '.join(absent)}"]
        names = set()
        for row in reader:
            if any(not (row.get(c) or "").strip() for c in wanted):
                return [f"line {reader.line_num}: a blank value in {', '.join(wanted)}"]
            names.add(row.get("sequence_id", "").strip())
    if contract["ids_must_be_in_fasta"] == "yes":
        fasta = [f for f in others if f.suffix.lower() in (".fasta", ".fa", ".fna")]
        if fasta:
            known = set().union(*(_fasta_names(f) for f in fasta))
            unknown = sorted(names - known)
            if unknown:
                return [f"sequence_id(s) not in the sample's FASTA: {', '.join(unknown[:5])}"]
    return []


# What intake writes beside a stored submission (python/submission_intake.py, submission_states.py).
INTAKE_FILES = ("intake.json", "validation.json", "normalized.tsv", "history.jsonl")


def _unlisted_files(bundle, listed):
    """Bundle files (and links) the manifest does not account for. A bundle is closed; a stored intake copy (it holds
    intake.json) also holds the files intake wrote, so it can be validated and scored again."""
    ignored = set(INTAKE_FILES) if (bundle / "intake.json").is_file() else set()
    return sorted(item.relative_to(bundle).as_posix() for item in bundle.rglob("*")
                  if (item.is_symlink() or not item.is_dir()) and item.relative_to(bundle).as_posix() not in listed
                  and (item.is_symlink() or item.relative_to(bundle).as_posix() not in ignored))


def _safe_bundle_file(bundle, relative, label, errors):
    if not isinstance(relative, str) or not relative.strip():
        errors.add("SUB_PATH_UNSAFE", f"{label}: path must be non-empty text")
        return None
    raw = Path(relative)
    if raw.is_absolute() or ".." in raw.parts or "\\" in relative or "\x00" in relative or re.match(r"^[A-Za-z]:", relative):
        errors.add("SUB_PATH_UNSAFE", f"{label}: path must be relative and may not contain '..'")
        return None
    unresolved = bundle / raw
    cursor = bundle
    for part in raw.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            errors.add("SUB_PATH_UNSAFE", f"{label}: symbolic links are not accepted in submission bundles")
            return None
    try:
        resolved = unresolved.resolve()
    except (OSError, RuntimeError, ValueError):
        errors.add("SUB_PATH_UNSAFE", f"{label}: path cannot be resolved safely")
        return None
    try:
        resolved.relative_to(bundle.resolve())
    except ValueError:
        errors.add("SUB_PATH_UNSAFE", f"{label}: resolved path escapes bundle directory")
        return None
    if not resolved.is_file():
        errors.add("SUB_FILE_MISSING", f"{label}: file does not exist: {relative}")
        return None
    return resolved


def _json_object(path, label, errors):
    try:
        source = Path(path)
        if source.stat().st_size > 16 * 1024 * 1024:
            errors.add("SUB_JSON", f"{label}: JSON file exceeds the 16 MiB manifest limit")
            return None
        payload = strict_json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        errors.add("SUB_JSON", f"{label}: cannot read JSON: {exc}")
        return None
    if not isinstance(payload, dict):
        errors.add("SUB_JSON", f"{label}: must be a JSON object")
        return None
    return payload


def _rejected(errors, warnings, manifest=None):
    report = {"valid": False, "status": "rejected", "validator_version": SCHEMA_VERSION, "errors": list(errors),
              "issues": errors.records, "warnings": warnings}
    if manifest:
        report["manifest"] = str(manifest)
    return report


def validate(manifest_path, bundle_dir=None, panel_path=None, report_path=None):
    manifest_path = Path(manifest_path).resolve()
    bundle = Path(bundle_dir).resolve() if bundle_dir else manifest_path.parent
    errors, warnings = Issues(), []
    if not bundle.is_dir():
        errors.add("SUB_BUNDLE_MISSING", f"bundle directory does not exist: {bundle}")
        return _rejected(errors, warnings)
    try:
        manifest_path.relative_to(bundle)
    except ValueError:
        errors.add("SUB_PATH_UNSAFE", "manifest must be inside the bundle directory")
    if not manifest_path.is_file():
        errors.add("SUB_FILE_MISSING", f"manifest: there is no file at {manifest_path}")
        return _rejected(errors, warnings, manifest_path)
    payload = _json_object(manifest_path, "manifest", errors)
    if payload is None:
        return _rejected(errors, warnings, manifest_path)

    required = ("schema_version", "submission_id", "panel_id", "panel_release", "task", "analysis_track", "evaluation",
                "tool", "parameters", "databases", "runtime_environment", "submitted_at", "results")
    for key in required:
        if key not in payload:
            errors.add("SUB_FIELD_MISSING", f"missing required field '{key}'")
    if errors:
        return _rejected(errors, warnings, manifest_path)
    if payload["schema_version"] != SCHEMA_VERSION:
        errors.add("SUB_VERSION", f"unsupported schema_version '{payload['schema_version']}' (supported: {SCHEMA_VERSION})")
    extra = sorted(set(payload) - MANIFEST_FIELDS - OPTIONAL_FIELDS)
    if extra:
        errors.add("SUB_FIELD_UNKNOWN", "unsupported manifest field(s): " + ", ".join(extra))
    for field in sorted(OPTIONAL_FIELDS & set(payload)):
        if not isinstance(payload[field], str) or not payload[field].strip():
            errors.add("SUB_FIELD_INVALID", f"{field} must be non-empty text when present")
    for field in ("submission_id", "panel_id", "panel_release"):
        if not isinstance(payload[field], str) or not ID_RE.fullmatch(payload[field]):
            errors.add("SUB_FIELD_INVALID", f"{field} must be a non-empty identifier using letters, digits, dot, underscore, colon, or hyphen")
    if isinstance(payload["panel_release"], str) and not VERSION_RE.fullmatch(payload["panel_release"]):
        errors.add("SUB_FIELD_INVALID", "panel_release must be a semantic version such as 1.0.0")
    if not isinstance(payload["task"], str) or payload["task"] not in TASKS:
        errors.add("SUB_FIELD_INVALID", f"task must be one of {', '.join(sorted(TASKS))}")
    if not isinstance(payload["analysis_track"], str) or payload["analysis_track"] not in TRACKS:
        errors.add("SUB_FIELD_INVALID", f"analysis_track must be one of {', '.join(sorted(TRACKS))}")
    try:
        submitted_at = datetime.fromisoformat(payload["submitted_at"].replace("Z", "+00:00"))
        if submitted_at.tzinfo is None or submitted_at.utcoffset() is None:
            errors.add("SUB_FIELD_INVALID", "submitted_at must include a timezone offset")
    except (AttributeError, TypeError, ValueError):
        errors.add("SUB_FIELD_INVALID", "submitted_at must be an ISO-8601 datetime with timezone")
    evaluation = payload["evaluation"]
    if not isinstance(evaluation, dict):
        errors.add("SUB_FIELD_INVALID", "evaluation must be an object")
        evaluation = {}
    sample_ids = evaluation.get("sample_ids")
    if not isinstance(sample_ids, list) or not sample_ids or any(not isinstance(x, str) or not x for x in sample_ids):
        errors.add("SUB_FIELD_INVALID", "evaluation.sample_ids must be a non-empty list of sample IDs")
        sample_ids = []
    elif len(sample_ids) != len(set(sample_ids)):
        errors.add("SUB_FIELD_INVALID", "evaluation.sample_ids contains duplicates")
    if not isinstance(evaluation.get("selection_rule"), str) or not evaluation.get("selection_rule", "").strip():
        errors.add("SUB_FIELD_INVALID", "evaluation.selection_rule must explain how this subset was selected")
    extra = sorted(set(evaluation) - {"sample_ids", "selection_rule"})
    if extra:
        errors.add("SUB_FIELD_UNKNOWN", "evaluation has unsupported field(s): " + ", ".join(extra))

    tool = payload["tool"]
    if not isinstance(tool, dict):
        errors.add("SUB_FIELD_INVALID", "tool must be an object")
        tool = {}
    extra = sorted(set(tool) - {"tool_id", "version", "source", "output_unit", "validation_evidence"})
    if extra:
        errors.add("SUB_FIELD_UNKNOWN", "tool has unsupported field(s): " + ", ".join(extra))
    for field in ("tool_id", "version", "source", "output_unit"):
        if not isinstance(tool.get(field), str) or not tool.get(field, "").strip():
            errors.add("SUB_FIELD_INVALID", f"tool.{field} must be non-empty text")
    if isinstance(tool.get("source"), str) and tool["source"].strip() and not IMMUTABLE_SOURCE.fullmatch(tool["source"]):
        errors.add("SUB_TOOL_SOURCE", "tool.source must be immutable: commit:<hex hash>, release:<version tag>, or container:<image>@sha256:<digest>")
    if isinstance(tool.get("tool_id"), str):
        try:
            import tool_capabilities
            with open(ROOT / "config" / "tool_capabilities.tsv", newline="", encoding="utf-8") as handle:
                capability_rows = {row["tool"]: row for row in csv.DictReader(handle, delimiter="\t") if row.get("tool")}
            capability = capability_rows.get(tool["tool_id"])
            if capability:
                expected_task = tool_capabilities.evaluation_task(capability)
                if payload["task"] != expected_task:
                    errors.add("SUB_TOOL_REGISTRY", f"tool task mismatch: {tool['tool_id']} is registered for {expected_task}, submission declares {payload['task']}")
                if payload["analysis_track"] != capability.get("analysis_track"):
                    errors.add("SUB_TOOL_REGISTRY", f"tool track mismatch: {tool['tool_id']} is registered for {capability.get('analysis_track')}, submission declares {payload['analysis_track']}")
                if tool.get("output_unit") != capability.get("output_unit"):
                    errors.add("SUB_TOOL_REGISTRY", f"tool output_unit mismatch: {tool['tool_id']} is registered for {capability.get('output_unit')}, submission declares {tool.get('output_unit')}")
            else:
                warnings.append("tool is not a built-in registry entry; its declared output_unit has no PlasBench adapter guarantee")
        except (OSError, KeyError, ValueError) as exc:
            errors.add("SUB_TOOL_REGISTRY", f"cannot validate tool capability registry: {exc}")
    if not isinstance(payload["parameters"], dict):
        errors.add("SUB_FIELD_INVALID", "parameters must be an object (use {} when the tool has no configurable parameters)")
    databases = payload["databases"]
    if not isinstance(databases, list):
        errors.add("SUB_FIELD_INVALID", "databases must be a list (use [] when no database is used)")
        databases = []
    database_ids = set()
    for index, database in enumerate(databases):
        if not isinstance(database, dict):
            errors.add("SUB_FIELD_INVALID", f"databases[{index}] must be an object")
            continue
        extra = sorted(set(database) - {"database_id", "version", "sha256"})
        if extra:
            errors.add("SUB_FIELD_UNKNOWN", f"databases[{index}] has unsupported field(s): " + ", ".join(extra))
        for field in ("database_id", "version", "sha256"):
            if not isinstance(database.get(field), str) or not database.get(field, "").strip():
                errors.add("SUB_FIELD_INVALID", f"databases[{index}].{field} must be non-empty text")
        if isinstance(database.get("sha256"), str) and database["sha256"] and not SHA_RE.fullmatch(database["sha256"]):
            errors.add("SUB_FIELD_INVALID", f"databases[{index}].sha256 must be a lowercase SHA-256 hex digest")
        if isinstance(database.get("database_id"), str):
            if database["database_id"] in database_ids:
                errors.add("SUB_FIELD_INVALID", f"databases[{index}].database_id is duplicated: {database['database_id']}")
            database_ids.add(database["database_id"])
    runtime = payload["runtime_environment"]
    if not isinstance(runtime, dict) or not isinstance(runtime.get("os"), str) or not isinstance(runtime.get("python"), str):
        errors.add("SUB_FIELD_INVALID", "runtime_environment must include non-empty os and python strings")
    elif not runtime["os"].strip() or not runtime["python"].strip():
        errors.add("SUB_FIELD_INVALID", "runtime_environment.os and runtime_environment.python must not be blank")
    else:
        for key in ("container_digest", "container_image"):
            value = runtime.get(key)
            if value is not None and not isinstance(value, str):
                errors.add("SUB_FIELD_INVALID", f"runtime_environment.{key} must be text or null")
        if not any(isinstance(runtime.get(key), str) and runtime[key].strip() for key in ("container_digest", "container_image")):
            errors.add("SUB_FIELD_INVALID", "runtime_environment must identify the container image or container_digest; use an explicit value such as 'host' for non-container runs")

    panel = None
    if panel_path and not Path(panel_path).exists():
        errors.add("SUB_PANEL_INVALID", f"panel: there is no panel file at {panel_path}")
    elif panel_path:
        try:
            panel_report = validate_panel(panel_path)
            for issue in panel_report["errors"]:
                errors.add("SUB_PANEL_INVALID", f"panel: {issue}")
            _p_path, panel = load_manifest(panel_path)
            if payload["panel_id"] != panel.get("panel_id") or payload["panel_release"] != panel.get("release"):
                errors.add("SUB_PANEL_MISMATCH", "submission panel identity does not match the supplied panel manifest")
            if payload["task"] != panel.get("evaluation_task") or payload["analysis_track"] != panel.get("analysis_track"):
                errors.add("SUB_PANEL_MISMATCH", "submission task/track does not match the panel declaration")
            if not panel_report["valid"]:
                warnings.append("panel release is invalid; submission cannot be considered score-ready")
            if panel_report["valid"]:
                cohort_path = (ROOT / panel["cohort_sheet"]).resolve()
                rows, _ = read_tsv(cohort_path)
                known = {row["sample_id"] for row in rows}
                unknown = sorted(set(sample_ids) - known)
                if unknown:
                    errors.add("SUB_SAMPLE_UNKNOWN", "evaluation.sample_ids not present in panel: " + ", ".join(unknown[:20]))
                unaccounted = sorted(known - set(sample_ids))
                if sample_ids and unaccounted:
                    errors.add("SUB_SAMPLE_UNACCOUNTED", "panel sample(s) missing from evaluation.sample_ids (list every panel sample; mark one that was "
                               "not run as skipped or not_applicable with a reason): " + ", ".join(unaccounted[:20]))
        except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
            errors.add("SUB_PANEL_INVALID", f"panel: cannot load panel release: {exc}")
    else:
        errors.add("SUB_PANEL_REQUIRED", "no panel manifest supplied; sample coverage and task compatibility cannot be checked")

    results = payload["results"]
    if not isinstance(results, list) or not results:
        errors.add("SUB_FIELD_INVALID", "results must be a non-empty list")
        results = []
    seen_results, referenced_files = set(), set()
    for index, result in enumerate(results):
        label = f"results[{index}]"
        if not isinstance(result, dict):
            errors.add("SUB_FIELD_INVALID", f"{label} must be an object")
            continue
        extra = sorted(set(result) - {"sample_id", "status", "reason", "outputs"})
        if extra:
            errors.add("SUB_FIELD_UNKNOWN", f"{label} has unsupported field(s): " + ", ".join(extra))
        sample_id, status = result.get("sample_id"), result.get("status")
        if not isinstance(sample_id, str) or not sample_id:
            errors.add("SUB_FIELD_INVALID", f"{label}.sample_id must be non-empty text")
        elif sample_id not in sample_ids:
            errors.add("SUB_SAMPLE_UNKNOWN", f"{label}.sample_id '{sample_id}' is not in evaluation.sample_ids")
        elif sample_id in seen_results:
            errors.add("SUB_RESULT_DUPLICATE", f"duplicate result for sample_id '{sample_id}'")
        else:
            seen_results.add(sample_id)
        if not isinstance(status, str) or status not in STATUSES:
            errors.add("SUB_FIELD_INVALID", f"{label}.status must be one of {', '.join(sorted(STATUSES))}")
        reason = result.get("reason", "")
        if isinstance(status, str) and status in {"failed", "skipped", "not_applicable"} and (not isinstance(reason, str) or not reason.strip()):
            errors.add("SUB_RESULT_REASON", f"{label}: {status} results require a reason")
        outputs = result.get("outputs", [])
        if not isinstance(outputs, list):
            errors.add("SUB_FIELD_INVALID", f"{label}.outputs must be a list")
            outputs = []
        if status == "completed" and not outputs:
            errors.add("SUB_RESULT_OUTPUT", f"{label}: completed results require at least one output file")
        if status == "completed" and isinstance(tool.get("output_unit"), str) and outputs:
            if not any(isinstance(output, dict) and output.get("role") == tool["output_unit"] for output in outputs):
                errors.add("SUB_RESULT_OUTPUT", f"{label}: completed result needs an output with role={tool['output_unit']}")
        sample_files, primaries = [], []
        for out_index, output in enumerate(outputs):
            out_label = f"{label}.outputs[{out_index}]"
            if not isinstance(output, dict):
                errors.add("SUB_FIELD_INVALID", f"{out_label} must be an object")
                continue
            extra = sorted(set(output) - OUTPUT_FIELDS)
            if extra:
                errors.add("SUB_FIELD_UNKNOWN", f"{out_label} has unsupported field(s): " + ", ".join(extra))
            for field in OUTPUT_TEXT_FIELDS:
                if not isinstance(output.get(field), str) or not output.get(field, "").strip():
                    errors.add("SUB_FIELD_INVALID", f"{out_label}.{field} must be non-empty text")
            if isinstance(output.get("sha256"), str) and output["sha256"] and not SHA_RE.fullmatch(output["sha256"]):
                errors.add("SUB_FIELD_INVALID", f"{out_label}.sha256 must be a lowercase SHA-256 hex digest")
            file_path = _safe_bundle_file(bundle, output.get("path"), out_label, errors)
            if file_path:
                sample_files.append(file_path)
                if output.get("role") == tool.get("output_unit"):
                    primaries.append((out_label, file_path))
                rel = file_path.relative_to(bundle).as_posix()
                if rel in referenced_files:
                    errors.add("SUB_FILE_DUPLICATE", f"output file is referenced more than once: {rel}")
                referenced_files.add(rel)
                actual = sha256(file_path)
                if output.get("sha256") != actual:
                    errors.add("SUB_CHECKSUM", f"{out_label}: SHA-256 mismatch for {rel}")
                actual_size = file_path.stat().st_size
                size = output.get("size_bytes")
                if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                    errors.add("SUB_FIELD_INVALID", f"{out_label}.size_bytes is required and must be a non-negative integer")
                elif size != actual_size:
                    errors.add("SUB_SIZE", f"{out_label}: size_bytes mismatch for {rel}")
                empty = output.get("empty_prediction", False)
                if not isinstance(empty, bool):
                    errors.add("SUB_FIELD_INVALID", f"{out_label}.empty_prediction must be true or false")
                elif empty and actual_size:
                    errors.add("SUB_FIELD_INVALID", f"{out_label}: empty_prediction is true but {rel} is not empty")
                elif not actual_size and not empty:
                    errors.add("SUB_FILE_EMPTY", f"{out_label}: {rel} is empty; set empty_prediction to true if the tool really predicted nothing")
                if actual_size:
                    problems = content_check(file_path, output.get("media_type"))
                    if problems is None:
                        warnings.append(f"{out_label}: content of {rel} was not checked (only TSV, CSV, JSON and FASTA are read)")
                    for problem in problems or []:
                        errors.add("SUB_FILE_CONTENT", f"{out_label}: {rel}: {problem}")
                    if output.get("role") == "posterior_graph" and not problems:
                        for problem in posterior_problems(file_path, sample_id):
                            errors.add("SUB_POSTERIOR_GRAPH", f"{out_label}: {rel}: {problem}")
        if status == "completed" and isinstance(tool.get("output_unit"), str):
            for out_label, primary in primaries:
                if not primary.stat().st_size:
                    continue
                try:
                    for problem in contract_problems(tool["output_unit"], primary, [f for f in sample_files if f != primary]):
                        errors.add("SUB_OUTPUT_CONTRACT", f"{out_label}: {primary.relative_to(bundle.resolve()).as_posix()}: {problem}")
                except (OSError, UnicodeError, ValueError, csv.Error, KeyError) as exc:
                    errors.add("SUB_OUTPUT_CONTRACT", f"{out_label}: the output could not be checked: {exc}")
    missing_results = sorted(set(sample_ids) - seen_results)
    if missing_results:
        errors.add("SUB_RESULT_MISSING", "no result record for evaluation sample(s): " + ", ".join(missing_results[:20]))
    listed = set(referenced_files)
    for known_file in (manifest_path, bundle / "validation.json", Path(report_path).resolve() if report_path else None):
        if known_file is not None:
            try:
                listed.add(known_file.relative_to(bundle).as_posix())
            except ValueError:
                pass
    unlisted = _unlisted_files(bundle, listed)
    if unlisted:
        errors.add("SUB_FILE_UNLISTED", "bundle holds file(s) the manifest does not list: " + ", ".join(unlisted[:20]))
    return {"valid": not errors, "status": "schema_valid" if not errors else "rejected", "validator_version": "1.0",
            "schema_version": payload.get("schema_version"), "submission_id": payload.get("submission_id"),
            "panel_id": payload.get("panel_id"), "panel_release": payload.get("panel_release"),
            "manifest_sha256": sha256(manifest_path), "results_count": len(results), "sample_count": len(sample_ids),
            "output_files": sorted(referenced_files), "errors": list(errors), "issues": errors.records, "warnings": warnings,
            "ranking_eligible": False, "note": "Schema/provenance validation does not establish scientific validity or ranking eligibility."}


def render_text(report):
    """The verdict in plain words: each problem with its fix, then warnings."""
    lines = []
    if report["valid"]:
        lines.append(f"ACCEPTED: {report.get('submission_id')} for panel {report.get('panel_id')} {report.get('panel_release')} "
                     f"({report.get('results_count')} sample result(s), {len(report.get('output_files', []))} file(s)).")
        lines.append("The bundle is complete and traceable. It is not scored or ranked.")
    else:
        lines.append(f"REJECTED: {len(report['issues'])} problem(s) to fix.")
        for number, issue in enumerate(report["issues"], 1):
            lines += ["", f"{number}. [{issue['code']}] {issue['message']}", f"   Fix: {issue['fix']}"]
        lines += ["", "More help: docs/SUBMISSION_TROUBLESHOOTING.md"]
    if report.get("warnings"):
        shown = report["warnings"][:10]
        lines += ["", "Warnings:"] + [f"  - {warning}" for warning in shown]
        if len(report["warnings"]) > len(shown):
            lines.append(f"  - and {len(report['warnings']) - len(shown)} more (see the JSON report)")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate a PlasBench submission bundle against its versioned contract.")
    parser.add_argument("manifest", type=Path, help="submission.json inside the bundle directory")
    parser.add_argument("--bundle-dir", type=Path, help="Bundle root (default: manifest directory).")
    parser.add_argument("--panel", type=Path, required=True, help="The panel.json release the submission claims to evaluate.")
    parser.add_argument("--out", type=Path, help="Also write the JSON report to this file.")
    parser.add_argument("--json", action="store_true", help="Print the JSON report instead of the plain summary.")
    args = parser.parse_args(argv)
    report = validate(args.manifest, args.bundle_dir, args.panel, args.out)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    if args.json:
        print(rendered, end="")
    else:
        print(render_text(report))
        if args.out:
            print(f"\nWrote the JSON report: {args.out}")
    return 0 if report["valid"] else REJECTED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
