#!/usr/bin/env python3
"""The filter sweeps re-match the bins, so they test the binning headline itself (rank_sensitivity.headline_rows).

Two tools on one handmade isolate. Tool "careful" places a small part of the plasmid with confident alignments. Tool "repeats" places all of it, but
most through alignments of MAPQ 0. At the configured MAPQ 20 the first leads; at MAPQ 0 the second does. The sweep must report that change.
"""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import rank_sensitivity as rs  # noqa: E402
import score_bins as sb  # noqa: E402

FAILURES = []
BASE = {"min_length": 200, "min_identity": 0.90, "min_mapq": 20, "min_query_coverage": 0.20}


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


def paf(name, start, end, mapq):
    n = end - start
    return "\t".join(map(str, (name, n, 0, n, "+", "p1", 10000, start, end, n, n, mapq, "tp:A:P"))) + "\n"


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    sample = work / "s1"
    sample.mkdir()
    (sample / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\nc\tCHROMOSOME\t100000\np1\tPLASMID\t10000\n", encoding="utf-8")
    records = {"careful": [("a", 0, 4000, 60)], "repeats": [("b", 0, 2000, 60), ("d", 2000, 10000, 0)]}
    for tool, alignments in records.items():
        (sample / f"{tool}.pred_vs_ref.paf").write_text("".join(paf(*row) for row in alignments), encoding="utf-8")
        (sample / f"pred_{tool}.bins.tsv").write_text("bin_id\tsequence_id\n" + "".join(f"x\t{row[0]}\n" for row in alignments), encoding="utf-8")

    recorded = {tool: sb.headline_binning_f1(str(sample / f"{tool}.pred_vs_ref.paf"), str(sample / "truth.tsv"), str(sample / f"pred_{tool}.bins.tsv"), **BASE)
                for tool in records}
    check("at the configured filters: 4,000 of 10,000 bases against 2,000", abs(recorded["careful"] - 8 / 14) < 1e-9 and abs(recorded["repeats"] - 4 / 12) < 1e-9, recorded)
    rows = [{"sample": "s1", "tool": tool, "analysis_track": "short_read", "lw_bin_f1": f"{value:.4f}"} for tool, value in recorded.items()]
    rows.append({"sample": "s1", "tool": "classifier_without_bins", "analysis_track": "short_read", "lw_bin_f1": ""})
    out, drift = rs.headline_rows(rows, work, None, BASE)
    by = {(r["variant"], r["tool"]): r for r in out}
    check("the baseline reproduces the recorded headline", drift and max(drift)[0] <= rs.BASELINE_TOLERANCE, drift)
    check("only binning results take part", {r["tool"] for r in out} == set(records), {r["tool"] for r in out})
    check("the leader at the configured filters", by[("headline:baseline", "careful")]["rank"] == 1)
    flipped = by[("headline:mapq=0", "repeats")]
    check("at MAPQ 0 the other tool leads, and the row says the top changed", flipped["rank"] == 1 and flipped["top_matches_baseline"] == "no"
          and flipped["compared_with"] == "headline:baseline", flipped)
    check("a setting equal to the configured one writes no row", ("headline:mapq=20", "careful") not in by)
    lines, sensitive = rs.summarise(out)
    check("the summary reports the change", sensitive and any("headline:mapq=0" in line for line in lines) and not any("headline:baseline" in line for line in lines), lines)
    (sample / "careful.pred_vs_ref.paf").write_text("broken\n", encoding="utf-8")
    out, _ = rs.headline_rows(rows, work, None, BASE)
    check("an unreadable alignment file leaves that tool out instead of stopping the analysis", "repeats" in {r["tool"] for r in out}, out[:2])

if FAILURES:
    print("HEADLINE SWEEP TESTS FAILED")
    sys.exit(1)
print("ALL HEADLINE SWEEP TESTS PASSED")
