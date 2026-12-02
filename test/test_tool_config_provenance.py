#!/usr/bin/env python3
"""Every real benchmarked tool must say who chose its configuration (config/tool_config_provenance.tsv)."""

import csv
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config")


def read(name):
    with open(os.path.join(ROOT, name), newline="", encoding="utf-8") as handle:
        return list(csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="\t"))


def main():
    # Demo stand-ins declare validation_status not_applicable, as the baselines do.
    real = {r["tool"] for r in read("tool_capabilities.tsv") if r["validation_status"] != "not_applicable"}
    rows = read("tool_config_provenance.tsv")
    declared = [r["tool"] for r in rows]
    failures = []
    for label, problem in (("tools without a provenance row", real - set(declared)),
                           ("provenance rows for unknown tools", set(declared) - real),
                           ("duplicated rows", {t for t in declared if declared.count(t) > 1})):
        print(f"  {'FAIL' if problem else 'PASS'} no {label}" + (f": {sorted(problem)}" if problem else ""))
        failures += sorted(problem)
    for row in rows:
        bad = [k for k in ("configuration", "species_scope", "developer_relationship") if not (row.get(k) or "").strip()]
        if not re.fullmatch(r"no|yes: .+", row.get("author_review") or ""):
            bad.append("author_review")
        if bad:
            print(f"  FAIL {row['tool']}: {', '.join(bad)}")
            failures.append(row["tool"])
    print("  PASS every row is complete" if not failures else "")
    if failures:
        print("TOOL CONFIGURATION PROVENANCE TESTS FAILED")
        return 1
    print("ALL TOOL CONFIGURATION PROVENANCE TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
