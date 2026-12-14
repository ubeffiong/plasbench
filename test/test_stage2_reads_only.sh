#!/usr/bin/env bash
# Stage 2: a reads-only row (blank assembly_accession) is reported as reads-only, not as a reference that failed to download.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
printf 'sample_id\tassembly_accession\tsra_run\nreads_only\t\tSRR000001\nwaiting\tGCF_000000000.1\tSRR000002\n' > "$TMP/samples.tsv"
OUT="$(PLASBENCH_SKIP_DISK_CHECK=1 SAMPLE_SHEET="$TMP/samples.tsv" DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/results" LOG_DIR="$TMP/logs" TMP_DIR="$TMP" \
    bash "$ROOT/scripts/02_truth.sh" 2>&1)"
fail=0
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
check "reads-only row is counted as reads-only" '[[ "$OUT" == *"1 reads-only isolate(s)"* ]]'
check "only the row with an accession is reported missing" '[[ "$OUT" == *"1 of 2 isolates in the sheet have no downloaded reference yet (stage 1 has not fetched them) (for example waiting)"* ]]'
[[ $fail -eq 0 ]] || { printf '%s\n' "$OUT"; exit 1; }
