#!/usr/bin/env python3
"""
report_evidence_rest.py -- the remaining panels of the evidence view: what makes a plasmid hard, whether a probability can be trusted, how the tools behave
under deliberate disturbance, what a run costs, and what the metrics themselves guarantee.

Each panel draws numbers a table already holds (a few count rows); nothing is scored. A blank stays "not available". Standard library only.
"""
import os
from collections import Counter

import report_common as rc
import report_evidence as ev
import report_evidence_charts as ch
import report_evidence_panels as panels

DIFFICULTY_ID, CALIBRATION_ID, ROBUSTNESS_ID, COST_ID, DESIGN_ID = "ev-difficulty", "ev-calibration", "ev-robustness", "ev-cost", "ev-design"
BAR_LIMIT, SCATTER_LIMIT, GRID_LIMIT = 40, 600, 60
FEATURES = (("coef_log_length", "length (log)"), ("coef_gc_offset", "GC offset from the chromosome"), ("coef_repeat_density", "repeat density"),
            ("coef_shared_with_others", "sequence shared with other molecules"))
num, thin, panel, filters = panels.num, panels.thin, panels.panel, panels.filters


def section(identifier, title, lead, body):
    return rc.section(identifier, title, lead, "".join(body))


def bars(part, label, value, note=None, tool="tool", limit=BAR_LIMIT):
    """One bar per row; a row whose evidence is too thin has no value."""
    return [{"label": label(r), "tool": r.get(tool) or "", "value": None if thin(r) else num(r, value), "note": note(r) if note else ""} for r in part[:limit]]


def difficulty_section(ctx):
    def coefficients(part, key):
        rows = [{"label": f"{r['tool']}: {title}", "tool": r["tool"], "value": num(r, field), "thin": thin(r)} for r in part for field, title in FEATURES]
        return ch.interval_chart("Which plasmid properties go with failure", rows[:BAR_LIMIT], "standardised coefficient (above 0: recovered more often)", zero=0.0)

    withheld_tools = {r.get("tool") for r in (rc.read_tsv(ev.table_path(ctx[0], "difficulty_model")) or []) if thin(r)}

    def model_withheld(r):
        return "the tool's model is withheld" if r.get("tool") in withheld_tools else ""

    def predicted(part, key):
        points = [{"label": f"{r['tool']}: {r['sample_id']}/{r['replicon_id']}", "tool": r["tool"], "x": num(r, "predicted"), "y": num(r, "observed")}
                  for r in part if not model_withheld(r)][:SCATTER_LIMIT]
        return ch.scatter_chart("Predicted chance of recovery against what happened", points, "predicted, from models that did not see the plasmid", "recovered (1) or not (0)")

    def lineages(part, key):
        sizes = {r["lineage"]: num(r, "lineage_size") for r in part}
        counted = [{"label": name, "value": size} for name, size in sorted(sizes.items(), key=lambda kv: (-(kv[1] or 0), kv[0]))[:BAR_LIMIT]]
        return ch.bar_chart("How many truth plasmids belong to each lineage", counted, "plasmids in the lineage")

    def clusters(part, key):
        rows = [{"label": f"{r['tool']}: {kind}", "tool": r["tool"], "value": num(r, "mean"), "low": num(r, f"{kind}_low"), "high": num(r, f"{kind}_high"), "thin": thin(r)}
                for r in part for kind in ("study", "lineage")]
        return ch.interval_chart("Intervals from study clusters and from lineage clusters", rows[:BAR_LIMIT], "mean, with each clustering's interval")

    def bands(part, key):
        order = sorted({r["band"] for r in part})
        series = {}
        for r in part:
            series.setdefault(r["tool"], [None] * len(order))[order.index(r["band"])] = None if thin(r) else num(r, "recovered_fraction")
        return ch.slope_chart("Recovery against distance from the reference databases", series, order, "distance band of the plasmid")

    def release(part, key):
        order = [p for p in ("before", "after") if any(r.get("period") == p for r in part)]
        series = {}
        for r in part:
            if r.get("period") in order:
                series.setdefault(r["tool"], [None] * len(order))[order.index(r["period"])] = None if thin(r) else num(r, "recovered_fraction")
        return ch.slope_chart("Recovery before and after the database release date", series, order, "when the plasmid was deposited")

    def skill(part, key):
        rows = [{"label": r["tool"], "tool": r["tool"], "value": num(r, "mean_skill"), "low": num(r, "ci_low"), "high": num(r, "ci_high"), "thin": thin(r)} for r in part]
        return ch.interval_chart("Gain over the best trivial baseline", rows, "share of the headroom gained (0: no better than the baseline)", zero=0.0)

    def transport(part, key):
        return ch.bar_chart("How much sequence would have to move to match the truth", bars(part, lambda r: r["tool"], "micro_distance"), "distance, 0 is a perfect match", hi=1.0)

    def held_out(part, key):
        return ch.bar_chart("Regret when a whole group is held out", bars(part, lambda r: f"{r['level']}: {r['held_out_group']}", "mean_regret",
                                                                           lambda r: f"(single best tool: {r.get('single_best_mean_regret') or 'not available'})", tool=""),
                            "mean regret of the recommendation")

    body = [filters(ctx, ("difficulty_model", "generalisation")),
            panel(ctx, "ev-difficulty-coefficients", "What makes a plasmid hard for a tool?", "difficulty_model", "difficulty-model",
                  [("Tool", "tool"), ("Plasmids", "plasmids"), ("Recovered", "recovered"), ("Cross-validated AUC", "cv_auc"), ("Status", "status"), *((t, f) for f, t in FEATURES)],
                  coefficients, "A model that does not predict better than chance is withheld and gives no advice. A coefficient is an association, not a cause.",
                  hidden_when_thin=tuple(f for f, _t in FEATURES)),
            panel(ctx, "ev-difficulty-plasmids", "Does the difficulty model predict the outcome?", "difficulty_plasmids", "difficulty-model",
                  [("Tool", "tool"), ("Isolate", "sample_id"), ("Replicon", "replicon_id"), ("Observed", "observed"), ("Predicted", "predicted")], predicted,
                  "Predictions of a withheld model are not shown.", hidden_when_thin=("predicted",), why_thin=model_withheld),
            panel(ctx, "ev-lineages", "How independent are the truth plasmids?", "plasmid_lineage", "plasmid-lineage",
                  [("Isolate", "sample_id"), ("Replicon", "replicon_id"), ("Lineage", "lineage"), ("Lineage size", "lineage_size"), ("Weight", "weight")], lineages),
            panel(ctx, "ev-lineage-samples", "Which lineage does each isolate count towards?", "plasmid_lineage_samples", "plasmid-lineage",
                  [("Isolate", "sample_id"), ("Cluster", "source_study")]),
            panel(ctx, "ev-cluster-sensitivity", "Do the intervals change when plasmid lineage sets the clusters?", "cluster_sensitivity", "cluster-sensitivity",
                  [("Tool", "tool"), ("Samples", "samples"), ("Study clusters", "study_clusters"), ("Lineage clusters", "lineage_clusters"), ("Mean", "mean"),
                   ("Study, from", "study_low"), ("Study, to", "study_high"), ("Lineage, from", "lineage_low"), ("Lineage, to", "lineage_high"), ("Status", "status")],
                  clusters, "A sensitivity check beside the registered intervals, which stay as they are.",
                  hidden_when_thin=("study_low", "study_high", "lineage_low", "lineage_high")),
            panel(ctx, "ev-generalisation", "Do tools fall off as a plasmid gets further from their databases?", "generalisation", "generalisation-curve",
                  [("Tool", "tool"), ("Distance band", "band"), ("Plasmids", "plasmids"), ("Mean completeness", "mean_completeness"), ("Recovered", "recovered_fraction"),
                   ("Status", "status")], bands, hidden_when_thin=("mean_completeness", "recovered_fraction")),
            panel(ctx, "ev-generalisation-slope", "How steep is the fall?", "generalisation_slope", "generalisation-curve",
                  [("Tool", "tool"), ("Plasmids", "plasmids"), ("Slope per unit of distance", "slope_recovered_per_distance"), ("Status", "status")]),
            panel(ctx, "ev-deposition", "Is recovery lower for plasmids deposited after the databases were built?", "deposition_split", "deposition-split",
                  [("Tool", "tool"), ("Cut-off", "cutoff"), ("Period", "period"), ("Samples", "samples"), ("Plasmids", "plasmids"), ("Recovered", "recovered_fraction"),
                   ("Status", "status")], release, hidden_when_thin=("mean_completeness", "recovered_fraction")),
            panel(ctx, "ev-baseline-skill", "Is each tool better than a trivial guess?", "baseline_skill", "baseline-skill",
                  [("Tool", "tool"), ("Metric", "metric"), ("Paired isolates", "paired_samples"), ("Study clusters", "clusters"), ("Skill", "mean_skill"), ("From", "ci_low"),
                   ("To", "ci_high"), ("Status", "status")], skill, hidden_when_thin=("mean_skill", "ci_low", "ci_high")),
            panel(ctx, "ev-transport", "How far is each prediction from the truth as a whole?", "plasmid_transport", "plasmid-transport",
                  [("Tool", "tool"), ("Samples", "samples"), ("Truth bp", "truth_bp"), ("Predicted bp", "predicted_bp"), ("Micro distance", "micro_distance"),
                   ("Macro distance", "macro_distance"), ("Worst isolate", "worst_sample"), ("Status", "status")], transport),
            panel(ctx, "ev-held-out", "Does the recommendation work for a group it has not seen?", "leave_taxon_out", "leave-taxon-out",
                  [("Level", "level"), ("Held out", "held_out_group"), ("Isolates", "n_isolates"), ("Training isolates", "n_training_isolates"), ("Mean regret", "mean_regret"),
                   ("Single best tool", "single_best_mean_regret"), ("Near-optimal rate", "near_optimal_rate"), ("Status", "status")], held_out),
            panel(ctx, "ev-hypotheses", "What became of the proposed hypotheses?", "hypothesis_tests", "hypothesis-tests",
                  [("Hypothesis", "hypothesis"), ("Statement", "statement"), ("Observed", "observed"), ("Clusters", "n_clusters"), ("Outcome", "outcome"),
                   ("Registration", "registration_status")], None, "These are proposals. Nothing here is a registered result.")]
    lead = "Which plasmids are hard, how independent is the evidence, and does performance carry over to sequences and groups a tool has not met?"
    return section(DIFFICULTY_ID, "Difficulty and generalisation", lead, body)


def calibration_section(ctx):
    def curve(part, key):
        series = {}
        for r in part:
            x, y = num(r, "coverage"), num(r, "precision")
            if x is not None and y is not None:
                series.setdefault(r["tool"], []).append((x, y))
        return ch.line_chart("Precision as more of the sequence is accepted", series, "share of scored bases called plasmid (most confident first)",
                             "precision of what is called", refs=(0.95, 0.99), preview="Preview a precision target")

    def scores(part, key):
        return ch.bar_chart("How much can be called plasmid at 95% precision", bars(part, lambda r: r["tool"], "coverage_at_p95", lambda r: f"(99%: {r.get('coverage_at_p99') or 'never reached'})"),
                            "share of scored bases", hi=1.0)

    body = [filters(ctx, ("selective_prediction",)),
            panel(ctx, "ev-risk-coverage", "If only the confident calls are kept, how often are they right?", "selective_prediction_curve", "selective-prediction",
                  [("Tool", "tool"), ("Coverage", "coverage"), ("Precision", "precision")], curve,
                  "Only tools that give a probability appear. A long curve is drawn from at most 200 of its points."),
            panel(ctx, "ev-selective", "How much can be trusted at a given precision?", "selective_prediction", "selective-prediction",
                  [("Tool", "tool"), ("Samples", "samples"), ("Records", "records"), ("Log score", "log_score"), ("Area under risk-coverage", "aurc"),
                   ("Coverage at 95%", "coverage_at_p95"), ("Coverage at 99%", "coverage_at_p99"), ("Status", "status")], scores,
                  "Lower log score and lower area are better. Brier score and calibration error are in the calibration section of the report.",
                  hidden_when_thin=("log_score", "aurc", "coverage_at_p95", "coverage_at_p99"))]
    def tiers_right(part, key):
        rows = [{"label": f"{r['tier']}: {r['rule_id']}", "value": num(r, "precision"), "low": num(r, "low"), "high": num(r, "high"), "thin": thin(r)}
                for r in part if r.get("stratum") == "all"]
        return ch.interval_chart("Share of each tier that really is plasmid", rows[:BAR_LIMIT], "share of the tier's contigs, with a cluster-bootstrap interval", lo=0.0, hi=1.0)

    def families(part, key):
        rows = [{"label": f"{r['family']} ({r['stratum']})", "value": num(r, "balanced_accuracy"), "low": num(r, "ba_low"), "high": num(r, "ba_high"), "thin": thin(r)}
                for r in part if r.get("family") != "*"]
        return ch.interval_chart("Estimated balanced accuracy of each evidence family", rows[:BAR_LIMIT],
                                 "among contigs that at least one tool called plasmid; not a population error rate", lo=0.0, hi=1.0)

    def no_probability(r):
        return thin(r) or ("outside the calibrated range" if r.get("status") == "out_of_domain_uncalibrated" else "")

    body += [panel(ctx, "ev-tier-precision", "How often is a consensus tier right?", "tier_calibration", "consensus-calibration",
                   [("Stratum", "stratum"), ("Tier", "tier"), ("Rule", "rule_id"), ("Contigs", "contigs"), ("Clusters", "clusters"), ("Plasmid", "plasmid"),
                    ("Precision", "precision"), ("From", "low"), ("To", "high"), ("Replicon rule alone", "replicon_rule_precision"),
                    ("Every tiered contig", "all_tiered_precision"), ("Status", "status"), ("Reason", "reason")], tiers_right,
                   "Below the cluster or organism gate only counts are given.",
                   hidden_when_thin=("precision", "low", "high", "replicon_rule_precision", "all_tiered_precision")),
             panel(ctx, "ev-score-calibration", "Is the evidence score calibrated in a genus it has not seen?", "score_calibration", "consensus-calibration",
                   [("Genus", "genus"), ("Contigs", "contigs"), ("Clusters", "clusters"), ("Calibrator", "calibrator"), ("ECE, raw", "ece_raw"),
                    ("ECE, calibrated", "ece_calibrated"), ("Brier, raw", "brier_raw"), ("Brier, calibrated", "brier_calibrated"), ("Status", "status"), ("Reason", "reason")],
                   None, hidden_when_thin=("ece_raw", "ece_calibrated", "brier_raw", "brier_calibrated")),
             panel(ctx, "ev-contig-probability", "Which contigs have a calibrated probability?", "tier_calibration_contigs", "consensus-calibration",
                   [("Isolate", "sample"), ("Contig", "contig"), ("Tier", "tier"), ("Score", "score"), ("Calibrated probability", "p_calibrated"), ("Status", "status")],
                   None, hidden_when_thin=("p_calibrated",), why_thin=no_probability),
             panel(ctx, "ev-family-errors", "How often is each family of evidence wrong, with no family taken as the truth?", "latent_class_tools", "latent-class-tools",
                   [("Family", "family"), ("Length band", "stratum"), ("Votes", "votes"), ("Sensitivity", "sensitivity"), ("Specificity", "specificity"),
                    ("Balanced accuracy", "balanced_accuracy"), ("From", "ba_low"), ("To", "ba_high"), ("True sensitivity", "true_sensitivity"),
                    ("True specificity", "true_specificity"), ("Depends on", "dependent_with"), ("Status", "status")], families,
                   "A latent-class estimate from the votes. Families are assumed to err independently; a dependent pair is flagged.",
                   hidden_when_thin=("sensitivity", "specificity", "balanced_accuracy", "ba_low", "ba_high")),
             panel(ctx, "ev-family-pairs", "Which families err together?", "latent_class_pairs", "latent-class-tools",
                   [("Family A", "family_a"), ("Family B", "family_b"), ("Contigs", "contigs"), ("Agreed", "agree_observed"), ("Expected if independent", "agree_expected"),
                    ("z", "z"), ("Status", "status")], None),
             panel(ctx, "ev-family-contigs", "What does the model say about each contested contig?", "latent_class_contigs", "latent-class-tools",
                   [("Isolate", "sample"), ("Contig", "contig"), ("Families voting", "families_voting"), ("Plasmid votes", "plasmid_votes"), ("Model probability", "p_plasmid"),
                    ("Majority", "majority_call"), ("Truth", "truth_label"), ("Status", "status")], None, hidden_when_thin=("p_plasmid",))]
    lead = "Some tools say how sure they are. Can that number be used to decide what to act on?"
    return section(CALIBRATION_ID, "Calibration: can a tool's confidence be used?", lead, body)


def grid(title, rows, row_field, column_field, text, order, colours, caption):
    """A row x column grid of outcome words, one cell per table row."""
    names = sorted({r[row_field] for r in rows})[:GRID_LIMIT]
    columns = sorted({r[column_field] for r in rows})
    cells = {(r[row_field], r[column_field]): {"text": text(r), "title": f"{r[row_field]}, {r[column_field]}: {text(r)}. {r.get('detail') or r.get('counterexample') or ''}".strip()}
             for r in rows}
    return ch.level_grid(title, names, columns, cells, order, caption, colours=colours)


def robustness_section(ctx):
    def invariance(part, key):
        words = {"identical": "same", "differs_in_bins": "bins differ", "differs_in_calls": "calls differ", "not_run": "not run"}
        return grid("Does the answer stay the same when the input is rearranged", part, "transform", "tool", lambda r: words.get(r.get("status"), r.get("status") or "?"),
                    ("same", "bins differ", "calls differ", "not run"), (4, 1, 0, 5), "Rows: the change made to the input. Columns: tools.")

    def containment(part, key):
        words = {"contained": "contained", "collateral": "spread", "not_run": "not run", "not_applicable": "n/a"}
        return grid("Does a planted defect stay where it was planted", part, "defect", "tool", lambda r: words.get(r.get("status"), r.get("status") or "?"),
                    ("contained", "spread", "not run", "n/a"), (4, 0, 5, 5), "Spread: calls changed away from the damaged contigs.")

    def gap(part, key):
        rows = [{"label": f"{r['tool']}: {r['label_a']} − {r['label_b']}", "tool": r["tool"], "value": num(r, "mean_gap"), "low": num(r, "ci_low"), "high": num(r, "ci_high"),
                 "thin": thin(r)} for r in part]
        return ch.interval_chart("Difference between the two arms", rows, "paired difference of the metric", zero=0.0)

    def recovery(part, key):
        rows = [{"label": r["tool"], "tool": r["tool"], "counts": {p: num(r, p) for p in ("whole", "merged", "fragmented", "missed")}} for r in part]
        return ch.stacked_chart("What happened to each plasmid in the graph", rows, ("whole", "merged", "fragmented", "missed"), "share of plasmids")

    def ceiling(part, key):
        points = [{"label": f"{r['tool']}: {r['plasmid']}", "tool": r["tool"], "x": num(r, "single_molecule_ceiling"), "y": num(r, "represented_fraction")} for r in part[:SCATTER_LIMIT]]
        return ch.scatter_chart("What a tool recovered against what the assembly allows", points, "most that one graph component holds", "share the tool recovered", identity=True)

    def coverage(part, key):
        rows = [{"label": f"{r['clusters']} clusters × {r['isolates_per_cluster']}: {name}", "value": num(r, field), "note": f"(nominal {r.get('nominal') or '?'})"}
                for r in part for name, field in (("item response model", "irt_coverage"), ("bootstrap", "bootstrap_coverage"))]
        return ch.bar_chart("How often do the intervals contain the truth in simulation", rows[:BAR_LIMIT], "share of simulated intervals that did", hi=1.0)

    body = [filters(ctx, ("metamorphic", "defect_injection", "arm_gap")),
            panel(ctx, "ev-metamorphic", "Is a tool's answer stable?", "metamorphic", "metamorphic-audit",
                  [("Tool", "tool"), ("Change", "transform"), ("Outcome", "status"), ("Base overlap", "base_overlap"), ("Contigs changed", "contigs_changed"),
                   ("Bins agreeing", "partition_agreement"), ("Detail", "detail")], invariance),
            panel(ctx, "ev-defects", "Does damage to one contig stay local?", "defect_injection", "defect-injection",
                  [("Tool", "tool"), ("Defect", "defect"), ("Outcome", "status"), ("Damaged", "affected"), ("Called before", "called_before"), ("Called after", "called_after"),
                   ("Changed elsewhere", "collateral"), ("Detail", "detail")], containment),
            panel(ctx, "ev-arm-gap", "How much does the result change between two arms of a run?", "arm_gap", "arm-gap",
                  [("Tool", "tool"), ("Metric", "metric"), ("Arm A", "label_a"), ("Arm B", "label_b"), ("Paired isolates", "paired_samples"), ("Study clusters", "clusters"),
                   ("Difference", "mean_gap"), ("From", "ci_low"), ("To", "ci_high"), ("Status", "status")], gap, hidden_when_thin=("mean_gap", "ci_low", "ci_high")),
            panel(ctx, "ev-graph-recovery", "How are plasmids recovered on the assembly graph?", "graph_eval", "graph-eval",
                  [("Tool", "tool"), ("Precision", "precision"), ("Recall", "recall"), ("F1", "f1"), ("Plasmids", "plasmids"), ("Whole", "whole"), ("Merged", "merged"),
                   ("Fragmented", "fragmented"), ("Missed", "missed")], recovery),
            panel(ctx, "ev-graph-ceiling", "Was the tool or the assembly the limit?", "graph_paths", "graph-eval",
                  [("Tool", "tool"), ("Plasmid", "plasmid"), ("Status", "status"), ("Recovered", "represented_fraction"), ("Components", "components"),
                   ("One-molecule ceiling", "single_molecule_ceiling"), ("Assembly limited", "assembly_limited")], ceiling),
            panel(ctx, "ev-interval-coverage", "Can the uncertainty intervals be believed?", "irt_calibration", "irt-calibration",
                  [("Clusters", "clusters"), ("Isolates per cluster", "isolates_per_cluster"), ("Replicates", "replicates"), ("Item response coverage", "irt_coverage"),
                   ("Bootstrap coverage", "bootstrap_coverage"), ("Nominal", "nominal"), ("Status", "status")], coverage, "A simulation of the method, not a result for any tool.")]
    lead = "What happens to a tool's answer when the input is rearranged, damaged or swapped? These are deliberate experiments, kept apart from the measured results."
    return section(ROBUSTNESS_ID, "Robustness: stress, damage and limits", lead, body)


def cost_section(ctx):
    def pareto(part, key):
        points = [{"label": r["tool"], "tool": r["tool"], "x": num(r, "thread_hours_per_isolate"), "y": num(r, "mean_endpoint")} for r in part]
        return ch.scatter_chart("Accuracy against compute", points, "thread-hours per isolate (lower is cheaper)", "mean of the ranking metric")

    def memory(part, key):
        values = bars(part, lambda r: f"{r['tool']} ({r.get('profile') or 'profile not recorded'})", "peak_memory_gb")
        return ch.bar_chart("Peak memory", values, "gigabytes", preview="Preview a memory limit (GB)")

    body = [filters(ctx, ("cost_accuracy", "cost_estimate")),
            panel(ctx, "ev-pareto", "What does a gain in accuracy cost?", "cost_accuracy", None,
                  [("Tool", "tool"), ("Metric", "ranking_metric"), ("Isolates", "isolates"), ("Study clusters", "clusters"), ("Mean", "mean_endpoint"),
                   ("Thread-hours per isolate", "thread_hours_per_isolate"), ("Peak memory GB", "peak_memory_gb"), ("Dominated by", "dominated_by"), ("Status", "status")],
                  pareto, "Up and to the left is better. Runtime depends on the hardware of this run.", hidden_when_thin=("dominated_by",)),
            panel(ctx, "ev-cost-estimate", "What would a run cost, and does it fit a laptop?", "cost_estimate", "cost-estimate",
                  [("Tool", "tool"), ("Profile", "profile"), ("Thread-hours per isolate", "thread_hours_per_isolate"), ("US$ per isolate", "usd_per_isolate"),
                   ("kg CO₂e per isolate", "kg_co2e_per_isolate"), ("Peak memory GB", "peak_memory_gb"), ("Fits a laptop", "fits_laptop"), ("Assumption", "assumption")],
                  memory, "Money and carbon come from the stated profile's prices and factors; they are assumptions, not measurements."),
            disk_card(ctx)]
    lead = "What each tool needs to run, beside what it achieved."
    return section(COST_ID, "Cost: compute, memory and carbon", lead, body)


def disk_card(ctx):
    """Each run's disk reads and writes and what its folder holds, from stage 4's resource table; blank cells are not measured."""
    path = os.path.join(str(ctx[0]), "tool_run_resources.tsv")
    fields = ("disk_read_mb", "disk_written_mb", "run_folder_kb")
    rows = [r for r in (rc.read_tsv(path) or []) if any(r.get(f) for f in fields)]
    if not rows:
        return ("<div class='ev-card' id='ev-disk'><div class='ev-card-head'><h3>How much does each run read, write and leave on disk?</h3></div>"
                f"<p>{ev.state_chip('unavailable')}</p><p class='ev-note'>Not measured in this run: stage 4 records it in tool_run_resources.tsv where GNU time is installed.</p></div>")
    cells = [[r.get("sample", ""), r.get("tool", ""), *(r.get(f) or rc.missing("not measured") for f in fields)] for r in rows[:panels.MAX_ROWS]]
    cut = f" The table shows the first {panels.MAX_ROWS} of {len(rows)} rows." if len(rows) > panels.MAX_ROWS else ""
    return str(ev.card("ev-disk", "How much does each run read, write and leave on disk?", ["Isolate", "Tool", "Read MB", "Written MB", "Run folder KB"], cells,
                       [{"source": "tool_run_resources.tsv", "tool": r.get("tool", ""), "sample": r.get("sample", "")} for r in rows[:panels.MAX_ROWS]],
                       sources=("tool_run_resources.tsv",), note="Reads served from memory are not counted. The run folder is measured after the run; the peak of temporary files is not sampled." + cut))


def design_section(ctx):
    def axioms(part, key):
        return grid("Which guarantees does each metric keep", part, "metric", "axiom", lambda r: (r.get("result") or "?").replace("_", " "),
                    ("satisfied", "violated", "not applicable"), (4, 0, 5), "Rows: metrics. Columns: properties a metric should have. A violated cell has a counterexample in the table.")

    def priorities(part, key):
        values = [{"label": f"{r['order']}. {r['candidate']}", "value": num(r, "priority"), "note": f"({(r.get('cluster_status') or '').replace('_', ' ')})"} for r in part[:BAR_LIMIT]]
        return ch.bar_chart("Which isolate would add the most", values, "priority")

    def methods(part, key):
        counted = Counter((r.get("method_class") or "not recorded").replace("_", " ") for r in part)
        return ch.bar_chart("Tools by method class", [{"label": name, "value": float(n)} for name, n in sorted(counted.items())], "tools")

    body = [panel(ctx, "ev-axioms", "What can each metric be trusted to do?", "metric_axioms", "metric-axioms",
                  [("Property", "axiom"), ("Metric", "metric"), ("Trials", "trials"), ("Result", "result"), ("Counterexample", "counterexample")], axioms, grouped=False),
            panel(ctx, "ev-tool-cards", "What is each tool and what does it rely on?", "tool_cards", "tool-cards",
                  [("Tool", "tool"), ("Method", "method_class"), ("Input", "primary_input"), ("Track", "analysis_track"), ("Task", "evaluation_task"),
                   ("Validation", "validation_status"), ("Runtime", "runtime"), ("Reference database", "database"), ("Database release", "database_release_date")], methods),
            panel(ctx, "ev-adaptive", "Which isolate should be added next?", "adaptive_design", "adaptive-design",
                  [("Order", "order"), ("Candidate", "candidate"), ("Cluster", "cluster"), ("Cluster status", "cluster_status"), ("Predicted gap", "predicted_gap"),
                   ("Priority", "priority"), ("Nearest isolates", "nearest_isolates"), ("Trust", "trust")], priorities)]
    lead = "The yardsticks and the entrants: what the metrics guarantee, what each tool is, and where more evidence would help most."
    return section(DESIGN_ID, "Design: metrics, tools and next isolates", lead, body)


def sections(results_dir, status, tiers):
    ctx = (results_dir, status, tiers)
    return [(DIFFICULTY_ID, "Difficulty", str(difficulty_section(ctx))), (CALIBRATION_ID, "Calibration", str(calibration_section(ctx))),
            (ROBUSTNESS_ID, "Robustness", str(robustness_section(ctx))), (COST_ID, "Cost", str(cost_section(ctx))), (DESIGN_ID, "Design", str(design_section(ctx)))]
