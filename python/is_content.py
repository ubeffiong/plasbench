#!/usr/bin/env python3
"""What insertion sequences (IS) the truth plasmids of a run carry (docs/INSERTION_SEQUENCE_PLAN.md, phase 2). Descriptive only.

  python python/is_content.py --data-dir data --samples sheet.tsv --scores results/scores.tsv --out-prefix results/benchmark

Writes <prefix>.is_content.tsv (one row per truth plasmid) and <prefix>.is_diversity.tsv (IS families: all plasmids, and per species).
Nothing is written when no isolate of the run had an IS caller finish (the caller is opt-in), and an older copy is removed.

Rules
  * Blank is "not measured" (no caller finished, chromosome not searched, no AMR caller). It is never zero.
  * Family names are ISEScan's. ISFinder names elements, not families: without ISEScan the family columns are blank.
  * Shannon is -sum(p ln p) and Simpson is 1 - sum(p^2), over IS copies by family. A single plasmid gets them only with at least
    MIN_COPIES_FOR_DIVERSITY copies: with fewer they say more about the count than about the plasmid.
  * Everything is counted on the complete reference. A tool's fragmented prediction is never read here.

It changes no score or ranking. Standard library only.
"""

import argparse
import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import is_census as census  # noqa: E402

MIN_COPIES_FOR_DIVERSITY = 5          # fixed before any result (plan section 7)
CONTENT_FIELDS = ("sample", "sequence_id", "study", "organism", "length", "status", "reason", "callers", "caller_versions", "database",
                  "is_copies", "is_families", "is_elements", "repeated_elements", "elements_shared_with_chromosome", "amr_genes",
                  "amr_genes_near_is", "shannon_families", "simpson_families")
DIVERSITY_FIELDS = ("scope", "name", "n_plasmids", "n_studies", "is_copies", "family_richness", "shannon_families", "simpson_families", "families")


def diversity(counts):
    """(richness, Shannon, Simpson) of a Counter of family copies; blanks when there is no copy."""
    total = sum(counts.values())
    if not total:
        return 0, "", ""
    shares = [n / total for n in counts.values()]
    return len(counts), "%.4f" % (-sum(p * math.log(p) for p in shares) + 0.0), "%.4f" % (1.0 - sum(p * p for p in shares))


def content(samples, data_dir):
    """(plasmid rows, diversity rows, number of isolates measured). `samples` is {sample: (study, organism)}."""
    plasmids, measured = [], 0
    for sample, (study, organism) in sorted(samples.items()):
        isolate, rows, _ = census.census_isolate(sample, study, organism, data_dir)
        if isolate["status"] != "measured":
            plasmids.append({"sample": sample, "study": study, "organism": organism, "status": "not_measured", "reason": isolate["reason"]})
            continue
        measured += 1
        for row in rows:
            families = Counter(name for name in row["_families"] if name)
            row.update(status="measured", reason="", caller_versions=row["_caller_versions"], database=row["_database"], shannon_families="",
                       simpson_families="")
            if sum(families.values()) >= MIN_COPIES_FOR_DIVERSITY:
                _, row["shannon_families"], row["simpson_families"] = diversity(families)
            plasmids.append(row)
    pooled = [r for r in plasmids if r.get("status") == "measured" and "isescan" in r["callers"]]
    groups = [("all", "all plasmids", pooled)] + [("species", name, [r for r in pooled if r["organism"] == name])
                                                  for name in sorted({r["organism"] for r in pooled})]
    table = []
    for scope, name, members in groups:
        if not members:
            continue
        counts = Counter(family for r in members for family in r["_families"] if family)
        richness, shannon, simpson = diversity(counts)
        table.append({"scope": scope, "name": name, "n_plasmids": len(members), "n_studies": len({r["study"] for r in members}),
                      "is_copies": sum(counts.values()), "family_richness": richness, "shannon_families": shannon,
                      "simpson_families": simpson, "families": ";".join("%s:%d" % item for item in sorted(counts.items()))})
    return plasmids, table, measured


def run(data_dir, sheet, scores, out_prefix):
    known = census.read_cohort([sheet]) if sheet and Path(sheet).is_file() else {}
    scored = {(r.get("sample") or "").strip() for r in census.read_tsv(scores)} if scores and Path(scores).is_file() else set(known)
    samples = {s: known.get(s, (census.UNKNOWN_STUDY, "")) for s in scored if s}
    plasmids, table, measured = content(samples, data_dir)
    out, div = Path("%s.is_content.tsv" % out_prefix), Path("%s.is_diversity.tsv" % out_prefix)
    if not measured:
        for path in (out, div):
            if path.is_file():
                path.unlink()
        return 0
    census.write_tsv(out, CONTENT_FIELDS, plasmids)
    census.write_tsv(div, DIVERSITY_FIELDS, table)
    return measured


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--samples", default="", help="the run's sample sheet (study and organism of each isolate)")
    parser.add_argument("--scores", default="", help="scores.tsv: only the isolates of this run are described")
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    measured = run(args.data_dir, args.samples, args.scores, args.out_prefix)
    print("IS content: %d isolate(s) with a finished IS caller%s" % (measured, "" if measured else "; no table written (IS calling was off)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
