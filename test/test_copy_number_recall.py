#!/usr/bin/env python3
"""python/copy_number_recall.py: recall weighted by truth copy number.

Fixture: one isolate, chromosome depth 50 (median), plasmids pA depth 250 (copy number 5), pB depth 50 (1), pC depth 100 (2, no per-plasmid result needed).
Tool t1 recovers pB only: count recall 1/2 = 0.5 over {pA, pB}; copy-number recall 1/(5+1) = 0.1667. Tool t2 recovers pA only: 0.5 and 5/6 = 0.8333.
A second isolate with no depth table is counted and takes no part.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python"))
import copy_number_recall as cr  # noqa: E402

failures = 0


def check(name, ok, detail=""):
    global failures
    print(("  PASS: " if ok else "  FAIL: ") + name + (("  " + str(detail)) if detail and not ok else ""))
    failures += 0 if ok else 1


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as handle:
        handle.write(text)


with tempfile.TemporaryDirectory() as tmp:
    data = os.path.join(tmp, "data")
    write(os.path.join(data, "s1", "truth.tsv"), "sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t4000000\npA\tPLASMID\t50000\npB\tPLASMID\t20000\n")
    write(os.path.join(data, "s1", "truth_long_read_depth.tsv"), "sequence_id\tlength\tmean_depth\nchr\t4000000\t50\npA\t50000\t250\npB\t20000\t50\n")
    write(os.path.join(data, "s2", "truth.tsv"), "sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t4000000\npX\tPLASMID\t30000\n")
    recovery = {("short_read", "t1"): {("s1", "pA"): 0, ("s1", "pB"): 1, ("s2", "pX"): 1},
                ("short_read", "t2"): {("s1", "pA"): 1, ("s1", "pB"): 0}}
    copies = cr.truth_copy_numbers(data, ["s1", "s2"])
    check("copy numbers come from depth over the chromosome median", abs(copies["s1"]["pA"] - 5) < 1e-9 and abs(copies["s1"]["pB"] - 1) < 1e-9, copies)
    check("an isolate without a depth table is not given copy numbers", "s2" not in copies)
    rows = {r["tool"]: r for r in cr.rows_for(recovery, copies)}
    check("t1 copy-number recall is 1/6", rows["t1"]["copy_number_recall"] == "0.1667", rows["t1"])
    check("t1 count recall over the same plasmids is 0.5", rows["t1"]["count_recall_same"] == "0.5000")
    check("t2 copy-number recall is 5/6", rows["t2"]["copy_number_recall"] == "0.8333", rows["t2"])
    check("the isolate without depth is counted and its plasmid left out", rows["t1"]["isolates_without_depth"] == 1 and rows["t1"]["plasmids_with_copy_number"] == 2, rows["t1"])
    check("known share is 2 of 3 for t1", rows["t1"]["known_share"] == "0.6667")
    none = cr.rows_for({("short_read", "t3"): {("s2", "pX"): 1}}, copies)[0]
    check("a tool with no known copy number says so and has no recall", none["copy_number_recall"] == "" and "no truth depth" in none["note"], none)
    low = cr.rows_for({("short_read", "t4"): {("s1", "pA"): 1, ("s2", "pX"): 1, ("s2", "pY"): 0}}, copies)[0]
    check("a low known share carries a warning", "read with care" in low["note"], low)

print("ALL COPY NUMBER RECALL TESTS PASSED" if not failures else "COPY NUMBER RECALL TESTS FAILED")
sys.exit(1 if failures else 0)
