#!/usr/bin/env python3
"""Does counting independence by plasmid lineage, not by study, change how wide the intervals are?

The registered resampling treats the isolates of one study as one cluster. Epidemic plasmid lineages
(for example an IncF backbone) run across studies, so isolates from different studies can share a
plasmid and are then not independent either. `plasbench analysis plasmid-lineage --sample-out` writes
lineage clusters; this compares, for each tool, the interval under the study clusters with the
interval under the lineage clusters, using the SAME interval method and the same scores. Reported:
the number of clusters each way, the mean, both intervals and the ratio of their widths. A ratio over
1 means the study clusters were optimistic about how independent the isolates are. Groups under
`--min-clusters` (default 5) clusters under either unit are `too_few_clusters` and carry no interval.
Where no lineage is named for a sample, it is its own cluster. Nothing here replaces the registered
interval: to use the lineage clusters in stage 6 itself, pass the same file to `aggregate_results.py
--cluster-file` (an opt-in, never the default). Descriptive. Standard library only.
"""
import argparse
import csv
import sys
from collections import defaultdict

import power_analysis as pa
from aggregate_results import read_cluster_override
from resampling import interval

FIELDS = ("track", "task", "metric", "tool", "samples", "study_clusters", "lineage_clusters", "mean", "study_low", "study_high", "lineage_low", "lineage_high",
          "width_ratio", "status")


def labels(samples, mapping):
    return [mapping.get(s, f"sample:{s}") for s in samples]


def compare(scores, study, lineage, min_clusters, iterations=1000):
    rows = []
    for (track, task, metric, tool), by_sample in sorted(scores.items()):
        samples = sorted(by_sample)
        values = [by_sample[s] for s in samples]
        sg, lg = labels(samples, study), labels(samples, lineage)
        ns, nl = len(set(sg)), len(set(lg))
        row = {"track": track, "task": task, "metric": metric, "tool": tool, "samples": len(samples), "study_clusters": ns, "lineage_clusters": nl,
               "mean": f"{sum(values) / len(values):.4f}" if values else "", "study_low": "", "study_high": "", "lineage_low": "", "lineage_high": "", "width_ratio": ""}
        if min(ns, nl) < min_clusters:
            row["status"] = "too_few_clusters"
        else:
            sl, sh = interval(values, sg, bounds=(0.0, 1.0), iterations=iterations)
            ll, lh = interval(values, lg, bounds=(0.0, 1.0), iterations=iterations)
            if None in (sl, sh, ll, lh):
                row["status"] = "interval_unavailable"
                rows.append(row)
                continue
            row.update(study_low=f"{sl:.4f}", study_high=f"{sh:.4f}", lineage_low=f"{ll:.4f}", lineage_high=f"{lh:.4f}")
            if sh > sl:
                row["width_ratio"] = f"{(lh - ll) / (sh - sl):.3f}"
            row["status"] = "exploratory"
        rows.append(row)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", required=True)
    ap.add_argument("--sample-sheet", required=True, help="the study clusters (bioproject / source_study)")
    ap.add_argument("--cluster-file", required=True, help="the lineage clusters: sample_id, source_study (plasmid-lineage --sample-out)")
    ap.add_argument("--metric", default="f1")
    ap.add_argument("--min-clusters", type=int, default=5)
    ap.add_argument("--iterations", type=int, default=1000)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    study = pa.read_clusters(args.sample_sheet)
    lineage = read_cluster_override(args.cluster_file)
    rows = compare(pa.read_scores(args.scores, args.metric), study, lineage, args.min_clusters, args.iterations)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}: {len(rows)} row(s)")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
