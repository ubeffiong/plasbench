#!/usr/bin/env python3
"""How much does a tool's score move between two arms of the same experiment?

One comparator for the two questions that have the same shape:

  digital-twin gap     arm A = real reads, arm B = reads simulated from the same isolate's own
                       truth: how far can the simulator be trusted, and which tools fall apart on
                       what it leaves out?
  database ablation    arm A = the tool with its native database, arm B = a frozen older release,
                       a taxon-balanced one or a deliberately novel one: how much of the score is
                       the algorithm and how much the database?

For every tool and (track, task) present in both `scores.tsv` files, per shared sample the gap is
metric(A) - metric(B). Gaps are averaged inside a study or BioProject first (the sample sheet's
bioproject or source_study), then the mean gap is reported with a percentile cluster bootstrap
interval (empty below 5 clusters, as everywhere else). A tool present in only one arm is listed as
`arm_missing`, never as a zero gap. The label of each arm is whatever --label-a and --label-b say;
the table makes no claim about which arm is "right". Descriptive; no score or rank changes.
Standard library only.
"""
import argparse
import csv
import os
import statistics
import sys
from collections import defaultdict

from power_analysis import read_scores, read_clusters
from resampling import bootstrap_ci

FIELDS = ("analysis_track", "task", "metric", "tool", "label_a", "label_b", "paired_samples", "clusters", "mean_a", "mean_b",
          "mean_gap", "ci_low", "ci_high", "largest_gap_sample", "status")


def fmt(value):
    return "" if value is None else f"{value:.6f}"


def compare(values_a, values_b, clusters, label_a, label_b, min_clusters=5):
    rows = []
    for key in sorted(set(values_a) | set(values_b)):
        track, task, metric, tool = key
        row = {"analysis_track": track, "task": task, "metric": metric, "tool": tool, "label_a": label_a, "label_b": label_b}
        a, b = values_a.get(key), values_b.get(key)
        if not a or not b:
            row.update({"paired_samples": 0, "clusters": 0, "status": "arm_missing"})
            rows.append(row)
            continue
        shared = sorted(set(a) & set(b))
        if not shared:
            row.update({"paired_samples": 0, "clusters": 0, "status": "no_shared_samples"})
            rows.append(row)
            continue
        groups = defaultdict(list)
        for sample in shared:
            groups[clusters.get(sample, f"sample:{sample}")].append(a[sample] - b[sample])
        cluster_means = [statistics.mean(v) for _, v in sorted(groups.items())]
        mean_gap = statistics.mean(cluster_means)
        low, high = (None, None)
        if len(cluster_means) >= min_clusters:
            low, high = bootstrap_ci(cluster_means, 1000, list(range(len(cluster_means))))
        row.update({"paired_samples": len(shared), "clusters": len(cluster_means),
                    "mean_a": fmt(statistics.mean(a[s] for s in shared)), "mean_b": fmt(statistics.mean(b[s] for s in shared)),
                    "mean_gap": fmt(mean_gap), "ci_low": fmt(low), "ci_high": fmt(high),
                    "largest_gap_sample": max(shared, key=lambda s: abs(a[s] - b[s])),
                    "status": "too_few_clusters" if len(cluster_means) < min_clusters else "exploratory"})
        rows.append(row)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores-a", required=True, help="scores.tsv of arm A (e.g. real reads, or the native database).")
    ap.add_argument("--scores-b", required=True, help="scores.tsv of arm B (e.g. twin reads, or the older database).")
    ap.add_argument("--label-a", default="A")
    ap.add_argument("--label-b", default="B")
    ap.add_argument("--sample-sheet", help="for the bioproject / source_study clusters")
    ap.add_argument("--metric", default="f1")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    clusters = read_clusters(args.sample_sheet)
    rows = compare(read_scores(args.scores_a, args.metric), read_scores(args.scores_b, args.metric), clusters, args.label_a, args.label_b)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
