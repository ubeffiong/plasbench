#!/usr/bin/env python3
"""adaptive_design.py: candidates that look like the isolates that separate the uncertain tools rank first; new clusters beat a second pick from a crowded one; extrapolation is said."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "adaptive_design.py")
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def write(path, header, rows):
    with open(path, "w") as f:
        f.write("\t".join(header) + "\n" + "".join("\t".join(str(x) for x in r) + "\n" for r in rows))


with tempfile.TemporaryDirectory() as tmp:
    # existing isolates sit on one feature (size): small ones (1, 2) separate the uncertain tools (gap 0.3), large ones (9, 10) do not (gap 0.01)
    iso = [("short_read", "t", "f1", "e1", "A", 0.3), ("short_read", "t", "f1", "e2", "A", 0.28), ("short_read", "t", "f1", "e3", "B", 0.31),
           ("short_read", "t", "f1", "e9", "C", 0.01), ("short_read", "t", "f1", "e10", "C", 0.02), ("short_read", "t", "f1", "e11", "D", 0.0)]
    write(os.path.join(tmp, "iso.tsv"), ["analysis_track", "task", "metric", "sample", "cluster", "gap_on_uncertain_pairs"], iso)
    write(os.path.join(tmp, "feat.tsv"), ["sample_id", "size", "gc"], [("e1", 1, 50), ("e2", 2, 52), ("e3", 1.5, 49), ("e9", 9, 51), ("e10", 10, 50), ("e11", 9.5, 53)])
    cands = [("small_old", "A", 1.2, 50), ("small_new", "Z", 1.4, 51), ("large_new", "Y", 9.8, 50), ("far_away", "X", 90, 51)]
    write(os.path.join(tmp, "cand.tsv"), ["sample_id", "cluster", "size", "gc"], cands)
    out = os.path.join(tmp, "o.tsv")

    def run(*extra):
        r = subprocess.run([sys.executable, SCRIPT, "--irt-isolates", os.path.join(tmp, "iso.tsv"), "--features", os.path.join(tmp, "feat.tsv"),
                            "--candidates", os.path.join(tmp, "cand.tsv"), "--out", out, *extra], capture_output=True, text=True)
        return r, list(csv.DictReader(open(out), delimiter="\t")) if r.returncode == 0 else []

    r, rows = run("--n", "4", "--min-clusters", "5")
    check("it runs", r.returncode == 0, r.stderr)
    by = {x["candidate"]: x for x in rows}
    check("a candidate that looks like the separating isolates is predicted a large gap and a lookalike of the others a small one",
          float(by["small_new"]["predicted_gap"]) > 0.2 and float(by["large_new"]["predicted_gap"]) < 0.05, (by["small_new"], by["large_new"]))
    check("a small candidate in a NEW cluster is chosen before a small one in a crowded cluster", int(by["small_new"]["order"]) < int(by["small_old"]["order"]) and by["small_new"]["cluster_status"] == "new" and by["small_old"]["cluster_status"] == "existing", rows)
    check("a second pick from a cluster halves its weight", by["small_old"]["weight"] == "0.2500" or by["small_old"]["weight"] == "0.5000", by["small_old"])
    check("a candidate far from every existing isolate is marked extrapolating", by["far_away"]["trust"] == "extrapolating" and by["small_new"]["trust"] == "ok", (by["far_away"]["trust"], by["small_new"]["trust"]))
    check("the clusters the cohort would have are counted and compared with the minimum", rows[0]["clusters_after"] == "7" and rows[0]["reaches_min_clusters"] == "yes", rows[0])
    r, rows = run("--n", "1", "--min-clusters", "9")
    check("with one pick the design says the minimum is not reached", rows[0]["clusters_after"] == "5" and rows[0]["reaches_min_clusters"] == "no", rows[0])
    r, rows = run("--n", "2")
    check("--n limits the picks", len(rows) == 2 and [x["order"] for x in rows] == ["1", "2"], rows)

    write(os.path.join(tmp, "iso0.tsv"), ["analysis_track", "task", "metric", "sample", "cluster", "gap_on_uncertain_pairs"], [("s", "t", "f1", "e1", "A", ""), ("s", "t", "f1", "e2", "B", "")])
    r = subprocess.run([sys.executable, SCRIPT, "--irt-isolates", os.path.join(tmp, "iso0.tsv"), "--features", os.path.join(tmp, "feat.tsv"), "--candidates", os.path.join(tmp, "cand.tsv"), "--out", out], capture_output=True, text=True)
    check("when every pair is already decided there is nothing to choose and it says so", r.returncode == 1 and "already decided" in r.stderr, r.stderr)
    write(os.path.join(tmp, "cand2.tsv"), ["sample_id", "cluster", "other"], [("c1", "Q", 1)])
    r = subprocess.run([sys.executable, SCRIPT, "--irt-isolates", os.path.join(tmp, "iso.tsv"), "--features", os.path.join(tmp, "feat.tsv"), "--candidates", os.path.join(tmp, "cand2.tsv"), "--out", out], capture_output=True, text=True)
    rows = list(csv.DictReader(open(out), delimiter="\t"))
    check("candidates sharing no feature with the existing isolates get no prediction (no_features), not a guess", r.returncode == 0 and rows[0]["trust"] == "no_features" and rows[0]["predicted_gap"] == "", rows)

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL ADAPTIVE DESIGN TESTS PASSED")
