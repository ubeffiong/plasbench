#!/usr/bin/env python3
"""docs/TOOL_COVERAGE.md must agree with the tool registry, and the copies of its tables in the README and the User Guide must match it.

Every registry row that PlasBench has (built in, an optional add-on, or an import add-on) must be named on the page, so a tool that is added later cannot
be forgotten. No claim is checked here: only that the page and its copies are present and in step.
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ok = True


def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(detail)) if (detail and not cond) else ""))
    ok = ok and bool(cond)


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


page = read("docs/TOOL_COVERAGE.md")
a = page.index("## Reconstruction tools")
b = page.index("## Baselines and demo stand-ins")
block = page[a:b].rstrip("\n").replace("\n## ", "\n### ").replace("## Reconstruction", "### Reconstruction", 1)

check("the README holds the reconstruction and classification tables, identical to the page", block in read("README.md"))
check("the User Guide holds the same tables", block in read("docs/USER_GUIDE.md"))
for rel in ("README.md", "docs/USER_GUIDE.md", "docs/QUICKSTART.md", "docs/SCIENTIFIC_GUIDE.md", "docs/ADDING_TOOLS.md", "docs/tool-inventory/README.md"):
    check(f"{rel} links to TOOL_COVERAGE.md", "TOOL_COVERAGE.md" in read(rel))

with open(ROOT / "docs" / "tool-inventory" / "master_tool_registry.tsv", newline="", encoding="utf-8") as handle:
    rows = list(csv.DictReader(handle, delimiter="\t"))
alias = {"PlasmidFinder": "PlasmidFinder", "gplas2": "gplas2", "MOB-suite (MOB-recon)": "MOB-suite", "FishingForPlasmids (FFP)": "FFP",
         "Flye + MOB-recon": "Flye + MOB-recon", "PlasmidEC": "PlasmidEC", "Plasmid_Assembler": "Plasmid Extractor"}
have = ("built in", "optional add-on", "add-on", "import add-on", "metagenomics track only", "built-in")
low = page.lower()
for row in rows:
    status = row["plasbench_status"].lower()
    if status.startswith(have) and row["group"] != "assembler":
        name = alias.get(row["tool"], row["tool"])
        check(f"the page names {row['tool']}", name.lower() in low, name)
    if status.startswith("not in plasbench") and row["group"] != "assembler":
        name = alias.get(row["tool"], row["tool"])
        check(f"the page says why {row['tool']} is not in PlasBench", name.lower() in low, name)

rows_count = len(rows)
check("the inventory README states the registry's row count", f"{rows_count} rows" in read("docs/tool-inventory/README.md"), rows_count)
print("ALL TOOL COVERAGE TESTS PASSED" if ok else "TOOL COVERAGE TESTS FAILED")
sys.exit(0 if ok else 1)
