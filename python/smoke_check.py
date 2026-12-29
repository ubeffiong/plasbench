#!/usr/bin/env python3
"""A few-minute check a tool author runs before opening a pull request.

Runs, in order, `plasbench tools validate <tool>` (every manifest problem with its fix; only when
--tool is given) and `plasbench demo` (the offline synthetic scoring and report), prints PASS or FAIL
per step with its time, and exits 1 on the first failure. It needs no cohort and no network and does
not rank anything: it shows that the tool's manifest is well formed and that the pipeline still runs.
A full cohort run is a separate, release-time step. --budget-seconds fails a step that takes longer
than the budget (default 600). Standard library only.
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def steps_for(tool, skip_demo):
    steps = []
    if tool:
        steps.append((f"validate {tool}", [sys.executable, "-m", "plasbench", "tools", "validate", tool]))
    if not skip_demo:
        steps.append(("demo", [sys.executable, "-m", "plasbench", "demo", "--no-report-prompt"]))
    return steps


def run_steps(steps, budget, cwd=ROOT, out=print):
    """Run each (name, command); return 0 when all pass, else 1 (stops at the first failure)."""
    if not steps:
        out("nothing to check: give --tool, or leave the demo on")
        return 2
    for name, command in steps:
        started = time.monotonic()
        try:
            done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=budget)
            code, tail = done.returncode, (done.stdout + done.stderr).strip().splitlines()[-5:]
        except subprocess.TimeoutExpired:
            code, tail = -1, [f"over the {budget:.0f}-second budget"]
        except OSError as exc:
            code, tail = -1, [str(exc)]
        seconds = time.monotonic() - started
        out(f"{'PASS' if code == 0 else 'FAIL'}  {name}  ({seconds:.0f} s)")
        if code != 0:
            for line in tail:
                out(f"      {line}")
            return 1
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tool", help="a tool manifest to validate (tools.d/<name> or a name on the search path)")
    ap.add_argument("--skip-demo", action="store_true")
    ap.add_argument("--budget-seconds", type=float, default=600)
    args = ap.parse_args(argv)
    return run_steps(steps_for(args.tool, args.skip_demo), args.budget_seconds)


if __name__ == "__main__":
    sys.exit(main())
