#!/usr/bin/env python3
"""python -m plasbench exits with the command's status (PB-019), and --batch-size 0 or --batch 0 is refused, never a run of the whole cohort (PB-018)."""
import argparse
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from plasbench import batching, cli  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


real = cli.main
cli.main = lambda *a, **k: 3
try:
    runpy.run_module("plasbench", run_name="__main__")
    code = 0
except SystemExit as exc:
    code = exc.code
finally:
    cli.main = real
check("python -m plasbench exits with the command's status", code == 3, code)

for dest in ("batch_size", "batch"):
    args = argparse.Namespace(batch_size=None, batch=None, batches=None, all_batches=False, plan_only=False)
    setattr(args, dest, 0)
    check(f"--{dest.replace('_', '-')} 0 is treated as a batch request", batching.wants_batches(args))
if FAILED:
    sys.exit("FAILED: " + ", ".join(FAILED))
