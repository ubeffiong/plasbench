#!/usr/bin/env bash
# simulate_short_reads.sh REFERENCE.fna OUTPREFIX [DEPTH=50]  (tier C: long-read-only isolates)
# Simulates 2x150 bp Illumina reads (InSilicoSeq, NovaSeq model) FROM THE VALIDATED REFERENCE, so every result is
# analysis error only; real sequencing error and contamination are not represented. Fixed seed for reproducibility.
set -euo pipefail
REF="$1"; PFX="$2"; DEPTH="${3:-50}"; T="${THREADS:-8}"
GENOME=$(seqkit stats -T "$REF" | awk 'NR==2{print $5}')
NREADS=$(python3 -c "print(int($DEPTH*$GENOME/300))")
iss generate --genomes "$REF" --model novaseq --n_reads "$NREADS" --cpus "$T" --seed 20261207 --output "$PFX" --compress
mv "${PFX}_R1.fastq.gz" "${PFX}_1.fastq.gz"; mv "${PFX}_R2.fastq.gz" "${PFX}_2.fastq.gz"
rm -f "${PFX}"_abundance.txt
