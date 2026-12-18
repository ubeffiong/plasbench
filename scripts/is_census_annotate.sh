#!/usr/bin/env bash
# Annotate the reference genomes of a cohort sheet for the insertion sequence census (docs/INSERTION_SEQUENCE_PLAN.md, phase 1).
# Downloads each reference assembly (no reads), builds truth.tsv and runs the IS and AMR callers on it. No tool is run and nothing is scored.
# usage: bash scripts/is_census_annotate.sh COHORT.tsv DATA_DIR      (THREADS, default 2; ISFINDER_FASTA optional)
# Re-running continues: an isolate with a finished IS caller is skipped.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SHEET="${1:?cohort sheet}"
DATA="${2:?data folder}"
THREADS="${THREADS:-2}"
# ISEScan writes a working file into the current folder, so run from the data folder.
SHEET="$(cd "$(dirname "$SHEET")" && pwd)/$(basename "$SHEET")"
mkdir -p "$DATA" && DATA="$(cd "$DATA" && pwd)" && cd "$DATA" || exit 2
for need in datasets unzip python3; do command -v "$need" >/dev/null 2>&1 || { echo "ERROR: $need is not on PATH (conda activate plasbench)" >&2; exit 2; }; done
failed=0
online=0
# Asked once, and only when a reference has to be downloaded: an annotated or prepared data folder needs no network.
net_check() {
    [ "$online" = 1 ] && return 0
    [ "${PLASBENCH_ASSUME_ONLINE:-0}" = 1 ] || python3 -I "$HERE/../plasbench/netcheck.py" require --action "Downloading the reference assemblies" \
        --hint "Or place reference.fna and truth.tsv in the data folder." ncbi_datasets || exit 3
    online=1
}
while IFS=$'\t' read -r sample accession; do
    dir="$DATA/$sample"
    if grep -qs '"isescan"' "$dir/annotation_provenance.json" && python3 - "$dir/annotation_provenance.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1], encoding="utf-8")).get("callers", {})
sys.exit(0 if (c.get("isescan") or {}).get("status") == "ok" else 1)
PY
    then echo "$sample: already annotated; skipped"; continue; fi
    mkdir -p "$dir"
    if [ ! -s "$dir/reference.fna" ] || [ ! -s "$dir/truth.tsv" ]; then
        net_check
        if ! datasets download genome accession "$accession" --include genome,seq-report --filename "$dir/reference.zip" > "$dir/reference.download.log" 2>&1 < /dev/null \
           || ! unzip -p "$dir/reference.zip" 'ncbi_dataset/data/*/*_genomic.fna' > "$dir/reference.fna" || [ ! -s "$dir/reference.fna" ] \
           || ! unzip -p "$dir/reference.zip" 'ncbi_dataset/data/*/sequence_report.jsonl' > "$dir/sequence_report.jsonl" \
           || ! python3 "$HERE/../python/make_truth.py" --report "$dir/sequence_report.jsonl" --fasta "$dir/reference.fna" --out "$dir/truth.tsv"; then
            echo "$sample: WARNING: the reference could not be prepared ($accession); last download message: $(tr '\r' '\n' < "$dir/reference.download.log" 2>/dev/null | grep -v '^\s*$' | tail -n 1 | cut -c1-200)" >&2; failed=$((failed + 1)); continue
        fi
        rm -f "$dir/reference.zip"
    fi
    ANNOTATE_WITH_ISESCAN=1 ANNOTATE_WITH_AMRFINDER=1 ANNOTATE_WITH_MOB_TYPER=0 ANNOTATE_WITH_ABRICATE=0 ANNOTATE_WITH_BARRNAP=0 \
        python3 "$HERE/../python/annotate_reference.py" --reference "$dir/reference.fna" --out "$dir/truth_features.tsv" \
        --provenance "$dir/annotation_provenance.json" --threads "$THREADS" ${ISFINDER_FASTA:+--isfinder-fasta "$ISFINDER_FASTA"} < /dev/null \
        || { echo "$sample: WARNING: annotation failed" >&2; failed=$((failed + 1)); }
done < <(python3 - "$SHEET" <<'PY'
import csv, sys
with open(sys.argv[1], encoding="utf-8-sig", newline="") as handle:
    for row in csv.DictReader((l for l in handle if not l.startswith("#")), delimiter="\t"):
        if (row.get("sample_id") or "").strip() and (row.get("assembly_accession") or "").strip():
            print("%s\t%s" % (row["sample_id"].strip(), row["assembly_accession"].strip()))
PY
)
echo "done; $failed isolate(s) not prepared or annotated"
[ "$failed" -eq 0 ]
