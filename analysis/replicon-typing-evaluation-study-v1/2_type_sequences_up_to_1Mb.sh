#!/bin/bash
set -u
export PATH=$HOME/miniforge3/envs/plasbench/bin:$HOME/miniforge3/bin:$PATH
D=/mnt/c/Users/Effiong/AppData/Local/Temp/claude/ac1c8516b371126e/4679ef87-cf5a-47f2-a32d-3807dcdbc812/scratchpad/ptype
W=$HOME/ptype_full; cd $W; mkdir -p fa_small
python3 - <<PY
import glob,os
skipped=open("skipped_over_1Mb.tsv","w"); skipped.write("record\tlength\n")
for f in sorted(glob.glob("fa/chunk_*.fna")):
    out=open("fa_small/"+os.path.basename(f),"w"); keep=False; hdr=None; seq=[]
    def flush():
        if hdr is None: return
        n=sum(len(s) for s in seq)
        if n<=1000000: out.write(hdr); out.writelines(seq)
        else: skipped.write(hdr[1:].split()[0]+"\t"+str(n)+"\n")
    for l in open(f):
        if l[0]==">": flush(); hdr=l; seq=[]
        else: seq.append(l if l.endswith("\n") else l+"\n")
    flush(); out.close()
PY
echo "skipped $(($(wc -l < skipped_over_1Mb.tsv)-1))"
for f in fa_small/chunk_*.fna; do
  b=$(basename $f .fna); [ -s res/$b.txt ] && continue
  mob_typer -x -i $f -o res/$b.txt -n 5 --sample_id $b > res/$b.log 2>&1
  echo "typed $b exit $? $(date +%T)"
done
head -1 res/chunk_00.txt > mob_results_full.txt
for f in res/chunk_*.txt; do tail -n +2 $f >> mob_results_full.txt; done
wc -l mob_results_full.txt; cp mob_results_full.txt skipped_over_1Mb.tsv $D/
echo ALLDONE
