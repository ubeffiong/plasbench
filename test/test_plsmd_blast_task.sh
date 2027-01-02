#!/usr/bin/env bash
# The installer makes the BLAST task of plsMD's preprocessing a setting without changing upstream's default.
#   the installer's sed turns `-task blastn \` into `-task "${PLSMD_BLAST_TASK:-blastn}" \` and nothing else
#   unset or empty value -> blastn (upstream's own mode); PLSMD_BLAST_TASK=megablast -> megablast
#   a second application changes nothing (re-running the installer is safe)
#   a layout that lacks the line is refused by the installer's own check (the check text is present)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

SEDLINE="$(grep -F "PLSMD_BLAST_TASK:-blastn}\" \\\\/'" "$ROOT/env/install_plsmd.sh" | head -1 || true)"
[[ -n "$SEDLINE" ]] || { echo "FAIL: the installer has no sed line for PLSMD_BLAST_TASK" >&2; exit 1; }
SED_EXPR="$(printf '%s' "$SEDLINE" | sed -E "s/^sed -i '(.*)' \"\\\$SRC.*$/\\1/")"

# upstream's block, as in plsMD revision 9cbff566 (plsMD_preprocessing.sh)
cat > "$TMP/pre.sh" <<'UP'
    blastn \
        -query "$f" \
        -task blastn \
        -db "$plsdb_path" \
        -num_threads "$num_threads" \
        -perc_identity 90
UP
sed -i "$SED_EXPR" "$TMP/pre.sh"
grep -Fq -- '-task "${PLSMD_BLAST_TASK:-blastn}" \' "$TMP/pre.sh" || { echo "FAIL: the task line was not rewritten" >&2; cat "$TMP/pre.sh" >&2; exit 1; }
[[ "$(wc -l < "$TMP/pre.sh")" == "6" && "$(grep -c -- '-task' "$TMP/pre.sh")" == "1" ]] || { echo "FAIL: the patch changed more than one line" >&2; exit 1; }
echo "the installer patch rewrites only the task line -> PASS"

task_of() {   # prints the value the patched line would pass to blastn
    local v; v="$(grep -F -- '-task' "$TMP/pre.sh" | sed -E 's/^ *-task (.*) \\$/\1/')"
    env "$@" bash -c "printf '%s' $v"
}
[[ "$(task_of -u PLSMD_BLAST_TASK)" == "blastn" ]] || { echo "FAIL: unset must give blastn" >&2; exit 1; }
[[ "$(task_of PLSMD_BLAST_TASK=)" == "blastn" ]] || { echo "FAIL: empty must give blastn" >&2; exit 1; }
[[ "$(task_of PLSMD_BLAST_TASK=megablast)" == "megablast" ]] || { echo "FAIL: megablast must give megablast" >&2; exit 1; }
echo "unset or empty gives upstream's blastn; megablast gives megablast -> PASS"

cp "$TMP/pre.sh" "$TMP/pre2.sh"; sed -i "$SED_EXPR" "$TMP/pre2.sh"
cmp -s "$TMP/pre.sh" "$TMP/pre2.sh" || { echo "FAIL: a second application changed the file" >&2; exit 1; }
echo "applying the patch twice changes nothing -> PASS"

grep -q "unexpected layout of plsMD_preprocessing.sh" "$ROOT/env/install_plsmd.sh" || { echo "FAIL: the installer must refuse a layout it cannot patch" >&2; exit 1; }
echo "the installer refuses an unexpected layout -> PASS"
grep -q 'export PLSMD_BLAST_TASK="${PLSMD_BLAST_TASK:-megablast}"' "$ROOT/config/config.sh" || { echo "FAIL: config.sh must default PLSMD_BLAST_TASK to megablast" >&2; exit 1; }
echo "PlasBench defaults the BLAST task to megablast; the patched script alone still falls back to upstream's blastn -> PASS"
echo "ALL PLSMD BLAST TASK TESTS PASSED"
