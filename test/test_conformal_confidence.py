#!/usr/bin/env python3
"""conformal_confidence.py: the exact quantile, coverage near nominal on exchangeable data, strata that back off only to a parent that passes, no claim from a quantile the data cannot give, and an audit that flags a shift."""
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "conformal_confidence.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402
import conformal_confidence as cf  # noqa: E402

G = ct.load_gates()
ALPHA = G["conformal_alpha"]

# --- the exact quantile: k = ceil((n + 1)(1 - alpha)); never capped at the maximum ---
assert cf.exact_quantile(list(range(19)), 0.05) == 18          # n = 19: k = 19, the largest
assert cf.exact_quantile(list(range(18)), 0.05) is None         # n = 18: k = 19 > 18, no finite quantile
assert cf.exact_quantile([], 0.05) is None
assert cf.exact_quantile([3, 1, 2], 0.5) == 2                   # k = ceil(4 * 0.5) = 2
assert cf.exact_quantile(list(range(100)), 0.1) == 90           # k = ceil(101 * 0.9) = 91, the 91st smallest of 0..99

# --- marginal coverage on exchangeable data: close to 1 - alpha over many calibration sets ---
rng = random.Random("coverage")
covered = total = 0
for _ in range(60):
    res = [rng.gauss(0.02, 0.05) for _ in range(150)]
    q = cf.exact_quantile(res, ALPHA)
    for _ in range(100):
        covered += rng.gauss(0.02, 0.05) <= q
        total += 1
cov = covered / total
assert 1 - ALPHA - 0.01 <= cov <= 1 - ALPHA + 0.02, cov        # n = 150: nominal 0.95 with a little conservatism

# --- tables ---
HEAD = "unit\tcluster\ttaxon_group\tsequencing_mode\tsize_class\tpredicted\tobserved\n"


def cal_rows(rng, taxon, mode, size, n, clusters, bias=0.02, sd=0.05, prefix=""):
    out = []
    for i in range(n):
        pred = rng.uniform(0.0, 0.6)
        out.append(f"{prefix}{taxon}{mode}{size}{i}\t{prefix}C{taxon}{mode}{size}{i % clusters}\t{taxon}\t{mode}\t{size}\t{pred:.4f}\t{min(1.0, max(0.0, pred + rng.gauss(bias, sd))):.4f}\n")
    return out


with tempfile.TemporaryDirectory() as tmp:
    rng = random.Random("tables")
    cal = os.path.join(tmp, "cal.tsv")
    with open(cal, "w") as f:
        f.write(HEAD)
        f.writelines(cal_rows(rng, "enterobacterales", "hybrid", "large", 120, 24))         # passes on its own
        f.writelines(cal_rows(rng, "enterobacterales", "hybrid", "small", 40, 12))           # passes (>= 30 units, >= 10 clusters)
        f.writelines(cal_rows(rng, "enterobacterales", "hybrid", "tiny", 8, 8))              # too few units: backs off to the parent
        f.writelines(cal_rows(rng, "enterobacterales", "long", "large", 200, 3))             # many units but 3 clusters: fails the cluster gate
        f.writelines(cal_rows(rng, "firmicutes", "hybrid", "large", 18, 18))                 # n = 18: k = 19 > n, no finite quantile
    targets = os.path.join(tmp, "t.tsv")
    with open(targets, "w") as f:
        f.write("unit\ttaxon_group\tsequencing_mode\tsize_class\tpredicted\n")
        for u, t, m, s in (("own", "enterobacterales", "hybrid", "large"), ("small", "enterobacterales", "hybrid", "small"), ("tiny", "enterobacterales", "hybrid", "tiny"),
                           ("clusters", "enterobacterales", "long", "large"), ("firm", "firmicutes", "hybrid", "large"), ("novel", "archaea", "short", "large")):
            f.write(f"{u}\t{t}\t{m}\t{s}\t0.2\n")
    out = os.path.join(tmp, "o")
    res = cf.run(cal, targets, out)
    by = {r["unit"]: r for r in res["risk"]}
    assert by["own"]["status"] == "in_domain" and by["own"]["used_stratum"] == "enterobacterales/hybrid/large"
    assert by["small"]["status"] == "in_domain"
    assert by["tiny"]["status"] == "low_support_backoff" and by["tiny"]["used_stratum"] == "enterobacterales/hybrid/all", by["tiny"]
    # 200 units in 3 clusters: neither the stratum nor its (same) parent passes the cluster gate, so the first ancestor that does is taxon-wide
    assert by["clusters"]["status"] == "low_support_backoff" and by["clusters"]["used_stratum"] == "enterobacterales/all/all", by["clusters"]
    # 18 units: k = 19 > 18 at every firmicutes level, so only the all-units stratum can serve it
    assert by["firm"]["status"] == "low_support_backoff" and by["firm"]["used_stratum"] == "all/all/all", by["firm"]
    # a taxon group the calibration set never saw is NOT served by the pooled strata: that would be a statement about other taxa
    assert by["novel"]["status"] == "out_of_domain_uncalibrated" and by["novel"].get("q_hat") is None and "no calibration units" in by["novel"]["statement"], by["novel"]
    for r in res["risk"]:
        if r["status"] == "out_of_domain_uncalibrated":
            assert r.get("reliability_lower_bound") is None and r.get("q_hat") is None
        else:
            assert abs(r["reliability_lower_bound"] - (1 - r["upper_bound_loss"])) < 1e-12 and r["upper_bound_loss"] <= 1.0
            assert "guarantee" not in r["statement"].lower() and "empirically calibrated" in r["statement"] and "calibration units" in r["statement"]
    # the bound is monotone in the prediction
    low, high = (cf.reliability({"unit": "a", "taxon": "enterobacterales", "mode": "hybrid", "size": "large", "predicted": p}, res["strata"], G, ALPHA) for p in (0.1, 0.4))
    assert low["reliability_lower_bound"] > high["reliability_lower_bound"]

    # --- nothing is claimed when no stratum can give a finite quantile ---
    sparse = os.path.join(tmp, "sparse.tsv")
    with open(sparse, "w") as f:
        f.write(HEAD)
        f.writelines(cal_rows(random.Random(1), "x", "y", "z", 12, 12))
    only = cf.run(sparse, targets, os.path.join(tmp, "s"))
    assert {r["status"] for r in only["risk"]} == {"out_of_domain_uncalibrated"} and all(r.get("reliability_lower_bound") is None for r in only["risk"])
    import json
    assert json.load(open(os.path.join(tmp, "s.conformal.card.json")))["status"] == "withheld"

    # --- coverage audit: same distribution is ok and may claim; a shift is stale; a small held-out set may not claim ---
    def held(path, n, bias, clusters=40):
        with open(path, "w") as f:
            f.write(HEAD)
            f.writelines(cal_rows(random.Random("held" + path), "enterobacterales", "hybrid", "large", n, clusters, bias=bias, prefix="h"))
    same, shifted, few = (os.path.join(tmp, n) for n in ("same.tsv", "shift.tsv", "few.tsv"))
    held(same, 600, 0.02)
    held(shifted, 600, 0.20)
    held(few, 60, 0.02)
    for path, want in ((same, "ok"), (shifted, "stale"), (few, "too_few_units")):
        rows = {r["stratum"]: r for r in cf.run(cal, targets, os.path.join(tmp, "a"), heldout_path=path)["coverage"]}
        row = rows["enterobacterales/hybrid/large"]
        assert row["status"] == want, (path, row)
        assert row["claim_allowed"] == ("yes" if want != "too_few_units" else "no")
    ok_row = {r["stratum"]: r for r in cf.run(cal, targets, os.path.join(tmp, "a"), heldout_path=same)["coverage"]}["enterobacterales/hybrid/large"]
    assert ok_row["observed_coverage"] >= 0.92 and ok_row["se"] > 0

    # --- determinism: hash seed varied, rows reversed ---
    outs = []
    for i, seed in enumerate(("0", "4")):
        prefix = os.path.join(tmp, f"d{i}")
        subprocess.run([sys.executable, SCRIPT, "--calibration", cal, "--targets", targets, "--heldout", same, "--out-prefix", prefix], check=True, capture_output=True,
                       env=dict(os.environ, PYTHONHASHSEED=seed))
        outs.append([open(prefix + f".{n}.tsv", "rb").read() for n in ("conformal_risk", "conformal_coverage")])
    assert outs[0] == outs[1]
    lines = open(cal).read().splitlines()
    rev = os.path.join(tmp, "rev.tsv")
    open(rev, "w").write("\n".join([lines[0]] + lines[1:][::-1]) + "\n")
    cf.run(rev, targets, os.path.join(tmp, "r"))
    assert open(os.path.join(tmp, "r.conformal_risk.tsv"), "rb").read() == outs[0][0], "calibration row order must not change the bounds"


    # --- bad input: nothing is dropped, bent or leaked silently ---
    def write(path, lines, head=HEAD):
        with open(path, "w") as f:
            f.write(head)
            f.writelines(lines)
    def raises(fn, text):
        try:
            fn()
        except ValueError as e:
            assert text in str(e), (text, str(e))
            return
        raise AssertionError(f"expected ValueError containing {text!r}")
    good = cal_rows(random.Random("bad"), "enterobacterales", "hybrid", "large", 40, 15, prefix="g")
    p_dup = os.path.join(tmp, "dup.tsv")
    write(p_dup, good + [good[0]])
    raises(lambda: cf.run(p_dup, targets, os.path.join(tmp, "d")), "appears twice")
    p_big = os.path.join(tmp, "big.tsv")
    write(p_big, good + ["z1\tCz\tenterobacterales\thybrid\tlarge\t1.4\t0.5\n"])
    raises(lambda: cf.run(p_big, targets, os.path.join(tmp, "d")), "outside [0, 1]")
    p_nan = os.path.join(tmp, "nan.tsv")
    write(p_nan, good + ["z2\tCz2\tenterobacterales\thybrid\tlarge\tnan\t0.5\n", "z3\tCz3\tenterobacterales\thybrid\tlarge\t\t0.5\n", "z4\tCz4\tenterobacterales\thybrid\tlarge\tabc\t0.5\n"])
    res_nan = cf.run(p_nan, targets, os.path.join(tmp, "n"))
    assert json.load(open(os.path.join(tmp, "n.conformal.card.json")))["work"]["rows_skipped_unreadable"] == 3
    # a held-out set that shares a unit or a cluster with the calibration set is leakage, not an audit
    raises(lambda: cf.run(cal, targets, os.path.join(tmp, "l"), cal), "overlaps the calibration set")
    # whitespace and case in a stratum label do not split a stratum
    p_ws = os.path.join(tmp, "ws.tsv")
    write(p_ws, [" w1\tCw1\t Enterobacterales \tHybrid\tLarge\t0.2\t0.2\n"])
    assert cf.read_units(p_ws, True)[0]["taxon"] == "enterobacterales" and cf.read_units(p_ws, True)[0]["unit"] == "w1"
    # many held-out units from too few clusters may not claim coverage
    p_few = os.path.join(tmp, "few.tsv")
    write(p_few, cal_rows(random.Random("few"), "enterobacterales", "hybrid", "large", 300, 2, prefix="f"))
    few = cf.run(cal, targets, os.path.join(tmp, "f"), p_few)
    assert all(r["claim_allowed"] == "no" for r in few["coverage"] if r["stratum"] == "enterobacterales/hybrid/large"), few["coverage"]

print("conformal_confidence: all checks passed")