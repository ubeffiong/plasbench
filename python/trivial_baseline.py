#!/usr/bin/env python3
"""Trivial baselines: the floor a real plasmid tool has to clear.

Writes `pred_<name>.plasmid.fasta` (the normal tool output) for rule-based predictions that use
no plasmid knowledge, so the ordinary scorer ranks them beside real tools and the report can
show skill over a baseline instead of a bare score:

  baseline_none     predicts no plasmid at all (correct on a plasmid-free isolate)
  baseline_all      calls every contig plasmid (maximum recall, lowest precision)
  baseline_short    calls contigs shorter than --length-cutoff plasmid (default 200000)
  baseline_gc       calls contigs whose GC is at least --gc-delta (default 0.03) below the
                    length-weighted GC of the whole assembly plasmid

Baselines are reference rows, never competitors: they carry the tool name prefix `baseline_`
and are not added to any tool list. Standard library only.
"""
import argparse
import os
import sys

RULES = ("none", "all", "short", "gc")


def read_fasta(path):
    records, name, parts = [], None, []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if line.startswith(">"):
                if name is not None:
                    records.append((name, "".join(parts)))
                name, parts = line[1:], []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        records.append((name, "".join(parts)))
    return records


def gc(seq):
    acgt = sum(seq.count(c) for c in "ACGTacgt")
    return (seq.count("G") + seq.count("C") + seq.count("g") + seq.count("c")) / acgt if acgt else 0.0


def select(records, rule, length_cutoff=200000, gc_delta=0.03):
    if rule == "none":
        return []
    if rule == "all":
        return list(records)
    if rule == "short":
        return [r for r in records if len(r[1]) < length_cutoff]
    if rule == "gc":
        total = sum(len(s) for _, s in records)
        if not total:
            return []
        mean_gc = sum(gc(s) * len(s) for _, s in records) / total
        return [r for r in records if gc(r[1]) <= mean_gc - gc_delta]
    raise ValueError(f"unknown rule {rule!r}; choose from {RULES}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--assembly", required=True, help="Assembly FASTA.")
    ap.add_argument("--out-dir", required=True, help="Folder to write pred_baseline_<rule>.plasmid.fasta into.")
    ap.add_argument("--rules", nargs="+", default=list(RULES), choices=RULES)
    ap.add_argument("--length-cutoff", type=int, default=200000)
    ap.add_argument("--gc-delta", type=float, default=0.03)
    args = ap.parse_args(argv)
    records = read_fasta(args.assembly)
    if not records:
        sys.stderr.write(f"ERROR: no sequences in {args.assembly}\n")
        return 2
    os.makedirs(args.out_dir, exist_ok=True)
    for rule in args.rules:
        chosen = select(records, rule, args.length_cutoff, args.gc_delta)
        path = os.path.join(args.out_dir, f"pred_baseline_{rule}.plasmid.fasta")
        with open(path, "w", encoding="utf-8") as handle:
            for name, seq in chosen:
                handle.write(f">{name}\n{seq}\n")
        print(f"baseline_{rule}: {len(chosen)} of {len(records)} contigs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
