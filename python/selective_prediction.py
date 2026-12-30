#!/usr/bin/env python3
"""Does a tool's probability say when to trust it? Log score and risk-coverage.

Calibration (Brier, ECE) already ships. This adds the two views a user needs to decide
whether to act on a probability:

  log_score             weighted mean cross-entropy of the probability against the soft label
                        (share of the record's truth-aligned bases that are plasmid); lower is
                        better; probabilities are clipped to [1e-6, 1 - 1e-6]
  aurc                  area under the risk-coverage curve: records are accepted from the most
                        to the least plasmid-like probability; risk is the weighted share of
                        accepted bases that are chromosome; lower is better
  coverage_at_p95       the largest share of scored bases that can be called plasmid while the
                        weighted precision stays at or above 0.95 (empty when no cut reaches it)
  coverage_at_p99       the same at 0.99

Input: the `<tool>.records.tsv` files written by `score_plasmids.py --records-out` (stage 5
does so for every tool that emits scores), found under --results as <sample>/<tool>.records.tsv.
A tool without scores has no file and is not listed: not applicable, never zero. Records are
pooled over samples. Fewer than --min-records pooled records gives `too_few_records` and no
numbers. Descriptive; no score or rank changes.

Standard library only.
"""
import argparse
import csv
import math
import os
import sys
from collections import defaultdict

FIELDS = ("tool", "samples", "records", "weight_bp", "log_score", "aurc", "coverage_at_p95", "coverage_at_p99", "status")
CURVE_FIELDS = ("tool", "coverage", "precision")
CURVE_POINTS = 200
EPS = 1e-6


def read_records(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            try:
                rows.append((float(row["probability"]), float(row["plasmid_fraction"]), float(row["weight_bp"])))
            except (KeyError, ValueError):
                continue
    return rows


def log_score(records):
    total = sum(w for _, _, w in records)
    if total <= 0:
        return None
    acc = 0.0
    for p, y, w in records:
        p = min(1 - EPS, max(EPS, p))
        acc += w * -(y * math.log(p) + (1 - y) * math.log(1 - p))
    return acc / total


def risk_coverage(records):
    """[(coverage, precision)] accepting records from highest probability down; ties accepted together."""
    total = sum(w for _, _, w in records)
    if total <= 0:
        return []
    ordered = sorted(records, key=lambda r: -r[0])
    points, weight, plasmid, i = [], 0.0, 0.0, 0
    while i < len(ordered):
        j = i
        while j < len(ordered) and ordered[j][0] == ordered[i][0]:
            weight += ordered[j][2]
            plasmid += ordered[j][1] * ordered[j][2]
            j += 1
        points.append((weight / total, plasmid / weight))
        i = j
    return points


def aurc(points):
    """Area under risk (1 - precision) against coverage, trapezoid from coverage 0."""
    if not points:
        return None
    area, prev_c, prev_r = 0.0, 0.0, 1 - points[0][1]
    for c, precision in points:
        risk = 1 - precision
        area += (c - prev_c) * (risk + prev_r) / 2
        prev_c, prev_r = c, risk
    return area


def coverage_at(points, target):
    best = None
    for c, precision in points:
        if precision >= target:
            best = c if best is None else max(best, c)
    return best


def curve_rows(by_tool, min_records):
    """The points of each tool's risk-coverage curve, thinned to CURVE_POINTS (the last one kept), for tools with enough records."""
    out = []
    for tool in sorted(by_tool):
        records = [r for _, rows in by_tool[tool] for r in rows]
        if len(records) < min_records:
            continue
        points = risk_coverage(records)
        step = max(1, math.ceil(len(points) / CURVE_POINTS))
        kept = points[::step]
        if points and kept[-1] != points[-1]:
            kept.append(points[-1])
        out += [{"tool": tool, "coverage": f"{c:.6f}", "precision": f"{p:.6f}"} for c, p in kept]
    return out


def analyse(by_tool, min_records):
    out = []
    for tool in sorted(by_tool):
        records = [r for _, rows in by_tool[tool] for r in rows]
        samples = len(by_tool[tool])
        weight = sum(w for _, _, w in records)
        if len(records) < min_records:
            out.append({"tool": tool, "samples": samples, "records": len(records), "weight_bp": f"{weight:.0f}",
                        "log_score": "", "aurc": "", "coverage_at_p95": "", "coverage_at_p99": "", "status": "too_few_records"})
            continue
        points = risk_coverage(records)

        def fmt(v):
            return "" if v is None else f"{v:.6f}"
        out.append({"tool": tool, "samples": samples, "records": len(records), "weight_bp": f"{weight:.0f}",
                    "log_score": fmt(log_score(records)), "aurc": fmt(aurc(points)),
                    "coverage_at_p95": fmt(coverage_at(points, 0.95)), "coverage_at_p99": fmt(coverage_at(points, 0.99)),
                    "status": "exploratory"})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True, help="Folder holding <sample>/<tool>.records.tsv files.")
    ap.add_argument("--out", required=True, help="Output TSV (benchmark.selective_prediction.tsv).")
    ap.add_argument("--curve-out", help="Also write the risk-coverage points (benchmark.selective_prediction_curve.tsv).")
    ap.add_argument("--min-records", type=int, default=20, help="Pooled records needed before numbers are given (default 20).")
    args = ap.parse_args(argv)
    by_tool = defaultdict(list)
    for dirpath, _, names in os.walk(args.results):
        for name in sorted(names):
            if name.endswith(".records.tsv"):
                by_tool[name[:-len(".records.tsv")]].append((os.path.basename(dirpath), read_records(os.path.join(dirpath, name))))
    if not by_tool:
        sys.stderr.write("selective-prediction: no <tool>.records.tsv found (no tool emitted scores); nothing written\n")
        return 0
    rows = analyse(by_tool, args.min_records)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if args.curve_out:
        with open(args.curve_out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=CURVE_FIELDS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(curve_rows(by_tool, args.min_records))
    print(f"wrote {args.out}: {len(rows)} tools")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
