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
# The replicon typing of its reference plasmids (docs/evaluation_study_replicon_types) agrees with this sheet.
import csv  # noqa: E402

typing_dir = ROOT / "docs" / "evaluation_study_replicon_types"
sheet_accessions = {a.strip() for r in sheet for a in r["plasmid_accessions"].replace(";", ",").split(",") if a.strip()}
listed = {line.split("	")[0] for line in (typing_dir / "accessions_isolates_species_bioprojects.tsv").read_text().splitlines() if line}
check("the typing lists exactly the sheet's reference plasmids", listed == sheet_accessions)
with open(typing_dir / "mob_typer_results.tsv", newline="") as fh:
    typed = list(csv.DictReader(fh, delimiter="	"))
with_type = [r for r in typed if r["rep_type(s)"] not in ("-", "")]
check("the typing has a row for each plasmid it typed", len({r["sample_id"].split()[0] for r in typed}) == len(typed))
readme = (typing_dir / "README.md").read_text()
check("the README's counts are the tables' counts", f"{len(typed):,} of {len(sheet_accessions):,} sequences typed; {len(with_type):,}" in readme)
scripts = [(typing_dir / s).read_text() for s in ("1_download_and_type_first_attempt.sh", "2_type_sequences_up_to_1Mb.sh")]
check("the scripts carry no personal path", not any(p in s for s in scripts for p in ("/Users/", "/home/")))
print("EVALUATION STUDY COHORT TESTS PASSED")
