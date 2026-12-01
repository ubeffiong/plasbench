#!/usr/bin/env python3
"""The literature cohorts (python/build_literature_cohorts.py) and the reproduction on a published benchmark's predictions. Offline."""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import build_literature_cohorts as blc  # noqa: E402

failures = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'}: {label}{'' if condition else ' -- ' + str(detail)}")
    if not condition:
        failures.append(label)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader((l for l in handle if l.strip() and not l.startswith("#")), delimiter="\t"))


print("accession lists")
check("a full range", blc.expand_accessions("CP153558-CP153560") == {"CP153558", "CP153559", "CP153560"})
check("an abbreviated range keeps the zero padding", blc.expand_accessions("JAMCDJ010000001-3") == {"JAMCDJ010000001", "JAMCDJ010000002", "JAMCDJ010000003"})
check("single accessions and versions", blc.expand_accessions("CP1.1, CP2") == {"CP1", "CP2"})
try:
    blc.expand_accessions("CP100000-CP999999")
    check("an implausible range is refused", False)
except ValueError:
    check("an implausible range is refused", True)

print("sample linkage and run checks")
record = {"accession": "SAMN1", "attributes": [{"name": "Other BioSample", "value": "SAMEA9"}, {"name": "strain", "value": "SAMEA7"}]}
check("a cross-referenced BioSample links, an unrelated attribute does not", blc.linked_biosamples(record) == {"SAMN1", "SAMEA9"})
run = {"instrument_platform": "ILLUMINA", "library_layout": "PAIRED", "sample_accession": "SAMEA9", "secondary_sample_accession": "ERS1"}
check("a matching paired Illumina run passes", blc.run_problems(run, "SAMEA9", {"ILLUMINA"}, True) == [])
check("a run of another sample, single-end or missing is refused",
      blc.run_problems(run, "SAMEA1", {"ILLUMINA"}, True) and blc.run_problems(dict(run, library_layout="SINGLE"), "SAMEA9", {"ILLUMINA"}, True)
      and blc.run_problems(None, "SAMEA9", {"ILLUMINA"}, True))

print("the shipped cohorts")
for name, self_built in (("pub-connor2025", False), ("pub-teixeira2025-selfbuild", True)):
    rows = read(ROOT / "cohorts" / f"{name}.tsv")
    meta = json.loads((ROOT / "cohorts" / f"{name}.publication.json").read_text(encoding="utf-8"))
    audit = read(ROOT / "cohorts" / "candidates" / f"{name}.audit.tsv")
    check(f"{name}: {len(rows)} unique isolates, as its metadata says",
          len(rows) == meta["isolates"] == len({r["biosample"] for r in rows}) == len({r["sample_id"] for r in rows}))
    check(f"{name}: every candidate is accounted for", len(audit) == meta["candidates"] and sum(a["outcome"] == "included" for a in audit) == len(rows))
    check(f"{name}: tier B, never declared independent", all(r["truth_quality_tier"] == "B" and r["truth_polish_reads"] != "none" for r in rows))
    if self_built:
        check(f"{name}: self-built truth has both runs and no deposited assembly",
              all(r["truth_source"] == "self_assembled_hybrid" and r["long_read_sra_run"] and r["sra_run"] and not r["assembly_accession"] for r in rows))
    else:
        check(f"{name}: a deposited assembly with plasmids and linked read sample for every row",
              all(r["assembly_accession"].startswith(("GCA_", "GCF_")) and int(r["assembly_plasmid_count"]) >= 1 and r["reads_biosample"] and r["sra_run"] for r in rows))

print("reproduction on the published predictions")
table = read(ROOT / "cohorts" / "published" / "teixeira2025.reconstruction.tsv")
leaders = {(r["taxon"], r["scope"], r["weighting"]): r["tool"] for r in table if r["rank_nmi"] == "1"}
check("two taxa, two scopes, two weightings", len(leaders) == 8, leaders)
check("gplas2 leads every variant, as the publication and its response report", set(leaders.values()) == {"gplas2"}, leaders)

if failures:
    print("LITERATURE COHORT TESTS FAILED")
    sys.exit(1)
print("ALL LITERATURE COHORT TESTS PASSED")
