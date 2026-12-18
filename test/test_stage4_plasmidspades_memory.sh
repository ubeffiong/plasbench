#!/usr/bin/env bash
# plasmidSPAdes is SPAdes: when it stops at its own memory limit, stage 4 runs it again with more memory instead of recording a failure (found on a real run, where it
# failed at 2 GB on an isolate that needed 3.5 GB). The retry must reach the command: it was started with the budget already written into its arguments, so it could not.
#   1. first run at 2 GB logs "mmap(2) failed ... Cannot allocate memory" and exits 1; the second run gets a larger --memory and succeeds -> completed;
#   2. AUTO_RESOURCES=0 runs it once, as before -> failed;
#   3. a tool that fails for another reason is not given more memory.
# Uses a fake plasmidspades.py; runs offline.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin" "$TMP/config" "$TMP/data/s1"
printf '>contig1\nACGTACGTACGT\n' > "$TMP/data/s1/contigs.fasta"
printf '@r1\nACGT\n+\nIIII\n' | gzip > "$TMP/data/s1/SRR1_1.trim.fastq.gz"
printf '@r1\nACGT\n+\nIIII\n' | gzip > "$TMP/data/s1/SRR1_2.trim.fastq.gz"
printf 'sample_id\tassembly_accession\tsra_run\ns1\tNA\tSRR1\n' > "$TMP/config/accessions.tsv"

# the fake: needs 3 GB; below that it says what SPAdes says at its limit. FAKE_FAIL=other makes it fail for an unrelated reason.
cat > "$TMP/bin/plasmidspades.py" <<'FAKE'
#!/usr/bin/env bash
mem=""; out=""
while [[ $# -gt 0 ]]; do case "$1" in --memory) mem="$2"; shift 2;; -o) out="$2"; shift 2;; *) shift;; esac; done
echo "$mem" >> "$PS_CALLS"
if [[ "${FAKE_FAIL:-}" == "other" ]]; then echo "unrecognised read format" >&2; exit 1; fi
if [[ "$mem" -lt 3 ]]; then echo "  0:00:42.001   /usr/bin/spades-hammer: mmap(2) failed. Reason: Cannot allocate memory" >&2; exit 1; fi
mkdir -p "$out"; printf '>NODE_1\nACGTACGTACGT\n' > "$out/contigs.fasta"; printf '>NODE_1\nACGT\n' > "$out/scaffolds.fasta"
FAKE
chmod +x "$TMP/bin/plasmidspades.py"

run() {   # run NAME [env...]
    local name="$1"; shift
    PS_CALLS="$TMP/calls_$name"; : > "$PS_CALLS"
    env DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/res_$name" LOG_DIR="$TMP/logs_$name" TMP_DIR="$TMP/tmp" SAMPLE_SHEET="$TMP/config/accessions.tsv" PS_CALLS="$PS_CALLS" \
        REQUIRE_CURATED_METADATA=0 RUN_BASELINE_COVERAGE=0 RUN_BASELINE_REFERENCE=0 RUN_BASELINE_REPLICON=0 RUN_PLASMIDSPADES=1 ONLY_TOOL=plasmidspades \
        PLASMIDSPADES_MEMORY_GB=2 PLASMIDSPADES_THREADS=1 TOOL_RETRIES=0 ALLOW_ALL_TOOLS_FAILED=1 PATH="$TMP/bin:$PATH" "$@" \
        timeout 120 bash "$ROOT/scripts/04_run_tools.sh" > "$TMP/$name.log" 2>&1 || true
}
status() { awk -F'\t' '$2 == "plasmidspades" {print $3}' "$TMP/res_$1/tool_status.tsv"; }

run raised
[[ "$(wc -l < "$TMP/calls_raised")" == "2" ]] || { echo "FAIL: plasmidSPAdes must be run twice (calls: $(tr '\n' ' ' < "$TMP/calls_raised"))" >&2; tail -8 "$TMP/raised.log" >&2; exit 1; }
first="$(sed -n 1p "$TMP/calls_raised")"; second="$(sed -n 2p "$TMP/calls_raised")"
[[ "$first" == "2" && "$second" -ge 3 ]] || { echo "FAIL: the retry must get more memory than 2 GB (got $first then $second)" >&2; tail -8 "$TMP/raised.log" >&2; exit 1; }
[[ "$(status raised)" == "completed" ]] || { echo "FAIL: the raised run must complete (status: $(status raised))" >&2; tail -8 "$TMP/raised.log" >&2; exit 1; }
echo "a stop at SPAdes' own memory limit is retried with more memory and completes -> PASS"

run once AUTO_RESOURCES=0
[[ "$(wc -l < "$TMP/calls_once")" == "1" && "$(status once)" == "failed" ]] || { echo "FAIL: AUTO_RESOURCES=0 must run it once and record the failure (calls: $(wc -l < "$TMP/calls_once"), status: $(status once))" >&2; exit 1; }
echo "AUTO_RESOURCES=0 runs it once -> PASS"

run other FAKE_FAIL=other
[[ "$(sort -u "$TMP/calls_other" | tr '\n' ' ')" == "2 " && "$(status other)" == "failed" ]] || { echo "FAIL: an unrelated failure must not raise the memory (calls: $(tr '\n' ' ' < "$TMP/calls_other"), status: $(status other))" >&2; exit 1; }
echo "an unrelated failure is not given more memory -> PASS"
echo "ALL STAGE 4 PLASMIDSPADES MEMORY TESTS PASSED"
