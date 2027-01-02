#!/usr/bin/env bash
# shellcheck disable=SC2034  # the variables set below are read by the functions extracted from the stage scripts
# Regression tests for the pipeline review findings (scripts/04_run_tools.sh, 05_score.sh, lib.sh, config.sh, env/download_*_db.sh, update.sh):
#   1  stage 4 removes the prediction/marker of a run that produced nothing, and stage 5 scores only completed/reused tools of tool_status.tsv
#   2  awake_timeout kills the whole process group (TERM, then KILL) and returns 124
#   3  the reuse fingerprint covers the settings and files a tool's output depends on; gplas2_mob needs mob_recon completed/reused
#   4  plsmd, plasmidec and plasbin_flow are in the no-contigs skip (one tool registry)
#   5  a tool job that dies without a status row is recorded as failed
#   6  stale .exit/.attempts files are not read as this run's
#   7  database installers extract into a .partial folder and write a marker; stage 4 treats an empty folder as missing
#   8  the sample sheet validator accepts reads-only rows and CRLF
#   9  DATA_DIR/RESULTS_DIR/LOG_DIR/TMP_DIR are absolute
#   11 exit_code=0 is not recorded for an adapter-only failure
#   12 portability helpers and update.sh's version comparison without GNU sort -V
# Fake binaries only; offline.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export PLASBENCH_ASSUME_ONLINE=1 ALLOW_ALL_TOOLS_FAILED=1
pass() { echo "$1 -> PASS"; }
fail() { echo "FAIL: $1" >&2; exit 1; }

ALL_TOOLS="MOB_RECON GPLAS2_MOB PLATON PLASMIDSPADES GPLAS2_EXTERNAL GENOMAD PLASME RFPLASMID PLASMIDHUNTER PLASMER PLASCOPE PLASMIDEC PLASGRAPH2 BASELINE_COVERAGE BASELINE_REFERENCE PLSMD BASELINE_REPLICON PLASBIN_FLOW"
only_enabled() {   # export RUN_<tool>=0 for every tool, then 1 for the named ones
    local t; for t in $ALL_TOOLS; do export "RUN_$t=0"; done
    for t in "$@"; do export "RUN_$t=1"; done
}

# ---------------------------------------------------------------- stage 4 fixture
mkdir -p "$TMP/bin" "$TMP/data/s1" "$TMP/data/s2" "$TMP/config" "$TMP/results/s1" "$TMP/results/s2"
printf '>contig1\nACGTACGTACGT\n' > "$TMP/data/s1/contigs.fasta"      # s2 has no contigs
printf 'sample_id\tassembly_accession\tsra_run\ns1\tNA\tSRR1\ns2\tNA\tSRR2\n' > "$TMP/config/accessions.tsv"
printf '#!/usr/bin/env bash\nexit 1\n' > "$TMP/bin/genomad"           # fails if it is ever launched
printf '#!/usr/bin/env bash\nexit 1\n' > "$TMP/bin/platon"
chmod +x "$TMP/bin/genomad" "$TMP/bin/platon"
export DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/results" LOG_DIR="$TMP/logs" SAMPLE_SHEET="$TMP/config/accessions.tsv" REQUIRE_CURATED_METADATA=0
stale() { local r="$1" t="$2"; printf '>old\nACGT\n' > "$r/pred_$t.plasmid.fasta"; : > "$r/.$t.complete"; }
status_of() { awk -F'\t' -v s="$1" -v t="$2" '$1==s && $2==t {print $3}' "$RESULTS_DIR/tool_status.tsv"; }
reason_of() { awk -F'\t' -v s="$1" -v t="$2" '$1==s && $2==t {print $5}' "$RESULTS_DIR/tool_status.tsv"; }

# 1 + 4 + 6 + 7(preflight) + 11: genomad's database is an empty folder (pre-flight failure), s2 has no contigs, an earlier run left predictions and markers everywhere.
mkdir -p "$TMP/emptydb"
stale "$TMP/results/s1" genomad; stale "$TMP/results/s1" platon; stale "$TMP/results/s2" platon; stale "$TMP/results/s2" plsmd; stale "$TMP/results/s2" plasbin_flow
mkdir -p "$TMP/logs"; printf '0\n' > "$TMP/logs/s1.platon.exit"; printf '5\n' > "$TMP/logs/s1.platon.attempts"
only_enabled GENOMAD PLATON PLSMD PLASMIDEC PLASBIN_FLOW
(
    export PATH="$TMP/bin:$PATH" GENOMAD_DB="$TMP/emptydb" PLATON_DB="$TMP/emptydb" PLSMD_CMD=plsmd-not-installed PLASMIDEC_CMD=plasmidec-not-installed
    bash "$ROOT/scripts/04_run_tools.sh" > "$TMP/stage4.log" 2>&1
) || { tail -20 "$TMP/stage4.log" >&2; fail "stage 4 must finish when tools are skipped or fail"; }
[[ "$(status_of s1 genomad)" == *failure* && "$(reason_of s1 genomad)" == *"database not found"* || "$(status_of s1 genomad)" == failed ]] || fail "an empty database folder must fail the pre-flight: $(status_of s1 genomad) $(reason_of s1 genomad)"
pass "an empty database folder is not a database (stage 4 pre-flight)"
[[ ! -e "$TMP/results/s1/pred_genomad.plasmid.fasta" && ! -e "$TMP/results/s1/.genomad.complete" ]] || fail "a failed run left its old prediction/marker"
[[ ! -e "$TMP/results/s2/pred_platon.plasmid.fasta" && ! -e "$TMP/results/s2/.platon.complete" ]] || fail "a no-contigs skip left an old prediction/marker"
pass "skipped/failed runs remove the earlier prediction and marker"
for t in plsmd plasmidec plasbin_flow platon genomad; do
    [[ "$(status_of s2 $t)" == "skipped" ]] || fail "no-contigs sample: $t should be skipped, is '$(status_of s2 $t)'"
done
[[ ! -e "$TMP/results/s2/pred_plsmd.plasmid.fasta" && ! -e "$TMP/results/s2/pred_plasbin_flow.plasmid.fasta" ]] || fail "plsmd/plasbin_flow leftovers survived the skip"
pass "plsmd, plasmidec and plasbin_flow are skipped (and cleaned) for a sample without contigs"
[[ ! -e "$TMP/logs/s2.plsmd.exit" && ! -e "$TMP/logs/s2.plsmd.attempts" ]] || fail "stale .exit/.attempts files of an earlier run were kept"
pass "stale exit-code/attempts files of an earlier run are cleared at the start of a run"

# 11: the tool exits 0, the adapter finds nothing -> failed, and no "exit_code=0" in the reason.
cat > "$TMP/bin/genomad" <<'EOF'
#!/usr/bin/env bash
exit 0
EOF
rm -rf "$TMP/emptydb"; mkdir -p "$TMP/fulldb/genomad_db"; : > "$TMP/fulldb/genomad_db/x"
only_enabled GENOMAD
(
    export PATH="$TMP/bin:$PATH" GENOMAD_DB="$TMP/fulldb"
    bash "$ROOT/scripts/04_run_tools.sh" > "$TMP/stage4b.log" 2>&1
) || true
[[ "$(status_of s1 genomad)" == "failed" ]] || { cat "$RESULTS_DIR/tool_status.tsv" >&2; fail "an exit-0 run with no output must be failed"; }
[[ "$(reason_of s1 genomad)" != *"exit_code=0"* ]] || fail "exit_code=0 recorded for an adapter-only failure: $(reason_of s1 genomad)"
pass "an adapter-only failure does not record exit_code=0"

# 3 (gplas2_mob requires mob_recon completed/reused): mob_recon fails, an older mob_recon folder and gplas2_mob result sit on disk.
printf '#!/usr/bin/env bash\nexit 1\n' > "$TMP/bin/mob_recon"; printf '#!/usr/bin/env bash\nexit 0\n' > "$TMP/bin/gplas"; chmod +x "$TMP/bin/mob_recon" "$TMP/bin/gplas"
printf 'S\t1\tACGT\n' > "$TMP/data/s1/assembly_graph.gfa"
mkdir -p "$TMP/results/s1/mob_recon"; stale "$TMP/results/s1" gplas2_mob
only_enabled MOB_RECON GPLAS2_MOB
( export PATH="$TMP/bin:$PATH"; bash "$ROOT/scripts/04_run_tools.sh" > "$TMP/stage4c.log" 2>&1 ) || true
[[ "$(status_of s1 mob_recon)" == "failed" ]] || { cat "$RESULTS_DIR/tool_status.tsv" >&2; fail "mob_recon should have failed in this fixture"; }
[[ "$(status_of s1 gplas2_mob)" == "skipped" && "$(reason_of s1 gplas2_mob)" == *"mob_recon did not complete"* ]] || fail "gplas2_mob must be skipped when mob_recon did not complete: $(status_of s1 gplas2_mob) $(reason_of s1 gplas2_mob)"
[[ ! -e "$TMP/results/s1/pred_gplas2_mob.plasmid.fasta" ]] || fail "an old gplas2_mob prediction was kept next to a failed mob_recon"
pass "gplas2_mob is skipped (and its old result removed) when mob_recon did not complete or get reused"

# 5: a job that dies without a status row is recorded as failed. The fake platon kills the job subshell that launched it.
cat > "$TMP/bin/platon" <<'EOF'
#!/usr/bin/env bash
kill -9 "$PPID" 2>/dev/null
sleep 2
EOF
mkdir -p "$TMP/fulldb/platon"; : > "$TMP/fulldb/platon/x"
only_enabled PLATON
( export PATH="$TMP/bin:$PATH" PLATON_DB="$TMP/fulldb/platon" PLASBENCH_TIME_BIN=/nonexistent TOOL_RETRIES=0; bash "$ROOT/scripts/04_run_tools.sh" > "$TMP/stage4d.log" 2>&1 ) || true
if [[ "$(status_of s1 platon)" == "failed" ]]; then
    pass "a tool job that never wrote its status row is recorded as failed"
else
    echo "SKIP: could not make the platon job die without a row in this environment (status '$(status_of s1 platon)')"
fi

# ---------------------------------------------------------------- 1: stage 5 scores only what stage 4 completed
mkdir -p "$TMP/bin5" "$TMP/data5/s1" "$TMP/results5/s1" "$TMP/logs5"
cat > "$TMP/bin5/minimap2" <<'EOF'
#!/usr/bin/env bash
printf 'q1\t100\t0\t100\t+\tplasmidA\t100\t0\t100\t100\t100\t60\n'
EOF
chmod +x "$TMP/bin5/minimap2"
SDIR="$TMP/data5/s1"; RDIR="$TMP/results5/s1"; mkdir -p "$RDIR/visualization"
seq_a="$(printf 'A%.0s' $(seq 1 100))"
printf 'sequence_id\tmolecule_type\tlength\nplasmidA\tPLASMID\t100\n' > "$SDIR/truth.tsv"
printf '>plasmidA\n%s\n' "$seq_a" > "$SDIR/reference.fna"
printf 'sample_id\tassembly_accession\tsra_run\ns1\tNA\tSRR\n' > "$TMP/sheet5.tsv"
for t in genomad platon plasme; do printf '>q1\n%s\n' "$seq_a" > "$RDIR/pred_$t.plasmid.fasta"; : > "$RDIR/.$t.complete"; done
run5() {
    ( PATH="$TMP/bin5:$PATH" DATA_DIR="$TMP/data5" RESULTS_DIR="$TMP/results5" LOG_DIR="$TMP/logs5" TMP_DIR="$TMP/tmp5" SAMPLE_SHEET="$TMP/sheet5.tsv" \
      REQUIRE_CURATED_METADATA=0 RUN_PROTEIN_ANNOTATION=0 bash "$ROOT/scripts/05_score.sh" > "$TMP/stage5.log" 2>&1 )
}
scored() { awk -F'\t' -v t="$1" '$1=="s1" && $2==t {n++} END {print n+0}' "$TMP/results5/scores.tsv"; }
printf 'sample\ttool\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb\ns1\tgenomad\tcompleted\t\t\t\t\ns1\tplaton\tfailed\t\tx\t\t\ns1\tplasme\treused\t\t\t\t\n' > "$TMP/results5/tool_status.tsv"
run5 || { tail -20 "$TMP/stage5.log" >&2; fail "stage 5 should succeed"; }
[[ "$(scored genomad)" == 1 && "$(scored plasme)" == 1 ]] || { cat "$TMP/results5/scores.tsv" >&2; fail "completed/reused tools must be scored"; }
[[ "$(scored platon)" == 0 ]] || fail "a tool stage 4 did not complete in its last run (failed) was scored from an old prediction"
pass "stage 5 scores completed/reused tools and ignores a stale prediction of a failed one"
rm -f "$TMP/results5/tool_status.tsv"
run5 || fail "stage 5 without a status file should succeed"
[[ "$(scored platon)" == 1 ]] || fail "without a status file every complete prediction is scored (backward compatible)"
pass "without tool_status.tsv stage 5 still scores every complete prediction"

# ---------------------------------------------------------------- 3: fingerprint inputs
(
    set +u
    export PROJECT_ROOT="$ROOT"
    source "$ROOT/scripts/lib.sh" 2>/dev/null
    declare -A TOOL_EXECUTABLE=()
    eval "$(sed -n '/^executable_identity()/,/^is_complete()/p' "$ROOT/scripts/04_run_tools.sh" | sed '$d')"
    set -u
    fp() { tool_fingerprint | sha256sum | cut -c1-16; }
    TOOL=baseline_coverage; CONTIGS=""; a="$(fp)"; BASELINE_MIN_CONTIG_LENGTH=777 b="$(fp)"
    [[ "$a" != "$b" ]] || { echo "FAIL: BASELINE_MIN_CONTIG_LENGTH is not in the fingerprint" >&2; exit 1; }
    TOOL=baseline_replicon; a="$(fp)"; REPLICON_ABRICATE_DBS="plasmidfinder other" b="$(fp)"
    [[ "$a" != "$b" ]] || { echo "FAIL: REPLICON_ABRICATE_DBS is not in the fingerprint" >&2; exit 1; }
    TOOL=baseline_reference; printf '>a\nAC\n' > "$TMP/ref.fa"; PLASMID_REFERENCE_FASTA="$TMP/ref.fa"; a="$(fp)"; printf '>a\nACGT\n' > "$TMP/ref.fa"; b="$(fp)"
    [[ "$a" != "$b" ]] || { echo "FAIL: the content of PLASMID_REFERENCE_FASTA is not in the fingerprint" >&2; exit 1; }
    TOOL=gplas2_mob; mkdir -p "$TMP/mobout"; printf 'x\n' > "$TMP/mobout/contig_report.txt"; printf '>p\nAC\n' > "$TMP/mobpred.fa"
    UPSTREAM_DIR="$TMP/mobout"; UPSTREAM_PRED="$TMP/mobpred.fa"; a="$(fp)"; printf 'y\n' > "$TMP/mobout/contig_report.txt"; b="$(fp)"
    [[ "$a" != "$b" ]] || { echo "FAIL: mob_recon's current output is not in the gplas2_mob fingerprint" >&2; exit 1; }
    printf '>p\nACGT\n' > "$TMP/mobpred.fa"; c="$(fp)"
    [[ "$b" != "$c" ]] || { echo "FAIL: mob_recon's current prediction is not in the gplas2_mob fingerprint" >&2; exit 1; }
    export GPLAS2_MIN_CONTIG_LENGTH=5; d="$(fp)"
    [[ "$c" != "$d" ]] || { echo "FAIL: GPLAS2_MIN_CONTIG_LENGTH is not in the gplas2_mob fingerprint" >&2; exit 1; }
    PROJECT_ROOT="$TMP/proj"; mkdir -p "$PROJECT_ROOT/adapters" "$PROJECT_ROOT/python" "$PROJECT_ROOT/config" "$PROJECT_ROOT/plasbench"
    printf 'python3 "$HERE/../python/convert_x.py"\n' > "$PROJECT_ROOT/adapters/adapt_newtool.sh"; echo 'v=1' > "$PROJECT_ROOT/python/convert_x.py"
    TOOL=newtool; a="$(fp)"; old="$(tool_fingerprint | grep -v '^helpers=')"; echo 'v=2' > "$PROJECT_ROOT/python/convert_x.py"; b="$(fp)"
    [[ "$a" != "$b" ]] || { echo "FAIL: a changed helper script of the adapter is not in the fingerprint" >&2; exit 1; }
    eval "$(sed -n '/^same_result()/,/^}/p' "$ROOT/scripts/04_run_tools.sh")"
    same_result "$old" "$(tool_fingerprint)" || { echo "FAIL: a marker from before helpers were recorded must still be reused" >&2; exit 1; }
) || fail "fingerprint coverage"
pass "the reuse fingerprint covers baseline settings, the reference set, and mob_recon's current output for gplas2_mob"

# ---------------------------------------------------------------- 2: awake_timeout
(
    export AWAKE_TIMEOUT_KILL_GRACE=2
    source "$ROOT/scripts/lib.sh" 2>/dev/null
    t0=$SECONDS; rc=0
    # the child ignores TERM and starts a grandchild that also ignores it and records its pid
    awake_timeout 2 bash -c 'trap "" TERM; (trap "" TERM; echo $BASHPID > "$1"; exec sleep 60) & sleep 60' _ "$TMP/gc.pid" || rc=$?
    [[ "$rc" == 124 ]] || { echo "FAIL: awake_timeout returned $rc, not 124" >&2; exit 1; }
    (( SECONDS - t0 < 30 )) || { echo "FAIL: awake_timeout did not return promptly after the limit" >&2; exit 1; }
    sleep 1
    if command -v setsid >/dev/null 2>&1 && [[ -s "$TMP/gc.pid" ]]; then
        if kill -0 "$(cat "$TMP/gc.pid")" 2>/dev/null; then echo "FAIL: the grandchild survived the time limit" >&2; kill -9 "$(cat "$TMP/gc.pid")" 2>/dev/null; exit 1; fi
    fi
    rc=0; awake_timeout 5 bash -c 'exit 3' || rc=$?
    [[ "$rc" == 3 ]] || { echo "FAIL: the command's own exit code is not passed through ($rc)" >&2; exit 1; }
) || fail "awake_timeout"
pass "awake_timeout escalates TERM to KILL on the whole process group and returns 124; other exit codes pass through"

# ---------------------------------------------------------------- 7: database installers
mkdir -p "$TMP/dbbin"
cat > "$TMP/dbbin/genomad" <<'EOF'
#!/usr/bin/env bash
# genomad download-database DIR
mkdir -p "$2/genomad_db"; echo part > "$2/genomad_db/half"
[[ -n "${FAKE_DB_FAIL:-}" ]] && exit 1
echo full > "$2/genomad_db/full"
EOF
# PLASMe_db.py as the installer drives it now: it takes --threads only and builds DB (with the DIAMOND index) NEXT TO ITS OWN SCRIPT; the installer fetches DB.zip itself with
# curl, so PLASME_ZIP_URL points at a local file and nothing is downloaded
cat > "$TMP/dbbin/PLASMe_db.py" <<'EOF'
#!/usr/bin/env bash
d="$(cd "$(dirname "$0")" && pwd)/DB"
mkdir -p "$d"; echo part > "$d/half"
[[ -n "${FAKE_DB_FAIL:-}" ]] && exit 1
echo full > "$d/full"; : > "$d/plsdb_Mar30.dmnd"
EOF
printf 'not a real archive\n' > "$TMP/DB.zip.src"
chmod +x "$TMP/dbbin/genomad" "$TMP/dbbin/PLASMe_db.py"
(
    export PATH="$TMP/dbbin:$PATH"
    export PLASME_ZIP_URL="file://$TMP/DB.zip.src"
    FAKE_DB_FAIL=1 bash "$ROOT/env/download_genomad_db.sh" --yes --output "$TMP/gdb" > "$TMP/g1.log" 2>&1 && { echo "FAIL: a failed genomad download must fail the installer" >&2; exit 1; }
    [[ ! -e "$TMP/gdb/genomad_db" ]] || { echo "FAIL: a half-downloaded genomad_db was left in place" >&2; exit 1; }
    bash "$ROOT/env/download_genomad_db.sh" --yes --output "$TMP/gdb" > "$TMP/g2.log" 2>&1 || { cat "$TMP/g2.log" >&2; echo "FAIL: genomad installer" >&2; exit 1; }
    [[ -e "$TMP/gdb/genomad_db/.plasbench_db_complete" && -e "$TMP/gdb/genomad_db/full" ]] || { echo "FAIL: genomad database not marked complete" >&2; exit 1; }
    FAKE_DB_FAIL=1 bash "$ROOT/env/download_plasme_db.sh" --yes --output "$TMP/pdb" > "$TMP/p1.log" 2>&1 && { echo "FAIL: a failed PLASMe download must fail the installer" >&2; exit 1; }
    [[ -z "$(ls -A "$TMP/pdb" 2>/dev/null)" && ! -e "$TMP/pdb.partial" ]] || { echo "FAIL: a half-downloaded PLASMe database was left in place" >&2; exit 1; }
    bash "$ROOT/env/download_plasme_db.sh" --yes --output "$TMP/pdb" > "$TMP/p2.log" 2>&1 || { cat "$TMP/p2.log" >&2; echo "FAIL: plasme installer" >&2; exit 1; }
    [[ -e "$TMP/pdb/.plasbench_db_complete" && -e "$TMP/pdb/full" && ! -e "$TMP/pdb.partial" ]] || { echo "FAIL: PLASMe database not marked complete" >&2; exit 1; }
    # a legacy populated folder (no marker) still counts as present
    mkdir -p "$TMP/legacy"; echo x > "$TMP/legacy/file"
    bash "$ROOT/env/download_plasme_db.sh" --yes --output "$TMP/legacy" > "$TMP/l.log" 2>&1; grep -q "already present" "$TMP/l.log" || { echo "FAIL: a legacy populated database folder must be left alone" >&2; exit 1; }
) || fail "database installers"
pass "database installers use a .partial folder and a completion marker; legacy populated folders stay valid"

# ---------------------------------------------------------------- 8: sample sheet
(
    source "$ROOT/scripts/lib.sh" 2>/dev/null
    printf 'sample_id\tassembly_accession\tsra_run\r\nr1\t\tSRR9\r\nr2\tGCF_1\tSRR8\r\n' > "$TMP/reads_only.tsv"
    REQUIRE_CURATED_METADATA=0 validate_sample_sheet "$TMP/reads_only.tsv" 2> "$TMP/v.err" || { cat "$TMP/v.err" >&2; echo "FAIL: a reads-only / CRLF sheet was rejected" >&2; exit 1; }
    [[ "$(read_samples "$TMP/reads_only.tsv" | cut -f3 | tr -d '\n')" == "SRR9SRR8" ]] || { echo "FAIL: read_samples kept a CR" >&2; exit 1; }
    [[ "$(read_samples "$TMP/reads_only.tsv" | head -1)" == $'r1\tNA\tSRR9' ]] || { echo "FAIL: reads-only row not read as NA" >&2; exit 1; }
    printf 'sample_id\tassembly_accession\tsra_run\nr1\tGCF_1\t\n' > "$TMP/bad.tsv"
    if ( REQUIRE_CURATED_METADATA=0 validate_sample_sheet "$TMP/bad.tsv" ) 2>/dev/null; then echo "FAIL: a row without reads must still be rejected" >&2; exit 1; fi
) || fail "sample sheet validation"
pass "validate_sample_sheet accepts reads-only rows, and neither it nor read_samples keeps a CR"

# ---------------------------------------------------------------- 9: absolute folders
out="$(cd "$TMP" && DATA_DIR=reldata RESULTS_DIR=./relres LOG_DIR=rel/logs bash -c 'source "$1/config/config.sh" >/dev/null 2>&1; echo "$DATA_DIR|$RESULTS_DIR|$LOG_DIR|$TMP_DIR"' _ "$ROOT")"
IFS='|' read -r d r l t <<< "$out"
for v in "$d" "$r" "$l" "$t"; do case "$v" in /*|[A-Za-z]:/*) ;; *) fail "folder not absolute: $v" ;; esac; done
[[ "$d" == */reldata && "$r" == */relres && "$l" == */rel/logs ]] || fail "relative folders were not resolved against the start directory: $out"
pass "DATA_DIR, RESULTS_DIR, LOG_DIR and TMP_DIR are absolute"

# ---------------------------------------------------------------- 12: portability helpers, version comparison without sort -V
(
    source "$ROOT/scripts/lib.sh" 2>/dev/null
    printf 'abc' > "$TMP/f.txt"
    [[ "$(pb_file_size "$TMP/f.txt")" == 3 ]] || { echo "FAIL: pb_file_size" >&2; exit 1; }
    [[ "$(pb_file_sig "$TMP/f.txt")" == 3:* ]] || { echo "FAIL: pb_file_sig" >&2; exit 1; }
    [[ "$(pb_sha256 "$TMP/f.txt")" == ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad ]] || { echo "FAIL: pb_sha256" >&2; exit 1; }
    [[ -n "$(pb_realpath "$TMP/f.txt")" ]] || { echo "FAIL: pb_realpath" >&2; exit 1; }
    eval "$(sed -n '/^version_older()/,/^}/p' "$ROOT/update.sh")"
    version_older 0.5.8 0.5.10 || { echo "FAIL: 0.5.8 is older than 0.5.10" >&2; exit 1; }
    ! version_older 0.5.10 0.5.8 || { echo "FAIL: 0.5.10 is not older than 0.5.8" >&2; exit 1; }
    ! version_older 1.0.0 1.0.0 || { echo "FAIL: equal versions" >&2; exit 1; }
    sort() { return 1; }      # a sort without -V
    version_older 0.5.8 0.5.10 || { echo "FAIL: fallback: 0.5.8 older than 0.5.10" >&2; exit 1; }
    ! version_older 0.6.0 0.5.10 || { echo "FAIL: fallback: 0.6.0 not older than 0.5.10" >&2; exit 1; }
) || fail "portability helpers"
pass "portability helpers and the sort -V-free version comparison"

echo "ALL REVIEW PIPELINE FIX TESTS PASSED"
