#!/usr/bin/env python3
"""`plasbench coverage`: which taxa the cohorts hold enough truth for, so that a benchmark conclusion can apply to them.

Per species, genus, family or phylum it counts isolates, isolates whose truth is independent of the benchmark reads
(python/truth_provenance.py independence()) and their independent studies. A taxon meets the gate when it holds at least
RECOMMENDATION_MIN_SAMPLES (default 5) isolates AND at least that many with independent truth. A study is the sheet's cluster_key, else
bioproject; isolates with neither share one unknown study, so a missing value never adds independence (the rule of python/is_census.py).

This counts what the sheets hold. It says nothing about how any tool performed: that needs a run. It reads sheets only, changes no score
or rank, and uses the standard library only. Lineage above genus comes from config/taxon_lineage.tsv.
"""

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from plasbench_common import read_tsv_rows, species_name  # noqa: E402
from truth_provenance import independence  # noqa: E402

RANKS = ("species", "genus", "family", "phylum")
UNKNOWN_STUDY = "unknown_study"
DEFAULT_MIN_SAMPLES = 5
LINEAGE = ROOT / "config" / "taxon_lineage.tsv"


def min_samples():
    try:
        return max(1, int(os.environ.get("RECOMMENDATION_MIN_SAMPLES", DEFAULT_MIN_SAMPLES)))
    except ValueError:
        return DEFAULT_MIN_SAMPLES


def load_lineage(*paths):
    """{genus: (family, phylum)}; later files override earlier ones."""
    lineage = {}
    for path in paths:
        for row in read_tsv_rows(path, missing=list) if path else []:
            genus = (row.get("genus") or "").strip()
            if genus:
                lineage[genus.lower()] = ((row.get("family") or "").strip(), (row.get("phylum") or "").strip())
    return lineage


def load_isolates(sheets, lineage):
    """One record per sheet row that names an organism. Rows repeated across sheets count once (by sample_id)."""
    seen, out = set(), []
    for sheet in sheets:
        for row in read_tsv_rows(sheet):
            organism = (row.get("organism") or "").strip()
            sample = (row.get("sample_id") or "").strip()
            if not organism or (sample and sample in seen):
                continue
            seen.add(sample)
            genus = organism.replace("[", "").replace("]", "").split()[0]
            family, phylum = lineage.get(genus.lower(), ("", ""))
            label, _why = independence((row.get("truth_assembly_strategy") or "").strip(), (row.get("truth_polish_reads") or "").strip())
            out.append({"sample": sample, "species": species_name(organism, single_word=False), "genus": genus, "family": family, "phylum": phylum,
                        "study": (row.get("cluster_key") or row.get("bioproject") or "").strip() or UNKNOWN_STUDY, "independence": label})
    return out


def coverage(isolates, rank="genus", minimum=None):
    """(rows, unranked): every taxon of `rank` with its counts, best-served first, and the number of isolates with no name at that rank."""
    minimum = minimum or min_samples()
    groups = {}
    unranked = 0
    for iso in isolates:
        if iso[rank]:
            groups.setdefault(iso[rank], []).append(iso)
        else:
            unranked += 1
    rows = []
    for name, group in groups.items():
        indep = [i for i in group if i["independence"] == "independent"]
        rows.append({"taxon": name, "isolates": len(group), "independent_isolates": len(indep), "independent_studies": len({i["study"] for i in indep}),
                     "gate_met": len(group) >= minimum and len(indep) >= minimum})
    rows.sort(key=lambda r: (-r["independent_isolates"], -r["isolates"], r["taxon"]))
    return rows, unranked


def report(rank="genus", sheets=None, lineage_file=None, minimum=None, top=0):
    lineage = load_lineage(LINEAGE, lineage_file)
    isolates = load_isolates(sheets or [ROOT / "cohorts" / "public-v4.tsv"], lineage)
    rows, unranked = coverage(isolates, rank, minimum)
    return {"rank": rank, "minimum": minimum or min_samples(), "taxa": len(rows), "served": sum(1 for r in rows if r["gate_met"]),
            "isolates": len(isolates), "unranked": unranked, "rows": rows[:top] if top else rows}


def render(result):
    lines = [f"Cohort coverage by {result['rank']}: {result['served']} of {result['taxa']} taxa meet the gate "
             f"({result['minimum']} isolates and {result['minimum']} with independent truth); {result['isolates']} isolates read.", "",
             f"  {'taxon':<34}{'isolates':>9}{'independent':>12}{'indep. studies':>15}  gate"]
    for r in result["rows"]:
        lines.append(f"  {r['taxon'][:33]:<34}{r['isolates']:>9}{r['independent_isolates']:>12}{r['independent_studies']:>15}  {'met' if r['gate_met'] else 'NOT met'}")
    if result["unranked"]:
        lines += ["", f"  {result['unranked']} isolate(s) have no {result['rank']} name (see config/taxon_lineage.tsv) and are not counted above."]
    return "\n".join(lines) + "\n"


def command(args):
    """`plasbench coverage`; args is the parsed command line."""
    try:
        sheets = [Path(s) for s in args.samples or []]
        for name in args.cohort or []:
            path = ROOT / "cohorts" / f"{name}.tsv"
            if not path.is_file():
                raise ValueError(f"cohort {name} not found: {path}")
            sheets.append(path)
        missing = [str(s) for s in sheets if not s.is_file()]
        if missing:
            raise ValueError(f"sample sheet not found: {', '.join(missing)}")
        result = report(args.rank, sheets, args.lineage, args.min_samples, args.top)
    except ValueError as err:
        sys.stderr.write(f"error: {err}\n")
        return 2
    sys.stdout.write(json.dumps(result, indent=2) + "\n" if args.json else render(result))
    return 0
