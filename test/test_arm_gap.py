#!/usr/bin/env python3
"""arm_gap.py: the gap is arm A minus arm B per cluster; a tool in one arm only is arm_missing, never a zero gap."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "arm_gap.py")


def write_scores(path, rows):
    with open(path, "w") as f:
        f.write("sample\ttool\tanalysis_track\tf1\n")
        for s, t, v in rows:
            f.write(f"{s}\t{t}\tshort_read\t{v}\n")


with tempfile.TemporaryDirectory() as tmp:
    a, b = os.path.join(tmp, "a.tsv"), os.path.join(tmp, "b.tsv")
    ra, rb = [], []
    for i in range(6):
        ra += [(f"s{i}", "fragile", 0.9), (f"s{i}", "robust", 0.8)]
        rb += [(f"s{i}", "fragile", 0.5), (f"s{i}", "robust", 0.79)]
    ra.append(("s0", "only_a", 0.7))
    write_scores(a, ra)
    write_scores(b, rb)
    out = os.path.join(tmp, "o.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--scores-a", a, "--scores-b", b, "--label-a", "real", "--label-b", "twin", "--out", out],
                       capture_output=True, text=True, cwd=os.path.join(ROOT, "python"))
    assert r.returncode == 0, r.stderr
    rows = {x["tool"]: x for x in csv.DictReader(open(out), delimiter="\t")}
    assert abs(float(rows["fragile"]["mean_gap"]) - 0.4) < 1e-6 and abs(float(rows["robust"]["mean_gap"]) - 0.01) < 1e-6, rows
    assert rows["fragile"]["label_a"] == "real" and rows["fragile"]["clusters"] == "6" and rows["fragile"]["ci_low"] != ""
    assert rows["only_a"]["status"] == "arm_missing" and rows["only_a"]["mean_gap"] == ""
    # five clusters needed for an interval
    write_scores(a, ra[:6])
    write_scores(b, rb[:6])
    subprocess.run([sys.executable, SCRIPT, "--scores-a", a, "--scores-b", b, "--out", out], check=True, capture_output=True, cwd=os.path.join(ROOT, "python"))
    rows = {x["tool"]: x for x in csv.DictReader(open(out), delimiter="\t")}
    assert rows["fragile"]["status"] == "too_few_clusters" and rows["fragile"]["ci_low"] == ""
print("test_arm_gap: ok")
