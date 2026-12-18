#!/usr/bin/env bash
# The plasmidID add-on's runner, with a stand-in plasmidID: only a failure while drawing Circos pictures, after fasta_files exist, is accepted.
set -u
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
RUN="$ROOT/tools.d/available/plasmidid/run.sh"
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/bin"
cat > "$WORK/bin/plasmidID" <<'STUB'
#!/usr/bin/env bash
out=$1
[ "$STUB_FASTA" = 1 ] && mkdir -p "$out/pid/s/fasta_files"
[ -n "$STUB_ERROR" ] && printf 'ERROR in Script %s on or near line 1; exiting with status 1\n' "$STUB_ERROR"
exit "$STUB_RC"
STUB
chmod +x "$WORK/bin/plasmidID"
FAILED=0
check() {  # label expected_rc fasta rc error
    rm -rf "$WORK/out"
    STUB_FASTA=$3 STUB_RC=$4 STUB_ERROR=$5 PATH="$WORK/bin:$PATH" bash "$RUN" "$WORK/out" "$WORK/out" >/dev/null 2>&1
    got=$?
    if [ "$got" -eq "$2" ]; then echo "  PASS $1"; else echo "  FAIL $1 (exit $got, wanted $2)"; FAILED=1; fi
}
check "a clean run succeeds"                                  0 1 0 ""
check "a Circos failure after the FASTA files is accepted"    0 1 1 draw_circos_images.sh
check "a Circos failure with no fasta_files stays a failure"  1 0 1 draw_circos_images.sh
check "any other failure stays a failure"                     1 1 1 filter_fasta.sh
[ "$FAILED" -eq 0 ] && echo "PLASMIDID ADD-ON TESTS PASSED" || { echo "PLASMIDID ADD-ON TESTS FAILED"; exit 1; }
