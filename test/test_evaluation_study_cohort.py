#!/usr/bin/env python3
"""The Evaluation Study sheet is what its script builds, and holds none of the registered or trial isolates."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import propose_evaluation_study as e  # noqa: E402


def check(label, ok):
    print(f"  {'PASS' if ok else 'FAIL'}: {label}")
    assert ok, label


public = e.read_sheet(ROOT / "cohorts" / "public-v4.tsv")
reserved = {r["sample_id"] for name in ("cohorts/proposed-independent-v1.tsv", "docs/registration/trial-isolates.tsv") for r in e.read_sheet(ROOT / name)}
sheet = e.read_sheet(ROOT / "cohorts" / "evaluation-study-v1.tsv")
check("the committed sheet is the script's output", sheet == e.propose(public, reserved))
check("2,000 different isolates", len(sheet) == 2000 == len({r["sample_id"] for r in sheet}))
for key in ("sample_id", "assembly_accession", "biosample", "sra_run"):
    held = {r[key] for r in public if r["sample_id"] in reserved and r[key]}
    check(f"no registered or trial {key}", not held & {r[key] for r in sheet})
print("EVALUATION STUDY COHORT TESTS PASSED")
