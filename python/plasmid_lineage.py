#!/usr/bin/env python3
"""Group truth plasmids into lineages so that near-copies are not counted as independent evidence.

Epidemic backbones (an IncF plasmid carried by hundreds of isolates) make a random cohort look larger than it is:
isolates that carry the same backbone behave alike for a tool. This groups plasmids by shared sequence and writes
the grouping in a form the resampling already reads.

Two plasmids are the same lineage when they share at least --threshold (default 0.50) of the k-mers of the smaller
one (k = --k, canonical); lineages are the connected groups (single linkage). Input: one FASTA whose record names
are `<sample>/<replicon>` (or `<sample>|<replicon>`). Outputs:

  --out           one row per plasmid: sample_id, replicon_id, lineage, lineage_size, weight (1 / lineage_size)
  --sample-out    one row per sample: sample_id, source_study = `lineage:<id>`. Samples that share any lineage are joined
                  (a sample with two backbones joins them), so this file can be given where a sample sheet's cluster
                  column is read (`--sample-sheet` of power-analysis, arm-gap) to resample whole lineages

A lineage is a statement about sequence similarity, not about ancestry; a threshold that is too low merges unrelated
plasmids that share a transposon. Descriptive; no registered score or rank changes. Standard library only.
"""
import argparse
import csv
import sys

COMP = str.maketrans("ACGT", "TGCA")
FIELDS = ("sample_id", "replicon_id", "lineage", "lineage_size", "weight")
SAMPLE_FIELDS = ("sample_id", "source_study")


def read_fasta(path):
    out, name, parts = {}, None, []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if line.startswith(">"):
                if name is not None:
                    out[name] = "".join(parts).upper()
                name, parts = line[1:].split()[0], []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        out[name] = "".join(parts).upper()
    return out


def kmers(seq, k):
    seq = seq + seq[:k - 1] if len(seq) >= k else seq        # a circle
    out = set()
    for i in range(len(seq) - k + 1):
        w = seq[i:i + k]
        if set(w) <= set("ACGT"):
            rc = w.translate(COMP)[::-1]
            out.add(min(w, rc))
    return out


def split_name(name):
    for sep in ("/", "|"):
        if sep in name:
            sample, _, replicon = name.partition(sep)
            return sample, replicon
    return name, name


def lineages(records, k=15, threshold=0.5):
    names = sorted(records)
    sets = {n: kmers(records[n], k) for n in names}
    parent = {n: n for n in names}

    def find(x):
        from plasbench_common import union_find_root
        return union_find_root(parent, x)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            small = min(len(sets[a]), len(sets[b]))
            if small and len(sets[a] & sets[b]) / small >= threshold:
                parent[find(a)] = find(b)
    groups = {}
    for n in names:
        groups.setdefault(find(n), []).append(n)
    ordered = sorted(groups.values(), key=lambda g: (-len(g), g[0]))
    return {n: (f"L{i + 1}", len(g)) for i, g in enumerate(ordered) for n in g}


def sample_clusters(assignment):
    """Samples that share a lineage join: {sample: cluster id}."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    by_lineage = {}
    for name, (lin, _) in assignment.items():
        sample, _ = split_name(name)
        find(sample)
        by_lineage.setdefault(lin, []).append(sample)
    for samples in by_lineage.values():
        for s in samples[1:]:
            parent[find(s)] = find(samples[0])
    roots = sorted({find(s) for s in parent})
    label = {r: f"lineage:{i + 1}" for i, r in enumerate(roots)}
    return {s: label[find(s)] for s in sorted(parent)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plasmids", required=True, help="FASTA of truth plasmids named <sample>/<replicon>")
    ap.add_argument("--k", type=int, default=15)
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sample-out", required=True)
    args = ap.parse_args(argv)
    try:
        records = read_fasta(args.plasmids)
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if not records:
        print("no plasmids in the FASTA", file=sys.stderr)
        return 1
    assignment = lineages(records, args.k, args.threshold)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        for name in sorted(assignment):
            sample, replicon = split_name(name)
            lin, size = assignment[name]
            w.writerow({"sample_id": sample, "replicon_id": replicon, "lineage": lin, "lineage_size": size, "weight": f"{1 / size:.4f}"})
    clusters = sample_clusters(assignment)
    with open(args.sample_out, "w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=SAMPLE_FIELDS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        for s, c in clusters.items():
            w.writerow({"sample_id": s, "source_study": c})
    print(f"{len(records)} plasmids in {len({v[0] for v in assignment.values()})} lineages over {len(set(clusters.values()))} sample clusters")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
