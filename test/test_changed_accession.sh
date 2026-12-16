#!/usr/bin/env bash
# A sheet whose assembly accession changed must not keep scoring against the old reference and truth.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
warn() { echo "$*" >&2; }
eval "$(sed -n '/^set_aside_other_reference()/,/^}/p' "$ROOT/scripts/01_download.sh")"
d="$TMP/s1"; mkdir -p "$d"
fill() { echo '>a' > "$d/reference.fna"; printf '{"assemblyAccession":"GCF_000001.2","role":"x"}\n' > "$d/sequence_report.jsonl"; echo t > "$d/truth.tsv"; }
fill
for same in GCF_000001.2 GCF_000001 NA "my_local_reference"; do
    ! set_aside_other_reference "$d" "$same" 2>/dev/null || { echo "FAIL: $same must keep the reference" >&2; exit 1; }
done
[[ -s "$d/reference.fna" && -s "$d/truth.tsv" ]] || { echo "FAIL: nothing may move for the same accession" >&2; exit 1; }
set_aside_other_reference "$d" GCF_000009.1 2>/dev/null || { echo "FAIL: another accession must be noticed" >&2; exit 1; }
[[ ! -e "$d/reference.fna" && ! -e "$d/truth.tsv" && -s "$d/previous_reference/GCF_000001.2/truth.tsv" && -s "$d/previous_reference/GCF_000001.2/reference.fna" ]] \
    || { echo "FAIL: the old reference and truth must be moved aside, not deleted" >&2; exit 1; }
grep -q 'set_aside_other_reference "\$SDIR" "\$ASM"' "$ROOT/scripts/01_download.sh" || { echo "FAIL: stage 1 does not call the check" >&2; exit 1; }
echo "PASS: a changed accession sets the old reference and truth aside"
