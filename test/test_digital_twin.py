#!/usr/bin/env python3
"""digital_twin.py: a twin keeps the isolate's reference, truth and sample id, takes depth and read length from the real reads, uses measured plasmid copy numbers, never writes into the real data folder."""
import csv
import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "python" / "digital_twin.py"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def digest(root):
    h = hashlib.sha256()
    for p in sorted(Path(root).rglob("*")):
        if p.is_file():
            h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    data = tmp / "data"
    d = data / "iso1"
    d.mkdir(parents=True)
    chrom, pla, plb = "ACGT" * 2500, "GGCA" * 500, "TTAC" * 250       # 10000, 2000, 1000
    (d / "reference.fna").write_text(f">chr\n{chrom}\n>pA\n{pla}\n>pB\n{plb}\n")
    (d / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t10000\npA\tPLASMID\t2000\npB\tPLASMID\t1000\n")
    (d / "truth_long_read_depth.tsv").write_text("sequence_id\tmean_depth\nchr\t50\npA\t200\npB\t25\n")      # pA at 4x, pB at 0.5x the chromosome
    with gzip.open(d / "RUN1_1.fastq.gz", "wt") as f:
        for i in range(10):
            f.write(f"@r{i}\n{'A' * 100}\n+\n{'I' * 100}\n")
    with gzip.open(d / "RUN1_2.fastq.gz", "wt") as f:
        for i in range(10):
            f.write(f"@r{i}\n{'C' * 100}\n+\n{'I' * 100}\n")
    sheet = tmp / "sheet.tsv"
    sheet.write_text("sample_id\tsra_run\torganism\tsource_study\tbase_count\niso1\tRUN1\tEscherichia coli\tPRJ1\t260000\niso2\tRUN2\tKlebsiella\tPRJ2\t5\n")
    (data / "iso2").mkdir()
    before = digest(data)
    out = tmp / "twin"

    def run(*extra):
        return subprocess.run([sys.executable, str(SCRIPT), "--sample-sheet", str(sheet), "--data-dir", str(data), "--out-dir", str(out), "--no-reads", *extra], capture_output=True, text=True)

    r = run()
    check("it runs", r.returncode == 0, r.stderr)
    rows = {x["sample"]: x for x in csv.DictReader(open(out / "twin_manifest.tsv"), delimiter="\t")}
    iso = rows["iso1"]
    check("genome length, read length and depth come from the real isolate (260000 bp of reads / 13000 bp = 20x)",
          iso["genome_bp"] == "13000" and iso["real_read_length"] == "100.0" and iso["real_depth"] == "20.00" and iso["depth_source"] == "sample_sheet" and iso["twin_depth"] == "20.00", iso)
    check("each plasmid is planned at its measured copy number, not the chromosome's depth", iso["plasmid_depth"] == "pA=4.00;pB=0.50" and "measured copy number" in iso["note"], iso)
    check("with --no-reads the status is planned, not 'twin made'", iso["status"] == "planned", iso)
    check("the twin keeps the sample id, reference and truth, in its own folder", (out / "iso1" / "reference.fna").read_text() == (d / "reference.fna").read_text() and (out / "iso1" / "truth.tsv").read_text() == (d / "truth.tsv").read_text())
    check("an isolate without a reference is no_truth, listed, never silently dropped", rows["iso2"]["status"] == "no_truth", rows["iso2"])
    twin_sheet = {x["sample_id"]: x for x in csv.DictReader(open(out / "twin_samples.tsv"), delimiter="\t")}
    check("the twin's sheet row is simulated, shares the real study (so the gap clusters match), and names its original",
          twin_sheet["iso1"]["truth_source"] == "simulated" and twin_sheet["iso1"]["source_study"] == "PRJ1" and twin_sheet["iso1"]["twin_of"] == "iso1" and "iso2" not in twin_sheet, twin_sheet)
    check("the real data folder is byte-identical afterwards", digest(data) == before)

    r = run("--depth", "35")
    rows = {x["sample"]: x for x in csv.DictReader(open(out / "twin_manifest.tsv"), delimiter="\t")}
    check("--depth overrides the measured depth and says so", rows["iso1"]["twin_depth"] == "35.00" and rows["iso1"]["depth_source"] == "given", rows["iso1"])

    # no sheet base_count: the depth is counted from the reads (2 files x 10 reads x 100 bp = 2000 bp / 13000 bp)
    sheet.write_text("sample_id\tsra_run\torganism\tsource_study\tbase_count\niso1\tRUN1\tE\tPRJ1\t\n")
    r = run()
    iso = {x["sample"]: x for x in csv.DictReader(open(out / "twin_manifest.tsv"), delimiter="\t")}["iso1"]
    check("without a sheet base_count the depth is counted from the reads, and the source says so", iso["depth_source"] == "counted_from_reads" and iso["real_depth"] == "0.15", iso)

    (d / "truth_long_read_depth.tsv").unlink()
    r = run()
    iso = {x["sample"]: x for x in csv.DictReader(open(out / "twin_manifest.tsv"), delimiter="\t")}["iso1"]
    check("without a depth table every plasmid is at the chromosome's depth, and the note says so", iso["plasmid_depth"] == "" and "chromosome's depth" in iso["note"], iso)
    r = subprocess.run([sys.executable, str(SCRIPT), "--sample-sheet", str(sheet), "--data-dir", str(data), "--out-dir", str(data), "--no-reads"], capture_output=True, text=True)
    check("an --out-dir that is the real data folder is refused", r.returncode == 2, r.stderr)
    r = run("--samples", "nope")
    check("a sample id that matches nothing exits 1", r.returncode == 1, r.stderr)

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL DIGITAL TWIN TESTS PASSED")
