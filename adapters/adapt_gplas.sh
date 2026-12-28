#!/usr/bin/env bash
# Adapter: gplas (EXPERIMENTAL / optional) -> predicted-plasmid FASTA.
#
# gplas output layout varies by version. It generally writes, under results/:
#   <prefix>_results.tab      (node -> bin, with a "Prob_Chromosome"/"Bin" call)
#   <prefix>_bins.tab
# and can output plasmid node sequences. Because the format is version-specific,
# this adapter tries, in order:
#   1) gplas *_bin_*.fasta files anywhere in the output dir (one per predicted plasmid bin; preferred, they carry the bin membership)
#   2) only when there is no bin file: a ready-made combined *plasmid*.fasta
# A run that wrote its result tables (or a plasmid FASTA) but no plasmid sequences is a completed run that found no plasmids: an EMPTY prediction. A
# run that wrote none of its result files is a FAILED run (exit 3, adapters/_require_output.sh), never an empty prediction.
#
# Usage: adapt_gplas.sh <gplas_out_dir> <base_assembly_fasta> <out_fasta>
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=adapters/_require_output.sh
source "$HERE/_require_output.sh"
OUT_DIR="$1"
# shellcheck disable=SC2034  # BASE_ASM: positional adapter contract, unused here
BASE_ASM="$2"
OUT_FASTA="$3"
: > "$OUT_FASTA"
# gplas said, in its own words, that no node could start a plasmid walk (adapters/_gplas_predict.sh wrote the marker): a completed run with an EMPTY prediction.
if [[ -f "$OUT_DIR/gplas_no_plasmid_seeds.txt" ]]; then
    printf 'bin_id\tsequence_id\n' > "${OUT_FASTA%.plasmid.fasta}.bins.tsv"
    echo "[adapt_gplas] gplas found no suitable plasmid nodes to start a walk in $OUT_DIR: no plasmids predicted (empty prediction)." >&2
    echo "[adapt_gplas] wrote $OUT_FASTA" >&2
    exit 0
fi
require_tool_output gplas "$OUT_DIR" '*_results.tab' '*_bins.tab' '*_bin_*.fasta' '*/*_results.tab' '*/*_bins.tab' '*/*_bin_*.fasta' '*plasmid*.fasta' || exit 3
BINS="${OUT_FASTA%.plasmid.fasta}.bins.tsv"; printf 'bin_id\tsequence_id\n' > "$BINS"
shopt -s nullglob
found=0
# gplas versions can write the same sequence in both a combined plasmid FASTA and a per-bin FASTA. Downstream scoring requires one unambiguous
# membership, so the per-bin files win and the combined file is only a fallback when no bin file exists.
declare -A seen_sequence_ids
copy_fastas() {
    local f bin line sequence_id keep_record
    while IFS= read -r -d '' f; do
        [[ -s "$f" ]] || continue
        bin=$(basename "$f" .fasta)
        keep_record=0
        while IFS= read -r line || [[ -n "$line" ]]; do
            if [[ "$line" == '>'* ]]; then
                sequence_id="${line#>}"
                sequence_id="${sequence_id%%[[:space:]]*}"
                if [[ -z "$sequence_id" || -n "${seen_sequence_ids[$sequence_id]+present}" ]]; then
                    keep_record=0
                else
                    seen_sequence_ids["$sequence_id"]=1
                    keep_record=1
                    found=1
                    printf '%s
' "$line" >> "$OUT_FASTA"
                    printf '%s	%s
' "$bin" "$sequence_id" >> "$BINS"
                fi
            elif [[ "$keep_record" -eq 1 ]]; then
                printf '%s
' "$line" >> "$OUT_FASTA"
            fi
        done < "$f"
    done
}
copy_fastas < <(find "$OUT_DIR" -type f -iname '*_bin_*.fasta' -print0 | sort -z)
if [[ "$found" -eq 0 ]]; then
    copy_fastas < <(find "$OUT_DIR" -type f -iname '*plasmid*.fasta' ! -iname '*_bin_*.fasta' -print0 | sort -z)
fi
shopt -u nullglob
if [[ "$found" -eq 0 ]]; then
    echo "[adapt_gplas] gplas wrote its results but no plasmid sequences in $OUT_DIR: no plasmids predicted (empty prediction)." >&2
fi
echo "[adapt_gplas] wrote $OUT_FASTA" >&2
