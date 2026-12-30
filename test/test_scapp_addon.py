#!/usr/bin/env python3
"""The SCAPP add-on (tools.d/available/scapp): the manifest is valid, says what it is, and is not on the search path."""
import os
import subprocess
import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "tools.d" / "available" / "scapp"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


text = (FOLDER / "plasbench-tool.ini").read_text(encoding="utf-8")
check("the add-on exists", (FOLDER / "plasbench-tool.ini").is_file())
check("it names its task as sequence reassembly, not binning (its cycles are not PlasBench contigs)", "task = sequence_reassembly" in text and "format = plasmid_fasta" in text)
check("it assembles with SPAdes first, because SCAPP needs the FASTG graph", "spades.py" in text and "assembly_graph.fastg" in text)
check("it says it is not validated beyond one run", "STATUS:" in text and "validation run" in text)
check("it is not in the default tool folder", not (ROOT / "tools.d" / "scapp").exists())
done = subprocess.run([sys.executable, "-m", "plasbench", "tools", "validate", "scapp"], capture_output=True, text=True, cwd=ROOT,
                      env=dict(os.environ, PLASBENCH_TOOLS_PATH=str(FOLDER.parent), HOME=tempfile.mkdtemp(), USERPROFILE=tempfile.mkdtemp()))   # an empty home: an add-on installed on this machine must not shadow the one under test
check("plasbench tools validate accepts the manifest", done.returncode == 0, (done.stdout + done.stderr)[-300:])
if FAILURES:
    print("FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("SCAPP ADD-ON TESTS PASSED")
