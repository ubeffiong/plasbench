#!/usr/bin/env python3
"""boundary_classes.py: boundary replicons never reach the headline, each exclusion names its reason, nothing is dropped silently."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "boundary_classes.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import boundary_classes as bc  # noqa: E402

assert bc.classify({"flags": "none", "plasmid_status": "plasmid", "tier": "confident"}) == ("headline", "", "yes")
assert bc.classify({"flags": "none", "plasmid_status": "chromosome", "tier": "single_technology"})[2] == "yes"
cls, why, keep = bc.classify({"flags": "chromid,multimer", "plasmid_status": "plasmid", "tier": "review"})
assert cls == "boundary:chromid" and keep == "no" and "flag:multimer" in why and "tier:review" in why
assert bc.classify({"flags": "none", "plasmid_status": "integrated", "tier": "confident"})[0] == "boundary:integrated"
assert bc.classify({"flags": "none", "plasmid_status": "plasmid", "tier": "disagreement"})[2] == "no"

with tempfile.TemporaryDirectory() as tmp:
    src = os.path.join(tmp, "l.tsv")
    with open(src, "w") as f:
        f.write("sample_id\treplicon_id\tflags\tplasmid_status\ttier\n")
        f.write("s1\tp1\tnone\tplasmid\tconfident\n")
        f.write("s1\tp2\tcointegrate\tplasmid\treview\n")
        f.write("s2\tc1\tnone\tchromosome\tconfident\n")
    out, summ = os.path.join(tmp, "o.tsv"), os.path.join(tmp, "s.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--ledger-table", src, "--out", out, "--summary", summ], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = list(csv.DictReader(open(out), delimiter="\t"))
    assert len(rows) == 3 and [x["in_headline"] for x in rows] == ["yes", "no", "yes"]
    assert rows[1]["reasons"] and rows[1]["boundary_class"] == "boundary:cointegrate"
    share = {x["boundary_class"]: x["replicons"] for x in csv.DictReader(open(summ), delimiter="\t")}
    assert share == {"boundary:cointegrate": "1", "headline": "2"}, share
    assert subprocess.run([sys.executable, SCRIPT, "--ledger-table", os.path.join(tmp, "none.tsv")], capture_output=True).returncode == 2
print("test_boundary_classes: ok")
