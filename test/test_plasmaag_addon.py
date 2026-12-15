#!/usr/bin/env python3
"""The PlasMAAG add-on's adapter (written from its documentation; the tool itself has not been run): prefix stripping, header check, errors."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools.d" / "available" / "plasmaag" / "adapt.py"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp, "c.tsv"), Path(tmp, "bins.tsv")
        src.write_text(text)
        done = subprocess.run([sys.executable, str(SCRIPT), str(src), str(out)], capture_output=True, text=True)
        return done, (out.read_text() if out.exists() else "")


GOOD = ("clustername\tcontigname\nnneighs_1051\tSsample0CNODE_198_length_19708_cov_59.38\nnneighs_1051\tSsample0CNODE_7_length_900_cov_3.1\n"
        "nneighs_22\tSsample0CNODE_3_length_5000_cov_12.0\n")
done, out = run(GOOD)
rows = [line.split("\t") for line in out.strip().splitlines()]
check("exits 0", done.returncode == 0, done.stderr)
check("header is contig, bin", rows[0] == ["contig", "bin"])
check("the S<sample>C prefix is removed", rows[1] == ["NODE_198_length_19708_cov_59.38", "nneighs_1051"], str(rows[1]))
check("every row kept", len(rows) == 4)
done, out = run("clustername\tcontigname\n")
check("no plasmid found gives a header-only file, not an error", done.returncode == 0 and out.strip() == "contig\tbin")
done, _ = run("")
check("an empty file is an error", done.returncode == 2)
done, _ = run("a\tb\nx\tSsample0CNODE_1\n")
check("a wrong header is an error", done.returncode == 2)
done, _ = run("clustername\tcontigname\nc1\tNODE_1_length_5\n")
check("a contig without the prefix is an error", done.returncode == 2)
if FAILURES:
    print("FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("PLASMAAG ADD-ON TESTS PASSED")
