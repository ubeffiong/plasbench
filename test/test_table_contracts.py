#!/usr/bin/env python3
"""The column contracts (config/table_contracts.tsv): what today's code writes still honours them, and a rename, removal or reorder is caught.

UPDATE_TABLE_CONTRACTS=1 python test/test_table_contracts.py rewrites the file from today's headers (an intended appended column), keeping every contract it does not re-observe, then checks as usual.
"""

import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "python"))

import decision_summary as ds  # noqa: E402
import table_contracts as tc  # noqa: E402
import test_prior_work_analyses as fixture  # noqa: E402
import truth_provenance as tp  # noqa: E402
import validate_outputs as vo  # noqa: E402

FAILURES = []
SCHEMA = "1"


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def header_of(path):
    with open(path, encoding="utf-8") as handle:
        return handle.readline().rstrip("\n").split("\t")


def produced():
    """{table: header} as today's code writes them."""
    tables = {"benchmark.truth_provenance.tsv": list(tp.FIELDS), "benchmark.decision.tsv": list(ds.FIELDS)}
    import meta_stats
    import metagenomics
    tables.update({"metagenomics.summary.tsv": list(metagenomics.SUMMARY_FIELDS), "metagenomics.bin_metrics.tsv": list(metagenomics.BIN_FIELDS),
                   "metagenomics.classification_metrics.tsv": list(metagenomics.CLASSIFICATION_FIELDS),
                   "metagenomics.plasmid_metrics.tsv": list(metagenomics.PLASMID_FIELDS), "metagenomics.method_summary.tsv": list(meta_stats.METHOD_FIELDS),
                   "metagenomics.paired_comparisons.tsv": list(meta_stats.PAIR_FIELDS), "metagenomics.strata.tsv": list(meta_stats.STRATUM_FIELDS)})
    # The descriptive mobile element and repeat tables (never read by a scorer). Headers are the code's own field lists; every table name is benchmark.<name>.tsv.
    import repeat_aware as ra
    import is_retention as ir
    import is_truth as it
    import reference_free_evidence as rfe
    import hidden_reference_validation as hrv
    import mge_handcheck as mh
    import posterior_graph_run as pgr
    import posterior_graph_score as pgs
    import pefr_audit as pefr
    import pefr_evidence as pefe
    import pefr_posterior as pefp
    import pefr_panel as pefpan
    import pefr_structure as pefs
    import pefr_orthogonal as pefo
    import pefr_encoder as pefenc
    import pefr_export as pefx
    import consensus_evidence as consensus_ev
    import consensus_tiers
    import derived_arm
    described = {
        "reference_repeat_groups": ra.GROUP_FIELDS, "is_copy_recovery": ra.COPY_FIELDS, "is_copy_recovery_summary": ra.SUMMARY_FIELDS,
        "is_region_fragmentation": ra.FRAGMENT_FIELDS, "is_region_fragmentation_summary": ra.FRAGMENT_SUMMARY_FIELDS,
        "arg_recovery": ra.ARG_FIELDS, "arg_mge_linkage": ra.LINK_FIELDS, "arg_mge_summary": ra.ARG_SUMMARY_FIELDS,
        "repeat_complexity": ra.COMPLEXITY_FIELDS, "repeat_complexity_sensitivity": ra.SENSITIVITY_FIELDS, "repeat_resolution_ambiguity": ra.AMBIGUITY_FIELDS,
        "repeat_resolution_ambiguity_summary": ra.AMBIGUITY_SUMMARY_FIELDS, "repeat_complexity_performance": ra.PERFORMANCE_FIELDS,
        "repeat_complexity_models": ra.MODEL_FIELDS, "repeat_complexity_pairs": ra.PAIR_FIELDS,
        "mge_recovery": ir.COPY_FIELDS, "is_linkage": ir.LINK_FIELDS, "is_retention_summary": ir.SUMMARY_FIELDS, "is_retention_pairs": ir.PAIR_FIELDS,
        "is_retention_sensitivity": ir.SENSITIVITY_FIELDS, "arg_mge_preservation": ir.ASSOCIATION_FIELDS, "mge_placement": ir.PLACEMENT_FIELDS,
        "mge_stratification": ir.STRATUM_FIELDS, "mge_boundaries": ir.BOUNDARY_FIELDS, "arg_mge_pairs": ir.PAIR_FIELDS, "mge_map_blocks": ir.BLOCK_FIELDS,
        "reference_free_evidence": rfe.FIELDS, "hidden_reference_validation": hrv.FIELDS, "mge_handcheck": mh.FIELDS,
        "posterior_graph_status": pgr.STATUS_FIELDS, "posterior_switches": pgr.SWITCH_FIELDS, "posterior_graph": pgs.SUMMARY_FIELDS,
        "posterior_junctions": pgs.JUNCTION_FIELDS, "posterior_plasmids": pgs.PLASMID_FIELDS}
    # The descriptive analyses added with the gold-standard plan (docs/GOLD_STANDARD_PLAN.md). Header = the module's own field list.
    import metamorphic_audit, truth_region, irt_rank, rank_equivalence, truth_ledger, defect_injection, metric_axioms, selective_prediction
    import generalisation_curve, arm_gap, boundary_classes, failure_causes, cost_estimate, epi_fidelity, tool_cards, graph_eval, reconstruction_ladder
    import truth_uncertainty, plasmid_lineage, difficulty_model
    import plan_analyses
    import baseline_skill, boundary_stratum, class_agreement, outbreak_linkage, cluster_sensitivity, plasmid_transport, hypothesis_tests, deposition_split, irt_calibration, adaptive_design, ledger_readings
    described.update({
        "metamorphic": metamorphic_audit.FIELDS, "truth_region": truth_region.REGION_FIELDS, "rank_stability_truth": truth_region.PAIR_FIELDS,
        "irt_rank": irt_rank.RANK_FIELDS, "irt_pairs": irt_rank.PAIR_FIELDS, "irt_isolates": irt_rank.ISOLATE_FIELDS,
        "rank_equivalence": rank_equivalence.FIELDS, "truth_ledger": truth_ledger.OUT_FIELDS, "truth_ledger_variants": truth_ledger.VARIANT_FIELDS,
        "truth_ledger_agreement": truth_ledger.AGREEMENT_FIELDS, "defect_injection": defect_injection.FIELDS, "metric_axioms": metric_axioms.FIELDS,
        "selective_prediction": selective_prediction.FIELDS, "generalisation": generalisation_curve.FIELDS, "generalisation_slope": generalisation_curve.SLOPE_FIELDS,
        "arm_gap": arm_gap.FIELDS, "boundary_classes": boundary_classes.OUT_FIELDS, "boundary_summary": boundary_classes.SUMMARY_FIELDS,
        "failure_causes": failure_causes.OUT_FIELDS, "failure_causes_summary": failure_causes.SUMMARY_FIELDS, "cost_estimate": cost_estimate.FIELDS,
        "epi_fidelity": epi_fidelity.FIELDS, "tool_cards": tool_cards.FIELDS, "graph_eval": graph_eval.NODE_FIELDS, "graph_paths": graph_eval.PATH_FIELDS,
        "ladder": reconstruction_ladder.FIELDS, "ladder_summary": reconstruction_ladder.SUMMARY_FIELDS,
        "truth_uncertainty": truth_uncertainty.FIELDS, "truth_uncertainty_pairs": truth_uncertainty.PAIR_FIELDS, "plasmid_lineage": plasmid_lineage.FIELDS,
        "difficulty_model": difficulty_model.OUT_FIELDS, "difficulty_plasmids": difficulty_model.PLASMID_FIELDS,
        "baseline_skill": baseline_skill.FIELDS, "boundary_stratum": boundary_stratum.FIELDS, "class_agreement": class_agreement.FIELDS, "outbreak_linkage": outbreak_linkage.FIELDS, "cluster_sensitivity": cluster_sensitivity.FIELDS, "plasmid_transport": plasmid_transport.FIELDS, "hypothesis_tests": hypothesis_tests.FIELDS, "deposition_split": deposition_split.FIELDS,
        "irt_calibration": irt_calibration.FIELDS, "adaptive_design": adaptive_design.FIELDS, "ledger_variants": ledger_readings.VARIANT_FIELDS, "ledger_readings": ledger_readings.READING_FIELDS,
        "pefr_claims": pefr.CLAIM_FIELDS, "pefr_identifiability": pefr.IDENTIFIABILITY_FIELDS, "pefr_alternatives": pefr.ALTERNATIVE_FIELDS, "pefr_next_steps": pefr.STEP_FIELDS,
        "pefr_ablation": pefr.ABLATION_FIELDS, "pefr_sensitivity": pefr.SENSITIVITY_FIELDS,
        "pefr_extra_evidence": pefe.rfe.FIELDS, "pefr_depth": pefe.DEPTH_FIELDS, "pefr_junctions": pefe.JUNCTION_FIELDS, "pefr_masks": pefe.MASK_FIELDS, "pefr_cross_isolate": pefe.CROSS_FIELDS,
        "pefr_posterior": pefp.POSTERIOR_FIELDS, "pefr_posterior_summary": pefp.SUMMARY_FIELDS, "pefr_calibration": pefp.CALIBRATION_FIELDS, "pefr_weights": pefp.WEIGHT_FIELDS,
        "pefr_panel": pefpan.PANEL_FIELDS, "pefr_panel_graph": pefpan.GRAPH_FIELDS, "pefr_labels": pefpan.LABEL_FIELDS, "pefr_panel_orthogonal": pefpan.ORTH_FIELDS,
        "pefr_switches": pefs.SWITCH_FIELDS, "pefr_walks": pefs.WALK_FIELDS, "pefr_reconstruction": pefs.RECON_FIELDS, "pefr_graph_identifiability": pefs.IDENT_FIELDS,
        "pefr_bridges": pefo.BRIDGE_FIELDS, "pefr_hic": pefo.HIC_FIELDS, "pefr_orthogonal_evidence": pefe.rfe.FIELDS, "pefr_encoder_evidence": pefe.rfe.FIELDS,
        "pefr_encoder_cv": pefenc.CV_FIELDS, "pefr_calibration_real": pefp.CALIBRATION_FIELDS,
        "pefr_exports": pefx.EXPORT_FIELDS, "pefr_decoy_fdr": pefp.DECOY_FIELDS, "pefr_panel_perturbation": pefpan.PERTURB_FIELDS,
        "contig_manifest": consensus_ev.MANIFEST_FIELDS, "bin_overlap_edges": consensus_ev.OVERLAP_FIELDS, "tool_diversity": consensus_ev.DIVERSITY_FIELDS,
        "plan_analyses": plan_analyses.FIELDS, "plasmid_lineage_samples": plasmid_lineage.SAMPLE_FIELDS,
        "truth_region_ledger": truth_region.REGION_FIELDS, "rank_stability_ledger": truth_region.PAIR_FIELDS,
        "consensus_contigs": consensus_tiers.CONTIG_FIELDS, "consensus_bins": consensus_tiers.BIN_FIELDS,
        "derived_arm": derived_arm.FIELDS,
        "irt_rank_distribution": irt_rank.DISTRIBUTION_FIELDS, "epi_fidelity_pairs": epi_fidelity.PAIR_FIELDS,
        "selective_prediction_curve": selective_prediction.CURVE_FIELDS})
    # The evaluation-side models (descriptive; never read by a scorer). Each writes its own tables beside a model card.
    import consensus_calibration as mcal
    import latent_class_tools as mlat
    import repeat_depth_decomposition as mrep
    import conformal_confidence as mcon
    import feature_model_comparison as mfea
    import model_ablation as mabl
    import dissim_exact as mdis
    described.update({
        "tier_calibration": mcal.TIER_FIELDS, "score_calibration": mcal.SCORE_FIELDS, "tier_calibration_contigs": mcal.CONTIG_FIELDS,
        "latent_class_tools": mlat.TOOL_FIELDS, "latent_class_contigs": mlat.CONTIG_FIELDS, "latent_class_pairs": mlat.PAIR_FIELDS,
        "repeat_multiplicity": mrep.MULT_FIELDS, "repeat_alternatives": mrep.ALT_FIELDS,
        "conformal_risk": mcon.RISK_FIELDS, "conformal_coverage": mcon.COVERAGE_FIELDS,
        "feature_model_comparison": mfea.MODEL_FIELDS, "feature_model_units": mfea.UNIT_FIELDS,
        "model_ablation": mabl.ARM_FIELDS, "model_ablation_strata": mabl.STRATUM_FIELDS, "dissim_exact": mdis.FIELDS})
    described.update({name: fields for name, fields in it.TABLES})
    tables.update({"benchmark.%s.tsv" % name: list(fields) for name, fields in described.items()})
    with tempfile.TemporaryDirectory() as tmp:
        results, _ = fixture.make_run(Path(tmp))
        fixture.run("aggregate_results.py", "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv", "--sample-sheet", results / "samples.tsv",
                    "--truth-provenance", results / "benchmark.truth_provenance.tsv", "--out-prefix", results / "benchmark")
        tables["benchmark.leaderboard.tsv"] = header_of(results / "benchmark.leaderboard.tsv")
        # scores.tsv: one real scoring call on a handmade alignment
        work = Path(tmp) / "score"
        work.mkdir()
        (work / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\nc\tCHROMOSOME\t100000\np1\tPLASMID\t10000\n", encoding="utf-8")
        (work / "pred.fasta").write_text(">a\n" + "A" * 4000 + "\n", encoding="utf-8")
        (work / "p.paf").write_text("a\t4000\t0\t4000\t+\tp1\t10000\t0\t4000\t4000\t4000\t60\ttp:A:P\n", encoding="utf-8")
        subprocess.run([sys.executable, str(ROOT / "python" / "score_plasmids.py"), "--truth", str(work / "truth.tsv"), "--paf", str(work / "p.paf"), "--pred-fasta",
                        str(work / "pred.fasta"), "--sample", "s", "--tool", "t", "--out", str(work / "scores.tsv")], check=True, capture_output=True)
        tables["scores.tsv"] = header_of(work / "scores.tsv")
    tables["tool_status.tsv"] = header_of(ROOT / "results_real_cohort1" / "tool_status.tsv")
    return tables


tables = produced()
if os.environ.get("UPDATE_TABLE_CONTRACTS") == "1":
    existing = tc.load()
    merged = dict(existing)   # a contract is append-only: one this test does not produce (a table another job writes) is kept, never dropped
    for name, header in tables.items():
        old = existing.get(name)
        merged[name] = (old[0] if old else SCHEMA, header)
    tc.write(tc.CONTRACTS, merged)
    print("rewrote config/table_contracts.tsv")
contracts = tc.load()

print("what the code writes today")
check("every contract table has a contract", set(tables) <= set(contracts), set(tables) - set(contracts))
for name, header in sorted(tables.items()):
    status, message = tc.check_header(name, header, contracts)
    check(f"{name} keeps its contract columns in place", status == "ok", message)

print("the rule")
sample = {"t": ("1", ["a", "b", "c"])}
check("an appended column is accepted", tc.check_header("t", ["a", "b", "c", "d"], sample)[0] == "ok")
check("a renamed column is refused", tc.check_header("t", ["a", "x", "c"], sample)[0] == "changed")
check("a reordered column is refused", tc.check_header("t", ["b", "a", "c"], sample)[0] == "changed")
check("a removed column is refused unless it was the last", tc.check_header("t", ["a", "c"], sample)[0] == "changed" and tc.check_header("t", ["a", "b"], sample)[0] == "older")
check("a table without a contract is reported as unknown", tc.check_header("zzz", ["a"], sample)[0] == "unknown")

print("the run validator")
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    (folder / "tool_status.tsv").write_text("\t".join(tables["tool_status.tsv"]) + "\n", encoding="utf-8")
    check("a table that matches adds nothing", vo.check_contracts(str(folder), contracts) == [])
    (folder / "tool_status.tsv").write_text("\t".join(tables["tool_status.tsv"][:3]) + "\n", encoding="utf-8")
    found = vo.check_contracts(str(folder), contracts, current=False)
    check("a shorter table from an older run is a warning", [f["severity"] for f in found] == ["warning"] and "older than the contract" in found[0]["detail"], found)
    found = vo.check_contracts(str(folder), contracts, current=True)
    check("the same table from a current run is also a warning that names the first missing column (a hand-built or contributed table may carry fewer)", [f["severity"] for f in found] == ["warning"] and "'prediction_fasta'" in found[0]["detail"], found)
    (folder / "tool_status.tsv").write_text("sample\ttoolname\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb\n", encoding="utf-8")
    found = vo.check_contracts(str(folder), contracts, current=True)
    check("a renamed column is reported as an absent contract column", found and "'tool'" in found[0]["detail"], found)
    (folder / "tool_status.tsv").write_text("tool\tsample\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb\n", encoding="utf-8")
    found = vo.check_contracts(str(folder), contracts, current=True)
    check("a moved column is only a warning (readers use names)", [f["severity"] for f in found] == ["warning"] and "different order" in found[0]["detail"], found)
old = vo.check_contracts(str(ROOT / "results_real_cohort1"), contracts)
check("the cohort 1 results (software 0.2.3, before the contract) give warnings, never errors", old and all(f["severity"] == "warning" for f in old), old)
check("a run is current only when its manifest names this scoring version", vo.run_is_current(str(ROOT / "results_real_cohort1")) is False)

if FAILURES:
    print("TABLE CONTRACT TESTS FAILED")
    sys.exit(1)
print("ALL TABLE CONTRACT TESTS PASSED")
