"""Shared input/output, schema checks and declared standards of the metagenomic track (python/metagenomics.py and its helpers)."""
from __future__ import annotations

import csv
import datetime
import gzip
import hashlib
import io
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STANDARDS = ROOT / "config" / "metagenomic_standards.tsv"

MANIFEST_REQUIRED = {"community_id", "sample_id", "information_regime", "truth_status"}
MANIFEST_OPTIONAL = {
    "reads_1", "reads_2", "long_reads", "long_read_type", "assembly_fasta", "assembly_graph_gfa", "graph_paths",
    "truth_contigs_tsv", "truth_bins_tsv", "long_read_links", "hic_links", "coverage_tsv", "replicons_tsv",
    "source_country", "source_environment", "notes",
    # Provenance is optional for a schema-only example; a released cohort must populate it before it is recommendation-eligible.
    "dataset_class", "dataset_license", "truth_provenance", "independence_status",
    "database_overlap_status", "read_depth_x", "host_depletion_reference",
    "assembler", "assembler_parameters", "tool_mode", "comparability_group",
    "database_identity", "container_image", "container_digest", "runtime_seconds",
    "peak_rss_mb", "prediction_threshold", "mobilome_gff", "mobilome_report",
    # Upstream processing changes what every downstream tool receives, so an assembly advantage is not read as a recovery-method advantage.
    "input_read_technology", "preprocessing_profile", "assembly_profile",
    "assembly_profile_version", "coassembly_id", "source_study",
    "host_assignment_evidence", "community_complexity", "phage_burden",
    "contamination_level", "reference_cluster_id",
}
FILE_FIELDS = ("reads_1", "reads_2", "long_reads", "assembly_fasta", "assembly_graph_gfa", "graph_paths", "truth_contigs_tsv", "truth_bins_tsv",
               "coverage_tsv", "replicons_tsv", "mobilome_gff", "mobilome_report")
REGIMES = {"single_sample", "multisample", "graph_aware", "long_read_supported"}
# long_read_validated: truth from independent long-read (or plasmidome) assembly of the same sample
TRUTH_STATUSES = {"synthetic", "mock", "long_read_validated", "verified", "unavailable"}
NEEDS_TRUTH = {"synthetic", "long_read_validated", "verified"}
PREDICTION_COLUMNS = ["predicted_bin_id", "contig_id", "graph_path", "orientation", "path_confidence", "plasmid_score", "ambiguity_status", "source_tool"]
CLASSIFICATION_COLUMNS = ["contig_id", "predicted_class", "plasmid_probability", "chromosome_probability", "phage_probability", "uncertainty_status",
                          "source_tool", "supported_classes"]
PREDICTION_REQUIRED = set(PREDICTION_COLUMNS)
CLASSIFICATION_REQUIRED = set(CLASSIFICATION_COLUMNS) - {"supported_classes"}
TRUTH_REQUIRED = {"contig_id", "truth_bin_id", "biological_class"}
TRUTH_COLUMNS = ["contig_id", "truth_bin_id", "biological_class", "length", "abundance", "copy_number", "circular", "novelty"]
NOVELTY = ("known", "related", "novel")
BIOLOGICAL_CLASSES = {"plasmid", "chromosome", "virus", "unknown"}
PREDICTED_CLASSES = {"plasmid", "chromosome", "virus", "uncertain"}
SAFE_HOST_EVIDENCE = {"none", "long_read", "hic", "methylation", "validated_coabundance", "mixed", "unknown"}
RELEASE_METADATA = ("dataset_class", "dataset_license", "truth_provenance", "independence_status", "database_overlap_status", "tool_mode",
                    "comparability_group", "database_identity")


def read_header(path: Path) -> list[str]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        header = next(csv.reader(handle, delimiter="\t"), None)
    if header is None:
        raise ValueError(f"{path}: expected a TSV header")
    return [h.strip() for h in header]


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames is None:
            raise ValueError(f"{path}: expected a TSV header")
        return [{key: (value or "").strip() for key, value in row.items() if key is not None} for row in reader]


def atomic_text(path: Path, text: str) -> None:
    """Write through a temporary file in the same folder, so an interrupted run never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".part")
    try:
        with os.fdopen(handle, "w", newline="", encoding="utf-8") as out:
            out.write(text)
        # mkstemp makes the file private; give it the permissions an ordinary new file would have (results are often shared)
        mask = os.umask(0)
        os.umask(mask)
        os.chmod(temporary, 0o666 & ~mask)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_tsv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, delimiter="\t", fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    atomic_text(path, buffer.getvalue())


def resolve(manifest: Path, value: str) -> Path | None:
    if not value:
        return None
    candidate = Path(value).expanduser()
    return candidate if candidate.is_absolute() else manifest.parent / candidate


def open_text(path: Path):
    return gzip.open(path, "rt", encoding="utf-8") if str(path).endswith(".gz") else open(path, encoding="utf-8")


def fasta_records(path: Path):
    """(first header word, sequence) per FASTA record; gzip is read directly."""
    name, parts = None, []
    with open_text(path) as handle:
        for line in handle:
            if line.startswith(">"):
                if name is not None:
                    yield name, "".join(parts)
                words = line[1:].split()
                name, parts = (words[0] if words else ""), []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        yield name, "".join(parts)


def fasta_lengths(path: Path) -> dict[str, int]:
    lengths: dict[str, int] = {}
    for name, sequence in fasta_records(path):
        if name in lengths:
            raise ValueError(f"{path}: duplicate FASTA identifier {name!r}")
        lengths[name] = len(sequence)
    return lengths


def file_identity(path: Path) -> dict[str, object]:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"path": str(path.resolve()), "sha256": digest.hexdigest(), "bytes": path.stat().st_size}


def standards(path: Path | None = None) -> dict[str, dict[str, str]]:
    path = path or STANDARDS
    if not path.is_file():
        raise ValueError(f"the metagenomic standards registry is missing: {path}")
    return {row["id"]: row for row in read_tsv(path)}


def thresholds(path: Path | None = None) -> dict[str, float]:
    return {key: float(row["value"]) for key, row in standards(path).items() if row["kind"] == "threshold"}


def validate_manifest(path: Path, require_truth: bool = False, release_ready: bool = False) -> tuple[list[dict[str, str]], list[str]]:
    """Check a community sheet. A `mock` row may lack truth (it is kept and never ranked); `synthetic` and `verified` rows claim truth and must supply it
    when scoring."""
    rows = read_tsv(path)
    errors: list[str] = []
    if not rows:
        return rows, [f"{path}: has no community rows"]
    missing = MANIFEST_REQUIRED - set(rows[0])
    if missing:
        errors.append(f"{path}: missing required columns: {', '.join(sorted(missing))}")
        return rows, errors
    seen: set[tuple[str, str]] = set()
    community_regimes: dict[str, str] = {}
    for index, row in enumerate(rows, start=2):
        key = (row["community_id"], row["sample_id"])
        if not all(key):
            errors.append(f"row {index}: community_id and sample_id are required")
        elif key in seen:
            errors.append(f"row {index}: duplicate community/sample pair {key[0]}/{key[1]}")
        seen.add(key)
        if any(c in row["community_id"] for c in "/\\*?[]") or row["community_id"].startswith("."):
            errors.append(f"row {index}: community_id is used in file names and cannot contain slashes or wildcards or start with a dot")
        regime = row["information_regime"]
        if regime not in REGIMES:
            errors.append(f"row {index}: information_regime must be one of {', '.join(sorted(REGIMES))}")
        previous = community_regimes.setdefault(row["community_id"], regime)
        if previous != regime:
            errors.append(f"row {index}: a community cannot mix information regimes ({previous}, {regime})")
        if row["truth_status"] not in TRUTH_STATUSES:
            errors.append(f"row {index}: truth_status must be one of {', '.join(sorted(TRUTH_STATUSES))}")
        for name in FILE_FIELDS:
            value = row.get(name, "")
            if value and not resolve(path, value).is_file():
                errors.append(f"row {index}: {name} does not exist: {value}")
        design_only = row["truth_status"] == "synthetic" and row.get("preprocessing_profile") == "not_materialised"
        if regime == "graph_aware" and not row.get("assembly_graph_gfa") and not design_only:
            errors.append(f"row {index}: graph_aware requires assembly_graph_gfa")
        if regime == "multisample" and not (row.get("assembly_graph_gfa") or row.get("coverage_tsv")) and not design_only:
            errors.append(f"row {index}: multisample requires assembly_graph_gfa or coverage_tsv")
        needs_truth = (require_truth and row["truth_status"] in NEEDS_TRUTH) or (release_ready and row["truth_status"] != "unavailable")
        if needs_truth and not row.get("truth_contigs_tsv"):
            errors.append(f"row {index}: truth_contigs_tsv is required for truth scoring")
        for name in ("read_depth_x", "runtime_seconds", "peak_rss_mb", "prediction_threshold"):
            if row.get(name, ""):
                try:
                    value = float(row[name])
                    if value < 0 or (name == "prediction_threshold" and value > 1):
                        raise ValueError
                except ValueError:
                    errors.append(f"row {index}: {name} must be a non-negative number" + (" in [0,1]" if name == "prediction_threshold" else ""))
        if row.get("container_digest") and not row.get("container_image"):
            errors.append(f"row {index}: container_digest requires container_image")
        if row.get("host_assignment_evidence", "") and row["host_assignment_evidence"] not in SAFE_HOST_EVIDENCE:
            errors.append(f"row {index}: host_assignment_evidence must be one of {', '.join(sorted(SAFE_HOST_EVIDENCE))}")
        if row.get("coassembly_id") and regime == "single_sample":
            errors.append(f"row {index}: coassembly_id is only valid for a multi-sample or graph-aware community")
        for name in ("community_complexity", "phage_burden", "contamination_level"):
            if row.get(name, "") and row[name] not in {"low", "medium", "high", "unknown"}:
                errors.append(f"row {index}: {name} must be low, medium, high, or unknown")
        if release_ready and row["truth_status"] != "unavailable":
            lacking = [name for name in RELEASE_METADATA if not row.get(name, "")]
            if lacking:
                errors.append(f"row {index}: release-ready cohort lacks: {', '.join(lacking)}")
            if row.get("dataset_class") == "mock_high_depth":
                errors.append(f"row {index}: mock_high_depth data cannot be release-ready for routine operational recommendations")
    return rows, errors


def _check_columns(path: Path, required: set[str], what: str) -> list[dict[str, str]]:
    missing = required - set(read_header(path))
    if missing:
        raise ValueError(f"{path}: missing {what} columns: {', '.join(sorted(missing))}")
    return read_tsv(path)


def validate_prediction(path: Path) -> list[dict[str, str]]:
    """A bins table. A header with no rows is a valid answer: the tool ran and called no plasmid."""
    rows = _check_columns(path, PREDICTION_REQUIRED, "prediction")
    pairs: set[tuple[str, str]] = set()
    for index, row in enumerate(rows, start=2):
        if not row["predicted_bin_id"] or not row["contig_id"]:
            raise ValueError(f"{path}: row {index} needs predicted_bin_id and contig_id")
        if row["orientation"] not in {"+", "-", "?"}:
            raise ValueError(f"{path}: row {index} orientation must be +, -, or ?")
        if row.get("circular", "") not in ("", "yes", "no"):
            raise ValueError(f"{path}: row {index} circular must be yes, no or blank")
        if row["ambiguity_status"] not in {"resolved", "ambiguous", "abstained", "unknown"}:
            raise ValueError(f"{path}: row {index} has invalid ambiguity_status")
        try:
            score = float(row["plasmid_score"])
            confidence = float(row["path_confidence"])
        except ValueError as exc:
            raise ValueError(f"{path}: row {index} scores must be numeric") from exc
        if not 0 <= score <= 1 or not 0 <= confidence <= 1:
            raise ValueError(f"{path}: row {index} scores must be between 0 and 1")
        pair = (row["predicted_bin_id"], row["contig_id"])
        if pair in pairs:
            raise ValueError(f"{path}: row {index} duplicates bin/contig membership")
        pairs.add(pair)
    return rows


def validate_classification(path: Path) -> list[dict[str, str]]:
    """A three-class call table, kept separate from bins so a classifier is never credited with reconstruction."""
    rows = _check_columns(path, CLASSIFICATION_REQUIRED, "classification")
    seen: set[str] = set()
    declared: set[str] = set()
    for index, row in enumerate(rows, start=2):
        contig = row["contig_id"]
        if not contig or contig in seen:
            raise ValueError(f"{path}: row {index} has a missing or duplicate contig_id")
        seen.add(contig)
        if row["predicted_class"] not in PREDICTED_CLASSES:
            raise ValueError(f"{path}: row {index} has invalid predicted_class")
        if row["uncertainty_status"] not in {"resolved", "uncertain", "abstained", "unknown"}:
            raise ValueError(f"{path}: row {index} has invalid uncertainty_status")
        try:
            scores = [float(row[key]) for key in ("plasmid_probability", "chromosome_probability", "phage_probability")]
        except ValueError as exc:
            raise ValueError(f"{path}: row {index} probabilities must be numeric") from exc
        if any(score < 0 or score > 1 for score in scores):
            raise ValueError(f"{path}: row {index} probabilities must be between 0 and 1")
        supported = set(filter(None, (row.get("supported_classes") or "plasmid|chromosome|virus").split("|")))
        if not supported or not supported.issubset({"plasmid", "chromosome", "virus"}):
            raise ValueError(f"{path}: row {index} has invalid supported_classes")
        declared.add("|".join(sorted(supported)))
        if len(declared) > 1:
            raise ValueError(f"{path}: row {index} changes supported_classes; one tool supports one set of classes")
    return rows


def truth_labels(row: dict[str, str]) -> list[str]:
    """The truth bins of a contig. A sequence shared by several plasmids lists them with `|`."""
    return [label for label in (part.strip() for part in row.get("truth_bin_id", "").split("|")) if label]


def validate_truth(path: Path) -> dict[str, dict[str, str]]:
    rows = _check_columns(path, TRUTH_REQUIRED, "truth")
    if not rows:
        raise ValueError(f"{path}: truth table is empty")
    truth: dict[str, dict[str, str]] = {}
    for index, row in enumerate(rows, start=2):
        if not row["contig_id"]:
            raise ValueError(f"{path}: row {index} has an empty contig_id")
        if row["contig_id"] in truth:
            raise ValueError(f"{path}: row {index} duplicates contig_id {row['contig_id']}")
        if row["biological_class"] not in BIOLOGICAL_CLASSES:
            raise ValueError(f"{path}: row {index} has invalid biological_class")
        if row.get("circular", "") not in ("", "yes", "no"):
            raise ValueError(f"{path}: row {index} circular must be yes, no or blank")
        if any(v not in NOVELTY for v in filter(None, row.get("novelty", "").split("|"))):
            raise ValueError(f"{path}: row {index} novelty must be known, related, novel or blank")
        if row["biological_class"] == "plasmid" and not truth_labels(row):
            raise ValueError(f"{path}: row {index} is a plasmid contig with an empty truth_bin_id; name the plasmid it belongs to")
        for name in ("length", "abundance", "copy_number"):
            if row.get(name):
                try:
                    if float(row[name]) < 0:
                        raise ValueError
                except ValueError as exc:
                    raise ValueError(f"{path}: row {index} {name} must be a non-negative number") from exc
        truth[row["contig_id"]] = row
    return truth


def stale_standards(today=None, months: int = 12, path: Path | None = None) -> list[str]:
    """Registry entries not reviewed within `months`; a release check warns about them (docs/METAGENOMIC_STANDARDS.md)."""
    today = today or datetime.date.today()
    return sorted(key for key, row in standards(path).items()
                  if (today - datetime.date.fromisoformat(row["last_reviewed"])).days > months * 30.5)


def to_json(data: object) -> str:
    return json.dumps(data, indent=2) + "\n"
