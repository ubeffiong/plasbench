#!/usr/bin/env python3
"""make_subset.py HERE [CAP=10] [SEED=20261207]: pre-specified stratified draw from tier C -> cohort/tierC_prelim.tsv.
Strata: BioProject x species. Up to CAP isolates per BioProject, drawn at random with a fixed seed (species balanced within a BioProject by round-robin).
Rejected references are NOT replaced; they are counted and reported."""
import csv, random, sys, collections
from pathlib import Path
here = Path(sys.argv[1]); cap = int(sys.argv[2]) if len(sys.argv) > 2 else 10; seed = int(sys.argv[3]) if len(sys.argv) > 3 else 20261207
rows = list(csv.DictReader(open(here/"cohort"/"tierC.tsv", encoding="utf-8"), delimiter="\t")); hdr = list(rows[0].keys())
rng = random.Random(seed); byp = collections.defaultdict(lambda: collections.defaultdict(list))
for r in sorted(rows, key=lambda r: r["sample_id"]): byp[r["bioproject"]][r["organism"]].append(r)
pick = []
for bp in sorted(byp):
    for l in byp[bp].values(): rng.shuffle(l)
    lists = [byp[bp][k] for k in sorted(byp[bp])]; got = []
    while len(got) < cap and any(lists):
        for l in lists:
            if l and len(got) < cap: got.append(l.pop())
    pick += got
with open(here/"cohort"/"tierC_prelim.tsv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=hdr, delimiter="\t", lineterminator="\n"); w.writeheader(); w.writerows(pick)
c = collections.Counter((r["bioproject"], r["organism"]) for r in pick)
print(len(pick), "of", len(rows), "tier C isolates (cap", cap, "per BioProject, seed", seed, ")")
for k, v in sorted(c.items()): print(" ", k, v)
