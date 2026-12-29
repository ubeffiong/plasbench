#!/usr/bin/env python3
"""The posterior_graph track: the file contract, the oriented assembly graph and the validator.

A reconstruction tool that can say "I do not know" submits, next to its FASTA or bins, one JSON file
(`plasbench.posterior_graph/1`) that holds a probability for every junction it considers and a mask
of the switches it will not resolve. `posterior_graph_score.py` scores that file; `flow_posterior.py`
is a reference sampler that writes one. Both import this module.

Vocabulary
  depth           from a dp:f: or DP:f: tag, else KC:i: over the length (a relative depth), else a SPAdes `_cov_<x>` in the name
  oriented node   a GFA segment and a strand, written `name+` or `name-` (the last character is the strand)
  junction        three oriented nodes (prev, node, next) that follow each other in the graph: the pairing of
                  one way in with one way out at a segment. Written as a triple. A junction and its reverse
                  complement (next-bar, node-bar, prev-bar) are the same junction; both are stored once, in
                  the smaller of the two spellings
  switch          a segment with more than one way in or more than one way out. Only switches can be
                  ambiguous: with a single way in and out there is one junction and nothing to decide
  walk            a closed path of oriented nodes (a circular molecule)

The file (all keys below are required unless marked optional)
  contract            "plasbench.posterior_graph/1"
  sample_id           the isolate
  graph_digest        "sha256:" + the SHA-256 of the GFA file the file refers to (checked against the GFA)
  posterior_samples   how many posterior samples the probabilities rest on (an integer >= 1)
  replicons           list: replicon_id, circular, posterior_prob, copy_number_est, copy_number_ci95 [lo, hi],
                      unitigs [segment names], optional walk [oriented nodes in order],
                      abstain_regions [ {unitig_id, switch_entropy, reason, candidate_junctions [[prev,node,next],...]} ]
  junctions           list: {prev, node, next, p}; p in [0, 1] is the probability that a plasmid walk uses the junction.
                      A junction not listed has p = 0. Optional per junction: p_posterior, p_equivalence, locked
  switches            optional list: {unitig_id, switch_entropy in [0, 1], optional posterior_entropy, abstain}
                      Absent: the scorer derives an uncertainty from p alone (see posterior_graph_score.py)
  method              optional object: name, version, parameters
  diagnostics         optional object: free-form numbers and flags from the producer

Standard library only.
"""
import argparse
import hashlib
import json
import math
import re
import sys
from collections import defaultdict

CONTRACT = "plasbench.posterior_graph/1"
FLIP = {"+": "-", "-": "+"}
_SPADES_COV = re.compile(r"_cov_([0-9]+(?:\.[0-9]+)?)")


def flip(token):
    """Reverse-complement strand of an oriented node."""
    return token[:-1] + FLIP[token[-1]]


def segment(token):
    return token[:-1]


def is_oriented(token):
    return isinstance(token, str) and len(token) >= 2 and token[-1] in FLIP


def canon_triple(prev, node, nxt):
    """The smaller spelling of a junction and its reverse complement."""
    return min((prev, node, nxt), (flip(nxt), flip(node), flip(prev)))


def canon_edge(a, b):
    return min((a, b), (flip(b), flip(a)))


def norm_entropy(counts):
    """Shannon entropy of `counts`, divided by ln(number of classes seen), so 0 = one class, 1 = all equally likely."""
    counts = [c for c in counts if c > 0]
    if len(counts) < 2:
        return 0.0
    total = float(sum(counts))
    h = -sum((c / total) * math.log(c / total) for c in counts)
    return max(0.0, min(1.0, h / math.log(len(counts))))


class Graph:
    """An assembly graph with both strands: succ[x] and pred[x] hold oriented nodes."""

    def __init__(self):
        self.lengths = {}
        self.depth = {}
        self.succ = defaultdict(set)
        self.pred = defaultdict(set)
        self.digest = ""

    def add_edge(self, a, b):
        for x, y in ((a, b), (flip(b), flip(a))):
            self.succ[x].add(y)
            self.pred[y].add(x)

    def segments(self):
        return sorted(self.lengths)

    def has_edge(self, a, b):
        return b in self.succ.get(a, ())

    def is_switch(self, name):
        plus = name + "+"
        return len(self.pred.get(plus, ())) > 1 or len(self.succ.get(plus, ())) > 1

    def switches(self):
        return [n for n in self.segments() if self.is_switch(n)]

    def junctions_at(self, name):
        """Every junction at a segment, once each, in canonical spelling."""
        plus = name + "+"
        return sorted({canon_triple(a, plus, b) for a in self.pred.get(plus, ()) for b in self.succ.get(plus, ())})

    def all_junctions(self):
        out = []
        for n in self.switches():
            out.extend(self.junctions_at(n))
        return out


def read_gfa(path):
    """Read a GFA 1 file. Depth: dp:f:/DP:f:, else KC:i: / length, else a SPAdes-style `_cov_<x>` in the name."""
    with open(path, "rb") as handle:
        raw = handle.read()
    graph = Graph()
    graph.digest = "sha256:" + hashlib.sha256(raw).hexdigest()
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        f = line.rstrip("\r\n").split("\t")
        if f[0] == "S":
            if len(f) < 3:
                raise ValueError(f"GFA line {number}: a segment needs a name and a sequence")
            name = f[1]
            tag = next((x for x in f[3:] if x.startswith("LN:i:")), None)
            length = int(tag[5:]) if tag else (len(f[2]) if f[2] != "*" else None)
            if length is None or length <= 0:
                raise ValueError(f"GFA line {number}: segment {name!r} has neither a sequence nor LN:i")
            if name in graph.lengths:
                raise ValueError(f"GFA line {number}: segment {name!r} is defined twice")
            graph.lengths[name] = length
            dp = next((x for x in f[3:] if x[:5] in ("dp:f:", "DP:f:")), None)
            kc = next((x for x in f[3:] if x.startswith("KC:i:")), None)
            if dp:
                graph.depth[name] = float(dp[5:])
            elif kc:  # SPAdes 3 writes no depth tag: k-mer count over length is a relative depth (the single-copy depth is taken from it too)
                graph.depth[name] = int(kc[5:]) / length
            else:
                m = _SPADES_COV.search(name)
                if m:
                    graph.depth[name] = float(m.group(1))
        elif f[0] == "L":
            if len(f) < 5 or f[2] not in FLIP or f[4] not in FLIP:
                raise ValueError(f"GFA line {number}: a link needs from, strand, to, strand")
            graph.add_edge(f[1] + f[2], f[3] + f[4])
    for node in list(graph.succ) + list(graph.pred):
        if segment(node) not in graph.lengths:
            raise ValueError(f"GFA: a link names segment {segment(node)!r}, which has no S line")
    return graph


def read_table(path, required):
    rows = []
    with open(path, encoding="utf-8") as handle:
        header = handle.readline().rstrip("\r\n").split("\t")
        missing = [c for c in required if c not in header]
        if missing:
            raise ValueError(f"{path}: missing column(s) {', '.join(missing)}")
        for line in handle:
            if line.strip():
                rows.append(dict(zip(header, line.rstrip("\r\n").split("\t"))))
    return rows


def _num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate(doc, graph=None):
    """Return a list of problems (empty = valid). With a graph, ids, edges and the digest are checked against it."""
    errors = []
    if not isinstance(doc, dict):
        return ["the file is not a JSON object"]
    if doc.get("contract") != CONTRACT:
        errors.append(f"contract must be {CONTRACT!r}, got {doc.get('contract')!r}")
    for key in ("sample_id", "graph_digest", "posterior_samples", "replicons", "junctions"):
        if key not in doc:
            errors.append(f"missing key {key!r}")
    if errors:
        return errors
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", str(doc["graph_digest"])):
        errors.append("graph_digest must be 'sha256:' followed by 64 hex digits")
    elif graph is not None and doc["graph_digest"] != graph.digest:
        errors.append("graph_digest does not match the GFA given: the file refers to a different graph")
    ps = doc["posterior_samples"]
    if isinstance(ps, bool) or not isinstance(ps, int) or ps < 1:
        errors.append("posterior_samples must be an integer >= 1")

    def known_token(token, where):
        if not is_oriented(token):
            errors.append(f"{where}: {token!r} is not an oriented node (name followed by + or -)")
            return False
        if graph is not None and segment(token) not in graph.lengths:
            errors.append(f"{where}: segment {segment(token)!r} is not in the graph")
            return False
        return True

    def known_triple(triple, where):
        if not (isinstance(triple, (list, tuple)) and len(triple) == 3):
            errors.append(f"{where}: a junction is three oriented nodes")
            return False
        if not all(known_token(t, where) for t in triple):
            return False
        if graph is not None and not (graph.has_edge(triple[0], triple[1]) and graph.has_edge(triple[1], triple[2])):
            errors.append(f"{where}: {list(triple)} does not follow the graph's links")
            return False
        return True

    seen = set()
    if not isinstance(doc["junctions"], list):
        errors.append("junctions must be a list")
    else:
        for i, j in enumerate(doc["junctions"]):
            where = f"junctions[{i}]"
            if not isinstance(j, dict) or not all(k in j for k in ("prev", "node", "next", "p")):
                errors.append(f"{where}: needs prev, node, next and p")
                continue
            if not _num(j["p"]) or not 0.0 <= j["p"] <= 1.0:
                errors.append(f"{where}: p must be a number in [0, 1]")
            if known_triple((j["prev"], j["node"], j["next"]), where):
                key = canon_triple(j["prev"], j["node"], j["next"])
                if key in seen:
                    errors.append(f"{where}: junction listed twice (a junction and its reverse complement are the same)")
                seen.add(key)
    if not isinstance(doc["replicons"], list):
        errors.append("replicons must be a list")
    else:
        ids = set()
        for i, r in enumerate(doc["replicons"]):
            where = f"replicons[{i}]"
            if not isinstance(r, dict):
                errors.append(f"{where}: not an object")
                continue
            for key in ("replicon_id", "circular", "posterior_prob", "copy_number_est", "copy_number_ci95", "unitigs"):
                if key not in r:
                    errors.append(f"{where}: missing {key!r}")
            if r.get("replicon_id") in ids:
                errors.append(f"{where}: replicon_id {r.get('replicon_id')!r} is repeated")
            ids.add(r.get("replicon_id"))
            if "circular" in r and not isinstance(r["circular"], bool):
                errors.append(f"{where}: circular must be true or false")
            if "posterior_prob" in r and (not _num(r["posterior_prob"]) or not 0.0 <= r["posterior_prob"] <= 1.0):
                errors.append(f"{where}: posterior_prob must be in [0, 1]")
            ci = r.get("copy_number_ci95")
            est = r.get("copy_number_est")
            if ci is not None:
                if not (isinstance(ci, list) and len(ci) == 2 and all(_num(x) for x in ci) and ci[0] <= ci[1]):
                    errors.append(f"{where}: copy_number_ci95 must be [low, high] with low <= high")
                elif _num(est) and not ci[0] - 1e-9 <= est <= ci[1] + 1e-9:
                    errors.append(f"{where}: copy_number_est lies outside copy_number_ci95")
            if "copy_number_est" in r and (not _num(est) or est < 0):
                errors.append(f"{where}: copy_number_est must be a number >= 0")
            unitigs = r.get("unitigs")
            if not isinstance(unitigs, list) or not unitigs:
                errors.append(f"{where}: unitigs must be a non-empty list of segment names")
                unitigs = []
            elif graph is not None:
                for name in unitigs:
                    if name not in graph.lengths:
                        errors.append(f"{where}: unitig {name!r} is not in the graph")
            for k, step in enumerate(r.get("walk", []) or []):
                known_token(step, f"{where}.walk[{k}]")
            for k, region in enumerate(r.get("abstain_regions", []) or []):
                w2 = f"{where}.abstain_regions[{k}]"
                if not isinstance(region, dict) or "unitig_id" not in region or "switch_entropy" not in region:
                    errors.append(f"{w2}: needs unitig_id and switch_entropy")
                    continue
                if not _num(region["switch_entropy"]) or not 0.0 <= region["switch_entropy"] <= 1.0:
                    errors.append(f"{w2}: switch_entropy must be in [0, 1]")
                if unitigs and region["unitig_id"] not in unitigs:
                    errors.append(f"{w2}: unitig {region['unitig_id']!r} is not one of the replicon's unitigs")
                for c, triple in enumerate(region.get("candidate_junctions", []) or []):
                    known_triple(triple, f"{w2}.candidate_junctions[{c}]")
    sw = doc.get("switches", [])
    if not isinstance(sw, list):
        errors.append("switches must be a list")
    else:
        for i, s in enumerate(sw):
            where = f"switches[{i}]"
            if not isinstance(s, dict) or "unitig_id" not in s or "switch_entropy" not in s:
                errors.append(f"{where}: needs unitig_id and switch_entropy")
                continue
            if not _num(s["switch_entropy"]) or not 0.0 <= s["switch_entropy"] <= 1.0:
                errors.append(f"{where}: switch_entropy must be in [0, 1]")
            if graph is not None and s["unitig_id"] not in graph.lengths:
                errors.append(f"{where}: segment {s['unitig_id']!r} is not in the graph")
    return errors


def junction_probabilities(doc):
    """{canonical triple: p} from a validated file."""
    return {canon_triple(j["prev"], j["node"], j["next"]): float(j["p"]) for j in doc["junctions"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a posterior_graph file against the contract and, with --gfa, against the graph.")
    ap.add_argument("file")
    ap.add_argument("--gfa", help="the assembly graph the file refers to (checks ids, links and the digest)")
    args = ap.parse_args(argv)
    try:
        graph = read_gfa(args.gfa) if args.gfa else None
        with open(args.file, encoding="utf-8") as handle:
            doc = json.load(handle)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    errors = validate(doc, graph)
    if errors:
        for e in errors[:50]:
            print(f"INVALID: {e}")
        if len(errors) > 50:
            print(f"... and {len(errors) - 50} more")
        return 1
    print(f"OK: {args.file} follows {CONTRACT}" + ("" if graph else " (graph not checked: no --gfa)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
