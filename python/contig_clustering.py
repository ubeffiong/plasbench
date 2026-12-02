#!/usr/bin/env python3
"""
contig_clustering.py -- binning tools judged as published plasmid benchmarks judge them, beside PlasBench's own endpoints.

Teixeira et al. (Brief Bioinform 2025, doi 10.1093/bib/bbaf589) compare reconstruction tools by contig-level homogeneity,
completeness and NMI, pooled over isolates with every label made unique to its isolate, with bootstrap intervals, and
count perfectly reconstructed plasmids. Their 2026 response (doi 10.1093/bib/bbag317) repeats the comparison with
contig-length weights and without unbinned chromosomal contigs. This script computes all of those from the files a
PlasBench run already holds (<data>/<sample>/contig_labels.tsv and <results>/<sample>/pred_<tool>.bins.tsv), so the two
kinds of benchmark can be compared on the same isolates, and then asks whether the metric families agree on the order.

Outputs (descriptive; no rank used elsewhere changes):
  <prefix>.contig_clustering.tsv        per track, taxon group, scope, weighting and tool
  <prefix>.metric_family_agreement.tsv  per track: each metric family's leader and Kendall tau against the headline

Definitions, stated so they can be checked:
  * Truth class of a contig: its truth plasmid(s), or "chromosome". Predicted cluster: its bin(s), or "chromosome" when
    it is in no bin.
  * A contig with several classes on either side has its weight shared equally among the (truth, predicted) pairs.
    This is PlasBench's rule; the publication's multi-label expansion may differ.
  * Excluded and counted: SHORT (under 1 kb), AMBIGUOUS (chromosome and plasmid alike), UNPLACED and CHIMERIC contigs.
    The publication's methods likewise exclude contigs under 1 kb and contigs mapping equally well to a chromosome and
    a plasmid.
  * scope all_contigs, or plasmid_involved (drops contigs that are chromosomal in truth and unbinned).
  * homogeneity = MI / H(truth), completeness = MI / H(predicted), NMI = 2 MI / (H(truth) + H(predicted)).
  * pooled_* follow the published convention. Because labels are unique per isolate, separating isolates itself counts as
    information, which raises pooled values; per_isolate_* (the mean of within-isolate values) do not have that effect.
  * A failed run on an isolate counts as binning nothing (failure accounting). Tools that output reassembled sequences are
    not assessed. Tools are compared on the isolates all assessed tools of the track share.
  * Intervals: percentile bootstrap over independent clusters (BioProject or clonal group), not over contigs.

Usage:
  python python/contig_clustering.py --results-dir results --data-dir data --sample-sheet samples.tsv --out-prefix results/benchmark

Standard library only.
"""

import argparse
import math
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import headline_design as hd  # noqa: E402
import run_inputs  # noqa: E402
from bin_agreement import is_assembly, read_bins, read_labels  # noqa: E402
from rank_sensitivity import kendall_tau  # noqa: E402
from resampling import MIN_CLUSTERS_CI  # noqa: E402

CHROMOSOME = "__chromosome__"
UNLABELLABLE = ("SHORT", "UNPLACED", "CHIMERIC", "AMBIGUOUS")
SCOPES = ("all_contigs", "plasmid_involved")
WEIGHTINGS = ("count", "length")
METRICS = ("homogeneity", "completeness", "nmi")
ENTEROBACTERALES = frozenset((
    "Citrobacter", "Cronobacter", "Dickeya", "Edwardsiella", "Enterobacter", "Erwinia", "Escherichia", "Ewingella",
    "Hafnia", "Klebsiella", "Kluyvera", "Kosakonia", "Leclercia", "Lelliottia", "Morganella", "Pantoea",
    "Pectobacterium", "Phytobacter", "Plesiomonas", "Pluralibacter", "Proteus", "Providencia", "Rahnella",
    "Raoultella", "Salmonella", "Serratia", "Shigella", "Yersinia", "Yokenella"))
FIELDS = (["analysis_track", "taxon_group", "scope", "weighting", "tool", "n_isolates", "n_clusters", "n_failed_as_unbinned",
           "contigs_scored", "contigs_excluded"]
          + [f"pooled_{m}{suffix}" for m in METRICS for suffix in ("", "_ci_low", "_ci_high")]
          + [f"per_isolate_{m}" for m in METRICS]
          + ["truth_plasmids", "perfect_plasmids", "perfect_fraction", "rank_pooled_nmi"])
AGREEMENT_FIELDS = ["analysis_track", "metric_family", "n_isolates", "n_tools", "leader", "order", "leader_matches_headline",
                    "kendall_tau_vs_headline"]


def contig_items(labels, bins, scope):
    """[(truth class, predicted cluster, count weight, length weight)] of one isolate for one tool."""
    member = defaultdict(list)
    for bin_id, contigs in bins.items():
        for contig in contigs:
            member[contig].append(bin_id)
    items, scored, excluded = [], 0, 0
    for contig, info in labels.items():
        label = info["label"]
        if label in UNLABELLABLE:
            excluded += 1
            continue
        truth = (list(info["plasmids"]) or [contig]) if label == "PLASMID" else [CHROMOSOME]
        predicted = sorted(member.get(contig, ())) or [CHROMOSOME]
        if scope == "plasmid_involved" and truth == [CHROMOSOME] and predicted == [CHROMOSOME]:
            continue
        scored += 1
        share = 1.0 / (len(truth) * len(predicted))
        for t in truth:
            for p in predicted:
                items.append((t, p, share, share * info["length"]))
    return items, scored, excluded


def _xlogx(values):
    return sum(v * math.log(v) for v in values if v > 0)


def statistics_of(items, weighting):
    """(N, sum truth n log n, sum predicted n log n, sum joint n log n) of one isolate.

    These add across isolates whose labels are disjoint, which makes a pooled metric (and its bootstrap) exact and cheap.
    """
    index = 2 if weighting == "count" else 3
    truth, predicted, joint = defaultdict(float), defaultdict(float), defaultdict(float)
    total = 0.0
    for item in items:
        weight = item[index]
        total += weight
        truth[item[0]] += weight
        predicted[item[1]] += weight
        joint[(item[0], item[1])] += weight
    return (total, _xlogx(truth.values()), _xlogx(predicted.values()), _xlogx(joint.values()))


def metrics_of(stats):
    """{homogeneity, completeness, nmi} from summed statistics; None when nothing was scored."""
    total, truth, predicted, joint = stats
    if total <= 0:
        return None
    log_total = math.log(total)
    h_truth, h_pred, h_joint = (max(0.0, log_total - part / total) for part in (truth, predicted, joint))
    mutual = max(0.0, h_truth + h_pred - h_joint)
    zero = 1e-12
    homogeneity = 1.0 if h_truth <= zero else min(1.0, mutual / h_truth)
    completeness = 1.0 if h_pred <= zero else min(1.0, mutual / h_pred)
    if h_truth <= zero and h_pred <= zero:
        nmi = 1.0
    elif h_truth <= zero or h_pred <= zero:
        nmi = 0.0
    else:
        nmi = min(1.0, 2 * mutual / (h_truth + h_pred))
    return {"homogeneity": homogeneity, "completeness": completeness, "nmi": nmi}


def add(parts):
    return tuple(sum(values) for values in zip(*parts)) if parts else (0.0, 0.0, 0.0, 0.0)


def perfect_plasmids(labels, bins):
    """(perfectly reconstructed, truth plasmids): a plasmid is perfect when one bin holds exactly its labelled contigs."""
    truth = defaultdict(set)
    for contig, info in labels.items():
        if info["label"] == "PLASMID":
            for plasmid in info["plasmids"] or [contig]:
                truth[plasmid].add(contig)
    labelled = {c for c, info in labels.items() if info["label"] not in UNLABELLABLE}
    predicted = [set(contigs) & labelled for contigs in bins.values()]
    return sum(any(p == contigs for p in predicted) for contigs in truth.values()), len(truth)


def bootstrap(per_sample, clusters, iterations, seed):
    """{metric: (low, high)} resampling whole clusters; None below the minimum number of clusters."""
    by_cluster = defaultdict(list)
    for sample, stats in per_sample.items():
        by_cluster[clusters[sample]].append(stats)
    units = [add(by_cluster[key]) for key in sorted(by_cluster)]
    if len(units) < MIN_CLUSTERS_CI:
        return None
    rng = random.Random(seed)
    draws = {m: [] for m in METRICS}
    for _ in range(iterations):
        values = metrics_of(add([units[rng.randrange(len(units))] for _ in units]))
        if values:
            for m in METRICS:
                draws[m].append(values[m])
    result = {}
    for m, values in draws.items():
        values.sort()
        result[m] = (values[int(0.025 * (len(values) - 1))], values[int(math.ceil(0.975 * (len(values) - 1)))])
    return result


def collect(run, data_dir):
    """{track: {tool: {sample: (labels, bins, failed)}}} for binning-reconstruction tools.

    Only that task: a reassembler writes new sequences, which have no contig to cluster, and including only its failures
    would misrepresent it.
    """
    labels_cache, result = {}, defaultdict(lambda: defaultdict(dict))
    for track, task, rows, failed_by_tool, _ in run_inputs.groups(run):
        if task != hd.TASK_BINNING:
            continue
        pairs = {(r["tool"], r["sample"]) for r in rows}
        pairs |= {(tool, sample) for tool, samples in failed_by_tool.items() for sample in samples}
        for tool, sample in sorted(pairs):
            if run.design.is_baseline(tool):
                continue
            if sample not in labels_cache:
                path = Path(data_dir) / sample / "contig_labels.tsv"
                labels_cache[sample] = read_labels(path) if path.is_file() else None
            labels = labels_cache[sample]
            if not labels:
                continue
            failed = sample in failed_by_tool.get(tool, set())
            bins = {}
            if not failed:
                path = run.results_dir / sample / f"pred_{tool}.bins.tsv"
                if not path.is_file():
                    continue
                bins = read_bins(path)
                if bins and not is_assembly(bins, labels):
                    continue
            result[track][tool][sample] = (labels, bins, failed)
    return result


def taxon_groups(run, samples, minimum_species):
    """{group name: samples}: all, the two groups of the published comparison, and each species with enough isolates."""
    groups = {"all": set(samples)}
    by_species = defaultdict(set)
    for sample in samples:
        species = run.design.species.get(sample)
        if not species:
            continue
        by_species[species].add(sample)
        genus = species.split()[0]
        if genus in ENTEROBACTERALES:
            groups.setdefault("Enterobacterales", set()).add(sample)
        if genus == "Enterococcus":
            groups.setdefault("Enterococcus", set()).add(sample)
    for species, members in by_species.items():
        if len(members) >= minimum_species:
            groups[species] = members
    return groups


def clustering_rows(run, collected, iterations, seed, minimum_species):
    table = []
    for track, tools in sorted(collected.items()):
        shared_all = set.intersection(*(set(samples) for samples in tools.values())) if tools else set()
        for group, members in sorted(taxon_groups(run, shared_all, minimum_species).items()):
            samples = sorted(members)
            if not samples:
                continue
            clusters = {s: run.design.cluster(s) for s in samples}
            for scope in SCOPES:
                for weighting in WEIGHTINGS:
                    block = []
                    for tool, data in sorted(tools.items()):
                        per_sample, within, perfect, plasmids, scored, excluded, failures = {}, defaultdict(list), 0, 0, 0, 0, 0
                        for sample in samples:
                            labels, bins, failed = data[sample]
                            items, n_scored, n_excluded = contig_items(labels, bins, scope)
                            scored += n_scored
                            excluded += n_excluded
                            failures += failed
                            found, total = perfect_plasmids(labels, bins)
                            perfect += found
                            plasmids += total
                            stats = statistics_of(items, weighting)
                            per_sample[sample] = stats
                            values = metrics_of(stats)
                            has_plasmid = any(info["label"] == "PLASMID" for info in labels.values())
                            if values and has_plasmid:
                                # A failed run, or one that binned nothing, recovered no structure: 0, whatever the entropy convention says.
                                for m in METRICS:
                                    within[m].append(0.0 if failed or not bins else values[m])
                        pooled = metrics_of(add(list(per_sample.values())))
                        interval = bootstrap(per_sample, clusters, iterations, seed) if iterations else None
                        row = {"analysis_track": track, "taxon_group": group, "scope": scope, "weighting": weighting,
                               "tool": tool, "n_isolates": len(samples), "n_clusters": len(set(clusters.values())),
                               "n_failed_as_unbinned": failures, "contigs_scored": scored, "contigs_excluded": excluded,
                               "truth_plasmids": plasmids, "perfect_plasmids": perfect,
                               "perfect_fraction": f"{perfect / plasmids:.4f}" if plasmids else None}
                        for m in METRICS:
                            row[f"pooled_{m}"] = f"{pooled[m]:.4f}" if pooled else None
                            if interval:
                                row[f"pooled_{m}_ci_low"], row[f"pooled_{m}_ci_high"] = (f"{v:.4f}" for v in interval[m])
                            row[f"per_isolate_{m}"] = f"{sum(within[m]) / len(within[m]):.4f}" if within[m] else None
                        block.append((pooled["nmi"] if pooled else -1.0, tool, row))
                    for rank, (_, _, row) in enumerate(sorted(block, key=lambda b: (-b[0], b[1])), 1):
                        row["rank_pooled_nmi"] = rank
                        table.append(row)
    return table


def agreement_rows(run, collected):
    """Does each metric family order the binning tools as the headline endpoint (length-weighted binning F1) does?"""
    table = []
    for track, tools in sorted(collected.items()):
        families = defaultdict(lambda: defaultdict(dict))
        for tool, data in tools.items():
            for sample, (labels, bins, failed) in data.items():
                raw = run.raw.get((sample, tool, track), {})
                if not any(info["label"] == "PLASMID" for info in labels.values()):
                    continue
                for family, column, sign in (("headline_lw_bin_f1", "lw_bin_f1", 1), ("strict_lw_bin_f1", "lw_bin_f1_strict", 1),
                                             ("count_bin_f1", "bin_f1", 1), ("plaseval_dissimilarity", "bin_dissimilarity", -1)):
                    value = run_inputs.number(raw.get(column))
                    if failed:
                        value = 0.0 if sign > 0 else 1.0
                    if value is not None:
                        families[family][tool][sample] = sign * value
                row = next((r for r in run.rows if r["sample"] == sample and r["tool"] == tool), None) if not failed else None
                cprr = 0.0 if failed else (row or {}).get("sample_cprr")
                if cprr is not None:
                    families["isolate_cprr"][tool][sample] = cprr
                for weighting in WEIGHTINGS:
                    values = metrics_of(statistics_of(contig_items(labels, bins, "all_contigs")[0], weighting))
                    for m in METRICS:
                        families[f"contig_{m}_{weighting}"][tool][sample] = 0.0 if failed or not bins or not values else values[m]
        # Every family is compared on the same isolates and tools, so a difference is the metric's and not the sample's.
        usable = {f: v for f, v in families.items() if len(v) == len(tools)}
        if "headline_lw_bin_f1" not in usable:
            continue
        shared = set.intersection(*(set(samples) for per_tool in usable.values() for samples in per_tool.values()))
        if not shared:
            continue
        orders = {}
        for family, per_tool in usable.items():
            means = {t: sum(v[s] for s in shared) / len(shared) for t, v in per_tool.items()}
            orders[family] = sorted(means, key=lambda t: (-means[t], t))
        reference = {t: i for i, t in enumerate(orders["headline_lw_bin_f1"], 1)}
        for family in sorted(orders, key=lambda f: (f != "headline_lw_bin_f1", f)):
            order = orders[family]
            tau = kendall_tau(reference, {t: i for i, t in enumerate(order, 1)})
            table.append({"analysis_track": track, "metric_family": family, "n_isolates": len(shared), "n_tools": len(order),
                          "leader": order[0], "order": ">".join(order),
                          "leader_matches_headline": "yes" if order[0] == orders["headline_lw_bin_f1"][0] else "no",
                          "kendall_tau_vs_headline": None if tau is None else f"{tau:.4f}"})
    return table


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    run_inputs.add_arguments(parser)
    parser.add_argument("--data-dir", required=True, help="data folder of the run (holds <sample>/contig_labels.tsv)")
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark")
    parser.add_argument("--bootstrap", type=int, default=1000, help="bootstrap iterations (0 writes no intervals); default 1000")
    parser.add_argument("--seed", type=int, default=20250728)
    parser.add_argument("--min-species-isolates", type=int, default=5, help="isolates a species needs for its own group; default 5")
    args = parser.parse_args(argv)
    run = run_inputs.load(args)
    prefix = args.out_prefix or os.path.join(args.results_dir, "benchmark")
    collected = collect(run, args.data_dir)
    table = clustering_rows(run, collected, args.bootstrap, args.seed, args.min_species_isolates)
    run_inputs.write_table(prefix + ".contig_clustering.tsv", FIELDS, table)
    agreement = agreement_rows(run, collected)
    run_inputs.write_table(prefix + ".metric_family_agreement.tsv", AGREEMENT_FIELDS, agreement)
    if not table:
        print("[contig_clustering] no binning tool has both contig labels and bins on a shared isolate set; tables are empty")
    else:
        print(f"[contig_clustering] {len(table)} row(s) -> {prefix}.contig_clustering.tsv; "
              f"{len(agreement)} metric-family row(s) -> {prefix}.metric_family_agreement.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
