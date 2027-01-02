#!/usr/bin/env bash
# The fused (consensus) methods through the real stage 4: they run after the tools they read, read only tools that completed, record a method that cannot apply as skipped (never a zero
# score), keep their status out of tool_status.tsv, and leave nothing behind when switched off. Uses fake parent tools; runs offline.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
trap '[[ -n "${KEEP_TMP:-}" ]] && echo "kept: $TMP" >&2 || rm -rf "$TMP"' EXIT
python3 - "$TMP" <<'PY'
import random, sys
from pathlib import Path
tmp = Path(sys.argv[1])
rng = random.Random(7)
seq = lambda n: "".join(rng.choice("ACGT") for _ in range(n))
(tmp / "data" / "s1").mkdir(parents=True)
(tmp / "config").mkdir()
(tmp / "bin").mkdir()
contigs = {"NODE_1_length_20000_cov_10.0": seq(20000), "NODE_2_length_12000_cov_30.0": seq(12000), "NODE_3_length_9000_cov_31.0": seq(9000)}
(tmp / "data" / "s1" / "contigs.fasta").write_text("".join(f">{k}\n{v}\n" for k, v in contigs.items()))
(tmp / "config" / "accessions.tsv").write_text("sample_id\tassembly_accession\tsra_run\ns1\tNA\tSRR1\n")
names = list(contigs)
# the reference the contigs were cut from: one chromosome and two plasmids, so stage 5 can score a prediction
(tmp / "data" / "s1" / "reference.fna").write_text(f">chr1\n{contigs[names[0]]}\n>pA\n{contigs[names[1]]}\n>pB\n{contigs[names[2]]}\n")
(tmp / "data" / "s1" / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\nchr1\tCHROMOSOME\t20000\npA\tPLASMID\t12000\npB\tPLASMID\t9000\n")
(tmp / "data" / "s1" / "truth_amr.tsv").write_text("sequence_id\tstart\tend\tgene_name\n")
(tmp / "data" / "s1" / "truth_circular.tsv").write_text("sequence_id\n")
PY
printf '@r1\nACGT\n+\nIIII\n' | gzip > "$TMP/data/s1/SRR1_1.trim.fastq.gz"; cp "$TMP/data/s1/SRR1_1.trim.fastq.gz" "$TMP/data/s1/SRR1_2.trim.fastq.gz"

# mob_recon: contigs 2 and 3 are one plasmid cluster with a replicon; contig 1 is chromosome
cat > "$TMP/bin/mob_recon" <<'STUB'
#!/usr/bin/env bash
outdir=""; infile=""; while [[ $# -gt 0 ]]; do case "$1" in --outdir) outdir="$2"; shift 2;; --infile) infile="$2"; shift 2;; *) shift;; esac; done
mkdir -p "$outdir"
python3 - "$infile" "$outdir" <<'PY'
import sys
from pathlib import Path
infile, out = sys.argv[1], Path(sys.argv[2])
recs, name = {}, None
for line in open(infile):
    if line.startswith(">"):
        name = line[1:].split()[0]; recs[name] = []
    else:
        recs[name].append(line.strip())
plasmid = [n for n in recs if "_2_" in n or "_3_" in n]
(out / "plasmid_AA100.fasta").write_text("".join(f">{n}\n{''.join(recs[n])}\n" for n in plasmid))
(out / "chromosome.fasta").write_text("".join(f">{n}\n{''.join(recs[n])}\n" for n in recs if n not in plasmid))
(out / "mobtyper_results.txt").write_text("sample_id\tnum_contigs\n")
hdr = "sample_id\tmolecule_type\tprimary_cluster_id\tsecondary_cluster_id\tcontig_id\tsize\tgc\tmd5\tcircularity_status\trep_type(s)\trep_type_accession(s)\trelaxase_type(s)\n"
rows = "".join(f"s1\t{'plasmid' if n in plasmid else 'chromosome'}\t{'AA100' if n in plasmid else '-'}\t-\t{n}\t100\t0.5\tx\t-\t{'IncFII' if '_2_' in n else '-'}\t-\t-\n" for n in recs)
(out / "contig_report.txt").write_text(hdr + rows)
PY
STUB
# platon: calls contigs 2 and 3 plasmid
cat > "$TMP/bin/platon" <<'STUB'
#!/usr/bin/env bash
outdir="" prefix="" infile=""; while [[ $# -gt 0 ]]; do case "$1" in --output) outdir="$2"; shift 2;; --prefix) prefix="$2"; shift 2;; --db) shift 2;; --threads) shift 2;; *) infile="$1"; shift;; esac; done
mkdir -p "$outdir"
python3 - "$infile" "$outdir/$prefix.plasmid.fasta" <<'PY'
import sys
keep, name, out = False, None, open(sys.argv[2], "w")
for line in open(sys.argv[1]):
    if line.startswith(">"):
        keep = "_2_" in line or "_3_" in line
    if keep:
        out.write(line)
PY
printf 'ID\n' > "$outdir/$prefix.tsv"
STUB
chmod +x "$TMP/bin/mob_recon" "$TMP/bin/platon"

run() {   # run NAME [env...]
    local name="$1"; shift
    env DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/res_$name" LOG_DIR="$TMP/logs_$name" TMP_DIR="$TMP/tmp" SAMPLE_SHEET="$TMP/config/accessions.tsv" REQUIRE_CURATED_METADATA=0 \
        RUN_BASELINE_COVERAGE=0 RUN_BASELINE_REFERENCE=0 RUN_BASELINE_REPLICON=0 TOOL_RETRIES=0 PATH="$TMP/bin:$PATH" PLATON_DB="$TMP" "$@" \
        timeout 300 bash "$ROOT/scripts/04_run_tools.sh" > "$TMP/$name.log" 2>&1
}
col() { awk -F'\t' -v t="$2" -v c="$3" -v f="$4" '$2 == t {print $c}' "$TMP/res_$1/$4"; }

# 1. two independent families agree on contigs 2 and 3: consensus_k keeps them, in MOB-recon's bin
run both RUN_MOB_RECON=1 RUN_PLATON=1 RUN_CONSENSUS_K=1 RUN_CONSENSUS_K_RULES=1 RUN_CONSENSUS_MOB_GPLAS2=1 || { echo "FAIL: stage 4 with the fused methods" >&2; tail -20 "$TMP/both.log" >&2; exit 1; }
R="$TMP/res_both/s1"
[[ -s "$R/pred_consensus_k.plasmid.fasta" ]] || { echo "FAIL: consensus_k wrote no prediction" >&2; tail -20 "$TMP/both.log" >&2; cat "$TMP/logs_both/s1.consensus_k.log" >&2; exit 1; }
[[ "$(grep -c '>' "$R/pred_consensus_k.plasmid.fasta")" == "2" ]] || { echo "FAIL: consensus_k must keep the two contigs both families call" >&2; grep '>' "$R/pred_consensus_k.plasmid.fasta" >&2; exit 1; }
grep -q 'mob_AA100' "$R/pred_consensus_k.bins.tsv" || { echo "FAIL: the kept contigs must sit in MOB-recon's bin" >&2; cat "$R/pred_consensus_k.bins.tsv" >&2; exit 1; }
[[ -e "$R/.consensus_k.complete" ]] || { echo "FAIL: no completion marker" >&2; exit 1; }
echo "consensus_k keeps what two independent families agree on, in MOB-recon's bin -> PASS"

# 2. its status is in its own table, never in tool_status.tsv
D="$TMP/res_both/tool_status.derived.tsv"
[[ -s "$D" && "$(awk -F'\t' '$2 == "consensus_k" {print $3}' "$D")" == "completed" ]] || { echo "FAIL: tool_status.derived.tsv must list consensus_k as completed" >&2; cat "$D" >&2; exit 1; }
! grep -q 'consensus_' "$TMP/res_both/tool_status.tsv" || { echo "FAIL: tool_status.tsv must not list a derived arm" >&2; cat "$TMP/res_both/tool_status.tsv" >&2; exit 1; }
echo "the status is in tool_status.derived.tsv and not in tool_status.tsv -> PASS"

# 3. consensus_mob_gplas2 needs gplas2_external; it was not run, so it is skipped with the reason, not scored zero, and no prediction is left
[[ "$(awk -F'\t' '$2 == "consensus_mob_gplas2" {print $3}' "$D")" == "skipped" ]] || { echo "FAIL: consensus_mob_gplas2 without gplas2_external must be skipped" >&2; cat "$D" >&2; exit 1; }
grep -q 'gplas2_external' "$D" || { echo "FAIL: the reason must name gplas2_external" >&2; cat "$D" >&2; exit 1; }
[[ ! -e "$R/pred_consensus_mob_gplas2.plasmid.fasta" ]] || { echo "FAIL: a skipped method must leave no prediction" >&2; exit 1; }
echo "a method that cannot apply is recorded as skipped, with the reason, and leaves no prediction -> PASS"

# 4. one family only: not applicable
run one RUN_MOB_RECON=1 RUN_PLATON=0 RUN_CONSENSUS_K=1 || { echo "FAIL: stage 4 with one parent" >&2; tail -10 "$TMP/one.log" >&2; exit 1; }
[[ "$(awk -F'\t' '$2 == "consensus_k" {print $3}' "$TMP/res_one/tool_status.derived.tsv")" == "skipped" && ! -e "$TMP/res_one/s1/pred_consensus_k.plasmid.fasta" ]] \
    || { echo "FAIL: one independent family must be skipped, not a result" >&2; cat "$TMP/res_one/tool_status.derived.tsv" >&2; exit 1; }
echo "one independent family: skipped, no prediction -> PASS"

# 4b. a fused method that FAILS (an impossible floor makes it exit with an error) is recorded as failed, leaves no prediction, and does not touch the real tools or stop the run
run bad RUN_MOB_RECON=1 RUN_PLATON=1 RUN_CONSENSUS_K=1 CONSENSUS_MIN_FAMILIES=0 || { echo "FAIL: a failing fused method must not fail the run" >&2; tail -10 "$TMP/bad.log" >&2; exit 1; }
[[ "$(awk -F'\t' '$2 == "consensus_k" {print $3}' "$TMP/res_bad/tool_status.derived.tsv")" == "failed" && ! -e "$TMP/res_bad/s1/pred_consensus_k.plasmid.fasta" && ! -e "$TMP/res_bad/s1/.consensus_k.complete" ]] \
    || { echo "FAIL: a failing fused method must be recorded as failed with no prediction and no completion marker" >&2; cat "$TMP/res_bad/tool_status.derived.tsv" >&2; exit 1; }
[[ "$(awk -F'\t' '$2 == "mob_recon" || $2 == "platon" {print $3}' "$TMP/res_bad/tool_status.tsv" | sort -u | tr '\n' ' ')" == "completed " ]] || { echo "FAIL: the real tools must still be completed" >&2; cat "$TMP/res_bad/tool_status.tsv" >&2; exit 1; }
echo "a failing fused method is recorded as failed and the real tools are unaffected -> PASS"

# 5. off by default: nothing written
run off RUN_MOB_RECON=1 RUN_PLATON=1 || { echo "FAIL: stage 4 with no fused method" >&2; exit 1; }
[[ ! -e "$TMP/res_off/tool_status.derived.tsv" && ! -e "$TMP/res_off/s1/pred_consensus_k.plasmid.fasta" ]] || { echo "FAIL: nothing derived may be written by default" >&2; ls "$TMP/res_off" >&2; exit 1; }
echo "off by default: no derived file is written -> PASS"

# 6. switching it off after a run removes the stale status, so stage 5 cannot score an old result
cp -r "$TMP/res_both" "$TMP/res_stale"
env DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/res_stale" LOG_DIR="$TMP/logs_stale" TMP_DIR="$TMP/tmp" SAMPLE_SHEET="$TMP/config/accessions.tsv" REQUIRE_CURATED_METADATA=0 \
    RUN_BASELINE_COVERAGE=0 RUN_BASELINE_REFERENCE=0 RUN_BASELINE_REPLICON=0 TOOL_RETRIES=0 PATH="$TMP/bin:$PATH" PLATON_DB="$TMP" RUN_MOB_RECON=1 RUN_PLATON=1 \
    timeout 300 bash "$ROOT/scripts/04_run_tools.sh" > "$TMP/stale.log" 2>&1 || { echo "FAIL: stage 4 rerun" >&2; tail -10 "$TMP/stale.log" >&2; exit 1; }
[[ ! -e "$TMP/res_stale/tool_status.derived.tsv" ]] || { echo "FAIL: a rerun without a fused method must remove the old derived status" >&2; exit 1; }
echo "a rerun with the fused methods off removes the old derived status -> PASS"

# 7. stage 5 scores the derived arm like any prediction, then takes it out of scores.tsv: the other tools' rows are the same with or without it
score() {   # score NAME: stage 5 on a stage 4 results folder
    env DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/res_$1" LOG_DIR="$TMP/logs_$1" TMP_DIR="$TMP/tmp" SAMPLE_SHEET="$TMP/config/accessions.tsv" REQUIRE_CURATED_METADATA=0 PATH="$TMP/bin:$PATH" \
        timeout 600 bash "$ROOT/scripts/05_score.sh" > "$TMP/score_$1.log" 2>&1
}
score both || { echo "FAIL: stage 5 with a derived arm" >&2; tail -25 "$TMP/score_both.log" >&2; exit 1; }
score off || { echo "FAIL: stage 5 without one" >&2; tail -25 "$TMP/score_off.log" >&2; exit 1; }
grep -q 'consensus_' "$TMP/res_both/scores.tsv" && { echo "FAIL: scores.tsv must not hold a derived arm" >&2; exit 1; }
[[ -s "$TMP/res_both/scores.derived.tsv" && "$(awk -F'\t' 'NR > 1 && $2 == "consensus_k"' "$TMP/res_both/scores.derived.tsv" | wc -l)" == "1" ]] || { echo "FAIL: the derived score is in scores.derived.tsv" >&2; cat "$TMP/res_both/scores.derived.tsv" >&2; exit 1; }
cmp -s "$TMP/res_both/scores.tsv" "$TMP/res_off/scores.tsv" || { echo "FAIL: scores.tsv must be byte-identical with and without the derived arm" >&2; diff "$TMP/res_both/scores.tsv" "$TMP/res_off/scores.tsv" | head >&2; exit 1; }
echo "stage 5 scores the derived arm, keeps it out of scores.tsv, and scores.tsv is byte-identical without it -> PASS"
[[ ! -e "$TMP/res_off/scores.derived.tsv" ]] || { echo "FAIL: no derived scores when none ran" >&2; exit 1; }
python3 "$ROOT/python/derived_arm.py" summarise --results-dir "$TMP/res_both" --out-prefix "$TMP/res_both/benchmark" > /dev/null
awk -F'\t' 'NR > 1 && $1 == "consensus_k" && $8 == "parent" && $9 == "mob_recon"' "$TMP/res_both/benchmark.derived_arm.tsv" | grep -q . || { echo "FAIL: the derived arm must be shown beside its parent mob_recon" >&2; cat "$TMP/res_both/benchmark.derived_arm.tsv" >&2; exit 1; }
echo "the derived arm is shown beside its parents -> PASS"
# 8. stage 6 on the run with a derived arm: no ranking, comparison or report table lists it except the derived-arm panel, and the report builds
env DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/res_both" LOG_DIR="$TMP/logs_both" TMP_DIR="$TMP/tmp" SAMPLE_SHEET="$TMP/config/accessions.tsv" REQUIRE_CURATED_METADATA=0 RUN_DATABASE_CONTAINMENT=0 PATH="$TMP/bin:$PATH" \
    timeout 3000 bash "$ROOT/scripts/06_aggregate.sh" > "$TMP/agg_both.log" 2>&1 || { echo "FAIL: stage 6 with a derived arm" >&2; tail -30 "$TMP/agg_both.log" >&2; exit 1; }
for f in "$TMP"/res_both/benchmark.leaderboard.tsv "$TMP"/res_both/benchmark.*.leaderboard.tsv; do
    [[ -f "$f" ]] && { ! grep -q 'consensus_' "$f" || { echo "FAIL: $f lists a derived arm" >&2; exit 1; }; }
done
[[ -s "$TMP/res_both/benchmark.derived_arm.tsv" ]] || { echo "FAIL: stage 6 must write benchmark.derived_arm.tsv" >&2; tail -30 "$TMP/agg_both.log" >&2; exit 1; }
REPORT="$TMP/res_both/benchmark.report.html"   # not the first *.html: other pages (the published comparison) sort before it
[[ -n "$REPORT" ]] && grep -q "id='cs-f'" "$REPORT" && grep -q 'consensus_k' "$REPORT" || { echo "FAIL: the report must show the fused methods in its Tool agreement section" >&2; ls "$TMP/res_both" | head -30 >&2; tail -20 "$TMP/agg_both.log" >&2; exit 1; }
echo "stage 6: no leaderboard lists the derived arm; the report shows it beside its parents -> PASS"
echo "ALL CONSENSUS STAGE TESTS PASSED"
