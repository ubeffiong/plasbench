#!/usr/bin/env python3
"""model_ablation.py: every arm is compared with the simplest baseline on the same labelled contigs, an informative layer adds value and an uninformative one does not, the worst genus is reported, and nothing is left behind."""
import json
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "model_ablation.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402
import model_ablation as ma  # noqa: E402

FAMS = {"mob_database": (0.92, 0.97), "database_homology": (0.85, 0.93), "marker_hmm": (0.88, 0.90), "kmer_ml": (0.75, 0.85), "graph_ml": (0.70, 0.80)}
GENERA = ["Escherichia coli", "Klebsiella pneumoniae", "Salmonella enterica", "Enterobacter cloacae"]
COLS = ["sample", "contig", "length", "depth_ratio_to_chromosome", "mob_rep_type", "n_families_plasmid", "n_families_eligible", "tier", "rule_id", "families_plasmid",
        "families_not_plasmid", "truth_label"]


def write(tmp, n_clusters, per, informative, seed):
    r = random.Random(seed)
    sheet, table = os.path.join(tmp, "s.tsv"), os.path.join(tmp, "c.tsv")
    with open(sheet, "w") as sf, open(table, "w") as cf:
        sf.write("sample_id\torganism\tbioproject\n")
        cf.write("\t".join(COLS) + "\n")
        for c in range(n_clusters):
            for s in range(2):
                sample = f"S{c}_{s}"
                sf.write(f"{sample}\t{GENERA[c % len(GENERA)]}\tPRJ{c}\n")
                for i in range(per):
                    y = 1 if r.random() < 0.3 else 0
                    plasmid, other = [], []
                    for f, (sens, spec) in FAMS.items():
                        if r.random() < 0.1:
                            continue
                        vote = (r.random() < sens if y else r.random() > spec) if informative else r.random() < 0.5
                        (plasmid if vote else other).append(f)
                    if not plasmid:
                        continue
                    k, m = len(plasmid), len(plasmid) + len(other)
                    tier = "1" if 2 * k > m and k >= 2 else ("2" if k >= 1 else "3") if informative else r.choice("123")
                    rep = "IncF" if ((r.random() < 0.6) if y else (r.random() < 0.05)) and informative else ("IncF" if (not informative and r.random() < 0.4) else "-")
                    cf.write("\t".join([sample, f"c{i}", str(int(r.uniform(1500, 150000))), f"{r.uniform(0.7, 5):.2f}", rep, str(k), str(m), tier, "R", ";".join(sorted(plasmid)),
                                        ";".join(sorted(other)), "PLASMID" if y else "CHROMOSOME"]) + "\n")
    return table, sheet


with tempfile.TemporaryDirectory() as tmp:
    gates = ct.load_gates()
    # below the gates: counts only
    d = os.path.join(tmp, "few")
    os.makedirs(d)
    table, sheet = write(d, 5, 40, True, "few")
    res = ma.run(table, sheet, os.path.join(d, "o"), resamples=20)
    assert not res["passes_gate"] and all(r["status"] == "too_few_clusters" and r.get("f1") is None for r in res["rows"])
    assert [r["arm"] for r in res["rows"]] == list(ma.ARMS)

    # informative evidence: at least the majority of families beats the naive rule, with an interval above zero
    d = os.path.join(tmp, "inf")
    os.makedirs(d)
    table, sheet = write(d, 24, 60, True, "inf")
    res = ma.run(table, sheet, os.path.join(d, "o"), resamples=100)
    by = {r["arm"]: r for r in res["rows"]}
    assert res["passes_gate"] and set(by) == set(ma.ARMS)
    assert by[by["tier1"]["baseline"]]["verdict"] == "baseline"
    assert sorted(r["verdict"] for r in res["rows"] if r["arm"] in ma.BASELINES) == ["baseline", "baseline"]
    assert by["family_majority"]["verdict"] == "adds_value" and by["family_majority"]["low"] > 0, by["family_majority"]
    # every verdict against the baseline is family-wise: the reason says so and how many comparisons it was adjusted for
    for arm_name, arm_row in by.items():
        if arm_row.get("verdict") in ("adds_value", "does_not_add_value"):
            assert "Bonferroni-adjusted interval" in arm_row["reason"] and "comparisons" in arm_row["reason"], arm_row
    for arm in ("family_majority", "tier1", "best_single_family", "latent_class"):
        assert by[arm]["f1"] is not None and 0 <= by[arm]["precision"] <= 1 and 0 <= by[arm]["recall"] <= 1
    # the worst genus is the minimum over the genera that passed the size gate, in the strata table
    for arm in ("family_majority", "tier1"):
        ok = [s["f1"] for s in res["strata"] if s["arm"] == arm and s["status"] == "ok"]
        assert abs(by[arm]["worst_genus_f1"] - min(ok)) < 1e-12 and by[arm]["worst_genus"] is not None
    # every verdict follows its interval
    for r in res["rows"]:
        if r["verdict"] == "adds_value":
            assert r["low"] > 0
        if r["verdict"] == "does_not_add_value":
            assert r["low"] is None or r["low"] <= 0
    # the layers run in a scratch folder: only this module's three files were written
    written = sorted(f for f in os.listdir(d) if f.startswith("o."))
    assert written == ["o.model_ablation.card.json", "o.model_ablation.tsv", "o.model_ablation_strata.tsv"], written
    card = json.load(open(os.path.join(d, "o.model_ablation.card.json")))
    assert card["status"] == "ok" and sum(card["strata"]["verdicts"].values()) == len(ma.ARMS)

    # uninformative evidence: nothing adds value, and that is reported, not tuned
    d = os.path.join(tmp, "uninf")
    os.makedirs(d)
    table, sheet = write(d, 24, 60, False, "uninf")
    res = ma.run(table, sheet, os.path.join(d, "o"), resamples=100)
    verdicts = {r["arm"]: r["verdict"] for r in res["rows"]}
    assert "adds_value" not in {v for a, v in verdicts.items() if a not in ma.BASELINES}, verdicts

    # determinism: hash seed varied
    outs = []
    for i, seed in enumerate(("0", "6")):
        prefix = os.path.join(tmp, f"d{i}")
        subprocess.run([sys.executable, SCRIPT, "--contigs", os.path.join(tmp, "inf", "c.tsv"), "--sample-sheet", os.path.join(tmp, "inf", "s.tsv"), "--out-prefix", prefix],
                       check=True, capture_output=True, env=dict(os.environ, PYTHONHASHSEED=seed))
        outs.append([open(prefix + f".{n}.tsv", "rb").read() for n in ("model_ablation", "model_ablation_strata")])
    assert outs[0] == outs[1]

print("model_ablation: all checks passed")
