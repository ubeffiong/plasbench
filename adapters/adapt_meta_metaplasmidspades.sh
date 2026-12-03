#!/usr/bin/env bash
# Adapter: `spades.py --metaplasmid` -> <predictions>/metaplasmidspades/<community>.bins.tsv. Each output sequence is one plasmid bin; the community
# assembly's contigs are mapped onto it. A run that finished without a plasmid writes a header-only table.
# Usage: adapt_meta_metaplasmidspades.sh <spades_out_dir> <community> <assembly_fasta> <predictions_dir>
set -euo pipefail
OUT_DIR="$1"; COMMUNITY="$2"; ASSEMBLY="$3"; PRED="$4"
# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/_require_output.sh"
require_tool_output metaplasmidspades "$OUT_DIR" 'contigs.fasta' 'spades.log' || exit 3
SEQUENCES="$OUT_DIR/contigs.fasta"
if [[ ! -f "$SEQUENCES" ]]; then
    # SPAdes writes no contigs.fasta when it finds nothing; only its own success line makes that an answer.
    grep -q 'SPAdes pipeline finished' "$OUT_DIR/spades.log" || { echo "[adapt_meta_metaplasmidspades] SPAdes did not finish" >&2; exit 3; }
    SEQUENCES="$OUT_DIR/no_plasmids.fasta"; : > "$SEQUENCES"
fi
python3 "$(dirname "${BASH_SOURCE[0]}")/../python/metagenomics.py" normalize-plasmids --assembly "$ASSEMBLY" --plasmids "$SEQUENCES" \
    --tool metaplasmidspades --out "$PRED/metaplasmidspades/$COMMUNITY.bins.tsv"
