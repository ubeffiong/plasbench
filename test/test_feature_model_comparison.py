#!/usr/bin/env python3
"""feature_model_comparison.py: a non-linear model is adopted only when it beats the ridge baseline out of fold with an interval that excludes zero; group leakage is impossible; few groups are withheld."""
import itertools
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "feature_model_comparison.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402
import feature_model_comparison as fm  # noqa: E402

# --- rank AUC equals the pairwise definition, ties included ---
scores = [0.1, 0.4, 0.4, 0.8, 0.8, 0.9, 0.2]
labels = [0, 0, 1, 1, 0, 1, 1]
brute = sum((p > q) + 0.5 * (p == q) for (p, a), (q, b) in itertools.product(zip(scores, labels), zip(scores, labels)) if a == 1 and b == 0) / (sum(labels) * (len(labels) - sum(labels)))
assert abs(fm.rank_auc(scores, labels) - brute) < 1e-12
assert fm.rank_auc([0.1, 0.2], [1, 1]) is None

# --- each model learns what it should from a clean signal ---
rng = random.Random("models")
x = [[rng.gauss(0, 1), rng.gauss(0, 1)] for _ in range(400)]
y = [1 if row[0] + 0.2 * rng.gauss(0, 1) > 0 else 0 for row in x]
for name, (fit, predict) in fm.FITTERS.items():
    model = fit(x, y, 30)
    a = fm.rank_auc([predict(model, row) for row in x], y)
    assert a > 0.9, (name, a)
band_y = [1 if abs(row[0]) < 0.6 else 0 for row in x]            # a non-monotone effect no linear model can express
lin = fm.rank_auc([fm.ridge_predict(fm.ridge_fit(x, band_y), r) for r in x], band_y)
stump = fm.rank_auc([fm.stump_predict(fm.stump_fit(x, band_y, 40), r) for r in x], band_y)
assert lin < 0.6 and stump > 0.8, (lin, stump)


def table(path, n_groups, per, kind, seed):
    r = random.Random(seed)
    with open(path, "w") as f:
        f.write("unit\tgroup\toutcome\tlog_length\tgc_offset\trepeat_density\n")
        for g in range(n_groups):
            for i in range(per):
                a, b, c = r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)
                if kind == "linear":
                    y = 1 if 1.2 * a - 0.8 * b + r.gauss(0, 0.8) > 0 else 0
                elif kind == "band":
                    y = 1 if abs(a) < 0.7 and r.random() < 0.9 else (1 if r.random() < 0.05 else 0)
                else:                                              # a group's outcome is a random bit and its feature is a group fingerprint: no signal across groups
                    y = random.Random(f"bit{seed}{g}").randint(0, 1)
                    a = random.Random(f"fp{seed}{g}").uniform(-3, 3) + r.gauss(0, 0.01)
                f.write(f"g{g}_{i}\tg{g}\t{y}\t{a:.5f}\t{b:.5f}\t{c:.5f}\n")


with tempfile.TemporaryDirectory() as tmp:
    gates = ct.load_gates()
    # linear truth: nothing beats the ridge, so nothing is adopted
    t = os.path.join(tmp, "lin.tsv")
    table(t, 24, 8, "linear", "lin")
    res = fm.run(t, os.path.join(tmp, "lin"), resamples=80)
    by = {r["model"]: r for r in res["models"]}
    assert by["ridge"]["status"] == "baseline" and by["ridge"]["oof_auc"] > 0.75
    assert by["naive_bayes"]["status"] == "not_adopted" and by["boosted_stumps"]["status"] == "not_adopted", by
    # a non-monotone truth: the baseline fails and a challenger is adopted with an interval above zero
    t = os.path.join(tmp, "band.tsv")
    table(t, 24, 8, "band", "band")
    res = fm.run(t, os.path.join(tmp, "band"), resamples=80)
    by = {r["model"]: r for r in res["models"]}
    adopted = [m for m, r in by.items() if r["status"] == "adopted"]
    assert adopted and all(by[m]["diff_low"] > 0 and by[m]["auc_diff_vs_ridge"] > 0.1 for m in adopted), by
    assert by["ridge"]["oof_auc"] < 0.65, by["ridge"]
    # calibrated probabilities exist and are reported beside the raw ones
    assert all(r["oof_ece_raw"] is not None and r["oof_ece_calibrated"] is not None for r in res["models"])
    # leakage: when the group id is the only signal, leave-group-out finds nothing
    t = os.path.join(tmp, "leak.tsv")
    table(t, 24, 8, "leak", "leak")
    res = fm.run(t, os.path.join(tmp, "leak"), resamples=40)
    for r in res["models"]:
        assert abs(r["oof_auc"] - 0.5) < 0.3, r        # 24 group-level coin flips: far from a signal, with room for chance
    # the contrast: a unit-level split of the same table lets the model read the fingerprint and look near-perfect, which leave-group-out prevents
    rows = fm.load(t)
    train = [r for i, r in enumerate(rows) if i % 2 == 0]
    test = [r for i, r in enumerate(rows) if i % 2 == 1]
    leaky = fm.stump_fit([r["x"] for r in train], [r["y"] for r in train], 40)
    assert fm.rank_auc([fm.stump_predict(leaky, r["x"]) for r in test], [r["y"] for r in test]) > 0.9, "the fingerprint must be learnable when groups are split"
    # too few groups: no numbers
    t = os.path.join(tmp, "few.tsv")
    table(t, 6, 40, "linear", "few")
    few = fm.run(t, os.path.join(tmp, "few"), resamples=20)
    assert few["status"] == "too_few_clusters" and all(r["status"] == "too_few_clusters" and r.get("oof_auc") is None for r in few["models"])
    # determinism: hash seed varied
    t = os.path.join(tmp, "lin.tsv")
    outs = []
    for i, seed in enumerate(("0", "3")):
        prefix = os.path.join(tmp, f"d{i}")
        subprocess.run([sys.executable, SCRIPT, "--table", t, "--out-prefix", prefix], check=True, capture_output=True, env=dict(os.environ, PYTHONHASHSEED=seed))
        outs.append(open(prefix + ".feature_model_comparison.tsv", "rb").read())
    assert outs[0] == outs[1]

print("feature_model_comparison: all checks passed")
