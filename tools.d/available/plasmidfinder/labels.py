#!/usr/bin/env python3
"""PlasmidFinder's results_tab.tsv lists only the contigs that carry a replicon. PlasBench scores every contig, so this writes one row per contig:
plasmid when PlasmidFinder reported a replicon on it, chromosome otherwise.

usage: labels.py <assembly contigs FASTA> <PlasmidFinder results_tab.tsv> <out.tsv>
"""
import csv
import sys

if len(sys.argv) != 4:
    sys.exit(__doc__.strip())
contigs_path, results_path, out_path = sys.argv[1:]

contigs = []
with open(contigs_path, encoding="utf-8") as handle:
    for line in handle:
        if line.startswith(">"):
            contigs.append(line[1:].split()[0])
if not contigs:
    sys.exit(f"no contigs in {contigs_path}: this is not a FASTA file")

hits = {}
with open(results_path, encoding="utf-8", newline="") as handle:
    for row in csv.DictReader(handle, delimiter="\t"):
        name = (row.get("Contig") or "").split()[0]
        if name:
            hits.setdefault(name, []).append(row.get("Plasmid") or "")
unknown = sorted(set(hits) - set(contigs))
if unknown:
    sys.exit(f"PlasmidFinder reported contigs that are not in the assembly: {unknown[:3]}")

with open(out_path, "w", encoding="utf-8", newline="\n") as out:
    out.write("contig\tlabel\treplicons\n")
    for name in contigs:
        found = hits.get(name)
        out.write(f"{name}\t{'plasmid' if found else 'chromosome'}\t{';'.join(found) if found else ''}\n")
