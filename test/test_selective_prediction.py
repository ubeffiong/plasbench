#!/usr/bin/env python3
"""selective_prediction.py: a confident, correct tool beats an over-confident one on every column; tools without scores are absent."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "selective_prediction.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import selective_prediction as sp  # noqa: E402


def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("record_id\tprobability\tplasmid_fraction\tweight_bp\n")
        for i, (p, y, w) in enumerate(rows):
            f.write(f"r{i}\t{p}\t{y}\t{w}\n")


# unit: log score of a perfect prediction is ~0; of a confidently wrong one is large
assert sp.log_score([(0.999999, 1.0, 100)]) < 1e-5
assert sp.log_score([(0.000001, 1.0, 100)]) > 10
# risk-coverage: perfect ordering -> zero risk until all plasmid accepted; precision falls after
pts = sp.risk_coverage([(0.9, 1.0, 50), (0.8, 1.0, 50), (0.2, 0.0, 100)])
assert pts[0] == (0.25, 1.0) and abs(pts[-1][1] - 0.5) < 1e-9, pts
assert sp.coverage_at(pts, 0.95) == 0.5 and sp.coverage_at(pts, 1.01) is None
assert sp.aurc(pts) is not None and 0 <= sp.aurc(pts) <= 1
# ties are accepted together (no order dependence)
assert sp.risk_coverage([(0.5, 1.0, 10), (0.5, 0.0, 10)]) == [(1.0, 0.5)]

with tempfile.TemporaryDirectory() as tmp:
    good = [(0.95, 1.0, 100)] * 15 + [(0.05, 0.0, 100)] * 15
    bad = [(0.95, 0.0, 100)] * 15 + [(0.95, 1.0, 100)] * 15      # over-confident, no separation
    write(os.path.join(tmp, "s1", "good.records.tsv"), good)
    write(os.path.join(tmp, "s1", "bad.records.tsv"), bad)
    write(os.path.join(tmp, "s2", "tiny.records.tsv"), good[:3])
    out = os.path.join(tmp, "o.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--results", tmp, "--out", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = {x["tool"]: x for x in csv.DictReader(open(out), delimiter="\t")}
    assert set(rows) == {"good", "bad", "tiny"}, rows.keys()
    assert rows["tiny"]["status"] == "too_few_records" and rows["tiny"]["log_score"] == ""
    assert float(rows["good"]["log_score"]) < float(rows["bad"]["log_score"])
    assert float(rows["good"]["aurc"]) < float(rows["bad"]["aurc"])
    assert rows["good"]["coverage_at_p95"] != "" and rows["bad"]["coverage_at_p95"] == ""
    # no records anywhere: nothing written, success
    empty = os.path.join(tmp, "empty"); os.makedirs(empty)
    out2 = os.path.join(tmp, "o2.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--results", empty, "--out", out2], capture_output=True, text=True)
    assert r.returncode == 0 and not os.path.exists(out2)
print("test_selective_prediction: ok")
