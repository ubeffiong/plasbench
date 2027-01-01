#!/usr/bin/env python3
"""alignment_gate_audit.py: a row that crosses a large gap fails the row-identity gate but is rescued by gap-compressed identity; plain rows are
untouched; an unaligned record counts as predicted; bad input fails loudly. Synthetic data only."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "python" / "alignment_gate_audit.py"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def paf(q, qlen, qs, qe, t, tlen, ts, te, matches, block, mapq, extra):
    return "\t".join(map(str, [q, qlen, qs, qe, "+", t, tlen, ts, te, matches, block, mapq])) + "\t" + "\t".join(extra) + "\n"


def run(results, data="", extra=()):
    cmd = [sys.executable, "-I", str(SCRIPT), "--results-dir", str(results)] + (["--data-dir", str(data)] if data else []) + list(extra)
    return subprocess.run(cmd, capture_output=True, text=True)


def rows(stdout):
    lines = stdout.strip().splitlines()
    head = lines[0].split("\t")
    return [dict(zip(head, line.split("\t"))) for line in lines[1:]]


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    sample = tmp / "results" / "s1"
    sample.mkdir(parents=True)
    (tmp / "data" / "s1").mkdir(parents=True)
    (tmp / "data" / "s1" / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t9000\nplas\tPLASMID\t5000\n")
    # r1: 1000 query bases aligned across a 1000-base deletion: block 2000, matches 1000 -> row identity 0.50, gap-compressed 0.9999
    # r2: 500 clean bases, identity 1.0; r3: no alignment at all (300 bp)
    (sample / "toolx.pred_vs_ref.all.paf").write_text(
        paf("r1", 1000, 0, 1000, "plas", 5000, 1000, 3000, 1000, 2000, 60, ["tp:A:P", "de:f:0.0001", "cg:Z:500M1000D500M"])
        + paf("r2", 500, 0, 500, "plas", 5000, 4000, 4500, 500, 500, 60, ["tp:A:P", "de:f:0.0", "cg:Z:500M"]))
    (sample / "pred_toolx.plasmid.fasta").write_text(">r1\n" + "A" * 1000 + "\n>r2\n" + "C" * 500 + "\n>r3\n" + "G" * 300 + "\n")
    done = run(tmp / "results", tmp / "data")
    check("runs", done.returncode == 0, done.stderr)
    r = rows(done.stdout)[0] if done.returncode == 0 else {}
    check("predicted bases include the unaligned record", r.get("predicted_bp") == "1800", r)
    check("only the clean row is retained", r.get("retained_query_bp") == "500", r)
    check("the gapped row is rejected by row identity only", r.get("rejected_by_row_identity_bp") == "1000", r)
    check("and is rescued by gap-compressed identity", r.get("rescued_by_gap_compressed_bp") == "1000", r)
    check("truth bases: clean row only before, matched columns after",
          r.get("truth_bp_retained") == "500" and r.get("truth_bp_if_gap_compressed") == "1500", r)
    check("no row lacks the de tag", r.get("rows_without_de_tag") == "0", r)
    strict = run(tmp / "results", tmp / "data", ["--min-alignment-identity", "0.30"])
    r2 = rows(strict.stdout)[0]
    check("a lower identity floor retains the gapped row too", r2.get("retained_query_bp") == "1500" and r2.get("rejected_by_row_identity_bp") == "0", r2)
    out = tmp / "audit.tsv"
    run(tmp / "results", tmp / "data", ["--out", str(out)])
    check("--out writes the table", out.is_file() and out.read_text().count("\n") == 2)
    missing = run(tmp / "nowhere")
    check("no PAF files exits 1 with a message", missing.returncode == 1 and "stage 5" in missing.stderr, missing.stderr)

print("ALIGNMENT GATE AUDIT TEST " + ("FAILED" if FAILURES else "PASSED"))
sys.exit(1 if FAILURES else 0)
