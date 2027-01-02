#!/usr/bin/env bash
# Sourced by tests that need a tool to be "not installed" on a machine that has it.
#   hide_tool NAME   prints a PATH like the current one, except that each directory holding NAME is replaced by a folder of links to everything else in it.
# The folders are made under $TMP (the test's own scratch directory), so the real installation is never touched and nothing has to be uninstalled.
hide_tool() {
    local name="$1" out="" d f n=0 dirs
    IFS=: read -ra dirs <<< "$PATH"
    for d in "${dirs[@]}"; do
        if [[ -x "$d/$name" ]]; then
            n=$((n + 1)); mkdir -p "$TMP/hide_${name}_$n"
            for f in "$d"/*; do [[ "${f##*/}" == "$name" ]] || ln -sf "$f" "$TMP/hide_${name}_$n/"; done
            out+="$TMP/hide_${name}_$n:"
        else
            out+="$d:"
        fi
    done
    printf '%s' "${out%:}"
}
