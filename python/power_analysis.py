#!/usr/bin/env python3
"""How large a difference between two tools can this cohort actually detect?

A leaderboard says tool A scored 0.04 higher than tool B. Whether that is distinguishable
from noise depends on how many independent isolates there are and how much the paired
differences vary. This script answers the planning question directly, per pair of tools in
the same analysis track:

  minimum detectable difference (MDD)   the smallest true mean paired difference the cohort
                                        would detect with the chosen power and significance
  isolates needed for a target          how many independent clusters would be needed to
                                        detect --target-difference (default 0.05)

Method (normal approximation, paired): for each shared sample the paired difference
d = metric(A) - metric(B) is computed; samples from one cluster (shared BioProject or study)
are not independent, so differences are averaged within a cluster first and the cluster means
are the observations. With m clusters and standard deviation sd of those means,
    MDD = (t(1 - alpha/2, m-1) + t(power, m-1)) * sd / sqrt(m)
    m_needed = the smallest m whose MDD is at most the target
The quantiles are Student's t with m - 1 degrees of freedom (the standard approximation for a paired t-test; a normal
quantile would be too optimistic exactly where the cohorts are: 5 to 15 clusters). A pair with fewer than
--min-clusters (default 5, the pipeline's own minimum for an interval) is reported with
`status = too_few_clusters` and no MDD. An observed difference smaller than the MDD is
`not_distinguishable` at this sample size, however different the means look.

Standard library only. Descriptive planning aid; never changes scores or rankings.
"""
import argparse
import csv
import math
import os
import statistics
import sys
from collections import defaultdict
from resampling import t_quantile

FIELDS = ("analysis_track", "task", "metric", "tool_a", "tool_b", "paired_samples", "clusters", "mean_difference",
          "sd_cluster_differences", "alpha", "power", "min_detectable_difference", "target_difference",
          "clusters_needed_for_target", "observed_vs_mdd", "status", "adequately_powered")


def read_scores(path, metric, ranking=None):
    """{(track, task, metric, tool): {sample: value}}; with `ranking` each tool uses its (track, task) ranking metric."""
    # keys keep the (track, task, metric) group so that only comparable tools are ever paired
    values = defaultdict(dict)
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="	"):
            key, value = row_value(row, metric, ranking)
            if value is not None:
                values[key][row["sample"]] = value
    return values  # (pairs are formed only inside one key's (track, task, metric))


def read_clusters(path):
    clusters = {}
    if not path or not os.path.isfile(path):
        return clusters
    with open(path, newline="", encoding="utf-8") as handle:
        lines = (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
        for row in csv.DictReader(lines, delimiter="\t"):
            sample = (row.get("sample_id") or "").strip()
            for column in ("bioproject", "source_study"):
                if sample and (row.get(column) or "").strip():
                    clusters[sample] = f"{column}:{row[column].strip()}"
                    break
    return clusters


def t_factor(clusters, alpha, power):
    """Sum of the two Student t quantiles for a paired comparison over `clusters` independent clusters (m - 1 degrees of freedom)."""
    df = max(1, clusters - 1)
    return t_quantile(1 - alpha / 2, df) + t_quantile(power, df)


def detectable(sd, clusters, alpha, power):
    """The smallest true mean paired difference the cohort would detect."""
    return t_factor(clusters, alpha, power) * sd / math.sqrt(clusters)


def clusters_needed(sd, target, alpha, power, observed, limit=100000):
    """The fewest clusters whose detectable difference is at most `target`; `observed` when the spread is zero; None above `limit`."""
    if sd <= 0:
        return observed
    for m in range(2, limit + 1):
        if detectable(sd, m, alpha, power) <= target:
            return m
    return None


def analyse(values, clusters, alpha, power, target, min_clusters, metric):
    by_group = defaultdict(list)
    for (track, task, used, tool) in values:
        by_group[(track, task, used)].append(tool)
    rows = []
    for (track, task, metric), tools in sorted(by_group.items()):
        for index, tool_a in enumerate(sorted(tools)):
            for tool_b in sorted(tools)[index + 1:]:
                a, b = values[(track, task, metric, tool_a)], values[(track, task, metric, tool_b)]
                shared = sorted(set(a) & set(b))
                groups = defaultdict(list)
                for sample in shared:
                    groups[clusters.get(sample, f"sample:{sample}")].append(a[sample] - b[sample])
                means = [statistics.mean(v) for v in groups.values()]
                row = {"analysis_track": track, "task": task, "metric": metric, "tool_a": tool_a, "tool_b": tool_b,
                       "paired_samples": len(shared), "clusters": len(means), "alpha": alpha, "power": power,
                       "target_difference": target}
                if means:
                    row["mean_difference"] = statistics.mean(means)
                if len(means) < min_clusters:
                    row["status"] = "too_few_clusters"
                else:
                    sd = statistics.stdev(means)
                    row["sd_cluster_differences"] = sd
                    row["min_detectable_difference"] = detectable(sd, len(means), alpha, power)
                    row["clusters_needed_for_target"] = clusters_needed(sd, target, alpha, power, len(means))
                    mdd = row["min_detectable_difference"]
                    # Adequately powered: this cohort could detect a difference as small as the one that matters. Without it, a "not significant" comparison says nothing
                    # and a "significant" one is a descriptive finding, not an inferential claim (docs/decisions/2026-12-28-inferential-claims.md).
                    row["adequately_powered"] = "yes" if mdd <= target else "no"
                    if abs(row["mean_difference"]) >= mdd:
                        row["observed_vs_mdd"] = "at_or_above"
                        row["status"] = "distinguishable"
                    else:
                        row["observed_vs_mdd"] = "below"
                        row["status"] = "not_distinguishable"
                rows.append(row)
    return rows


def read_ranking_groups(path):
    """{(track, tool): (task, ranking metric)} from a leaderboard TSV, so a pair is compared on the metric
    the leaderboard ranks that (track, task) by, exactly as aggregate_results.compute_comparisons does."""
    groups = {}
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row.get("tool") and row.get("ranking_metric"):
                groups[(row.get("analysis_track") or "short_read", row["tool"])] = (row.get("task") or "",
                                                                                   row["ranking_metric"])
    return groups


def sample_value(row, metric):
    """One score row's value of `metric`; sample_cprr (isolate-level CPRR) is correct / truth plasmids."""
    if metric == "sample_cprr":
        correct, total = float(row["cprr_correct"]), float(row["cprr_plasmids"])
        if total <= 0:
            raise ValueError("no plasmids")
        return correct / total
    return float(row[metric])


def row_value(row, metric, ranking=None):
    """((track, task, metric, tool), value) for one score row; value is None when the metric is absent."""
    track = row.get("analysis_track") or "short_read"
    task, used = ranking.get((track, row["tool"]), ("", metric)) if ranking else ("", metric)
    try:
        value = sample_value(row, used)
    except (KeyError, ValueError, TypeError):
        value = None
    return (track, task, used, row["tool"]), value


from plasbench_common import fmt_cell as fmt  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", required=True)
    ap.add_argument("--sample-sheet", help="for the bioproject / source_study clusters")
    ap.add_argument("--metric", default="f1", help="scores.tsv column to compare (default f1)")
    ap.add_argument("--leaderboard", help="benchmark.leaderboard.tsv: compare each (track, task) on its own ranking "
                                          "metric (lw_bin_f1, f1 or sample_cprr), the metric the paired-comparison "
                                          "table uses; --metric is then only the fallback")
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--power", type=float, default=0.80)
    ap.add_argument("--target-difference", type=float, default=0.05)
    ap.add_argument("--min-clusters", type=int, default=5)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if not (0 < args.alpha < 1 and 0.5 <= args.power < 1):
        raise SystemExit("ERROR: alpha must be in (0, 1) and power in [0.5, 1)")
    ranking = read_ranking_groups(args.leaderboard) if args.leaderboard and os.path.isfile(args.leaderboard) else None
    rows = analyse(read_scores(args.scores, args.metric, ranking), read_clusters(args.sample_sheet), args.alpha,
                   args.power, args.target_difference, args.min_clusters, args.metric)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: fmt(row.get(k)) for k in FIELDS})
    sys.stderr.write(f"[power_analysis] {len(rows)} tool pair(s) -> {args.out}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
