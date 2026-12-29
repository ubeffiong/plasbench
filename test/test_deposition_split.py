#!/usr/bin/env python3
"""deposition_split.py: genomes are split at each tool's database date; undated samples are counted, not assigned; no cutoff is no_cutoff, not a zero."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "deposition_split.py")
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


with tempfile.TemporaryDirectory() as tmp:
    sheet = os.path.join(tmp, "samples.tsv")
    dates = {"old1": "2018-05-01", "old2": "2019-01-10", "new1": "2024-03-02", "new2": "2025-06", "nodate": "", "bad": "sometime"}
    with open(sheet, "w") as f:
        f.write("sample_id\ttruth_release_date\n" + "".join(f"{s}\t{d}\n" for s, d in dates.items()))
    results = os.path.join(tmp, "results")
    recovered = {"dbtool": {"old1": 1, "old2": 1, "new1": 0, "new2": 0, "nodate": 1, "bad": 1}, "flat": {"old1": 1, "old2": 0, "new1": 1, "new2": 0, "nodate": 1, "bad": 0}}
    for sample in dates:
        os.makedirs(os.path.join(results, sample))
        for tool, per in recovered.items():
            with open(os.path.join(results, sample, f"{tool}.per_plasmid.tsv"), "w") as f:
                f.write("sequence_id\tcompleteness\trecovered\n" + "".join(f"p{i}\t{0.9 * per[sample]:.2f}\t{per[sample]}\n" for i in range(3)))
    rel = os.path.join(tmp, "rel.tsv")
    with open(rel, "w") as f:
        f.write("tool\tuses_reference_database\tdatabase\tdatabase_release_date\nflat\tno\t\t\ndbtool\tyes\tdb\t2022-01-01\n")

    def run(*extra):
        out = os.path.join(tmp, "o.tsv")
        r = subprocess.run([sys.executable, SCRIPT, "--sample-sheet", sheet, "--results-dir", results, "--database-releases", rel, "--out", out, "--min-plasmids", "5", *extra],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return {(x["tool"], x["period"]): x for x in csv.DictReader(open(out), delimiter="\t")}

    rows = run()
    check("a database tool is split at its own release date", rows[("dbtool", "before")]["samples"] == "2" and rows[("dbtool", "after")]["samples"] == "2" and rows[("dbtool", "before")]["cutoff_source"] == "database", rows[("dbtool", "before")])
    check("recovery before and after, and the gap, are the plain numbers", rows[("dbtool", "before")]["recovered_fraction"] == "1.0000" and rows[("dbtool", "after")]["recovered_fraction"] == "0.0000" and rows[("dbtool", "gap")]["recovered_fraction"] == "-1.0000", rows[("dbtool", "gap")])
    check("a partial month date is read; an unreadable or missing date is undated, never assigned to a period", rows[("dbtool", "undated")]["samples"] == "2" and rows[("dbtool", "undated")]["plasmids"] == "6", rows[("dbtool", "undated")])
    check("a tool with no database date and no cutoff is no_cutoff, not a zero", rows[("flat", "all")]["status"] == "no_cutoff" and rows[("flat", "all")].get("recovered_fraction", "") == "", rows[("flat", "all")])
    check("six plasmids in a period clear the minimum of five, two samples of three", rows[("dbtool", "before")]["plasmids"] == "6" and rows[("dbtool", "before")]["status"] == "exploratory", rows[("dbtool", "before")])
    rows = run("--cutoff", "2021-01-01")
    check("a common cutoff covers the tool with no database date and leaves the other on its own", rows[("flat", "before")]["cutoff_source"] == "common" and rows[("dbtool", "before")]["cutoff_source"] == "database", (rows[("flat", "before")], rows[("dbtool", "before")]))
    rows = run("--cutoff", "2021-01-01", "--cutoff-for", "all")
    check("--cutoff-for all overrides the database date", rows[("dbtool", "before")]["cutoff"] == "2021-01-01" and rows[("dbtool", "before")]["cutoff_source"] == "common", rows[("dbtool", "before")])
    rows = run("--min-plasmids", "8")
    check("a period under the minimum is thin, and so is the gap built on it", rows[("dbtool", "before")]["status"] == "thin" and rows[("dbtool", "gap")]["status"] == "thin", rows[("dbtool", "gap")])
    r = subprocess.run([sys.executable, SCRIPT, "--sample-sheet", sheet, "--results-dir", results, "--cutoff", "not-a-date", "--out", os.path.join(tmp, "x.tsv")], capture_output=True, text=True)
    check("a cutoff that is not a date is refused", r.returncode == 2, r.stderr)

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL DEPOSITION SPLIT TESTS PASSED")
