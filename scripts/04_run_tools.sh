#!/usr/bin/env bash
# Stage 4 — run each enabled plasmid-reconstruction tool on the sample, then
# use its adapter to write a standardized predicted-plasmid FASTA:
#     results/<sample>/pred_<tool>.plasmid.fasta
#
# Parallelism (see config/config.sh): MAX_PARALLEL_SAMPLES runs several
# samples' tool sets at once; MAX_PARALLEL_TOOLS runs mob_recon, platon,
# plasmidspades, and gplas2_external for the SAME sample concurrently, since
# they are independent given the same assembly. gplas2_mob is the one
# exception -- it needs MOB-recon's own membership output as its classifier
# seed -- so it always waits for that sample's mob_recon to finish first,
# however many tool slots are configured. Both default to 1, which is
# exactly today's one-sample-at-a-time, one-tool-at-a-time behavior.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/lib.sh"
ADAPT="$HERE/../adapters"
# shellcheck source=adapters/_gplas_predict.sh
source "$ADAPT/_gplas_predict.sh"
# Pre-registration gate (python/freeze_prereg.py): with REQUIRE_PREREG=1 no tool
# runs until config/prereg.lock.json matches config/prereg.tsv, no parameter is
# TO_FIX, and no config variable departs from its pre-registered value.
if [[ "${REQUIRE_PREREG:-0}" == "1" ]]; then
    python3 "$HERE/../python/freeze_prereg.py" --verify --require-fixed --check-env \
        --prereg "${PREREG_FILE:-$HERE/../config/prereg.tsv}" --lock "${PREREG_LOCK:-$HERE/../config/prereg.lock.json}" \
        || die "pre-registration check failed (REQUIRE_PREREG=1); freeze it with: plasbench analysis freeze-prereg --write"
fi
STATUS="$RESULTS_DIR/tool_status.tsv"
mkdir -p "$RESULTS_DIR" "$LOG_DIR"
acquire_run_lock "stage 4 (run tools)"
tool_timeout_notice
stage_timing_begin 4
[[ -f "$SAMPLE_SHEET" ]] || die "stage 4: the sample sheet $SAMPLE_SHEET does not exist"
[[ -n "$(read_samples "$SAMPLE_SHEET")" ]] || die "stage 4: the sample sheet $SAMPLE_SHEET lists no samples, so there is nothing to run (fill in the cohort, or run stages 1-3 first)"
# GNU time for peak memory; PLASBENCH_TIME_BIN overrides the path (the tests point it at nothing to prove the blank-memory note, AU-033)
TIME_BIN="${PLASBENCH_TIME_BIN:-/usr/bin/time}"; export TIME_BIN
# Which machine ran the tools (CPU model, cores, memory, OS; the host name is only hashed): runtimes from different machines are not comparable.
python3 "$HERE/../python/record_host.py" --out "$RESULTS_DIR/run_hosts.tsv" --stage 4 >/dev/null 2>&1 || true
[[ -x "$TIME_BIN" ]] || warn "$TIME_BIN is not installed: peak memory and CPU time cannot be measured; peak_rss_kb stays blank and tool_run_resources.tsv says so for each run"
# One notice naming every enabled tool that is not installed (they are recorded below as "skipped" with the reason, never silently dropped). `plasbench run` stops
# before this stage when tools are missing (stage 0, scripts/00_setup.sh); this covers stage 4 started on its own.
# TOOLS (scripts/lib.sh PLASBENCH_TOOLS) is the one list of tools: this notice, the no-contigs skip below, the status merge order and the "tools wanted" check all loop over it.
declare -A TOOL_EXECUTABLE=(
    [mob_recon]=mob_recon [gplas2_mob]=gplas [gplas2_external]=gplas [platon]=platon
    [plasmidspades]=plasmidspades.py [genomad]=genomad [plasme]=PLASMe.py [rfplasmid]=rfplasmid
    [plasmidhunter]=plasmidhunter [plasmer]=Plasmer [plascope]=plaScope.sh
    [plasgraph2]=plASgraph2_classify.py [plasmidec]=plasmidEC.sh
)
tool_executable() {   # the command a tool needs on PATH (empty when it has none: baselines, plasbin_flow)
    case "$1" in
        plsmd) printf '%s' "${PLSMD_CMD:-}" ;;
        plasmidec) printf '%s' "${PLASMIDEC_CMD:-${TOOL_EXECUTABLE[plasmidec]}}" ;;
        *) printf '%s' "${TOOL_EXECUTABLE[$1]:-}" ;;
    esac
}
missing_enabled=()
for t in "${PLASBENCH_TOOLS[@]}"; do
    exe="$(tool_executable "$t")"; exe="${exe%% *}"
    [[ -n "$exe" ]] || continue
    flag_name="RUN_${t^^}"
    if [[ "${!flag_name:-0}" == "1" ]] && ! have "$exe" && [[ " ${missing_enabled[*]-} " != *" $exe "* ]]; then missing_enabled+=("$exe"); fi
done
if [[ -z "${ONLY_TOOL:-}" && ${#missing_enabled[@]} -gt 0 ]]; then
    warn "enabled tools that are not installed: ${missing_enabled[*]}. Each is recorded as skipped (not run) with the reason. Install them with: plasbench install-tools <profile> --yes (plasbench check lists the profile)."
fi
reset_shard_dir "run_tools"
STATUS_SHARDS="$(shard_dir "run_tools")"
reset_shard_dir "run_tools_outcomes"
OUTCOME_SHARDS="$(shard_dir "run_tools_outcomes")"
reset_shard_dir "run_tools_resources"
RESOURCE_SHARDS="$(shard_dir "run_tools_resources")"
OUTCOMES="$RESULTS_DIR/tool_outcomes.tsv"

# Every (sample, tool) pair gets record_status called at most once per run,
# into its own uniquely-named file, so this needs no locking even when many
# samples/tools write concurrently: no two processes ever target the same
# path. The final status file is assembled once, after every job finishes,
# in a fixed sample x tool order -- so its row order matches a sequential
# run's exactly, however the parallel jobs actually interleaved.
record_status() {
    local sample="$1" tool="$2" reason="$5" rss="${7:-}"
    [[ -z "$rss" && -n "${6:-}" ]] && rss="$(profile_rss "${PROFILE_RSS_FILE:-}")"
    # A failed run's exit code goes into the free-text reason, not a new column:
    # tool_status.tsv has other readers (and contribution files that must keep a
    # matching header), so its schema stays fixed. aggregate_results.py reads
    # "exit_code=<n>" back to tell a timeout/OOM kill (124/137) from a tool that
    # simply failed.
    local status="$3" exit_code="" failure_class="" attempts=1
    if [[ "$status" == "reused" || "$status" == "skipped" ]]; then
        attempts=0
    elif [[ -s "$LOG_DIR/${sample}.${tool}.attempts" ]]; then
        attempts="$(tr -d '[:space:]' < "$LOG_DIR/${sample}.${tool}.attempts")"
    fi
    if [[ "$status" == "failed" && -s "$LOG_DIR/${sample}.${tool}.exit" ]]; then
        exit_code="$(tr -d '[:space:]' < "$LOG_DIR/${sample}.${tool}.exit")"
        # The .exit file holds the TOOL command's exit code. A run whose command succeeded but whose adapter or copy-back failed is still a failure, but "exit_code=0"
        # would read as a tool that exited cleanly: record no code for it (the reason and the log say what failed).
        if [[ "$exit_code" == "0" ]]; then exit_code=""; else reason="${reason:+$reason; }exit_code=$exit_code"; fi
    fi
    # A run that produced nothing this time (skipped, failed, infrastructure failure) must not leave the prediction or completion marker of an EARLIER run behind:
    # stage 5 would score it as if this run had made it.
    if [[ "$status" != "completed" && "$status" != "reused" ]]; then
        rm -f "$RESULTS_DIR/$sample/pred_${tool}.plasmid.fasta" "$RESULTS_DIR/$sample/.${tool}.complete"
    fi
    if [[ "$status" == "failed" ]]; then
        failure_class="$(classify_failure "$exit_code" "$LOG_DIR/${sample}.${tool}.log")"
        # Outcome states (scoring specification WP4): an infrastructure failure
        # (container/command could not start, disk full) says nothing about the
        # tool; it is recorded as its own status, never scored, and rerun later.
        if [[ "$failure_class" == "infrastructure" ]]; then
            status="infrastructure_failure"
            reason="${reason:+$reason; }infrastructure failure: rerun, not scored"
        fi
        # AU-008: say why when the adapter found nothing (the full text is in the tool's log).
        if [[ -s "$LOG_DIR/${sample}.${tool}.log" ]] && grep -qm1 'no output from ' "$LOG_DIR/${sample}.${tool}.log"; then
            reason="${reason:+$reason; }$(grep -m1 -o 'no output from [A-Za-z0-9_]*' "$LOG_DIR/${sample}.${tool}.log")"
        fi
        [[ "$attempts" -gt 1 ]] && reason="${reason:+$reason; }attempts=$attempts"
    fi
    # AU-035: a malformed prediction FASTA is caught here, at stage 4, not when stage 5 tries to score it. The run is recorded as failed (tool class)
    # and its completion marker is removed, so stage 5 ignores it and a rerun redoes the tool.
    if [[ "$status" == "completed" && -n "$4" && -s "$4" ]]; then
        local malformed
        if ! malformed="$(python3 "$HERE/../python/check_prediction_fasta.py" "$4" 2>&1)"; then
            status="failed"; failure_class="tool"; exit_code=""
            reason="malformed prediction FASTA: ${malformed:-unreadable} (stage-4 check; see $4)"
            rm -f "$(dirname "$4")/.${tool}.complete"
            set -- "$1" "$2" "$3" "" "$5" "${6:-}" "${7:-}"
            warn "$tool: prediction for $sample is not valid FASTA ($malformed); marked failed"
        fi
    fi
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$status" "$4" "$reason" "${6:-}" "$rss" \
        > "$STATUS_SHARDS/${sample}.${tool}.tsv"
    run_event tool_end "sample=$sample" "tool=$tool" "status=$status" "reason=$reason"
    # Side table with explicit columns (tool_status.tsv keeps its fixed schema
    # for contribution files): sample, tool, status, exit_code, failure_class, attempts.
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$status" "$exit_code" "$failure_class" "$attempts" \
        > "$OUTCOME_SHARDS/${sample}.${tool}.tsv"
    # Side table of what each run was given and used (performance_summary.py reads it): its own thread count, the seconds of every attempt, the peak
    # memory over all attempts, and the reason when memory could not be measured.
    if [[ "$status" == "completed" || "$status" == "failed" || "$status" == "infrastructure_failure" ]]; then
        local tvar threads attempt_seconds="" rss_note=""
        tvar="$(printf '%s' "$tool" | tr '[:lower:]' '[:upper:]')_THREADS"
        [[ "$tool" == gplas2_* ]] && tvar="GPLAS_THREADS"
        threads="${USER_TOOL_JOB_THREADS:-${!tvar:-${THREADS:-}}}"     # a user tool's own count (set in run_user_tool)
        [[ -s "$LOG_DIR/${sample}.${tool}.attempt_times" ]] && attempt_seconds="$(paste -sd, "$LOG_DIR/${sample}.${tool}.attempt_times")"
        if [[ -z "$rss" ]]; then
            if [[ ! -x "$TIME_BIN" ]]; then rss_note="/usr/bin/time not installed"
            else rss_note="not measured (timed out, killed, or the tool does not run under the profiler)"; fi
        fi
        local io_mb folder_kb=""
        io_mb="$(profile_io "$LOG_DIR/${sample}.${tool}.rss")"
        # what the run's own folder holds afterwards; the peak of its temporary files is not sampled
        [[ -n "${OUT:-}" && -d "${OUT:-}" ]] && folder_kb="$(du -sk "$OUT" 2>/dev/null | cut -f1)"
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$sample" "$tool" "$threads" "$attempt_seconds" "$rss" "$rss_note" "$io_mb" "$folder_kb" \
            > "$RESOURCE_SHARDS/${sample}.${tool}.tsv"
    fi
}

# record_missing_tool_status SAMPLE TOOL JOB_EXIT: after a sample's tool jobs ended, an enabled tool that left no status row died before it could write one.
record_missing_tool_status() {
    local sample="$1" tool="$2" jrc="${3:-0}"
    [[ -e "$STATUS_SHARDS/${sample}.${tool}.tsv" ]] && return 0
    warn "$tool: the job for $sample ended without recording a result (exit $jrc); recorded as failed"
    printf 'the %s job for %s ended (exit %s) without recording a result\n' "$tool" "$sample" "$jrc" >> "$LOG_DIR/${sample}.${tool}.log"
    record_status "$sample" "$tool" "failed" "" "job ended without a result (exit $jrc); see $LOG_DIR/${sample}.${tool}.log"
}


# Same wall-time budget for every tool (TOOL_TIMEOUT_SECONDS; blank = none) and
# TOOL_RETRIES automatic retries of a failed run. A timeout (124) or OOM kill
# (137) is not retried: the same budget would fail the same way.
with_budget() {
    if [[ -n "${TOOL_TIMEOUT_SECONDS:-}" ]]; then
        if command -v timeout >/dev/null 2>&1; then
            awake_timeout "$TOOL_TIMEOUT_SECONDS" "$@"      # the limit counts awake time: a sleep is not the tool's slowness
            return
        fi
        # A limit was asked for but cannot be applied: say so (once per process) instead of silently running without it, which would break "the same budget for every tool".
        if [[ -z "${TIMEOUT_MISSING_WARNED:-}" ]]; then
            warn "TOOL_TIMEOUT_SECONDS=$TOOL_TIMEOUT_SECONDS is set but the 'timeout' command is not installed: tools run WITHOUT a time limit"
            TIMEOUT_MISSING_WARNED=1
        fi
    fi
    "$@"
}
retry_exec() {
    local attempts_file="$LOG_DIR/${SAMPLE}.${TOOL}.attempts" times_file="$LOG_DIR/${SAMPLE}.${TOOL}.attempt_times" attempt=1 rc=0 t0
    local max=$(( 1 + ${TOOL_RETRIES:-1} )) out_existed=0
    [[ -n "${OUT:-}" && -d "$OUT" ]] && out_existed=1
    rm -f "$times_file"
    while true; do
        rc=0; t0="$(date +%s)"
        local clean_dir=""; [[ "${RETRY_KEEP_OUT:-0}" == "1" ]] || clean_dir="${OUT:-}"
        # A command that reads THREADS and MEMORY_GB when it starts (a `bash -c` wrapper, see run_plasmidspades) sets ADAPT_ARGS_LIVE=1, so that a retry may raise its memory;
        # every other tool has its arguments expanded already and is only retried unchanged.
        ADAPT_LOG="$LOG_DIR/${SAMPLE}.${TOOL}.log" ADAPT_FIXED_ARGS="$([[ "${ADAPT_ARGS_LIVE:-0}" == "1" ]] && echo 0 || echo 1)" ADAPT_CLEAN_DIR="$clean_dir" run_adaptive "$TOOL" "$SAMPLE" -- "$@" || rc=$?
        printf '%s\n' "$attempt" > "$attempts_file"
        printf '%s:%s\n' "$attempt" "$(( $(date +%s) - t0 ))" >> "$times_file"
        if [[ "$rc" -eq 0 || "$rc" -eq 124 || "$rc" -eq 137 || "$attempt" -ge "$max" ]]; then
            return "$rc"
        fi
        warn "$SAMPLE / $TOOL failed (exit $rc); retry $attempt of $(( max - 1 ))"
        # AU-031: a retry starts from the state the first attempt did (a tool that refuses an existing output folder, or reads a half-written one, would otherwise fail
        # the retry for the wrong reason). RETRY_KEEP_OUT=1 (set by a runner whose folder holds its own inputs) leaves it alone.
        if [[ -n "${OUT:-}" && "${RETRY_KEEP_OUT:-0}" != "1" && -d "$OUT" && "$OUT" != "/" ]]; then
            if [[ "$out_existed" -eq 1 ]]; then find "$OUT" -mindepth 1 -delete 2>/dev/null || true; else rm -rf "$OUT"; fi
        fi
        attempt=$(( attempt + 1 ))
    done
}

profile_start() { date +%s; }
profile_elapsed() { printf '%s' "$(( $(date +%s) - $1 ))"; }
# /usr/bin/time writes 'maxrss user_cpu system_cpu fs_inputs fs_outputs' on its LAST line (a failed run adds a status line
# before it); the memory figure is the first field, the CPU seconds are read by performance_summary.py.
profile_rss() { [[ -s "$1" ]] && awk '$1 ~ /^[0-9]+$/ && (NF == 3 || NF == 5) { if ($1 + 0 > m) m = $1 + 0; seen = 1 } END { if (seen) printf "%d", m }' "$1" || true; }
# MB read from and written to disk by every attempt, tab separated: GNU time counts 512-byte blocks that reached the file system (cached reads are not counted).
# Both blank when the profiler did not report them: not measured is never 0.
profile_io() { [[ -s "$1" ]] && awk '$1 ~ /^[0-9]+$/ && NF == 5 { r += $4; w += $5; seen = 1 } END { if (seen) printf "%.1f\t%.1f", r / 2048, w / 2048; else printf "\t" }' "$1" || printf '\t'; }
profile_exec() {
    PROFILE_RSS_FILE="$LOG_DIR/${SAMPLE}.${TOOL}.rss"; rm -f "$PROFILE_RSS_FILE"
    local exit_file="$LOG_DIR/${SAMPLE}.${TOOL}.exit" rc=0; rm -f "$exit_file" "$LOG_DIR/${SAMPLE}.${TOOL}.attempts"
    if [[ -x "$TIME_BIN" ]]; then retry_exec run_with_heartbeat "$SAMPLE / $TOOL" with_budget "$TIME_BIN" -a -f '%M %U %S %I %O' -o "$PROFILE_RSS_FILE" "$@" || rc=$?; else retry_exec run_with_heartbeat "$SAMPLE / $TOOL" with_budget "$@" || rc=$?; fi
    printf '%s\n' "$rc" > "$exit_file"
    return "$rc"
}
profile_exec_in_dir() {
    local run_dir="$1"; shift
    PROFILE_RSS_FILE="$LOG_DIR/${SAMPLE}.${TOOL}.rss"; rm -f "$PROFILE_RSS_FILE"
    local exit_file="$LOG_DIR/${SAMPLE}.${TOOL}.exit" rc=0; rm -f "$exit_file" "$LOG_DIR/${SAMPLE}.${TOOL}.attempts"
    if [[ -x "$TIME_BIN" ]]; then retry_exec run_with_heartbeat "$SAMPLE / $TOOL" with_budget bash -c 'cd "$1" && "$TIME_BIN" -a -f "%M %U %S %I %O" -o "$2" "${@:3}"' _ "$run_dir" "$PROFILE_RSS_FILE" "$@" || rc=$?; else retry_exec run_with_heartbeat "$SAMPLE / $TOOL" with_budget bash -c 'cd "$1" && "${@:2}"' _ "$run_dir" "$@" || rc=$?; fi
    printf '%s\n' "$rc" > "$exit_file"
    return "$rc"
}

# -------- result reuse --------
# A finished tool run leaves .<tool>.complete holding a FINGERPRINT of everything
# that decides its output: the PlasBench version and adapter, the tool's installed
# executable (path, size, mtime; never run to ask), its database registry row, its <TOOL>_* settings (thread
# counts excluded: they do not change results) and the input files. A later run
# reuses the result only when the fingerprint is unchanged, so upgrading a tool or
# its database, changing a parameter or re-assembling re-runs that tool instead of
# silently reusing stale predictions. Bash dynamic scoping: TOOL, CONTIGS and the
# optional T1, T2, OUTFILE, CLASSIFIER are the caller's (run_<tool>) locals.
# Identity of a tool's executable without running it: resolved path, size and
# modification time. Upgrading or reinstalling a tool rewrites its entry point (conda
# and pip regenerate the console-script shim), so this changes with the installed
# version. Running `<tool> --version` instead would execute every tool before deciding
# whether to run it, and a tool that does not parse that flag could start a real run.
# The exact version strings are recorded separately in the run manifest.
executable_identity() {
    local exe="$1" path
    [[ -n "$exe" ]] || { printf 'none'; return; }
    path="$(command -v "$exe" 2>/dev/null)" || { printf 'unavailable'; return; }
    path="$(pb_realpath "$path")"
    printf '%s %s' "$path" "$(pb_file_sig "$path")"
}

file_digest() {
    [[ -n "${1:-}" && -f "$1" ]] || { printf 'none'; return; }
    pb_sha256 "$1" 2>/dev/null || printf 'unavailable'
}

# dir_digest DIR: one digest of the names and contents of the regular files in DIR (two levels deep), "none" when there is no such folder.
dir_digest() {
    [[ -n "${1:-}" && -d "$1" ]] || { printf 'none'; return; }
    local f lines=""
    while IFS= read -r f; do lines+="${f#"$1"/}:$(file_digest "$f")"$'\n'; done < <(find "$1" -maxdepth 2 -type f 2>/dev/null | LC_ALL=C sort)
    local tmp; tmp="$(mktemp)"; printf '%s' "$lines" > "$tmp"; pb_sha256 "$tmp" 2>/dev/null || printf 'unavailable'; rm -f "$tmp"
}

# What PlasBench itself runs for this tool: a checksum of its run function (flags and all). With it, a result made by another PlasBench version can be
# reused when nothing that decides it has changed; without it (a marker from an earlier release) the version must match, as before.
tool_command_digest() {
    local fn="run_${TOOL}"
    declare -F "$fn" > /dev/null || { [[ "$TOOL" == baseline_* ]] && fn="run_baseline"; }
    declare -F "$fn" > /dev/null || return 0
    declare -f "$fn" | cksum | tr ' \t' '--'
}

# same_result STORED FRESH: do two fingerprints describe the same result? Sets PB_REUSE_NOTE when only the PlasBench version differs.
same_result() {
    local stored="$1" fresh="$2"
    PB_REUSE_NOTE=""
    grep -q '^command=' <<< "$stored" || fresh="$(grep -v '^command=' <<< "$fresh" || true)"
    # a marker written before helper scripts were recorded cannot be checked against them
    grep -q '^helpers=' <<< "$stored" || fresh="$(grep -v '^helpers=' <<< "$fresh" || true)"
    [[ "$stored" == "$fresh" ]] && return 0
    [[ "${REUSE_ACROSS_VERSIONS:-1}" == "1" ]] || return 1
    grep -q '^command=.' <<< "$stored" || return 1
    [[ "$(grep -v '^plasbench=' <<< "$stored")" == "$(grep -v '^plasbench=' <<< "$fresh")" ]] || return 1
    PB_REUSE_NOTE="made by PlasBench $(sed -n 's/^plasbench=//p' <<< "$stored"); the tool, command, settings, database and inputs are unchanged"
}

# REUSE_FROM=<another results folder>: bring over a result for this isolate and tool, only when its fingerprint matches what this run would do. Off by default.
import_earlier_result() {
    local done_mark="$1" pred="$2" from source stored
    [[ -n "${REUSE_FROM:-}" && ! -e "$done_mark" && -n "${SAMPLE:-}" ]] || return 0
    from="$REUSE_FROM/$SAMPLE"
    source="$from/$(basename "$done_mark")"
    [[ -s "$source" && -f "$from/$(basename "$pred")" ]] || return 0
    stored="$(cat "$source")"
    same_result "$stored" "$(tool_fingerprint)" || { log "  $TOOL: the result in $REUSE_FROM was made with other inputs, settings or versions; not reused"; return 0; }
    mkdir -p "$(dirname "$pred")"
    cp "$from/$(basename "$pred")" "$pred"
    local extra
    for extra in "$from/pred_${TOOL}."*; do [[ -f "$extra" ]] && cp "$extra" "$(dirname "$pred")/"; done
    [[ -d "$from/$TOOL" ]] && cp -R "$from/$TOOL" "$(dirname "$pred")/" 2>/dev/null
    cp "$source" "$done_mark"
    log "  $TOOL: result brought from $from (REUSE_FROM)"
    run_event result_imported "sample=$SAMPLE" "tool=$TOOL" "from=$from"
}

tool_fingerprint() {
    local upper exe adapter params
    upper="$(printf '%s' "$TOOL" | tr '[:lower:]' '[:upper:]')"
    exe="${TOOL_EXECUTABLE[$TOOL]:-}"
    [[ "$TOOL" == "plsmd" ]] && exe="${PLSMD_CMD:-}"
    case "$TOOL" in
        baseline_*) adapter="$PROJECT_ROOT/python/baseline_predictors.py" ;;
        gplas2_*) adapter="$PROJECT_ROOT/adapters/adapt_gplas.sh" ;;
        *) adapter="$PROJECT_ROOT/adapters/adapt_${TOOL}.sh" ;;
    esac
    # `|| true`: a tool with no <TOOL>_* settings makes grep exit 1, which under
    # `set -euo pipefail` must not abort the stage.
    # THREADS and MEMORY_GB are left out: they decide whether and how fast a tool finishes, not what it predicts, and the memory budget defaults to a figure computed from the
    # memory that is free when the run starts, so it differs between two runs on the same machine; counting it re-ran finished tools for no scientific reason.
    params="$( { env | grep "^${upper}_" | grep -v -e "^${upper}_THREADS=" -e "^${upper}_MEMORY_GB=" | LC_ALL=C sort | tr '\n' ';'; } || true)"
    # Settings that decide a tool's output but do not carry its name prefix, and the files they point to: a baseline reads BASELINE_MIN_CONTIG_LENGTH, the replicon
    # baseline REPLICON_ABRICATE_DBS (and the databases' release), the reference baseline the content of PLASMID_REFERENCE_FASTA, the gplas2 runners GPLAS2_*/GPLAS_*.
    local extra_vars="" extra_files="" v
    case "$TOOL" in
        baseline_replicon) extra_vars="BASELINE_MIN_CONTIG_LENGTH REPLICON_ABRICATE_DBS" ;;
        baseline_coverage) extra_vars="BASELINE_MIN_CONTIG_LENGTH" ;;
        baseline_reference) extra_vars="BASELINE_MIN_CONTIG_LENGTH"; extra_files="${PLASMID_REFERENCE_FASTA:-}" ;;
    esac
    for v in $extra_vars; do params+="${v}=${!v:-};"; done
    if [[ "$TOOL" == gplas2_* ]]; then
        params+="$( { env | grep -e '^GPLAS2_' -e '^GPLAS_' | grep -v -e '_THREADS=' -e '_MEMORY_GB=' -e "^${upper}_" | LC_ALL=C sort | tr '\n' ';'; } || true)"
    fi
    if [[ "$TOOL" == "baseline_replicon" ]] && have abricate; then
        # the Abricate databases named in REPLICON_ABRICATE_DBS, with their sequence count and date (`abricate --list`): a refreshed database changes the hits
        params+="abricate_dbs=$(abricate --list 2>/dev/null | awk -F'\t' -v dbs=" ${REPLICON_ABRICATE_DBS:-} " 'index(dbs, " " $1 " ") { printf "%s:%s:%s,", $1, $2, $3 }');"
    fi
    for v in $extra_files; do params+="file=$(file_digest "$v");"; done
    printf 'plasbench_fingerprint=1\n'
    printf 'command=%s\n' "$(tool_command_digest)"
    printf 'tool=%s\n' "$TOOL"
    printf 'plasbench=%s\n' "$(sed -n 's/^__version__ *= *["'"'"']\([^"'"'"']*\).*/\1/p' "$PROJECT_ROOT/plasbench/__init__.py" 2>/dev/null)"
    printf 'adapter=%s\n' "$(file_digest "$adapter")"
    # Python scripts that shape the prediction: those the adapter or the tool's run function names (and the user-tool converter). A changed
    # converter must run the tool again. Bookkeeping scripts, which never touch a prediction, are left out.
    local helper helpers=""
    for helper in $( { cat "$adapter" 2>/dev/null; declare -f "run_${TOOL}" 2>/dev/null; [[ -n "${USER_TOOL_SIGNATURE:-}" ]] && printf 'user_tool_adapter.py user_tool_detect.py'; } \
                     | grep -oE '[a-z_0-9]+\.py' | grep -vxE 'work_dir\.py|cleanup_state\.py|check_prediction_fasta\.py|record_host\.py|bundled_database\.py|freeze_prereg\.py|user_tools\.py' \
                     | LC_ALL=C sort -u || true); do
        [[ -f "$PROJECT_ROOT/python/$helper" ]] && helpers+="$helper:$(file_digest "$PROJECT_ROOT/python/$helper");"
    done
    [[ -z "$helpers" ]] || printf 'helpers=%s\n' "$helpers"
    printf 'executable=%s %s\n' "${exe:-none}" "$(executable_identity "$exe")"
    printf 'database=%s\n' "$(awk -F'\t' -v t="$TOOL" '$1 == t {print $2 "|" $3 "|" $4}' \
        "$PROJECT_ROOT/config/tool_database_releases.tsv" 2>/dev/null)"
    printf 'params=%s\n' "$params"
    [[ -n "${USER_TOOL_SIGNATURE:-}" ]] && printf 'user_tool=%s\n' "$USER_TOOL_SIGNATURE"
    printf 'contigs=%s\n' "$(file_digest "${CONTIGS:-}")"
    printf 'outfile=%s\n' "$(file_digest "${OUTFILE:-}")"
    printf 'classifier=%s\n' "$(file_digest "${CLASSIFIER:-}")"
    # The upstream result a tool consumes (gplas2_mob reads mob_recon's output): what it is NOW, not what the last gplas2_mob run saw.
    printf 'upstream_pred=%s\n' "$(file_digest "${UPSTREAM_PRED:-}")"
    printf 'upstream_dir=%s\n' "$(dir_digest "${UPSTREAM_DIR:-}")"
    local reads="" r
    for r in "${T1:-}" "${T2:-}"; do
        [[ -n "$r" && -f "$r" ]] && reads+="$(pb_file_sig "$r");"
    done
    printf 'reads=%s\n' "$reads"
}

is_complete() {
    [[ "${FORCE_RERUN_TOOLS:-0}" -ne 1 ]] || return 1
    import_earlier_result "$1" "$2"
    [[ -e "$1" && -f "$2" ]] || return 1
    # The marker says what the result was made from, not that the file is still whole: a damaged prediction is made again, not reused.
    if [[ -s "$2" ]] && ! python3 "$HERE/../python/check_prediction_fasta.py" "$2" >/dev/null 2>&1 < /dev/null; then
        log "  $TOOL: the earlier prediction is no longer valid FASTA ($2); re-running"
        return 1
    fi
    if [[ ! -s "$1" ]]; then
        # Marker from a release before fingerprints: its inputs cannot be checked.
        if [[ "${REUSE_UNFINGERPRINTED:-0}" -eq 1 ]]; then
            warn "  $TOOL: reusing a result with no fingerprint (REUSE_UNFINGERPRINTED=1); its inputs were not checked"
            return 0
        fi
        log "  $TOOL: earlier result has no fingerprint; re-running (REUSE_UNFINGERPRINTED=1 reuses it unchecked)"
        return 1
    fi
    local fresh stored
    fresh="$(tool_fingerprint)"; stored="$(cat "$1")"
    # reads removed on purpose by `plasbench clean`: their size and time are not an input change
    if [[ -n "${T1:-}" && ! -f "${T1:-}" ]] && python3 -I "$PROJECT_ROOT/python/cleanup_state.py" reads-removed "$(dirname "$T1")" 2>/dev/null < /dev/null; then
        fresh="$(grep -v '^reads=' <<< "$fresh" || true)"; stored="$(grep -v '^reads=' <<< "$stored" || true)"
    fi
    if same_result "$stored" "$fresh"; then
        [[ -z "$PB_REUSE_NOTE" ]] || log "  $TOOL: reusing a result $PB_REUSE_NOTE"
        return 0
    fi
    log "  $TOOL: version, database, parameters or inputs changed since the last run; re-running"
    return 1
}

# Record a finished run (replaces a bare `touch` of the marker).
mark_complete() {
    tool_fingerprint > "$1"
}

# When ONLY_TOOL is unset (the default), behaves exactly like the plain
# `[[ "${!flag_var:-0}" -eq 1 ]]` check every tool block used before: nothing
# about a normal benchmark run changes. When ONLY_TOOL is set (an operational
# reconstruction run), it overrides every RUN_* flag and restricts execution
# to that one named tool, independent of whatever RUN_* flags happen to be
# configured -- except gplas2_mob, which cannot run without MOB-recon's
# membership output as its classifier seed, so requesting it also enables
# mob_recon as a silent prerequisite.
tool_enabled() {
    local flag_var="$1" tool_name="$2"
    if [[ -n "${ONLY_TOOL:-}" ]]; then
        case "$tool_name" in
            mob_recon) [[ "$ONLY_TOOL" == "mob_recon" || "$ONLY_TOOL" == "gplas2_mob" ]] ;;
            *) [[ "$ONLY_TOOL" == "$tool_name" ]] ;;
        esac
    else
        [[ "${!flag_var:-0}" -eq 1 ]]
    fi
}

# Pre-flight for a tool that cannot run without its database (AU-035): when the path is unset or missing the tool is not launched at all (it would
# fail the same way for every sample and every retry). It is recorded as an infrastructure failure (exit 127 in the log's .exit file: rerun after fixing
# the database, never scored) with the path in the reason. Returns 0 when it handled the run, 1 when the database is there.
db_preflight_fail() {
    local sample="$1" tool="$2" path="$3"
    # A database folder counts when it is marked complete or holds content (an earlier release's install); an empty folder, or a half-extracted one, does not.
    if [[ -n "$path" && -e "$path" ]]; then
        if [[ ! -d "$path" ]] || db_dir_complete "$path"; then return 1; fi
    fi
    warn "$tool: database not found (${path:-not set}); not launched for $sample"
    printf 'pre-flight: %s database not found (%s); the tool was not launched\n' "$tool" "${path:-not set}" > "$LOG_DIR/${sample}.${tool}.log"
    printf '127\n' > "$LOG_DIR/${sample}.${tool}.exit"; rm -f "$LOG_DIR/${sample}.${tool}.attempts"
    record_status "$sample" "$tool" "failed" "" "database not found: ${path:-not set} (pre-flight; not launched)"
    return 0
}

# ---- local working copy (WORK_DIR, python/work_dir.py) ----------------------------------------------------------------------------------
# On a slow mount (a Windows drive seen from WSL, NTFS/exFAT, a network share, a cloud-synced folder) every small file costs milliseconds. When the RESULTS folder is on
# one, each tool that writes a folder of files (mob_recon, platon, plasmidSPAdes, geNomad, PLASMe, RFPlasmid, PlasmidHunter, Plasmer, PlaScope) works in a local
# per-isolate folder and its folder is copied back atomically when it ends (finished or failed, so a failure can still be inspected); the prediction FASTA, the
# markers and the status rows are written where they always were. When the DATA folder is on one, plasmidSPAdes reads a local copy of the trimmed reads (copied
# once, times kept, so the reuse fingerprint is unchanged). WORK_DIR=data turns both off. Leftovers of a run that died are removed (their pid is gone).
STAGE4_LOCAL_ROOT="" STAGE4_RESULTS_SLOW=0 STAGE4_DATA_SLOW=0 STAGE4_SAMPLE_WORK=""
stage4_local_setup() {
    local study line dir reason kind name
    have python3 || return 0
    study="$(basename "$(dirname "${RESULTS_DIR:-./results}")")"
    line="$(python3 -I "$PROJECT_ROOT/python/work_dir.py" resolve --data-dir "$RESULTS_DIR" --study "$study" --mode "${WORK_DIR:-auto}" --need-gb 2 2>/dev/null </dev/null)" || return 0
    IFS=$'\t' read -r dir reason _ kind <<< "$line"
    [[ "$kind" == "scratch" ]] && { STAGE4_RESULTS_SLOW=1; STAGE4_LOCAL_ROOT="$dir"; log "  tool work folders: local ($dir; $reason); each tool's folder is copied back to $RESULTS_DIR when it ends"; }
    line="$(python3 -I "$PROJECT_ROOT/python/work_dir.py" resolve --data-dir "$DATA_DIR" --study "$study" --mode "${WORK_DIR:-auto}" --need-gb 2 2>/dev/null </dev/null)" || line=""
    IFS=$'\t' read -r dir reason _ kind <<< "$line"
    [[ "$kind" == "scratch" ]] && { STAGE4_DATA_SLOW=1; STAGE4_LOCAL_ROOT="${STAGE4_LOCAL_ROOT:-$dir}"; }
    if [[ -n "$STAGE4_LOCAL_ROOT" ]]; then
        mkdir -p "$STAGE4_LOCAL_ROOT" 2>/dev/null || { STAGE4_LOCAL_ROOT="" STAGE4_RESULTS_SLOW=0 STAGE4_DATA_SLOW=0; return 0; }
        while IFS= read -r name; do
            [[ -n "$name" ]] && log "  removed a leftover work folder from an earlier run: $STAGE4_LOCAL_ROOT/$name"
        done < <(python3 -I "$PROJECT_ROOT/python/work_dir.py" clean --root "$STAGE4_LOCAL_ROOT" 2>/dev/null </dev/null)
    fi
    return 0
}
# tool_local_out (in a runner, after OUT is set): OUT becomes the tool's local folder; OUT_FINAL keeps where it belongs.
tool_local_out() {
    [[ "$STAGE4_RESULTS_SLOW" == "1" && -n "$STAGE4_SAMPLE_WORK" ]] || return 0
    OUT_FINAL="$OUT"; OUT="$STAGE4_SAMPLE_WORK/$TOOL"
}
# tool_local_finish: copy the tool's local folder back to OUT_FINAL (atomic: the whole folder or nothing) and point OUT at it again. Fails when the copy fails.
tool_local_finish() {
    [[ -n "${OUT_FINAL:-}" ]] || return 0
    local moved rc=0
    if [[ -d "$OUT" ]]; then
        moved="$(python3 -I "$PROJECT_ROOT/python/work_dir.py" finish --all --src "$OUT" --dst "$OUT_FINAL" 2>&1 </dev/null)" || rc=$?
        if [[ "$rc" -ne 0 ]]; then warn "  $TOOL ($SAMPLE): could not copy its folder back from $OUT to $OUT_FINAL: $moved"; return 1; fi
        rm -rf "$OUT"
    fi
    OUT="$OUT_FINAL"; OUT_FINAL=""
    return 0
}
# stage4_local_reads: plasmidSPAdes (and nothing else) reads the trimmed reads several times; on a slow data folder it gets a local copy. Sets T1/T2 (the caller's locals).
stage4_local_reads() {
    [[ "$STAGE4_DATA_SLOW" == "1" && -n "$STAGE4_SAMPLE_WORK" && -s "$T1" && -s "$T2" ]] || return 0
    local copied
    if copied="$(python3 -I "$PROJECT_ROOT/python/work_dir.py" copy-in --dst "$STAGE4_SAMPLE_WORK/reads" "$T1" "$T2" 2>&1 </dev/null)"; then
        T1="$(sed -n 1p <<< "$copied")"; T2="$(sed -n 2p <<< "$copied")"
    else
        warn "  could not copy the trimmed reads of $SAMPLE into the local work folder ($copied); $TOOL reads them from the data folder"
    fi
}

# run_adapter ADAPTER TOOL_OUTPUT_DIR ARGS... : run an adapter only when the tool actually wrote something into its output directory.
# The adapters turn "no output found" into an empty prediction (the right answer for a tool that ran and found no plasmid), so a tool that
# exited 0 after crashing silently, or wrote somewhere else, used to be recorded as "completed" with no plasmids. Exit 3 sends it to the
# caller's failure branch (status "failed", the reason is in the tool's log) instead.
run_adapter() {
    local adapter="$1" out="$2"; shift 2
    if ! tool_output_present "$out"; then
        echo "[$adapter] no output from $(basename "${adapter#adapt_}" .sh): the tool exited 0 but wrote nothing (no result file; a log does not count) under $out; recording the run as FAILED, not as 'no plasmids found'" >&2
        return 3
    fi
    bash "$ADAPT/$adapter" "$out" "$@"
}

# -------- one tool, one sample: each of these becomes an independent
# background job when MAX_PARALLEL_TOOLS > 1, so every variable it uses is
# either a parameter or something it sets itself -- nothing shared with a
# sibling tool's job for the same sample. --------

run_mob_recon() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    if tool_enabled RUN_MOB_RECON mob_recon && have mob_recon; then
        local TOOL="mob_recon" OUT="$RDIR/mob_recon" PRED="$RDIR/pred_mob_recon.plasmid.fasta" DONE="$RDIR/.mob_recon.complete" mob_db=""
        local OUT_FINAL=""; tool_local_out      # a local work folder when the results folder is on a slow mount (WORK_DIR)
        if is_complete "$DONE" "$PRED"; then
            log "  mob_recon: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif mob_db="$(mobsuite_db_dir 2>/dev/null)"; [[ -n "$mob_db" ]] && ! mobsuite_db_complete "$mob_db" && db_preflight_fail "$SAMPLE" "$TOOL" "$mob_db/ncbi_plasmid_full_seqs.fas (incomplete MOB-suite database; run: bash env/download_mobsuite_db.sh)"; then
            :
        else
            rm -rf "$OUT" "$PRED" "$DONE"
            log "  mob_recon ($SAMPLE) ..."
            local START; START=$(profile_start)
            local MOB_DB_ARGS=(); mapfile -t MOB_DB_ARGS < <(mobsuite_db_args)
            if profile_exec mob_recon ${MOB_DB_ARGS[@]+"${MOB_DB_ARGS[@]}"} --infile "$CONTIGS" --outdir "$OUT" --num_threads "$MOB_RECON_THREADS" --force > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                run_adapter adapt_mob_recon.sh "$OUT" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log" && tool_local_finish; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "" "$(profile_elapsed "$START")"
            else
                tool_local_finish || true; rm -f "$PRED" "$DONE"; warn "mob_recon failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_MOB_RECON mob_recon; then
        warn "mob_recon is enabled but not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "mob_recon" "skipped" "" "command unavailable (not installed; run: plasbench install-tools reconstruction --yes)"
    fi
}

run_gplas2_mob() {
    local SAMPLE="$1" SDIR="$2" RDIR="$3" CONTIGS="$4"
    if tool_enabled RUN_GPLAS2_MOB gplas2_mob && have gplas; then
        local RETRY_KEEP_OUT=1   # its classifier input lives in OUT
        local TOOL="gplas2_mob" OUT="$RDIR/gplas2_mob" PRED="$RDIR/pred_gplas2_mob.plasmid.fasta" DONE="$RDIR/.gplas2_mob.complete"
        local GRAPH="$SDIR/assembly_graph.gfa" MOB_OUT="$RDIR/mob_recon"
        local CLASSIFIER="$OUT/${SAMPLE}.mob_classifier.tsv" PROVENANCE="$OUT/${SAMPLE}.mob_classifier.provenance.json"
        # Its classifier seed is mob_recon's output of THIS run: when mob_recon was not completed or reused now, whatever sits in $MOB_OUT is an older run's, and an
        # older gplas2_mob result must not be reused on top of it. The reuse fingerprint also holds a digest of mob_recon's current prediction and output folder.
        local UPSTREAM_PRED="$RDIR/pred_mob_recon.plasmid.fasta" UPSTREAM_DIR="$MOB_OUT" MOB_STATE=""
        MOB_STATE="$(awk -F'\t' '$3 != "" { print $3; exit }' "$STATUS_SHARDS/${SAMPLE}.mob_recon.tsv" 2>/dev/null || true)"
        if [[ "$MOB_STATE" != "completed" && "$MOB_STATE" != "reused" ]]; then
            warn "  $TOOL requires mob_recon completed or reused in this run (it was: ${MOB_STATE:-not run}); skipped for $SAMPLE"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "mob_recon did not complete in this run (${MOB_STATE:-not run}); MOB-recon output unavailable"
        elif is_complete "$DONE" "$PRED"; then
            log "  $TOOL: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif [[ ! -s "$GRAPH" ]]; then
            warn "  $TOOL needs an assembly graph; skipped for $SAMPLE"; record_status "$SAMPLE" "$TOOL" "skipped" "" "assembly graph unavailable"
        elif [[ ! -d "$MOB_OUT" ]]; then
            warn "  $TOOL requires successful mob_recon output; skipped for $SAMPLE"; record_status "$SAMPLE" "$TOOL" "skipped" "" "MOB-recon output unavailable"
        else
            rm -rf "$OUT" "$PRED" "$DONE"; mkdir -p "$OUT"; log "  $TOOL ($SAMPLE, MOB hard-label seeds) ..."
            local START; START=$(profile_start)
            # gplas2 labels graph SEGMENTS (SPAdes: 15, 17, ...), which are not the contigs MOB-recon named (NODE_1_length_...). Its seed is therefore MOB-recon applied to the
            # segments themselves, in the same environment, with the same database and settings as the main MOB-recon run (docs/decisions/2026-12-06-gplas2-seed.md).
            local NODES_FASTA="$OUT/graph_nodes.fasta" MOB_NODES_OUT="$OUT/mob_recon_on_graph_nodes" MOB_DB_ARGS=()
            mapfile -t MOB_DB_ARGS < <(mobsuite_db_args)
            # gplas 1.1 cannot read the depth tag SPAdes 4 puts before the k-mer count (no coverage, nothing binned), so it is given a copy of the graph without DP tags. It also wants
            # the classifier file named after ITS extracted nodes (S15_KC:i:...), so it extracts them first and the file is written in those names.
            local GPLAS_GRAPH="$OUT/gplas_graph.gfa"
            if python3 "$HERE/../python/gfa_nodes_to_fasta.py" --graph "$GRAPH" --gplas-graph "$GPLAS_GRAPH" --min-length "$GPLAS2_MIN_CONTIG_LENGTH" --out "$NODES_FASTA" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                profile_exec_in_dir "$OUT" gplas -i "$GPLAS_GRAPH" -c extract -n "$SAMPLE" >> "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                profile_exec mob_recon ${MOB_DB_ARGS[@]+"${MOB_DB_ARGS[@]}"} --infile "$NODES_FASTA" --outdir "$MOB_NODES_OUT" --num_threads "$MOB_RECON_THREADS" --force >> "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                python3 "$HERE/../python/mob_to_gplas_classifier.py" --graph "$GRAPH" --mob-output "$MOB_NODES_OUT" \
                --gplas-nodes "$OUT/gplas_input/${SAMPLE}_contigs.fasta" \
                --out "$CLASSIFIER" --provenance "$PROVENANCE" --min-contig-length "$GPLAS2_MIN_CONTIG_LENGTH" >> "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                gplas_predict_or_none "$OUT" "$GPLAS_GRAPH" "$CLASSIFIER" "$SAMPLE" "$LOG_DIR/${SAMPLE}.${TOOL}.log" && \
                bash "$ADAPT/adapt_gplas.sh" "$OUT/results" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log"; then
                mark_complete "$DONE"
                record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "MOB hard-label classifier provenance: $PROVENANCE$([[ -f "$OUT/$GPLAS_NO_SEEDS_MARKER" ]] && echo "; gplas found no suitable plasmid nodes to start a walk: empty prediction")" "$(profile_elapsed "$START")"
            else
                rm -f "$PRED" "$DONE"; warn "$TOOL failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_GPLAS2_MOB gplas2_mob; then
        warn "gplas2_mob is enabled but gplas is not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "gplas2_mob" "skipped" "" "command unavailable (not installed; run: plasbench install-tools gplas2 --yes)"
    fi
}

# Trivial baselines (python/baseline_predictors.py): reference points every
# tool should beat. Exit status 3 means "cannot apply to this input" (no
# depth in contig headers / no plasmid reference set built) and is recorded
# as skipped, never as a failed run that would be scored zero.
run_baseline() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3" TOOL="$4" FLAG="$5"
    tool_enabled "$FLAG" "$TOOL" || return 0
    local PRED="$RDIR/pred_${TOOL}.plasmid.fasta" DONE="$RDIR/.${TOOL}.complete"
    if is_complete "$DONE" "$PRED"; then
        log "  $TOOL: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        return 0
    fi
    rm -f "$PRED" "$DONE" "$RDIR/pred_${TOOL}.bins.tsv" "$RDIR/pred_${TOOL}.candidates.fasta" "$RDIR/pred_${TOOL}.scores.tsv"
    local ARGS=()
    if [[ "$TOOL" == "baseline_coverage" ]]; then
        ARGS=(coverage --contigs "$CONTIGS" --out-prefix "$RDIR/pred_${TOOL}"
              --ratio "$BASELINE_COVERAGE_RATIO" --min-length "$BASELINE_MIN_CONTIG_LENGTH")
    elif [[ "$TOOL" == "baseline_replicon" ]]; then
        # Replicon-seeded baseline (plsMD's enumeration idea): contigs carrying a replicon marker. The markers come from
        # Abricate databases named in REPLICON_ABRICATE_DBS (default plasmidfinder; add a second, for example a
        # rep.mob.typer database built from MOB-suite's rep.dna.fas, by listing it too). Missing Abricate or database
        # means not applicable, never a failure.
        if ! have abricate; then
            record_status "$SAMPLE" "$TOOL" "skipped" "" "abricate not installed"
            return 0
        fi
        local HITS="$RDIR/${TOOL}.replicon_hits.tsv" db first=1
        : > "$HITS"
        for db in $REPLICON_ABRICATE_DBS; do
            if abricate --db "$db" --threads "$THREADS" "$CONTIGS" > "$HITS.tmp" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log"; then
                if [[ "$first" -eq 1 ]]; then cat "$HITS.tmp" >> "$HITS"; first=0; else tail -n +2 "$HITS.tmp" >> "$HITS"; fi
            else
                warn "abricate database '$db' failed for $SAMPLE; the replicon baseline uses the others"
            fi
            rm -f "$HITS.tmp"
        done
        ARGS=(replicon --contigs "$CONTIGS" --replicon-hits "$HITS" --out-prefix "$RDIR/pred_${TOOL}"
              --min-length "$BASELINE_MIN_CONTIG_LENGTH")
    else
        if [[ ! -s "$PLASMID_REFERENCE_FASTA" ]]; then
            record_status "$SAMPLE" "$TOOL" "skipped" "" "plasmid reference set not built (build_plasmid_reference_set.py)"
            return 0
        fi
        ARGS=(reference --contigs "$CONTIGS" --reference "$PLASMID_REFERENCE_FASTA" --out-prefix "$RDIR/pred_${TOOL}"
              --min-query-coverage "$BASELINE_REFERENCE_MIN_QUERY_COVERAGE" --threads "$THREADS")
    fi
    log "  $TOOL ($SAMPLE) ..."
    local START; START=$(profile_start)
    local status=0
    python3 "$HERE/../python/baseline_predictors.py" "${ARGS[@]}" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 || status=$?
    if [[ "$status" -eq 0 ]]; then
        mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "trivial baseline" "$(profile_elapsed "$START")"
    elif [[ "$status" -eq 3 ]]; then
        rm -f "$PRED"; record_status "$SAMPLE" "$TOOL" "skipped" "" "baseline not applicable: see $LOG_DIR/${SAMPLE}.${TOOL}.log"
    else
        rm -f "$PRED" "$DONE"; warn "$TOOL failed for $SAMPLE"
        record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
    fi
}

# Derived arms (python/consensus_fuse.py): a prediction fused from the OTHER tools' outputs of this run. Runs after every tool job of the sample has ended, reads only the tools whose
# status shard says completed or reused (never a leftover file), and records "skipped" when the isolate cannot support it (fewer than two independent evidence families, or a parent the
# method needs did not run): not applicable is never a failed run scored zero.
run_consensus_arm() {
    local SAMPLE="$1" RDIR="$2" TOOL="$3" FLAG="$4"
    tool_enabled "$FLAG" "$TOOL" || return 0
    local PRED="$RDIR/pred_${TOOL}.plasmid.fasta" DONE="$RDIR/.${TOOL}.complete"
    rm -f "$PRED" "$DONE" "$RDIR/pred_${TOOL}.bins.tsv" "$RDIR/pred_${TOOL}.consensus_decisions.tsv" "$RDIR/pred_${TOOL}.consensus_info.json"
    log "  $TOOL ($SAMPLE) ..."
    local START; START=$(profile_start)
    local status=0
    python3 "$HERE/../python/consensus_fuse.py" --tool "$TOOL" --sample "$SAMPLE" --results-dir "$RESULTS_DIR" --data-dir "$DATA_DIR" --status-shards "$STATUS_SHARDS" \
        --out-prefix "$RDIR/pred_${TOOL}" --min-families "${CONSENSUS_MIN_FAMILIES:-2}" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 || status=$?
    if [[ "$status" -eq 0 ]]; then
        mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "derived arm from the other tools' outputs" "$(profile_elapsed "$START")"
    elif [[ "$status" -eq 3 ]]; then
        rm -f "$PRED"; record_status "$SAMPLE" "$TOOL" "skipped" "" "not applicable: $(tail -n 1 "$LOG_DIR/${SAMPLE}.${TOOL}.log" | sed 's/^\[consensus_fuse\] //' | cut -c1-200)"
    else
        rm -f "$PRED" "$DONE"; warn "$TOOL failed for $SAMPLE"
        record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
    fi
}

# plsMD (reference-guided reconstruction against PLSDB; see adapters/REGISTRY.md). It reads a Unicycler assembly
# (circular= and depth= headers) and a PLSDB BLAST index, in two steps: --preprocessing then --processing. The
# reconstructed plasmids are plasmid_files/<sample>_plasmid_contigs.fasta in the processing output directory.
# Skipped, with the reason recorded, when the command, the database or a Unicycler assembly is missing: a missing
# prerequisite is not the tool's failure.
run_plsmd() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    if tool_enabled RUN_PLSMD plsmd; then
        local RETRY_KEEP_OUT=1   # two chained steps share OUT
        local TOOL="plsmd" OUT="$RDIR/plsmd" PRED="$RDIR/pred_plsmd.plasmid.fasta" DONE="$RDIR/.plsmd.complete"
        if ! have "$PLSMD_CMD"; then
            warn "plsmd is enabled but '$PLSMD_CMD' is not installed; skipped for $SAMPLE"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "command unavailable (install it: plasbench install-tools plsmd --yes; no Docker needed)"
        elif [[ "${PLSMD_BLAST_TASK:-megablast}" != "blastn" && "${PLSMD_BLAST_TASK:-megablast}" != "megablast" ]]; then
            warn "PLSMD_BLAST_TASK must be blastn or megablast (got '$PLSMD_BLAST_TASK'); plsmd skipped for $SAMPLE"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "PLSMD_BLAST_TASK must be blastn or megablast"
        elif [[ -z "${PLSMD_DB:-}" ]]; then
            warn "plsmd needs PLSMD_DB (the PLSDB BLAST index prefix); skipped for $SAMPLE"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "PLSMD_DB not set"
        elif ! compgen -G "${PLSMD_DB}.*" > /dev/null 2>&1 && db_preflight_fail "$SAMPLE" "$TOOL" "${PLSMD_DB}.nhr (BLAST index files not found)"; then
            :
        elif [[ "${ASSEMBLER:-spades}" != "unicycler" ]]; then
            warn "plsmd needs a Unicycler assembly (ASSEMBLER=unicycler); skipped for $SAMPLE"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "assembly is not from Unicycler (set ASSEMBLER=unicycler)"
        elif is_complete "$DONE" "$PRED"; then
            log "  plsmd: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        else
            rm -rf "$OUT" "$PRED" "$DONE"; mkdir -p "$OUT/input"
            # plsMD's processing step crashes ("'int' object has no attribute 'rstrip'") when every contig id is a bare number, which is what Unicycler writes (">1 length=... circular=true"):
            # pandas reads the id column as integers. A prefix on every id avoids it. plsMD's output records are named after the sample, not the contigs, so nothing downstream sees the prefix.
            awk '/^>/ {print ">contig_" substr($0, 2); next} {print}' "$CONTIGS" > "$OUT/input/${SAMPLE}.fasta"
            log "  plsmd ($SAMPLE) ..."
            local START; START=$(profile_start)
            if profile_exec "$PLSMD_CMD" --preprocessing --input fasta --dir "$OUT/input" --output "$OUT/preprocessing" --threads "$PLSMD_THREADS" --db "$PLSMD_DB" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                profile_exec "$PLSMD_CMD" --processing --dir "$OUT/preprocessing" --output "$OUT/processing" >> "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                bash "$ADAPT/adapt_plsmd.sh" "$OUT/processing" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log"; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "database: $PLSMD_DB$([[ "${PLSMD_BLAST_TASK:-megablast}" != blastn ]] && printf '; BLAST task: %s (upstream uses blastn)' "${PLSMD_BLAST_TASK:-megablast}")" "$(profile_elapsed "$START")"
            else
                rm -f "$PRED" "$DONE"; warn "plsmd failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    fi
}

# PlasBin-flow (flow-based MILP binning of an assembly graph). It needs a Gurobi licence, a gzipped GFA with dp or KC tags,
# a contig plasmid-score file and a GC-probability file, so PlasBench does not run it: like gplas2_external it adapts the
# tool's own output. PLASBIN_FLOW_OUTPUTS_DIR/<sample>.tsv is the output of `plasbin_flow.py -outfile`, produced from the SAME
# assembly. A missing directory or file is a skip with the reason recorded; ids that do not belong to this assembly are
# also a skip (an incompatible input is not the tool's failure and is never relabelled).
run_plasbin_flow() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    tool_enabled RUN_PLASBIN_FLOW plasbin_flow || return 0
    local TOOL="plasbin_flow" PRED="$RDIR/pred_plasbin_flow.plasmid.fasta" DONE="$RDIR/.plasbin_flow.complete"
    local OUTFILE="${PLASBIN_FLOW_OUTPUTS_DIR:-}/${SAMPLE}.tsv"
    if [[ -z "${PLASBIN_FLOW_OUTPUTS_DIR:-}" ]]; then
        record_status "$SAMPLE" "$TOOL" "skipped" "" "PLASBIN_FLOW_OUTPUTS_DIR not set"
    elif [[ ! -f "$OUTFILE" ]]; then
        record_status "$SAMPLE" "$TOOL" "skipped" "" "PlasBin-flow output not found: $OUTFILE"
    elif is_complete "$DONE" "$PRED"; then
        log "  plasbin_flow: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
    else
        rm -f "$PRED" "$DONE" "$RDIR/pred_plasbin_flow.bins.tsv"
        log "  plasbin_flow ($SAMPLE) ..."
        local START; START=$(profile_start)
        if bash "$ADAPT/adapt_plasbin_flow.sh" "$OUTFILE" "$CONTIGS" "$PRED" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1; then
            mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "PlasBin-flow output: $OUTFILE" "$(profile_elapsed "$START")"
        else
            rm -f "$PRED" "$DONE"; warn "plasbin_flow output does not match the assembly of $SAMPLE; skipped"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "PlasBin-flow output unusable for this assembly: see $LOG_DIR/${SAMPLE}.${TOOL}.log"
        fi
    fi
}

run_platon() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    if tool_enabled RUN_PLATON platon && have platon; then
        local TOOL="platon" OUT="$RDIR/platon" PRED="$RDIR/pred_platon.plasmid.fasta" DONE="$RDIR/.platon.complete"
        local OUT_FINAL=""; tool_local_out      # a local work folder when the results folder is on a slow mount (WORK_DIR)
        if is_complete "$DONE" "$PRED"; then
            log "  platon: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif db_preflight_fail "$SAMPLE" "$TOOL" "${PLATON_DB:-}"; then
            :
        else
            rm -rf "$OUT" "$PRED" "$DONE"; mkdir -p "$OUT"
            log "  platon ($SAMPLE) ..."
            local START; START=$(profile_start)
            if profile_exec platon --db "$PLATON_DB" --threads "$PLATON_THREADS" --output "$OUT" --prefix "$SAMPLE" "$CONTIGS" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                run_adapter adapt_platon.sh "$OUT" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log" && tool_local_finish; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "" "$(profile_elapsed "$START")"
            else
                tool_local_finish || true; rm -f "$PRED" "$DONE"; warn "platon failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_PLATON platon; then
        warn "platon is enabled but not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "platon" "skipped" "" "command unavailable (not installed; run: plasbench install-tools reconstruction --yes)"
    fi
}

# reads_cleaned T1 T2: true only when the reads are not on disk BECAUSE `plasbench clean` removed them (docs/CLEANUP.md)
reads_cleaned() {
    [[ ! -s "$1" || ! -s "$2" ]] && python3 -I "$PROJECT_ROOT/python/cleanup_state.py" reads-removed "$(dirname "$1")" 2>/dev/null < /dev/null
}

run_plasmidspades() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3" T1="$4" T2="$5"
    if tool_enabled RUN_PLASMIDSPADES plasmidspades && have plasmidspades.py; then
        local TOOL="plasmidspades" OUT="$RDIR/plasmidspades" PRED="$RDIR/pred_plasmidspades.plasmid.fasta" DONE="$RDIR/.plasmidspades.complete"
        local OUT_FINAL=""; tool_local_out      # a local work folder when the results folder is on a slow mount (WORK_DIR)
        if is_complete "$DONE" "$PRED"; then
            log "  plasmidSPAdes: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif reads_cleaned "$T1" "$T2" && [[ -e "$DONE" && -s "$PRED" ]]; then
            # the reads are gone (plasbench clean): never delete a finished prediction that cannot be made again
            warn "  plasmidSPAdes: settings or versions changed for $SAMPLE but its reads are not on disk; the earlier result is KEPT. To remake it: CLEANUP_REFETCH_READS=1 and run again."
            record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "earlier result kept: reads not on disk, it was made with earlier settings"
        elif reads_cleaned "$T1" "$T2"; then
            warn "  plasmidSPAdes: no trimmed reads for $SAMPLE; skipped (CLEANUP_REFETCH_READS=1 fetches removed reads again)"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "reads unavailable"
        else
            rm -rf "$OUT" "$PRED" "$DONE"
            stage4_local_reads
            log "  plasmidSPAdes ($SAMPLE) ..."
            set_phred_offset "$T1"
            local START; START=$(profile_start)
            # plasmidSPAdes is SPAdes: when it stops at its own memory limit the retry gets more (python/resource_adapt.py), so it reads the budget from the environment as it starts
            if ADAPT_ARGS_LIVE=1 THREADS="$PLASMIDSPADES_THREADS" MEMORY_GB="$PLASMIDSPADES_MEMORY_GB" profile_exec bash -c 'plasmidspades.py -1 "$1" -2 "$2" -o "$3" --threads "$THREADS" --memory "$MEMORY_GB" ${4:+--phred-offset "$4"}' _ "$T1" "$T2" "$OUT" "${PHRED_OFFSET:-}" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                run_adapter adapt_plasmidspades.sh "$OUT" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log" && tool_local_finish; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "" "$(profile_elapsed "$START")"
            else
                tool_local_finish || true; rm -f "$PRED" "$DONE"; warn "plasmidSPAdes failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_PLASMIDSPADES plasmidspades; then
        warn "plasmidSPAdes is enabled but not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "plasmidspades" "skipped" "" "command unavailable (not installed; run: plasbench install-tools assembly --yes)"
    fi
}

run_gplas2_external() {
    local SAMPLE="$1" SDIR="$2" RDIR="$3" CONTIGS="$4"
    if tool_enabled RUN_GPLAS2_EXTERNAL gplas2_external && have gplas; then
        local TOOL="gplas2_external" OUT="$RDIR/gplas2_external" PRED="$RDIR/pred_gplas2_external.plasmid.fasta" DONE="$RDIR/.gplas2_external.complete"
        local GRAPH="$SDIR/assembly_graph.gfa"
        local CLASSIFIER="${GPLAS2_EXTERNAL_PREDICTIONS_DIR:-}/$SAMPLE.tsv"
        if is_complete "$DONE" "$PRED"; then
            log "  $TOOL: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif [[ ! -s "$GRAPH" ]]; then
            warn "  $TOOL needs an assembly graph; skipped for $SAMPLE"; record_status "$SAMPLE" "$TOOL" "skipped" "" "assembly graph unavailable"
        elif [[ -z "${GPLAS2_EXTERNAL_PREDICTIONS_DIR:-}" ]]; then
            warn "  $TOOL needs GPLAS2_EXTERNAL_PREDICTIONS_DIR (a folder holding <sample>.tsv for each isolate); skipped for $SAMPLE"; record_status "$SAMPLE" "$TOOL" "skipped" "" "GPLAS2_EXTERNAL_PREDICTIONS_DIR is not set"
        elif [[ ! -s "$CLASSIFIER" ]]; then
            warn "  $TOOL prediction table missing: $CLASSIFIER"; record_status "$SAMPLE" "$TOOL" "skipped" "" "external classifier TSV unavailable"
        else
            rm -rf "$OUT" "$PRED" "$DONE"; mkdir -p "$OUT"; log "  $TOOL ($SAMPLE) ..."
            local START; START=$(profile_start)
            # gplas 1.1 cannot read the depth tag (DP) SPAdes 4 writes, and then stops with "Error in contig names" for a table it accepts on the same graph without it (found by the
            # real-binary check of 29 December 2026). So, as for gplas2_mob, it is given a copy of the graph without the DP tags; the table is still checked against the original graph.
            local GPLAS_GRAPH="$OUT/gplas_graph.gfa" NODES_FASTA="$OUT/graph_nodes.fasta"
            if python3 "$HERE/../python/validate_gplas_classifier.py" --graph "$GRAPH" --classifier "$CLASSIFIER" --min-contig-length "$GPLAS2_MIN_CONTIG_LENGTH" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                python3 "$HERE/../python/gfa_nodes_to_fasta.py" --graph "$GRAPH" --gplas-graph "$GPLAS_GRAPH" --min-length "$GPLAS2_MIN_CONTIG_LENGTH" --out "$NODES_FASTA" >> "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                gplas_predict_or_none "$OUT" "$GPLAS_GRAPH" "$CLASSIFIER" "$SAMPLE" "$LOG_DIR/${SAMPLE}.${TOOL}.log" && \
                bash "$ADAPT/adapt_gplas.sh" "$OUT/results" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log"; then
                # which tool seeded the table, when python/classifier_table_for_gplas.py wrote its provenance: the consensus module counts gplas2_external as repeating that tool
                [[ -s "${CLASSIFIER%.tsv}.provenance.json" ]] && cp "${CLASSIFIER%.tsv}.provenance.json" "$OUT/seed_provenance.json" 2>/dev/null || true
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "external classifier TSV: $CLASSIFIER" "$(profile_elapsed "$START")"
            else
                rm -f "$PRED" "$DONE"; warn "$TOOL failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_GPLAS2_EXTERNAL gplas2_external; then
        warn "gplas2_external is enabled but gplas is not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "gplas2_external" "skipped" "" "command unavailable (not installed; run: plasbench install-tools gplas2 --yes)"
    fi
}

# geNomad's MMseqs2 search needs memory in proportion to its database. On an 8 GB computer it stopped with "Can not allocate entries memory in IndexTable::initMemory"
# (found on a real run). --splits N searches the database in N parts: the same hits, less memory, more time (measured here: 4 parts, 5.9 GB peak, 8 minutes).
# GENOMAD_SPLITS=auto (default) picks N from the memory available now; a number applies as given; 0 searches in one piece. MEMINFO_FILE is for tests.
genomad_splits() {
    local setting="${GENOMAD_SPLITS:-auto}" kb
    if [[ "$setting" != "auto" ]]; then echo "$setting"; return; fi
    kb="$(awk '/^MemAvailable:/ { print $2 }' "${MEMINFO_FILE:-/proc/meminfo}" 2>/dev/null)"
    if [[ -z "$kb" ]]; then echo 0
    elif (( kb >= 25000000 )); then echo 0
    elif (( kb >= 10000000 )); then echo 2
    elif (( kb >= 6500000 )); then echo 4
    else echo 8; fi
}

run_genomad() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    if tool_enabled RUN_GENOMAD genomad && have genomad; then
        local TOOL="genomad" OUT="$RDIR/genomad" PRED="$RDIR/pred_genomad.plasmid.fasta" DONE="$RDIR/.genomad.complete"
        local OUT_FINAL=""; tool_local_out      # a local work folder when the results folder is on a slow mount (WORK_DIR)
        if is_complete "$DONE" "$PRED"; then
            log "  genomad: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif db_preflight_fail "$SAMPLE" "$TOOL" "${GENOMAD_DB:-}"; then
            :
        else
            rm -rf "$OUT" "$PRED" "$DONE"
            log "  genomad ($SAMPLE) ..."
            local START; START=$(profile_start)
            if profile_exec genomad end-to-end --threads "$GENOMAD_THREADS" --splits "$(genomad_splits)" "$CONTIGS" "$OUT" "$GENOMAD_DB/genomad_db" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                run_adapter adapt_genomad.sh "$OUT" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log" && tool_local_finish; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "" "$(profile_elapsed "$START")"
            else
                tool_local_finish || true; rm -f "$PRED" "$DONE"; warn "genomad failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_GENOMAD genomad; then
        warn "genomad is enabled but not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "genomad" "skipped" "" "command unavailable (not installed; run: plasbench install-tools genomad --yes)"
    fi
}

run_plasme() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    if tool_enabled RUN_PLASME plasme && have PLASMe.py; then
        local TOOL="plasme" OUT="$RDIR/plasme" PRED="$RDIR/pred_plasme.plasmid.fasta" DONE="$RDIR/.plasme.complete"
        local OUT_FINAL=""; tool_local_out      # a local work folder when the results folder is on a slow mount (WORK_DIR)
        if is_complete "$DONE" "$PRED"; then
            log "  plasme: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif db_preflight_fail "$SAMPLE" "$TOOL" "${PLASME_DB:-}"; then
            :
        else
            rm -rf "$OUT" "$PRED" "$DONE"; mkdir -p "$OUT"
            log "  plasme ($SAMPLE) ..."
            local START; START=$(profile_start)
            # PLASMe.py has no database option: it reads "DB" in its WORKING folder (checked against v1.1), so it runs in $OUT with DB linked to PLASME_DB.
            if ln -sfn "$(cd "$PLASME_DB" && pwd)" "$OUT/DB" && ( cd "$OUT" && profile_exec PLASMe.py "$(cd "$(dirname "$CONTIGS")" && pwd)/$(basename "$CONTIGS")" "$OUT/plasme_output.fasta" \
                    -p "$PLASME_PROBABILITY" -t "$PLASME_THREADS" ) > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                run_adapter adapt_plasme.sh "$OUT" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log" && tool_local_finish; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "" "$(profile_elapsed "$START")"
            else
                tool_local_finish || true; rm -f "$PRED" "$DONE"; warn "plasme failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_PLASME plasme; then
        warn "plasme is enabled but PLASMe.py is not installed (or not on PATH); skipped for $SAMPLE"
        record_status "$SAMPLE" "plasme" "skipped" "" "command unavailable (not installed; run: plasbench install-tools plasme --yes)"
    fi
}

run_rfplasmid() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    local RF_DB_MISSING=""
    if tool_enabled RUN_RFPLASMID rfplasmid && have rfplasmid; then
        local TOOL="rfplasmid" OUT="$RDIR/rfplasmid" PRED="$RDIR/pred_rfplasmid.plasmid.fasta" DONE="$RDIR/.rfplasmid.complete"
        local OUT_FINAL=""; tool_local_out      # a local work folder when the results folder is on a slow mount (WORK_DIR)
        local STAGE="$RDIR/rfplasmid_input"
        # The model is chosen per isolate from its organism (RFPLASMID_SPECIES=auto, the default); an explicit value applies to every isolate. Exported under the tool's
        # prefix so the reuse fingerprint sees it: a changed model re-runs the tool.
        local RF_ORGANISM="" RF_NOTE="" ; export RFPLASMID_MODEL="${RFPLASMID_SPECIES:-auto}"
        if [[ "$RFPLASMID_MODEL" == "auto" ]]; then
            RF_ORGANISM="$(sample_column "$SAMPLE_SHEET" "$SAMPLE" organism)"
            RFPLASMID_MODEL="$(python3 -I "$HERE/../python/rfplasmid_species.py" "$RF_ORGANISM" "${RFPLASMID_UNSUPPORTED:-skip}")"
            if [[ -z "$RFPLASMID_MODEL" ]]; then
                warn "  rfplasmid has no model for organism '${RF_ORGANISM:-not_recorded}'; skipped for $SAMPLE (RFPLASMID_UNSUPPORTED=skip)"
                record_status "$SAMPLE" "$TOOL" "skipped" "" "no RFPlasmid model for organism ${RF_ORGANISM:-not_recorded} (RFPLASMID_UNSUPPORTED=skip)"; return 0
            fi
            if [[ "$RFPLASMID_MODEL" == "Generic" ]]; then RF_NOTE="model: Generic (no organism-specific model for ${RF_ORGANISM:-not_recorded}; RFPLASMID_UNSUPPORTED=generic)"; fi
        fi
        [[ -n "$RF_NOTE" ]] || RF_NOTE="model: $RFPLASMID_MODEL"
        if is_complete "$DONE" "$PRED"; then
            log "  rfplasmid: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused; $RF_NOTE"
        elif RF_DB_MISSING="$(python3 -I "$HERE/../python/bundled_database.py" missing rfplasmid "$(command -v rfplasmid)" 2>/dev/null || true)" && [[ -n "$RF_DB_MISSING" ]] && db_preflight_fail "$SAMPLE" "$TOOL" "$RF_DB_MISSING"; then
            :
        else
            # RFPlasmid takes a DIRECTORY of *.fasta files as --input (not a
            # single file, unlike geNomad/PLASMe), and auto-appends a
            # timestamp to --out if that path already exists -- so OUT must
            # NOT exist yet when rfplasmid runs (it creates it itself), and
            # this sample's contigs are staged alone so RFPlasmid's own
            # internal genome/contig numbering stays this-sample-only.
            rm -rf "$OUT" "$PRED" "$DONE" "$STAGE"; mkdir -p "$STAGE"
            cp "$CONTIGS" "$STAGE/${SAMPLE}.fasta"
            log "  rfplasmid ($SAMPLE, model=$RFPLASMID_MODEL${RF_ORGANISM:+, organism=$RF_ORGANISM}) ..."
            local START; START=$(profile_start)
            local jelly_flag=(); [[ "$RFPLASMID_JELLY" == "1" ]] && jelly_flag=(--jelly)
            if profile_exec rfplasmid --species "$RFPLASMID_MODEL" --input "$STAGE" --out "$OUT" \
                    --threads "$RFPLASMID_THREADS" ${jelly_flag[@]+"${jelly_flag[@]}"} > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                run_adapter adapt_rfplasmid.sh "$OUT" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log" && tool_local_finish; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "$RF_NOTE" "$(profile_elapsed "$START")"
            else
                tool_local_finish || true; rm -f "$PRED" "$DONE"; warn "rfplasmid failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
            rm -rf "$STAGE"
        fi
    elif tool_enabled RUN_RFPLASMID rfplasmid; then
        warn "rfplasmid is enabled but not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "rfplasmid" "skipped" "" "command unavailable (not installed; run: plasbench install-tools rfplasmid --yes)"
    fi
}

run_plasmidhunter() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    local PH_DB_MISSING=""
    if tool_enabled RUN_PLASMIDHUNTER plasmidhunter && have plasmidhunter; then
        local TOOL="plasmidhunter" OUT="$RDIR/plasmidhunter" PRED="$RDIR/pred_plasmidhunter.plasmid.fasta" DONE="$RDIR/.plasmidhunter.complete"
        local OUT_FINAL=""; tool_local_out      # a local work folder when the results folder is on a slow mount (WORK_DIR)
        if is_complete "$DONE" "$PRED"; then
            log "  plasmidhunter: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif PH_DB_MISSING="$(python3 -I "$HERE/../python/bundled_database.py" missing plasmidhunter "$(command -v plasmidhunter)" 2>/dev/null || true)" && [[ -n "$PH_DB_MISSING" ]] && db_preflight_fail "$SAMPLE" "$TOOL" "$PH_DB_MISSING"; then
            :
        else
            # plasmidhunter errors if -o already exists, like PLASMe/RFPlasmid.
            rm -rf "$OUT" "$PRED" "$DONE"
            log "  plasmidhunter ($SAMPLE) ..."
            local START; START=$(profile_start)
            if profile_exec plasmidhunter -i "$CONTIGS" -o "$OUT" -c "$PLASMIDHUNTER_THREADS" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                run_adapter adapt_plasmidhunter.sh "$OUT" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log" && tool_local_finish; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "" "$(profile_elapsed "$START")"
            else
                tool_local_finish || true; rm -f "$PRED" "$DONE"; warn "plasmidhunter failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_PLASMIDHUNTER plasmidhunter; then
        warn "plasmidhunter is enabled but not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "plasmidhunter" "skipped" "" "command unavailable (not installed; run: plasbench install-tools plasmidhunter --yes)"
    fi
}

run_plasmer() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    if tool_enabled RUN_PLASMER plasmer && have Plasmer; then
        local TOOL="plasmer" OUT="$RDIR/plasmer" PRED="$RDIR/pred_plasmer.plasmid.fasta" DONE="$RDIR/.plasmer.complete"
        local OUT_FINAL=""; tool_local_out      # a local work folder when the results folder is on a slow mount (WORK_DIR)
        if is_complete "$DONE" "$PRED"; then
            log "  plasmer: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif [[ ! -d "$PLASMER_DB" ]]; then
            warn "  $TOOL has no database at $PLASMER_DB; skipped for $SAMPLE"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "no Plasmer database at $PLASMER_DB"
        else
            # Unlike PLASMe/RFPlasmid/PlasmidHunter, real Plasmer does not
            # error on an existing -o directory (a plain mkdir, no set -e in
            # its own driver script) -- but this project still removes it
            # first for a clean, idempotent rerun, since a stale
            # intermediate/ left over from a different sample could
            # otherwise leak into this one's outputs.
            rm -rf "$OUT" "$PRED" "$DONE"
            log "  plasmer ($SAMPLE) ..."
            local START; START=$(profile_start)
            if profile_exec Plasmer -g "$CONTIGS" -p "$SAMPLE" -d "$PLASMER_DB" -t "$PLASMER_THREADS" \
                    -m "$PLASMER_MIN_LENGTH" -l "$PLASMER_LENGTH" -o "$OUT" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                run_adapter adapt_plasmer.sh "$OUT" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log" && tool_local_finish; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "database: $PLASMER_DB" "$(profile_elapsed "$START")"
            else
                tool_local_finish || true; rm -f "$PRED" "$DONE"; warn "plasmer failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_PLASMER plasmer; then
        warn "plasmer is enabled but not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "plasmer" "skipped" "" "command unavailable (not installed; run: plasbench install-tools plasmer --yes)"
    fi
}

run_plascope() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    if tool_enabled RUN_PLASCOPE plascope && have plaScope.sh; then
        local TOOL="plascope" OUT="$RDIR/plascope" PRED="$RDIR/pred_plascope.plasmid.fasta" DONE="$RDIR/.plascope.complete"
        local OUT_FINAL=""; tool_local_out      # a local work folder when the results folder is on a slow mount (WORK_DIR)
        # PlaScope needs a species-specific Centrifuge database; only E. coli
        # and Klebsiella pre-built databases exist (see config/config.sh), so
        # every other organism is a structural, not a tool-install, gap.
        local organism; organism="$(sample_column "$SAMPLE_SHEET" "$SAMPLE" organism)"
        local db=""
        case "$organism" in
            "Escherichia coli"*) db="$PLASCOPE_ECOLI_DB" ;;
            "Klebsiella"*) db="$PLASCOPE_KLEBSIELLA_DB" ;;
        esac
        if is_complete "$DONE" "$PRED"; then
            log "  plascope: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif [[ -z "$db" ]]; then
            warn "  $TOOL has no database for organism '${organism:-not_recorded}'; skipped for $SAMPLE"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "no PlaScope database for organism ${organism:-not_recorded}"
        elif ! compgen -G "${db}*" > /dev/null 2>&1 && db_preflight_fail "$SAMPLE" "$TOOL" "$db"; then
            :
        else
            # plaScope.sh errors out if <out>/<sample>_PlaScope/{PlaScope_predictions,
            # Centrifuge_results} already exist -- OUT must not exist yet; it
            # creates the whole tree itself.
            rm -rf "$OUT" "$PRED" "$DONE"
            log "  plascope ($SAMPLE, organism=$organism) ..."
            local START; START=$(profile_start)
            if profile_exec plaScope.sh --fasta "$CONTIGS" -o "$OUT" --sample "$SAMPLE" \
                    --db_dir "$(dirname "$db")" --db_name "$(basename "$db")" -t "$PLASCOPE_THREADS" \
                    > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                run_adapter adapt_plascope.sh "$OUT/${SAMPLE}_PlaScope" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log" && tool_local_finish; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "database: $db" "$(profile_elapsed "$START")"
            else
                tool_local_finish || true; rm -f "$PRED" "$DONE"; warn "$TOOL failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_PLASCOPE plascope; then
        warn "plascope is enabled but not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "plascope" "skipped" "" "command unavailable (not installed; run: plasbench install-tools plascope --yes)"
    fi
}

run_plasmidec() {
    local SAMPLE="$1" RDIR="$2" CONTIGS="$3"
    local CMD0="${PLASMIDEC_CMD%% *}"
    if tool_enabled RUN_PLASMIDEC plasmidec && have "$CMD0"; then
        local TOOL="plasmidec" OUT="$RDIR/plasmidec" PRED="$RDIR/pred_plasmidec.plasmid.fasta" DONE="$RDIR/.plasmidec.complete"
        # PlasmidEC has pre-loaded models for eight species only; every other organism is a structural gap, recorded, not a failure.
        local organism species=""; organism="$(sample_column "$SAMPLE_SHEET" "$SAMPLE" organism)"
        case "$organism" in
            "Escherichia coli"*) species="Escherichia coli" ;;
            "Klebsiella pneumoniae"*) species="Klebsiella pneumoniae" ;;
            "Acinetobacter baumannii"*) species="Acinetobacter baumannii" ;;
            "Salmonella enterica"*) species="Salmonella enterica" ;;
            "Pseudomonas aeruginosa"*) species="Pseudomonas aeruginosa" ;;
            "Enterococcus faecium"*) species="Enterococcus faecium" ;;
            "Enterococcus faecalis"*) species="Enterococcus faecalis" ;;
            "Staphylococcus aureus"*) species="Staphylococcus aureus" ;;
        esac
        if is_complete "$DONE" "$PRED"; then
            log "  plasmidec: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif [[ -z "$species" ]]; then
            warn "  $TOOL has no model for organism '${organism:-not_recorded}'; skipped for $SAMPLE"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "no PlasmidEC model for organism ${organism:-not_recorded}"
        else
            rm -rf "$OUT" "$PRED" "$DONE"; mkdir -p "$RDIR/plasmidec_in"
            # plasmidEC.sh accepts only a *.fasta or *.gfa name and derives its sample name from it.
            cp "$CONTIGS" "$RDIR/plasmidec_in/${SAMPLE}.fasta"
            local -a EXTRA=()
            [[ -n "$PLASMIDEC_CLASSIFIERS" ]] && EXTRA+=(-c "$PLASMIDEC_CLASSIFIERS")
            # No -t: plasmidEC.sh 1.3 declares it as a flag WITHOUT a value (getopts ":i:c:o:d:p:s:r:l:n:fqgtvhm"), so "-t 6" sets its thread count to empty and Centrifuge
            # stops with "-p/--threads arg must be at least 1". PlasmidEC then uses its own default of 8 threads; PLASMIDEC_THREADS cannot change it.
            log "  plasmidec ($SAMPLE, species=$species) ..."
            local START; START=$(profile_start)
            if profile_exec $PLASMIDEC_CMD -i "$RDIR/plasmidec_in/${SAMPLE}.fasta" -o "$OUT" -s "$species" \
                    -l "$PLASMIDEC_MIN_LENGTH" ${EXTRA[@]+"${EXTRA[@]}"} -f > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                bash "$ADAPT/adapt_plasmidec.sh" "$OUT" "$CONTIGS" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log"; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "species: $species" "$(profile_elapsed "$START")"
            else
                rm -f "$PRED" "$DONE"; warn "$TOOL failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
            rm -rf "$RDIR/plasmidec_in"
        fi
    elif tool_enabled RUN_PLASMIDEC plasmidec; then
        warn "plasmidec is enabled but $CMD0 is not installed; skipped for $SAMPLE"
        record_status "$SAMPLE" "plasmidec" "skipped" "" "command unavailable (not installed; run: plasbench install-tools plasmidec --yes)"
    fi
}

run_plasgraph2() {
    local SAMPLE="$1" SDIR="$2" RDIR="$3" CONTIGS="$4"
    if tool_enabled RUN_PLASGRAPH2 plasgraph2 && have plASgraph2_classify.py; then
        local TOOL="plasgraph2" OUT="$RDIR/plasgraph2" PRED="$RDIR/pred_plasgraph2.plasmid.fasta" DONE="$RDIR/.plasgraph2.complete"
        local GRAPH="$SDIR/assembly_graph.gfa"
        if is_complete "$DONE" "$PRED"; then
            log "  $TOOL: reusing completed result"; record_status "$SAMPLE" "$TOOL" "reused" "$PRED" "completed result reused"
        elif [[ ! -s "$GRAPH" ]]; then
            warn "  $TOOL needs an assembly graph; skipped for $SAMPLE"; record_status "$SAMPLE" "$TOOL" "skipped" "" "assembly graph unavailable"
        elif [[ -z "$PLASGRAPH2_MODEL_DIR" ]]; then
            warn "  $TOOL needs PLASGRAPH2_MODEL_DIR set to a pretrained model directory; skipped for $SAMPLE"
            record_status "$SAMPLE" "$TOOL" "skipped" "" "PLASGRAPH2_MODEL_DIR not set"
        else
            rm -rf "$OUT" "$PRED" "$DONE"; mkdir -p "$OUT"
            log "  $TOOL ($SAMPLE) ..."
            local START; START=$(profile_start)
            # plASgraph2 requires a gzipped GFA (its own examples/docs never
            # show a plain .gfa input); the pipeline's own graph is plain, so
            # gzip a copy into this tool's own output directory.
            local GRAPH_GZ="$OUT/assembly_graph.gfa.gz" CSV="$OUT/${SAMPLE}_output.csv"
            gzip -c "$GRAPH" > "$GRAPH_GZ"
            [[ "$PLASGRAPH2_CPU_ONLY" == "1" ]] && export CUDA_VISIBLE_DEVICES=""
            if profile_exec plASgraph2_classify.py gfa "$GRAPH_GZ" "$PLASGRAPH2_MODEL_DIR" "$CSV" > "$LOG_DIR/${SAMPLE}.${TOOL}.log" 2>&1 && \
                bash "$ADAPT/adapt_plasgraph2.sh" "$CSV" "$GRAPH" "$PRED" 2>> "$LOG_DIR/${SAMPLE}.${TOOL}.log"; then
                mark_complete "$DONE"; record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "" "$(profile_elapsed "$START")"
            else
                rm -f "$PRED" "$DONE"; warn "$TOOL failed for $SAMPLE; excluded from scoring"; record_status "$SAMPLE" "$TOOL" "failed" "" "see $LOG_DIR/${SAMPLE}.${TOOL}.log" "$(profile_elapsed "$START")"
            fi
        fi
    elif tool_enabled RUN_PLASGRAPH2 plasgraph2; then
        warn "plasgraph2 is enabled but plASgraph2_classify.py is not installed (or not on PATH); skipped for $SAMPLE"
        record_status "$SAMPLE" "plasgraph2" "skipped" "" "command unavailable"
    fi
}

# One sample's whole tool set. mob_recon, platon, plasmidspades, and
# gplas2_external are independent given the same assembly, so they are
# always launched through the same MAX_PARALLEL_TOOLS-gated job pool
# regardless of its value -- at MAX_PARALLEL_TOOLS=1 that pool serializes
# them one at a time (today's behavior, just not in today's exact order,
# which does not matter: none of them depend on another's output). Only
# gplas2_mob is order-sensitive, so it explicitly waits for this sample's own
# mob_recon job before it is even launched into the pool.
# -------- user-declared tools (python/user_tools.py; docs/ADDING_TOOLS.md) --------
# One generic runner for every tool declared by a plasbench-tool.ini manifest. The manifest maps PlasBench's inputs onto
# the tool's command ([run] command placeholders) or names a folder of outputs the user already produced ([run] mode =
# import), and maps the tool's output onto pred_<tool>.* ([output], python/user_tool_adapter.py). Outcomes follow the
# built-in tools exactly: a missing input or an output that does not fit this assembly is `skipped` with the reason, a
# command that fails is `failed` (timeouts and OOM kills classified as for every tool), and a finished result is reused
# only while its fingerprint (manifest and its files, rendered command, inputs) is unchanged.
USER_TOOL_LIST=()
if [[ -n "${ONLY_TOOL:-}" ]]; then
    if USER_TOOL_NAMES="$(python3 "$PROJECT_ROOT/python/user_tools.py" names --enabled "$ONLY_TOOL" 2>/dev/null)" && [[ -n "$USER_TOOL_NAMES" ]]; then
        mapfile -t USER_TOOL_LIST <<< "$(printf '%s' "$USER_TOOL_NAMES" | tr -d '\r')"   # a per-task id selects its tool
    fi
elif [[ -n "${USER_TOOLS:-}" ]]; then
    USER_TOOL_NAMES="$(python3 "$PROJECT_ROOT/python/user_tools.py" names --enabled "$USER_TOOLS")" \
        || die "USER_TOOLS=$USER_TOOLS: see the error above (plasbench tools list shows the installed user tools)"
    [[ -n "$USER_TOOL_NAMES" ]] && mapfile -t USER_TOOL_LIST <<< "$(printf '%s' "$USER_TOOL_NAMES" | tr -d '\r')"
fi
# Every registry id the selected tools produce: <name> and, for a multi-task tool, <name>__<task> (one status row each).
USER_TOOL_IDS=()
declare -A USER_TOOL_JOB_IDS=()      # user tool name -> its registry ids (space-separated), for the died-without-a-row check after the jobs
for ut in ${USER_TOOL_LIST[@]+"${USER_TOOL_LIST[@]}"}; do
    USER_TOOL_JOB_IDS[$ut]=""
    while IFS= read -r uid; do
        uid="${uid%$'\r'}"; [[ -n "$uid" ]] && { USER_TOOL_IDS+=("$uid"); USER_TOOL_JOB_IDS[$ut]+="$uid "; }
    done < <(python3 "$PROJECT_ROOT/python/user_tools.py" task-ids "$ut" 2>/dev/null || printf '%s\n' "$ut")
done
[[ ${#USER_TOOL_LIST[@]} -gt 0 ]] && log "User tools: ${USER_TOOL_LIST[*]}"
# A new or changed user tool (its manifest checksum or command differs from the one accepted before, kept in the study state) runs only with consent:
# USER_TOOLS_ACCEPT_CHANGED=1 (plasbench run --accept-tool-changes). Without it a non-interactive run stops here, before anything runs.
if [[ ${#USER_TOOL_LIST[@]} -gt 0 ]]; then
    CONSENT_ARGS=(--state "${USER_TOOLS_STATE:-$RESULTS_DIR/user_tools_accepted.json}")
    [[ "${USER_TOOLS_ACCEPT_CHANGED:-0}" == "1" ]] && CONSENT_ARGS+=(--accept)
    python3 "$PROJECT_ROOT/python/user_tools.py" consent "${USER_TOOL_LIST[@]}" "${CONSENT_ARGS[@]}" \
        || die "a user tool is new or changed and was not accepted: nothing was run. Review it (plasbench tools show NAME), then re-run with USER_TOOLS_ACCEPT_CHANGED=1 (plasbench run --accept-tool-changes)"
fi

# The conda-family solver that installed a user tool's environment, to run the command inside it.
user_tool_runner() {
    local env="$1" bin
    for bin in conda mamba micromamba; do
        if command -v "$bin" >/dev/null 2>&1 && "$bin" env list 2>/dev/null | awk '{print $1}' | grep -qx "$env"; then
            printf '%s\n' "$bin" run -n "$env"; return 0
        fi
    done
    return 1
}

# Record one outcome for every task row of the tool (a tool with several tasks has one row per task: <name>, <name>__<task>).
# Uses IDS (id=task pairs), SAMPLE; the outcome carries no prediction file.
user_tool_status_all() {
    local status="$1" reason="$2" elapsed="${3:-}" pair
    # The command ran once: its runtime goes on one row, so the resource table does not count it once per task.
    for pair in ${IDS[@]+"${IDS[@]}"}; do
        record_status "$SAMPLE" "${pair%%=*}" "$status" "" "$reason" "$elapsed"
        elapsed=""
    done
}

# A multi-task tool's command writes its exit code, attempts and log under the tool's name. Every other task row gets a copy,
# so all rows of one failed run are classified alike (a command that could not start is not the tool's failure in any row).
user_tool_share_outcome() {
    local primary="$1" pair id suffix
    for pair in ${IDS[@]+"${IDS[@]}"}; do
        id="${pair%%=*}"
        [[ "$id" != "$primary" ]] || continue
        for suffix in exit attempts log; do
            rm -f "$LOG_DIR/${SAMPLE}.${id}.${suffix}"
            if [[ -f "$LOG_DIR/${SAMPLE}.${primary}.${suffix}" ]]; then
                cp "$LOG_DIR/${SAMPLE}.${primary}.${suffix}" "$LOG_DIR/${SAMPLE}.${id}.${suffix}"
            fi
        done
    done
}

# Convert the tool's output (one run) into one task row's prediction files. Uses SPEC, SAMPLE, CONTIGS, RDIR, LOGF.
user_tool_convert() {
    local TOOL="$1" task="$2" elapsed="${3:-}" note err
    local PRED="$RDIR/pred_${TOOL}.plasmid.fasta" DONE="$RDIR/.${TOOL}.complete" ERRF="$RDIR/.${TOOL}.adapter.err"
    rm -f "$PRED" "$DONE" "$RDIR/pred_${TOOL}".{bins.tsv,candidates.fasta,scores.tsv}
    if note="$(python3 "$PROJECT_ROOT/python/user_tool_adapter.py" --tool "$TOOL" --task "$task" --output "${SPEC[output]}" \
            --contigs "$CONTIGS" --out-fasta "$PRED" --sample "$SAMPLE" 2>"$ERRF")"; then
        cat "$ERRF" >> "$LOGF" 2>/dev/null || true; rm -f "$ERRF"
        mark_complete "$DONE"
        record_status "$SAMPLE" "$TOOL" "completed" "$PRED" "user tool (${SPEC[mode]}); $(printf '%s' "$note" | tr '\n\t' '  ' | cut -c1-300)" "$elapsed"
    else
        err="$(tr '\n\t' '  ' < "$ERRF" 2>/dev/null | cut -c1-400)"
        cat "$ERRF" >> "$LOGF" 2>/dev/null || true; rm -f "$ERRF" "$PRED" "$DONE"
        warn "$TOOL ($task) output for $SAMPLE does not fit PlasBench's mapping; skipped (see $LOGF)"
        record_status "$SAMPLE" "$TOOL" "skipped" "" "output unusable for this assembly: see $LOGF${err:+ ($err)}"
    fi
}

run_user_tool() {
    local TOOL="$1" SAMPLE="$2" SDIR="$3" RDIR="$4" CONTIGS="$5" T1="$6" T2="$7"
    local PRIMARY="$1" OUT="$RDIR/$1"
    local LOGF="$LOG_DIR/${SAMPLE}.${TOOL}.log" key value why pair id task
    local -A SPEC=()
    local -a IDS=("$PRIMARY=")
    while IFS=$'\t' read -r key value; do
        [[ -n "$key" ]] && SPEC[$key]="${value%$'\r'}"
    done < <(python3 "$PROJECT_ROOT/python/user_tools.py" run-spec "$TOOL" --sample "$SAMPLE" --contigs "$CONTIGS" \
                 --graph "$SDIR/assembly_graph.gfa" --reads-1 "$T1" --reads-2 "$T2" \
                 --long-reads "$SDIR/${LONG_READS_FILE:-long_reads.fastq.gz}" --outdir "$OUT" \
                 --threads "${USER_TOOL_THREADS:-4}" 2>>"$LOGF")
    [[ -n "${SPEC[task_ids]:-}" ]] && read -r -a IDS <<< "${SPEC[task_ids]}"
    local USER_TOOL_JOB_THREADS="${SPEC[threads]:-}"
    if [[ -z "${SPEC[mode]:-}" ]]; then
        user_tool_status_all "skipped" "manifest unusable: plasbench tools validate $TOOL"; return 0
    fi
    # Long-read and hybrid user tools obey the same circularity rule as the built-ins (scripts/lib.sh).
    if ! why="$(long_read_truth_eligible "$TOOL" "$SAMPLE")"; then
        user_tool_status_all "skipped" "truth is not independent of the long reads this tool would be given ($why)"
        return 0
    fi
    if [[ -n "${SPEC[db_missing]:-}" ]]; then
        for pair in ${IDS[@]+"${IDS[@]}"}; do db_preflight_fail "$SAMPLE" "${pair%%=*}" "${SPEC[db_missing]}" || true; done
        return 0
    fi
    if [[ -n "${SPEC[missing]:-}" ]]; then
        warn "$TOOL skipped for $SAMPLE: ${SPEC[missing]}"
        user_tool_status_all "skipped" "${SPEC[missing]}"; return 0
    fi
    # Read by tool_fingerprint: the manifest folder's checksum (with the tool's source: URL, pinned checksum, recorded
    # download or linked files) and the exact command (or the imported file).
    local USER_TOOL_SIGNATURE="${SPEC[checksum]}|${SPEC[command]:-import}"
    local OUTFILE=""; [[ "${SPEC[mode]}" == "import" ]] && OUTFILE="${SPEC[output]}"
    # The command runs ONCE per sample. Every task row is converted from its output; a row whose result is current is
    # reused, unless the command itself has to run again (then every row is converted afresh).
    local -a REUSED=() TODO=()
    for pair in ${IDS[@]+"${IDS[@]}"}; do
        id="${pair%%=*}"
        TOOL="$id"
        if is_complete "$RDIR/.${id}.complete" "$RDIR/pred_${id}.plasmid.fasta"; then REUSED+=("$pair"); else TODO+=("$pair"); fi
    done
    TOOL="$PRIMARY"
    local PRIMARY_REUSED=0 r
    for r in ${REUSED[@]+"${REUSED[@]}"}; do [[ "${r%%=*}" == "$PRIMARY" ]] && PRIMARY_REUSED=1; done
    if [[ "$PRIMARY_REUSED" -eq 0 ]]; then REUSED=(); TODO=(${IDS[@]+"${IDS[@]}"}); fi
    for pair in ${REUSED[@]+"${REUSED[@]}"}; do
        id="${pair%%=*}"
        log "  $id: reusing completed result"
        record_status "$SAMPLE" "$id" "reused" "$RDIR/pred_${id}.plasmid.fasta" "completed result reused"
    done
    [[ ${#TODO[@]} -gt 0 ]] || return 0
    local START; START=$(profile_start)
    if [[ "$PRIMARY_REUSED" -eq 0 ]]; then
        local TODO_IDS=""; for pair in ${TODO[@]+"${TODO[@]}"}; do TODO_IDS+="${pair%%=*} "; done
        rm -f "$RDIR/pred_${PRIMARY}.plasmid.fasta" "$RDIR/.${PRIMARY}.complete"
        log "  $PRIMARY ($SAMPLE, user tool, ${SPEC[mode]}${SPEC[task_ids]:+; rows: ${TODO_IDS% }}) ..."
        # A manifest is code: it runs with your permissions. Show what will run and which manifest it came from, so a changed or untrusted one is visible.
        [[ -n "${SPEC[command]:-}" ]] && log "    runs a command from a user manifest (checksum ${SPEC[checksum]:-unknown}): ${SPEC[command]}"
        if [[ "${SPEC[mode]}" == "command" ]]; then
            rm -rf "$OUT"; mkdir -p "$OUT"
            local -a RUNNER=()
            if [[ "${SPEC[env]}" != "path" && "${SPEC[install]}" != "none" ]]; then
                mapfile -t RUNNER < <(user_tool_runner "${SPEC[env_name]}" || true)
                [[ ${#RUNNER[@]} -gt 0 ]] || warn "$TOOL: environment ${SPEC[env_name]} not found; running from PATH (install it with: plasbench install-tools $TOOL)"
            fi
            local TOOL_TIMEOUT_SECONDS="${SPEC[timeout]:-${TOOL_TIMEOUT_SECONDS:-}}"
            if ! profile_exec_in_dir "$OUT" ${RUNNER[@]+"${RUNNER[@]}"} bash -c "${SPEC[command]}" > "$LOGF" 2>&1; then
                for pair in ${TODO[@]+"${TODO[@]}"}; do rm -f "$RDIR/pred_${pair%%=*}.plasmid.fasta" "$RDIR/.${pair%%=*}.complete"; done
                warn "$TOOL failed for $SAMPLE; excluded from scoring"
                IDS=(${TODO[@]+"${TODO[@]}"}); user_tool_share_outcome "$PRIMARY"
                user_tool_status_all "failed" "see $LOGF" "$(profile_elapsed "$START")"
                return 0
            fi
        fi
    elif [[ "${SPEC[mode]}" == "command" && ! -e "${SPEC[output]}" ]]; then
        IDS=(${TODO[@]+"${TODO[@]}"}); user_tool_status_all "skipped" "the tool's output ${SPEC[output]} is gone; re-run with FORCE_RERUN_TOOLS=1"
        return 0
    fi
    local first=1
    for pair in ${TODO[@]+"${TODO[@]}"}; do
        id="${pair%%=*}"; task="${pair#*=}"
        user_tool_convert "$id" "$task" "$([[ $first -eq 1 ]] && profile_elapsed "$START" || true)"
        first=0
    done
}

process_sample() {
    local SAMPLE="$1" ASM="$2" SRA="$3"
    run_event sample_start "sample=$SAMPLE" "step=tools"
    local SDIR="$DATA_DIR/$SAMPLE"
    local RDIR="$RESULTS_DIR/$SAMPLE"; mkdir -p "$RDIR"
    local CONTIGS="$SDIR/contigs.fasta"
    local T1="$SDIR/${SRA}_1.trim.fastq.gz" T2="$SDIR/${SRA}_2.trim.fastq.gz"
    # A tool's exit-code / attempts files of an EARLIER run must not be read as this run's (a run that fails before the tool starts, in its adapter or its copy-back,
    # never rewrites them): clear them for every tool of this sample before any job starts.
    local stale_tool
    for stale_tool in "${PLASBENCH_TOOLS[@]}" ${USER_TOOL_LIST[@]+"${USER_TOOL_LIST[@]}"} ${USER_TOOL_IDS[@]+"${USER_TOOL_IDS[@]}"}; do
        rm -f "$LOG_DIR/${SAMPLE}.${stale_tool}.exit" "$LOG_DIR/${SAMPLE}.${stale_tool}.attempts" "$LOG_DIR/${SAMPLE}.${stale_tool}.attempt_times"
        # "Each adjustment is tried once" holds within one run; a later run starts over.
        rm -f "$RESULTS_DIR/resource_state.d/${stale_tool}.${SAMPLE}.txt"
    done
    local SKIP_REASON="assembly contigs unavailable"
    [[ -f "$SDIR/.qc_rejected" ]] && SKIP_REASON="short-read QC rejected"
    [[ -f "$SDIR/.assembly_ineligible" ]] && SKIP_REASON="no eligible assembly"
    if [[ ! -s "$CONTIGS" || -f "$SDIR/.qc_rejected" || -f "$SDIR/.assembly_ineligible" ]]; then
        warn "no usable contigs for $SAMPLE ($SKIP_REASON); run 03_assemble.sh"
        local skip_tool
        for skip_tool in "${PLASBENCH_TOOLS[@]}"; do
            if tool_enabled "RUN_${skip_tool^^}" "$skip_tool"; then record_status "$SAMPLE" "$skip_tool" "skipped" "" "$SKIP_REASON"; fi
        done
        local ut uid
        for ut in ${USER_TOOL_LIST[@]+"${USER_TOOL_LIST[@]}"}; do
            while IFS= read -r uid; do
                [[ -n "$uid" ]] && record_status "$SAMPLE" "${uid%$'\r'}" "skipped" "" "assembly contigs unavailable"
            done < <(python3 "$PROJECT_ROOT/python/user_tools.py" task-ids "$ut" 2>/dev/null || printf '%s\n' "$ut")
        done
        return 0
    fi
    log "=== Run tools on $SAMPLE ==="
    if [[ -n "$STAGE4_LOCAL_ROOT" ]]; then
        STAGE4_SAMPLE_WORK="$STAGE4_LOCAL_ROOT/$SAMPLE.tools.$BASHPID"
        mkdir -p "$STAGE4_SAMPLE_WORK" || STAGE4_SAMPLE_WORK=""
    fi

    # Every job's pid and name are kept, so that after the wait a job that died without writing its status row (a crash, a kill, an unexpected non-zero return) is
    # recorded as FAILED instead of silently missing from the table (a bare `wait` hides how a job ended).
    local -a job_pids=() job_names=()
    launch_tool_job() { local jname="$1"; shift; job_slot_wait "$MAX_PARALLEL_TOOLS"; "$@" & job_pids+=("$!"); job_names+=("$jname"); }

    launch_tool_job mob_recon run_mob_recon "$SAMPLE" "$RDIR" "$CONTIGS"
    local mob_recon_pid="${job_pids[0]}"
    launch_tool_job platon run_platon "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job plsmd run_plsmd "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job plasbin_flow run_plasbin_flow "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job plasmidspades run_plasmidspades "$SAMPLE" "$RDIR" "$CONTIGS" "$T1" "$T2"
    launch_tool_job gplas2_external run_gplas2_external "$SAMPLE" "$SDIR" "$RDIR" "$CONTIGS"
    launch_tool_job genomad run_genomad "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job plasme run_plasme "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job rfplasmid run_rfplasmid "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job plasmidhunter run_plasmidhunter "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job plasmer run_plasmer "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job plascope run_plascope "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job plasmidec run_plasmidec "$SAMPLE" "$RDIR" "$CONTIGS"
    launch_tool_job plasgraph2 run_plasgraph2 "$SAMPLE" "$SDIR" "$RDIR" "$CONTIGS"
    launch_tool_job baseline_coverage run_baseline "$SAMPLE" "$RDIR" "$CONTIGS" baseline_coverage RUN_BASELINE_COVERAGE
    launch_tool_job baseline_reference run_baseline "$SAMPLE" "$RDIR" "$CONTIGS" baseline_reference RUN_BASELINE_REFERENCE
    launch_tool_job baseline_replicon run_baseline "$SAMPLE" "$RDIR" "$CONTIGS" baseline_replicon RUN_BASELINE_REPLICON
    local ut
    for ut in ${USER_TOOL_LIST[@]+"${USER_TOOL_LIST[@]}"}; do
        launch_tool_job "$ut" run_user_tool "$ut" "$SAMPLE" "$SDIR" "$RDIR" "$CONTIGS" "$T1" "$T2"
    done

    # gplas2_mob's classifier seed comes straight from mob_recon's own output
    # directory, so it must not start until that finished (successfully or
    # not -- run_gplas2_mob itself checks for the output it needs).
    wait "$mob_recon_pid" 2>/dev/null || true
    launch_tool_job gplas2_mob run_gplas2_mob "$SAMPLE" "$SDIR" "$RDIR" "$CONTIGS"

    local k jrc jid jtool
    for k in "${!job_pids[@]}"; do
        jrc=0; wait "${job_pids[$k]}" 2>/dev/null || jrc=$?      # 127: already collected by the slot pool; the missing-row check below does not need it
        jtool="${job_names[$k]}"
        if [[ -n "${USER_TOOL_JOB_IDS[$jtool]+x}" ]]; then
            for jid in ${USER_TOOL_JOB_IDS[$jtool]}; do record_missing_tool_status "$SAMPLE" "$jid" "$jrc"; done
        elif tool_enabled "RUN_${jtool^^}" "$jtool"; then
            record_missing_tool_status "$SAMPLE" "$jtool" "$jrc"
        fi
    done
    # derived arms last: they read what the tools above recorded
    run_consensus_arm "$SAMPLE" "$RDIR" consensus_k RUN_CONSENSUS_K
    run_consensus_arm "$SAMPLE" "$RDIR" consensus_k_rules RUN_CONSENSUS_K_RULES
    run_consensus_arm "$SAMPLE" "$RDIR" consensus_mob_gplas2 RUN_CONSENSUS_MOB_GPLAS2
    if [[ -n "$STAGE4_SAMPLE_WORK" ]]; then rm -rf "$STAGE4_SAMPLE_WORK"; STAGE4_SAMPLE_WORK=""; fi
}

# AUTO_PARALLEL_STAGE4: several isolates' tools side by side when the memory each tool needs fits (config/tool_memory.tsv). Your own MAX_PARALLEL_SAMPLES always wins.
if [[ "${AUTO_PARALLEL_STAGE4:-1}" == "1" ]]; then
    auto_parallel_apply 4
fi

warn_resource_oversubscription "stage 4 (reconstruction)" "$(( MAX_PARALLEL_SAMPLES * MAX_PARALLEL_TOOLS ))" \
    "$(( (MOB_RECON_THREADS>PLATON_THREADS?MOB_RECON_THREADS:PLATON_THREADS)>PLASMIDSPADES_THREADS ? (MOB_RECON_THREADS>PLATON_THREADS?MOB_RECON_THREADS:PLATON_THREADS) : PLASMIDSPADES_THREADS ))" \
    "$PLASMIDSPADES_MEMORY_GB"
# Plasmer's real, documented kmer-db RAM floor is a fixed cost per
# concurrent job, unrelated to its own thread count -- checked separately
# from the general reconstruction-stage warning above, and only when it is
# actually enabled.
if [[ "${RUN_PLASMER:-0}" -eq 1 ]]; then
    warn_resource_oversubscription "stage 4 (plasmer)" "$(( MAX_PARALLEL_SAMPLES * MAX_PARALLEL_TOOLS ))" "$PLASMER_THREADS" "$PLASMER_MEMORY_GB"
fi

stage4_local_setup
reset_shard_dir "run_tools_crashed"
CRASHED_DIR="$(shard_dir "run_tools_crashed")"
while IFS=$'\t' read -r -u 3 SAMPLE ASM SRA; do
    [[ -z "${SAMPLE:-}" ]] && continue
    job_slot_wait "$MAX_PARALLEL_SAMPLES"
    start_sample_job "$CRASHED_DIR" "$SAMPLE" process_sample "$SAMPLE" "$ASM" "$SRA"
done 3< <(read_samples "$SAMPLE_SHEET")
wait

# Assemble the final status file once, in the same sample x tool order a
# sequential run would have produced it in.
shards=()
while IFS=$'\t' read -r -u 3 SAMPLE ASM SRA; do
    [[ -z "${SAMPLE:-}" ]] && continue
    for tool in "${PLASBENCH_TOOLS[@]}" ${USER_TOOL_IDS[@]+"${USER_TOOL_IDS[@]}"}; do
        shards+=("$STATUS_SHARDS/${SAMPLE}.${tool}.tsv")
    done
done 3< <(read_samples "$SAMPLE_SHEET")
# AU-001: a cohort with tools to run must leave status shards. None means they were lost (another process wiped them, or every sample job died before
# recording anything): fail loudly instead of writing a header-only table and reporting "complete".
found_shards=0
for shard in ${shards[@]+"${shards[@]}"}; do [[ -s "$shard" ]] && found_shards=$(( found_shards + 1 )); done
tools_wanted=0
[[ ${#USER_TOOL_LIST[@]} -gt 0 ]] && tools_wanted=1
for tool in "${PLASBENCH_TOOLS[@]}"; do
    flag="RUN_${tool^^}"
    tool_enabled "$flag" "$tool" && tools_wanted=1
done
if [[ "$found_shards" -eq 0 && "$tools_wanted" -eq 1 && ${#shards[@]} -gt 0 ]]; then
    die "stage 4: no tool status was recorded for any of the ${#shards[@]} sample x tool pair(s) (the status shards in $STATUS_SHARDS are missing or empty). Another process may have removed them, or every sample job died first; see $LOG_DIR/run_errors.log. Nothing was written to $STATUS."
fi
merge_shards "$STATUS.tmp" "$(printf 'sample\ttool\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb')" ${shards[@]+"${shards[@]}"}
# Rows of stage 7 (long-read and hybrid tools that are still switched on) are kept: stage 5 scores only what the table lists, so `run 4 5` must not forget them.
if [[ -f "$STATUS" ]]; then
    kept=""
    for tool in "${PLASBENCH_LONG_TOOLS[@]}"; do tool_enabled "RUN_${tool^^}" "$tool" && kept+=" $tool"; done
    if [[ -n "$kept" ]]; then
        awk -F'\t' -v tools="$kept " 'NR == FNR { if (FNR > 1) here[$1] = 1; next } FNR > 1 && index(tools, " " $2 " ") && ($1 in here)' "$STATUS.tmp" "$STATUS" > "$STATUS.long.tmp"
        cat "$STATUS.long.tmp" >> "$STATUS.tmp"; rm -f "$STATUS.long.tmp"
    fi
fi
keep_other_rows "$STATUS" "$STATUS.tmp" 2
mv -f "$STATUS.tmp" "$STATUS"
# Derived arms: their own status table, never mixed into tool_status.tsv (stage 5 scores what either table lists as completed; stage 6 ranks only what scores.tsv holds).
STATUS_DERIVED="$RESULTS_DIR/tool_status.derived.tsv"
derived_shards=()
while IFS=$'\t' read -r -u 3 SAMPLE ASM SRA; do
    [[ -z "${SAMPLE:-}" ]] && continue
    for tool in "${PLASBENCH_DERIVED_TOOLS[@]}"; do derived_shards+=("$STATUS_SHARDS/${SAMPLE}.${tool}.tsv"); done
done 3< <(read_samples "$SAMPLE_SHEET")
found_derived=0
for shard in ${derived_shards[@]+"${derived_shards[@]}"}; do [[ -s "$shard" ]] && found_derived=$(( found_derived + 1 )); done
if [[ "$found_derived" -gt 0 ]]; then
    merge_shards "$STATUS_DERIVED.tmp" "$(printf 'sample\ttool\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb')" ${derived_shards[@]+"${derived_shards[@]}"}
    keep_other_rows "$STATUS_DERIVED" "$STATUS_DERIVED.tmp" 2
    mv -f "$STATUS_DERIVED.tmp" "$STATUS_DERIVED"
elif [[ -f "$STATUS_DERIVED" && "${PLASBENCH_KEEP_OTHER_ROWS:-0}" != "1" ]]; then
    rm -f "$STATUS_DERIVED"                  # no derived arm ran this time: an earlier run's must not be scored as if it had
fi
outcome_shards=("${shards[@]/#"$STATUS_SHARDS"/"$OUTCOME_SHARDS"}")
merge_shards "$OUTCOMES.tmp" "$(printf 'sample\ttool\tstatus\texit_code\tfailure_class\tattempts')" ${outcome_shards[@]+"${outcome_shards[@]}"}
keep_other_rows "$OUTCOMES" "$OUTCOMES.tmp" 2
mv -f "$OUTCOMES.tmp" "$OUTCOMES"
resource_shards=("${shards[@]/#"$STATUS_SHARDS"/"$RESOURCE_SHARDS"}")
merge_shards "$RESULTS_DIR/tool_run_resources.tsv.tmp" "$(printf 'sample\ttool\tthreads\tattempt_seconds\tpeak_rss_kb\trss_note\tdisk_read_mb\tdisk_written_mb\trun_folder_kb')" ${resource_shards[@]+"${resource_shards[@]}"}
keep_other_rows "$RESULTS_DIR/tool_run_resources.tsv" "$RESULTS_DIR/tool_run_resources.tsv.tmp" 2
mv -f "$RESULTS_DIR/tool_run_resources.tsv.tmp" "$RESULTS_DIR/tool_run_resources.tsv"
rm -rf "$STATUS_SHARDS" "$OUTCOME_SHARDS" "$RESOURCE_SHARDS"

# After the merge, so the samples that did finish keep their rows: a sample whose job crashed has none, and that is reported, not hidden.
report_crashed_sample_jobs "Stage 4 (run tools)" "$CRASHED_DIR"

# AU-011: a stage in which every tool run failed produced nothing to score. Some failures among successes stay warnings.
n_ok="$(awk -F'\t' 'NR > 1 && ($3 == "completed" || $3 == "reused") { n++ } END { print n + 0 }' "$STATUS")"
n_failed="$(awk -F'\t' 'NR > 1 && ($3 == "failed" || $3 == "infrastructure_failure") { n++ } END { print n + 0 }' "$STATUS")"
if [[ "$n_failed" -gt 0 && "$n_ok" -eq 0 ]]; then
    msg="Stage 4 (run tools): all $n_failed tool run(s) failed and none completed; there is nothing to score. See $STATUS and the per-tool logs in $LOG_DIR."
    if [[ "${ALLOW_ALL_TOOLS_FAILED:-0}" == "1" ]]; then
        warn "$msg Continuing because ALLOW_ALL_TOOLS_FAILED=1."
    else
        _plasbench_record_error "[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: $msg"
        exit 4
    fi
elif [[ "$n_failed" -gt 0 ]]; then
    warn "Stage 4 (run tools): $n_failed of $(( n_ok + n_failed )) tool run(s) failed (the other $n_ok completed); the failed ones are excluded from scoring. See $STATUS."
fi

log "Stage 4 (run tools) complete."
