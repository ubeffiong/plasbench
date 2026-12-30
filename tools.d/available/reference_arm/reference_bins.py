#!/usr/bin/env python3
"""Reference arm (Track P): plasmid bins from an assembly graph by exact optimisation, standard library only.

This is a labelled reference arm for PlasBench, not a competitor claim and not a vote. It is off by default, benchmarked like any other
tool on data it never trained on (it has no training), and never feeds a score, a rank or a consensus. Its job is to show how much of a
tool's score an exact, deterministic method on the same graph already reaches, so a reader can tell a hard instance from a weak tool.

Method (every step deterministic; work is counted in nodes, never in seconds):
  1. Read the GFA: segment length and depth (dp/DP tag, else `cov_` in the name), links (orientation ignored, stated below).
  2. Chromosome depth = the length-weighted median depth of all segments; a segment is a plasmid candidate when its depth is at least
     `--depth-ratio` times that, or when it is a self-linked circular segment of at least `--min-cycle-bp`.
  3. Inside each connected component of the candidate subgraph, list every simple cycle (a circular plasmid) within `--node-limit`
     search nodes, score it by length times depth consistency (1 - CV/`--cv-max`, floored at 0) and pick the node-disjoint set of cycles
     with the highest total score by branch and bound (set packing). A cycle shorter than `--min-cycle-bp` is not considered.
  4. Candidate segments left over stay together as one bin per connected component of the leftovers (the connected-components
     fallback, which is also the baseline this arm must beat).
Every bin carries its method: `cycle_exact` (the packing finished), `cycle_work_limit` (a limit was reached; the best set found is
kept and the status says so), `component_fallback`. Bin labels are canonical (sorted by the smallest segment name in the bin).

Stated limits: link orientation is ignored (a cycle in the undirected graph may not be a consistent walk); repeats are not shared
between bins (cycles are node-disjoint, so a shared transposon goes to the best cycle only); a plasmid at the chromosome's depth is
not a candidate; no marker or replicon evidence is used, and no output of any benchmarked tool is read.

  python3 reference_bins.py --graph assembly.gfa [--contigs contigs.fasta] --out run/bins.tsv [--depth-ratio 1.3] [--node-limit 200000]
"""
import argparse
import json
import os
import re
import sys

MAX_PACKED_CYCLES = 400


def _number(text):
    """float(text), or None when it is not a finite non-negative number (a bad depth tag must not stop the run or invent a depth)."""
    try:
        value = float(text)
    except ValueError:
        return None
    return value if value == value and value not in (float("inf"), float("-inf")) and value >= 0 else None


def read_gfa(path):
    """(segments {name: (length, depth)}, links [(a, b)]) from a GFA file; depth is None when no valid tag or name carries one.

    A segment name that appears twice raises ValueError: the second line would silently replace the first and change the graph."""
    segments, links = {}, []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            f = line.rstrip("\r\n").split("\t")
            if f[0] == "S" and len(f) >= 3:
                name, seq, length, depth = f[1], f[2], None, None
                for tag in f[3:]:
                    if tag.startswith("LN:i:"):
                        try:
                            length = max(0, int(tag[5:]))
                        except ValueError:
                            length = None
                    elif tag[:5] in ("dp:f:", "DP:f:"):
                        depth = _number(tag[5:])
                if length is None:
                    length = len(seq) if seq != "*" else 0
                if depth is None:
                    m = re.search(r"cov_([0-9.]+)", name)
                    depth = _number(m.group(1)) if m else None
                if name in segments:
                    raise ValueError(f"{path}: segment {name!r} appears twice")
                segments[name] = (length, depth)
            elif f[0] == "L" and len(f) >= 5:
                links.append((f[1], f[3]))
    return segments, links


def read_ids(path):
    ids = set()
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                ids.add(line[1:].split()[0])
    return ids


def weighted_median_depth(segments):
    rows = sorted((depth, length) for length, depth in segments.values() if depth is not None)
    total = sum(length for _, length in rows)
    if not rows or total <= 0:
        return None
    acc = 0.0
    for depth, length in rows:
        acc += length
        if acc >= total / 2:
            return depth
    return rows[-1][0]


def candidates(segments, links, depth_ratio, min_cycle_bp):
    chrom = weighted_median_depth(segments)
    self_loop = {a for a, b in links if a == b}
    out = set()
    for name, (length, depth) in segments.items():
        if depth is not None and chrom and depth >= depth_ratio * chrom:
            out.add(name)
        elif name in self_loop and length >= min_cycle_bp:
            out.add(name)
    return out, chrom


def components(nodes, adjacency):
    seen, out = set(), []
    for start in sorted(nodes):
        if start in seen:
            continue
        stack, comp = [start], []
        seen.add(start)
        while stack:
            u = stack.pop()
            comp.append(u)
            for v in sorted(adjacency.get(u, ())):
                if v in nodes and v not in seen:
                    seen.add(v)
                    stack.append(v)
        out.append(sorted(comp))
    return out


def simple_cycles(comp, adjacency, budget):
    """Every simple cycle of the component as a sorted tuple of nodes, within `budget` search nodes: (cycles, work, capped)."""
    members = set(comp)
    cycles, work, capped = set(), 0, False
    for start in comp:
        if start in adjacency.get(start, ()):
            cycles.add((start,))                  # a segment linked to itself is a circular molecule on its own, also when other candidates touch it
        stack = [(start, [start], {start})]
        while stack:
            u, path, onpath = stack.pop()
            for v in sorted(adjacency.get(u, ()), reverse=True):
                if v not in members or v < start:
                    continue
                work += 1
                if work > budget:
                    return sorted(cycles), work, True
                if v == start and len(path) >= 3:
                    cycles.add(tuple(sorted(path)))
                elif v not in onpath and v != start:
                    stack.append((v, path + [v], onpath | {v}))
        # a two-node cycle needs a double link; undirected links collapse to one, so it is not a cycle
    return sorted(cycles), work, capped


def cycle_score(cycle, segments, min_cycle_bp, cv_max):
    total = sum(segments[n][0] for n in cycle)
    if total < min_cycle_bp:
        return 0.0
    depths = [(segments[n][0], segments[n][1]) for n in cycle if segments[n][1] is not None]
    if not depths:
        return float(total) * 0.5
    mean = sum(l * d for l, d in depths) / sum(l for l, _ in depths)
    var = sum(l * (d - mean) ** 2 for l, d in depths) / sum(l for l, _ in depths)
    cv = (var ** 0.5) / mean if mean > 0 else 1.0
    return float(total) * max(0.0, 1.0 - cv / cv_max)


def pack(cycles, scores, budget):
    """Node-disjoint set of cycles with the highest total score by branch and bound: (chosen, work, capped)."""
    order = sorted((c for c in cycles if scores[c] > 0), key=lambda c: (-scores[c], c))
    truncated = len(order) > MAX_PACKED_CYCLES          # the search recurses once per cycle: keep the best-scoring ones and say so
    order = order[:MAX_PACKED_CYCLES]
    suffix = [0.0] * (len(order) + 1)
    for i in range(len(order) - 1, -1, -1):
        suffix[i] = suffix[i + 1] + scores[order[i]]
    best, best_set, work, capped = 0.0, [], 0, False

    def go(i, used, total, chosen):
        nonlocal best, best_set, work, capped
        if capped:
            return
        if total > best:
            best, best_set = total, list(chosen)
        if i == len(order) or total + suffix[i] <= best + 1e-9:
            return
        work += 1
        if work > budget:
            capped = True
            return
        c = order[i]
        if not (used & set(c)):
            chosen.append(c)
            go(i + 1, used | set(c), total + scores[c], chosen)
            chosen.pop()
        go(i + 1, used, total, chosen)

    go(0, frozenset(), 0.0, [])
    return best_set, work, capped or truncated


def build(segments, links, allowed, depth_ratio, min_cycle_bp, cv_max, node_limit):
    if allowed is not None:
        segments = {n: v for n, v in segments.items() if n in allowed}
        links = [(a, b) for a, b in links if a in segments and b in segments]
    adjacency = {}
    for a, b in links:
        adjacency.setdefault(a, set()).add(b)
        adjacency.setdefault(b, set()).add(a)
    cand, chrom = candidates(segments, links, depth_ratio, min_cycle_bp)
    bins, work_total, capped_any = [], 0, False
    for comp in components(cand, adjacency):
        cycles, w1, cap1 = simple_cycles(comp, adjacency, node_limit)
        scores = {c: cycle_score(c, segments, min_cycle_bp, cv_max) for c in cycles}
        chosen, w2, cap2 = pack(cycles, scores, node_limit)
        work_total += w1 + w2
        capped = cap1 or cap2
        capped_any = capped_any or capped
        used = set()
        for c in chosen:
            bins.append((list(c), "cycle_work_limit" if capped else "cycle_exact"))
            used |= set(c)
        rest = set(comp) - used
        for part in components(rest, adjacency):
            bins.append((part, "component_fallback"))
    bins.sort(key=lambda b: min(b[0]))
    return bins, {"chromosome_depth": chrom, "candidates": len(cand), "segments": len(segments), "work": work_total, "work_limit_reached": capped_any}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--graph", required=True)
    parser.add_argument("--contigs", default="")
    parser.add_argument("--out", required=True)
    parser.add_argument("--depth-ratio", type=float, default=1.3)
    parser.add_argument("--min-cycle-bp", type=int, default=1000)
    parser.add_argument("--cv-max", type=float, default=0.5)
    parser.add_argument("--node-limit", type=int, default=200000)
    args = parser.parse_args(argv)
    segments, links = read_gfa(args.graph)
    allowed = read_ids(args.contigs) if args.contigs else None
    if allowed and segments and not (allowed & set(segments)):
        print(f"[reference_arm] none of the {len(allowed)} contig id(s) in {args.contigs} matches a segment name of {args.graph}; the graph and the contigs are not from the same assembly", file=sys.stderr)
        return 2
    bins, card = build(segments, links, allowed, args.depth_ratio, args.min_cycle_bp, args.cv_max, args.node_limit)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as handle:
        handle.write("contig_id\tplasmid_bin\tmethod\n")
        for i, (members, method) in enumerate(bins, 1):
            for name in sorted(members):
                handle.write(f"{name}\treference_arm_{i}\t{method}\n")
    card.update(algorithm="reference_arm (cycle set packing, connected-components fallback)", bins=len(bins),
                parameters={"depth_ratio": args.depth_ratio, "min_cycle_bp": args.min_cycle_bp, "cv_max": args.cv_max, "node_limit": args.node_limit},
                status="work_limit_reached" if card["work_limit_reached"] else "ok",
                notes="Reference arm: never a vote, never in scoring. Orientation ignored; repeats not shared between bins.")
    with open(os.path.splitext(args.out)[0] + ".card.json", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(card, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"[reference_arm] {len(bins)} bin(s) from {card['candidates']}/{card['segments']} candidate segment(s); status {card['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
