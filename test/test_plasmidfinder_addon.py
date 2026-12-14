#!/usr/bin/env python3
"""The PlasmidFinder add-on's contig labeller (tools.d/available/plasmidfinder/labels.py) on a stand-in results table shaped like PlasmidFinder 3.0.3's results_tab.tsv."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools.d" / "available" / "plasmidfinder" / "labels.py"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def run(contigs, table, tmp):
    c, t, o = Path(tmp) / "c.fa", Path(tmp) / "r.tsv", Path(tmp) / "labels.tsv"
    c.write_text(contigs, encoding="utf-8")
    t.write_text(table, encoding="utf-8")
    done = subprocess.run([sys.executable, str(SCRIPT), str(c), str(t), str(o)], capture_output=True, text=True)
    return done, o


HEAD = "Database\tPlasmid\tIdentity\tQuery / Template length\tContig\tPosition in contig\tNote\tAccession number\n"
with tempfile.TemporaryDirectory() as tmp:
    done, out = run(">NODE_1 len=9\nACGT\n>NODE_2\nGG\n>NODE_3\nTT\n", HEAD + "enterobacteriales\tIncFIB(K)\t100.0\t560 / 560\tNODE_2\t1..560\t\tCP011596\n"
                    "enterobacteriales\tColRNAI\t90.1\t132 / 130\tNODE_2\t5..9\t\tDQ298019\n", tmp)
    rows = [line.split("\t") for line in out.read_text(encoding="utf-8").splitlines()] if done.returncode == 0 else []
    check("it succeeds", done.returncode == 0, done.stderr)
    check("every contig gets a row, in assembly order, keeping only the first word of the header", [r[0] for r in rows[1:]] == ["NODE_1", "NODE_2", "NODE_3"], rows)
    check("a contig with a replicon hit is plasmid and lists its replicons", rows[2][1:] == ["plasmid", "IncFIB(K);ColRNAI"], rows)
    check("a contig with no hit is chromosome", rows[1][1] == "chromosome" and rows[3][1] == "chromosome", rows)
with tempfile.TemporaryDirectory() as tmp:
    done, _ = run(">A\nAC\n", HEAD + "x\tIncF\t100\t1 / 1\tB\t1..1\t\tX\n", tmp)
    check("a contig that is not in the assembly stops the run instead of being dropped", done.returncode != 0 and "not in the assembly" in done.stderr, done.stderr)
    done, _ = run("no fasta here\n", HEAD, tmp)
    check("a file that is not a FASTA stops the run", done.returncode != 0, done.stderr)
if FAILURES:
    print("FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("PLASMIDFINDER ADD-ON TESTS PASSED")
