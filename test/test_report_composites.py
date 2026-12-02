#!/usr/bin/env python3
"""The letter grade and the weighted scorecard are opt-in: a default report shows the components side by side and no grade, no scorecard; REPORT_COMPOSITES=1 brings both back."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


def build(env_value):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "results"
        shutil.copytree(ROOT / "results_real_cohort1", folder)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        env.pop("REPORT_COMPOSITES", None)
        if env_value is not None:
            env["REPORT_COMPOSITES"] = env_value
        done = subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), "report", "--results-dir", str(folder)], capture_output=True, text=True, env=env, cwd=str(ROOT))
        assert done.returncode == 0, done.stderr[-400:] + done.stdout[-400:]
        return (folder / "benchmark.report.html").read_text(encoding="utf-8")


default = build(None)
summary = default[default.index("id='summary'"):default.index("</section>", default.index("id='summary'"))]
check("the default summary has no report card and no letter grade", "Report card" not in summary and "class='grade grade-" not in summary)
check("it shows the components side by side and says why there is no grade", "Side by side" in summary and "REPORT_COMPOSITES=1" in summary and "<th>Base F1</th>" in summary and "<th>Grade</th>" not in summary)
check("the weighted scorecard is not in the default report", "id='scorecard'" not in default and "id='scorecard-definitions'" not in default)
check("the figures and the decision section are still there", "id='fig-decision'" in default)
on = build("1")
on_summary = on[on.index("id='summary'"):on.index("</section>", on.index("id='summary'"))]
check("REPORT_COMPOSITES=1 brings back the report card with its grade and the scorecard", "Report card" in on_summary and "class='grade grade-" in on_summary and "id='scorecard'" in on)
check("the setting is documented where it is defined", 'REPORT_COMPOSITES="${REPORT_COMPOSITES:-0}"' in (ROOT / "config" / "config.sh").read_text(encoding="utf-8"))

if FAILURES:
    print("REPORT COMPOSITE TESTS FAILED")
    sys.exit(1)
print("ALL REPORT COMPOSITE TESTS PASSED")
