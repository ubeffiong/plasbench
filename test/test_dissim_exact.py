#!/usr/bin/env python3
"""dissim_exact.py: the component-decomposed exact search agrees with the registered search wherever that one finishes, a capped search is
reported as an upper bound, independent repeat families are searched separately, and nothing here writes scores.tsv or changes a registered value."""
import os
import random
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import bin_agreement as ba  # noqa: E402
import dissim_exact as de  # noqa: E402

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def instance(rng, n_contigs, n_pred, n_truth, repeats):
    lengths = {f"c{i}": rng.randint(500, 60000) for i in range(n_contigs)}
    pred = {f"P{i}": [] for i in range(n_pred)}
    truth = {f"T{i}": [] for i in range(n_truth)}
    for c in lengths:
        for bins, k in ((pred, n_pred), (truth, n_truth)):
            if rng.random() < 0.85:
                copies = 1 + (rng.random() < repeats) + (rng.random() < repeats / 2)
                for b in rng.sample(sorted(bins), min(copies, k)):
                    bins[b].append(c)
    return {b: v for b, v in pred.items() if v}, {b: v for b, v in truth.items() if v}, lengths


# 1. Agreement with the registered search on random instances (both exact).
rng = random.Random(7)
agree = 0
for case in range(60):
    pred, truth, lengths = instance(rng, rng.randint(4, 14), rng.randint(2, 5), rng.randint(2, 5), 0.35)
    if not pred or not truth:
        continue
    reg = ba.dissimilarity_aware(pred, truth, lengths, 0.5, 200000)
    new = de.dissimilarity_exact(pred, truth, lengths, 0.5, 200000)
    if reg["search"] == "capped":
        check(new["dissim"] <= reg["dissim"] + 1e-9, f"case {case}: exact above the registered upper bound")
        continue
    agree += 1
    check(abs(reg["dissim"] - new["dissim"]) < 1e-9, f"case {case}: registered {reg['dissim']} exact {new['dissim']}")
    check(new["search"] == reg["search"] or (reg["search"] == "none" and new["search"] == "none"), f"case {case}: search label")
check(agree >= 40, f"only {agree} instances compared")

# 2. Two independent repeat families are separate components; the answer is the sum of the parts.
lengths = {c: 1000 * (i + 1) for i, c in enumerate("abcdefgh")}
pred = {"P1": ["a", "b"], "P2": ["a", "b"], "P3": ["e", "f"], "P4": ["e", "f"]}
truth = {"T1": ["a", "b"], "T2": ["a"], "T3": ["e", "f"], "T4": ["f"]}
r = de.dissimilarity_exact(pred, truth, lengths, 0.5, 100000)
check(r["components"] == 2, f"expected 2 components, got {r['components']}")
check(r["search"] == "exact", "independent families should be searched exactly")

# 3. The budget is per component: a budget of 1 call caps a family but not an instance with none.
pred_c, truth_c, len_c = instance(random.Random(3), 12, 4, 4, 0.9)
capped = de.dissimilarity_exact(pred_c, truth_c, len_c, 0.5, 1)
if capped["repeat_families"]:
    check(capped["search"] == "capped", "a one-call budget must report capped")
none = de.dissimilarity_exact({"P": ["a"]}, {"T": ["a"]}, {"a": 100}, 0.5, 1)
check(none["search"] == "none" and none["dissim"] == 0.0, "no repeats: search none, dissimilarity 0")

# 4. Determinism: the same input twice, and with the dict order reversed.
p1, t1, l1 = instance(random.Random(11), 10, 4, 4, 0.4)
a = de.dissimilarity_exact(p1, t1, l1)
b = de.dissimilarity_exact(dict(reversed(list(p1.items()))), dict(reversed(list(t1.items()))), l1)
check(a == b, "output depends on input order")

# 5. The scan writes its own table and card only.
with tempfile.TemporaryDirectory() as tmp:
    bins = os.path.join(tmp, "bins", "S1")
    os.makedirs(bins)
    open(os.path.join(bins, "ground_truth_bins.tsv"), "w").write("plasmid\tcontig\tcontig_len\nGT_1\t1\t5000\nGT_1\t2\t3000\nGT_2\t2\t3000\n")
    open(os.path.join(bins, "gplas2_bins.tsv"), "w").write("plasmid\tcontig\tcontig_len\nGP_1\t1\t5000\nGP_1\t2\t3000\nGP_2\t2\t3000\n")
    out = os.path.join(tmp, "o", "benchmark")
    os.makedirs(os.path.dirname(out))
    rc = de.main(["scan", "--bins-dir", os.path.join(tmp, "bins"), "--out-prefix", out])
    check(rc == 0, "scan failed")
    check(sorted(os.listdir(os.path.dirname(out))) == ["benchmark.dissim_exact.card.json", "benchmark.dissim_exact.tsv"], "unexpected files written")
    rows = open(out + ".dissim_exact.tsv").read().splitlines()
    check(rows[0].split("\t") == de.FIELDS and len(rows) == 2, "table shape")
    check(rows[1].split("\t")[2] == "ok", "row status")

src = open(os.path.join(ROOT, "python", "dissim_exact.py"), encoding="utf-8").read()
check("scores.tsv" not in src, "the module must not name scores.tsv")


# 7. Bad parameters and edge cases are refused or handled, never run through.
for bad_alpha in (-0.1, 1.5, float("nan")):
    try:
        de.dissimilarity_exact({"P": ["a"]}, {"T": ["a"]}, {"a": 100}, bad_alpha)
    except ValueError:
        pass
    else:
        check(False, f"alpha {bad_alpha} must be refused")
try:
    de.dissimilarity_exact({"P": ["a"]}, {"T": ["a"]}, {"a": 100}, 0.5, 0)
except ValueError:
    pass
else:
    check(False, "max_calls 0 must be refused")
empty = de.dissimilarity_exact({}, {}, {}, 0.5)
check(empty["dissim"] == 0.0 and empty["search"] == "none" and empty["components"] == 0, empty)
one_side = de.dissimilarity_exact({"P": ["a", "b"]}, {}, {"a": 100, "b": 200}, 0.5)
check(one_side["dissim"] > 0 and one_side["search"] == "none", one_side)
identical = de.dissimilarity_exact({"P": ["a", "b"]}, {"T": ["b", "a"]}, {"a": 100, "b": 200}, 0.5)
check(identical["dissim"] == 0.0, identical)
# a capped exact search is an upper bound: it must not appear as a measured difference
cap_row = {"exact_dissimilarity": "0.5", "difference": "", "registered_search": "capped", "exact_search": "capped"}
sm = de.summarise([cap_row])
check(sm["exact_capped"] == 1 and sm["max_abs_difference"] == 0.0 and sm["registered_above_exact"] == 0 and sm["registered_below_exact"] == 0, sm)

if FAILS:
    print(f"{len(FAILS)} check(s) failed")
    sys.exit(1)
print("dissim_exact: OK")
