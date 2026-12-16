#!/usr/bin/env bash
# Run the original gplas (version 1) on one assembly graph and copy its result files out.
# usage: run.sh SRC GRAPH OUTDIR SAMPLE CHOICE_FILE
#
# gplas.sh works inside its own folder (it writes templates/, gplas_input/, results/ there and builds a conda environment called `gplas` the first time), so two
# runs at once would overwrite each other. This takes a lock on the folder, clears this sample's old files, runs, and copies <sample>_* from results/ into
# OUTDIR/results. gplas.sh exits 0 even when it fails, so the adapter treats a run with no result files as failed.
set -euo pipefail
SRC=$1; GRAPH=$2; OUT=$3; SAMPLE=$4; CHOICE=$5
CLASSIFIER=$(sed -n 1p "$CHOICE"); SPECIES=$(sed -n 2p "$CHOICE")
if ! command -v conda >/dev/null 2>&1; then
  for c in "${CONDA_EXE:-}" "$HOME/miniforge3/bin/conda" "$HOME/miniconda3/bin/conda" "$HOME/mambaforge/bin/conda" "$HOME/anaconda3/bin/conda"; do
    if [ -n "$c" ] && [ -x "$c" ]; then export PATH="$(dirname "$c"):$PATH"; break; fi
  done
fi
command -v conda >/dev/null 2>&1 || { echo "run.sh: conda was not found; gplas needs it" >&2; exit 4; }
mkdir -p "$OUT/results"
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
python3 "$HERE/graph.py" "$GRAPH" "$OUT/graph_for_gplas.gfa"   # gplas misreads the tags of newer SPAdes graphs (graph.py)
GRAPH=$(cd "$OUT" && pwd)/graph_for_gplas.gfa
exec 9>"$SRC/.plasbench.lock"
flock 9
cd "$SRC"
rm -rf .snakemake/locks   # left by a run that was stopped; safe: this run holds the folder lock
for d in results gplas_input mlplasmids_prediction plasflow_prediction logs evaluation coverage walks; do
  [ -d "$d" ] && find "$d" -maxdepth 1 -name "${SAMPLE}_*" -delete 2>/dev/null || true
done
./gplas.sh -i "$GRAPH" -c "$CLASSIFIER" -s "$SPECIES" -n "$SAMPLE" > "$OUT/gplas.log" 2>&1 || true
cp results/"${SAMPLE}"_* "$OUT/results/" 2>/dev/null || true
tail -5 "$OUT/gplas.log" >&2
