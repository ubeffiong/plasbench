#!/usr/bin/env bash
# fetch.sh RUN [RUN...]  -> gz FASTQ files in $OUT (default ./reads/<RUN>*.fastq.gz). Resumable.
# Primary route: the ENA portal (mirror of the same INSDC runs), over HTTPS with curl. Fallback: sra-tools (prefetch + fasterq-dump).
set -uo pipefail
OUT="${OUT:-reads}"; mkdir -p "$OUT"; T="${THREADS:-8}"
for run in "$@"; do
  if ls "$OUT/${run}"*.fastq.gz >/dev/null 2>&1 && [ ! -f "$OUT/.${run}.partial" ]; then echo "have $run"; continue; fi
  touch "$OUT/.${run}.partial"; ok=1
  urls=$(curl -fsS --retry 5 --max-time 60 "https://www.ebi.ac.uk/ena/portal/api/filereport?accession=${run}&result=read_run&fields=fastq_ftp&format=tsv" | tail -n +2 | cut -f2 | tr ';' '\n' | grep -v '^$')
  if [ -n "$urls" ]; then
    for u in $urls; do
      got=0
      for scheme in https http ftp; do
        curl -fsSL --retry 6 --retry-delay 5 --retry-connrefused -C - -o "$OUT/$(basename "$u")" "$scheme://$u" && { got=1; break; }
      done
      [ $got -eq 1 ] || ok=0
    done
  else ok=0; fi
  if [ $ok -eq 0 ]; then
    echo "ENA route failed for $run; trying sra-tools"; ok=1
    prefetch --max-size 100G -O "$OUT/.sra" "$run" && fasterq-dump --split-3 --threads "$T" -O "$OUT" "$OUT/.sra/$run/$run.sra" -t "$OUT/.tmp" && gzip -f "$OUT/${run}"*.fastq || ok=0
    rm -rf "$OUT/.sra/$run" "$OUT/.tmp"
  fi
  [ $ok -eq 1 ] && rm -f "$OUT/.${run}.partial" || { echo "failed $run"; exit 1; }
done
