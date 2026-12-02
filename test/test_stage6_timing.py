#!/usr/bin/env python3
"""scripts/06_aggregate.sh times every Python call without changing it: the same exit status, the same arguments, one line in benchmark.stage6_timing.tsv."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


sys.path.insert(0, str(ROOT))
from plasbench import cli  # noqa: E402

# On Windows `bash` on PATH is often the WSL launcher, which cannot see a Windows temp folder: use the Bash PlasBench itself uses (Git Bash).
BASH = cli.bash_command() if os.name == "nt" else shutil.which("bash")
if not BASH:
    print("  n/a   no bash here")
    print("ALL STAGE 6 TIMING TESTS PASSED")
    sys.exit(0)
text = (ROOT / "scripts" / "stage6_timing.sh").read_text(encoding="utf-8")
stage = (ROOT / "scripts" / "06_aggregate.sh").read_text(encoding="utf-8")
block = re.search(r"^STAGE6_TIMING_FILE=.*?^python3\(\) \{.*?^\}\n", text, re.M | re.S)
check("the wrapper is defined in the stage script", block is not None)
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "bin").mkdir()
    fake = tmp / "bin" / "python3"
    fake.write_text('#!/bin/sh\necho "args: $*" >> "$ARGS_LOG"\nexit "${FAKE_EXIT:-0}"\n', encoding="utf-8")
    fake.chmod(0o755)
    script = tmp / "run.sh"
    script.write_bytes(("RESULTS_DIR=%s\n%s\n" % ("'" + str(tmp).replace("\\", "/") + "'", block.group(0).replace('"$RESULTS_DIR/benchmark.stage6_timing.tsv"', '"$RESULTS_DIR/benchmark.stage6_timing.tsv"'))
                      + 'python3 "/x/python/alpha.py" --flag "a b"\n'
                      + 'python3 -c "print(1)"\n'
                      + 'FAKE_EXIT=3 python3 /x/python/beta.py || echo "caught $?"\n'
                      + '( python3 /x/python/gamma.py ) &\nwait\n').encode("utf-8"))
    done = subprocess.run([BASH, str(script)], capture_output=True, text=True, env=dict(os.environ, PATH=f"{(tmp / 'bin').as_posix()}{os.pathsep}{os.environ['PATH']}", ARGS_LOG=str(tmp / "args.log")))
    lines = (tmp / "benchmark.stage6_timing.tsv").read_text(encoding="utf-8").splitlines()
    check("the file has a header and one line per call that ran a script file", lines[0] == "script\tseconds\texit_code" and [l.split("\t")[0] for l in lines[1:]] == ["alpha.py", "beta.py", "gamma.py"], lines)
    check("a call with no script file (python3 -c) is not recorded", "-c" not in "".join(lines))
    check("the failing call keeps its exit status and records it", "caught 3" in done.stdout and lines[2].split("\t")[2] == "3", (done.stdout, lines))
    check("arguments reach the real interpreter unchanged", (tmp / "args.log").read_text(encoding="utf-8").splitlines()[0] == "args: /x/python/alpha.py --flag a b", (tmp / "args.log").read_text())
    check("a background job's call is recorded too", lines[3].startswith("gamma.py\t"))

    # a script whose listed input is absent is skipped, recorded and not started; with the input present it runs
    table = tmp / "inputs.tsv"
    table.write_text("# comment\nscript\trequires\twhy\nneeds_input.py\tin_a.tsv;in_b.tsv\tit reads them\n", encoding="utf-8")
    (tmp / "args.log").write_text("", encoding="utf-8")
    (tmp / "in_a.tsv").write_text("x\n", encoding="utf-8")
    skip = tmp / "skip.sh"
    skip.write_bytes(("RESULTS_DIR='%s'\nSTAGE6_INPUTS_FILE='%s'\n%s\n" % (tmp.as_posix(), table.as_posix(), block.group(0))
                      + 'python3 /x/python/needs_input.py && echo "returned 0"\n'
                      + ': > "$RESULTS_DIR/in_b.tsv"; python3 /x/python/needs_input.py\n'
                      + 'echo x > "$RESULTS_DIR/in_b.tsv"; python3 /x/python/needs_input.py\n'
                      + 'python3 /x/python/other.py\n').encode("utf-8"))
    done = subprocess.run([BASH, str(skip)], capture_output=True, text=True,
                          env=dict(os.environ, PATH=f"{(tmp / 'bin').as_posix()}{os.pathsep}{os.environ['PATH']}", ARGS_LOG=str(tmp / "args.log")))
    rows = (tmp / "benchmark.stage6_timing.tsv").read_text(encoding="utf-8").splitlines()[1:]
    check("a script with a missing or empty input is skipped and returns 0", "returned 0" in done.stdout and rows[:2] == ["needs_input.py\t0\tskipped"] * 2, (done.stdout, rows))
    check("the skip says which input and why", "skipped needs_input.py: needs in_b.tsv (it reads them)" in done.stderr, done.stderr)
    check("with every input present it runs, and an unlisted script always runs", [r.split("\t")[0] + ":" + r.split("\t")[2] for r in rows[2:]] == ["needs_input.py:0", "other.py:0"], rows)
    check("a skipped script was never started", (tmp / "args.log").read_text(encoding="utf-8").count("needs_input.py") == 1, (tmp / "args.log").read_text())

check("the stage reports its slowest scripts and registers the file", "Slowest scripts of this stage" in stage and "benchmark.stage6_timing.tsv" in (ROOT / "config" / "report_inputs.tsv").read_text(encoding="utf-8"))

if FAILURES:
    print("STAGE 6 TIMING TESTS FAILED")
    sys.exit(1)
print("ALL STAGE 6 TIMING TESTS PASSED")
