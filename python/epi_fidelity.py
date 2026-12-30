#!/usr/bin/env python3
"""Do reconstructed plasmids preserve the relationships a surveillance study would use?

Base-level F1 does not say whether two plasmids that are close in truth are still close after
reconstruction. For one isolate or a pooled set this compares:

  distance preservation  pairwise k-mer (Jaccard, k = --k) distances among the truth plasmids
                         against the same pairs among their best-matching reconstructed records;
                         the Spearman rank correlation of the two distance lists
  class agreement        for every truth plasmid, whether its best-matching reconstructed record is
                         nearest (by the same distance) to the same truth plasmid, i.e. whether
                         lineage assignment by nearest neighbour survives

A truth plasmid with no reconstructed record sharing at least --min-containment of its k-mers is
`unmatched` and left out of both (and counted), never matched to nothing. With fewer than 4
matched truth plasmids no correlation is reported (`too_few_pairs`). K-mer sets are exact; for
large sets this is slow, not wrong. With --pairs-out the two distances of every compared pair are written too. Descriptive; no score or rank changes. Standard library only.
"""
import argparse
import csv
import itertools
import sys

FIELDS = ("tool", "truth_plasmids", "matched", "unmatched", "pairs", "distance_spearman", "nearest_neighbour_agreement", "status")


PAIR_FIELDS = ("tool", "plasmid_a", "plasmid_b", "truth_distance", "reconstructed_distance")


def read_fasta(path):
    records, name, parts = {}, None, []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if line.startswith(">"):
                if name is not None:
                    records[name] = "".join(parts)
                name, parts = line[1:].split()[0], []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        records[name] = "".join(parts)
    return records


def kmers(seq, k):
    seq = seq.upper()
    comp = str.maketrans("ACGT", "TGCA")
    out = set()
    for i in range(len(seq) - k + 1):
        w = seq[i:i + k]
        if set(w) <= set("ACGT"):
            rc = w.translate(comp)[::-1]
            out.add(min(w, rc))
    return out


def jaccard_distance(a, b):
    if not a and not b:
        return 1.0
    return 1.0 - len(a & b) / len(a | b)


def rank(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for t in range(i, j + 1):
            ranks[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(x, y):
    if len(x) < 3:
        return None
    rx, ry = rank(x), rank(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    if sxx == 0 or syy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / (sxx * syy) ** 0.5


def fidelity(truth, pred, k=15, min_containment=0.5):
    tk = {n: kmers(s, k) for n, s in truth.items()}
    pk = {n: kmers(s, k) for n, s in pred.items()}
    match, unmatched = {}, 0
    for name, ks in tk.items():
        best, best_c = None, 0.0
        for pn, pks in pk.items():
            c = len(ks & pks) / len(ks) if ks else 0.0
            if c > best_c:
                best, best_c = pn, c
        if best is not None and best_c >= min_containment:
            match[name] = best
        else:
            unmatched += 1
    names = sorted(match)
    pairs = list(itertools.combinations(names, 2))
    dt = [jaccard_distance(tk[a], tk[b]) for a, b in pairs]
    dp = [jaccard_distance(pk[match[a]], pk[match[b]]) for a, b in pairs]
    agree = None
    if len(names) >= 2:
        hits = 0
        for a in names:
            nearest = min((n for n in names), key=lambda n: jaccard_distance(pk[match[a]], tk[n]))
            hits += nearest == a
        agree = hits / len(names)
    return {"truth_plasmids": len(truth), "matched": len(names), "unmatched": unmatched, "pairs": len(pairs),
            "distance_spearman": spearman(dt, dp) if len(names) >= 4 else None, "nearest_neighbour_agreement": agree,
            "pair_distances": [(a, b, x, y) for (a, b), x, y in zip(pairs, dt, dp)]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth", required=True, help="FASTA of the truth plasmids")
    ap.add_argument("--pred", action="append", required=True, help="tool=FASTA of a tool's reconstructed plasmids; repeatable")
    ap.add_argument("--k", type=int, default=15)
    ap.add_argument("--min-containment", type=float, default=0.5)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pairs-out", help="also write the two distances of every compared pair")
    args = ap.parse_args(argv)
    truth = read_fasta(args.truth)
    rows, distances = [], []
    for item in args.pred:
        tool, _, path = item.partition("=")
        if not path:
            print(f"--pred expects tool=FASTA, got {item!r}", file=sys.stderr)
            return 2
        r = fidelity(truth, read_fasta(path), args.k, args.min_containment)
        r["tool"] = tool
        distances += [{"tool": tool, "plasmid_a": a, "plasmid_b": b, "truth_distance": f"{x:.4f}", "reconstructed_distance": f"{y:.4f}"}
                      for a, b, x, y in r.pop("pair_distances")]
        r["status"] = "too_few_pairs" if r["distance_spearman"] is None else "exploratory"
        for key in ("distance_spearman", "nearest_neighbour_agreement"):
            r[key] = "" if r[key] is None else f"{r[key]:.4f}"
        rows.append(r)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if args.pairs_out:
        with open(args.pairs_out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=PAIR_FIELDS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(distances)
    print(f"wrote {args.out}: {len(rows)} tools")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
