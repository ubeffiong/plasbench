#!/usr/bin/env python3
"""How far does a tool's score, and a pair's order, move across the plausible truths?

A leaderboard scores each tool against one truth and one set of scoring settings. The truth is not certain: the plasmid-versus-
chromosome labels have alternatives, and the alignment filters that decide what counts have defensible ranges. `rank_sensitivity.py`
already re-scores every tool under those alternatives and writes `benchmark.rank_robustness.tsv`. This reads that table and turns it
into two things a reader can act on:

  benchmark.truth_region.tsv         per tool: the lowest and highest score over the plausible variants (an identification
                                     interval, not a confidence interval: it is the spread of the answer when only the truth and
                                     settings change), the baseline score, the best and worst rank reached and whether the tool's
                                     whole interval overlaps another tool's
  benchmark.rank_stability_truth.tsv per pair of tools: in how many variants A scores above B, B above A, or level, the share, and
                                     a verdict: `stable_a`, `stable_b` (the same order in at least --stable of the variants, default
                                     0.95) or `unstable`

"A beats B under 97% of the plausible truths" is a stronger statement than "A beats B on the baseline", and "unstable" is the honest
answer when it does not hold. Variants that change the *metric* (`metric:*`, `headline:*`, `cprr@*`, `micro_f1`) or the *set of
isolates* (cohort variants) are not alternatives for the truth and are left out by default; `--include` and `--exclude` change that.

Not done here: building new plausible truths (for example scoring the three REVIEW replicons as plasmid and as not plasmid). A
variant table from any scoring run can be supplied with `--variants`; adding such variants to `rank_sensitivity.py` is separate work.

Descriptive only: it never changes a score or a rank. Standard library only.
"""
import argparse
import csv
import re
import sys
from collections import defaultdict

DEFAULT_INCLUDE = r"^(baseline|scheme:.*|identity=.*|mapq=.*|min_length=.*|min_contig=.*)$"
REGION_FIELDS = ("analysis_track", "tool", "variants", "baseline_value", "min_value", "max_value", "interval_width",
                 "baseline_rank", "best_rank", "worst_rank", "overlaps_other_tool")
PAIR_FIELDS = ("analysis_track", "tool_a", "tool_b", "variants", "a_above_b", "b_above_a", "level", "share_a_above_b",
               "share_b_above_a", "verdict")
LEVEL_TOLERANCE = 1e-9


def read_variants(path, include, exclude):
    """{track: {variant: {tool: mean_value}}}"""
    keep, drop = re.compile(include), (re.compile(exclude) if exclude else None)
    data = defaultdict(lambda: defaultdict(dict))
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            variant = row["variant"]
            if not keep.search(variant) or (drop and drop.search(variant)):
                continue
            try:
                value = float(row["mean_value"])
            except (TypeError, ValueError):
                continue
            data[row["analysis_track"]][variant][row["tool"]] = value
    return data


def ranks_of(values):
    """Competition ranks (1 = best); tools within the tolerance share a rank."""
    ordered = sorted(values, key=lambda t: -values[t])
    ranks, previous, rank = {}, None, 0
    for position, tool in enumerate(ordered, start=1):
        if previous is None or abs(values[tool] - previous) > LEVEL_TOLERANCE:
            rank = position
        ranks[tool] = rank
        previous = values[tool]
    return ranks


def build(data, stable=0.95, baseline="baseline"):
    regions, pairs = [], []
    for track in sorted(data):
        variants = data[track]
        tools = sorted({t for v in variants.values() for t in v})
        per_rank = {name: ranks_of(values) for name, values in variants.items()}
        spans = {}
        for tool in tools:
            seen = [(name, values[tool]) for name, values in variants.items() if tool in values]
            lo, hi = min(v for _, v in seen), max(v for _, v in seen)
            base = variants.get(baseline, {}).get(tool)
            rks = [per_rank[name][tool] for name, _ in seen]
            spans[tool] = (lo, hi)
            regions.append({"analysis_track": track, "tool": tool, "variants": len(seen),
                            "baseline_value": "" if base is None else f"{base:.4f}",
                            "min_value": f"{lo:.4f}", "max_value": f"{hi:.4f}", "interval_width": f"{hi - lo:.4f}",
                            "baseline_rank": per_rank.get(baseline, {}).get(tool, ""),
                            "best_rank": min(rks), "worst_rank": max(rks), "overlaps_other_tool": ""})
        for row in regions[-len(tools):]:
            lo, hi = spans[row["tool"]]
            row["overlaps_other_tool"] = ",".join(t for t in tools if t != row["tool"] and spans[t][0] <= hi and lo <= spans[t][1]) or "none"
        for i, a in enumerate(tools):
            for b in tools[i + 1:]:
                shared = [values for values in variants.values() if a in values and b in values]
                if not shared:
                    continue
                above = sum(v[a] > v[b] + LEVEL_TOLERANCE for v in shared)
                below = sum(v[b] > v[a] + LEVEL_TOLERANCE for v in shared)
                level = len(shared) - above - below
                share_a, share_b = above / len(shared), below / len(shared)
                verdict = "stable_a" if share_a >= stable else ("stable_b" if share_b >= stable else "unstable")
                pairs.append({"analysis_track": track, "tool_a": a, "tool_b": b, "variants": len(shared), "a_above_b": above,
                              "b_above_a": below, "level": level, "share_a_above_b": f"{share_a:.4f}",
                              "share_b_above_a": f"{share_b:.4f}", "verdict": verdict})
    return regions, pairs


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variants", default="benchmark.rank_robustness.tsv", help="variant table with analysis_track, variant, tool, mean_value")
    ap.add_argument("--include", default=DEFAULT_INCLUDE, help="regular expression of variants that count as plausible truths")
    ap.add_argument("--exclude", default="", help="regular expression of variants to drop after --include")
    ap.add_argument("--stable", type=float, default=0.95, help="share of variants with the same order that makes a pair stable (default 0.95)")
    ap.add_argument("--region-out", default="benchmark.truth_region.tsv")
    ap.add_argument("--stability-out", default="benchmark.rank_stability_truth.tsv")
    args = ap.parse_args(argv)
    if not 0.5 < args.stable <= 1.0:
        ap.error("--stable must be above 0.5 and at most 1 (a majority of variants)")
    data = read_variants(args.variants, args.include, args.exclude)
    if not data:
        print("no variants matched; nothing written", file=sys.stderr)
        return 1
    regions, pairs = build(data, args.stable)
    write(args.region_out, REGION_FIELDS, regions)
    write(args.stability_out, PAIR_FIELDS, pairs)
    unstable = sum(p["verdict"] == "unstable" for p in pairs)
    print(f"{len(regions)} tool rows, {len(pairs)} pairs ({unstable} unstable) from {sum(len(v) for v in data.values())} track-variants")
    return 0


if __name__ == "__main__":
    sys.exit(main())
