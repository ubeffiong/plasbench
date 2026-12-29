#!/usr/bin/env python3
"""irt_calibration.py: at 5, 10 and 20 clusters the item-response intervals cover close to nominal; the cluster bootstrap does not at 5 (finding 7)."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import irt_calibration as ic  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


rows = {int(r["clusters"]): r for r in ic.calibrate([5, 10, 20], replicates=30)}
for n in (5, 10, 20):
    r = rows[n]
    check(f"{n} clusters: the item-response 90% interval covers at least 80% (got {r['irt_coverage']}, se {r['irt_se']})", float(r["irt_coverage"]) >= 0.80 and r["status"] == "ok", r)
check("120 intervals per cluster count are behind each rate (30 replicates x 4 tools)", all(r["intervals"] == 120 for r in rows.values()), rows[5])
check("at 5 clusters the cluster bootstrap covers visibly less than the model (finding 7 reproduced)", float(rows[5]["bootstrap_coverage"]) < float(rows[5]["irt_coverage"]) - 0.05, (rows[5]["bootstrap_coverage"], rows[5]["irt_coverage"]))
check("the same seed gives the same table", ic.calibrate([5], replicates=10) == ic.calibrate([5], replicates=10))
check("another seed gives different draws", ic.calibrate([5], replicates=10, seed=2) != ic.calibrate([5], replicates=10, seed=1))

with tempfile.TemporaryDirectory() as tmp:
    out = os.path.join(tmp, "o.tsv")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "python", "irt_calibration.py"), "--clusters", "5", "--replicates", "5", "--out", out], capture_output=True, text=True)
    check("the command writes the table", r.returncode == 0 and list(csv.DictReader(open(out), delimiter="\t"))[0]["clusters"] == "5", r.stderr)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "python", "irt_calibration.py"), "--clusters", "1", "--out", out], capture_output=True, text=True)
    check("one cluster is refused", r.returncode == 2)

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL IRT CALIBRATION TESTS PASSED")
