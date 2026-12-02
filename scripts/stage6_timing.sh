# scripts/stage6_timing.sh -- sourced by scripts/06_aggregate.sh and test/run_demo.sh, so the demo records the same timing table a real stage 6 does.
# Needs RESULTS_DIR (the folder the table goes in). Defines a python3 function that times every call that runs a *.py file; it changes neither the
# arguments nor the exit status. One line per call, appended by whichever job made it: <results>/benchmark.stage6_timing.tsv.
# How long each Python script of this stage took (whole seconds), so the cost of the analyses is measured rather than guessed. Every call below goes through this
# wrapper; it changes neither arguments nor exit status. One line per call, appended by whichever job made it: <results>/benchmark.stage6_timing.tsv.
STAGE6_TIMING_FILE="$RESULTS_DIR/benchmark.stage6_timing.tsv"
printf 'script	seconds	exit_code
' > "$STAGE6_TIMING_FILE"
python3() {
    local script="" arg started="$SECONDS" code=0
    for arg in "$@"; do
        case "$arg" in *.py) script="$(basename "$arg")"; break ;; esac
    done
    command python3 "$@" || code=$?
    [[ -n "$script" ]] && printf '%s	%s	%s
' "$script" "$((SECONDS - started))" "$code" >> "$STAGE6_TIMING_FILE"
    return "$code"
}
