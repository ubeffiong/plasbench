#!/usr/bin/env bash
# No isolate may leave a run without being named. The incident: stage 1 planned 136 downloads, handled a few and reported "complete: 4 ok, 0 failed".
# Here the REAL stage 1 runs offline on local files while a python3 shim reads the loop's own sheet (file descriptor 3), cutting the loop short; and the
# message a stopped run leaves for the next one is checked.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
LOG=""
fail() { echo "FAIL: $*" >&2; [[ -f "$LOG" ]] && tail -30 "$LOG" >&2; exit 1; }

REAL_PY="$(command -v python3 || command -v python)"; export REAL_PY
mkdir -p "$TMP/bin" "$TMP/logs" "$TMP/results" "$TMP/tmp"
cat > "$TMP/bin/python3" <<'EOS'
#!/usr/bin/env bash
if [[ "${LIST_EATER:-0}" == "1" && " $* " == *"cleanup_state.py clear"* ]]; then cat <&3 > /dev/null 2>&1 || true; fi
exec "$REAL_PY" "$@"
EOS
chmod +x "$TMP/bin/python3"

printf 'sample_id\tassembly_accession\tsra_run\n' > "$TMP/sheet.tsv"
for s in s1 s2 s3 s4; do
    mkdir -p "$TMP/data/$s"
    printf '@r/1\nACGT\n+\nIIII\n' | gzip > "$TMP/data/$s/SRR_1.fastq.gz"
    printf '@r/2\nACGT\n+\nIIII\n' | gzip > "$TMP/data/$s/SRR_2.fastq.gz"
    printf '%s\tNA\tSRR\n' "$s" >> "$TMP/sheet.tsv"
done

stage1() {
    LOG="$TMP/stage1.log"
    ( PATH="$TMP/bin:$PATH" DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/results" LOG_DIR="$TMP/logs" TMP_DIR="$TMP/tmp" SAMPLE_SHEET="$TMP/sheet.tsv" \
      REQUIRE_CURATED_METADATA=0 PLASBENCH_SKIP_RESOURCE_CHECK=1 NO_COLOR=1 env "$@" bash "$ROOT/scripts/01_download.sh" > "$LOG" 2>&1 < /dev/null )
}
col() { awk -F'\t' -v s="$1" -v c="$2" 'NR == 1 { for (i = 1; i <= NF; i++) if ($i == c) k = i } $1 == s { print $k }' "$TMP/results/download_status.tsv"; }
rows() { awk 'END { print NR - 1 }' "$TMP/results/download_status.tsv"; }

stage1 || fail "stage 1 failed"
[[ "$(rows)" == "4" && "$(col s4 status)" == "ok" ]] || fail "all four isolates are recorded ok"
echo "stage 1, nothing wrong: four isolates, four rows -> PASS"

rm -f "$TMP/results/download_status.tsv"
stage1 LIST_EATER=1 || fail "stage 1 failed with the list eaten"
[[ "$(rows)" == "4" ]] || fail "every isolate of the sheet must have a row (rows $(rows))"
[[ "$(col s1 status)" == "ok" && "$(col s2 status)" == "failed" && "$(col s4 status)" == "failed" ]] || fail "only s1 was reached"
col s4 reason | grep -q "not attempted: stage 1 recorded no outcome" || fail "the reason must say it was not attempted: $(col s4 reason)"
grep -q "1 ok, 3 failed" "$LOG" || fail "the summary must not read as complete"
echo "stage 1, list cut short: every isolate is recorded and counted -> PASS"

n="$("$REAL_PY" -I "$ROOT/python/isolate_accounting.py" --sheet "$TMP/sheet.tsv" --results-dir "$TMP/results" --stages "0 1" 2>"$TMP/acct.err")"
[[ "$n" == "3" ]] || fail "accounting must count 3 dropped, got $n"
grep -q "s4: stopped at download" "$TMP/acct.err" || fail "the accounting must name the isolate and the stage"
echo "the end-of-run accounting names each dropped isolate -> PASS"

# ---- end to end through run_all.sh: stage check, one repair pass, and the final account ----
cat > "$TMP/bin/python3" <<'EOS'
#!/usr/bin/env bash
if [[ " $* " == *"cleanup_state.py clear"* ]]; then
    if [[ "${LIST_EATER:-0}" == "1" ]]; then cat <&3 > /dev/null 2>&1 || true; fi
    if [[ "${LIST_EATER:-0}" == "once" && ! -e "$EATEN" ]]; then : > "$EATEN"; cat <&3 > /dev/null 2>&1 || true; fi
fi
exec "$REAL_PY" "$@"
EOS
whole() {   # whole NAME ENV=VALUE... : run_all.sh stage 1 in a fresh results folder
    local name="$1"; shift
    R="$TMP/run_$name"; mkdir -p "$R/results" "$R/logs" "$R/tmp"; LOG="$R/run.log"; export EATEN="$R/eaten"
    ( PATH="$TMP/bin:$PATH" DATA_DIR="$TMP/data" RESULTS_DIR="$R/results" LOG_DIR="$R/logs" TMP_DIR="$R/tmp" SAMPLE_SHEET="$TMP/sheet.tsv" REQUIRE_CURATED_METADATA=0 \
      PLASBENCH_SKIP_RESOURCE_CHECK=1 KEEP_AWAKE=0 AUTO_PARALLEL=0 NO_COLOR=1 env "$@" bash "$ROOT/scripts/run_all.sh" 1 > "$LOG" 2>&1 < /dev/null ) || fail "run_all $name failed"
}
okrows() { awk -F'\t' 'NR > 1 && $2 == "ok" { n++ } END { print n + 0 }' "$R/results/download_status.tsv"; }

whole clean LIST_EATER=0
[[ "$(okrows)" == "4" ]] || fail "clean: four ok"
! grep -q "without an outcome" "$LOG" || fail "clean: nothing to repair"
[[ ! -e "$R/results/.completed_with_warnings" ]] || fail "clean: no warnings marker"
grep -qE "^.*DONE" "$LOG" || fail "clean: DONE"
echo "run_all, nothing wrong: no repair, no warnings -> PASS"

whole repaired LIST_EATER=once
grep -q "running it once more" "$LOG" || fail "repair must run"
grep -q "stage 1 repaired" "$LOG" || fail "repair must succeed"
[[ "$(okrows)" == "4" ]] || fail "repaired: four ok (got $(okrows))"
[[ ! -e "$R/results/.completed_with_warnings" ]] || fail "repaired: no warnings marker"
echo "run_all, list cut short once: the stage check repairs it -> PASS"

whole stuck LIST_EATER=1
[[ "$(grep -c "running it once more" "$LOG")" == "1" ]] || fail "exactly one repair pass"
grep -q "still have no outcome" "$LOG" || fail "an unrepaired stage must say so"
grep -q "DONE (completed with warnings)" "$LOG" || fail "it must not end as a plain DONE"
grep -q "did not get through" "$R/results/.completed_with_warnings" || fail "the warnings marker names the drop"
[[ "$(awk -F'\t' '$2 == "dropped"' "$R/results/isolate_accounting.tsv" | wc -l | tr -d ' ')" -ge 1 ]] || fail "the dropped isolates are listed"
echo "run_all, cannot be repaired: one retry, named, completed with warnings -> PASS"

whole report_only LIST_EATER=1 STAGE_REPAIR=0
! grep -q "running it once more" "$LOG" || fail "STAGE_REPAIR=0 must not rerun"
grep -q "DONE (completed with warnings)" "$LOG" || fail "STAGE_REPAIR=0 still reports"
echo "run_all with STAGE_REPAIR=0: reported, not retried -> PASS"

# ---- a real stop: run_all.sh is sent SIGTERM mid-stage, and the NEXT run must say why ----
if command -v setsid > /dev/null 2>&1; then
    cat > "$TMP/bin/python3" <<'EOS'
#!/usr/bin/env bash
if [[ "${SLOW:-0}" == "1" && " $* " == *"cleanup_state.py clear"* ]]; then : > "$STARTED"; sleep 60; fi
exec "$REAL_PY" "$@"
EOS
    R="$TMP/run_stop"; mkdir -p "$R/results" "$R/logs" "$R/tmp"; export STARTED="$R/started"; LOG="$R/run.log"
    stoppable() {
        env PATH="$TMP/bin:$PATH" DATA_DIR="$TMP/data" RESULTS_DIR="$R/results" LOG_DIR="$R/logs" TMP_DIR="$R/tmp" SAMPLE_SHEET="$TMP/sheet.tsv" REQUIRE_CURATED_METADATA=0           PLASBENCH_SKIP_RESOURCE_CHECK=1 KEEP_AWAKE=0 AUTO_PARALLEL=0 NO_COLOR=1 PLASBENCH_NO_TRAPS=0 "$@"
    }
    ( unset PLASBENCH_NO_TRAPS; stoppable SLOW=1 setsid bash "$ROOT/scripts/run_all.sh" 1 > "$LOG" 2>&1 < /dev/null ) &
    for _ in $(seq 1 200); do [[ -e "$STARTED" ]] && break; sleep 0.1; done
    [[ -e "$STARTED" ]] || fail "the slow stage did not start"
    leader="$(sed -n '1s/.*pid \([0-9][0-9]*\).*/\1/p' "$R/results/.run_in_progress")"
    group="$(ps -o pgid= -p "$leader" | tr -d ' ')"
    kill -TERM -- "-$group"
    for _ in $(seq 1 200); do kill -0 "$leader" 2>/dev/null || break; sleep 0.1; done
    grep -q '^ended: .*SIGTERM' "$R/results/.run_in_progress" || fail "a real SIGTERM must leave its reason in the marker: $(cat "$R/results/.run_in_progress" 2>/dev/null)"
    stoppable SLOW=0 bash "$ROOT/scripts/run_all.sh" 1 > "$LOG" 2>&1 < /dev/null || fail "the next run must succeed"
    grep -q "was stopped before it finished.*SIGTERM" "$LOG" || fail "the next run must report the recorded reason"
    ! grep -q "without a chance to report why" "$LOG" || fail "the next run must not claim there was no reason"
    echo "a real SIGTERM is recorded and reported by the next run -> PASS"
fi

# the message after a stopped run
export RESULTS_DIR="$TMP/results" LOG_DIR="$TMP/logs" PLASBENCH_NO_TRAPS=1
# shellcheck source=/dev/null
out="$(
    set +euo pipefail
    source "$ROOT/scripts/lib.sh" >/dev/null 2>&1
    printf 'started 2026-12-03 06:50:26, stage 3 (03_assemble.sh), pid 1, host h\n' > "$RESULTS_DIR/.run_in_progress"
    interrupted_run_message "$RESULTS_DIR/.run_in_progress" LOGS; echo
    note_run_interrupted 143
    note_run_interrupted 130
    interrupted_run_message "$RESULTS_DIR/.run_in_progress" LOGS; echo
    grep -c '^ended: ' "$RESULTS_DIR/.run_in_progress"
)"
[[ "$(sed -n 1p <<< "$out")" == *"without a chance to report why"* ]] || fail "no recorded reason: $out"
[[ "$(sed -n 2p <<< "$out")" == *"was stopped before it finished"*"SIGTERM"* && "$(sed -n 2p <<< "$out")" != *"without a chance"* ]] || fail "the recorded reason must be reported: $out"
[[ "$(sed -n 3p <<< "$out")" == "1" ]] || fail "the first reason is kept, once: $out"
grep -q 'note_run_interrupted "$code"' "$ROOT/scripts/lib.sh" || fail "the signal handler must record the reason"
echo "a stopped run's reason is kept and reported to the next run -> PASS"
grep -q 'isolate_accounting.py' "$ROOT/scripts/run_all.sh" || fail "run_all must run the accounting"
echo "ALL NO-ISOLATE-DROPS TESTS PASSED"
