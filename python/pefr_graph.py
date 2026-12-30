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
BRIDGE_SHARE = 0.10     # a pairing is bridged only when it holds at least this share of the reads that enter the repeat from the same entrance
MAX_CYCLES = 2000
MAX_LENGTH = 16
MAX_STEPS = 300000      # node expansions the cycle search may spend, whatever it has found: a dense graph has astronomically many paths and few cycles
CHROMOSOME_LOW, CHROMOSOME_HIGH, CHROMOSOME_MIN = 0.6, 1.6, 5000
_COMP = str.maketrans("ACGTacgtNn", "TGCAtgcaNn")


def flip(node):
    return (node[0], "-" if node[1] == "+" else "+")


def _finite(text):
    """A finite number of at least 0 from a tag or a name, else None (a depth of nan, inf or -3 is a fault in the file, not a depth)."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if value == value and 0 <= value < float("inf") else None


def _overlap(field):
    """The overlap of a link in bases: '0M' and '*' are 0; 'nM' is n; any other CIGAR (an insertion, a deletion) is None, which no sequence is built across."""
    m = re.fullmatch(r"(\d+)M", field or "*")
    return int(m.group(1)) if m else (0 if (field or "*") == "*" else None)


def read_gfa(path):
    """{"segments": {name: {"length", "depth", "seq"}}, "succ": {oriented node: set of oriented nodes}, "pred": the reverse, "overlap": {(oriented node, oriented node): bases or None}, "dropped": {...}}.
    Every link is also entered as its reverse complement. A segment's length is its sequence, or the LN tag when the sequence is '*'. A link whose end is not a segment of the file, whose orientation is
    not + or -, or that overlaps by more than either segment holds, is dropped and counted in "dropped" (walking it would fail or give a wrong sequence); a second S line of the same name is dropped too."""
    segments, links = {}, []
    dropped = {"duplicate_segments": 0, "dangling_links": 0, "bad_orientation": 0, "overlap_too_long": 0}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            f = line.rstrip("\r\n").split("\t")
            if f[0] == "S" and len(f) > 2:
                if f[1] in segments:
                    dropped["duplicate_segments"] += 1
                    continue
                depth, tagged = None, None
                for tag in f[3:]:
                    if tag.upper().startswith("DP:F:"):
                        depth = _finite(tag[5:])
                    elif tag.upper().startswith("LN:I:"):
                        tagged = _finite(tag[5:])
                if depth is None:
                    m = re.search(r"cov_([0-9]+(?:\.[0-9]+)?)", f[1])
                    depth = _finite(m.group(1)) if m else None
                seq = f[2] if f[2] != "*" else ""
                segments[f[1]] = {"length": len(seq) if seq else int(tagged or 0), "depth": depth, "seq": seq}
            elif f[0] == "L" and len(f) >= 5:
                links.append(f)
    succ, pred, overlap = {}, {}, {}
    for f in links:
        if f[2] not in ("+", "-") or f[4] not in ("+", "-"):
            dropped["bad_orientation"] += 1
            continue
        if f[1] not in segments or f[3] not in segments:
            dropped["dangling_links"] += 1
            continue
        o = _overlap(f[5] if len(f) > 5 else "*")
        if o and o > min(segments[f[1]]["length"], segments[f[3]]["length"]):
            dropped["overlap_too_long"] += 1
            continue
        a, b = (f[1], f[2]), (f[3], f[4])
        for x, y in ((a, b), (flip(b), flip(a))):
            succ.setdefault(x, set()).add(y)
            pred.setdefault(y, set()).add(x)
            overlap[(x, y)] = o if overlap.get((x, y), o) == o else None       # two links between the same pair that disagree: no sequence is built across it
    return {"segments": segments, "succ": succ, "pred": pred, "overlap": overlap, "dropped": dropped}


def read_bridges(rows):
    """{(prev, node, next): support} from the rows of benchmark.pefr_bridges.tsv for one sample (prev, node, next as `name+` or `name-`). The reverse triple is added."""
    out = {}
    parse = lambda t: (t[:-1], t[-1])
    for r in rows:
        try:
            p, n, s, k = parse(r["prev"]), parse(r["node"]), parse(r["next"]), int(float(r["support"]))
        except (KeyError, ValueError, OverflowError, IndexError):     # a missing column, a support that is text, nan or infinity, an empty name
            continue
        if k < 0:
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
        bridged = set()
        for p in preds:
            seen_p = {s: bridges.get((p, node, s), 0) for s in succs}
            total_p = sum(seen_p.values())
            # enough reads, and a real share of the reads that enter this repeat from p: at long-read depth of hundreds a handful of chimeric reads (about 1 %) would otherwise "bridge" a false pairing
            bridged |= {(p, s) for s, n in seen_p.items() if n >= min_support and n >= BRIDGE_SHARE * total_p}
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
    found, keys, cut, steps = [], set(), False, [0]
    nodes = sorted(set(graph["succ"]))
    index = {n: i for i, n in enumerate(nodes)}

    def canon(path):
        rot = [tuple(path[i:] + path[:i]) for i in range(len(path))]
        rev = [tuple(flip(x) for x in reversed(p)) for p in rot]
        return min(rot + rev)

    def walk(start, node, path, on):
        nonlocal cut
        steps[0] += 1
        if len(found) >= limit or steps[0] > MAX_STEPS:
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
        overlaps = [graph.get("overlap", {}).get((cyc[i - 1], cyc[i]), 0) for i in range(len(cyc))]
        length = sum(graph["segments"][n]["length"] for n in names) - (sum(overlaps) if None not in overlaps else 0)
        depths = [(graph["segments"][n]["length"], ratios.get(n)) for n in names if n not in by_name and ratios.get(n) is not None]
        ratio = sum(l * r for l, r in depths) / sum(l for l, _ in depths) if depths and sum(l for l, _ in depths) else None
        wid = "w_" + hashlib.sha256(">".join(f"{n}{o}" for n, o in cyc).encode()).hexdigest()[:8]
        out.append({"id": wid, "cycle": cyc, "segments": names, "length": length, "state": "locked" if not open_at else "abstained",
                    "reason": "every repeat passage is bridged" if not open_at else "passes " + ", ".join(sorted(set(open_at))) + " with no read spanning the pairing",
                    "alternatives": sorted(set(alts))[:8], "copy_ratio": ratio})
    return out, cut


def sequence_of(graph, cycle):
    """The walk's sequence, or None when it cannot be built correctly: each segment in order (reverse-complemented when traversed on the minus strand) with the overlap of the link into it taken off, and
    the overlap of the closing link taken off the end, so a circular walk of segments a and b joined by 77M links is len(a) + len(b) - 154 bases. None when a segment has no sequence or a link has an
    overlap that is not plain matches (an insertion or a deletion), because writing the segments end to end would invent or repeat bases."""
    overlaps = [graph.get("overlap", {}).get((cycle[i - 1], cycle[i]), 0) for i in range(len(cycle))]
    if not cycle or None in overlaps or any(not graph["segments"].get(n, {}).get("seq") for n, _ in cycle):
        return None
    parts = []
    for i, (name, sign) in enumerate(cycle):
        s = graph["segments"][name]["seq"]
        s = s if sign == "+" else s.translate(_COMP)[::-1]
        parts.append(s if i == 0 else s[overlaps[i]:])
    joined = "".join(parts)
    return joined[:len(joined) - overlaps[0]] if overlaps[0] else joined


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
