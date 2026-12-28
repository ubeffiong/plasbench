#!/usr/bin/env python3
"""Truth evidence ledger: three separate questions per replicon, who decided what, and where reviewers disagree.

One row is one reviewer's decision about one replicon. A replicon may have several rows (several reviewers, or the same reviewer
later). The ledger keeps three questions apart, because an answer to one is not an answer to another:

  sequence_present   is this sequence real and complete?              confirmed | likely | uncertain
  plasmid_status     is it a plasmid rather than chromosome?          plasmid | chromosome | integrated | ambiguous
  topology           is its molecule-level closure known?             closed_circular | linear | unknown

with `ambiguity_flags` (a comma list from chromid, integrated_element, multimer, collapsed_repeat, cointegrate, review),
`technologies` (comma list, for example illumina,nanopore) and `independent_technologies` (how many of them are independent of the
benchmark's own reads). Columns: sample_id, replicon_id, reviewer, decided_utc, sequence_present, plasmid_status, topology,
ambiguity_flags, technologies, independent_technologies, notes.

For each replicon the latest row of each reviewer is used. The consensus answer to a question is the one every reviewer gave; if they
differ the answer is `disagreement`. The tier is

  confident          every question answered without disagreement, sequence confirmed, a plasmid or chromosome (not ambiguous), no
                     ambiguity flag, at least two independent technologies
  single_technology  as above but fewer than two independent technologies
  review             ambiguous, flagged, uncertain or only `likely`
  disagreement       reviewers differ on a question

Outputs: the per-replicon table (--out), the replicons that are not confident with the alternatives a scorer should try (--variants-out,
for score_under_variants and truth_region.py), the share of replicons and bases per tier, and reviewer agreement as Cohen's kappa for each
question (--agreement-out; pairs of reviewers who both judged at least --min-shared replicons). Standard library only. It never changes a
score; it describes how much of the truth is trusted.
"""
import argparse
import csv
import itertools
import os
import sys
from collections import defaultdict

COLUMNS = ("sample_id", "replicon_id", "reviewer", "decided_utc", "sequence_present", "plasmid_status", "topology",
           "ambiguity_flags", "technologies", "independent_technologies", "notes")
ALLOWED = {"sequence_present": {"confirmed", "likely", "uncertain"},
           "plasmid_status": {"plasmid", "chromosome", "integrated", "ambiguous"},
           "topology": {"closed_circular", "linear", "unknown"}}
FLAGS = {"chromid", "integrated_element", "multimer", "collapsed_repeat", "cointegrate", "review"}
QUESTIONS = ("sequence_present", "plasmid_status", "topology")
TIERS = ("confident", "single_technology", "review", "disagreement")
OUT_FIELDS = ("sample_id", "replicon_id", "reviewers", "sequence_present", "plasmid_status", "topology", "flags", "independent_technologies", "tier")
VARIANT_FIELDS = ("sample_id", "replicon_id", "tier", "alternatives")
AGREEMENT_FIELDS = ("question", "reviewer_a", "reviewer_b", "replicons", "agreement", "kappa")


def read_ledger(path):
    rows, errors = [], []
    with open(path, newline="", encoding="utf-8") as handle:
        lines = (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
        reader = csv.DictReader(lines, delimiter="\t")
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"ledger lacks columns: {', '.join(missing)}")
        for n, row in enumerate(reader, start=2):
            where = f"row {n} ({row.get('sample_id')}/{row.get('replicon_id')})"
            for q in QUESTIONS:
                if row[q] not in ALLOWED[q]:
                    errors.append(f"{where}: {q} {row[q]!r} is not one of {sorted(ALLOWED[q])}")
            flags = {f for f in (row["ambiguity_flags"] or "").split(",") if f.strip() and f.strip() != "none"}
            flags = {f.strip() for f in flags}
            if flags - FLAGS:
                errors.append(f"{where}: unknown ambiguity flag(s) {sorted(flags - FLAGS)}")
            try:
                independent = int(row["independent_technologies"])
                if independent < 0:
                    raise ValueError
            except ValueError:
                errors.append(f"{where}: independent_technologies must be a whole number")
                independent = 0
            if not row["reviewer"].strip():
                errors.append(f"{where}: reviewer is empty")
            row = dict(row)
            row["_flags"], row["_independent"] = flags, independent
            rows.append(row)
    return rows, errors


def latest_per_reviewer(rows):
    """{(sample, replicon): {reviewer: row}} keeping each reviewer's latest decided_utc (file order breaks ties)."""
    out = defaultdict(dict)
    for row in rows:
        key = (row["sample_id"], row["replicon_id"])
        current = out[key].get(row["reviewer"])
        if current is None or row["decided_utc"] >= current["decided_utc"]:
            out[key][row["reviewer"]] = row
    return out


def consensus(per_reviewer, question):
    answers = {r[question] for r in per_reviewer.values()}
    return next(iter(answers)) if len(answers) == 1 else "disagreement"


def tier_of(per_reviewer):
    answers = {q: consensus(per_reviewer, q) for q in QUESTIONS}
    flags = set().union(*(r["_flags"] for r in per_reviewer.values()))
    independent = min(r["_independent"] for r in per_reviewer.values())
    if "disagreement" in answers.values():
        tier = "disagreement"
    elif (answers["sequence_present"] != "confirmed" or answers["plasmid_status"] in ("ambiguous", "integrated") or flags):
        tier = "review"
    elif independent < 2:
        tier = "single_technology"
    else:
        tier = "confident"
    return answers, flags, independent, tier


def alternatives(per_reviewer, answers, tier):
    """What a scorer should try for a replicon that is not confident."""
    if tier == "confident":
        return []
    if answers["plasmid_status"] in ("plasmid", "chromosome") and tier == "single_technology":
        return [answers["plasmid_status"]]
    seen = {r["plasmid_status"] for r in per_reviewer.values()} - {"ambiguous", "integrated"}
    options = sorted(seen | {"plasmid", "chromosome"}) if (answers["plasmid_status"] in ("ambiguous", "integrated", "disagreement") or tier == "review") else sorted(seen)
    if answers["sequence_present"] in ("likely", "uncertain", "disagreement"):
        options.append("absent")
    return options


def summarise(rows):
    grouped = latest_per_reviewer(rows)
    table, variants = [], []
    for (sample, replicon), per_reviewer in sorted(grouped.items()):
        answers, flags, independent, tier = tier_of(per_reviewer)
        table.append({"sample_id": sample, "replicon_id": replicon, "reviewers": len(per_reviewer), **answers,
                      "flags": ",".join(sorted(flags)) or "none", "independent_technologies": independent, "tier": tier})
        alts = alternatives(per_reviewer, answers, tier)
        if tier != "confident":
            variants.append({"sample_id": sample, "replicon_id": replicon, "tier": tier, "alternatives": ",".join(alts)})
    return table, variants


def cohen_kappa(a, b):
    n = len(a)
    if n == 0:
        return None, None
    observed = sum(x == y for x, y in zip(a, b)) / n
    labels = set(a) | set(b)
    expected = sum((a.count(l) / n) * (b.count(l) / n) for l in labels)
    if expected >= 1.0:
        return observed, None  # both always gave the one same label: kappa is undefined
    return observed, (observed - expected) / (1 - expected)


def agreement(rows, min_shared):
    grouped = latest_per_reviewer(rows)
    reviewers = sorted({r for per in grouped.values() for r in per})
    out = []
    for question in QUESTIONS:
        for ra, rb in itertools.combinations(reviewers, 2):
            shared = [per for per in grouped.values() if ra in per and rb in per]
            if len(shared) < min_shared:
                continue
            obs, kappa = cohen_kappa([p[ra][question] for p in shared], [p[rb][question] for p in shared])
            out.append({"question": question, "reviewer_a": ra, "reviewer_b": rb, "replicons": len(shared),
                        "agreement": f"{obs:.4f}", "kappa": "" if kappa is None else f"{kappa:.4f}"})
    return out


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ledger", required=True, help="the ledger TSV (see the columns above)")
    ap.add_argument("--out", default="benchmark.truth_ledger.tsv")
    ap.add_argument("--variants-out", default="benchmark.truth_ledger_variants.tsv")
    ap.add_argument("--agreement-out", default="benchmark.truth_ledger_agreement.tsv")
    ap.add_argument("--min-shared", type=int, default=5, help="replicons two reviewers must both judge for a kappa (default 5)")
    args = ap.parse_args(argv)
    try:
        rows, errors = read_ledger(args.ledger)
    except (OSError, ValueError) as exc:
        print(f"cannot read the ledger: {exc}", file=sys.stderr)
        return 2
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    table, variants = summarise(rows)
    write(args.out, OUT_FIELDS, table)
    write(args.variants_out, VARIANT_FIELDS, variants)
    write(args.agreement_out, AGREEMENT_FIELDS, agreement(rows, args.min_shared))
    counts = {t: sum(r["tier"] == t for r in table) for t in TIERS}
    print(f"{len(table)} replicons: " + ", ".join(f"{t} {counts[t]}" for t in TIERS) + f"; confident share {counts['confident'] / len(table):.2%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
