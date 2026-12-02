#!/usr/bin/env python3
"""Golden outputs of the offline synthetic demo (results_demo) and its run record.

The demo is deterministic, so what it scores must not change unnoticed: the leaderboard's key columns are compared with test/golden/demo_leaderboard_core.tsv. A deliberate
change to scoring is accepted with `python3 test/test_demo_golden.py --regenerate` and a line in CHANGELOG.md. The demo must also leave the same run record a real run does:
stage timing, disk use, and a manifest that satisfies config/manifest_contract.tsv. Skips (exit 0) when results_demo has not been built.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import manifest_contract  # noqa: E402

DEMO = ROOT / "results_demo"
GOLDEN = ROOT / "test" / "golden" / "demo_leaderboard_core.tsv"
KEYS = ("rank", "analysis_track", "task", "tool", "n_samples", "n_completed", "n_failed", "ranking_metric", "ranking_score", "is_baseline")
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def current():
    with open(DEMO / "benchmark.leaderboard.core.tsv", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    return [[r.get(k, "") for k in KEYS] for r in rows]


def main():
    if not (DEMO / "benchmark.leaderboard.core.tsv").is_file():
        print("SKIP: results_demo is not built (bash test/run_demo.sh)")
        return 0
    rows = current()
    if "--regenerate" in sys.argv:
        GOLDEN.parent.mkdir(exist_ok=True)
        GOLDEN.write_text("\n".join("\t".join(["\t".join(KEYS)] if False else r) for r in [list(KEYS)] + rows) + "\n", encoding="utf-8")
        print(f"wrote {GOLDEN}")
        return 0
    golden = [line.split("\t") for line in GOLDEN.read_text(encoding="utf-8").splitlines()]
    check("golden file has the expected columns", golden and golden[0] == list(KEYS), golden[:1])
    check("the demo leaderboard equals the golden file (scores, ranks, counts)", golden[1:] == rows, f"golden={golden[1:3]} now={rows[:2]}")
    print("run record of the demo")
    check("stage timing is recorded", (DEMO / "benchmark.stage6_timing.tsv").is_file() and len((DEMO / "benchmark.stage6_timing.tsv").read_text().splitlines()) > 3)
    check("disk use is recorded", (DEMO / "disk_usage.tsv").is_file())
    manifest = json.loads((DEMO / "run_manifest.json").read_text(encoding="utf-8"))
    check("manifest carries run_id and scoring_version", bool(manifest.get("run_id")) and bool(manifest.get("scoring_version")))
    check("manifest keeps the demo's own keys", "synthetic" in manifest and "tools" in manifest, sorted(manifest))
    problems = manifest_contract.check(manifest, True)
    check("manifest satisfies the manifest contract", not problems, problems)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
