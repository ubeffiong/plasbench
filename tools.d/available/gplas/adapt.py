#!/usr/bin/env python3
"""gplas (original, version 1) -> PlasBench's native files. The same output layout as gplasCC, so the same reader.

usage: adapt.py <gplas results folder> <assembly contigs> <pred.plasmid.fasta>

gplas writes, in its results folder: <name>_results.tab (every graph node with its prediction), <name>_bins.tab, one <name>_bin_<n>.fasta per plasmid bin and
<name>_chromosome_repeats.tab. Each bin FASTA is one bin here. A sequence that appears in two bins keeps its first bin (adapters/BINS.md: each record occurs
once). A run that wrote its result tables but no bin FASTA found no plasmids and gives an EMPTY prediction; a run that wrote none of its result files is a
FAILED run (exit 3), never an empty prediction. Writes <pred>.plasmid.fasta and <pred>.bins.tsv. Standard library only.
"""
import glob
import os
import re
import sys

if len(sys.argv) < 4:
    sys.exit("usage: adapt.py <gplas results folder> <assembly contigs> <pred.plasmid.fasta>")
folder, _contigs, out_fasta = sys.argv[1:4]

tables = glob.glob(os.path.join(folder, "*_results.tab")) + glob.glob(os.path.join(folder, "*_bins.tab"))
bin_files = sorted(glob.glob(os.path.join(folder, "*_bin_*.fasta")), key=lambda p: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", os.path.basename(p))])
open(out_fasta, "w").close()
stem = out_fasta[: -len(".plasmid.fasta")] if out_fasta.endswith(".plasmid.fasta") else out_fasta
bins_path = stem + ".bins.tsv"
with open(bins_path, "w", encoding="utf-8", newline="\n") as handle:
    handle.write("bin_id\tsequence_id\n")
if not tables and not bin_files:
    print(f"adapt.py: gplas wrote none of its result files in {folder}: the run failed", file=sys.stderr)
    sys.exit(3)

seen = set()
with open(out_fasta, "w", encoding="utf-8", newline="\n") as fasta, open(bins_path, "a", encoding="utf-8", newline="\n") as bins:
    for path in bin_files:
        if os.path.getsize(path) == 0:
            continue
        label = re.sub(r"^.*_(bin_\d+)\.fasta$", r"\1", os.path.basename(path))
        keep, sequence_id = False, ""
        with open(path, encoding="utf-8") as source:
            for line in source:
                line = line.rstrip("\r\n")
                if line.startswith(">"):
                    sequence_id = line[1:].split()[0]
                    keep = bool(sequence_id) and sequence_id not in seen
                    if keep:
                        seen.add(sequence_id)
                        fasta.write(f">{sequence_id}\n")
                        bins.write(f"{label}\t{sequence_id}\n")
                elif keep and line:
                    fasta.write(line + "\n")
