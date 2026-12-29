#!/usr/bin/env python3
"""Which sensible properties do PlasBench's bin-agreement metrics actually have?

A plasmid-binning metric ought to behave sensibly on small cases anyone can reason about: renaming bins must not change it,
a perfect answer must score best, merging two clean bins that hold different plasmids must hurt, merging two clean bins that
hold the same plasmid must help, a foreign piece belongs in a mixed "rag bag" bin rather than in a clean one, leaving a plasmid
unassigned or letting a bin claim chromosome must cost something, and moving a minority piece out of a mixed bin into a clean bin of its own
plasmid must not make the score worse. These are the formal constraints of Amigo et al. (2009, Information Retrieval 12:461) for cluster
metrics plus three that are specific to plasmid binning (unassigned sequence, chromosome claims, bounds).

This tool encodes each property as an executable test, runs it on the metrics PlasBench computes (`clustering_agreement` and
`adjusted_rand` in score_bins.py, the base-pair-weighted NMI, Variation of Information and Adjusted Rand Index) and reports, per
property and metric, either `satisfied` (no counterexample in the trials made, which is not a proof) or `violated` with the
smallest counterexample found. A violated property is a finding about the metric, never a failure of the tool.

Not encoded: the fourth Amigo constraint (a small error in a large cluster beats many small errors in small clusters), because
its two configurations are not uniquely defined for weighted items. It never changes a score or a rank.

Standard library only.
"""
import argparse
import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score_bins as sb  # noqa: E402

EPS = 1e-9
FIELDS = ("axiom", "metric", "trials", "result", "counterexample")
CHUNK = 10  # bases per chunk; every configuration is a list of chunks (truth, bin)


def build(chunks):
    """chunks: [(truth, bin)] where truth is a plasmid name or 'CHROMOSOME' and bin is a name or None (unassigned)."""
    overlaps, plasmids, chromosome = {}, {}, {}
    for truth, bin_id in chunks:
        if truth != "CHROMOSOME":
            plasmids[truth] = plasmids.get(truth, 0) + CHUNK
        if bin_id is None:
            continue
        if truth == "CHROMOSOME":
            chromosome[bin_id] = chromosome.get(bin_id, 0) + CHUNK
        else:
            overlaps[(bin_id, truth)] = overlaps.get((bin_id, truth), 0) + CHUNK
    return overlaps, plasmids, chromosome, {b for _, b in chunks if b is not None}


def nmi(chunks):
    return sb.clustering_agreement(*build(chunks))[0]


def neg_vi(chunks):
    vi = sb.clustering_agreement(*build(chunks))[1]
    return None if vi is None else -vi


def ari(chunks):
    overlaps, plasmids, chromosome, _ = build(chunks)
    return sb.adjusted_rand(overlaps, plasmids, chromosome)


METRICS = {"nmi": nmi, "variation_of_information (negated)": neg_vi, "adjusted_rand": ari}
MAXIMUM = {"nmi": 1.0, "variation_of_information (negated)": 0.0, "adjusted_rand": 1.0}


def random_config(rng):
    """A random mixture of plasmid and chromosome chunks spread over a few bins, some left unassigned."""
    plasmids = [f"P{i}" for i in range(rng.randint(2, 4))]
    bins = [f"B{i}" for i in range(rng.randint(2, 5))]
    chunks = []
    for p in plasmids:
        for _ in range(rng.randint(2, 6)):
            chunks.append((p, rng.choice(bins) if rng.random() > 0.1 else None))
    for _ in range(rng.randint(0, 3)):
        chunks.append(("CHROMOSOME", rng.choice(bins)))
    return chunks


def perfect_of(chunks):
    """The same truth with every plasmid in its own bin and no chromosome claimed."""
    return [(t, f"perfect_{t}") for t, _ in chunks if t != "CHROMOSOME"]


def relabel(chunks, rng):
    names = sorted({b for _, b in chunks if b is not None})
    shuffled = names[:]
    rng.shuffle(shuffled)
    mapping = {a: f"Z{b}" for a, b in zip(names, shuffled)}
    return [(t, None if b is None else mapping[b]) for t, b in chunks]


def pure_bins(chunks):
    """{bin: truth} for bins that hold one plasmid and nothing else."""
    held = {}
    for t, b in chunks:
        if b is not None:
            held.setdefault(b, set()).add(t)
    return {b: next(iter(ts)) for b, ts in held.items() if len(ts) == 1 and "CHROMOSOME" not in ts}


def merge(chunks, a, b):
    return [(t, a if x == b else x) for t, x in chunks]


def values(fn, *configs):
    out = [fn(c) for c in configs]
    return None if any(v is None for v in out) else out


# Each axiom: (name, description, trial) where trial(rng, fn, maximum) returns None (not applicable this time),
# True (held) or a counterexample string.

def ax_label_invariance(rng, fn, maximum):
    c = random_config(rng)
    v = values(fn, c, relabel(c, rng))
    if v is None:
        return None
    return True if abs(v[0] - v[1]) <= EPS else f"renaming bins moved the score {v[0]:.4f} -> {v[1]:.4f}: {c}"


def ax_perfect_is_best(rng, fn, maximum):
    c = random_config(rng)
    v = values(fn, c, perfect_of(c))
    if v is None:
        return None
    if abs(v[1] - maximum) > 1e-6:
        return f"a perfect answer scored {v[1]:.4f}, not {maximum}: {perfect_of(c)}"
    return True if v[0] <= v[1] + EPS else f"an imperfect answer {v[0]:.4f} beat the perfect one {v[1]:.4f}: {c}"


def ax_homogeneity(rng, fn, maximum):
    c = random_config(rng)
    pure = pure_bins(c)
    pairs = [(a, b) for a in sorted(pure) for b in sorted(pure) if a < b and pure[a] != pure[b]]
    if not pairs:
        return None
    a, b = rng.choice(pairs)
    v = values(fn, c, merge(c, a, b))
    if v is None:
        return None
    return True if v[1] < v[0] - EPS else f"merging clean bins {a} and {b} of different plasmids did not lower the score ({v[0]:.4f} -> {v[1]:.4f}): {c}"


def ax_completeness(rng, fn, maximum):
    c = random_config(rng)
    pure = pure_bins(c)
    pairs = [(a, b) for a in sorted(pure) for b in sorted(pure) if a < b and pure[a] == pure[b]]
    if not pairs:
        return None
    a, b = rng.choice(pairs)
    v = values(fn, c, merge(c, a, b))
    if v is None:
        return None
    return True if v[1] > v[0] + EPS else f"merging clean bins {a} and {b} of one plasmid did not raise the score ({v[0]:.4f} -> {v[1]:.4f}): {c}"


def ax_rag_bag(rng, fn, maximum):
    k = rng.randint(3, 8)
    clean = [("A", "Clean")] * k
    rag = [(f"B{i}", "Rag") for i in range(k)]
    in_clean = clean + [("Z", "Clean")] + rag
    in_rag = clean + rag + [("Z", "Rag")]
    v = values(fn, in_clean, in_rag)
    if v is None:
        return None
    return True if v[1] > v[0] + EPS else f"a foreign piece scored {v[0]:.4f} in a clean bin and {v[1]:.4f} in a rag bag (k={k}); the rag bag should cost less"


def ax_unassigned_costs(rng, fn, maximum):
    k = rng.randint(2, 6)
    base = [("P1", "x")] * k + [("P2", "y")] * k
    v = values(fn, base + [("P3", None)] * k, base + [("P3", "z")] * k)
    if v is None:
        return None
    return True if v[0] < v[1] - EPS else f"leaving a plasmid unassigned ({v[0]:.4f}) did not score below giving it its own bin ({v[1]:.4f}), k={k}"


def ax_chromosome_costs(rng, fn, maximum):
    k = rng.randint(2, 6)
    m = rng.randint(1, 6)
    base = [("P1", "x")] * k + [("P2", "y")] * k
    v = values(fn, base + [("CHROMOSOME", "x")] * m, base)
    if v is None:
        return None
    return True if v[0] < v[1] - EPS else f"a bin claiming {m} chromosome chunks ({v[0]:.4f}) did not score below the clean answer ({v[1]:.4f}), k={k}"


def ax_correction_never_hurts(rng, fn, maximum):
    """A minority piece of plasmid X sits in a mixed bin; moving it into a clean bin of X must not lower the score."""
    c = random_config(rng)
    clean = pure_bins(c)
    held = {}
    for t, b in c:
        if b is not None:
            held.setdefault(b, {}).setdefault(t, 0)
            held[b][t] += 1
    moves = []
    for i, (t, b) in enumerate(c):
        if b is None or t == "CHROMOSOME" or len(held[b]) < 2 or held[b][t] >= max(held[b].values()):
            continue
        moves += [(i, target) for target, owner in sorted(clean.items()) if owner == t and target != b]
    if not moves:
        return None
    i, target = rng.choice(moves)
    fixed = c[:i] + [(c[i][0], target)] + c[i + 1:]
    v = values(fn, c, fixed)
    if v is None:
        return None
    return True if v[1] >= v[0] - EPS else f"moving a minority piece of {c[i][0]} from {c[i][1]} into the clean bin {target} of that plasmid lowered the score {v[0]:.4f} -> {v[1]:.4f}: {c}"


AXIOMS = (
    ("label_invariance", "Renaming bins does not change the score", ax_label_invariance),
    ("perfect_is_best", "A perfect answer attains the maximum and nothing exceeds it", ax_perfect_is_best),
    ("homogeneity", "Merging two clean bins of different plasmids lowers the score (Amigo constraint 1)", ax_homogeneity),
    ("completeness", "Merging two clean bins of the same plasmid raises the score (Amigo constraint 2)", ax_completeness),
    ("rag_bag", "A foreign piece costs less in a mixed bin than in a clean one (Amigo constraint 3)", ax_rag_bag),
    ("unassigned_costs", "Leaving a plasmid unassigned scores below giving it its own bin", ax_unassigned_costs),
    ("chromosome_costs", "A bin that claims chromosome scores below the same answer without the claim", ax_chromosome_costs),
    ("correction_never_hurts", "Moving a minority piece of a plasmid from a mixed bin into a clean bin of that plasmid never lowers the score", ax_correction_never_hurts),
)


def evaluate(trials=2000, seed=1, metrics=None, axioms=None):
    """Rows of (axiom, metric, trials, result, counterexample). 'trials' counts only the trials that applied."""
    metrics = metrics or METRICS
    rows = []
    for name, _description, trial in (axioms or AXIOMS):
        for metric, fn in metrics.items():
            rng = random.Random(f"{seed}:{name}:{metric}")
            maximum = MAXIMUM.get(metric, 1.0)
            applied, bad = 0, None
            for _ in range(trials):
                outcome = trial(rng, fn, maximum)
                if outcome is None:
                    continue
                applied += 1
                if outcome is not True and (bad is None or len(outcome) < len(bad)):
                    bad = outcome
            result = "not_applicable" if applied == 0 else ("violated" if bad else "satisfied")
            rows.append(dict(zip(FIELDS, (name, metric, applied, result, bad or ""))))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trials", type=int, default=2000, help="random trials per property and metric (default 2000)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="benchmark.metric_axioms.tsv")
    args = ap.parse_args(argv)
    rows = evaluate(args.trials, args.seed)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(FIELDS), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(f"{row['axiom']:<24}{row['metric']:<38}{row['result']}")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
