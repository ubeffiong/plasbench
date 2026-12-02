#!/usr/bin/env python3
"""A scale guard: 500 synthetic isolates by four tools go through the aggregation, the evidence analyses and the decision summary inside generous time ceilings,
and the leaderboard still counts every isolate. It is not a benchmark of speed (the ceilings are 15 to 30 times what an ordinary machine needs, so CI machines pass);
it catches an algorithm that has become quadratic or an analysis that loads the whole cohort once per isolate.

Measured on the maintainer's machine for the aggregation alone: 100 isolates 1.0 s, 500 isolates 4.8 s, 2,000 isolates 19.1 s (docs/PERFORMANCE_AUDIT.md).
"""

import csv
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import test_prior_work_analyses as fixture  # noqa: E402

FAILURES = []
N, TOOLS = 500, ("mob_recon", "plasbin_flow", "gplas2_mob", "plsmd")
CEILINGS = {"aggregate_results.py": 120, "evidence_status.py": 120, "decision_summary.py": 120}


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


rng = random.Random(5)
with tempfile.TemporaryDirectory() as tmp:
    results = Path(tmp) / "results"
    results.mkdir()
    scores, status, sheet, provenance = [], [], [], []
    for i in range(N):
        sample = f"s{i:04d}"
        sheet.append({"sample_id": sample, "organism": f"Species {i % 5} sp.", "bioproject": f"PRJ{i % 60}", "sample_origin": "clinical"})
        provenance.append({"sample": sample, "reference_tier": "1", "evaluation_independence": "independent", "base_level_metrics_valid": "yes"})
        for k, tool in enumerate(TOOLS):
            failed = rng.random() < 0.03
            status.append({"sample": sample, "tool": tool, "status": "failed" if failed else "completed", "prediction_fasta": "", "reason": "exit_code=1" if failed else ""})
            if not failed:
                value = min(1.0, max(0.0, rng.gauss(0.85 - 0.05 * k, 0.08)))
                scores.append({"sample": sample, "tool": tool, "analysis_track": "short_read", "precision": value, "recall": value, "f1": value, "strict_precision": value,
                               "lw_bin_f1": value, "lw_bin_f1_strict": value * 0.9, "bin_f1": value, "bin_dissimilarity": round(1 - value, 3), "true_plasmid_count": 2})
    fixture.table(results / "scores.tsv", fixture.SCORE_FIELDS, scores)
    fixture.table(results / "tool_status.tsv", ["sample", "tool", "status", "prediction_fasta", "reason"], status)
    fixture.table(results / "samples.tsv", fixture.SHEET_FIELDS, sheet)
    fixture.table(results / "benchmark.truth_provenance.tsv", fixture.PROV_FIELDS, provenance)

    def timed(script, *args):
        start = time.time()
        done = subprocess.run([sys.executable, str(ROOT / "python" / script), *map(str, args)], capture_output=True, text=True)
        seconds = time.time() - start
        check(f"{script} finishes with exit 0 in {seconds:.1f} s (ceiling {CEILINGS[script]} s)", done.returncode == 0 and seconds < CEILINGS[script], (done.returncode, done.stderr[-300:]))
        return seconds

    timed("aggregate_results.py", "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv", "--sample-sheet", results / "samples.tsv",
          "--truth-provenance", results / "benchmark.truth_provenance.tsv", "--out-prefix", results / "benchmark")
    board = list(csv.DictReader(open(results / "benchmark.leaderboard.tsv", newline="", encoding="utf-8"), delimiter="\t"))
    check("the leaderboard has every tool and counts every isolate", {r["tool"] for r in board} == set(TOOLS) and all(int(r["n_completed"]) + int(r["n_failed"]) == N for r in board),
          [(r["tool"], r["n_completed"], r["n_failed"]) for r in board])
    timed("evidence_status.py", "--results-dir", results)
    timed("decision_summary.py", "--results-dir", results)
    rows = list(csv.DictReader(open(results / "benchmark.decision.tsv", newline="", encoding="utf-8"), delimiter="\t"))
    check("the decision summary has a row for every tool, under the task its registry entry names", {r["tool"] for r in rows} == set(TOOLS), {r["tool"] for r in rows})

if FAILURES:
    print("SCALE TESTS FAILED")
    sys.exit(1)
print("ALL SCALE TESTS PASSED")
