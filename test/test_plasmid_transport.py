#!/usr/bin/env python3
"""Optimal-transport distance: identity, symmetry, the triangle inequality on the raw cost, and that merges, splits and losses are penalised."""
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(ROOT, "python")
sys.path.insert(0, PY)
import plasmid_transport as pt

rng = random.Random(11)

def instance():
    return [(rng.randint(1, 6), set(rng.sample(range(24), rng.randint(1, 8)))) for _ in range(rng.randint(0, 3))]

close = lambda a, b: abs(a - b) < 1e-6
worst_triangle = 0.0
for _ in range(400):
    x, y, z = instance(), instance(), instance()
    assert close(pt.transport_cost(x, x), 0.0), "identity"
    assert close(pt.transport_cost(x, y), pt.transport_cost(y, x)), "symmetry"
    assert pt.transport_cost(x, y) <= pt.transport_cost(x, z) + pt.transport_cost(z, y) + 1e-6, ("triangle", x, y, z)
    d = pt.distance(x, y)
    assert -1e-9 <= d <= 1 + 1e-9, d
    if x and y and all(a != b for a in x for b in y if a[1] != b[1]):
        pass
assert pt.distance([], []) == 0.0 and close(pt.distance([(5, {1, 2})], []), 1.0) and close(pt.distance([], [(5, {1, 2})]), 1.0)

rnd = random.Random(3)
dna = lambda n: "".join(rnd.choice("ACGT") for _ in range(n))
a, b = dna(2000), dna(3000)
fa = lambda path, rec: open(path, "w").write("".join(f">{k}\n{v}\n" for k, v in rec.items()))
with tempfile.TemporaryDirectory() as d:
    p = lambda n: os.path.join(d, n)
    fa(p("truth.fa"), {"s1/a": a, "s1/b": b, "s2/a": a})
    fa(p("perfect.fa"), {"s1/r1": a, "s1/r2": b, "s2/r1": a})
    fa(p("merged.fa"), {"s1/r1": a + b, "s2/r1": a})
    fa(p("split.fa"), {"s1/r1": a[:1000], "s1/r2": a[1000:], "s1/r3": b, "s2/r1": a})
    fa(p("empty.fa"), {"s9/x": a})
    out, per = p("out.tsv"), p("per.tsv")
    args = [sys.executable, os.path.join(PY, "plasmid_transport.py"), "--truth", p("truth.fa"), "--out", out, "--per-sample-out", per]
    for t in ("perfect", "merged", "split", "empty"):
        args += ["--pred", f"{t}={p(t + '.fa')}"]
    r = subprocess.run(args, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    lines = [l.rstrip("\n").split("\t") for l in open(out)]
    t = {row[0]: dict(zip(lines[0], row)) for row in lines[1:]}
    assert float(t["perfect"]["micro_distance"]) < 1e-6, t["perfect"]
    # Merging two plasmids and splitting one are both penalised, and both by less than losing everything.
    assert 0.05 < float(t["merged"]["micro_distance"]) < 0.9, t["merged"]
    assert 0.05 < float(t["split"]["micro_distance"]) < 0.9, t["split"]
    assert abs(float(t["empty"]["micro_distance"]) - 1.0) < 1e-3 and t["empty"]["status"] == "experimental", t["empty"]
    assert t["merged"]["worst_sample"] == "s1", t["merged"]
    assert len(open(per).read().splitlines()) == 1 + 4 * 2
    assert subprocess.run([sys.executable, os.path.join(PY, "plasmid_transport.py"), "--truth", p("truth.fa"), "--pred", "nofile", "--out", out]).returncode == 2
print("ALL PLASMID TRANSPORT TESTS PASSED")
