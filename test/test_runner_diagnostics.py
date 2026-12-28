#!/usr/bin/env python3
"""The test runner's diagnostics (test/run_tests.sh, test/pb_env_header.sh): the block that says where a run happened, PB_KEEP_GOING, PB_ONLY,
PB_STATUS_FILE, PB_LOG_FILE and the time limit. Added after a full run on a cluster stopped at the first failure (test 147 of 615) and its log did not say
which commit, computer or session it came from.

The runner is rebuilt in a temporary folder from the real file: everything before the first registered test and everything from the final summary onwards are
kept as they are, and three small fake tests are run in between, so the real setup, `pb_run` and the summary are what is tested."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASH = os.environ.get("PLASBENCH_BASH") or "bash"
failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{str(detail)[:300]}]"))
    if not ok:
        failures.append(name)


script = (HERE / "run_tests.sh").read_text(encoding="utf-8")
first = script.index("for test in test_scoring.py")
last = script.index('if [ "${PB_LIST:-0}" = "1" ]; then exit 0; fi\nsleep 1\n')
check("the runner has the two anchors this test needs", 0 < first < last)

tmp = Path(tempfile.mkdtemp(prefix="pb_runner_diag_"))
try:
    work = tmp / "test"
    work.mkdir()
    shutil.copy(HERE / "pb_env_header.sh", work / "pb_env_header.sh")
    body = ('pb_run bash t_ok.sh\npb_run bash t_fail.sh\npb_run bash t_ok2.sh\n')
    (work / "run_tests.sh").write_text(script[:first] + body + script[last:], encoding="utf-8", newline="\n")
    (work / "t_ok.sh").write_text("echo first test ran\n", newline="\n")
    (work / "t_fail.sh").write_text("echo the failing test ran\nexit 3\n", newline="\n")
    (work / "t_ok2.sh").write_text("echo last test ran\n", newline="\n")
    (work / "t_slow.sh").write_text("sleep 30\n", newline="\n")

    def run(extra_env=None, tests=None):
        if tests is not None:
            (work / "run_tests.sh").write_text(script[:first] + tests + script[last:], encoding="utf-8", newline="\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith("PB_") and k not in ("REQUIRE_NO_SKIPS", "REQUIRE_NO_SKIPS_EXCEPT", "SSH_CONNECTION", "SSH_TTY", "SSH_CLIENT")}
        env.update(extra_env or {})
        done = subprocess.run([BASH, str(work / "run_tests.sh")], capture_output=True, text=True, env=env, timeout=300)
        return done.returncode, done.stdout + done.stderr

    # 1. Without PB_KEEP_GOING a failure still stops the run, and now says which test and its exit code.
    code, out = run()
    check("default: a failing test stops the run with its exit code", code == 3, code)
    check("default: it is named with its exit code", "FAILED: t_fail.sh (exit 3)" in out, out[-400:])
    check("default: the test after it did not run", "last test ran" not in out)
    check("default: the block that says where it ran is printed", "=== PlasBench test run: where it ran ===" in out)

    # 2. Keep going: every test runs, the failure is listed, the exit code is 1, a status file and a log file are written.
    status = tmp / "out" / "status.tsv"
    logfile = tmp / "out" / "run.log"
    code, out = run({"PB_KEEP_GOING": "1", "PB_STATUS_FILE": str(status), "PB_LOG_FILE": str(logfile)})
    check("keep going: exit 1", code == 1, code)
    check("keep going: the test after the failure ran", "last test ran" in out)
    check("keep going: the failure is listed at the end", "FAILED TESTS (1)" in out and "t_fail.sh (FAILED, exit 3" in out, out[-500:])
    check("keep going: it says how to re-run only the failures", 'PB_KEEP_GOING=1 PB_ONLY="NAME NAME"' in out)
    check("keep going: the success line is not printed", "ALL PLASBENCH TESTS PASSED" not in out)
    rows = [line.split("\t") for line in status.read_text().splitlines()] if status.exists() else []
    check("status file: one line per test with name, status, exit code, seconds",
          [r[:3] for r in rows] == [["t_ok.sh", "ok", "0"], ["t_fail.sh", "FAILED", "3"], ["t_ok2.sh", "ok", "0"]] and all(r[3].isdigit() for r in rows), rows)
    logged = logfile.read_text(errors="replace") if logfile.exists() else ""
    check("log file: the whole console log, with the block that says where it ran",
          "=== PlasBench test run: where it ran ===" in logged and "FAILED TESTS (1)" in logged, logged[:200])

    # 3. A test that does not finish is reported by name under the time limit.
    code, out = run({"PB_KEEP_GOING": "1", "PB_TEST_TIMEOUT": "2"}, tests="pb_run bash t_slow.sh\npb_run bash t_ok2.sh\n")
    check("time limit: a hung test is a TIMEOUT by name and the run goes on", "TIMEOUT: t_slow.sh did not finish within 2 s" in out and "last test ran" in out and code == 1, out[-400:])

    # 4. PB_ONLY runs only the named tests (space or comma separated).
    code, out = run({"PB_ONLY": "t_ok2.sh"}, tests="pb_run bash t_ok.sh\npb_run bash t_fail.sh\npb_run bash t_ok2.sh\n")
    check("PB_ONLY: only the named test ran and the run passed", "last test ran" in out and "first test ran" not in out and "the failing test ran" not in out and code == 0, (code, out[-300:]))
    code, out = run({"PB_ONLY": "t_ok.sh,t_ok2.sh"})
    check("PB_ONLY: a comma separated list works", "first test ran" in out and "last test ran" in out and "the failing test ran" not in out and code == 0, (code, out[-300:]))

    # 5. A clean keep-going run still ends in the success line.
    code, out = run({"PB_KEEP_GOING": "1"}, tests="pb_run bash t_ok.sh\npb_run bash t_ok2.sh\n")
    check("keep going, nothing failed: the success line and exit 0", code == 0 and "ALL PLASBENCH TESTS PASSED" in out, (code, out[-300:]))

    # 6. The block says what is needed, and keeps private things out.
    marker_ip = "10.9.8.7"
    code, out = run({"SSH_CONNECTION": f"{marker_ip} 5000 10.9.8.9 22", "SSH_TTY": "/dev/pts/9", "SLURM_JOB_ID": "424242", "SLURM_JOB_NODELIST": "node07"},
                    tests="pb_run bash t_ok.sh\n")
    block = out.split("=== end of where it ran ===")[0]
    for label in ("started (UTC)", "PlasBench ", "git commit", "python3", "computer", "scheduler", "SSH session", "desktop", "programs found", "programs missing", "runner settings"):
        check(f"header: has the line '{label}'", label in block, block[:200])
    check("header: a Slurm job is named", "Slurm job 424242 on node07" in block, block)
    check("header: an SSH session is reported by variable name only", "SSH session     : yes (set: SSH_CONNECTION SSH_TTY)" in block and marker_ip not in out, block)
    home = os.environ.get("HOME", "")
    check("header: the home folder is not printed", not home or home in ("/", "") or home not in block, block)
    code, out = run({}, tests="pb_run bash t_ok.sh\n")
    check("header: without SSH it says no", "SSH session     : no" in out, out[:600])
    listed = subprocess.run([BASH, str(HERE / "run_tests.sh")], capture_output=True, text=True, env={**os.environ, "PB_LIST": "1"}, timeout=120).stdout
    check("PB_LIST=1 prints only test names, no header", "where it ran" not in listed and "test_scoring.py" in listed.splitlines())
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if failures:
    print(f"\nRUNNER DIAGNOSTICS TESTS FAILED: {failures}")
    sys.exit(1)
print("\nALL RUNNER DIAGNOSTICS TESTS PASSED")
