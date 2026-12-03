#!/usr/bin/env bash
# Adapter (import only: PlasBench does not run PlasMAAG; its defaults ask for far more memory than a workstation has). Reads
# <output_dir>/<community>/results/candidate_plasmids.tsv, from a PlasMAAG run you made on this community's assembly (--reads_and_contigs).
# Usage: adapt_meta_plasmaag.sh <output_dir> <community> <assembly_fasta> <predictions_dir>
set -euo pipefail
OUT_DIR="$1"; COMMUNITY="$2"; ASSEMBLY="$3"; PRED="$4"
CANDIDATES="$OUT_DIR/$COMMUNITY/results/candidate_plasmids.tsv"
[[ -f "$CANDIDATES" ]] || { echo "[adapt_meta_plasmaag] missing $CANDIDATES" >&2; exit 3; }
python3 "$(dirname "${BASH_SOURCE[0]}")/../python/metagenomics.py" import-plasmaag --candidates "$CANDIDATES" --assembly "$ASSEMBLY" \
    --out "$PRED/plasmaag/$COMMUNITY.bins.tsv"
