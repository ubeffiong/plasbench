#!/usr/bin/env bash
# PB-003: stage 5 removes the per-tool tables of an earlier run before scoring a sample. They are merged back by file name, so a leftover bin summary once gave a
# row with f1 0.0000 a lw_bin_f1 of 1.0. Real score_plasmids.py, fake minimap2 (no alignment is needed to show what survives).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin" "$TMP/logs" "$TMP/data/s1" "$TMP/results/s1/visualization"
printf '#!/usr/bin/env bash\n' > "$TMP/bin/minimap2"      # aligns nothing
chmod +x "$TMP/bin/minimap2"
printf 'sequence_id\tmolecule_type\tlength\nplasmidA\tPLASMID\t100\n' > "$TMP/data/s1/truth.tsv"
printf '>plasmidA\n%s\n' "$(printf 'A%.0s' $(seq 1 100))" > "$TMP/data/s1/reference.fna"
printf 'sample_id\tassembly_accession\tsra_run\ns1\tNA\tSRR\n' > "$TMP/sheet.tsv"
r="$TMP/results/s1"
printf '>q1\n%s\n' "$(printf 'A%.0s' $(seq 1 100))" > "$r/pred_toolx.plasmid.fasta"
touch "$r/.toolx.complete"
: > "$r/pred_toolx.bins.tsv"                              # this run binned nothing
for name in toolx.bin_summary toolx.cprr toolx.per_plasmid toolgone.bin_summary toolgone.per_plasmid toolx.multiplicity; do
    printf 'lw_bin_f1\tcprr_plasmids\tcprr_correct\n1.0000\t1\t1\n' > "$r/$name.tsv"
done
PATH="$TMP/bin:$PATH" DATA_DIR="$TMP/data" RESULTS_DIR="$TMP/results" LOG_DIR="$TMP/logs" TMP_DIR="$TMP/tmp" SAMPLE_SHEET="$TMP/sheet.tsv" \
    REQUIRE_CURATED_METADATA=0 RUN_PROTEIN_ANNOTATION=0 bash "$ROOT/scripts/05_score.sh" > "$TMP/stage.log" 2>&1 || { cat "$TMP/stage.log"; exit 1; }
fail=0
for name in toolx.bin_summary toolx.cprr toolgone.bin_summary toolgone.per_plasmid; do
    if [[ -e "$r/$name.tsv" ]]; then echo "FAIL  stale $name.tsv survived"; fail=1; fi
done
python3 - "$TMP/results/scores.tsv" <<'P' || fail=1
import csv, sys
row = next(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
if row.get("lw_bin_f1") not in ("", None) or row.get("cprr_correct") not in ("", None):
    sys.exit(f"FAIL  old bin metrics in the new row: lw_bin_f1={row.get('lw_bin_f1')!r} cprr_correct={row.get('cprr_correct')!r}")
P
[[ $fail -eq 0 ]] && echo "ok stale derived tables are removed"
exit $fail
