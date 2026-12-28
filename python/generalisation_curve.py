#!/usr/bin/env python3
"""Does recovery fall as a plasmid gets further from what is already in the database?

`plsdb_novelty.py` sorts each truth plasmid into known / related / novel. That is three coarse
classes. This turns the same alignment into a curve: for each truth plasmid

    distance = 1 - coverage * identity        0 = a PLSDB record covers all of it identically,
                                              1 = nothing in PLSDB aligns

(coverage and identity of the single best PLSDB record, as `plsdb_novelty.py` wrote them), and
reports per tool and distance band the number of plasmids, the mean completeness and the recovered
share, plus the least-squares slope of recovery on distance over the individual plasmids. A tool
that looks plasmids up in a database has a clearly negative slope; a tool that does not should be
flat. The slope is descriptive (no interval is claimed: plasmids from one study are not independent;
bands holding fewer than --min-per-band plasmids are marked `thin`).

Inputs: the `<prefix>.tsv` table from `plsdb_novelty.py` (sample, sequence_id, coverage, identity)
and the per-plasmid tables `<results>/<sample>/<tool>.per_plasmid.tsv` (sequence_id, completeness,
recovered). Output: --out (benchmark.generalisation.tsv). Never changes a score or ranking.
Standard library only.
"""
import argparse
import csv
import os
import sys
from collections import defaultdict

BANDS = ((0.0, 0.1), (0.1, 0.25), (0.25, 0.5), (0.5, 0.75), (0.75, 1.0001))
FIELDS = ("tool", "band", "plasmids", "mean_completeness", "recovered_fraction", "status")
SLOPE_FIELDS = ("tool", "plasmids", "slope_recovered_per_distance", "status")


def read_tsv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def distance(row):
    try:
        return 1.0 - float(row["coverage"]) * float(row["identity"])
    except (KeyError, TypeError, ValueError):
        return None


def band_label(low, high):
    return f"{low:.2f}-{min(high, 1.0):.2f}"


def slope(points):
    """Least-squares slope of y on x; None when x has no spread or fewer than 3 points."""
    n = len(points)
    if n < 3:
        return None
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    sxx = sum((x - mx) ** 2 for x, _ in points)
    if sxx <= 1e-12:
        return None
    return sum((x - mx) * (y - my) for x, y in points) / sxx


def collect(novelty_rows, results_dir):
    dist = {}
    for row in novelty_rows:
        d = distance(row)
        if d is not None:
            dist[(row["sample"], row["sequence_id"])] = max(0.0, min(1.0, d))
    per_tool = defaultdict(list)       # tool -> [(distance, completeness, recovered)]
    for sample in sorted({s for s, _ in dist}):
        sdir = os.path.join(results_dir, sample)
        if not os.path.isdir(sdir):
            continue
        for name in sorted(os.listdir(sdir)):
            if not name.endswith(".per_plasmid.tsv"):
                continue
            tool = name[:-len(".per_plasmid.tsv")]
            for row in read_tsv(os.path.join(sdir, name)):
                key = (sample, row.get("sequence_id"))
                try:
                    completeness = float(row["completeness"])
                except (KeyError, TypeError, ValueError):
                    continue
                if key in dist:
                    per_tool[tool].append((dist[key], completeness, 1.0 if row.get("recovered") == "1" else 0.0))
    return per_tool


def curve(per_tool, min_per_band):
    rows, slopes = [], []
    for tool in sorted(per_tool):
        pts = per_tool[tool]
        for low, high in BANDS:
            inside = [p for p in pts if low <= p[0] < high]
            if not inside:
                continue
            rows.append({"tool": tool, "band": band_label(low, high), "plasmids": len(inside),
                         "mean_completeness": f"{sum(p[1] for p in inside) / len(inside):.4f}",
                         "recovered_fraction": f"{sum(p[2] for p in inside) / len(inside):.4f}",
                         "status": "exploratory" if len(inside) >= min_per_band else "thin"})
        s = slope([(p[0], p[2]) for p in pts])
        slopes.append({"tool": tool, "plasmids": len(pts), "slope_recovered_per_distance": "" if s is None else f"{s:.4f}",
                       "status": "exploratory" if s is not None else "undefined"})
    return rows, slopes


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--novelty", required=True, help="The <prefix>.tsv written by plsdb_novelty.py.")
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--out", required=True, help="Output prefix; writes <out> (bands) and <out stem>_slope.tsv.")
    ap.add_argument("--min-per-band", type=int, default=5)
    args = ap.parse_args(argv)
    per_tool = collect(read_tsv(args.novelty), args.results_dir)
    if not per_tool:
        sys.stderr.write("generalisation: no truth plasmid with both a PLSDB distance and a per-plasmid result; nothing written\n")
        return 0
    rows, slopes = curve(per_tool, args.min_per_band)
    write(args.out, FIELDS, rows)
    stem, ext = os.path.splitext(args.out)
    write(f"{stem}_slope{ext}", SLOPE_FIELDS, slopes)
    print(f"wrote {args.out}: {len(rows)} bands, {len(slopes)} tools")
    return 0


if __name__ == "__main__":
    sys.exit(main())
