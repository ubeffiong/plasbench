#!/usr/bin/env bash
# Stage 5 — for every predicted-plasmid FASTA: map it back to the reference with
# minimap2 and score it against the truth table. Appends rows to the combined
# scores TSV.
#
# Parallelism (config/config.sh: MAX_PARALLEL_SAMPLES): scoring is lightweight
# (one minimap2 call plus pure-Python scoring per tool), so this is normally
# safe to run at higher concurrency than reconstruction. Every sample already
# tolerates a failed tool without aborting (this stage never calls die()), so
# there is no fail-fast behavior to preserve here the way stages 1 and 3
# have -- samples are always run through the same job pool, and at the
# default MAX_PARALLEL_SAMPLES=1 that pool serializes them exactly as before.
# Each sample writes its score/failure rows to a private shard instead of
# appending straight to the shared scores.tsv/score_failures.tsv, since
# score_plasmids.py's own "write a header if this file is new" check would
# race across concurrent processes targeting the same shared file.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/lib.sh"
need minimap2
need python3
mkdir -p "$RESULTS_DIR" "$LOG_DIR"
TOOL_STATUS_FILE="${TOOL_STATUS_FILE:-$RESULTS_DIR/tool_status.tsv}"
DERIVED_STATUS_FILE="$RESULTS_DIR/tool_status.derived.tsv"                                            # the derived arms' own status (python/derived_arm.py); scored, then kept out of scores.tsv      # stage 4's record of what it produced in its last run: only completed/reused tools are scored
acquire_run_lock "stage 5 (score)"
stage_timing_begin 5
auto_parallel_apply 5       # AUTO_PARALLEL: several isolates scored at once, threads divided (python/parallel_plan.py)
[[ -f "$SAMPLE_SHEET" ]] || die "stage 5: the sample sheet $SAMPLE_SHEET does not exist"
[[ -n "$(read_samples "$SAMPLE_SHEET")" ]] || die "stage 5: the sample sheet $SAMPLE_SHEET lists no samples, so there is nothing to score (fill in the cohort, or run stages 1-4 first)"

# The reason a failed scoring call goes into score_failures.tsv: the last line it wrote (the exception message), then where the whole log is.
failure_reason() {
    local log="$1" last
    last="$(grep -v '^[[:space:]]*$' "$log" 2>/dev/null | tail -n 1 | tr '\t\r' '  ' | cut -c1-300 || true)"
    printf '%s (log: %s)' "${last:-no message was written}" "$log"
}
# Per sample*tool job, minimap2 (at $THREADS) and, when enabled, the QUAST
# diagnostics step (at QUAST_DIAGNOSTICS_THREADS) run sequentially -- so the
# job's PEAK thread demand is the max of the two, not their sum. Defaults to
# $THREADS (a no-op here) unless a user overrides QUAST_DIAGNOSTICS_THREADS
# independently higher.
SCORE_STAGE_THREADS="$THREADS"
if [[ "${RUN_QUAST_DIAGNOSTICS:-0}" == "1" && "$QUAST_DIAGNOSTICS_THREADS" -gt "$SCORE_STAGE_THREADS" ]]; then
    SCORE_STAGE_THREADS="$QUAST_DIAGNOSTICS_THREADS"
fi
warn_resource_oversubscription "stage 5 (scoring)" "$MAX_PARALLEL_SAMPLES" "$SCORE_STAGE_THREADS"

SCORES="$RESULTS_DIR/scores.tsv"
SCORE_FAILURES="$RESULTS_DIR/score_failures.tsv"
# PLASBENCH_CAPABILITIES: `plasbench submission score` adds the submitted tool to a copy of the registry.
CAPABILITIES="${PLASBENCH_CAPABILITIES:-$PROJECT_ROOT/config/tool_capabilities.tsv}"
[[ -s "$CAPABILITIES" ]] || die "tool capability registry missing: $CAPABILITIES"
reset_shard_dir "score"
reset_shard_dir "score_failures"
SCORE_SHARDS="$(shard_dir "score")"
FAILURE_SHARDS="$(shard_dir "score_failures")"

# Registry answers come from one validated load (lib.sh load_capabilities), loaded
# here so every background score_sample job inherits it.
load_capabilities "$CAPABILITIES"
binning_capable() {
    capability_binning "$CAPABILITIES" "$1"
}

# Each tool's own declared track (config/tool_capabilities.tsv), not one value
# blanket-applied to every tool in this run -- see the module header comment
# in scripts/07_long_read_reconstruct.sh for why that used to be unsafe: a
# single global --analysis-track re-stamped every already-scored tool's rows
# on each stage-5 rebuild, not just the tool it was intended for.
tool_analysis_track() {
    capability_track "$CAPABILITIES" "$1"
}

# Keep only rows of a per-plasmid truth TSV (AMR genes, circular plasmids)
# whose sequence_id is a PLASMID in the scored truth, so a replicon that
# evidence labelling marked AMBIGUOUS cannot fail the curated-truth checks.
filter_to_scored_plasmids() {
    awk -F'\t' -v OFS='\t' '
        NR == FNR { if (FNR > 1 && $2 == "PLASMID") keep[$1] = 1; next }
        FNR == 1 { for (i = 1; i <= NF; i++) if ($i == "sequence_id") col = i; print; next }
        col && ($col in keep)' "$1" "$2" > "$3"
}

# The per-tool files score_sample writes into a sample's results folder (not predictions, and not the protein annotation, which is cached by date).
DERIVED_TOOL_TABLES="accuracy amr_placement bestmatch bin_matches bin_quality bin_summary calibration contig_classification copy_number cprr dissim feature_preservation missing_regions multiplicity multiplicity_candidates multiplicity_intervals ngoc per_plasmid plasmid_outcomes pr_curve pr_summary quast_diagnostics"
remove_derived_tables() {
    local folder="$1" kind
    [[ -d "$folder" ]] || return 0
    for kind in $DERIVED_TOOL_TABLES; do
        rm -f "$folder"/*."$kind".tsv
    done
    rm -rf "$folder"/*.plaseval*
}

score_sample() {
    local SAMPLE="$1" ASM="$2" SRA="$3"
    run_event sample_start "sample=$SAMPLE" "step=scoring"
    local SDIR="$DATA_DIR/$SAMPLE"
    local RDIR="$RESULTS_DIR/$SAMPLE"
    local REF="$SDIR/reference.fna"
    local TRUTH="$SDIR/truth.tsv"
    local AMR="$SDIR/truth_amr.tsv"
    local CIRCULAR="$SDIR/truth_circular.tsv"
    local FEATURES="$SDIR/truth_features.tsv"
    local TRUTH_PROTEINS="$SDIR/truth_proteins.tsv"
    local SCORE_SHARD="$SCORE_SHARDS/${SAMPLE}.tsv"
    local FAILURE_SHARD="$FAILURE_SHARDS/${SAMPLE}.tsv"
    # Every per-tool table below is derived from this run's predictions and is merged back by file name (merge_bin_metrics, merge_tables, stratify_recovery).
    # One left by an earlier run must never survive: not when a tool is skipped or failed now, not when its bins are gone, not when a scorer fails.
    remove_derived_tables "$RDIR"
    if [[ ! -s "$REF" || ! -s "$TRUTH" ]]; then
        if [[ ! -s "$REF" ]] && reads_only_row "$SAMPLE"; then
            log "$SAMPLE is reads-only (no reference provided): not scored"
        else
            warn "missing reference/truth for $SAMPLE"
        fi
        return 0
    fi
    amr_truth_pickup "$SDIR" "$ASM"      # again here: the store or the setting may have changed since stage 2
    # One minimap2 index of the reference per sample, built with the scoring preset, instead
    # of re-indexing the FASTA in every call (up to four per tool). minimap2 reads indexing
    # parameters from the .mmi, which is built with the same -x, so alignments are unchanged
    # (byte-identical PAF on the demo across every call shape used here; see
    # docs/PERFORMANCE_AUDIT.md). If indexing fails, calls fall back to the FASTA.
    mkdir -p "$RDIR"
    local REF_MMI="$RDIR/.reference.${MINIMAP2_PRESET}.mmi" MM2_TARGET="$REF"
    if minimap2 -x "$MINIMAP2_PRESET" -d "$REF_MMI.tmp" "$REF" 2>> "$LOG_DIR/${SAMPLE}.minimap2_index.log" \
            && mv -f "$REF_MMI.tmp" "$REF_MMI"; then
        MM2_TARGET="$REF_MMI"
    else
        rm -f "$REF_MMI.tmp"
        warn "  minimap2 index build failed for $SAMPLE; aligning against the FASTA"
    fi
    # TRUTH_LABEL_SCHEME picks the scored truth (python/label_schemes.py):
    # ncbi (primary, pre-registered) = truth.tsv; nonchromosomal =
    # truth.nonchromosomal.tsv; evidence = truth.scored.tsv (AMBIGUOUS removed).
    # A missing or stale scheme file falls back to truth.tsv with a warning.
    local SCORE_TRUTH="$TRUTH"
    local SCHEME_FILE=""
    case "${TRUTH_LABEL_SCHEME:-ncbi}" in
        ncbi) ;;
        nonchromosomal) SCHEME_FILE="$SDIR/truth.nonchromosomal.tsv" ;;
        evidence) SCHEME_FILE="$SDIR/truth.scored.tsv" ;;
        *) die "TRUTH_LABEL_SCHEME must be ncbi, nonchromosomal or evidence (got '${TRUTH_LABEL_SCHEME}')" ;;
    esac
    if [[ -n "$SCHEME_FILE" && ! ( -s "$SCHEME_FILE" && ! "$SCHEME_FILE" -ot "$TRUTH" ) ]]; then
        warn "$SAMPLE: no current $(basename "$SCHEME_FILE") for TRUTH_LABEL_SCHEME=${TRUTH_LABEL_SCHEME}; scoring truth.tsv (ncbi)"
        SCHEME_FILE=""
    fi
    if [[ -n "$SCHEME_FILE" ]]; then
        SCORE_TRUTH="$SCHEME_FILE"
        if [[ -s "$AMR" ]]; then
            filter_to_scored_plasmids "$SCORE_TRUTH" "$AMR" "$SDIR/truth_amr.scored.tsv"
            AMR="$SDIR/truth_amr.scored.tsv"
        fi
        if [[ -s "$CIRCULAR" ]]; then
            filter_to_scored_plasmids "$SCORE_TRUTH" "$CIRCULAR" "$SDIR/truth_circular.scored.tsv"
            CIRCULAR="$SDIR/truth_circular.scored.tsv"
        fi
    fi
    log "=== Score $SAMPLE ==="

    # Contig-level classification (python/contig_classification.py): label each
    # short-read assembly contig against truth once per sample, then score every
    # tool on those contigs (count-based and length-weighted P/R/F1/MCC). The
    # same step records how much of each truth plasmid the assembly covers,
    # which score_bins.py uses for assembly-aware binning recall.
    local CONTIGS="$SDIR/contigs.fasta" CONTIG_LABELS="$SDIR/contig_labels.tsv"
    local ASM_COVERAGE="$SDIR/plasmid_assembly_coverage.tsv"
    local CONTIG_READY=0 ASM_COV_ARGS=()
    if [[ "${RUN_CONTIG_CLASSIFICATION:-1}" == "1" && -s "$CONTIGS" ]]; then
        # the truth file's digest is part of the key: another truth scheme may be an older file, which a time comparison would miss
        local TRUTH_SHA CONTIG_PARAMS
        TRUTH_SHA="$(pb_sha256 "$SCORE_TRUTH")"
        CONTIG_PARAMS="len=$CONTIG_MIN_LENGTH id=$CONTIG_MIN_IDENTITY cov=$CONTIG_MIN_COVERAGE preset=$MINIMAP2_PRESET truth=$TRUTH_SHA"
        if [[ ! -s "$CONTIG_LABELS" || "$CONTIG_LABELS" -ot "$CONTIGS" || "$CONTIG_LABELS" -ot "$SCORE_TRUTH" \
              || "$(cat "$CONTIG_LABELS.params" 2>/dev/null)" != "$CONTIG_PARAMS" ]]; then
            local CONTIG_LOG="$LOG_DIR/${SAMPLE}.contig_classification.log"
            if minimap2 -c --secondary=yes -N 5 -x "$MINIMAP2_PRESET" -t "$THREADS" "$MM2_TARGET" "$CONTIGS" \
                    > "$SDIR/contigs_vs_ref.paf" 2> "$CONTIG_LOG" \
               && python3 "$HERE/../python/contig_classification.py" label --contigs "$CONTIGS" \
                    --paf "$SDIR/contigs_vs_ref.paf" --truth "$SCORE_TRUTH" --labels-out "$CONTIG_LABELS" \
                    --coverage-out "$ASM_COVERAGE" --min-length "$CONTIG_MIN_LENGTH" \
                    --min-identity "$CONTIG_MIN_IDENTITY" --min-coverage "$CONTIG_MIN_COVERAGE" >> "$CONTIG_LOG" 2>&1; then
                printf '%s' "$CONTIG_PARAMS" > "$CONTIG_LABELS.params"
            else
                rm -f "$CONTIG_LABELS" "$CONTIG_LABELS.params" "$ASM_COVERAGE"
                warn "contig labelling failed for $SAMPLE (see $CONTIG_LOG); contig-level metrics omitted"
            fi
            rm -f "$SDIR/contigs_vs_ref.paf"
        fi
        [[ -s "$CONTIG_LABELS" ]] && CONTIG_READY=1
        [[ -s "$ASM_COVERAGE" ]] && ASM_COV_ARGS=(--assembly-coverage "$ASM_COVERAGE")
        # Independent second scorer for the contig layer (python/contig_crosscheck.py):
        # alignment-free k-mer labels, compared with the minimap2 labels in stage 6.
        local KMER_LABELS="$SDIR/contig_labels.kmer.tsv"
        if [[ "${RUN_CONTIG_CROSSCHECK:-1}" == "1" && "$CONTIG_READY" -eq 1 ]] \
                && [[ ! -s "$KMER_LABELS" || "$KMER_LABELS" -ot "$CONTIGS" || "$KMER_LABELS" -ot "$SCORE_TRUTH" || "$KMER_LABELS" -ot "$CONTIG_LABELS" ]]; then
            python3 "$HERE/../python/contig_crosscheck.py" label --contigs "$CONTIGS" --reference "$REF" \
                --truth "$SCORE_TRUTH" --out "$KMER_LABELS" --min-length "$CONTIG_MIN_LENGTH" \
                --min-containment "$CONTIG_MIN_COVERAGE" --scaled "${CONTIG_CROSSCHECK_SCALED:-10}" \
                2>> "$LOG_DIR/${SAMPLE}.contig_classification.log" \
                || { rm -f "$KMER_LABELS"; warn "contig cross-check labelling failed for $SAMPLE"; }
        fi
    fi

    local preds
    shopt -s nullglob
    preds=("$RDIR"/pred_*.plasmid.fasta)
    shopt -u nullglob
    if [[ ${#preds[@]} -eq 0 ]]; then
        warn "  no predictions found for $SAMPLE (did stage 4 run?)"
        rm -f "$REF_MMI"
        return 0
    fi

    local CACHE PROTEIN_DB_ARGS
    if [[ "${RUN_PROTEIN_ANNOTATION:-0}" -eq 1 ]]; then
        CACHE="$RESULTS_DIR/.protein_annotation_cache"
        PROTEIN_DB_ARGS=()
        [[ -n "${PROTEIN_ANNOTATION_DATABASE:-}" ]] && PROTEIN_DB_ARGS=(--database "$PROTEIN_ANNOTATION_DATABASE")
        if [[ ! -s "$TRUTH_PROTEINS" || "$TRUTH_PROTEINS" -ot "$REF" ]]; then
            python3 "$HERE/../python/annotate_proteins.py" --fasta "$REF" --out "$TRUTH_PROTEINS" \
                --provenance "$SDIR/truth_proteins.provenance.json" --engine "$PROTEIN_ANNOTATION_ENGINE" \
                --cache-dir "$CACHE" --threads "$PROTEIN_ANNOTATION_THREADS" --minimum-bp "$PROTEIN_ANNOTATION_MIN_BP" ${PROTEIN_DB_ARGS[@]+"${PROTEIN_DB_ARGS[@]}"} \
                >> "$LOG_DIR/${SAMPLE}.protein_annotation.log" 2>&1 || warn "truth protein annotation failed for $SAMPLE"
        fi
    fi

    # Recall ceiling (python/scorable_truth.py): which true-plasmid bases can a
    # prediction be scored on at all under the alignment filters? Built once
    # per sample, rebuilt when the reference, truth or filters change. A
    # failure only drops the diagnostic; scores are unaffected.
    local SCORABLE="$SDIR/truth_scorable.tsv"
    local SCORABLE_ARGS=()
    if [[ "${RUN_SCORABLE_TRUTH:-1}" == "1" ]]; then
        local SCORABLE_PARAMS="window=$SCORABLE_WINDOW_BP step=$SCORABLE_STEP_BP preset=$MINIMAP2_PRESET len=$MIN_ALIGNMENT_LENGTH id=$MIN_ALIGNMENT_IDENTITY mapq=$MIN_ALIGNMENT_MAPQ qcov=$MIN_ALIGNMENT_QUERY_COVERAGE"
        if [[ ! -s "$SCORABLE" || "$SCORABLE" -ot "$REF" || "$SCORABLE" -ot "$SCORE_TRUTH" \
              || "$(cat "$SCORABLE.params" 2>/dev/null)" != "$SCORABLE_PARAMS" ]]; then
            local WINDOWS="$SDIR/truth_plasmid_windows.fa" WINDOWS_PAF="$SDIR/truth_plasmid_windows.paf"
            local SCORABLE_LOG="$LOG_DIR/${SAMPLE}.scorable_truth.log"
            if python3 "$HERE/../python/scorable_truth.py" windows --reference "$REF" --truth "$SCORE_TRUTH" \
                    --out "$WINDOWS" --window "$SCORABLE_WINDOW_BP" --step "$SCORABLE_STEP_BP" > "$SCORABLE_LOG" 2>&1 \
                && minimap2 --secondary=no -c -x "$MINIMAP2_PRESET" -t "$THREADS" "$MM2_TARGET" "$WINDOWS" \
                    > "$WINDOWS_PAF" 2>> "$SCORABLE_LOG" \
                && python3 "$HERE/../python/scorable_truth.py" intervals --paf "$WINDOWS_PAF" --truth "$SCORE_TRUTH" \
                    --out "$SCORABLE.tmp" \
                    --min-alignment-length "$MIN_ALIGNMENT_LENGTH" \
                    --min-alignment-identity "$MIN_ALIGNMENT_IDENTITY" \
                    --min-alignment-mapq "$MIN_ALIGNMENT_MAPQ" \
                    --min-alignment-query-coverage "$MIN_ALIGNMENT_QUERY_COVERAGE" >> "$SCORABLE_LOG" 2>&1; then
                mv "$SCORABLE.tmp" "$SCORABLE"
                printf '%s' "$SCORABLE_PARAMS" > "$SCORABLE.params"
            else
                rm -f "$SCORABLE.tmp" "$SCORABLE" "$SCORABLE.params"
                warn "recall-ceiling diagnostic failed for $SAMPLE (see $SCORABLE_LOG); scores are unaffected"
            fi
        fi
        [[ -s "$SCORABLE" ]] && SCORABLE_ARGS=(--scorable-truth "$SCORABLE")
    fi

    local PRED
    for PRED in "${preds[@]}"; do
        local base tool DONE
        base=$(basename "$PRED")
        tool="${base#pred_}"; tool="${tool%.plasmid.fasta}"
        DONE="$RDIR/.${tool}.complete"
        [[ -e "$DONE" ]] || { warn "  ignoring incomplete $tool result for $SAMPLE"; continue; }
        # Only what stage 4 produced in ITS last run is scored: a leftover prediction of a tool that was skipped, disabled or failed this time is not a result.
        # Without a status file (stage 4 never ran here, or a hand-made results folder) every complete prediction is scored, as before.
        if [[ -f "$TOOL_STATUS_FILE" ]] && ! awk -F'	' -v s="$SAMPLE" -v t="$tool" '$1 == s && $2 == t && ($3 == "completed" || $3 == "reused") { ok = 1 } END { exit !ok }' "$TOOL_STATUS_FILE" \
                && ! { [[ -f "$DERIVED_STATUS_FILE" ]] && awk -F'	' -v s="$SAMPLE" -v t="$tool" '$1 == s && $2 == t && ($3 == "completed" || $3 == "reused") { ok = 1 } END { exit !ok }' "$DERIVED_STATUS_FILE"; }; then
            warn "  ignoring $tool for $SAMPLE: stage 4 did not complete it in its last run (see $TOOL_STATUS_FILE)"; continue
        fi
        local TOOL_TRACK
        TOOL_TRACK="$(tool_analysis_track "$tool" || true)"
        if [[ -z "$TOOL_TRACK" ]]; then
            warn "  $tool: no analysis_track declared in $CAPABILITIES; scoring under \$ANALYSIS_TRACK=$ANALYSIS_TRACK"
            TOOL_TRACK="$ANALYSIS_TRACK"
        fi
        if [[ -n "${ANALYSIS_TRACK_FILTER:-}" && "$TOOL_TRACK" != "$ANALYSIS_TRACK_FILTER" ]]; then
            log "  $tool: excluded from this run (analysis_track=$TOOL_TRACK, filter=$ANALYSIS_TRACK_FILTER)"
            continue
        fi
        if [[ "${RUN_PROTEIN_ANNOTATION:-0}" -eq 1 ]]; then
            local PROTEINS="$RDIR/${tool}.proteins.tsv"
            if [[ ! -s "$PROTEINS" || "$PROTEINS" -ot "$PRED" ]]; then
                python3 "$HERE/../python/annotate_proteins.py" --fasta "$PRED" --out "$PROTEINS" \
                    --provenance "$RDIR/${tool}.proteins.provenance.json" --engine "$PROTEIN_ANNOTATION_ENGINE" \
                    --cache-dir "$CACHE" --threads "$PROTEIN_ANNOTATION_THREADS" --minimum-bp "$PROTEIN_ANNOTATION_MIN_BP" ${PROTEIN_DB_ARGS[@]+"${PROTEIN_DB_ARGS[@]}"} \
                    >> "$LOG_DIR/${SAMPLE}.${tool}.protein_annotation.log" 2>&1 || warn "protein annotation failed for $SAMPLE/$tool"
            fi
        fi
        local PAF="$RDIR/${tool}.pred_vs_ref.paf"
        local AMBIGUITY_PAF="$RDIR/${tool}.pred_vs_ref.all.paf"
        local AMBIGUITY_ARGS=()
        if [[ -s "$PRED" ]]; then
            # Secondary mappings can make repetitive sequence appear to be claimed on
            # multiple reference replicons, so --secondary=no keeps only each region's
            # primary placement. A chimeric record still contributes every one of its
            # primary pieces; the scorer also drops any tp:A:S row it is handed. Which
            # copy of a repeat is "primary" is minimap2's arbitrary choice at low MAPQ,
            # which is why the MAPQ filter below, not this flag, protects precision.
            if ! minimap2 --secondary=no -c -x "$MINIMAP2_PRESET" -t "$THREADS" "$MM2_TARGET" "$PRED" > "$PAF" 2> "$LOG_DIR/${SAMPLE}.${tool}.minimap2.log"; then
                rm -f "$PAF"; warn "minimap2 failed for $SAMPLE/$tool; excluded from scoring"; continue
            fi
            if [[ "$REPORT_MAPPING_AMBIGUITY" == "1" ]]; then
                if minimap2 -c --secondary=yes -N 50 -x "$MINIMAP2_PRESET" -t "$THREADS" "$MM2_TARGET" "$PRED" > "$AMBIGUITY_PAF" 2> "$LOG_DIR/${SAMPLE}.${tool}.minimap2.all.log"; then
                    AMBIGUITY_ARGS=(--ambiguity-paf "$AMBIGUITY_PAF")
                else
                    rm -f "$AMBIGUITY_PAF"
                    warn "secondary-map diagnostic failed for $SAMPLE/$tool; core score retained"
                fi
            fi
        else
            : > "$PAF"   # tool predicted nothing -> empty PAF (all FN)
            # and no placement at all, so the resolved strict columns are measured (0) rather than left blank
            if [[ "$REPORT_MAPPING_AMBIGUITY" == "1" ]]; then : > "$AMBIGUITY_PAF"; AMBIGUITY_ARGS=(--ambiguity-paf "$AMBIGUITY_PAF"); fi
        fi
        local AMR_ARGS=()
        if [[ -s "$AMR" ]]; then
            if ! python3 "$HERE/../python/validate_amr_truth.py" --amr-truth "$AMR" --truth "$SCORE_TRUTH" >> "$LOG_DIR/${SAMPLE}.${tool}.score.log" 2>&1; then
                warn "curated AMR truth failed validation for $SAMPLE; AMR recovery omitted"
            else
                AMR_ARGS=(--amr-genes "$AMR" --amr-gene-recovery-threshold "$AMR_GENE_RECOVERY_THRESHOLD")
            fi
        fi
        local CIRCULAR_ARGS=()
        [[ -s "$CIRCULAR" ]] && CIRCULAR_ARGS=(--circular-plasmids "$CIRCULAR")
        # Optional PR-curve sweep (adapters/SCORES.md): only when the adapter
        # wrote both a wider candidates universe and a per-record probability
        # for it. A mapping failure here only warns and omits the curve; it
        # never affects the point-estimate score below.
        #
        # Always clear any pr_curve/pr_summary from a PRIOR run first: unlike
        # $PAF above (rebuilt via truncating `>` redirection every pass) and
        # scores.tsv (fully rebuilt at the end of this script), these two
        # files are only written when score_plasmids.py is actually given
        # --pr-curve-out/--pr-summary-out this pass. Skipping that (no
        # candidates/scores this run, or the candidate-PAF mapping below
        # fails) must mean "no curve for this pass" -- not a stale one from a
        # previous successful pass silently re-merged as if it were fresh by
        # merge_pr_metrics.py's unconditional glob.
        local PRSCORE_ARGS=()
        local CANDIDATES="$RDIR/pred_${tool}.candidates.fasta"
        local PRED_SCORES="$RDIR/pred_${tool}.scores.tsv"
        rm -f "$RDIR/${tool}.pr_curve.tsv" "$RDIR/${tool}.pr_summary.tsv" "$RDIR/${tool}.calibration.tsv" "$RDIR/${tool}.records.tsv"
        if [[ -s "$CANDIDATES" && -s "$PRED_SCORES" ]]; then
            local CAND_PAF="$RDIR/${tool}.candidates_vs_ref.paf"
            if minimap2 --secondary=no -c -x "$MINIMAP2_PRESET" -t "$THREADS" "$MM2_TARGET" "$CANDIDATES" \
                    > "$CAND_PAF" 2> "$LOG_DIR/${SAMPLE}.${tool}.candidates.minimap2.log"; then
                PRSCORE_ARGS=(--pred-scores "$PRED_SCORES" --pred-candidates-fasta "$CANDIDATES" \
                              --pred-candidates-paf "$CAND_PAF" \
                              --pr-curve-out "$RDIR/${tool}.pr_curve.tsv" \
                              --pr-summary-out "$RDIR/${tool}.pr_summary.tsv" \
                              --calibration-out "$RDIR/${tool}.calibration.tsv" \
                              --records-out "$RDIR/${tool}.records.tsv")
            else
                warn "candidate-set mapping failed for $SAMPLE/$tool; PR curve omitted, point score retained"
            fi
        fi
        if ! python3 "$HERE/../python/score_plasmids.py" \
            --truth "$SCORE_TRUTH" --paf "$PAF" --pred-fasta "$PRED" \
            --plasmid-recovery-threshold "$PLASMID_RECOVERY_THRESHOLD" \
            --min-alignment-length "$MIN_ALIGNMENT_LENGTH" \
            --min-alignment-identity "$MIN_ALIGNMENT_IDENTITY" \
            --min-alignment-mapq "$MIN_ALIGNMENT_MAPQ" \
            --min-alignment-query-coverage "$MIN_ALIGNMENT_QUERY_COVERAGE" \
            --analysis-track "$TOOL_TRACK" \
            ${AMBIGUITY_ARGS[@]+"${AMBIGUITY_ARGS[@]}"} \
            ${AMR_ARGS[@]+"${AMR_ARGS[@]}"} \
            ${CIRCULAR_ARGS[@]+"${CIRCULAR_ARGS[@]}"} \
            ${SCORABLE_ARGS[@]+"${SCORABLE_ARGS[@]}"} \
            ${PRSCORE_ARGS[@]+"${PRSCORE_ARGS[@]}"} \
            --per-plasmid-out "$RDIR/${tool}.per_plasmid.tsv" \
            --sample "$SAMPLE" --tool "$tool" --out "$SCORE_SHARD" \
            2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log"; then
            warn "scoring failed for $SAMPLE/$tool; excluded from aggregation"
            printf '%s\t%s\tscore\t%s\n' "$SAMPLE" "$tool" "$(failure_reason "$LOG_DIR/${SAMPLE}.${tool}.score.log")" >> "$FAILURE_SHARD"
            continue
        fi
        rm -f "$RDIR/${tool}.contig_classification.tsv"
        if [[ "$CONTIG_READY" -eq 1 ]]; then
            local CONTIG_BIN_ARGS=()
            [[ -s "$RDIR/pred_${tool}.bins.tsv" ]] && binning_capable "$tool" \
                && CONTIG_BIN_ARGS=(--bins "$RDIR/pred_${tool}.bins.tsv")
            python3 "$HERE/../python/contig_classification.py" score --labels "$CONTIG_LABELS" --pred-fasta "$PRED" \
                "${CONTIG_BIN_ARGS[@]+"${CONTIG_BIN_ARGS[@]}"}" \
                --min-length "$CONTIG_MIN_LENGTH" --out "$RDIR/${tool}.contig_classification.tsv" \
                2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" || warn "contig-level scoring failed for $SAMPLE/$tool"
        fi
        # Candidate multiplicity (python/candidate_multiplicity.py): every predicted record is accounted for, so several candidates
        # for one plasmid (fragments, duplicates, chimeras, off-target or unmapped records) are visible instead of hidden behind the
        # best hit. Descriptive: it never changes the score above.
        rm -f "$RDIR/${tool}.multiplicity.tsv" "$RDIR/${tool}.multiplicity_candidates.tsv" "$RDIR/${tool}.multiplicity_intervals.tsv"
        if [[ "${RUN_CANDIDATE_MULTIPLICITY:-1}" == "1" && -f "$PAF" && -f "$PRED" ]]; then
            python3 "$HERE/../python/candidate_multiplicity.py" --truth "$SCORE_TRUTH" --paf "$PAF" --pred-fasta "$PRED" \
                --sample "$SAMPLE" --tool "$tool" \
                --min-alignment-length "$MIN_ALIGNMENT_LENGTH" --min-alignment-identity "$MIN_ALIGNMENT_IDENTITY" \
                --min-alignment-mapq "$MIN_ALIGNMENT_MAPQ" --min-alignment-query-coverage "$MIN_ALIGNMENT_QUERY_COVERAGE" \
                --new-fraction "$MULTIPLICITY_NEW_FRACTION" --chimera-min-bp "$MULTIPLICITY_CHIMERA_MIN_BP" \
                --chimera-fraction "$MULTIPLICITY_CHIMERA_FRACTION" \
                --out-plasmids "$RDIR/${tool}.multiplicity.tsv" --out-candidates "$RDIR/${tool}.multiplicity_candidates.tsv" \
                --out-intervals "$RDIR/${tool}.multiplicity_intervals.tsv" \
                2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" || warn "candidate multiplicity failed for $SAMPLE/$tool; the score is unaffected"
        fi
        # PlasEval-style bin agreement (python/bin_agreement.py, reimplemented from the published definitions): best-match
        # (not one-to-one) precision/recall/F1 and the split/join dissimilarity, on the contig labels. Shards are merged
        # into scores.tsv below; a tool that outputs reassembled sequences is recorded as not applicable.
        rm -f "$RDIR/${tool}.bestmatch.tsv" "$RDIR/${tool}.dissim.tsv"
        if [[ "$CONTIG_READY" -eq 1 && "${RUN_BIN_AGREEMENT:-1}" == "1" && -s "$RDIR/pred_${tool}.bins.tsv" ]]; then
            python3 "$HERE/../python/bin_agreement.py" eval --labels "$CONTIG_LABELS" --bins "$RDIR/pred_${tool}.bins.tsv" \
                --sample "$SAMPLE" --tool "$tool" --min-length "$CONTIG_MIN_LENGTH" --out "$RDIR/${tool}.bestmatch.tsv" \
                2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" || warn "best-match bin scoring failed for $SAMPLE/$tool"
            python3 "$HERE/../python/bin_agreement.py" dissim --labels "$CONTIG_LABELS" --bins "$RDIR/pred_${tool}.bins.tsv" \
                --sample "$SAMPLE" --tool "$tool" --min-length "$CONTIG_MIN_LENGTH" --alpha "$DISSIMILARITY_ALPHA" \
                --repeats "$DISSIMILARITY_REPEATS" --max-calls "$DISSIMILARITY_MAX_CALLS" \
                --export-prefix "$RDIR/${tool}.plaseval" --out "$RDIR/${tool}.dissim.tsv" \
                2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" || warn "bin dissimilarity failed for $SAMPLE/$tool"
        fi
        local BINS="$RDIR/pred_${tool}.bins.tsv"
        if [[ -s "$BINS" ]] && binning_capable "$tool"; then
            if ! python3 "$HERE/../python/score_bins.py" --truth "$SCORE_TRUTH" --paf "$PAF" --bins "$BINS" --pred-fasta "$PRED" ${AMBIGUITY_ARGS[@]+"${AMBIGUITY_ARGS[@]}"} ${ASM_COV_ARGS[@]+"${ASM_COV_ARGS[@]}"} \
                --threshold "$PLASMID_RECOVERY_THRESHOLD" --out "$RDIR/${tool}.bin_matches.tsv" \
                --min-alignment-length "$MIN_ALIGNMENT_LENGTH" \
                --min-alignment-identity "$MIN_ALIGNMENT_IDENTITY" \
                --min-alignment-mapq "$MIN_ALIGNMENT_MAPQ" \
                --min-alignment-query-coverage "$MIN_ALIGNMENT_QUERY_COVERAGE" \
                --cprr-out "$RDIR/${tool}.cprr.tsv" \
                --outcomes-out "$RDIR/${tool}.plasmid_outcomes.tsv" \
                --perfect-threshold "${PERFECT_THRESHOLD:-0.95}" --fragment-share "${FRAGMENT_SHARE:-0.20}" \
                --missed-recall "${MISSED_RECALL:-0.50}" \
                --cprr-min-coverage "$CPRR_MIN_COVERAGE" \
                --cprr-min-share "$CPRR_MIN_SHARE" \
                --cprr-min-identity "$CPRR_MIN_IDENTITY" \
                --summary "$RDIR/${tool}.bin_summary.tsv" 2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log"; then
                warn "bin scoring failed for $SAMPLE/$tool; retaining base-level score"
                printf '%s\t%s\tbin_score\t%s\n' "$SAMPLE" "$tool" "$(failure_reason "$LOG_DIR/${SAMPLE}.${tool}.score.log")" >> "$FAILURE_SHARD"
            fi
        elif [[ -s "$BINS" ]]; then
            # Contig-level classifiers may emit one record per contig, but that
            # is not evidence of a biological plasmid bin.
            rm -f "$RDIR/${tool}.bin_matches.tsv" "$RDIR/${tool}.bin_summary.tsv"
            log "  $tool: bin diagnostics not applicable to declared method class"
        fi
        # AMR placement (python/score_amr_placement.py): is each curated AMR gene copy
        # placed on its own plasmid (level 2) and a plasmid of the same replicon type
        # (level 1)? Only with validated curated AMR truth (AMR_ARGS set above).
        rm -f "$RDIR/${tool}.amr_placement.tsv"
        if [[ "${RUN_AMR_PLACEMENT:-1}" -eq 1 && ${#AMR_ARGS[@]} -gt 0 ]]; then
            local PLACEMENT_ARGS=()
            [[ -s "$BINS" ]] && binning_capable "$tool" && PLACEMENT_ARGS+=(--bins "$BINS")
            [[ -s "$CONTIG_LABELS" ]] && PLACEMENT_ARGS+=(--contig-labels "$CONTIG_LABELS")
            [[ -s "$FEATURES" ]] && PLACEMENT_ARGS+=(--features "$FEATURES")
            [[ -s "$RDIR/${tool}.cprr.tsv" ]] && PLACEMENT_ARGS+=(--cprr "$RDIR/${tool}.cprr.tsv")
            python3 "$HERE/../python/score_amr_placement.py" score --sample "$SAMPLE" --tool "$tool" \
                --task "$(capability_task "$CAPABILITIES" "$tool")" \
                --truth "$SCORE_TRUTH" --amr-truth "$AMR" --paf "$PAF" --pred-fasta "$PRED" \
                "${PLACEMENT_ARGS[@]+"${PLACEMENT_ARGS[@]}"}" \
                --min-alignment-length "$MIN_ALIGNMENT_LENGTH" --min-alignment-identity "$MIN_ALIGNMENT_IDENTITY" \
                --min-alignment-mapq "$MIN_ALIGNMENT_MAPQ" \
                --min-alignment-query-coverage "$MIN_ALIGNMENT_QUERY_COVERAGE" \
                --out "$RDIR/${tool}.amr_placement.tsv" 2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" \
                || warn "AMR placement failed for $SAMPLE/$tool"
        fi
        # Chromosomal resistance genes that the tool reports as plasmid-borne (python/amr_chromosomal_leak.py): the opposite error to a misplaced plasmid gene.
        # Needs the reference annotation (truth_features.tsv); descriptive, never ranks a tool.
        rm -f "$RDIR/${tool}.amr_chromosomal_leak.tsv"
        if [[ "${RUN_AMR_CHROMOSOMAL_LEAK:-1}" -eq 1 && -s "$FEATURES" && -s "$PAF" && -s "$PRED" ]]; then
            local LEAK_ARGS=()
            [[ -s "$BINS" ]] && binning_capable "$tool" && LEAK_ARGS+=(--bins "$BINS")
            [[ -s "$CONTIG_LABELS" ]] && LEAK_ARGS+=(--contig-labels "$CONTIG_LABELS")
            python3 "$HERE/../python/amr_chromosomal_leak.py" --sample "$SAMPLE" --tool "$tool" --truth "$SCORE_TRUTH" --features "$FEATURES" \
                --paf "$PAF" --pred-fasta "$PRED" "${LEAK_ARGS[@]+"${LEAK_ARGS[@]}"}" \
                --min-alignment-length "$MIN_ALIGNMENT_LENGTH" --min-alignment-identity "$MIN_ALIGNMENT_IDENTITY" \
                --min-alignment-mapq "$MIN_ALIGNMENT_MAPQ" --min-alignment-query-coverage "$MIN_ALIGNMENT_QUERY_COVERAGE" \
                --out "$RDIR/${tool}.amr_chromosomal_leak.tsv" 2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" \
                || warn "chromosomal resistance-gene check failed for $SAMPLE/$tool"
        fi
        # Gene integrity (python/amr_gene_integrity.py): is each recovered resistance gene copy still in frame in the tool's sequence? Needs a PAF with cg tags.
        # Circular recovery (python/circular_recovery.py): did the tool return each truth plasmid as one record, and call it closed? Both descriptive.
        rm -f "$RDIR/${tool}.amr_gene_integrity.tsv" "$RDIR/${tool}.circular_recovery.tsv"
        if [[ "${RUN_STRUCTURAL_TOOL_CHECKS:-1}" -eq 1 && -s "$PAF" && -s "$PRED" ]]; then
            local INTEGRITY_ARGS=()
            if [[ -s "${AMR:-}" ]]; then INTEGRITY_ARGS=(--amr-truth "$AMR"); elif [[ -s "$FEATURES" ]]; then INTEGRITY_ARGS=(--features "$FEATURES"); fi
            if [[ ${#INTEGRITY_ARGS[@]} -gt 0 ]]; then
                python3 "$HERE/../python/amr_gene_integrity.py" --sample "$SAMPLE" --tool "$tool" --paf "$PAF" "${INTEGRITY_ARGS[@]}" \
                    --min-alignment-length "$MIN_ALIGNMENT_LENGTH" --min-alignment-identity "$MIN_ALIGNMENT_IDENTITY" --min-alignment-mapq "$MIN_ALIGNMENT_MAPQ" \
                    --out "$RDIR/${tool}.amr_gene_integrity.tsv" 2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" \
                    || warn "gene integrity check failed for $SAMPLE/$tool"
            fi
            local CIRC_ARGS=()
            if [[ -s "$SDIR/circularity_manifest.tsv" ]]; then CIRC_ARGS=(--circularity "$SDIR/circularity_manifest.tsv")
            elif [[ -s "$SDIR/truth_read_support.tsv" ]]; then CIRC_ARGS=(--circularity "$SDIR/truth_read_support.tsv"); fi
            python3 "$HERE/../python/circular_recovery.py" --sample "$SAMPLE" --tool "$tool" --truth "$SCORE_TRUTH" --paf "$PAF" --pred-fasta "$PRED" \
                "${CIRC_ARGS[@]+"${CIRC_ARGS[@]}"}" \
                --min-alignment-length "$MIN_ALIGNMENT_LENGTH" --min-alignment-identity "$MIN_ALIGNMENT_IDENTITY" --min-alignment-mapq "$MIN_ALIGNMENT_MAPQ" \
                --min-alignment-query-coverage "$MIN_ALIGNMENT_QUERY_COVERAGE" \
                --out "$RDIR/${tool}.circular_recovery.tsv" 2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" \
                || warn "circular recovery check failed for $SAMPLE/$tool"
        fi
        # Plasmid copy-number concordance (python/copy_number.py): the tool's depth-based copy number for each matched
        # bin against the truth copy number. Needs SPAdes/Unicycler depth headers and a per-replicon truth depth table
        # (truth_long_read_depth.tsv, written when long reads are staged); otherwise the row says why. Descriptive only.
        rm -f "$RDIR/${tool}.copy_number.tsv"
        if [[ "${RUN_COPY_NUMBER:-1}" == "1" && -s "$RDIR/${tool}.bin_matches.tsv" && -s "$CONTIGS" ]]; then
            local CN_ARGS=()
            [[ -s "$SDIR/truth_long_read_depth.tsv" ]] && CN_ARGS=(--truth-depth "$SDIR/truth_long_read_depth.tsv")
            python3 "$HERE/../python/copy_number.py" --truth "$SCORE_TRUTH" --bins "$BINS" --matches "$RDIR/${tool}.bin_matches.tsv" \
                --contigs-fasta "$CONTIGS" "${CN_ARGS[@]+"${CN_ARGS[@]}"}" \
                --sample "$SAMPLE" --tool "$tool" --analysis-track "$TOOL_TRACK" --out "$RDIR/${tool}.copy_number.tsv" \
                2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" || warn "copy-number analysis failed for $SAMPLE/$tool"
        fi
        # Further dimensions of the same run (advisory; never alter scores.tsv): nucleotide-level
        # accuracy and missing regions, feature preservation and gene-order conservation, and
        # quality-tier bins. Written as per-run shard files and merged in stage 6, so parallel
        # jobs never write one shared file. RUN_DIMENSION_ANALYSES=0 skips them.
        if [[ "${RUN_DIMENSION_ANALYSES:-1}" -eq 1 ]]; then
            local DIM_FILTERS=(--min-alignment-length "$MIN_ALIGNMENT_LENGTH"
                               --min-alignment-identity "$MIN_ALIGNMENT_IDENTITY"
                               --min-alignment-mapq "$MIN_ALIGNMENT_MAPQ"
                               --min-alignment-query-coverage "$MIN_ALIGNMENT_QUERY_COVERAGE")
            rm -f "$RDIR/${tool}.accuracy.tsv" "$RDIR/${tool}.missing_regions.tsv" \
                  "$RDIR/${tool}.feature_preservation.tsv" "$RDIR/${tool}.ngoc.tsv" "$RDIR/${tool}.bin_quality.tsv"
            python3 "$HERE/../python/alignment_accuracy.py" --truth "$SCORE_TRUTH" --paf "$PAF" \
                --sample "$SAMPLE" --tool "$tool" --analysis-track "$TOOL_TRACK" ${DIM_FILTERS[@]+"${DIM_FILTERS[@]}"} \
                --out "$RDIR/${tool}.accuracy.tsv" --regions-out "$RDIR/${tool}.missing_regions.tsv" \
                2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" || \
                warn "accuracy analysis failed for $SAMPLE/$tool; base-level score is retained"
            # The protein/gene table is preferred over the landmark table: using both would count the
            # same replicon or AMR gene twice under two names.
            # Insertion sequences are whole elements only in the landmark table, so with the protein table they are read from it as
            # their own kind (never in the `all` row or NGOC, which stay the protein table's).
            local FEATURE_TABLE=""
            local EXTRA_FEATURE_ARGS=()
            if [[ -s "$TRUTH_PROTEINS" ]]; then
                FEATURE_TABLE="$TRUTH_PROTEINS"
                [[ -s "$FEATURES" ]] && EXTRA_FEATURE_ARGS=(--extra-features "$FEATURES" --extra-kinds insertion_sequence)
            elif [[ -s "$FEATURES" ]]; then FEATURE_TABLE="$FEATURES"; fi
            if [[ -n "$FEATURE_TABLE" ]]; then
                python3 "$HERE/../python/feature_preservation.py" --truth "$SCORE_TRUTH" --paf "$PAF" \
                    --features "$FEATURE_TABLE" ${EXTRA_FEATURE_ARGS[@]+"${EXTRA_FEATURE_ARGS[@]}"} ${CIRCULAR_ARGS[@]+"${CIRCULAR_ARGS[@]}"} \
                    --sample "$SAMPLE" --tool "$tool" --analysis-track "$TOOL_TRACK" ${DIM_FILTERS[@]+"${DIM_FILTERS[@]}"} \
                    --out "$RDIR/${tool}.feature_preservation.tsv" --ngoc-out "$RDIR/${tool}.ngoc.tsv" \
                    2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" || \
                    warn "feature-preservation analysis failed for $SAMPLE/$tool; base-level score is retained"
            fi
            if [[ -s "$BINS" ]] && binning_capable "$tool"; then
                python3 "$HERE/../python/bin_quality.py" --truth "$SCORE_TRUTH" --paf "$PAF" --bins "$BINS" \
                    --sample "$SAMPLE" --tool "$tool" --analysis-track "$TOOL_TRACK" ${DIM_FILTERS[@]+"${DIM_FILTERS[@]}"} \
                    --out "$RDIR/${tool}.bin_quality.tsv" \
                    2>> "$LOG_DIR/${SAMPLE}.${tool}.score.log" || \
                    warn "bin-quality analysis failed for $SAMPLE/$tool; base-level score is retained"
            fi
        fi
        if [[ "${RUN_QUAST_DIAGNOSTICS:-0}" -eq 1 ]]; then
            python3 "$HERE/../python/run_quast_diagnostics.py" --query "$PRED" --reference "$REF" --truth "$TRUTH" \
                --sample "$SAMPLE" --tool "$tool" --out "$RDIR/${tool}.quast_diagnostics.tsv" \
                --threads "$QUAST_DIAGNOSTICS_THREADS" --min-contig "$QUAST_DIAGNOSTICS_MIN_CONTIG" \
                >> "$LOG_DIR/${SAMPLE}.${tool}.quast.log" 2>&1 || \
                warn "QUAST diagnostics failed for $SAMPLE/$tool; base-level score is retained"
        fi
    done
    # Keep retained reference-coordinate blocks separate from the aggregate TSV.
    # The HTML explorer consumes this bounded artifact; it never treats it as a
    # nucleotide alignment or structural-validation result.
    # Typed structural discordance calls with evidence, alongside the bounded
    # display payload. These are alignment-derived, not validated misassemblies.
    python3 "$HERE/../python/call_structural_variants.py" --truth "$TRUTH" --results-dir "$RESULTS_DIR" \
        --sample "$SAMPLE" --events-out "$RDIR/structural_events.tsv" \
        --summary-out "$RDIR/structural_summary.tsv" \
        --json-out "$RDIR/visualization/structural_calls.json" \
        >> "$LOG_DIR/${SAMPLE}.visualization.log" 2>&1 || \
        warn "structural calling failed for $SAMPLE; scores are retained"
    python3 "$HERE/../python/build_visualization_data.py" --truth "$TRUTH" --reference "$REF" --results-dir "$RESULTS_DIR" \
        --sample "$SAMPLE" --amr-truth "$AMR" --feature-truth "$FEATURES" --protein-truth "$TRUTH_PROTEINS" --circular-truth "$CIRCULAR" --max-blocks-per-tool "$VISUALIZATION_MAX_BLOCKS_PER_TOOL" --max-nucleotide-bp "$VISUALIZATION_MAX_NUCLEOTIDE_ALIGNMENT_BP" \
        --out "$RDIR/visualization/alignment_blocks.json" --structural-out "$RDIR/visualization/structural_metrics.tsv" >> "$LOG_DIR/${SAMPLE}.visualization.log" 2>&1 || \
        warn "visualization data generation failed for $SAMPLE; scores are retained"
    # Keep the report's small per-sample inputs beside the results (KEEP_REPORT_INPUTS, default 1) so this folder can rebuild its report elsewhere.
    if [[ "${KEEP_REPORT_INPUTS:-1}" == "1" ]]; then
        python3 "$HERE/../python/keep_report_inputs.py" --data-dir "$DATA_DIR" --results-dir "$RESULTS_DIR" --sample "$SAMPLE" \
            --max-kb "${KEEP_REPORT_INPUTS_MAX_KB:-2048}" >> "$LOG_DIR/${SAMPLE}.visualization.log" 2>&1 || \
            warn "could not keep the report inputs of $SAMPLE in the results folder; scores are retained"
    fi
    rm -f "$REF_MMI"
}

reset_shard_dir "score_crashed"
CRASHED_DIR="$(shard_dir "score_crashed")"
while IFS=$'\t' read -r -u 3 SAMPLE ASM SRA; do
    [[ -z "${SAMPLE:-}" ]] && continue
    job_slot_wait "$MAX_PARALLEL_SAMPLES"
    start_sample_job "$CRASHED_DIR" "$SAMPLE" score_sample "$SAMPLE" "$ASM" "$SRA"
done 3< <(read_samples "$SAMPLE_SHEET")
wait

# Merge per-sample score shards. Each carries its own header (written by the
# first score_plasmids.py call for that sample), so the header is taken from
# the first non-empty shard only; every other shard contributes data rows.
# The table is built beside scores.tsv and renamed over it, so a kill mid-merge leaves the previous file intact (AU-049).
SCORES_NEW="$SCORES.new"
: > "$SCORES_NEW"
header_written=0
while IFS=$'\t' read -r -u 3 SAMPLE ASM SRA; do
    [[ -z "${SAMPLE:-}" ]] && continue
    shard="$SCORE_SHARDS/${SAMPLE}.tsv"
    if [[ -s "$shard" ]]; then
        if [[ "$header_written" -eq 0 ]]; then
            cat "$shard" >> "$SCORES_NEW"; header_written=1
        else
            tail -n +2 "$shard" >> "$SCORES_NEW"
        fi
    fi
done 3< <(read_samples "$SAMPLE_SHEET")
mv -f "$SCORES_NEW" "$SCORES"

failure_shards=()
while IFS=$'\t' read -r -u 3 SAMPLE ASM SRA; do
    [[ -z "${SAMPLE:-}" ]] && continue
    failure_shards+=("$FAILURE_SHARDS/${SAMPLE}.tsv")
done 3< <(read_samples "$SAMPLE_SHEET")
merge_shards "$SCORE_FAILURES.tmp" "$(printf 'sample\ttool\tstage\treason')" ${failure_shards[@]+"${failure_shards[@]}"}
mv -f "$SCORE_FAILURES.tmp" "$SCORE_FAILURES"
rm -rf "$SCORE_SHARDS" "$FAILURE_SHARDS"

[[ -s "$SCORES" ]] && python3 "$HERE/../python/merge_bin_metrics.py" --scores "$SCORES" --results-dir "$RESULTS_DIR"
[[ -s "$SCORES" ]] && python3 "$HERE/../python/merge_pr_metrics.py" --scores "$SCORES" --results-dir "$RESULTS_DIR"
[[ -s "$SCORES" ]] && python3 "$HERE/../python/contig_classification.py" merge --scores "$SCORES" --results-dir "$RESULTS_DIR"
[[ -s "$SCORES" ]] && python3 "$HERE/../python/bin_agreement.py" merge --scores "$SCORES" --results-dir "$RESULTS_DIR"
# Derived arms (consensus_*): scored like any prediction, with every per-tool detail merged in above, then taken out of scores.tsv so that no ranking, comparison or recommendation reads them.
# Their scores are in scores.derived.tsv; an earlier run's file is removed when this run scored none.
[[ -s "$SCORES" ]] && python3 "$HERE/../python/derived_arm.py" split --scores "$SCORES" --derived-out "$RESULTS_DIR/scores.derived.tsv"

# Merge every per-sample-per-tool QUAST diagnostics file into one combined
# TSV, same "first non-empty file's header, then every file's data rows"
# convention as the score-shard merge above. Each file already carries its
# own header (written unconditionally by run_quast_diagnostics.py, even for
# a tool with zero comparisons), so an empty-of-DATA file still contributes
# its header if it happens to be first, harmlessly.
if [[ "${RUN_QUAST_DIAGNOSTICS:-0}" -eq 1 ]]; then
    QUAST_DIAGNOSTICS="$RESULTS_DIR/quast_diagnostics.tsv"
    : > "$QUAST_DIAGNOSTICS"
    header_written=0
    shopt -s nullglob
    for shard in "$RESULTS_DIR"/*/*.quast_diagnostics.tsv; do
        if [[ "$header_written" -eq 0 ]]; then
            cat "$shard" >> "$QUAST_DIAGNOSTICS"; header_written=1
        else
            tail -n +2 "$shard" >> "$QUAST_DIAGNOSTICS"
        fi
    done
    shopt -u nullglob
fi

# After everything the other samples produced is merged: a sample whose scoring job crashed has no scores, and that is reported, not hidden.
report_crashed_sample_jobs "Stage 5 (score)" "$CRASHED_DIR"

log "Stage 5 (score) complete. Combined scores: $SCORES"
