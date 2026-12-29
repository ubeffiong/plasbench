#!/usr/bin/env python3
"""Do the 90% intervals of the item-response model cover the truth at 5, 10 and 20 clusters?

`INDEPENDENT_VERIFICATION.md` (finding 7) found that the percentile cluster bootstrap under-covers
when there are few independent clusters. This is the check that says how the item-response model
of `irt_rank.py` behaves in the same conditions, by simulation, so the claim does not rest on one
setting. Each replicate draws a known set of tool abilities and a cohort of --clusters clusters of
--isolates-per-cluster isolates (a cluster effect shared by its isolates, an isolate effect, and
measurement noise: the model `irt_rank.py` fits), scores every tool on every isolate, and records
whether each tool's centred true ability lies inside

  irt        the 90% credible interval of the model, and
  bootstrap  the 90% percentile cluster-bootstrap interval of the tool's centred mean score
             (the comparison PlasBench has used so far).

Reported per cluster count: the share covered by each (nominal 0.90), with a binomial standard
error. Abilities are compared centred, because the model fixes only differences between tools. The
simulation uses the model's own assumptions (additive, Gaussian, no floor or ceiling at 0 and 1), so
it shows whether the fitting is sound under those assumptions; it does not show the model is right
for real scores, which are bounded and skewed. Seeded and descriptive; it changes no score or rank.
Standard library only.
"""
import argparse
import csv
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import irt_rank  # noqa: E402

FIELDS = ("clusters", "isolates_per_cluster", "tools", "replicates", "intervals", "irt_coverage", "irt_se", "bootstrap_coverage", "bootstrap_se", "nominal", "status")


def simulate(rng, clusters, per_cluster, tools=4, ability_sd=0.1, cluster_sd=0.1, isolate_sd=0.1, noise_sd=0.05):
    names = [f"T{i}" for i in range(tools)]
    truth = {t: rng.gauss(0, ability_sd) for t in names}
    cells, cluster_of = {}, {}
    for c in range(clusters):
        effect = rng.gauss(0, cluster_sd)
        for j in range(per_cluster):
            sample = f"c{c:02d}_i{j}"
            cluster_of[sample] = f"c{c:02d}"
            easiness = 0.7 + effect + rng.gauss(0, isolate_sd)
            for t in names:
                cells[(t, sample)] = easiness + truth[t] + rng.gauss(0, noise_sd)
    return names, truth, cells, cluster_of


def bootstrap_interval(names, cells, cluster_of, rng, resamples=400):
    by_cluster = {}
    for (t, s), v in cells.items():
        by_cluster.setdefault(cluster_of[s], {}).setdefault(t, []).append(v)
    ids = sorted(by_cluster)
    draws = {t: [] for t in names}
    for _ in range(resamples):
        picked = [rng.choice(ids) for _ in ids]
        means = {t: sum(sum(by_cluster[c][t]) for c in picked) / sum(len(by_cluster[c][t]) for c in picked) for t in names}
        centre = sum(means.values()) / len(names)
        for t in names:
            draws[t].append(means[t] - centre)
    return {t: (irt_rank.quantile(sorted(d), 0.05), irt_rank.quantile(sorted(d), 0.95)) for t, d in draws.items()}


def replicate(seed, clusters, per_cluster, tools, draws, burn):
    rng = random.Random(seed)
    names, truth, cells, cluster_of = simulate(rng, clusters, per_cluster, tools)
    samples = sorted({s for _t, s in cells})
    centre = sum(truth.values()) / len(names)
    ability, _ = irt_rank.fit(cells, names, samples, cluster_of, draws=draws, burn=burn, seed=seed)
    boot = bootstrap_interval(names, cells, cluster_of, rng)
    irt_hit = boot_hit = 0
    for t in names:
        d = sorted(ability[t])
        lo, hi = irt_rank.quantile(d, 0.05), irt_rank.quantile(d, 0.95)
        irt_hit += lo <= truth[t] - centre <= hi
        blo, bhi = boot[t]
        boot_hit += blo <= truth[t] - centre <= bhi
    return irt_hit, boot_hit, len(names)


def calibrate(cluster_counts, per_cluster=3, replicates=40, tools=4, draws=400, burn=200, seed=1):
    rows = []
    for clusters in cluster_counts:
        irt_hits = boot_hits = total = 0
        for k in range(replicates):
            a, b, n = replicate(seed * 100000 + clusters * 1000 + k, clusters, per_cluster, tools, draws, burn)
            irt_hits, boot_hits, total = irt_hits + a, boot_hits + b, total + n
        p_irt, p_boot = irt_hits / total, boot_hits / total
        rows.append({"clusters": clusters, "isolates_per_cluster": per_cluster, "tools": tools, "replicates": replicates, "intervals": total,
                     "irt_coverage": f"{p_irt:.4f}", "irt_se": f"{math.sqrt(p_irt * (1 - p_irt) / total):.4f}",
                     "bootstrap_coverage": f"{p_boot:.4f}", "bootstrap_se": f"{math.sqrt(p_boot * (1 - p_boot) / total):.4f}", "nominal": "0.9000",
                     "status": "under_covers" if p_irt < 0.80 else "ok"})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clusters", default="5,10,20", help="comma-separated cluster counts")
    ap.add_argument("--isolates-per-cluster", type=int, default=3)
    ap.add_argument("--tools", type=int, default=4)
    ap.add_argument("--replicates", type=int, default=40)
    ap.add_argument("--draws", type=int, default=400)
    ap.add_argument("--burn", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="benchmark.irt_calibration.tsv")
    args = ap.parse_args(argv)
    counts = [int(x) for x in args.clusters.split(",") if x.strip()]
    if not counts or min(counts) < 2 or args.tools < 2:
        print("need at least 2 clusters and 2 tools", file=sys.stderr)
        return 2
    rows = calibrate(counts, args.isolates_per_cluster, args.replicates, args.tools, args.draws, args.burn, args.seed)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for r in rows:
        print(f"{r['clusters']:>3} clusters: irt {r['irt_coverage']} (se {r['irt_se']}), bootstrap {r['bootstrap_coverage']} (se {r['bootstrap_se']}), nominal 0.90 -> {r['status']}")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
