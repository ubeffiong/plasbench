#!/usr/bin/env python3
"""
long_read_facts.py -- what the long-read file of an isolate is, measured (descriptive; never excludes an isolate).

For one long-read FASTQ/FASTA (plain or gzipped) it writes one row: reads, total bases, N50, mean and longest length, and the depth against the reference
length. It also records the PLATFORM and says where it came from, because the right assembly and polishing route depend on it:

  declared      given with --platform (ont or hifi): what the person who supplied the data says
  ena           looked up from the ENA run record with --ena-run (OXFORD_NANOPORE gives ont); PACBIO_SMRT is NOT turned into hifi, because ENA's platform field cannot
                tell HiFi from CLR reads: such a run is `pacbio_unspecified` until someone declares hifi or clr
  unknown       neither given: the row says so and no route is chosen for it

If both are given and disagree the row says `conflict`. Nothing is guessed from read names or lengths.

Depth floors are the usual recipe's working figures, NOT calibrated on PlasBench data (ONT 30x, HiFi 20x; short reads 50x with --short-bases); they are written in the
header and a depth below one sets `below_floor` for review. An isolate is never excluded for it: the flag separates "too little data" from "the tool failed".

Standard library only; the file is read once, streaming.
"""

import argparse
import csv
import json
import gzip
import os
import sys

FLOORS = {"ont": 30.0, "hifi": 20.0, "short": 50.0}
FIELDS = ["sample", "file", "reads", "total_bases", "n50", "mean_length", "longest", "reference_length", "depth", "platform", "platform_source",
          "depth_floor", "below_floor", "short_depth", "short_depth_floor", "short_below_floor", "note"]


def open_text(path):
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if path.endswith(".gz") else open(path, encoding="utf-8", errors="replace")


def read_lengths(path):
    """Read lengths of a FASTQ or FASTA file, in file order. A FASTQ record is four lines; a FASTA record runs to the next '>'."""
    lengths = []
    with open_text(path) as handle:
        first = handle.readline()
        if not first:
            return lengths
        if first.startswith("@"):
            record = 0
            while first:
                record += 1
                seq, plus, qual = handle.readline(), handle.readline(), handle.readline()
                if not first.startswith("@") or not plus.startswith("+") or not qual.strip() and seq.strip() or len(qual.strip()) != len(seq.strip()):
                    raise ValueError(f"{path}: record {record} is not a FASTQ record (a header, the sequence, a '+' line and a quality line of the same length; "
                                     f"the file may be truncated or damaged)")
                lengths.append(len(seq.strip()))
                first = handle.readline()
        elif first.startswith(">"):
            n = 0
            for line in handle:
                if line.startswith(">"):
                    lengths.append(n)
                    n = 0
                else:
                    n += len(line.strip())
            lengths.append(n)
        else:
            raise ValueError(f"{path} is neither FASTQ nor FASTA (first line starts with {first[:1]!r})")
    return lengths


def n50(lengths):
    """The length L such that reads of length >= L hold at least half of all bases; 0 for no reads."""
    total = sum(lengths)
    if total == 0:
        return 0
    run = 0
    for value in sorted(lengths, reverse=True):
        run += value
        if run * 2 >= total:
            return value
    return 0


def ena_platform_family(ena_platform):
    """(platform, note) from ENA's instrument_platform. PACBIO_SMRT is never mapped to hifi."""
    p = (ena_platform or "").strip().upper()
    if p == "OXFORD_NANOPORE":
        return "ont", ""
    if p == "PACBIO_SMRT":
        return "pacbio_unspecified", "ENA says PACBIO_SMRT, which covers HiFi and CLR: declare --platform hifi or clr"
    return "", f"ENA platform {ena_platform!r} is not a long-read platform PlasBench routes"


def resolve_platform(declared, ena_family):
    """(platform, source). A disagreement is reported as conflict, not resolved by choosing one."""
    declared = (declared or "").strip().lower()
    if declared and declared not in ("ont", "hifi", "clr"):
        return "invalid", f"declared platform {declared!r} is not ont, hifi or clr"
    if declared and ena_family and ena_family not in ("pacbio_unspecified",) and declared != ena_family:
        return "conflict", f"declared {declared} but ENA gives {ena_family}"
    if declared:
        return declared, "declared"
    if ena_family:
        return ena_family, "ena"
    return "unknown", "none"


def summarise(lengths, reference_length, platform, floors=FLOORS, short_bases=0):
    total = sum(lengths)
    depth = (total / reference_length) if reference_length else None
    floor = floors.get(platform)
    short_depth = (short_bases / reference_length) if (short_bases and reference_length) else None
    return {"reads": len(lengths), "total_bases": total, "n50": n50(lengths), "mean_length": round(total / len(lengths), 1) if lengths else 0,
            "longest": max(lengths) if lengths else 0, "reference_length": reference_length or "",
            "depth": "" if depth is None else round(depth, 2),
            "depth_floor": "" if floor is None else floor,
            "below_floor": "" if (depth is None or floor is None) else ("yes" if depth < floor else "no"),
            "short_depth": "" if short_depth is None else round(short_depth, 2), "short_depth_floor": floors["short"] if short_depth is not None else "",
            "short_below_floor": "" if short_depth is None else ("yes" if short_depth < floors["short"] else "no")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample", required=True)
    ap.add_argument("--reads", required=True, help="long-read FASTQ or FASTA, plain or .gz")
    ap.add_argument("--reference-length", type=int, default=0, help="total length of the reference (truth.tsv lengths summed); without it no depth is given")
    ap.add_argument("--platform", default="", help="ont, hifi or clr, as declared")
    ap.add_argument("--ena-run", default="", help="look the platform up in ENA for this run (needs the network; a failure is recorded, not fatal)")
    ap.add_argument("--platform-json", default="", help="long_read_platform.json written by long_read_platform.py (the ENA answer kept with the isolate; no network here)")
    ap.add_argument("--short-bases", type=int, default=0, help="total bases of the short-read library, to give its depth against the same reference")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if not os.path.isfile(args.reads):
        sys.exit(f"ERROR: reads not found: {args.reads}")
    try:
        lengths = read_lengths(args.reads)
    except ValueError as exc:
        sys.exit(f"ERROR: {exc}")
    notes, ena_family = [], ""
    if args.ena_run:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import fetch_ena_reads
            ena_family, note = ena_platform_family(fetch_ena_reads.file_report(args.ena_run).get("instrument_platform"))
            if note:
                notes.append(note)
        except Exception as exc:  # a lookup that fails is recorded; the declared platform still stands
            notes.append(f"ENA lookup failed for {args.ena_run}: {exc}")
    if args.platform_json and os.path.isfile(args.platform_json):
        with open(args.platform_json, encoding="utf-8") as handle:
            kept = json.load(handle)
        ena_family = ena_family or kept.get("family", "")
        if kept.get("note"):
            notes.append(kept["note"])
    platform, source = resolve_platform(args.platform, ena_family)
    if platform in ("conflict", "invalid"):
        notes.append(source)
    row = summarise(lengths, args.reference_length, platform, FLOORS, args.short_bases)
    row.update(sample=args.sample, file=os.path.basename(args.reads), platform=platform, platform_source=source, note="; ".join(notes))
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        handle.write("# long_read_facts: measured from the file; platform as stated in platform_source; depth floors are working figures, not calibrated: "
                     + ", ".join(f"{k}={v}x" for k, v in FLOORS.items()) + "\n")
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerow(row)


if __name__ == "__main__":
    main()
