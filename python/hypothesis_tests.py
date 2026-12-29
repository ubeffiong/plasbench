#!/usr/bin/env python3
"""Judge the hypotheses H8 to H10 that are not about a safeguard (confirmed by the owner on 2026-12-29, not yet registered).

H1 to H7 ask whether removing a safeguard changes a ranking and are judged by `safeguard_ablation.py`.
These three ask about the tools, so they are judged here, from the rows of `config/research_hypotheses.tsv`
whose `variant` is `hypothesis_tests`. Each outcome is `supported`, `not_supported` or `not_assessable`,
and a hypothesis is never judged below `--min-clusters` (default 20) independent clusters.

  H8   merge_rate_higher_with_shared_is
       Of the pairs of truth plasmids of one isolate, those that share an insertion sequence (the same
       `insertion_sequence` label in the truth features) are put in one reconstructed record more often
       than those that do not. Per study cluster: merge rate of sharing pairs minus the rate of the
       others, averaged over the tools; supported when the interval of those differences lies above 0.
       A pair is merged by a tool when one of its records holds at least --containment of the k-mers of both.
  H9   ml_slope_more_negative
       Learned classifiers (method_class ml_classification) lose more recovery per unit of distance from the
       reference database than the other tools: the median slope of the generalisation table is lower for
       them by at least the threshold. Tools are not independent draws, so this needs --min-tools in each
       group and no interval is claimed. The training set each learned tool used is NOT recorded anywhere
       yet, so "far from its training data" is read as "far from the public database".
  H10  binners_degrade_more
       Under the mixed_strain stress knob, binning tools fall further below their own baseline than
       classification tools: the mean relative_to_baseline of the classifiers at the hardest tested value
       exceeds the binners' by at least the threshold. Needs the genome count of the stress table to reach
       --min-clusters.

Exploratory for any data seen before the hypotheses are registered; confirmatory only for data first examined after registration.
Standard library only.
"""
import argparse
import csv
import statistics
import sys
from collections import defaultdict

import power_analysis as pa
from epi_fidelity import kmers, read_fasta
from plasbench_common import number, read_tsv_rows
from resampling import interval

FIELDS = ("hypothesis", "statement", "criterion", "observed", "n_clusters", "outcome", "registration_status")
VARIANT = "hypothesis_tests"


def contained(a, b):
    return len(a & b) / len(a) if a else 0.0


def h8(truth, features, preds, clusters, containment, k, min_clusters):
    is_labels = defaultdict(set)
    for row in features:
        if row.get("feature_type") == "insertion_sequence" and row.get("label"):
            is_labels[row["sequence_id"]].add(row["label"])
    tk = {n: kmers(s, k) for n, s in truth.items()}
    by_sample = defaultdict(list)
    for name in truth:
        by_sample[name.split("/")[0]].append(name)
    per_cluster = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))  # cluster -> tool -> [shared merged, shared, other merged, other]
    for tool, records in preds.items():
        pk = defaultdict(list)
        for name, seq in records.items():
            pk[name.split("/")[0]].append(kmers(seq, k))
        for sample, names in by_sample.items():
            cluster = clusters.get(sample, f"sample:{sample}")
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    a, b = names[i], names[j]
                    merged = any(contained(tk[a], r) >= containment and contained(tk[b], r) >= containment for r in pk.get(sample, []))
                    shared = bool(is_labels[a] & is_labels[b])
                    cell = per_cluster[cluster][tool]
                    cell[(0 if shared else 2)] += merged
                    cell[(1 if shared else 3)] += 1
    diffs = []
    for cluster, tools in per_cluster.items():
        per_tool = [c[0] / c[1] - c[2] / c[3] for c in tools.values() if c[1] and c[3]]
        if per_tool:
            diffs.append(sum(per_tool) / len(per_tool))
    if len(diffs) < min_clusters:
        return f"{len(diffs)} cluster(s) hold both kinds of pair; needs {min_clusters}", len(diffs), "not_assessable"
    low, high = interval(diffs)
    if low is None:
        return "no interval", len(diffs), "not_assessable"
    return f"mean difference in merge rate {sum(diffs) / len(diffs):.3f} (95% interval {low:.3f} to {high:.3f})", len(diffs), "supported" if low > 0 else "not_supported"


def h9(slopes, classes, threshold, min_tools):
    groups = {"ml": [], "other": []}
    for row in slopes:
        value = number(row.get("slope_recovered_per_distance"))
        if value is None or row.get("status") not in ("", None, "ok", "exploratory"):
            continue
        groups["ml" if classes.get(row["tool"]) == "ml_classification" else "other"].append(value)
    if min(len(groups["ml"]), len(groups["other"])) < min_tools:
        return f"{len(groups['ml'])} learned and {len(groups['other'])} other tool(s) have a slope; needs {min_tools} of each", "", "not_assessable"
    ml, other = statistics.median(groups["ml"]), statistics.median(groups["other"])
    return f"median slope: learned {ml:.3f}, other {other:.3f}", "", "supported" if other - ml >= threshold else "not_supported"


def h10(stress, classes, threshold, min_clusters, min_tools):
    rows = [r for r in stress if r.get("row_type") == "point" and r.get("knob") == "mixed_strain" and number(r.get("relative_to_baseline")) is not None]
    if not rows:
        return "no mixed_strain rows in the stress table", "", "not_assessable"
    genomes = min(int(number(r.get("genomes")) or 0) for r in rows)
    if genomes < min_clusters:
        return f"{genomes} genome(s) in the stress table; needs {min_clusters}", genomes, "not_assessable"
    hardest = min(number(r["value"]) for r in rows)  # mixed_strain gets harder as the strains get more alike
    groups = {"binning": defaultdict(list), "classification": defaultdict(list)}
    for r in rows:
        if number(r["value"]) != hardest:
            continue
        kind = classes.get(r["tool"], "")
        key = "binning" if kind in ("binning", "reassembly") else "classification" if kind in ("classification", "ml_classification") else None
        if key:
            groups[key][r["tool"]].append(number(r["relative_to_baseline"]))
    means = {k: [sum(v) / len(v) for v in tools.values()] for k, tools in groups.items()}
    if min(len(means["binning"]), len(means["classification"])) < min_tools:
        return f"{len(means['binning'])} binner(s) and {len(means['classification'])} classifier(s) in the table; needs {min_tools} of each", genomes, "not_assessable"
    b, c = sum(means["binning"]) / len(means["binning"]), sum(means["classification"]) / len(means["classification"])
    return f"relative to baseline at mixed_strain={hardest}: binners {b:.3f}, classifiers {c:.3f}", genomes, "supported" if c - b >= threshold else "not_supported"


def judge(hypotheses, args):
    classes = {r["tool"]: r.get("method_class", "") for r in read_tsv_rows(args.capabilities)} if args.capabilities else {}
    rows = []
    for h in hypotheses:
        if h.get("variant") != VARIANT:
            continue
        criterion, threshold = h["criterion"], float(h["threshold"] or 0)
        if criterion == "merge_rate_higher_with_shared_is":
            if not (args.truth and args.features and args.pred):
                observed, n, outcome = "needs the truth plasmids, their features and tool records", "", "not_assessable"
            else:
                truth = read_fasta(args.truth)
                preds = {}
                for item in args.pred:
                    tool, _, path = item.partition("=")
                    preds[tool] = read_fasta(path)
                observed, n, outcome = h8(truth, read_tsv_rows(args.features), preds, pa.read_clusters(args.sample_sheet), args.containment, args.k, args.min_clusters)
        elif criterion == "ml_slope_more_negative":
            if not args.slopes:
                observed, n, outcome = "needs the generalisation slope table", "", "not_assessable"
            else:
                observed, n, outcome = h9(read_tsv_rows(args.slopes), classes, threshold, args.min_tools)
        elif criterion == "binners_degrade_more":
            if not args.stress:
                observed, n, outcome = "needs the stress-thresholds table", "", "not_assessable"
            else:
                observed, n, outcome = h10(read_tsv_rows(args.stress), classes, threshold, args.min_clusters, args.min_tools)
        else:
            raise SystemExit(f"ERROR: unknown criterion {criterion!r} in the hypothesis table")
        rows.append({"hypothesis": h["id"], "statement": h["statement"], "criterion": f"{criterion} {h['threshold']}".strip(), "observed": observed, "n_clusters": n,
                     "outcome": outcome, "registration_status": h["registration_status"]})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hypotheses", default=str(__import__("pathlib").Path(__file__).resolve().parent.parent / "config" / "research_hypotheses.tsv"))
    ap.add_argument("--capabilities", default=str(__import__("pathlib").Path(__file__).resolve().parent.parent / "config" / "tool_capabilities.tsv"))
    ap.add_argument("--truth", help="FASTA of the truth plasmids named <sample>/<replicon> (H8)")
    ap.add_argument("--features", help="truth features with sequence_id as <sample>/<replicon>, feature_type and label (H8)")
    ap.add_argument("--pred", action="append", help="tool=FASTA named <sample>/<record> (H8); repeatable")
    ap.add_argument("--sample-sheet", help="the study clusters (H8)")
    ap.add_argument("--slopes", help="benchmark.generalisation_slope.tsv (H9)")
    ap.add_argument("--stress", help="the stress-thresholds table (H10)")
    ap.add_argument("--containment", type=float, default=0.3)
    ap.add_argument("--k", type=int, default=15)
    ap.add_argument("--min-clusters", type=int, default=20)
    ap.add_argument("--min-tools", type=int, default=3)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    rows = judge(read_tsv_rows(args.hypotheses), args)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}: " + ", ".join(f"{r['hypothesis']}={r['outcome']}" for r in rows))
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
