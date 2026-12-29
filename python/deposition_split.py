#!/usr/bin/env python3
"""Do tools recover genomes deposited after their database was frozen as well as older ones?

A tool that looks plasmids up in a reference database cannot have seen a genome deposited after the
database release. Splitting the truth by deposition date against each tool's own database release
date (`config/tool_database_releases.tsv`, column database_release_date) separates what the tool
could have memorised from what it could not, without any similarity calculation. A common cutoff
(--cutoff DATE) is used for a tool that has no database date, or for every tool with
`--cutoff-for all` ("was this deposited before <date>?"). It reads the same two dates as
`flag_database_overlap.py` (whose per-sample screen the headline summarises as
`mean_f1_after_database`); this table adds the per-plasmid recovered share, completeness and the gap.

Per tool and period (`before` the cutoff, `after` it) the table gives the number of samples and
plasmids, the mean completeness and the recovered share; a `gap` row holds the recovered share
after minus before (a negative gap is what memorisation looks like; a tool with no database should
be near zero). Samples whose truth release date is missing or unreadable are counted in an
`undated` row, never put in either period. The release date of the truth assembly is the sample
sheet's `truth_release_date`; it dates the genome, not each plasmid, and it is not the date a
plasmid first entered a database (a plasmid can have been known long before its isolate's
assembly): the split is a conservative proxy. Periods with fewer than --min-plasmids plasmids are
`thin`; a tool with neither a database date nor --cutoff is `no_cutoff`. Genomes of one study are
not independent, so no interval is given. Descriptive; it changes no score or rank.
Standard library only.
"""
import argparse
import csv
import datetime
import os
import sys
from collections import defaultdict

FIELDS = ("tool", "cutoff", "cutoff_source", "period", "samples", "plasmids", "mean_completeness", "recovered_fraction", "status")


def parse_date(text):
    text = (text or "").strip()
    for fmt, size in (("%Y-%m-%d", 10), ("%Y-%m", 7), ("%Y", 4)):
        try:
            return datetime.datetime.strptime(text[:size], fmt).date()
        except ValueError:
            continue
    return None


def read_tsv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader((l for l in handle if l.strip() and not l.lstrip().startswith("#")), delimiter="\t"))


def read_per_plasmid(results_dir):
    """{tool: {sample: [(completeness, recovered)]}}"""
    out = defaultdict(lambda: defaultdict(list))
    for sample in sorted(os.listdir(results_dir)):
        folder = os.path.join(results_dir, sample)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if name.endswith(".per_plasmid.tsv"):
                for row in read_tsv(os.path.join(folder, name)):
                    try:
                        completeness = float(row["completeness"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    out[name[:-len(".per_plasmid.tsv")]][sample].append((completeness, 1.0 if row.get("recovered") == "1" else 0.0))
    return out


def split_rows(per_tool, sample_dates, database_dates, cutoff=None, min_plasmids=5, cutoff_for="missing"):
    rows = []
    for tool in sorted(per_tool):
        date, source = database_dates.get(tool), "database"
        if cutoff is not None and (cutoff_for == "all" or date is None):
            date, source = cutoff, "common"
        samples = per_tool[tool]
        if date is None:
            rows.append({"tool": tool, "cutoff": "", "cutoff_source": "", "period": "all", "samples": len(samples),
                         "plasmids": sum(len(v) for v in samples.values()), "status": "no_cutoff"})
            continue
        buckets = {"before": [], "after": [], "undated": []}
        counts = {"before": 0, "after": 0, "undated": 0}
        for sample, items in samples.items():
            d = sample_dates.get(sample)
            key = "undated" if d is None else ("after" if d > date else "before")
            buckets[key].extend(items)
            counts[key] += 1
        stats = {}
        for period in ("before", "after", "undated"):
            items = buckets[period]
            if not items and period == "undated":
                continue
            row = {"tool": tool, "cutoff": date.isoformat(), "cutoff_source": source, "period": period, "samples": counts[period], "plasmids": len(items)}
            if items:
                row["mean_completeness"] = f"{sum(c for c, _ in items) / len(items):.4f}"
                row["recovered_fraction"] = f"{sum(r for _, r in items) / len(items):.4f}"
                stats[period] = sum(r for _, r in items) / len(items)
            row["status"] = "no_plasmids" if not items else ("exploratory" if period == "undated" else "thin" if len(items) < min_plasmids else "exploratory")
            rows.append(row)
        gap = {"tool": tool, "cutoff": date.isoformat(), "cutoff_source": source, "period": "gap", "samples": counts["before"] + counts["after"],
               "plasmids": len(buckets["before"]) + len(buckets["after"])}
        if "before" in stats and "after" in stats:
            gap["recovered_fraction"] = f"{stats['after'] - stats['before']:.4f}"
            gap["status"] = "thin" if min(len(buckets["before"]), len(buckets["after"])) < min_plasmids else "exploratory"
        else:
            gap["status"] = "one_period_only"
        rows.append(gap)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample-sheet", required=True, help="sample sheet with sample_id and truth_release_date")
    ap.add_argument("--results-dir", required=True, help="results folder with <sample>/<tool>.per_plasmid.tsv")
    ap.add_argument("--database-releases", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "tool_database_releases.tsv"))
    ap.add_argument("--cutoff", help="one cutoff date (YYYY-MM-DD): used for tools with no database release date, or for every tool with --cutoff-for all")
    ap.add_argument("--cutoff-for", choices=("missing", "all"), default="missing")
    ap.add_argument("--min-plasmids", type=int, default=5)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    cutoff = parse_date(args.cutoff) if args.cutoff else None
    if args.cutoff and cutoff is None:
        print(f"--cutoff {args.cutoff!r} is not a date (YYYY-MM-DD)", file=sys.stderr)
        return 2
    sample_dates = {r["sample_id"]: parse_date(r.get("truth_release_date")) for r in read_tsv(args.sample_sheet) if r.get("sample_id")}
    database_dates = {}
    if os.path.isfile(args.database_releases):
        database_dates = {r["tool"]: parse_date(r.get("database_release_date")) for r in read_tsv(args.database_releases) if r.get("tool")}
    per_tool = read_per_plasmid(args.results_dir)
    if not per_tool:
        print("no per-plasmid results found; nothing written", file=sys.stderr)
        return 1
    rows = split_rows(per_tool, sample_dates, database_dates, cutoff, args.min_plasmids, args.cutoff_for)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}: {len(rows)} rows for {len(per_tool)} tool(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
