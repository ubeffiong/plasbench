#!/usr/bin/env python3
"""A tool that predicts nothing on a plasmid-bearing isolate scores F1 0 under strict scoring too; a blank there made the
whole group's strict confirmation "not assessed"."""
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
from rank_sensitivity import strict_f1  # noqa: E402


def row(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return next(csv.DictReader(handle, delimiter="\t"))


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t5000\np1\tPLASMID\t1000\n")
    (tmp / "pred.fasta").write_text("")
    (tmp / "pred.bins.tsv").write_text("bin_id\tcontig_id\n")
    (tmp / "empty.paf").write_text("")
    run = lambda *a: subprocess.run([sys.executable, *a], check=True, capture_output=True, text=True)
    run(str(ROOT / "python" / "score_plasmids.py"), "--truth", str(tmp / "truth.tsv"), "--paf", str(tmp / "empty.paf"), "--pred-fasta", str(tmp / "pred.fasta"),
        "--ambiguity-paf", str(tmp / "empty.paf"), "--sample", "s", "--tool", "t", "--out", str(tmp / "s.tsv"))
    scored = row(tmp / "s.tsv")
    assert float(scored["f1"]) == 0.0 and float(scored["f1_resolved_strict"]) == 0.0, scored
    assert scored["strict_precision"] == "" and strict_f1(scored) == 0.0, "nothing predicted: precision undefined, strict F1 0"
    assert strict_f1({"strict_precision": "", "recall": ""}) is None, "a plasmid-free isolate stays undefined"
    run(str(ROOT / "python" / "score_bins.py"), "--truth", str(tmp / "truth.tsv"), "--paf", str(tmp / "empty.paf"), "--pred-fasta", str(tmp / "pred.fasta"),
        "--bins", str(tmp / "pred.bins.tsv"), "--ambiguity-paf", str(tmp / "empty.paf"), "--out", str(tmp / "m.tsv"), "--summary", str(tmp / "b.tsv"))
    bins = row(tmp / "b.tsv")
    assert float(bins["lw_bin_f1"]) == 0.0, bins
    assert float(bins["lw_bin_f1_strict"]) == 0.0 and float(bins["lw_bin_f1_resolved_strict"]) == 0.0, bins
# the stage gives an empty prediction an empty all-placements alignment, so the resolved columns are measured
stage = (ROOT / "scripts" / "05_score.sh").read_text(encoding="utf-8")
assert ': > "$AMBIGUITY_PAF"; AMBIGUITY_ARGS=' in stage
# strict agreement counts failures on the same isolates as the registered ranking (the headline rows), never on every isolate
aggregate = (ROOT / "python" / "aggregate_results.py").read_text(encoding="utf-8")
assert 'strict_agreement.annotate(per_track, args.scores, failed, design, {r["sample"] for r in rows if r["f1"] is not None}' in aggregate
print("PASS: an empty prediction scores 0, not blank, under strict scoring")
