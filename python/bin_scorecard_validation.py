#!/usr/bin/env python3
"""
bin_scorecard_validation.py -- does each rule of the per-bin check (bin_scorecard.py) separate bad bins from good ones, on isolates that have a reference?

The thresholds of config/bin_scorecard_rules.tsv are starting values. This is the test that says how each one behaves. For every predicted bin of an isolate with a reference the
truth side is read from the alignments the benchmark already made (the bin's own bases on each truth sequence, as bin_quality.py does):

  contaminated   at least truth_contaminated_share of the bin's aligned bases are chromosome
  merged         the second-largest truth plasmid holds at least truth_merged_share of the bin's aligned bases (two plasmids in one bin)
  clean          neither; a bin that aligns to nothing is left out (spurious: there is no truth to compare)

Each rule is then a prediction of one outcome, and the table gives the 2x2 counts, sensitivity, specificity and positive predictive value, by plasmid size band, with an interval
resampled over isolates (whole isolates are drawn, so bins of one isolate do not look independent). Fewer than resampling.MIN_CLUSTERS_CI isolates give "too_few" and no interval.

Circularity guard: the evidence-based truth labels use replicon and MOB-typing calls (truth_labels.tsv, evidence_status evaluated). A replicon or mobility rule validated against
truth that those same markers labelled would agree with itself, so those rules are validated only on isolates whose truth was not labelled by markers, and every row says how many
isolates that was. The depth and contamination rules do not use that evidence and are validated on every isolate.

What if the flagged bins were left out? benchmark.bin_scorecard_whatif.tsv gives, per isolate and tool and pooled over isolates, the precision and recall of the tool's bins with and
without the bins the check flagged (review or suspect, and suspect only). The figures are APPROXIMATE and are not the scorer's lw_bin_f1: a bin is credited to the truth plasmid it
overlaps most (no one-to-one match), precision is those bases over every base of the bin that aligns to the truth, recall is the best bin's bases on each plasmid over the plasmid's length.
They show what a user would gain and lose by dropping flagged bins; no headline score is touched.

Descriptive: nothing here changes a threshold, a score or a rank. Output: benchmark.bin_scorecard_validation.tsv, benchmark.bin_scorecard_whatif.tsv and, per bin, benchmark.bin_truth_outcomes.tsv.

  bin_scorecard_validation.py --scorecard results/benchmark.bin_scorecard.tsv --results-dir results --data-dir data --out-prefix results/benchmark
"""
import argparse
import csv
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_quality  # noqa: E402
import bin_scorecard  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import read_tsv_rows, size_band  # noqa: E402
from resampling import MIN_CLUSTERS_CI  # noqa: E402

WHATIF_FIELDS = ["sample", "tool", "filter", "bins", "bins_removed", "aligned_bp_removed", "precision_before", "recall_before", "f1_before", "precision_after", "recall_after",
                 "f1_after", "note"]
FILTERS = {"suspect": ("suspect",), "review_or_suspect": ("review", "suspect")}
OUTCOME_FIELDS = ["sample", "tool", "bin_id", "length_bp", "size_band", "aligned_bp", "chromosome_share", "second_plasmid_share", "outcome", "marker_labelled_truth"]
FIELDS = ["rule", "predicts", "size_band", "isolates", "bins", "tp", "fp", "fn", "tn", "sensitivity", "sensitivity_low", "sensitivity_high", "specificity", "specificity_low",
          "specificity_high", "ppv", "ppv_low", "ppv_high", "truth", "note"]
# rule name -> (column of bin_scorecard.tsv, statuses that count as "the rule fired", outcome it predicts, whether it reads marker evidence)
RULES = {
    "replicon:fail": ("replicon_status", ("fail",), "merged", True),
    "replicon:flag_or_fail": ("replicon_status", ("flag", "fail"), "merged", True),
    "contamination:flag_or_fail": ("contamination_status", ("flag", "fail"), "contaminated", False),
    "contamination:fail": ("contamination_status", ("fail",), "contaminated", False),
    "depth:fail": ("depth_status", ("fail",), "merged", False),
    "structure:flag": ("structure_status", ("flag",), "merged", False),
    "mobility:flag": ("mobility_status", ("flag",), "contaminated", True),
    "summary:review_or_suspect": ("summary", ("review", "suspect"), "any", True),
    "summary:suspect": ("summary", ("suspect",), "any", True),
}


def marker_labelled(data_dir, sample):
    """True when the sample's truth was labelled with replicon or MOB-typing evidence (truth_labels.tsv has evidence_status evaluated)."""
    path = Path(data_dir) / sample / "truth_labels.tsv"
    if not path.is_file():
        return False
    return any(r.get("evidence_status") == "evaluated" for r in read_tsv_rows(path, comments=False, missing=list))


def truth_outcomes(plasmids, chromosomes, mapped_on, bins, contaminated, merged):
    """{bin: (aligned bp, chromosome share, second plasmid share, outcome)}; outcome is contaminated, merged, both, clean or None (aligns to nothing)."""
    out = {}
    for bin_id in bins:
        on = {t: bp for (b, t), bp in mapped_on.items() if b == bin_id}
        total = sum(on.values())
        if not total:
            out[bin_id] = (0, "", "", None)
            continue
        chromosome = sum(bp for t, bp in on.items() if t in chromosomes) / total
        parts = sorted((bp for t, bp in on.items() if t in plasmids), reverse=True)
        second = parts[1] / total if len(parts) > 1 else 0.0
        kinds = [k for k, hit in (("contaminated", chromosome >= contaminated), ("merged", second >= merged)) if hit]
        out[bin_id] = (total, chromosome, second, "both" if len(kinds) == 2 else kinds[0] if kinds else "clean")
    return out


def _paths(results_dir, data_dir, sample, tool):
    data, results = Path(data_dir) / sample, Path(results_dir) / sample
    truth = data / "truth.scored.tsv"
    truth = truth if truth.is_file() else data / "truth.tsv"
    return truth, results / f"{tool}.pred_vs_ref.paf", results / f"pred_{tool}.bins.tsv"


def collect(scorecard, results_dir, data_dir, rules):
    """(outcome rows, joined rows, bases). joined: {"sample", "tool", "bin_id", "row": scorecard row, "outcome", "band", "marker": bool}.
    bases: {(sample, tool): (plasmids, mapped_on, {bin: summary})} for the what-if table."""
    outcomes, joined, seen, bases = [], [], defaultdict(list), {}
    for row in scorecard:
        seen[(row["sample"], row["tool"])].append(row)
    for (sample, tool), rows in sorted(seen.items()):
        truth, paf, bins_path = _paths(results_dir, data_dir, sample, tool)
        if not (truth.is_file() and paf.is_file() and bins_path.is_file()):
            continue
        try:
            plasmids, chromosomes = bin_quality.read_truth(str(truth))
            membership = bin_quality.read_bins(str(bins_path))
            _, _, mapped_on = bin_quality.read_alignments(str(paf), membership, plasmids, chromosomes, int(os.environ.get("MIN_ALIGNMENT_LENGTH", 200)),
                                                          float(os.environ.get("MIN_ALIGNMENT_IDENTITY", 0.90)), int(os.environ.get("MIN_ALIGNMENT_MAPQ", 20)),
                                                          float(os.environ.get("MIN_ALIGNMENT_QUERY_COVERAGE", 0.20)))
        except (OSError, ValueError, KeyError):
            continue
        found = truth_outcomes(plasmids, chromosomes, mapped_on, sorted({r["bin_id"] for r in rows}), rules["truth_contaminated_share"], rules["truth_merged_share"])
        bases[(sample, tool)] = (plasmids, mapped_on, {r["bin_id"]: r.get("summary", "") for r in rows})
        marker = marker_labelled(data_dir, sample)
        for r in rows:
            total, chromosome, second, outcome = found.get(r["bin_id"], (0, "", "", None))
            length = int(r["length_bp"] or 0)
            band = size_band(length) if length else ""
            outcomes.append({"sample": sample, "tool": tool, "bin_id": r["bin_id"], "length_bp": length, "size_band": band, "aligned_bp": total,
                             "chromosome_share": bin_scorecard._num(chromosome), "second_plasmid_share": bin_scorecard._num(second), "outcome": outcome or "no_truth",
                             "marker_labelled_truth": "yes" if marker else "no"})
            if outcome:
                joined.append({"sample": sample, "tool": tool, "bin_id": r["bin_id"], "row": r, "outcome": outcome, "band": band, "marker": marker})
    return outcomes, joined, bases


def credited(plasmids, mapped_on, bins):
    """(correct bp, aligned bp, {plasmid: best bin's bp on it}) for the given bins: each bin is credited to the truth plasmid it overlaps most."""
    correct = aligned = 0
    best = defaultdict(int)
    by_bin = defaultdict(dict)
    for (bin_id, target), bp in mapped_on.items():
        if bin_id in bins:
            by_bin[bin_id][target] = bp
    for bin_id in sorted(by_bin):
        on = by_bin[bin_id]
        aligned += sum(on.values())
        on_plasmid = {t: bp for t, bp in on.items() if t in plasmids}
        if on_plasmid:
            top = max(sorted(on_plasmid), key=lambda t: on_plasmid[t])
            correct += on_plasmid[top]
        for t, bp in on_plasmid.items():
            best[t] = max(best[t], min(bp, plasmids[t]))
    return correct, aligned, best


def pr(correct, aligned, best, plasmid_total):
    precision = ratio(correct, aligned)
    recall = ratio(sum(best.values()), plasmid_total)
    f1 = None if precision is None or recall is None or precision + recall == 0 else 2 * precision * recall / (precision + recall)
    return precision, recall, f1


def whatif(bases):
    """Rows of WHATIF_FIELDS: per (sample, tool) and pooled over the isolates of a tool (sample "ALL"), for each filter."""
    rows, pooled = [], defaultdict(lambda: defaultdict(list))
    for (sample, tool), (plasmids, mapped_on, summary) in sorted(bases.items()):
        every = set(summary)
        total = sum(plasmids.values())
        before = credited(plasmids, mapped_on, every)
        for name, statuses in FILTERS.items():
            kept = {b for b, s in summary.items() if s not in statuses}
            after = credited(plasmids, mapped_on, kept)
            pb, rb, fb = pr(*before, total)
            pa, ra, fa = pr(*after, total)
            rows.append({"sample": sample, "tool": tool, "filter": name, "bins": len(every), "bins_removed": len(every) - len(kept), "aligned_bp_removed": before[1] - after[1],
                         "precision_before": bin_scorecard._num(pb), "recall_before": bin_scorecard._num(rb), "f1_before": bin_scorecard._num(fb),
                         "precision_after": bin_scorecard._num(pa), "recall_after": bin_scorecard._num(ra), "f1_after": bin_scorecard._num(fa),
                         "note": "approximate; not the scorer's lw_bin_f1"})
            pooled[(tool, name)]["items"].append((before, after, total, len(every), len(every) - len(kept)))
    for (tool, name), data in sorted(pooled.items()):
        items = data["items"]
        b_correct, b_aligned = sum(i[0][0] for i in items), sum(i[0][1] for i in items)
        a_correct, a_aligned = sum(i[1][0] for i in items), sum(i[1][1] for i in items)
        total = sum(i[2] for i in items)
        pb, rb, fb = pr(b_correct, b_aligned, {k: v for k, v in enumerate(v for i in items for v in i[0][2].values())}, total)
        pa, ra, fa = pr(a_correct, a_aligned, {k: v for k, v in enumerate(v for i in items for v in i[1][2].values())}, total)
        rows.append({"sample": "ALL", "tool": tool, "filter": name, "bins": sum(i[3] for i in items), "bins_removed": sum(i[4] for i in items), "aligned_bp_removed": b_aligned - a_aligned,
                     "precision_before": bin_scorecard._num(pb), "recall_before": bin_scorecard._num(rb), "f1_before": bin_scorecard._num(fb),
                     "precision_after": bin_scorecard._num(pa), "recall_after": bin_scorecard._num(ra), "f1_after": bin_scorecard._num(fa),
                     "note": f"approximate; pooled over {len(items)} isolates (bases summed, not averaged); not the scorer's lw_bin_f1"})
    return rows


def counts(items, column, fired, predicts):
    """2x2 counts of one rule over joined items. A bin whose rule status is not_measured (or blank) is left out: it made no prediction."""
    tp = fp = fn = tn = 0
    for item in items:
        status = item["row"].get(column, "")
        if status in ("", "not_measured", "not_assessed"):
            continue
        positive = item["outcome"] in ("contaminated", "merged", "both") if predicts == "any" else item["outcome"] in (predicts, "both")
        called = status in fired
        tp += called and positive
        fp += called and not positive
        fn += (not called) and positive
        tn += (not called) and not positive
    return tp, fp, fn, tn


def ratio(n, d):
    return n / d if d else None


def interval(items_by_isolate, column, fired, predicts, which, seed=20261229, iterations=1000):
    """Percentile interval of a rate (sensitivity, specificity or ppv), resampling whole isolates; None below MIN_CLUSTERS_CI isolates or when undefined."""
    isolates = [v for v in items_by_isolate.values() if v]
    if len(isolates) < MIN_CLUSTERS_CI:
        return None, None
    rng, values = random.Random(seed), []
    per = [counts(v, column, fired, predicts) for v in isolates]
    for _ in range(iterations):
        tp = fp = fn = tn = 0
        for c in rng.choices(per, k=len(per)):
            tp, fp, fn, tn = tp + c[0], fp + c[1], fn + c[2], tn + c[3]
        value = ratio(tp, tp + fn) if which == "sensitivity" else ratio(tn, tn + fp) if which == "specificity" else ratio(tp, tp + fp)
        if value is not None:
            values.append(value)
    if len(values) < iterations // 2:
        return None, None
    values.sort()
    return values[int(0.025 * len(values))], values[int(0.975 * len(values)) - 1]


def validate(joined):
    rows = []
    bands = ["all"] + sorted({j["band"] for j in joined if j["band"]})
    for rule, (column, fired, predicts, uses_markers) in RULES.items():
        pool = [j for j in joined if not (uses_markers and j["marker"])]
        note = ("only isolates whose truth was not labelled by replicon or MOB-typing evidence (the rule reads the same markers)" if uses_markers else "all isolates with a reference")
        for band in bands:
            items = [j for j in pool if band == "all" or j["band"] == band]
            tp, fp, fn, tn = counts(items, column, fired, predicts)
            by_isolate = defaultdict(list)
            for j in items:
                by_isolate[j["sample"]].append(j)
            row = {"rule": rule, "predicts": predicts, "size_band": band, "isolates": len({j["sample"] for j in items if counts([j], column, fired, predicts) != (0, 0, 0, 0)}),
                   "bins": tp + fp + fn + tn, "tp": tp, "fp": fp, "fn": fn, "tn": tn, "truth": "marker_independent" if uses_markers else "any", "note": note}
            for which, value in (("sensitivity", ratio(tp, tp + fn)), ("specificity", ratio(tn, tn + fp)), ("ppv", ratio(tp, tp + fp))):
                low, high = interval(by_isolate, column, fired, predicts, which)
                row[which], row[which + "_low"], row[which + "_high"] = (bin_scorecard._num(x) for x in (value, low, high))
            if row["isolates"] < MIN_CLUSTERS_CI:
                row["note"] += f"; too_few isolates for an interval (fewer than {MIN_CLUSTERS_CI})"
            rows.append(row)
    return rows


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
    outcomes, joined, bases = collect(scorecard, args.results_dir, args.data_dir, rules)
    rows = validate(joined)
    write_tsv(args.out_prefix + ".bin_truth_outcomes.tsv", OUTCOME_FIELDS, outcomes)
    write_tsv(args.out_prefix + ".bin_scorecard_validation.tsv", FIELDS, rows)
    write_tsv(args.out_prefix + ".bin_scorecard_whatif.tsv", WHATIF_FIELDS, whatif(bases))
    print(f"{len(outcomes)} bins joined to a truth outcome ({len(joined)} with truth), {len(rows)} validation rows -> {args.out_prefix}.bin_scorecard_validation.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
