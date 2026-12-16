#!/usr/bin/env bash
# Stage 7 -- optional native long-read and hybrid reconstruction.
#
#   flye_mob_recon (RUN_FLYE_MOB_RECON) -- long-read only. Flye assembles, then
#       MOB-Recon emits standardized plasmid bins. Flye alone is not treated as
#       a plasmid caller, because that would label chromosome sequence as
#       plasmid without evidence. Score with ANALYSIS_TRACK=long_read.
#   plassembler (RUN_PLASSEMBLER) -- hybrid: long reads plus the short reads
#       stage 1 already downloaded. Score with ANALYSIS_TRACK=hybrid.
#   hybracter_long (RUN_HYBRACTER_LONG) -- long-read only, via `hybracter
#       long-single`. Score with ANALYSIS_TRACK=long_read.
#   hybracter_hybrid (RUN_HYBRACTER_HYBRID) -- hybrid, via `hybracter
#       hybrid-single`. Score with ANALYSIS_TRACK=hybrid. Independent of
#       hybracter_long: enabling one never runs the other.
#   trycycler_mob_recon (RUN_TRYCYCLER_MOB_RECON) -- long-read only, via
#       Trycycler reconciling several independent Flye assemblies into one
#       consensus, then MOB-Recon. A second assembler path alongside
#       flye_mob_recon. Score with ANALYSIS_TRACK=long_read.
#
# All five are off by default, and none is ever ranked against a short-read-only
# tool: aggregation writes one leaderboard per analysis track and never mixes
# track claims (python/aggregate_results.py: main() writes one leaderboard per track).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/lib.sh"
mkdir -p "$RESULTS_DIR"
stage_timing_begin 7

# Where MOB-suite's database is when its own folder is read-only (the container), as in stage 4.
MOB_DB_ARGS=(); mapfile -t MOB_DB_ARGS < <(mobsuite_db_args)

# First raw (untrimmed) paired read file for one mate, in sorted glob order;
# prints nothing when there is none. Replaces `ls | grep -v .trim. | head -1`.
first_raw_read() {
    local f
    for f in "$1"/*_"$2".fastq.gz; do
        [[ -e "$f" && "$f" != *.trim.* ]] && { printf '%s' "$f"; return 0; }
    done
    return 0
}

if [[ "${RUN_FLYE_MOB_RECON:-0}" -ne 1 && "${RUN_PLASSEMBLER:-0}" -ne 1 \
      && "${RUN_HYBRACTER_LONG:-0}" -ne 1 && "${RUN_HYBRACTER_HYBRID:-0}" -ne 1 \
      && "${RUN_TRYCYCLER_MOB_RECON:-0}" -ne 1 ]]; then
    log "Stage 7 disabled (RUN_FLYE_MOB_RECON=0, RUN_PLASSEMBLER=0, RUN_HYBRACTER_LONG=0, RUN_HYBRACTER_HYBRID=0, RUN_TRYCYCLER_MOB_RECON=0)."
    exit 0
fi
if [[ "${RUN_FLYE_MOB_RECON:-0}" -eq 1 ]]; then
    case "$FLYE_READ_TYPE" in nano-raw|nano-hq|pacbio-raw|pacbio-hifi) ;; *) die "invalid FLYE_READ_TYPE: $FLYE_READ_TYPE";; esac
    need flye
    need mob_recon
fi
[[ "${RUN_PLASSEMBLER:-0}" -eq 1 ]] && need plassembler
[[ "${RUN_HYBRACTER_LONG:-0}" -eq 1 || "${RUN_HYBRACTER_HYBRID:-0}" -eq 1 ]] && need hybracter
if [[ "${RUN_TRYCYCLER_MOB_RECON:-0}" -eq 1 ]]; then
    case "$TRYCYCLER_READ_TYPE" in nano-raw|nano-hq|pacbio-raw|pacbio-hifi) ;; *) die "invalid TRYCYCLER_READ_TYPE: $TRYCYCLER_READ_TYPE";; esac
    need trycycler
    need flye
    need mob_recon
    [[ "${TRYCYCLER_MEDAKA_POLISH:-0}" -eq 1 ]] && need medaka_consensus
fi
true
ADAPT="$HERE/../adapters/adapt_mob_recon.sh"
STATUS="$RESULTS_DIR/tool_status.tsv"
[[ -s "$STATUS" ]] || printf 'sample\ttool\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb\n' > "$STATUS"

# profile_run RSS_FILE COMMAND...: S7_RC keeps the command's exit status for s7_failed.
S7_RC=0
profile_run() {
    local rss="$1"; shift
    S7_RC=0
    if [[ -x /usr/bin/time ]]; then
        /usr/bin/time -a -f '%M' -o "$rss" "$@" || S7_RC=$?
    else
        "$@" || S7_RC=$?
    fi
    return "$S7_RC"
}

# The largest figure in the file: a failed command also writes a "Command exited with ..." line, which is not a memory figure.
s7_rss() { [[ -s "$1" ]] && awk '$1 ~ /^[0-9]+$/ && NF == 1 { if ($1 + 0 > m) m = $1 + 0; seen = 1 } END { if (seen) printf "%d", m }' "$1" || true; }

s7_completed() {   # SAMPLE TOOL PRED NOTE START RSS_FILE
    printf '%s\t%s\tcompleted\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "$(( $(date +%s) - $5 ))" "$(s7_rss "$6")" >> "$STATUS"
}

# s7_failed SAMPLE TOOL REASON START RSS_FILE LOG: the same outcome states as stage 4. The exit code goes into the reason, and a command
# that could not start (or a full disk) is an infrastructure failure, which is never scored against the tool.
s7_failed() {
    local status=failed reason="$3" code=""
    [[ "$S7_RC" == "0" ]] || { code="$S7_RC"; reason="$reason; exit_code=$code"; }
    if [[ "$(classify_failure "$code" "$6")" == "infrastructure" ]]; then
        status=infrastructure_failure; reason="$reason; infrastructure failure: rerun, not scored"
    fi
    printf '%s\t%s\t%s\t\t%s\t%s\t%s\n' "$1" "$2" "$status" "$reason" "$(( $(date +%s) - $4 ))" "$(s7_rss "$5")" >> "$STATUS"
}

# What decides a long-read result: the tool's executable, its settings and the reads. The completion marker holds it.
# s7_fingerprint EXECUTABLE "SETTING_VARIABLE ..." READS...
s7_fingerprint() {
    local exe="$1" vars="$2" path v settings="" f; shift 2
    path="$(command -v "$exe" 2>/dev/null)" || path=""
    if [[ -n "$path" ]]; then path="$(pb_realpath "$path")"; printf 'executable=%s %s\n' "$path" "$(pb_file_sig "$path")"; fi
    for v in $vars; do settings+="$v=${!v:-};"; done
    printf 'settings=%s\n' "$settings"
    for f in "$@"; do
        [[ -n "$f" && -s "$f" ]] && printf 'input:%s=%s\n' "${f##*/}" "$(pb_sha256 "$f")"
    done
    return 0
}

# s7_reusable DONE PRED EXECUTABLE "SETTINGS" READS...: may the earlier result stand? Reads that were removed since (plasbench clean)
# are not held against it; a marker written before fingerprints existed stands unless the reads are newer than it.
s7_reusable() {
    local done_file="$1" pred="$2"; shift 2
    [[ -e "$done_file" && -s "$pred" && "${FORCE_RERUN_TOOLS:-0}" -ne 1 ]] || return 1
    local f line stored
    if [[ ! -s "$done_file" ]]; then
        for f in "${@:3}"; do [[ -n "$f" && -s "$f" && "$f" -nt "$done_file" ]] && return 1; done
        return 0
    fi
    stored="$(cat "$done_file")"
    while IFS= read -r line; do
        grep -qxF -- "$line" <<< "$stored" || return 1
    done < <(s7_fingerprint "$@")
    return 0
}

for_sample() {
    local sample="$1" rdir="$RESULTS_DIR/$1" reads="$DATA_DIR/$1/$LONG_READS_FILE"
    # A separate `local` statement, not chained onto the one above: bash
    # evaluates every RHS in one `local` command before declaring any of
    # them, so `$tool` would be unbound (under set -u) if referenced later
    # in the SAME statement that declares it -- this is what previously made
    # RUN_FLYE_MOB_RECON=1 crash instantly, undetected for lack of a test.
    local tool="flye_mob_recon"
    local flye_dir="$rdir/flye" mob_dir="$rdir/$tool" pred="$rdir/pred_$tool.plasmid.fasta" done_file="$rdir/.$tool.complete"
    mkdir -p "$rdir"

    # CIRCULARITY. See long_read_truth_eligible in scripts/lib.sh: truth built
    # from the same long reads handed to this tool would score it against its
    # own input. Retroactive fix -- this tool previously had no such guard.
    local eligibility
    if ! eligibility="$(long_read_truth_eligible "$tool" "$sample")"; then
        warn "  $tool: skipping $sample -- its truth assembly derives from these long reads (truth_technology=$eligibility)"
        warn "         Declare truth_independent_of_long_reads=yes for this sample, or set"
        warn "         FLYE_MOB_RECON_ALLOW_CIRCULAR_TRUTH=1 to score it anyway (recorded in tool_status.tsv)."
        printf '%s\t%s\tskipped\t\tcircular truth: truth_technology=%s derives from the supplied long reads\t\t\n' \
            "$sample" "$tool" "$eligibility" >> "$STATUS"
        return
    fi

    if [[ ! -s "$reads" ]]; then
        warn "$tool: no long reads for $sample at $reads; skipped"
        printf '%s\t%s\tskipped\t\tlong-read FASTQ unavailable\t\t\n' "$sample" "$tool" >> "$STATUS"; return
    fi
    local -a fp=(flye "FLYE_READ_TYPE" "$reads")
    if s7_reusable "$done_file" "$pred" "${fp[@]}"; then
        log "  $tool: reusing completed result for $sample"
        printf '%s\t%s\treused\t%s\tcompleted result reused\t\t\n' "$sample" "$tool" "$pred" >> "$STATUS"; return
    fi
    rm -rf "$flye_dir" "$mob_dir" "$pred" "$done_file"
    local start rss="$LOG_DIR/$sample.$tool.rss"; start=$(date +%s); rm -f "$rss"
    local note="Flye $FLYE_READ_TYPE plus MOB-Recon"
    [[ "$eligibility" == "override" ]] && note="$note; FLYE_MOB_RECON_ALLOW_CIRCULAR_TRUTH=1 -- truth may derive from these long reads"
    log "  $tool: Flye ($FLYE_READ_TYPE) then MOB-Recon for $sample"
    if profile_run "$rss" flye "--$FLYE_READ_TYPE" "$reads" --out-dir "$flye_dir" --threads "$FLYE_MOB_RECON_THREADS" > "$LOG_DIR/$sample.$tool.log" 2>&1 && \
       profile_run "$rss" mob_recon ${MOB_DB_ARGS[@]+"${MOB_DB_ARGS[@]}"} --infile "$flye_dir/assembly.fasta" --outdir "$mob_dir" --num_threads "$FLYE_MOB_RECON_THREADS" --force >> "$LOG_DIR/$sample.$tool.log" 2>&1 && \
       bash "$ADAPT" "$mob_dir" "$flye_dir/assembly.fasta" "$pred" >> "$LOG_DIR/$sample.$tool.log" 2>&1; then
        s7_fingerprint "${fp[@]}" > "$done_file"
        s7_completed "$sample" "$tool" "$pred" "$note" "$start" "$rss"
    else
        rm -f "$pred" "$done_file"
        warn "$tool failed for $sample; see $LOG_DIR/$sample.$tool.log"
        s7_failed "$sample" "$tool" "see log" "$start" "$rss" "$LOG_DIR/$sample.$tool.log"
    fi
}

# --- Plassembler (hybrid: long reads + the short reads stage 1 downloaded) ----
#
# CIRCULARITY. See long_read_truth_eligible in scripts/lib.sh for the general
# policy (config/tool_capabilities.tsv: requires_independent_long_read_truth)
# this tool was originally built around: PlasBench's truth labels come from a
# complete long-read or hybrid assembly, so handing Plassembler the same long
# reads that produced that assembly would score it against its own input.
run_plassembler_for_sample() {
    local sample="$1" rdir="$RESULTS_DIR/$1"
    local tool="plassembler"
    local reads="$DATA_DIR/$1/$LONG_READS_FILE"
    local out_dir="$rdir/$tool" pred="$rdir/pred_$tool.plasmid.fasta" done_file="$rdir/.$tool.complete"
    mkdir -p "$rdir"

    # Short reads: whichever pair stage 1 produced for this sample.
    local r1 r2
    r1="$(first_raw_read "$DATA_DIR/$1" 1)"
    r2="$(first_raw_read "$DATA_DIR/$1" 2)"

    local eligibility
    if ! eligibility="$(long_read_truth_eligible "$tool" "$sample")"; then
        warn "  $tool: skipping $sample -- its truth assembly derives from these long reads (truth_technology=$eligibility)"
        warn "         Declare truth_independent_of_long_reads=yes for this sample, or set"
        warn "         PLASSEMBLER_ALLOW_CIRCULAR_TRUTH=1 to score it anyway (recorded in tool_status.tsv)."
        printf '%s\t%s\tskipped\t\tcircular truth: truth_technology=%s derives from the supplied long reads\t\t\n' \
            "$sample" "$tool" "$eligibility" >> "$STATUS"
        return
    fi

    # a finished result is reused before any input is asked for: `plasbench clean` may have removed the reads (docs/CLEANUP.md)
    local -a fp=(plassembler "PLASSEMBLER_CHROMOSOME_LENGTH PLASSEMBLER_DB" "$reads" "$r1" "$r2")
    if s7_reusable "$done_file" "$pred" "${fp[@]}"; then
        log "  $tool: reusing completed result for $sample"
        printf '%s\t%s\treused\t%s\tcompleted result reused\t\t\n' "$sample" "$tool" "$pred" >> "$STATUS"; return
    fi
    if [[ ! -s "$reads" ]]; then
        warn "  $tool: no long reads for $sample at $reads; skipped"
        printf '%s\t%s\tskipped\t\tlong-read FASTQ unavailable\t\t\n' "$sample" "$tool" >> "$STATUS"; return
    fi
    if [[ -z "$r1" || -z "$r2" ]]; then
        warn "  $tool: no paired short reads for $sample; skipped (Plassembler needs both)"
        printf '%s\t%s\tskipped\t\tpaired short reads unavailable\t\t\n' "$sample" "$tool" >> "$STATUS"; return
    fi
    if [[ ! -d "$PLASSEMBLER_DB" ]]; then
        warn "  $tool: database missing at $PLASSEMBLER_DB; skipped"
        warn "         Install it once with: bash env/download_plassembler_db.sh"
        printf '%s\t%s\tskipped\t\tPlassembler database missing at %s\t\t\n' "$sample" "$tool" "$PLASSEMBLER_DB" >> "$STATUS"; return
    fi

    rm -rf "$out_dir" "$pred" "$done_file"
    local start rss="$LOG_DIR/$sample.$tool.rss"; start=$(date +%s); rm -f "$rss"
    local note="hybrid long+short assembly"
    [[ "$eligibility" == "override" ]] && note="hybrid long+short assembly; PLASSEMBLER_ALLOW_CIRCULAR_TRUTH=1 -- truth may derive from these long reads"
    log "  $tool: hybrid assembly for $sample (chromosome length >= $PLASSEMBLER_CHROMOSOME_LENGTH)"

    if profile_run "$rss" plassembler run -d "$PLASSEMBLER_DB" \
            -l "$reads" -1 "$r1" -2 "$r2" -o "$out_dir" \
            -t "$PLASSEMBLER_THREADS" -c "$PLASSEMBLER_CHROMOSOME_LENGTH" -f \
            > "$LOG_DIR/$sample.$tool.log" 2>&1 && \
       bash "$HERE/../adapters/adapt_plassembler.sh" "$out_dir" "" "$pred" \
            >> "$LOG_DIR/$sample.$tool.log" 2>&1; then
        s7_fingerprint "${fp[@]}" > "$done_file"
        s7_completed "$sample" "$tool" "$pred" "$note" "$start" "$rss"
    else
        rm -f "$pred" "$done_file"
        warn "$tool failed for $sample; see $LOG_DIR/$sample.$tool.log"
        s7_failed "$sample" "$tool" "see log" "$start" "$rss" "$LOG_DIR/$sample.$tool.log"
    fi
}

# --- Hybracter (long-only and/or hybrid modes; both reuse PLASSEMBLER_DB) ----
#
# CIRCULARITY. See long_read_truth_eligible in scripts/lib.sh -- same policy
# as Flye+MOB-Recon and Plassembler above. Each mode is checked against its
# own registry row (hybracter_long / hybracter_hybrid), so its own override
# variable applies (HYBRACTER_LONG_ALLOW_CIRCULAR_TRUTH /
# HYBRACTER_HYBRID_ALLOW_CIRCULAR_TRUTH).
run_hybracter_for_sample() {
    local mode="$1" sample="$2"
    # A separate `local` statement: see for_sample's comment above on why
    # $tool cannot be referenced in the same `local` command that declares it.
    local tool="hybracter_$mode"
    local rdir="$RESULTS_DIR/$sample" reads="$DATA_DIR/$sample/$LONG_READS_FILE"
    local out_dir mob_dir pred done_file
    out_dir="$rdir/$tool"; pred="$rdir/pred_$tool.plasmid.fasta"; done_file="$rdir/.$tool.complete"
    mkdir -p "$rdir"

    local eligibility
    if ! eligibility="$(long_read_truth_eligible "$tool" "$sample")"; then
        warn "  $tool: skipping $sample -- its truth assembly derives from these long reads (truth_technology=$eligibility)"
        warn "         Declare truth_independent_of_long_reads=yes for this sample, or set"
        warn "         $(printf '%s' "$tool" | tr '[:lower:]' '[:upper:]')_ALLOW_CIRCULAR_TRUTH=1 to score it anyway (recorded in tool_status.tsv)."
        printf '%s\t%s\tskipped\t\tcircular truth: truth_technology=%s derives from the supplied long reads\t\t\n' \
            "$sample" "$tool" "$eligibility" >> "$STATUS"
        return
    fi

    # a finished result is reused before any input is asked for: `plasbench clean` may have removed the reads (docs/CLEANUP.md)
    local -a fp=(hybracter "HYBRACTER_CHROMOSOME_LENGTH PLASSEMBLER_DB" "$reads")
    [[ "$mode" == "hybrid" ]] && fp+=("$(first_raw_read "$DATA_DIR/$sample" 1)" "$(first_raw_read "$DATA_DIR/$sample" 2)")
    if s7_reusable "$done_file" "$pred" "${fp[@]}"; then
        log "  $tool: reusing completed result for $sample"
        printf '%s\t%s\treused\t%s\tcompleted result reused\t\t\n' "$sample" "$tool" "$pred" >> "$STATUS"; return
    fi
    if [[ ! -s "$reads" ]]; then
        warn "  $tool: no long reads for $sample at $reads; skipped"
        printf '%s\t%s\tskipped\t\tlong-read FASTQ unavailable\t\t\n' "$sample" "$tool" >> "$STATUS"; return
    fi

    local r1="" r2=""
    if [[ "$mode" == "hybrid" ]]; then
        r1="$(first_raw_read "$DATA_DIR/$sample" 1)"
        r2="$(first_raw_read "$DATA_DIR/$sample" 2)"
        if [[ -z "$r1" || -z "$r2" ]]; then
            warn "  $tool: no paired short reads for $sample; skipped (hybracter hybrid-single needs both)"
            printf '%s\t%s\tskipped\t\tpaired short reads unavailable\t\t\n' "$sample" "$tool" >> "$STATUS"; return
        fi
    fi
    if [[ ! -d "$PLASSEMBLER_DB" ]]; then
        warn "  $tool: database missing at $PLASSEMBLER_DB; skipped"
        warn "         Install it once with: bash env/download_plassembler_db.sh (Hybracter reuses it)"
        printf '%s\t%s\tskipped\t\tPlassembler database missing at %s\t\t\n' "$sample" "$tool" "$PLASSEMBLER_DB" >> "$STATUS"; return
    fi

    rm -rf "$out_dir" "$pred" "$done_file"
    local start rss="$LOG_DIR/$sample.$tool.rss"; start=$(date +%s); rm -f "$rss"
    local note="Hybracter $mode assembly"
    local override_var; override_var="$(printf '%s' "$tool" | tr '[:lower:]' '[:upper:]')_ALLOW_CIRCULAR_TRUTH"
    [[ "$eligibility" == "override" ]] && note="$note; ${override_var}=1 -- truth may derive from these long reads"
    log "  $tool: hybracter $mode-single for $sample (chromosome length >= $HYBRACTER_CHROMOSOME_LENGTH)"

    local ok=1
    if [[ "$mode" == "long" ]]; then
        profile_run "$rss" hybracter long-single -l "$reads" -d "$PLASSEMBLER_DB" \
                -c "$HYBRACTER_CHROMOSOME_LENGTH" -o "$out_dir" -t "$HYBRACTER_THREADS" -f \
                > "$LOG_DIR/$sample.$tool.log" 2>&1 || ok=0
    else
        profile_run "$rss" hybracter hybrid-single -l "$reads" -1 "$r1" -2 "$r2" -d "$PLASSEMBLER_DB" \
                -c "$HYBRACTER_CHROMOSOME_LENGTH" -o "$out_dir" -t "$HYBRACTER_THREADS" -f \
                > "$LOG_DIR/$sample.$tool.log" 2>&1 || ok=0
    fi
    if [[ "$ok" -eq 1 ]] && bash "$HERE/../adapters/adapt_hybracter.sh" "$out_dir" "" "$pred" \
            >> "$LOG_DIR/$sample.$tool.log" 2>&1; then
        s7_fingerprint "${fp[@]}" > "$done_file"
        s7_completed "$sample" "$tool" "$pred" "$note" "$start" "$rss"
    else
        rm -f "$pred" "$done_file"
        warn "$tool failed for $sample; see $LOG_DIR/$sample.$tool.log"
        s7_failed "$sample" "$tool" "see log" "$start" "$rss" "$LOG_DIR/$sample.$tool.log"
    fi
}

# --- Trycycler -> MOB-Recon (long-read only; a second path alongside
# Flye+MOB-Recon, since assembler choice materially affects plasmid
# completeness on ONT data) -------------------------------------------------
#
# CIRCULARITY. See long_read_truth_eligible in scripts/lib.sh -- same policy
# as every other tool in this stage.
#
# Trycycler is a RECONCILER, not an assembler: it takes several INDEPENDENT
# Flye assemblies of the same reads and merges them into one consensus
# assembly, which is then handed to MOB-Recon exactly like Flye's own single
# assembly is in for_sample() above (same adapter, same final step).
#
# A single cluster failing reconciliation, MSA, or consensus is a common,
# expected outcome on real ONT data (usually a small or repetitive replicon)
# -- per policy, that cluster is DROPPED and the sample still completes on
# whichever clusters survive, with the drop recorded in the status reason.
# Only a failure that leaves NOTHING to build a consensus assembly from (no
# clusters at all, or none survive) fails the whole sample, same as every
# other step here (subsampling, initial clustering, partitioning, MOB-Recon).
run_trycycler_mob_recon_for_sample() {
    local sample="$1"
    local tool="trycycler_mob_recon"
    local rdir="$RESULTS_DIR/$sample" reads="$DATA_DIR/$sample/$LONG_READS_FILE"
    local work_dir="$rdir/$tool" pred="$rdir/pred_$tool.plasmid.fasta" done_file="$rdir/.$tool.complete"
    mkdir -p "$rdir"

    local eligibility
    if ! eligibility="$(long_read_truth_eligible "$tool" "$sample")"; then
        warn "  $tool: skipping $sample -- its truth assembly derives from these long reads (truth_technology=$eligibility)"
        warn "         Declare truth_independent_of_long_reads=yes for this sample, or set"
        warn "         TRYCYCLER_MOB_RECON_ALLOW_CIRCULAR_TRUTH=1 to score it anyway (recorded in tool_status.tsv)."
        printf '%s\t%s\tskipped\t\tcircular truth: truth_technology=%s derives from the supplied long reads\t\t\n' \
            "$sample" "$tool" "$eligibility" >> "$STATUS"
        return
    fi
    # a finished result is reused before any input is asked for: `plasbench clean` may have removed the reads (docs/CLEANUP.md)
    local -a fp=(trycycler "TRYCYCLER_READ_TYPE TRYCYCLER_ASSEMBLY_COUNT TRYCYCLER_MEDAKA_POLISH" "$reads")
    if s7_reusable "$done_file" "$pred" "${fp[@]}"; then
        log "  $tool: reusing completed result for $sample"
        printf '%s\t%s\treused\t%s\tcompleted result reused\t\t\n' "$sample" "$tool" "$pred" >> "$STATUS"; return
    fi
    if [[ ! -s "$reads" ]]; then
        warn "  $tool: no long reads for $sample at $reads; skipped"
        printf '%s\t%s\tskipped\t\tlong-read FASTQ unavailable\t\t\n' "$sample" "$tool" >> "$STATUS"; return
    fi

    rm -rf "$work_dir" "$pred" "$done_file"; mkdir -p "$work_dir"
    local start rss="$LOG_DIR/$sample.$tool.rss"; start=$(date +%s); rm -f "$rss"
    local runlog="$LOG_DIR/$sample.$tool.log"; : > "$runlog"
    local note="Trycycler consensus ($TRYCYCLER_ASSEMBLY_COUNT independent assemblies) plus MOB-Recon"
    [[ "$eligibility" == "override" ]] && note="$note; TRYCYCLER_MOB_RECON_ALLOW_CIRCULAR_TRUTH=1 -- truth may derive from these long reads"

    fail_sample() {
        rm -f "$pred" "$done_file"
        warn "$tool failed for $sample: $1; see $runlog"
        s7_failed "$sample" "$tool" "see log: $1" "$start" "$rss" "$runlog"
    }

    log "  $tool: subsampling $sample into $TRYCYCLER_ASSEMBLY_COUNT independent read set(s) ..."
    if ! profile_run "$rss" trycycler subsample --reads "$reads" --out_dir "$work_dir/subsampled" \
            --count "$TRYCYCLER_ASSEMBLY_COUNT" --threads "$TRYCYCLER_THREADS" >> "$runlog" 2>&1; then
        fail_sample "subsampling"; return
    fi
    shopt -s nullglob
    local subfiles=("$work_dir"/subsampled/sample_*.fastq*)
    shopt -u nullglob
    if [[ "${#subfiles[@]}" -eq 0 ]]; then
        fail_sample "no subsampled read sets produced"; return
    fi

    # Assemble each subsample independently with Flye, then rename into
    # Trycycler's expected flat assemblies/<name>.fasta+.gfa layout.
    mkdir -p "$work_dir/assemblies"
    local subfile base
    for subfile in "${subfiles[@]}"; do
        base="$(basename "$subfile")"; base="${base%.gz}"; base="${base%.*}"
        log "  $tool: Flye ($TRYCYCLER_READ_TYPE) for $sample/$base ..."
        if ! profile_run "$rss" flye "--$TRYCYCLER_READ_TYPE" "$subfile" --out-dir "$work_dir/flye_$base" \
                --threads "$TRYCYCLER_THREADS" >> "$runlog" 2>&1; then
            fail_sample "independent assembly $base"; return
        fi
        cp "$work_dir/flye_$base/assembly.fasta" "$work_dir/assemblies/$base.fasta"
        [[ -f "$work_dir/flye_$base/assembly_graph.gfa" ]] && cp "$work_dir/flye_$base/assembly_graph.gfa" "$work_dir/assemblies/$base.gfa"
    done

    if ! profile_run "$rss" trycycler cluster --assemblies "$work_dir"/assemblies/*.fasta --reads "$reads" \
            --out_dir "$work_dir/cluster" --threads "$TRYCYCLER_THREADS" >> "$runlog" 2>&1; then
        fail_sample "clustering"; return
    fi
    shopt -s nullglob
    local all_clusters=("$work_dir"/cluster/cluster_*)
    shopt -u nullglob
    if [[ "${#all_clusters[@]}" -eq 0 ]]; then
        fail_sample "clustering produced no clusters"; return
    fi

    # Per-cluster reconcile + MSA. A cluster failing either step is DROPPED,
    # not a sample failure -- see the function header comment.
    local survivors=() dropped=() cdir
    for cdir in "${all_clusters[@]}"; do
        if profile_run "$rss" trycycler reconcile --reads "$reads" --cluster_dir "$cdir" >> "$runlog" 2>&1 && \
           profile_run "$rss" trycycler msa --cluster_dir "$cdir" >> "$runlog" 2>&1; then
            survivors+=("$cdir")
        else
            dropped+=("$(basename "$cdir")")
            warn "  $tool: $(basename "$cdir") did not reconcile for $sample; dropped, continuing with the rest"
        fi
    done
    if [[ "${#survivors[@]}" -eq 0 ]]; then
        fail_sample "no cluster reconciled"; return
    fi

    if ! profile_run "$rss" trycycler partition --reads "$reads" --cluster_dirs "${survivors[@]}" >> "$runlog" 2>&1; then
        fail_sample "read partitioning"; return
    fi

    # Per-cluster consensus (+ optional Medaka polish). Same drop-not-fail
    # policy as reconcile/MSA above.
    local consensus_files=() final
    for cdir in "${survivors[@]}"; do
        if ! profile_run "$rss" trycycler consensus --cluster_dir "$cdir" >> "$runlog" 2>&1; then
            dropped+=("$(basename "$cdir") (consensus)")
            warn "  $tool: $(basename "$cdir") failed at consensus for $sample; dropped, continuing with the rest"
            continue
        fi
        final="$cdir/7_final_consensus.fasta"
        if [[ "${TRYCYCLER_MEDAKA_POLISH:-0}" -eq 1 ]]; then
            if profile_run "$rss" medaka_consensus -i "$cdir/4_reads.fastq" -d "$final" \
                    -o "$cdir/medaka" -t "$TRYCYCLER_THREADS" >> "$runlog" 2>&1 \
                    && [[ -s "$cdir/medaka/consensus.fasta" ]]; then
                final="$cdir/medaka/consensus.fasta"
            else
                warn "  $tool: Medaka polish failed for $(basename "$cdir")/$sample; keeping the unpolished consensus"
            fi
        fi
        [[ -s "$final" ]] && consensus_files+=("$final")
    done
    if [[ "${#consensus_files[@]}" -eq 0 ]]; then
        fail_sample "no cluster reached consensus"; return
    fi

    local combined="$work_dir/consensus_assembly.fasta"
    cat "${consensus_files[@]}" > "$combined"
    local mob_dir="$work_dir/mob_recon"
    if profile_run "$rss" mob_recon ${MOB_DB_ARGS[@]+"${MOB_DB_ARGS[@]}"} --infile "$combined" --outdir "$mob_dir" --num_threads "$TRYCYCLER_THREADS" --force >> "$runlog" 2>&1 && \
       bash "$HERE/../adapters/adapt_mob_recon.sh" "$mob_dir" "$combined" "$pred" >> "$runlog" 2>&1; then
        s7_fingerprint "${fp[@]}" > "$done_file"
        [[ "${#dropped[@]}" -gt 0 ]] && note="$note; dropped ${#dropped[@]} of ${#all_clusters[@]} cluster(s): ${dropped[*]}"
        s7_completed "$sample" "$tool" "$pred" "$note" "$start" "$rss"
    else
        fail_sample "MOB-Recon on the consensus assembly"
    fi
}

while IFS=$'\t' read -r -u 3 SAMPLE _; do
    [[ -z "${SAMPLE:-}" ]] && continue
    [[ "${RUN_FLYE_MOB_RECON:-0}" -eq 1 ]] && for_sample "$SAMPLE"
    [[ "${RUN_PLASSEMBLER:-0}" -eq 1 ]] && run_plassembler_for_sample "$SAMPLE"
    [[ "${RUN_HYBRACTER_LONG:-0}" -eq 1 ]] && run_hybracter_for_sample long "$SAMPLE"
    [[ "${RUN_HYBRACTER_HYBRID:-0}" -eq 1 ]] && run_hybracter_for_sample hybrid "$SAMPLE"
    [[ "${RUN_TRYCYCLER_MOB_RECON:-0}" -eq 1 ]] && run_trycycler_mob_recon_for_sample "$SAMPLE"
    true
done 3< <(read_samples "$SAMPLE_SHEET")

# one row per sample and tool (stage 4 may have kept an earlier long-read row): the last one wins
if [[ -f "$STATUS" ]]; then
    awk -F'\t' 'NR == 1 { head = $0; next } { k = $1 FS $2; if (!(k in row)) order[++n] = k; row[k] = $0 } END { print head; for (i = 1; i <= n; i++) print row[order[i]] }' "$STATUS" > "$STATUS.tmp" && mv -f "$STATUS.tmp" "$STATUS"
fi

log "Stage 7 complete."
# Each tool's analysis_track (config/tool_capabilities.tsv) is read per-tool
# by stage 5, so a single default 'plasbench run' (stages 0-7 in one pass)
# scores every enabled tool -- short-read, long-read, and hybrid -- under its
# own correct track already; no separate scoring invocation is needed.
true
