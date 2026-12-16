#!/usr/bin/env bash
# Run plasmidID and keep its plasmid FASTA files when only the drawing of its Circos pictures fails.
# usage: run.sh OUTDIR plasmidID-arguments...
#
# plasmidID writes fasta_files/ BEFORE it calls draw_circos_images.sh, and PlasBench reads only those files. Seen 2026-12-16 with plasmidID 1.6.5: Circos failed, so the
# whole run exited 1 although the predictions were complete. That one failure is accepted here (and said on stderr); every other failure stays a failure.
set -uo pipefail
OUTDIR=$1; shift
mkdir -p "$OUTDIR"
plasmidID "$@" 2>&1 | tee "$OUTDIR/plasmidid_console.log"
rc=${PIPESTATUS[0]}
[ "$rc" -eq 0 ] && exit 0
if grep -q "in Script draw_circos_images.sh" "$OUTDIR/plasmidid_console.log" && [ -n "$(find "$OUTDIR" -type d -name fasta_files 2>/dev/null)" ]; then
    echo "run.sh: plasmidID exited $rc while drawing its Circos pictures; the FASTA files it wrote before that are used (no pictures or summary table)" >&2
    exit 0
fi
exit "$rc"
