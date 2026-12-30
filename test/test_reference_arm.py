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


# --- hostile input: nothing crashes, nothing is invented, mismatches fail loudly ---
sys.path.insert(0, os.path.dirname(ARM))
import reference_bins as rb  # noqa: E402

chrom = [("chr", (3000000, 30.0))]
# a self-linked plasmid segment that also touches a neighbouring candidate is still found as its own one-segment cycle
rows, card = run(gfa(chrom + [("loop", (8000, 120.0)), ("nbr", (4000, 110.0))], [("loop", "loop"), ("loop", "nbr")]))
by = {r[0]: r[1] for r in rows}
check("loop" in by, f"a self-linked segment is a plasmid candidate: {rows}")
# malformed tags: a bad depth is treated as no depth, not a crash; a negative or infinite depth is not a depth
bad = "H\tVN:Z:1.0\nS\ta\t*\tLN:i:abc\tdp:f:nan\nS\tb\tACGT\tLN:i:5000\tdp:f:-3\nS\tc\t*\tLN:i:7000\tDP:f:inf\nS\td\t*\tLN:i:9000\tdp:f:xyz\nL\ta\t+\tb\t+\t0M\n"
rows, card = run(bad)
check(card["status"] in ("ok", "work_limit_reached"), f"malformed tags must not break the run: {card}")
with tempfile.TemporaryDirectory() as tmp:
    g = os.path.join(tmp, "bad.gfa")
    open(g, "w", newline="").write(bad)
    segs, _ = rb.read_gfa(g)
    check(segs["a"][1] is None, f"nan depth is no depth: {segs['a']}")
    check(segs["b"][1] is None and segs["c"][1] is None and segs["d"][1] is None, f"negative, infinite and non-numeric depths are no depth: {segs}")
    # CRLF line endings do not change the graph
    crlf_path = os.path.join(tmp, "crlf.gfa")
    open(crlf_path, "w", newline="").write(gfa(chrom + [("p1", (9000, 120.0)), ("p2", (9000, 118.0)), ("p3", (9000, 122.0))], [("p1", "p2"), ("p2", "p3"), ("p3", "p1")]).replace("\n", "\r\n"))
    lf_path = os.path.join(tmp, "lf.gfa")
    open(lf_path, "w", newline="").write(gfa(chrom + [("p1", (9000, 120.0)), ("p2", (9000, 118.0)), ("p3", (9000, 122.0))], [("p1", "p2"), ("p2", "p3"), ("p3", "p1")]))
    check(rb.read_gfa(crlf_path) == rb.read_gfa(lf_path), "CRLF must read the same graph")
    # a segment name twice would silently replace the first: refuse
    dup_path = os.path.join(tmp, "dup.gfa")
    open(dup_path, "w").write("S\tx\t*\tLN:i:1000\tdp:f:5\nS\tx\t*\tLN:i:2000\tdp:f:9\n")
    try:
        rb.read_gfa(dup_path)
    except ValueError as e:
        check("appears twice" in str(e), str(e))
    else:
        check(False, "a repeated segment name must be refused")
    # contigs of another assembly: the id sets do not meet, so the run fails loudly (exit 2) instead of writing an empty answer
    fasta = os.path.join(tmp, "other.fasta")
    open(fasta, "w").write(">zzz1\nACGT\n>zzz2\nACGT\n")
    done = subprocess.run([sys.executable, ARM, "--graph", lf_path, "--contigs", fasta, "--out", os.path.join(tmp, "o2", "bins.tsv")], capture_output=True, text=True)
    check(done.returncode == 2 and "not from the same assembly" in done.stderr, f"id mismatch must exit 2: {done.returncode} {done.stderr[-120:]}")
# a graph with no segments, and one with segments but no links, give no crash
rows, card = run("H\tVN:Z:1.0\n")
check(rows == [] and card["bins"] == 0, (rows, card))
rows, card = run(gfa(chrom + [("solo", (50000, 100.0))], []))
check(rows == [] or all(r[2] == "component_fallback" for r in rows), rows)
# many disjoint cycles in one component: the packing keeps the best-scoring ones and says so rather than recursing without limit
rb.MAX_PACKED_CYCLES = 5
many = {(i,): 1000.0 + i for i in range(40)}
chosen, work, capped = rb.pack(list(many), many, 100000)
check(capped and len(chosen) <= 5, (len(chosen), capped))
rb.MAX_PACKED_CYCLES = 400

if FAILS:
    print(f"{len(FAILS)} check(s) failed")
    sys.exit(1)
print("reference_arm: OK")
