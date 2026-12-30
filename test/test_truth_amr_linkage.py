#!/usr/bin/env python3
"""python/truth_amr_linkage.py: the evidence ladder per resistance gene, from constructed tables.

  g1 on a plasmid with closure supported, gene spanned, reads that may have built the assembly   -> rung 4, stops at independent_reads (consistency only)
  g2 same with independent reads                                                                  -> rung 5, no stop
  g3 on a plasmid, closure supported, gene unspanned                                              -> rung 3, stops at locus_spanned_by_reads, reason from the loci table
  g4 on a plasmid whose reads do not cross the origin                                             -> rung 2
  g5 on the chromosome                                                                            -> rung 1 ("on the chromosome")
  g6 on a plasmid with no long reads                                                              -> rung 2, "no_long_reads"
  g7 on an AMBIGUOUS replicon                                                                     -> rung 1
  g8 with no read-support table at all                                                            -> rung 2, "no_read_support_table"
  g9 on a plasmid, closure supported, but the gene is missing from the loci table                 -> rung 3, "not checked"
Only `amr` features are rows. A missing table never gives a higher rung than a present one.
"""
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import truth_amr_linkage as tal  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILED.append(name)


truth = [{"sequence_id": s, "molecule_type": m, "length": "1000"} for s, m in
         (("chr", "CHROMOSOME"), ("pA", "PLASMID"), ("pB", "PLASMID"), ("pC", "PLASMID"), ("pD", "PLASMID"), ("pE", "AMBIGUOUS"))]


def feat(sid, start, kind="amr", label="blaCTX-M-15"):
    return {"sequence_id": sid, "start": str(start), "end": str(start + 900), "feature_type": kind, "label": label}


features = [feat("pA", 1000, label="g1"), feat("pB", 1000, label="g2"), feat("pA", 5000, label="g3"), feat("pC", 1000, label="g4"),
            feat("chr", 1000, label="g5"), feat("pD", 1000, label="g6"), feat("pE", 1000, label="g7"), feat("pA", 9000, label="g9"),
            feat("pA", 3000, kind="insertion_sequence", label="IS26")]
support = [
    {"sequence_id": "pA", "junction_status": "supported", "junction_reads": "6", "level": "high", "evidence_basis": "consistency_only"},
    {"sequence_id": "pB", "junction_status": "supported", "junction_reads": "6", "level": "high", "evidence_basis": "independent_reads"},
    {"sequence_id": "pC", "junction_status": "not_supported", "junction_reads": "0", "level": "unresolved", "evidence_basis": "consistency_only"},
    {"sequence_id": "pD", "junction_status": "not_assessed", "junction_reads": "0", "level": "not_assessed", "evidence_basis": "consistency_only"},
]
loci = [
    {"sequence_id": "pA", "start": "1000", "end": "1900", "status": "spanned", "clean_spanning_reads": "5", "reason": "5 reads"},
    {"sequence_id": "pB", "start": "1000", "end": "1900", "status": "spanned", "clean_spanning_reads": "5", "reason": "5 reads"},
    {"sequence_id": "pA", "start": "5000", "end": "5900", "status": "unspanned", "clean_spanning_reads": "0", "reason": "no read covers the locus with the required flank"},
]
rows = {r["label"]: r for r in tal.build(truth, features, support, loci)}

check("only amr features are rows", set(rows) == {"g1", "g2", "g3", "g4", "g5", "g6", "g7", "g9"}, str(sorted(rows)))
check("g1 reaches rung 4 and stops: consistency only", rows["g1"]["rung"] == 4 and rows["g1"]["stopped_at"] == "independent_reads" and "consistency only" in rows["g1"]["stopped_because"], str(rows["g1"]))
check("g2 reaches rung 5 with independent reads", rows["g2"]["rung"] == 5 and rows["g2"]["stopped_at"] == "", str(rows["g2"]))
check("g3 unspanned stops at rung 3 with the loci reason", rows["g3"]["rung"] == 3 and "no read covers" in rows["g3"]["stopped_because"], str(rows["g3"]))
check("g4 closure not supported stops at rung 2", rows["g4"]["rung"] == 2 and "not_supported" in rows["g4"]["stopped_because"], str(rows["g4"]))
check("g5 on the chromosome stops at rung 1", rows["g5"]["rung"] == 1 and "chromosome" in rows["g5"]["stopped_because"], str(rows["g5"]))
check("g6 with no long reads stops at rung 2", rows["g6"]["rung"] == 2 and "no_long_reads" in rows["g6"]["stopped_because"], str(rows["g6"]))
check("g7 on an AMBIGUOUS replicon stops at rung 1", rows["g7"]["rung"] == 1 and "AMBIGUOUS" in rows["g7"]["stopped_because"], str(rows["g7"]))
check("g9 missing from the loci table stops at rung 3, not checked", rows["g9"]["rung"] == 3 and "not checked" in rows["g9"]["stopped_because"], str(rows["g9"]))

none_rows = {r["label"]: r for r in tal.build(truth, features, None, None)}
check("no read-support table: every plasmid gene stops at rung 2, never higher",
      all(none_rows[k]["rung"] == 2 and "no_read_support_table" in none_rows[k]["stopped_because"] for k in ("g1", "g2", "g3", "g4", "g6", "g9")))
check("no read-support table leaves the chromosome and ambiguous genes where they were", none_rows["g5"]["rung"] == 1 and none_rows["g7"]["rung"] == 1)
check("a gene on a replicon missing from truth.tsv is rung 0 with a reason", tal.build(truth, [feat("zzz", 0)], None, None)[0]["rung"] == 0)

with tempfile.TemporaryDirectory() as td:
    td = Path(td)

    def dump(name, fields, data):
        with open(td / name, "w", newline="") as h:
            w = csv.DictWriter(h, fieldnames=fields, delimiter="\t", extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    dump("truth.tsv", ["sequence_id", "molecule_type", "length"], truth)
    dump("feat.tsv", ["sequence_id", "start", "end", "feature_type", "label"], features)
    dump("sup.tsv", ["sequence_id", "junction_status", "junction_reads", "level", "evidence_basis"], support)
    dump("loci.tsv", ["sequence_id", "start", "end", "status", "clean_spanning_reads", "reason"], loci)
    out = td / "linkage.tsv"
    r = subprocess.run([sys.executable, str(ROOT / "python" / "truth_amr_linkage.py"), "--truth", str(td / "truth.tsv"), "--features", str(td / "feat.tsv"),
                        "--read-support", str(td / "sup.tsv"), "--read-support-loci", str(td / "loci.tsv"), "--out", str(out)], capture_output=True, text=True)
    check("command line runs", r.returncode == 0, r.stderr[-300:])
    lines = out.read_text().splitlines()
    got = list(csv.DictReader(lines[1:], delimiter="\t"))
    check("output has a comment line, a header and 8 gene rows", lines[0].startswith("# truth_amr_linkage") and len(got) == 8, str(len(got)))
    cli = {g["label"]: g for g in got}
    check("command line joins the loci table: same rung and reason as build() for every gene (an int/str key mismatch once left every gene 'not checked')",
          all(cli[k]["rung"] == str(rows[k]["rung"]) and cli[k]["stopped_because"] == rows[k]["stopped_because"] for k in rows),
          str({k: (cli[k]["rung"], cli[k]["stopped_because"][:40]) for k in cli}))
    check("command line: a spanned gene is not reported as 'not checked'", "not checked" not in cli["g1"]["stopped_because"] and cli["g1"]["rung"] == "4")
    check("build() accepts loci with integer coordinates as the command line passes them",
          {r["label"]: r["rung"] for r in tal.build(truth, features, support, [dict(l, start=int(l["start"]), end=int(l["end"])) for l in loci])}["g1"] == 4)
    r = subprocess.run([sys.executable, str(ROOT / "python" / "truth_amr_linkage.py"), "--truth", str(td / "nope.tsv"), "--features", str(td / "feat.tsv"), "--out", str(out)],
                       capture_output=True, text=True)
    check("a missing truth table is an error", r.returncode != 0)

print("\nFAILED: " + ", ".join(FAILED) if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
