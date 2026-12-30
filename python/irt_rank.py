#!/usr/bin/env python3
"""Rank posteriors that account for how hard each isolate is: "how likely is each tool to be the best?"

A leaderboard averages each tool's score over the isolates it was run on. Isolates differ in difficulty, tools are not always run on
the same isolates, and isolates from one study are not independent. This fits one additive model per analysis track and metric,

    score(tool, isolate) = mu + ability(tool) + easiness(isolate) + noise
    easiness(isolate)    = effect(cluster of the isolate) + isolate-specific part
    ability(tool) ~ N(0, 1)   effect(cluster) ~ N(0, tau_c^2)   isolate part ~ N(0, tau_b^2)   noise ~ N(0, s^2)

by Gibbs sampling (standard library only, seeded, conjugate updates; the variances have inverse-gamma(1, 0.01) priors). Each draw of the
abilities gives a ranking, so the output is a rank posterior, not a point rank:

  benchmark.irt_rank.tsv      per tool: posterior mean ability and its 90% credible interval, the probability of being the best,
                              the expected rank and a 90% rank interval
  benchmark.irt_pairs.tsv     per pair: the probability that A has the higher ability than B
  benchmark.irt_rank_distribution.tsv   per tool and rank: the share of posterior draws in which the tool took that rank
  benchmark.irt_isolates.tsv  per isolate: its difficulty (minus its easiness effect, so a higher number is a harder isolate), and its informativeness, the spread of the tools' scores on it (an isolate
                              every tool scores the same on cannot separate them), plus the mean absolute score gap on the tool pairs
                              whose order is still uncertain (probability between 0.1 and 0.9)

This is EXPLORATORY and descriptive. It is not one of the registered comparisons and is not an inferential claim in the sense of
docs/decisions/2026-12-28-inferential-claims.md. A group with fewer than --min-clusters independent clusters (default 5) is written with
`status = too_few_clusters`; the probabilities there describe the sample, and with a handful of isolates they are mostly the prior. The
additive model is on the raw metric scale and ignores that scores are bounded in [0, 1]; a score near 0 or 1 is less variable than the
model assumes. It never changes a score or a rank.

Choosing which new isolates to sequence by expected information gain needs candidate isolates with known features; it is not done here, the
informativeness column only says which of the existing isolates separate the uncertain pairs.
"""
import argparse
import math
import os
import random
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import power_analysis as pa  # noqa: E402

PRIOR_SHAPE, PRIOR_SCALE = 1.0, 0.01
ABILITY_VAR = 1.0
RANK_FIELDS = ("analysis_track", "task", "metric", "tool", "isolates", "clusters", "ability_mean", "ability_lo", "ability_hi",
               "p_best", "expected_rank", "rank_lo", "rank_hi", "draws", "status")
PAIR_FIELDS = ("analysis_track", "task", "metric", "tool_a", "tool_b", "p_a_above_b", "status")
DISTRIBUTION_FIELDS = ("analysis_track", "task", "metric", "tool", "rank", "probability", "status")
ISOLATE_FIELDS = ("analysis_track", "task", "metric", "sample", "cluster", "difficulty_mean", "informativeness", "gap_on_uncertain_pairs")


def inv_gamma(rng, shape, scale):
    """One draw from inverse-gamma(shape, scale)."""
    return scale / rng.gammavariate(shape, 1.0)


def fit(cells, tools, samples, cluster_of, draws=1500, burn=500, seed=1):
    """cells: {(tool, sample): value}. Returns {'ability': {tool: [draws]}, 'difficulty': {sample: [draws]}}."""
    rng = random.Random(seed)
    clusters = sorted({cluster_of[s] for s in samples})
    mu = sum(cells.values()) / len(cells)
    ability = {t: 0.0 for t in tools}
    beta = {s: 0.0 for s in samples}
    gamma = {c: 0.0 for c in clusters}
    s2 = 0.01
    tau_b2 = 0.01
    tau_c2 = 0.01
    by_tool, by_sample = defaultdict(list), defaultdict(list)
    for (t, s), y in cells.items():
        by_tool[t].append((s, y))
        by_sample[s].append((t, y))
    members = defaultdict(list)
    for s in samples:
        members[cluster_of[s]].append(s)
    kept_ability = {t: [] for t in tools}
    kept_beta = {s: [] for s in samples}
    for it in range(draws + burn):
        # ability of each tool: its residuals against mu and difficulty, prior N(0, 1)
        for t in tools:
            n = len(by_tool[t])
            resid = sum(y - mu - beta[s] for s, y in by_tool[t])
            prec = n / s2 + 1.0 / ABILITY_VAR
            ability[t] = rng.gauss(resid / s2 / prec, math.sqrt(1.0 / prec))
        # difficulty of each isolate: prior N(gamma[cluster], tau_b2)
        for s in samples:
            n = len(by_sample[s])
            resid = sum(y - mu - ability[t] for t, y in by_sample[s])
            prec = n / s2 + 1.0 / tau_b2
            beta[s] = rng.gauss((resid / s2 + gamma[cluster_of[s]] / tau_b2) / prec, math.sqrt(1.0 / prec))
        # cluster effects: prior N(0, tau_c2), data are the isolate difficulties
        for c in clusters:
            n = len(members[c])
            prec = n / tau_b2 + 1.0 / tau_c2
            gamma[c] = rng.gauss(sum(beta[s] for s in members[c]) / tau_b2 / prec, math.sqrt(1.0 / prec))
        # grand mean (flat prior); ability is re-centred so mu and ability stay identified
        mean_ab = sum(ability.values()) / len(tools)
        mu += mean_ab
        for t in tools:
            ability[t] -= mean_ab
        resid_all = sum((y - mu - ability[t] - beta[s]) for (t, s), y in cells.items())
        mu += rng.gauss(resid_all / len(cells), math.sqrt(s2 / len(cells)))
        # variances
        ss = sum((y - mu - ability[t] - beta[s]) ** 2 for (t, s), y in cells.items())
        s2 = inv_gamma(rng, PRIOR_SHAPE + len(cells) / 2, PRIOR_SCALE + ss / 2)
        ssb = sum((beta[s] - gamma[cluster_of[s]]) ** 2 for s in samples)
        tau_b2 = inv_gamma(rng, PRIOR_SHAPE + len(samples) / 2, PRIOR_SCALE + ssb / 2)
        ssc = sum(g * g for g in gamma.values())
        tau_c2 = inv_gamma(rng, PRIOR_SHAPE + len(clusters) / 2, PRIOR_SCALE + ssc / 2)
        if it >= burn:
            for t in tools:
                kept_ability[t].append(ability[t])
            for s in samples:
                kept_beta[s].append(beta[s])
    return kept_ability, kept_beta


def quantile(sorted_values, q):
    i = min(len(sorted_values) - 1, max(0, int(round(q * (len(sorted_values) - 1)))))
    return sorted_values[i]


def summarise(group, draws, ability, difficulty, clusters_n, min_clusters, tools, samples, cluster_of, cells):
    track, task, metric = group
    n_draws = len(next(iter(ability.values())))
    ranks = {t: [] for t in tools}
    for d in range(n_draws):
        order = sorted(tools, key=lambda t: -ability[t][d])
        for position, t in enumerate(order, start=1):
            ranks[t].append(position)
    status = "exploratory" if clusters_n >= min_clusters else "too_few_clusters"
    rank_rows = []
    for t in tools:
        a = sorted(ability[t])
        r = sorted(ranks[t])
        rank_rows.append({"analysis_track": track, "task": task, "metric": metric, "tool": t,
                          "isolates": sum(1 for (tt, _s) in cells if tt == t),
                          "clusters": len({cluster_of[s] for (tt, s) in cells if tt == t}),
                          "ability_mean": f"{sum(a) / len(a):.4f}", "ability_lo": f"{quantile(a, 0.05):.4f}",
                          "ability_hi": f"{quantile(a, 0.95):.4f}",
                          "p_best": f"{sum(1 for x in ranks[t] if x == 1) / n_draws:.4f}",
                          "expected_rank": f"{sum(r) / n_draws:.3f}", "rank_lo": quantile(r, 0.05), "rank_hi": quantile(r, 0.95),
                          "draws": n_draws, "status": status})
    distribution = [{"analysis_track": track, "task": task, "metric": metric, "tool": t, "rank": position,
                     "probability": f"{ranks[t].count(position) / n_draws:.4f}", "status": status}
                    for t in tools for position in range(1, len(tools) + 1)]
    pair_rows, uncertain = [], []
    for i, a_tool in enumerate(tools):
        for b_tool in tools[i + 1:]:
            p = sum(1 for x, y in zip(ability[a_tool], ability[b_tool]) if x > y) / n_draws
            pair_rows.append({"analysis_track": track, "task": task, "metric": metric, "tool_a": a_tool, "tool_b": b_tool,
                              "p_a_above_b": f"{p:.4f}", "status": status})
            if 0.1 < p < 0.9:
                uncertain.append((a_tool, b_tool))
    isolate_rows = []
    for s in samples:
        scores = [y for (t, ss), y in cells.items() if ss == s]
        mean = sum(scores) / len(scores)
        spread = math.sqrt(sum((y - mean) ** 2 for y in scores) / (len(scores) - 1)) if len(scores) > 1 else 0.0
        gaps = [abs(cells[(a, s)] - cells[(b, s)]) for a, b in uncertain if (a, s) in cells and (b, s) in cells]
        d = difficulty[s]
        isolate_rows.append({"analysis_track": track, "task": task, "metric": metric, "sample": s, "cluster": cluster_of[s],
                             "difficulty_mean": f"{-sum(d) / len(d):.4f}", "informativeness": f"{spread:.4f}",
                             "gap_on_uncertain_pairs": "" if not gaps else f"{sum(gaps) / len(gaps):.4f}"})
    return rank_rows, pair_rows, isolate_rows, distribution


def run(values, clusters, draws, burn, seed, min_clusters):
    by_group = defaultdict(dict)
    for (track, task, metric, tool), per_sample in values.items():
        by_group[(track, task, metric)][tool] = per_sample
    ranks, pairs, isolates, distribution = [], [], [], []
    for group in sorted(by_group):
        tool_values = by_group[group]
        tools = sorted(tool_values)
        if len(tools) < 2:
            continue
        cells = {(t, s): v for t in tools for s, v in tool_values[t].items()}
        samples = sorted({s for _t, s in cells})
        cluster_of = {s: clusters.get(s, f"sample:{s}") for s in samples}
        ability, difficulty = fit(cells, tools, samples, cluster_of, draws, burn, seed)
        r, p, i, d = summarise(group, draws, ability, difficulty, len(set(cluster_of.values())), min_clusters, tools, samples, cluster_of, cells)
        ranks += r
        pairs += p
        isolates += i
        distribution += d
    return ranks, pairs, isolates, distribution


def write(path, fields, rows):
    from plasbench_common import write_table
    write_table(path, fields, rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", required=True)
    ap.add_argument("--sample-sheet", help="for the bioproject / source_study clusters")
    ap.add_argument("--metric", default="f1", help="scores.tsv column to model (default f1)")
    ap.add_argument("--draws", type=int, default=1500)
    ap.add_argument("--burn", type=int, default=500)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--min-clusters", type=int, default=5)
    ap.add_argument("--rank-out", default="benchmark.irt_rank.tsv")
    ap.add_argument("--pairs-out", default="benchmark.irt_pairs.tsv")
    ap.add_argument("--isolates-out", default="benchmark.irt_isolates.tsv")
    ap.add_argument("--distribution-out", default="benchmark.irt_rank_distribution.tsv")
    args = ap.parse_args(argv)
    values = pa.read_scores(args.scores, args.metric)
    clusters = pa.read_clusters(args.sample_sheet)
    ranks, pairs, isolates, distribution = run(values, clusters, args.draws, args.burn, args.seed, args.min_clusters)
    if not ranks:
        print("no analysis track has two tools with scores; nothing written", file=sys.stderr)
        return 1
    write(args.rank_out, RANK_FIELDS, ranks)
    write(args.pairs_out, PAIR_FIELDS, pairs)
    write(args.isolates_out, ISOLATE_FIELDS, isolates)
    write(args.distribution_out, DISTRIBUTION_FIELDS, distribution)
    thin = sum(r["status"] == "too_few_clusters" for r in ranks)
    print(f"{len(ranks)} tool rows ({thin} in groups with too few clusters), {len(pairs)} pairs, {len(isolates)} isolates")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
