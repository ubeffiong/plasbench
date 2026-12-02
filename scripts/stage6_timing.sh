# shellcheck shell=bash
# scripts/stage6_timing.sh -- sourced by scripts/06_aggregate.sh and test/run_demo.sh, so the demo records the same timing table a real stage 6 does.
# Needs RESULTS_DIR (the folder the table goes in). Defines a python3 function that times every call that runs a *.py file; it changes neither the
# arguments nor the exit status. One line per call, appended by whichever job made it: <results>/benchmark.stage6_timing.tsv (script, seconds, exit_code).
# Timing makes the cost of the analyses measured rather than guessed.
STAGE6_TIMING_FILE="$RESULTS_DIR/benchmark.stage6_timing.tsv"
printf 'script\tseconds\texit_code\n' > "$STAGE6_TIMING_FILE"

# A script listed in config/stage6_inputs.tsv is not started when an input it needs is absent or empty: it is recorded as "skipped" (exit_code column) with the reason, and returns 0.
STAGE6_INPUTS_FILE="${STAGE6_INPUTS_FILE:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../config/stage6_inputs.tsv}"
stage6_missing_input() {
    local name="$1" script requires why file
    [[ -f "$STAGE6_INPUTS_FILE" ]] || return 1
    while IFS=$'\t' read -r script requires why; do
        [[ "$script" == "$name" ]] || continue
        local parts
        IFS=';' read -ra parts <<< "$requires"
        for file in "${parts[@]}"; do
            [[ -s "$RESULTS_DIR/$file" ]] || { STAGE6_SKIP_WHY="needs $file ($why)"; return 0; }
        done
    done < <(grep -v '^#' "$STAGE6_INPUTS_FILE" | tr -d '\r')
    return 1
}
python3() {
    local script="" arg started="$SECONDS" code=0
    for arg in "$@"; do
        case "$arg" in *.py) script="$(basename "$arg")"; break ;; esac
    done
    if [[ -n "$script" ]] && stage6_missing_input "$script"; then
        printf '%s\t0\tskipped\n' "$script" >> "$STAGE6_TIMING_FILE"
        echo "[stage 6] skipped $script: $STAGE6_SKIP_WHY" >&2
        return 0
    fi
    command python3 "$@" || code=$?
    [[ -n "$script" ]] && printf '%s\t%s\t%s\n' "$script" "$((SECONDS - started))" "$code" >> "$STAGE6_TIMING_FILE"
    return "$code"
}
