#!/usr/bin/env python3
"""A green test run must mean something: break each analysis's key decision on purpose and require its own test to go red.

For each entry below one line of one module is changed (a threshold boundary, a swapped term, a flipped sort, a wrong denominator) in a throwaway copy
of the repository, the module's own test is run against the copy, and the test must FAIL. A mutant the test lets through ("survived") means that
decision is not actually checked, so a later change to it would pass unnoticed; the fix is a sharper test, not a weaker mutant. The real source tree
is never edited, so this is safe to run beside other shards.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (module, its test, exact text to find once, replacement, what the change breaks)
MUTANTS = [
    ("cluster_sensitivity", "test_cluster_sensitivity.py", "if min(ns, nl) < min_clusters:", "if min(ns, nl) <= min_clusters:", "boundary: exactly the minimum clusters is enough"),
    ("cluster_sensitivity", "test_cluster_sensitivity.py", "if min(ns, nl) < min_clusters:", "if max(ns, nl) < min_clusters:", "the smaller of the two cluster counts decides"),
    ("hypothesis_tests", "test_hypothesis_tests.py", "if len(diffs) < min_clusters:", "if len(diffs) < 1:", "too few clusters must be not_assessable"),
    ("selective_prediction", "test_selective_prediction.py", "-(y * math.log(p) + (1 - y) * math.log(1 - p))", "-((1 - y) * math.log(p) + y * math.log(1 - p))", "log score with the outcome swapped"),
    ("selective_prediction", "test_selective_prediction.py", "key=lambda r: -r[0]", "key=lambda r: r[0]", "risk-coverage must accept the most confident first"),
    ("class_agreement", "test_class_agreement.py", "recalls.append(len(wanted & carried) / len(wanted))", "recalls.append(len(wanted & carried) / max(1, len(carried)))", "recall divides by what is wanted"),
    ("baseline_skill", "test_baseline_skill.py", "if len(means) >= min_clusters else", "if len(means) < min_clusters else", "interval only with enough clusters"),
    ("outbreak_linkage", "test_outbreak_linkage.py", "call = d is not None and d <= threshold", "call = d is not None and d < threshold", "boundary: a distance equal to the threshold is a link"),
    ("outbreak_linkage", "test_outbreak_linkage.py", "if best is not None and best_c >= min_containment:", "if best is not None and best_c > min_containment:", "boundary: containment equal to the minimum matches"),
    ("rank_equivalence", "test_rank_equivalence.py", "    if lo > 0:\n        return \"a_ahead\"", "    if lo >= 0:\n        return \"a_ahead\"", "boundary: an interval touching zero is not a lead"),
    ("failure_causes", "test_failure_causes.py", "length is not None and min_length and length < min_length:", "length is not None and min_length and length <= min_length:", "boundary: a length equal to the tool minimum is kept"),
    ("failure_causes", "test_failure_causes.py", "if chim and chim > 0:", "if chim and chim > 1:", "a single chimeric candidate is a cause"),
    ("epi_fidelity", "test_epi_fidelity.py", "return 1.0 - len(a & b) / len(a | b)", "return 1.0 - len(a & b) / len(a)", "Jaccard divides by the union"),
    ("epi_fidelity", "test_epi_fidelity.py", "    if len(x) < 3:\n        return None", "    if len(x) < 2:\n        return None", "a correlation of two points is not reported"),
    ("generalisation_curve", "test_generalisation_curve.py", "    if n < 3:\n        return None", "    if n < 2:\n        return None", "a slope of two points is not reported"),
]


def run_one(work, module, test, old, new):
    path = os.path.join(work, "python", module + ".py")
    original = open(path, newline="").read()
    if original.count(old) != 1:
        return "bad-mutant", f"text occurs {original.count(old)} times in {module}.py"
    try:
        open(path, "w", newline="").write(original.replace(old, new))
        shutil.copy(os.path.join(ROOT, "test", test), os.path.join(work, "test", test))
        done = subprocess.run([sys.executable, os.path.join(work, "test", test)], capture_output=True, text=True, timeout=600, cwd=work)
        return ("killed" if done.returncode != 0 else "survived"), ""
    finally:
        open(path, "w", newline="").write(original)


with tempfile.TemporaryDirectory() as work:
    for folder in ("python", "config", "plasbench", "docs"):
        if os.path.isdir(os.path.join(ROOT, folder)):
            shutil.copytree(os.path.join(ROOT, folder), os.path.join(work, folder), ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "sample_report"))
    os.makedirs(os.path.join(work, "test"))
    if os.path.isdir(os.path.join(ROOT, "test", "data")):
        shutil.copytree(os.path.join(ROOT, "test", "data"), os.path.join(work, "test", "data"))
    outcomes = []
    for module, test, old, new, what in MUTANTS:
        state, note = run_one(work, module, test, old, new)
        outcomes.append((state, module, what, note))
        print(f"  {state:10s} {module}: {what} {note}")
bad = [o for o in outcomes if o[0] != "killed"]
print(f"{len(outcomes) - len(bad)} of {len(outcomes)} deliberate bugs were caught")
print("ALL MUTATION GUARD TESTS PASSED" if not bad else "MUTATION GUARD TESTS FAILED")
sys.exit(1 if bad else 0)
