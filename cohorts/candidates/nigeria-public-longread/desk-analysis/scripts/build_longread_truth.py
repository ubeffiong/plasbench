#!/usr/bin/env python3
"""Long-read-only reference ("truth") for one isolate: Flye assembly, no short reads.

Mirrors the output files and the strict acceptance rule of PlasBench's python/build_hybrid_truth.py
(reference.fna, truth.tsv, truth_provenance.json) but never touches short reads, so the reference stays
independent of the Illumina run that the tools under test use.

Labels come from assembly topology and length only (never a gene-content classifier, because several are benchmarked tools):
  - every contig must be circular, else the isolate is REJECTED (exit 3), with the reason recorded;
  - exactly one circular contig >= --min-chromosome-length is the chromosome; the others are plasmids.
Polishing: Flye's internal long-read polishing. Optional --medaka-model adds long-read-only Medaka polishing.
"""
import argparse, json, shutil, subprocess, sys, hashlib
from pathlib import Path

def run(cmd, log):
    with open(log, "ab") as lg:
        lg.write((" ".join(map(str, cmd)) + "\n").encode())
        return subprocess.run(list(map(str, cmd)), stdout=lg, stderr=subprocess.STDOUT).returncode

def read_fasta(p):
    recs, h, seq = [], None, []
    for line in open(p):
        if line.startswith(">"):
            if h is not None: recs.append((h, "".join(seq)))
            h, seq = line[1:].strip().split()[0], []
        else: seq.append(line.strip())
    if h is not None: recs.append((h, "".join(seq)))
    return recs

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--long-reads", nargs="+", required=True)
    ap.add_argument("--mode", choices=["nano-hq", "nano-raw", "pacbio-hifi", "pacbio-raw"], required=True)
    ap.add_argument("--genome-size", default="5m")
    ap.add_argument("--asm-coverage", type=int, default=100, help="Flye subsamples to this depth; 0 disables")
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--min-chromosome-length", type=int, default=1_500_000)
    ap.add_argument("--medaka-model", default="", help="optional; long-read-only polishing with this Medaka model")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--out-reference", required=True)
    ap.add_argument("--out-truth", required=True)
    ap.add_argument("--out-provenance", required=True)
    a = ap.parse_args()
    wd = Path(a.workdir); wd.mkdir(parents=True, exist_ok=True); log = wd / "build.log"
    flye = shutil.which("flye")
    if not flye: sys.exit("flye not on PATH")
    cmd = [flye, "--" + a.mode, *a.long_reads, "--out-dir", wd / "flye", "--threads", a.threads, "--genome-size", a.genome_size]
    if a.asm_coverage: cmd += ["--asm-coverage", a.asm_coverage]
    if run(cmd, log) != 0 or not (wd / "flye" / "assembly.fasta").is_file():
        prov = {"method": "long_read_only", "accepted": False, "reason": "flye failed or produced no assembly", "command": [str(c) for c in cmd]}
        Path(a.out_provenance).write_text(json.dumps(prov, indent=2) + "\n"); sys.exit(3)
    asm = wd / "flye" / "assembly.fasta"; polish = "flye internal long-read polishing"
    if a.medaka_model and shutil.which("medaka_consensus"):
        if run(["medaka_consensus", "-i", a.long_reads[0], "-d", asm, "-o", wd / "medaka", "-t", a.threads, "-m", a.medaka_model], log) == 0 and (wd / "medaka" / "consensus.fasta").is_file():
            asm = wd / "medaka" / "consensus.fasta"; polish = "flye + medaka (long reads only), model " + a.medaka_model
    info = {}
    for line in open(wd / "flye" / "assembly_info.txt"):
        if line.startswith("#"): continue
        f = line.split()
        info[f[0]] = {"length": int(f[1]), "coverage": float(f[2]), "circular": f[3] == "Y", "repeat": f[4] == "Y", "multiplicity": int(f[5])}
    recs = read_fasta(asm)
    contigs = []
    for h, s in recs:
        m = info.get(h, {"length": len(s), "coverage": None, "circular": False, "repeat": False, "multiplicity": 1})
        contigs.append({"sequence_id": h, "length": len(s), "circular": m["circular"], "long_read_depth": m["coverage"], "repeat": m["repeat"], "multiplicity": m["multiplicity"]})
    reason = None
    non = [c["sequence_id"] for c in contigs if not c["circular"]]
    cand = sorted([c for c in contigs if c["length"] >= a.min_chromosome_length], key=lambda c: -c["length"])
    if non: reason = f"{len(non)} non-circular contig(s): {', '.join(non[:5])}"
    elif not cand: reason = "no circular contig reaches the minimum chromosome length"
    elif len(cand) > 1: reason = "ambiguous: more than one contig reaches the minimum chromosome length"
    prov = {"method": "long_read_only", "assembler": "flye", "assembler_version": subprocess.run([flye, "--version"], capture_output=True, text=True).stdout.strip(),
            "mode": a.mode, "polish": polish, "short_reads_used": False, "command": [str(c) for c in cmd],
            "min_chromosome_length": a.min_chromosome_length, "contigs": contigs, "accepted": reason is None, "reason": reason,
            "input_reads": [{"file": Path(p).name, "bytes": Path(p).stat().st_size} for p in a.long_reads]}
    if reason:
        Path(a.out_provenance).write_text(json.dumps(prov, indent=2) + "\n"); print("REJECTED:", reason, file=sys.stderr); sys.exit(3)
    chrom = cand[0]["sequence_id"]; prov["chromosome_id"] = chrom
    with open(a.out_reference, "w") as ref, open(a.out_truth, "w") as tr:
        tr.write("sequence_id\tmolecule_type\tlength\n")
        for h, s in recs:
            ref.write(f">{h} length={len(s)} circular=true\n")
            for i in range(0, len(s), 80): ref.write(s[i:i+80] + "\n")
            tr.write(f"{h}\t{'CHROMOSOME' if h == chrom else 'PLASMID'}\t{len(s)}\n")
    Path(a.out_provenance).write_text(json.dumps(prov, indent=2) + "\n")
    print(f"accepted: chromosome {chrom}, {len(recs)-1} plasmid(s)", file=sys.stderr)

if __name__ == "__main__": main()
