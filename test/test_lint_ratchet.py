#!/usr/bin/env python3
"""The lint gate of the CI job, and a ratchet for what it does not gate yet.

.github/workflows/ci.yml fails on undefined names, syntax errors, a dictionary key given twice with different values and a name redefined before use.
Unused imports and unused variables are only reported there. This test runs the same pyflakes, repeats the gate, and keeps the two reported counts from
growing (docs/REVIEW_STATUS.md, framework review item 16): remove one, then lower the number here. Skips (exit 0) when pyflakes is not installed.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_UNUSED_IMPORTS = 89
MAX_UNUSED_VARIABLES = 25
GATE = re.compile(r"undefined name|syntax error|invalid syntax|repeated with different values|redefinition of unused")

done = subprocess.run([sys.executable, "-m", "pyflakes", "python", "plasbench"], cwd=ROOT, capture_output=True, text=True)
if "No module named pyflakes" in done.stderr:
    print("  n/a   pyflakes is not installed here")
    sys.exit(0)
lines = (done.stdout + done.stderr).splitlines()
gated = [l for l in lines if GATE.search(l)]
imports = sum(1 for l in lines if "imported but unused" in l)
variables = sum(1 for l in lines if "assigned to but never used" in l)
failed = False
for label, good, detail in (
        ("no undefined name, syntax error, repeated key or redefinition before use", not gated, gated[:5]),
        (f"unused imports do not grow (now {imports}, allowed {MAX_UNUSED_IMPORTS})", imports <= MAX_UNUSED_IMPORTS, ""),
        (f"unused variables do not grow (now {variables}, allowed {MAX_UNUSED_VARIABLES})", variables <= MAX_UNUSED_VARIABLES, "")):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + ("" if good else f" ({detail})"))
    failed = failed or not good
print("LINT RATCHET TESTS FAILED" if failed else "ALL LINT RATCHET TESTS PASSED")
sys.exit(1 if failed else 0)
