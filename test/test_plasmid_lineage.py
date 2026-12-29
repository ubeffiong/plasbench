#!/usr/bin/env python3
"""plasmid_lineage.py: near-copies share a lineage and are down-weighted; unrelated plasmids do not; samples sharing a backbone join one resampling cluster that the existing reader accepts."""
import csv
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "plasmid_lineage.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import plasmid_lineage as pl  # noqa: E402
from power_analysis import read_clusters  # noqa: E402

rng = random.Random(3)
rnd = lambda n: "".join(rng.choice("ACGT") for _ in range(n))  # noqa: E731
mut = lambda s, r: "".join(rng.choice("ACGT") if rng.random() < r else c for c in s)  # noqa: E731
BACKBONE, OTHER = rnd(4000), rnd(3000)
rec = {"s1/p1": BACKBONE, "s2/p1": mut(BACKBONE, 0.01), "s3/p1": BACKBONE[1500:] + BACKBONE[:1500], "s4/p1": OTHER, "s5/p2": rnd(2500)}
a = pl.lineages(rec, k=13, threshold=0.5)
assert a["s1/p1"][0] == a["s2/p1"][0] == a["s3/p1"][0] and a["s1/p1"][1] == 3
assert a["s4/p1"][0] != a["s1/p1"][0] and a["s5/p2"][0] != a["s4/p1"][0] and a["s4/p1"][1] == 1
# a sample carrying two backbones joins them
rec2 = dict(rec); rec2["s4/p2"] = mut(BACKBONE, 0.02)
c = pl.sample_clusters(pl.lineages(rec2, k=13, threshold=0.5))
assert c["s1"] == c["s2"] == c["s3"] == c["s4"] and c["s5"] != c["s1"]
with tempfile.TemporaryDirectory() as tmp:
    fa, out, sout = (os.path.join(tmp, n) for n in ("p.fa", "o.tsv", "s.tsv"))
    open(fa, "w").write("".join(f">{n}\n{s}\n" for n, s in rec.items()))
    r = subprocess.run([sys.executable, SCRIPT, "--plasmids", fa, "--k", "13", "--out", out, "--sample-out", sout], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = {(x["sample_id"], x["replicon_id"]): x for x in csv.DictReader(open(out), delimiter="\t")}
    assert rows[("s1", "p1")]["weight"] == "0.3333" and rows[("s4", "p1")]["weight"] == "1.0000"
    clusters = read_clusters(sout)                                  # the reader the resampling already uses
    assert clusters["s1"] == clusters["s2"] == clusters["s3"] != clusters["s4"]
    assert subprocess.run([sys.executable, SCRIPT, "--plasmids", os.path.join(tmp, "none.fa"), "--out", out, "--sample-out", sout], capture_output=True).returncode == 2
print("test_plasmid_lineage: ok")
