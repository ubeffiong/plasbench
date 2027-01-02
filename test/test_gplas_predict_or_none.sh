#!/usr/bin/env bash
# gplas stops with a non-zero exit and "There are no suitable plasmids to create the walks" when no node its classifier called plasmid can start a walk. That is the
# tool's own answer (no plasmid): a completed run with an empty prediction, not a failed run (a failed run is left out of scoring, which removes a recall of 0).
#   1. that message + exit 1  -> gplas_predict_or_none succeeds, writes the marker, the log keeps gplas's output;
#   2. any other failure       -> still a failure, no marker;
#   3. success                 -> no marker.
# Uses a fake gplas and a stand-in for profile_exec_in_dir; offline.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin"
cat > "$TMP/bin/gplas" <<'FAKE'
#!/usr/bin/env bash
case "${FAKE_GPLAS:-ok}" in
    noseeds) echo "Error: There are no suitable plasmids to create the walks. gplas can't do anything"; exit 1 ;;
    other)   echo "Error: could not open the graph"; exit 1 ;;
    *)       echo "done"; exit 0 ;;
esac
FAKE
chmod +x "$TMP/bin/gplas"
profile_exec_in_dir() { local d="$1"; shift; (cd "$d" && "$@"); }   # the real one adds timing and retries
# shellcheck source=adapters/_gplas_predict.sh
source "$ROOT/adapters/_gplas_predict.sh"
export PATH="$TMP/bin:$PATH"

run() {   # run NAME MODE -> exit status of gplas_predict_or_none
    mkdir -p "$TMP/$1"; : > "$TMP/$1.log"
    FAKE_GPLAS="$2" gplas_predict_or_none "$TMP/$1" g.gfa c.tsv s "$TMP/$1.log"
}

rc=0; run noseeds noseeds || rc=$?
[[ "$rc" == 0 && -f "$TMP/noseeds/$GPLAS_NO_SEEDS_MARKER" ]] && grep -q "no suitable plasmids" "$TMP/noseeds.log" || { echo "FAIL: 'no suitable plasmids' must count as a run that found nothing" >&2; exit 1; }
echo "gplas's own 'no plasmid' answer is a completed run with a marker, and its output stays in the log -> PASS"

# The chain as scripts/04_run_tools.sh runs it: the adapter is given OUT_DIR/results. The marker must be where the adapter looks (the fourth OPBI trial run recorded
# this very case as failed because the marker was one folder up).
rc=0; bash "$ROOT/adapters/adapt_gplas.sh" "$TMP/noseeds/results" /dev/null "$TMP/noseeds.plasmid.fasta" 2> "$TMP/noseeds.err" || rc=$?
[[ "$rc" == 0 && -f "$TMP/noseeds.plasmid.fasta" && ! -s "$TMP/noseeds.plasmid.fasta" ]] && grep -q 'empty prediction' "$TMP/noseeds.err" || { echo "FAIL: the adapter must read the marker from the folder 04_run_tools.sh gives it (OUT_DIR/results)" >&2; cat "$TMP/noseeds.err" >&2; exit 1; }
echo "the adapter, given OUT_DIR/results as 04_run_tools.sh does, reads the marker and records an empty prediction -> PASS"

rc=0; run other other || rc=$?
[[ "$rc" != 0 && ! -e "$TMP/other/$GPLAS_NO_SEEDS_MARKER" ]] || { echo "FAIL: another gplas failure must stay a failure" >&2; exit 1; }
echo "another failure stays a failure and writes no marker -> PASS"

rc=0; run fine ok || rc=$?
[[ "$rc" == 0 && ! -e "$TMP/fine/$GPLAS_NO_SEEDS_MARKER" ]] || { echo "FAIL: a successful run must leave no marker" >&2; exit 1; }
[[ ! -e "$TMP/fine.log.predict.tmp" ]] || { echo "FAIL: the temporary output file must be removed" >&2; exit 1; }
echo "a successful run leaves no marker -> PASS"
echo "ALL GPLAS PREDICT-OR-NONE TESTS PASSED"
