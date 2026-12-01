#!/usr/bin/env python3
"""Metric cards of the audited binning metrics (config/metric_cards.tsv), checked against the audit registry and written to docs/METRIC_CARDS.md."""
import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import metric_audit  # noqa: E402

PATH = ROOT / "config" / "metric_cards.tsv"
DOC = ROOT / "docs" / "METRIC_CARDS.md"
TITLES = [("input_unit", "Computed over"), ("weighting", "Weighting"), ("chromosome", "Chromosome and background"), ("repeats", "Repeats"),
          ("unassigned", "Unassigned contigs"), ("empty_bins", "Empty or unaligned bins"), ("zero_denominator", "Zero denominators and empty input"),
          ("interpretation", "Interpretation"), ("independent_check", "Independent check"), ("known_issues", "Known issues")]


def load(path=None):
    lines = [x for x in Path(path or PATH).read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
    reader = csv.DictReader(lines, delimiter="\t", quoting=csv.QUOTE_NONE)
    if reader.fieldnames != ["id"] + [name for name, _t in TITLES]:
        raise ValueError("metric cards: unexpected columns")
    cards = {}
    for row in reader:
        if row["id"] in cards or None in row.values() or any(not str(v).strip() for v in row.values()):
            raise ValueError(f"metric cards: {row.get('id')}: duplicated, short or blank field")
        cards[row["id"]] = row
    return cards


def audit_ids():
    return {row["id"] for row in metric_audit.load()}


def render():
    audit = {row["id"]: row for row in metric_audit.load()}
    out = ["# Binning metric cards", "", "<!-- Written by python/metric_cards.py --write-doc from config/metric_cards.tsv and config/metric_audit.tsv. -->", "",
           "These describe what the scorer does. They are not a review: each metric's review state is shown and changes only when an independent reviewer signs.", ""]
    for key, card in load().items():
        row = audit[key]
        out += [f"## {key}", "", f"Review: **{row['audit_status']}**. Current use: **{row['current_use']}**.", ""]
        out += [f"- **{title}:** {card[name]}" for name, title in TITLES] + [""]
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-doc", action="store_true")
    args = parser.parse_args(argv)
    try:
        if set(load()) != audit_ids():
            raise ValueError("every audited binning metric needs exactly one card")
        if args.write_doc:
            DOC.write_text(render(), encoding="utf-8", newline="\n")
            print(f"wrote {DOC}")
        else:
            print(render())
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
