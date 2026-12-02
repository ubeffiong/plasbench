#!/usr/bin/env bash
# Regression: a gplas release can emit one contig in more than one FASTA.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/output"
printf '>shared description\nAAAA\n>unique\nCCCC\n' > "$TMP/output/run_plasmids.fasta"
printf '>shared alternative\nTTTT\n>other\nGGGG\n' > "$TMP/output/run_bin_1.fasta"
bash "$ROOT/adapters/adapt_gplas.sh" "$TMP/output" /dev/null "$TMP/pred.plasmid.fasta"
[[ "$(grep -c '^>shared' "$TMP/pred.plasmid.fasta")" -eq 1 ]]
[[ "$(grep -c $'\tshared$' "$TMP/pred.bins.tsv")" -eq 1 ]]
# bin files win: the combined file is ignored when a bin file exists
[[ "$(grep -c '^>' "$TMP/pred.plasmid.fasta")" -eq 2 ]]
grep -q '^>other' "$TMP/pred.plasmid.fasta"; ! grep -q '^>unique' "$TMP/pred.plasmid.fasta"
# no bin file: fall back to the combined FASTA
mkdir -p "$TMP/o2"; printf '>unique\nCCCC\n' > "$TMP/o2/run_plasmids.fasta"
bash "$ROOT/adapters/adapt_gplas.sh" "$TMP/o2" /dev/null "$TMP/p2.plasmid.fasta"
[[ "$(grep -c '^>unique' "$TMP/p2.plasmid.fasta")" -eq 1 ]]
# results written, no plasmid sequences: a completed run with an EMPTY prediction
mkdir -p "$TMP/o3"; printf 'node\tbin\n' > "$TMP/o3/run_results.tab"
bash "$ROOT/adapters/adapt_gplas.sh" "$TMP/o3" /dev/null "$TMP/p3.plasmid.fasta"
[[ -f "$TMP/p3.plasmid.fasta" && ! -s "$TMP/p3.plasmid.fasta" ]]
# nothing written: a FAILED run
mkdir -p "$TMP/o4"; : > "$TMP/o4/run.log"
rc=0; bash "$ROOT/adapters/adapt_gplas.sh" "$TMP/o4" /dev/null "$TMP/p4.plasmid.fasta" 2> "$TMP/o4.err" || rc=$?
[[ "$rc" == 3 ]] && grep -q 'no output from gplas' "$TMP/o4.err"
echo "GPLAS ADAPTER DEDUPLICATION TEST PASSED"
