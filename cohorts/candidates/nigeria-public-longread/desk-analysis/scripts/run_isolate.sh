#!/usr/bin/env bash
# run_isolate.sh TIER SAMPLE_ID   (reads cohort/tier<TIER>.tsv)  Prepares one isolate: fetch, long-read-only reference, reads, PlasBench sample folder.
# Resumable: finished steps are skipped. Raw long reads are deleted after the reference is built unless KEEP_LONG=1.
set -uo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"; TIER="$1"; SID="$2"
WORK="${WORK:-$HERE/work}"; DATA="${DATA:-$HERE/data}"; SHEET="${SHEET:-$HERE/sheets/tier${TIER}.tsv}"
THREADS="${THREADS:-8}"; mkdir -p "$WORK/$SID" "$DATA" "$HERE/sheets" "$HERE/status"
ST="$HERE/status/${SID}.status"; [ -f "$ST" ] && grep -q "^done\|^rejected" "$ST" && { echo "skip $SID: $(cat "$ST")"; exit 0; }
row=$(awk -F'\t' -v s="$SID" 'NR>1 && $1==s' "${COHORT:-$HERE/cohort/tier${TIER}.tsv}"); [ -z "$row" ] && { echo "unknown $SID"; exit 2; }
IFS=$'\t' read -r _ BS ORG _ _ _ _ _ SHORT LONG PLAT MODE _ _ _ <<<"$row"
case "$ORG" in Escherichia*) GS=5m;; Klebsiella*) GS=5.5m;; Salmonella*) GS=4.9m;; *) GS=5m;; esac
RD="$WORK/$SID/reads"; OUT="$WORK/$SID" ; mkdir -p "$RD"
fail(){ echo "$1" > "$ST"; echo "$SID $1"; exit 1; }
OUT="$RD" THREADS="$THREADS" "$HERE/scripts/fetch.sh" ${LONG//;/ } || fail "failed fetch long"
cat $(for r in ${LONG//;/ }; do ls "$RD/${r}"*.fastq.gz; done) > "$OUT/long.fastq.gz"
python3 "$HERE/scripts/build_longread_truth.py" --long-reads "$OUT/long.fastq.gz" --mode "$MODE" --genome-size "$GS" --threads "$THREADS" \
  --workdir "$OUT/truth_work" --out-reference "$OUT/reference.fna" --out-truth "$OUT/truth.tsv" --out-provenance "$OUT/truth_provenance.json"
rc=$?; [ $rc -eq 3 ] && { echo "rejected: $(python3 -c "import json;print(json.load(open('$OUT/truth_provenance.json')).get('reason'))")" > "$ST"; [ "${KEEP_LONG:-0}" = 1 ] || rm -rf "$RD" "$OUT/long.fastq.gz"; echo "$SID $(cat "$ST")"; exit 0; }
[ $rc -ne 0 ] && fail "failed truth build"
if [ "$TIER" = C ]; then
  THREADS="$THREADS" "$HERE/scripts/simulate_short_reads.sh" "$OUT/reference.fna" "$RD/sim" "${SIM_DEPTH:-50}" || fail "failed simulation"
  R1="$RD/sim_1.fastq.gz"; R2="$RD/sim_2.fastq.gz"
else
  OUT="$RD" THREADS="$THREADS" "$HERE/scripts/fetch.sh" ${SHORT//;/ } || fail "failed fetch short"
  s=($(ls "$RD/${SHORT%%;*}"*.fastq.gz)); R1="${s[0]}"; R2="${s[1]:-}"
  [ -z "$R2" ] && fail "short reads not paired"
fi
# Run from a neutral folder (plasbench otherwise treats a folder with data/ and sheets/ as a PlasBench folder). init-local leaves truth labels as REVIEW and exits non-zero; ours come from the assembly, so they replace its file.
( cd /tmp && plasbench init-local --sample "$SID" --reads-1 "$R1" --reads-2 "$R2" --reference "$OUT/reference.fna" --data-dir "$DATA" --samples "$SHEET" --link copy --force >"$OUT/init_local.log" 2>&1 )
[ -f "$DATA/$SID/reference.fna" ] && [ -f "$DATA/$SID/${SID}_1.fastq.gz" ] || fail "failed init-local (see $OUT/init_local.log)"
cp "$OUT/truth.tsv" "$DATA/$SID/truth.tsv"; cp "$OUT/truth_provenance.json" "$DATA/$SID/truth_provenance.json"
grep -q REVIEW "$DATA/$SID/truth.tsv" && fail "truth labels still REVIEW"
[ "${KEEP_LONG:-0}" = 1 ] || rm -f "$OUT/long.fastq.gz" "$RD"/*.fastq.gz.tmp; rm -rf "$OUT/truth_work/flye/00-assembly" "$OUT/truth_work/flye/10-consensus" 2>/dev/null
echo "done $(date -u +%FT%TZ)" > "$ST"; echo "$SID done"
