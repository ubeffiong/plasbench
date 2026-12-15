#!/usr/bin/env python3
"""PlasMAAG candidate_plasmids.tsv -> a contig/bin table with the assembly's own contig names.

usage: adapt.py CANDIDATES OUT_TSV

PlasMAAG writes `clustername<TAB>contigname` (with a header) and prefixes every contig with `S<sample>C`, where <sample> is the sample's position in the
read list: `Ssample0CNODE_198_length_19708_cov_59.38` is contig `NODE_198_length_19708_cov_59.38` of the first sample. This removes that prefix and writes
`contig<TAB>bin`. A name without the prefix is an error (the assembly cannot be matched), and an empty file is written with a header only when PlasMAAG
found no plasmid. Standard library only.
"""
import re
import sys

PREFIX = re.compile(r"^Ssample\d+C")


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    source, out = argv[1:]
    rows = []
    with open(source, encoding="utf-8") as handle:
        lines = [line.rstrip("\n") for line in handle if line.strip()]
    if not lines:
        print("adapt.py: " + source + " is empty (no header): the PlasMAAG run did not finish", file=sys.stderr)
        return 2
    header = lines[0].split("\t")
    if [h.strip() for h in header[:2]] != ["clustername", "contigname"]:
        print("adapt.py: unexpected header " + repr(header) + " in " + source, file=sys.stderr)
        return 2
    for line in lines[1:]:
        fields = line.split("\t")
        if len(fields) < 2:
            print("adapt.py: malformed row: " + repr(line), file=sys.stderr)
            return 2
        cluster, name = fields[0], fields[1]
        if not PREFIX.match(name):
            print("adapt.py: contig name without the S<sample>C prefix: " + name, file=sys.stderr)
            return 2
        rows.append((PREFIX.sub("", name), cluster))
    with open(out, "w", encoding="utf-8", newline="") as handle:
        handle.write("contig\tbin\n")
        for contig, cluster in rows:
            handle.write(f"{contig}\t{cluster}\n")
    print(f"adapt.py: {len(rows)} contigs in {len({c for _, c in rows})} candidate plasmids", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
