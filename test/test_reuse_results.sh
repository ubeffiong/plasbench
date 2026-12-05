#!/usr/bin/env bash
# A finished tool result is reused only when everything that decides it is unchanged: across PlasBench versions, and from another results folder (REUSE_FROM).
# The real stage 4 runs a stand-in tool; the fingerprint marker is edited to look as if another version, or another command, had made it.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin" "$TMP/data/s1" "$TMP/results" "$TMP/logs"
printf '>c1\nACGTACGT\n' > "$TMP/data/s1/contigs.fasta"

cat > "$TMP/bin/rfplasmid" <<'EOS'
#!/usr/bin/env bash
echo "rfplasmid $*" >> "$RFPLASMID_CALLS_LOG"
species="" input="" out="" threads="" jelly=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --species) species="$2"; shift 2 ;;
        --input) input="$2"; shift 2 ;;
        --out) out="$2"; shift 2 ;;
        --threads) threads="$2"; shift 2 ;;
        --jelly) jelly=1; shift ;;
        *) shift ;;
    esac
done
if [[ -d "$out" ]]; then
    echo "rfplasmid: refusing to run -- $out already exists (real RFPlasmid would silently timestamp-suffix it instead)" >&2
    exit 1
fi
fasta_count="$(find "$input" -maxdepth 1 -name '*.fasta' | wc -l | tr -d ' ')"
if [[ "$fasta_count" -ne 1 ]]; then
    echo "rfplasmid: expected exactly 1 staged *.fasta in --input, found $fasta_count" >&2
    exit 1
fi
mkdir -p "$out"
{
    printf '"","prediction","votes chromosomal","votes plasmid","contigID"\n'
    printf '"g_1","p",0.10,0.90,"c1"\n'
} > "$out/prediction.csv"
EOS
chmod +x "$TMP/bin/rfplasmid"

run_stage() {
    rm -rf "$TMP/results"; mkdir -p "$TMP/results"
    PATH="$TMP/bin:$PATH" \
    DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/results" LOG_DIR="$TMP/logs" TMP_DIR="$TMP/tmp" \
    SAMPLE_SHEET="$TMP/sheet.tsv" REQUIRE_CURATED_METADATA=0 \
    RUN_MOB_RECON=0 RUN_PLATON=0 RUN_PLASMIDSPADES=0 RUN_GPLAS2_MOB=0 RUN_GPLAS2_EXTERNAL=0 RUN_GENOMAD=0 RUN_PLASME=0 RUN_PLASGRAPH2=0 \
    RFPLASMID_CALLS_LOG="$TMP/rfplasmid_calls.log" \
    "$@" bash "$ROOT/scripts/04_run_tools.sh" > "$TMP/stage.log" 2>&1
}

status_field() {  # status_field <column-index>
    awk -F'\t' -v c="$1" '$1=="s1" && $2=="rfplasmid" {print $c; exit}' "$TMP/results/tool_status.tsv"
}

printf 'sample_id\tassembly_accession\tsra_run\ns1\tGCF_1\tSRR1\n' > "$TMP/sheet.tsv"
fail() { echo "FAIL: $*" >&2; tail -15 "$TMP/stage.log" >&2; exit 1; }
export RFPLASMID_CALLS_LOG="$TMP/calls.log"
stage() {   # stage RESULTS_DIR ENV=VALUE...
    local results="$1"; shift
    mkdir -p "$results"
    PATH="$TMP/bin:$PATH" DATA_DIR="$TMP/data" RESULTS_DIR="$results" LOG_DIR="$TMP/logs" TMP_DIR="$TMP/tmp" SAMPLE_SHEET="$TMP/sheet.tsv" REQUIRE_CURATED_METADATA=0 \
      RUN_MOB_RECON=0 RUN_PLATON=0 RUN_PLASMIDSPADES=0 RUN_BASELINE_COVERAGE=0 RUN_BASELINE_REFERENCE=0 RUN_RFPLASMID=1 RFPLASMID_SPECIES=Generic \
      env "$@" bash "$ROOT/scripts/04_run_tools.sh" > "$TMP/stage.log" 2>&1 < /dev/null || fail "stage 4 failed"
}
runs() { local n=0; [[ -f "$TMP/calls.log" ]] && n="$(wc -l < "$TMP/calls.log")"; echo $((n)); }
state() { awk -F'\t' '$2 == "rfplasmid" { print $3 }' "$1/tool_status.tsv"; }
R="$TMP/a"; M="$R/s1/.rfplasmid.complete"
stage "$R" X=1; [[ "$(runs)" == 1 && "$(state "$R")" == completed ]] || fail "first run"
grep -q '^command=.' "$M" || fail "the marker must record the command"
stage "$R" X=1; [[ "$(runs)" == 1 && "$(state "$R")" == reused ]] || fail "an unchanged result is reused"
echo "unchanged: reused -> PASS"
sed -i.bak 's/^plasbench=.*/plasbench=0.0.1/' "$M"
stage "$R" X=1; [[ "$(runs)" == 1 && "$(state "$R")" == reused ]] || fail "only the version differs: reuse"
grep -q "made by PlasBench 0.0.1" "$TMP/stage.log" || fail "the log must say which version made it"
echo "only the version differs: reused, and said -> PASS"
stage "$R" REUSE_ACROSS_VERSIONS=0; [[ "$(runs)" == 2 ]] || fail "REUSE_ACROSS_VERSIONS=0 reruns"
sed -i.bak 's/^plasbench=.*/plasbench=0.0.1/; s/^command=.*/command=other/' "$M"
stage "$R" X=1; [[ "$(runs)" == 3 ]] || fail "another command must rerun"
sed -i.bak 's/^plasbench=.*/plasbench=0.0.1/; /^command=/d' "$M"
stage "$R" X=1; [[ "$(runs)" == 4 ]] || fail "an old marker without the command must rerun on a version change"
sed -i.bak '/^command=/d' "$M"
stage "$R" X=1; [[ "$(runs)" == 4 && "$(state "$R")" == reused ]] || fail "an old marker of the same version is still reused"
printf '>c1\nACGTACGTAAAA\n' > "$TMP/data/s1/contigs.fasta"
stage "$R" X=1; [[ "$(runs)" == 5 ]] || fail "changed contigs must rerun"
echo "another command, old marker on a new version, changed contigs: rerun -> PASS"
B="$TMP/b"
stage "$B" X=1; [[ "$(runs)" == 6 ]] || fail "without REUSE_FROM nothing is taken from elsewhere"
C="$TMP/c"
stage "$C" REUSE_FROM="$R"; [[ "$(runs)" == 6 && "$(state "$C")" == reused ]] || fail "REUSE_FROM brings a matching result"
[[ -s "$C/s1/pred_rfplasmid.plasmid.fasta" ]] || fail "the prediction must come with it"
cmp -s "$C/s1/pred_rfplasmid.plasmid.fasta" "$R/s1/pred_rfplasmid.plasmid.fasta" || fail "same prediction"
echo "REUSE_FROM: a matching result is brought over, only when asked -> PASS"
printf '>c1\nTTTTACGTAAAA\n' > "$TMP/data/s1/contigs.fasta"
D="$TMP/d"
stage "$D" REUSE_FROM="$R"; [[ "$(runs)" == 7 && "$(state "$D")" == completed ]] || fail "a result for other inputs is never brought over"
grep -q "not reused" "$TMP/stage.log" || fail "say why"
stage "$D" REUSE_FROM="$R" FORCE_RERUN_TOOLS=1; [[ "$(runs)" == 8 ]] || fail "FORCE_RERUN_TOOLS reruns"
echo "other inputs: not brought over; FORCE_RERUN_TOOLS reruns -> PASS"
echo "ALL REUSE TESTS PASSED"
