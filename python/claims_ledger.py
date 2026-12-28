#!/usr/bin/env python3
"""Write docs/CLAIMS_LEDGER.md from config/claims_ledger.tsv, and check the ledger.

A claim is never stronger than its evidence. Each row of the ledger names a claim, how far its evidence goes (validated, provisional,
software_only, untested, not_supported or out_of_scope) and the repository file that holds the evidence. This checks that the level is
one of those, that every id is unique, that the evidence file exists, and renders the table so it cannot drift.

  python python/claims_ledger.py            write docs/CLAIMS_LEDGER.md
  python python/claims_ledger.py --check    exit 1 when the written file is stale or a row is wrong
"""
import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "config" / "claims_ledger.tsv"
OUT = ROOT / "docs" / "CLAIMS_LEDGER.md"
LEVELS = ("validated", "provisional", "software_only", "untested", "not_supported", "out_of_scope")
MEANING = {
    "validated": "shown on real data and independently checked",
    "provisional": "shown on real data or hand-checked on few isolates; not independently confirmed",
    "software_only": "the code does what it says on fixtures and stubs; not shown on real tools",
    "untested": "built or planned, not run",
    "not_supported": "the repository states this claim is not supported",
    "out_of_scope": "declared not claimed",
}


def read(path=LEDGER, root=ROOT):
    rows, errors, seen = [], [], set()
    with open(path, newline="", encoding="utf-8") as handle:
        lines = (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
        for n, row in enumerate(csv.DictReader(lines, delimiter="\t"), start=1):
            where = f"row {n} ({row.get('id')})"
            if not row.get("id") or row["id"] in seen:
                errors.append(f"{where}: id is empty or repeated")
            seen.add(row.get("id"))
            if row.get("level") not in LEVELS:
                errors.append(f"{where}: level {row.get('level')!r} is not one of {', '.join(LEVELS)}")
            if not (root / (row.get("evidence") or "/nonexistent")).exists():
                errors.append(f"{where}: evidence file {row.get('evidence')!r} does not exist")
            rows.append(row)
    return rows, errors


def render(rows):
    lines = ["# Claims ledger", "",
             "What PlasBench may be read as claiming, and how far the evidence goes. Written by `python/claims_ledger.py` from `config/claims_ledger.tsv`; do not edit by hand.", "",
             "| Level | Meaning |", "|---|---|"]
    lines += [f"| `{level}` | {MEANING[level]} |" for level in LEVELS]
    lines += ["", "| Claim | Level | Evidence | Note |", "|---|---|---|---|"]
    for row in sorted(rows, key=lambda r: (LEVELS.index(r["level"]) if r["level"] in LEVELS else 99, r["id"])):
        evidence = row["evidence"]
        link = evidence[len("docs/"):] if evidence.startswith("docs/") else "../" + evidence
        lines.append(f"| {row['claim']} | `{row['level']}` | [{evidence}]({link}) | {row['note']} |")
    counts = {level: sum(r["level"] == level for r in rows) for level in LEVELS}
    lines += ["", "Counts: " + ", ".join(f"{level} {counts[level]}" for level in LEVELS) + ".", ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    rows, errors = read()
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    text = render(rows)
    if args.check:
        current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if current != text:
            print("docs/CLAIMS_LEDGER.md is stale: run python python/claims_ledger.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(rows)} claims)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
