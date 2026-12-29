#!/usr/bin/env python3
"""python/amr_chromosomal_leak.py: a chromosomal resistance gene reported as plasmid-borne.

Unit cases on classify() and an end-to-end run on a tiny PAF:
  gene on the chromosome covered by a record that is in a bin        -> leaked_into_prediction
  covered by a record that is in NO bin (binner)                     -> not_in_prediction (an unbinned record is not a predicted plasmid record)
  covered by a record of a tool that writes no bins                  -> leaked_into_prediction
  covered only 60% (below the 0.90 floor)                            -> not_in_prediction
  covering record labelled AMBIGUOUS                                 -> shared_record, left out of the rate
  no chromosomal gene at all                                         -> rate is None (blank), never 0
Genes on a plasmid are not rows.
"""
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import amr_chromosomal_leak as acl  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILED.append(name)


def call(start, end, label="blaX"):
    return {"sequence_id": "chr", "start": str(start), "end": str(end), "label": label}


covered = {"chr": [("r_bin", 1900, 2900), ("r_free", 5000, 6000), ("r_part", 8000, 8600)]}
membership = {"r_bin": "b1"}
rows = acl.classify([call(2000, 2300)], covered, membership, True, {}, 0.9)
check("covered by a binned record: leaked", rows[0]["status"] == "leaked_into_prediction" and rows[0]["assigned_bin"] == "b1", str(rows))
rows = acl.classify([call(5100, 5400)], covered, membership, True, {}, 0.9)
check("covered by an unbinned record of a binner: not in prediction", rows[0]["status"] == "not_in_prediction", str(rows))
rows = acl.classify([call(5100, 5400)], covered, {}, False, {}, 0.9)
check("a tool without bins: any covering record counts", rows[0]["status"] == "leaked_into_prediction", str(rows))
rows = acl.classify([call(8000, 9000)], covered, {}, False, {}, 0.9)
check("covered 60% only: not in prediction", rows[0]["status"] == "not_in_prediction", str(rows))
rows = acl.classify([call(2000, 2300)], covered, membership, True, {"r_bin": "AMBIGUOUS"}, 0.9)
check("an AMBIGUOUS record is shared, not a leak", rows[0]["status"] == "shared_record", str(rows))
s = acl.summarise(acl.classify([call(2000, 2300), call(5100, 5400), call(8000, 9000)], covered, {"r_bin": "b1", "r_free": "b2"}, True, {}, 0.9))
check("rate = leaked / assessed", s["calls"] == 3 and s["leaked"] == 2 and abs(s["rate"] - 2 / 3) < 1e-9, str(s))
s = acl.summarise(acl.classify([call(2000, 2300)], covered, membership, True, {"r_bin": "AMBIGUOUS"}, 0.9))
check("only shared calls: rate is blank, not 0", s["rate"] is None, str(s))
check("no chromosomal gene: rate is blank, not 0", acl.summarise([])["rate"] is None)

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    (td / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t10000\npA\tPLASMID\t3000\n")
    with open(td / "feat.tsv", "w") as h:
        h.write("sequence_id\tstart\tend\tfeature_type\tlabel\n")
        h.write("chr\t2000\t2300\tamr\tblaCHR\n")        # chromosomal gene covered by r1
        h.write("chr\t6000\t6300\tamr\tqnrCHR\n")        # chromosomal gene not covered
        h.write("pA\t100\t400\tamr\tblaPLA\n")           # plasmid gene: not a row
        h.write("chr\t100\t200\trRNA\t16S\n")            # not a resistance gene
    (td / "pred.fasta").write_text(">r1\n" + "A" * 1000 + "\n>r2\n" + "A" * 500 + "\n")
    paf = ["r1\t1000\t0\t1000\t+\tchr\t10000\t1900\t2900\t1000\t1000\t60", "r2\t500\t0\t500\t+\tpA\t3000\t0\t500\t500\t500\t60"]
    (td / "reads.paf").write_text("\n".join(paf) + "\n")
    (td / "bins.tsv").write_text("sequence_id\tbin_id\nr1\tb1\nr2\tb2\n")
    out = td / "leak.tsv"
    cmd = [sys.executable, str(ROOT / "python" / "amr_chromosomal_leak.py"), "--sample", "s1", "--tool", "t1", "--truth", str(td / "truth.tsv"),
           "--features", str(td / "feat.tsv"), "--paf", str(td / "reads.paf"), "--pred-fasta", str(td / "pred.fasta"), "--out", str(out)]
    r = subprocess.run(cmd + ["--bins", str(td / "bins.tsv")], capture_output=True, text=True)
    check("command line runs", r.returncode == 0, r.stderr[-400:])
    got = list(csv.DictReader(out.read_text().splitlines(), delimiter="\t"))
    status = {g["label"]: g["status"] for g in got}
    check("only the two chromosomal resistance genes are rows", set(status) == {"blaCHR", "qnrCHR"}, str(status))
    check("the covered chromosomal gene leaked, the other did not", status == {"blaCHR": "leaked_into_prediction", "qnrCHR": "not_in_prediction"}, str(status))
    check("the summary line is written to stderr", "1 of 2 chromosomal resistance-gene call(s)" in r.stderr, r.stderr[-300:])
    (td / "empty.fasta").write_text("")
    r = subprocess.run([a if a != str(td / "pred.fasta") else str(td / "empty.fasta") for a in cmd], capture_output=True, text=True)
    got = list(csv.DictReader(out.read_text().splitlines(), delimiter="\t"))
    check("an empty prediction leaks nothing", r.returncode == 0 and all(g["status"] == "not_in_prediction" for g in got), r.stderr[-300:])

print("\nFAILED: " + ", ".join(FAILED) if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
