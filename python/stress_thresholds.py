#!/usr/bin/env python3
"""
stress_thresholds.py -- at what condition does a tool stop working? (from a stress run made with simulate_stress.py)

Reads the stress run's scores.tsv and stress_manifest.tsv. For every analysis track, tool and knob it gives the mean of the tool's ranking endpoint at each tested value (a
failed run scores 0, read from tool_status.tsv beside --scores), with a 95% percentile interval that resamples whole REFERENCE GENOMES (the replicates of one genome are not independent;
at least 5 genomes, else blank), and the value relative to the baseline condition. The THRESHOLD of a (tool, knob) is the first tested value, going from the baseline toward
the harder end, whose mean falls below --level of the baseline (default 0.8); `not_reached` when no tested value does, `no_baseline` when the baseline was not scored, `baseline_zero` when it scored exactly 0 (no fraction of it can be taken).

Harder end: copy_number gets harder as it goes DOWN (a low-copy plasmid has little coverage), and so does similarity (its value is how far the copy has diverged, so a small
value means two nearly identical plasmids) and mixed_strain (how far the second strain has diverged: a small value means two nearly identical strains); every other knob gets harder as it goes up. The leaderboard (by default <out-prefix>.leaderboard.tsv) says which metric each tool
is ranked by, and tool_status.tsv (by default beside --scores) which runs failed. Without them every tool is read on --metric and a failed run is left out.

Everything here is about synthetic reads of a real genome whose biology was changed on purpose. It is not a real-data result and no scorer, ranking or recommender reads it.

  stress_thresholds.py --scores results/scores.tsv --manifest stress/stress_manifest.tsv --out-prefix results/benchmark
"""
import argparse
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import power_analysis  # noqa: E402
import resampling  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import number, read_tsv_rows  # noqa: E402

FIELDS = ["row_type", "analysis_track", "tool", "knob", "value", "genomes", "isolates", "metric", "mean_endpoint", "ci_low", "ci_high", "baseline_mean", "relative_to_baseline", "level", "threshold", "status"]
LOWER_IS_HARDER = {"copy_number", "similarity", "mixed_strain"}


def isolate_values(scores, leaderboard, tool_status, metric):
    ranking = power_analysis.read_ranking_groups(leaderboard) if leaderboard and os.path.isfile(leaderboard) else None
    values = power_analysis.read_scores(scores, metric, ranking)
    out = defaultdict(dict)                       # (track, tool) -> {sample: endpoint}
    used = {}                                     # (track, tool) -> the metric its values are
    for (track, _task, name, tool), by_sample in values.items():
        out[(track, tool)].update(by_sample)
        used[(track, tool)] = name
    for r in tool_status:
        if r.get("status") == "failed":
            if r.get("tool") and not any(tool == r["tool"] for _track, tool in out):
                out[("short_read", r["tool"])]      # failed on every stress isolate: it must still appear, at zero
            for (track, tool), by_sample in list(out.items()):
                if tool == r.get("tool"):
                    by_sample.setdefault(r.get("sample"), 0.0)
    return out, used


def build(scores_by, manifest, level=0.8, metrics=None):
    info = {r["sample"]: r for r in manifest if r.get("sample")}
    rows = []
    for (track, tool), by_sample in sorted(scores_by.items()):
        per = defaultdict(lambda: defaultdict(list))        # knob -> value -> [(base, endpoint)]
        baseline = []
        for sample, endpoint in by_sample.items():
            m = info.get(sample)
            if not m:
                continue
            if m.get("knob") == "baseline":
                baseline.append((m.get("base"), endpoint))
            else:
                per[m["knob"]][m.get("requested")].append((m.get("base"), endpoint))
        base_mean = sum(e for _, e in baseline) / len(baseline) if baseline else None
        for knob, by_value in sorted(per.items()):
            points = []
            for value, items in by_value.items():
                v = number(value)
                if v is None:
                    continue
                ends = [e for _, e in items]
                bases = [b for b, _ in items]
                mean = sum(ends) / len(ends)
                low, high = resampling.bootstrap_ci(ends, groups=bases)
                points.append((v, value, len(set(bases)), len(ends), mean, low, high))
            points.sort(key=lambda p: p[0], reverse=knob in LOWER_IS_HARDER)
            first_below = None
            for v, value, genomes, n, mean, low, high in points:
                relative = (mean / base_mean) if base_mean else None
                below = relative is not None and relative < level
                if below and first_below is None:
                    first_below = value
                rows.append({"row_type": "point", "analysis_track": track, "tool": tool, "knob": knob, "value": value, "metric": (metrics or {}).get((track, tool), ""), "genomes": genomes, "isolates": n, "mean_endpoint": f"{mean:.4f}",
                             "ci_low": "" if low is None else f"{low:.4f}", "ci_high": "" if high is None else f"{high:.4f}", "baseline_mean": "" if base_mean is None else f"{base_mean:.4f}",
                             "relative_to_baseline": "" if relative is None else f"{relative:.4f}", "level": level, "status": "below_level" if below else "ok" if relative is not None else "baseline_zero" if base_mean is not None else "no_baseline"})
            status = "no_baseline" if base_mean is None else "baseline_zero" if not base_mean else "threshold" if first_below is not None else "not_reached"
            rows.append({"row_type": "threshold", "analysis_track": track, "tool": tool, "knob": knob, "metric": (metrics or {}).get((track, tool), ""), "threshold": "" if first_below is None else first_below, "baseline_mean": "" if base_mean is None else f"{base_mean:.4f}",
                         "level": level, "genomes": len({b for _, items in by_value.items() for b, _ in items}), "status": status})
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scores", required=True, help="scores.tsv of the stress run")
    parser.add_argument("--manifest", required=True, help="stress_manifest.tsv written by simulate-stress (what was asked and what was measured)")
    parser.add_argument("--out-prefix", required=True, help="prefix of the output, e.g. results/benchmark -> results/benchmark.stress_thresholds.tsv")
    parser.add_argument("--leaderboard", default="", help="the run's leaderboard, to read each tool on the metric it is ranked by (default <out-prefix>.leaderboard.tsv when it exists)")
    parser.add_argument("--tool-status", default="", help="tool_status.tsv, so a failed run scores 0 (default: the one beside --scores when it exists)")
    parser.add_argument("--metric", default="f1", help="scores.tsv column used for a tool the leaderboard does not list (default f1)")
    parser.add_argument("--level", type=float, default=0.8, help="a value counts as failing when the mean endpoint is below this share of the baseline's")
    args = parser.parse_args(argv)
    leaderboard = args.leaderboard or args.out_prefix + ".leaderboard.tsv"
    status_path = args.tool_status or os.path.join(os.path.dirname(os.path.abspath(args.scores)), "tool_status.tsv")
    status = read_tsv_rows(status_path, comments=False, missing=list) if os.path.isfile(status_path) else []
    values, metrics = isolate_values(args.scores, leaderboard, status, args.metric)
    rows = build(values, read_tsv_rows(args.manifest, comments=False, missing=list), args.level, metrics)
    write_tsv(args.out_prefix + ".stress_thresholds.tsv", FIELDS, rows)
    print(f"[stress_thresholds] {sum(1 for r in rows if r['row_type'] == 'threshold')} (tool, knob) threshold(s) -> {args.out_prefix}.stress_thresholds.tsv (synthetic reads; not a real-data result)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
