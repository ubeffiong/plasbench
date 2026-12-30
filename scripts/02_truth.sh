#!/usr/bin/env bash
# Stage 2 — build the ground-truth table per sample from the NCBI sequence
# report: which reference sequences are plasmid vs chromosome.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/lib.sh"
need python3
preflight_resources 2 quiet
stage_timing_begin 2        # stage_start/stage_end events, so `plasbench status` knows this is stage 2
auto_parallel_apply 2       # AUTO_PARALLEL: several isolates at once, threads divided (python/parallel_plan.py)

# --- per-step timing: every sample's stage-2 steps are timed into data/<sample>/stage2_timing.tsv, and the log
# names the slow ones, so a long stage 2 says where its time went.
fmt_dur() { local s="$1"; if (( s >= 3600 )); then printf '%dh%02dm' $((s / 3600)) $((s % 3600 / 60));
            elif (( s >= 60 )); then printf '%dm%02ds' $((s / 60)) $((s % 60)); else printf '%ds' "$s"; fi; }
step_reset() { STEP_T0=$(date +%s); STEP_START=$STEP_T0; STEP_LOG=(); }
# Each entry is name:seconds:awake_seconds; time the computer was asleep (RESULTS_DIR/.suspend_gaps) is in seconds but not in awake_seconds.
step_mark() { local now asleep; now=$(date +%s); asleep="$(_pb_suspended_between "$STEP_T0" "$now")"; STEP_LOG+=("$1:$(( now - STEP_T0 )):$(( now - STEP_T0 - asleep ))"); STEP_T0=$now; }
step_report() {
    local sample="$1" sdir="$2" e name secs slow=() total
    total=$(( $(date +%s) - STEP_START ))
    local rest total_asleep
    total_asleep="$(_pb_suspended_between "$STEP_START" "$(date +%s)")"
    { printf 'step\tseconds\tawake_seconds\n'; for e in "${STEP_LOG[@]+"${STEP_LOG[@]}"}"; do rest="${e#*:}"; printf '%s\t%s\t%s\n' "${e%%:*}" "${rest%%:*}" "${rest##*:}"; done
      printf 'total\t%s\t%s\n' "$total" "$(( total - total_asleep ))"; } > "$sdir/stage2_timing.tsv" 2>/dev/null || true
    for e in "${STEP_LOG[@]+"${STEP_LOG[@]}"}"; do
        name="${e%%:*}"; rest="${e#*:}"; secs="${rest%%:*}"
        (( secs >= 10 )) && slow+=("$name $(fmt_dur "$secs")")
    done
    if (( total >= 10 )); then
        log "  stage 2 for $sample took $(fmt_dur "$total")${slow[*]+: ${slow[*]}}"
    fi
}

truth_sample() {
    local SAMPLE="$1" SRA="$2"
    step_reset
    run_event sample_start "sample=$SAMPLE" "step=truth"
    SDIR="$DATA_DIR/$SAMPLE"
    REF="$SDIR/reference.fna"
    REPORT="$SDIR/sequence_report.jsonl"
    TRUTH="$SDIR/truth.tsv"
    DEPTH="$SDIR/observed_depth.tsv"
    TRUTH_SOURCE="$(sample_column "$SAMPLE_SHEET" "$SAMPLE" truth_source)"
    if [[ -s "$TRUTH" ]]; then
        log "  existing truth.tsv retained for $SAMPLE"
    fi
    # Platform of the long reads: declared (the sheet's long_read_platform column, LONG_READ_PLATFORM or HYBRID_TRUTH_PLATFORM) first, else what ENA records
    # for the long-read run (python/long_read_platform.py). A platform is never guessed: ENA's PACBIO_SMRT covers HiFi and CLR, so it needs declaring.
    LR_RUN="$(sample_column "$SAMPLE_SHEET" "$SAMPLE" long_read_sra_run)"
    LR_PLATFORM_JSON="$SDIR/long_read_platform.json"
    LR_DECLARED="$(sample_column "$SAMPLE_SHEET" "$SAMPLE" long_read_platform)"; LR_DECLARED="${LR_DECLARED:-${LONG_READ_PLATFORM:-${HYBRID_TRUTH_PLATFORM:-}}}"
    if [[ "${LONG_READ_PLATFORM_LOOKUP:-1}" -eq 1 && -n "$LR_RUN" && "$LR_RUN" != "NA" && ! -s "$LR_PLATFORM_JSON" && "${LOCAL_INPUTS_ONLY:-0}" != "1" ]]; then
        python3 "$HERE/../python/long_read_platform.py" lookup --run "$LR_RUN" --out "$LR_PLATFORM_JSON" 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
            || warn "platform lookup failed for $LR_RUN; declare it with long_read_platform in the sample sheet or LONG_READ_PLATFORM"
    fi
    LR_PLATFORM_ROUTE="$(python3 "$HERE/../python/long_read_platform.py" resolve --json "$LR_PLATFORM_JSON" --declared "$LR_DECLARED" --for-route 2>/dev/null || true)"
    LR_PLATFORM_SOURCE="declared"; [[ -z "$LR_DECLARED" ]] && LR_PLATFORM_SOURCE="ena"
    if [[ "$TRUTH_SOURCE" == "self_assembled_hybrid" ]]; then
        # No pre-existing assembly to check for -- see build_hybrid_truth.py.
        LONG_READS="$SDIR/${LONG_READS_FILE:-long_reads.fastq.gz}"
        R1="$SDIR/${SRA}_1.fastq.gz"; R2="$SDIR/${SRA}_2.fastq.gz"
        if [[ ! -s "$TRUTH" ]]; then
            if [[ ! -s "$LONG_READS" || ! -s "$R1" || ! -s "$R2" ]]; then
                warn "missing long and/or short reads for self_assembled_hybrid sample $SAMPLE; run 01_download.sh first"
                return 0
            fi
            log "=== Building self-assembled hybrid truth for $SAMPLE ==="
            if ! python3 "$HERE/../python/build_hybrid_truth.py" \
                    --long-reads "$LONG_READS" --r1 "$R1" --r2 "$R2" \
                    --out-reference "$REF" --out-truth "$TRUTH" \
                    --out-provenance "$SDIR/truth_provenance.json" \
                    --min-chromosome-length "$HYBRID_TRUTH_MIN_CHROMOSOME_LENGTH" \
                    --route "${HYBRID_TRUTH_ROUTE:-unicycler}" ${LR_PLATFORM_ROUTE:+--platform "$LR_PLATFORM_ROUTE" --platform-source "$LR_PLATFORM_SOURCE"} --medaka-model "${HYBRID_TRUTH_MEDAKA_MODEL:-}" \
                    --threads "$HYBRID_TRUTH_THREADS" 2> >(tee -a "$LOG_DIR/${SAMPLE}.truth.log" >&2); then
                warn "self-assembled hybrid truth build failed for $SAMPLE; see $LOG_DIR/${SAMPLE}.truth.log"
                return 0
            fi
            log "  truth -> $TRUTH (self-assembled hybrid; see $SDIR/truth_provenance.json)"
        fi
    else
        if [[ ! -s "$REF" ]]; then
            # A reads-only row (no assembly_accession) has no reference to wait for: counted once after the loop, not warned about.
            reads_only_row "$SAMPLE" || note_missing reference "$SAMPLE"
            return 0
        fi
        if [[ ! -s "$TRUTH" ]]; then
            [[ -s "$REPORT" ]] || { warn "missing sequence report and truth.tsv for $SAMPLE"; return 0; }
            log "=== Truth for $SAMPLE ==="
            # An unresolvable sequence is written as REVIEW and stops the run at
            # the validator below. ALLOW_DEFAULTED_TRUTH=1 restores the old
            # guess-CHROMOSOME behaviour; use it only after reviewing the warnings.
            TRUTH_ARGS=()
            [[ "${ALLOW_DEFAULTED_TRUTH:-0}" == "1" ]] && TRUTH_ARGS+=(--allow-default)
            python3 "$HERE/../python/make_truth.py" --report "$REPORT" --fasta "$REF" --out "$TRUTH" "${TRUTH_ARGS[@]+"${TRUTH_ARGS[@]}"}" 2> >(tee -a "$LOG_DIR/${SAMPLE}.truth.log" >&2)
            log "  truth -> $TRUTH"
        fi
    fi
    step_mark truth
    # Tandem-dimer truth plasmids (python/detect_dimers.py; panel edge case D2):
    # with COLLAPSE_DIMERS=1 a plasmid closed as two head-to-tail copies is
    # replaced by its monomer in reference.fna and truth.tsv before anything is
    # scored (original kept as reference.precollapse.fna); with 0 it is only
    # flagged. Every change is listed in truth.corrections.tsv.
    CORRECTIONS="$SDIR/truth.corrections.tsv"
    if [[ "${RUN_DIMER_DETECTION:-1}" -eq 1 && -s "$REF" && -s "$TRUTH" ]]; then
        if [[ -f "$CORRECTIONS" && ! "$CORRECTIONS" -ot "$REF" && ! "$CORRECTIONS" -ot "$TRUTH" ]]; then
            log "  dimer check already done for $SAMPLE"
        else
            DIMER_ARGS=(--min-identity "${DIMER_MIN_IDENTITY:-0.95}" --min-half-coverage "${DIMER_MIN_HALF_COVERAGE:-0.90}")
            [[ "${COLLAPSE_DIMERS:-1}" -eq 1 ]] && DIMER_ARGS+=(--collapse)
            [[ -s "$SDIR/truth_amr.tsv" ]] && DIMER_ARGS+=(--amr-truth "$SDIR/truth_amr.tsv")
            python3 "$HERE/../python/detect_dimers.py" --reference "$REF" --truth "$TRUTH" \
                --out "$CORRECTIONS" "${DIMER_ARGS[@]}" 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
                || warn "dimer check failed for $SAMPLE; truth is scored as built"
        fi
    fi
    step_mark dimers
    # Validate however the table arrived. A hand-written one is retained as-is,
    # and every way it can be wrong is silent: an id absent from the reference
    # scores as an unrecovered plasmid, a reference sequence absent from the
    # table lets contamination go uncounted, and an unrecognised molecule_type
    # (including an unedited REVIEW) is scored as CHROMOSOME.
    if ! python3 "$HERE/../python/validate_truth_table.py"             --truth "$TRUTH" --reference "$REF" --sample "$SAMPLE"; then
        die "truth table for $SAMPLE is not usable; fix it and re-run (nothing was scored)"
    fi
    step_mark validate
    amr_truth_pickup "$SDIR" "$(sample_column "$SAMPLE_SHEET" "$SAMPLE" assembly_accession)"
    # Cohort QC anomaly flagging (advisory-only, see flag_cohort_outliers.sh's
    # invocation at stage 6): stats computed fresh from the actually-downloaded
    # reference, not sourced from NCBI's self-reported assembly metadata.
    STATS="$SDIR/assembly_stats.tsv"
    if [[ -s "$STATS" && "$STATS" -nt "$REF" && "$STATS" -nt "$TRUTH" ]]; then
        log "  assembly stats already computed for $SAMPLE"
    else
        python3 "$HERE/../python/compute_assembly_stats.py" --fasta "$REF" --truth "$TRUTH" --sample-id "$SAMPLE" --out "$STATS" 2>> "$LOG_DIR/${SAMPLE}.truth.log"
    fi
    step_mark assembly_stats
    R1="$SDIR/${SRA}_1.fastq.gz"; R2="$SDIR/${SRA}_2.fastq.gz"
    # Coverage measurement decompresses both FASTQs, so keep stage 2 resumable:
    # recompute only when the reads or truth table are newer than the result.
    if [[ -s "$R1" && -s "$R2" ]]; then
        if [[ -s "$DEPTH" && "$DEPTH" -nt "$R1" && "$DEPTH" -nt "$R2" && "$DEPTH" -nt "$TRUTH" ]]; then
            log "  observed depth already measured for $SAMPLE"
        else
            python3 "$HERE/../python/measure_depth.py" --truth "$TRUTH" --r1 "$R1" --r2 "$R2" --out "$DEPTH"
        fi
    fi
    step_mark read_depth
    # read_quality_band (long-read/hybrid analog of read_depth_band): only
    # when a long-read file is actually staged for this sample -- a
    # short-read-only sample simply keeps annotate()'s "not_recorded"
    # default, same convention as every other optional per-isolate feature.
    LONG_READS="$SDIR/${LONG_READS_FILE:-long_reads.fastq.gz}"
    QUALITY="$SDIR/observed_read_quality.tsv"
    if [[ -s "$LONG_READS" ]]; then
        if [[ -s "$QUALITY" && "$QUALITY" -nt "$LONG_READS" ]]; then
            log "  observed read quality already measured for $SAMPLE"
        else
            python3 "$HERE/../python/measure_read_quality.py" --fastq "$LONG_READS" --out "$QUALITY" 2>> "$LOG_DIR/${SAMPLE}.truth.log" || warn "read-quality measurement failed for $SAMPLE; read_quality_band will be not_recorded"
        fi
    fi
    step_mark read_quality
    # Derive contextual features from installed annotation callers. A missing
    # caller yields "not evaluated" for its class rather than a false absence.
    FEATURES="$SDIR/truth_features.tsv"
    if [[ "${RUN_REFERENCE_ANNOTATION:-0}" -eq 1 ]]; then
        run_event sample_start "sample=$SAMPLE" "step=reference annotation"
        NEW_CALLERS=""
        if [[ -s "$FEATURES" && "$FEATURES" -nt "$REF" ]] \
           && ! NEW_CALLERS="$(python3 "$HERE/../python/annotate_reference.py" --reference "$REF" --out "$FEATURES" --provenance "$SDIR/annotation_provenance.json" --newly-switched-on)"; then
            log "  reference annotation already present for $SAMPLE"
        else
            [[ -z "$NEW_CALLERS" ]] || log "  annotating $SAMPLE again: switched on since it was annotated: $NEW_CALLERS"
            WATCH_LOG="$LOG_DIR/${SAMPLE}.annotation.log" run_with_heartbeat "$SAMPLE / reference annotation" python3 "$HERE/../python/annotate_reference.py" --reference "$REF" --out "$FEATURES"                 --provenance "$SDIR/annotation_provenance.json" --amr-database "$ANNOTATION_AMR_DB"                 --replicon-database "$ANNOTATION_REPLICON_DB" --isfinder-fasta "${ISFINDER_FASTA:-}" --threads "$THREADS"                 >> "$LOG_DIR/${SAMPLE}.annotation.log" 2>&1 ||                 warn "reference annotation failed for $SAMPLE; contextual features are unavailable"
        fi
    fi
    step_mark annotation
    # Measured facts of the long-read file (python/long_read_facts.py): reads, N50, depth against this reference, the platform and where it came from.
    # Descriptive: a depth under the working floor is flagged for review and never excludes the isolate.
    if [[ "${RUN_LONG_READ_FACTS:-1}" -eq 1 && -s "${LONG_READS:-}" ]]; then
        REF_LEN="$(awk -F'\t' 'NR>1 {s+=$3} END {print s+0}' "$TRUTH")"
        python3 "$HERE/../python/long_read_facts.py" --sample "$SAMPLE" --reads "$LONG_READS" --reference-length "$REF_LEN" \
            --platform "$LR_DECLARED" --platform-json "$LR_PLATFORM_JSON" --out "$SDIR/long_read_facts.tsv" \
            2>> "$LOG_DIR/${SAMPLE}.truth.log" || warn "long-read facts failed for $SAMPLE"
    fi
    # Evidence-based replicon labels (python/label_truth_evidence.py): confirm
    # each source label with plasmid markers / rRNA / long-read support and
    # mark conflicting replicons AMBIGUOUS. truth.tsv stays complete (the
    # validator above requires it); scoring reads truth.scored.tsv.
    if [[ "${RUN_TRUTH_LABEL_EVIDENCE:-1}" -eq 1 ]]; then
        LR_DEPTH_ARGS=()
        if [[ -s "${LONG_READS:-}" ]] && command -v minimap2 >/dev/null 2>&1; then
            LR_PAF="$SDIR/truth_long_reads.paf"
            if minimap2 --secondary=no -x "$TRUTH_LONG_READ_PRESET" -t "$THREADS" "$REF" "$LONG_READS" \
                    > "$LR_PAF" 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
               && python3 "$HERE/../python/long_read_support.py" --paf "$LR_PAF" --truth "$TRUTH" \
                    --out "$SDIR/truth_long_read_depth.tsv" 2>> "$LOG_DIR/${SAMPLE}.truth.log"; then
                LR_DEPTH_ARGS=(--long-read-depth "$SDIR/truth_long_read_depth.tsv"
                               --min-long-read-depth "$TRUTH_MIN_LONG_READ_DEPTH")
            else
                warn "long-read support check failed for $SAMPLE; plasmids are not depth-checked"
            fi
            # Measured structure of each truth replicon from the same long-read alignment (closure at the origin, spanning of insertion sequences
            # and resistance genes with unique flank, depth class). Advisory: nothing in scoring, ranking or the tier rule reads it.
            if [[ "${RUN_TRUTH_READ_SUPPORT:-1}" -eq 1 && -s "$LR_PAF" ]]; then
                TRS_ARGS=()
                [[ -s "$FEATURES" ]] && TRS_ARGS=(--features "$FEATURES")
                # The sheet's own declaration that the long reads are NOT the ones the truth was built from (the same declaration the long-read tools rely on) makes
                # this evidence independent. A truth this stage built from these reads can never be: that declaration is refused for it by validate-cohort.
                case "$(sample_column "$SAMPLE_SHEET" "$SAMPLE" truth_independent_of_long_reads | tr '[:upper:]' '[:lower:]')" in
                    yes|true|1) [[ "$TRUTH_SOURCE" == "self_assembled_hybrid" ]] || TRS_ARGS+=(--independent-reads) ;;
                esac
                python3 "$HERE/../python/truth_read_support.py" --paf "$LR_PAF" --truth "$TRUTH" --reference "$REF" \
                    "${TRS_ARGS[@]+"${TRS_ARGS[@]}"}" --out "$SDIR/truth_read_support.tsv" --loci-out "$SDIR/truth_read_support_loci.tsv" \
                    2>> "$LOG_DIR/${SAMPLE}.truth.log" \
                    || warn "structural read-support check failed for $SAMPLE; closure and spanning are not measured"
                # Resistance-gene linkage ladder built from that evidence (needs the reference annotation).
                if [[ -s "$FEATURES" && -s "$SDIR/truth_read_support.tsv" ]]; then
                    python3 "$HERE/../python/truth_amr_linkage.py" --truth "$TRUTH" --features "$FEATURES" \
                        --read-support "$SDIR/truth_read_support.tsv" --read-support-loci "$SDIR/truth_read_support_loci.tsv" \
                        --out "$SDIR/truth_amr_linkage.tsv" 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
                        || warn "resistance-gene linkage ladder failed for $SAMPLE"
                fi
                # Small per-locus read tables and PAF slices, for checking a spanning call by hand (python/truth_locus_slices.py). Capped in size; no score reads them.
                if [[ "${RUN_TRUTH_LOCUS_SLICES:-1}" -eq 1 && -s "$SDIR/truth_read_support_loci.tsv" ]]; then
                    python3 "$HERE/../python/truth_locus_slices.py" --paf "$LR_PAF" --truth "$TRUTH" --loci "$SDIR/truth_read_support_loci.tsv" \
                        --out-dir "$SDIR/locus_slices" 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
                        || warn "locus slices failed for $SAMPLE; the spanning calls stand, but there is nothing to inspect by hand"
                fi
            fi
            rm -f "$LR_PAF"
        fi
        SKETCH_ARGS=()
        [[ -s "$PLASMID_REFERENCE_SKETCH" ]] && SKETCH_ARGS=(--plasmid-sketch "$PLASMID_REFERENCE_SKETCH")
        CORRECTION_ARGS=()
        [[ -s "$SDIR/truth.corrections.tsv" ]] && CORRECTION_ARGS=(--multimers "$SDIR/truth.corrections.tsv")
        python3 "$HERE/../python/label_truth_evidence.py" --truth "$TRUTH" --reference "$REF" \
            --features "$FEATURES" --annotation-provenance "$SDIR/annotation_provenance.json" \
            "${SKETCH_ARGS[@]}" "${LR_DEPTH_ARGS[@]}" "${CORRECTION_ARGS[@]+"${CORRECTION_ARGS[@]}"}" \
            --labels-out "$SDIR/truth_labels.tsv" --scored-truth-out "$SDIR/truth.scored.tsv" \
            2>> "$LOG_DIR/${SAMPLE}.truth.log" \
            || { warn "evidence labelling failed for $SAMPLE; scoring uses source labels"; rm -f "$SDIR/truth.scored.tsv"; }
    fi
    step_mark evidence_labels
    # Every replicon's label under the three schemes (python/label_schemes.py):
    # writes truth.nonchromosomal.tsv (Scheme 1) and label_schemes.tsv, pinning
    # the NCBI field and the sequence report's SHA-256 behind Scheme 3 labels.
    MULTIMER_ARGS=()
    [[ -s "$SDIR/truth.corrections.tsv" ]] && MULTIMER_ARGS=(--multimers "$SDIR/truth.corrections.tsv")
    EVIDENCE_ARGS=()
    [[ -s "$SDIR/truth_labels.tsv" ]] && EVIDENCE_ARGS=(--evidence-labels "$SDIR/truth_labels.tsv")
    python3 "$HERE/../python/label_schemes.py" build --sample "$SAMPLE" --truth "$TRUTH"         --report "$REPORT" --truth-source "${TRUTH_SOURCE:-}"         "${EVIDENCE_ARGS[@]+"${EVIDENCE_ARGS[@]}"}" "${MULTIMER_ARGS[@]+"${MULTIMER_ARGS[@]}"}"         --nonchromosomal-out "$SDIR/truth.nonchromosomal.tsv" --out "$SDIR/label_schemes.tsv"         2>> "$LOG_DIR/${SAMPLE}.truth.log"         || warn "label-scheme table failed for $SAMPLE; scheme sensitivity analyses will skip it"
    step_mark label_schemes
    # Repeat content of the truth (python/repeat_content.py, k-mer idea from GAEMR): the share of each replicon's
    # canonical k-mers that repeat inside it or are shared with the chromosome. A difficulty descriptor and the
    # repeat_rich scenario tag; it never edits truth. RUN_REPEAT_CONTENT=0 skips it.
    if [[ "${RUN_REPEAT_CONTENT:-1}" == "1" && -s "$REF" ]] && [[ ! -s "$SDIR/truth_repeat_content.tsv" \
            || "$SDIR/truth_repeat_content.tsv" -ot "$REF" || "$SDIR/truth_repeat_content.tsv" -ot "$TRUTH" ]]; then
        python3 "$HERE/../python/repeat_content.py" --reference "$REF" --truth "$TRUTH" --sample "$SAMPLE" \
            --k "$REPEAT_KMER" --out "$SDIR/truth_repeat_content.tsv" 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
            || warn "repeat-content analysis failed for $SAMPLE; the repeat_rich tag is unavailable"
    fi
    step_mark repeat_content
    # Opt-in truth depth anomalies (python/truth_depth_anomalies.py, coverage-anomaly idea from GAEMR): map the
    # benchmark short reads to the truth reference and flag windows whose depth departs from the replicon median by
    # more than DEPTH_ANOMALY_Z robust SD (collapsed repeats, misjoins, integrated elements). Needs minimap2 and samtools.
    if [[ "${RUN_TRUTH_DEPTH_ANOMALIES:-0}" == "1" && -s "$R1" && -s "$R2" && -s "$REF" ]] \
       && [[ ! -s "$SDIR/truth_depth_anomalies.tsv" || "$SDIR/truth_depth_anomalies.tsv" -ot "$REF" \
             || "$SDIR/truth_depth_anomalies.tsv" -ot "$TRUTH" || "$SDIR/truth_depth_anomalies.tsv" -ot "$R1" ]]; then
        if command -v minimap2 >/dev/null 2>&1 && command -v samtools >/dev/null 2>&1; then
            DEPTH_TSV="$SDIR/truth_depth.tsv"
            if minimap2 -ax sr -t "$THREADS" "$REF" "$R1" "$R2" 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
                    | samtools sort -@ "$THREADS" -o "$SDIR/truth_reads.bam" - 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
               && samtools depth -a "$SDIR/truth_reads.bam" > "$DEPTH_TSV" 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
               && python3 "$HERE/../python/truth_depth_anomalies.py" windows --depth-tsv "$DEPTH_TSV" \
                    --window "$DEPTH_WINDOW_BP" --out "$SDIR/truth_depth_windows.tsv" 2>> "$LOG_DIR/${SAMPLE}.truth.log" \
               && python3 "$HERE/../python/truth_depth_anomalies.py" --depth-table "$SDIR/truth_depth_windows.tsv" \
                    --truth "$TRUTH" --sample "$SAMPLE" --z "$DEPTH_ANOMALY_Z" \
                    --out "$SDIR/truth_depth_anomalies.tsv" --summary-out "$SDIR/truth_depth_anomaly_summary.tsv" \
                    2>> "$LOG_DIR/${SAMPLE}.truth.log"; then
                :
            else
                warn "truth depth-anomaly analysis failed for $SAMPLE (see $LOG_DIR/${SAMPLE}.truth.log)"
            fi
            rm -f "$SDIR/truth_reads.bam" "$DEPTH_TSV"
        else
            warn "RUN_TRUTH_DEPTH_ANOMALIES=1 needs minimap2 and samtools; skipped for $SAMPLE"
        fi
    fi
    step_mark depth_anomalies
    # Opt-in: draft AMR truth from the AMRFinderPlus rows annotated on the reference.
    # Written as truth_amr.draft.tsv (evidence_tier=auto_derived), never as truth_amr.tsv:
    # a person must review it and rename it before amr_gene_recall is scored.
    if [[ "${DERIVE_AMR_TRUTH_DRAFT:-0}" -eq 1 && -s "$FEATURES" && -s "$SDIR/truth.tsv" ]]; then
        local DRAFT_SAYS
        DRAFT_SAYS="$(python3 "$HERE/../python/derive_amr_truth.py" --features "$FEATURES" --truth "$SDIR/truth.tsv" --out "$SDIR/truth_amr.draft.tsv" 2>&1)"             || warn "AMR truth draft failed for $SAMPLE; amr_gene_recall stays blank"
        printf '%s\n' "$DRAFT_SAYS" >> "$LOG_DIR/${SAMPLE}.annotation.log"
        if [[ "$DRAFT_SAYS" == *"WARNING:"* ]]; then warn "$SAMPLE: the AMR truth draft may miss genes; see $LOG_DIR/${SAMPLE}.annotation.log"; fi
    fi
    step_mark amr_draft
    step_report "$SAMPLE" "$SDIR"
    run_event sample_end "sample=$SAMPLE" "step=truth"
}

# Samples are independent, so MAX_PARALLEL_SAMPLES of them run at once (the same setting as stages 1, 3, 4 and 5;
# 1, the default, is sequential). A sample whose truth table is unusable stops the stage, as before.
declare -A TRUTH_PIDS=()
while IFS=$'\t' read -r -u 3 SAMPLE _ SRA; do
    [[ -z "${SAMPLE:-}" ]] && continue
    if [[ "${MAX_PARALLEL_SAMPLES:-1}" -le 1 ]]; then
        truth_sample "$SAMPLE" "$SRA"
    else
        job_slot_wait "$MAX_PARALLEL_SAMPLES"
        truth_sample "$SAMPLE" "$SRA" &
        TRUTH_PIDS["$SAMPLE"]=$!
    fi
done 3< <(read_samples "$SAMPLE_SHEET")
if [[ "${MAX_PARALLEL_SAMPLES:-1}" -gt 1 ]]; then
    aborted=()
    for sample in "${!TRUTH_PIDS[@]}"; do
        wait "${TRUTH_PIDS[$sample]}" || aborted+=("$sample")
    done
    [[ ${#aborted[@]} -eq 0 ]] || die "stage 2 stopped for: ${aborted[*]} (see the messages above and logs/<sample>.truth.log)"
fi
reads_only=0
while IFS=$'\t' read -r -u 3 sample asm _; do
    [[ "$asm" == "NA" && ! -s "$DATA_DIR/$sample/reference.fna" ]] || continue
    [[ "$(sample_column "$SAMPLE_SHEET" "$sample" truth_source)" == "self_assembled_hybrid" ]] || reads_only=$((reads_only + 1))
done 3< <(read_samples "$SAMPLE_SHEET")
[[ $reads_only -eq 0 ]] || log "$reads_only reads-only isolate(s) (no assembly_accession): no truth table; they are reconstructed but not scored."
report_missing reference "have no downloaded reference yet (stage 1 has not fetched them)" "Run a smaller selection with --max-isolates N, or let stage 1 finish."

log "Stage 2 (truth) complete."
