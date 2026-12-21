#!/usr/bin/env bash
# set_phred_offset (scripts/lib.sh): Phred+33 is passed to SPAdes only when the quality characters do not show the encoding.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
warn() { :; }
eval "$(sed -n '/^set_phred_offset() {/,/^}/p' "$ROOT/scripts/lib.sh" | tr -d '\r')"
fail=0
check() {   # check NAME QUALITY_LINE EXPECTED
    local i; for i in 1 2 3; do printf '@r%s\nACGTACGT\n+\n%s\n' "$i" "$2"; done | gzip > "$tmp/r.fastq.gz"
    set_phred_offset "$tmp/r.fastq.gz"
    if [[ "$PHRED_OFFSET" == "$3" ]]; then echo "  ok   $1"; else echo "  FAIL $1: got '$PHRED_OFFSET'"; fail=1; fi
}
check "constant '?' (scores not kept): 33" '????????' 33
check "all between ';' and 'J': 33" 'ABCDFGHI' 33
check "a low character shows Phred+33: left to SPAdes" 'FFFF#FFF' ''
check "a high character shows Phred+64: left to SPAdes" 'ffffgggg' ''
set_phred_offset "$tmp/absent.fastq.gz"
if [[ -z "$PHRED_OFFSET" ]]; then echo "  ok   a missing file sets nothing"; else echo "  FAIL missing file"; fail=1; fi
[[ "$fail" -eq 0 ]] && echo "ALL PHRED OFFSET TESTS PASSED"
exit "$fail"
