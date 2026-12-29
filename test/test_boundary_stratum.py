#!/usr/bin/env python3
"""boundary_stratum.py: boundary replicons are scored in their own table; a replicon without a row is not a miss; the headline never absorbs them."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "boundary_stratum.py")
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


with tempfile.TemporaryDirectory() as tmp:
    classes = [("s1", "p1", "headline", "yes"), ("s1", "p2", "headline", "yes"), ("s1", "c1", "boundary:chromid", "no"), ("s1", "p3", "boundary:chromid", "no"),
               ("s2", "p4", "boundary:review", "no"), ("s2", "p5", "boundary:review", "no"), ("s2", "chr", "headline", "yes")]
    cpath = os.path.join(tmp, "classes.tsv")
    with open(cpath, "w") as f:
        f.write("sample_id\treplicon_id\tboundary_class\treasons\tin_headline\n")
        for s, r, c, k in classes:
            f.write(f"{s}\t{r}\t{c}\t\t{k}\n")
    results = os.path.join(tmp, "results")
    for sample, rows in (("s1", {"p1": 1, "p2": 1, "p3": 0}), ("s2", {"p4": 1, "p5": 0})):
        os.makedirs(os.path.join(results, sample))
        with open(os.path.join(results, sample, "toolA.per_plasmid.tsv"), "w") as f:
            f.write("sequence_id\trecovered\n" + "".join(f"{k}\t{v}\n" for k, v in rows.items()))
    out = os.path.join(tmp, "o.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--classes", cpath, "--results-dir", results, "--out", out, "--min-replicons", "2"], capture_output=True, text=True)
    check("it runs", r.returncode == 0, r.stderr)
    rows = {x["boundary_class"]: x for x in csv.DictReader(open(out), delimiter="\t")}
    check("a class is scored on the replicons that have a row", rows["boundary:chromid"]["replicons"] == "2" and rows["boundary:chromid"]["scored"] == "1"
          and rows["boundary:chromid"]["recovered"] == "0" and rows["boundary:chromid"]["no_row"] == "1", rows["boundary:chromid"])
    check("a replicon with no per-plasmid row (the chromosome c1) is no_row, never a miss", rows["boundary:chromid"]["share_recovered"] == "0.0000", rows["boundary:chromid"])
    check("the review class is scored on its two replicons", rows["boundary:review"]["scored"] == "2" and rows["boundary:review"]["share_recovered"] == "0.5000", rows["boundary:review"])
    check("the roll-ups put the headline beside the whole boundary stratum",
          rows["headline_all"]["scored"] == "2" and rows["headline_all"]["share_recovered"] == "1.0000" and rows["ALL_BOUNDARY"]["scored"] == "3"
          and abs(float(rows["ALL_BOUNDARY"]["share_recovered"]) - 1 / 3) < 1e-3, (rows["headline_all"], rows["ALL_BOUNDARY"]))
    check("the chromosome of the headline has no row and is counted as no_row there", rows["headline_all"]["no_row"] == "1", rows["headline_all"])
    check("a class under the minimum is too_few, others exploratory", rows["boundary:chromid"]["status"] == "too_few" and rows["boundary:review"]["status"] == "exploratory", (rows["boundary:chromid"]["status"], rows["boundary:review"]["status"]))
    r = subprocess.run([sys.executable, SCRIPT, "--classes", cpath, "--results-dir", results, "--out", out], capture_output=True, text=True)
    rows = {x["boundary_class"]: x for x in csv.DictReader(open(out), delimiter="\t")}
    check("under the default minimum of 5 every class is too_few", all(x["status"] == "too_few" for x in rows.values()), rows)
    empty = os.path.join(tmp, "empty.tsv")
    open(empty, "w").write("sample_id\treplicon_id\tboundary_class\treasons\tin_headline\n")
    r = subprocess.run([sys.executable, SCRIPT, "--classes", empty, "--results-dir", results, "--out", out], capture_output=True, text=True)
    check("an empty class table is refused", r.returncode == 1, r.stderr)

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL BOUNDARY STRATUM TESTS PASSED")
