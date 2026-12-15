#!/usr/bin/env python3
"""Choose the classifier and species for the original gplas from the sample sheet's organism.

usage: choose.py SAMPLE OUT_FILE

gplas (version 1) takes `-c mlplasmids -s 'Genus species'` for four species (Enterococcus faecium, Klebsiella pneumoniae, Acinetobacter baumannii, Escherichia coli)
and `-c plasflow -s 'Other species'` for anything else. The organism comes from the sheet named by $SAMPLE_SHEET (column `organism`). OUT_FILE gets two lines, the
classifier and the species argument, and a third line saying why, so the run log shows which classifier scored the isolate. A blank or unreadable organism uses
PlasFlow and says so. Exit 2: the sample is not in the sheet. Standard library only.
"""
import csv
import os
import re
import sys

MLPLASMIDS = ["Enterococcus faecium", "Klebsiella pneumoniae", "Acinetobacter baumannii", "Escherichia coli"]


def genus_species(organism):
    words = re.findall(r"[A-Za-z]+", organism or "")
    return " ".join(words[:2]).lower()


def choose(organism):
    """(classifier, species argument, reason)."""
    wanted = genus_species(organism)
    for name in MLPLASMIDS:
        if name.lower() == wanted:
            return "mlplasmids", name, "mlplasmids has a model for " + name
    return "plasflow", "Other species", "PlasFlow: mlplasmids has no model for " + (organism.strip() if organism and organism.strip() else "an unknown organism")


def organism_of(sample, sheet):
    with open(sheet, encoding="utf-8-sig", newline="") as handle:
        lines = [line for line in handle if line.strip() and not line.startswith("#")]
    for row in csv.DictReader(lines, delimiter="\t"):
        if (row.get("sample_id") or row.get("sample") or "").strip() == sample:
            return (row.get("organism") or "").strip()
    return None


def main(argv):
    if len(argv) != 3:
        sys.exit("usage: choose.py SAMPLE OUT_FILE")
    sample, out = argv[1], argv[2]
    sheet = os.environ.get("SAMPLE_SHEET", "")
    organism = ""
    if sheet and os.path.isfile(sheet):
        organism = organism_of(sample, sheet)
        if organism is None:
            print(f"choose.py: sample {sample} is not in {sheet}", file=sys.stderr)
            return 2
    classifier, species, reason = choose(organism)
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"{classifier}\n{species}\n{reason}\n")
    print(f"gplas: {reason}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
