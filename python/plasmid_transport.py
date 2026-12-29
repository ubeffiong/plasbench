#!/usr/bin/env python3
"""An optimal-transport distance between the plasmids of an isolate and what a tool reconstructed (experimental).

Every score the benchmark uses first decides which record stands for which plasmid, and then counts. A
split plasmid, a merge of two plasmids and a chimera each need their own rule. Optimal transport takes the
matching out of the metric: the truth plasmids are masses (their lengths in bases), the reconstructed
records are masses, the cost of moving a base from plasmid i to record j is their k-mer Jaccard distance,
and a base with no partner on the other side is moved to or from a dummy at cost 1 (the largest distance a
real pair can have). The distance is the cheapest way to turn one into the other.

  cost      the minimum total cost, in bases. It is a metric on the sets of weighted sequences: zero only when
            they are the same, symmetric, and satisfies the triangle inequality (checked by the test on random
            instances, not only argued).
  distance  cost / max(total truth bases, total reconstructed bases), between 0 and 1. It is symmetric and
            zero only for identical sets; the division by the larger total means the triangle inequality is
            NOT claimed for it.

A merge of two plasmids and a split of one both cost about half of the bases involved; a perfect
reconstruction costs 0; a tool that outputs nothing costs 1. The problem is solved exactly (minimum-cost
flow over integer masses) with the standard library. It is a prototype: the ground distance is k-mer
sharing and so cannot say anything about order or orientation; it has no ranking use and is not a claim
about structure. Descriptive; it changes no score or rank.
"""
import argparse
import csv
import sys
from collections import defaultdict

from epi_fidelity import jaccard_distance, kmers, read_fasta

FIELDS = ("tool", "samples", "truth_bp", "predicted_bp", "cost_bp", "micro_distance", "macro_distance", "worst_sample", "worst_distance", "status")
SCALE = 1_000_000  # ground distances become integers so the flow is exact


def transport_cost(truth, pred):
    """Minimum cost, in bases, of turning one weighted set into the other. Each is a list of (mass, kmer set)."""
    mt = sum(m for m, _ in truth)
    mp = sum(m for m, _ in pred)
    if mt == 0 and mp == 0:
        return 0.0
    # Nodes: 0 source, 1..n truth, n+1..n+m pred, dummy-truth (supplies pred bases nobody sent), dummy-pred (absorbs truth bases nobody wants), sink.
    n, m = len(truth), len(pred)
    dt, dp, sink = n + m + 1, n + m + 2, n + m + 3
    graph = [[] for _ in range(sink + 1)]

    def edge(a, b, cap, cost):
        graph[a].append([b, cap, cost, len(graph[b])])
        graph[b].append([a, 0, -cost, len(graph[a]) - 1])

    for i, (mass, _) in enumerate(truth):
        edge(0, 1 + i, mass, 0)
        edge(1 + i, dp, mass, SCALE)
    edge(0, dt, mp, 0)
    for j, (mass, _) in enumerate(pred):
        edge(n + 1 + j, sink, mass, 0)
        edge(dt, n + 1 + j, mass, SCALE)
    edge(dp, sink, mt, 0)
    edge(dt, dp, min(mt, mp) if mt and mp else 0, 0)
    for i, (_, ki) in enumerate(truth):
        for j, (_, kj) in enumerate(pred):
            edge(1 + i, n + 1 + j, mt + mp, int(round(jaccard_distance(ki, kj) * SCALE)))
    total, need, cost = 0, mt + mp, 0
    while total < need:
        # Shortest path by Bellman-Ford on the residual graph (the graph is tiny).
        dist = [None] * len(graph)
        dist[0] = 0
        prev = [None] * len(graph)
        changed = True
        while changed:
            changed = False
            for a in range(len(graph)):
                if dist[a] is None:
                    continue
                for idx, (b, cap, c, _) in enumerate(graph[a]):
                    if cap > 0 and (dist[b] is None or dist[a] + c < dist[b]):
                        dist[b], prev[b], changed = dist[a] + c, (a, idx), True
        if dist[sink] is None:
            break
        push, node = need - total, sink
        while node != 0:
            a, idx = prev[node]
            push = min(push, graph[a][idx][1])
            node = a
        node = sink
        while node != 0:
            a, idx = prev[node]
            edge_ = graph[a][idx]
            edge_[1] -= push
            graph[node][edge_[3]][1] += push
            node = a
        total += push
        cost += push * dist[sink]
    return cost / SCALE


def distance(truth, pred):
    denominator = max(sum(m for m, _ in truth), sum(m for m, _ in pred))
    return 0.0 if denominator == 0 else transport_cost(truth, pred) / denominator


def by_sample(records, k):
    out = defaultdict(list)
    for name, seq in records.items():
        out[name.split("/")[0]].append((len(seq), kmers(seq, k)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth", required=True, help="FASTA of the truth plasmids named <sample>/<replicon>")
    ap.add_argument("--pred", action="append", required=True, help="tool=FASTA named <sample>/<record>; repeatable")
    ap.add_argument("--k", type=int, default=15)
    ap.add_argument("--per-sample-out", help="optional: one row per tool and sample")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    truth = by_sample(read_fasta(args.truth), args.k)
    rows, detail = [], []
    for item in args.pred:
        tool, _, path = item.partition("=")
        if not path:
            print(f"--pred expects tool=FASTA, got {item!r}", file=sys.stderr)
            return 2
        pred = by_sample(read_fasta(path), args.k)
        costs, dists, tbp, pbp = [], {}, 0, 0
        for sample in sorted(truth):
            t, p = truth[sample], pred.get(sample, [])
            cost = transport_cost(t, p)
            denominator = max(sum(m for m, _ in t), sum(m for m, _ in p))
            costs.append(cost)
            dists[sample] = cost / denominator if denominator else 0.0
            tbp += sum(m for m, _ in t)
            pbp += sum(m for m, _ in p)
            detail.append({"tool": tool, "sample": sample, "truth_bp": sum(m for m, _ in t), "predicted_bp": sum(m for m, _ in p), "cost_bp": f"{cost:.1f}", "distance": f"{dists[sample]:.4f}"})
        worst = max(dists, key=dists.get) if dists else ""
        denominator = sum(max(sum(m for m, _ in truth[s]), sum(m for m, _ in pred.get(s, []))) for s in truth)
        rows.append({"tool": tool, "samples": len(dists), "truth_bp": tbp, "predicted_bp": pbp, "cost_bp": f"{sum(costs):.1f}",
                     "micro_distance": f"{sum(costs) / denominator:.4f}" if denominator else "", "macro_distance": f"{sum(dists.values()) / len(dists):.4f}" if dists else "",
                     "worst_sample": worst, "worst_distance": f"{dists[worst]:.4f}" if worst else "", "status": "experimental"})
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if args.per_sample_out:
        with open(args.per_sample_out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=("tool", "sample", "truth_bp", "predicted_bp", "cost_bp", "distance"), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(detail)
    print(f"wrote {args.out}: {len(rows)} tool(s)")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
