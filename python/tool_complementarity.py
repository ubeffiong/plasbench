#!/usr/bin/env python3
"""
tool_complementarity.py -- do different tools recover different plasmids, and would combining them be worth studying?

A tool that scores lower overall can still recover plasmids the leader misses. Before anyone builds a combined workflow, this measures how much there is to gain:

  per plasmid   which tools recovered it, which only one tool recovered                       -> <prefix>.tool_complementarity.tsv
  per tool      plasmids it recovered, recovered alone, and the share of others' misses it fixes -> <prefix>.complementarity_summary.tsv  (scope "tool")
  per pair      overlap (Jaccard) and "B recovers what A misses"                                -> same file, scope "pair"
  upper bounds  per track, over the plasmids two or more real tools were scored on:
                  best_single       the best single tool's recovered share
                  union             the share recovered by AT LEAST ONE tool (a perfect combination of all of them)
                  per_isolate_best  the mean over isolates of the best tool's share on that isolate (a perfect choice of tool per isolate)
                A combination is worth studying only if `union` is clearly above `best_single` (COMBINATION_MARGIN, a proposal, not a standard).

What this does not show: that any real combination reaches the union, or that a combination chosen on these isolates would hold on others. A combined workflow
must be defined on a development panel and tested on held-out isolates, and then scored as one more tool. "Recovered" is the per-plasmid definition of
score_plasmids.py (completeness at or above PLASMID_RECOVERY_THRESHOLD, base level), the same for every tool; failed runs have no per-plasmid file and take no part
(they are counted). Baselines and demo stand-ins are left out. Descriptive; changes no score and no rank.

Usage:
  python python/tool_complementarity.py --results-dir results [--out-prefix results/benchmark]

Standard library only.
"""

import argparse
import csv
import glob
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import run_inputs  # noqa: E402

REGISTRY = os.path.join(HERE, "..", "config", "tool_capabilities.tsv")
COMBINATION_MARGIN = 0.10
MIN_PLASMIDS = 10
from plasbench_common import reference_free_samples, size_band  # noqa: E402  (the registered size bands live in plasbench_common.SIZE_BAND_EDGES)
PLASMID_FIELDS = ["analysis_track", "sample", "plasmid", "length", "size_band", "tools_scored", "tools_recovered", "recovered_by", "missed_by", "unique_to"]
SUMMARY_FIELDS = ["scope", "analysis_track", "name", "other", "plasmids", "recovered", "recovered_share", "recovered_alone", "misses_fixed_by_others", "jaccard",
                  "recovers_what_other_misses", "best_single", "union", "per_isolate_best", "gap_union_vs_best", "verdict", "failed_runs_excluded"]


def real_tools(registry=REGISTRY):
    """The tools that are neither baselines nor demo stand-ins."""
    return {r["tool"] for r in run_inputs.read_table(registry) if r.get("method_class") != "baseline" and r.get("validation_status") != "not_applicable"}


def read_plasmids(results_dir, tools):
    """{(track, sample, plasmid): {"length": int, "tools": {tool: recovered 0/1}}} from the per-plasmid files of real tools."""
    found = defaultdict(lambda: {"length": 0, "tools": {}})
    for path in sorted(glob.glob(os.path.join(results_dir, "*", "*.per_plasmid.tsv"))):
        for row in run_inputs.read_table(path):
            tool = row.get("tool")
            length, recovered = run_inputs.number(row.get("length")), run_inputs.number(row.get("recovered"))
            if tool not in tools or length is None or recovered is None:
                continue
            entry = found[(row.get("analysis_track") or "short_read", row.get("sample"), row.get("sequence_id"))]
            entry["length"] = int(length)
            entry["tools"][tool] = int(recovered >= 1)
    return found


def failed_runs(results_dir, tools, sample_sheet=None):
    """{tool: failed run count} from tool_status.tsv, without the runs on reads-only isolates."""
    scored = {row.get("sample") for row in run_inputs.read_table(os.path.join(results_dir, "scores.tsv"))}
    reads_only = reference_free_samples(run_inputs.read_table(sample_sheet or os.path.join(results_dir, "samples.tsv")), scored)
    count = defaultdict(int)
    for row in run_inputs.read_table(os.path.join(results_dir, "tool_status.tsv")):
        if row.get("status") == "failed" and row.get("tool") in tools and row.get("sample") not in reads_only:
            count[row["tool"]] += 1
    return count


def plasmid_rows(found):
    rows = []
    for (track, sample, plasmid), entry in sorted(found.items()):
        scored, hit = sorted(entry["tools"]), sorted(t for t, v in entry["tools"].items() if v)
        rows.append({"analysis_track": track, "sample": sample, "plasmid": plasmid, "length": entry["length"], "size_band": size_band(entry["length"]),
                     "tools_scored": len(scored), "tools_recovered": len(hit), "recovered_by": ";".join(hit), "missed_by": ";".join(t for t in scored if t not in hit),
                     "unique_to": hit[0] if len(hit) == 1 and len(scored) > 1 else ""})
    return rows


def bounds(found, track):
    """(plasmids, best_single, union, per_isolate_best) over the plasmids of `track` that two or more tools were scored on, or None."""
    shared = {key: e for key, e in found.items() if key[0] == track and len(e["tools"]) >= 2}
    if not shared:
        return None
    tools = sorted({t for e in shared.values() for t in e["tools"]})
    per_tool = {t: [e["tools"][t] for e in shared.values() if t in e["tools"]] for t in tools}
    best_single = max(sum(v) / len(v) for v in per_tool.values())
    union = sum(1 for e in shared.values() if any(e["tools"].values())) / len(shared)
    by_sample = defaultdict(lambda: defaultdict(list))
    for (_, sample, _), e in shared.items():
        for t, v in e["tools"].items():
            by_sample[sample][t].append(v)
    per_isolate = [max(sum(v) / len(v) for v in tool_values.values()) for tool_values in by_sample.values()]
    return len(shared), best_single, union, sum(per_isolate) / len(per_isolate)


def summary_rows(found, failures):
    rows = []
    for track in sorted({k[0] for k in found}):
        mine = {k: e for k, e in found.items() if k[0] == track}
        tools = sorted({t for e in mine.values() for t in e["tools"]})
        for tool in tools:
            scored = {k: e for k, e in mine.items() if tool in e["tools"]}
            hit = {k for k, e in scored.items() if e["tools"][tool]}
            others_missed = {k for k, e in scored.items() if not e["tools"][tool] and len(e["tools"]) > 1}
            fixed = {k for k in others_missed if any(v for t, v in scored[k]["tools"].items() if t != tool)}
            alone = {k for k in hit if len(scored[k]["tools"]) > 1 and sum(scored[k]["tools"].values()) == 1}
            rows.append({"scope": "tool", "analysis_track": track, "name": tool, "plasmids": len(scored), "recovered": len(hit),
                         "recovered_share": f"{len(hit) / len(scored):.4f}" if scored else "", "recovered_alone": len(alone),
                         "misses_fixed_by_others": f"{len(fixed)} of {len(others_missed)}" if others_missed else "", "failed_runs_excluded": failures.get(tool, 0)})
        for i, a in enumerate(tools):
            for b in tools[i + 1:]:
                both = {k: e for k, e in mine.items() if a in e["tools"] and b in e["tools"]}
                if not both:
                    continue
                ra = {k for k, e in both.items() if e["tools"][a]}
                rb = {k for k, e in both.items() if e["tools"][b]}
                a_misses = set(both) - ra
                rows.append({"scope": "pair", "analysis_track": track, "name": a, "other": b, "plasmids": len(both), "jaccard": f"{len(ra & rb) / len(ra | rb):.4f}" if ra | rb else "",
                             "recovers_what_other_misses": f"{len(rb & a_misses)} of {len(a_misses)}" if a_misses else "0 of 0"})
        got = bounds(found, track)
        if got:
            count, best, union, per_isolate = got
            gap = union - best
            verdict = ("too few plasmids to say" if count < MIN_PLASMIDS else
                       "worth studying: the union is clearly above the best tool" if gap >= COMBINATION_MARGIN else "little to gain: the best tool already recovers nearly everything any tool does")
            rows.append({"scope": "bounds", "analysis_track": track, "name": "all real tools", "plasmids": count, "best_single": f"{best:.4f}", "union": f"{union:.4f}",
                         "per_isolate_best": f"{per_isolate:.4f}", "gap_union_vs_best": f"{gap:.4f}", "verdict": verdict})
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--sample-sheet", help="default: <results-dir>/samples.tsv when present")
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark")
    args = parser.parse_args(argv)
    tools = real_tools()
    found = read_plasmids(args.results_dir, tools)
    if not found:
        print("[tool_complementarity] no per-plasmid results of real tools; nothing written")
        return 0
    prefix = args.out_prefix or os.path.join(args.results_dir, "benchmark")
    run_inputs.write_table(prefix + ".tool_complementarity.tsv", PLASMID_FIELDS, plasmid_rows(found))
    rows = summary_rows(found, failed_runs(args.results_dir, tools, args.sample_sheet))
    run_inputs.write_table(prefix + ".complementarity_summary.tsv", SUMMARY_FIELDS, rows)
    for row in rows:
        if row["scope"] == "bounds":
            print(f"[tool_complementarity] {row['analysis_track']}: best tool {row['best_single']}, union {row['union']}, best tool per isolate {row['per_isolate_best']}: {row['verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
