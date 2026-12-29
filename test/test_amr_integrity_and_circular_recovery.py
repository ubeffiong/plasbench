#!/usr/bin/env python3
"""python/amr_gene_integrity.py (frameshift in a recovered resistance gene) and python/circular_recovery.py (a truth plasmid as one closed record).

Gene integrity, from constructed CIGARs (gene at 100-400 on `chr`; alignment starts at target 0):
  400M                         intact (no indel)
  150M1D250M... deletion of 1  frameshift (net -1)
  150M3I247M                   intact (a whole codon inserted)
  150M1I50M1D199M              intact (a one-base insertion and a one-base deletion cancel inside the gene)
  1D and 1I outside the gene   intact (indels outside the gene are not the gene's)
  alignment covers 50% of it   not_covered
Circular recovery:
  plasmid covered 100% by a 1.0x record flagged circular=true   single_record yes, record_circular yes
  record 3x the plasmid length                                  single_record no (it carries other sequence)
  two records each covering half                                single_record no
  a FASTA with no circular= token                               topology_reported no, record_circular blank, circular_recovery blank (never 0)
  truth topology not recorded                                   circular_recovery blank
"""
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import amr_gene_integrity as agi  # noqa: E402
import circular_recovery as cr  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILED.append(name)


GENE = [{"sequence_id": "chr", "start": "100", "end": "400", "label": "blaX"}]


def verdict(cigar, ts=0, te=600):
    return agi.classify(GENE, {"chr": [("r1", ts, te, cigar)]}, 0.9)[0]


check("no indel: intact", verdict("600M")["status"] == "intact")
r = verdict("150M1D450M", te=601)
check("a 1 bp deletion inside the gene: frameshift, net -1", r["status"] == "frameshift" and r["indel_net_bp"] == -1, str(r))
r = verdict("150M3I447M", te=597)
check("a 3 bp insertion inside the gene is a whole codon: intact", r["status"] == "intact" and r["indel_net_bp"] == 3, str(r))
r = verdict("150M1I50M1D399M", te=601)
check("1 bp insertion and 1 bp deletion inside the gene cancel: intact, 2 events", r["status"] == "intact" and r["indel_events"] == 2, str(r))
r = verdict("50M1D549M", te=601)
check("an indel outside the gene is not the gene's", r["status"] == "intact" and r["indel_events"] == 0, str(r))
r = verdict("450M1I149M", te=599)
check("an insertion after the gene end is not the gene's", r["status"] == "intact", str(r))
r = verdict("250M", ts=0, te=250)
check("covering only half of the gene: not_covered", r["status"] == "not_covered" and r["indel_net_bp"] == "", str(r))
check("no alignment at all: not_covered", agi.classify(GENE, {}, 0.9)[0]["status"] == "not_covered")
r = verdict("350M2D250M", te=602)
check("a 2 bp deletion: frameshift", r["status"] == "frameshift", str(r))
s = agi.summarise([{"status": "intact"}, {"status": "intact"}, {"status": "frameshift"}, {"status": "not_covered"}])
check("rate = intact / (intact + frameshift); not_covered left out", abs(s["rate"] - 2 / 3) < 1e-9 and s["genes"] == 4, str(s))
check("no covered gene: rate blank, not 0", agi.summarise([{"status": "not_covered"}])["rate"] is None)
check("a deletion straddling the gene start is clipped to the gene", agi.indels_in_window("90M20D100M", 0, 100, 400) == [(100, -10)], str(agi.indels_in_window("90M20D100M", 0, 100, 400)))

plasmids = {"pA": 1000, "pB": 1000, "pC": 1000}
covered = {"pA": [("recA", 0, 1000)], "pB": [("big", 0, 1000)], "pC": [("h1", 0, 500), ("h2", 500, 1000)]}
lengths = {"recA": 1000, "big": 3000, "h1": 500, "h2": 500}
headers = {"recA": "recA length=1000 circular=true", "big": "big circular=true", "h1": "h1 circular=false", "h2": "h2 circular=false"}
rows = {r["sequence_id"]: r for r in cr.classify(plasmids, covered, lengths, headers, {"pA": "yes", "pB": "yes", "pC": "yes"}, 0.95, 1.05)}
check("pA: one record, flagged circular", rows["pA"]["single_record"] == "yes" and rows["pA"]["record_circular"] == "yes", str(rows["pA"]))
check("pB: a record 3x the plasmid is not the plasmid", rows["pB"]["single_record"] == "no" and rows["pB"]["covering_record"] == "", str(rows["pB"]))
check("pC: two half records are not one record", rows["pC"]["single_record"] == "no", str(rows["pC"]))
s = cr.summarise(list(rows.values()))
check("circular_recovery 1/3; single_record_rate 1/3", abs(s["circular_recovery"] - 1 / 3) < 1e-9 and abs(s["single_record_rate"] - 1 / 3) < 1e-9, str(s))
rows_no_topo = cr.classify(plasmids, covered, lengths, {"recA": "recA length=1000", "big": "big", "h1": "h1", "h2": "h2"}, {"pA": "yes"}, 0.95, 1.05)
s = cr.summarise(rows_no_topo)
check("a tool that writes no topology: record_circular blank, circular_recovery blank (not 0), single-record rate still given",
      all(r["record_circular"] == "" and r["topology_reported"] == "no" for r in rows_no_topo) and s["circular_recovery"] is None and abs(s["single_record_rate"] - 1 / 3) < 1e-9, str(s))
s = cr.summarise(cr.classify(plasmids, covered, lengths, headers, {}, 0.95, 1.05))
check("truth topology not recorded: circular_recovery blank", s["circular_recovery"] is None, str(s))
check("circular= tokens: true/Y yes, false/N no, none blank", cr.circular_flag("a circular=true") == "yes" and cr.circular_flag("a circular=Y") == "yes" and
      cr.circular_flag("a circular=false") == "no" and cr.circular_flag("a circular=N") == "no" and cr.circular_flag("a length=5") == "")
check("no truth plasmid: single_record_rate blank", cr.summarise([])["single_record_rate"] is None)

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    (td / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t10000\npA\tPLASMID\t1000\n")
    (td / "pred.fasta").write_text(">recA circular=true\n" + "A" * 1000 + "\n")
    (td / "reads.paf").write_text("recA\t1000\t0\t1000\t+\tpA\t1000\t0\t1000\t1000\t1000\t60\tcg:Z:1000M\n")
    (td / "circ.tsv").write_text("sequence_id\tis_circular\nchr\tyes\npA\tyes\n")
    out = td / "cr.tsv"
    r = subprocess.run([sys.executable, str(ROOT / "python" / "circular_recovery.py"), "--sample", "s", "--tool", "t", "--truth", str(td / "truth.tsv"), "--paf", str(td / "reads.paf"),
                        "--pred-fasta", str(td / "pred.fasta"), "--circularity", str(td / "circ.tsv"), "--out", str(out)], capture_output=True, text=True)
    got = list(csv.DictReader(out.read_text().splitlines(), delimiter="\t"))
    check("circular_recovery command line", r.returncode == 0 and len(got) == 1 and got[0]["single_record"] == "yes" and got[0]["record_circular"] == "yes" and got[0]["truth_circular"] == "yes", r.stderr[-300:] + str(got))
    (td / "genes.tsv").write_text("sequence_id\tstart\tend\tgene_name\npA\t100\t400\tblaX\n")
    (td / "g.paf").write_text("recA\t1000\t0\t1001\t+\tpA\t1000\t0\t1000\t1000\t1001\t60\tcg:Z:200M1I800M\n")
    out2 = td / "agi.tsv"
    r = subprocess.run([sys.executable, str(ROOT / "python" / "amr_gene_integrity.py"), "--sample", "s", "--tool", "t", "--paf", str(td / "g.paf"), "--amr-truth", str(td / "genes.tsv"),
                        "--out", str(out2)], capture_output=True, text=True)
    got = list(csv.DictReader(out2.read_text().splitlines(), delimiter="\t"))
    check("amr_gene_integrity command line: a 1 bp insertion inside the gene is a frameshift", r.returncode == 0 and got[0]["status"] == "frameshift" and got[0]["label"] == "blaX", r.stderr[-300:] + str(got))
    r = subprocess.run([sys.executable, str(ROOT / "python" / "amr_gene_integrity.py"), "--sample", "s", "--tool", "t", "--paf", str(td / "g.paf"), "--out", str(out2)], capture_output=True, text=True)
    check("amr_gene_integrity without a gene table is an error", r.returncode != 0)

print("\nFAILED: " + ", ".join(FAILED) if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
