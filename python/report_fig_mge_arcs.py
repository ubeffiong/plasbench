#!/usr/bin/env python3
"""Evidence atlas, theme 4: mobile elements and repeats. Copy recovery, ARG-MGE linkage, repeat complexity, retention, resistance-gene placement.

The per-plasmid maps stay in report_maps.py and report_mge_maps.py; these cards summarise the tables behind them. Standard library only.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_gs as gs  # noqa: E402

T = "mge"


@gs.figure("is_copy_recovery", T, "Recovery of repeated IS copies", ["is_copy_recovery_summary"], "repeat_aware.py", "repeat-aware",
           {"is_copy_recovery_summary": ["tool_id", "copy_recovery_rate", "ci_low", "ci_high", "n_copies", "underpowered"]}, "tool_id",
           "Share of reference insertion-sequence copies recovered in full, with the interval over studies. 'underpowered' rows are drawn but flagged in the table.")
def is_copy_recovery(ctx):
    rows = gs.tag(ctx.t("is_copy_recovery_summary"), "_label", "tool_id", "scope")
    return dict(chart=gs.range_chart(rows, "_label", point="copy_recovery_rate", lo="ci_low", hi="ci_high", tool_key="tool_id", title="IS copy recovery", xlabel="share of copies", domain=(0, 1)),
                columns=["tool_id", "analysis_track", "scope", "n_copies", "n_plasmids", "n_studies", "n_repeated_copies", "fully_recovered", "partially_recovered", "split_across_contigs", "potentially_collapsed", "missed", "copy_recovery_rate", "ci_low", "ci_high", "collapse_rate", "missing_rate", "underpowered"])


@gs.figure("arg_mge_linkage", T, "Resistance genes kept with their mobile element", ["arg_mge_summary"], "repeat_aware.py", "repeat-aware",
           {"arg_mge_summary": ["tool_id", "measure", "group", "rate", "ci_low", "ci_high", "underpowered"]}, "tool_id",
           "Rate at which a resistance gene stays on the same molecule as its nearest insertion sequence in the reconstruction, with the interval.")
def arg_mge_linkage(ctx):
    rows = gs.tag(ctx.t("arg_mge_summary"), "_label", "tool_id", "measure", "group")
    return dict(chart=gs.range_chart(rows, "_label", point="rate", lo="ci_low", hi="ci_high", tool_key="tool_id", title="ARG-MGE linkage", xlabel="rate", domain=(0, 1)),
                columns=["tool_id", "analysis_track", "measure", "group", "numerator", "denominator", "n_plasmids", "n_studies", "rate", "ci_low", "ci_high", "underpowered"])


@gs.figure("repeat_complexity", T, "Performance by repeat complexity", ["repeat_complexity_performance"], "repeat_aware.py", "repeat-aware",
           {"repeat_complexity_performance": ["tool_id", "stratum", "value", "outcome", "underpowered"]}, "tool_id",
           "Tool x repeat-complexity stratum: the outcome (recovery) in plasmids of that stratum. Underpowered strata are marked in the table.")
def repeat_complexity(ctx):
    rows = [r for r in ctx.t("repeat_complexity_performance")]
    return dict(chart=gs.heat_chart(rows, "tool_id", "stratum", "value", title="Repeat complexity", domain=(0, 1)),
                columns=["tool_id", "analysis_track", "stratifier", "stratum", "outcome", "n_plasmids", "n_isolates", "n_studies", "value", "ci_low", "ci_high", "underpowered"])


@gs.figure("is_retention_flank", T, "IS retention as the flank widens", ["is_retention_sensitivity"], "is_retention.py", "is-retention",
           {"is_retention_sensitivity": ["tool", "flank_bp", "joined_fraction", "full_coverage"]}, "tool",
           "Fraction of IS copies joined to both flanks as the required flank length grows; a steep fall means retention depends on the flank rule.")
def is_retention_flank(ctx):
    rows, series = ctx.t("is_retention_sensitivity"), {}
    for r in rows:
        series.setdefault(r.get("tool", ""), []).append((r.get("flank_bp"), r.get("joined_fraction")))
    ch = gs.curve_chart(sorted(series.items()), title="Flank sensitivity", xlabel="flank (bp)", ylabel="joined fraction", ydomain=(0, 1.05))
    ch.rows = rows
    return dict(chart=ch, columns=["tool", "analysis_track", "flank_bp", "full_coverage", "n_copies", "joined_fraction"])


@gs.figure("mge_outcomes", T, "What happened to each mobile-element copy", ["mge_recovery"], "is_retention.py", "is-retention",
           {"mge_recovery": ["tool", "outcome", "feature_type"]}, "feature_id+tool",
           "Per tool, how many reference element copies were kept, split, collapsed, misplaced or missed.")
def mge_outcomes(ctx):
    rows = ctx.t("mge_recovery")
    if not rows:
        return dict(chart=gs.empty_chart("no mobile-element recovery table was written"), columns=[])
    wide, subs = gs.count_by(rows, "tool", sub="outcome")
    return dict(chart=gs.stack_chart(wide, "tool", [(s, s or "none", gs.colour_of(i)) for i, s in enumerate(subs)], title="Element outcomes", normalise=True, xlabel="share of copies"),
                columns=["feature_id", "feature_type", "sample", "study", "tool", "analysis_track", "molecule", "element", "family", "outcome", "placement", "record", "reason", "confidence"], source_rows=rows)


@gs.figure("arg_placement", T, "Where each resistance gene ended up", ["arg_recovery"], "repeat_aware.py", "repeat-aware",
           {"arg_recovery": ["isolate_id", "gene", "tool_id", "recovery_class", "replicon_assignment"]}, "isolate_id+gene",
           "Gene x tool. The word in a cell is the recovery class (recovered on the right plasmid, misplaced, missing ...); the first isolate is drawn, the table has all.")
def arg_placement(ctx):
    rows = ctx.t("arg_recovery")
    first = gs.first_sample(rows, "isolate_id")
    sub = gs.tag([r for r in rows if str(r.get("isolate_id", "")) == first], "_gene", "gene", "reference_replicon_id")
    ch = gs.heat_chart(sub, "_gene", "tool_id", "reference_coverage", glyph="recovery_class", title="Resistance gene placement (isolate %s)" % first, domain=(0, 1))
    ch.rows = rows
    return dict(chart=ch, columns=["study_id", "isolate_id", "reference_replicon_id", "tool_id", "analysis_track", "arg_id", "gene", "start", "end", "recovery_class", "reference_coverage", "reconstructed_record", "bin_id", "replicon_assignment", "nearest_is_tier", "in_curated_structure"])


@gs.figure("is_retention_summary", T, "IS copy outcomes by family", ["is_retention_summary"], "is_retention.py", "is-retention",
           {"is_retention_summary": ["tool", "family", "joined", "truncated", "unplaceable", "missed", "recovered_fraction"]}, "tool+family",
           "Per tool and insertion-sequence family: copies joined on both sides, truncated, unplaceable or missed.")
def is_retention_summary(ctx):
    rows = gs.tag(ctx.t("is_retention_summary"), "_label", "tool", "family")
    return dict(chart=gs.stack_chart(rows, "_label", [("joined", "joined", "#1b7837"), ("one_side_joined", "one side", "#a6d96a"), ("truncated", "truncated", "#E69F00"), ("unplaceable", "unplaceable", "#CC79A7"), ("missed", "missed", "#999999")],
                                     title="IS copy outcomes", normalise=True, xlabel="share of copies", tool_key="tool"),
                columns=["tool", "analysis_track", "family", "n_copies", "n_plasmids", "n_studies", "joined", "one_side_joined", "unjoined", "truncated", "unplaceable", "missed", "not_assessed", "recovered_fraction", "full_length_fraction"])


@gs.figure("is_retention_pairs", T, "Paired differences in IS retention between tools", ["is_retention_pairs", "arg_mge_pairs"], "is_retention.py", "is-retention",
           {"is_retention_pairs": ["family", "tool_a", "tool_b", "mean_joined_difference", "p_value_holm", "underpowered"], "arg_mge_pairs": ["family", "tool_a", "tool_b", "mean_joined_difference"]}, "tool_a+tool_b",
           "Mean paired difference in the joined fraction between two tools per family; zero is the dashed line. Holm-adjusted p-values are in the table; an underpowered pair is flagged.")
def is_retention_pairs(ctx):
    rows, _ = ctx.t("is_retention_pairs"), ctx.t("arg_mge_pairs")
    rows = gs.tag(rows, "_pair", "family", "tool_a", "tool_b", sep=" · ")
    return dict(chart=gs.range_chart(rows, "_pair", point="mean_joined_difference", tool_key="tool_a", title="Retention differences", xlabel="difference in joined fraction", ref=0, sort=False),
                columns=["family", "analysis_track", "tool_a", "tool_b", "paired_plasmids", "paired_studies", "mean_joined_difference", "p_value", "p_value_holm", "underpowered"])


@gs.figure("repeat_resolution", T, "Can the repeats be resolved at all?", ["repeat_resolution_ambiguity_summary", "is_region_fragmentation_summary"], "repeat_aware.py", "repeat-aware",
           {"repeat_resolution_ambiguity_summary": ["tool_id", "uniquely_resolved", "partially_resolved", "repeat_ambiguous", "replicon_ambiguous", "insufficient_evidence"], "is_region_fragmentation_summary": []}, "tool_id",
           "Per tool, how many repeat groups the evidence lets one reading win, and how many stay ambiguous. An ambiguous group is a limit of the data, not an error of the tool.")
def repeat_resolution(ctx):
    rows, _ = ctx.t("repeat_resolution_ambiguity_summary"), ctx.t("is_region_fragmentation_summary")
    return dict(chart=gs.stack_chart(rows, "tool_id", [("uniquely_resolved", "unique", "#1b7837"), ("partially_resolved", "partial", "#a6d96a"), ("repeat_ambiguous", "repeat-ambiguous", "#E69F00"),
                                                       ("replicon_ambiguous", "replicon-ambiguous", "#CC79A7"), ("insufficient_evidence", "insufficient", "#999999")], title="Repeat resolution", normalise=True, xlabel="share of repeat groups"),
                columns=["tool_id", "analysis_track", "uniquely_resolved", "partially_resolved", "repeat_ambiguous", "replicon_ambiguous", "insufficient_evidence", "not_evaluable", "n_groups", "n_plasmids", "uniquely_resolved_rate", "repeat_ambiguous_rate", "ambiguous_among_unresolved"])
