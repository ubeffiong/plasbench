#!/usr/bin/env python3
"""reference_arm: planted graphs give the planted plasmids, repeated runs and reordered input give identical bins, a node limit is reported, and
a graph with no plasmid-depth segment gives no bin. The arm reads no benchmarked tool's output and never names scores.tsv."""
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARM = os.path.join(ROOT, "tools.d", "available", "reference_arm", "reference_bins.py")

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def gfa(segments, links):
    lines = ["H\tVN:Z:1.0"]
    lines += [f"S\t{n}\t*\tLN:i:{l}\tdp:f:{d}" for n, (l, d) in segments]
    lines += [f"L\t{a}\t+\t{b}\t+\t0M" for a, b in links]
    return "\n".join(lines) + "\n"


def run(text, extra=()):
    with tempfile.TemporaryDirectory() as tmp:
        g, out = os.path.join(tmp, "g.gfa"), os.path.join(tmp, "o", "bins.tsv")
        open(g, "w").write(text)
        done = subprocess.run([sys.executable, ARM, "--graph", g, "--out", out, *extra], capture_output=True, text=True)
        check(done.returncode == 0, "run failed: " + done.stderr[-200:])
        rows = [l.split("\t") for l in open(out).read().splitlines()[1:]]
        import json
        card = json.load(open(os.path.splitext(out)[0] + ".card.json"))
        return rows, card


# chromosome: two long segments at depth 30; plasmid A: ring of 4 at depth 90; plasmid B: ring of 3 at depth 60; a noisy dangling segment at depth 95.
segs = [("chr1", (2000000, 30)), ("chr2", (1500000, 30)), ("a1", (9000, 90)), ("a2", (8000, 91)), ("a3", (7000, 89)), ("a4", (6000, 90)),
        ("b1", (5000, 60)), ("b2", (4000, 61)), ("b3", (3000, 59)), ("junk", (1500, 95))]
links = [("chr1", "chr2"), ("a1", "a2"), ("a2", "a3"), ("a3", "a4"), ("a4", "a1"), ("b1", "b2"), ("b2", "b3"), ("b3", "b1"), ("b1", "junk")]
rows, card = run(gfa(segs, links))
bins = {}
for name, b, method in rows:
    bins.setdefault(b, []).append((name, method))
shapes = sorted(tuple(sorted(n for n, _ in v)) for v in bins.values())
check(("a1", "a2", "a3", "a4") in shapes, f"ring A not recovered: {shapes}")
check(("b1", "b2", "b3") in shapes, f"ring B not recovered: {shapes}")
check(all(n not in ("chr1", "chr2") for n, _, _ in rows), "a chromosome segment was binned")
check(any(n == "junk" and m == "component_fallback" for n, _, m in rows), "the dangling segment should fall back to its component")
check(card["status"] == "ok" and not card["work_limit_reached"], "status should be ok")
check(card["bins"] == len(bins), "card bin count")

# Determinism: shuffled segment and link order gives the same bins.
r = random.Random(5)
s2, l2 = list(segs), list(links)
r.shuffle(s2)
r.shuffle(l2)
rows2, _ = run(gfa(s2, l2))
check(sorted(rows) == sorted(rows2), "output depends on input order")

# A self-linked circular segment at a high depth is a bin on its own.
rows3, _ = run(gfa([("chr", (3000000, 40)), ("p", (50000, 120))], [("p", "p")]))
check([n for n, _, _ in rows3] == ["p"], f"self-loop plasmid: {rows3}")

# No plasmid-depth segment: no bin, status ok.
rows4, card4 = run(gfa([("chr", (3000000, 40)), ("x", (900000, 41))], [("chr", "x")]))
check(rows4 == [] and card4["bins"] == 0, "uniform depth must give no bin")

# A node limit of 1 on a ring reports the limit instead of pretending.
rows5, card5 = run(gfa(segs, links), ["--node-limit", "1"])
check(card5["status"] == "work_limit_reached", "a tiny node limit must be reported")

src = open(ARM, encoding="utf-8").read()
check("scores.tsv" not in src, "the reference arm must not name scores.tsv")
check("pred_" not in src and "consensus" not in src.replace("never feeds a score, a rank or a consensus", ""), "the arm must not read benchmarked tool outputs")

if FAILS:
    print(f"{len(FAILS)} check(s) failed")
    sys.exit(1)
print("reference_arm: OK")
