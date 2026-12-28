#!/usr/bin/env python3
"""Check a reference-material truth table before it is scored (docs/REFERENCE_MATERIALS.md).

Columns: material_id, replicon_id, length_bp, topology (circular or linear), copy_number_design
(a positive number), construction (how it was made), technology_1, technology_2 (two DIFFERENT
technologies that each closed the replicon), agree (yes or no: whether the two closures match),
deposit_accession. Problems are listed with the row and the fix, and the exit code is 1 on any:
a missing column, an empty required value, a non-positive length or copy number, a topology other
than circular or linear, the same technology twice (not independent), agree not yes/no, a repeated
(material, replicon) pair. A row with `agree = no` is NOT an error: a disagreement between two
closures is a finding and stays in the table, and is reported in the summary line.
Standard library only.
"""
import argparse
import csv
import sys

REQUIRED = ("material_id", "replicon_id", "length_bp", "topology", "copy_number_design", "construction", "technology_1", "technology_2", "agree", "deposit_accession")


def positive(value):
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def whole_positive(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return number > 0 and number == int(number)


def check(rows, header):
    problems = []
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        return [f"missing column(s): {', '.join(missing)}"], 0
    seen, disagreements = set(), 0
    for n, row in enumerate(rows, 2):
        where = f"row {n} ({row.get('material_id')}/{row.get('replicon_id')})"
        for c in REQUIRED:
            if not (row.get(c) or "").strip():
                problems.append(f"{where}: {c} is empty")
        if not whole_positive(row.get("length_bp")):
            problems.append(f"{where}: length_bp must be a positive whole number of bases")
        if (row.get("topology") or "").strip() not in ("circular", "linear"):
            problems.append(f"{where}: topology must be circular or linear")
        if (row.get("copy_number_design") or "").strip() and not positive(row.get("copy_number_design")):
            problems.append(f"{where}: copy_number_design must be a positive number")
        t1, t2 = (row.get("technology_1") or "").strip().lower(), (row.get("technology_2") or "").strip().lower()
        if t1 and t1 == t2:
            problems.append(f"{where}: technology_1 and technology_2 are both {t1!r}; two independent technologies are needed")
        agree = (row.get("agree") or "").strip().lower()
        if agree not in ("yes", "no"):
            problems.append(f"{where}: agree must be yes or no")
        disagreements += agree == "no"
        key = (row.get("material_id"), row.get("replicon_id"))
        if key in seen:
            problems.append(f"{where}: repeated (material_id, replicon_id)")
        seen.add(key)
    return problems, disagreements


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("truth", help="the reference-material truth TSV")
    args = ap.parse_args(argv)
    try:
        with open(args.truth, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            rows, header = list(reader), reader.fieldnames or []
    except OSError as exc:
        print(f"cannot read {args.truth}: {exc}", file=sys.stderr)
        return 2
    if not rows and not [c for c in REQUIRED if c not in header]:
        print("the table has no rows", file=sys.stderr)
        return 1
    problems, disagreements = check(rows, header)
    for p in problems:
        print(p)
    print(f"{len(rows)} replicons, {len(problems)} problem(s), {disagreements} with disagreeing closures (kept: a finding, not an error)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
