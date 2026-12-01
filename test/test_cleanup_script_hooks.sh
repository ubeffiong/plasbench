#!/usr/bin/env bash
# Stages 1 and 3 must leave reads removed by `plasbench clean` alone when an isolate's results are complete (docs/CLEANUP.md),
# and fetch them again when a re-run is asked for.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

mkdir -p "$T/bin" "$T/data/S1" "$T/results" "$T/logs" "$T/tmp"
# fake download and assembly programs: they only record that they were asked
for exe in datasets prefetch fasterq-dump fastp spades.py unicycler pigz; do
    printf '#!/usr/bin/env bash\necho "%s $*" >> "%s/calls.log"\nexit 9\n' "$exe" "$T" > "$T/bin/$exe"
    chmod +x "$T/bin/$exe"
done
printf 'sample_id\tassembly_accession\tsra_run\torganism\nS1\tGCF_000000001.1\tSRR000001\tEscherichia coli\n' > "$T/sheet.tsv"
printf '>c1\nACGTACGTACGT\n' > "$T/data/S1/reference.fna"
printf '{}\n' > "$T/data/S1/sequence_report.jsonl"
printf '>n1\nACGTACGTACGT\n' > "$T/data/S1/contigs.fasta"
printf '{"categories": {"raw_reads": {"files": 2, "bytes": 10}, "trimmed_reads": {"files": 2, "bytes": 10}}}\n' > "$T/data/S1/.plasbench_cleaned.json"
printf 'sample\ttool\tstatus\tprediction_fasta\treason\nS1\tmob_recon\tcompleted\t\t\n' > "$T/results/tool_status.tsv"
printf 'sample\ttool\tanalysis_track\tf1\nS1\tmob_recon\tshort_read\t1\n' > "$T/results/scores.tsv"

# only mob_recon is switched on: the tool table below lists exactly the tools this study ran (a tool that never ran makes the reads needed again)
ONLY_MOB=(RUN_MOB_RECON=1)
for t in $(bash -c 'source "$1/scripts/lib.sh" > /dev/null 2>&1; echo "${PLASBENCH_TOOLS[@]}"' _ "$ROOT"); do [[ "$t" == "mob_recon" ]] || ONLY_MOB+=("RUN_${t^^}=0"); done
run_stage() {   # SCRIPT [VAR=VALUE ...]
    local script="$1"; shift
    env PATH="$T/bin:$PATH" SAMPLE_SHEET="$T/sheet.tsv" DATA_DIR="$T/data" RESULTS_DIR="$T/results" LOG_DIR="$T/logs" TMP_DIR="$T/tmp" \
        PLASBENCH_ASSUME_ONLINE=1 PLASBENCH_SKIP_RESOURCE_CHECK=1 KEEP_AWAKE=0 AUTO_PARALLEL=0 READ_SOURCE=sra "${ONLY_MOB[@]}" "$@" \
        bash "$ROOT/scripts/$script" > "$T/out.log" 2>&1
}

run_stage 01_download.sh || { cat "$T/out.log" >&2; fail "stage 1 failed on a cleaned, complete isolate"; }
grep -q "removed by plasbench clean" "$T/out.log" || { cat "$T/out.log" >&2; fail "stage 1 did not say the reads were left alone"; }
if grep -qE "^(prefetch|fasterq-dump) " "$T/calls.log" 2>/dev/null; then fail "stage 1 tried to download removed reads"; fi
echo "ok   stage 1 leaves removed reads alone"

run_stage 01_download.sh LOCAL_INPUTS_ONLY=1 || { cat "$T/out.log" >&2; fail "--local-inputs rejected a cleaned, complete isolate"; }
echo "ok   --local-inputs accepts a cleaned, complete isolate"

run_stage 03_assemble.sh || { cat "$T/out.log" >&2; fail "stage 3 failed on a cleaned isolate"; }
grep -q "reused" "$T/results/assembly_status.tsv" || { cat "$T/results/assembly_status.tsv" >&2; fail "stage 3 did not reuse the assembly"; }
echo "ok   stage 3 reuses the assembly"

rm -f "$T/calls.log"
run_stage 01_download.sh CLEANUP_REFETCH_READS=1 || true
grep -qE "^(prefetch|fasterq-dump) " "$T/calls.log" 2>/dev/null || { cat "$T/out.log" >&2; fail "CLEANUP_REFETCH_READS=1 did not try to fetch the reads"; }
echo "ok   CLEANUP_REFETCH_READS=1 fetches them again"

# an isolate whose results are not complete is downloaded as before
rm -f "$T/calls.log" "$T/results/scores.tsv"
run_stage 01_download.sh || true
grep -qE "^(prefetch|fasterq-dump) " "$T/calls.log" 2>/dev/null || { cat "$T/out.log" >&2; fail "an incomplete isolate was not downloaded"; }
echo "ok   an incomplete isolate is downloaded as before"
# a tool that never ran for the isolate makes its removed reads needed again
printf 'sample	tool	analysis_track	f1
S1	mob_recon	short_read	1
' > "$T/results/scores.tsv"
rm -f "$T/calls.log"
run_stage 01_download.sh RUN_PLASMIDSPADES=1 || true
grep -qE "^(prefetch|fasterq-dump) " "$T/calls.log" 2>/dev/null || { cat "$T/out.log" >&2; fail "a newly enabled tool did not fetch the removed reads"; }
echo "ok   a newly enabled tool fetches them again"
echo "CLEANUP SCRIPT HOOK TESTS PASSED"
