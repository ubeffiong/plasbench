#!/usr/bin/env python3
"""The TSV readers that used to hand-roll the comment filter still return exactly what they returned.

Each reader below is called on the same four files (a table with comment lines, blank lines and a short row; a header only; an empty file;
a path that does not exist) and its result, or the kind of error it raised, is compared with test/data/reader_golden.json, recorded from the
hand-rolled versions before they were moved onto plasbench_common.read_tsv_rows. A reader that now returns something else, raises where it used
to return, or returns where it used to raise, fails here by name. `--record FILE` writes a new golden file (do this only from code known to be right).
Two deliberate differences from the old copies are checked on their own at the end: a byte-order mark and an indented comment line.
"""
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN = os.path.join(ROOT, "test", "data", "reader_golden.json")
for sub in ("python", ""):
    sys.path.insert(0, os.path.join(ROOT, sub) if sub else ROOT)

COLUMNS = ["sample_id", "sample", "parent_sample_id", "bioproject", "source_study", "clonal_group", "tool", "table", "schema_version", "columns", "path",
           "key", "value", "status", "decided_on", "decided_by", "id", "level", "evidence", "profile", "label", "url", "sha256", "bytes", "task", "metric_id",
           "score_column", "column", "group", "gate", "metric", "direction", "warn", "reject", "category", "root", "pattern", "condition", "protected",
           "policies", "description", "needed_again_for", "check", "expires", "assembly_accession", "sra_run", "biosample", "kind", "default", "meaning",
           "replicon_id", "independent_technologies", "ambiguity_flags", "reviewer", "pattern_note", "original_dissimilarity", "bin_dissimilarity"]
TABLE = "# a comment line\n" + "\t".join(COLUMNS) + "\n\n" + "\n".join(
    "\t".join(f"{c}{i}" for c in COLUMNS) if i != 2 else "\t".join(f"{c}{i}" for c in COLUMNS[:6])
    for i in range(1, 4)) + "\n# trailing comment\n"

# (module, function, how to call it): "path" = f(path); "pathlib" = f(Path(path)); "kw" = f(path=path); "root" = f(root) with the file at <root>/<relative>
CASES = [
    ("plasbench.cleanup", "load_catalogue", "kw"), ("plasbench.cmd_hpc", "read_sheet", "path"), ("plasbench.cohort_info", "_sheet", "pathlib"),
    ("plasbench.data_use", "sheet_samples", "path"), ("adaptive_design", "read_tsv", "path"), ("aggregate_results", "sample_parents", "path"),
    ("aggregate_results", "sample_clusters", "path"), ("archive_run", "rows_of", "path"), ("benchmark_panels", "read_tsv", "path"),
    ("benchmark_policy", "load", "path"), ("build_ai_kb", "tsv_rows", "pathlib"), ("build_plasmid_reference_set", "read_curated_accessions", "path"),
    ("build_publication_cohorts", "read_tsv", "path"), ("build_selection_report", "read_tsv", "path"), ("characterise_dataset", "read_rows", "path"),
    ("claim_tiers", "read_rows", "path"), ("claims_ledger", "read", "path"), ("clonal_groups", "read_rows", "path"), ("consensus_evidence", "_rows", "path"),
    ("cost_estimate", "read_profiles", "path"), ("data_nature", "read_sheet", "path"), ("deposition_split", "read_tsv", "path"), ("digital_twin", "read_tsv", "path"),
    ("flag_cohort_outliers", "read_samples", "path"), ("headline_design", "load_task_endpoints", "path"), ("import_contributed_cohort", "read_tsv", "path"),
    ("leaderboard_split", "load_groups", "path"), ("manifest_contract", "load", "path"), ("metric_cards", "load", "path"), ("panel_cards", "read_sheet", "path"),
    ("parse_teixeira2025_supplement", "read_raw_rows", "path"), ("posterior_graph_score", "load_gates", "path"), ("power_analysis", "read_clusters", "path"),
    ("prereg_admin", "_read", "path"), ("ranking_stability", "read_scores", "path"), ("ranking_stability", "read_metadata", "path"),
    ("reference_evidence_audit", "read", "path"), ("regenerate_visuals", "read_tsv_rows", "path"), ("release_gate", "load_waivers", "waivers"),
    ("report_inputs", "load", "path"), ("report_readqc_panel", "read_tsv", "path"), ("require_pinned_real_tool_inputs", "read_registry", "path"),
    ("run_profiles", "read_table", "path"), ("scenario_tags", "read_tsv", "path"), ("short_read_qc", "read_thresholds", "path"),
    ("study_groups", "read_clonal_groups", "path"), ("table_contracts", "load", "path"), ("tool_cards", "read", "path"), ("truth_ledger", "read_ledger", "path"),
    ("truth_uncertainty", "read_tsv", "path"), ("validate_cohort", "read_rows", "path"), ("validate_local_inputs", "read_sheet", "pathlib"),
]


def call(module, name, how, path):
    function = getattr(importlib.import_module(module), name)
    if how == "path":
        return function(path)
    if how == "pathlib":
        return function(Path(path))
    if how == "kw":
        return function(path=path)
    if how == "waivers":
        import datetime
        return function(path, datetime.date(2026, 12, 29))
    raise AssertionError(how)


def plain(value):
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(plain(v) for v in value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "__dict__"):
        return plain(vars(value))
    return repr(value)


def outcome(module, name, how, path, tmp):
    try:
        result = plain(call(module, name, how, path))
        text = json.dumps(result, sort_keys=True)
        return {"returned": json.loads(text.replace(tmp.replace("\\", "\\\\"), "<tmp>").replace(tmp, "<tmp>"))}
    except Exception as exc:  # the error's kind is part of the behaviour
        return {"raised": type(exc).__name__}


def run_all():
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        files = {"table": TABLE, "header_only": "\t".join(COLUMNS) + "\n", "empty": ""}
        for label, text in files.items():
            with open(os.path.join(tmp, label + ".tsv"), "w", encoding="utf-8", newline="") as handle:
                handle.write(text)
        paths = {label: os.path.join(tmp, label + ".tsv") for label in files}
        paths["missing"] = os.path.join(tmp, "absent.tsv")
        for module, name, how in CASES:
            for label, path in paths.items():
                results[f"{module}.{name} [{label}]"] = outcome(module, name, how, path, tmp)
    return results


def main(argv):
    results = run_all()
    if argv[:1] == ["--record"]:
        with open(argv[1], "w", encoding="utf-8", newline="\n") as handle:
            json.dump(results, handle, indent=1, sort_keys=True)
        print(f"recorded {len(results)} outcomes to {argv[1]}")
        return 0
    golden = json.load(open(GOLDEN, encoding="utf-8"))
    failures = [f"{key}: was {golden[key]}, now {results.get(key)}" for key in sorted(golden) if results.get(key) != golden[key]]
    failures += [f"{key}: not in the golden file" for key in sorted(set(results) - set(golden))]
    for line in failures[:40]:
        print("  FAIL", line[:300])
    # The two deliberate differences from the old copies.
    import plasbench_common as pc
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "t.tsv")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write("\ufeffa\tb\n  # an indented comment\n1\t2\n")
        rows = pc.read_tsv_rows(path)
        if rows != [{"a": "1", "b": "2"}]:
            failures.append(f"the shared reader returned {rows}")
    print(f"{len(golden)} outcomes compared" + ("" if not failures else f", {len(failures)} differ"))
    print("ALL READER MIGRATION TESTS PASSED" if not failures else "READER MIGRATION TESTS FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
