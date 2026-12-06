#!/usr/bin/env python3
"""Write the segments of an assembly graph (GFA) as a FASTA, named by segment.

gplas2 labels graph segments, not contigs: with SPAdes the contigs are called NODE_1_length_..., the segments 15, 17, ... A classifier whose output gplas2 is
to use (here MOB-recon) must therefore see the segments themselves. Segments shorter than --min-length are left out, as gplas2 does not use them.
Standard library only.
"""
import argparse
import sys


def segments(path):
    seen = set()
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            fields = line.rstrip("\n").split("\t")
            if not fields or fields[0] != "S":
                continue
            if len(fields) < 3 or not fields[1] or fields[2] == "*":
                raise ValueError(f"GFA line {number}: segment needs a name and a sequence")
            if fields[1] in seen:
                raise ValueError(f"GFA line {number}: duplicate segment name {fields[1]!r}")
            seen.add(fields[1])
            yield fields[1], fields[2]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--graph", required=True, help="assembly graph, GFA")
    parser.add_argument("--min-length", type=int, default=1000, help="shortest segment to write (default 1000)")
    parser.add_argument("--out", required=True, help="FASTA to write")
    args = parser.parse_args(argv)
    try:
        written = 0
        with open(args.out, "w", encoding="utf-8", newline="\n") as out:
            for name, sequence in segments(args.graph):
                if len(sequence) >= args.min_length:
                    out.write(f">{name}\n{sequence}\n")
                    written += 1
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    if not written:
        print(f"ERROR: no segment of {args.graph} is at least {args.min_length} bp", file=sys.stderr)
        return 1
    print(f"wrote {written} segments to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
