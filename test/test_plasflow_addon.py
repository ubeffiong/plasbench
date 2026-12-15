#!/usr/bin/env python3
"""The PlasFlow add-on's adapter: label prefixes become plasmid/chromosome, unclassified is not a plasmid, the score sums the plasmid probabilities."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools.d" / "available" / "plasflow" / "labels.py"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp, "p.tsv"), Path(tmp, "labels.tsv")
        src.write_text(text)
        done = subprocess.run([sys.executable, str(SCRIPT), str(src), str(out)], capture_output=True, text=True)
        return done, (out.read_text() if out.exists() else "")


HEAD = "\tcontig_id\tcontig_name\tcontig_length\tid\tlabel\tchromosome.Proteobacteria\tplasmid.Proteobacteria\tplasmid.Firmicutes\n"
GOOD = (HEAD + "0\t0\tN1\t5000\t13\tchromosome.Proteobacteria\t0.9\t0.05\t0.01\n"
        "1\t1\tN2\t900\t30\tplasmid.Proteobacteria\t0.1\t0.8\t0.05\n"
        "2\t2\tN3\t700\t99\tunclassified\t0.4\t0.3\t0.2\n")
done, out = run(GOOD)
rows = [line.split("\t") for line in out.strip().splitlines()]
check("exits 0", done.returncode == 0, done.stderr)
check("header", rows[0] == ["contig", "label", "score"])
labels = {r[0]: (r[1], r[2]) for r in rows[1:]}
check("chromosome label", labels["N1"][0] == "chromosome")
check("plasmid.* label is plasmid", labels["N2"][0] == "plasmid")
check("unclassified is not called plasmid", labels["N3"][0] == "chromosome")
check("score is the sum of the plasmid probabilities", abs(float(labels["N2"][1]) - 0.85) < 1e-6, labels["N2"][1])
done, _ = run("")
check("an empty file is an error", done.returncode == 2)
done, _ = run("\tcontig_id\tlabel\n0\t0\tplasmid.X\n")
check("a missing contig_name column is an error", done.returncode == 2)
if FAILURES:
    print("FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("PLASFLOW ADD-ON TESTS PASSED")
