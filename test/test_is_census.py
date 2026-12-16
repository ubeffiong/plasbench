#!/usr/bin/env python3
"""The insertion sequence census (python/is_census.py) on constructed isolates with known answers."""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import is_census as ic  # noqa: E402

FAILURES = []


def check(label, ok):
    print(("  PASS: " if ok else "  FAIL: ") + label)
    if not ok:
        FAILURES.append(label)


HEADER = "sequence_id\tstart\tend\tfeature_type\tlabel\tsource\tversion\tfamily\tn_calls\n"


def isolate(data, sample, features, callers, truth=(("chr", "CHROMOSOME"), ("p1", "PLASMID"))):
    folder = data / sample
    folder.mkdir(parents=True)
    (folder / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\n" + "".join("%s\t%s\t9000\n" % t for t in truth), encoding="utf-8")
    (folder / "truth_features.tsv").write_text(HEADER + "".join("\t".join(map(str, f)) + "\n" for f in features), encoding="utf-8")
    (folder / "annotation_provenance.json").write_text(json.dumps({"callers": callers}), encoding="utf-8")


def feature(sequence, start, end, kind, label, source):
    return (sequence, start, end, kind, label, source, "v", label if source == "isescan" else "", 1)


OK = {"isescan": {"status": "ok", "seconds": 100, "chromosome_searched": True}, "amrfinder": {"status": "ok"}}
CRITERION = {"min_plasmids": 5, "min_studies": 5, "required_groups": ["is_bearing", "arg_near_is"], "fixed_on": "x"}
RICH = [feature("p1", 100, 900, "insertion_sequence", "IS6", "isescan"), feature("p1", 2000, 2800, "insertion_sequence", "IS6", "isescan"),
        feature("chr", 100, 900, "insertion_sequence", "IS6", "isescan"),
        feature("p1", 1200, 1800, "amr", "blaX", "amrfinderplus"), feature("p1", 1205, 1795, "amr", "blaX", "abricate:ncbi")]


def sheet(path, rows):
    path.write_text("sample_id\tbioproject\torganism\n" + "".join("%s\t%s\tEscherichia coli\n" % r for r in rows), encoding="utf-8")
    return str(path)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    data = tmp / "data"
    for n in range(5):
        isolate(data, "s%d" % n, RICH, OK)
    cohort = sheet(tmp / "c.tsv", [("s%d" % n, "PRJ%d" % n) for n in range(5)])
    summary = ic.run([cohort], data, tmp / "out" / "c", CRITERION, registered=set())
    plasmids = ic.read_tsv(tmp / "out" / "c.plasmids.tsv")
    first = plasmids[0]
    check("two copies of one element are counted and seen as repeated", (first["is_copies"], first["repeated_elements"]) == ("2", "1"))
    check("an element also on the chromosome is counted as shared", first["elements_shared_with_chromosome"] == "1")
    check("two databases naming one gene are one gene, next to an IS", (first["amr_genes"], first["amr_genes_near_is"]) == ("1", "1"))
    check("five studies with IS and resistance genes near them: go", summary["decision"] == "go")
    check("run time is reported", summary["annotation_seconds"]["median"] == 100)

    one_study = sheet(tmp / "one.tsv", [("s%d" % n, "PRJ0") for n in range(5)])
    check("five plasmids from one study do not meet the criterion",
          ic.run([one_study], data, tmp / "out" / "one", CRITERION, registered=set())["decision"] == "no_go")
    no_study = sheet(tmp / "no.tsv", [("s%d" % n, "") for n in range(5)])
    check("isolates without a study never add independence",
          ic.run([no_study], data, tmp / "out" / "no", CRITERION, registered=set())["decision"] == "no_go")

    isolate(data, "failed", [], {"isescan": {"status": "failed"}})
    mixed = sheet(tmp / "m.tsv", [("s0", "PRJ0"), ("failed", "PRJ9"), ("absent", "PRJ8")])
    summary = ic.run([mixed], data, tmp / "out" / "m", CRITERION, registered=set())
    rows = {r["sample"]: r for r in ic.read_tsv(tmp / "out" / "m.isolates.tsv")}
    check("a failed caller and a missing folder are not measured, never zero",
          rows["failed"]["status"] == rows["absent"]["status"] == "not_measured" and rows["failed"]["loci"] == "")
    check("while isolates are unmeasured the answer is incomplete, not no_go", summary["decision"] == "incomplete")

    isolate(data, "plasmid_only", [feature("p1", 100, 900, "insertion_sequence", "IS1", "isescan")],
            {"isescan": {"status": "ok", "chromosome_searched": False}})
    ic.run([sheet(tmp / "p.tsv", [("plasmid_only", "PRJ1")])], data, tmp / "out" / "p", CRITERION, registered=set())
    row = ic.read_tsv(tmp / "out" / "p.plasmids.tsv")[0]
    check("chromosome not searched and no AMR caller: blank", (row["elements_shared_with_chromosome"], row["amr_genes"]) == ("", ""))

    isolate(data, "review", [], OK, truth=(("chr", "REVIEW"),))
    ic.run([sheet(tmp / "v.tsv", [("review", "PRJ1")])], data, tmp / "out" / "v", CRITERION, registered=set())
    check("an unresolved truth table is not measured", ic.read_tsv(tmp / "out" / "v.isolates.tsv")[0]["status"] == "not_measured")

    try:
        ic.run([cohort], data, tmp / "out" / "r", CRITERION, registered={"s0"})
        check("registered isolates are refused", False)
    except SystemExit as exc:
        check("registered isolates are refused", "registered" in str(exc) and not (tmp / "out" / "r.summary.json").exists())
    check("they are counted when acknowledged",
          ic.run([cohort], data, tmp / "out" / "r", CRITERION, acknowledged=True, registered={"s0"})["registered_isolates_included"] == 1)

    check_file = tmp / "out" / "c.handcheck.tsv"
    rows = ic.read_tsv(check_file)
    rows[0]["verdict"] = "correct"
    ic.write_tsv(check_file, ic.CHECK_FIELDS, rows)
    ic.run([cohort], data, tmp / "out" / "c", CRITERION, registered=set())
    check("a hand-check verdict survives a re-run", [r["verdict"] for r in ic.read_tsv(check_file)].count("correct") == 1)

real = ic.read_criterion()
check("the committed criterion loads and matches the other strata", real["min_plasmids"] == 5 and real["min_studies"] == 5)
check("the registered cohorts are read", len(ic.registered_samples()) >= 276)

if FAILURES:
    print("%d FAILED" % len(FAILURES))
    sys.exit(1)
print("ALL IS CENSUS TESTS PASSED")
