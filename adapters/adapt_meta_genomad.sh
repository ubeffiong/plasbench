#!/usr/bin/env bash
# Adapter: geNomad end-to-end output -> <predictions>/genomad/<community>.classification.tsv (a classifier: no bins are claimed).
# Usage: adapt_meta_genomad.sh <genomad_out_dir> <community> <assembly_fasta> <predictions_dir>
set -euo pipefail
OUT_DIR="$1"; COMMUNITY="$2"; PRED="$4"
# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/_require_output.sh"
require_tool_output genomad "$OUT_DIR" '*_aggregated_classification/*_aggregated_classification.tsv' || exit 3
shopt -s nullglob
tables=("$OUT_DIR"/*_aggregated_classification/*_aggregated_classification.tsv)
mkdir -p "$PRED/genomad"
python3 "$(dirname "${BASH_SOURCE[0]}")/../python/normalize_metagenomic_classifier.py" --tool genomad --input "${tables[0]}" \
    --out "$PRED/genomad/$COMMUNITY.classification.tsv"
