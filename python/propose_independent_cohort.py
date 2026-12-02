#!/usr/bin/env python3
"""
propose_independent_cohort.py -- a proposed cohort of isolates whose truth does not depend on the reads the tools are tested on.

From a cohort sheet (default cohorts/public-v4.tsv) it keeps the isolates whose truth was assembled from long reads alone and not polished with any reads
(truth_assembly_strategy long_read_only, truth_polish_reads none), that passed the read pre-check and have reads and at least one plasmid. It then takes the species that
have enough independent studies (BioProjects) for a species-level headline (MIN_SPECIES_CLUSTERS, 20) and picks up to PER_STUDY isolates per study, so that no study
dominates. The pick inside a study is by a fixed hash of the sample id, so the same sheet always gives the same cohort; nothing is chosen by how a tool performs.

  python python/propose_independent_cohort.py [--sheet cohorts/public-v4.tsv] [--out cohorts/proposed-independent-v1.tsv] [--per-study 2] [--min-studies 20]

It writes the sheet, and prints what the cohort can and cannot support (species, studies, isolation-source categories left unclassified, years). It proposes; a person
confirms the sheet before any run, and registration is a separate step (docs/PROTOCOL_REGISTRATION.md). Standard library only.
"""

import argparse
import csv
import hashlib
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


from plasbench_common import species_name  # noqa: E402
from resampling import MIN_SPECIES_CLUSTERS  # noqa: E402


def species_of(organism):
    return species_name(organism)


def read_sheet(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="\t"))


def independent(row):
    return (row.get("truth_assembly_strategy") == "long_read_only" and row.get("truth_polish_reads") == "none" and row.get("qc_precheck") in ("pass", "")
            and bool((row.get("sra_run") or "").strip()) and (row.get("assembly_plasmid_count") or "0") not in ("", "0"))


def order_key(row):
    return hashlib.sha256((row.get("sample_id") or "").encode()).hexdigest()


def propose(rows, per_study=2, min_studies=MIN_SPECIES_CLUSTERS):
    """(chosen rows, {species: studies}) : species with at least `min_studies` studies among the independent isolates, up to `per_study` per study."""
    pool = [r for r in rows if independent(r) and (r.get("bioproject") or "").strip()]
    studies = defaultdict(set)
    for row in pool:
        studies[species_of(row["organism"])].add(row["bioproject"])
    keep = {species for species, found in studies.items() if len(found) >= min_studies}
    by_study = defaultdict(list)
    for row in pool:
        if species_of(row["organism"]) in keep:
            by_study[(species_of(row["organism"]), row["bioproject"])].append(row)
    chosen = []
    for key in sorted(by_study):
        chosen += sorted(by_study[key], key=order_key)[:per_study]
    return chosen, {s: len(studies[s]) for s in sorted(keep)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sheet", default=str(ROOT / "cohorts" / "public-v4.tsv"))
    parser.add_argument("--out", default=str(ROOT / "cohorts" / "proposed-independent-v1.tsv"))
    parser.add_argument("--per-study", type=int, default=2)
    parser.add_argument("--min-studies", type=int, default=MIN_SPECIES_CLUSTERS)
    args = parser.parse_args(argv)
    rows = read_sheet(args.sheet)
    chosen, species = propose(rows, args.per_study, args.min_studies)
    if not chosen:
        print("no isolate qualifies", file=sys.stderr)
        return 1
    fields = list(rows[0].keys())
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(chosen)
    print(f"{len(chosen)} isolates from {len({r['bioproject'] for r in chosen})} studies -> {args.out}")
    for name, count in species.items():
        print(f"  {name}: {sum(1 for r in chosen if species_of(r['organism']) == name)} isolates, {count} studies")
    print("  isolation source:", dict(Counter(r.get("isolation_source_category") for r in chosen)))
    print("  first read year:", dict(sorted(Counter(r.get("first_read_year") for r in chosen).items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
