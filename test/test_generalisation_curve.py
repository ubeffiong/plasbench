#!/usr/bin/env python3
"""generalisation_curve.py: a database-lookup tool has a negative slope against PLSDB distance; a flat tool has none."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "generalisation_curve.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import generalisation_curve as gc  # noqa: E402

assert gc.distance({"coverage": "1.0", "identity": "1.0"}) == 0.0
assert abs(gc.distance({"coverage": "0.5", "identity": "0.8"}) - 0.6) < 1e-9
assert gc.distance({"coverage": "", "identity": "1"}) is None
assert gc.slope([(0, 1), (1, 0), (0.5, 0.5)]) < -0.99
assert gc.slope([(0.5, 1), (0.5, 0), (0.5, 1)]) is None and gc.slope([(0, 1)]) is None
assert gc.slope([(0, 0), (1, 1)]) is None, "two points are not a slope"

with tempfile.TemporaryDirectory() as tmp:
    novelty = os.path.join(tmp, "nov.tsv")
    rows = []
    for i in range(20):
        cov = 1.0 - i / 20            # distance rises with i
        rows.append(("s1", f"p{i}", cov))
    with open(novelty, "w") as f:
        f.write("sample\tsequence_id\tlength\tbest_record\tcoverage\tidentity\tnovelty\n")
        for s, p, cov in rows:
            f.write(f"{s}\t{p}\t5000\tx\t{cov}\t1.0\tknown\n")
    os.makedirs(os.path.join(tmp, "s1"))
    for tool, rule in (("lookup", lambda i: i < 10), ("flat", lambda i: i % 2 == 0)):
        with open(os.path.join(tmp, "s1", f"{tool}.per_plasmid.tsv"), "w") as f:
            f.write("sequence_id\tcompleteness\trecovered\n")
            for i in range(20):
                f.write(f"p{i}\t{1.0 if rule(i) else 0.0}\t{1 if rule(i) else 0}\n")
    out = os.path.join(tmp, "g.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--novelty", novelty, "--results-dir", tmp, "--out", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    slopes = {x["tool"]: x for x in csv.DictReader(open(os.path.join(tmp, "g_slope.tsv")), delimiter="\t")}
    assert float(slopes["lookup"]["slope_recovered_per_distance"]) < -1.0, slopes
    assert abs(float(slopes["flat"]["slope_recovered_per_distance"])) < 0.5, slopes
    bands = [x for x in csv.DictReader(open(out), delimiter="\t") if x["tool"] == "lookup"]
    assert bands[0]["recovered_fraction"] == "1.0000" and bands[-1]["recovered_fraction"] == "0.0000", bands
    # nothing joined: no output, success
    r = subprocess.run([sys.executable, SCRIPT, "--novelty", novelty, "--results-dir", os.path.join(tmp, "nope"), "--out", os.path.join(tmp, "z.tsv")], capture_output=True, text=True)
    assert r.returncode == 0 and not os.path.exists(os.path.join(tmp, "z.tsv"))
print("test_generalisation_curve: ok")
