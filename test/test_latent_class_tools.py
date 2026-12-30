#!/usr/bin/env python3
"""latent_class_tools.py: planted error rates are recovered, a duplicated family is flagged, the objective never decreases, and the model is withheld when it cannot be identified."""
import json
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "latent_class_tools.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402
import latent_class_tools as lc  # noqa: E402

TRUE = {"mob_database": (0.92, 0.97), "database_homology": (0.85, 0.93), "marker_hmm": (0.88, 0.90), "kmer_ml": (0.75, 0.85), "graph_ml": (0.70, 0.80)}
FAMS = sorted(TRUE)


def draw(n, rng, prevalence=0.3, copy_of=None, missing=0.1):
    votes, truth = [], []
    for _ in range(n):
        y = 1 if rng.random() < prevalence else 0
        v = {}
        for f in FAMS:
            if rng.random() < missing:
                continue
            sens, spec = TRUE[f]
            v[f] = int(rng.random() < sens) if y else int(rng.random() > spec)
        if copy_of and copy_of in v:
            v["copy"] = v[copy_of]
        if v:
            votes.append(v)
            truth.append(y)
    return votes, truth


rng = random.Random("planted")
votes, truth = draw(4000, rng)
model = lc.fit(votes, FAMS, trace_objective=True)
assert model["converged"] and model["iterations"] < lc.MAX_ITER
for f in FAMS:
    assert abs(model["sens"][f] - TRUE[f][0]) < 0.05 and abs(model["spec"][f] - TRUE[f][1]) < 0.05, (f, model["sens"][f], model["spec"][f])
assert abs(model["pi"] - 0.3) < 0.04
trace = model["trace"]
assert len(trace) == model["iterations"] and len(trace) > 3, "the objective must actually be traced"
assert all(b >= a - 1e-7 for a, b in zip(trace, trace[1:])), "the maximised objective must never decrease"
acc = sum((q >= 0.5) == bool(y) for q, y in zip(model["q"], truth)) / len(truth)
major = sum((1 if 2 * sum(v.values()) > len(v) else 0) == y for v, y in zip(votes, truth)) / len(truth)
assert acc >= major - 0.005, (acc, major)
# same data in a different order: the same answer (EM sums are order independent up to rounding)
order = list(range(len(votes)))
random.Random("o").shuffle(order)
again = lc.fit([votes[i] for i in order], FAMS)
assert all(abs(again["sens"][f] - model["sens"][f]) < 1e-9 for f in FAMS)
# classes are canonical: class 1 is the one the families call plasmid, never the reverse
assert sum(model["sens"][f] + model["spec"][f] - 1 for f in FAMS) > 0 and not model["swapped"]
flipped = lc.fit([{f: 1 - x for f, x in v.items()} for v in votes], FAMS)
assert sum(flipped["sens"][f] + flipped["spec"][f] - 1 for f in FAMS) > 0, "flipping every vote must still give the orientation where families beat chance"

# a family that copies another is caught by the residual test; independent families are not
dup_votes, _ = draw(4000, random.Random("dup"), copy_of="kmer_ml")
dup_fams = FAMS + ["copy"]
dep = lc.residual_dependence(dup_votes, lc.fit(dup_votes, dup_fams), dup_fams, 3.0)
copy_pair = [r for r in dep if {r["family_a"], r["family_b"]} == {"kmer_ml", "copy"}][0]
assert copy_pair["status"] == "dependent" and copy_pair["z"] > 3.0, copy_pair
clean = lc.residual_dependence(votes, model, FAMS, 3.0)
assert all(r["status"] == "ok" for r in clean), [r for r in clean if r["status"] != "ok"]

# --- the whole analysis on tables ---
COLS = ["sample", "contig", "length", "families_plasmid", "families_not_plasmid", "truth_label"]


def write_tables(tmp, n_clusters, per_sample, fams_used, seed="tables", copy=False):
    r = random.Random(seed)
    sheet = os.path.join(tmp, "samples.tsv")
    table = os.path.join(tmp, "contigs.tsv")
    with open(sheet, "w") as sf, open(table, "w") as cf:
        sf.write("sample_id\torganism\tbioproject\n")
        cf.write("\t".join(COLS) + "\n")
        for c in range(n_clusters):
            for s in range(2):
                sample = f"S{c}_{s}"
                sf.write(f"{sample}\tEscherichia coli\tPRJ{c}\n")
                for i in range(per_sample):
                    y = 1 if r.random() < 0.3 else 0
                    plasmid, other = [], []
                    for f in fams_used:
                        if r.random() < 0.1:
                            continue
                        sens, spec = TRUE[f]
                        (plasmid if (r.random() < sens if y else r.random() > spec) else other).append(f)
                    if not plasmid:
                        continue          # the real table only holds contigs somebody called plasmid
                    length = int(r.uniform(1200, 150000))
                    cf.write("\t".join([sample, f"c{i}", str(length), ";".join(sorted(plasmid)), ";".join(sorted(other)), "PLASMID" if y else "CHROMOSOME"]) + "\n")
    return table, sheet


with tempfile.TemporaryDirectory() as tmp:
    small = os.path.join(tmp, "small")
    os.makedirs(small)
    table, sheet = write_tables(small, 5, 60, FAMS)
    res = lc.run(table, sheet, os.path.join(small, "b"), boot=5)
    assert res["status"] == "too_few_clusters" and all(r.get("sensitivity") is None for r in res["tools"]), res["status"]

    two = os.path.join(tmp, "two")
    os.makedirs(two)
    table, sheet = write_tables(two, 30, 60, FAMS[:2])
    res = lc.run(table, sheet, os.path.join(two, "b"), boot=5)
    assert res["status"] == "underdetermined" and "needs 3" in res["reason"], res["reason"]

    big = os.path.join(tmp, "big")
    os.makedirs(big)
    table, sheet = write_tables(big, 30, 60, FAMS)
    out = os.path.join(big, "b")
    res = lc.run(table, sheet, out, boot=8)
    assert res["status"] == "ok" and res["info"]["converged"] and res["info"]["trace_monotone"] is True
    pooled = [r for r in res["tools"] if r["stratum"] == "all"]
    assert len(pooled) == 5 and all(r["ba_low"] <= r["balanced_accuracy"] <= r["ba_high"] for r in pooled if r["ba_low"] is not None)
    assert all(r["scope"].startswith("contigs that at least one tool called plasmid") for r in res["tools"])
    # the estimate must track the truth across families before it may sit beside a tool
    val = res["validation"]
    assert val["spearman_estimated_vs_true_balanced_accuracy"] is not None and val["spearman_estimated_vs_true_balanced_accuracy"] >= 0.7, val
    assert val["posterior_accuracy"] >= val["family_majority_accuracy"] - 0.02, val
    assert {r["status"] for r in res["contigs"]} <= {"ok", "ambiguous"}
    assert all(0.0 < r["p_plasmid"] < 1.0 for r in res["contigs"])
    card = json.load(open(out + ".latent_class.card.json"))
    assert card["status"] == "ok" and card["converged"] is True and card["work"]["objective_non_decreasing"] is True
    assert set(card["strata"]["families"]) == set(FAMS)

    # a gate from the file decides, not a constant
    tight = dict(ct.load_gates(), latent_min_families=9.0)
    assert lc.run(table, sheet, os.path.join(big, "t"), gates=tight, boot=2)["status"] == "underdetermined"

    # determinism: hash seed varied, input rows reversed
    outs = []
    for i, seed in enumerate(("0", "5")):
        prefix = os.path.join(big, f"d{i}")
        subprocess.run([sys.executable, SCRIPT, "--contigs", table, "--sample-sheet", sheet, "--out-prefix", prefix, "--bootstrap", "4"], check=True, capture_output=True, env=dict(os.environ, PYTHONHASHSEED=seed))
        outs.append([open(prefix + f".latent_class_{n}.tsv", "rb").read() for n in ("tools", "contigs", "pairs")])
    assert outs[0] == outs[1], "output must not depend on PYTHONHASHSEED"
    lines = open(table).read().splitlines()
    rev = os.path.join(big, "rev.tsv")
    open(rev, "w").write("\n".join([lines[0]] + lines[1:][::-1]) + "\n")
    lc.run(rev, sheet, os.path.join(big, "r"), boot=4)
    assert open(os.path.join(big, "r.latent_class_contigs.tsv"), "rb").read() == outs[0][1], "row order must not change the posteriors"


# --- contigs with fewer than three voters cannot identify anyone's error: they must not inflate the estimates ---
rng2 = random.Random("lone-voters")
base_votes, _ = draw(3000, rng2, missing=0.0)
lone = [{rng2.choice(FAMS): 1} for _ in range(6000)] + [{rng2.choice(FAMS): 0} for _ in range(6000)]      # one voter each, half of them "plasmid"
clean = lc.fit(base_votes, FAMS)
mixed = lc.fit(base_votes + lone, FAMS)
for f in FAMS:
    assert abs(mixed["sens"][f] - clean["sens"][f]) < 1e-9 and abs(mixed["spec"][f] - clean["spec"][f]) < 1e-9, (f, clean["sens"][f], mixed["sens"][f])
assert mixed["identifying"] == len(base_votes) and len(mixed["q"]) == len(base_votes) + len(lone)      # but every contig still gets a posterior
two = lc.fit(base_votes + [{FAMS[0]: 1, FAMS[1]: 1}] * 500, FAMS)
assert abs(two["sens"][FAMS[0]] - clean["sens"][FAMS[0]]) < 1e-9, "two voters do not identify either"

# --- families that never disagree cannot be told apart from the truth: withheld, not rated 0.97 ---
with tempfile.TemporaryDirectory() as tmp2:
    sheet2 = os.path.join(tmp2, "sheet.tsv")
    with open(sheet2, "w") as f:
        f.write("sample\tbioproject\torganism\n")
        for i in range(30):
            f.write(f"S{i}\tP{i}\tEscherichia coli\n")
    table2 = os.path.join(tmp2, "contigs.tsv")
    with open(table2, "w") as f:
        f.write("\t".join(COLS) + "\n")
        for i in range(30):
            for j in range(10):
                call = "plasmid" if j % 2 else "chromosome"
                fam_p, fam_n = (";".join(FAMS[:3]), "") if j % 2 else ("", ";".join(FAMS[:3]))
                f.write(f"S{i}\tc{j}\t{1000 + j}\t{fam_p}\t{fam_n}\t\n")
    res_agree = lc.run(table2, sheet2, os.path.join(tmp2, "o"), boot=2)
    assert res_agree["status"] == "underdetermined" and "never disagree" in res_agree["reason"], res_agree["status"] + res_agree["reason"]
    assert all(t["status"] == "underdetermined" for t in res_agree["tools"])
    # and too few contigs with 3+ voters
    with open(table2, "w") as f:
        f.write("\t".join(COLS) + "\n")
        for i in range(30):
            if i < 10:
                f.write(f"S{i}\tc0\t1000\t{FAMS[0]}\t{FAMS[1]};{FAMS[2]}\t\n")       # 10 contigs with three voters
            else:
                f.write(f"S{i}\tc0\t1000\t{FAMS[i % 3]}\t\t\n")                      # 20 with one: they do not count
    few3 = lc.run(table2, sheet2, os.path.join(tmp2, "p"), boot=2)
    assert few3["status"] == "underdetermined", few3["status"]      # (here the families also fall under the vote gate; either reason withholds the model)

print("latent_class_tools: all checks passed")
