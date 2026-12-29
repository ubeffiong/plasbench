#!/usr/bin/env python3
"""How much of the gap between a trivial rule and a perfect score does each tool close?

A bare F1 of 0.8 means little when a rule that calls every short contig a plasmid already scores
0.7. For every tool and (track, task, metric) group that also has `baseline_*` rows in the same
`scores.tsv` (written by `trivial_baseline.py` and scored like any tool), per sample

    skill = (tool - best_baseline) / (1 - best_baseline)

where best_baseline is the highest score any baseline reached ON THAT SAMPLE. 0 means the tool is
no better than the best trivial rule, 1 means perfect, below 0 means worse than a rule that uses
no plasmid knowledge. A sample whose best baseline is already 1 has no room to show skill and is
counted (`no_headroom`), not scored. Skills are averaged inside a study or BioProject first, then
reported with a percentile cluster bootstrap interval (empty below 5 clusters); the share of
samples on which the tool is above the best baseline is reported beside it. Baselines themselves
are reference rows: they get no skill row. A group with no baseline is listed `no_baseline`, never
as a skill of zero. Descriptive; it changes no score or rank. Standard library only.
"""
import argparse
import csv
import statistics
import sys
from collections import defaultdict

from power_analysis import read_scores, read_clusters
from resampling import bootstrap_ci

FIELDS = ("analysis_track", "task", "metric", "tool", "baselines", "paired_samples", "no_headroom", "clusters", "mean_tool", "mean_best_baseline",
          "mean_skill", "ci_low", "ci_high", "share_above_baseline", "status")
BASELINE_PREFIX = "baseline_"


def fmt(value):
    return "" if value is None else f"{value:.6f}"


def skill_rows(values, clusters, min_clusters=5):
    groups = defaultdict(dict)
    for (track, task, metric, tool), per_sample in values.items():
        groups[(track, task, metric)][tool] = per_sample
    rows = []
    for (track, task, metric), tools in sorted(groups.items()):
        baselines = {t: v for t, v in tools.items() if t.startswith(BASELINE_PREFIX)}
        for tool, per_sample in sorted(tools.items()):
            if tool.startswith(BASELINE_PREFIX):
                continue
            row = {"analysis_track": track, "task": task, "metric": metric, "tool": tool, "baselines": ",".join(sorted(baselines))}
            if not baselines:
                row.update({"paired_samples": 0, "no_headroom": 0, "clusters": 0, "status": "no_baseline"})
                rows.append(row)
                continue
            shared = sorted(s for s in per_sample if any(s in b for b in baselines.values()))
            skills, tool_scores, best_scores, no_headroom, above = defaultdict(list), [], [], 0, 0
            for sample in shared:
                best = max(b[sample] for b in baselines.values() if sample in b)
                if best >= 1.0:
                    no_headroom += 1
                    continue
                skills[clusters.get(sample, f"sample:{sample}")].append((per_sample[sample] - best) / (1.0 - best))
                tool_scores.append(per_sample[sample])
                best_scores.append(best)
                above += per_sample[sample] > best
            if not tool_scores:
                row.update({"paired_samples": 0, "no_headroom": no_headroom, "clusters": 0, "status": "no_headroom" if shared else "no_shared_samples"})
                rows.append(row)
                continue
            means = [statistics.mean(v) for _, v in sorted(skills.items())]
            low, high = bootstrap_ci(means, 1000, list(range(len(means)))) if len(means) >= min_clusters else (None, None)
            row.update({"paired_samples": len(tool_scores), "no_headroom": no_headroom, "clusters": len(means), "mean_tool": fmt(statistics.mean(tool_scores)),
                        "mean_best_baseline": fmt(statistics.mean(best_scores)), "mean_skill": fmt(statistics.mean(means)), "ci_low": fmt(low), "ci_high": fmt(high),
                        "share_above_baseline": fmt(above / len(tool_scores)), "status": "too_few_clusters" if len(means) < min_clusters else "exploratory"})
            rows.append(row)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", required=True, help="scores.tsv that holds the tools and the baseline_* rows.")
    ap.add_argument("--sample-sheet", help="for the bioproject / source_study clusters")
    ap.add_argument("--metric", default="f1")
    ap.add_argument("--min-clusters", type=int, default=5)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    rows = skill_rows(read_scores(args.scores, args.metric), read_clusters(args.sample_sheet), args.min_clusters)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
