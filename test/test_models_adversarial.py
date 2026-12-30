#!/usr/bin/env python3
"""The evaluation-side models under bad input: a missing input file stops the run (exit 2, nothing written) instead of reading as an empty table and coming out as "withheld:
too few clusters"; the shared toolkit refuses NaN, out-of-range numbers, mismatched lengths and negative weights instead of fitting through them; a held-out split that
shares a lineage is caught even when the lists are different lengths; a fit that hit the end of its range, or that saw one class only, does not say it converged."""
import math
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def refuses(fn, text=""):
    try:
        fn()
    except ValueError as e:
        return text in str(e)
    return False


nan, inf = float("nan"), float("inf")

# --- the toolkit refuses what it cannot fit honestly ---
check(refuses(lambda: ct.isotonic_fit([0.1, nan], [0, 1]), "finite"), "NaN score to isotonic")
check(refuses(lambda: ct.isotonic_fit([0.1, 0.5], [0, 2]), "labels"), "label outside [0, 1]")
check(refuses(lambda: ct.isotonic_fit([0.1, 0.5], [0, 1], [1, -1]), "weights"), "negative weight")
check(refuses(lambda: ct.platt_fit([0.1, 0.5, 0.9], [0, 1]), "differ in length"), "platt length mismatch (zip would drop the tail)")
check(refuses(lambda: ct.temperature_fit([0.1, 0.5], [0, 1, 1]), "differ in length"), "temperature length mismatch")
check(refuses(lambda: ct.platt_fit([1.5, 0.2], [1, 0]), "[0, 1]"), "probability above 1")
check(refuses(lambda: ct.brier([0.5, 0.5, 0.5], [1, 0]), "differ in length"), "brier length mismatch")
check(refuses(lambda: ct.ece([nan, 0.5], [1, 0]), "finite"), "NaN probability to ECE")
check(refuses(lambda: ct.ece([0.5], [1], n_bins=0), "n_bins"), "zero bins")
check(refuses(lambda: ct.ece_by_stratum([0.5, 0.6], [1, 0], ["a"], 1), "differ in length"), "stratum length mismatch")
check(refuses(lambda: ct.group_fold("a", 0), "positive"), "k = 0 folds")
check(ct.group_fold(7, 3) == ct.group_fold("7", 3), "a numeric group label folds like its text")
check(0 <= ct.group_fold("é\udcff", 3) < 3, "a lone surrogate in a label does not crash the split")
check(refuses(lambda: ct.assert_no_group_split(["a", "b", "a"], [0, 1]), "differ in length"), "a shorter fold list would hide a leak")
try:
    ct.assert_no_group_split(["a", "b", "a"], [0, 1, 2])
    check(False, "a group in two folds must raise")
except ValueError:
    pass

# --- zero weights and degenerate samples ---
check(ct.ece([0.5, 0.9], [1, 0], weights=[0, 1]) is not None and ct.ece([0.5, 0.5], [1, 0], weights=[0, 0]) is None, "zero-weight points are ignored, not divided by")
check(ct.platt_fit([], [])["converged"] is False, "an empty Platt fit is not 'converged'")
check(ct.platt_fit([0.2, 0.4, 0.8], [1, 1, 1])["converged"] is False, "a one-class Platt fit is not 'converged'")
check(ct.temperature_fit([], [])["converged"] is False, "an empty temperature fit is not 'converged'")
check(ct.temperature_fit([0.01, 0.02, 0.98, 0.99], [0, 0, 1, 1])["converged"] is False, "a separable sample runs into the end of the search range: not 'converged'")
good_t = ct.temperature_fit([0.1 + 0.8 * (i % 10) / 9 for i in range(400)], [1 if (i * 7919 % 100) < 100 * (0.1 + 0.8 * (i % 10) / 9) else 0 for i in range(400)])
check(good_t["converged"] is True, f"a sample with a finite optimum converges: {good_t}")
check(ct.isotonic_predict(ct.isotonic_fit([0.1, 0.5], [0, 1]), nan) is None, "a NaN score has no isotonic answer")
check(ct.fmt(-0.0) == "0" and ct.fmt(nan) == "" and ct.fmt(inf) == "", "negative zero and non-finite numbers format the same everywhere")

# --- every analysis stops on a missing input, writes nothing, and exits 2 ---
CASES = {
    "consensus_calibration.py": ["--contigs", "NOPE", "--sample-sheet", "NOPE2"],
    "latent_class_tools.py": ["--contigs", "NOPE", "--sample-sheet", "NOPE2"],
    "conformal_confidence.py": ["--calibration", "NOPE", "--targets", "NOPE"],
    "feature_model_comparison.py": ["--table", "NOPE"],
    "repeat_depth_decomposition.py": ["--from-consensus", "--contigs", "NOPE", "--bins", "NOPE"],
    "model_ablation.py": ["--contigs", "NOPE", "--sample-sheet", "NOPE2"],
}
with tempfile.TemporaryDirectory() as tmp:
    missing = os.path.join(tmp, "not-there.tsv")
    for script, args in CASES.items():
        out = os.path.join(tmp, script + ".out")
        os.makedirs(out)
        argv = [a.replace("NOPE2", missing + "2").replace("NOPE", missing) for a in args] + ["--out-prefix", os.path.join(out, "x")]
        done = subprocess.run([sys.executable, os.path.join(ROOT, "python", script), *argv], capture_output=True, text=True)
        check(done.returncode == 2 and "not found" in done.stderr, f"{script}: a missing input must exit 2 with a message, got {done.returncode} {done.stderr[-120:]!r}")
        check(os.listdir(out) == [], f"{script}: nothing may be written when an input is missing: {os.listdir(out)}")
    done = subprocess.run([sys.executable, os.path.join(ROOT, "python", "dissim_exact.py"), "scan", "--bins-dir", os.path.join(tmp, "nodir"), "--out-prefix", os.path.join(tmp, "d")],
                          capture_output=True, text=True)
    check(done.returncode == 2 and "not found" in done.stderr, f"dissim_exact scan of a missing folder: {done.returncode} {done.stderr[-100:]!r}")
    done = subprocess.run([sys.executable, os.path.join(ROOT, "python", "dissim_exact.py"), "scan", "--alpha", "2", "--out-prefix", os.path.join(tmp, "d")], capture_output=True, text=True)
    check(done.returncode == 2, "alpha outside [0, 1] is refused at the command line")

# Stage-6 wiring: the three consensus-fed models run through plan_analyses.py, are skipped with a reason when the consensus tables are missing, and never fail the run.
sys.path.insert(0, os.path.join(ROOT, "test"))
import test_consensus_calibration as tcc  # noqa: E402
WIRED = "consensus-calibration,latent-class-tools,repeat-depth"
with tempfile.TemporaryDirectory() as tmp:
    empty = os.path.join(tmp, "empty")
    os.makedirs(empty)
    open(os.path.join(empty, "scores.tsv"), "w").write("sample\ttool\n")
    done = subprocess.run([sys.executable, os.path.join(ROOT, "python", "plan_analyses.py"), "--results-dir", empty, "--scores", os.path.join(empty, "scores.tsv"), "--only", WIRED],
                          capture_output=True, text=True)
    rows = [l.split("\t") for l in open(os.path.join(empty, "benchmark.plan_analyses.tsv")).read().splitlines()[1:]]
    check(done.returncode == 0 and len(rows) == 3 and all(r[2] == "skipped" and "consensus" in r[3] for r in rows), f"missing consensus tables must skip with a reason: {rows}")
    full = os.path.join(tmp, "full")
    os.makedirs(full)
    tcc.build(full, 24)
    os.replace(os.path.join(full, "contigs.tsv"), os.path.join(full, "benchmark.consensus_contigs.tsv"))
    open(os.path.join(full, "scores.tsv"), "w").write("sample\ttool\n")
    done = subprocess.run([sys.executable, os.path.join(ROOT, "python", "plan_analyses.py"), "--results-dir", full, "--scores", os.path.join(full, "scores.tsv"),
                           "--sample-sheet", os.path.join(full, "samples.tsv"), "--only", "consensus-calibration,latent-class-tools"], capture_output=True, text=True)
    rows = {l.split("\t")[0]: l.split("\t") for l in open(os.path.join(full, "benchmark.plan_analyses.tsv")).read().splitlines()[1:]}
    check(done.returncode == 0 and all(rows[k][2] == "ran" for k in ("consensus-calibration", "latent-class-tools")), f"the wired models must run on consensus tables: {rows}")
    made = set(os.listdir(full))
    check({"benchmark.tier_calibration.tsv", "benchmark.tier_calibration.card.json", "benchmark.latent_class_tools.tsv", "benchmark.latent_class.card.json"} <= made, f"outputs missing: {sorted(made)}")

if FAILS:
    print(f"{len(FAILS)} check(s) failed")
    sys.exit(1)
print("models adversarial: OK")
