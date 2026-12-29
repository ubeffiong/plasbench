#!/usr/bin/env python3
"""difficulty_model.py: when recovery really falls with length the model predicts it on held-out samples and is advisory; when recovery is random it is withheld."""
import csv
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "difficulty_model.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import difficulty_model as dm  # noqa: E402

rng = random.Random(21)
rnd = lambda n: "".join(rng.choice("ACGT") for _ in range(n))  # noqa: E731
assert dm.auc([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]) == 1.0 and dm.auc([0.5, 0.5], [1, 0]) == 0.5 and dm.auc([0.1], [1]) is None
assert dm.repeat_density("ACGT" * 50) > 0.9 and dm.repeat_density(rnd(500)) < 0.2

records, easy, noise = {}, {}, {}
for s in range(12):
    for p in range(4):
        length = rng.choice([1500, 2500, 6000, 9000])
        name = f"s{s}/p{p}"
        records[name] = rnd(length)
        easy[name] = 1 if length <= 2500 else 0               # short plasmids are recovered, long ones are not
        noise[name] = rng.randint(0, 1)
feats = dm.features(records)
rows, prow = dm.analyse(feats, {"length_driven": easy, "random": noise})
r = {x["tool"]: x for x in rows}
assert float(r["length_driven"]["cv_auc"]) > 0.9 and r["length_driven"]["status"] == "advisory" and float(r["length_driven"]["coef_log_length"]) < 0
assert r["random"]["status"] == "withheld" and float(r["random"]["cv_auc"]) < 0.65
assert all(0 <= float(p["predicted"]) <= 1 for p in prow) and len(prow) == 96
# too few plasmids: withheld whatever the AUC
few = {k: easy[k] for k in list(easy)[:10]}
assert dm.analyse(feats, {"t": few})[0][0]["status"] == "withheld"
# a single outcome class has no AUC
assert dm.analyse(feats, {"t": {k: 1 for k in easy}})[0][0]["cv_auc"] == "" and dm.analyse(feats, {"t": {k: 1 for k in easy}})[0][0]["status"] == "withheld"

with tempfile.TemporaryDirectory() as tmp:
    fa = os.path.join(tmp, "p.fa"); open(fa, "w").write("".join(f">{n}\n{s}\n" for n, s in records.items()))
    for name, v in easy.items():
        sample, rep = name.split("/")
        d = os.path.join(tmp, "res", sample); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "t.per_plasmid.tsv"), "a") as f:
            if os.path.getsize(os.path.join(d, "t.per_plasmid.tsv")) == 0:
                f.write("sample\ttool\tanalysis_track\tsequence_id\tlength\tcovered_bp\tcompleteness\trecovered\n")
            f.write(f"{sample}\tt\tshort_read\t{rep}\t1000\t0\t{float(v)}\t{v}\n")
    out, pout = os.path.join(tmp, "o.tsv"), os.path.join(tmp, "p.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--plasmids", fa, "--results-dir", os.path.join(tmp, "res"), "--out", out, "--plasmids-out", pout], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert next(csv.DictReader(open(out), delimiter="\t"))["status"] == "advisory"
    assert subprocess.run([sys.executable, SCRIPT, "--plasmids", os.path.join(tmp, "none.fa"), "--results-dir", tmp, "--out", out, "--plasmids-out", pout], capture_output=True).returncode == 2
print("test_difficulty_model: ok")
