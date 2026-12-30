#!/usr/bin/env python3
"""truth_uncertainty.py: a clean ledger collapses to the point score; one mislabelled replicon widens the interval and lowers rank stability; unreviewed replicons are kept."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "truth_uncertainty.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import truth_uncertainty as tu  # noqa: E402


def led(sample, rep, tier="confident", status="plasmid"):
    return {"sample_id": sample, "replicon_id": rep, "tier": tier, "plasmid_status": status}


def rec(good, bad):
    """tool recovery: replicons in `good` recovered, `bad` not"""
    return {(s, r): 1 for s, r in good} | {(s, r): 0 for s, r in bad}


reps = [("s1", f"p{i}") for i in range(6)]
# strong recovers all six; weak recovers p0-p3 and misses p4, p5. p5 is contested.
recovery = {"strong": rec(reps, []), "weak": rec(reps[:4], reps[4:])}
clean = [led(*r) for r in reps]
rows, pairs = tu.analyse(recovery, clean, [])
r = {x["tool"]: x for x in rows}
assert r["strong"]["point"] == r["strong"]["low"] == r["strong"]["high"] == "1.0000" and r["strong"]["spread"] == "0.0000" and r["strong"]["status"] == "no_uncertain_replicons"
assert pairs[0]["share_a_above"] == "1.0000" and pairs[0]["tool_a"] == "strong"

contested = [led(*r) for r in reps[:5]] + [led("s1", "p5", tier="review", status="plasmid")]
var = [{"sample_id": "s1", "replicon_id": "p5", "tier": "review", "alternatives": "plasmid,chromosome"}]
rows, pairs = tu.analyse(recovery, contested, var)
r = {x["tool"]: x for x in rows}
assert r["weak"]["uncertain"] == 1 and r["weak"]["readings"] == 2 and r["weak"]["confident"] == 5
assert float(r["weak"]["low"]) < float(r["weak"]["high"]) and r["weak"]["status"] == "exploratory"
assert float(r["weak"]["core"]) == 4 / 5 and float(r["weak"]["outside"]) == 0.0 and float(r["weak"]["inside"]) == 4 / 5
assert abs(float(r["weak"]["point"]) - 4 / 6) < 1e-4                                # the ledger's primary reading keeps p5 as a plasmid
# a contested replicon that flips the order: strong misses p5, weak recovers it
flip = {"strong": rec(reps[:5], reps[5:]), "weak": rec(reps[:4] + reps[5:], reps[4:5])}
rows, pairs = tu.analyse(flip, [led(*r_) for r_ in reps[:4]] + [led("s1", "p4", "review"), led("s1", "p5", "review")],
                         [{"sample_id": "s1", "replicon_id": k, "tier": "review", "alternatives": "plasmid,chromosome"} for k in ("p4", "p5")])
p = pairs[0]
assert 0 < float(p["share_a_above"]) < 1 and int(p["a_above"]) + int(p["b_above"]) + int(p["tied"]) == int(p["readings"]) == 4
# a replicon with no ledger row is kept as a plasmid and counted
rows, _ = tu.analyse({"t": rec(reps, [])}, clean[:-1], [])
assert rows[0]["unreviewed"] == 1 and rows[0]["replicons"] == 6
# many uncertain replicons are sampled, not enumerated, and the result is seeded
many = [(f"s{i}", "p") for i in range(20)]
rec_many = {"a": rec(many[:10], many[10:]), "b": rec(many[:15], many[15:])}
unc = [led(s, rp, "review") for s, rp in many]
vv = [{"sample_id": s, "replicon_id": rp, "tier": "review", "alternatives": "plasmid,absent"} for s, rp in many]
r1, _ = tu.analyse(rec_many, unc, vv, samples=200)
r2, _ = tu.analyse(rec_many, unc, vv, samples=200)
assert r1 == r2 and r1[0]["readings"] > 0 and r1[0]["uncertain"] == 20

with tempfile.TemporaryDirectory() as tmp:
    for tool, recd in recovery.items():
        os.makedirs(os.path.join(tmp, "res", "s1"), exist_ok=True)
        with open(os.path.join(tmp, "res", "s1", f"{tool}.per_plasmid.tsv"), "w") as f:
            f.write("sample\ttool\tanalysis_track\tsequence_id\tlength\tcovered_bp\tcompleteness\trecovered\n")
            for (s, rp), v in recd.items():
                f.write(f"{s}\t{tool}\tshort_read\t{rp}\t1000\t{1000 * v}\t{float(v)}\t{v}\n")
    with open(os.path.join(tmp, "l.tsv"), "w") as f:
        f.write("sample_id\treplicon_id\ttier\tplasmid_status\n" + "".join(f"{x['sample_id']}\t{x['replicon_id']}\t{x['tier']}\t{x['plasmid_status']}\n" for x in contested))
    with open(os.path.join(tmp, "v.tsv"), "w") as f:
        f.write("sample_id\treplicon_id\ttier\talternatives\ns1\tp5\treview\tplasmid,chromosome\n")
    out, pout = os.path.join(tmp, "o.tsv"), os.path.join(tmp, "p.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--results-dir", os.path.join(tmp, "res"), "--ledger-table", os.path.join(tmp, "l.tsv"), "--variants", os.path.join(tmp, "v.tsv"), "--out", out, "--pairs-out", pout], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert {x["tool"] for x in csv.DictReader(open(out), delimiter="\t")} == {"strong", "weak"}
    assert subprocess.run([sys.executable, SCRIPT, "--results-dir", os.path.join(tmp, "none"), "--ledger-table", out, "--variants", out, "--out", out, "--pairs-out", pout], capture_output=True).returncode == 2

# repeat placement and truth incompleteness: blank without evidence, computed from alignments with it
with tempfile.TemporaryDirectory() as tmp:
    sdir = os.path.join(tmp, "s1")
    os.makedirs(sdir)

    def put(name, text):
        with open(os.path.join(sdir, name), "w") as handle:
            handle.write(text)
    put("truth.tsv", "sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t9000\np\tPLASMID\t1000\n")
    put("t.per_plasmid.tsv", "sample\ttool\tsequence_id\tlength\tcovered_bp\trecovered\ns1\tt\tp\t1000\t800\t0\n")
    paf = "a\t800\t0\t800\t+\tp\t1000\t0\t800\t800\t800\t60\nb\t200\t0\t200\t+\tchr\t9000\t0\t200\t200\t200\t60\n"
    put("t.pred_vs_ref.paf", paf)
    primary = {("s1", "p")}
    bare = tu.extra_readings(tmp, [], [], primary, 0.9)["t"]
    assert bare["repeat_share"] == "" and bare["extra_bp"] == 200 and bare["extra_supported_share"] == "", bare
    groups = [{"isolate_id": "s1", "group_id": "g", "reference_replicon_id": "chr", "start": "0", "end": "200"},
              {"isolate_id": "s1", "group_id": "g", "reference_replicon_id": "p", "start": "800", "end": "1000"}]
    evidence = [{"sample_id": "s1", "sequence_id": "chr", "evidence_status": "confirmed"}]
    full = tu.extra_readings(tmp, groups, evidence, primary, 0.9)["t"]
    assert full["repeat_share"] == "1.0000" and full["repeat_credited"] == 1, full      # the copy placed on the chromosome is credited
    assert full["extra_supported_share"] == "1.0000", full
    put("u.pred_vs_ref.paf", "a\t800\t0\t800\t+\tp\t1000\t0\t800\t800\t800\t60\n")
    clean = tu.extra_readings(tmp, [], [], primary, 0.9)["u"]
    assert clean["extra_bp"] == 0, clean                                              # measured as none, not blank
print("test_truth_uncertainty: ok")
