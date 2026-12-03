#!/usr/bin/env bash
# The metagenomic workflow: reads (or an assembly) to a scored community report. Stage numbers mirror the isolate track:
#   0  check the tools the selected stages need
#   3  quality-trim and assemble each community (skipped when the sheet gives assembly_fasta)
#   2  build contig truth from replicons_tsv (runs after 3: it labels the contigs of that assembly)
#   4  run the selected tools and normalize their output to <predictions>/<tool>/<community>.*.tsv
#   5  score against the truth          6  rebuild the report
#
# Settings (environment; `plasbench run --mode meta` sets them):
#   META_SHEET            community sheet (required)       RESULTS_DIR / LOG_DIR / THREADS / MEMORY_GB   as for isolate runs
#   META_STAGES           default "0 3 2 4 5"              META_ASSEMBLER   metaspades (default) or megahit
#   META_TOOLS            space-separated: genomad metaplasmidspades scapp genomad_contigs flye_circular metabat2_genomad plasmaag
#   META_PREDICTIONS      folder of your own <tool>/<community>.*.tsv tables to score beside the tools run here
#   META_QC               1 (default) trims short reads with fastp when it is installed
#   FORCE_RERUN_TOOLS     1 redoes finished steps
# A finished step leaves a .done file holding a signature of its inputs and settings; the same signature means the step is reused (resume).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
source "$ROOT/config/config.sh"
source "$HERE/lib.sh"
PY="$ROOT/python"
ADAPT="$ROOT/adapters"

META_SHEET="${META_SHEET:?META_SHEET (the community sheet) is required}"
META_STAGES="${META_STAGES:-0 3 2 4 5}"
META_ASSEMBLER="${META_ASSEMBLER:-metaspades}"
META_TOOLS="${META_TOOLS:-}"
META_PREDICTIONS="${META_PREDICTIONS:-}"
META_QC="${META_QC:-1}"
FORCE="${FORCE_RERUN_TOOLS:-0}"
WORK="$RESULTS_DIR/community"
PRED="$RESULTS_DIR/predictions"
STATUS="$RESULTS_DIR/meta_tool_status.tsv"
GENOMAD_THREADS="${GENOMAD_THREADS:-$THREADS}"

KNOWN_TOOLS="genomad metaplasmidspades scapp genomad_contigs flye_circular metabat2_genomad plasmaag"
for tool in $META_TOOLS; do
    [[ " $KNOWN_TOOLS " == *" $tool "* ]] || die "unknown metagenomic tool '$tool' (known: $KNOWN_TOOLS)"
done
[[ "$META_ASSEMBLER" == "metaspades" || "$META_ASSEMBLER" == "megahit" ]] || die "META_ASSEMBLER must be metaspades or megahit"
for stage in $META_STAGES; do
    [[ " 0 2 3 4 5 6 " == *" $stage "* ]] || die "unknown metagenomic stage '$stage' (use 0 2 3 4 5 6)"
done
wants() { [[ " $META_STAGES " == *" $1 "* ]]; }
uses() { [[ " $META_TOOLS " == *" $1 "* ]]; }

mkdir -p "$WORK" "$PRED" "$LOG_DIR"
init_run_tmp
acquire_run_lock "metagenomic workflow"
PLAN="$RUN_TMP_DIR/plan"
python3 "$PY/meta_workflow.py" plan --manifest "$META_SHEET" > "$PLAN" || die "the community sheet cannot be used (see above)"
[[ -s "$PLAN" ]] || die "the community sheet lists no communities"

# Peak memory of a tool, when GNU time is here: MEASURE prefixes the tool's own command; the largest value of the step is kept.
TIME_BIN="${PLASBENCH_TIME_BIN:-/usr/bin/time}"
RSS_FILE="$RUN_TMP_DIR/rss"
MEASURE=()
if "$TIME_BIN" -f %M -o "$RSS_FILE" true >/dev/null 2>&1; then MEASURE=("$TIME_BIN" -a -o "$RSS_FILE" -f %M); fi
peak_mb() { [[ -s "$RSS_FILE" ]] && awk '/^[0-9]+$/ && $1>m {m=$1} END {if (m) printf "%d", m/1024}' "$RSS_FILE" || true; }

# tool versions go beside the results, so a replay can say what changed
record_versions() {
    local out="$RESULTS_DIR/meta_tool_versions.tsv" name flag
    printf 'program\tversion\n' > "$out"
    for name in spades.py megahit flye minimap2 fastp genomad metabat2 scapp; do
        have "$name" || continue
        flag="--version"; [[ "$name" == "metabat2" ]] && flag="-h"
        printf '%s\t%s\n' "$name" "$("$name" $flag 2>&1 </dev/null | grep -iE 'version|[0-9]+\.[0-9]+' | head -1 | tr '\t' ' ' || true)" >> "$out"
    done
    [[ -d "${GENOMAD_DB:-}/genomad_db" ]] && printf 'genomad_db\t%s\n' "$(cat "$GENOMAD_DB/genomad_db/version.txt" 2>/dev/null || echo unknown)" >> "$out"
}

# MIN_FREE_GB (default 5) must be free where the results go before an assembly starts
disk_check() {
    local need="${MIN_FREE_GB:-5}" free
    free="$(df -Pk "$RESULTS_DIR" | awk 'NR==2 {printf "%d", $4/1048576}')"
    [[ "$free" -ge "$need" ]] || die "only ${free} GB free under $RESULTS_DIR; at least ${need} GB is wanted before assembly (MIN_FREE_GB)"
}

# signature SETTINGS FILE...: settings plus size and modification time of every input
signature() {
    printf '%s' "$1"; shift
    local f
    for f in "$@"; do [[ -n "$f" ]] && printf '|%s:%s:%s' "$f" "$(pb_file_size "$f")" "$(pb_file_mtime "$f")"; done
    printf '\n'
}
reusable() { [[ "$FORCE" != "1" && -f "$1" && "$(cat "$1")" == "$2" ]]; }
split_commas() { local IFS=,; read -r -a SPLIT <<< "$1"; }

# ---- stage 0 --------------------------------------------------------------------------------------------------------------------------
stage_check() {
    local missing=() community regime r1 r2 long ltype assembly _graph replicons truth
    while IFS=$'\x1f' read -r community regime r1 r2 long ltype assembly _graph replicons truth; do
        if wants 3 && [[ -z "$assembly" ]]; then
            if [[ -n "$long" ]]; then have flye || missing+=("flye")
            elif [[ "$META_ASSEMBLER" == "megahit" ]]; then have megahit || missing+=("megahit")
            else have spades.py || missing+=("spades.py"); fi
        fi
        if wants 2 && [[ -n "$replicons" && -z "$truth" ]]; then have minimap2 || missing+=("minimap2"); fi
    done < "$PLAN"
    if wants 4; then
        if uses genomad || uses genomad_contigs || uses flye_circular || uses metabat2_genomad; then
            have genomad || missing+=("genomad")
            [[ -d "${GENOMAD_DB:-}/genomad_db" ]] || missing+=("geNomad database ($GENOMAD_DB/genomad_db; run env/download_genomad_db.sh)")
        fi
        if uses metaplasmidspades; then have spades.py || missing+=("spades.py"); have minimap2 || missing+=("minimap2"); fi
        if uses scapp; then have scapp || missing+=("scapp"); have minimap2 || missing+=("minimap2"); fi
        if uses metabat2_genomad; then have metabat2 || missing+=("metabat2"); fi
        if uses plasmaag; then [[ -d "${PLASMAAG_OUTPUT_DIR:-}" ]] || missing+=("PLASMAAG_OUTPUT_DIR (PlasMAAG is run outside PlasBench)"); fi
    fi
    if [[ "${#missing[@]}" -gt 0 ]]; then
        die "missing for the selected stages and tools: $(printf '%s\n' "${missing[@]}" | sort -u | paste -sd ';' -). Install with: plasbench install-tools metagenomics"
    fi
    log "stage 0: every tool needed by stages [$META_STAGES] is available"
}

# ---- stage 3 --------------------------------------------------------------------------------------------------------------------------
# reads_for COMMUNITY R1_CSV R2_CSV: sets READS_1 and READS_2 to one trimmed (or concatenated) pair for the community
reads_for() {
    local community="$1" r1="$2" r2="$3" dir="$WORK/$1/qc" sig files1 files2
    mkdir -p "$dir"
    split_commas "$r1"; files1=("${SPLIT[@]}")
    split_commas "$r2"; files2=("${SPLIT[@]}")
    READS_1="${files1[0]}"; READS_2="${files2[0]}"
    sig="$(signature "qc=$META_QC" "${files1[@]}" "${files2[@]}")"
    if [[ "${#files1[@]}" -gt 1 ]]; then
        READS_1="$dir/pooled_1.fastq.gz"; READS_2="$dir/pooled_2.fastq.gz"
        if ! reusable "$dir/pool.done" "$sig"; then
            log "  $community: pooling ${#files1[@]} samples for co-assembly"
            : > "$READS_1"; : > "$READS_2"
            local i
            for i in "${!files1[@]}"; do
                case "${files1[$i]}" in *.gz) cat "${files1[$i]}" >> "$READS_1"; cat "${files2[$i]}" >> "$READS_2" ;;
                    *) gzip -c "${files1[$i]}" >> "$READS_1"; gzip -c "${files2[$i]}" >> "$READS_2" ;; esac
            done
            printf '%s\n' "$sig" > "$dir/pool.done"
        fi
    fi
    if [[ "$META_QC" == "1" ]] && have fastp; then
        if ! reusable "$dir/qc.done" "$sig"; then
            run_with_heartbeat "fastp $community" awake_timeout "${TOOL_TIMEOUT_SECONDS:-0}" fastp -i "$READS_1" -I "$READS_2" \
                -o "$dir/trimmed_1.fastq.gz" -O "$dir/trimmed_2.fastq.gz" -j "$dir/fastp.json" -h "$dir/fastp.html" -w "$(( THREADS < 16 ? THREADS : 16 ))" \
                > "$LOG_DIR/meta_${community}_fastp.log" 2>&1 || die "$community: fastp failed (see $LOG_DIR/meta_${community}_fastp.log)"
            printf '%s\n' "$sig" > "$dir/qc.done"
        fi
        READS_1="$dir/trimmed_1.fastq.gz"; READS_2="$dir/trimmed_2.fastq.gz"
    fi
}

assemble_one() {
    local community="$1" r1="$2" r2="$3" long="$4" ltype="$5" dir="$WORK/$1/assembly" sig label raw log_file
    mkdir -p "$dir"
    log_file="$LOG_DIR/meta_${community}_assembly.log"
    split_commas "${long:-${r1},${r2}}"
    if [[ -n "$long" ]]; then label="flye --meta --$ltype"; else label="$META_ASSEMBLER"; fi
    sig="$(signature "$label;qc=$META_QC;threads_independent" "${SPLIT[@]}")"
    if reusable "$dir/assembly.done" "$sig" && [[ -s "$dir/assembly.fasta" ]]; then
        log "  $community: assembly already made; reusing it"; return 0
    fi
    disk_check
    rm -f "$dir/assembly.done" "$dir/assembly.fasta" "$dir/assembly_graph.gfa" "$dir/assembly_graph.fastg"
    raw="$dir/raw"; rm -rf "$raw"
    run_event isolate_step "isolate=$community" "step=assemble"
    if [[ -n "$long" ]]; then
        run_with_heartbeat "flye --meta $community" awake_timeout "${TOOL_TIMEOUT_SECONDS:-0}" flye --meta "--$ltype" "${SPLIT[@]}" \
            --out-dir "$raw" --threads "$THREADS" > "$log_file" 2>&1 || die "$community: flye failed (see $log_file)"
        cp "$raw/assembly.fasta" "$dir/assembly.fasta"
        cp "$raw/assembly_graph.gfa" "$dir/assembly_graph.gfa"
        cp "$raw/assembly_info.txt" "$dir/assembly_info.txt"
    else
        reads_for "$community" "$r1" "$r2"
        if [[ "$META_ASSEMBLER" == "megahit" ]]; then
            run_with_heartbeat "megahit $community" awake_timeout "${TOOL_TIMEOUT_SECONDS:-0}" megahit -1 "$READS_1" -2 "$READS_2" -o "$raw" \
                -t "$THREADS" > "$log_file" 2>&1 || die "$community: megahit failed (see $log_file)"
            awk '/^>/{print $1; next}{print}' "$raw/final.contigs.fa" > "$dir/assembly.fasta"
        else
            run_with_heartbeat "metaSPAdes $community" awake_timeout "${TOOL_TIMEOUT_SECONDS:-0}" spades.py --meta -1 "$READS_1" -2 "$READS_2" \
                -o "$raw" -t "$THREADS" -m "$MEMORY_GB" > "$log_file" 2>&1 || die "$community: metaSPAdes failed (see $log_file)"
            cp "$raw/contigs.fasta" "$dir/assembly.fasta"
            cp "$raw/assembly_graph.fastg" "$dir/assembly_graph.fastg"
            [[ -f "$raw/assembly_graph_with_scaffolds.gfa" ]] && cp "$raw/assembly_graph_with_scaffolds.gfa" "$dir/assembly_graph.gfa"
        fi
    fi
    [[ -s "$dir/assembly.fasta" ]] || die "$community: the assembly is empty (see $log_file)"
    printf '%s\n' "$label" > "$dir/assembler.txt"
    printf '%s\n' "$sig" > "$dir/assembly.done"
}

# Per-sample depth for a community assembled from several samples: the coverage table is evidence for binners; MetaBAT2 reads the depth file.
coverage_for() {  # community assembly r1_csv r2_csv
    local community="$1" assembly="$2" dir="$WORK/$1/coverage" sig i args=() files1 files2
    [[ -n "$3" ]] || return 0
    split_commas "$3"; files1=("${SPLIT[@]}")
    split_commas "$4"; files2=("${SPLIT[@]}")
    mkdir -p "$dir"
    sig="$(signature coverage "$assembly" "${files1[@]}" "${files2[@]}")"
    if reusable "$dir/.done" "$sig"; then return 0; fi
    for i in "${!files1[@]}"; do args+=(--sample "sample$(( i + 1 )),${files1[$i]},${files2[$i]}"); done
    python3 "$PY/metagenomics.py" coverage --assembly "$assembly" "${args[@]}" --out "$dir/coverage.tsv" --metabat-depth "$dir/depth.txt" \
        --threads "$THREADS" > "$LOG_DIR/meta_${community}_coverage.log" 2>&1 || return 1
    printf '%s\n' "$sig" > "$dir/.done"
}

# ---- stage 4 --------------------------------------------------------------------------------------------------------------------------
set_status() {  # community tool status note
    [[ -f "$STATUS" ]] || printf 'sample\ttool\tstatus\tseconds\tnote\tpeak_rss_mb\n' > "$STATUS"
    awk -F'\t' -v c="$1" -v t="$2" 'NR==1 || !($1==c && $2==t)' "$STATUS" > "$STATUS.part"
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "${4:-0}" "${5:-}" "${6:-}" >> "$STATUS.part"
    mv "$STATUS.part" "$STATUS"
}

# genomad_for COMMUNITY ASSEMBLY: runs geNomad once per community and writes its normalized classification; every geNomad-based tool uses it
genomad_for() {
    local community="$1" assembly="$2" dir="$WORK/$1/raw/genomad" sig
    sig="$(signature "genomad;db=$GENOMAD_DB/genomad_db" "$assembly")"
    GENOMAD_OUT="$dir"
    if reusable "$dir/.done" "$sig"; then return 0; fi
    rm -rf "$dir"; mkdir -p "$dir"
    cp "$assembly" "$dir/assembly.fasta"
    run_with_heartbeat "genomad $community" awake_timeout "${TOOL_TIMEOUT_SECONDS:-0}" "${MEASURE[@]}" genomad end-to-end --cleanup --splits "${GENOMAD_SPLITS:-8}" \
        --threads "$GENOMAD_THREADS" "$dir/assembly.fasta" "$dir/out" "$GENOMAD_DB/genomad_db" > "$LOG_DIR/meta_${community}_genomad.log" 2>&1 || return 1
    printf '%s\n' "$sig" > "$dir/.done"
}

classification_of() {  # community assembly -> sets CLASSIFICATION (normalized geNomad calls, not a scored tool of its own)
    CLASSIFICATION="$WORK/$1/raw/genomad/classification.tsv"
    genomad_for "$1" "$2" || return 1
    python3 "$PY/normalize_metagenomic_classifier.py" --tool genomad --input "$GENOMAD_OUT/out/assembly_aggregated_classification/assembly_aggregated_classification.tsv" \
        --out "$CLASSIFICATION" >> "$LOG_DIR/meta_${1}_genomad.log" 2>&1
}

run_tool() {  # tool community assembly r1 r2 long   (returns non-zero when the tool failed)
    local tool="$1" community="$2" assembly="$3" r1="$4" r2="$5" long="$6"
    local raw="$WORK/$2/raw/$1" out="$PRED/$1" log_file="$LOG_DIR/meta_${2}_$1.log" adir="$WORK/$2/assembly"
    mkdir -p "$out"
    case "$tool" in
        genomad)
            classification_of "$community" "$assembly" || return 1
            bash "$ADAPT/adapt_meta_genomad.sh" "$GENOMAD_OUT/out" "$community" "$assembly" "$PRED" >> "$log_file" 2>&1 ;;
        genomad_contigs|flye_circular)
            classification_of "$community" "$assembly" || return 1
            local mode="all"
            if [[ "$tool" == "flye_circular" ]]; then
                [[ -f "$adir/assembly_info.txt" ]] || { echo "flye_circular needs a long-read assembly made by this workflow" >> "$log_file"; return 3; }
                mode="$adir/assembly_info.txt"
            fi
            python3 "$PY/meta_baselines.py" --tool "$tool" --classification "$CLASSIFICATION" --assembly "$assembly" --circular-info "$mode" \
                --out "$out/$community.bins.tsv" >> "$log_file" 2>&1 ;;
        metaplasmidspades)
            [[ -n "$r1" ]] || { echo "metaplasmidspades needs short reads" >> "$log_file"; return 3; }
            reads_for "$community" "$r1" "$r2"
            rm -rf "$raw"; mkdir -p "$raw"
            run_with_heartbeat "metaplasmidSPAdes $community" awake_timeout "${TOOL_TIMEOUT_SECONDS:-0}" "${MEASURE[@]}" spades.py --metaplasmid -1 "$READS_1" -2 "$READS_2" \
                -o "$raw/out" -t "$THREADS" -m "$MEMORY_GB" > "$log_file" 2>&1 || return 1
            bash "$ADAPT/adapt_meta_metaplasmidspades.sh" "$raw/out" "$community" "$assembly" "$PRED" >> "$log_file" 2>&1 ;;
        scapp)
            [[ -n "$r1" && -f "$adir/assembly_graph.fastg" ]] || { echo "scapp needs short reads and a metaSPAdes assembly made by this workflow" >> "$log_file"; return 3; }
            reads_for "$community" "$r1" "$r2"
            rm -rf "$raw"; mkdir -p "$raw"
            run_with_heartbeat "scapp $community" awake_timeout "${TOOL_TIMEOUT_SECONDS:-0}" "${MEASURE[@]}" scapp -g "$adir/assembly_graph.fastg" -o "$raw/out" \
                -r1 "$READS_1" -r2 "$READS_2" -p "$THREADS" > "$log_file" 2>&1 || return 1
            bash "$ADAPT/adapt_meta_scapp.sh" "$raw/out" "$community" "$assembly" "$PRED" >> "$log_file" 2>&1 ;;
        metabat2_genomad)
            classification_of "$community" "$assembly" || return 1
            rm -rf "$raw"; mkdir -p "$raw/bins"
            local depth_args=()
            if [[ -n "$r1" ]]; then
                coverage_for "$community" "$assembly" "$r1" "$r2" || return 1
                depth_args=(-a "$WORK/$community/coverage/depth.txt")
            fi
            run_with_heartbeat "metabat2 $community" awake_timeout "${TOOL_TIMEOUT_SECONDS:-0}" "${MEASURE[@]}" metabat2 -i "$assembly" -o "$raw/bins/bin" --saveCls --noBinOut --seed 1 \
                "${depth_args[@]}" -m 1500 -t "$THREADS" > "$log_file" 2>&1 || return 1
            # MetaBAT2 writes <out>.MemberMatrix.txt (ContigName, ClusterId); 0 is unbinned, and every unbinned contig is its own candidate.
            # This function is called with `||`, which switches `set -e` off inside it: every step that can fail says so itself.
            [[ -s "$raw/bins/bin.MemberMatrix.txt" ]] || { echo "MetaBAT2 wrote no bin.MemberMatrix.txt: failed run" >> "$log_file"; return 1; }
            awk -F'\t' 'NR > 1 { b = ($2 == 0 ? "single_" $1 : "bin_" $2); print b "\t" $1 }' "$raw/bins/bin.MemberMatrix.txt" > "$raw/clusters.tsv" || return 1
            python3 "$PY/metagenomics.py" bin-classifier --clusters "$raw/clusters.tsv" --classification "$CLASSIFICATION" --assembly "$assembly" \
                --tool "$tool" --out "$out/$community.bins.tsv" >> "$log_file" 2>&1 ;;
        plasmaag)
            bash "$ADAPT/adapt_meta_plasmaag.sh" "$PLASMAAG_OUTPUT_DIR" "$community" "$assembly" "$PRED" >> "$log_file" 2>&1 ;;
    esac
}

stage_tools() {
    local community regime r1 r2 long ltype assembly _graph replicons truth tool started rc
    while IFS=$'\x1f' read -r community regime r1 r2 long ltype assembly _graph replicons truth <&3; do
        assembly="${assembly:-$WORK/$community/assembly/assembly.fasta}"
        [[ -s "$assembly" ]] || die "$community: no assembly (run stage 3, or give assembly_fasta in the sheet)"
        if [[ "$regime" == "multisample" && "$r1" == *,* ]]; then
            if have minimap2; then coverage_for "$community" "$assembly" "$r1" "$r2" </dev/null || warn "$community: per-sample coverage failed (see logs)"; fi
        fi
        for tool in $META_TOOLS; do
            mkdir -p "$PRED/$tool"
            rm -f "$PRED/$tool/$community.failed"
            run_event isolate_step "isolate=$community" "step=$tool"
            log "  $community: $tool"
            started="$(date +%s)"; rc=0
            rm -f "$RSS_FILE"
            run_tool "$tool" "$community" "$assembly" "$r1" "$r2" "$long" </dev/null || rc=$?
            if [[ "$rc" -eq 0 ]]; then
                set_status "$community" "$tool" ok "$(( $(date +%s) - started ))" "" "$(peak_mb)"
            else
                # A failure is recorded as a failure, never as "no plasmids": the stale table (if any) is removed and the scorer sees the marker.
                rm -f "$PRED/$tool/$community.bins.tsv" "$PRED/$tool/$community.classification.tsv"
                local note="failed (exit $rc); see logs/meta_${community}_${tool}.log"
                [[ "$rc" -eq 3 ]] && note="not applicable to this community or output missing; see logs/meta_${community}_${tool}.log"
                printf '%s\n' "$note" > "$PRED/$tool/$community.failed"
                set_status "$community" "$tool" failed "$(( $(date +%s) - started ))" "$note"
                warn "$community: $tool $note"
            fi
        done
    done 3< "$PLAN"
}

stage_assemble() {
    local community regime r1 r2 long ltype assembly _graph replicons truth
    while IFS=$'\x1f' read -r community regime r1 r2 long ltype assembly _graph replicons truth <&3; do
        if [[ -n "$assembly" ]]; then log "  $community: using the assembly named in the sheet"; continue; fi
        assemble_one "$community" "$r1" "$r2" "$long" "$ltype" </dev/null
    done 3< "$PLAN"
}

stage_truth() {
    local community regime r1 r2 long ltype assembly _graph replicons truth out sig
    while IFS=$'\x1f' read -r community regime r1 r2 long ltype assembly _graph replicons truth <&3; do
        [[ -n "$replicons" && -z "$truth" ]] || continue
        assembly="${assembly:-$WORK/$community/assembly/assembly.fasta}"
        [[ -s "$assembly" ]] || die "$community: no assembly to build truth for (run stage 3 first)"
        out="$WORK/$community/truth/truth_contigs.tsv"
        sig="$(signature truth "$assembly" "$replicons")"
        if reusable "$WORK/$community/truth/.done" "$sig" && [[ -s "$out" ]]; then log "  $community: truth already built; reusing it"; continue; fi
        mkdir -p "$(dirname "$out")"
        run_event isolate_step "isolate=$community" "step=truth"
        python3 "$PY/metagenomics.py" build-truth --assembly "$assembly" --replicons "$replicons" --out "$out" --threads "$THREADS" </dev/null \
            || die "$community: building truth failed"
        printf '%s\n' "$sig" > "$WORK/$community/truth/.done"
    done 3< "$PLAN"
}

stage_score() {
    local sheet="$RESULTS_DIR/metagenomics.run_sheet.tsv" community_dir
    python3 "$PY/meta_workflow.py" sheet --manifest "$META_SHEET" --results-dir "$RESULTS_DIR" --out "$sheet" || die "could not write the run sheet"
    if [[ -n "$META_PREDICTIONS" ]]; then
        [[ -d "$META_PREDICTIONS" ]] || die "META_PREDICTIONS is not a folder: $META_PREDICTIONS"
        for community_dir in "$META_PREDICTIONS"/*/; do
            [[ -d "$community_dir" ]] || continue
            local name; name="$(basename "$community_dir")"
            uses "$name" && die "your predictions folder '$name' has the same name as a tool run here; rename it"
            rm -rf "${PRED:?}/$name"; cp -R "$community_dir" "$PRED/$name"
        done
    fi
    if ! compgen -G "$PRED/*/*.bins.tsv" > /dev/null && ! compgen -G "$PRED/*/*.classification.tsv" > /dev/null; then
        die "nothing to score: no tool produced a table. Select tools (--tool) or give a predictions folder (-p); failures are in $STATUS"
    fi
    python3 "$PY/metagenomics.py" score --manifest "$sheet" --predictions-dir "$PRED" --out-dir "$RESULTS_DIR" || die "scoring failed"
}

run_stage() {  # number label function
    wants "$1" || return 0
    log "=== metagenomic stage $1: $2 ==="
    stage_timing_begin "$1"
    "$3"
}

record_versions
run_stage 0 "check tools" stage_check
run_stage 3 "assemble" stage_assemble
run_stage 2 "build truth" stage_truth
run_stage 4 "run tools" stage_tools
run_stage 5 "score and report" stage_score
if wants 6 && ! wants 5; then
    python3 "$PY/metagenomics.py" report --manifest "$RESULTS_DIR/metagenomics.run_sheet.tsv" --results-dir "$RESULTS_DIR" || die "report failed"
fi
log "metagenomic workflow finished: $RESULTS_DIR"
