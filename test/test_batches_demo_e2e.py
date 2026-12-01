#!/usr/bin/env python3
"""End to end on the offline demo cohort: split into two batches, consolidate, and the union equals the unbatched run (scores and leaderboard)."""

import csv
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plasbench import batching  # noqa: E402

DEMO = ROOT / "results_demo"
failures = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'}: {label}{'' if condition else ' -- ' + str(detail)}")
    if not condition:
        failures.append(label)


if not (DEMO / "scores.tsv").is_file() or not (DEMO / "benchmark.leaderboard.tsv").is_file():
    bash = os.environ.get("PLASBENCH_BASH") or "bash"
    done = subprocess.run([bash, "test/run_demo.sh"], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-1500:]

samples = (DEMO / "samples.tsv").read_text(encoding="utf-8").splitlines()
ids = [l.split("\t")[0] for l in samples[1:] if l.strip() and not l.startswith("#")]
check("the demo has several isolates", len(ids) >= 4, ids)

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    bdir = tmp / "study" / "batches"
    plan = batching.ensure_plan(bdir, DEMO / "samples.tsv", len(ids) // 2, "file", "demo", "../results", log=lambda *a: None)
    check("the demo splits into 2 batches", plan["n_batches"] == 2, plan["n_batches"])
    state = batching.State(bdir)
    for entry in plan["batches"]:
        mine = set(batching.batch_ids_from_sheet(bdir / entry["sheet"]))
        res = bdir / entry["id"] / "results"
        res.mkdir(parents=True)
        # what a run of just these isolates leaves: every top-level stage table cut to its isolates, and their folders
        for table in DEMO.glob("*.tsv"):
            if table.name.startswith("benchmark.") or table.name == "samples.tsv":
                continue
            rows = table.read_text(encoding="utf-8").splitlines()
            col = rows[0].split("\t").index("sample") if "sample" in rows[0].split("\t") else None
            if col is None:
                continue
            (res / table.name).write_text("\n".join([rows[0]] + [r for r in rows[1:] if r.split("\t")[col] in mine]) + "\n", encoding="utf-8", newline="")
        for sample in mine:
            shutil.copytree(DEMO / sample, res / sample)
        state.update(entry["id"], state="done", rows=entry["rows"])

    out = bdir.parent / "results"
    done = subprocess.run([sys.executable, str(ROOT / "python" / "consolidate_results.py"), "--batches-dir", str(bdir), "--no-aggregate"], cwd=ROOT, capture_output=True, text=True)
    check("consolidation succeeds", done.returncode == 0, done.stdout + done.stderr)
    for name in ("scores.tsv", "tool_status.tsv"):
        a = sorted((DEMO / name).read_text(encoding="utf-8").splitlines())
        b = sorted((out / name).read_text(encoding="utf-8").splitlines())
        check(f"consolidated {name} has exactly the unbatched rows", a == b, (len(a), len(b)))
    check("consolidated scores.tsv is byte-identical (isolates keep sheet order)", (DEMO / "scores.tsv").read_bytes() == (out / "scores.tsv").read_bytes())
    check("every isolate folder is there", all((out / s / "truth.tsv").is_file() for s in ids))

    # stage 6's first step on the union and on the unbatched run: the leaderboard must agree
    def leaderboard(scores, status, sheet, prefix):
        cmd = [sys.executable, str(ROOT / "python" / "aggregate_results.py"), "--scores", str(scores), "--tool-status", str(status), "--sample-sheet", str(sheet),
               "--truth-provenance", str(DEMO / "benchmark.truth_provenance.tsv"), "--out-prefix", str(prefix)]
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    ref = leaderboard(DEMO / "scores.tsv", DEMO / "tool_status.tsv", DEMO / "samples.tsv", tmp / "ref")
    uni = leaderboard(out / "scores.tsv", out / "tool_status.tsv", out / "samples.tsv", tmp / "uni")
    check("aggregation runs on both", ref.returncode == 0 and uni.returncode == 0, (ref.stderr[-500:], uni.stderr[-500:]))
    check("the leaderboard of the union equals the unbatched leaderboard", (tmp / "ref.leaderboard.tsv").read_bytes() == (tmp / "uni.leaderboard.tsv").read_bytes())

print("ALL BATCH END-TO-END TESTS PASSED" if not failures else "BATCH END-TO-END TESTS FAILED: " + "; ".join(failures))
sys.exit(1 if failures else 0)
