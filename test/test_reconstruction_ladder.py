#!/usr/bin/env python3
"""reconstruction_ladder.py: a perfect circle reaches L4 whatever its start or strand; a chimera is classed chimera and stops at L1; payload weights move only the sensitivity columns."""
import csv
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "reconstruction_ladder.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import reconstruction_ladder as rl  # noqa: E402

rng = random.Random(11)


def rnd(n):
    return "".join(rng.choice("ACGT") for _ in range(n))


A, B, CHR = rnd(3000), rnd(2500), rnd(8000)
truth = {"A": A, "B": B}
K = 15


def run(preds, **kw):
    rows, summary = rl.analyse(truth, {"c": CHR}, preds, k=K, **kw)
    return {(r["tool"], r["plasmid"]): r for r in rows}, {s["tool"]: s for s in summary}


rot = A[1234:] + A[:1234]
preds = {
    "perfect": {"r1": A, "r2": B},
    "rotated_rc": {"r1": rl.revcomp(rot), "r2": B[700:] + B[:700]},                # other start, other strand
    "chimera": {"r1": A + B},                                                       # two plasmids in one record
    "chromosome_mix": {"r1": A + CHR[:2000], "r2": B},
    "split": {"r1": A[:1500], "r2": A[1500:], "r3": B},
    "scrambled": {"r1": A[1000:2000] + A[:1000] + A[2000:], "r2": B},         # same bases, pieces 1 and 2 swapped: not a rotation
    "missing": {"r1": rnd(3000)},
}
rows, summary = run(preds)
assert rows[("perfect", "A")]["level"] == "L4" and rows[("perfect", "B")]["level"] == "L4"
assert rows[("rotated_rc", "A")]["level"] == "L4" and rows[("rotated_rc", "B")]["level"] == "L4"          # rotation and strand do not matter
for key in ("coverage_union", "coverage_best_record", "level", "error_class"):
    assert rows[("perfect", "A")][key] == rows[("rotated_rc", "A")][key], key
assert rows[("chimera", "A")]["level"] == "L1" and rows[("chimera", "A")]["error_class"] == "chimera" and rows[("chimera", "A")]["chimeric_with"] == "B"
assert rows[("chromosome_mix", "A")]["error_class"] == "chimera" and "chromosome:c" in rows[("chromosome_mix", "A")]["chimeric_with"]
assert rows[("chromosome_mix", "B")]["level"] == "L4"
assert rows[("split", "A")]["level"] == "L1" and rows[("split", "A")]["error_class"] == "split"
assert rows[("scrambled", "A")]["level"] == "L2" and rows[("scrambled", "A")]["error_class"] == "ok"      # present and whole, not in order
assert rows[("missing", "A")]["level"] == "none" and rows[("missing", "A")]["error_class"] == "missing"
assert summary["missing"]["extra_records"] == 1 and summary["perfect"]["L4"] == 2 and summary["split"]["L4"] == 1 and summary["perfect"]["L0"] == 2
# one base changed breaks L4 only
one = A[:1000] + ("A" if A[1000] != "A" else "C") + A[1001:]
r2, _ = rl.analyse(truth, {}, {"t": {"r1": one, "r2": B}}, k=K)
assert [x for x in r2 if x["plasmid"] == "A"][0]["level"] == "L3"

# payload weights: a lost resistance island costs more as the weight grows, and the unweighted figure does not move
lost = {"r1": A[:2000] + A[2400:], "r2": B}                                         # 400 bp deleted at 2001-2400
payload = {"A": [(2001, 2400)]}
r3, _ = run({"lost": lost}, payload=payload, weights=(1, 5, 20))
row = r3[("lost", "A")]
assert float(row["recovery_weighted_max"]) >= float(row["recovery_weighted_min"]) and float(row["recovery_weighted_min"]) < float(row["recovery_unweighted"]) - 0.01
none_row = run({"lost": lost})[0][("lost", "A")]
assert none_row["recovery_unweighted"] == row["recovery_unweighted"] and none_row["recovery_weighted_min"] == ""
assert float(rows[("perfect", "A")]["recovery_unweighted"]) > 0.99

with tempfile.TemporaryDirectory() as tmp:
    def fa(path, d):
        open(path, "w").write("".join(f">{n}\n{s}\n" for n, s in d.items()))
    t, c, p = (os.path.join(tmp, n) for n in ("t.fa", "c.fa", "p.fa"))
    fa(t, truth); fa(c, {"c": CHR}); fa(p, preds["rotated_rc"])
    out, summ = os.path.join(tmp, "o.tsv"), os.path.join(tmp, "s.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--truth-plasmids", t, "--chromosome", c, "--pred", f"x={p}", "--k", "15", "--out", out, "--summary", summ], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert {x["level"] for x in csv.DictReader(open(out), delimiter="\t")} == {"L4"}
    assert subprocess.run([sys.executable, SCRIPT, "--truth-plasmids", t, "--pred", "bad", "--out", out, "--summary", summ], capture_output=True).returncode == 2
print("test_reconstruction_ladder: ok")
