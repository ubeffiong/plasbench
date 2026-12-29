#!/usr/bin/env python3
"""Reference sampler for the posterior_graph track: copy numbers of closed walks on an assembly graph.

This is a baseline that shows the track can be filled, and the engine the identifiability tests use. It is
small and honest about what it is not (see "Not built"). It is not a recommended reconstruction tool.

Model (the notation of README.md, "Posterior-graph track")
  A closed walk p is a circular molecule: a list of oriented segments. w_p in {0..W} is how many copies of p
  the cell holds. The copy number of segment u contributed by plasmids is  a_u = sum_p n_{p,u} w_p,
  where n_{p,u} is how many times p passes through u (either strand). Flow is conserved by construction,
  because every p is a closed walk; a segment's copies are the sum of the walks through it.

  Energy (negative log posterior, in nats)
      E(w) = sum_u psi_depth(u, a_u)  +  sum_t psi_link(t, F_t)  +  [ lambda * #{p: w_p>0} + sum_{p: w_p>0} psi_bio(p) ]
             \\________ data: E_data _______________________/      \\_______ complexity and biology: E_prior ______/
  psi_depth  The chromosome contributes c in {0,1,2} copies to a segment inside the chromosome component and 0
             elsewhere (prior pi_c, summed out). The observed read count n_u = depth_u * length_u / read_length
             follows a negative binomial with mean (rho (c + a_u) + eps) length_u / read_length and dispersion alpha:
                 psi_depth(u, a) = - log sum_c pi_c NB(n_u ; mean_u(c + a), alpha)        (inside the chromosome)
                 psi_depth(u, a) = - log NB(n_u ; mean_u(a), alpha)                        (outside it)
             rho is the single-copy depth: the length-weighted median depth of the chromosome component.
  psi_link   Optional physical linkage (long reads, mate spans, Hi-C): for a listed junction t with s_t reads
             bridging it, s_t ~ Poisson(kappa F_t + eps_l), F_t = sum_p m_{p,t} w_p (the copies of walks using t).
  lambda     complexity penalty per plasmid in use, default max(2, 0.5 ln N) with N the segments modelled (MDL/BIC).
  psi_bio    optional: -beta_rep if the walk holds a replicon or relaxase locus, +beta_core per core-gene marker.

Two ensembles are sampled from the same chains' code:
  posterior     target  exp(-E_data - E_prior)      what the model believes, parsimony included
  equivalence   target  exp(-E_data)                every decomposition the DATA cannot tell apart, flat over complexity
The equivalence ensemble is the identifiability measure. Two plasmids that share a repeat R (x R and y R) give the
same segment copy numbers as the single concatemer (x R y R): the data fit either, and the parsimony prior would pick
one and report it with false certainty. So the abstention mask uses the equivalence entropy, and the reported junction
probability p is the equivalence marginal at any switch the data cannot resolve.

  Switch entropy H_u: at a switch segment u, each sample has a configuration, the set of junctions at u that some
  plasmid walk uses. H_u is the Shannon entropy of the configurations over the samples, divided by ln(number of
  configurations seen), so 0 means one configuration and 1 means all seen are equally likely. It is computed over
  junctions (a way in paired with a way out), not edge flows: the two readings of a shared repeat use the same edges.

Moves (all symmetric, so plain Metropolis is correct): change one walk's copies by +-k; transfer k copies between two
walks; merge (p, q -> p+q) or split a compound walk, which keeps every segment's copy number and so moves along
the likelihood-equivalent set that single-walk moves cross only through bad states.

Not built (the README says so too): sequence or protein encoders, mobilome language models, GC correction (depth
is taken as given), methylation, Hi-C modelling beyond the link table, parallel tempering or GFlowNets, closed
walks that merge more than two simple cycles, and any chromosome walk. Enumeration is bounded; when it is cut
short the file says so and every switch abstains.

Standard library only.
"""
import argparse
import json
import math
import random
import sys
from collections import Counter, defaultdict

import posterior_graph as pg

STEP_SIZES = (1, 1, 1, 2, 3, 5)
VERSION = "1"


# --- graph preparation ---------------------------------------------------------------------------------------

def chromosome_segments(graph, explicit=None):
    """Segments that may carry chromosome copies: the largest connected component by bases, unless named."""
    if explicit is not None:
        return set(explicit) & set(graph.lengths)
    parent = {n: n for n in graph.lengths}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, outs in graph.succ.items():
        for b in outs:
            ra, rb = find(pg.segment(a)), find(pg.segment(b))
            if ra != rb:
                parent[ra] = rb
    bases = Counter()
    for n, length in graph.lengths.items():
        bases[find(n)] += length
    if not bases:
        return set()
    top = max(sorted(bases), key=lambda r: bases[r])
    return {n for n in graph.lengths if find(n) == top}


def single_copy_depth(graph, chrom):
    """Length-weighted median depth of the chromosome component."""
    items = sorted((graph.depth[n], graph.lengths[n]) for n in chrom if n in graph.depth)
    if not items:
        return None
    half = sum(length for _, length in items) / 2.0
    run = 0.0
    for depth, length in items:
        run += length
        if run >= half:
            return depth
    return items[-1][0]


def strongly_connected(graph, nodes):
    """Component id of every oriented node (iterative Tarjan)."""
    index, low, comp = {}, {}, {}
    on, stack, counter, ncomp = set(), [], [0], [0]
    for root in nodes:
        if root in index:
            continue
        work = [(root, iter(sorted(graph.succ.get(root, ()))))]
        index[root] = low[root] = counter[0]
        counter[0] += 1
        stack.append(root)
        on.add(root)
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter[0]
                    counter[0] += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(sorted(graph.succ.get(w, ())))))
                    advanced = True
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
            if low[v] == index[v]:
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp[w] = ncomp[0]
                    if w == v:
                        break
                ncomp[0] += 1
    return comp


# --- candidate walks -----------------------------------------------------------------------------------------

def reverse_complement(walk):
    return tuple(pg.flip(x) for x in reversed(walk))


def _smallest_rotation(walk):
    """The smallest rotation of a walk: it starts at the smallest node (at each place that node occurs, if it repeats)."""
    first = min(walk)
    return min(walk[i:] + walk[:i] for i, x in enumerate(walk) if x == first)


def canonical_walk(walk):
    """One spelling for a circular molecule: the smallest rotation of the walk or of its reverse complement."""
    return min(_smallest_rotation(walk), _smallest_rotation(reverse_complement(walk)))


def enumerate_cycles(graph, min_bp, max_bp, max_cycles, max_steps):
    """Simple closed walks (no oriented node twice) within strongly connected components, bounded by length and effort."""
    nodes = sorted(set(graph.succ) | set(graph.pred))
    comp = strongly_connected(graph, nodes)
    order = {n: i for i, n in enumerate(nodes)}
    length = graph.lengths
    found, steps, truncated = {}, 0, False
    for s in nodes:
        if truncated:
            break
        path, onpath = [s], {s}
        bases = length[pg.segment(s)]
        stack = [iter(sorted(graph.succ.get(s, ())))]
        while stack:
            steps += 1
            if steps > max_steps:
                truncated = True
                break
            try:
                w = next(stack[-1])
            except StopIteration:
                stack.pop()
                bases -= length[pg.segment(path.pop())]
                continue
            if comp.get(w) != comp[s]:
                continue
            if w == s:
                if min_bp <= bases <= max_bp:
                    found.setdefault(canonical_walk(tuple(path)), None)
                    if len(found) >= max_cycles:
                        truncated = True
                        break
                continue
            if order[w] < order[s] or w in onpath:
                continue
            nxt = bases + length[pg.segment(w)]
            if nxt > max_bp:
                continue
            path.append(w)
            onpath.add(w)
            bases = nxt
            stack.append(iter(sorted(graph.succ.get(w, ()))))
        else:
            continue
        break
    return sorted(found), truncated


def rotate_to(walk, node):
    i = walk.index(node)
    return walk[i:] + walk[:i]


def compound_walks(cycles, graph, max_bp, max_walks):
    """Pairs of simple cycles that meet at an oriented node, joined into one walk through it twice."""
    walks = list(cycles)
    where = {c: i for i, c in enumerate(walks)}
    parents = defaultdict(list)
    through = defaultdict(list)
    for i, c in enumerate(cycles):
        for v in c:
            through[v].append(i)
    for v in sorted(through):
        mine = through[v]
        theirs = through.get(pg.flip(v), [])  # a cycle that passes v on the other strand is joined reversed
        for i in mine:
            for j, reverse in [(j, False) for j in mine if j > i] + [(j, True) for j in theirs if j != i]:
                q = reverse_complement(cycles[j]) if reverse else cycles[j]
                walk = rotate_to(cycles[i], v) + rotate_to(q, v)
                if sum(graph.lengths[pg.segment(x)] for x in walk) > max_bp:
                    continue
                canon = canonical_walk(walk)
                if canon not in where:
                    if len(walks) >= max_walks:
                        return walks, dict(parents), True
                    where[canon] = len(walks)
                    walks.append(canon)
                pair = (min(i, j), max(i, j))
                if pair not in parents[where[canon]]:
                    parents[where[canon]].append(pair)
    return walks, dict(parents), False


class Walk:
    __slots__ = ("nodes", "segcount", "triples", "edges", "bases")

    def __init__(self, nodes, graph):
        n = len(nodes)
        self.nodes = nodes
        self.segcount = Counter(pg.segment(x) for x in nodes)
        self.triples = Counter(pg.canon_triple(nodes[i - 1], nodes[i], nodes[(i + 1) % n]) for i in range(n))
        self.edges = Counter(pg.canon_edge(nodes[i], nodes[(i + 1) % n]) for i in range(n))
        self.bases = sum(graph.lengths[pg.segment(x)] for x in nodes)


# --- the model -----------------------------------------------------------------------------------------------

def nb_logpmf(n, mean, alpha):
    """Negative binomial log-pmf with variance mean + alpha mean^2, extended to real n (a quasi-likelihood)."""
    r = 1.0 / alpha
    return (math.lgamma(n + r) - math.lgamma(r) - math.lgamma(n + 1.0)
            + r * math.log(r / (r + mean)) + n * math.log(mean / (r + mean)))


class Model:
    def __init__(self, graph, walks, parents, chrom, rho, params, bio=None, links=None):
        self.graph, self.walks, self.parents = graph, walks, parents
        self.params = params
        read_len = params["read_length"]
        covered = sorted({s for w in walks for s in w.segcount if s in graph.depth})
        self.covered = set(covered)
        self.uncovered_without_depth = sorted({s for w in walks for s in w.segcount if s not in graph.depth})
        self.n_obs = {s: graph.depth[s] * graph.lengths[s] / read_len for s in covered}
        self.unit = {s: rho * graph.lengths[s] / read_len for s in covered}
        self.eps = {s: params["error_fraction"] * self.unit[s] for s in covered}
        self.chr_ok = {s: s in chrom for s in covered}
        self.pi = params["chromosome_prior"]
        self.alpha = params["dispersion"]
        self.w_max = params["w_max"]
        lam = params["lambda_pars"]
        if lam is None:
            lam = max(2.0, 0.5 * math.log(max(len(covered), 2)))
        self.lam = lam
        self.prior_cost = [lam + self._bio_cost(w, bio) for w in walks]
        self.link_obs = links or {}
        self.kappa = params["link_rate"]
        self.link_error = params["link_error"]
        self._memo = {}
        self.compounds = sorted(parents)
        self.cum_weights = self._proposal_weights(rho, read_len)

    def _proposal_weights(self, rho, read_len):
        """Fixed weights for choosing a walk to change: more for walks that carry what the chromosome cannot explain or sit deeper than
        one copy. They depend on the data and not on the state, so every move stays symmetric and Metropolis stays exact."""
        total, running = [], 0.0
        for walk in self.walks:
            segs = [s for s in walk.segcount if s in self.covered]
            weight = 1.0
            if any(not self.chr_ok[s] for s in segs):
                weight += 9.0
            bases = sum(self.graph.lengths[s] * c for s, c in walk.segcount.items() if s in self.covered)
            if bases and rho:
                depth = sum(self.graph.depth[s] * self.graph.lengths[s] * c for s, c in walk.segcount.items() if s in self.covered) / bases
                weight += max(0.0, depth / rho - 1.0)
            running += weight
            total.append(running)
        return total

    def _bio_cost(self, walk, bio):
        if not bio:
            return 0.0
        rep = sum(bio.get(s, (0, 0))[0] * c for s, c in walk.segcount.items())
        core = sum(bio.get(s, (0, 0))[1] * c for s, c in walk.segcount.items())
        return (-self.params["beta_replicon"] if rep > 0 else 0.0) + self.params["beta_core"] * min(core, 5)

    def seg_ll(self, s, a):
        key = (s, a)
        v = self._memo.get(key)
        if v is None:
            n, unit, eps = self.n_obs[s], self.unit[s], self.eps[s]
            if self.chr_ok[s]:
                terms = [math.log(self.pi[c]) + nb_logpmf(n, unit * (c + a) + eps, self.alpha) for c in range(3)]
                top = max(terms)
                v = top + math.log(sum(math.exp(t - top) for t in terms))
            else:
                v = nb_logpmf(n, unit * a + eps, self.alpha)
            self._memo[key] = v
        return v

    def link_cost(self, t, f):
        mu = self.kappa * f + self.link_error
        s = self.link_obs[t]
        return mu - s * math.log(mu) + math.lgamma(s + 1.0)


class Chain:
    def __init__(self, model, rng, use_prior):
        self.m, self.rng, self.use_prior = model, rng, use_prior
        self.w = [0] * len(model.walks)
        self.a = {s: 0 for s in model.covered}
        self.F = {t: 0 for t in model.link_obs}
        self.e_data = sum(-model.seg_ll(s, 0) for s in model.covered) + sum(model.link_cost(t, 0) for t in model.link_obs)
        self.e_prior = 0.0

    def _delta(self, changes):
        m = self.m
        da, dF = defaultdict(int), defaultdict(int)
        for p, dw in changes.items():
            walk = m.walks[p]
            for s, c in walk.segcount.items():
                if s in m.covered:
                    da[s] += c * dw
            for t, c in walk.triples.items():
                if t in m.link_obs:
                    dF[t] += c * dw
        d_data = 0.0
        for s, x in da.items():
            if x:
                d_data += m.seg_ll(s, self.a[s]) - m.seg_ll(s, self.a[s] + x)
        for t, x in dF.items():
            if x:
                d_data += m.link_cost(t, self.F[t] + x) - m.link_cost(t, self.F[t])
        d_prior = 0.0
        for p, dw in changes.items():
            before, after = self.w[p] > 0, self.w[p] + dw > 0
            if before != after:
                d_prior += m.prior_cost[p] if after else -m.prior_cost[p]
        return d_data, d_prior, da, dF

    def step(self):
        m, rng = self.m, self.rng
        n = len(m.walks)
        r = rng.random()
        pick = lambda: rng.choices(range(n), cum_weights=m.cum_weights)[0]  # noqa: E731
        if r < 0.5 or n < 2 and not m.compounds:
            p = pick()
            k = rng.choice(STEP_SIZES)
            changes = {p: k if rng.random() < 0.5 else -k}
        elif r < 0.7 or not m.compounds:
            p, q = pick(), pick()
            if p == q:
                return
            k = rng.choice((1, 2, 3))
            changes = {p: -k, q: k}
        else:
            c = rng.choice(m.compounds)
            i, j = rng.choice(m.parents[c])
            changes = {i: -1, j: -1, c: 1} if rng.random() < 0.5 else {c: -1, i: 1, j: 1}
        for p, dw in changes.items():
            if not 0 <= self.w[p] + dw <= m.w_max:
                return
        d_data, d_prior, da, dF = self._delta(changes)
        d_e = d_data + (d_prior if self.use_prior else 0.0)
        if d_e > 0 and rng.random() >= math.exp(-d_e):
            return
        for p, dw in changes.items():
            self.w[p] += dw
        for s, x in da.items():
            self.a[s] += x
        for t, x in dF.items():
            self.F[t] += x
        self.e_data += d_data
        self.e_prior += d_prior


def run_chain(model, seed, steps, burn, thin, use_prior):
    chain = Chain(model, random.Random(seed), use_prior)
    samples = []
    if not model.walks:  # nothing can be a plasmid: the only state is "none", and every sample says so
        return [((), chain.e_data)] * len(range(burn, steps, thin))
    for i in range(steps):
        chain.step()
        if i >= burn and (i - burn) % thin == 0:
            samples.append((tuple((p, w) for p, w in enumerate(chain.w) if w), chain.e_data + chain.e_prior))
    return samples


# --- summaries -----------------------------------------------------------------------------------------------

def quantile(sorted_values, q):
    return sorted_values[int(round(q * (len(sorted_values) - 1)))]


def summarise(model, chains, switch_names):
    """Marginals, switch entropy, walk presence and copy numbers, and the chains' disagreement."""
    walks = model.walks
    samples = [s for chain in chains for s in chain]
    total = len(samples)
    out = {"samples": total, "trans": {}, "edge": {}, "entropy": {}, "configs": {}, "walk_prob": {}, "walk_cn": {},
           "map": (), "per_chain": [], "chain_copies": []}
    if not total:
        return out
    trans, edge = Counter(), Counter()
    configs = {u: Counter() for u in switch_names}
    used_count, copies = Counter(), defaultdict(list)
    best = None
    per_chain = [Counter() for _ in chains]
    chain_copies = [defaultdict(list) for _ in chains]
    for k, chain in enumerate(chains):
        for sample, energy in chain:
            used_t, used_e = set(), set()
            for p, w in sample:
                used_count[p] += 1
                copies[p].append(w)
                chain_copies[k][p].append(w)
                used_t.update(walks[p].triples)
                used_e.update(walks[p].edges)
            trans.update(used_t)
            edge.update(used_e)
            per_chain[k].update(used_t)
            by_seg = defaultdict(set)
            for t in used_t:
                by_seg[pg.segment(t[1])].add(t)
            for u in switch_names:
                configs[u][frozenset(by_seg.get(u, ()))] += 1
            if best is None or energy < best[1]:
                best = (sample, energy)
    out["trans"] = {t: c / total for t, c in trans.items()}
    out["edge"] = {e: c / total for e, c in edge.items()}
    out["entropy"] = {u: pg.norm_entropy(list(configs[u].values())) for u in switch_names}
    out["configs"] = {u: len(configs[u]) for u in switch_names}
    out["walk_prob"] = {p: c / total for p, c in used_count.items()}
    for p, values in copies.items():
        values = sorted(values)
        out["walk_cn"][p] = (quantile(values, 0.5), quantile(values, 0.025), quantile(values, 0.975))
    out["map"] = best[0]
    out["per_chain"] = [(c, len(ch)) for c, ch in zip(per_chain, chains) if ch]
    out["chain_copies"] = [dict(c) for c, ch in zip(chain_copies, chains) if ch]
    return out


def spread(summary, keys):
    """Largest difference between chains in how often a junction is used: 0 = the chains agree on every junction in `keys`."""
    chains = summary["per_chain"]
    if len(chains) < 2 or not keys:
        return 0.0
    return max(max(c[t] / n for c, n in chains) - min(c[t] / n for c, n in chains) for t in keys)


def copy_spread(summary, walks_in_map):
    """Largest relative difference between chains in a reported walk's median copy number when it is in use (0 = they agree)."""
    chains = summary["chain_copies"]
    worst = 0.0
    for p in walks_in_map:
        meds = [sorted(c[p])[len(c[p]) // 2] for c in chains if c.get(p)]
        if len(meds) > 1:
            worst = max(worst, (max(meds) - min(meds)) / max(1.0, max(meds)))
    return worst


def is_converged(post_spread, eq_spread, copy_number_spread, tolerance):
    """Converged only if the chains agree on every reported junction AND on every reported replicon's copy number."""
    return max(post_spread, eq_spread, copy_number_spread) <= tolerance


def build_document(graph, model, walks, post, eq, diag, sample_id, tau, params):
    switch_names = sorted(post["entropy"]) if post["entropy"] else sorted(eq["entropy"])
    unreliable = bool(diag["enumeration_truncated"] or not diag["converged"])
    h_eq = eq["entropy"]
    abstain = {u for u in switch_names if unreliable or h_eq.get(u, 0.0) >= tau}
    junctions = []
    for t in sorted(set(post["trans"]) | set(eq["trans"])):
        u = pg.segment(t[1])
        if u not in switch_names:
            continue
        p_post, p_eq = post["trans"].get(t, 0.0), eq["trans"].get(t, 0.0)
        junctions.append({"prev": t[0], "node": t[1], "next": t[2], "p": round(p_eq if u in abstain else p_post, 6),
                          "p_posterior": round(p_post, 6), "p_equivalence": round(p_eq, 6), "locked": u not in abstain})
    switches = [{"unitig_id": u, "switch_entropy": round(h_eq.get(u, 0.0), 6), "posterior_entropy": round(post["entropy"].get(u, 0.0), 6),
                 "abstain": u in abstain, "configurations_seen": eq["configs"].get(u, 0)} for u in switch_names]
    replicons = []
    plasmids = sorted(post["map"], key=lambda pw: (-walks[pw[0]].bases, walks[pw[0]].nodes))
    for rank, (p, _w) in enumerate(plasmids, 1):
        walk = walks[p]
        median, lo, hi = post["walk_cn"].get(p, (float(_w), float(_w), float(_w)))
        regions = []
        for u in sorted(walk.segcount):
            if u in abstain:
                cands = sorted(((eq["trans"].get(t, 0.0), t) for t in graph.junctions_at(u) if eq["trans"].get(t, 0.0) > 0), reverse=True)
                regions.append({"unitig_id": u, "switch_entropy": round(h_eq.get(u, 0.0), 6),
                                "reason": "unreliable_inference" if unreliable else "likelihood_equivalent_pairings",
                                "candidate_junctions": [list(t) for _, t in cands]})
        seen, unitigs = set(), []
        for x in walk.nodes:
            name = pg.segment(x)
            if name not in seen:
                seen.add(name)
                unitigs.append(name)
        replicons.append({"replicon_id": f"plasmid_{rank}", "circular": True, "posterior_prob": round(post["walk_prob"].get(p, 0.0), 6),
                          "copy_number_est": float(median), "copy_number_ci95": [float(lo), float(hi)], "unitigs": unitigs,
                          "walk": list(walk.nodes), "length_bp": walk.bases, "abstain_regions": regions})
    return {"contract": pg.CONTRACT, "sample_id": sample_id, "graph_digest": graph.digest, "posterior_samples": post["samples"],
            "replicons": replicons, "junctions": junctions, "switches": switches,
            "method": {"name": "plasbench-flow-reference", "version": VERSION, "parameters": params},
            "diagnostics": diag}


# --- command line --------------------------------------------------------------------------------------------

def read_depth_table(path):
    return {r["node"]: float(r["depth"]) for r in pg.read_table(path, ("node", "depth"))}


def read_bio_table(path):
    rows = pg.read_table(path, ("node", "replicon_loci", "relaxase_loci", "core_genes"))
    return {r["node"]: (int(float(r["replicon_loci"] or 0)) + int(float(r["relaxase_loci"] or 0)), int(float(r["core_genes"] or 0))) for r in rows}


def read_links_table(path, graph):
    out = {}
    for r in pg.read_table(path, ("prev", "node", "next", "support")):
        t = (r["prev"], r["node"], r["next"])
        if not all(pg.is_oriented(x) for x in t) or not (graph.has_edge(t[0], t[1]) and graph.has_edge(t[1], t[2])):
            raise ValueError(f"{path}: {list(t)} is not a junction of the graph")
        out[pg.canon_triple(*t)] = float(r["support"])
    return out


def run(graph, sample_id, params, chrom_nodes=None, bio=None, links=None, seed=1):
    chrom = chromosome_segments(graph, chrom_nodes)
    rho = params["rho"] or single_copy_depth(graph, chrom)
    if not rho:
        raise ValueError("no single-copy depth: give --rho or depths for the chromosome component")
    params = dict(params, rho_used=round(rho, 4))
    cycles, cut1 = enumerate_cycles(graph, params["min_bp"], params["max_bp"], params["max_cycles"], params["max_steps"])
    walk_nodes, parents, cut2 = compound_walks(cycles, graph, params["max_bp"], params["max_walks"])
    walks = [Walk(w, graph) for w in walk_nodes]
    model = Model(graph, walks, parents, chrom, rho, params, bio, links)
    switch_names = sorted({s for w in walks for s in w.segcount if graph.is_switch(s)})
    ensembles = {}
    for name, use_prior in (("posterior", True), ("equivalence", False)):
        chains = [run_chain(model, seed * 1000 + k + (500 if not use_prior else 0), params["steps"], params["burn"], params["thin"], use_prior)
                  for k in range(params["chains"])]
        ensembles[name] = summarise(model, chains, switch_names)
    post, eq = ensembles["posterior"], ensembles["equivalence"]
    # the chains must agree on what is reported: every junction at a switch in the equivalence ensemble (it sets the
    # abstention and the p of abstained switches), and the posterior's junctions where a switch stays locked
    abstained = {u for u in switch_names if eq["entropy"].get(u, 0.0) >= params["tau_low"]}
    switch_junctions = {t for u in switch_names for t in graph.junctions_at(u)}
    eq_spread = spread(eq, switch_junctions)
    post_spread = spread(post, {t for t in switch_junctions if pg.segment(t[1]) not in abstained})
    cn_spread = copy_spread(post, [p for p, _w in post["map"]])
    covered_walk_segs = {s for w in walks for s in w.segcount}
    diag = {"candidate_walks": len(walks), "simple_cycles": len(cycles), "compound_walks": len(walks) - len(cycles),
            "enumeration_truncated": bool(cut1 or cut2), "segments_modelled": len(model.covered),
            "segments_without_depth": model.uncovered_without_depth,
            "segments_outside_every_walk": len([s for s in graph.lengths if s not in chrom and s not in covered_walk_segs]),
            "chain_disagreement_posterior": round(post_spread, 4), "chain_disagreement_equivalence": round(eq_spread, 4),
            "copy_number_disagreement": round(cn_spread, 4),
            "converged": is_converged(post_spread, eq_spread, cn_spread, params["max_disagreement"]),
            "lambda_pars": round(model.lam, 4), "single_copy_depth": round(rho, 4), "chromosome_segments": len(chrom)}
    return build_document(graph, model, walks, post, eq, diag, sample_id, params["tau_low"], params)


def defaults():
    return {"read_length": 150.0, "error_fraction": 0.01, "chromosome_prior": (0.02, 0.96, 0.02), "dispersion": 0.03, "w_max": 40,
            "lambda_pars": None, "beta_replicon": 2.0, "beta_core": 3.0, "link_rate": 4.0, "link_error": 0.02, "rho": None,
            "min_bp": 500, "max_bp": 600_000, "max_cycles": 600, "max_walks": 1200, "max_steps": 2_000_000,
            "chains": 4, "steps": 30000, "burn": 6000, "thin": 30, "tau_low": 0.5, "max_disagreement": 0.2}


def main(argv=None):
    d = defaults()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gfa", required=True)
    ap.add_argument("--sample", required=True, help="sample_id written into the file")
    ap.add_argument("--out", required=True, help="posterior_graph JSON to write")
    ap.add_argument("--depth", help="TSV node, depth: replaces or adds depths (otherwise dp:f:/DP:f: tags or SPAdes _cov_ names)")
    ap.add_argument("--bio", help="TSV node, replicon_loci, relaxase_loci, core_genes (the biology term; off without it)")
    ap.add_argument("--links", help="TSV prev, node, next, support: reads bridging a junction (the link term; off without it)")
    ap.add_argument("--chromosome-nodes", help="file with one segment name per line; default: the largest connected component")
    ap.add_argument("--seed", type=int, default=1)
    for key in ("rho", "dispersion", "lambda_pars", "read_length", "link_rate", "tau_low", "beta_replicon", "beta_core"):
        ap.add_argument("--" + key.replace("_", "-"), type=float, default=d[key])
    for key in ("chains", "steps", "burn", "thin", "w_max", "max_cycles", "max_walks", "min_bp", "max_bp"):
        ap.add_argument("--" + key.replace("_", "-"), type=int, default=d[key])
    args = ap.parse_args(argv)
    params = dict(d)
    for key in ("rho", "dispersion", "lambda_pars", "read_length", "link_rate", "tau_low", "beta_replicon", "beta_core",
                "chains", "steps", "burn", "thin", "w_max", "max_cycles", "max_walks", "min_bp", "max_bp"):
        params[key] = getattr(args, key)
    try:
        graph = pg.read_gfa(args.gfa)
        if args.depth:
            graph.depth.update(read_depth_table(args.depth))
        chrom = None
        if args.chromosome_nodes:
            with open(args.chromosome_nodes, encoding="utf-8") as handle:
                chrom = {line.strip() for line in handle if line.strip()}
        bio = read_bio_table(args.bio) if args.bio else None
        links = read_links_table(args.links, graph) if args.links else None
        if params["burn"] >= params["steps"]:
            raise ValueError("--burn must be smaller than --steps")
        doc = run(graph, args.sample, params, chrom, bio, links, args.seed)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    problems = pg.validate(doc, graph)
    if problems:
        print("ERROR: the file written would not validate: " + "; ".join(problems[:3]), file=sys.stderr)
        return 3
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=1, sort_keys=False)
        handle.write("\n")
    d = doc["diagnostics"]
    print(f"wrote {args.out}: {len(doc['replicons'])} replicon(s), {len(doc['junctions'])} junction(s), "
          f"{sum(1 for s in doc['switches'] if s['abstain'])} of {len(doc['switches'])} switch(es) abstained; converged={d['converged']}, "
          f"truncated={d['enumeration_truncated']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
