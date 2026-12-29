#!/usr/bin/env python3
"""validate_reference_materials.py: a well-formed table passes, each rule's breach is named, and disagreeing closures are kept, not rejected."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "validate_reference_materials.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import validate_reference_materials as v  # noqa: E402

H = v.REQUIRED


def tsv(path, rows, header=H):
    with open(path, "w") as f:
        f.write("\t".join(header) + "\n")
        for r in rows:
            f.write("\t".join(r) + "\n")


good = ("m1", "p1", "5000", "circular", "10", "cloned", "nanopore", "illumina", "yes", "ENA:X1")
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "t.tsv")
    run = lambda: subprocess.run([sys.executable, SCRIPT, path], capture_output=True, text=True)  # noqa: E731
    tsv(path, [good]); r = run(); assert r.returncode == 0 and "0 problem(s)" in r.stdout, r.stdout
    tsv(path, [good, ("m1", "p2", "800", "circular", "5", "cloned", "pacbio", "nanopore", "no", "ENA:X2")])
    r = run(); assert r.returncode == 0 and "1 with disagreeing closures" in r.stdout, r.stdout          # a disagreement is a finding
    cases = {"topology": ("m1", "p3", "5000", "ring", "10", "c", "a", "b", "yes", "d"),
             "length_bp": ("m1", "p3", "-5", "circular", "10", "c", "a", "b", "yes", "d"),
             "copy_number_design": ("m1", "p3", "5000", "circular", "0", "c", "a", "b", "yes", "d"),
             "independent": ("m1", "p3", "5000", "circular", "10", "c", "nanopore", "Nanopore", "yes", "d"),
             "agree must": ("m1", "p3", "5000", "circular", "10", "c", "a", "b", "maybe", "d"),
             "deposit_accession is empty": ("m1", "p3", "5000", "circular", "10", "c", "a", "b", "yes", "")}
    for needle, row in cases.items():
        tsv(path, [row]); r = run()
        assert r.returncode == 1 and needle in r.stdout, (needle, r.stdout)
    tsv(path, [good, good]); r = run(); assert r.returncode == 1 and "repeated" in r.stdout
    tsv(path, [good[:3]], header=H[:3]); r = run(); assert r.returncode == 1 and "missing column" in r.stdout
    assert subprocess.run([sys.executable, SCRIPT, os.path.join(tmp, "none.tsv")], capture_output=True).returncode == 2
print("test_validate_reference_materials: ok")
