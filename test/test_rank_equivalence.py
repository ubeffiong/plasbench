#!/usr/bin/env python3
"""rank_equivalence.py: ties, ahead, better and undecided verdicts by hand-computed cases."""
import csv
import math
import os
import statistics
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "rank_equivalence.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
from resampling import t_quantile  # noqa: E402


def run(tmp, diffs, sample_clusters=None, *extra):
    """diffs: per-sample A - B; B is fixed at 0.5."""
    scores, sheet, out = (os.path.join(tmp, n) for n in ("scores.tsv", "sheet.tsv", "eq.tsv"))
    with open(scores, "w") as fh:
        fh.write("sample\ttool\tanalysis_track\tf1\n")
        for i, d in enumerate(diffs):
            fh.write(f"s{i}\tA\tshort_read\t{0.5 + d}\ns{i}\tB\tshort_read\t0.5\n")
    args = [sys.executable, SCRIPT, "--scores", scores, "--out", out, *extra]
    if sample_clusters:
        with open(sheet, "w") as fh:
            fh.write("sample_id\tbioproject\n" + "".join(f"s{i}\t{c}\n" for i, c in enumerate(sample_clusters)))
        args += ["--sample-sheet", sheet]
    done = subprocess.run(args, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return list(csv.DictReader(open(out, newline=""), delimiter="\t"))[0]


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    import rank_equivalence as re_
    for lo, hi, want in ((-0.05, 0.05, "equivalent"), (0.0, 0.2, "undecided"), (-0.2, 0.0, "undecided"), (0.01, 0.2, "a_ahead"),
                         (-0.2, -0.01, "b_ahead"), (0.06, 0.2, "a_better"), (-0.2, -0.06, "b_better")):
        check(f"verdict for [{lo}, {hi}] is {want}", re_.verdict_of(lo, hi, 0.05) == want)
    with tempfile.TemporaryDirectory() as tmp:
        tiny = [0.01, 0.02, 0.0, -0.01, 0.015, 0.005]
        row = run(tmp, tiny)
        half = t_quantile(0.975, 5) * statistics.stdev(tiny) / math.sqrt(6)
        check("a tiny difference with a tight interval is a declared tie", row["verdict"] == "equivalent" and row["declared_tie"] == "yes")
        check("the interval is the Student t interval of the cluster means", abs(float(row["ci_lo"]) - (statistics.mean(tiny) - half)) < 1e-4 and abs(float(row["ci_hi"]) - (statistics.mean(tiny) + half)) < 1e-4)

        row = run(tmp, [0.20, 0.22, 0.19, 0.21, 0.18, 0.23])
        check("a large, steady difference is a_better", row["verdict"] == "a_better" and row["declared_tie"] == "no")
        check("it wins all six clusters", (row["wins"], row["ties"], row["losses"]) == ("6", "0", "0"))

        row = run(tmp, [-0.20, -0.22, -0.19, -0.21, -0.18, -0.23])
        check("the other way is b_better", row["verdict"] == "b_better")

        row = run(tmp, [0.10, -0.10, 0.12, -0.08, 0.0, 0.05])
        check("a noisy difference around zero is undecided", row["verdict"] == "undecided")

        row = run(tmp, [0.03, 0.035, 0.04, 0.045, 0.03, 0.04], None, "--margin", "0.02")
        check("a steady 0.037 difference clears a 0.02 margin: a_better", row["verdict"] == "a_better")
        row = run(tmp, [0.045, 0.05, 0.055, 0.05, 0.048, 0.052])
        check("a credible difference that reaches into the margin is a_ahead, not a_better", row["verdict"] == "a_ahead")

        row = run(tmp, [0.2, 0.2, 0.2])
        check("three clusters are too few: no interval, no verdict", row["status"] == "too_few_clusters" and row["verdict"] == "" and row["ci_lo"] == "")
        check("the win count is still given", row["wins"] == "3")

        # macro against micro: one study with ten isolates favours A, five studies of one isolate each favour B
        diffs = [0.10] * 10 + [-0.04] * 5
        clusters = ["BIG"] * 10 + [f"P{i}" for i in range(5)]
        row = run(tmp, diffs, clusters)
        check("isolates favour A while clusters favour B, and the table says so", float(row["mean_difference_isolates"]) > 0 > float(row["mean_difference_clusters"]) and row["aggregation_disagrees"] == "yes")
        check("six clusters, 15 isolates", (row["clusters"], row["paired_samples"]) == ("6", "15"))
        check("the cluster mean is the mean of the six cluster means", abs(float(row["mean_difference_clusters"]) - statistics.mean([0.10] + [-0.04] * 5)) < 1e-4)
        check("the isolate mean is over all fifteen", abs(float(row["mean_difference_isolates"]) - statistics.mean(diffs)) < 1e-4)
        agree = run(tmp, [0.10] * 10 + [0.04] * 5, clusters)
        check("aggregation_disagrees is no when both views agree", agree["aggregation_disagrees"] == "no")

        check("the margin is recorded", row["margin"] == "0.05")

    print("ALL RANK EQUIVALENCE CHECKS PASSED" if ok else "RANK EQUIVALENCE CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
