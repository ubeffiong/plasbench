#!/usr/bin/env bash
# Adapter: SCAPP -> <predictions>/scapp/<community>.bins.tsv from its confident cyclic sequences (*.confident_cycs.fasta).
# Usage: adapt_meta_scapp.sh <scapp_out_dir> <community> <assembly_fasta> <predictions_dir>
set -euo pipefail
OUT_DIR="$1"; COMMUNITY="$2"; ASSEMBLY="$3"; PRED="$4"
SEQUENCES="$(find "$OUT_DIR" -type f -name '*confident_cycs.fasta' 2>/dev/null | head -1)"
[[ -n "$SEQUENCES" ]] || { echo "[adapt_meta_scapp] no *confident_cycs.fasta under $OUT_DIR: failed run, not 'no plasmids'" >&2; exit 3; }
python3 "$(dirname "${BASH_SOURCE[0]}")/../python/metagenomics.py" normalize-plasmids --assembly "$ASSEMBLY" --plasmids "$SEQUENCES" \
    --tool scapp --circular --out "$PRED/scapp/$COMMUNITY.bins.tsv"
