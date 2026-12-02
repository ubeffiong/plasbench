#!/usr/bin/env python3
"""HyAsP -> PlasBench's native files.

Input: HyAsP's putative_plasmid_contigs.fasta, whose headers are `<segment>|<index>_<plasmid id>` with the sequence already
oriented. Each putative plasmid is one bin. Questionable plasmids are in a separate file and are not counted.

Writes <out>.plasmid.fasta and <out>.bins.tsv (adapters/BINS.md: each FASTA record occurs once). A segment keeps its own name
in the first plasmid that uses it, so contig-level metrics can match it to the assembly; a later plasmid that reuses it (a
shared repeat) gets `<segment>__<plasmid id>`.
"""
import sys

if len(sys.argv) < 4:
    sys.exit("usage: adapt.py <putative_plasmid_contigs.fasta> <assembly contigs> <pred.plasmid.fasta>")
output, _contigs, out_fasta = sys.argv[1:4]

records, current = [], None
with open(output, encoding="utf-8") as handle:
    for line in handle:
        line = line.strip()
        if line.startswith(">"):
            header = line[1:].split()[0]
            segment, separator, tail = header.rpartition("|")
            _index, underscore, plasmid = tail.partition("_")
            if not separator or not segment or not underscore or not plasmid:
                sys.exit(f"unrecognised HyAsP header {header!r}: expected <segment>|<index>_<plasmid id>")
            current = [plasmid, segment, []]
            records.append(current)
        elif line:
            if current is None:
                sys.exit("sequence before the first header: this is not a HyAsP contig FASTA")
            current[2].append(line)

stem = out_fasta[: -len(".plasmid.fasta")] if out_fasta.endswith(".plasmid.fasta") else out_fasta
seen_in_bin, used = set(), set()
with open(out_fasta, "w", encoding="utf-8", newline="\n") as fasta, open(stem + ".bins.tsv", "w", encoding="utf-8", newline="\n") as bins:
    bins.write("bin_id\tsequence_id\n")
    for plasmid, segment, sequence in records:
        if (plasmid, segment) in seen_in_bin:      # a chain may visit one segment twice
            continue
        seen_in_bin.add((plasmid, segment))
        name = segment if segment not in used else f"{segment}__{plasmid}"
        used.add(name)
        fasta.write(f">{name}\n{''.join(sequence)}\n")
        bins.write(f"{plasmid}\t{name}\n")
