#!/usr/bin/env python3
"""Every optional add-on under tools.d/available has a manifest that PlasBench validates, says how far it has been checked, and stays off the search path."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AVAILABLE = ROOT / "tools.d" / "available"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


tools = sorted(p.name for p in AVAILABLE.iterdir() if (p / "plasbench-tool.ini").is_file())
check("the known add-ons are there", {"gplascc", "hyasp", "scapp", "plasclass", "plasmidfinder", "recycler"} <= set(tools), tools)
# An empty home, so an add-on a developer really installed under ~/.plasbench/tools
# cannot be read as a second definition of the same tool.
EMPTY_HOME = tempfile.mkdtemp()
env = dict(os.environ, PLASBENCH_TOOLS_PATH=str(AVAILABLE), HOME=EMPTY_HOME, USERPROFILE=EMPTY_HOME)
for name in tools:
    text = (AVAILABLE / name / "plasbench-tool.ini").read_text(encoding="utf-8")
    check(f"{name}: says how far it has been checked", "STATUS" in text.upper(), "no STATUS line")
    check(f"{name}: is not on the default search path", not (ROOT / "tools.d" / name).exists())
    done = subprocess.run([sys.executable, "-m", "plasbench", "tools", "validate", name], capture_output=True, text=True, cwd=ROOT, env=env)
    check(f"{name}: plasbench tools validate accepts it", done.returncode == 0, (done.stdout + done.stderr)[-300:])
if FAILURES:
    print("FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ADD-ON MANIFEST TESTS PASSED")
