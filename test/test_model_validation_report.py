#!/usr/bin/env python3
"""docs/MODEL_VALIDATION.md is current, names only gates and modules that exist, uses the project's wording rules, and states that the shipped cohort is below the gate."""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402
import model_validation_report as mv  # noqa: E402

doc = open(mv.OUT, encoding="utf-8").read()
assert mv.build() == doc, "docs/MODEL_VALIDATION.md is out of date: run python python/model_validation_report.py"
check = subprocess.run([sys.executable, os.path.join(ROOT, "python", "model_validation_report.py"), "--check"], capture_output=True, text=True)
assert check.returncode == 0, check.stdout

gates = ct.load_gates()
named = {g for *_, names, _ in mv.MODELS for g in names}
assert named <= set(gates), f"gates named but not in config/model_gates.tsv: {sorted(named - set(gates))}"
# every gate in the file is documented in the gates table, and each module the document names exists
for name in gates:
    assert f"| `{name}` |" in doc, f"gate {name} is not in the document"
for module, command, *_ in mv.MODELS:
    assert os.path.isfile(os.path.join(ROOT, "python", module + ".py")), module
    assert f"`plasbench analysis {command}`" in doc and f"`{module}.py`" in doc

# wording: "guarantee" only to deny it; calibrated means empirically calibrated; the simulation caveat is present
for m in re.finditer(r"guarant\w*", doc, re.I):
    context = doc[max(0, m.start() - 60):m.end() + 20].lower()
    assert re.search(r"never|not\b|no\b|nothing", context), f"an unqualified claim of a guarantee: {context!r}"
assert "empirically calibrated under stated conditions" in doc and "says nothing about real plasmid data" in doc

# the shipped cohort is below the gate, and the document says so with the real counts
sheet_row = [line for line in doc.splitlines() if line.startswith("| `cohorts/public-v1.tsv`")][0]
assert "| 10 | 4 |" in sheet_row and "below the cluster gate" in sheet_row, sheet_row
assert 4 < gates["min_clusters"]

print("model validation report: all checks passed")
