#!/usr/bin/env python3
"""
cost_accuracy.py -- what does a tool's accuracy cost in compute? (descriptive; sits beside the headline, never inside it)

Accuracy and cost are usually reported separately, so the question "which tool gives the most accuracy for the least compute" is left to the reader. This puts them
in one table per analysis track, evaluation task and tool, from what the run already recorded:

  endpoint            the leaderboard's own ranking metric for that (track, task), per isolate. A failed run scores 0 and its compute still counts (the same rule the
                      leaderboard uses); a completed run with no score is left out (undefined, never zero).
  thread_hours        runtime x threads / 3600, per run (every attempt, as stage 4 records it); threads from tool_run_resources.tsv, else --threads.
  endpoint_per_thread_hour   sum(endpoint) / sum(thread_hours) over the isolates, with a 95% percentile interval that resamples whole studies
                      (resampling.ratio_bootstrap, at least 5 independent clusters; blank below that).
  peak_memory_gb      median over completed runs.
  exclusions          the same as the ranking's: with --exclude-database-overlap a sample x tool flagged possible_overlap is left out (excluded_database_overlap counts them).
  runtime_missing     scored isolates with no recorded runtime (a result reused from an earlier run); they are not in the row's figures.
  dominated_by        among tools of the same (track, task) measured on exactly the same isolates, those that are at least as accurate, at most as costly in thread-hours per isolate and at most as large in median
                      peak memory, and strictly better on one of the three. No interval and no recommendation: a description of what the numbers show.

Runtimes depend on the machine. When the run recorded more than one host (results/run_hosts.tsv), `hosts` says so and the cost columns are not comparable across them.
Nothing here is read by a scorer, a ranking or a recommender (test/test_cost_accuracy.py checks the wall).

  cost_accuracy.py --scores scores.tsv --leaderboard benchmark.leaderboard.tsv --tool-status tool_status.tsv --sample-sheet samples.tsv --out-prefix results/benchmark
"""
import argparse
import os
import statistics
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import power_analysis  # noqa: E402
import resampling  # noqa: E402
from aggregate_results import sample_clusters  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import number, read_tsv_rows, simulated_to_exclude  # noqa: E402

RESOLUTION_SECONDS = 5  # mean thread-seconds per isolate below which a cost ratio is not reported (runtimes are whole seconds)
FIELDS = ["analysis_track", "task", "tool", "ranking_metric", "isolates", "clusters", "mean_endpoint", "thread_hours_per_isolate", "total_thread_hours",
          "endpoint_per_thread_hour", "ci_low", "ci_high", "peak_memory_gb", "hosts", "dominated_by", "status", "excluded_database_overlap", "runtime_missing", "threads_assumed_runs"]


def thread_hours(row, resources, default_threads):
    seconds = number(row.get("runtime_seconds"))
    if seconds is None:
        return None
    threads = number((resources.get((row.get("sample"), row.get("tool"))) or {}).get("threads"))
    return seconds * (threads if threads and threads > 0 else default_threads) / 3600.0


def threads_recorded(row, resources):
    """True when stage 4 recorded how many threads this run was given; otherwise the thread-hours rest on the assumed default."""
    threads = number((resources.get((row.get("sample"), row.get("tool"))) or {}).get("threads"))
    return bool(threads and threads > 0)


def dominated(table):
    """{tool: [tools that are at least as good on endpoint, thread-hours and memory and strictly better on one]} for rows of one (track, task)."""
    out = {}
    for a in table:
        better = []
        for b in table:
            if a is b:
                continue
            axes = [(b["endpoint"], a["endpoint"], True), (b["cost"], a["cost"], False), (b["memory"], a["memory"], False)]
            if any(x is None or y is None for x, y, _ in axes):
                continue
            no_worse = all((x >= y) if higher else (x <= y) for x, y, higher in axes)
            strictly = any((x > y) if higher else (x < y) for x, y, higher in axes)
            if no_worse and strictly:
                better.append(b["tool"])
        out[a["tool"]] = sorted(better)
    return out


def build(scores, leaderboard, tool_status, resources, sample_sheet, default_threads, metric="f1", hosts=0, excluded=frozenset()):
    ranking = power_analysis.read_ranking_groups(leaderboard) if leaderboard and os.path.isfile(leaderboard) else {}
    values = power_analysis.read_scores(scores, metric, ranking or None)
    clusters, _ = sample_clusters(sample_sheet)
    res = {(r.get("sample"), r.get("tool")): r for r in resources}
    runs = defaultdict(list)
    leave_out = simulated_to_exclude(read_tsv_rows(sample_sheet, missing=list) if sample_sheet else [])
    for r in tool_status:
        if r.get("sample") not in leave_out:
            runs[r.get("tool")].append(r)
    # An endpoint is defined on an isolate when any tool has a value there. A failed run scores 0 only on those: on a plasmid-free isolate there is nothing to fail at.
    defined = defaultdict(set)
    for (track, task, _used, _tool), by_sample in values.items():
        defined[(track, task)].update(by_sample)
    cells = []
    for (track, task, used, tool), by_sample in sorted(values.items()):
        pairs, memory, ends, sample_ids, left_out, untimed, assumed = [], [], [], [], 0, 0, 0
        for r in runs.get(tool, []):
            sample = r.get("sample")
            if (sample, tool) in excluded:
                left_out += sample in by_sample
                continue
            hours = thread_hours(r, res, default_threads)
            if hours is None:
                untimed += sample in by_sample
                continue
            if sample in leave_out:
                continue
            if r.get("status") == "failed" and sample in defined[(track, task)]:
                end = 0.0
            elif r.get("status") in ("completed", "reused") and sample in by_sample:
                end = by_sample[sample]
            else:
                continue
            pairs.append((end, hours))
            assumed += not threads_recorded(r, res)
            ends.append(end)
            sample_ids.append(sample)
            kb = number(r.get("peak_rss_kb"))
            if kb is not None and r.get("status") in ("completed", "reused"):
                memory.append(kb / 1_048_576)
        cells.append({"track": track, "task": task, "tool": tool, "metric": used, "pairs": pairs, "samples": sample_ids, "memory": memory,
                      "excluded": left_out, "untimed": untimed, "assumed": assumed})
    rows = []
    groups = defaultdict(list)
    for c in cells:
        n = len(c["pairs"])
        total_hours = sum(h for _, h in c["pairs"])
        entry = {"tool": c["tool"], "endpoint": sum(e for e, _ in c["pairs"]) / n if n else None,
                 "cost": total_hours / n if n else None, "memory": statistics.median(c["memory"]) if c["memory"] else None}
        groups[(c["track"], c["task"], frozenset(c["samples"]))].append(entry)
    verdict = {key: dominated(table) for key, table in groups.items()}
    for c in cells:
        n = len(c["pairs"])
        row = {"analysis_track": c["track"], "task": c["task"], "tool": c["tool"], "ranking_metric": c["metric"], "isolates": n, "hosts": hosts or "",
               "excluded_database_overlap": c["excluded"], "runtime_missing": c["untimed"], "threads_assumed_runs": c["assumed"]}
        if not n:
            row["status"] = "excluded_database_overlap" if c["excluded"] and not c["untimed"] else "no_runs_with_runtime"
            rows.append(row)
            continue
        better = verdict[(c["track"], c["task"], frozenset(c["samples"]))].get(c["tool"], [])
        labels = [clusters.get(s, f"sample:{s}") for s in c["samples"]]
        total_hours = sum(h for _, h in c["pairs"])
        row.update({"clusters": len(set(labels)), "mean_endpoint": f"{sum(e for e, _ in c['pairs']) / n:.4f}", "thread_hours_per_isolate": f"{total_hours / n:.4f}",
                    "total_thread_hours": f"{total_hours:.4f}"})
        if c["memory"]:
            row["peak_memory_gb"] = f"{statistics.median(c['memory']):.3f}"
        if total_hours * 3600 / n < RESOLUTION_SECONDS:
            # stage 4 records whole seconds: a run that costs a few seconds is known only to within tens of percent, so a ratio built on it (the trivial baseline reads 0 or 1 s)
            # would be a huge, meaningless number. Say so instead.
            row["dominated_by"] = ",".join(better)
            row["status"] = "cost_below_resolution"
            rows.append(row)
            continue
        if total_hours > 0:
            row["endpoint_per_thread_hour"] = f"{sum(e for e, _ in c['pairs']) / total_hours:.4f}"
            low, high = resampling.ratio_bootstrap(c["pairs"], labels)
            if low is not None:
                row["ci_low"], row["ci_high"] = f"{low:.4f}", f"{high:.4f}"
        row["dominated_by"] = ",".join(better)
        row["status"] = "ok" if row.get("ci_low") else "too_few_clusters"
        rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("scores", "tool-status", "sample-sheet", "out-prefix"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--leaderboard", default="")
    parser.add_argument("--database-overlap", default="", help="flag_database_overlap.py output")
    parser.add_argument("--exclude-database-overlap", action="store_true", help="leave out sample x tool pairs flagged possible_overlap, as the ranking does")
    parser.add_argument("--resources", default="", help="tool_run_resources.tsv (default: beside the tool status table)")
    parser.add_argument("--hosts", default="", help="run_hosts.tsv (default: beside the tool status table)")
    parser.add_argument("--threads", type=float, default=1.0, help="threads assumed for a run with no recorded thread count")
    parser.add_argument("--metric", default="f1", help="endpoint used when no leaderboard names one")
    args = parser.parse_args(argv)
    folder = os.path.dirname(os.path.abspath(args.tool_status))
    resources = read_tsv_rows(args.resources or os.path.join(folder, "tool_run_resources.tsv"), comments=False, missing=list)
    hosts = read_tsv_rows(args.hosts or os.path.join(folder, "run_hosts.tsv"), comments=False, missing=list)
    status = read_tsv_rows(args.tool_status, comments=False, missing=list)
    excluded = frozenset()
    if args.exclude_database_overlap and os.path.isfile(args.database_overlap):
        excluded = frozenset((r.get("sample"), r.get("tool")) for r in read_tsv_rows(args.database_overlap, comments=False, missing=list) if r.get("overlap_status") == "possible_overlap")
    rows = build(args.scores, args.leaderboard, status, resources, args.sample_sheet, args.threads, args.metric, len({h.get("host_id") for h in hosts}), excluded)
    write_tsv(args.out_prefix + ".cost_accuracy.tsv", FIELDS, rows)
    print(f"[cost_accuracy] {len(rows)} row(s) -> {args.out_prefix}.cost_accuracy.tsv (descriptive; read by no scorer, ranking or recommender)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
