#!/usr/bin/env python3
"""
pefr_graph.py -- the graph-level cycle model of PEFR stage 3: which closed walks the assembly graph and the bridging evidence settle, and a conditional reconstruction (docs/PEFR.md).

The posterior-graph track samples copy numbers over closed walks; this module asks a narrower question that no sampler's entropy can answer for it: is the PAIRING of a repeat's
entrances and exits known? An oriented segment r with two or more predecessors and two or more successors is a SWITCH. Reads (or a spanning technology) can tell which predecessor goes with
which successor only if they span r: a short-read pair spans it when r is shorter than the insert reach, a long read when it is longer than r plus the flank it needs. A pairing
(p, r, s) with at least MIN_SUPPORT reads is BRIDGED. Without bridges, a switch of k entrances has up to k! pairings that give the same copy numbers: the structure is not identifiable from the
data, whatever the sampler's entropy says.

  switch r:      resolved          every predecessor is paired with a bridged successor, uniquely
                 partly_resolved   some predecessors are
                 ambiguous         none is, and r is longer than the short-read reach
                 short_bridgeable  r is shorter than the reach, so read pairs can settle it (reported, not assumed settled)
  identifiability of the isolate: not_identifiable if any switch is ambiguous; supported_not_unique if any is partly_resolved; resolved if every switch is resolved or there is none.

Walks. Simple cycles of the oriented graph (at most MAX_CYCLES, at most MAX_LENGTH segments) that are plasmid candidates (no member is chromosome-like: a copy ratio between CHROMOSOME_LOW
and CHROMOSOME_HIGH on a segment of at least CHROMOSOME_MIN bases) are examined; each passage through a switch is a pairing. A cycle is LOCKED when every pairing it uses is bridged (or
is the only pairing the switch allows), and ABSTAINED otherwise, with the other pairings at the same switches named as its alternatives. Only locked cycles are written as a reconstruction.
Nothing is chosen between alternatives: where the evidence does not decide, the module abstains and says which evidence would (a long read, a Hi-C contact, a junction PCR).
"""
import hashlib
import re

MIN_SUPPORT = 2
MAX_CYCLES = 2000
MAX_LENGTH = 16
CHROMOSOME_LOW, CHROMOSOME_HIGH, CHROMOSOME_MIN = 0.6, 1.6, 5000
_COMP = str.maketrans("ACGTacgtNn", "TGCAtgcaNn")


def flip(node):
    return (node[0], "-" if node[1] == "+" else "+")


def read_gfa(path):
    """{"segments": {name: {"length", "depth", "seq"}}, "succ": {oriented node: set of oriented nodes}, "pred": the reverse}. Every link is also entered as its reverse complement."""
    segments, succ, pred = {}, {}, {}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            f = line.rstrip("\n").split("\t")
            if f[0] == "S" and len(f) > 2:
                depth = None
                for tag in f[3:]:
                    if tag.upper().startswith("DP:F:"):
                        depth = float(tag[5:])
                if depth is None:
                    m = re.search(r"cov_([0-9.]+)", f[1])
                    depth = float(m.group(1)) if m else None
                seq = f[2] if f[2] != "*" else ""
                segments[f[1]] = {"length": len(seq), "depth": depth, "seq": seq}
            elif f[0] == "L" and len(f) >= 5:
                a, b = (f[1], f[2]), (f[3], f[4])
                for x, y in ((a, b), (flip(b), flip(a))):
                    succ.setdefault(x, set()).add(y)
                    pred.setdefault(y, set()).add(x)
    return {"segments": segments, "succ": succ, "pred": pred}


def read_bridges(rows):
    """{(prev, node, next): support} from the rows of benchmark.pefr_bridges.tsv for one sample (prev, node, next as `name+` or `name-`). The reverse triple is added."""
    out = {}
    parse = lambda t: (t[:-1], t[-1])
    for r in rows:
        try:
            p, n, s, k = parse(r["prev"]), parse(r["node"]), parse(r["next"]), int(float(r["support"]))
        except (KeyError, ValueError):
            continue
        for key in ((p, n, s), (flip(s), flip(n), flip(p))):
            out[key] = max(out.get(key, 0), k)
    return out


def switches(graph, reach, bridges, min_support=MIN_SUPPORT):
    """[{"node", "length", "predecessors", "successors", "pairings", "bridged", "state"}] for every oriented switch whose forward orientation is canonical (name sorted first)."""
    out, seen = [], set()
    for node in sorted(set(graph["succ"]) | set(graph["pred"])):
        preds, succs = sorted(graph["pred"].get(node, ())), sorted(graph["succ"].get(node, ()))
        if len(preds) < 2 or len(succs) < 2 or node[0] in seen:
            continue
        seen.add(node[0])
        length = graph["segments"].get(node[0], {}).get("length", 0)
        bridged = {(p, s) for p in preds for s in succs if bridges.get((p, node, s), 0) >= min_support}
        paired = {p for p, _ in bridged}
        unique = all(len({s for q, s in bridged if q == p}) == 1 for p in paired)
        if length and length < reach and not bridged:
            state = "short_bridgeable"
        elif paired == set(preds) and unique:
            state = "resolved"
        elif paired:
            state = "partly_resolved"
        else:
            state = "ambiguous"
        out.append({"node": node, "length": length, "predecessors": preds, "successors": succs, "pairings": min(10 ** 6, _factorial(min(len(preds), len(succs)))),
                    "bridged": sorted(bridged), "state": state})
    return out


def _factorial(n):
    r = 1
    for i in range(2, n + 1):
        r *= i
    return r


def identifiability(switch_rows):
    if not switch_rows:
        return "resolved", "no repeat switch in the graph"
    states = {s["state"] for s in switch_rows}
    if "ambiguous" in states:
        n = sum(1 for s in switch_rows if s["state"] == "ambiguous")
        return "not_identifiable", f"{n} repeat switch(es) whose entrances and exits no read spans, so their pairing is not known"
    if "partly_resolved" in states or "short_bridgeable" in states:
        return "supported_not_unique", "some switches are only partly bridged or are short enough for read pairs to settle but were not"
    return "resolved", "every repeat switch is bridged"


def chromosome_like(graph, ratios):
    return {n for n, s in graph["segments"].items() if s["length"] >= CHROMOSOME_MIN and CHROMOSOME_LOW <= ratios.get(n, 99) <= CHROMOSOME_HIGH}


def cycles(graph, limit=MAX_CYCLES, max_length=MAX_LENGTH):
    """Simple cycles of the oriented graph, each once (rotation and strand collapsed), as tuples of oriented nodes; True when the enumeration was cut short."""
    found, keys, cut = [], set(), False
    nodes = sorted(set(graph["succ"]))
    index = {n: i for i, n in enumerate(nodes)}

    def canon(path):
        rot = [tuple(path[i:] + path[:i]) for i in range(len(path))]
        rev = [tuple(flip(x) for x in reversed(p)) for p in rot]
        return min(rot + rev)

    def walk(start, node, path, on):
        nonlocal cut
        if len(found) >= limit:
            cut = True
            return
        for nxt in sorted(graph["succ"].get(node, ())):
            if nxt == start:
                key = canon(path)
                if key not in keys:
                    keys.add(key)
                    found.append(key)
            elif nxt not in on and index.get(nxt, -1) > index[start] and len(path) < max_length:
                on.add(nxt)
                walk(start, nxt, path + [nxt], on)
                on.discard(nxt)
    for start in nodes:
        walk(start, start, [start], {start})
    return found, cut


def walks(graph, switch_rows, bridges, ratios, min_support=MIN_SUPPORT):
    """[{"id", "segments", "length", "state" (locked / abstained), "reason", "alternatives", "copy_ratio"}] for the plasmid-candidate cycles."""
    chrom = chromosome_like(graph, ratios)
    by_name = {s["node"][0]: s for s in switch_rows}
    found, cut = cycles(graph)
    out, seen = [], set()
    for cyc in found:
        names = [n for n, _ in cyc]
        if any(n in chrom for n in names):
            continue
        key = tuple(sorted(set(names)))
        passages, open_at, alts = [], [], []
        for i, node in enumerate(cyc):
            sw = by_name.get(node[0])
            if sw is None:
                continue
            p, s = cyc[i - 1], cyc[(i + 1) % len(cyc)]
            ok = bridges.get((p, node, s), 0) >= min_support
            passages.append((p, node, s, ok))
            if not ok:
                open_at.append(node[0])
                alts += [f"{a[0]}>{node[0]}>{b[0]}" for a in sw["predecessors"] for b in sw["successors"] if (a[0], b[0]) != (p[0], s[0])]
        length = sum(graph["segments"][n]["length"] for n in names)
        depths = [(graph["segments"][n]["length"], ratios.get(n)) for n in names if n not in by_name and ratios.get(n) is not None]
        ratio = sum(l * r for l, r in depths) / sum(l for l, _ in depths) if depths else None
        wid = "w_" + hashlib.sha256(">".join(f"{n}{o}" for n, o in cyc).encode()).hexdigest()[:8]
        out.append({"id": wid, "cycle": cyc, "segments": names, "length": length, "state": "locked" if not open_at else "abstained",
                    "reason": "every repeat passage is bridged" if not open_at else "passes " + ", ".join(sorted(set(open_at))) + " with no read spanning the pairing",
                    "alternatives": sorted(set(alts))[:8], "copy_ratio": ratio})
    return out, cut


def sequence_of(graph, cycle):
    """The walk's sequence: the segments in order, each reverse-complemented when traversed on the minus strand, joined with no overlap (0M links)."""
    parts = []
    for name, sign in cycle:
        s = graph["segments"][name]["seq"]
        parts.append(s if sign == "+" else s.translate(_COMP)[::-1])
    return "".join(parts)


def locked_share(segment_set, walk_rows, graph):
    """For one prediction's segments: the share of their bases that lie in the single best locked walk (1 means one molecule explains them all). None without a locked walk or segments."""
    total = sum(graph["segments"][n]["length"] for n in segment_set if n in graph["segments"])
    if not total:
        return None
    best = 0
    for w in walk_rows:
        if w["state"] != "locked":
            continue
        best = max(best, sum(graph["segments"][n]["length"] for n in set(w["segments"]) & set(segment_set)))
    return best / total if best else 0.0
