#!/usr/bin/env python3
"""baseline_skill.py: skill is measured against the best baseline on each sample; a perfect baseline leaves no headroom; a group with no baseline is not a zero."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "baseline_skill.py")
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def run(tmp, rows, extra=()):
    scores = os.path.join(tmp, "scores.tsv")
    with open(scores, "w") as f:
        f.write("sample\ttool\tanalysis_track\tf1\n")
        for s, t, v in rows:
            f.write(f"{s}\t{t}\tshort_read\t{v}\n")
    out = os.path.join(tmp, "o.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--scores", scores, "--out", out, *extra], capture_output=True, text=True, cwd=os.path.join(ROOT, "python"))
    assert r.returncode == 0, r.stderr
    return {x["tool"]: x for x in csv.DictReader(open(out), delimiter="\t")}


with tempfile.TemporaryDirectory() as tmp:
    rows = []
    for i in range(6):
        # two baselines: the best one on every sample is 0.5; a tool at 0.75 closes half the gap to 1, a tool at 0.4 is below the rule
        rows += [(f"s{i}", "baseline_short", 0.5), (f"s{i}", "baseline_all", 0.2), (f"s{i}", "good", 0.75), (f"s{i}", "bad", 0.4)]
    out = run(tmp, rows)
    check("the skill is the share of the gap to a perfect score that the tool closes over the best baseline", abs(float(out["good"]["mean_skill"]) - 0.5) < 1e-6, out["good"])
    check("a tool below the best baseline has a negative skill", abs(float(out["bad"]["mean_skill"]) + 0.2) < 1e-6 and out["bad"]["share_above_baseline"] == "0.000000", out["bad"])
    check("baselines get no skill row", not any(t.startswith("baseline_") for t in out))
    check("six clusters give an interval and the baselines used are named", out["good"]["clusters"] == "6" and out["good"]["ci_low"] != "" and out["good"]["baselines"] == "baseline_all,baseline_short", out["good"])

    rows = [("s0", "baseline_a", 0.9), ("s0", "baseline_b", 0.4), ("s0", "t", 0.9), ("s1", "baseline_a", 0.2), ("s1", "baseline_b", 0.6), ("s1", "t", 0.9)]
    out = run(tmp, rows)
    # s0: best 0.9 -> skill 0; s1: best 0.6 -> (0.9-0.6)/0.4 = 0.75; mean of two single-sample clusters = 0.375
    check("per sample the best baseline is whichever scored highest there", abs(float(out["t"]["mean_skill"]) - 0.375) < 1e-6 and out["t"]["mean_best_baseline"] == "0.750000", out["t"])
    check("under five clusters there is no interval and the status says so", out["t"]["ci_low"] == "" and out["t"]["status"] == "too_few_clusters", out["t"])

    out = run(tmp, [("s0", "baseline_a", 1.0), ("s0", "t", 0.9), ("s1", "baseline_a", 0.5), ("s1", "t", 0.75)])
    check("a sample where a baseline is perfect has no headroom and is counted, not scored", out["t"]["no_headroom"] == "1" and out["t"]["paired_samples"] == "1" and abs(float(out["t"]["mean_skill"]) - 0.5) < 1e-6, out["t"])
    out = run(tmp, [("s0", "baseline_a", 1.0), ("s0", "t", 0.9)])
    check("all samples without headroom gives the status, not a skill", out["t"]["status"] == "no_headroom" and out["t"]["mean_skill"] == "", out["t"])
    out = run(tmp, [("s0", "t", 0.9), ("s1", "t", 0.8)])
    check("a group without a baseline is no_baseline, not a zero skill", out["t"]["status"] == "no_baseline" and out["t"]["mean_skill"] == "", out["t"])

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL BASELINE SKILL TESTS PASSED")
