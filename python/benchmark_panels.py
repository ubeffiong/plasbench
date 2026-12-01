#!/usr/bin/env python3
"""Validate and inventory versioned benchmark-panel releases.

Panel files are intentionally metadata-only pointers to existing cohort sheets;
they do not copy or redefine sample-level truth. Public releases are immutable
once their sidecar lock is written. A ``private_holdout`` must never be stored
in this repository: use an access-controlled evaluation service instead.
"""
import argparse
import csv
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strict_json  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = "1.0"
STATUSES = {"candidate", "public_regression", "private_holdout", "retired"}
TASKS = {"binning_reconstruction", "sequence_reassembly", "classification"}
TRACKS = {"short_read", "long_read", "hybrid"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
VERSION_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")
LOCK_NAME = "panel.lock.json"
MANIFEST_FIELDS = {"schema_version", "panel_id", "release", "title", "status", "evaluation_task", "analysis_track",
                   "cohort_sheet", "source_population", "intended_use", "released_at", "citation", "limitations",
                   "strata", "independence_claim", "source_files", "curator", "rights", "selection_report", "limitations_report"}
LEDGER = "releases.tsv"
LEDGER_COLUMNS = ["panel_id", "release", "lock_sha256", "protocol"]
LOCAL_PATH = re.compile(r"(?:\b[A-Za-z]:\\|(?<![\w.:/-])/(?:home|Users|mnt|scratch|gpfs|lustre)/)[^\s\"',;]*")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_tsv(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader((line for line in handle if line.strip() and not line.lstrip().startswith("#")), delimiter="\t")
        if not reader.fieldnames:
            raise ValueError(f"{path}: TSV has no header")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"{path}: duplicate TSV column names")
        return list(reader), list(reader.fieldnames)


def _relative_file(base, value, label, errors):
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{label}: must be a non-empty relative path")
        return None
    raw = Path(value)
    if raw.is_absolute() or ".." in raw.parts or "\\" in value or "\x00" in value:
        errors.append(f"{label}: path must stay inside the panel release directory")
        return None
    # Dataset artifacts are referenced from the repository root so a panel
    # release can point at an already-locked cohort sheet without copying it.
    anchor = ROOT if raw.parts and raw.parts[0] == "cohorts" else base
    cursor = anchor
    for part in raw.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            errors.append(f"{label}: symbolic links are not accepted in panel releases")
            return None
    try:
        resolved = (anchor / raw).resolve()
    except (OSError, RuntimeError, ValueError):
        errors.append(f"{label}: path cannot be resolved safely")
        return None
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError:
        errors.append(f"{label}: resolved path escapes the panel release directory")
        return None
    if not resolved.is_file():
        errors.append(f"{label}: file does not exist: {value}")
        return None
    return resolved


def load_manifest(path):
    path = Path(path).resolve()
    try:
        payload = strict_json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read panel manifest {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: panel manifest must be a JSON object")
    return path, payload


def panels_dir(root=None):
    return Path(root or ROOT) / "cohorts" / "panels"


def read_ledger(directory=None):
    """{(panel_id, release): row} from releases.tsv; {} when there is none. A damaged ledger raises: it must not read as "nothing released"."""
    path = Path(directory or panels_dir()) / LEDGER
    if not path.is_file():
        return {}
    rows, columns = read_tsv(path)
    if columns != LEDGER_COLUMNS or any(None in r.values() for r in rows):
        raise ValueError(f"{path}: damaged release ledger (columns must be {', '.join(LEDGER_COLUMNS)})")
    found = {(r["panel_id"], r["release"]): r for r in rows}
    if len(found) != len(rows):
        raise ValueError(f"{path}: a release appears twice")
    return found


def _ledger_for(path):
    """The ledger row of this manifest when it sits in the repository's panel folder, else None."""
    try:
        relative = Path(path).resolve().relative_to(panels_dir().resolve())
    except ValueError:
        return None
    return read_ledger().get((relative.parts[0], relative.parts[1])) if len(relative.parts) == 3 else None


def release_requirements(path, panel):
    """What a NEW release must state before it can be locked (locked releases are never re-judged)."""
    problems = []
    for field in ("curator", "rights"):
        if not isinstance(panel.get(field), str) or not panel[field].strip() or "TODO" in panel[field]:
            problems.append(f"{field} must be stated before a new release is locked")
    listed = panel.get("source_files") or []
    for field in ("selection_report", "limitations_report"):
        name = panel.get(field)
        if not isinstance(name, str) or not name.strip():
            problems.append(f"{field} must name a file before a new release is locked")
        elif name not in listed:
            problems.append(f"{field} ({name}) must also be listed in source_files, so the lock covers it")
    for name in ["panel.json", panel.get("cohort_sheet")] + list(listed):
        file = path if name == "panel.json" else _relative_file(path.parent, name, f"'{name}'", [])
        if file is None:
            continue
        text = file.read_text(encoding="utf-8", errors="replace")
        if name in (panel.get("selection_report"), panel.get("limitations_report"), "panel.json") and "TODO" in text:
            problems.append(f"{name} still holds TODO text")
        for pattern, label in ((LOCAL_PATH, "a local file path"), (EMAIL, "an e-mail address")):
            hit = pattern.search(text)
            if hit and name != panel.get("cohort_sheet"):
                problems.append(f"{name} holds {label} ({hit.group(0)[:50]}); a public release may not")
    return problems


def validate(path, require_lock=True):
    path, panel = load_manifest(path)
    errors, warnings = [], []
    required = ("schema_version", "panel_id", "release", "title", "status", "evaluation_task", "analysis_track",
                "cohort_sheet", "intended_use", "released_at", "citation", "limitations", "strata")
    for key in required:
        if key not in panel:
            errors.append(f"missing required field '{key}'")
    if errors:
        return {"valid": False, "manifest": str(path), "errors": errors, "warnings": warnings}
    extra = sorted(set(panel) - MANIFEST_FIELDS)
    if extra:
        errors.append("unsupported manifest field(s): " + ", ".join(extra))
    if panel["schema_version"] != SCHEMA_VERSION:
        errors.append(f"unsupported schema_version '{panel['schema_version']}' (supported: {SCHEMA_VERSION})")
    if path.parent.name != str(panel["release"]) or path.parent.parent.name != str(panel["panel_id"]):
        errors.append("panel.json must live at cohorts/panels/<panel_id>/<release>/panel.json matching its declared identity")
    if not isinstance(panel["panel_id"], str) or not ID_RE.fullmatch(panel["panel_id"]):
        errors.append("panel_id must be lower-case and contain only letters, digits, dot, underscore, or hyphen")
    if not isinstance(panel["release"], str) or not VERSION_RE.fullmatch(panel["release"]):
        errors.append("release must be a semantic version such as 1.0.0")
    if not isinstance(panel["status"], str) or panel["status"] not in STATUSES:
        errors.append(f"status must be one of {', '.join(sorted(STATUSES))}")
    if panel["status"] == "private_holdout":
        errors.append("private_holdout manifests are not supported inside a public PlasBench checkout; use controlled external storage")
    if not isinstance(panel["evaluation_task"], str) or panel["evaluation_task"] not in TASKS:
        errors.append(f"evaluation_task must be one of {', '.join(sorted(TASKS))}")
    if not isinstance(panel["analysis_track"], str) or panel["analysis_track"] not in TRACKS:
        errors.append(f"analysis_track must be one of {', '.join(sorted(TRACKS))}")
    if not isinstance(panel["title"], str) or not panel["title"].strip():
        errors.append("title must be non-empty text")
    if not isinstance(panel["intended_use"], str) or not panel["intended_use"].strip():
        errors.append("intended_use must be non-empty text")
    if not isinstance(panel["citation"], dict):
        errors.append("citation must include title and url")
    else:
        if not isinstance(panel["citation"].get("title"), str) or not panel["citation"].get("title", "").strip():
            errors.append("citation.title must be non-empty text")
        if not isinstance(panel["citation"].get("url"), str) or not panel["citation"].get("url", "").startswith("https://"):
            errors.append("citation.url must be a non-empty HTTPS URL")
        if set(panel["citation"]) - {"title", "url", "doi"}:
            errors.append("citation has unsupported field(s): " + ", ".join(sorted(set(panel["citation"]) - {"title", "url", "doi"})))
        if "doi" in panel["citation"] and not isinstance(panel["citation"]["doi"], str):
            errors.append("citation.doi must be text")
    try:
        date.fromisoformat(panel["released_at"])
    except (TypeError, ValueError):
        errors.append("released_at must be an ISO date (YYYY-MM-DD)")
    if not isinstance(panel["limitations"], list) or not panel["limitations"] or any(not isinstance(x, str) or not x.strip() for x in panel["limitations"]):
        errors.append("limitations must be a non-empty list of explanatory strings")
    if not isinstance(panel["strata"], list) or not panel["strata"] or any(not isinstance(x, str) or not x.strip() for x in panel["strata"]):
        errors.append("strata must be a non-empty list of cohort column names")
    elif len(panel["strata"]) != len(set(panel["strata"])):
        errors.append("strata must not contain duplicate column names")
    if not isinstance(panel.get("source_population"), int) or panel.get("source_population", 0) < 1:
        errors.append("source_population must be a positive integer")
    elif isinstance(panel.get("source_population"), bool):
        errors.append("source_population must be an integer, not a boolean")
    sample_path = _relative_file(path.parent, panel["cohort_sheet"], "cohort_sheet", errors)
    source_paths = {}
    # Optional in contract 1.0: releases locked before provenance files were
    # listed stay valid (with a warning) because a locked release is immutable.
    source_files = panel.get("source_files", [])
    if not isinstance(source_files, list):
        errors.append("source_files must be a list of repository-relative evidence paths (use [] when none)")
        source_files = []
    elif not source_files:
        warnings.append("panel declares no source_files; only the cohort sheet and panel manifest can be content-verified")
    if any(not isinstance(item, str) or not item.strip() for item in source_files):
        errors.append("source_files must contain only non-empty paths")
    elif len(source_files) != len(set(source_files)):
        errors.append("source_files must not contain duplicates")
    elif panel.get("cohort_sheet") in source_files:
        errors.append("source_files must not repeat cohort_sheet")
    else:
        for index, item in enumerate(source_files):
            resolved = _relative_file(path.parent, item, f"source_files[{index}]", errors)
            if resolved:
                source_paths[item] = resolved
    if sample_path:
        try:
            rows, columns = read_tsv(sample_path)
            if not rows:
                errors.append("cohort_sheet: no sample rows")
            if "sample_id" not in columns:
                errors.append("cohort_sheet: missing sample_id column")
            ids = [row.get("sample_id", "").strip() for row in rows]
            if any(not item for item in ids):
                errors.append("cohort_sheet: blank sample_id")
            if len(ids) != len(set(ids)):
                errors.append("cohort_sheet: duplicate sample_id values")
            declared = panel["strata"] if isinstance(panel["strata"], list) else []
            missing_strata = sorted({x for x in declared if isinstance(x, str)} - set(columns))
            if missing_strata:
                errors.append("strata columns absent from cohort_sheet: " + ", ".join(missing_strata))
            # Reuse the existing cohort contract rather than maintaining a
            # looser second definition for panels.
            sys.path.insert(0, str(ROOT / "python"))
            import validate_cohort
            errors.extend("cohort_sheet: " + issue for issue in validate_cohort.schema_errors(rows, columns))
            errors.extend("cohort_sheet: " + issue for issue in validate_cohort.provenance_errors(rows))
            panel["evaluated_sample_count"] = len(rows)
            population = panel.get("source_population")
            if isinstance(population, int) and population < len(rows):
                errors.append("source_population cannot be smaller than the evaluated cohort_sheet row count")
        except (OSError, UnicodeError, csv.Error, ValueError) as exc:
            errors.append(f"cohort_sheet: {exc}")
    if panel["status"] == "public_regression" and panel.get("independence_claim") not in (None, "none", "unknown"):
        warnings.append("public_regression data cannot substantiate a blind independent-performance claim")
    if panel.get("independence_claim") not in (None, "none", "unknown"):
        errors.append("independence_claim must be 'none' or 'unknown' for this public panel contract")
    lock_path = path.parent / LOCK_NAME
    if require_lock and panel["status"] in {"public_regression", "retired"} and not lock_path.is_file():
        errors.append(f"public release lock missing: {LOCK_NAME} (create it with `plasbench panels lock {path}` after review)")
    if lock_path.is_file():
        try:
            lock = strict_json.loads(lock_path.read_text(encoding="utf-8"))
            if lock.get("lock_schema_version") != "1.0":
                errors.append("panel lock has unsupported lock_schema_version")
            if lock.get("panel_id") != panel["panel_id"] or lock.get("release") != panel["release"]:
                errors.append("panel lock identity does not match manifest")
            expected = lock.get("files")
            if not isinstance(expected, dict) or not expected:
                errors.append("panel lock files must be a non-empty object")
            else:
                current = {"panel.json": sha256(path)}
                if sample_path:
                    current[panel["cohort_sheet"]] = sha256(sample_path)
                current.update({name: sha256(source) for name, source in source_paths.items()})
                for name, digest in expected.items():
                    if name not in current:
                        candidate = _relative_file(path.parent, name, f"lock file '{name}'", errors)
                        if candidate:
                            current[name] = sha256(candidate)
                    if name in current and current[name] != digest:
                        errors.append(f"panel lock mismatch for {name}")
                for required_file in ("panel.json", panel["cohort_sheet"]):
                    if required_file not in expected:
                        errors.append(f"panel lock does not cover required file {required_file}")
                for required_file in source_files:
                    if required_file not in expected:
                        errors.append(f"panel lock does not cover declared source file {required_file}")
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            errors.append(f"cannot read panel lock: {exc}")
    for field in ("curator", "rights", "selection_report", "limitations_report"):
        if field in panel and (not isinstance(panel[field], str) or not panel[field].strip()):
            errors.append(f"{field} must be non-empty text when present")
    try:
        released = _ledger_for(path)
        if released and (not lock_path.is_file() or sha256(lock_path) != released["lock_sha256"]):
            errors.append("this release is in releases.tsv, but its lock was removed or replaced; restore it from git and make a new release instead")
        if released and released["protocol"] == "legacy" and not panel.get("rights"):
            warnings.append("locked before the protocol: no curator, rights, selection or limitations report is recorded")
    except (OSError, ValueError) as exc:
        errors.append(f"release ledger: {exc}")
    return {"valid": not errors, "manifest": str(path), "panel_id": panel["panel_id"], "release": panel["release"],
            "status": panel["status"], "evaluated_sample_count": panel.get("evaluated_sample_count"),
            "source_population": panel.get("source_population"), "errors": errors, "warnings": warnings}


def write_lock(path):
    path, panel = load_manifest(path)
    if panel.get("status") != "public_regression":
        raise ValueError("only reviewed public_regression panel manifests may be locked in the repository")
    released = _ledger_for(path)
    if released and not (path.parent / LOCK_NAME).is_file():
        raise ValueError("this release was already locked (cohorts/panels/releases.tsv) and its lock file is gone; restore it from git, do not relock")
    report = validate(path, require_lock=False)
    if not report["valid"]:
        raise ValueError("panel is not valid; refusing to write lock:\n- " + "\n- ".join(report["errors"]))
    sample_path = (ROOT / panel["cohort_sheet"]).resolve()
    source_files = panel.get("source_files", [])
    lock = {"lock_schema_version": "1.0", "panel_id": panel["panel_id"], "release": panel["release"],
            "algorithm": "sha256", "files": {"panel.json": sha256(path), panel["cohort_sheet"]: sha256(sample_path)}}
    for item in source_files:
        source_path = _relative_file(path.parent, item, f"source_files entry '{item}'", [])
        if source_path is None:
            raise ValueError(f"cannot resolve declared source file {item}")
        lock["files"][item] = sha256(source_path)
    target = path.parent / LOCK_NAME
    if not target.exists():
        problems = release_requirements(path, panel)
        if problems:
            raise ValueError("this release cannot be locked yet:\n- " + "\n- ".join(problems))
    if target.exists():
        old = json.loads(target.read_text(encoding="utf-8"))
        if old != lock:
            raise ValueError(f"{target} already exists with different content; published panel releases are immutable; create a new release directory")
    else:
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(lock, indent=2, sort_keys=True) + "\n")
        ledger = panels_dir() / LEDGER
        if _inside_panels(path) and ledger.is_file():
            with open(ledger, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(f"{panel['panel_id']}\t{panel['release']}\t{sha256(target)}\t1\n")
    return target


def _inside_panels(path):
    try:
        Path(path).resolve().relative_to(panels_dir().resolve())
        return True
    except ValueError:
        return False


def draft(source, release, directory=None):
    """A candidate release made from an existing one: counts filled in from the cohort sheet, decisions left as TODO."""
    source, panel = load_manifest(source)
    if not VERSION_RE.fullmatch(release):
        raise ValueError("release must be a semantic version such as 1.1.0")
    target = Path(directory or panels_dir()) / panel["panel_id"] / release
    if target.exists():
        raise ValueError(f"{target} already exists")
    rows, columns = read_tsv(ROOT / panel["cohort_sheet"])
    strata = {name: {} for name in panel.get("strata", []) if name in columns}
    for row in rows:
        for name, counts in strata.items():
            key = (row.get(name) or "").strip() or "unknown"
            counts[key] = counts.get(key, 0) + 1
    target.mkdir(parents=True)
    relative = f"cohorts/panels/{panel['panel_id']}/{release}"
    selection = {"cohort_sheet": panel["cohort_sheet"], "cohort_sheet_sha256": sha256(ROOT / panel["cohort_sheet"]),
                 "source_population": panel.get("source_population"), "selected": len(rows),
                 "excluded": (panel.get("source_population") or len(rows)) - len(rows), "strata_counts": strata,
                 "ordering_rule": "TODO: how samples were ordered or chosen, with any seed",
                 "inclusion_rule": "TODO", "exclusion_reasons": "TODO: counts per reason"}
    (target / "selection.json").write_text(json.dumps(selection, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (target / "limitations.md").write_text("# Limitations\n\n" + "".join(f"- {item}\n" for item in panel.get("limitations", []))
                                           + "- TODO: evidence tier, ascertainment, coverage, truth and comparability limits\n", encoding="utf-8", newline="\n")
    manifest = dict(panel, release=release, status="candidate", released_at=date.today().isoformat(), curator="TODO", rights="TODO",
                    selection_report="selection.json", limitations_report="limitations.md",
                    source_files=list(panel.get("source_files", [])) + [f"{relative}/selection.json", f"{relative}/limitations.md"])
    manifest["selection_report"], manifest["limitations_report"] = f"{relative}/selection.json", f"{relative}/limitations.md"
    manifest.pop("evaluated_sample_count", None)
    (target / "panel.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return target / "panel.json"


def online_checks(path, opener=None):
    """Do the cited sources answer? Separate from offline validity: an unreachable publisher does not change a locked release."""
    import urllib.error
    import urllib.request
    _path, panel = load_manifest(path)
    citation = panel.get("citation") or {}
    urls = [u for u in (citation.get("url"), f"https://doi.org/{citation['doi']}" if citation.get("doi") else None) if u]
    opener = opener or (lambda request: urllib.request.urlopen(request, timeout=20))
    results = []
    for url in urls:
        if not url.startswith("https://"):
            results.append({"url": url, "state": "not_checked", "detail": "only https is checked"})
            continue
        try:
            with opener(urllib.request.Request(url, method="HEAD", headers={"User-Agent": "PlasBench-panel-check"})) as response:
                results.append({"url": url, "state": "reachable", "detail": str(getattr(response, "status", ""))})
        except urllib.error.HTTPError as exc:
            # publishers often refuse automated requests: that is not evidence the source is gone
            state = "refused" if exc.code in (401, 403, 405, 429) else "missing"
            results.append({"url": url, "state": state, "detail": f"HTTP {exc.code}"})
        except (OSError, ValueError) as exc:
            results.append({"url": url, "state": "unreachable", "detail": str(exc)[:200]})
    return results


def discover(root=ROOT):
    return sorted((Path(root) / "cohorts" / "panels").glob("*/*/panel.json"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="List and validate versioned benchmark panels.")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("list", help="List panel releases found in cohorts/panels.")
    check = sub.add_parser("validate", help="Validate panel metadata, cohort rows, and lock hashes.")
    check.add_argument("manifest", nargs="?", type=Path, help="A panel.json; defaults to validating every discovered panel.")
    check.add_argument("--no-lock", action="store_true", help="Allow an unlocked candidate during curation (never publishes it).")
    check.add_argument("--online", action="store_true", help="Also check that the cited sources answer (needs the internet).")
    lock = sub.add_parser("lock", help="Write the immutable SHA-256 lock for a reviewed public panel release.")
    lock.add_argument("manifest", type=Path)
    new = sub.add_parser("draft", help="Start a new candidate release from an existing one.")
    new.add_argument("manifest", type=Path)
    new.add_argument("release")
    args = parser.parse_args(argv)
    if args.action == "draft":
        try:
            print(f"Drafted: {draft(args.manifest, args.release)}\nFill in every TODO, set status to public_regression after review, then lock it.")
            return 0
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.action == "lock":
        try:
            print(f"Wrote panel lock: {write_lock(args.manifest)}")
            return 0
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    paths = [args.manifest] if args.action == "validate" and args.manifest else discover()
    if args.action == "list":
        if not paths:
            print("No versioned panels found.")
            return 0
        print("panel_id\trelease\ttask\ttrack\tstatus\tevaluable/source\tvalidation")
        for item in paths:
            result = validate(item)
            try:
                _manifest_path, panel = load_manifest(item)
            except (OSError, ValueError):
                panel = {}
            print("\t".join(str(value) for value in (result.get("panel_id", item.parent.parent.name),
                  result.get("release", item.parent.name), panel.get("evaluation_task", "unknown"), panel.get("analysis_track", "unknown"),
                  result.get("status", "invalid"), f"{result.get('evaluated_sample_count', '?')}/{result.get('source_population', '?')}",
                  "valid" if result["valid"] else "INVALID")))
        return 0
    failed = False
    if getattr(args, "online", False):
        from plasbench_common import net_require
        net_require(["internet"], action="Checking the panels' cited sources")
    for item in paths:
        result = validate(item, require_lock=not args.no_lock)
        if args.action == "validate" and args.no_lock:
            try:
                _manifest_path, candidate = load_manifest(item)
                if candidate.get("status") != "candidate":
                    result["valid"] = False
                    result["errors"].append("--no-lock is allowed only for a candidate panel")
            except (OSError, ValueError):
                pass
        print(f"{result.get('panel_id', item)} {result.get('release', '')}: {'VALID' if result['valid'] else 'INVALID'}")
        for warning in result["warnings"]:
            print(f"  WARNING: {warning}")
        for error in result["errors"]:
            print(f"  ERROR: {error}")
        failed |= not result["valid"]
        if getattr(args, "online", False):
            try:
                for found in online_checks(item):
                    print(f"  ONLINE {found['state']}: {found['url']} {found['detail']}")
                    failed |= found["state"] == "missing"
            except (OSError, ValueError) as exc:
                print(f"  ONLINE not checked: {exc}")
    if not paths:
        print("No panel manifests found. Add releases under cohorts/panels/<panel-id>/<release>/panel.json.")
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
