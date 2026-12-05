#!/usr/bin/env python3
"""
propose_evaluation_study.py -- the 2,000 isolates of the external Evaluation Study, kept apart from the registered cohort.

From cohorts/public-v4.tsv it removes every isolate of the registered cohort (cohorts/proposed-independent-v1.tsv) and of the trial run, by sample id, assembly
accession, BioSample and read run. It then takes every isolate whose reads first appeared in 2025 or 2026, and fills up to 2,000 with isolates of 2024 whose
assembly was released from July 2024, in the sheet's balance order. Nothing is chosen by how a tool performs.

  python python/propose_evaluation_study.py [--out cohorts/evaluation-study-v1.tsv]

Standard library only.
"""
import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIZE = 2000
KEYS = ("assembly_accession", "biosample", "sra_run")


def read_sheet(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="\t"))


def propose(rows, reserved_ids, size=SIZE):
    """The chosen rows. Raises ValueError when fewer than `size` qualify."""
    reserved = {(key, row[key]) for row in rows if row["sample_id"] in reserved_ids for key in KEYS if row[key]}
    free = [r for r in rows if r["sample_id"] not in reserved_ids and not any((key, r[key]) in reserved for key in KEYS)]
    order = lambda r: (int(r["balance_rank"]), r["sample_id"])
    recent = sorted((r for r in free if r["first_read_year"] in ("2025", "2026")), key=order)
    late = sorted((r for r in free if r["first_read_year"] == "2024" and r["truth_release_date"][:7] >= "2024-07"), key=order)
    chosen = (recent + late)[:size]
    if len(chosen) < size:
        raise ValueError(f"only {len(chosen)} isolates qualify, {size} wanted")
    return chosen


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(ROOT / "cohorts" / "evaluation-study-v1.tsv"))
    args = parser.parse_args(argv)
    rows = read_sheet(ROOT / "cohorts" / "public-v4.tsv")
    reserved = {r["sample_id"] for name in ("cohorts/proposed-independent-v1.tsv", "docs/registration/trial-isolates.tsv") for r in read_sheet(ROOT / name)}
    chosen = propose(rows, reserved)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(chosen)
    print(f"{len(chosen)} isolates -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
