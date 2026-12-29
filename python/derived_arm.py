#!/usr/bin/env python3
"""
derived_arm.py -- keep the fused (consensus) methods out of every ranking, and show how they do beside the tools they are built from.

A fused method (python/consensus_fuse.py) is scored by stage 5 like any prediction, but it is made from the outputs of tools that are already ranked, so putting it in the same table would
count their evidence twice, shrink the shared isolate set a ranking is computed on, and move the rank of tools it was never compared with. So the scores of a derived arm are taken out of
scores.tsv, after stage 5 has merged every per-tool detail into it, and written to scores.derived.tsv. Nothing downstream of scores.tsv ever sees them: no rank, no significance test, no
Holm family, no recommendation changes because a derived arm was switched on.

  split      scores.tsv -> scores.tsv (the other tools, unchanged, same order) + scores.derived.tsv (the derived arm, same header)
  summarise  scores.derived.tsv against scores.tsv -> <prefix>.derived_arm.tsv: per derived method and metric, its mean over the isolates it ran on, and the same isolates for each parent,
             for the best parent of each isolate (an oracle, shown as an upper reference and never as a fair comparator) and for the best trivial baseline; with wins, ties and losses

Descriptive. No test, no p value, no rank: the paired, clustered comparison of a derived arm with its parents is the evaluation record's job, under the conditions of
docs/decisions/2026-12-28-inferential-claims.md.

Standard library only.
"""
import argparse
import csv
import json
import math
import os
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAPABILITIES = ROOT / "config" / "tool_capabilities.tsv"
METRICS = (("f1", "base-level F1"), ("lw_bin_f1", "length-weighted bin F1"))
FIELDS = ["derived_tool", "analysis_track", "metric", "metric_label", "n_isolates", "n_isolates_scored_by_all", "mean_value", "comparison", "comparator", "comparator_mean", "n_paired",
          "mean_difference", "wins", "ties", "losses", "exploratory", "note"]
MIN_ISOLATES = 5


def derived_tools(capabilities=None):
    """Tools whose method_class is consensus in the registry."""
    with open(capabilities or CAPABILITIES, newline="", encoding="utf-8") as handle:
        return {r["tool"] for r in csv.DictReader(handle, delimiter="\t") if (r.get("method_class") or "").strip() == "consensus"}


def split(scores, derived_out, capabilities=None):
    """(kept rows, derived rows). scores.tsv is rewritten with the other tools' rows only, byte for byte, through a temp file; the derived rows go to derived_out with the same header."""
    derived = derived_tools(capabilities)
    with open(scores, encoding="utf-8", newline="") as handle:
        lines = handle.read().split("\n")
    header = lines[0]
    columns = header.lstrip("\ufeff").rstrip("\r").split("\t")
    if "tool" not in columns:
        return max(len(lines) - 1, 0), 0          # an empty file or one with no tool column holds no derived arm; leave it as it is
    tool_at = columns.index("tool")
    kept, taken = [], []
    for line in lines[1:]:
        if not line.strip():
            continue
        (taken if line.split("\t")[tool_at] in derived else kept).append(line)
    if not taken:
        if os.path.exists(derived_out):
            os.remove(derived_out)             # an earlier run's derived scores must not outlive a run that has none
        return len(kept), 0
    tmp = scores + ".split.tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        handle.write("\n".join([header] + kept) + "\n")
    with open(derived_out + ".tmp", "w", encoding="utf-8", newline="") as handle:
        handle.write("\n".join([header] + taken) + "\n")
    os.replace(derived_out + ".tmp", derived_out)
    os.replace(tmp, scores)
    return len(kept), len(taken)


def read_rows(path):
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def number(value):
    try:
        number_ = float(value) if value not in ("", None) else None
    except ValueError:
        return None
    return number_ if number_ is None or math.isfinite(number_) else None      # nan and inf are not scores


def parents_read(results_dir):
    """derived tool -> {sample: [parent tools read]}, from the consensus_info.json each fused run left beside its prediction."""
    out = defaultdict(dict)
    for path in Path(results_dir).glob("*/pred_consensus_*.consensus_info.json"):
        tool = path.name[len("pred_"):-len(".consensus_info.json")]
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out[tool][path.parent.name] = list(info.get("tools_read", []))
    return out


def summarise(results_dir, out_prefix, capabilities=None):
    scores = read_rows(os.path.join(results_dir, "scores.tsv"))
    derived = read_rows(os.path.join(results_dir, "scores.derived.tsv"))
    rows = []
    if not derived:
        _write(out_prefix + ".derived_arm.tsv", rows)
        return rows
    baselines = {r["tool"] for r in scores if r["tool"].startswith("baseline_")}
    parents = parents_read(results_dir)
    by = defaultdict(dict)                                  # (tool, track, metric) -> {sample: value}
    for r in scores + derived:
        for metric, _ in METRICS:
            value = number(r.get(metric))
            if value is not None:
                by[(r["tool"], r.get("analysis_track") or "short_read", metric)][r["sample"]] = value
    tools = sorted({r["tool"] for r in derived})
    for tool in tools:
        for track in sorted({r.get("analysis_track") or "short_read" for r in derived if r["tool"] == tool}):
            for metric, label in METRICS:
                mine = by.get((tool, track, metric), {})
                if not mine:
                    continue
                read = parents.get(tool, {})
                parent_tools = sorted({p for s in mine for p in read.get(s, [])} - {tool} - baselines)
                base = {"derived_tool": tool, "analysis_track": track, "metric": metric, "metric_label": label, "n_isolates": len(mine), "mean_value": f"{statistics.mean(mine.values()):.4f}",
                        "exploratory": "yes" if len(mine) < MIN_ISOLATES else "no"}
                comparators = [(f"parent", p, {s: v for s, v in by.get((p, track, metric), {}).items() if s in mine and p in read.get(s, [])}) for p in parent_tools]
                oracle = {}
                for s in mine:
                    candidates = [by[(p, track, metric)][s] for p in read.get(s, []) if p not in baselines and (p, track, metric) in by and s in by[(p, track, metric)]]
                    if candidates:
                        oracle[s] = max(candidates)
                comparators.append(("best_parent_per_isolate_oracle", "", oracle))
                best_base = {}
                for s in mine:
                    values = [by[(b, track, metric)][s] for b in baselines if (b, track, metric) in by and s in by[(b, track, metric)]]
                    if values:
                        best_base[s] = max(values)
                comparators.append(("best_baseline", "", best_base))
                every = set(mine)
                for _, _, c in comparators[:-2]:
                    every &= set(c)
                for kind, name, values in comparators:
                    paired = sorted(set(mine) & set(values))
                    diffs = [mine[s] - values[s] for s in paired]
                    note = ""
                    if kind == "best_parent_per_isolate_oracle":
                        note = "an oracle: it picks the best parent after seeing the score, so it can only be beaten by a method that finds what no parent found"
                    elif not paired:
                        note = "no isolate was scored for both"
                    elif kind == "parent":
                        note = "the parent was read by this method on these isolates"
                    rows.append(dict(base, comparison=kind, comparator=name, comparator_mean="" if not paired else f"{statistics.mean(values[s] for s in paired):.4f}", n_paired=len(paired),
                                     n_isolates_scored_by_all=len(every), mean_difference="" if not diffs else f"{statistics.mean(diffs):.4f}",
                                     wins=sum(d > 1e-9 for d in diffs), ties=sum(abs(d) <= 1e-9 for d in diffs), losses=sum(d < -1e-9 for d in diffs), note=note))
    _write(out_prefix + ".derived_arm.tsv", rows)
    return rows


def _write(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in FIELDS})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("split", help="move the derived arm's rows out of scores.tsv")
    a.add_argument("--scores", required=True)
    a.add_argument("--derived-out", required=True)
    b = sub.add_parser("summarise", help="the derived arm beside its parents")
    b.add_argument("--results-dir", required=True)
    b.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    if args.command == "split":
        kept, taken = split(args.scores, args.derived_out)
        print(f"[derived_arm] scores.tsv keeps {kept} row(s); {taken} derived-arm row(s) moved to {args.derived_out}" if taken else f"[derived_arm] no derived-arm scores ({kept} row(s) kept)")
        return 0
    rows = summarise(args.results_dir, args.out_prefix)
    print(f"[derived_arm] {len(rows)} row(s) -> {args.out_prefix}.derived_arm.tsv (descriptive; no rank, no test)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
