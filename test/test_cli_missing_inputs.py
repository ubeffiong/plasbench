#!/usr/bin/env python3
"""A command asked about something that is not there says so and exits non-zero; it does not create it or report success."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

with tempfile.TemporaryDirectory() as tmp:
    env = dict(os.environ, PLASBENCH_WORKSPACE=str(Path(tmp) / "ws"), PYTHONPATH=str(ROOT))
    run = lambda *a: subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), *a], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
    for command in (("databases", "status", "nosuchdb"), ("status", "--study", "nostudy"),
                    ("logs", "--study", "nostudy"), ("results", "show", "--study", "nostudy"), ("report", "--study", "nostudy", "--no-report-prompt")):
        done = run(*command)
        text = (done.stdout + done.stderr).lower()
        assert done.returncode == 2 and "traceback" not in text and ("no study named" in text or "nosuchdb" in text), (command, done.returncode, text[-400:])
    assert not (Path(tmp) / "ws" / "nostudy").exists(), "asking about a study must not create it"
    # troubleshoot with a log or text explains it, instead of ignoring the option and listing everything
    done = run("troubleshoot", "--text", "No space left on device")
    assert "symptom" not in done.stdout.lower()[:200] and "space" in done.stdout.lower() and done.stdout.count("diagnose:") < 3, done.stdout[:600]
    done = run("run", "--write-script", str(Path(tmp) / "job.sh"), "--cleanup", "reads")
    assert done.returncode == 2 and "--write-script" in done.stderr and not (Path(tmp) / "job.sh").exists(), (done.returncode, done.stderr[-300:])
print("PASS: missing inputs are reported, and dropped options are refused")
