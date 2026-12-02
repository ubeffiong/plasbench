#!/usr/bin/env python3
"""python/propose_independent_cohort.py on a made-up sheet.

Species A has 3 studies of long-read-only unpolished isolates (3 each); species B has only 1 study; one A isolate was polished with the benchmark reads and one failed the
pre-check. With min_studies 3 and per_study 2: only A is kept, 2 per study (6 isolates), none of the excluded ones, and the same sheet gives the same pick.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
import propose_independent_cohort as p  # noqa: E402

failures = 0


def check(name, ok, detail=""):
    global failures
    print(("  PASS: " if ok else "  FAIL: ") + name + ("" if ok else "  " + str(detail)))
    failures += 0 if ok else 1


def row(i, organism, project, strategy="long_read_only", polish="none", qc="pass", plasmids="2", sra="SRR1"):
    return {"sample_id": f"s{i}", "organism": organism, "bioproject": project, "truth_assembly_strategy": strategy, "truth_polish_reads": polish, "qc_precheck": qc,
            "assembly_plasmid_count": plasmids, "sra_run": sra}


rows = [row(i, "Species a", f"P{i % 3}") for i in range(9)]
rows += [row(20, "Species a", "P0", polish="same_as_benchmark"), row(21, "Species a", "P1", qc="fail"), row(22, "Species a", "P2", plasmids="0"), row(23, "Species a", "P2", sra="")]
rows += [row(30 + i, "Species b", "Q0") for i in range(4)]
chosen, species = p.propose(rows, per_study=2, min_studies=3)
ids = {r["sample_id"] for r in chosen}
check("only the species with enough studies is kept", set(species) == {"Species a"} and species["Species a"] == 3, species)
check("at most two per study", len(chosen) == 6, len(chosen))
check("a truth polished with the benchmark reads is never chosen", "s20" not in ids)
check("a failed pre-check, a plasmid-free truth and a missing read run are never chosen", not ({"s21", "s22", "s23"} & ids))
check("the same sheet gives the same cohort", [r["sample_id"] for r in p.propose(list(reversed(rows)), 2, 3)[0]] == [r["sample_id"] for r in chosen])
print("ALL PROPOSE INDEPENDENT COHORT TESTS PASSED" if not failures else "PROPOSE INDEPENDENT COHORT TESTS FAILED")
sys.exit(1 if failures else 0)
