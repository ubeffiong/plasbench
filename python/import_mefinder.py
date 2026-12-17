#!/usr/bin/env python3
"""MobileElementFinder's transposon calls as `truth_mobile_elements.tsv` rows (docs/INSERTION_SEQUENCE_PLAN.md, phase 5).

is_context.py measures whether each tool keeps a curated mobile element whole, broken or lost. Nobody has curated these elements for the
cohorts; MobileElementFinder (GPL-3, your own install, a named database of transposons: MGEdb) is the one caller whose output maps onto
the element types, so this turns its CSV into that table.

  python python/import_mefinder.py --csv mef.csv --out data/SAMPLE/truth_mobile_elements.tsv [--only-predicted]

Kept: `composite transposon` -> composite_transposon, `unit transposon` -> unit_transposon. Dropped, and counted: insertion sequences (the IS
callers own those), MITEs, and any type this script does not know (named in the message). MobileElementFinder marks a composite transposon
`putative` when it is built from two IS copies and `predicted` when the element is in its database; --only-predicted keeps only the second.
The rows are a CALLER'S PREDICTIONS, not curated truth: the `source` column says so, and a result built on them should say "annotated by
MobileElementFinder". Integrons, gene cassettes and ICEs are not produced here: MobileElementFinder does not call them. Standard library only.
"""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
from plasbench_common import tsv_data_lines  # noqa: E402

TYPES = {"composite transposon": "composite_transposon", "unit transposon": "unit_transposon"}
DROPPED = {"insertion sequence", "mite"}
FIELDS = ("sequence_id", "start", "end", "element_type", "name", "parent", "source")


def convert(path, only_predicted=False):
    """(rows, counts of dropped types, version)."""
    text = Path(path).read_text(encoding="utf-8").splitlines()
    version = next((line.split(":", 1)[1].strip() for line in text if line.lower().startswith("#mge_finder version")), "")
    rows, dropped, seen = [], Counter(), set()
    for r in csv.DictReader(tsv_data_lines(text)):
        kind = (r.get("type") or "").strip().lower()
        if kind not in TYPES:
            dropped[kind or "(no type)"] += 1
            continue
        if only_predicted and (r.get("prediction") or "").strip().lower() != "predicted":
            dropped["%s (putative)" % kind] += 1
            continue
        start, end = sorted((int(r["start"]), int(r["end"])))
        key = ((r["contig"].split() or [""])[0], start, end, r["name"])
        if key in seen:                  # MEFinder lists some structures twice (two hits, one locus); a copy would be counted twice downstream
            dropped["%s (listed twice)" % kind] += 1
            continue
        seen.add(key)
        rows.append({"sequence_id": (r["contig"].split() or [""])[0], "start": start - 1, "end": end, "element_type": TYPES[kind],
                     "name": r["name"], "parent": "",
                     "source": "mefinder %s, %s (a caller's prediction, not curated)" % (version or "unreported", (r.get("prediction") or "").strip() or "unlabelled")})
    return rows, dropped, version


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", required=True, help="MobileElementFinder's <prefix>.csv")
    parser.add_argument("--out", required=True, help="data/<sample>/truth_mobile_elements.tsv")
    parser.add_argument("--only-predicted", action="store_true", help="drop the composite transposons marked putative")
    args = parser.parse_args(argv)
    if not Path(args.csv).is_file():
        raise SystemExit("ERROR: not a file: %s" % args.csv)
    rows, dropped, _ = convert(args.csv, args.only_predicted)
    unknown = sorted(k for k in dropped if k not in DROPPED and "(putative)" not in k and "(listed twice)" not in k)
    if Path(args.out).exists():
        raise SystemExit("ERROR: %s exists; it may hold curated rows. Move it or choose another --out." % args.out)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    census.write_tsv(args.out, FIELDS, rows)
    print("Wrote %d element(s) to %s; dropped %s.%s" % (len(rows), args.out, ", ".join("%d %s" % (n, k) for k, n in sorted(dropped.items())) or "nothing",
                                                         " Types this script does not know: %s." % ", ".join(unknown) if unknown else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
