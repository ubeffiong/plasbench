#!/usr/bin/env python3
"""python/long_read_facts.py: measured facts of a long-read file and an honest platform record.

  N50 of [100, 200, 300, 400] is 300 (300 + 400 = 700 of 1000 bases is at least half; 400 alone is 400 < 500)
  FASTQ (plain and gzipped) and FASTA are read; a file that is neither is an error
  depth = total bases / reference length; below the floor sets below_floor, never excludes
  ENA OXFORD_NANOPORE -> ont; PACBIO_SMRT -> pacbio_unspecified (never hifi); declared and ENA that disagree -> conflict
  nothing given -> unknown, and no floor is applied
"""
import csv
import gzip
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import long_read_facts as lrf  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILED.append(name)


check("N50 of 100,200,300,400 is 300", lrf.n50([100, 200, 300, 400]) == 300, str(lrf.n50([100, 200, 300, 400])))
check("N50 of one read is its length; of no reads is 0", lrf.n50([500]) == 500 and lrf.n50([]) == 0)
check("ENA OXFORD_NANOPORE gives ont", lrf.ena_platform_family("OXFORD_NANOPORE")[0] == "ont")
fam, note = lrf.ena_platform_family("PACBIO_SMRT")
check("ENA PACBIO_SMRT is not turned into hifi", fam == "pacbio_unspecified" and "hifi or clr" in note, f"{fam} {note}")
check("ENA ILLUMINA is not a long-read platform", lrf.ena_platform_family("ILLUMINA")[0] == "")
check("declared alone", lrf.resolve_platform("ont", "") == ("ont", "declared"))
check("ENA alone", lrf.resolve_platform("", "ont") == ("ont", "ena"))
check("declared and ENA agree: declared", lrf.resolve_platform("ont", "ont") == ("ont", "declared"))
check("declared and ENA disagree: conflict, not a pick", lrf.resolve_platform("hifi", "ont")[0] == "conflict")
check("declared hifi on ENA's PACBIO_SMRT stands", lrf.resolve_platform("hifi", "pacbio_unspecified") == ("hifi", "declared"))
check("nothing given: unknown", lrf.resolve_platform("", "") == ("unknown", "none"))
s = lrf.summarise([1000] * 10, 1000, "ont")
check("depth 10x on ONT is below the 30x floor, flagged, not excluded", s["depth"] == 10.0 and s["below_floor"] == "yes" and s["depth_floor"] == 30.0, str(s))
s = lrf.summarise([1000] * 40, 1000, "ont")
check("depth 40x on ONT is not below the floor", s["below_floor"] == "no", str(s))
s = lrf.summarise([1000] * 10, 1000, "unknown")
check("unknown platform: depth reported, no floor applied", s["depth"] == 10.0 and s["below_floor"] == "" and s["depth_floor"] == "", str(s))
s = lrf.summarise([1000] * 10, 0, "ont")
check("no reference length: no depth, never 0", s["depth"] == "" and s["below_floor"] == "", str(s))
s = lrf.summarise([1000] * 10, 1000, "hifi", short_bases=30000)
check("short-read depth against the same reference, flagged under 50x", s["short_depth"] == 30.0 and s["short_below_floor"] == "yes", str(s))

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    fq = "".join(f"@r{i}\n{'A' * n}\n+\n{'I' * n}\n" for i, n in enumerate((100, 200, 300, 400)))
    (td / "r.fastq").write_text(fq)
    with gzip.open(td / "r.fastq.gz", "wt") as h:
        h.write(fq)
    (td / "r.fasta").write_text(">a\n" + "A" * 60 + "\n" + "A" * 40 + "\n>b\n" + "C" * 50 + "\n")
    (td / "bad.txt").write_text("hello\n")
    check("plain FASTQ lengths", lrf.read_lengths(str(td / "r.fastq")) == [100, 200, 300, 400])
    check("gzipped FASTQ lengths", lrf.read_lengths(str(td / "r.fastq.gz")) == [100, 200, 300, 400])
    check("FASTA lengths join wrapped lines", lrf.read_lengths(str(td / "r.fasta")) == [100, 50])
    try:
        lrf.read_lengths(str(td / "bad.txt"))
        check("a file that is neither FASTQ nor FASTA is an error", False)
    except ValueError:
        check("a file that is neither FASTQ nor FASTA is an error", True)
    out = td / "facts.tsv"
    r = subprocess.run([sys.executable, str(ROOT / "python" / "long_read_facts.py"), "--sample", "s1", "--reads", str(td / "r.fastq.gz"), "--reference-length", "20",
                        "--platform", "ont", "--out", str(out)], capture_output=True, text=True)
    lines = out.read_text().splitlines()
    row = list(csv.DictReader(lines[1:], delimiter="\t"))[0]
    check("command line: row with N50, depth and the declared platform", r.returncode == 0 and row["n50"] == "300" and row["depth"] == "50.0" and
          row["platform"] == "ont" and row["platform_source"] == "declared" and row["below_floor"] == "no", str(row) + r.stderr[-200:])
    check("header records that the floors are not calibrated", lines[0].startswith("# long_read_facts") and "not calibrated" in lines[0])
    r = subprocess.run([sys.executable, str(ROOT / "python" / "long_read_facts.py"), "--sample", "s1", "--reads", str(td / "nope.fq"), "--out", str(out)], capture_output=True, text=True)
    check("missing file is an error", r.returncode != 0 and "not found" in r.stderr)
    r = subprocess.run([sys.executable, str(ROOT / "python" / "long_read_facts.py"), "--sample", "s1", "--reads", str(td / "bad.txt"), "--out", str(out)], capture_output=True, text=True)
    check("a non-sequence file is an error", r.returncode != 0 and "neither FASTQ nor FASTA" in r.stderr)

print("\nFAILED: " + ", ".join(FAILED) if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
