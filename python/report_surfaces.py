#!/usr/bin/env python3
"""
report_surfaces.py -- the registry of every pipeline output and its place in the report.

Every file the pipeline writes (per sample, per tool, aggregate) and every column group of scores.tsv and of the
leaderboard has one entry in SURFACES:

  pattern          file path relative to the results (or data) directory, with {sample} {tool} {track} {any} placeholders,
                   or "<file>::<group>" for a column group
  level            per_sample | per_tool | aggregate | column
  label            a plain-language name of the output group
  producer         the script that writes it
  section          the id of the report section that shows it (None when no section does)
  status           shown | partly | not_surfaced
  reason           why: what the report shows of it, or why it is not shown
  planned_section  not_surfaced only: the section id the report build is meant to give it
  expected         True when every complete run writes it (scan() reports it under missing_expected when absent)

`partly` means the content reaches the report only in summary (merged into a table, drawn in the sequence view, or listed in
the Artifact explorer) and the file itself is not tabulated. `not_surfaced` means the report neither shows nor summarises it.

  classify_file(relative_path)                       -> registry entry or None
  scan(results_dir, data_dir)                        -> {registered, unregistered, missing_expected}
  unregistered_columns(header, groups)               -> columns of `header` that belong to no group
  inventory_section(results_dir, data_dir, known_section_ids)  -> the "Data in this report" appendix (id data-inventory)
  inject(page, results_dir, data_dir)                -> the page with the appendix before Recommendations

Standard library only.
"""
import csv
import os
import re

import report_common as rc

SECTION_ID = "data-inventory"
NAV = [(SECTION_ID, "Data in this report")]
STATUSES = ("shown", "partly", "not_surfaced")
STATUS_LABEL = {"shown": "● Shown", "partly": "◐ Partly shown", "not_surfaced": "○ Not shown yet"}


# ------------------------------------------------------------------------------------------------ column groups
def _groups(**kw):
    return {name.replace("__", " ").replace("_and_", " and "): cols for name, cols in kw.items()}


SCORE_COLUMN_GROUPS = {
    "Identity": ["sample", "tool", "analysis_track"],
    "Core": ["true_plasmid_bp", "TP_bp", "FP_bp", "FN_bp", "precision", "recall", "f1", "predicted_record_count"],
    "Recovery": [
        "true_plasmid_count", "recovered_plasmid_count", "plasmid_recall",
        "true_amr_gene_count", "recovered_amr_gene_count", "amr_gene_recall",
        "true_circular_plasmid_count", "recovered_circular_plasmid_count", "circular_truth_plasmid_recovery", "circular_plasmid_recall",
        "recovered_complete_circular_plasmid_count", "complete_circular_plasmid_recall",
        "scorable_plasmid_bp", "recall_ceiling", "ceiling_adjusted_recall"],
    "Graded recovery": [
        "recovered_plasmid_count_ge50", "plasmid_recall_ge50", "recovered_plasmid_count_ge90", "plasmid_recall_ge90",
        "outcome_perfect", "outcome_fragmented", "outcome_merged", "outcome_fragmented_and_merged", "outcome_partial", "outcome_missed",
        "cprr_plasmids", "cprr_correct", "cprr_correct_without_identity", "sv_prr_correct", "sv_prr_correct_without_identity", "sv_prr_plasmids", "cprr_sweep_correct", "cprr_sweep_correct_without_identity"],
    "Confusion and abstention": [
        "TN_bp", "mcc", "f2", "f0_5", "abstention_rate", "isolate_specificity", "chromosome_fp_bp", "fp_predicted_record_count",
        "strict_precision", "redundant_pred_bp",
        # Repeats and filtered predicted sequence resolved (repeat_resolution.py)
        "multimap_chromosome_bp", "multimap_plasmid_bp", "multimap_mixed_bp", "noalignment_pred_bp", "precision_resolved_lower",
        "recall_resolved_lower", "f1_resolved_lower", "f1_resolved_upper", "f1_resolved_strict"],
    "Bins": [
        "bin_precision", "bin_recall", "bin_f1", "matched_bins", "unmatched_bins", "missed_plasmids", "split_events", "merge_events",
        "contaminated_bins", "chromosome_aligned_bp", "repeat_ambiguity_bp", "bin_total_mapped_bp", "contamination_fraction",
        "nmi", "variation_of_information", "perfect_reference_recovery", "strict_reference_reconstruction",
        "lw_bin_precision", "lw_bin_recall", "lw_bin_f1", "bin_ari", "lw_bin_recall_assembly_aware", "lw_bin_f1_assembly_aware",
        "bin_unaligned_bp", "bin_unaligned_fraction", "lw_bin_precision_strict", "lw_bin_f1_strict",
        "lw_bin_f1_resolved_lower", "lw_bin_f1_resolved_upper", "lw_bin_f1_resolved_strict"],
    "Contig layer": [
        "contig_min_length", "contigs_evaluable", "contigs_short", "contigs_ambiguous", "contigs_unplaced", "contigs_chimeric",
        "contigs_chimeric_bp", "contig_tp", "contig_fp", "contig_fn", "contig_tn", "contig_precision_count", "contig_recall_count",
        "contig_f1_count", "contig_mcc_count", "contig_tp_bp", "contig_fp_bp", "contig_fn_bp", "contig_tn_bp", "contig_precision_bp",
        "contig_recall_bp", "contig_f1_bp", "contig_mcc_bp", "contig_classification_status", "contigs_ambiguous_bp",
        "contigs_unplaced_bp", "contig_bin_precision_bp", "contig_bin_recall_bp", "contig_bin_f1_bp"],
    "Agreement": [
        "bestmatch_status", "bestmatch_precision_count", "bestmatch_recall_count", "bestmatch_f1_count", "bestmatch_precision_bp",
        "bestmatch_recall_bp", "bestmatch_f1_bp", "bestmatch_contigs_excluded", "dissim_status", "bin_dissimilarity",
        "dissim_split_cost", "dissim_join_cost", "dissim_extra_cost", "dissim_missing_cost", "dissim_norm", "dissim_repeats_dropped",
        "dissim_repeat_families", "dissim_repeat_search", "bin_dissimilarity_alpha0", "bin_dissimilarity_alpha1"],
    "Calibration": ["pr_auc", "pr_n_thresholds", "brier_score", "expected_calibration_error", "calibration_records"],
    "Diagnostics": [
        "mapped_pred_bp", "unambiguously_mapped_pred_bp", "unmapped_pred_bp", "off_truth_pred_bp", "ambiguously_mapped_pred_bp",
        "alignment_total", "alignment_retained", "filtered_alignment_count"],
}

LEADERBOARD_COLUMN_GROUPS = {
    "Rank and basis": [
        "rank", "analysis_track", "task", "tool", "is_baseline", "beats_best_baseline", "ranking_metric", "ranking_score",
        "ranking_ci_low", "ranking_ci_high", "ranking_basis", "ranking_species_basis", "n_headline_species", "n_ranking_clusters",
        "significant_vs_runner_up", "n_independent_clusters", "n_ranking_samples", "primary_status", "population", "ci_method", "max_cluster_share", "dominant_study",
        "n_shared_samples", "ranking_warning", "shared_set_shrunk_by", "strict_metric", "strict_score", "strict_rank", "leader_confirmed_strict", "strict_significant_vs_runner_up", "strict_note", "configuration_id"],
    "Predicted-sequence burden": [
        "total_predicted_bp", "total_unmapped_pred_bp", "total_off_truth_pred_bp", "total_ambiguous_pred_bp", "unmapped_fraction", "off_truth_fraction",
        "ambiguous_fraction", "precision_gap"],
    "Run counts": [
        "n_samples", "n_completed", "n_failed", "n_skipped", "n_failed_resource", "n_failed_tool", "n_infrastructure_failure",
        "n_not_applicable", "n_f1_scored", "n_failures_scored_zero"],
    "Base-level accuracy": [
        "mean_precision", "mean_recall", "mean_f1", "median_f1", "mean_f1_all_scored", "f1_ci_low", "f1_ci_high", "micro_precision",
        "micro_recall", "micro_f1", "mean_mcc", "mean_f2", "mean_f0_5", "mean_abstention_rate", "mean_strict_precision",
        "total_redundant_pred_bp", "mean_recall_ceiling", "mean_ceiling_adjusted_recall"],
    "Plasmid recovery": [
        "mean_plasmid_recall", "mean_plasmid_recall_ge50", "mean_plasmid_recall_ge90", "n_complete_circular_assessed",
        "mean_complete_circular_plasmid_recall", "n_reference_perfect_assessed", "reference_perfect_recovery_rate",
        "n_strict_reconstruction_assessed", "strict_reference_reconstruction_rate", "cprr", "cprr_ci_low", "cprr_ci_high",
        "cprr_correct", "cprr_plasmids", "sv_prr", "sv_prr_correct", "sv_prr_plasmids", "sv_prr_isolates", "cprr_on_sv_isolates", "cprr_isolate_mean", "cprr_isolates", "cprr_auc", "total_outcome_perfect", "total_outcome_fragmented", "total_outcome_merged",
        "total_outcome_fragmented_and_merged", "total_outcome_partial", "total_outcome_missed"],
    "Bins": ["n_bin_scored", "mean_bin_f1", "mean_nmi", "mean_variation_of_information", "mean_lw_bin_f1", "mean_bin_ari",
             "mean_lw_bin_f1_assembly_aware", "mean_lw_bin_f1_strict", "mean_bin_unaligned_fraction"],
    "Contig layer": ["mean_contig_f1_count", "mean_contig_mcc_count", "mean_contig_f1_bp", "mean_contig_mcc_bp", "mean_contig_bin_f1_bp"],
    "Calibration": ["n_pr_scored", "mean_pr_auc", "mean_brier_score", "mean_expected_calibration_error", "n_calibrated"],
    "Database leakage": [
        "n_possible_db_overlap", "n_after_database", "mean_f1_after_database", "n_unknown_overlap", "n_plasmids_in_tool_database",
        "mean_recovery_in_tool_database", "mean_recovery_not_in_tool_database"],
    "Zero-plasmid isolates": ["n_zero_plasmid_isolates", "mean_zero_plasmid_specificity", "total_zero_plasmid_chromosome_fp_bp"],
}


# ------------------------------------------------------------------------------------------------ registry
def _entry(pattern, level, label, producer, section, status, reason, planned=None, expected=False):
    return {"pattern": pattern, "level": level, "label": label, "producer": producer, "section": section, "status": status,
            "reason": reason, "planned_section": planned, "expected": expected}


def _file_entries():
    S = _entry
    ps, pt, ag = "per_sample", "per_tool", "aggregate"
    NS = "not_surfaced"
    explorer = " It is listed in the Artifact explorer only."
    rows = [
        # ---- per sample: truth side (02_truth.sh) -----------------------------------------------------------------
        S("{sample}/truth.tsv", ps, "Truth table (molecule labels)", "make_truth.py / build_hybrid_truth.py", "samples", "shown",
          "Sample drill-down and every score are computed from it; label audit summarises it."),
        S("{sample}/truth.scored.tsv", ps, "Truth after evidence labelling (ambiguous removed)", "label_truth_evidence.py", "label-schemes", "partly",
          "Counted in the labelling-scheme comparison; rows are not listed."),
        S("{sample}/truth.nonchromosomal.tsv", ps, "Truth, non-chromosomal labelling scheme", "label_schemes.py", "label-schemes", "partly",
          "Counted in the labelling-scheme comparison; rows are not listed."),
        S("{sample}/truth.corrections.tsv", ps, "Dimer and multimer corrections to the truth", "detect_dimers.py", "label-schemes", "shown",
          "Every correction is listed with the dimers section."),
        S("{sample}/truth_labels.tsv", ps, "Evidence label per truth replicon", "label_truth_evidence.py", "truth-label-audit", "partly",
          "Evidence-label counts are summarised; the per-replicon rows are not."),
        S("{sample}/label_schemes.tsv", ps, "Label under each labelling scheme", "label_schemes.py", "label-schemes", "shown",
          "Merged into the labelling-scheme table."),
        S("{sample}/truth_provenance.json", ps, "Truth provenance (how the truth was built)", "build_hybrid_truth.py", "headline-design", "partly",
          "Summarised as the truth-provenance tier in the headline design."),
        S("{sample}/truth_features.tsv", ps, "Annotated features of the reference", "annotate_reference.py", "fig-presence", "shown",
          "Drawn as the replicon, MOB and other feature blocks of the feature matrix (with a per-plasmid table); the labels also feed recovery by plasmid type (replicon-recovery) and the strata of the facet heatmaps."),
        S("{sample}/truth_proteins.tsv", ps, "Truth proteins", "annotate_proteins.py", "feature-preservation", "partly",
          "Used as the reference for feature preservation; proteins are not listed."),
        S("{sample}/truth_proteins.provenance.json", ps, "Truth protein annotation provenance", "annotate_proteins.py", None, "partly",
          "Recorded for reproducibility." + explorer),
        S("{sample}/annotation_provenance.json", ps, "Annotation database versions", "annotate_reference.py", "replicon-recovery", "partly",
          "Database versions are not repeated in the report." + explorer),
        S("{sample}/truth_amr.tsv", ps, "Curated truth AMR genes", "validate_amr_truth.py", "fig-presence", "shown",
          "Drawn as the AMR gene-class and gene blocks of the feature matrix (prevalence bars, per-plasmid table); gene counts and placement also appear in AMR placement."),
        S("{sample}/truth_amr.draft.tsv", ps, "Auto-derived AMR truth draft", "derive_amr_truth.py", None, "partly",
          "A draft for curation, never scored." + explorer),
        S("{sample}/truth_amr.scored.tsv", ps, "AMR truth restricted to scored plasmids", "05_score.sh", None, "partly",
          "Intermediate of the scorer." + explorer),
        S("{sample}/truth_circular.tsv", ps, "Truth circular plasmids", "make_truth.py", "scores", "partly",
          "Appears as circular-truth recovery in the score table."),
        S("{sample}/truth_circular.scored.tsv", ps, "Circular truth restricted to scored plasmids", "05_score.sh", None, "partly",
          "Intermediate of the scorer." + explorer),
        S("{sample}/truth_repeat_regions.tsv", ps, "Repeat regions of the truth", "repeat_content.py", "plasmid-maps", "shown",
          "Drawn as the repeat track of the circular plasmid maps."),
        S("{sample}/truth_repeat_content.tsv", ps, "Repeat content of the truth", "repeat_content.py", "learn-truthqc", "shown",
          "Merged into the repeat-content table."),
        S("{sample}/truth_depth.tsv", ps, "Read depth of the truth", "02_truth.sh", None, "partly",
          "Input of the depth-window step." + explorer),
        S("{sample}/truth_depth_windows.tsv", ps, "Read-depth windows along the truth", "truth_depth_anomalies.py", "learn-truthqc", "shown",
          "Drawn as a depth strip per sample with the anomalous regions marked."),
        S("{sample}/truth_depth_anomalies.tsv", ps, "Depth-anomaly regions on the truth", "truth_depth_anomalies.py", "learn-truthqc", "shown",
          "The regions are marked on the depth strip; the per-replicon summary is tabulated."),
        S("{sample}/truth_depth_anomaly_summary.tsv", ps, "Depth-anomaly summary per replicon", "truth_depth_anomalies.py", "learn-truthqc", "shown",
          "Merged into the depth-anomaly table."),
        S("{sample}/truth_long_read_depth.tsv", ps, "Long-read depth of truth replicons", "02_truth.sh", "learn-copynumber", "partly",
          "Gives the truth copy number; the depths are not listed."),
        S("{sample}/truth_read_support.tsv", ps, "Structural evidence per truth replicon", "truth_read_support.py", "learn-truthqc", "shown",
          "Closure, depth band and the evidence level per replicon, as a table (advisory)."),
        S("{sample}/truth_read_support_loci.tsv", ps, "Spanning of insertion sequences and resistance genes on the truth", "truth_read_support.py", None, "partly",
          "Counted into the loci-spanned column of the structural-evidence table." + explorer),
        S("{sample}/truth_amr_linkage.tsv", ps, "Resistance-gene linkage ladder", "truth_amr_linkage.py", "learn-truthqc", "shown",
          "Rung and reason per resistance gene, as a table (advisory)."),
        S("{sample}/long_read_facts.tsv", ps, "Facts of the long-read file", "long_read_facts.py", None, "partly",
          "Reads, N50, depth against the reference and the platform with its source." + explorer),
        S("{sample}/truth_long_reads.paf", ps, "Long reads mapped to the truth", "02_truth.sh", None, "partly", "Intermediate." + explorer),
        S("{sample}/truth_plasmid_windows.paf", ps, "Window alignments on truth plasmids", "02_truth.sh", None, "partly", "Intermediate." + explorer),
        S("{sample}/truth_reads.bam", ps, "Reads mapped to the truth", "02_truth.sh", None, "partly", "Intermediate." + explorer),
        S("{sample}/truth_reads.bam.bai", ps, "Index of the truth read mapping", "02_truth.sh", None, "partly", "Intermediate." + explorer),
        S("{sample}/truth_scorable.tsv", ps, "Which truth bases the assembly can reach", "scorable_truth.py", "learn-adequacy", "partly",
          "Gives the recall ceiling; the table is not listed."),
        S("{sample}/truth_scorable.provenance.json", ps, "Scorable-truth provenance", "scorable_truth.py", None, "partly", "Provenance." + explorer),
        S("{sample}/sequence_report.jsonl", ps, "NCBI sequence report", "01_download.sh", None, "partly",
          "Source of truth molecule types." + explorer),
        S("{sample}/assembly_data_report.jsonl", ps, "NCBI assembly data report", "01_download.sh", None, "partly",
          "Source of truth metadata." + explorer),
        S("{sample}/simulation_provenance.json", ps, "Read simulation provenance", "simulate_reads.py", None, "partly",
          "Present only for simulated reads." + explorer),
        S("{sample}/reference.fna", ps, "Truth plasmid sequences", "01_download.sh", "samples", "partly", "Drawn in the sequence view."),
        S("{sample}/reference.full.fna", ps, "Complete reference genome", "01_download.sh", "samples", "partly", "Used by the sequence view and scoring."),
        # ---- per sample: assembly side (03_assemble.sh) ---------------------------------------------------------------
        S("{sample}/contigs.fasta", ps, "Short-read assembly", "03_assemble.sh", "samples", "partly", "Contigs appear in the sequence and bin views."),
        S("{sample}/assembly.fasta", ps, "Long-read or hybrid assembly", "07_long_read_reconstruct.sh", None, "partly", "Input of long-read tools." + explorer),
        S("{sample}/contigs_vs_ref.paf", ps, "Contigs mapped to the reference", "05_score.sh", "contig-layer", "partly", "Gives contig labels; alignments are not listed."),
        S("{sample}/contig_labels.tsv", ps, "Truth label of each contig", "contig_classification.py", "contig-layer", "shown",
          "The contig layer scores against it; excluded contigs are counted."),
        S("{sample}/contig_labels.kmer.tsv", ps, "Contig labels by k-mer (independent scorer)", "contig_crosscheck.py", "contig-layer", "shown",
          "Compared with the alignment labels in the cross-check."),
        S("{sample}/plasmid_assembly_coverage.tsv", ps, "How much of each truth plasmid the assembly contains", "assembly_adequacy.py", "learn-adequacy", "partly",
          "Summarised as assembly adequacy; the per-plasmid coverage is not listed."),
        S("{sample}/assembly_stats.tsv", ps, "Assembly statistics (N50, contigs, GC)", "compute_assembly_stats.py", "assembly-quality", "shown",
          "Size, contigs, N50 and GC of each assembly are tabulated."),
        S("{sample}/assembly_qc.tsv", ps, "Assembly quality gate", "assembly_qc_gate.py", "assembly-quality", "shown",
          "The pass or fail of each assembly and its reasons are tabulated."),
        S("{sample}/observed_depth.tsv", ps, "Observed read depth", "measure_depth.py", "isolate-difficulty", "partly", "Gives the depth stratum; not listed."),
        S("{sample}/observed_read_quality.tsv", ps, "Observed read quality", "measure_read_quality.py", "isolate-difficulty", "partly", "Gives the quality stratum; not listed."),
        S("{sample}/plasmid_similarity.tsv", ps, "Similarity between truth plasmids", "compute_difficulty_features.py", "isolate-difficulty", "partly",
          "Summarised as a difficulty signal."),
        S("{sample}/difficulty_features.tsv", ps, "Isolate difficulty features", "compute_difficulty_features.py", "isolate-difficulty", "shown",
          "Listed per isolate."),
        S("{sample}/fastp.json", ps, "Read trimming report", "03_assemble.sh", None, "partly", "Trimming log." + explorer),
        S("{sample}/fastp.html", ps, "Read trimming report (HTML)", "03_assemble.sh", None, "partly", "Trimming log." + explorer),
        S("{sample}/selection_report.json", ps, "Operational selection report", "select_unknown_sample.py", "selected", "shown",
          "Each card translates it into a decision."),
        S("{sample}/selected_candidate/{any}", ps, "Selected candidate sequence", "select_unknown_sample.py", "selected", "shown",
          "Download link on the selection card."),
        S("{sample}/structural_events.tsv", ps, "Structural events versus the truth", "call_structural_variants.py", "samples", "partly",
          "Counts appear in the drill-down; the events are listed there per tool."),
        S("{sample}/structural_summary.tsv", ps, "Structural summary", "call_structural_variants.py", "samples", "shown", "Shown in the drill-down."),
        S("{sample}/visualization/alignment_blocks.json", ps, "Alignment blocks for the sequence view", "build_visualization_data.py", "samples", "shown", "Drawn; the Synteny ribbons section joins each truth plasmid to each tool's records in order and orientation."),
        S("{sample}/visualization/structural_calls.json", ps, "Structural calls for the sequence view", "call_structural_variants.py", "samples", "shown", "Drawn."),
        S("{sample}/visualization/structural_metrics.tsv", ps, "Structural metrics for the sequence view", "build_visualization_data.py", "samples", "partly",
          "Drawn as marks, not listed."),
        S("{sample}/{sample2}.mob_classifier.tsv", ps, "MOB classifier table (gplas2 seed)", "mob_to_gplas_classifier.py", None, "partly", "Intermediate." + explorer),
        S("{sample}/{sample2}.mob_classifier.provenance.json", ps, "MOB classifier provenance", "mob_to_gplas_classifier.py", None, "partly", "Provenance." + explorer),
        # ---- per tool ---------------------------------------------------------------------------------------------------
        S("{sample}/pred_{tool}.plasmid.fasta", pt, "Standardised plasmid prediction", "04_run_tools.sh", "samples", "partly",
          "Compared against the truth in the sequence view; sequences are not tabulated."),
        S("{sample}/pred_{tool}.bins.tsv", pt, "Predicted bins (contig to bin)", "04_run_tools.sh", "bin-diagnostics", "partly", "Scored as bin metrics; membership shown in the bin view."),
        S("{sample}/pred_{tool}.candidates.fasta", pt, "Scored candidate sequences", "04_run_tools.sh", "baselines-calibration", "partly", "Source of the PR curve."),
        S("{sample}/pred_{tool}.scores.tsv", pt, "Per-record probability", "04_run_tools.sh", "baselines-calibration", "partly", "Gives PR-AUC and calibration."),
        S("{sample}/pred_{tool}.evidence.tsv", pt, "Structural evidence supplied by the tool", "04_run_tools.sh", "orthogonal-evidence", "partly", "Validated, summarised."),
        S("{sample}/pred_{tool}.structural_evidence.validation.json", pt, "Validation of the supplied structural evidence", "validate_structural_evidence.py", "orthogonal-evidence", "partly", "Summarised."),
        S("{sample}/{tool}.pred_vs_ref.paf", pt, "Prediction mapped to the reference", "05_score.sh", "samples", "partly", "Drawn as alignment blocks."),
        S("{sample}/{tool}.pred_vs_ref.all.paf", pt, "All prediction alignments, unfiltered", "05_score.sh", "rank-robustness", "partly", "Re-scored for ranking robustness."),
        S("{sample}/{tool}.candidates_vs_ref.paf", pt, "Candidates mapped to the reference", "05_score.sh", "baselines-calibration", "partly", "Source of the PR curve."),
        S("{sample}/{tool}.per_plasmid.tsv", pt, "Result for each truth plasmid", "score_plasmids.py", "per-plasmid-detail", "shown",
          "One row per truth plasmid and tool, with filters."),
        S("{sample}/{tool}.plasmid_outcomes.tsv", pt, "Outcome class of each truth plasmid", "score_bins.py", "per-plasmid-detail", "shown",
          "The outcome class of each truth plasmid is a column of the per-plasmid table."),
        S("{sample}/{tool}.bin_matches.tsv", pt, "Bin to plasmid matches", "score_bins.py", "bin-diagnostics", "shown", "Drawn as the bin flow."),
        S("{sample}/{tool}.bin_summary.tsv", pt, "Bin summary", "score_bins.py", "bin-diagnostics", "partly", "Counts appear in the bin diagnostics."),
        S("{sample}/{tool}.cprr.tsv", pt, "Correct plasmid reconstruction per plasmid", "score_bins.py", "bin-diagnostics", "partly", "Rate and counts shown; per-plasmid rows are not."),
        S("{sample}/{tool}.amr_chromosomal_leak.tsv", pt, "Chromosomal resistance genes reported as plasmid-borne", "amr_chromosomal_leak.py", None, "partly",
          "Per chromosomal gene call: not in the prediction, leaked into it, or in a shared record (advisory)." + explorer),
        S("{sample}/{tool}.amr_gene_integrity.tsv", pt, "Reading frame of recovered resistance genes", "amr_gene_integrity.py", None, "partly",
          "Per gene copy: intact, frameshift or not covered by one record (advisory)." + explorer),
        S("{sample}/{tool}.circular_recovery.tsv", pt, "Truth plasmids returned as one closed record", "circular_recovery.py", None, "partly",
          "Per truth plasmid: one record or not, and the tool's own topology flag where it writes one (advisory)." + explorer),
        S("{sample}/{tool}.amr_placement.tsv", pt, "AMR gene placement", "score_amr_placement.py", "amr-placement", "shown", "Every gene copy is a marker on that tool's ring in the 3D ring tower, with a detail panel and CSV export; the AMR regions section draws each resistance region with its mobile context and one lane per tool."),
        S("{sample}/{tool}.copy_number.tsv", pt, "Copy number per matched bin", "copy_number.py", "learn-copynumber", "partly", "Merged into the copy-number table."),
        S("{sample}/{tool}.bestmatch.tsv", pt, "Best-match precision and recall", "bin_agreement.py", "learn-agreement", "partly", "Merged into scores and summarised."),
        S("{sample}/{tool}.dissim.tsv", pt, "Bin dissimilarity", "bin_agreement.py", "learn-agreement", "partly", "Merged into scores and summarised."),
        S("{sample}/{tool}.records.tsv", pt, "Per-record probability and outcome", "score_plasmids.py", "evidence-board", "partly", "Input of the selective-prediction analysis; summarised there."),
        S("{sample}/{tool}.plaseval.{any}", pt, "PlasEval export files", "bin_agreement.py", None, "partly", "For the external PlasEval tool." + explorer),
        S("{sample}/{tool}.contig_classification.tsv", pt, "Contig-level classification", "contig_classification.py", "contig-layer", "partly", "Scored; contigs are not listed."),
        S("{sample}/{tool}.pr_curve.tsv", pt, "Precision-recall curve", "score_plasmids.py", "samples", "shown", "Drawn in the drill-down."),
        S("{sample}/{tool}.pr_summary.tsv", pt, "Precision-recall summary", "score_plasmids.py", "baselines-calibration", "partly", "PR-AUC is merged into scores."),
        S("{sample}/{tool}.calibration.tsv", pt, "Calibration bins", "score_plasmids.py", "baselines-calibration", "shown", "Pooled into the calibration view."),
        S("{sample}/{tool}.accuracy.tsv", pt, "Nucleotide accuracy", "alignment_accuracy.py", "accuracy-dimension", "partly", "Merged into benchmark.accuracy."),
        S("{sample}/{tool}.missing_regions.tsv", pt, "Truth regions the tool missed", "alignment_accuracy.py", "accuracy-dimension", "partly", "Merged into benchmark.missing_regions."),
        S("{sample}/{tool}.feature_preservation.tsv", pt, "Feature preservation", "feature_preservation.py", "feature-preservation", "partly", "Merged into benchmark.feature_preservation."),
        S("{sample}/{tool}.ngoc.tsv", pt, "Gene order conservation", "feature_preservation.py", "feature-preservation", "partly", "Merged into benchmark.ngoc."),
        S("{sample}/{tool}.bin_quality.tsv", pt, "Bin quality tier", "bin_quality.py", "bin-quality", "partly", "Merged into benchmark.bin_quality."),
        S("{sample}/{tool}.quast_diagnostics.tsv", pt, "QUAST diagnostics", "run_quast_diagnostics.py", "quast-diagnostics", "partly", "Merged into quast_diagnostics."),
        S("{sample}/{tool}.proteins.tsv", pt, "Predicted proteins", "annotate_proteins.py", "feature-preservation", "partly", "Compared with the truth proteins."),
        S("{sample}/{tool}.proteins.provenance.json", pt, "Predicted protein provenance", "annotate_proteins.py", None, "partly", "Provenance." + explorer),
        S("{sample}/{tool}.replicon_hits.tsv", pt, "Replicon marker hits (baseline)", "04_run_tools.sh", None, "partly", "Input of the replicon baseline." + explorer),
        S("{sample}/{tool}.prediction_summary.tsv", pt, "Prediction summary kept for report rebuilds (record, length, sequence hash)", "keep_report_inputs.py", "method", "partly",
          "Lets a rebuild check that predictions supplied later are the ones that were scored." + explorer),
        S("{sample}/report_inputs.json", ps, "Which report inputs were kept in the results folder", "keep_report_inputs.py", "method", "partly",
          "Lists the small per-sample inputs copied beside the results so the report can be rebuilt elsewhere." + explorer),
        # ---- run-level files -------------------------------------------------------------------------------------------------
        S("scores.tsv", ag, "Scores, one row per sample and tool", "score_plasmids.py", "scores", "shown", "Table with filters and download.", expected=True),
        S("scores.derived.tsv", ag, "Scores of the fused (consensus) methods", "derived_arm.py", "consensus", "partly", "Kept out of scores.tsv so that no ranking reads them; summarised beside their parents in the Tool agreement and contig tiers section.", expected=False),
        S("tool_status.derived.tsv", ag, "How each fused (consensus) method run ended", "04_run_tools.sh", "consensus", "partly", "Kept out of tool_status.tsv; a method that could not apply to an isolate is recorded as skipped with the reason.", expected=False),
        S("score_failures.tsv", ag, "Runs that could not be scored", "05_score.sh", "outcome-states", "shown", "Listed with the reason.", expected=False),
        S("tool_status.tsv", ag, "How each run ended", "04_run_tools.sh", "outcome-states", "shown", "Every run's status and reason.", expected=True),
        S("tool_outcomes.tsv", ag, "Outcome of each tool run", "aggregate_results.py", "outcome-states", "partly", "Folded into outcome states."),
        S("benchmark.input_fingerprint.json", ag, "Input fingerprint", "aggregate_results.py", "leaderboard", "partly", "Which score table and tool set the leaderboard was ranked from; the report refuses a leaderboard paired with different scores.", expected=True),
        S("benchmark.input_consistency.tsv", ag, "Run tables that disagree", "run_consistency.py", "leaderboard", "partly", "Empty when the tables agree; otherwise a banner above the ranking and this list.", expected=True),
        S("assembly_status.tsv", ag, "How each assembly ended", "03_assemble.sh", "health", "partly", "Failures are counted in the health summary."),
        S("resource_profile.tsv", ag, "Resources each isolate needed (learned)", "03_assemble.sh / resource_adapt.py", "health", "partly", "Memory and threads used, the memory a tool said it needed, attempts and assembly mode; also listed in the run metadata."),
        S("isolate_accounting.tsv", ag, "Which isolates got through the run, and where one stopped", "06_aggregate.sh", "health", "shown", "Dropped isolates are listed in the report."),
        S("download_status.tsv", ag, "How each download ended", "01_download.sh", "health", "partly", "Failures are counted in the health summary."),
        S("quast_diagnostics.tsv", ag, "QUAST diagnostics, merged", "run_quast_diagnostics.py", "quast-diagnostics", "shown", "Table."),
        S("disk_usage.tsv", ag, "Disk held at each stage boundary", "disk_usage_record.py", "method", "partly", "Recorded while the stages ran; the decision summary reads it for the disk each tool keeps."),
        S("run_manifest.json", ag, "Run manifest (versions, settings)", "write_manifest.py", "method", "shown", "Method and reproducibility section.", expected=True),
        S("benchmark.panel_summary.tsv", ag, "Panel results by stratum", "panel_report.py", "method", "shown", "Table in the method section, with denominators; only for a declared public panel."),
        S("benchmark.panel_bundle.json", ag, "Panel run card, metric inventory and download digests", "panel_report.py", "method", "partly", "Summarised in the method section and linked for download."),
        S("submissions.json", ag, "Submission bundles made from this run", "submission_bundle.py", "method", "partly", "Listed in run_manifest.json."),
        S("orthogonal_validation.summary.json", ag, "Orthogonal-evidence summary", "validate_orthogonal_evidence.py", "orthogonal-evidence", "shown", "Summarised."),
        S("samples.tsv", ag, "Sample sheet", "curate_cohort.py", "samples", "shown", "Sample metadata drives the strata and the drill-down.", expected=True),
        S("truth_ledger.tsv", ag, "Reviewer decisions on truth replicons (supplied)", "truth_ledger.py", "evidence-board", "partly", "Input of the truth ledger; summarised by the plan analyses."),
        S("regenerated_inputs.json", ag, "Files rebuilt after the run", "regenerate_visuals.py", "metadata", "shown", "Run metadata says which files were regenerated after the run, when and from what."),
        S("selected_candidates/{any}", ag, "Selected candidate downloads", "select_unknown_sample.py", "selected", "shown", "Linked from the selection cards."),
        S("benchmark.report.html", ag, "This report", "build_html_report.py", None, "shown", "The report itself."),
        S("benchmark.manifest.json", ag, "Benchmark manifest", "write_manifest.py", "method", "partly", "Settings appear in the method section."),
        S("{any}.log", ag, "Run logs", "scripts/*.sh", None, "partly", "Kept for debugging." + explorer),
        # ---- benchmark.* tables ----------------------------------------------------------------------------------------------
        S("benchmark.leaderboard.tsv", ag, "Leaderboard", "aggregate_results.py", "leaderboard", "shown", "Ranked table.", expected=True),
        S("benchmark.leaderboard.md", ag, "Leaderboard as Markdown", "aggregate_results.py", "files", "shown",
          "Linked from the Run files panel."),
        S("benchmark.{track}.leaderboard.tsv", ag, "Per-track leaderboard", "aggregate_results.py", "leaderboard", "shown", "One table per track."),
        S("benchmark.{track}.leaderboard.md", ag, "Per-track leaderboard as Markdown", "aggregate_results.py", "files", "shown",
          "Linked from the Run files panel."),
        S("benchmark.headline_design.tsv", ag, "Headline design (units of analysis)", "headline_design.py", "headline-design", "shown", "Table."),
        S("benchmark.metadata_completeness.tsv", ag, "Metadata completeness", "aggregate_results.py", "metadata-completeness", "shown", "Table."),
        S("benchmark.outcome_states.tsv", ag, "Run outcome states", "aggregate_results.py", "outcome-states", "shown", "Table."),
        S("benchmark.paired_comparisons.tsv", ag, "Paired tool comparisons", "aggregate_results.py", "statistics", "shown", "Table."),
        S("benchmark.reference_independence.tsv", ag, "Reference independence", "aggregate_results.py", "headline-design", "shown", "Per tool and evaluation-independence class."),
        S("benchmark.reference_tiers.tsv", ag, "Reference tiers", "aggregate_results.py", "headline-design", "partly", "Tier counts are shown."),
        S("benchmark.species.tsv", ag, "Species of the cohort", "aggregate_results.py", "headline-design", "partly", "Species counts are shown."),
        S("benchmark.reference_evidence_audit.tsv", ag, "Reference evidence audit", "reference_evidence_audit.py", "learn-refaudit", "shown",
          "Per isolate: how far the truth assembly can be trusted, with every reason."),
        S("benchmark.assembler_sensitivity.tsv", ag, "Assembler sensitivity", "assembler_sensitivity.py", "learn-stability", "partly",
          "Per task: does the leader change with the assembly? Written only when ASSEMBLER_SENSITIVITY_RUNS is set."),
        S("benchmark.ranking_stability.tsv", ag, "Ranking stability", "ranking_stability.py", "learn-stability", "shown",
          "Per task: does the leader or the order change when one study or species is removed, or every study weighs the same."),
        S("benchmark.study_sensitivity.tsv", ag, "Leave-one-study-out rankings", "ranking_stability.py", "learn-stability", "shown", "Table."),
        S("benchmark.species_sensitivity.tsv", ag, "Leave-one-species-out rankings", "ranking_stability.py", "learn-stability", "shown", "Table."),
        S("benchmark.output_validation.tsv", ag, "Output validation", "validate_outputs.py", "files", "partly", "Impossible or implausible values, if any. Listed in the Run files panel."),
        S("benchmark.evidence_status.tsv", ag, "What the evidence supports", "evidence_status.py", "files", "partly", "One row per claim. Listed in the Run files panel."),
        S("benchmark.evidence_status.md", ag, "What the evidence supports, as Markdown", "evidence_status.py", "files", "partly", "Readable summary. Listed in the Run files panel."),
        S("benchmark.stage6_timing.tsv", ag, "Stage 6 timing", "06_aggregate.sh", "files", "partly", "Seconds each Python script of the aggregation took. Listed in the Run files panel."),
        S("benchmark.leaderboard.core.tsv", ag, "Leaderboard, core columns", "leaderboard_split.py", "files", "partly", "The short table: rank, endpoint with interval, counts, failures, strict value. Listed in the Run files panel."),
        S("benchmark.leaderboard.detail.base_level.tsv", ag, "Leaderboard detail: base level", "leaderboard_split.py", "files", "partly", "The leaderboard columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.leaderboard.detail.binning.tsv", ag, "Leaderboard detail: binning", "leaderboard_split.py", "files", "partly", "The leaderboard columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.leaderboard.detail.contig_layer.tsv", ag, "Leaderboard detail: contig layer", "leaderboard_split.py", "files", "partly", "The leaderboard columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.leaderboard.detail.database_leakage.tsv", ag, "Leaderboard detail: database leakage", "leaderboard_split.py", "files", "partly", "The leaderboard columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.leaderboard.detail.failures.tsv", ag, "Leaderboard detail: failures", "leaderboard_split.py", "files", "partly", "The leaderboard columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.leaderboard.detail.outcomes.tsv", ag, "Leaderboard detail: outcomes", "leaderboard_split.py", "files", "partly", "The leaderboard columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.leaderboard.detail.plasmid_free_isolates.tsv", ag, "Leaderboard detail: plasmid free isolates", "leaderboard_split.py", "files", "partly", "The leaderboard columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.leaderboard.detail.plasmid_recovery.tsv", ag, "Leaderboard detail: plasmid recovery", "leaderboard_split.py", "files", "partly", "The leaderboard columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.leaderboard.detail.unaligned_sequence.tsv", ag, "Leaderboard detail: unaligned sequence", "leaderboard_split.py", "files", "partly", "The leaderboard columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.scores.core.tsv", ag, "Scores, core columns", "leaderboard_split.py", "files", "partly", "One row per isolate and tool, short. Listed in the Run files panel."),
        S("benchmark.scores.detail.alignment_filters.tsv", ag, "Scores detail: alignment filters", "leaderboard_split.py", "files", "partly", "The scores.tsv columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.scores.detail.bestmatch_dissimilarity.tsv", ag, "Scores detail: bestmatch dissimilarity", "leaderboard_split.py", "files", "partly", "The scores.tsv columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.scores.detail.binning.tsv", ag, "Scores detail: binning", "leaderboard_split.py", "files", "partly", "The scores.tsv columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.scores.detail.calibration.tsv", ag, "Scores detail: calibration", "leaderboard_split.py", "files", "partly", "The scores.tsv columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.scores.detail.contig_layer.tsv", ag, "Scores detail: contig layer", "leaderboard_split.py", "files", "partly", "The scores.tsv columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.scores.detail.outcomes.tsv", ag, "Scores detail: outcomes", "leaderboard_split.py", "files", "partly", "The scores.tsv columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.scores.detail.plasmid_recovery.tsv", ag, "Scores detail: plasmid recovery", "leaderboard_split.py", "files", "partly", "The scores.tsv columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.scores.detail.unaligned_sequence.tsv", ag, "Scores detail: unaligned sequence", "leaderboard_split.py", "files", "partly", "The scores.tsv columns of this group, with the key columns. Listed in the Run files panel."),
        S("benchmark.tool_complementarity.tsv", ag, "Tool complementarity, per plasmid", "tool_complementarity.py", "files", "partly", "Which tools recovered each plasmid. Listed in the Run files panel."),
        S("benchmark.copy_number_recall.tsv", ag, "Recall counted by copy number", "copy_number_recall.py", "files", "partly", "Recall weighted by each truth plasmid's copy number, beside the plain recall over the same plasmids. Listed in the Run files panel."),
        S("benchmark.complementarity_summary.tsv", ag, "Tool complementarity, summary", "tool_complementarity.py", "files", "partly", "Per tool, per pair and the upper bounds of a combination. Listed in the Run files panel."),
        S("benchmark.decision.md", ag, "Decision summary", "decision_summary.py", "files", "partly", "The first page of the results, as Markdown. Listed in the Run files panel."),
        S("benchmark.decision.tsv", ag, "Decision summary, one row per tool", "decision_summary.py", "files", "partly", "Listed in the Run files panel."),
        S("benchmark.performance_profile.tsv", ag, "Performance profile", "decision_summary.py", "files", "partly", "Share of shared isolates within a margin of the best tool. Listed in the Run files panel."),
        S("benchmark.cost_accuracy.tsv", ag, "Accuracy per thread-hour", "cost_accuracy.py", "which-tool", "shown", "Per tool: the ranking metric per thread-hour with a study-clustered interval, median peak memory and which tools dominate it. Descriptive (Which tool, for what)."),
        S("benchmark.plasmid_diagnosis.tsv", ag, "Plasmid error profile", "plasmid_diagnosis.py", "which-tool", "shown", "Per tool: the share of truth plasmids that were whole, fragmented, duplicated, chimeric or missed, comparable across binners and sequence-writing tools. Descriptive (Which tool, for what)."),
        S("benchmark.safeguard_ablation.tsv", ag, "Safeguard ablation", "safeguard_ablation.py", "files", "partly", "Ranking with each safeguard removed or added. Listed in the Run files panel."),
        S("benchmark.hypothesis_outcomes.tsv", ag, "Research hypothesis outcomes", "safeguard_ablation.py", "files", "partly", "config/research_hypotheses.tsv judged on this run. Listed in the Run files panel."),
        S("benchmark.contig_clustering.tsv", ag, "Contig clustering as published benchmarks compute it", "contig_clustering.py", "files", "partly", "Per tool, taxon group, scope and weighting. Listed in the Run files panel."),
        S("benchmark.metric_family_agreement.tsv", ag, "Agreement between metric families", "contig_clustering.py", "files", "partly", "Leader and order under each metric family. Listed in the Run files panel."),
        S("benchmark.rank_robustness.tsv", ag, "Rank robustness", "rank_sensitivity.py", "rank-robustness", "shown", "Table."),
        S("benchmark.irt_rank.tsv", ag, "Rank posteriors with isolate difficulty", "irt_rank.py", "ev-ranking", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis irt-rank. Exploratory; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.irt_pairs.tsv", ag, "Rank posteriors: probability that one tool is above another", "irt_rank.py", "ev-ranking", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis irt-rank. Exploratory; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.irt_rank_distribution.tsv", ag, "Rank posteriors: probability of each rank", "irt_rank.py", "ev-ranking", "shown", "Written by stage 6 (plan analyses) with the rank posteriors. Exploratory; drawn as the rank-probability chart.", expected=False),
        S("benchmark.irt_isolates.tsv", ag, "Rank posteriors: difficulty of each isolate", "irt_rank.py", "ev-ranking", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis irt-rank. Exploratory; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.rank_equivalence.tsv", ag, "Pairwise verdicts against a practical margin", "rank_equivalence.py", "ev-ranking", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis rank-equivalence. Exploratory; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.metamorphic.tsv", ag, "Invariance and determinism audit", "metamorphic_audit.py", "ev-robustness", "shown", "Written by running plasbench analysis metamorphic-audit on a tool command, not by stage 6; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.selective_prediction.tsv", ag, "Selective prediction: log score and risk-coverage", "selective_prediction.py", "ev-calibration", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis selective-prediction. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.selective_prediction_curve.tsv", ag, "Selective prediction: the risk-coverage points", "selective_prediction.py", "ev-calibration", "shown", "Written by stage 6 (plan analyses) with the selective-prediction table. Exploratory; drawn as the risk-coverage curve.", expected=False),
        S("benchmark.generalisation.tsv", ag, "Recovery by distance to the PLSDB", "generalisation_curve.py", "ev-difficulty", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis generalisation-curve. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.generalisation_slope.tsv", ag, "Recovery slope on distance to the PLSDB", "generalisation_curve.py", "ev-difficulty", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis generalisation-curve. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.arm_gap.tsv", ag, "Score gap between two arms (twin or database)", "arm_gap.py", "ev-robustness", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis arm-gap. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.boundary_classes.tsv", ag, "Boundary classes: what stays out of the headline", "boundary_classes.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis boundary-classes. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.boundary_summary.tsv", ag, "Boundary classes: counts", "boundary_classes.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis boundary-classes. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.failure_causes.tsv", ag, "Inferred causes of each failing plasmid", "failure_causes.py", "ev-reconstruction", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis failure-causes. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.failure_causes_summary.tsv", ag, "Inferred failure causes: counts", "failure_causes.py", "ev-reconstruction", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis failure-causes. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.tier_calibration.tsv", ag, "Consensus tier precision", "consensus_calibration.py", "ev-calibration", "shown", "Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.score_calibration.tsv", ag, "Calibration of the evidence score by genus", "consensus_calibration.py", "ev-calibration", "shown", "Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.tier_calibration_contigs.tsv", ag, "Calibrated probability of each tiered contig", "consensus_calibration.py", "ev-calibration", "shown", "Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.latent_class_tools.tsv", ag, "Latent-class error rates of the evidence families", "latent_class_tools.py", "ev-calibration", "shown", "Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.latent_class_contigs.tsv", ag, "Latent-class probability of each contested contig", "latent_class_tools.py", "ev-calibration", "shown", "Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.conformal_coverage.tsv", ag, "Conformal coverage by stratum", "conformal_confidence.py", "rel-conformal", "shown", "Observed against nominal coverage per stratum, with the gate on held-out units. Written by plasbench analysis; exploratory and descriptive.", expected=False),
        S("benchmark.conformal_risk.tsv", ag, "Conformal reliability per unit", "conformal_confidence.py", "rel-conformal", "shown", "Predicted loss and reliability lower bound per unit; a unit out of domain has no bound. Written by plasbench analysis; exploratory and descriptive.", expected=False),
        S("benchmark.model_ablation.tsv", ag, "Model ablation", "model_ablation.py", "rel-ablation", "shown", "The F1 difference of each arm against the baseline with its interval. Written by plasbench analysis; exploratory and descriptive.", expected=False),
        S("benchmark.model_ablation_strata.tsv", ag, "Model ablation by genus", "model_ablation.py", "rel-ablation", "shown", "The F1 of each arm in each genus. Written by plasbench analysis; exploratory and descriptive.", expected=False),
        S("benchmark.feature_model_comparison.tsv", ag, "Feature-model comparison", "feature_model_comparison.py", "rel-features", "shown", "The AUC difference of each feature model against ridge, out of fold. Written by plasbench analysis; exploratory and descriptive.", expected=False),
        S("benchmark.feature_model_units.tsv", ag, "Feature-model predictions per unit", "feature_model_comparison.py", "rel-features", "shown", "Each unit's out-of-fold predictions and outcome. Written by plasbench analysis; exploratory and descriptive.", expected=False),
        S("benchmark.dissim_exact.tsv", ag, "Exact dissimilarity", "dissim_exact.py", "rel-exact", "shown", "The registered dissimilarity beside the exact one; it changes no score. Written by plasbench analysis; exploratory and descriptive.", expected=False),
        S("benchmark.latent_class_pairs.tsv", ag, "Evidence families that err together", "latent_class_tools.py", "ev-calibration", "shown", "Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.repeat_multiplicity.tsv", ag, "Repeat copy numbers the depth supports", "repeat_depth_decomposition.py", "ev-reconstruction", "shown", "Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.repeat_alternatives.tsv", ag, "Alternative repeat copy assignments", "repeat_depth_decomposition.py", "ev-reconstruction", "shown", "Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.tier_calibration.card.json", ag, "Consensus calibration model card", "consensus_calibration.py", "rel-cards", "shown", "The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view.", expected=False),
        S("benchmark.latent_class.card.json", ag, "Latent-class model card", "latent_class_tools.py", "rel-cards", "shown", "The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view.", expected=False),
        S("benchmark.repeat_multiplicity.card.json", ag, "Repeat multiplicity model card", "repeat_depth_decomposition.py", "rel-cards", "shown", "The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view.", expected=False),
        S("benchmark.conformal.card.json", ag, "Conformal reliability model card", "conformal_confidence.py", "rel-cards", "shown", "The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view.", expected=False),
        S("benchmark.feature_model.card.json", ag, "Feature-model comparison card", "feature_model_comparison.py", "rel-cards", "shown", "The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view.", expected=False),
        S("benchmark.model_ablation.card.json", ag, "Model ablation card", "model_ablation.py", "rel-cards", "shown", "The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view.", expected=False),
        S("benchmark.dissim_exact.card.json", ag, "Exact dissimilarity card", "dissim_exact.py", "rel-cards", "shown", "The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view.", expected=False),
        S("benchmark.cost_estimate.tsv", ag, "Cost, carbon and laptop fit (assumed rates)", "cost_estimate.py", "ev-cost", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis cost-estimate. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.epi_fidelity.tsv", ag, "Epidemiological fidelity", "epi_fidelity.py", "ev-epidemiology", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis epi-fidelity. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.epi_fidelity_pairs.tsv", ag, "True and reconstructed distance of every compared plasmid pair", "epi_fidelity.py", "ev-epidemiology", "shown", "Written by stage 6 (plan analyses) with the fidelity table. Exploratory; drawn as the distance scatter.", expected=False),
        S("benchmark.tool_cards.tsv", ag, "Tool cards", "tool_cards.py", "ev-design", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis tool-cards. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.graph_eval.tsv", ag, "Graph-native evaluation, per tool", "graph_eval.py", "ev-robustness", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis graph-eval. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.graph_paths.tsv", ag, "Graph-native evaluation, per plasmid with the ceiling", "graph_eval.py", "ev-robustness", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis graph-eval. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.ladder.tsv", ag, "Correctness ladder per plasmid", "reconstruction_ladder.py", "ev-reconstruction", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis ladder. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.ladder_summary.tsv", ag, "Correctness ladder: counts per tool", "reconstruction_ladder.py", "ev-reconstruction", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis ladder. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.truth_uncertainty.tsv", ag, "Truth uncertainty: score under every plausible truth", "truth_uncertainty.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis truth-uncertainty. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.truth_uncertainty_pairs.tsv", ag, "Truth uncertainty: pairwise order under every reading", "truth_uncertainty.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis truth-uncertainty. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.plasmid_lineage.tsv", ag, "Plasmid lineages of the truth plasmids", "plasmid_lineage.py", "ev-difficulty", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis plasmid-lineage. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.difficulty_model.tsv", ag, "Difficulty model per tool", "difficulty_model.py", "ev-difficulty", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis difficulty-model. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.difficulty_plasmids.tsv", ag, "Difficulty model: features and prediction per plasmid", "difficulty_model.py", "ev-difficulty", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis difficulty-model. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.baseline_skill.tsv", ag, "Skill over the best trivial baseline", "baseline_skill.py", "ev-difficulty", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis baseline-skill. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.boundary_stratum.tsv", ag, "Boundary stratum: recovery of the replicons the headline leaves out", "boundary_stratum.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis boundary-stratum. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.class_agreement.tsv", ag, "Replicon and mobility class agreement", "class_agreement.py", "ev-epidemiology", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis class-agreement. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.outbreak_linkage.tsv", ag, "Outbreak linkage", "outbreak_linkage.py", "ev-epidemiology", "shown", "Written by running plasbench analysis outbreak-linkage or by stage 6 when an outbreak truth table is present. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.cluster_sensitivity.tsv", ag, "Intervals under study and lineage clusters", "cluster_sensitivity.py", "ev-difficulty", "shown", "Written by stage 6 when plasmid-lineage wrote lineage clusters. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.plasmid_transport.tsv", ag, "Optimal-transport distance (experimental)", "plasmid_transport.py", "ev-difficulty", "shown", "Written by stage 6 for every run with truth plasmids. Experimental and descriptive, never used for a ranking; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.hypothesis_tests.tsv", ag, "Hypotheses H8 to H10", "hypothesis_tests.py", "ev-difficulty", "shown", "Written by stage 6. The hypotheses are confirmed by the owner but not yet registered, so the outcomes are exploratory; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.deposition_split.tsv", ag, "Recovery before and after the database release", "deposition_split.py", "ev-difficulty", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis deposition-split. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.irt_calibration.tsv", ag, "Interval calibration at 5, 10 and 20 clusters", "irt_calibration.py", "ev-robustness", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis irt-calibration. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.adaptive_design.tsv", ag, "Adaptive cohort design: candidate isolates to sequence next", "adaptive_design.py", "ev-design", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis adaptive-design. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.ledger_variants.tsv", ag, "Scores under each reading of the truth ledger", "ledger_readings.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis ledger-readings. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.ledger_readings.tsv", ag, "Readings of the truth ledger: which contested replicon is a plasmid in each", "ledger_readings.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis ledger-readings. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.plan_analyses.tsv", ag, "Plan analyses: what ran, was skipped or failed", "plan_analyses.py", "evidence-board", "shown", "Written by stage 6 (plan-analyses). Exploratory and descriptive; listed on the evidence board.", expected=False),
        S("benchmark.plasmid_lineage_samples.tsv", ag, "Plasmid lineages as sample clusters", "plasmid_lineage.py", "ev-difficulty", "shown", "Written by plasbench analysis plasmid-lineage. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.truth_region_ledger.tsv", ag, "Truth region under the ledger's readings", "truth_region.py", "ev-truth", "shown", "Written by plasbench analysis truth-region. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.rank_stability_ledger.tsv", ag, "Pair stability under the ledger's readings", "truth_region.py", "ev-truth", "shown", "Written by plasbench analysis truth-region. Exploratory and descriptive; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.metric_axioms.tsv", ag, "Properties of the bin-agreement metrics", "metric_axioms.py", "ev-design", "shown", "Written by stage 6 (plan analyses); a property of the metrics, not of any run. Listed on the evidence board.", expected=False),
        S("benchmark.truth_region.tsv", ag, "Score interval over the plausible truths", "truth_region.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) from benchmark.rank_robustness.tsv; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.rank_stability_truth.tsv", ag, "Rank stability of each pair over the plausible truths", "truth_region.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) from benchmark.rank_robustness.tsv; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.truth_ledger.tsv", ag, "Truth evidence ledger: decisions per replicon", "truth_ledger.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when a truth ledger exists; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.truth_ledger_agreement.tsv", ag, "Truth evidence ledger: reviewer agreement", "truth_ledger.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when a truth ledger exists; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.truth_ledger_variants.tsv", ag, "Truth evidence ledger: alternative truths for a scorer", "truth_ledger.py", "ev-truth", "shown", "Written by stage 6 (plan analyses) when a truth ledger exists; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.defect_injection.tsv", ag, "Defect injection: contained or collateral per tool", "defect_injection.py", "ev-robustness", "shown", "Written by running plasbench analysis defect-injection, not by stage 6; drawn in the Evidence and robustness view.", expected=False),
        S("benchmark.cprr_threshold_sweep.tsv", ag, "CPRR threshold sweep", "aggregate_results.py", "leaderboard", "partly",
          "Only the area under the sweep (cprr_auc) is shown, in the leaderboard; the per-threshold table is a downloadable file."),
        S("benchmark.recovery_by_replicon.tsv", ag, "Recovery by replicon type", "stratify_recovery.py", "replicon-recovery", "shown", "Table."),
        S("benchmark.truth_label_audit.tsv", ag, "Truth-label audit", "audit_truth_labels.py", "truth-label-audit", "shown", "Table."),
        S("benchmark.truth_marker_overlap.tsv", ag, "Truth-marker databases shared with tools", "truth_marker_overlap.py", "truth-label-audit", "shown", "Table."),
        S("benchmark.truth_exclusion_sensitivity.tsv", ag, "Headline with and without the truth exclusion", "truth_exclusion_sensitivity.py", "truth-label-audit", "shown", "Table."),
        S("benchmark.truth_exclusion_sensitivity_reconstruction.tsv", ag, "Reconstruction headlines under both truth schemes", "truth_exclusion_sensitivity.py", "truth-label-audit", "shown",
          "Paired re-scores from retained stage-5 files; limited to tools with bins and samples with both truth tables."),
        S("benchmark.truth_provenance.tsv", ag, "Truth provenance", "truth_provenance.py", "headline-design", "shown", "Tier shown with the design."),
        S("benchmark.stress_thresholds.tsv", ag, "Where a tool breaks under a simulated condition", "stress_thresholds.py", "which-tool", "shown", "Simulated truth only; written by plasbench analysis stress-thresholds (after the stress run), not by stage 6."),
        S("benchmark.is_content.tsv", ag, "Insertion sequences on the reference plasmids", "is_content.py", "is-content", "shown", "Written only when an IS caller ran."),
        S("benchmark.is_diversity.tsv", ag, "Insertion sequence family diversity", "is_content.py", "is-content", "shown", "Written only when an IS caller ran."),
        S("benchmark.mge_recovery.tsv", ag, "Insertion sequence recovery in place, per copy", "is_retention.py", "atlas-mge", "shown", "Card mge_outcomes of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.is_linkage.tsv", ag, "Resistance gene and insertion sequence linkage", "is_retention.py", "is-retention", "shown", "Written only when there are IS calls or curated elements."),
        S("benchmark.is_retention_summary.tsv", ag, "Insertion sequence recovery by tool and family", "is_retention.py", "is-retention", "shown", "Written only when there are IS calls or curated elements."),
        S("benchmark.is_retention_pairs.tsv", ag, "Paired tests of joined insertion sequences", "is_retention.py", "atlas-mge", "shown", "Card is_retention_pairs of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.is_retention_sensitivity.tsv", ag, "Insertion sequence recovery at other thresholds", "is_retention.py", "atlas-mge", "shown", "Card is_retention_flank of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.mge_structural_preservation.tsv", ag, "Curated mobile elements kept by each tool", "is_context.py", "is-context", "partly", "Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.is_neighbours.tsv", ag, "Genes beside insertion sequences", "is_context.py", "is-context", "partly", "Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.is_plasmids.tsv", ag, "Insertion sequences by replicon and mobility", "is_context.py", "is-context", "partly", "Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.is_shared.tsv", ag, "Elements shared between plasmids and the chromosome", "is_context.py", "is-context", "partly", "Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.is_context_summary.tsv", ag, "Mobile element context by tool", "is_context.py", "is-context", "shown", "Written only when there are IS calls or curated elements."),
        S("benchmark.truth_mge_features.tsv", ag, "Reference catalogue of mobile elements", "is_truth.py", "is-truth", "partly", "Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.arg_mge_links.tsv", ag, "Reference resistance gene and insertion sequence links", "is_truth.py", "is-truth", "partly", "Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.mge_context.tsv", ag, "Mobile element context of each reference plasmid", "is_truth.py", "is-truth", "partly", "Offered as a download. Written only when there are IS calls or curated elements."),
        S("benchmark.mge_provenance.tsv", ag, "Which insertion sequence callers ran", "is_truth.py", "is-truth", "shown", "Written only when there are IS calls or curated elements."),
        S("benchmark.arg_mge_preservation.tsv", ag, "Resistance gene links kept by each tool", "is_retention.py", "is-retention", "shown", "Written only when there are IS calls or curated elements."),
        S("benchmark.mge_placement.tsv", ag, "Where recovered insertion sequences were put", "is_retention.py", "is-retention", "shown", "Written only when there are IS calls or curated elements."),
        S("benchmark.mge_stratification.tsv", ag, "Insertion sequence recovery by reference plasmid type", "is_retention.py", "is-retention", "shown", "Written only when there are IS calls or curated elements."),
        S("benchmark.mge_boundaries.tsv", ag, "Insertion sequence boundary accuracy", "is_retention.py", "is-retention", "shown", "Written only when there are IS calls or curated elements."),
        S("benchmark.is_census.plasmids.tsv", ag, "Insertion sequence census: per plasmid", "is_census.py", "is-census", "partly", "Written by stage 6 unless the sheet holds isolates of the registered study."),
        S("benchmark.is_census.isolates.tsv", ag, "Insertion sequence census: per isolate", "is_census.py", "is-census", "partly", "Written by stage 6 unless the sheet holds isolates of the registered study."),
        S("benchmark.is_census.groups.tsv", ag, "Insertion sequence census: adequacy groups", "is_census.py", "is-census", "shown", "Written by stage 6 unless the sheet holds isolates of the registered study."),
        S("benchmark.mge_handcheck.tsv", ag, "Mobile element outcomes re-judged from the alignments", "mge_handcheck.py", "mge-handcheck", "partly", "Written by running plasbench analysis mge-handcheck, not by stage 6; a person fills in person_agree. See docs/MGE_HANDCHECK.md."),
        S("benchmark.is_census.handcheck.tsv", ag, "Insertion sequence census: loci to check by hand", "is_census.py", "is-census", "partly", "Written by stage 6 unless the sheet holds isolates of the registered study."),
        S("benchmark.mge_map_blocks.tsv", ag, "Where each tool's records lie on the reference plasmids (drawn as the maps)", "is_retention.py", "is-retention", "partly", "The maps are drawn from it. Written only when there are IS calls or curated elements."),
        S("benchmark.reference_repeat_groups.tsv", ag, "Groups of alike insertion sequence copies on the reference plasmids", "repeat_aware.py", "repeat-aware", "partly", "Offered as a download. Written only when there are IS calls."),
        S("benchmark.is_copy_recovery.tsv", ag, "Insertion sequence copies kept, collapsed or ambiguous, per copy", "repeat_aware.py", "repeat-aware", "partly", "Offered as a download. Written only when there are IS calls."),
        S("benchmark.is_copy_recovery_summary.tsv", ag, "Insertion sequence copy recovery by tool", "repeat_aware.py", "atlas-mge", "shown", "Card is_copy_recovery of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls."),
        S("benchmark.is_region_fragmentation.tsv", ag, "Reference windows around insertion sequence copies: how each tool covers them, with control windows", "repeat_aware.py", "repeat-aware", "partly", "Offered as a download. Written only when there are IS calls."),
        S("benchmark.is_region_fragmentation_summary.tsv", ag, "Window continuity by tool and window size, insertion sequence versus control windows", "repeat_aware.py", "atlas-mge", "shown", "Card repeat_resolution of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls."),
        S("benchmark.arg_recovery.tsv", ag, "Resistance gene recovery by sequence, per gene and tool", "repeat_aware.py", "atlas-mge", "shown", "Card arg_placement of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls and resistance genes."),
        S("benchmark.arg_mge_linkage.tsv", ag, "Resistance gene and mobile element linkage per pair, by proximity tier", "repeat_aware.py", "repeat-aware", "partly", "Offered as a download. Written only when there are IS calls and resistance genes."),
        S("benchmark.arg_mge_summary.tsv", ag, "Resistance gene recovery and linkage preserved, by tool and tier", "repeat_aware.py", "atlas-mge", "shown", "Card arg_mge_linkage of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls and resistance genes."),
        S("benchmark.repeat_complexity.tsv", ag, "Repeat profile of each reference plasmid: IS count, density, families, identical copies", "repeat_aware.py", "repeat-aware", "partly", "Offered as a download. Written only when there are IS calls."),
        S("benchmark.repeat_complexity_sensitivity.tsv", ag, "Repeated groups at alternative similarity thresholds", "repeat_aware.py", "repeat-aware", "partly", "Offered as a download. Written only when there are IS calls."),
        S("benchmark.repeat_resolution_ambiguity.tsv", ag, "Repeat resolution per copy group: resolved, ambiguous or not evaluable", "repeat_aware.py", "repeat-aware", "partly", "Offered as a download. Written only when there are IS calls."),
        S("benchmark.repeat_resolution_ambiguity_summary.tsv", ag, "Repeat resolution by tool", "repeat_aware.py", "atlas-mge", "shown", "Card repeat_resolution of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls."),
        S("benchmark.repeat_complexity_performance.tsv", ag, "Performance by repeat complexity stratum, with denominators", "repeat_aware.py", "atlas-mge", "shown", "Card repeat_complexity of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls."),
        S("benchmark.repeat_complexity_models.tsv", ag, "Association of repeat burden with performance (exploratory)", "repeat_aware.py", "repeat-aware", "partly", "Offered as a download. Written only when there are IS calls."),
        S("benchmark.repeat_complexity_pairs.tsv", ag, "Paired tool comparisons by repeat stratum", "repeat_aware.py", "repeat-aware", "partly", "Offered as a download. Written only when there are IS calls."),
        S("benchmark.arg_mge_pairs.tsv", ag, "Paired tests of resistance gene linkage", "is_retention.py", "atlas-mge", "shown", "Card is_retention_pairs of the Evidence atlas draws it. Written only when there are IS calls or curated elements."),
        S("benchmark.mge_run.tsv", ag, "Mobile element run metadata", "is_truth.py", "is-truth", "partly", "Written only when there are IS calls or curated elements."),
        S("benchmark.stratified.tsv", ag, "Performance by stratum", "select_operational_method.py", "stratified", "shown", "Table."),
        S("benchmark.recommendations.tsv", ag, "Recommendations", "select_operational_method.py", "recommendations", "shown", "Table."),
        S("benchmark.recommendation_validation.tsv", ag, "Recommendation validation", "validate_recommendations.py", "validation", "shown", "Table."),
        S("benchmark.recommendation_model.json", ag, "Recommendation model", "fit_recommendation_model.py", "recommendations", "partly", "Described by its model card."),
        S("benchmark.recommendation_model.card.md", ag, "Recommendation model card", "fit_recommendation_model.py", "recommendations", "partly", "Quoted in the recommendations."),
        S("benchmark.cohort_qc_flags.tsv", ag, "Cohort QC flags", "flag_cohort_outliers.py", "cohort-qc", "shown", "Table."),
        S("benchmark.clonal_groups.tsv", ag, "Clonal groups of isolates", "clonal_groups.py", "cohort-qc", "shown",
          "The groups and their members are listed under the cohort QC flags."),
        S("benchmark.database_overlap.tsv", ag, "Truth plasmids present in tool databases", "flag_database_overlap.py", "database-membership", "shown", "Table."),
        S("benchmark.database_provenance.tsv", ag, "Tool and database provenance", "database_provenance.py", "database-membership", "shown",
          "Validation tier, database version, source, release date and checksum of each tool, in Truth plasmids in tool databases."),
        S("benchmark.database_containment.tsv", ag, "Recovery inside and outside tool databases", "database_containment.py", "database-membership", "shown", "Table."),
        S("benchmark.label_schemes.tsv", ag, "Labelling schemes, merged", "label_schemes.py", "label-schemes", "shown", "Table."),
        S("benchmark.label_scheme_summary.tsv", ag, "Labelling scheme summary", "label_schemes.py", "label-schemes", "shown", "Table."),
        S("benchmark.contig_crosscheck.tsv", ag, "Contig cross-check", "contig_crosscheck.py", "contig-layer", "shown", "Marker on each 3D bar, per-tool rows in the detail panel (CSV export), full table collapsed under the view."),
        S("benchmark.amr_placement.tsv", ag, "AMR placement", "score_amr_placement.py", "amr-placement", "shown", "Per-tool correct-plasmid rate bars beside the 3D ring tower; table collapsed under the view."),
        S("benchmark.assembly_adequacy.tsv", ag, "Assembly adequacy", "assembly_adequacy.py", "learn-adequacy", "shown", "Table."),
        S("benchmark.assembly_qc.tsv", ag, "Assembly quality gate, all samples", "assembly_qc_gate.py", "assembly-quality", "shown",
          "The gate result of every sample is tabulated."),
        S("benchmark.copy_number.tsv", ag, "Copy number", "copy_number.py", "learn-copynumber", "shown", "Table."),
        S("benchmark.dataset_features.tsv", ag, "Dataset characteristics", "characterise_dataset.py", "isolate-difficulty", "shown",
          "One row per isolate; every column marked as knowable without a reference or not (Isolate difficulty tab)."),
        S("benchmark.evidence_domain.tsv", ag, "Scored isolates as the evidence-coverage reference", "evidence_coverage.py", "reads-only", "partly",
          "Truth-free features of each scored isolate that an isolate without a reference is compared with; listed in the Artifact explorer.", expected=False),
        S("benchmark.evidence_coverage.tsv", ag, "Evidence coverage of reads-only isolates", "evidence_coverage.py", "reads-only", "shown",
          "Within, partly within or outside the scored isolates, with the reason per dimension (Isolates without a reference).", expected=False),
        S("benchmark.reference_free_evidence.tsv", ag, "Reference-free evidence about predictions", "reference_free_evidence.py", "reads-only", "shown",
          "Tool agreement as a bar per tool and every other row with whether the tool uses that evidence (Isolates without a reference). Descriptive, not a score.", expected=False),
        S("benchmark.reference_free_consensus.tsv", ag, "Reference-free consensus between tools, per contig", "reference_free_evidence.py", "reads-only", "shown",
          "How many of the tools that bin the isolate's own contigs placed each contig, and the contigs only one tool placed that carry an AMR gene or an insertion sequence (Isolates without a reference). Descriptive, not a score.", expected=False),
        S("benchmark.reference_free_evidence.provenance.json", ag, "Reference-free evidence: provenance", "reference_free_evidence.py", "reads-only", "partly",
          "Scope, isolates and the statement of what the table means; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_claims.tsv", ag, "Evidence-fusion audit: six claims per prediction", "pefr_audit.py", "reads-only", "shown",
          "For each prediction of an isolate without a reference: sequence supported, plasmid or chromosome, one molecule, structure, closure and cargo, each a state (supported, contradicted, prior only, shared only, neutral, not measured) with the evidence families behind it (Isolates without a reference). Experimental, uncalibrated, not a score.", expected=False),
        S("benchmark.pefr_alternatives.tsv", ag, "Evidence-fusion audit: explanations left open", "pefr_audit.py", "reads-only", "shown",
          "For each prediction, the explanations the evidence does not rule out (chromosomal segment, repeat-ambiguous path, fusion or chimeric join, integrated element, novel sequence) with the observations behind each (Isolates without a reference). Hypotheses, not findings.", expected=False),
        S("benchmark.pefr_sensitivity.tsv", ag, "Evidence-fusion audit: what moving a threshold does", "pefr_audit.py", "reads-only", "shown",
          "For each rule and each claim, how many predictions change state when its thresholds move by 10 %; drawn in the reads-only section.", expected=False),
        S("benchmark.pefr_identifiability.tsv", ag, "Evidence-fusion audit: can short reads settle the structure", "pefr_audit.py", "reads-only", "shown",
          "Resolved, supported but not unique, not identifiable or not assessed, from the posterior-graph track's switches (Isolates without a reference).", expected=False),
        S("benchmark.pefr_next_steps.tsv", ag, "Evidence-fusion audit: what would settle what is left open", "pefr_audit.py", "reads-only", "shown",
          "The evidence that would settle each open or contradicted claim, such as deeper reads, long reads, Hi-C or junction PCR (Isolates without a reference).", expected=False),
        S("benchmark.pefr_ablation.tsv", ag, "Evidence-fusion audit: what each family changes", "pefr_audit.py", "reads-only", "shown",
          "What each claim would say without one evidence family; drawn in the reads-only section.", expected=False),
        S("benchmark.pefr.provenance.json", ag, "Evidence-fusion audit: provenance", "pefr_audit.py", "reads-only", "partly",
          "The SHA-256 of the rules file, the inputs, the read caps and the statement that nothing is calibrated; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_extra_evidence.tsv", ag, "PEFR stage 2: extra evidence rows", "pefr_evidence.py", "reads-only", "partly",
          "Corrected-depth, junction and recurrence rows in the evidence table's own format, read by the audit; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_depth.tsv", ag, "PEFR stage 2: GC-corrected depth of every contig", "pefr_evidence.py", "reads-only", "partly",
          "Each contig's depth corrected for the isolate's own GC bias, its copy ratio to the chromosome and its copy-number class; the count is shown in Isolates without a reference.", expected=False),
        S("benchmark.pefr_junctions.tsv", ag, "PEFR stage 2: junctions between record ends", "pefr_evidence.py", "reads-only", "partly",
          "Each candidate junction with its spanning read pairs, the pairs expected if joined and if not, and the probability that it is joined; the count is shown in Isolates without a reference.", expected=False),
        S("benchmark.pefr_masks.tsv", ag, "PEFR stage 2: where the reads cannot vouch for a prediction", "pefr_evidence.py", "reads-only", "partly",
          "Uncovered, low-depth, excess-depth and ambiguous stretches of each predicted sequence; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_cross_isolate.tsv", ag, "PEFR stage 2: recurrence across isolates", "pefr_evidence.py", "reads-only", "partly",
          "The share of each prediction's sketch found in predictions for isolates of other independence clusters; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_posterior.tsv", ag, "PEFR stage 2: probability of each explanation", "pefr_posterior.py", "reads-only", "partly",
          "The five probabilities for each prediction; the leading one is shown in Isolates without a reference. Not calibrated.", expected=False),
        S("benchmark.pefr_posterior_summary.tsv", ag, "PEFR stage 2: leading explanation and abstention", "pefr_posterior.py", "reads-only", "shown",
          "The leading explanation of each prediction, its margin over the next, its entropy and whether the evidence separates them (Isolates without a reference). Not calibrated.", expected=False),
        S("benchmark.pefr_calibration.tsv", ag, "PEFR stage 2: held-out calibration", "pefr_posterior.py", "reads-only", "partly",
          "Held-out Brier score, log loss, calibration error and selective accuracy against two baselines, or too_few_clusters; written only by the calibrate command.", expected=False),
        S("benchmark.pefr_weights.tsv", ag, "PEFR stage 2: learned family weights", "pefr_posterior.py", "reads-only", "partly",
          "The weights fitted by the calibrate command; never written into config.", expected=False),
        S("benchmark.pefr_posterior.provenance.json", ag, "PEFR stage 2: posterior provenance", "pefr_posterior.py", "reads-only", "partly",
          "The SHA-256 of the hypotheses and rules files and the statement that nothing is calibrated; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_exports.tsv", ag, "PEFR stage 4: exports", "pefr_export.py", "reads-only", "shown",
          "The equivalence-class JSON and Bandage CSV written for each isolate, with their SHA-256. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_decoy_fdr.tsv", ag, "PEFR stage 4: decoy fdr", "pefr_posterior.py", "reads-only", "partly",
          "Target-decoy reading of p(plasmid_single) on labelled predictions: decoys passing each threshold; written only by the decoy-fdr command. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_switches.tsv", ag, "PEFR stage 3: switches", "pefr_structure.py", "reads-only", "partly",
          "The repeat switches of the assembly graph and whether the reads pair them. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_walks.tsv", ag, "PEFR stage 3: walks", "pefr_structure.py", "reads-only", "partly",
          "Plasmid-candidate closed walks, locked or abstained, with the alternatives. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_bridges.tsv", ag, "PEFR stage 3: bridges", "pefr_structure.py", "reads-only", "partly",
          "Long-read bridges across a contig (empty without long reads). Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_hic.tsv", ag, "PEFR stage 3: hic", "pefr_structure.py", "reads-only", "partly",
          "Hi-C contacts between contigs (empty without Hi-C reads). Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_reconstruction.tsv", ag, "PEFR stage 3: reconstruction", "pefr_structure.py", "reads-only", "shown",
          "What the conditional reconstruction wrote and what it refused, with the reason. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_graph_identifiability.tsv", ag, "PEFR stage 3: graph identifiability", "pefr_structure.py", "reads-only", "partly",
          "The graph model's reading of whether short reads can settle the structure; the audit takes the most cautious of it and the sampler's. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_orthogonal_evidence.tsv", ag, "PEFR stage 3: orthogonal evidence", "pefr_structure.py", "reads-only", "partly",
          "Evidence rows from locked walks, long-read closed walks and Hi-C cohesion, in the audit's format. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_encoder_evidence.tsv", ag, "PEFR stage 3: encoder evidence", "pefr_encoder.py", "reads-only", "partly",
          "A prior-only evidence row per prediction from a composition model; blank unless a validated model is given. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_encoder_cv.tsv", ag, "PEFR stage 3: encoder cv", "pefr_encoder.py", "reads-only", "partly",
          "Held-out AUROC and window accuracy of the encoder by isolate; written only by the train command. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_orthogonal_check.tsv", ag, "PEFR real data: long-read bridges against a closed assembly", "pefr_orthogonal_check.py", "reads-only", "partly",
          "How many long-read bridges join contigs of one molecule of the closed assembly, and how many cross molecules. Written by `plasbench analysis pefr-orthogonal-check` for one isolate with a closed truth assembly; not by stage 6. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_panel.tsv", ag, "PEFR panel: audit on the synthetic panel", "pefr_panel.py", "reads-only", "partly",
          "The audit's states on a panel of known plasmids and decoys. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_panel_graph.tsv", ag, "PEFR panel: graph rows", "pefr_panel.py", "reads-only", "partly",
          "The graph model's reading on the panel. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_panel_orthogonal.tsv", ag, "PEFR panel: orthogonal evidence", "pefr_panel.py", "reads-only", "partly",
          "Long-read and Hi-C evidence rows on the panel. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_panel_perturbation.tsv", ag, "PEFR panel: perturbation arm", "pefr_panel.py", "reads-only", "partly",
          "The same predictions judged on 50, 20 and 10 percent of the reads. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_labels.tsv", ag, "PEFR panel: labels", "pefr_panel.py", "reads-only", "partly",
          "The known-target and decoy labels of the panel's predictions. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.pefr_calibration_real.tsv", ag, "PEFR stage 3: calibration real", "pefr_posterior.py", "reads-only", "partly",
          "Does the posterior's probability of plasmid_single rank predictions the way the scorer does, on real isolates; too_few_clusters until there are ten. Descriptive; listed in the Artifact explorer.", expected=False),
        S("benchmark.bin_scorecard.tsv", ag, "Per-bin biological check", "bin_scorecard.py", "reads-only", "shown",
          "One row per predicted plasmid bin of an isolate without a reference: replicons, mobility, partition genes, chromosomal markers, copy-number spread against the chromosome estimate, each with a status (ok, flag, fail, not measured) and a summary (Isolates without a reference). Descriptive and uncalibrated, never a score; scored isolates' bins are in the table only.", expected=False),
        S("benchmark.bin_checks.tsv", ag, "Per-bin biological check: every check as a row", "bin_scorecard.py", "reads-only", "shown",
          "The same checks in long form, with the reason, the evidence source and whether the tool uses that evidence; linked from the per-bin panel and drawn in the Bins view and listed in the Artifact explorer.", expected=False),
        S("benchmark.bin_scorecard_contigs.tsv", ag, "Per-bin biological check: per contig", "bin_scorecard.py", "all", "shown",
          "Depth, copy number, multi-mapped read share, repeat masking and marker hits of each contig of each bin, so a flag can be traced to its contig; drawn in the Bins view and listed in the Artifact explorer.", expected=False),
        S("benchmark.bin_features.tsv", ag, "Per-bin biological check: where each annotated feature lies", "bin_scorecard.py", "all", "shown",
          "The replicon, mobility, resistance, insertion-sequence and rRNA features of each bin with their positions, drawn as a map in the Bins detail panel (a circle only when the graph closes the bin).", expected=False),
        S("benchmark.bin_scorecard_validation.tsv", ag, "Per-bin biological check: how each rule behaves against the truth", "bin_scorecard_validation.py", "all", "shown",
          "Sensitivity, specificity and positive predictive value of each rule for merged plasmids and chromosomal content, by size band, with isolate-resampled intervals; drawn in the Bins view and listed in the Artifact explorer.", expected=False),
        S("benchmark.bin_scorecard_whatif.tsv", ag, "Per-bin biological check: what if the flagged bins were left out", "bin_scorecard_validation.py", "all", "shown",
          "Approximate precision and recall of each tool's bins with and without the bins the check flagged (review or suspect, and suspect only), per isolate and pooled; not the scorer's figure and no headline score changes; drawn in the Bins view and listed in the Artifact explorer.", expected=False),
        S("benchmark.bin_scorecard_calibration.tsv", ag, "Per-bin biological check: each threshold swept over the cohort's values", "bin_scorecard_calibrate.py", "all", "shown",
          "Sensitivity and specificity of each numeric threshold at every candidate value, with isolate-resampled intervals and Youden's J; a curve to read, not a setting; drawn in the Bins view and listed in the Artifact explorer.", expected=False),
        S("benchmark.bin_scorecard_calibration_proposal.tsv", ag, "Per-bin biological check: a proposal for each threshold", "bin_scorecard_calibrate.py", "all", "shown",
          "The current value and the value with the best J for each threshold, or why none is suggested (too few isolates or bins); a proposal only, the rules table is never changed; drawn in the Bins view and listed in the Artifact explorer.", expected=False),
        S("benchmark.bin_truth_outcomes.tsv", ag, "Per-bin biological check: the truth outcome of each bin", "bin_scorecard_validation.py", "all", "shown",
          "Whether each bin is clean, merged or contaminated according to the alignments to the reference; drawn in the Bins view and listed in the Artifact explorer.", expected=False),
        S("benchmark.bin_scorecard.provenance.json", ag, "Per-bin biological check: provenance", "bin_scorecard.py", "all", "shown",
          "The SHA-256 of the rules and replicon-compatibility tables and the statement that nothing is calibrated; drawn in the Bins view and listed in the Artifact explorer.", expected=False),
        S("benchmark.contig_manifest.tsv", ag, "Shared assembly: contigs, sequence hashes and graph identity", "consensus_evidence.py", "all", "partly",
          "One row per contig of the assembly every tool was run on: length, depth, a hash of its sequence, whether the assembly graph holds the same sequence (checked by hash, not by name) and whether it is under the length floor; listed in the Artifact explorer.", expected=False),
        S("benchmark.bin_overlap_edges.tsv", ag, "How each tool's bins overlap the other tools' bins", "consensus_evidence.py", "all", "partly",
          "For every pair of tools that group contigs into bins, the length-weighted overlap of each bin of one with each bin of the other, so bins are matched by content and not by name; listed in the Artifact explorer.", expected=False),
        S("benchmark.tool_diversity.tsv", ag, "Do two tools make different mistakes", "consensus_evidence.py", "all", "partly",
          "For each pair of tools, on contigs whose truth label is plasmid or chromosome: Yule's Q and Cohen's kappa of being right or wrong together, the share of plasmid bases only one tool found, and the recall of the union and precision of the intersection, pooled over isolates with an interval resampled over isolates; listed in the Artifact explorer. Descriptive, not a score.", expected=False),
        S("benchmark.consensus_contigs.tsv", ag, "Tiers: how well each plasmid contig is supported by independent evidence", "consensus_evidence.py", "all", "partly",
          "One row per contig that at least one tool called plasmid, in isolates where two or more independent evidence families could assess it: which families called it plasmid and which did not, depth against the chromosome, MOB-recon's replicon and relaxase hit, the tier (1 supported by independent families and a replicon, 2 uncertain, 3 conflict or likely chromosomal), the rule that decided it and the reason; listed in the Artifact explorer. Descriptive, not a score.", expected=False),
        S("benchmark.consensus_bins.tsv", ag, "Tiers: what looks merged or fragmented in each tool's bins", "consensus_evidence.py", "all", "partly",
          "One row per bin of each tool that groups contigs: size, mean depth, replicon types, how many of its contigs fall in each tier, its best-matching bin of another tool, and a diagnostic where one database bin spans several graph bins (database_over_merge when their depths differ, graph_fragmentation when they do not); a diagnostic only, nothing is split or merged; listed in the Artifact explorer.", expected=False),
        S("benchmark.derived_arm.tsv", ag, "Fused methods beside the tools they are built from", "derived_arm.py", "consensus", "shown",
          "Per fused (consensus) method and metric: its mean over the isolates it ran on, and the same isolates for each parent tool, for the best parent of each isolate (an oracle) and for the best trivial baseline, with wins, ties and losses; drawn in the Tool agreement and contig tiers section. Descriptive: no test, no rank, and the fused methods are in no ranking.", expected=False),
        S("benchmark.conflict_summary.json", ag, "Tool agreement: what was read and what was left out", "consensus_evidence.py", "consensus", "partly",
          "The tools and evidence families used per isolate, the tools left out and why (a tool that writes sequences, another assembly, a prediction that is not on the shared contigs, a mismatching graph), the thresholds and the hashes of the inputs; its counts are summarised in the Tool agreement and contig tiers section; the file is listed in the Artifact explorer.", expected=False),
        S("benchmark.posterior_graph_status.tsv", ag, "Posterior-graph track: what ran for each sample", "posterior_graph_run.py", "reads-only", "partly",
          "One row per sample and producer: written, scored, invalid, no_graph, no_depth, too_large or error, with the reason. Written only with RUN_POSTERIOR_GRAPH=1; listed in the Artifact explorer. Experimental.", expected=False),
        S("benchmark.posterior_switches.tsv", ag, "Switches the assembly graph leaves open", "posterior_graph_run.py", "reads-only", "shown",
          "Per switch, how undetermined its pairings are by the data alone and with the parsimony prior, and whether it abstains (Isolates without a reference). Written only with RUN_POSTERIOR_GRAPH=1. Descriptive, not a score.", expected=False),
        S("benchmark.posterior_graph.tsv", ag, "Posterior-graph scoring, per stratum", "posterior_graph_run.py", "reads-only", "shown",
          "Calibration, selective accuracy and the experimental abstention gates per tool, sample and stratum; written only where truth walks exist. Drawn in the reads-only section. Never ranked.", expected=False),
        S("benchmark.posterior_junctions.tsv", ag, "Posterior-graph scoring, per junction", "posterior_graph_run.py", "reads-only", "partly",
          "Every scored junction with its probability, truth, uncertainty and abstention, so any number can be re-derived. Listed in the Artifact explorer.", expected=False),
        S("benchmark.posterior_plasmids.tsv", ag, "Posterior-graph scoring, per truth plasmid", "posterior_graph_run.py", "reads-only", "partly",
          "Each truth plasmid as resolved, abstained, wrong or without switches. Listed in the Artifact explorer.", expected=False),
        S("benchmark.hidden_reference_validation.tsv", ag, "Hidden-reference validation of the reference-free evidence", "hidden_reference_validation.py", "reads-only", "shown",
          "Whether any reference-free metric tracks accuracy across tools, with the cohort status (Isolates without a reference). Written only with HIDDEN_REFERENCE_VALIDATION=on. Descriptive.", expected=False),
        S("benchmark.hidden_reference_validation.provenance.json", ag, "Hidden-reference validation: record", "hidden_reference_validation.py", "reads-only", "shown",
          "The design fixed beforehand, the cohort status and the validated metrics (Isolates without a reference).", expected=False),
        S("benchmark.repeat_content.tsv", ag, "Repeat content of the truth", "repeat_content.py", "learn-truthqc", "shown", "Table."),
        S("benchmark.truth_depth_anomalies.tsv", ag, "Depth anomalies of the truth", "truth_depth_anomalies.py", "learn-truthqc", "shown", "Table."),
        S("benchmark.tool_agreement.tsv", ag, "Tool-versus-tool dissimilarity", "bin_agreement.py", "learn-agreement", "shown", "Matrix."),
        S("assembly_candidates.tsv", ag, "Assembly candidates and the selection", "assembly_selection.py", "learn-assembly", "shown",
          "Per candidate assembly: contigs, N50, length, GC, read support, eligibility, and which was selected and why."),
        S("short_read_qc.tsv", ag, "Short-read QC metrics", "short_read_qc.py", "learn-readqc", "shown",
          "The QC panel (MultiQC-style): General statistics with inline bars, per-metric distributions with the threshold lines, a side panel per sample with each metric as a gauge "
          "against its threshold, and the earlier table under All values. Not measured in this run is said when the table is absent."),
        S("short_read_qc_status.tsv", ag, "Short-read QC decision", "short_read_qc.py", "learn-readqc", "shown",
          "PASS, WARN or REJECT per sample and the action taken: Decisions and reasons in the QC panel."),
        S("multiqc/multiqc_report.html", ag, "MultiQC report (optional companion)", "run_multiqc.py", "learn-readqc", "shown",
          "Linked from the QC panel as the Full MultiQC report (never embedded); written only when multiqc is installed and MULTIQC_REPORT is not off.", expected=False),
        S("multiqc/multiqc_run.json", ag, "MultiQC step status", "run_multiqc.py", "learn-readqc", "shown",
          "Whether the optional MultiQC step ran, its version and any failure; the QC panel's MultiQC note reads it.", expected=False),
        S("multiqc/multiqc_data/{any}", ag, "MultiQC data folder", "run_multiqc.py", "learn-readqc", "partly",
          "MultiQC's own parsed data, kept beside its report and listed in the Artifact explorer.", expected=False),
        S("short_read_qc.provenance.json", ag, "Marker: the QC tables are synthetic", "make_demo_readqc.py", "learn-readqc", "shown",
          "Written only by the offline demo's generator; the QC panel then carries a Synthetic note.", expected=False),
        S("{sample}/{tool}.multiplicity.tsv", pt, "Per-sample candidates per plasmid", "candidate_multiplicity.py", "learn-multiplicity", "partly",
          "Merged into benchmark.candidate_multiplicity.tsv, which the section shows."),
        S("{sample}/{tool}.multiplicity_candidates.tsv", pt, "Per-sample predicted records", "candidate_multiplicity.py", "learn-multiplicity", "partly",
          "Merged into benchmark.candidates.tsv, which the section shows."),
        S("{sample}/{tool}.multiplicity_intervals.tsv", pt, "Per-sample candidate intervals", "candidate_multiplicity.py", "learn-multiplicity", "partly",
          "Merged into benchmark.candidate_intervals.tsv, which the section drew as tracks."),
        S("benchmark.candidate_multiplicity.tsv", ag, "Candidates per plasmid", "candidate_multiplicity.py", "learn-multiplicity", "shown",
          "Per truth plasmid: candidates, best and combined coverage, redundancy, outcome."),
        S("benchmark.candidate_intervals.tsv", ag, "Where each candidate lies on each plasmid", "candidate_multiplicity.py", "learn-multiplicity",
          "shown", "Drawn as tracks of candidates against the reference plasmid."),
        S("benchmark.candidates.tsv", ag, "Every predicted record", "candidate_multiplicity.py", "learn-multiplicity", "shown",
          "Per candidate: relationship to the others, chimera partners, off-target and unmapped bases."),
        S("benchmark.plaseval_gate.tsv", ag, "Comparison with the original PlasEval program", "plaseval_gate.py", "learn-agreement", "shown",
          "Per isolate and tool: PlasBench's dissimilarity and best-match F1 against the original program's."),
        S("benchmark.plaseval_gate.json", ag, "PlasEval gate verdict", "plaseval_gate.py", "learn-agreement", "shown",
          "PASS, FAIL, PARTIAL, NOT_RUN or NO_DATA, with the tolerance, the original's commit and the counts."),
        S("benchmark.published_comparison.tsv", ag, "Comparison with published outcomes", "compare_published.py", "learn-published", "shown",
          "Per tool, metric and stratum: matched pairs, published mean, PlasBench mean, difference, correlation, agreement."),
        S("benchmark.published_comparison_pairs.tsv", ag, "Every matched published pair", "compare_published.py", "learn-published", "partly",
          "Each isolate or plasmid with the published value and PlasBench's; summarised in the comparison table."),
        S("benchmark.published_comparison.html", ag, "Published comparison, standalone page", "compare_published.py", "learn-published", "partly",
          "The same comparison as a stand-alone page beside the report; the report's section shows the tables."),
        S("benchmark.assembler_sensitivity.html", ag, "Assembler sensitivity, standalone page", "assembler_sensitivity.py", "learn-stability", "partly",
          "The same analysis as a stand-alone page beside the report; written only when ASSEMBLER_SENSITIVITY_RUNS is set."),
        S("benchmark.candidate_features.tsv", ag, "Candidate features (selection-model dataset)", "build_candidate_quality_dataset.py", "isolate-difficulty", "partly",
          "Truth-free features of each candidate, kept apart from the labels; the figure sections read the sample columns for their facets."),
        S("benchmark.candidate_labels.tsv", ag, "Candidate labels (selection-model dataset)", "build_candidate_quality_dataset.py", None, NS,
          "Truth-derived labels kept apart from the features for later selection-model research; today's recommendations do not use them.", "isolate-difficulty"),
        S("benchmark.candidate_dataset.card.json", ag, "Candidate dataset card", "build_candidate_quality_dataset.py", None, NS,
          "What the candidate dataset holds, how it was built and what it may not be used for.", "isolate-difficulty"),
        S("benchmark.published_comparison.json", ag, "Published-comparison verdict", "compare_published.py", "learn-published", "shown",
          "Per study and metric: the status, tool-order agreement, tools with no counterpart and the caveats."),
        S("benchmark.plsdb_novelty.tsv", ag, "PLSDB novelty per truth plasmid", "plsdb_novelty.py", "learn-novelty", "partly",
          "Best PLSDB record, coverage, identity and class (known, related, novel) for each truth plasmid; summarised by tool in the novelty table."),
        S("benchmark.plsdb_novelty_recovery.tsv", ag, "Recovery by PLSDB novelty", "plsdb_novelty.py", "learn-novelty", "shown",
          "Per tool and class: plasmids, studies, mean completeness, recovered share, and the gap to known with a study-clustered interval."),
        S("benchmark.plsdb_novelty.json", ag, "PLSDB novelty summary", "plsdb_novelty.py", "learn-novelty", "shown",
          "PLSDB file and provenance, thresholds, class counts and caveats."),
        S("benchmark.performance_drivers.tsv", ag, "Performance drivers", "performance_drivers.py", "learn-drivers", "shown",
          "Per tool and term: effect on per-plasmid recovery, 95% interval, status and the variance the driver explains."),
        S("benchmark.performance_drivers.json", ag, "Performance-drivers models", "performance_drivers.py", "learn-drivers", "shown",
          "Per tool: plasmids, studies, R2, the size effect, drivers left out and warnings; or why it was not estimable."),
        S("benchmark.recommender_eval.tsv", ag, "Recommender evaluation", "evaluate_recommender.py", "recommender-eval", "shown", "Profile selector and summary beside the 3D strategy scene; table in a detail tab."),
        S("benchmark.recommender_verdict.json", ag, "Recommender verdict", "evaluate_recommender.py", "recommender-eval", "shown", "Verdict text."),
        S("benchmark.recommender_arms.tsv", ag, "Recommender: three ways of choosing a tool", "evaluate_recommender.py", "recommender-eval", "shown",
          "Single best vs organism vs feature-conditioned, with calibration and abstention, in the detail tab."),
        S("benchmark.recommender_holdouts.tsv", ag, "Recommender: holdout designs", "evaluate_recommender.py", "recommender-eval", "shown",
          "Isolate, study, clonal-group, study-and-clonal and species holdouts, with verdicts, in the detail tab."),
        S("benchmark.recommender_knn.tsv", ag, "Recommender: nearest-neighbour detail", "evaluate_recommender.py", "recommender-eval", "partly",
          "Per-recommendation uncertainty and abstention feed the evidence panel; the detail table is not tabulated."),
        S("benchmark.recommender_sensitivity.tsv", ag, "Recommender: sensitivity to K, scaling and features", "evaluate_recommender.py", "recommender-eval", "partly",
          "Summarised in the evaluation verdict; the table is not tabulated."),
        S("benchmark.recommender_feature_correlation.tsv", ag, "Recommender: feature correlation", "evaluate_recommender.py", "recommender-eval", "partly",
          "Used for the correlated-feature warning; the table is not tabulated."),
        S("benchmark.recommender_regret.tsv", ag, "Recommender regret per isolate", "evaluate_recommender.py", "recommender-eval", "shown",
          "Each isolate is a column of bars in the 3D strategy scene (recommender, single best, oracle) with regret gaps; rows in the detail panel."),
        S("benchmark.warning_eval.tsv", ag, "Evaluation of the warnings", "evaluate_warnings.py", "recommender-eval", "shown", "Tab in the recommender detail panel (CSV export), table collapsed under the view."),
        S("benchmark.warnings.tsv", ag, "Warnings issued per isolate", "evaluate_warnings.py", "recommender-eval", "partly", "Counted in the warning evaluation."),
        S("benchmark.leave_taxon_out.tsv", ag, "Leave-taxon-out transfer", "leave_taxon_out.py", "ev-difficulty", "shown", "Table."),
        S("benchmark.accuracy.tsv", ag, "Nucleotide accuracy", "alignment_accuracy.py", "accuracy-dimension", "shown", "Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold."),
        S("benchmark.missing_regions.tsv", ag, "Missing regions", "alignment_accuracy.py", "accuracy-dimension", "shown", "Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold."),
        S("benchmark.feature_preservation.tsv", ag, "Feature preservation", "feature_preservation.py", "feature-preservation", "shown", "Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold."),
        S("benchmark.ngoc.tsv", ag, "Gene order conservation", "feature_preservation.py", "feature-preservation", "shown", "Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold."),
        S("benchmark.bin_quality.tsv", ag, "Bin quality tiers", "bin_quality.py", "bin-quality", "shown", "Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold."),
        S("benchmark.performance.tsv", ag, "Computational performance", "performance_summary.py", "performance", "shown", "Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold."),
        S("benchmark.power.tsv", ag, "Statistical power", "power_analysis.py", "power", "shown", "Table."),
        S("benchmark.scenarios.tsv", ag, "Scenario tags", "scenario_tags.py", "scenarios", "partly", "Used to group the scenario table."),
        S("benchmark.scenario_performance.tsv", ag, "Performance by scenario", "scenario_tags.py", "scenarios", "shown", "Table."),
        S("benchmark.composite.tsv", ag, "Five-dimension composite", "composite_score.py", "composite", "shown", "Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold."),
        S("benchmark.composite_sensitivity.tsv", ag, "Composite weight sensitivity", "composite_score.py", "composite", "shown", "Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold."),
        S("benchmark.reproducibility_tools.tsv", ag, "Reproducibility across runs", "compare_runs.py", "reproducibility", "shown", "Table."),
        S("benchmark.stats_validation_by_studies.tsv", ag, "Statistical validation by number of studies", "simulate_validation.py", "stats-validation", "shown", "Table."),
        S("benchmark.stats_validation.tsv", ag, "Statistical validation by simulation", "simulate_validation.py", "stats-validation", "shown", "Table."),
        S("benchmark.accuracy.masked.tsv", ag, "Accuracy with low-confidence truth masked", "mask_accuracy.py", "accuracy-dimension", "partly", "Quoted beside the accuracy table."),
        S("benchmark.scoring_spec.md", ag, "Scoring specification (text)", "report_scoring_spec.py", "files", "shown",
          "Linked from the Run files panel."),
    ]
    return rows


def _column_entries():
    S = _entry
    scores = {
        "Identity": ("shown", "scores", "Sample, tool and track label every row."),
        "Core": ("shown", "scores", "Base counts, precision, recall and F1 are columns of the score table."),
        "Recovery": ("partly", "scores", "Recall, AMR and circular recovery are shown; the counts behind them are in the download only."),
        "Graded recovery": ("partly", "graded-tiers", "Mean recall at 50 and 90 percent and the outcome totals are shown; per-row counts are not."),
        "Confusion and abstention": ("partly", "scoring-additions", "MCC, F2, F0.5 and abstention are shown as means; per-row values are in the download."),
        "Bins": ("partly", "bin-diagnostics", "Bin F1, splits and merges are shown; the other bin columns are in the download."),
        "Contig layer": ("partly", "contig-layer", "Contig F1 and MCC are shown; the contig counts are in the download."),
        "Agreement": ("partly", "learn-agreement", "Best-match F1 and dissimilarity are shown as means; the cost components are in the download."),
        "Calibration": ("partly", "baselines-calibration", "PR-AUC, Brier score and calibration error are shown for tools that give probabilities."),
        "Diagnostics": ("partly", "scores", "Unmapped and ambiguous predicted bases are shown; alignment counts are in the download."),
    }
    board = {
        "Rank and basis": ("shown", "leaderboard", "Rank, basis and significance are columns of the leaderboard."),
        "Predicted-sequence burden": ("shown", "robustness-main", "Unmapped, off-truth and multi-mapped shares and the precision gap, in Ranking confidence."),
        "Run counts": ("partly", "leaderboard", "Completed and failed runs are shown; the failure sub-counts are in the download."),
        "Base-level accuracy": ("shown", "leaderboard", "Mean and interval columns of the leaderboard, as a comparison table (per-isolate values in its side panel) with the plain table folded."),
        "Plasmid recovery": ("shown", "leaderboard", "Recall, circular and perfect recovery and CPRR are in the leaderboard and graded-tiers comparison tables (the plain tables are folded under them)."),
        "Bins": ("partly", "bin-diagnostics", "Mean bin F1 and clustering agreement are shown; the counts are in the download."),
        "Contig layer": ("shown", "contig-layer", "Compared with the reference layer."),
        "Calibration": ("partly", "baselines-calibration", "Shown for tools that give probabilities."),
        "Database leakage": ("shown", "database-membership", "Recovery inside and outside the tool database."),
        "Zero-plasmid isolates": ("shown", "zero-plasmid", "The negative-control section."),
    }
    out = []
    for name in SCORE_COLUMN_GROUPS:
        status, section, reason = scores[name]
        status, section = "shown", "scores"
        reason = reason.rstrip(".") + "; every column is in the column-group table under All scores."
        out.append(S(f"scores.tsv::{name}", "column", f"scores.tsv columns: {name}", "score_plasmids.py and the merge scripts",
                     section, status, reason))
    for name in LEADERBOARD_COLUMN_GROUPS:
        status, section, reason = board[name]
        reason = reason.rstrip(".") + "; every column is under More columns of the leaderboard."
        status = "shown"
        out.append(S(f"benchmark.leaderboard.tsv::{name}", "column", f"Leaderboard columns: {name}", "aggregate_results.py",
                     section, status, reason))
    return out


SURFACES = _file_entries() + _column_entries()


# ------------------------------------------------------------------------------------------------ matching
_TOKENS = {"{sample}": "[^/]+", "{sample2}": "[^/]+", "{tool}": "[^/.]+", "{track}": "[a-z_]+", "{any}": ".+"}


def _regex(pattern):
    out, i = "", 0
    while i < len(pattern):
        if pattern[i] == "{":
            end = pattern.index("}", i)
            out += _TOKENS[pattern[i:end + 1]]
            i = end + 1
        else:
            out += re.escape(pattern[i])
            i += 1
    return re.compile("^" + out + "$")


_COMPILED = [(e, _regex(e["pattern"])) for e in SURFACES if "::" not in e["pattern"]]
# Specific before generic: a pattern with fewer wildcards wins, then the longer literal text.
_COMPILED.sort(key=lambda pair: (pair[0]["pattern"].count("{"), -len(pair[0]["pattern"])))


def classify_file(relative_path):
    """The registry entry for a path relative to the results (or data) directory, or None."""
    path = str(relative_path).replace("\\", "/").lstrip("./")
    for entry, regex in _COMPILED:
        if regex.match(path):
            return entry
    return None


def _walk(directory):
    if not directory or not os.path.isdir(directory):
        return []
    found = []
    for root, _, files in os.walk(directory):
        for name in files:
            found.append(os.path.relpath(os.path.join(root, name), directory).replace(os.sep, "/"))
    return sorted(found)


def scan(results_dir, data_dir=None):
    """Classify every file under results_dir (and data_dir when different).

    registered        [{pattern, count, paths}] one per registry entry with at least one file
    unregistered      files no entry matches (a new output nobody registered)
    missing_expected  patterns of `expected` entries with no file (a run that did not finish, or a stale registry)
    """
    paths = _walk(results_dir)
    if data_dir and os.path.abspath(data_dir) != os.path.abspath(results_dir or ""):
        paths += [p for p in _walk(data_dir) if p not in set(paths)]
    hits, unregistered = {}, []
    for rel in paths:
        entry = classify_file(rel)
        if entry is None:
            unregistered.append(rel)
        else:
            hits.setdefault(entry["pattern"], []).append(rel)
    registered = [{"pattern": e["pattern"], "count": len(hits[e["pattern"]]), "paths": hits[e["pattern"]]}
                  for e in SURFACES if e["pattern"] in hits]
    missing = [e["pattern"] for e in SURFACES if e["expected"] and e["pattern"] not in hits]
    return {"registered": registered, "unregistered": unregistered, "missing_expected": missing}


def unregistered_columns(header, groups):
    """Columns of `header` that belong to no group of `groups` (a name -> [columns] mapping)."""
    known = {c for cols in groups.values() for c in cols}
    return [c for c in header if c not in known]


def _read_header(path):
    if not path or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return handle.readline().rstrip("\n").split("\t")


# ------------------------------------------------------------------------------------------------ inventory
def _present(entry, counts, headers):
    """(present: bool, text) for one registry entry in this run."""
    if entry["level"] == "column":
        fname, group = entry["pattern"].split("::")
        header = headers.get(fname)
        groups = SCORE_COLUMN_GROUPS if fname == "scores.tsv" else LEADERBOARD_COLUMN_GROUPS
        if header is None:
            return False, "not in this run"
        n = sum(1 for c in groups[group] if c in header)
        return (n > 0), (f"{n} of {len(groups[group])} columns" if n else "not in this run")
    n = counts.get(entry["pattern"], 0)
    return (n > 0), (f"{n} file" + ("" if n == 1 else "s") if n else "not in this run")


def inventory_section(results_dir, data_dir=None, known_section_ids=()):
    known = set(known_section_ids or ())
    result = scan(results_dir, data_dir)
    counts = {r["pattern"]: r["count"] for r in result["registered"]}
    headers = {"scores.tsv": _read_header(os.path.join(results_dir, "scores.tsv")) if results_dir else None,
               "benchmark.leaderboard.tsv": _read_header(os.path.join(results_dir, "benchmark.leaderboard.tsv")) if results_dir else None}
    rows = []
    for e in SURFACES:
        present, text = _present(e, counts, headers)
        present_cell = rc.Raw(f"<span class='di-present'>{rc.esc(text)}</span>" if present
                              else f"<span class='rpt-missing'>{rc.esc(text)}</span>")
        target = e["section"] if e["section"] in known and e["status"] != "not_surfaced" else None
        if target:
            where = rc.Raw(f"<a href='#{rc.esc(target)}'>{rc.esc(target)}</a>")
        elif e["status"] == "not_surfaced":
            where = rc.Raw(f"<span class='rpt-missing'>planned: {rc.esc(e['planned_section'])}</span>")
        else:
            where = rc.missing("no section shows it", "none")
        reason = e["reason"]
        if e["status"] == "not_surfaced":
            reason = "Not shown yet: " + reason
        rows.append([rc.Raw(f"<code>{rc.esc(e['pattern'])}</code> {rc.esc(e['label'])}"), e["level"].replace("_", " "), present_cell,
                     e["producer"], STATUS_LABEL[e["status"]], where, reason])
    n_not = sum(1 for e in SURFACES if e["status"] == "not_surfaced")
    n_partly = sum(1 for e in SURFACES if e["status"] == "partly")
    lead = (f"Every output the pipeline writes, and where this report shows it. <strong>{len(SURFACES) - n_not - n_partly}</strong> "
            f"groups are shown, <strong>{n_partly}</strong> only in summary and <strong>{n_not}</strong> not yet. "
            "A group marked <em>not in this run</em> was not written this time (the step was off, skipped or failed).")
    body = str(rc.panel(["Output group", "Level", "In this run", "Written by", "Status", "Shown in", "Why"], rows, sortable=True))
    extra = ""
    if result["unregistered"]:
        items = "".join(f"<li><code>{rc.esc(p)}</code></li>" for p in result["unregistered"][:50])
        extra = (f"<div class='insight caution'><p><strong>{len(result['unregistered'])} files in this run are not in the registry</strong> "
                 f"(a newer output than this report knows):</p><ul>{items}</ul></div>")
    if result["missing_expected"]:
        extra += ("<div class='insight caution'><p><strong>Expected but absent:</strong> "
                  + ", ".join(f"<code>{rc.esc(p)}</code>" for p in result["missing_expected"]) + ".</p></div>")
    return rc.section(SECTION_ID, "Appendix: Data in this report", lead, body + extra)


_FILE_ITEM = re.compile(r"(<li class='file'><a href='([^']*)' download>[^<]*</a><span>[^<]*</span>)(</li>)")
FILE_STYLE = ("<style id='rpt-filedesc-style'>.file-tree .file .file-desc{display:block;margin:1px 0 4px 0;color:#4a5a50;font:12px Arial,sans-serif}"
              ".file-tree .file .file-desc a{font-weight:600}</style>")


def describe_files(page, known_section_ids=None):
    """Put a description under every file of the Artifact explorer: what the file is, which step wrote it and which section shows it.

    This replaces the separate "Data in this report" table (176 rows listing the same files again): the explorer is the one file list, and the registry
    that table was built from now describes each file where it is listed. A file the registry does not know keeps its name and size only.
    """
    import report_aliases
    ids = (set(re.findall(r"<section id='([^']+)'", page)) | set(report_aliases.LEGACY_IDS)) if known_section_ids is None else set(known_section_ids)

    def one(m):
        from urllib.parse import unquote
        entry = classify_file(unquote(m.group(2)))
        if not entry:
            return m.group(0)
        section = entry.get("section")
        where = (f" · shown in <a href='#{rc.esc(section)}'>{rc.esc(section.replace('-', ' '))}</a>" if section and section in ids
                 else " · listed here only" if entry.get("status") in ("not_surfaced", "partly") else "")
        return (m.group(1) + f"<span class='file-desc'>{rc.esc(entry['label'])} (written by {rc.esc(entry['producer'])}){where}</span>" + m.group(3))
    out = _FILE_ITEM.sub(one, page)
    if out != page and "id='rpt-filedesc-style'" not in out and "</head>" in out:
        h = out.index("</head>")
        out = out[:h] + FILE_STYLE + out[h:]
    return out


def invalid_output_banner(results_dir):
    """A banner naming the result tables that hold impossible values (benchmark.output_validation.tsv), or "" when there are none.

    Stage 6 stops on such a table by default (PLASBENCH_FAIL_ON_INVALID_OUTPUT=1); the banner is what a reader sees when that override let the run continue.
    """
    path = os.path.join(results_dir or "", "benchmark.output_validation.tsv")
    if not results_dir or not os.path.isfile(path):
        return ""
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle, delimiter="	"))
    except (OSError, csv.Error, UnicodeDecodeError):
        return ""
    errors = [r for r in rows if (r.get("severity") or "").strip() == "error"]
    if not errors:
        return ""
    tables = {}
    for r in errors:
        tables.setdefault((r.get("table") or "unknown table").strip(), []).append(r)
    items = "".join(f"<li><code>{rc.esc(t)}</code>: {len(v)} impossible value(s), for example {rc.esc((v[0].get('check') or '') + ': ' + (v[0].get('detail') or ''))}</li>"
                    for t, v in sorted(tables.items()))
    return ("<div class='insight caution' id='invalid-output-banner' role='alert' style='border:2px solid #b3261e;padding:8px 12px;margin:8px 0'>"
            f"<p><strong>Do not use the numbers in this report: {len(tables)} result file(s) hold values that cannot be right.</strong> "
            "Stage 6 was allowed to continue (PLASBENCH_FAIL_ON_INVALID_OUTPUT=0). See <code>benchmark.output_validation.tsv</code>.</p>"
            f"<ul>{items}</ul></div>")


def inject(page, results_dir, data_dir=None, known_section_ids=None):
    """Describe the files of the Artifact explorer, and put the invalid-output banner at the top when the validator found errors.
    The separate "Data in this report" appendix section is no longer added (inventory_section still builds it)."""
    out = describe_files(page, known_section_ids)
    banner = invalid_output_banner(results_dir)
    if banner and "id='invalid-output-banner'" not in out:
        m = re.search(r"<body[^>]*>", out)
        if m:
            out = out[:m.end()] + banner + out[m.end():]
    return out
