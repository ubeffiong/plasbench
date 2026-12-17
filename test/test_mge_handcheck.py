#!/usr/bin/env python3
"""python/mge_handcheck.py: the sample is reproducible, the alignments are re-read without the pipeline's code, and a disagreement is reported."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import mge_handcheck as hc  # noqa: E402
import is_census as census  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + label + ("" if ok else "  [%s]" % (detail,)))
    if not ok:
        failures.append(label)


def paf(path, rows):
    # query, qlen, qstart, qend, strand, target, tlen, tstart, tend
    Path(path).write_text("".join("%s\t5000\t%d\t%d\t+\t%s\t100000\t%d\t%d\t0\t0\t60\n" % r for r in rows), encoding="utf-8")


with tempfile.TemporaryDirectory() as tmp:
    results = Path(tmp)
    folder = results / "s1"
    folder.mkdir()
    fields = ["feature_id", "sample", "tool", "molecule", "sequence_id", "start", "end", "family", "outcome"]
    copies = [("c1", 1000, 1800), ("c2", 5000, 5800), ("c3", 9000, 9800), ("c4", 13000, 13800), ("c5", 17000, 17800)]
    rows = []
    for tool in ("alpha", "beta"):
        outcomes = {"c1": "joined", "c2": "truncated", "c3": "missed", "c4": "unplaceable", "c5": "joined"}
        for fid, a, b in copies:
            rows.append([fid, "s1", tool, "PLASMID", "p1", a, b, "IS6", outcomes[fid]])
    rows.append(["c9", "s1", "alpha", "CHROMOSOME", "chr", 10, 900, "IS6", "joined"])
    rows.append(["c8", "s1", "alpha", "PLASMID", "p1", 20000, 20800, "IS6", ""])
    census.write_tsv(results / "benchmark.mge_recovery.tsv", fields, [dict(zip(fields, r)) for r in rows])
    for tool in ("alpha", "beta"):
        paf(folder / ("%s.pred_vs_ref.paf" % tool), [
            ("n1", 0, 3000, "p1", 500, 2300),        # c1: one record, 500 bp each side: whole
            ("n2", 0, 400, "p1", 5000, 5400),         # c2: half of it: broken
            ("n3", 0, 800, "p1", 12900, 13900),       # c4: a bare repeat-sized record
            ("n5", 0, 3000, "p1", 16000, 18800)])     # c5: whole
        paf(folder / ("%s.pred_vs_ref.all.paf" % tool), [("n3", 0, 800, "p1", 13000, 13800), ("n3", 0, 800, "p1", 30000, 30800)])
    # beta: the table calls c5 joined but its alignment is gone
    paf(folder / "beta.pred_vs_ref.paf", [("n1", 0, 3000, "p1", 500, 2300), ("n2", 0, 400, "p1", 5000, 5400), ("n3", 0, 800, "p1", 12900, 13900)])
    first = hc.check(str(results))
    second = hc.check(str(results))
    check("the sample is the same every time for one seed", first == second)
    check("the sample has no chromosome copy and none without an outcome", all(r["sequence_id"] == "p1" and r["pipeline_outcome"] for r in first), first)
    by = {(r["tool"], r["feature_id"]): r for r in first}
    check("a record with sequence beyond the copy is kept whole", by[("alpha", "c1")]["independent_class"] == "kept_whole" and by[("alpha", "c1")]["agree"] == "yes")
    check("half a copy is broken", by[("alpha", "c2")]["independent_class"] == "broken" and by[("alpha", "c2")]["agree"] == "yes")
    check("no alignment is lost", by[("alpha", "c3")]["independent_class"] == "lost" and by[("alpha", "c3")]["agree"] == "yes")
    check("a bare record that also lies elsewhere is unplaceable", by[("alpha", "c4")]["independent_class"] == "unplaceable" and by[("alpha", "c4")]["agree"] == "yes",
          by[("alpha", "c4")])
    gone = by[("beta", "c5")]
    check("a table that says joined where the alignment is gone is a disagreement, with the reason", gone["agree"] == "no" and "alignments say lost" in gone["note"], gone)
    check("the person's column is left blank", all(r["person_agree"] == "" for r in first))
    table, total, agreed = hc.summary(first)
    check("the summary counts what was sampled and agreed", total == len(first) and agreed == sum(r["agree"] == "yes" for r in first) and table["lost"][0] == 2)
    check("another seed may pick other rows but never more than asked", len(hc.check(str(results), seed=7)) <= sum(n for _, n in hc.TARGETS))
    census.write_tsv(results / "out.tsv", hc.FIELDS, first)
    check("the table is written with every column", (results / "out.tsv").read_text(encoding="utf-8").splitlines()[0].split("\t") == list(hc.FIELDS))

sys.exit(1 if failures else 0)
