#!/usr/bin/env python3
"""Are two tools different enough to matter, equivalent, or is the cohort unable to say?

A rank of 1 against 2 hides a difference of 0.001. This asks, for every pair of tools in one analysis track, whether the paired
difference in a metric is beyond a practical margin (default 0.05, the smallest difference the project treats as mattering; see
docs/decisions/2026-12-28-inferential-claims.md), inside it, or unresolved. Differences are averaged within each independent cluster
(shared BioProject or study) first, as power_analysis.py does, so the clusters are the observations; the interval is the Student t
interval of their mean at --alpha.

  equivalent       the whole interval lies within +/- margin: declare a tie, not a rank
  a_better         the whole interval lies above +margin (b_better: below -margin)
  a_ahead          the interval is above 0 but reaches into the margin: A is ahead, perhaps by less than matters (b_ahead)
  undecided        the interval includes 0 and reaches beyond the margin: the cohort cannot say
  too_few_clusters fewer than --min-clusters independent clusters (default 5): no interval is given

Columns also give the win, tie and loss count over clusters (a cluster is a win when its mean difference exceeds the margin), and the
mean difference over isolates (micro) beside the mean over clusters (macro); `aggregation_disagrees` is yes when they point in different
directions, which means a few isolate-rich studies are deciding the isolate-level answer.

Exploratory and descriptive: it is not a registered comparison and no verdict here is an inferential claim. It never changes a score or a rank.
Standard library only.
"""
import argparse
import csv
import math
import os
import statistics
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import power_analysis as pa  # noqa: E402

FIELDS = ("analysis_track", "task", "metric", "tool_a", "tool_b", "paired_samples", "clusters", "mean_difference_isolates",
          "mean_difference_clusters", "aggregation_disagrees", "ci_lo", "ci_hi", "margin", "wins", "ties", "losses", "declared_tie",
          "verdict", "status")


def verdict_of(lo, hi, margin):
    if lo >= -margin and hi <= margin:
        return "equivalent"
    if lo > margin:
        return "a_better"
    if hi < -margin:
        return "b_better"
    if lo > 0:
        return "a_ahead"
    if hi < 0:
        return "b_ahead"
    return "undecided"


def compare(values, clusters, margin, alpha, min_clusters):
    by_group = defaultdict(list)
    for (track, task, metric, tool) in values:
        by_group[(track, task, metric)].append(tool)
    rows = []
    for (track, task, metric), tools in sorted(by_group.items()):
        tools = sorted(tools)
        for i, a in enumerate(tools):
            for b in tools[i + 1:]:
                va, vb = values[(track, task, metric, a)], values[(track, task, metric, b)]
                shared = sorted(set(va) & set(vb))
                if not shared:
                    continue
                groups = defaultdict(list)
                for s in shared:
                    groups[clusters.get(s, f"sample:{s}")].append(va[s] - vb[s])
                means = [statistics.mean(v) for v in groups.values()]
                micro = statistics.mean(va[s] - vb[s] for s in shared)
                macro = statistics.mean(means)
                row = {"analysis_track": track, "task": task, "metric": metric, "tool_a": a, "tool_b": b,
                       "paired_samples": len(shared), "clusters": len(means), "mean_difference_isolates": f"{micro:.4f}",
                       "mean_difference_clusters": f"{macro:.4f}",
                       "aggregation_disagrees": "yes" if micro * macro < 0 else "no", "margin": margin,
                       "wins": sum(m > margin for m in means), "ties": sum(abs(m) <= margin for m in means),
                       "losses": sum(m < -margin for m in means), "ci_lo": "", "ci_hi": "", "declared_tie": "no", "verdict": ""}
                if len(means) < min_clusters:
                    row["status"] = "too_few_clusters"
                else:
                    se = statistics.stdev(means) / math.sqrt(len(means))
                    half = pa.t_quantile(1 - alpha / 2, len(means) - 1) * se
                    lo, hi = macro - half, macro + half
                    row["ci_lo"], row["ci_hi"] = f"{lo:.4f}", f"{hi:.4f}"
                    row["verdict"] = verdict_of(lo, hi, margin)
                    row["declared_tie"] = "yes" if row["verdict"] == "equivalent" else "no"
                    row["status"] = "exploratory"
                rows.append(row)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", required=True)
    ap.add_argument("--sample-sheet", help="for the bioproject / source_study clusters")
    ap.add_argument("--metric", default="f1")
    ap.add_argument("--margin", type=float, default=0.05, help="the smallest difference that matters (default 0.05)")
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--min-clusters", type=int, default=5)
    ap.add_argument("--out", default="benchmark.rank_equivalence.tsv")
    args = ap.parse_args(argv)
    if args.margin <= 0:
        ap.error("--margin must be positive")
    rows = compare(pa.read_scores(args.scores, args.metric), pa.read_clusters(args.sample_sheet), args.margin, args.alpha, args.min_clusters)
    if not rows:
        print("no pair of tools shares a scored isolate; nothing written", file=sys.stderr)
        return 1
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(FIELDS), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    ties = sum(r["declared_tie"] == "yes" for r in rows)
    print(f"{len(rows)} pairs, {ties} declared ties, {sum(r['status'] == 'too_few_clusters' for r in rows)} with too few clusters")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
