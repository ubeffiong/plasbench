#!/usr/bin/env python3
"""The Deeplasmid add-on's log adapter: calls become labels, uncalled contigs become chromosome, a failed run is an error."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools.d" / "available" / "deeplasmid" / "labels.py"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def run(contigs, log):
    with tempfile.TemporaryDirectory() as tmp:
        c, l, o = Path(tmp, "c.fa"), Path(tmp, "log.txt"), Path(tmp, "out.tsv")
        c.write_text(contigs)
        l.write_text(log)
        done = subprocess.run([sys.executable, str(SCRIPT), str(c), str(l), str(o)], capture_output=True, text=True)
        return done, (o.read_text() if o.exists() else "")


FA = ">A_length_5000 x\nACGT\n>B_length_300\nACGT\n>C_length_9000\nACGT\n>D_length_2000\nACGT\n"
LOG = ("noise line\n"
       "1 A_length_5000 decision=PLASM, avr score: 0.970 +/- 0.000  len=5.0k samples=87\n"
       "2 C_length_9000 decision=MAIN, avr score: 0.010 +/- 0.000  len=9.0k samples=90\n"
       "3 D_length_2000 decision=AMBIG, avr score: 0.500 +/- 0.000  len=2.0k samples=70\n"
       "Counts: Plasm=1  Ambig=1  Main=1  nCount=3\n")
done, out = run(FA, LOG)
rows = [line.split("\t") for line in out.strip().splitlines()]
check("exits 0", done.returncode == 0, done.stderr)
check("header", rows and rows[0] == ["contig", "label", "score"])
labels = {r[0]: r[1] for r in rows[1:]}
check("PLASM is plasmid", labels.get("A_length_5000") == "plasmid")
check("MAIN is chromosome", labels.get("C_length_9000") == "chromosome")
check("AMBIG is not called plasmid", labels.get("D_length_2000") == "chromosome")
check("an uncalled short contig is chromosome", labels.get("B_length_300") == "chromosome")
check("one row per contig, in assembly order", [r[0] for r in rows[1:]] == ["A_length_5000", "B_length_300", "C_length_9000", "D_length_2000"])
done, _ = run(FA, "no decisions here\n")
check("a log with no decisions is an error", done.returncode == 2)
done, _ = run(FA, "1 Z_not_there decision=PLASM, avr score: 0.9 +/- 0.0  len=1k samples=1\n")
check("a call for a contig not in the assembly is an error", done.returncode == 2)
done, _ = run(FA, LOG.replace("Counts:", "Count:"))
check("a log without the final Counts line (a run cut short) is an error", done.returncode == 2)
if FAILURES:
    print("FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("DEEPLASMID ADD-ON TESTS PASSED")
