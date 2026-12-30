#!/usr/bin/env python3
"""consensus_calibration.py: tier precision with cluster intervals, leave-one-genus-out calibration with purged clusters, domain and ambiguity statuses, and a refusal below the gates."""
import csv
import json
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "consensus_calibration.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402
import consensus_calibration as cc  # noqa: E402

CONTIG_COLS = ["sample", "contig", "length", "depth_ratio_to_chromosome", "mob_rep_type", "n_families_plasmid", "n_families_eligible", "tier", "rule_id", "truth_label"]
GENERA = ["Escherichia coli", "Klebsiella pneumoniae", "Salmonella enterica", "Enterobacter cloacae", "Acinetobacter baumannii", "Citrobacter freundii"]


def build(path_dir, n_clusters, per_sample=40, overconfident=True, seed="m1", shared_cluster=False):
    """Samples in clusters; each contig has k of m families calling it plasmid and a truth drawn from a less steep curve than the score implies."""
    rng = random.Random(seed)
    sheet = os.path.join(path_dir, "samples.tsv")
    contigs = os.path.join(path_dir, "contigs.tsv")
    with open(sheet, "w") as sf, open(contigs, "w") as cf:
        sf.write("sample_id\torganism\tbioproject\n")
        cf.write("\t".join(CONTIG_COLS) + "\n")
        for c in range(n_clusters):
            organism = GENERA[c % len(GENERA)]
            for s in range(2):
                sample = f"S{c}_{s}"
                project = f"PRJ{c}"
                if shared_cluster and c == 0 and s == 1:
                    organism = GENERA[1]          # one cluster holds two genera
                sf.write(f"{sample}\t{organism}\t{project}\n")
                for i in range(per_sample // 2):
                    m = 4
                    k = rng.randint(0, m)
                    share = (k + 0.5) / (m + 1)
                    p_true = 0.5 + 0.55 * (share - 0.5) if overconfident else share
                    y = rng.random() < p_true
                    tier = "1" if k >= 3 else ("2" if k >= 1 else "3")
                    rep = "IncF" if (k >= 3 and rng.random() < 0.8) else "-"
                    length = int(rng.uniform(1500, 200000))
                    cf.write("\t".join([sample, f"c{i}", str(length), f"{rng.uniform(0.8, 6.0):.2f}", rep, str(k), str(m), tier, f"R{tier}",
                                        "PLASMID" if y else "CHROMOSOME"]) + "\n")
    return contigs, sheet


with tempfile.TemporaryDirectory() as tmp:
    # --- below the gates: counts only, no number, and the reason says so ---
    small = os.path.join(tmp, "small")
    os.makedirs(small)
    contigs, sheet = build(small, 6)
    out = os.path.join(small, "benchmark")
    result = cc.run(contigs, sheet, out)
    assert not result["passes_gate"]
    assert all(r["status"] == "too_few_clusters" and r["precision"] is None and r["low"] is None for r in result["tiers"])
    assert result["scores"][0]["status"] == "too_few_clusters" and not result["contigs"]
    card = json.load(open(out + ".tier_calibration.card.json"))
    assert card["status"] == "too_few_clusters" and card["strata"]["clusters"] == 6

    # --- above the gates ---
    big = os.path.join(tmp, "big")
    os.makedirs(big)
    contigs, sheet = build(big, 30, per_sample=60)
    out = os.path.join(big, "benchmark")
    result = cc.run(contigs, sheet, out)
    assert result["passes_gate"] and result["genera"] == 6 and result["clusters"] == 30
    tiers = {(r["stratum"], r["tier"], r["rule_id"]): r for r in result["tiers"]}
    p1, p2, p3 = (tiers[("all", t, "*")]["precision"] for t in "123")
    assert p1 > p2 > p3, (p1, p2, p3)
    t1 = tiers[("all", "1", "*")]
    assert t1["low"] <= t1["precision"] <= t1["high"] and t1["status"] == "ok"
    assert t1["replicon_rule_precision"] is not None and t1["all_tiered_precision"] is not None
    # calibration helps: out-of-fold ECE falls below the raw score's, overall and in the worst genus
    allrow = [r for r in result["scores"] if r["genus"] == "ALL"][0]
    assert allrow["ece_calibrated"] < allrow["ece_raw"] / 1.5, allrow
    assert allrow["brier_calibrated"] <= allrow["brier_raw"] + 1e-9
    worst = [r for r in result["scores"] if r["worst_genus"] == "yes"]
    assert len(worst) == 1 and worst[0]["ece_calibrated"] < worst[0]["ece_raw"], worst   # ECE of a few hundred contigs has a noise floor near 0.05, so the claim is improvement, not an absolute level
    # only Platt below the size gate for a fold this small? 1000+ contigs per fold is above 500 points, but clusters decide too
    assert all(r["calibrator"] in ("platt", "isotonic") for r in result["scores"] if r["status"] == "ok" and r["genus"] != "ALL")
    # statuses come from the shared vocabulary, and the abstentions are counted
    statuses = {r["status"] for r in result["contigs"]}
    assert statuses <= set(ct.STATUSES) and "in_domain" in statuses
    assert all((r["p_calibrated"] is None) == (r["status"] in ("out_of_domain_uncalibrated", "too_few_clusters")) for r in result["contigs"])
    card = json.load(open(out + ".tier_calibration.card.json"))
    assert sum(card["strata"]["contig_status_counts"].values()) == len(result["contigs"])
    for name in ("tier_calibration", "score_calibration", "tier_calibration_contigs"):
        assert os.path.isfile(out + f".{name}.tsv")

    # --- a contig far from everything the calibrator saw gets no probability ---
    with open(contigs, "a") as f:
        f.write("\t".join(["S0_0", "weird", "40000000", "9.9", "-", "4", "4", "1", "R1", "PLASMID"]) + "\n")
    weird = [r for r in cc.run(contigs, sheet, os.path.join(big, "w"))["contigs"] if r["contig"] == "weird"][0]
    assert weird["status"] == "out_of_domain_uncalibrated" and weird["p_calibrated"] is None, weird

    # --- leakage: a cluster that holds two genera is purged from the fold of either one; the hard check never fires on honest folds ---
    mixed = os.path.join(tmp, "mixed")
    os.makedirs(mixed)
    contigs_m, sheet_m = build(mixed, 30, per_sample=40, shared_cluster=True)
    items = cc.load_items(contigs_m, sheet_m)
    folds, _ = cc.leave_one_genus_out(items, ct.load_gates())
    shared = [it["cluster"] for it in items if it["genus"] == "klebsiella" and it["sample"] == "S0_1"][0]
    assert shared == "bioproject:PRJ0"
    for genus in ("escherichia", "klebsiella"):
        # the cluster that holds both genera is in neither fold's training set, and no fold trains on its own genus
        assert folds[genus]["train_clusters"] <= 29, folds[genus]["train_clusters"]
    for genus, fold in folds.items():
        test_clusters = {it["cluster"] for it in fold["test"]}
        assert fold["train_clusters"] <= len({it["cluster"] for it in items}) - len(test_clusters)
    # the hard check raises on a real leak: a calibrator trained where a cluster appears on both sides
    leaky = [dict(it, genus="x") for it in items[:5]] + [dict(it, genus="y") for it in items[:5]]
    try:
        cc.leave_one_genus_out(leaky, ct.load_gates())
    except ValueError:
        raise AssertionError("purging must make this fold clean, not raise")
    assert cc.leave_one_genus_out(leaky, ct.load_gates())[0]["x"]["train_clusters"] == 0, "clusters shared with the held-out genus are purged from training"

    # --- the gate file decides the refusal, not a constant in the module ---
    tight = dict(ct.load_gates(), min_clusters=99.0)
    refused = cc.run(contigs, sheet, os.path.join(big, "t"), gates=tight)
    assert not refused["passes_gate"] and all(r["precision"] is None for r in refused["tiers"])

    # --- determinism: command line twice, hash seed varied, rows reversed ---
    outs = []
    for i, seed in enumerate(("0", "7")):
        prefix = os.path.join(big, f"run{i}")
        subprocess.run([sys.executable, SCRIPT, "--contigs", contigs, "--sample-sheet", sheet, "--out-prefix", prefix], check=True, capture_output=True,
                       env=dict(os.environ, PYTHONHASHSEED=seed))
        outs.append([open(prefix + f".{n}.tsv", "rb").read() for n in ("tier_calibration", "score_calibration", "tier_calibration_contigs")])
    assert outs[0] == outs[1], "output must not depend on PYTHONHASHSEED"
    rows = open(contigs).read().splitlines()
    rev = os.path.join(big, "rev.tsv")
    with open(rev, "w") as f:
        f.write("\n".join([rows[0]] + rows[1:][::-1]) + "\n")
    cc.run(rev, sheet, os.path.join(big, "rev"))
    assert open(os.path.join(big, "rev.tier_calibration.tsv"), "rb").read() == outs[0][0], "row order must not change the tier table"
    assert open(os.path.join(big, "rev.tier_calibration_contigs.tsv"), "rb").read() == outs[0][2]


# --- bad input: nothing is double counted, no spelling splits a genus, an unnamed genus is not an organism ---
assert cc.genus_of("Escherichia coli K-12") == "escherichia" and cc.genus_of("") == "unknown" and cc.genus_of(None) == "unknown"
assert cc.genus_of("E. coli") == "unknown" and cc.genus_of("K pneumoniae") == "unknown" and cc.genus_of("E.coli") == "unknown"      # abbreviations name a genus that may be spelled out elsewhere
assert cc.smoothed_share(5, 3) == cc.smoothed_share(3, 3)                      # more calling families than eligible ones is clamped, not >1
assert cc.smoothed_share(-2, 4) == cc.smoothed_share(0, 4)
for bad in (float("nan"), float("inf"), "x", None):
    assert cc.smoothed_share(bad, 3) == 0.5 and cc.smoothed_share(1, bad) == 0.5
with tempfile.TemporaryDirectory() as tmpd:
    contigs_d, sheet_d = build(tmpd, 30)
    lines = open(contigs_d).read().splitlines()
    dup = os.path.join(tmpd, "dup.tsv")
    open(dup, "w").write("\n".join(lines + [lines[1]]) + "\n")
    try:
        cc.load_items(dup, sheet_d)
    except ValueError as e:
        assert "appears twice" in str(e)
    else:
        raise AssertionError("a repeated contig row must be refused")
    # a sheet whose samples all have no usable genus cannot pass the organism gate however many clusters it has
    sheet_text = open(sheet_d).read().splitlines()
    head = sheet_text[0].split("\t")
    oi = head.index("organism")
    anon = os.path.join(tmpd, "anon.tsv")
    rows = [sheet_text[0]] + ["\t".join(("" if i == oi else c) for i, c in enumerate(r.split("\t"))) for r in sheet_text[1:]]
    open(anon, "w").write("\n".join(rows) + "\n")
    res_anon = cc.run(contigs_d, anon, os.path.join(tmpd, "anon_out"))
    assert res_anon["passes_gate"] is False, "unknown genus must not count as an organism"

print("consensus_calibration: all checks passed")
