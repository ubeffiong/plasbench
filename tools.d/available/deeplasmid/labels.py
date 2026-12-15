#!/usr/bin/env python3
"""Turn Deeplasmid's console log into a per-contig label table.

usage: labels.py CONTIGS DEEPLASMID_LOG OUT_TSV

Deeplasmid prints one line per contig it scored, for example
    18 NODE_62_length_5728_cov_448.8 decision=PLASM, avr score: 0.970 +/- 0.000  len=5.7k samples=87
with decision PLASM (plasmid), MAIN (chromosome) or AMBIG (between). It prints nothing for contigs shorter than 1 kb or longer than 330 kb,
or with no features. Those, and AMBIG, are written as chromosome (not called plasmid), and the count is printed on stderr.
Exits 2 when the log holds no decision line or no final 'Counts:' line (the run did not finish), or a scored contig is not in the assembly. Standard library only.
"""
import re
import sys

DONE = re.compile(r"^Counts:\s+Plasm=\d+")
LINE = re.compile(r"^\s*\d+\s+(\S+)\s+decision=(\w+),\s*avr score:\s*([0-9.]+)")


def read_ids(path):
    ids = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                ids.append(line[1:].split()[0])
    return ids


def main(argv):
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    contigs, log, out = argv[1:]
    ids = read_ids(contigs)
    if not ids:
        print("labels.py: no FASTA records in " + contigs, file=sys.stderr)
        return 2
    calls = {}
    finished = False
    with open(log, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            finished = finished or bool(DONE.match(line))
            match = LINE.match(line)
            if match:
                calls[match.group(1)] = (match.group(2), match.group(3))
    if not calls:
        print("labels.py: no decision lines in " + log + "; the Deeplasmid run did not finish", file=sys.stderr)
        return 2
    if not finished:
        print("labels.py: no final 'Counts:' line in " + log + "; the Deeplasmid run did not finish", file=sys.stderr)
        return 2
    unknown = sorted(set(calls) - set(ids))
    if unknown:
        print("labels.py: contigs in the log but not in the assembly: " + ", ".join(unknown[:5]), file=sys.stderr)
        return 2
    plasmid = unscored = 0
    with open(out, "w", encoding="utf-8", newline="") as handle:
        handle.write("contig\tlabel\tscore\n")
        for contig in ids:
            decision, score = calls.get(contig, (None, "0"))
            if decision is None:
                unscored += 1
            label = "plasmid" if decision == "PLASM" else "chromosome"
            plasmid += label == "plasmid"
            handle.write(f"{contig}\t{label}\t{score}\n")
    print(f"labels.py: {len(ids)} contigs, {plasmid} plasmid, {len(calls)} scored by Deeplasmid, {unscored} not scored (short, long or no features) written as chromosome", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
