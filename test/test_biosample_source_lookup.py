#!/usr/bin/env python3
"""python/biosample_source_lookup.py: the keyword rules, offline. An animal host is read before a human-looking word; nothing is guessed from silence."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
import biosample_source_lookup as b  # noqa: E402

failures = 0


def check(name, ok, detail=""):
    global failures
    print(("  PASS: " if ok else "  FAIL: ") + name + ("" if ok else "  " + str(detail)))
    failures += 0 if ok else 1


def cat(**values):
    return b.classify(values)[0]


check("human faeces is clinical", cat(isolation_source="feces", host="Homo sapiens") == "Human clinical")
check("bovine faeces is animal, not clinical", cat(isolation_source="bovine feces") == "Animal")
check("a non-human host with faeces is animal", cat(isolation_source="feces", host="Bos taurus") == "Animal")
check("retail chicken is food or animal, never clinical", cat(isolation_source="retail chicken meat") in ("Food", "Animal"))
check("river water is environmental", cat(isolation_source="river water") == "Environmental")
check("an infection with a human host is clinical", cat(isolation_source="secretion", host="Homo sapiens", host_disease="infection") == "Human clinical")
check("missing everywhere stays unclassified", cat(isolation_source="missing", host="missing", host_disease="missing") == "Unclassified")
check("a human host with no source is not called clinical", cat(host="Homo sapiens") == "Unclassified")
check("a laboratory control strain stays unclassified", cat(isolation_source="laboratory control strain") == "Unclassified")
print("ALL BIOSAMPLE SOURCE LOOKUP TESTS PASSED" if not failures else "BIOSAMPLE SOURCE LOOKUP TESTS FAILED")
sys.exit(1 if failures else 0)
