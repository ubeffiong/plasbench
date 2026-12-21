#!/usr/bin/env python3
"""Small scoring and evidence fixes of the December audit."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import score_plasmids  # noqa: E402
import select_operational_method as som  # noqa: E402
import stress_thresholds  # noqa: E402
import truth_provenance as tp  # noqa: E402

# A threshold that admits only unaligned records has no precision: it must not drag the PR curve down.
curve = [{"threshold": "inf", "precision": 1.0, "recall": 0.0, "tp_bp": 0, "fp_bp": 0},
         {"threshold": 0.9, "precision": 0.0, "recall": 0.0, "tp_bp": 0, "fp_bp": 0},
         {"threshold": 0.5, "precision": 1.0, "recall": 1.0, "tp_bp": 100, "fp_bp": 0}]
assert score_plasmids.trapezoidal_auc(curve) == 1.0, score_plasmids.trapezoidal_auc(curve)

# A tool that failed on every stress isolate still appears.
values = stress_thresholds.isolate_values.__globals__
values["power_analysis"].read_scores = lambda *a: {}
out, _metrics = stress_thresholds.isolate_values("x", "", [{"tool": "broken", "sample": "s1", "status": "failed"}], "f1")
assert out == {("short_read", "broken"): {"s1": 0.0}}, out

# Underscored technology names are read.
assert tp.LONG_READ_TECH.search(tp._tokens("OXFORD_NANOPORE"))
assert "words = _tokens(tech_text)" in (ROOT / "python" / "truth_provenance.py").read_text(encoding="utf-8")

# A new selection does not leave an earlier tool's candidate files beside its own.
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "s1").mkdir()
    (tmp / "s1" / "pred_b.plasmid.fasta").write_text(">x\nA\n")
    destination = som.candidate_dir(tmp, "s1")
    destination.mkdir(parents=True)
    (destination / "s1.candidate.bins.tsv").write_text("of tool a\n")
    (destination / "notes.txt").write_text("mine\n")
    assert som.copy_candidate(tmp, "s1", "b", destination) == ["s1.candidate.plasmid.fasta"]
    assert sorted(p.name for p in destination.iterdir()) == ["notes.txt", "s1.candidate.plasmid.fasta"]

    # best_plasmid: the plasmid covering most of the contig, not the one with the most (overlapping) alignment rows
    (tmp / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\npA\tPLASMID\t9000\npB\tPLASMID\t9000\n")
    (tmp / "c.fasta").write_text(">c1\n" + "A" * 3000 + "\n")
    row = "c1\t3000\t{}\t{}\t+\t{}\t9000\t{}\t{}\t{}\t{}\t60\n"
    repeats = [row.format(0, 1000, "pA", s, s + 1000, 1000, 1000) for s in (0, 2000, 4000)]     # the same 1000 bp, three copies
    (tmp / "c.paf").write_text("".join(repeats) + row.format(0, 2500, "pB", 0, 2500, 2500, 2500))
    subprocess.run([sys.executable, str(ROOT / "python" / "contig_classification.py"), "label", "--contigs", str(tmp / "c.fasta"), "--paf", str(tmp / "c.paf"),
                    "--truth", str(tmp / "truth.tsv"), "--labels-out", str(tmp / "l.tsv")], check=True, capture_output=True)
    header, line = (tmp / "l.tsv").read_text().splitlines()[:2]
    assert dict(zip(header.split("\t"), line.split("\t")))["best_plasmid"] == "pB", line

stage = (ROOT / "scripts" / "05_score.sh").read_text(encoding="utf-8")
assert "TRUTH_SHA=\"$(pb_sha256 \"$SCORE_TRUTH\")\"" in stage and "truth=$TRUTH_SHA" in stage, "contig labels are keyed to the truth file they were made from"
print("PASS: audit P2/P3 scoring and evidence fixes")
