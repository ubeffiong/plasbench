#!/usr/bin/env python3
"""Write the copy of the assembly graph that the original gplas can read.

usage: graph.py <assembly_graph.gfa> <out.gfa>

gplas builds each node's name from the segment name and its tags and takes the THIRD ':'-separated piece as the k-mer count. That holds for the SPAdes graphs of its
day (`S7  SEQ  KC:i:N`). Newer SPAdes writes `DP:f:x` before `KC:i:N`, so the piece is the depth, every coverage becomes NA and the run stops in
gplas_coocurrence.R. A segment that carries KC:i has its DP:f tag left out here; nothing else changes (sequences, names, links, and graphs without KC). Standard library only.
"""
import sys


def convert(line):
    fields = line.rstrip("\r\n").split("\t")
    if fields[0] == "S" and any(f.startswith("KC:i:") for f in fields[3:]):
        fields = fields[:3] + [f for f in fields[3:] if not f.startswith("DP:f:")]
    return "\t".join(fields) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: graph.py <assembly_graph.gfa> <out.gfa>")
    with open(sys.argv[1], encoding="utf-8") as source, open(sys.argv[2], "w", encoding="utf-8", newline="\n") as target:
        for line in source:
            target.write(convert(line))
