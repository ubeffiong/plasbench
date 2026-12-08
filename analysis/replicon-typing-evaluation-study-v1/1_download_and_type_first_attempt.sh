#!/bin/bash
set -u
export PATH=$HOME/miniforge3/envs/plasbench/bin:$HOME/miniforge3/bin:$PATH
D=/mnt/c/Users/Effiong/AppData/Local/Temp/claude/ac1c8516b371126e/4679ef87-cf5a-47f2-a32d-3807dcdbc812/scratchpad/ptype
W=$HOME/ptype_full; mkdir -p $W/fa $W/res; cd $W
cut -f1 $D/all_plasmids.tsv | sort -u > acc.txt
rm -f chunk_*; split -l 100 -d acc.txt chunk_
for c in chunk_*; do
  [ -s fa/$c.fna ] && continue
  ids=$(paste -sd, $c)
  curl -s --retry 3 "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=nuccore&rettype=fasta&retmode=text&id=$ids" > fa/$c.fna
  sleep 1; echo "fetched $c $(grep -c '>' fa/$c.fna)"
done
for f in fa/chunk_*.fna; do
  b=$(basename $f .fna); [ -s res/$b.txt ] && continue
  mob_typer -x -i $f -o res/$b.txt -n 5 --sample_id $b > res/$b.log 2>&1
  echo "typed $b exit $? $(date +%T)"
done
head -1 res/chunk_00.txt > mob_results_full.txt
for f in res/chunk_*.txt; do tail -n +2 $f >> mob_results_full.txt; done
wc -l mob_results_full.txt; cp mob_results_full.txt $D/
echo ALLDONE
