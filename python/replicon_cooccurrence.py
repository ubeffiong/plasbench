#!/usr/bin/env python3
"""
replicon_cooccurrence.py -- which replicon types sit together on one complete plasmid, counted from the MOB-suite plasmid database (not from memory)

python/bin_scorecard.py flags a bin that holds two replicon types it has no record of co-residing. The short curated list in config/replicon_compatibility.tsv is
hand-made. This script adds a DATA-DERIVED list: it reads the `clusters.txt` that ships with MOB-suite (one row per complete NCBI plasmid, with the replicon types
MOB-typer assigns it), strips alleles (IncFIB(AP001918) -> IncFIB) and counts, for every pair of NAMED types, the plasmids that carry both.

A pair is written when it occurs on at least --min-plasmids plasmids AND on at least --min-share of the plasmids of the rarer type. Unnamed types (rep_cluster_NNNN) are
left out because nothing can be said about them. What this table is: "two types that were seen on the same sequenced plasmid", not proof that the pair is compatible; a
chimera in the database would be counted too, which is why a minimum count and share are required. It is a record of observation, written with the database file's
SHA-256 and the thresholds, so a different database or threshold gives a visibly different table.

  replicon_cooccurrence.py --clusters .../mob_suite/databases/clusters.txt --out config/replicon_cooccurrence.tsv
"""
import argparse
import csv
import hashlib
import itertools
import sys
from collections import Counter
from pathlib import Path


def base_type(label):
    """IncFIB(AP001918) -> IncFIB; IncFII(pCoo)_1_pCoo -> IncFII; rep_cluster_1876 -> '' (an unnamed cluster has nothing to say)."""
    label = label.strip()
    if not label or label == "-" or label.startswith("rep_cluster") or "rep_cluster" in label:
        return ""
    return label.split("(")[0].split("_")[0].strip()


def read_plasmids(path):
    """[set of base types] per plasmid of a MOB-suite clusters.txt."""
    out = []
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            labels = [base_type(x) for x in (row.get("rep_type(s)") or "").split(",")]
            out.append({t for t in labels if t})
    return out


def cooccurrence(plasmids, min_plasmids=5, min_share=0.05):
    """[(type_a, type_b, n_both, n_a, n_b, share_of_rarer)] sorted, for pairs that meet both thresholds."""
    single, pair = Counter(), Counter()
    for types in plasmids:
        single.update(types)
        for a, b in itertools.combinations(sorted(types), 2):
            pair[(a, b)] += 1
    rows = []
    for (a, b), n in pair.items():
        rarer = min(single[a], single[b])
        share = n / rarer if rarer else 0.0
        if n >= min_plasmids and share >= min_share:
            rows.append((a, b, n, single[a], single[b], share))
    return sorted(rows)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write(path, rows, source, n_plasmids, min_plasmids, min_share):
    header = [f"# Replicon types seen together on one complete plasmid, counted by python/replicon_cooccurrence.py from the MOB-suite plasmid database. DATA-DERIVED, not a ruling on compatibility:",
              f"# a chimeric database entry would be counted too, so a pair needs at least {min_plasmids} plasmids and at least {min_share:g} of the rarer type's plasmids.",
              f"# source: {Path(source).name} sha256 {sha256_file(source)}; {n_plasmids} plasmids; unnamed rep_cluster types are left out. Regenerate with the same command to reproduce it."]
    with open(path, "w", newline="", encoding="utf-8") as handle:
        for line in header:
            handle.write(line + "\n")
        out = csv.writer(handle, delimiter="\t", lineterminator="\n")
        out.writerow(["kind", "type_a", "type_b", "n_both", "n_a", "n_b", "share_of_rarer"])
        for a, b, n, na, nb, share in rows:
            out.writerow(["co_resident_observed", a, b, n, na, nb, f"{share:.3f}"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clusters", required=True, help="the MOB-suite clusters.txt (mob_suite/databases/clusters.txt)")
    parser.add_argument("--out", required=True)
    parser.add_argument("--min-plasmids", type=int, default=5)
    parser.add_argument("--min-share", type=float, default=0.05)
    args = parser.parse_args(argv)
    plasmids = read_plasmids(args.clusters)
    rows = cooccurrence(plasmids, args.min_plasmids, args.min_share)
    write(args.out, rows, args.clusters, len(plasmids), args.min_plasmids, args.min_share)
    print(f"{len(rows)} co-occurring pairs from {len(plasmids)} plasmids -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
