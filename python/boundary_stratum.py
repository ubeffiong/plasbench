#!/usr/bin/env python3
"""How do tools do on the replicons the headline leaves out?

`boundary_classes.py` sorts every truth replicon into the headline or a boundary class (chromid,
integrated element, cointegrate, multimer, collapsed repeat, contested status or tier) and keeps the
boundary ones out of the headline. This scores them anyway, in a table of their own, so leaving them
out is a visible choice and not a hidden one: for each tool and boundary class, how many of the
replicons the tool was scored on it recovered.

A replicon counts as recovered when the tool's `<sample>/<tool>.per_plasmid.tsv` row for it says
`recovered = 1`. A boundary replicon that has no per-plasmid row for the tool (a chromosome, or a
plasmid the scorer did not list) is counted in `no_row`, never as a miss. A class with fewer than
--min-replicons scored replicons is `too_few`. Two roll-up rows per tool put the whole headline
beside the whole boundary stratum, with the gap between them. These numbers never enter the
headline tables, the registered scores or a ranking. Standard library only.
"""
import argparse
import csv
import os
import sys
from collections import defaultdict

FIELDS = ("tool", "boundary_class", "in_headline", "replicons", "scored", "no_row", "recovered", "share_recovered", "status")
HEADLINE, ALL_BOUNDARY = "headline", "ALL_BOUNDARY"


def read_classes(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return [(r["sample_id"], r["replicon_id"], r["boundary_class"], r.get("in_headline") or "no") for r in csv.DictReader(handle, delimiter="\t")]


def read_outcomes(results_dir):
    """{tool: {(sample, sequence_id): 0 or 1}} from <results>/<sample>/<tool>.per_plasmid.tsv."""
    out = defaultdict(dict)
    for sample in sorted(os.listdir(results_dir)):
        folder = os.path.join(results_dir, sample)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if name.endswith(".per_plasmid.tsv"):
                with open(os.path.join(folder, name), newline="", encoding="utf-8") as handle:
                    for row in csv.DictReader(handle, delimiter="\t"):
                        out[name[:-len(".per_plasmid.tsv")]][(sample, row["sequence_id"])] = 1 if row.get("recovered") == "1" else 0
    return out


def stratum_rows(classes, outcomes, min_replicons=5):
    rows = []

    def make(tool, label, in_headline, members, got):
        scored = [got[k] for k in members if k in got]
        row = {"tool": tool, "boundary_class": label, "in_headline": in_headline, "replicons": len(members), "scored": len(scored),
               "no_row": len(members) - len(scored), "recovered": sum(scored)}
        if scored:
            row["share_recovered"] = f"{sum(scored) / len(scored):.4f}"
        row["status"] = "too_few" if len(scored) < min_replicons else "exploratory"
        return row

    for tool in sorted(outcomes):
        got = outcomes[tool]
        by_class = defaultdict(list)
        for sample, replicon, cls, keep in classes:
            by_class[(cls, keep)].append((sample, replicon))
        for (cls, keep), members in sorted(by_class.items()):
            rows.append(make(tool, cls, keep, members, got))
        boundary = [(s, r) for s, r, c, k in classes if k != "yes"]
        head = [(s, r) for s, r, c, k in classes if k == "yes"]
        rows.append(make(tool, HEADLINE + "_all", "yes", head, got))
        rows.append(make(tool, ALL_BOUNDARY, "no", boundary, got))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--classes", required=True, help="benchmark.boundary_classes.tsv from boundary_classes.py")
    ap.add_argument("--results-dir", required=True, help="results folder with <sample>/<tool>.per_plasmid.tsv")
    ap.add_argument("--min-replicons", type=int, default=5)
    ap.add_argument("--out", default="benchmark.boundary_stratum.tsv")
    args = ap.parse_args(argv)
    try:
        classes = read_classes(args.classes)
        outcomes = read_outcomes(args.results_dir)
    except OSError as exc:
        print(f"cannot read an input: {exc}", file=sys.stderr)
        return 2
    if not classes:
        print("the boundary-class table has no replicons", file=sys.stderr)
        return 1
    rows = stratum_rows(classes, outcomes, args.min_replicons)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}: {len(rows)} rows for {len(outcomes)} tool(s)")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
