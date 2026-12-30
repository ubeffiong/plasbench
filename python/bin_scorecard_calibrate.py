#!/usr/bin/env python3
"""
bin_scorecard_calibrate.py -- how would each numeric threshold of the per-bin check behave at other values, on isolates that have a reference? (a proposal, never applied)

The thresholds in config/bin_scorecard_rules.tsv are the maintainer's checklist numbers, not fitted. bin_scorecard_validation.py says how they behave AT those values. This sweeps each
numeric threshold over the values the cohort actually produced and reports, for every candidate value, the 2x2 counts against the truth outcome the rule is meant to predict, the
sensitivity and specificity with intervals resampled over isolates, and Youden's J (sensitivity + specificity - 1). It reuses the validation module's truth join and counting, so the
two cannot disagree about what a bin's outcome is.

  parameter           bin column it thresholds       outcome it should predict
  discordant_flag     discordant_share               merged   (or both)
  low_window_flag     low_window_share               any problem (merged, contaminated, both)
  bimodal_ratio       depth_split_ratio              merged
  kmer_collapsed_flag kmer_collapsed_fraction        any problem
  kmer_excess_flag    kmer_excess_fraction           any problem
  fail_distinct_hits  core_marker_hits               contaminated

A threshold is "fired" when the bin's value is at least the candidate. A bin without a value for the column made no prediction and is left out.

What it will not do: write the rules table. The output is a PROPOSAL table with the current value, the candidate with the best J, and the evidence behind both. A suggestion is made only
when there are at least MIN_ISOLATES isolates with a measured value and at least MIN_EACH bins of each class (problem and clean); otherwise the row says why not ("too_few"). Even then
the maintainer reads the curve and edits the rules table by hand, because J weighs a missed chimera and a false alarm equally, and that is a judgment about the user's cost, not a fact. Fitting
and judging on the same isolates also flatters the result: the proposal says how many isolates it used, and a proposal should be checked on isolates it was not fitted on.

Output: benchmark.bin_scorecard_calibration.tsv (the curve) and benchmark.bin_scorecard_calibration_proposal.tsv (one row per threshold).

  bin_scorecard_calibrate.py --scorecard results/benchmark.bin_scorecard.tsv --results-dir results --data-dir data --out-prefix results/benchmark
"""
import argparse
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_scorecard  # noqa: E402
import bin_scorecard_validation as validation  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import read_tsv_rows, sha256  # noqa: E402
MIN_CLUSTERS_CI = validation.MIN_CLUSTERS_CI

# parameter -> (bin_scorecard.tsv column, outcome predicted)
SWEEPS = {
    "discordant_flag": ("discordant_share", "merged"),
    "low_window_flag": ("low_window_share", "any"),
    "bimodal_ratio": ("depth_split_ratio", "merged"),
    "kmer_collapsed_flag": ("kmer_collapsed_fraction", "any"),
    "kmer_excess_flag": ("kmer_excess_fraction", "any"),
    "fail_distinct_hits": ("core_marker_hits", "contaminated"),
}
MAX_CANDIDATES = 25
MIN_ISOLATES = MIN_CLUSTERS_CI
MIN_EACH = 10
CURVE_FIELDS = ["parameter", "column", "predicts", "candidate", "is_current", "isolates", "bins", "tp", "fp", "fn", "tn", "sensitivity", "sensitivity_low", "sensitivity_high",
                "specificity", "specificity_low", "specificity_high", "youden_j"]
PROPOSAL_FIELDS = ["parameter", "column", "predicts", "current", "current_j", "suggested", "suggested_j", "isolates", "problem_bins", "clean_bins", "status", "note"]


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def candidates(values, current, limit=MAX_CANDIDATES):
    """The distinct observed values, thinned to at most `limit` evenly spaced ranks, plus the current threshold, ascending."""
    distinct = sorted(set(values))
    if len(distinct) > limit:
        distinct = [distinct[round(i * (len(distinct) - 1) / (limit - 1))] for i in range(limit)]
    return sorted(set(distinct) | {current})


def derive(joined, column, value):
    """Joined items with a derived status column: 'fired' at or above `value`, 'quiet' below, blank (no prediction) when the bin has no value."""
    out = []
    for item in joined:
        v = number(item["row"].get(column))
        out.append({**item, "row": {**item["row"], "_t": "" if v is None else ("fired" if v >= value else "quiet")}})
    return out


def j_of(sens, spec):
    return None if sens is None or spec is None else sens + spec - 1


def calibrate(joined, rules):
    """(curve rows, proposal rows) for every sweep."""
    curve, proposals = [], []
    for parameter, (column, predicts) in SWEEPS.items():
        current = rules.get(parameter)
        measured = [j for j in joined if number(j["row"].get(column)) is not None]
        grid = candidates([number(j["row"][column]) for j in measured], current) if measured and current is not None else []
        scored = []
        for value in grid:
            items = derive(measured, column, value)
            tp, fp, fn, tn = validation.counts(items, "_t", ("fired",), predicts)
            by_isolate = defaultdict(list)
            for item in items:
                by_isolate[item["sample"]].append(item)
            sens, spec = validation.ratio(tp, tp + fn), validation.ratio(tn, tn + fp)
            row = {"parameter": parameter, "column": column, "predicts": predicts, "candidate": bin_scorecard._num(float(value)), "is_current": "yes" if value == current else "",
                   "isolates": len(by_isolate), "bins": tp + fp + fn + tn, "tp": tp, "fp": fp, "fn": fn, "tn": tn}
            for which, v in (("sensitivity", sens), ("specificity", spec)):
                low, high = validation.interval(by_isolate, "_t", ("fired",), predicts, which)
                row[which], row[which + "_low"], row[which + "_high"] = (bin_scorecard._num(x) for x in (v, low, high))
            row["youden_j"] = bin_scorecard._num(j_of(sens, spec))
            curve.append(row)
            scored.append((value, tp + fn, fp + tn, j_of(sens, spec), len(by_isolate)))
        proposals.append(propose(parameter, column, predicts, current, scored))
    return curve, proposals


def propose(parameter, column, predicts, current, scored):
    base = {"parameter": parameter, "column": column, "predicts": predicts, "current": "" if current is None else bin_scorecard._num(float(current)), "current_j": "",
            "suggested": "", "suggested_j": "", "isolates": "", "problem_bins": "", "clean_bins": ""}
    if not scored:
        return {**base, "status": "no_data", "note": f"no bin has a value for {column} (the step that writes it did not run, or no isolate has a reference)"}
    at_current = next((s for s in scored if s[0] == current), None)
    positives, negatives, isolates = (at_current[1], at_current[2], at_current[4]) if at_current else (0, 0, 0)
    base.update(isolates=isolates, problem_bins=positives, clean_bins=negatives, current_j=bin_scorecard._num(at_current[3]) if at_current and at_current[3] is not None else "")
    if isolates < MIN_ISOLATES or positives < MIN_EACH or negatives < MIN_EACH:
        return {**base, "status": "too_few", "note": f"needs at least {MIN_ISOLATES} isolates and {MIN_EACH} problem and {MIN_EACH} clean bins with a value; no value is suggested"}
    best = max((s for s in scored if s[3] is not None), key=lambda s: (s[3], -abs(s[0] - current)), default=None)
    if best is None:
        return {**base, "status": "undefined", "note": "sensitivity or specificity is undefined at every candidate"}
    note = ("PROPOSAL ONLY: the rules table is not changed. J weighs a missed problem and a false alarm equally; the cohort that suggested it also judged it, so check it on other isolates. "
            + ("The current value is already the best." if best[0] == current else ""))
    return {**base, "suggested": bin_scorecard._num(float(best[0])), "suggested_j": bin_scorecard._num(best[3]), "status": "proposal_only", "note": note}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scorecard", required=True, help="benchmark.bin_scorecard.tsv")
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--rules", default=str(bin_scorecard.RULES_PATH))
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    rules = bin_scorecard.load_rules(args.rules)
    scorecard = read_tsv_rows(args.scorecard, comments=False, missing=list)
    _, joined, _ = validation.collect(scorecard, args.results_dir, args.data_dir, rules)
    curve, proposals = calibrate(joined, rules)
    write_tsv(args.out_prefix + ".bin_scorecard_calibration.tsv", CURVE_FIELDS, curve)
    write_tsv(args.out_prefix + ".bin_scorecard_calibration_proposal.tsv", PROPOSAL_FIELDS, proposals)
    states = defaultdict(int)
    for p in proposals:
        states[p["status"]] += 1
    print(f"{len(joined)} bins with a truth outcome; " + ", ".join(f"{n} {s}" for s, n in sorted(states.items())) + f" (rules sha256 {sha256(args.rules)[:12]}) -> {args.out_prefix}.bin_scorecard_calibration_proposal.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
