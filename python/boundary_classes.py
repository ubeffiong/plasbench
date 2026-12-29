#!/usr/bin/env python3
"""Which truth replicons sit on the plasmid/chromosome boundary, and what stays out of the headline?

"What is a plasmid?" has no clean answer for chromids, integrated elements, cointegrates, multimers,
phage-plasmids or replicons reviewers could not decide. Forcing them into plasmid or chromosome
puts a judgement call into every headline number. This sorts each replicon of the truth ledger
(`truth_ledger.py` output) into

  headline          confident or single-technology call, no ambiguity flag, a plain plasmid or
                    chromosome: scored in the headline tables
  boundary          any of: flag chromid / integrated_element / cointegrate / multimer /
                    collapsed_repeat, plasmid_status ambiguous or integrated, tier review or
                    disagreement: scored only in its own stratum, listed with its reason

Outputs: --out (one row per replicon: boundary_class, reasons, in_headline) and --summary (counts
per class and the share of replicons kept in the headline). A replicon is never silently dropped:
every exclusion names its reason. Descriptive; it changes no score, and the registered cohorts
(which have no ledger yet) are unaffected. Standard library only.
"""
import argparse
import csv
import sys
from collections import Counter

BOUNDARY_FLAGS = ("chromid", "integrated_element", "cointegrate", "multimer", "collapsed_repeat")
OUT_FIELDS = ("sample_id", "replicon_id", "boundary_class", "reasons", "in_headline")
SUMMARY_FIELDS = ("boundary_class", "replicons", "share")


def classify(row):
    reasons = []
    flags = {f for f in (row.get("flags") or "").split(",") if f and f != "none"}
    for flag in BOUNDARY_FLAGS:
        if flag in flags:
            reasons.append(f"flag:{flag}")
    status = row.get("plasmid_status") or ""
    if status in ("ambiguous", "integrated", "disagreement"):
        reasons.append(f"status:{status}")
    if row.get("tier") in ("review", "disagreement"):
        reasons.append(f"tier:{row['tier']}")
    if not reasons:
        return "headline", "", "yes"
    first = reasons[0].split(":")[1]
    return ("boundary:" + first), ";".join(reasons), "no"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ledger-table", required=True, help="benchmark.truth_ledger.tsv from truth_ledger.py")
    ap.add_argument("--out", default="benchmark.boundary_classes.tsv")
    ap.add_argument("--summary", default="benchmark.boundary_summary.tsv")
    args = ap.parse_args(argv)
    try:
        with open(args.ledger_table, newline="", encoding="utf-8") as handle:
            source = list(csv.DictReader(handle, delimiter="\t"))
    except OSError as exc:
        print(f"cannot read the ledger table: {exc}", file=sys.stderr)
        return 2
    if not source:
        print("the ledger table has no replicons", file=sys.stderr)
        return 1
    rows = []
    for r in source:
        cls, reasons, keep = classify(r)
        rows.append({"sample_id": r["sample_id"], "replicon_id": r["replicon_id"], "boundary_class": cls, "reasons": reasons, "in_headline": keep})
    counts = Counter(r["boundary_class"] for r in rows)
    for path, fields, data in ((args.out, OUT_FIELDS, rows),
                               (args.summary, SUMMARY_FIELDS,
                                [{"boundary_class": c, "replicons": n, "share": f"{n / len(rows):.4f}"} for c, n in sorted(counts.items())])):
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    print(f"{len(rows)} replicons: {counts.get('headline', 0)} in the headline, {len(rows) - counts.get('headline', 0)} on the boundary")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
