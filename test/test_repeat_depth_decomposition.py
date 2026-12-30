#!/usr/bin/env python3
"""repeat_depth_decomposition.py: planted copy numbers are among the alternatives or the repeat is flagged, equal-depth molecules are underdetermined, an impossible depth is infeasible, the work limit is counted, and the result does not depend on order."""
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "repeat_depth_decomposition.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402
import repeat_depth_decomposition as rd  # noqa: E402

G = ct.load_gates()

# --- a clean case: two plasmids and the chromosome, one copy each ---
res = rd.solve(90.0, [("chromosome", 40.0), ("pA", 20.0), ("pB", 30.0)], G)
assert res["status"] in ("ok", "underdetermined") and res["solutions"]
vecs = {s["vec"] for s in res["solutions"]}
assert (1, 1, 1) in vecs, vecs          # names sort to chromosome, pA, pB
assert res["names"] == ["chromosome", "pA", "pB"]
rep = [s for s in res["solutions"] if s["representative"]]
assert len(rep) == 1
assert abs(sum(s["rel"] for s in res["solutions"]) - 1.0) < 1e-9

# --- molecules of equal depth cannot be told apart: underdetermined, never a single confident answer ---
tie = rd.solve(25.0, [("pA", 25.0), ("pB", 25.0)], G)
assert tie["status"] == "underdetermined"
assert {s["vec"] for s in tie["solutions"]} >= {(1, 0), (0, 1)}
assert abs(sorted(s["rel"] for s in tie["solutions"])[-1] - sorted(s["rel"] for s in tie["solutions"])[-2]) < 1e-9 or len(tie["solutions"]) >= 2

# --- an impossible depth: nothing within hard z, status says how far off ---
bad = rd.solve(3.3, [("pA", 10.0), ("pB", 20.0)], G)
assert bad["status"] == "infeasible" and not bad["solutions"] and bad["nearest"] is not None and bad["nearest"][0] > G["repeat_hard_z"]

# --- Huber slack: a noisy depth (12 percent high) still gives the right assignment, not infeasible ---
noisy = rd.solve(100.0 * 1.12, [("pA", 100.0), ("pB", 33.0)], G)
assert noisy["solutions"] and (1, 0) in {s["vec"] for s in noisy["solutions"]}

# --- the work limit is counted, reported, and never wall-clock ---
tiny = dict(G, repeat_work_limit=5.0)
limited = rd.solve(90.0, [("chromosome", 40.0), ("pA", 20.0), ("pB", 30.0)], tiny)
assert limited["status"] == "work_limit_reached" and limited["nodes"] == 6 and limited["stopped"]
assert rd.solve(90.0, [("chromosome", 40.0), ("pA", 20.0), ("pB", 30.0)], G)["nodes"] == rd.solve(90.0, [("pB", 30.0), ("chromosome", 40.0), ("pA", 20.0)], G)["nodes"]

# --- order independence of the answer ---
a = rd.solve(90.0, [("chromosome", 40.0), ("pA", 20.0), ("pB", 30.0)], G)
b = rd.solve(90.0, [("pB", 30.0), ("pA", 20.0), ("chromosome", 40.0)], G)
assert a["solutions"] == b["solutions"] and a["names"] == b["names"]

# --- a planted panel: correct, or flagged underdetermined, at least repeat_min_correct_or_flagged of the time ---
rng = random.Random("panel")
correct = flagged = wrong_identifiable = infeasible = n = 0
for _ in range(300):
    mols = [("chromosome", 40.0)] + [(f"p{i}", round(40.0 * rng.choice([0.4, 0.7, 1.3, 2.1, 3.4, 5.5, 8.0]) * rng.uniform(0.95, 1.05), 3)) for i in range(3)]
    truth = {m: rng.choice([0, 0, 1, 1, 2]) for m, _ in mols}
    if not any(truth.values()):
        continue
    depth = sum(truth[m] * d for m, d in mols) * (1 + rng.gauss(0, 0.05))
    res = rd.solve(depth, mols, G)
    n += 1
    if res["status"] == "infeasible":
        infeasible += 1
        continue
    names = res["names"]
    tvec = tuple(truth[m] for m in names)
    inside = tvec in {s["vec"] for s in res["solutions"]}
    if res["status"] == "underdetermined" and inside:
        flagged += 1
    elif inside:
        correct += 1
    elif res["status"] == "ok":
        wrong_identifiable += 1
assert n > 150
share = (correct + flagged) / n
assert share >= G["repeat_min_correct_or_flagged"], (share, correct, flagged, wrong_identifiable, infeasible, n)
assert wrong_identifiable / n <= 0.03, (wrong_identifiable, n)      # a unique answer that is wrong is the failure the flags exist to prevent

# --- the tables ---
with tempfile.TemporaryDirectory() as tmp:
    rep_t, mol_t = os.path.join(tmp, "r.tsv"), os.path.join(tmp, "m.tsv")
    open(rep_t, "w").write("sample\ttool\trepeat\tdepth\tassigned\n"
                           "S1\tT1\tIS26a\t90\tchromosome;pA;pB\n"
                           "S1\tT1\tIS26b\t50\tpA\n"
                           "S1\tT1\tIS26c\t3.3\tpA\n"
                           "S1\tT1\tnomol\t10\tpA\n"
                           "S2\tT1\tIS26d\t45\t\n")
    open(mol_t, "w").write("sample\ttool\tmolecule\tdepth\n"
                           "S1\tT1\tchromosome\t40\nS1\tT1\tpA\t20\nS1\tT1\tpB\t30\n"
                           "S2\tT1\tpX\t45\nS2\tT1\tpY\t45\n")
    prefix = os.path.join(tmp, "out")
    outs = []
    for seed in ("0", "9"):
        subprocess.run([sys.executable, SCRIPT, "--repeats", rep_t, "--molecules", mol_t, "--out-prefix", prefix + seed], check=True, capture_output=True, env=dict(os.environ, PYTHONHASHSEED=seed))
        outs.append([open(prefix + seed + f".{n}.tsv", "rb").read() for n in ("repeat_multiplicity", "repeat_alternatives")])
    assert outs[0] == outs[1], "output must not depend on PYTHONHASHSEED"
    repeats, mols = rd.read_generic(rep_t, mol_t)
    result = rd.run(repeats, mols, prefix)
    by = {r["repeat"]: r for r in result["multiplicity"]}
    assert by["IS26a"]["tool_assignment_status"] == "consistent", by["IS26a"]
    assert by["IS26b"]["tool_assignment_status"] == "inconsistent", by["IS26b"]    # depth 50 is not one copy on pA (20)
    assert by["IS26c"]["status"] == "infeasible" and "nearest" in by["IS26c"]["reason"]
    assert by["IS26d"]["status"] == "underdetermined" and by["IS26d"]["alternatives"] >= 2
    assert by["IS26a"]["subtraction_agrees"] in ("yes", "no")
    assert all(r["rank"] <= rd.TOP_K for r in result["alternatives"])
    import json
    card = json.load(open(prefix + ".repeat_multiplicity.card.json"))
    assert card["strata"]["status_counts"]["infeasible"] == 2 and card["work"]["repeats"] == 5

    # --- the consensus adapter: a contig a tool put in two bins is a repeat, the chromosome is a molecule ---
    cc, bb = os.path.join(tmp, "c.tsv"), os.path.join(tmp, "b.tsv")
    open(cc, "w").write("sample\tcontig\tdepth\tdepth_ratio_to_chromosome\tbins\n"
                        "S1\tchr1\t40\t1\t\nS1\tIS\t50\t1.25\ttoolX:1;toolX:2\nS1\tIS2\t90\t2.25\ttoolX:1;toolX:2\nS1\tu1\t20\t0.5\ttoolX:1\nS1\tu2\t30\t0.75\ttoolX:2\n")
    open(bb, "w").write("sample\ttool\tbin\tmean_depth\nS1\ttoolX\t1\t20\nS1\ttoolX\t2\t30\n")
    reps, ms = rd.read_consensus(cc, bb)
    assert [(r["repeat"], r["assigned"]) for r in reps] == [("IS", "bin1;bin2"), ("IS2", "bin1;bin2")], reps
    assert sorted(m for m, _ in ms[("S1", "toolX")]) == ["bin1", "bin2", "chromosome"]
    res2 = rd.run(reps, ms, os.path.join(tmp, "cons"))
    st = {r["repeat"]: r["tool_assignment_status"] for r in res2["multiplicity"]}
    assert st == {"IS": "consistent", "IS2": "inconsistent"}, st      # depth 90 needs a chromosome copy the tool did not place


# --- an incomplete molecule set must not give a confident answer: a molecule left out could own the copies ---
nan, inf = float("nan"), float("inf")
rep1 = [{"sample": "S", "tool": "t", "repeat": "IS", "depth": 90.0, "assigned": ""}]
base = [("chromosome", 40.0), ("pA", 20.0), ("pB", 30.0)]
ok_rows, _ = rd.run_rows(rep1, {("S", "t"): base}, G)
assert ok_rows[0]["status"] in ("ok", "underdetermined")
for bad in (None, nan, inf, 0.0, -5.0):
    rows, _ = rd.run_rows(rep1, {("S", "t"): base + [("pC", bad)]}, G)
    assert rows[0]["status"] == "withheld" and "without a usable depth" in rows[0]["reason"], (bad, rows[0])
rows, _ = rd.run_rows(rep1, {("S", "t"): base + [("pA", 21.0)]}, G)
assert rows[0]["status"] == "withheld" and "share a name" in rows[0]["reason"], rows[0]
for bad_depth in (nan, inf, 0.0, -1.0, None):
    rows, _ = rd.run_rows([{**rep1[0], "depth": bad_depth}], {("S", "t"): base}, G)
    assert rows[0]["status"] == "withheld", (bad_depth, rows[0])
# a consensus isolate with no chromosome depth keeps the chromosome as a molecule with no depth, so its repeats are withheld rather than loaded onto the plasmids
with tempfile.TemporaryDirectory() as tmp3:
    contigs = os.path.join(tmp3, "c.tsv")
    bins = os.path.join(tmp3, "b.tsv")
    with open(contigs, "w") as f:
        f.write("sample\tcontig\tdepth\tdepth_ratio_to_chromosome\tbins\n")
        f.write("S\tIS\t90\t\tt:1;t:2\n")
    with open(bins, "w") as f:
        f.write("sample\ttool\tbin\tmean_depth\n")
        f.write("S\tt\t1\t20\nS\tt\t2\t30\n")
    reps3, mols3 = rd.read_consensus(contigs, bins)
    rows3, _ = rd.run_rows(reps3, mols3, G)
    assert rows3 and all(r["status"] == "withheld" for r in rows3), rows3

print("repeat_depth_decomposition: all checks passed")
