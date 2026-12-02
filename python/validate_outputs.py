#!/usr/bin/env python3
"""
validate_outputs.py -- check that a run's result tables are internally possible before anyone reads them.

The adapters check that a tool wrote something; the leaderboard checks that the tables agree with each other. This checks
the NUMBERS: ranges, arithmetic identities and basic biological plausibility. An ERROR means a value cannot be right (a
defect in a scorer, an adapter or a hand-edited file). A WARNING means it is possible but needs a look.

  scores.tsv       required columns; one row per (sample, tool, track); counts are non-negative integers (a blank required count is an
                   error); every ratio column (recall, precision, f1, share, fraction) in [0, 1], mcc in [-1, 1];
                   TP + FN = true plasmid bases; recall = TP/(TP+FN); precision = TP/(TP+FP); F1 = harmonic mean; F1 lies between precision and recall; recovered <= true plasmids;
                   resolved bounds are ordered (lower <= upper, strict <= lower)
  plausibility     predicted plasmid sequence larger than the reference genome; a tool identical on every isolate
  tool_status.tsv  known status values; every scored run has a completed or reused status
  leaderboard      ranks run 1..n within each group; intervals contain the ranking score
  column contracts the five tables other people read keep every contract column (config/table_contracts.tsv); missing in a current run is an error, in an older run a warning

Output: <prefix>.output_validation.tsv (severity, table, sample, tool, check, detail). Exit 0 no errors, 3 errors found.

Usage: python python/validate_outputs.py --results-dir results [--data-dir data] [--out-prefix results/benchmark]

Standard library only.
"""

import argparse
import fnmatch
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_inputs  # noqa: E402
from run_inputs import number  # noqa: E402

FIELDS = ["severity", "table", "sample", "tool", "check", "detail"]
REQUIRED = ("sample", "tool", "true_plasmid_bp", "TP_bp", "FP_bp", "FN_bp", "precision", "recall", "f1")
COUNTS = ("true_plasmid_bp", "TP_bp", "FP_bp", "FN_bp", "mapped_pred_bp", "unmapped_pred_bp", "off_truth_pred_bp",
          "true_plasmid_count", "recovered_plasmid_count", "multimap_chromosome_bp", "multimap_plasmid_bp", "multimap_mixed_bp",
          "noalignment_pred_bp")
RATIOS = ("precision", "recall", "f1", "plasmid_recall", "isolate_specificity", "strict_precision", "bin_precision", "bin_recall",
          "bin_f1", "lw_bin_precision", "lw_bin_recall", "lw_bin_f1", "lw_bin_f1_strict", "contamination_fraction",
          "precision_resolved_lower", "recall_resolved_lower", "f1_resolved_lower", "f1_resolved_upper", "f1_resolved_strict",
          "lw_bin_f1_resolved_lower", "lw_bin_f1_resolved_upper", "lw_bin_f1_resolved_strict")
STATUSES = ("completed", "reused", "failed", "skipped", "infrastructure_failure", "not_applicable", "rejected")
TOLERANCE = 1.5e-4      # values are written with four decimals
HARMONIC_TOLERANCE = 3.5e-4   # F1 recomputed from two rounded ratios
REQUIRED_COUNTS = ("true_plasmid_bp", "TP_bp", "FP_bp", "FN_bp")     # a blank here is an error, not a missing optional column
RATIO_PATTERNS = ("*recall*", "*precision*", "*f1*", "*share*", "*fraction*")    # every column named like this lies in [0, 1] ...
SIGNED_PATTERNS = ("mcc", "*_mcc", "mcc_*")                                       # ... and Matthews correlation lies in [-1, 1]


def ratio_columns(row):
    """The explicit ratio columns plus every other column whose name says it is a ratio."""
    names = [c for c in RATIOS if c in row]
    names += [c for c in row if c not in RATIOS and any(fnmatch.fnmatch(c.lower(), p) for p in RATIO_PATTERNS)]
    return names


def check_scores(rows, genome_bp=None):
    findings = []

    def report(severity, row, check, detail):
        findings.append({"severity": severity, "table": "scores.tsv", "sample": row.get("sample", ""), "tool": row.get("tool", ""),
                         "check": check, "detail": detail})

    if not rows:
        return [{"severity": "error", "table": "scores.tsv", "check": "empty", "detail": "no score rows"}]
    missing = [c for c in REQUIRED if c not in rows[0]]
    if missing:
        return [{"severity": "error", "table": "scores.tsv", "check": "columns", "detail": "missing " + ", ".join(missing)}]
    seen = set()
    for row in rows:
        key = (row["sample"], row["tool"], row.get("analysis_track", ""))
        if key in seen:
            report("error", row, "duplicate_row", "more than one row for this sample, tool and track")
        seen.add(key)
        for column in COUNTS:
            text = (row.get(column) or "").strip()
            if column in REQUIRED_COUNTS and not text:
                report("error", row, "count", f"{column} is blank; a required count column must hold a non-negative integer")
            elif text and (not text.isdigit()):
                report("error", row, "count", f"{column}={text!r} is not a non-negative integer")
        for column in ratio_columns(row):
            text = (row.get(column) or "").strip()
            value = number(text)
            if not text:
                continue
            if value is None:
                if column in RATIOS:
                    report("error", row, "range", f"{column}={text!r} is not in [0, 1]")
            elif not -TOLERANCE <= value <= 1 + TOLERANCE:
                report("error", row, "range", f"{column}={text!r} is not in [0, 1]")
        for column in [c for c in row if any(fnmatch.fnmatch(c.lower(), p) for p in SIGNED_PATTERNS)]:
            text, value = (row.get(column) or "").strip(), number(row.get(column))
            if text and value is not None and not -1 - TOLERANCE <= value <= 1 + TOLERANCE:
                report("error", row, "range", f"{column}={text!r} is not in [-1, 1]")
        truth, tp, fn, fp = (number(row.get(c)) for c in ("true_plasmid_bp", "TP_bp", "FN_bp", "FP_bp"))
        if None not in (truth, tp, fn) and tp + fn != truth:
            report("error", row, "identity", f"TP_bp + FN_bp = {tp + fn:.0f} differs from true_plasmid_bp = {truth:.0f}")
        precision, recall, f1 = (number(row.get(c)) for c in ("precision", "recall", "f1"))
        if None not in (precision, recall, f1) and not min(precision, recall) - TOLERANCE <= f1 <= max(precision, recall) + TOLERANCE:
            report("error", row, "identity", f"F1 {f1} lies outside precision {precision} and recall {recall}")
        if None not in (precision, tp, fp) and tp + fp and abs(precision - tp / (tp + fp)) > TOLERANCE:
            report("error", row, "identity", f"precision {precision} differs from TP/(TP+FP) = {tp / (tp + fp):.4f}")
        if None not in (recall, tp, fn) and tp + fn and abs(recall - tp / (tp + fn)) > TOLERANCE:
            report("error", row, "identity", f"recall {recall} differs from TP/(TP+FN) = {tp / (tp + fn):.4f}")
        if None not in (precision, recall, f1) and precision + recall and abs(f1 - 2 * precision * recall / (precision + recall)) > HARMONIC_TOLERANCE:
            report("error", row, "identity", f"F1 {f1} differs from the harmonic mean of precision and recall = {2 * precision * recall / (precision + recall):.4f}")
        found, total = number(row.get("recovered_plasmid_count")), number(row.get("true_plasmid_count"))
        if None not in (found, total) and found > total:
            report("error", row, "identity", f"{found:.0f} plasmids recovered out of {total:.0f}")
        for prefix in ("f1_resolved", "lw_bin_f1_resolved"):
            low, high, strict = (number(row.get(f"{prefix}_{s}")) for s in ("lower", "upper", "strict"))
            if None not in (low, high) and low > high + TOLERANCE:
                report("error", row, "bounds", f"{prefix}: lower {low} exceeds upper {high}")
            if None not in (low, strict) and strict > low + TOLERANCE:
                report("error", row, "bounds", f"{prefix}: strict {strict} exceeds lower {low}")
        size = (genome_bp or {}).get(row["sample"])
        predicted = sum(number(row.get(c)) or 0 for c in ("mapped_pred_bp", "unmapped_pred_bp", "off_truth_pred_bp"))
        if size and predicted > size:
            report("warning", row, "plausibility", f"predicted plasmid sequence ({predicted:.0f} bp) exceeds the reference genome ({size:.0f} bp)")
    by_tool = {}
    for row in rows:
        by_tool.setdefault(row["tool"], []).append(tuple(row.get(c, "") for c in ("TP_bp", "FP_bp")))
    for tool, values in sorted(by_tool.items()):
        if len(values) >= 5 and len(set(values)) == 1 and values[0] != ("0", "0"):
            findings.append({"severity": "warning", "table": "scores.tsv", "sample": "", "tool": tool, "check": "plausibility",
                             "detail": f"identical true and false positives on all {len(values)} isolates"})
    return findings


def check_status(status_rows, score_rows):
    findings, state = [], {}
    for row in status_rows:
        key = (row.get("sample", ""), row.get("tool", ""))
        state[key] = row.get("status", "")
        if row.get("status") not in STATUSES:
            findings.append({"severity": "error", "table": "tool_status.tsv", "sample": key[0], "tool": key[1], "check": "status",
                             "detail": f"unknown status {row.get('status')!r}"})
    if status_rows:
        for row in score_rows:
            key = (row.get("sample", ""), row.get("tool", ""))
            if state.get(key) not in ("completed", "reused"):
                findings.append({"severity": "error", "table": "tool_status.tsv", "sample": key[0], "tool": key[1], "check": "status",
                                 "detail": f"a score exists for a run recorded as {state.get(key) or 'absent'}"})
    return findings


def check_leaderboard(rows):
    findings, groups = [], {}
    for row in rows:
        groups.setdefault((row.get("analysis_track", ""), row.get("task", "")), []).append(row)
    for (track, task), members in sorted(groups.items()):
        ranks = sorted(int(r["rank"]) for r in members if (r.get("rank") or "").isdigit())
        if ranks != list(range(1, len(members) + 1)):
            findings.append({"severity": "error", "table": "benchmark.leaderboard.tsv", "check": "rank",
                             "detail": f"{track}/{task}: ranks are {ranks}"})
        for row in members:
            score, low, high = (number(row.get(c)) for c in ("ranking_score", "ranking_ci_low", "ranking_ci_high"))
            if None not in (score, low, high) and not low - TOLERANCE <= score <= high + TOLERANCE:
                findings.append({"severity": "warning", "table": "benchmark.leaderboard.tsv", "tool": row.get("tool", ""),
                                 "check": "interval", "detail": f"{track}/{task}: score {score} outside interval {low} to {high}"})
    return findings


def genome_sizes(data_dir, samples):
    sizes = {}
    for sample in samples:
        rows = run_inputs.read_table(os.path.join(data_dir, sample, "truth.tsv")) if data_dir else []
        total = sum(number(r.get("length")) or 0 for r in rows)
        if total:
            sizes[sample] = total
    return sizes


CONTRACT_TABLES = ("scores.tsv", "tool_status.tsv", "benchmark.leaderboard.tsv", "benchmark.truth_provenance.tsv", "benchmark.decision.tsv")


def run_is_current(results_dir):
    """True when run_manifest.json says the run was scored with this scoring version (an older or unrecorded run is treated as older)."""
    import json
    import plasbench_common
    try:
        with open(os.path.join(results_dir, "run_manifest.json"), encoding="utf-8") as handle:
            return json.load(handle).get("scoring_version") == plasbench_common.SCORING_VERSION
    except (OSError, ValueError):
        return False


def check_contracts(results_dir, contracts=None, current=None):
    """Each contract table of the run against config/table_contracts.tsv (python/table_contracts.py)."""
    import table_contracts
    contracts = table_contracts.load() if contracts is None else contracts
    current = run_is_current(results_dir) if current is None else current
    findings = []
    for table in CONTRACT_TABLES:
        path = os.path.join(results_dir, table)
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            continue
        with open(path, encoding="utf-8-sig") as handle:
            header = handle.readline().rstrip("\r\n").split("\t")
        for severity, message in table_contracts.check_run(table, header, current, contracts):
            findings.append({"severity": severity, "table": table, "check": "column_contract", "detail": message})
    return findings


def check_manifest(results_dir, current=None):
    """run_manifest.json against config/manifest_contract.tsv (python/manifest_contract.py). A run with no manifest is not judged here."""
    import json
    import manifest_contract
    path = os.path.join(results_dir, "run_manifest.json")
    if not os.path.isfile(path):
        return []
    current = run_is_current(results_dir) if current is None else current
    try:
        with open(path, encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (OSError, ValueError) as exc:
        return [{"severity": "error" if current else "warning", "table": "run_manifest.json", "check": "manifest_contract", "detail": f"not readable: {exc}"}]
    return [{"severity": severity, "table": "run_manifest.json", "check": "manifest_contract", "detail": message} for severity, message in manifest_contract.check(manifest, current)]


def validate(results_dir, data_dir=None):
    scores = run_inputs.read_table(os.path.join(results_dir, "scores.tsv"))
    findings = check_scores(scores, genome_sizes(data_dir, sorted({r.get("sample", "") for r in scores})))
    findings += check_status(run_inputs.read_table(os.path.join(results_dir, "tool_status.tsv")), scores)
    findings += check_leaderboard(run_inputs.read_table(os.path.join(results_dir, "benchmark.leaderboard.tsv")))
    findings += check_contracts(results_dir)
    findings += check_manifest(results_dir)
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir")
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark")
    args = parser.parse_args(argv)
    findings = validate(args.results_dir, args.data_dir)
    prefix = args.out_prefix or os.path.join(args.results_dir, "benchmark")
    run_inputs.write_table(prefix + ".output_validation.tsv", FIELDS, findings)
    errors = sum(f["severity"] == "error" for f in findings)
    print(f"[validate_outputs] {errors} error(s), {len(findings) - errors} warning(s) -> {prefix}.output_validation.tsv")
    for finding in [f for f in findings if f["severity"] == "error"][:10]:
        print(f"  ERROR {finding.get('table')} {finding.get('sample', '')} {finding.get('tool', '')} {finding['check']}: {finding['detail']}")
    return 3 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
