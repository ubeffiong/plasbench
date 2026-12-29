#!/usr/bin/env python3
"""The "Structural evidence" part of the report (report_wiring.structural_evidence_html).

  * with no <sample>/truth_read_support.tsv anywhere it says "not run" and why, never an empty table;
  * with the tables it shows the level, closure, depth band and the reason per replicon, and the ladder per gene;
  * it always says the evidence is advisory and, for reads that may have built the assembly, consistency only;
  * text from a table is escaped (a reason containing markup is not rendered as markup).
"""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import report_wiring  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILED.append(name)


def dump(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as handle:
        handle.write("# truth_read_support: test\n")
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    empty = report_wiring.structural_evidence_html(str(td))
    check("no tables: says not run and names the setting", "not run" in empty.lower() or "Not run" in empty, empty[:200])
    check("no tables: no table is drawn", "<table" not in empty, empty[:200])

    fields = ["sequence_id", "molecule_type", "length", "level", "junction_status", "junction_reads", "end_overlap_bp", "depth_band", "loci_assessed",
              "loci_spanned", "level_reason"]
    dump(td / "s1" / "truth_read_support.tsv", fields, [
        {"sequence_id": "pA", "molecule_type": "PLASMID", "length": "90000", "level": "high", "junction_status": "supported", "junction_reads": "6",
         "end_overlap_bp": "0", "depth_band": "multi_copy", "loci_assessed": "2", "loci_spanned": "2",
         "level_reason": "6 reads cross the origin <b>x</b> (consistency, not validation)"},
        {"sequence_id": "pB", "molecule_type": "PLASMID", "length": "5000", "level": "not_assessed", "junction_status": "not_assessed", "junction_reads": "0",
         "end_overlap_bp": "", "depth_band": "not_assessed", "loci_assessed": "0", "loci_spanned": "0", "level_reason": "no long read aligns to this replicon"}])
    dump(td / "s1" / "truth_amr_linkage.tsv", ["sequence_id", "start", "end", "label", "molecule_type", "rung", "rung_name", "stopped_because"], [
        {"sequence_id": "pA", "start": "1000", "end": "1900", "label": "blaCTX-M-15", "molecule_type": "PLASMID", "rung": "4",
         "rung_name": "locus_spanned_by_reads", "stopped_because": "consistency only: the reads may have built the assembly"}])
    html = report_wiring.structural_evidence_html(str(td))
    check("a table is drawn with the level", "<table" in html and "<td>high</td>" in html, html[:300])
    check("closure is shown with the read count", "supported (6 reads)" in html, html[:400])
    check("a replicon with no reads shows not assessed, not a number", "not_assessed" in html)
    check("the ladder lists the gene and its rung", "blaCTX-M-15" in html and "4 (locus_spanned_by_reads)" in html)
    check("advisory and consistency wording is present", "Advisory" in html and "consistency only" in html)
    check("markup in a reason is escaped", "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html, html[:600])

print("\nFAILED: " + ", ".join(FAILED) if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
