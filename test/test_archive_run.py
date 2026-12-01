#!/usr/bin/env python3
"""archive_run.py: a run is archived, verified and re-scored; tampering and changed scores are detected."""

import csv
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def tool(script, *args):
    return subprocess.run([sys.executable, str(ROOT / "python" / script), *map(str, args)], capture_output=True, text=True)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((text).encode("utf-8"))


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    results, data, archive = tmp / "results", tmp / "data", tmp / "archive"
    write(data / "s1" / "truth.tsv", "sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t5000\np1\tPLASMID\t1000\n")
    write(results / "s1" / "pred_mob_recon.plasmid.fasta", ">a\n" + "A" * 800 + "\n>b\n" + "C" * 400 + "\n")
    write(results / "s1" / "pred_mob_recon.bins.tsv", "bin_id\tsequence_id\nx\ta\nx\tb\n")
    write(results / "s1" / "mob_recon.pred_vs_ref.paf",
          "a\t800\t0\t800\t+\tp1\t1000\t0\t800\t800\t800\t60\ttp:A:P\nb\t400\t0\t400\t+\tchr\t5000\t100\t500\t400\t400\t60\ttp:A:P\n")
    # The archived scores are produced by the scorers themselves, with the registered filters.
    common = ["--truth", data / "s1" / "truth.tsv", "--paf", results / "s1" / "mob_recon.pred_vs_ref.paf",
              "--pred-fasta", results / "s1" / "pred_mob_recon.plasmid.fasta", "--min-alignment-length", "200",
              "--min-alignment-identity", "0.90", "--min-alignment-mapq", "20", "--min-alignment-query-coverage", "0.20"]
    check("fixture base score", tool("score_plasmids.py", *common, "--sample", "s1", "--tool", "mob_recon", "--out", results / "scores.tsv").returncode == 0)
    done = tool("score_bins.py", *common, "--bins", results / "s1" / "pred_mob_recon.bins.tsv", "--out", tmp / "m.tsv", "--summary", tmp / "sum.tsv")
    check("fixture bin score", done.returncode == 0, done.stderr)
    scores = list(csv.DictReader(open(results / "scores.tsv", encoding="utf-8"), delimiter="\t"))
    binned = next(csv.DictReader(open(tmp / "sum.tsv", encoding="utf-8"), delimiter="\t"))
    scores[0].update({k: binned[k] for k in ("bin_f1", "lw_bin_f1", "lw_bin_precision", "lw_bin_recall")})
    with open(results / "scores.tsv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(scores[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(scores)

    done = tool("archive_run.py", "create", "--results-dir", results, "--data-dir", data, "--out", archive)
    check("a complete run is archived", done.returncode == 0, done.stdout + done.stderr)
    check("it refuses to overwrite", tool("archive_run.py", "create", "--results-dir", results, "--data-dir", data, "--out", archive).returncode != 0)
    done = tool("archive_run.py", "verify", archive)
    check("the archive verifies", done.returncode == 0, done.stdout)
    done = tool("archive_run.py", "rebuild", archive, "--report", tmp / "report.tsv")
    check("the scores are reproduced from the archive alone", done.returncode == 0 and "reproduced=1" in done.stdout,
          done.stdout + (tmp / "report.tsv").read_text(encoding="utf-8"))

    paf = archive / "samples" / "s1" / "mob_recon.pred_vs_ref.paf"
    original = paf.read_text(encoding="utf-8")
    write(paf, original.replace("\t800\t800\t60", "\t700\t800\t60"))
    check("a changed file fails verification", tool("archive_run.py", "verify", archive).returncode == 3)
    check("and is not re-scored", tool("archive_run.py", "rebuild", archive).returncode == 3)
    write(paf, original)

    write(results / "scores.tsv", (results / "scores.tsv").read_text(encoding="utf-8").replace("\t800\t400\t200\t", "\t999\t400\t200\t"))
    other = tmp / "archive2"
    tool("archive_run.py", "create", "--results-dir", results, "--data-dir", data, "--out", other)
    done = tool("archive_run.py", "rebuild", other)
    check("an edited score is reported as different", done.returncode == 3 and "different=1" in done.stdout, done.stdout)

    (results / "s1" / "mob_recon.pred_vs_ref.paf").unlink()
    done = tool("archive_run.py", "create", "--results-dir", results, "--data-dir", data, "--out", tmp / "archive3")
    check("a missing alignment makes the archive incomplete", done.returncode == 3 and "INCOMPLETE" in done.stdout, done.stdout)

if FAILURES:
    print("ARCHIVE RUN TESTS FAILED")
    sys.exit(1)
print("ALL ARCHIVE RUN TESTS PASSED")
