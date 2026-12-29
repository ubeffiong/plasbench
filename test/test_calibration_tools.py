#!/usr/bin/env python3
"""calibration_tools.py: planted miscalibration is recovered, isotonic is monotone and idempotent, folds never split a cluster, the gate file agrees with the committed simulation, and every output is reproducible."""
import json
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402


def planted(n, a, b, seed):
    """Scores whose true probability is sigmoid(a * logit(s) + b)."""
    rng = random.Random(seed)
    scores = [rng.uniform(0.02, 0.98) for _ in range(n)]
    labels = [1 if rng.random() < ct.sigmoid(a * ct.logit(s) + b) else 0 for s in scores]
    return scores, labels


# --- isotonic: monotone, idempotent, order independent ---
scores, labels = planted(600, 0.6, -0.3, "iso")
model = ct.isotonic_fit(scores, labels)
grid = [i / 200 for i in range(201)]
values = [ct.isotonic_predict(model, s) for s in grid]
assert all(values[i] <= values[i + 1] + 1e-12 for i in range(len(values) - 1)), "isotonic output must not decrease"
assert all(0.0 <= v <= 1.0 for v in values)
again = ct.isotonic_fit(scores, [ct.isotonic_predict(model, s) for s in scores])
assert [round(ct.isotonic_predict(again, s), 9) for s in grid] == [round(v, 9) for v in values], "isotonic must be idempotent"
order = list(range(len(scores)))
random.Random("shuffle").shuffle(order)
shuffled = ct.isotonic_fit([scores[i] for i in order], [labels[i] for i in order])
assert [round(ct.isotonic_predict(shuffled, s), 9) for s in grid] == [round(v, 9) for v in values], "input order must not matter"
# ties are pooled
tied = ct.isotonic_fit([0.5, 0.5, 0.5, 0.9], [1, 0, 1, 1])
assert abs(ct.isotonic_predict(tied, 0.5) - 2 / 3) < 1e-9

# --- Platt recovers a planted miscalibration and lowers the error ---
scores, labels = planted(6000, 0.6, -0.3, "platt")
fit = ct.platt_fit(scores, labels)
assert fit["converged"] and fit["iterations"] < 50
assert abs(fit["a"] - 0.6) < 0.12 and abs(fit["b"] - (-0.3)) < 0.12, fit
raw = ct.ece(scores, labels)
cal = ct.ece([ct.apply_calibrator(fit, s) for s in scores], labels)
assert cal < raw / 2, (raw, cal)

# --- temperature scaling shrinks an over-confident score ---
rng = random.Random("temp")
logits = [rng.gauss(0, 3) for _ in range(4000)]
labs = [1 if rng.random() < ct.sigmoid(z / 2.0) else 0 for z in logits]
temp = ct.temperature_fit([ct.sigmoid(z) for z in logits], labs)
assert 1.6 < temp["T"] < 2.5, temp

# --- brier, reliability bins, per-stratum ECE and the worst stratum ---
assert ct.brier([1.0, 0.0], [1, 0]) == 0.0 and abs(ct.brier([0.5, 0.5], [1, 0]) - 0.25) < 1e-12
bins = ct.reliability_bins([0.05, 0.05, 0.95, 0.95], [0, 0, 1, 1], n_bins=10)
assert [b["bin"] for b in bins] == [0, 9] and all(b["wilson"] is not None for b in bins)
good = [random.Random(i).random() for i in range(400)]
good_labels = [1 if random.Random(1000 + i).random() < p else 0 for i, p in enumerate(good)]
bad_labels = [0 if y else 1 for y in good_labels]
rows = ct.ece_by_stratum(good + good + good[:20], good_labels + bad_labels + good_labels[:20],
                         ["good"] * 400 + ["bad"] * 400 + ["tiny"] * 20, min_points=100)
by = {r["stratum"]: r for r in rows}
assert by["tiny"]["status"] == "withheld" and by["tiny"]["ece"] is None
assert by["good"]["ece"] < ct.gate("ece_max", {"ece_max": 0.1}) and by["bad"]["ece"] > 0.3
assert ct.worst_stratum(rows)["stratum"] == "bad"
assert ct.worst_stratum([by["tiny"]]) is None

# --- folds: stable, balanced enough, and a cluster is never split ---
assert ct.group_fold("PRJNA1", 5) == ct.group_fold("PRJNA1", 5)
assert {ct.group_fold(f"c{i}", 4) for i in range(200)} == {0, 1, 2, 3}
groups = [f"cluster{i % 37}" for i in range(500)]
folds = [ct.group_fold(g, 5) for g in groups]
assert ct.assert_no_group_split(groups, folds)
try:
    ct.assert_no_group_split(["a", "a"], [0, 1])
except ValueError:
    pass
else:
    raise AssertionError("a cluster split across folds must raise")

# --- cluster bootstrap: deterministic, and honest about too few clusters ---
items = {f"c{i}": [i % 2, 1, 0, i % 3 == 0] for i in range(24)}


def mean(xs):
    return sum(xs) / len(xs) if xs else None


one = ct.cluster_bootstrap(items, mean, resamples=200, seed="x")
two = ct.cluster_bootstrap(dict(reversed(list(items.items()))), mean, resamples=200, seed="x")
assert one == two, "dictionary order must not change the bootstrap"
assert one["low"] <= one["estimate"] <= one["high"]
few = ct.cluster_bootstrap({"only": [1, 0]}, mean)
assert few["low"] is None and few["high"] is None and few["clusters"] == 1

# --- the gate file: parses, no duplicates, agrees with the committed simulation ---
gates = ct.load_gates()
for name in ("isotonic_min_points", "isotonic_min_clusters", "min_clusters", "min_clusters_per_half", "min_organisms", "ece_max",
             "conformal_min_units", "conformal_alpha", "latent_min_families", "repeat_min_correct_or_flagged"):
    assert name in gates, name
assert gates["min_clusters_per_half"] * 2 <= gates["min_clusters"] * 1.0 + 1e-9
assert gates["latent_min_families"] >= 3 and 0 < gates["conformal_alpha"] < 0.5
with tempfile.TemporaryDirectory() as tmp:
    dup = os.path.join(tmp, "dup.tsv")
    with open(dup, "w") as f:
        f.write("gate\tvalue\tset_on\tbasis\nx\t1\td\tb\nx\t2\td\tb\n")
    try:
        ct.load_gates(dup)
    except ValueError:
        pass
    else:
        raise AssertionError("a duplicated gate name must raise")
sim_rows = ct.read_simulation()
assert ct.derive_isotonic_gate(sim_rows) == gates["isotonic_min_points"], "config/model_gates.tsv must agree with the committed simulation"
check = subprocess.run([sys.executable, os.path.join(ROOT, "python", "calibration_tools.py"), "--check-gates"], capture_output=True, text=True)
assert check.returncode == 0, check.stdout + check.stderr

# --- the gate derivation: isotonic wins only when it stays within tolerance of Platt from some n onward ---
fake = []
for n, platt, iso in ((50, 0.06, 0.09), (100, 0.04, 0.05), (200, 0.03, 0.03), (500, 0.02, 0.02)):
    for family in ("identity", "sigmoid", "step"):
        fake.append({"family": family, "n_train": n, "method": "platt", "seeds": 5, "mean_ece": platt, "se_ece": 0.0})
        fake.append({"family": family, "n_train": n, "method": "isotonic", "seeds": 5, "mean_ece": iso, "se_ece": 0.0})
assert ct.derive_isotonic_gate(fake) == 200
never = [dict(r, mean_ece=0.2) if r["method"] == "isotonic" else r for r in fake]
assert ct.derive_isotonic_gate(never) is None, "isotonic stays off when it never catches up"

# --- the simulation is reproducible and independent of hash order ---
first = ct.simulate(n_grid=(50, 200), seeds=3, n_test=800)
assert first == ct.simulate(n_grid=(50, 200), seeds=3, n_test=800)
code = ("import sys, json; sys.path.insert(0, %r); import calibration_tools as c; "
        "print(json.dumps(c.simulate(n_grid=(50, 200), seeds=3, n_test=800), sort_keys=True))" % os.path.join(ROOT, "python"))
outs = []
for seed in ("0", "1", "12345"):
    env = dict(os.environ, PYTHONHASHSEED=seed)
    outs.append(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True).stdout)
assert len(set(outs)) == 1, "the simulation must not depend on PYTHONHASHSEED"
assert json.loads(outs[0]) == json.loads(json.dumps(first, sort_keys=True))

# --- model card: same inputs, same bytes; no timestamps; input hashes recorded ---
with tempfile.TemporaryDirectory() as tmp:
    src = os.path.join(tmp, "in.tsv")
    with open(src, "w") as f:
        f.write("a\tb\n1\t2\n")
    paths = []
    for name in ("one.json", "two.json"):
        p = os.path.join(tmp, name)
        ct.write_model_card(p, "demo", "1", params={"k": 3}, seeds=["s"], iterations=7, converged=True, work={"steps": 12},
                            strata={"all": 40}, gates={"min_clusters": 20}, inputs={"in": src, "missing": os.path.join(tmp, "nope")},
                            contract_version="1", status="ok")
        paths.append(p)
    a, b = (open(p, "rb").read() for p in paths)
    assert a == b and b"\r" not in a
    card = json.loads(a)
    assert card["inputs"] == {"in": ct.sha256_file(src)} and card["status"] == "ok" and card["converged"] is True

# --- the shared vocabulary ---
for status in ("ok", "withheld", "too_few_clusters", "in_domain", "low_support_backoff", "out_of_domain_uncalibrated",
               "ambiguous", "infeasible", "underdetermined", "work_limit_reached"):
    assert status in ct.STATUSES, status
assert all(s == s.lower() and " " not in s for s in ct.STATUSES)

print("calibration_tools: all checks passed")
