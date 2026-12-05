#!/usr/bin/env python3
"""
safeguard_ablation.py -- do PlasBench's evaluation safeguards change what can be concluded?

The research question (docs/RESEARCH_QUESTION.md) is how much of the apparent difference between plasmid tools survives
the safeguards. This script answers it on a finished run. For each analysis track and evaluation task it ranks the tools
with every safeguard of the pre-registered protocol (`full_protocol`), then removes or adds ONE safeguard at a time:

  without_failure_accounting   a failed run is dropped instead of scoring zero
  without_reference_filter     every reference counts, whatever its tier or independence
  without_species_balance      isolates are pooled instead of averaging qualifying species
  without_clustering           isolates are resampled one by one, not by study or clonal group
  with_strict_scoring          predicted sequence with no retained alignment is charged against precision

and reports, for each: the leader, the order, Kendall's tau against the full protocol, whether the leader changed, how
many tool pairs have a paired-difference interval that excludes zero, and the median width of those intervals.

Outputs (never a rank used anywhere else; scores.tsv and the leaderboard are untouched):
  <prefix>.safeguard_ablation.tsv      one row per track, task and variant
  <prefix>.hypothesis_outcomes.tsv     config/research_hypotheses.tsv evaluated against those rows

Reading it honestly: pair counts are NOT corrected for multiplicity and are descriptive. A hypothesis is only evaluated
where the full-protocol population has at least --min-evaluation-clusters independent clusters; otherwise it is
`not_assessable`, never `not_supported`. Hypotheses read after the data were seen are exploratory.

Usage:
  python python/safeguard_ablation.py --results-dir results --sample-sheet samples.tsv --out-prefix results/benchmark

Standard library only.
"""

import argparse
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import headline_design as hd  # noqa: E402
import run_inputs  # noqa: E402
from rank_sensitivity import kendall_tau, strict_f1  # noqa: E402
from resampling import MIN_CLUSTERS_CI  # noqa: E402

HYPOTHESES = os.path.join(HERE, "..", "config", "research_hypotheses.tsv")
FULL = "full_protocol"
VARIANTS = (FULL, "without_failure_accounting", "without_reference_filter", "without_species_balance",
            "without_clustering", "with_strict_scoring", "with_repeats_resolved",
            "with_repeats_resolved_strict")
FIELDS = ["analysis_track", "task", "metric", "variant", "status", "population", "n_isolates", "n_clusters", "n_tools",
          "leader", "order", "leader_changed", "kendall_tau_vs_full", "n_pairs", "n_pairs_with_interval",
          "n_pairs_separated", "median_interval_width", "max_abs_score_change"]
OUTCOME_FIELDS = ["hypothesis", "statement", "analysis_track", "task", "variant", "criterion", "observed", "n_clusters",
                  "outcome", "registration_status"]


def strict_rows(run, rows, metric, column=None):
    """Copies of rows whose ranking value is a stricter form of the metric; None when the run has no such form.

    column=None is the long-standing strict form (unaligned sequence charged); otherwise a resolved-repeat column suffix
    ("resolved_lower" or "resolved_strict", repeat_resolution.py)."""
    if metric not in ("lw_bin_f1", "f1"):
        return None
    result, found = [], False
    for row in rows:
        raw = run.raw.get((row["sample"], row["tool"], row["analysis_track"]), {})
        if column:
            value = run_inputs.number(raw.get(f"{metric}_{column}"))
        else:
            value = run_inputs.number(raw.get("lw_bin_f1_strict")) if metric == "lw_bin_f1" else strict_f1(raw)
        found = found or value is not None
        copy = dict(row)
        # A plasmid-bearing isolate scored by the permissive metric but with no strict value is left blank, never zero.
        copy[metric] = value if row.get(metric) is not None else None
        result.append(copy)
    return result if found else None


def evaluate(run, rows, failed, plasmid_samples, metric, species_balance=True, clustering=True):
    """Rank one group's tools on their shared isolates and test every pair."""
    by_tool, shared, _ = hd.shared_values(rows, metric, failed, known_tools=set(failed), eligible_samples=plasmid_samples
                                          & ({r["sample"] for r in rows} | set().union(set(), *failed.values())))
    tools = sorted(t for t, values in by_tool.items() if values)
    if not tools or not shared:
        return None
    samples = sorted(shared)
    strata_map = run.design.strata_for(samples) if species_balance else None
    if strata_map:
        samples = [s for s in samples if s in strata_map]
        strata = [strata_map[s] for s in samples]
    else:
        strata = None
    groups = [run.design.cluster(s) if clustering else f"sample:{s}" for s in samples]
    scores = {t: hd.macro_mean([by_tool[t][s] for s in samples], strata) for t in tools}
    order = sorted(tools, key=lambda t: (-scores[t], t))
    contenders = [t for t in order if not run.design.is_baseline(t)]
    widths, separated, assessed, pairs = [], 0, 0, 0
    for i, first in enumerate(order):
        for second in order[i + 1:]:
            if run.design.is_baseline(first) or run.design.is_baseline(second):
                continue
            pairs += 1
            differences = [by_tool[first][s] - by_tool[second][s] for s in samples]
            low, high = hd.resampling_interval(differences, groups, strata, bounds=(-1.0, 1.0))
            if low is None or high is None:
                continue
            assessed += 1
            widths.append(high - low)
            separated += low > 0 or high < 0
    return {"scores": scores, "order": order, "leader": contenders[0] if contenders else "",
            "n_isolates": len(samples), "n_clusters": len(set(groups)),
            "n_real_clusters": len({run.design.cluster(s) for s in samples}), "n_tools": len(contenders),
            "n_pairs": pairs, "n_pairs_with_interval": assessed, "n_pairs_separated": separated,
            "median_interval_width": statistics.median(widths) if widths else None}


def ablate(run):
    """Rows of the ablation table."""
    primary = run.selection.rows
    available = run.selection.status == hd.PRIMARY_AVAILABLE
    population = "primary" if available else "provisional_all_samples"
    table = []
    for track, task, rows, failed, plasmid_samples in run_inputs.groups(run, primary):
        metric = hd.ranking_metric(track, task)
        results, reasons = {}, {}
        results[FULL] = evaluate(run, rows, failed, plasmid_samples, metric)
        results["without_failure_accounting"] = evaluate(run, rows, {t: set() for t in failed}, plasmid_samples, metric)
        if available:
            everything = [g for g in run_inputs.groups(run, run.rows) if g[:2] == (track, task)]
            if everything:
                _, _, all_rows, all_failed, all_plasmid = everything[0]
                if {r["sample"] for r in all_rows} <= {r["sample"] for r in rows} and set().union(*all_failed.values()) <= set().union(*failed.values()):
                    # Every reference already qualifies, so there is no filter to remove: identical sides would read as "no effect" when nothing was compared.
                    reasons["without_reference_filter"] = "not_assessable_every_reference_already_qualifies"
                else:
                    results["without_reference_filter"] = evaluate(run, all_rows, all_failed, all_plasmid, metric)
        else:
            reasons["without_reference_filter"] = "not_assessable_primary_analysis_unavailable"
        full = results[FULL]
        if full and run.design.strata_for(sorted({r["sample"] for r in rows})):
            results["without_species_balance"] = evaluate(run, rows, failed, plasmid_samples, metric, species_balance=False)
        else:
            reasons["without_species_balance"] = "not_assessable_no_species_qualifies"
        results["without_clustering"] = evaluate(run, rows, failed, plasmid_samples, metric, clustering=False)
        strict = strict_rows(run, rows, metric)
        if strict is None:
            reasons["with_strict_scoring"] = "not_assessable_no_strict_form_of_this_metric"
        else:
            results["with_strict_scoring"] = evaluate(run, strict, failed, plasmid_samples, metric)
        for variant, column in (("with_repeats_resolved", "resolved_lower"), ("with_repeats_resolved_strict", "resolved_strict")):
            resolved = strict_rows(run, rows, metric, column)
            if resolved is None:
                reasons[variant] = "not_assessable_run_has_no_resolved_repeat_columns"
            else:
                results[variant] = evaluate(run, resolved, failed, plasmid_samples, metric)
        for variant in VARIANTS:
            result = results.get(variant)
            row = {"analysis_track": track, "task": task, "metric": metric, "variant": variant,
                   "population": "all_samples" if variant == "without_reference_filter" else population}
            if result is None:
                row["status"] = reasons.get(variant, "not_assessable_no_shared_isolates")
                table.append(row)
                continue
            row.update(status="evaluated", n_isolates=result["n_isolates"], n_clusters=result["n_real_clusters"],
                       n_tools=result["n_tools"], leader=result["leader"], order=">".join(result["order"]),
                       n_pairs=result["n_pairs"], n_pairs_with_interval=result["n_pairs_with_interval"],
                       n_pairs_separated=result["n_pairs_separated"],
                       median_interval_width=_four(result["median_interval_width"]))
            if full and variant != FULL:
                ranks = {name: {t: i for i, t in enumerate(r["order"], 1)} for name, r in (("full", full), ("other", result))}
                row["leader_changed"] = "yes" if result["leader"] != full["leader"] else "no"
                row["kendall_tau_vs_full"] = _four(kendall_tau(ranks["full"], ranks["other"]))
                common = set(full["scores"]) & set(result["scores"])
                row["max_abs_score_change"] = _four(max((abs(full["scores"][t] - result["scores"][t]) for t in common), default=None))
            table.append(row)
    return table


def _four(value):
    return None if value is None else f"{value:.4f}"


def judge(hypothesis, row, full, min_clusters):
    """(observed, outcome) of one hypothesis on one variant row. Criteria are named in config/research_hypotheses.tsv."""
    if row.get("status") != "evaluated" or not full or full.get("status") != "evaluated":
        return row.get("status") or "not evaluated", "not_assessable"
    if int(full["n_clusters"]) < min_clusters or int(full["n_tools"]) < 2:
        return (f"full protocol has {full['n_clusters']} cluster(s) and {full['n_tools']} tool(s); "
                f"needs {min_clusters} and 2"), "not_assessable"
    criterion = hypothesis["criterion"]
    if criterion == "order_changes":
        tau = run_inputs.number(row.get("kendall_tau_vs_full"))
        limit = float(hypothesis["threshold"])
        changed = row.get("leader_changed") == "yes" or (tau is not None and tau < limit)
        return f"leader changed: {row.get('leader_changed')}; tau {row.get('kendall_tau_vs_full')}", \
            "supported" if changed else "not_supported"
    if criterion in ("fewer_separated_pairs_with_safeguard", "intervals_wider_with_safeguard"):
        if criterion == "fewer_separated_pairs_with_safeguard":
            if not int(full["n_pairs_with_interval"]) or not int(row["n_pairs_with_interval"]):
                return "no pair has an interval", "not_assessable"
            with_it, without = int(full["n_pairs_separated"]), int(row["n_pairs_separated"])
            holds = with_it < without
        else:
            with_it = run_inputs.number(full.get("median_interval_width"))
            without = run_inputs.number(row.get("median_interval_width"))
            if with_it is None or not without:
                return "no pair has an interval", "not_assessable"
            holds = with_it >= without * (1 + float(hypothesis["threshold"]))
        return f"with safeguard {with_it}; without {without}", "supported" if holds else "not_supported"
    raise SystemExit(f"ERROR: unknown criterion {criterion!r} in the hypothesis table")


def outcomes(table, hypotheses, min_clusters):
    by_key = {(r["analysis_track"], r["task"], r["variant"]): r for r in table}
    result = []
    for hypothesis in hypotheses:
        for (track, task, variant), row in sorted(by_key.items()):
            if variant != hypothesis["variant"]:
                continue
            full = by_key.get((track, task, FULL))
            observed, outcome = judge(hypothesis, row, full, min_clusters)
            result.append({"hypothesis": hypothesis["id"], "statement": hypothesis["statement"], "analysis_track": track,
                           "task": task, "variant": variant,
                           "criterion": f"{hypothesis['criterion']} {hypothesis['threshold']}".strip(),
                           "observed": observed, "n_clusters": (full or {}).get("n_clusters"), "outcome": outcome,
                           "registration_status": hypothesis["registration_status"]})
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    run_inputs.add_arguments(parser)
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark")
    parser.add_argument("--hypotheses", default=HYPOTHESES)
    parser.add_argument("--min-evaluation-clusters", type=int, default=20,
                        help=f"independent clusters needed before a hypothesis is judged (never below {MIN_CLUSTERS_CI}); default 20")
    args = parser.parse_args(argv)
    run = run_inputs.load(args)
    prefix = args.out_prefix or os.path.join(args.results_dir, "benchmark")
    table = ablate(run)
    run_inputs.write_table(prefix + ".safeguard_ablation.tsv", FIELDS, table)
    judged = outcomes(table, run_inputs.read_table(args.hypotheses), max(MIN_CLUSTERS_CI, args.min_evaluation_clusters))
    run_inputs.write_table(prefix + ".hypothesis_outcomes.tsv", OUTCOME_FIELDS, judged)
    if run.selection.status != hd.PRIMARY_AVAILABLE:
        print(f"[safeguard_ablation] primary analysis unavailable ({run.selection.reason}); the comparison uses all samples "
              "and is provisional.")
    counts = {name: sum(r["outcome"] == name for r in judged) for name in ("supported", "not_supported", "not_assessable")}
    print(f"[safeguard_ablation] {len(table)} row(s) -> {prefix}.safeguard_ablation.tsv; hypothesis outcomes: "
          + ", ".join(f"{k}={v}" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
