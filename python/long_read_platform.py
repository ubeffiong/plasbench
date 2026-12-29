#!/usr/bin/env python3
"""Where the long reads of one isolate come from: the platform and instrument model ENA records for the long-read run.

  python/long_read_platform.py lookup --run SRR... --out data/<sample>/long_read_platform.json
  python/long_read_platform.py resolve --json data/<sample>/long_read_platform.json [--declared ont|hifi|clr]

`lookup` asks ENA once and keeps the answer next to the isolate's reads (a failed lookup is recorded as such, never fatal). `resolve` prints
`platform<TAB>source` for the shell stages, with one rule: a platform is never guessed. Order of precedence:

  1. a declared value (the sheet's long_read_platform column, or LONG_READ_PLATFORM / HYBRID_TRUTH_PLATFORM): source `declared`;
  2. ENA's OXFORD_NANOPORE: `ont`, source `ena`;
  3. ENA's PACBIO_SMRT covers HiFi and CLR, which are different data, so it resolves to nothing (`pacbio_unspecified`) until it is declared;
  4. a declared value that disagrees with ENA is reported as `conflict`, not settled by choosing one.

ENA records the instrument model (for example "MinION") but not the flow cell, the chemistry or the basecaller, so the Medaka model can never be
read from here: it stays a declared setting (HYBRID_TRUTH_MEDAKA_MODEL).
"""
import argparse
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_ena_reads  # noqa: E402
from long_read_facts import ena_platform_family, resolve_platform  # noqa: E402

FIELDS = "run_accession,instrument_platform,instrument_model"
ROUTE_PLATFORMS = ("ont", "hifi")


def lookup(run, fetch=None):
    """The record kept for `run`. `fetch` stands in for the ENA call in tests."""
    record = {"run": run, "ena_platform": "", "ena_instrument_model": "", "family": "", "note": "", "looked_up": date.today().isoformat()}
    try:
        report = (fetch or (lambda r: fetch_ena_reads.file_report(r, fields=FIELDS)))(run)
    except Exception as exc:  # a lookup that fails is recorded; the declared platform still stands
        record["note"] = f"ENA lookup failed for {run}: {exc}"
        return record
    record["ena_platform"] = report.get("instrument_platform", "")
    record["ena_instrument_model"] = report.get("instrument_model", "")
    record["family"], record["note"] = ena_platform_family(record["ena_platform"])
    return record


def resolve(record, declared=""):
    """(platform, source) from a lookup record (or None) and a declared value."""
    family = (record or {}).get("family", "")
    platform, source = resolve_platform(declared, family)
    if platform == "unknown" and family == "pacbio_unspecified":
        return "pacbio_unspecified", "ena (HiFi or CLR is not stated: declare it)"
    return platform, source


def usable_for_route(platform):
    """The route needs a named platform; anything else (unknown, conflict, pacbio_unspecified) is left empty so the route refuses."""
    return platform if platform in ROUTE_PLATFORMS else ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    look = sub.add_parser("lookup")
    look.add_argument("--run", required=True)
    look.add_argument("--out", required=True)
    res = sub.add_parser("resolve")
    res.add_argument("--json", default="")
    res.add_argument("--declared", default="")
    res.add_argument("--for-route", action="store_true", help="print only a platform the truth route accepts (ont or hifi), else nothing")
    args = ap.parse_args()
    if args.command == "lookup":
        record = lookup(args.run)
        tmp = f"{args.out}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(record, handle, indent=2)
        os.replace(tmp, args.out)
        sys.stderr.write(f"[long_read_platform] {args.run}: {record['ena_platform'] or 'no answer'} {record['ena_instrument_model']} {record['note']}\n")
        return
    record = None
    if args.json and os.path.isfile(args.json):
        with open(args.json, encoding="utf-8") as handle:
            record = json.load(handle)
    platform, source = resolve(record, args.declared)
    print(usable_for_route(platform) if args.for_route else f"{platform}\t{source}")


if __name__ == "__main__":
    main()
