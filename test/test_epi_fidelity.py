#!/usr/bin/env python3
"""epi_fidelity.py: faithful reconstructions keep the distances and lineage; a collapsed one loses lineage; unmatched truth is counted."""
import csv
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "epi_fidelity.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import epi_fidelity as ef  # noqa: E402

assert ef.jaccard_distance({1, 2}, {1, 2}) == 0.0 and ef.jaccard_distance({1}, {2}) == 1.0
assert ef.rank([3, 1, 1]) == [3.0, 1.5, 1.5]
assert abs(ef.spearman([1, 2, 3, 4], [10, 20, 30, 40]) - 1.0) < 1e-9 and ef.spearman([1, 2, 3, 4], [4, 3, 2, 1]) < -0.99
assert ef.spearman([1, 1, 1], [1, 2, 3]) is None
assert abs(ef.jaccard_distance({1, 2}, {2, 3}) - 2 / 3) < 1e-9 and abs(ef.jaccard_distance({1}, {1, 2, 3, 4}) - 0.75) < 1e-9
assert ef.spearman([1, 2], [1, 2]) is None, "two points are not a correlation"

rng = random.Random(5)


def rnd(n):
    return "".join(rng.choice("ACGT") for _ in range(n))


def mutate(seq, rate):
    return "".join(rng.choice("ACGT") if rng.random() < rate else c for c in seq)


base = rnd(4000)
truth = {"a": base, "b": mutate(base, 0.02), "c": mutate(base, 0.10), "d": rnd(4000), "e": mutate(base, 0.25)}
faithful = {f"r_{n}": s for n, s in truth.items()}
collapsed = {"r_a": base, "r_d": truth["d"]}      # the three relatives are merged into one record
with tempfile.TemporaryDirectory() as tmp:
    def fa(path, d):
        open(path, "w").write("".join(f">{n}\n{s}\n" for n, s in d.items()))
    t, f, s, partial = (os.path.join(tmp, n) for n in ("t.fa", "f.fa", "s.fa", "p.fa"))
    fa(t, truth); fa(f, faithful); fa(s, collapsed); fa(partial, {k: v for k, v in faithful.items() if k != "r_d"})
    out = os.path.join(tmp, "o.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--truth", t, "--pred", f"faithful={f}", "--pred", f"collapsed={s}", "--pred", f"partial={partial}", "--k", "13", "--out", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = {x["tool"]: x for x in csv.DictReader(open(out), delimiter="\t")}
    assert float(rows["faithful"]["distance_spearman"]) > 0.99 and rows["faithful"]["nearest_neighbour_agreement"] == "1.0000"
    assert float(rows["collapsed"]["nearest_neighbour_agreement"]) < 1.0, rows["collapsed"]
    assert rows["partial"]["unmatched"] == "1" and rows["partial"]["matched"] == "4"
    assert subprocess.run([sys.executable, SCRIPT, "--truth", t, "--pred", "bad", "--out", out], capture_output=True).returncode == 2
print("test_epi_fidelity: ok")
