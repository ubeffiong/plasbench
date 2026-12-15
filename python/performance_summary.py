#!/usr/bin/env python3
"""Computational performance per tool: speed, memory, reliability, efficiency and scaling.

Everything here comes from what stage 4 already records (tool_status.tsv: runtime_seconds,
peak_rss_kb, status) plus the recovered-plasmid counts in scores.tsv, and optionally the
per-run CPU time that stage 4 now writes beside the memory figure. One row per tool:

  success_rate           completed / (completed + failed); a skipped run is not a failure
  resource_failures      failed runs whose exit code is a timeout or out-of-memory kill
                         (124/137), kept apart from tool failures
  median / p90 runtime   over completed runs, seconds
  median peak memory     GB
  thread_seconds_per_recovered_plasmid
                         sum(runtime x threads) / sum(truth plasmids recovered): the cost of
                         one recovered plasmid, so a fast tool that recovers nothing is not
                         called efficient
  cpu_utilisation        cpu seconds / (runtime x threads), only when CPU times were recorded
  runtime_scaling_exponent / memory_scaling_exponent
                         slope of log(runtime) or log(memory) on log(input size), input size
                         being the reference genome length; about 1 is linear, 2 quadratic.
                         Reported only with at least --min-scaling-points distinct samples
                         spanning at least a 1.5-fold range of input size, else blank.

Wall-clock numbers are only comparable when every tool ran on the same hardware with the same
thread count; the thread count used is a column so a reader can check. Blank means not
evaluated, never zero. Descriptive only. Standard library only.
"""
import argparse
import csv
import math
import os
import re
import statistics
import sys
from collections import defaultdict
from plasbench_common import read_tsv, number  # noqa: E402

EXIT_CODE = re.compile(r"exit_code=(\d+)")
RESOURCE_EXIT_CODES = {124, 137}
FIELDS = ("tool", "n_runs", "n_completed", "n_failed", "n_resource_failures", "n_skipped", "success_rate",
          "median_runtime_seconds", "p90_runtime_seconds", "median_peak_memory_gb", "threads",
          "recovered_plasmids", "thread_seconds_per_recovered_plasmid", "cpu_utilisation",
          "n_cpu_runs", "runtime_scaling_exponent", "memory_scaling_exponent", "n_scaling_points",
          "n_reference_free_runs", "reference_free_median_runtime_seconds")   # runs on reads-only isolates: in no other column


def percentile(values, fraction):
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def read_cpu(logs_dir, sample, tool):
    """CPU seconds (user + system) from the three-number .rss file, or None."""
    if not logs_dir:
        return None
    path = os.path.join(logs_dir, f"{sample}.{tool}.rss")
    try:
        lines = open(path, encoding="utf-8").read().strip().splitlines()
    except OSError:
        return None
    # One three-number line per attempt (a retried run appends): the runtime in tool_status.tsv covers every attempt, so the CPU seconds must too.
    total, seen = 0.0, False
    for line in lines:
        parts = line.split()
        if len(parts) == 3 and number(parts[0]) is not None:
            user, system = number(parts[1]), number(parts[2])
            if user is not None and system is not None:
                total += user + system
                seen = True
    return total if seen else None


def reference_length(data_dir, sample):
    if not data_dir:
        return None
    total = 0
    try:
        with open(os.path.join(data_dir, sample, "truth.tsv"), newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                total += int(row["length"])
    except (OSError, KeyError, ValueError):
        return None
    return total or None


def slope(points):
    """OLS slope of y on x in log space; None when degenerate."""
    xs, ys = [math.log(x) for x, _ in points], [math.log(y) for _, y in points]
    mean_x, mean_y = statistics.mean(xs), statistics.mean(ys)
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom == 0:
        return None
    return sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom


def read_resources(tool_status_path):
    """(sample, tool) -> row of tool_run_resources.tsv (stage 4: each run's own thread count, attempt seconds, peak memory), {} when absent."""
    path = os.path.join(os.path.dirname(os.path.abspath(tool_status_path)), "tool_run_resources.tsv") if tool_status_path else ""
    return {(r.get("sample"), r.get("tool")): r for r in read_tsv(path)}


def summarise(status_rows, score_rows, threads, logs_dir, data_dir, min_points, resources=None):
    """`threads` is only the fallback for a run that recorded none: when stage 4 recorded the threads a run was given (tool_run_resources.tsv), every
    thread-second and CPU-utilisation figure uses that run's own count, so tools given different thread counts are not distorted (AU-032)."""
    resources = resources or {}
    recovered = defaultdict(float)
    for row in score_rows:
        value = number(row.get("recovered_plasmid_count"))
        if value is not None:
            recovered[row["tool"]] += value
    by_tool = defaultdict(list)
    for row in status_rows:
        by_tool[row["tool"]].append(row)
    out = []
    for tool, rows in sorted(by_tool.items()):
        done = [r for r in rows if r["status"] in ("completed", "reused")]
        failed = [r for r in rows if r["status"] == "failed"]
        resource = [r for r in failed if (m := EXIT_CODE.search(r.get("reason") or ""))
                    and int(m.group(1)) in RESOURCE_EXIT_CODES]
        skipped = [r for r in rows if r["status"] == "skipped"]
        runtimes = [v for r in done if (v := number(r.get("runtime_seconds"))) is not None]
        memory = [v for r in done if (v := number(r.get("peak_rss_kb"))) is not None]
        attempts = len(done) + len(failed)

        def threads_of(r, tool=tool):
            value = number((resources.get((r["sample"], tool)) or {}).get("threads"))
            return int(value) if value and value > 0 else threads
        used = sorted({threads_of(r) for r in done + failed}) or [threads]
        row = {"tool": tool, "n_runs": len(rows), "n_completed": len(done), "n_failed": len(failed),
               "n_resource_failures": len(resource), "n_skipped": len(skipped),
               "success_rate": len(done) / attempts if attempts else None,
               "threads": str(used[0]) if len(used) == 1 else f"{used[0]}-{used[-1]}"}
        if runtimes:
            row["median_runtime_seconds"] = statistics.median(runtimes)
            row["p90_runtime_seconds"] = percentile(runtimes, 0.9)
        if memory:
            row["median_peak_memory_gb"] = statistics.median(memory) / 1_048_576
        if tool in recovered:
            row["recovered_plasmids"] = recovered[tool]
            if runtimes and recovered[tool] > 0:
                thread_seconds = sum(v * threads_of(r) for r in done if (v := number(r.get("runtime_seconds"))) is not None)
                row["thread_seconds_per_recovered_plasmid"] = thread_seconds / recovered[tool]
        cpu_pairs = [(c, r_time * threads_of(r)) for r in done
                     if (c := read_cpu(logs_dir, r["sample"], tool)) is not None
                     and (r_time := number(r.get("runtime_seconds")))]
        if cpu_pairs:
            row["n_cpu_runs"] = len(cpu_pairs)
            row["cpu_utilisation"] = sum(c for c, _ in cpu_pairs) / sum(t for _, t in cpu_pairs)
        for field, source in (("runtime_scaling_exponent", "runtime_seconds"), ("memory_scaling_exponent", "peak_rss_kb")):
            points = []
            for r in done:
                size, value = reference_length(data_dir, r["sample"]), number(r.get(source))
                if size and value and value > 0:
                    points.append((size, value))
            sizes = {size for size, _ in points}
            if len(sizes) >= min_points and max(sizes) / min(sizes) >= 1.5:
                row[field] = slope(points)
                row["n_scaling_points"] = len(sizes)
        out.append(row)
    return out


from plasbench_common import fmt_cell as fmt  # noqa: E402


def add_reference_free(rows, all_status, scored_status):
    """Count the completed runs the scored view leaves out (reads-only isolates) and their median runtime, per tool."""
    kept = {(r.get("sample"), r.get("tool")) for r in scored_status}
    others = defaultdict(list)
    for r in all_status:
        if (r.get("sample"), r.get("tool")) not in kept and r.get("status") in ("completed", "reused"):
            others[r.get("tool")].append(r)
    for row in rows:
        found = others.get(row["tool"], [])
        row["n_reference_free_runs"] = len(found)
        runtimes = [v for r in found if (v := number(r.get("runtime_seconds"))) is not None]
        if runtimes:
            row["reference_free_median_runtime_seconds"] = statistics.median(runtimes)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tool-status", required=True)
    ap.add_argument("--scores", help="scores.tsv, for recovered plasmid counts")
    ap.add_argument("--logs-dir", help="directory of <sample>.<tool>.rss files (memory, user and system CPU)")
    ap.add_argument("--data-dir", help="directory of <sample>/truth.tsv, for input size")
    ap.add_argument("--threads", type=int, default=int(os.environ.get("THREADS", 1)),
                    help="threads each run was given (default: $THREADS or 1)")
    ap.add_argument("--min-scaling-points", type=int, default=5)
    ap.add_argument("--out", required=True)
    ap.add_argument("--all-tool-status", help="the unfiltered tool_status.tsv: runs on reads-only isolates (absent from --tool-status) are reported in their own columns")
    args = ap.parse_args()
    rows = summarise(read_tsv(args.tool_status), read_tsv(args.scores), max(args.threads, 1), args.logs_dir,
                     args.data_dir, args.min_scaling_points, read_resources(args.tool_status))
    if args.all_tool_status:
        add_reference_free(rows, read_tsv(args.all_tool_status), read_tsv(args.tool_status))
    tmp_out = args.out + ".tmp"   # renamed over the table when complete (AU-049)
    with open(tmp_out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: fmt(row.get(k)) for k in FIELDS})
    os.replace(tmp_out, args.out)
    sys.stderr.write(f"[performance_summary] {len(rows)} tool(s) -> {args.out}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
