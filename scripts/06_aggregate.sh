#!/usr/bin/env bash
# Stage 6 — aggregate per-sample scores into a per-tool leaderboard (TSV + MD).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/lib.sh"
need python3

SCORES="$RESULTS_DIR/scores.tsv"
mkdir -p "$RESULTS_DIR"
stage_timing_begin 6

# How long each Python script of this stage took (whole seconds), so the cost of the analyses is measured rather than guessed: scripts/stage6_timing.sh.
source "$HERE/stage6_timing.sh"
# A run made only of reads-only isolates has nothing to benchmark: say so and stop successfully, rather than report stage 5 as failed.
if [[ ! -s "$SCORES" && -s "$RESULTS_DIR/tool_status.tsv" ]]; then
    every_reads_only=1
    while IFS=$'\t' read -r -u 3 sample _ _; do
        [[ -z "${sample:-}" ]] && continue
        [[ ! -s "$DATA_DIR/$sample/reference.fna" ]] && reads_only_row "$sample" || { every_reads_only=0; break; }
    done 3< <(read_samples "$SAMPLE_SHEET")
    if [[ "$every_reads_only" -eq 1 ]]; then
        log "Every isolate in the sheet is reads-only (no reference provided): nothing is scored, so there is no leaderboard or report."
        log "The reconstructed plasmids are in $RESULTS_DIR/<isolate>/pred_<tool>.plasmid.fasta; tool runs are in $RESULTS_DIR/tool_status.tsv."
        # What can still be observed without a reference (descriptive, never a score): benchmark.reference_free_evidence.tsv.
        python3 "$HERE/../python/reference_free_evidence.py" --scores "$SCORES" --tool-status "$RESULTS_DIR/tool_status.tsv" --sample-sheet "$SAMPLE_SHEET" \
            --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark" \
            || warn "reference-free evidence was not written; the reconstructions are unaffected"
        exit 0
    fi
fi
if [[ ! -s "$SCORES" ]]; then
    # Name the stage that is actually missing: a run in which no tool produced a prediction has nothing for stage 5 to score (AU-035).
    if [[ ! -s "$RESULTS_DIR/tool_status.tsv" ]]; then
        die "no scores found at $SCORES and no tool status at $RESULTS_DIR/tool_status.tsv: stage 4 (run tools) has not run for this results folder; run 04_run_tools.sh, then 05_score.sh"
    elif ! awk -F'\t' 'NR > 1 && ($3 == "completed" || $3 == "reused") { f = 1 } END { exit !f }' "$RESULTS_DIR/tool_status.tsv"; then
        die "no scores found at $SCORES because no tool run completed in stage 4 (see $RESULTS_DIR/tool_status.tsv and the tool logs in ${LOG_DIR:-logs}); there is nothing for stage 5 to score"
    fi
    die "no scores found at $SCORES although tools completed in stage 4; stage 5 (score) did not produce them: run 05_score.sh (see $RESULTS_DIR/score_failures.tsv)"
fi
# Runs on reads-only isolates say nothing about accuracy, so every statistic of the scored cohort reads this view of tool_status.tsv without them
# (python/scored_tool_status.py). The full table stays as the record of what ran.
SCORED_STATUS="$RESULTS_DIR/tool_status.tsv"     # a results folder without one (an older or hand-made one) has nothing to separate
if [[ -f "$SCORED_STATUS" ]]; then
    SCORED_STATUS="$RESULTS_DIR/.tool_status.scored.tsv"
    python3 "$HERE/../python/scored_tool_status.py" --tool-status "$RESULTS_DIR/tool_status.tsv" \
        --sample-sheet "$SAMPLE_SHEET" --scores "$SCORES" --out "$SCORED_STATUS" \
        || die "could not separate reads-only runs from $RESULTS_DIR/tool_status.tsv"
fi

# Optional structural evidence is accepted only after record, provenance, and
# closure-support validation. Invalid evidence remains on disk for audit but is
# excluded from selection reports.
while IFS= read -r -d '' evidence; do
    pred="${evidence%.evidence.tsv}.plasmid.fasta"
    validation="${evidence%.evidence.tsv}.structural_evidence.validation.json"
    if ! python3 "$HERE/../python/validate_structural_evidence.py" --evidence "$evidence" --pred-fasta "$pred" --out "$validation"; then
        warn "structural evidence rejected: $evidence (selection reports will not use it)"
    fi
done < <(find "$RESULTS_DIR" -type f -name 'pred_*.evidence.tsv' -print0)
# Correlated-sample detection lives in aggregate_results.py, which reads the
# score rows themselves rather than looking for a file beside the sample sheet.
# Reference-database overlap screen: which truth genomes may already be in
# each tool's own database/training data (date-based; see
# python/flag_database_overlap.py). Advisory unless EXCLUDE_DATABASE_OVERLAP=1.
OVERLAP_ARGS=()
DB_REGISTRY="$PROJECT_ROOT/config/tool_database_releases.tsv"
if [[ -s "$DB_REGISTRY" ]]; then
    if python3 "$HERE/../python/flag_database_overlap.py" \
            --sample-sheet "$SAMPLE_SHEET" --registry "$DB_REGISTRY" --scores "$SCORES" \
            --data-dir "$DATA_DIR" --out "$RESULTS_DIR/benchmark.database_overlap.tsv" \
            --policy "${LEAKAGE_CUTOFF_POLICY:-per_tool}" --cutoff-date "${LEAKAGE_CUTOFF_DATE:-}" \
            --date-basis "${LEAKAGE_DATE_BASIS:-earliest_public}"; then
        OVERLAP_ARGS=(--database-overlap "$RESULTS_DIR/benchmark.database_overlap.tsv")
        [[ "${EXCLUDE_DATABASE_OVERLAP:-0}" == "1" ]] && OVERLAP_ARGS+=(--exclude-database-overlap)
    else
        warn "database-overlap screen failed; leaderboard written without it"
    fi
fi

# Headline design inputs (python/headline_design.py): how each truth was built
# (reference tiers; long-read-first vs short-read-first; same-read polishing)
# and which isolates are clonal. Each is optional; without the provenance table no sample can be shown to meet the reference requirement, so the PRIMARY
# analysis is reported as unavailable and every ranking is provisional (ALLOW_PRIMARY_FALLBACK=1 keeps the numbers as the headline, with the warning).
DESIGN_ARGS=(--capabilities "$PROJECT_ROOT/config/tool_capabilities.tsv"
             --headline-max-tier "${HEADLINE_MAX_REFERENCE_TIER:-2}"
             --headline-independence "${HEADLINE_INDEPENDENCE:-independent}"
             --headline-reference-independence "${HEADLINE_REFERENCE_INDEPENDENCE:-independent}"
             --headline-min-clusters "${HEADLINE_MIN_CLUSTERS:-5}"
             --min-species-clusters "${MIN_SPECIES_CLUSTERS:-20}")
if [ "${ALLOW_PRIMARY_FALLBACK:-0}" = "1" ]; then DESIGN_ARGS+=(--allow-primary-fallback); fi
if python3 "$HERE/../python/truth_provenance.py" --sample-sheet "$SAMPLE_SHEET" --data-dir "$DATA_DIR" \
        --out "$RESULTS_DIR/benchmark.truth_provenance.tsv"; then
    DESIGN_ARGS+=(--truth-provenance "$RESULTS_DIR/benchmark.truth_provenance.tsv")
else
    warn "truth provenance failed; the primary analysis is unavailable and every ranking is provisional"
fi
if python3 "$HERE/../python/clonal_groups.py" --sample-sheet "$SAMPLE_SHEET" --data-dir "$DATA_DIR" \
        --max-distance "${CLONAL_MASH_DISTANCE:-0.0005}" --threads "$THREADS" \
        --out "$RESULTS_DIR/benchmark.clonal_groups.tsv"; then
    DESIGN_ARGS+=(--clonal-groups "$RESULTS_DIR/benchmark.clonal_groups.tsv")
else
    warn "clonal grouping failed; clusters use BioProject/study only"
fi

# Every truth replicon's label under the three labelling schemes (python/label_schemes.py;
# stage 2 writes <sample>/label_schemes.tsv). The headline is scored on
# TRUTH_LABEL_SCHEME (ncbi, pre-registered); the others are re-ranked by
# rank_sensitivity.py below.
python3 "$HERE/../python/label_schemes.py" collect --data-dir "$DATA_DIR" \
    --primary "${TRUTH_LABEL_SCHEME:-ncbi}" \
    --out "$RESULTS_DIR/benchmark.label_schemes.tsv" \
    --summary-out "$RESULTS_DIR/benchmark.label_scheme_summary.tsv" \
    || warn "label-scheme collection failed; the report shows no scheme table"

# Contig layer cross-check (python/contig_crosscheck.py compare): the minimap2-based
# contig scores against an independent alignment-free scorer, per sample and tool.
if [[ "${RUN_CONTIG_CROSSCHECK:-1}" == "1" ]]; then
    python3 "$HERE/../python/contig_crosscheck.py" compare --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" \
        --out "$RESULTS_DIR/benchmark.contig_crosscheck.tsv" \
        || warn "contig cross-check failed; the report shows no cross-check table"
fi

# AMR placement by gene class (python/score_amr_placement.py collect): one row per
# tool and gene class (carbapenemase / ESBL / colistin / ... / all).
if [[ "${RUN_AMR_PLACEMENT:-1}" -eq 1 ]]; then
    python3 "$HERE/../python/score_amr_placement.py" collect --results-dir "$RESULTS_DIR" \
        --truth-provenance "$RESULTS_DIR/benchmark.truth_provenance.tsv" \
        --out "$RESULTS_DIR/benchmark.amr_placement.tsv" \
        || warn "AMR placement collection failed; the report shows no AMR placement table"
fi

# Sequence-level leakage check (python/database_containment.py): is each truth
# plasmid already inside a tool's own database? The installed MOB-suite
# database is found automatically; add others via TOOL_DATABASE_FASTAS
# ("tool1,tool2=/path.fasta;tool3=/other.fasta"). Advisory: never re-ranks.
if [[ "${RUN_DATABASE_CONTAINMENT:-1}" == "1" ]] && command -v minimap2 >/dev/null 2>&1; then
    CONTAINMENT_DBS=()
    # The database of the MOB-suite that actually runs (follows the wrapper; scripts/lib.sh).
    MOB_DB_DIR="$(mobsuite_db_dir)"
    MOB_DB_FASTA="${MOB_DB_DIR:+$MOB_DB_DIR/ncbi_plasmid_full_seqs.fas}"
    [[ -s "$MOB_DB_FASTA" ]] && CONTAINMENT_DBS+=(--database "mob_recon,flye_mob_recon,trycycler_mob_recon,gplas2_mob=$MOB_DB_FASTA")
    IFS=';' read -r -a EXTRA_DBS <<< "${TOOL_DATABASE_FASTAS:-}"
    for spec in "${EXTRA_DBS[@]}"; do
        [[ -n "$spec" ]] && CONTAINMENT_DBS+=(--database "$spec")
    done
    if [[ "${#CONTAINMENT_DBS[@]}" -gt 0 ]]; then
        mapfile -t CONTAINMENT_SAMPLES < <(read_samples "$SAMPLE_SHEET" | cut -f1)
        if python3 "$HERE/../python/database_containment.py" --data-dir "$DATA_DIR" \
                --samples "${CONTAINMENT_SAMPLES[@]}" "${CONTAINMENT_DBS[@]}" \
                --min-coverage "${DATABASE_CONTAINMENT_MIN_COVERAGE:-0.95}" \
                --min-identity "${DATABASE_CONTAINMENT_MIN_IDENTITY:-0.99}" --threads "$THREADS" \
                --out "$RESULTS_DIR/benchmark.database_containment.tsv"; then
            DESIGN_ARGS+=(--database-containment "$RESULTS_DIR/benchmark.database_containment.tsv")
        else
            warn "database containment check failed; recovery is not split by database membership"
        fi
    fi
fi

python3 "$HERE/../python/aggregate_results.py" \
    --scores "$SCORES" \
    --tool-status "$SCORED_STATUS" \
    --sample-sheet "$SAMPLE_SHEET" \
    "${OVERLAP_ARGS[@]}" \
    "${DESIGN_ARGS[@]}" \
    --out-prefix "$RESULTS_DIR/benchmark"

# -------- advisory analyses, run as a bounded parallel group --------
# Everything from here to the cohort QC flags is advisory: each step reads the
# score rows, results and data, writes its own benchmark.*.tsv, never alters
# scores.tsv or a rank, and only warns on failure. Nothing below reads another
# step's output before `wait`, so the steps run concurrently, at most
# STAGE6_PARALLEL_JOBS at a time (config/config.sh; 1 restores the serial order).
# They used to run one after another: in the audit, stage 6 wall time was the
# sum of ~35 sequential Python processes (docs/PERFORMANCE_AUDIT.md).
STAGE6_JOBS="${STAGE6_PARALLEL_JOBS:-4}"
advisory_job() {
    job_slot_wait "$STAGE6_JOBS"
    "$@" &
}

# Descriptive recovery-by-replicon/MOB breakdown (python/stratify_recovery.py),
# with CPRR per stratum (size, replicon, MOB, AMR carriage).
job_stratify_recovery() {
    local args=()
    [[ -s "$RESULTS_DIR/benchmark.truth_provenance.tsv" ]] && \
        args=(--truth-provenance "$RESULTS_DIR/benchmark.truth_provenance.tsv")
    python3 "$HERE/../python/stratify_recovery.py" \
        --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" "${args[@]}" --sample-sheet "$SAMPLE_SHEET" \
        --out "$RESULTS_DIR/benchmark.recovery_by_replicon.tsv" \
        || warn "recovery-by-replicon breakdown failed; leaderboard is unaffected"
}

# What insertion sequences the truth plasmids carry (python/is_content.py): descriptive, and only when an IS caller ran.
job_is_content() {
    python3 "$HERE/../python/is_content.py" \
        --data-dir "$DATA_DIR" --samples "$SAMPLE_SHEET" --scores "$SCORES" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "insertion sequence content table failed; scores are unaffected"
}

# What each tool keeps of the insertion sequences and mobile elements of the reference plasmids (python/is_retention.py, is_context.py):
# read from the stage 5 alignments, descriptive, and only when there are IS calls or curated elements.
job_is_retention() {
    python3 "$HERE/../python/is_truth.py" \
        --data-dir "$DATA_DIR" --samples "$SAMPLE_SHEET" --scores "$SCORES" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "mobile element reference catalogue failed; scores are unaffected"
    python3 "$HERE/../python/is_retention.py" \
        --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --samples "$SAMPLE_SHEET" --scores "$SCORES" \
        --tool-status "$SCORED_STATUS" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "insertion sequence retention tables failed; scores are unaffected"
    python3 "$HERE/../python/is_context.py" \
        --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --samples "$SAMPLE_SHEET" --scores "$SCORES" \
        --tool-status "$SCORED_STATUS" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "mobile element context tables failed; scores are unaffected"
    # Is this cohort enough for the evaluation above (python/is_census.py)? Reads only the stage 2 annotation and the sheet. The isolates of the
    # registered study are refused there unless the protocol declares the look; the job then reports that and writes nothing.
    python3 "$HERE/../python/is_census.py" --samples "$SAMPLE_SHEET" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark.is_census" \
        || warn "insertion sequence census not written (the sheet holds isolates of the registered study, or no annotation exists); scores are unaffected"
}

# Repeat-aware view of the same reference plasmids (python/repeat_aware.py, docs/REPEAT_AWARE_DESIGN.md): identical copies kept apart, collapse told from ambiguity.
# Descriptive and written to new tables only; it reads the stage 5 alignments and changes no score or ranking.
job_repeat_aware() {
    python3 "$HERE/../python/repeat_aware.py" all \
        --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --samples "$SAMPLE_SHEET" --scores "$SCORES" \
        --tool-status "$SCORED_STATUS" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "repeat-aware tables failed; scores are unaffected"
}

# Truth-label screen (python/audit_truth_labels.py): does each PLASMID/CHROMOSOME
# label agree with replicon/MOB evidence? Never edits truth or scores.
job_audit_truth_labels() {
    python3 "$HERE/../python/audit_truth_labels.py" \
        --data-dir "$DATA_DIR" --out "$RESULTS_DIR/benchmark.truth_label_audit.tsv" \
        || warn "truth-label audit failed; scores are unaffected"
    # Which tools share a database with the evidence that labelled the truth (a name-level screen; config/truth_marker_databases.tsv).
    python3 "$HERE/../python/truth_marker_overlap.py" --out "$RESULTS_DIR/benchmark.truth_marker_overlap.tsv" \
        || warn "truth-marker overlap failed; scores are unaffected"
}

# The headline with and without the evidence-based truth exclusion (python/truth_exclusion_sensitivity.py): reads the rank-robustness,
# truth-marker-overlap and label-scheme tables, so it runs after the jobs above have finished (see the second wait below).
# Descriptive only. RUN_TRUTH_EXCLUSION_SENSITIVITY=0 skips it.
job_truth_exclusion_sensitivity() {
    python3 "$HERE/../python/truth_exclusion_sensitivity.py" --rank-robustness "$RESULTS_DIR/benchmark.rank_robustness.tsv" \
        --truth-marker-overlap "$RESULTS_DIR/benchmark.truth_marker_overlap.tsv" --label-schemes "$RESULTS_DIR/benchmark.label_schemes.tsv" \
        --label-scheme "${TRUTH_LABEL_SCHEME:-ncbi}" --out "$RESULTS_DIR/benchmark.truth_exclusion_sensitivity.tsv" \
        --rescore-reconstruction "$RESULTS_DIR" --data-dir "$DATA_DIR" \
        || warn "truth-exclusion sensitivity was not written (needs rank_robustness with a scheme:evidence variant); scores are unaffected"
}

# Assembly adequacy (was the short-read assembly good enough to blame a tool?), plasmid
# copy-number concordance, truth repeat content and truth depth anomalies, and tool-vs-tool
# bin agreement (PlasEval-style dissimilarity). A table that cannot be produced is absent
# and the report says "Not run".
job_assembly_adequacy() {
    python3 "$HERE/../python/assembly_adequacy.py" merge --data-dir "$DATA_DIR" --out "$RESULTS_DIR/benchmark.assembly_adequacy.tsv" \
        --min-adequacy "$MIN_ASSEMBLY_ADEQUACY" || warn "assembly-adequacy table failed; the leaderboard is unaffected"
}
job_copy_number() {
    python3 "$HERE/../python/copy_number.py" merge --results-dir "$RESULTS_DIR" --out "$RESULTS_DIR/benchmark.copy_number.tsv" \
        || warn "could not merge copy-number shards; that table is not evaluated"
}
job_repeat_content() {
    python3 "$HERE/../python/repeat_content.py" summary --data-dir "$DATA_DIR" --out "$RESULTS_DIR/benchmark.repeat_content.tsv" \
        || warn "could not merge repeat-content tables; that table is not evaluated"
}
job_database_provenance() {
    python3 "$HERE/../python/database_provenance.py" collect --manifest "$RESULTS_DIR/run_manifest.json" --tool-status "$RESULTS_DIR/tool_status.tsv" \
        --out "$RESULTS_DIR/benchmark.database_provenance.tsv" || warn "could not write the tool and database provenance table"
}
job_dataset_features() {
    python3 "$HERE/../python/characterise_dataset.py" --data-dir "$DATA_DIR" --sample-sheet "$SAMPLE_SHEET" --out "$RESULTS_DIR/benchmark.dataset_features.tsv" \
        || warn "could not characterise the dataset; that table is not evaluated"
}
job_evidence_coverage() {
    # For reads-only isolates: did the benchmark score isolates like them? Says nothing about correctness and is read by no scorer or recommender.
    python3 "$HERE/../python/evidence_coverage.py" cohort --scores "$SCORES" --sample-sheet "$SAMPLE_SHEET" --data-dir "$DATA_DIR" \
        --track "$ANALYSIS_TRACK" --min-samples "$RECOMMENDATION_MIN_SAMPLES" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "evidence coverage was not written; the other results are unaffected"
}
job_reference_free_evidence() {
    # Descriptive evidence about the predictions for reads-only isolates (REFERENCE_FREE_EVIDENCE_SCOPE): never a score, read by no scorer or recommender.
    python3 "$HERE/../python/reference_free_evidence.py" --scores "$SCORES" --tool-status "$RESULTS_DIR/tool_status.tsv" --sample-sheet "$SAMPLE_SHEET" \
        --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "reference-free evidence was not written; the other results are unaffected"
}
job_pefr_evidence() {
    [[ -f "$RESULTS_DIR/benchmark.reference_free_evidence.tsv" ]] || return 0   # no isolate without a reference, or the evidence step was off
    # PEFR stage 2 evidence (RUN_PEFR_EVIDENCE=1, default): corrected depth, per-junction likelihoods and masks, cross-isolate recurrence. Descriptive; read by nothing but the audit.
    python3 "$HERE/../python/pefr_evidence.py" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --sample-sheet "$SAMPLE_SHEET" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "the PEFR stage 2 evidence was not written; the other results are unaffected"
}
job_pefr_structure() {
    [[ -f "$RESULTS_DIR/benchmark.reference_free_evidence.tsv" ]] || return 0
    # PEFR stage 3 (RUN_PEFR_STRUCTURE=1, default): the graph-level cycle model, long-read and Hi-C evidence where present, the conditional reconstruction. Descriptive; read by nothing but the audit.
    python3 "$HERE/../python/pefr_structure.py" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --sample-sheet "$SAMPLE_SHEET" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "the PEFR stage 3 structure tables were not written; the other results are unaffected"
    if [[ -n "${PEFR_ENCODER_MODEL:-}" && -f "$PEFR_ENCODER_MODEL" ]]; then
        python3 "$HERE/../python/pefr_encoder.py" score --model "$PEFR_ENCODER_MODEL" --results-dir "$RESULTS_DIR" --out-prefix "$RESULTS_DIR/benchmark" \
            || warn "the PEFR encoder evidence was not written; the other results are unaffected"
    fi
}
job_pefr_posterior() {
    [[ -f "$RESULTS_DIR/benchmark.reference_free_evidence.tsv" ]] || return 0
    # The joint posterior (RUN_PEFR_POSTERIOR=1, default): five explanations of each prediction scored against each other. Descriptive and uncalibrated; read by nothing.
    python3 "$HERE/../python/pefr_posterior.py" score --results-dir "$RESULTS_DIR" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "the PEFR posterior was not written; the other results are unaffected"
}
job_pefr_export() {
    [[ -f "$RESULTS_DIR/benchmark.pefr_posterior_summary.tsv" ]] || return 0
    # The equivalence classes and the Bandage view (RUN_PEFR_EXPORT=1, default). Descriptive; read by nothing.
    python3 "$HERE/../python/pefr_export.py" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "the PEFR exports were not written; the other results are unaffected"
}
job_pefr_audit() {
    [[ -f "$RESULTS_DIR/benchmark.reference_free_evidence.tsv" ]] || return 0   # nothing to audit: no isolate without a reference, or the evidence step was off
    # The evidence-fusion audit (RUN_PEFR_AUDIT=1, default): six claims per prediction read from the reference-free evidence and the posterior-graph tables. Descriptive; read by nothing.
    python3 "$HERE/../python/pefr_audit.py" --results-dir "$RESULTS_DIR" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "the evidence-fusion audit was not written; the other results are unaffected"
}
job_bin_scorecard() {
    # Does each predicted bin make biological sense? (RUN_BIN_SCORECARD=1, default; BIN_SCORECARD_SCOPE.) Replicon, mobility, chromosomal markers, copy-number spread per bin, then,
    # for isolates with a reference, how each rule behaves against the truth. Descriptive and uncalibrated; read by no scorer, ranking or recommender.
    [[ "${BIN_SCORECARD_SCOPE:-all}" == "off" ]] && return 0
    python3 "$HERE/../python/bin_scorecard.py" --scores "$SCORES" --tool-status "$RESULTS_DIR/tool_status.tsv" --sample-sheet "$SAMPLE_SHEET" \
        --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark" --scope "${BIN_SCORECARD_SCOPE:-all}" \
        || { warn "the per-bin check was not written; the other results are unaffected"; return 0; }
    [[ -f "$RESULTS_DIR/benchmark.bin_scorecard.tsv" ]] || return 0
    python3 "$HERE/../python/bin_scorecard_validation.py" --scorecard "$RESULTS_DIR/benchmark.bin_scorecard.tsv" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" \
        --out-prefix "$RESULTS_DIR/benchmark" || warn "the per-bin rules were not validated against the truth; the scorecard itself is unaffected"
    python3 "$HERE/../python/bin_scorecard_calibrate.py" --scorecard "$RESULTS_DIR/benchmark.bin_scorecard.tsv" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" \
        --out-prefix "$RESULTS_DIR/benchmark" || warn "the per-bin thresholds were not swept; the scorecard itself is unaffected"
}
job_consensus_evidence() {
    # Do the tools repeat each other's evidence, and do they make different mistakes? (RUN_CONSENSUS_EVIDENCE=1, default.) The shared assembly's identity by hash, how each
    # tool's bins overlap the others', and the tool-by-tool diversity of right and wrong calls. Descriptive; read by no scorer or recommender.
    python3 "$HERE/../python/consensus_evidence.py" --tool-status "$RESULTS_DIR/tool_status.tsv" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "the tool-agreement tables were not written; the other results are unaffected"
}
job_derived_arm() {
    # The fused (consensus) methods beside the tools they are built from. Runs only when stage 5 scored one (scores.derived.tsv); they are in no ranking. Descriptive: no test, no rank.
    [[ -s "$RESULTS_DIR/scores.derived.tsv" ]] || return 0
    python3 "$HERE/../python/derived_arm.py" summarise --results-dir "$RESULTS_DIR" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "the derived-arm table was not written; the other results are unaffected"
}
job_posterior_graph() {
    # The experimental posterior-graph track (RUN_POSTERIOR_GRAPH=1): the reference sampler on each sample's assembly graph, any tool-supplied files validated, scored where truth walks exist. Descriptive; read by nothing.
    python3 "$HERE/../python/posterior_graph_run.py" --sample-sheet "$SAMPLE_SHEET" --data-dir "$DATA_DIR" --results-dir "$RESULTS_DIR" \
        --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "the posterior-graph track was not written; the other results are unaffected"
}
job_hidden_reference_validation() {
    # Does the reference-free evidence track accuracy? Hides the reference of scored isolates and compares (HIDDEN_REFERENCE_VALIDATION=on). Read by nothing.
    [[ "${HIDDEN_REFERENCE_VALIDATION:-off}" == "on" ]] || return 0
    python3 "$HERE/../python/hidden_reference_validation.py" --scores "$SCORES" --sample-sheet "$SAMPLE_SHEET" --results-dir "$RESULTS_DIR" \
        --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "hidden-reference validation was not written; the other results are unaffected"
}
job_cost_accuracy() {
    # Accuracy per thread-hour with a study-clustered interval, and which tools another tool matches on accuracy, compute and memory. Descriptive; read by nothing.
    python3 "$HERE/../python/cost_accuracy.py" --scores "$SCORES" --leaderboard "$RESULTS_DIR/benchmark.leaderboard.tsv" --tool-status "$SCORED_STATUS" \
        --sample-sheet "$SAMPLE_SHEET" --threads "${THREADS:-1}" "${OVERLAP_ARGS[@]+"${OVERLAP_ARGS[@]}"}" --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "cost per accuracy was not written; the other results are unaffected"
}
job_truth_depth_anomalies() {
    python3 "$HERE/../python/merge_tables.py" --results-dir "$DATA_DIR" --suffix "truth_depth_anomaly_summary.tsv" \
        --out "$RESULTS_DIR/benchmark.truth_depth_anomalies.tsv" || warn "could not merge truth depth-anomaly tables"
}
job_candidate_multiplicity() {
    python3 "$HERE/../python/merge_tables.py" --results-dir "$RESULTS_DIR" --suffix .multiplicity.tsv \
        --out "$RESULTS_DIR/benchmark.candidate_multiplicity.tsv" || warn "could not merge candidate-multiplicity tables"
    python3 "$HERE/../python/merge_tables.py" --results-dir "$RESULTS_DIR" --suffix .multiplicity_candidates.tsv \
        --out "$RESULTS_DIR/benchmark.candidates.tsv" || warn "could not merge the per-candidate tables"
    # One error profile per tool, comparable across binners and tools that write sequences (descriptive; read by no scorer, ranking or recommender).
    python3 "$HERE/../python/plasmid_diagnosis.py" --multiplicity "$RESULTS_DIR/benchmark.candidate_multiplicity.tsv" --scores "$SCORES" \
        --sample-sheet "$SAMPLE_SHEET" --out-prefix "$RESULTS_DIR/benchmark" || warn "the plasmid diagnosis profile was not written; the other results are unaffected"
    python3 "$HERE/../python/merge_tables.py" --results-dir "$RESULTS_DIR" --suffix .multiplicity_intervals.tsv \
        --out "$RESULTS_DIR/benchmark.candidate_intervals.tsv" || warn "could not merge the candidate-interval tables"
}
job_bin_agreement() {
    python3 "$HERE/../python/bin_agreement.py" matrix --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" \
        --alpha "$DISSIMILARITY_ALPHA" --repeats "$DISSIMILARITY_REPEATS" --max-calls "$DISSIMILARITY_MAX_CALLS" \
        --out "$RESULTS_DIR/benchmark.tool_agreement.tsv" \
        || warn "tool agreement matrix failed; the leaderboard is unaffected"
}

# Further benchmark dimensions (accuracy and missing regions, feature preservation and NGOC,
# bin quality, performance, statistical power, scenarios, and an optional composite with gates
# and weight sensitivity). A table that cannot be produced is simply absent, which the report
# shows as "not evaluated". RUN_DIMENSION_ANALYSES=0 skips all of it. Internally ordered:
# shard merges -> accuracy masking -> performance / power / scenarios (in parallel) -> composite,
# which reads the performance table.
job_dimension_analyses() {
    local DIM="$RESULTS_DIR/benchmark" table pair
    for table in accuracy missing_regions feature_preservation ngoc bin_quality; do
        python3 "$HERE/../python/merge_tables.py" --results-dir "$RESULTS_DIR" --suffix ".${table}.tsv" \
            --out "$DIM.${table}.tsv" || warn "could not merge the ${table} shards; that table is not evaluated"
    done
    # Base-level accuracy is not assessable against truth polished with the benchmark's own reads
    # (the same rule the CPRR identity criterion uses); blank those rates and say why.
    if [[ -s "$DIM.accuracy.tsv" ]]; then
        local MASK_ARGS=()
        [[ -s "$RESULTS_DIR/benchmark.truth_provenance.tsv" ]] && MASK_ARGS=(--truth-provenance "$RESULTS_DIR/benchmark.truth_provenance.tsv")
        python3 "$HERE/../python/mask_accuracy.py" --accuracy "$DIM.accuracy.tsv" "${MASK_ARGS[@]}" \
            || warn "accuracy masking failed; rates are left as computed"
    fi
    python3 "$HERE/../python/performance_summary.py" --tool-status "$SCORED_STATUS" --all-tool-status "$RESULTS_DIR/tool_status.tsv" \
        --scores "$SCORES" --logs-dir "$LOG_DIR" --data-dir "$DATA_DIR" --threads "${THREADS:-1}" \
        --out "$DIM.performance.tsv" || warn "performance summary failed; leaderboard is unaffected" &
    python3 "$HERE/../python/power_analysis.py" --scores "$SCORES" --sample-sheet "$SAMPLE_SHEET" \
        --leaderboard "$RESULTS_DIR/benchmark.leaderboard.tsv" --out "$DIM.power.tsv" || warn "power analysis failed; leaderboard is unaffected" &
    python3 "$HERE/../python/scenario_tags.py" --scores "$SCORES" --data-dir "$DATA_DIR" \
        --sample-sheet "$SAMPLE_SHEET" --out "$DIM.scenarios.tsv" \
        --performance-out "$DIM.scenario_performance.tsv" || warn "scenario tags failed; leaderboard is unaffected" &
    # Calibration of the intervals and tests by simulation (python/simulate_validation.py): off by default (it does not depend on the run's data); smoke takes seconds.
    if [[ "${RUN_STATS_VALIDATION:-0}" == "1" ]]; then
        python3 "$HERE/../python/simulate_validation.py" --mode "${STATS_VALIDATION_MODE:-smoke}" --out "$DIM.stats_validation.tsv" \
            --by-studies-out "$DIM.stats_validation_by_studies.tsv" --workers "${STATS_VALIDATION_WORKERS:-1}" \
            || warn "statistical validation failed; leaderboard is unaffected" &
    fi
    wait
    local COMPOSITE_ARGS=()
    for pair in "accuracy:accuracy" "feature-preservation:feature_preservation" "ngoc:ngoc" \
                "bin-quality:bin_quality" "performance:performance"; do
        [[ -s "$DIM.${pair#*:}.tsv" ]] && COMPOSITE_ARGS+=("--${pair%%:*}" "$DIM.${pair#*:}.tsv")
    done
    # The weighted five-dimension composite is opt-in: its weights are a proposal, not a standard (config/composite_weights.tsv). RUN_COMPOSITE_VIEW=1 writes it.
    if [[ "${RUN_COMPOSITE_VIEW:-0}" == "1" ]]; then
        python3 "$HERE/../python/composite_score.py" --scores "$SCORES" "${COMPOSITE_ARGS[@]}" \
            --out "$DIM.composite.tsv" --sensitivity-out "$DIM.composite_sensitivity.tsv" \
            || warn "composite view failed; leaderboard is unaffected"
    fi
}

# How much the ranking depends on scoring choices (python/rank_sensitivity.py):
# re-scores every PAF already on disk with one filter changed at a time, and
# re-ranks under strict F1 and per-plasmid recovery. It writes
# benchmark.rank_robustness.tsv and never alters the leaderboard.
# RUN_RANK_SENSITIVITY=0 skips it.
job_rank_sensitivity() {
    python3 "$HERE/../python/rank_sensitivity.py" \
        --scores "$SCORES" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" \
        --label-scheme "${TRUTH_LABEL_SCHEME:-ncbi}" \
        --truth-provenance "$RESULTS_DIR/benchmark.truth_provenance.tsv" \
        --out-prefix "$RESULTS_DIR/benchmark" \
        || warn "rank-sensitivity analysis failed; leaderboard is unaffected"
}

# Does the leaderboard survive removing one study or one species, or weighting every study equally?
# (python/ranking_stability.py: benchmark.study_sensitivity.tsv, .species_sensitivity.tsv, .ranking_stability.tsv.)
# Descriptive only. RUN_RANKING_STABILITY=0 skips it.
job_ranking_stability() {
    python3 "$HERE/../python/ranking_stability.py" --scores "$SCORES" --sample-sheet "$SAMPLE_SHEET" --tool-status "$SCORED_STATUS" --truth-provenance "$RESULTS_DIR/benchmark.truth_provenance.tsv" --out-prefix "$RESULTS_DIR/benchmark"         || warn "ranking-stability analysis failed; leaderboard is unaffected"
}

# The two longest jobs start first.
[[ "${RUN_RANK_SENSITIVITY:-1}" == "1" ]] && advisory_job job_rank_sensitivity
[[ "${RUN_DIMENSION_ANALYSES:-1}" -eq 1 ]] && advisory_job job_dimension_analyses
[[ "${RUN_RANKING_STABILITY:-1}" == "1" ]] && advisory_job job_ranking_stability
advisory_job job_stratify_recovery
advisory_job job_is_content
advisory_job job_is_retention
[[ "${RUN_REPEAT_AWARE:-1}" == "1" ]] && advisory_job job_repeat_aware
advisory_job job_audit_truth_labels
[[ "${RUN_ASSEMBLY_ADEQUACY:-1}" == "1" ]] && advisory_job job_assembly_adequacy
advisory_job job_copy_number
advisory_job job_repeat_content
advisory_job job_dataset_features
advisory_job job_evidence_coverage
advisory_job job_reference_free_evidence
advisory_job job_hidden_reference_validation
[[ "${RUN_POSTERIOR_GRAPH:-0}" == "1" ]] && advisory_job job_posterior_graph
[[ "${RUN_PEFR_EVIDENCE:-1}" == "1" ]] && advisory_job job_pefr_evidence
[[ "${RUN_PEFR_STRUCTURE:-1}" == "1" ]] && advisory_job job_pefr_structure
[[ "${RUN_PEFR_AUDIT:-1}" == "1" ]] && advisory_job job_pefr_audit
[[ "${RUN_PEFR_POSTERIOR:-1}" == "1" ]] && advisory_job job_pefr_posterior
[[ "${RUN_PEFR_EXPORT:-1}" == "1" ]] && advisory_job job_pefr_export
[[ "${RUN_BIN_SCORECARD:-1}" == "1" ]] && advisory_job job_bin_scorecard
[[ "${RUN_CONSENSUS_EVIDENCE:-1}" == "1" ]] && advisory_job job_consensus_evidence
advisory_job job_derived_arm
advisory_job job_cost_accuracy
advisory_job job_database_provenance
advisory_job job_truth_depth_anomalies
[[ "${RUN_BIN_AGREEMENT:-1}" == "1" ]] && advisory_job job_bin_agreement
[[ "${RUN_CANDIDATE_MULTIPLICITY:-1}" == "1" ]] && advisory_job job_candidate_multiplicity
wait
[[ "${RUN_TRUTH_EXCLUSION_SENSITIVITY:-1}" == "1" ]] && job_truth_exclusion_sensitivity

# One row per isolate on how far its reference can be trusted and why (python/reference_evidence_audit.py): joins the truth
# provenance, repeat-content and depth-anomaly tables the jobs above wrote, so it runs after them. Descriptive only.
# RUN_REFERENCE_EVIDENCE_AUDIT=0 skips it.
wait
if [[ "${RUN_REFERENCE_EVIDENCE_AUDIT:-1}" == "1" ]]; then
    python3 "$HERE/../python/reference_evidence_audit.py" --results-dir "$RESULTS_DIR"         --max-tier "${HEADLINE_MAX_REFERENCE_TIER:-2}" --independence "${HEADLINE_INDEPENDENCE:-independent}" --reference-independence "${HEADLINE_REFERENCE_INDEPENDENCE:-}"         --out "$RESULTS_DIR/benchmark.reference_evidence_audit.tsv"         || warn "reference evidence audit was not written (no truth provenance table)"
fi

# Does the ranking depend on the assembly? (python/assembler_sensitivity.py.) Needs the scores.tsv of other runs of the same cohort that
# differ only in the assembly; ASSEMBLER_SENSITIVITY_RUNS lists them as "name=path/to/scores.tsv" separated by spaces, and this run is the
# first condition (named by ASSEMBLER_SENSITIVITY_NAME, default "this_run"). Unset: skipped. Descriptive only.
if [[ -n "${ASSEMBLER_SENSITIVITY_RUNS:-}" ]]; then
    sens_args=(--condition "${ASSEMBLER_SENSITIVITY_NAME:-this_run}=$SCORES")
    for run_spec in $ASSEMBLER_SENSITIVITY_RUNS; do sens_args+=(--condition "$run_spec"); done
    python3 "$HERE/../python/assembler_sensitivity.py" "${sens_args[@]}" --out-prefix "$RESULTS_DIR/benchmark"         --html "$RESULTS_DIR/benchmark.assembler_sensitivity.html"         || warn "assembler sensitivity analysis failed; the other results are unaffected"
fi

# The comparison gate runs after the other jobs: it needs the bins stage 5 exported and scores.tsv, and with RUN_PLASEVAL_GATE=on
# its verdict can stop the run, so it is not a background job. auto compares when the original program is found, else records NOT_RUN.
if [[ "${RUN_PLASEVAL_GATE:-auto}" != "off" && "${RUN_BIN_AGREEMENT:-1}" == "1" ]]; then
    gate_status=0
    python3 "$HERE/../python/plaseval_gate.py" results --results-dir "$RESULTS_DIR" --scores "$SCORES" \
        --out-prefix "$RESULTS_DIR/benchmark.plaseval_gate" --data-dir "$DATA_DIR" --mode "${RUN_PLASEVAL_GATE:-auto}" \
        --plaseval-src "${PLASEVAL_SRC:-}" --plaseval-python "${PLASEVAL_PYTHON:-python3}" --alpha "$DISSIMILARITY_ALPHA" \
        --tolerance "$PLASEVAL_GATE_TOLERANCE" --timeout "$PLASEVAL_TIMEOUT" --workers "$PLASEVAL_GATE_WORKERS" || gate_status=$?
    if [[ "$gate_status" -ne 0 ]]; then
        die "PlasEval comparison gate (RUN_PLASEVAL_GATE=on) did not pass (exit $gate_status): see $RESULTS_DIR/benchmark.plaseval_gate.tsv"
    fi
fi

# Published-outcome comparison: when the sample sheet holds isolates of a published benchmark (cohorts/published/), PlasBench's results are
# put beside the paper's own (matched by BioSample, studies kept apart). Descriptive: it never stops a run and never changes a score.
if [[ "${RUN_PUBLISHED_COMPARISON:-auto}" != "off" ]]; then
    python3 "$HERE/../python/compare_published.py" --results-dir "$RESULTS_DIR" --samples "$SAMPLE_SHEET" --scores "$SCORES"         --out-prefix "$RESULTS_DIR/benchmark.published_comparison" --html "$RESULTS_DIR/benchmark.published_comparison.html" > /dev/null         || warn "published-outcome comparison failed; the other results are unaffected"
fi

# PLSDB novelty (python/plsdb_novelty.py): how much of each truth plasmid does PLSDB already hold, and does recovery depend on it? Runs when a PLSDB
# FASTA is present (env/download_plsdb.sh; PLSDB_FASTA). Descriptive: never changes a score or ranking, and a failure only warns.
if [[ "${RUN_PLSDB_NOVELTY:-auto}" != "off" && -s "${PLSDB_FASTA:-}" ]]; then
    mapfile -t NOVELTY_SAMPLES < <(read_samples "$SAMPLE_SHEET" | cut -f1)
    python3 "$HERE/../python/plsdb_novelty.py" --data-dir "$DATA_DIR" --results-dir "$RESULTS_DIR" --samples "${NOVELTY_SAMPLES[@]}" \
        --plsdb "$PLSDB_FASTA" --sample-sheet "$SAMPLE_SHEET" --out-prefix "$RESULTS_DIR/benchmark.plsdb_novelty" \
        --known-coverage "${NOVELTY_KNOWN_COVERAGE:-0.80}" --known-identity "${NOVELTY_KNOWN_IDENTITY:-0.95}" \
        --related-coverage "${NOVELTY_RELATED_COVERAGE:-0.30}" --threads "$THREADS" > /dev/null \
        || warn "PLSDB novelty analysis failed; the other results are unaffected"
fi

# What drives per-plasmid recovery? One multivariable, study-clustered regression per tool (python/performance_drivers.py): size, repeats, replicon
# family, resistance genes, species, depth, arm. Descriptive: never changes a score or ranking, and a failure only warns.
if [[ "${RUN_PERFORMANCE_DRIVERS:-1}" == "1" ]]; then
    python3 "$HERE/../python/performance_drivers.py" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --sample-sheet "$SAMPLE_SHEET" \
        --out-prefix "$RESULTS_DIR/benchmark.performance_drivers" > /dev/null \
        || warn "performance-drivers regression failed; the other results are unaffected"
fi

if [[ "${COHORT_QC_FLAGS_ENABLED:-1}" -eq 1 ]]; then
    python3 "$HERE/../python/flag_cohort_outliers.py" \
        --stats-dir "$DATA_DIR" --samples "$SAMPLE_SHEET" \
        --min-cohort-size "$COHORT_QC_MIN_COHORT_SIZE" \
        --zscore-threshold "$COHORT_QC_ZSCORE_THRESHOLD" \
        --out "$RESULTS_DIR/benchmark.cohort_qc_flags.tsv"
fi

python3 "$HERE/../python/validate_recommendations.py" \
    --scores "$SCORES" --samples "$SAMPLE_SHEET" --tool-status "$SCORED_STATUS" \
    --min-train-samples "$RECOMMENDATION_MIN_SAMPLES" \
    --out "$RESULTS_DIR/benchmark.recommendation_validation.tsv"

# Assembly QC gate over every cohort assembly (python/assembly_qc_gate.py, D13):
# the same check stage 8 applies before recommending, here so its warnings can be
# scored against failed recommendations below.
if [[ "${RUN_ASSEMBLY_QC_GATE:-1}" -eq 1 ]]; then
    python3 "$HERE/../python/assembly_qc_gate.py" --data-dir "$DATA_DIR" \
        --out "$RESULTS_DIR/benchmark.assembly_qc.tsv" 2>> "$LOG_DIR/aggregate.assembly_qc.log" \
        || warn "assembly QC gate found no assemblies; benchmark.assembly_qc.tsv not written"
fi

# Recommender evaluation (python/evaluate_recommender.py; scoring specification
# sections 9-10): leave-one-study-out regret, near-optimal and top-1 rates, gap
# closed against the single best tool, and the oracle-gap verdict. Then every
# existing warning is scored against failed recommendations (evaluate_warnings.py).
# Advisory: a failure warns and never stops the run.
if [[ "${RUN_RECOMMENDER_EVAL:-1}" -eq 1 ]]; then
    if python3 "$HERE/../python/evaluate_recommender.py" --scores "$SCORES" --samples "$SAMPLE_SHEET" \
            --tool-status "$SCORED_STATUS" --out-prefix "$RESULTS_DIR/benchmark" \
            --dataset-features "$RESULTS_DIR/benchmark.dataset_features.tsv" \
            --clonal-groups "$RESULTS_DIR/benchmark.clonal_groups.tsv" \
            --min-train-samples "$RECOMMENDATION_MIN_SAMPLES"; then
        python3 "$HERE/../python/evaluate_warnings.py" --regret "$RESULTS_DIR/benchmark.recommender_regret.tsv" \
            --cohort-qc-flags "$RESULTS_DIR/benchmark.cohort_qc_flags.tsv" \
            --assembly-qc "$RESULTS_DIR/benchmark.assembly_qc.tsv" --out-prefix "$RESULTS_DIR/benchmark" \
            || warn "warning evaluation failed; the report shows no warning table"
    else
        warn "recommender evaluation failed; the report shows no recommender section"
    fi
    # Leave-one-genus/phylum-out transfer (python/leave_taxon_out.py). split=holdout
    # isolates stay locked here; evaluate them once by hand with
    # "plasbench analysis leave-taxon-out ... --confirm-holdout".
    python3 "$HERE/../python/leave_taxon_out.py" --scores "$SCORES" --samples "$SAMPLE_SHEET"         --tool-status "$SCORED_STATUS" --out-prefix "$RESULTS_DIR/benchmark"         --min-train-samples "$RECOMMENDATION_MIN_SAMPLES"         || warn "leave-taxon-out evaluation failed; the report shows no taxon-transfer table"
fi

# Descriptive decision-support model, off by default (see docs/USER_GUIDE.md).
# Always writes its own JSON verdict, ready or not; select_operational_method.py
# below only appends --recommendation-model when this guard is on, so a
# disabled/not-ready model changes nothing about its output.
RECOMMENDATION_MODEL_ARGS=()
if [[ "${RUN_RECOMMENDATION_MODEL:-0}" -eq 1 ]]; then
    python3 "$HERE/../python/fit_recommendation_model.py" \
        --scores "$SCORES" --sample-sheet "$SAMPLE_SHEET" \
        --data-dir "$DATA_DIR" \
        --min-studies "$RECOMMENDATION_MODEL_MIN_STUDIES" \
        --min-training-samples "$RECOMMENDATION_MODEL_MIN_SAMPLES" \
        --min-relative-improvement "$RECOMMENDATION_MODEL_MIN_IMPROVEMENT" \
        --nested-min-training-samples "$RECOMMENDATION_MODEL_NESTED_MIN_SAMPLES" \
        --nested-min-studies "$RECOMMENDATION_MODEL_NESTED_MIN_STUDIES" \
        --model-card "$RESULTS_DIR/benchmark.recommendation_model.card.md" \
        --recommender-verdict "$RESULTS_DIR/benchmark.recommender_verdict.json" \
        --out "$RESULTS_DIR/benchmark.recommendation_model.json"
    RECOMMENDATION_MODEL_ARGS=(--recommendation-model "$RESULTS_DIR/benchmark.recommendation_model.json")
fi

# Retain the highest-quality already reconstructed candidate for every truth
# sample. Public operational recommendations are gated by the study holdout
# validation above; this never reruns a tool or fabricates a consensus sequence.
python3 "$HERE/../python/select_operational_method.py" \
    --scores "$SCORES" --sample-sheet "$SAMPLE_SHEET" \
    --results-dir "$RESULTS_DIR" --tool-status "$SCORED_STATUS" \
    --data-dir "$DATA_DIR" \
    --recommendation-validation "$RESULTS_DIR/benchmark.recommendation_validation.tsv" \
    "${RECOMMENDATION_MODEL_ARGS[@]}" \
    --out-prefix "$RESULTS_DIR/benchmark" \
    --min-samples "$RECOMMENDATION_MIN_SAMPLES" \
    --min-coverage "$RECOMMENDATION_MIN_COVERAGE" \
    --analysis-track "$ANALYSIS_TRACK" \
    --decision-profile "${DECISION_PROFILE:-accuracy_first}"

# Preserve a separate, truth-label-safe candidate dataset for future
# selection-model research. This does not change today's recommendations.
python3 "$HERE/../python/build_candidate_quality_dataset.py" \
    --scores "$SCORES" --sample-sheet "$SAMPLE_SHEET" --results-dir "$RESULTS_DIR" \
    --tool-status "$SCORED_STATUS" --out-prefix "$RESULTS_DIR/benchmark"

python3 "$HERE/../python/write_manifest.py" \
    --project-root "$PROJECT_ROOT" --sample-sheet "$SAMPLE_SHEET" \
    --data-dir "$DATA_DIR" --results-dir "$RESULTS_DIR" \
    --out "$RESULTS_DIR/run_manifest.json"
# The `resources` section of the manifest: the final memory/threads/mode per tool and isolate and every automatic adjustment (AUTO_RESOURCES), so the results state exactly what ran.
python3 -I "$HERE/../python/resource_adapt.py" manifest --table "$RESULTS_DIR/resource_profile.tsv" --manifest "$RESULTS_DIR/run_manifest.json" --events "$RESULTS_DIR/run_events.jsonl" </dev/null \
    || warn "could not add the resources section to run_manifest.json"
# The panel's run card, per-stratum table and download digests, from the run folder alone (python/panel_report.py). Writes nothing without a panel.
python3 "$HERE/../python/panel_report.py" --results-dir "$RESULTS_DIR" \
    || warn "the panel summary was not written; the report says the panel results are unavailable"

# Are the numbers internally possible (python/validate_outputs.py)? An error is a defect in a scorer, an adapter or an edited table: it is shown, and
# stops the run unless PLASBENCH_FAIL_ON_INVALID_OUTPUT=0 (then the report carries a banner naming the invalid files).
if ! python3 "$HERE/../python/validate_outputs.py" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark"; then
    [[ "${PLASBENCH_FAIL_ON_INVALID_OUTPUT:-1}" != "0" ]] && die "the result tables hold impossible values: see $RESULTS_DIR/benchmark.output_validation.tsv"
    warn "the result tables hold impossible values: see $RESULTS_DIR/benchmark.output_validation.tsv before using any number"
fi

# Evidence analyses (descriptive only; they never change a score or a rank, and only warn on failure). RUN_EVIDENCE_ANALYSES=0 skips them.
#   evidence_status.py     which conclusions this run supports, claim by claim, and what is missing for the others (docs/RESEARCH_QUESTION.md)
#   safeguard_ablation.py  whether each safeguard changes the leader or the order, and the hypotheses of config/research_hypotheses.tsv
#   contig_clustering.py   contig-level homogeneity, completeness and NMI as published benchmarks compute them, and agreement between metric families
if [[ "${RUN_EVIDENCE_ANALYSES:-1}" == "1" ]]; then
    EVIDENCE_ARGS=(--results-dir "$RESULTS_DIR" --scores "$SCORES" --sample-sheet "$SAMPLE_SHEET"
        --headline-max-tier "${HEADLINE_MAX_REFERENCE_TIER:-2}" --headline-independence "${HEADLINE_INDEPENDENCE:-independent}"
        --headline-min-clusters "${HEADLINE_MIN_CLUSTERS:-5}" --min-species-clusters "${MIN_SPECIES_CLUSTERS:-20}"
        --resource-failures "${RESOURCE_FAILURES:-score-zero}")
    python3 "$HERE/../python/evidence_status.py" "${EVIDENCE_ARGS[@]}" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark"         || warn "evidence status was not written; the other results are unaffected"
    python3 "$HERE/../python/safeguard_ablation.py" "${EVIDENCE_ARGS[@]}" --out-prefix "$RESULTS_DIR/benchmark"         || warn "safeguard ablation failed; the leaderboard is unaffected"
    python3 "$HERE/../python/contig_clustering.py" "${EVIDENCE_ARGS[@]}" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark"         --bootstrap "${CONTIG_CLUSTERING_BOOTSTRAP:-1000}"         || warn "contig clustering view failed; the leaderboard is unaffected"
    # The first page of the results: endpoint with interval, failures and their causes, spread, strict value, leader status, trade-offs, size classes, configuration, references.
    python3 "$HERE/../python/tool_complementarity.py" --results-dir "$RESULTS_DIR" --sample-sheet "$SAMPLE_SHEET" --out-prefix "$RESULTS_DIR/benchmark" || warn "the tool complementarity analysis failed; the other results are unaffected"
    python3 "$HERE/../python/copy_number_recall.py" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --out-prefix "$RESULTS_DIR/benchmark" || warn "copy-number recall failed; the other results are unaffected"
    python3 "$HERE/../python/decision_summary.py" "${EVIDENCE_ARGS[@]}" --out-prefix "$RESULTS_DIR/benchmark" || warn "the decision summary was not written; the other results are unaffected"
fi

# The descriptive analyses of docs/GOLD_STANDARD_PLAN.md that this run holds the inputs for (python/plan_analyses.py): each runs, is skipped with its reason, or fails
# without stopping another; benchmark.plan_analyses.tsv says which. They sit beside the registered scores and never change one. RUN_PLAN_ANALYSES=0 skips them.
if [[ "${RUN_PLAN_ANALYSES:-1}" == "1" ]]; then
    PLAN_ARGS=(--results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --scores "$SCORES" --sample-sheet "$SAMPLE_SHEET")
    [[ -n "${TRUTH_LEDGER:-}" ]] && PLAN_ARGS+=(--ledger "$TRUTH_LEDGER")
    python3 "$HERE/../python/plan_analyses.py" "${PLAN_ARGS[@]}" || warn "the plan analyses did not run; the other results are unaffected"
fi

# Optional MultiQC companion over the fastp (and QUAST) outputs (MULTIQC_REPORT: auto runs it only when multiqc is installed). It never fails the run: a problem is a
# warning event and a note in the report's QC panel, which links to results/multiqc/multiqc_report.html when it exists.
python3 "$HERE/../python/run_multiqc.py" --data-dir "$DATA_DIR" --results-dir "$RESULTS_DIR" || warn "the optional MultiQC step stopped unexpectedly; the report is unaffected"

# The interactive cohort dashboard repeats the heatmap and metric tables and adds about 1 MB: embedded only when REPORT_EMBED_DASHBOARD=1.
REPORT_FLAGS=()
if [ "${REPORT_EMBED_DASHBOARD:-0}" = "1" ]; then REPORT_FLAGS+=(--embed-dashboard); fi
# Build the report even when the leaderboard was ranked from a different score table or tool set (audit AU-012); the mismatch is still printed.
if [ "${ALLOW_INPUT_MISMATCH:-0}" = "1" ]; then REPORT_FLAGS+=(--allow-input-mismatch); fi

# Which isolates of the sheet did not get through, written now so that the report can name them (run_all writes it again at the end of the run).
if [[ -f "${SAMPLE_SHEET:-}" ]]; then
    python3 -I "$HERE/../python/isolate_accounting.py" --sheet "$SAMPLE_SHEET" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --stages "1 3 4 5" > /dev/null 2>&1 \
        || warn "the isolate accounting could not be written; the report does not list dropped isolates"
fi

python3 "$HERE/../python/build_html_report.py" \
    ${REPORT_FLAGS[@]+"${REPORT_FLAGS[@]}"} \
    --project-root "$PROJECT_ROOT" \
    --data-dir "$DATA_DIR" \
    --log-dir "$LOG_DIR" \
    --scores "$SCORES" \
    --tool-status "$RESULTS_DIR/tool_status.tsv" \
    --leaderboard "$RESULTS_DIR/benchmark.leaderboard.tsv" \
    --sample-sheet "$SAMPLE_SHEET" \
    --manifest "$RESULTS_DIR/run_manifest.json" \
    --comparisons "$RESULTS_DIR/benchmark.paired_comparisons.tsv" \
    --score-failures "$RESULTS_DIR/score_failures.tsv" \
    --recommendations "$RESULTS_DIR/benchmark.recommendations.tsv" \
    --recommendation-validation "$RESULTS_DIR/benchmark.recommendation_validation.tsv" \
    --cohort-qc-flags "$RESULTS_DIR/benchmark.cohort_qc_flags.tsv" \
    --recovery-by-replicon "$RESULTS_DIR/benchmark.recovery_by_replicon.tsv" \
    --quast-diagnostics "$RESULTS_DIR/quast_diagnostics.tsv" \
    --rank-robustness "$RESULTS_DIR/benchmark.rank_robustness.tsv" \
    --truth-label-audit "$RESULTS_DIR/benchmark.truth_label_audit.tsv" \
    --truth-marker-overlap "$RESULTS_DIR/benchmark.truth_marker_overlap.tsv" \
    --truth-exclusion-sensitivity "$RESULTS_DIR/benchmark.truth_exclusion_sensitivity.tsv" \
    --truth-exclusion-reconstruction "$RESULTS_DIR/benchmark.truth_exclusion_sensitivity_reconstruction.tsv" \
    --dataset-features "$RESULTS_DIR/benchmark.dataset_features.tsv" \
    --stratified "$RESULTS_DIR/benchmark.stratified.tsv" \
    --is-content "$RESULTS_DIR/benchmark.is_content.tsv" \
    --is-diversity "$RESULTS_DIR/benchmark.is_diversity.tsv" \
    --is-results-prefix "$RESULTS_DIR/benchmark" \
    --orthogonal-summary "$RESULTS_DIR/orthogonal_validation.summary.json" \
    --dimensions-prefix "$RESULTS_DIR/benchmark" \
    --label-schemes "$RESULTS_DIR/benchmark.label_schemes.tsv" \
    --label-scheme-summary "$RESULTS_DIR/benchmark.label_scheme_summary.tsv" \
    --truth-provenance "$RESULTS_DIR/benchmark.truth_provenance.tsv" \
    --outcome-states "$RESULTS_DIR/benchmark.outcome_states.tsv" \
    --recommender-eval "$RESULTS_DIR/benchmark.recommender_eval.tsv" \
    --recommender-verdict "$RESULTS_DIR/benchmark.recommender_verdict.json" \
    --warning-eval "$RESULTS_DIR/benchmark.warning_eval.tsv" \
    --leave-taxon-out "$RESULTS_DIR/benchmark.leave_taxon_out.tsv" \
    --amr-placement "$RESULTS_DIR/benchmark.amr_placement.tsv" \
    --contig-crosscheck "$RESULTS_DIR/benchmark.contig_crosscheck.tsv" \
    --out "$RESULTS_DIR/benchmark.report.html"

log "Stage 6 complete."
log "  Per-sample scores : $SCORES"
log "  Tool status       : $RESULTS_DIR/tool_status.tsv"
log "  Leaderboard (TSV) : $RESULTS_DIR/benchmark.leaderboard.tsv"
log "  Leaderboard (MD)  : $RESULTS_DIR/benchmark.leaderboard.md"
log "  Track leaderboard : $RESULTS_DIR/benchmark.<short_read|long_read|hybrid>.leaderboard.tsv"
log "  HTML dashboard    : $RESULTS_DIR/benchmark.report.html"
log "  Run manifest      : $RESULTS_DIR/run_manifest.json"
log "  Recommendations   : $RESULTS_DIR/benchmark.recommendations.tsv"
log "  Stratified metrics: $RESULTS_DIR/benchmark.stratified.tsv"
log "  Recovery by replicon/MOB: $RESULTS_DIR/benchmark.recovery_by_replicon.tsv (descriptive only)"
log "  Truth-label audit : $RESULTS_DIR/benchmark.truth_label_audit.tsv (advisory only)"
log "  Slowest scripts of this stage (seconds, from $STAGE6_TIMING_FILE): $(tail -n +2 "$STAGE6_TIMING_FILE" | sort -t"$(printf '	')" -k2,2nr | head -n 5 | awk -F'	' '{printf "%s%s %s", (NR > 1 ? ", " : ""), $1, $2}')"
log "  Further dimensions: $RESULTS_DIR/benchmark.{accuracy,missing_regions,feature_preservation,ngoc,bin_quality,performance,power,scenarios,scenario_performance,composite,composite_sensitivity}.tsv (advisory only)"
log "  Plan analyses     : $RESULTS_DIR/benchmark.plan_analyses.tsv (which of the plan's descriptive analyses ran, were skipped, or failed)"
log "  Study holdout test : $RESULTS_DIR/benchmark.recommendation_validation.tsv"
log "  Cohort QC flags   : $RESULTS_DIR/benchmark.cohort_qc_flags.tsv (advisory only)"
log "  Scoring spec      : $RESULTS_DIR/benchmark.{label_schemes,label_scheme_summary,outcome_states,recommender_eval,recommender_regret,warning_eval,leave_taxon_out,amr_placement,assembly_qc}.tsv and benchmark.scoring_spec.md"
if [[ "${RUN_RECOMMENDATION_MODEL:-0}" -eq 1 ]]; then
    log "  Recommendation model: $RESULTS_DIR/benchmark.recommendation_model.json"
    log "  Model card           : $RESULTS_DIR/benchmark.recommendation_model.card.md"
fi
log "  Selected output   : $RESULTS_DIR/<sample>/selected_candidate/"
log "  Candidate dataset : $RESULTS_DIR/benchmark.candidate_{features,labels}.tsv"
