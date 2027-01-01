#!/usr/bin/env python3
"""
report_model_charts.py -- the charts of the "Reliability and models" view of the report (sections rel-calibration ... rel-exact).

Every chart is drawn from a table an evaluation-side model wrote, with the report's own SVG primitives (python/report_gs.py): no library, no network, and the
table behind each chart, its CSV and its evidence chip come from gs.card. Descriptive and exploratory: nothing here scores or ranks a tool. A blank is left out
and counted, never drawn as zero; a model below its gate shows its reason instead of a chart.

  rel-calibration  reliability diagram (isotonic curve of the observed plasmid share against the calibrated probability, with the diagonal) and the error before and after calibration
  rel-conformal    observed against nominal coverage per stratum, and the reliability lower bound per unit
  rel-consensus    each evidence family in sensitivity / 1 - specificity space, and the dependence between families
  rel-repeats      the feasible copy number of each molecule in each repeat
  rel-ablation     the F1 difference of each arm against the baseline, and the worst genus
  rel-features     the AUC difference of each feature model against the ridge model, and its calibration error
  rel-exact        the registered dissimilarity against the exact one

  sections(results_dir)   the sections that have something to draw (empty when no table is there)
  SECTION_IDS             their ids

Standard library only.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibration_tools as ct  # noqa: E402
import report_common as rc  # noqa: E402
import report_gs as gs  # noqa: E402

esc = rc.esc
SECTION_IDS = ["rel-calibration", "rel-conformal", "rel-consensus", "rel-repeats", "rel-ablation", "rel-features", "rel-exact"]
FIGURE_SECTIONS = list(SECTION_IDS)
MAX_UNITS = 2000                       # rows a scatter of units draws; the table and CSV hold the rest


def _f(value):
    return gs.num(value)


def _rows(ctx, name):
    return ctx.t(name) or []


def _card(fid, title, chart, tables, columns, command, how, rows=None):
    return gs.card(fid, title, chart, tables, columns, producer="python/report_model_charts.py", command=command, how=how, source_rows=rows)


def _withheld(rows, what):
    """A model writes its status per row; when every row is withheld the page says so with the first reason instead of drawing empty axes."""
    if rows and all((r.get("status") or "") not in ("ok", "in_domain", "backoff", "underdetermined") for r in rows):
        reason = next((r.get("reason") for r in rows if r.get("reason")), "")
        return "%s is withheld: %s" % (what, reason or "the gate is not met")
    return ""


# ------------------------------------------------------------------------------------------------ calibration
def reliability_rows(ctx):
    """Calibrated probability of every contig joined to its truth label (the join is by sample and contig); unlabelled contigs are not drawn."""
    truth = {}
    for r in _rows(ctx, "consensus_contigs"):
        label = (r.get("truth_label") or "").strip().upper()
        if label in ("PLASMID", "CHROMOSOME", "CHROM"):
            truth[(r.get("sample"), r.get("contig"))] = 1 if label == "PLASMID" else 0
    out = []
    for r in _rows(ctx, "tier_calibration_contigs"):
        p, y = _f(r.get("p_calibrated")), truth.get((r.get("sample"), r.get("contig")))
        if p is not None and y is not None:
            out.append({"sample": r.get("sample"), "contig": r.get("contig"), "genus": r.get("genus"), "p": p, "y": y})
    return out


def reliability_chart(rows):
    if len(rows) < 2 or len({r["y"] for r in rows}) < 2:
        return gs.empty_chart("needs contigs of both kinds with a truth label: %d labelled contig(s) joined" % len(rows))
    model = ct.isotonic_fit([r["p"] for r in rows], [r["y"] for r in rows])
    curve = [(x, v) for x, v in zip(model["x_lo"], model["value"])]
    bins = ct.reliability_bins([r["p"] for r in rows], [r["y"] for r in rows], n_bins=10)
    pts = [(b["mean_pred"], b["rate"]) for b in bins]
    chart = gs.curve_chart([("observed share (isotonic fit)", curve), ("observed share (ten equal bins)", pts)], "Reliability of the calibrated plasmid probability",
                           "calibrated probability", "share that is plasmid", diagonal=True, xdomain=(0, 1), ydomain=(0, 1), step=True)
    chart.rows = [{"bin": b["bin"], "contigs": b["n"], "mean_predicted": round(b["mean_pred"], 4), "observed_share": round(b["rate"], 4),
                   "wilson_low": round(b["wilson"][0], 4) if b["wilson"] else "", "wilson_high": round(b["wilson"][1], 4) if b["wilson"] else ""} for b in bins]
    return chart


@gs.figure("rel_reliability", "models", "Reliability of the calibrated probability", ["consensus_contigs", "tier_calibration_contigs"], producer="python/consensus_calibration.py",
           command="plasbench analysis consensus-calibration", requires={"tier_calibration_contigs": ["sample", "contig", "p_calibrated"], "consensus_contigs": ["sample", "contig", "truth_label"]},
           join_keys="sample,contig", how="A curve on the diagonal means the probability matches what happened. It needs contigs with a truth label, so it exists only for isolates with a reference.")
def fig_reliability(ctx):
    rows = reliability_rows(ctx)
    chart = reliability_chart(rows)
    return _card("rel_reliability", "Reliability of the calibrated probability", chart, ["consensus_contigs", "tier_calibration_contigs"],
                 ["bin", "contigs", "mean_predicted", "observed_share", "wilson_low", "wilson_high"], "plasbench analysis consensus-calibration",
                 "Labelled contigs: %d. Bins with no contig are not drawn." % len(rows))


@gs.figure("rel_calibration_error", "models", "Calibration error before and after", ["score_calibration"], producer="python/consensus_calibration.py",
           command="plasbench analysis consensus-calibration", requires={"score_calibration": ["genus", "ece_raw", "ece_calibrated", "status"]},
           how="Each genus: error of the raw score (open) and of the calibrated probability (filled). Lower is better; a genus with a reason is withheld.")
def fig_calibration_error(ctx):
    rows = _rows(ctx, "score_calibration")
    if not rows:
        return _card("rel_calibration_error", "Calibration error before and after", gs.empty_chart("benchmark.score_calibration.tsv was not written"), ["score_calibration"], [], "plasbench analysis consensus-calibration", "")
    held = _withheld(rows, "Score calibration")
    chart = gs.empty_chart(held) if held else gs.range_chart(rows, "genus", point="ece_calibrated", extra="ece_raw", title="Expected calibration error by genus", xlabel="error (lower is better)", sort=False)
    return _card("rel_calibration_error", "Calibration error before and after", chart, ["score_calibration"], ["genus", "contigs", "clusters", "calibrator", "train_clusters", "ece_raw", "ece_calibrated", "brier_raw", "brier_calibrated", "worst_genus", "status", "reason"],
                 "plasbench analysis consensus-calibration", "", rows)


# ------------------------------------------------------------------------------------------------ conformal
@gs.figure("rel_conformal_coverage", "models", "Observed against nominal coverage", ["conformal_coverage"], producer="python/conformal_confidence.py",
           command="plasbench analysis conformal-confidence", requires={"conformal_coverage": ["stratum", "heldout_units", "nominal", "observed_coverage", "se", "status"]},
           how="Exploratory design: the observed coverage of each stratum with a 95% band (1.96 standard errors); the dashed line is the nominal level. A stratum under the gate is withheld.")
def fig_conformal_coverage(ctx):
    rows = [dict(r) for r in _rows(ctx, "conformal_coverage")]
    if not rows:
        return _card("rel_conformal_coverage", "Observed against nominal coverage", gs.empty_chart("benchmark.conformal_coverage.tsv was not written"), ["conformal_coverage"], [], "plasbench analysis conformal-confidence", "")
    for r in rows:
        o, se = _f(r.get("observed_coverage")), _f(r.get("se"))
        r["low"] = "" if o is None or se is None else round(max(0.0, o - 1.96 * se), 4)
        r["high"] = "" if o is None or se is None else round(min(1.0, o + 1.96 * se), 4)
    nominal = next((_f(r.get("nominal")) for r in rows if _f(r.get("nominal")) is not None), None)
    held = _withheld(rows, "Conformal coverage")
    chart = gs.empty_chart(held) if held else gs.range_chart(rows, "stratum", point="observed_coverage", lo="low", hi="high", ref=nominal, domain=(0, 1), title="Observed coverage by stratum", xlabel="coverage", sort=False)
    return _card("rel_conformal_coverage", "Observed against nominal coverage", chart, ["conformal_coverage"],
                 ["stratum", "heldout_units", "heldout_clusters", "nominal", "observed_coverage", "se", "z", "claim_allowed", "status", "reason"], "plasbench analysis conformal-confidence", "", rows)


@gs.figure("rel_conformal_units", "models", "Reliability lower bound per unit", ["conformal_risk"], producer="python/conformal_confidence.py",
           command="plasbench analysis conformal-confidence", requires={"conformal_risk": ["unit", "stratum", "status", "predicted_loss", "reliability_lower_bound"]},
           how="Each unit: its predicted loss against the lower bound on its reliability. A unit out of domain has no bound and is not drawn.")
def fig_conformal_units(ctx):
    rows = _rows(ctx, "conformal_risk")
    if not rows:
        return _card("rel_conformal_units", "Reliability lower bound per unit", gs.empty_chart("benchmark.conformal_risk.tsv was not written"), ["conformal_risk"], [], "plasbench analysis conformal-confidence", "")
    chart = gs.scatter_chart(rows[:MAX_UNITS], "predicted_loss", "reliability_lower_bound", group="status", title="Reliability lower bound per unit", xlabel="predicted loss", ylabel="reliability lower bound", ydomain=(0, 1))
    return _card("rel_conformal_units", "Reliability lower bound per unit", chart, ["conformal_risk"],
                 ["unit", "stratum", "used_stratum", "status", "calibration_units", "calibration_clusters", "q_hat", "predicted_loss", "upper_bound_loss", "reliability_lower_bound", "statement"], "plasbench analysis conformal-confidence", "", rows)


# ------------------------------------------------------------------------------------------------ evidence families
@gs.figure("rel_family_plane", "models", "Evidence families in error space", ["latent_class_tools"], producer="python/latent_class_tools.py",
           command="plasbench analysis latent-class-tools", requires={"latent_class_tools": ["family", "stratum", "sensitivity", "specificity", "status"]},
           how="Each family and stratum is a point: sensitivity against 1 - specificity, estimated without a reference. The diagonal is no skill; up and to the left is better.")
def fig_family_plane(ctx):
    rows = []
    for r in _rows(ctx, "latent_class_tools"):
        s, sp = _f(r.get("sensitivity")), _f(r.get("specificity"))
        if s is not None and sp is not None:
            d = dict(r)
            d["false_positive_rate"] = round(1 - sp, 4)
            rows.append(d)
    allrows = _rows(ctx, "latent_class_tools")
    if not rows:
        return _card("rel_family_plane", "Evidence families in error space", gs.empty_chart(_withheld(allrows, "The latent-class model") or "benchmark.latent_class_tools.tsv has no estimated family"), ["latent_class_tools"], [], "plasbench analysis latent-class-tools", "")
    chart = gs.scatter_chart(rows, "false_positive_rate", "sensitivity", label="family", group="family", title="Sensitivity against false positive rate", xlabel="1 - specificity", ylabel="sensitivity", xdomain=(0, 1), ydomain=(0, 1), diagonal=True)
    return _card("rel_family_plane", "Evidence families in error space", chart, ["latent_class_tools"],
                 ["family", "stratum", "votes", "clusters", "sensitivity", "specificity", "balanced_accuracy", "ba_low", "ba_high", "true_sensitivity", "true_specificity", "dependent_with", "scope", "status", "reason"], "plasbench analysis latent-class-tools", "", rows)


@gs.figure("rel_dependence", "models", "Dependence between evidence families", ["latent_class_pairs"], producer="python/latent_class_tools.py",
           command="plasbench analysis latent-class-tools", requires={"latent_class_pairs": ["family_a", "family_b", "z", "status"]},
           how="Agreement above what independence predicts (z, red) means two families repeat each other's evidence and should not be counted as two votes.")
def fig_dependence(ctx):
    rows = _rows(ctx, "latent_class_pairs")
    if not rows:
        return _card("rel_dependence", "Dependence between evidence families", gs.empty_chart("benchmark.latent_class_pairs.tsv was not written"), ["latent_class_pairs"], [], "plasbench analysis latent-class-tools", "")
    chart = gs.heat_chart(rows, "family_a", "family_b", "z", title="Excess agreement between families (z)", diverging=True)
    return _card("rel_dependence", "Dependence between evidence families", chart, ["latent_class_pairs"], ["family_a", "family_b", "contigs", "agree_observed", "agree_expected", "z", "status"], "plasbench analysis latent-class-tools", "", rows)


# ------------------------------------------------------------------------------------------------ repeats
def ladder_rows(rows):
    """One row per molecule of each repeat: the lowest and highest copy number any acceptable assignment gives it. feasible_ranges is 'molecule:n' or 'molecule:lo-hi'."""
    out = []
    for r in rows:
        for part in (r.get("feasible_ranges") or "").split(";"):
            if ":" not in part:
                continue
            name, rng = part.rsplit(":", 1)
            lo, _, hi = rng.partition("-")
            lo_v, hi_v = _f(lo), _f(hi or lo)
            if lo_v is None or hi_v is None:
                continue
            out.append({"item": "%s / %s / %s" % (r.get("sample"), r.get("repeat"), name), "low": lo_v, "high": hi_v, "tool": r.get("tool")})
    return out


@gs.figure("rel_copy_ladder", "models", "Feasible copy number of each molecule", ["repeat_multiplicity"], producer="python/repeat_depth_decomposition.py",
           command="plasbench analysis repeat-depth", requires={"repeat_multiplicity": ["sample", "repeat", "feasible_ranges", "status"]},
           how="A bar is the range of copy numbers that fit the read depth; a single mark means the depth fixes it. A wide bar is a repeat the depth cannot resolve.")
def fig_copy_ladder(ctx):
    rows = _rows(ctx, "repeat_multiplicity")
    cols = ["sample", "tool", "repeat", "depth", "molecules", "status", "feasible_ranges", "representative", "representative_relative_likelihood", "alternatives", "subtraction", "subtraction_agrees", "tool_assignment", "tool_assignment_status", "work_nodes", "reason"]
    lad = ladder_rows(rows)
    if not lad:
        return _card("rel_copy_ladder", "Feasible copy number of each molecule", gs.empty_chart(_withheld(rows, "Repeat decomposition") or "no repeat has a feasible assignment"), ["repeat_multiplicity"], cols, "plasbench analysis repeat-depth", "", rows)
    chart = gs.range_chart(lad[:60], "item", lo="low", hi="high", title="Feasible copies per molecule", xlabel="copies", sort=False)
    chart.truncated = max(0, len(lad) - 60)
    return _card("rel_copy_ladder", "Feasible copy number of each molecule", chart, ["repeat_multiplicity"], cols, "plasbench analysis repeat-depth", "", rows)


# ------------------------------------------------------------------------------------------------ ablation
@gs.figure("rel_ablation", "models", "Ablation against the baseline", ["model_ablation"], producer="python/model_ablation.py",
           command="plasbench analysis model-ablation", requires={"model_ablation": ["arm", "f1_diff_vs_baseline", "low", "high", "verdict", "status"]},
           how="The F1 difference of each arm against the baseline with its interval; an interval that includes 0 means the arm adds no measured value.")
def fig_ablation(ctx):
    rows = _rows(ctx, "model_ablation")
    if not rows:
        return _card("rel_ablation", "Ablation against the baseline", gs.empty_chart("benchmark.model_ablation.tsv was not written"), ["model_ablation"], [], "plasbench analysis model-ablation", "")
    held = _withheld(rows, "The ablation")
    chart = gs.empty_chart(held) if held else gs.range_chart(rows, "arm", point="f1_diff_vs_baseline", lo="low", hi="high", ref=0, title="F1 difference against the baseline", xlabel="F1 difference", sort=False)
    return _card("rel_ablation", "Ablation against the baseline", chart, ["model_ablation"],
                 ["arm", "kind", "contigs", "clusters", "abstained", "precision", "recall", "f1", "worst_genus", "worst_genus_f1", "f1_diff_vs_baseline", "low", "high", "baseline", "verdict", "status", "reason"], "plasbench analysis model-ablation", "", rows)


@gs.figure("rel_ablation_genus", "models", "F1 of each arm in each genus", ["model_ablation_strata"], producer="python/model_ablation.py",
           command="plasbench analysis model-ablation", requires={"model_ablation_strata": ["arm", "genus", "f1", "status"]},
           how="A genus where an arm is far below the others is where it fails; a blank cell is a genus with no contigs for that arm, not zero.")
def fig_ablation_genus(ctx):
    rows = _rows(ctx, "model_ablation_strata")
    if not rows:
        return _card("rel_ablation_genus", "F1 of each arm in each genus", gs.empty_chart("benchmark.model_ablation_strata.tsv was not written"), ["model_ablation_strata"], [], "plasbench analysis model-ablation", "")
    chart = gs.heat_chart(rows, "arm", "genus", "f1", title="F1 by arm and genus", domain=(0, 1))
    return _card("rel_ablation_genus", "F1 of each arm in each genus", chart, ["model_ablation_strata"], ["arm", "genus", "contigs", "tp", "fp", "fn", "f1", "status"], "plasbench analysis model-ablation", "", rows)


# ------------------------------------------------------------------------------------------------ feature models
@gs.figure("rel_feature_models", "models", "Feature models against ridge", ["feature_model_comparison"], producer="python/feature_model_comparison.py",
           command="plasbench analysis feature-models", requires={"feature_model_comparison": ["model", "auc_diff_vs_ridge", "diff_low", "diff_high", "status"]},
           how="The AUC difference of each model against the ridge model, out of fold, with its interval. An interval that includes 0 is no measured gain.")
def fig_feature_models(ctx):
    rows = _rows(ctx, "feature_model_comparison")
    if not rows:
        return _card("rel_feature_models", "Feature models against ridge", gs.empty_chart("benchmark.feature_model_comparison.tsv was not written"), ["feature_model_comparison"], [], "plasbench analysis feature-models", "")
    held = _withheld(rows, "The feature-model comparison")
    chart = gs.empty_chart(held) if held else gs.range_chart(rows, "model", point="auc_diff_vs_ridge", lo="diff_low", hi="diff_high", ref=0, title="AUC difference against ridge", xlabel="AUC difference", sort=False)
    return _card("rel_feature_models", "Feature models against ridge", chart, ["feature_model_comparison"],
                 ["model", "units", "groups", "oof_auc", "auc_diff_vs_ridge", "diff_low", "diff_high", "oof_ece_raw", "oof_ece_calibrated", "status", "reason"], "plasbench analysis feature-models", "", rows)


@gs.figure("rel_tier_precision", "models", "Precision of each evidence tier", ["tier_calibration"], producer="python/consensus_calibration.py",
           command="plasbench analysis consensus-calibration", requires={"tier_calibration": ["stratum", "tier", "precision", "low", "high", "status"]},
           how="The share of contigs in a tier that are plasmid, with its interval; a tier with too few contigs is withheld with its reason.")
def fig_tier_precision(ctx):
    rows = [dict(r, item="%s / %s" % (r.get("stratum"), r.get("tier"))) for r in _rows(ctx, "tier_calibration")]
    cols = ["stratum", "tier", "rule_id", "contigs", "clusters", "plasmid", "precision", "low", "high", "replicon_rule_contigs", "replicon_rule_precision", "all_tiered_precision", "status", "reason"]
    if not rows:
        return _card("rel_tier_precision", "Precision of each evidence tier", gs.empty_chart("benchmark.tier_calibration.tsv was not written"), ["tier_calibration"], cols, "plasbench analysis consensus-calibration", "")
    chart = gs.range_chart(rows, "item", point="precision", lo="low", hi="high", domain=(0, 1), title="Precision by tier", xlabel="share that is plasmid", sort=False)
    return _card("rel_tier_precision", "Precision of each evidence tier", chart, ["tier_calibration"], cols, "plasbench analysis consensus-calibration", "", rows)


@gs.figure("rel_calibrated_contigs", "models", "Raw score against calibrated probability", ["tier_calibration_contigs"], producer="python/consensus_calibration.py",
           command="plasbench analysis consensus-calibration", requires={"tier_calibration_contigs": ["sample", "contig", "tier", "genus", "score", "p_calibrated", "nn_distance", "status"]},
           how="Each contig's raw score against its calibrated probability; a flat stretch is where calibration pooled scores that could not be told apart.")
def fig_calibrated_contigs(ctx):
    rows = _rows(ctx, "tier_calibration_contigs")
    cols = ["sample", "contig", "tier", "genus", "score", "p_calibrated", "nn_distance", "status"]
    if not rows:
        return _card("rel_calibrated_contigs", "Raw score against calibrated probability", gs.empty_chart("benchmark.tier_calibration_contigs.tsv was not written"), ["tier_calibration_contigs"], cols, "plasbench analysis consensus-calibration", "")
    chart = gs.scatter_chart(rows[:MAX_UNITS], "score", "p_calibrated", group="tier", title="Raw score against calibrated probability", xlabel="raw score", ylabel="calibrated probability", ydomain=(0, 1))
    return _card("rel_calibrated_contigs", "Raw score against calibrated probability", chart, ["tier_calibration_contigs"], cols, "plasbench analysis consensus-calibration", "", rows)


@gs.figure("rel_family_votes", "models", "Family votes against estimated plasmid probability", ["latent_class_contigs"], producer="python/latent_class_tools.py",
           command="plasbench analysis latent-class-tools", requires={"latent_class_contigs": ["sample", "contig", "stratum", "families_voting", "plasmid_votes", "p_plasmid", "majority_call", "truth_label", "status"]},
           how="Each contig: how many families voted plasmid against the probability the model estimates without a reference; the truth label, where there is one, is in the table.")
def fig_family_votes(ctx):
    rows = _rows(ctx, "latent_class_contigs")
    cols = ["sample", "contig", "stratum", "families_voting", "plasmid_votes", "p_plasmid", "majority_call", "truth_label", "status"]
    if not rows:
        return _card("rel_family_votes", "Family votes against estimated plasmid probability", gs.empty_chart("benchmark.latent_class_contigs.tsv was not written"), ["latent_class_contigs"], cols, "plasbench analysis latent-class-tools", "")
    chart = gs.scatter_chart(rows[:MAX_UNITS], "plasmid_votes", "p_plasmid", group="majority_call", title="Votes against estimated probability", xlabel="families voting plasmid", ylabel="estimated plasmid probability", ydomain=(0, 1))
    return _card("rel_family_votes", "Family votes against estimated plasmid probability", chart, ["latent_class_contigs"], cols, "plasbench analysis latent-class-tools", "", rows)


@gs.figure("rel_repeat_alternatives", "models", "Alternative copy-number assignments", ["repeat_alternatives"], producer="python/repeat_depth_decomposition.py",
           command="plasbench analysis repeat-depth", requires={"repeat_alternatives": ["sample", "tool", "repeat", "rank", "assignment", "misfit_z", "relative_likelihood", "representative"]},
           how="Each alternative assignment that fits the depth, with its relative likelihood. When several are close, the depth does not decide between them.")
def fig_repeat_alternatives(ctx):
    rows = [dict(r, item="%s / %s #%s" % (r.get("repeat"), r.get("assignment"), r.get("rank"))) for r in _rows(ctx, "repeat_alternatives")]
    cols = ["sample", "tool", "repeat", "rank", "assignment", "misfit_z", "relative_likelihood", "representative"]
    if not rows:
        return _card("rel_repeat_alternatives", "Alternative copy-number assignments", gs.empty_chart("benchmark.repeat_alternatives.tsv was not written"), ["repeat_alternatives"], cols, "plasbench analysis repeat-depth", "")
    chart = gs.bar_chart(rows[:40], "item", "relative_likelihood", title="Relative likelihood of each assignment", domain=(0, 1), sort=False)
    return _card("rel_repeat_alternatives", "Alternative copy-number assignments", chart, ["repeat_alternatives"], cols, "plasbench analysis repeat-depth", "", rows)


@gs.figure("rel_feature_units", "models", "Ridge against boosted stumps per unit", ["feature_model_units"], producer="python/feature_model_comparison.py",
           command="plasbench analysis feature-models", requires={"feature_model_units": ["unit", "group", "outcome", "ridge", "naive_bayes", "boosted_stumps"]},
           how="Each unit's out-of-fold prediction from the ridge model against the boosted stumps, coloured by what happened; points on the diagonal are units the two models agree on.")
def fig_feature_units(ctx):
    rows = _rows(ctx, "feature_model_units")
    cols = ["unit", "group", "outcome", "ridge", "naive_bayes", "boosted_stumps"]
    if not rows:
        return _card("rel_feature_units", "Ridge against boosted stumps per unit", gs.empty_chart("benchmark.feature_model_units.tsv was not written"), ["feature_model_units"], cols, "plasbench analysis feature-models", "")
    chart = gs.scatter_chart(rows[:MAX_UNITS], "ridge", "boosted_stumps", group="outcome", title="Ridge against boosted stumps", xlabel="ridge", ylabel="boosted stumps", xdomain=(0, 1), ydomain=(0, 1), diagonal=True)
    return _card("rel_feature_units", "Ridge against boosted stumps per unit", chart, ["feature_model_units"], cols, "plasbench analysis feature-models", "", rows)


# ------------------------------------------------------------------------------------------------ exact dissimilarity
@gs.figure("rel_dissim_exact", "models", "Registered against exact dissimilarity", ["dissim_exact"], producer="python/dissim_exact.py",
           command="plasbench analysis dissim-exact", requires={"dissim_exact": ["sample", "tool", "status", "registered_dissimilarity", "exact_dissimilarity"]},
           how="Each point is one tool on one isolate. On the diagonal the capped search found the best value; below it the exact value is lower. It is shown beside the registered value and changes no score.")
def fig_dissim_exact(ctx):
    rows = _rows(ctx, "dissim_exact")
    if not rows:
        return _card("rel_dissim_exact", "Registered against exact dissimilarity", gs.empty_chart("benchmark.dissim_exact.tsv was not written"), ["dissim_exact"], [], "plasbench analysis dissim-exact", "")
    chart = gs.scatter_chart(rows[:MAX_UNITS], "registered_dissimilarity", "exact_dissimilarity", group="tool", title="Registered against exact dissimilarity", xlabel="registered", ylabel="exact", diagonal=True)
    return _card("rel_dissim_exact", "Registered against exact dissimilarity", chart, ["dissim_exact"],
                 ["sample", "tool", "status", "registered_dissimilarity", "registered_search", "exact_dissimilarity", "exact_search", "difference", "repeat_families", "components", "largest_component_families", "calls"], "plasbench analysis dissim-exact", "", rows)


# ------------------------------------------------------------------------------------------------ sections
SECTIONS = [
    ("rel-calibration", "Calibration", "Does a probability of 0.8 mean 80%? The reliability of the calibrated contig probability and the error before and after calibration.", ["rel_reliability", "rel_calibration_error", "rel_tier_precision", "rel_calibrated_contigs"]),
    ("rel-conformal", "Conformal reliability", "How often the stated reliability held on contigs the model had not seen, per stratum. A stratum under its gate makes no claim.", ["rel_conformal_coverage", "rel_conformal_units"]),
    ("rel-consensus", "Evidence families", "How good each kind of evidence is without a reference, and which families repeat each other.", ["rel_family_plane", "rel_dependence", "rel_family_votes"]),
    ("rel-repeats", "Repeat copy number", "What the read depth says about how many times each molecule carries a repeat.", ["rel_copy_ladder", "rel_repeat_alternatives"]),
    ("rel-ablation", "Ablation", "What each added piece of the scoring adds, measured against the baseline.", ["rel_ablation", "rel_ablation_genus"]),
    ("rel-features", "Feature models", "Whether a richer model beats the ridge model, out of fold.", ["rel_feature_models", "rel_feature_units"]),
    ("rel-exact", "Exact dissimilarity", "The scorer's search is capped on large graphs; this is the exact value, beside the registered one.", ["rel_dissim_exact"]),
]


def sections(results_dir, data=None):
    """Sections that have at least one table behind them. A section whose tables are all absent is left out, so a run without a model adds nothing."""
    ctx = gs.Ctx(results_dir)
    out = []
    for sid, title, lead, figs in SECTIONS:
        names = {t for f in figs for t in gs.REGISTRY[f]["tables"]}
        if not any(ctx.t(n) for n in names):
            continue
        body = "".join(gs.REGISTRY[f]["func"](ctx) for f in figs)
        out.append(rc.section(sid, title, esc(lead), body))
    return out
