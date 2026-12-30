#!/usr/bin/env python3
"""cohort_run_kit.py and reproduction_kit.py: the cohort kit writes only its four files, is deterministic and runs nothing; the reproduction kit's recorded hashes
match this checkout, its comparison names a changed artifact and its sheet says SOMETHING FAILED when a step fails."""
import hashlib
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import cohort_run_kit as ck  # noqa: E402
import reproduction_kit as rk  # noqa: E402

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def tree(path):
    return {n: hashlib.sha256(open(os.path.join(path, n), "rb").read()).hexdigest() for n in sorted(os.listdir(path))}


with tempfile.TemporaryDirectory() as tmp:
    a, b = os.path.join(tmp, "a"), os.path.join(tmp, "b")
    sheet = os.path.join(ROOT, "cohorts", "proposed-independent-v1.tsv")
    for d in (a, b):
        check(ck.main(["write", "--cohort", sheet, "--out-dir", d]) == 0, "cohort kit failed")
    check(sorted(os.listdir(a)) == ["RUN_PLAN.md", "after_run.sh", "checks.tsv", "run_cohort.sh"], f"unexpected files {sorted(os.listdir(a))}")
    check(tree(a) == tree(b), "cohort kit is not deterministic")
    plan = open(os.path.join(a, "RUN_PLAN.md"), encoding="utf-8").read()
    check("Nothing here has been run" in plan and "Met by the sheet" in plan, "plan wording")
    check("guaranteed" not in plan.lower(), "plan must not say guaranteed")
    script = open(os.path.join(a, "run_cohort.sh"), encoding="utf-8").read()
    check("--plan-only" in script and "--keep-going" in script and "--all-batches" in script, "run script steps")
    check("\r" not in script, "scripts must use LF")
    facts = ck.facts(ck.read_sheet(sheet), {"min_clusters": 20, "min_clusters_per_half": 10})
    check(facts["isolates"] == 140 and facts["meets_cluster_gate"], f"facts {facts}")
    check(facts["read_gb_estimate"] > 10, "read volume estimate should be computed from depth and genome size")

# Recorded hashes match the files they name (the scan artifact is checked by the kit itself).
recorded = rk.read_hashes()
for rel in rk.STATIC:
    check(recorded.get(rel) == rk.digest(os.path.join(ROOT, rel)), f"recorded hash of {rel} is stale: run `python3 python/reproduction_kit.py record`")

# The comparison and the sheet.
rows = rk.compare({"x": "aa", "y": "bb", "z": "cc"}, {"x": "aa", "y": "zz", "w": "dd"})
status = {r[0]: r[1] for r in rows}
check(status == {"x": "match", "y": "DIFFERENT", "z": "not recorded", "w": "missing"}, f"comparison {status}")
with tempfile.TemporaryDirectory() as tmp:
    ok = rk.write_sheet(tmp, [("test a", True, ""), ("test b", False, "boom")], [("x", "match", "aa", "aa")])
    check(not ok, "a failing step must fail the sheet")
    check("SOMETHING FAILED" in open(os.path.join(tmp, "reproduction_sheet.md"), encoding="utf-8").read(), "sheet wording")
    ok = rk.write_sheet(tmp, [("test a", True, ""), ("test b", None, "skipped")], [("x", "match", "aa", "aa")])
    check(ok, "skipped steps do not fail the sheet")

if FAILS:
    print(f"{len(FAILS)} check(s) failed")
    sys.exit(1)
print("run kits: OK")
