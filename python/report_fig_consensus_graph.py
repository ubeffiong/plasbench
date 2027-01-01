#!/usr/bin/env python3
"""Evidence atlas, theme 5: consensus, bins, assembly graph and PEFR. Where tools agree, how their bins overlap, what the graph allows, how the posterior behaves.

Descriptive, no score or rank is changed. A derived arm is drawn dashed and hollow and is in no ranking. Standard library only.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_gs as gs  # noqa: E402

T = "consensus"
MAX_CONTIG_ROWS = 300       # the contig matrix is windowed; the CSV and the table carry every row


@gs.figure("consensus_tiers", T, "Contig tiers per isolate", ["consensus_contigs"], "consensus_evidence.py", "consensus",
           {"consensus_contigs": ["sample", "contig", "tier", "rule_id", "reason"]}, "sample+contig",
           "Per isolate, how many contigs are tier 1 (independent families agree, with a replicon in the agreed core), tier 2 (one family or no replicon) or tier 3 (conflict or likely chromosomal). A tier is a rule's output, not a measurement.")
def consensus_tiers(ctx):
    rows = ctx.t("consensus_contigs")
    if not rows:
        return dict(chart=gs.empty_chart("no tool-agreement table was written (it needs an isolate with two independent evidence families)"), columns=[])
    wide, subs = gs.count_by([dict(r, tier=r.get("tier") or "none") for r in rows], "sample", sub="tier")
    names = {"1": "tier 1", "2": "tier 2", "3": "tier 3", "none": "no tier"}
    return dict(chart=gs.stack_chart(wide, "sample", [(s, names.get(s, s), gs.TIER_COLOURS.get(s if s != "none" else "", "#999")) for s in subs], title="Contig tiers", normalise=False, xlabel="contigs"),
                columns=["sample", "contig", "length", "depth", "depth_ratio_to_chromosome", "mob_assignment", "mob_rep_type", "mob_relaxase_type", "tools_plasmid", "families_plasmid", "n_families_plasmid", "n_families_eligible", "tier", "rule_id", "reason", "final_assignment", "status"], source_rows=rows)


@gs.figure("consensus_matrix", T, "Contig by evidence family", ["consensus_contigs"], "consensus_evidence.py", "consensus",
           {"consensus_contigs": ["sample", "contig", "families_plasmid", "families_not_plasmid", "tier", "rule_id"]}, "sample+contig",
           "Rows are contigs of the first isolate (up to 300, longest first), columns the evidence families. P = called plasmid, C = called chromosome, blank = not called or not assessed. The tier and the rule that decided it are in the table.")
def consensus_matrix(ctx):
    rows = ctx.t("consensus_contigs")
    first = gs.first_sample(rows)
    sub = [r for r in rows if str(r.get("sample", "")) == first]
    sub.sort(key=lambda r: -(gs.num(r.get("length")) or 0))
    sub = sub[:MAX_CONTIG_ROWS]
    cells = []
    for r in sub:
        for fam in [f.strip() for f in str(r.get("families_plasmid", "")).replace(";", ",").split(",") if f.strip()]:
            cells.append({"contig": "%s (tier %s)" % (r.get("contig"), r.get("tier") or "-"), "family": fam, "call": "P", "v": 1})
        for fam in [f.strip() for f in str(r.get("families_not_plasmid", "")).replace(";", ",").split(",") if f.strip()]:
            cells.append({"contig": "%s (tier %s)" % (r.get("contig"), r.get("tier") or "-"), "family": fam, "call": "C", "v": 0})
    ch = gs.heat_chart(cells, "contig", "family", "v", glyph="call", title="Contigs x families (isolate %s)" % first, domain=(0, 1))
    ch.rows = rows
    return dict(chart=ch, columns=["sample", "contig", "length", "depth", "depth_ratio_to_chromosome", "mob_assignment", "mob_rep_type", "mob_relaxase_type", "families_plasmid", "families_not_plasmid", "n_families_plasmid", "n_families_eligible", "tier", "rule_id", "reason", "final_assignment", "status"])


@gs.figure("bin_overlap_flow", T, "How two tools' bins overlap", ["bin_overlap_edges", "consensus_bins"], "consensus_evidence.py", "consensus",
           {"bin_overlap_edges": ["sample", "tool_a", "bin_a", "tool_b", "bin_b", "shared_bp", "jaccard_bp", "best_match"], "consensus_bins": ["sample", "tool", "bin", "bp", "diagnostic"]}, "sample+tool+bin",
           "Ribbons join a bin of one tool to a bin of another, as wide as the bases they share (largest 40 links of the first isolate). A bin that feeds several ribbons is split by the other tool; one fed by several is merged.")
def bin_overlap_flow(ctx):
    rows, _ = ctx.t("bin_overlap_edges"), ctx.t("consensus_bins")
    first = gs.first_sample(rows)
    sub = sorted([r for r in rows if str(r.get("sample", "")) == first], key=lambda r: -(gs.num(r.get("shared_bp")) or 0))[:40]
    links = [("%s:%s" % (r.get("tool_a"), r.get("bin_a")), "%s:%s" % (r.get("tool_b"), r.get("bin_b")), r.get("shared_bp"),
              "%s %s <-> %s %s: %s bp shared (Jaccard %s)" % (r.get("tool_a"), r.get("bin_a"), r.get("tool_b"), r.get("bin_b"), r.get("shared_bp"), r.get("jaccard_bp"))) for r in sub]
    ch = gs.alluvial_chart(links, title="Bin overlap (isolate %s)" % first, left_title="tool A bins", right_title="tool B bins")
    ch.rows = rows
    return dict(chart=ch, columns=["sample", "tool_a", "bin_a", "tool_b", "bin_b", "shared_contigs", "shared_bp", "bp_a", "bp_b", "jaccard_bp", "best_match", "status"])


@gs.figure("derived_vs_parents", T, "A fused method beside its parents (derived arm)", ["derived_arm"], "consensus_fuse.py", "consensus",
           {"derived_arm": ["derived_tool", "comparison", "comparator", "mean_difference", "n_paired", "exploratory"]}, "derived_tool+comparator",
           "Mean difference (fused method minus the comparator) over isolates both ran on; zero is the dashed line. A derived arm is in no ranking and moves no other tool's rank.")
def derived_vs_parents(ctx):
    rows = gs.tag(ctx.t("derived_arm"), "_label", "derived_tool", "comparison", "comparator")
    return dict(chart=gs.range_chart(rows, "_label", point="mean_difference", tool_key="derived_tool", title="Derived arm vs parents", xlabel="mean difference", ref=0, derived=True, sort=False),
                columns=["derived_tool", "analysis_track", "metric_label", "n_isolates", "mean_value", "comparison", "comparator", "comparator_mean", "n_paired", "mean_difference", "wins", "ties", "losses", "exploratory", "note"])


@gs.figure("bin_checks", T, "Biological checks on each predicted bin", ["bin_checks"], "bin_scorecard.py", "bin-scorecard",
           {"bin_checks": ["sample", "tool", "bin_id", "category", "check", "status", "value"]}, "sample+tool+bin_id",
           "Bin x check for the first isolate and tool: the word is the outcome of each truth-free check (replicon, relaxase, rRNA, core markers, depth, mapping). The Bins view (#bins) has every bin, its contigs and its reasons.")
def bin_checks(ctx):
    rows = ctx.t("bin_checks")
    first = gs.first_sample(rows)
    sub = [r for r in rows if str(r.get("sample", "")) == first]
    tool = str(sub[0].get("tool", "")) if sub else ""
    sub = [dict(r, _bin="%s %s" % (r.get("tool"), r.get("bin_id"))) for r in sub if str(r.get("tool", "")) == tool]
    ch = gs.heat_chart(sub, "_bin", "check", "value", glyph="status", title="Bin checks (isolate %s, %s)" % (first, tool))
    ch.rows = rows
    return dict(chart=ch, columns=["sample", "tool", "bin_id", "category", "check", "status", "value", "reason", "evidence_source", "tool_uses_evidence"])


@gs.figure("pefr_decoy_fdr", T, "Target-decoy false discovery on the PEFR posterior", ["pefr_decoy_fdr"], "pefr_posterior.py", "pefr-posterior",
           {"pefr_decoy_fdr": ["threshold", "targets_passing", "decoys_passing", "observed_fdr", "false_positive_rate"]}, "threshold",
           "Observed false discovery rate and decoy pass rate against the posterior threshold. The posterior is not calibrated; this is a reading of it, not a guarantee.")
def pefr_decoy_fdr(ctx):
    rows = ctx.t("pefr_decoy_fdr")
    ch = gs.curve_chart([("observed FDR", [(r.get("threshold"), r.get("observed_fdr")) for r in rows]), ("decoy pass rate", [(r.get("threshold"), r.get("false_positive_rate")) for r in rows])],
                        title="Decoy FDR", xlabel="threshold on p(plasmid)", ylabel="rate", ydomain=(0, 1.05))
    ch.rows = rows
    return dict(chart=ch, columns=["threshold", "targets", "decoys", "targets_passing", "decoys_passing", "false_positive_rate", "observed_fdr", "note"])


@gs.figure("pefr_perturbation", T, "PEFR posterior as the reads are thinned", ["pefr_panel_perturbation"], "pefr_panel.py", "pefr-panel",
           {"pefr_panel_perturbation": ["read_fraction", "mean_p_plasmid_targets", "mean_p_plasmid_decoys", "unresolved_share"]}, "read_fraction",
           "Mean p(plasmid) for true plasmid targets and for decoys as a fraction of the reads is kept. Targets should stay above decoys as reads fall; the gap closing is where the evidence runs out.")
def pefr_perturbation(ctx):
    rows = ctx.t("pefr_panel_perturbation")
    ch = gs.curve_chart([("targets", [(r.get("read_fraction"), r.get("mean_p_plasmid_targets")) for r in rows]), ("decoys", [(r.get("read_fraction"), r.get("mean_p_plasmid_decoys")) for r in rows]),
                         ("unresolved", [(r.get("read_fraction"), r.get("unresolved_share")) for r in rows])], title="Perturbation", xlabel="fraction of reads kept", ylabel="mean p(plasmid) / share", ydomain=(0, 1.05))
    ch.rows = rows
    return dict(chart=ch, columns=["read_fraction", "isolates", "mean_p_plasmid_targets", "mean_p_plasmid_decoys", "unresolved_share", "note"])


@gs.figure("bin_scorecard_validation", T, "Do the bin checks predict wrong bins?", ["bin_scorecard_validation", "bin_truth_outcomes"], "bin_scorecard_validation.py", "bin-scorecard-validation",
           {"bin_scorecard_validation": ["rule", "sensitivity", "sensitivity_low", "sensitivity_high", "ppv", "specificity"], "bin_truth_outcomes": ["sample", "tool", "bin_id", "outcome"]}, "rule",
           "Sensitivity of each truth-free rule for flagging a bin the truth calls wrong, with its interval. A rule is a screen, not a verdict. The Bins view (#bins) has every bin, its contigs and its reasons.")
def bin_scorecard_validation(ctx):
    rows, _ = ctx.t("bin_scorecard_validation"), ctx.t("bin_truth_outcomes")
    rows = gs.tag(rows, "_label", "rule", "size_band")
    return dict(chart=gs.range_chart(rows, "_label", point="sensitivity", lo="sensitivity_low", hi="sensitivity_high", extra="ppv", title="Rule sensitivity", xlabel="share", domain=(0, 1)),
                columns=["rule", "predicts", "size_band", "isolates", "bins", "tp", "fp", "fn", "tn", "sensitivity", "sensitivity_low", "sensitivity_high", "specificity", "ppv", "truth", "note"])


@gs.figure("bin_scorecard_flags", T, "Flags raised on predicted bins", ["bin_scorecard"], "bin_scorecard.py", "bin-scorecard",
           {"bin_scorecard": ["sample", "tool", "bin_id", "rep_conflict", "contamination_flag", "size_mobility_mismatch", "length_bp"]}, "sample+tool+bin_id",
           "Per tool, how many bins carry each truth-free flag (conflicting replicons, contamination, size not matching the mobility class). The Bins view (#bins) has every bin, its contigs and its reasons.")
def bin_scorecard_flags(ctx):
    rows, long_ = ctx.t("bin_scorecard"), []
    for r in rows:
        for flag in ("rep_conflict", "contamination_flag", "size_mobility_mismatch"):
            if str(r.get(flag, "")).strip().lower() in ("1", "true", "yes", "y"):
                long_.append({"tool": r.get("tool", ""), "flag": flag.replace("_", " "), "n": 1})
    agg = {}
    for r in long_:
        agg[(r["tool"], r["flag"])] = agg.get((r["tool"], r["flag"]), 0) + 1
    cells = [{"tool": t, "flag": f, "bins": n} for (t, f), n in sorted(agg.items())]
    ch = gs.heat_chart(cells, "tool", "flag", "bins", title="Bin flags") if cells else gs.empty_chart("no bin carries a flag, or the scorecard was not written")
    ch.rows = rows
    return dict(chart=ch, columns=["sample", "tool", "bin_id", "n_contigs", "length_bp", "rep_count", "rep_names", "rep_conflict", "mobility_class", "relaxase", "contamination_flag", "size_mobility_mismatch", "rrna_hits", "core_marker_hits", "median_cn"])


@gs.figure("pefr_posterior_margin", T, "How decisive the PEFR posterior is", ["pefr_posterior_summary"], "pefr_posterior.py", "pefr-posterior",
           {"pefr_posterior_summary": ["sample", "tool", "top_probability", "margin", "p_plasmid_single", "resolved", "calibration"]}, "sample+tool",
           "Each point is one prediction: x = probability of the top hypothesis, y = margin over the second. Not calibrated; a high number is a strong reading of the evidence, not a probability of being right.")
def pefr_posterior_margin(ctx):
    return dict(chart=gs.scatter_chart(ctx.t("pefr_posterior_summary"), "top_probability", "margin", label="sample", group="tool", title="PEFR posterior", xlabel="top probability", ylabel="margin over second", xdomain=(0, 1.05), ydomain=(0, 1.05)),
                columns=["sample", "tool", "top_hypothesis", "top_probability", "second_hypothesis", "margin", "entropy", "p_plasmid_single", "log10_bayes_factor_plasmid", "resolved", "families_used", "calibration"])


@gs.figure("pefr_walks", T, "Closed walks the PEFR structure stage found", ["pefr_walks"], "pefr_structure.py", "pefr-structure",
           {"pefr_walks": ["sample", "walk", "length", "copy_ratio", "state", "reason"]}, "sample+walk",
           "Each point is a candidate plasmid walk through the assembly graph: length against copy ratio, shape by state (locked or abstained).")
def pefr_walks(ctx):
    return dict(chart=gs.scatter_chart(ctx.t("pefr_walks"), "length", "copy_ratio", label="walk", group="state", title="Candidate walks", xlabel="length (bp)", ylabel="copy ratio vs chromosome"),
                columns=["sample", "walk", "segments", "length", "copy_ratio", "state", "reason", "alternatives"])


# The tier rules, in the order consensus_tiers.tier_of tests them. test_report_atlas_coverage checks every rule id in python/consensus_tiers.py is here.
TIER_RULES = [
    ("R0_no_family_majority", "", "a tool called it plasmid but no independent family's majority did"),
    ("R1_agreement", "1", "a strict majority of at least two independent families call it plasmid, with a replicon in the agreed core"),
    ("R1_no_rep_in_core", "2", "families agree it is plasmid but no replicon or relaxase is in the agreed core"),
    ("R1_incompatible_bins", "2", "families agree it is plasmid but the bins of the tools that placed it barely overlap"),
    ("R2_single_family_cargo", "2", "one family called it and it carries an insertion sequence or resistance gene"),
    ("R2_short_repeat_like", "2", "one family called it; short and deeper than the chromosome, as a repeat is"),
    ("R2_single_family", "2", "one family called it; depth could not rule out a chromosomal outlier"),
    ("R3_conflict", "3", "independent families disagree with no majority"),
    ("R3_likely_chromosomal", "3", "one family called it at chromosomal depth and no replicon or relaxase was found"),
]


@gs.figure("consensus_rules", T, "Which rule decided each contig's tier", ["consensus_contigs"], "consensus_tiers.py", "consensus",
           {"consensus_contigs": ["sample", "contig", "tier", "rule_id", "reason"]}, "sample+contig",
           "The tier rules in the order they are tested, with the number of contigs each decided. A rule with none is a rule that never fired on this run.")
def consensus_rules(ctx):
    rows = ctx.t("consensus_contigs")
    if not rows:
        return dict(chart=gs.empty_chart("no tool-agreement table was written"), columns=[])
    counts = {}
    for r in rows:
        counts[r.get("rule_id", "")] = counts.get(r.get("rule_id", ""), 0) + 1
    known = {rid for rid, _, _ in TIER_RULES}
    items = [{"rule": "%s · tier %s · %s" % (rid, tier or "-", why), "contigs": counts.get(rid, 0), "tool": rid} for rid, tier, why in TIER_RULES]
    items += [{"rule": "%s · not in the rule list" % rid, "contigs": n, "tool": rid} for rid, n in sorted(counts.items()) if rid and rid not in known]
    return dict(chart=gs.bar_chart(items, "rule", "contigs", tool_key="tool", title="Tier rules", sort=False, xlabel="contigs decided by the rule"),
                columns=["sample", "contig", "length", "tier", "rule_id", "reason", "final_assignment", "status"], source_rows=rows)


@gs.figure("consensus_depth", T, "Depth of each contig against the chromosome", ["consensus_contigs"], "consensus_evidence.py", "consensus",
           {"consensus_contigs": ["sample", "contig", "length", "depth_ratio_to_chromosome", "tier"]}, "sample+contig",
           "First isolate: contig length against its depth as a multiple of the chromosome's (dashed line = 1). Plasmid contigs sit at one steady depth, repeats rise above it; shape = tier.")
def consensus_depth(ctx):
    rows = ctx.t("consensus_contigs")
    first = gs.first_sample(rows)
    sub = [dict(r, _tier="tier " + (r.get("tier") or "none")) for r in rows if str(r.get("sample", "")) == first]
    ch = gs.scatter_chart(sub, "length", "depth_ratio_to_chromosome", label="contig", group="_tier", title="Depth ratio (isolate %s)" % first, xlabel="contig length (bp)", ylabel="depth / chromosome depth", hline=1)
    ch.rows = rows
    return dict(chart=ch, columns=["sample", "contig", "length", "depth", "depth_ratio_to_chromosome", "mob_assignment", "mob_rep_type", "tier", "rule_id"])


@gs.figure("derived_bland_altman", T, "Fused method against the best single tool (Bland-Altman)", ["derived_arm"], "derived_arm.py", "consensus",
           {"derived_arm": ["derived_tool", "comparison", "comparator"]}, "sample+tool",
           "One point per isolate: x = mean of the fused method's F1 and the best other tool's F1 on that isolate, y = their difference (fused minus best). The best tool is chosen after seeing the scores, so this is a ceiling, not a fair comparison. Derived arm: in no ranking.")
def derived_bland_altman(ctx):
    rows = ctx.t("derived_arm")
    derived, base = ctx.file("scores.derived.tsv"), ctx.file("scores.tsv")
    best = {}
    for r in base:
        f1 = gs.num(r.get("f1"))
        if f1 is not None and not gs.is_derived(r.get("tool", "")):
            key = (r.get("sample"), r.get("analysis_track", ""))
            if key not in best or f1 > best[key][0]:
                best[key] = (f1, r.get("tool"))
    pts = []
    for r in derived:
        f1 = gs.num(r.get("f1"))
        b = best.get((r.get("sample"), r.get("analysis_track", "")))
        if f1 is None or b is None:
            continue
        pts.append({"sample": r.get("sample"), "tool": r.get("tool"), "best_tool": b[1], "mean_f1": round((f1 + b[0]) / 2.0, 6), "difference": round(f1 - b[0], 6), "fused_f1": f1, "best_f1": b[0]})
    ch = gs.scatter_chart(pts, "mean_f1", "difference", label="sample", group="tool", tool_key="tool", title="Bland-Altman: fused minus best single tool", xlabel="mean of the two F1 values", ylabel="difference in F1", hline=0)
    if not ch.svg:
        ch = gs.empty_chart("no fused method was scored on an isolate that other tools also scored (switch one on with RUN_CONSENSUS_K=1)")
    ch.rows = pts or rows
    return dict(chart=ch, columns=["sample", "tool", "best_tool", "fused_f1", "best_f1", "mean_f1", "difference"] if pts else ["derived_tool", "comparison", "comparator", "mean_difference", "n_paired"])


@gs.figure("consensus_provenance", T, "Where each consensus call came from", ["contig_manifest"], "consensus_evidence.py", "consensus",
           {"contig_manifest": []}, "sample",
           "Left to right: the assembly (and whether the graph is this assembly's), the tools that were read, the evidence family each belongs to. A tool in a dependent family adds no second vote. Left-out tools are listed in the table with the reason.")
def consensus_provenance(ctx):
    _ = ctx.t("contig_manifest")
    summary = ctx.json("benchmark.conflict_summary.json") or {}
    fam_rows = gs.rc.read_tsv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "tool_families.tsv")) or []
    fam_of = {r.get("tool"): (r.get("evidence_family"), r.get("vote")) for r in fam_rows}
    layers, edges, cls, table = [[], [], []], [], {}, []
    for iso in summary.get("isolates", [])[:12]:
        s = str(iso.get("sample", ""))
        ident = str(iso.get("assembly_identity", ""))
        a = "%s (%s)" % (s, ident or "identity not recorded")
        layers[0].append(a)
        cls[a] = "ok" if ident in ("identical", "same", "ok", "matches") else "warn"
        for tool in iso.get("tools_used", []):
            if tool not in layers[1]:
                layers[1].append(tool)
            edges.append((a, tool, "read"))
            fam, vote = fam_of.get(tool, ("(no family row)", ""))
            fname = "%s%s" % (fam, " (dependent)" if vote == "dependent" else "")
            if fname not in layers[2]:
                layers[2].append(fname)
            edges.append((tool, fname, vote or ""))
            table.append({"sample": s, "tool": tool, "family": fam, "vote": vote, "assembly_identity": ident})
    if not layers[0]:
        return dict(chart=gs.empty_chart("benchmark.conflict_summary.json was not written, or no isolate had two evidence families"), columns=[])
    seen, uniq = set(), []
    for e in edges:
        if (e[0], e[1]) not in seen:
            seen.add((e[0], e[1]))
            uniq.append(e)
    ch = gs.layered_graph(layers, uniq, title="Consensus provenance", layer_titles=["assembly", "tool read", "evidence family"], node_class=cls)
    ch.rows = table
    return dict(chart=ch, columns=["sample", "tool", "family", "vote", "assembly_identity"])
