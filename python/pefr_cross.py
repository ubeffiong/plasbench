#!/usr/bin/env python3
"""
pefr_cross.py -- cross-isolate recurrence of a predicted sequence (a library of PEFR stage 2, run by pefr_evidence.py; docs/PEFR.md).

A backbone or a mobile element that turns up in predictions for unrelated isolates is recurrent; one seen in a single isolate is novel to this run. Recurrence is a PRIOR, not proof:
the other predictions are the other tools' output on other assemblies, so they can repeat one tool's mistake, and a chromosomal segment that many tools mislabel recurs just as well.
It is therefore read as a `shared` family (agreement between tool outputs), never as data.

Method: each prediction is reduced to a FracMinHash sketch (the k-mers, k = 21, whose canonical 64-bit hash falls under 2^64 / SCALE, SCALE = 100; the sketch of a 100 kb sequence
holds about 1000 hashes). For a prediction P of isolate i, with S the sketch of P:

  recurrence(P)     = |S ∩ (union of the sketches of predictions for isolates in OTHER independence clusters)| / |S|
  clusters_sharing  = the number of other clusters with at least one prediction sharing at least MIN_SHARED hashes with S

An independence cluster is the BioProject (or a `cluster` column of the sample sheet) so that isolates sequenced together, and so alike, do not count as recurrence; an isolate with no
cluster is its own. With a single cluster, recurrence cannot be assessed and is blank. A sketch of a sequence shorter than MIN_HASHES is too small to read.
"""
import hashlib

K = 21
SCALE = 100
MIN_SHARED = 3
MIN_HASHES = 20
_MAX = 1 << 64
_COMP = str.maketrans("ACGT", "TGCA")


def _hash(kmer):
    return int.from_bytes(hashlib.blake2b(kmer.encode(), digest_size=8).digest(), "big")


def sketch(sequences, k=K, scale=SCALE):
    """FracMinHash set of the 64-bit hashes under 2^64/scale over the canonical k-mers of the sequences (k-mers with a base other than ACGT are skipped)."""
    keep = _MAX // scale
    out = set()
    for seq in sequences:
        seq = seq.upper()
        for i in range(len(seq) - k + 1):
            kmer = seq[i:i + k]
            if set(kmer) - set("ACGT"):
                continue
            rc = kmer.translate(_COMP)[::-1]
            h = _hash(min(kmer, rc))
            if h < keep:
                out.add(h)
    return out


def recurrence(sketches, clusters):
    """{(sample, tool): {"recurrence": float or None, "clusters_sharing": int, "hashes": int, "status": str}}.

    sketches: {(sample, tool): set of hashes}; clusters: {sample: cluster id}. Unknown samples are their own cluster."""
    cluster = lambda s: clusters.get(s) or f"sample:{s}"
    all_clusters = {cluster(s) for s, _ in sketches}
    by_cluster = {}
    for (sample, tool), sk in sketches.items():
        by_cluster.setdefault(cluster(sample), []).append(sk)
    out = {}
    for (sample, tool), sk in sketches.items():
        mine = cluster(sample)
        if len(sk) < MIN_HASHES:
            out[(sample, tool)] = {"recurrence": None, "clusters_sharing": 0, "hashes": len(sk), "status": "sketch_too_small"}
            continue
        if len(all_clusters) < 2:
            out[(sample, tool)] = {"recurrence": None, "clusters_sharing": 0, "hashes": len(sk), "status": "single_cluster"}
            continue
        union, sharing = set(), 0
        for other, sks in by_cluster.items():
            if other == mine:
                continue
            others = set().union(*sks)
            union |= others
            if len(sk & others) >= MIN_SHARED:
                sharing += 1
        out[(sample, tool)] = {"recurrence": len(sk & union) / len(sk), "clusters_sharing": sharing, "hashes": len(sk), "status": "ok"}
    return out
