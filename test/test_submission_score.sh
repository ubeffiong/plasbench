#!/usr/bin/env bash
# End to end, through the real command line and scripts, with stand-in data and a stand-in aligner:
#   a finished run -> `plasbench submission create` -> `ingest` (zip, duplicate) -> `score` (stage 5) ->
#   `plasbench run 6 --panel-manifest` (the panel reaches the run manifest and the report).
# The biology is not real; what is tested is that each step reads what the one before wrote.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
trap 'chmod -R u+w "$TMP" 2>/dev/null || true; rm -rf "$TMP"' EXIT
fail() { echo "FAIL: $*" >&2; [[ -f "$TMP/step.log" ]] && tail -40 "$TMP/step.log" >&2; exit 1; }
PANEL="$ROOT/cohorts/panels/teixeira2025-detection/1.0.1/panel.json"
pb() { ( cd "$ROOT" && PATH="$TMP/bin:$PATH" PLASBENCH_STATE_DIR="$TMP/state" PLASBENCH_RUNTIME=conda REQUIRE_CURATED_METADATA=0 python3 -m plasbench "$@" ) > "$TMP/step.log" 2>&1; }

mkdir -p "$TMP/bin" "$TMP/run" "$TMP/data"
cat > "$TMP/bin/minimap2" <<'EOF'
#!/usr/bin/env bash
for a in "$@"; do [[ "$a" == "-d" ]] && { while [[ "$1" != "-d" ]]; do shift; done; : > "$2"; exit 0; }; done
printf 'q1\t3000\t0\t3000\t+\tplasmidA\t3000\t0\t3000\t3000\t3000\t60\ttp:A:P\n'
EOF
chmod +x "$TMP/bin/minimap2"
SEQ="$(printf 'A%.0s' $(seq 1 3000))"
mapfile -t IDS < <(awk -F'\t' '!/^#/ && NF { if (!col) { for (i = 1; i <= NF; i++) if ($i == "sample_id") col = i; next } print $col }' "$ROOT/cohorts/pub-teixeira2025.tsv" | tr -d '\r')
[[ ${#IDS[@]} -ge 3 ]] || fail "the panel cohort should list samples"
printf 'sample\ttool\tstatus\tprediction_fasta\treason\n' > "$TMP/run/tool_status.tsv"
for s in "${IDS[0]}" "${IDS[1]}"; do          # two completed; one of them has truth on this computer, one does not
    mkdir -p "$TMP/run/$s"
    printf '>q1\n%s\n' "$SEQ" > "$TMP/run/$s/pred_my_tool.plasmid.fasta"
    printf '%s\tmy_tool\tcompleted\t\t\n' "$s" >> "$TMP/run/tool_status.tsv"
done
mkdir -p "$TMP/data/${IDS[0]}"
printf 'sequence_id\tmolecule_type\tlength\nplasmidA\tPLASMID\t3000\n' > "$TMP/data/${IDS[0]}/truth.tsv"
printf '>plasmidA\n%s\n' "$SEQ" > "$TMP/data/${IDS[0]}/reference.fna"

pb submission create --panel "$PANEL" --results-dir "$TMP/run" --tool my_tool --tool-version 1.0 --tool-source release:v1.0 --output-unit contig_calls \
    --license CC0-1.0 --out "$TMP/bundle" || fail "create"
pb submission package "$TMP/bundle/submission.json" --panel "$PANEL" --out "$TMP/bundle.zip" || fail "package"
pb submission ingest "$TMP/bundle.zip" --panel "$PANEL" --archive "$TMP/archive" || fail "ingest"
grep -q '^INGESTED' "$TMP/step.log" || fail "first intake should say INGESTED"
pb submission ingest "$TMP/bundle/submission.json" --panel "$PANEL" --archive "$TMP/archive" || fail "second intake of the same content"
grep -q '^ALREADY INGESTED' "$TMP/step.log" || fail "the same content must not be stored twice"
[[ "$(wc -l < "$TMP/archive/index.tsv")" -eq 2 ]] || fail "the index should hold one submission"
echo "create -> package -> ingest, once -> PASS"

pb submission score "$TMP/bundle/submission.json" --panel "$PANEL" --data-dir "$TMP/data" --out "$TMP/scored" || fail "score"
python3 - "$TMP/scored/score_summary.json" "${IDS[0]}" "${IDS[1]}" "${IDS[2]}" <<'PY' || fail "score summary"
import json, sys
summary = json.load(open(sys.argv[1], encoding="utf-8"))
by_id = {s["sample_id"]: s for s in summary["samples"]}
scored, no_truth, not_run = (by_id[i] for i in sys.argv[2:5])
assert summary["scored_samples"] == 1 and summary["panel_samples"] == len(by_id) and summary["ranking_eligible"] is False, summary
assert scored["scored"] and float(scored["scores"]["f1"]) > 0.99, scored
assert not no_truth["scored"] and "truth" in no_truth["scoring_problems"][0], no_truth
assert not not_run["scored"] and not_run["submitted_status"] == "skipped", not_run
PY
echo "stage 5 scores the submitted prediction and says why the others were not -> PASS"

pb run 6 --samples "$TMP/scored/results/sheet.tsv" --results-dir "$TMP/scored/results" --data-dir "$TMP/data" --panel-manifest "$PANEL" --no-report-prompt || fail "stage 6 with a panel"
python3 - "$TMP/scored/results" <<'PY' || fail "the panel in the run manifest and report"
import json, sys
from pathlib import Path
results = Path(sys.argv[1])
record = json.loads((results / "run_manifest.json").read_text(encoding="utf-8"))["benchmark_panel"]
assert record["panel_id"] == "teixeira2025-detection" and record["release"] == "1.0.1", record
assert not record.get("errors"), record
page = (results / "benchmark.report.html").read_text(encoding="utf-8")
assert "teixeira2025-detection" in page, "the report does not name the panel"
PY
echo "run --panel-manifest reaches the run manifest and the report -> PASS"
echo "ALL SUBMISSION SCORE TESTS PASSED"
