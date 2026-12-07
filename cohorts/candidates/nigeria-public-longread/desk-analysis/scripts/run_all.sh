#!/usr/bin/env bash
# run_all.sh TIER [JOBS=2]  : prepare every isolate of a tier (resumable), then run PlasBench on the finished sheet.
# JOBS isolates run at once; THREADS (default 8) each. On a 32-core PC use JOBS=4 THREADS=8. Needs about 30 GB free disk per concurrent isolate.
set -uo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"; TIER="$1"; JOBS="${2:-2}"
tail -n +2 "${COHORT:-$HERE/cohort/tier${TIER}.tsv}" | cut -f1 | xargs -P "$JOBS" -I{} bash "$HERE/scripts/run_isolate.sh" "$TIER" {}
python3 "$HERE/scripts/summarize.py" "$HERE" "$TIER"
echo "Prepared. Now: plasbench run --samples $HERE/sheets/tier${TIER}.tsv --study nigeria-tier${TIER}   (see README step 4)"
