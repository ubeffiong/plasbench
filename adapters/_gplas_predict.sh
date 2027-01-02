#!/usr/bin/env bash
# Sourced by scripts/04_run_tools.sh: run `gplas -c predict` and tell "gplas found no plasmid" from "gplas broke".
#
# gplas stops with a non-zero exit and "There are no suitable plasmids to create the walks" when none of the nodes its classifier called plasmid can start a walk
# (a low-copy plasmid, nodes that are repeats, nodes that are too short). That is the tool's own answer, no plasmid, so the run is a completed run with an EMPTY
# prediction (a recall of 0 in the ranking), not a failure: a failed run is left out of scoring, which would remove that zero and flatter the tool. Seen in the OPBI
# trial on 28 December 2026 (E. coli samn21037614: MOB-recon labelled three nodes plasmid, gplas found none usable).
# Any other failure stays a failure. The marker file is read by adapt_gplas.sh, which is given OUT_DIR/results, so the marker is written THERE (the first version wrote
# it one level up, the adapter never saw it, and the fourth trial run still recorded the isolate as failed).
#
#   gplas_predict_or_none OUT_DIR GRAPH CLASSIFIER SAMPLE LOG   (needs profile_exec_in_dir from 04_run_tools.sh)
GPLAS_NO_SEEDS_MESSAGE="There are no suitable plasmids to create the walks"
GPLAS_NO_SEEDS_MARKER="results/gplas_no_plasmid_seeds.txt"   # relative to OUT_DIR, the folder the adapter reads

gplas_predict_or_none() {
    local out="$1" graph="$2" classifier="$3" sample="$4" log="$5" part rc=0
    part="${log}.predict.tmp"
    profile_exec_in_dir "$out" gplas -i "$graph" -c predict -P "$classifier" -n "$sample" > "$part" 2>&1 || rc=$?
    cat "$part" >> "$log"
    if [[ "$rc" -ne 0 ]] && grep -q "$GPLAS_NO_SEEDS_MESSAGE" "$part"; then
        mkdir -p "$out/results"
        printf '%s\n' "$GPLAS_NO_SEEDS_MESSAGE" > "$out/$GPLAS_NO_SEEDS_MARKER"
        rc=0
    fi
    rm -f "$part"
    return "$rc"
}
