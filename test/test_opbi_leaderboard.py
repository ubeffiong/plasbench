#!/usr/bin/env python3
"""python/opbi_leaderboard.py: every panel isolate is counted for every tool, a missing one as a failure, and the real aggregation produces the table."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import opbi_leaderboard as lb  # noqa: E402
from benchmark_panels import read_tsv  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f" [{detail}]"))
    if not ok:
        failures.append(label)


found = lb.panels()
check("the four OPBI panels are found", set(found) == {"opbi-independent-classification", "opbi-independent-binning", "opbi-independent-reassembly", "opbi-negative-controls"}, sorted(found))
manifest, panel, samples = found["opbi-independent-classification"]

rows = [{"panel_id": "p", "panel_release": "1.0.0", "tool_id": t, "added": d, "submission_id": i} for t, d, i in
        (("a", "2027-01-01", "old"), ("a", "2027-02-01", "new"), ("b", "2027-01-01", "only"))]
used, unused = lb.choose(rows, "p", "1.0.0")
check("one submission per tool: the latest, and the rest are named as not used", [r["submission_id"] for r in used] == ["new", "only"] and [r["submission_id"] for r in unused] == ["old"])

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    scored = {}
    for tool, have, value in (("platon", samples, 0.9), ("genomad", samples[:100], 0.8)):
        results = work / tool
        results.mkdir()
        lb.write_table(results / "scores.tsv", ["sample", "tool", "analysis_track", "precision", "recall", "f1", "strict_precision", "true_plasmid_count"],
                       [{"sample": s, "tool": tool, "analysis_track": "short_read", "precision": value, "recall": value, "f1": value, "strict_precision": value,
                         "true_plasmid_count": 1} for s in have])
        scored[tool] = results
    columns, scores, status = lb.merge(samples, scored)
    missing = [s for s in status if s["tool"] == "genomad" and s["status"] == "failed"]
    check("every isolate has a status for every tool", len(status) == 2 * len(samples), len(status))
    check("an isolate a submission did not deliver is a failure, with the reason", len(missing) == len(samples) - 100 and "counted as a failure" in missing[0]["reason"])
    lb.write_table(work / "scores.tsv", columns, scores)
    lb.write_table(work / "tool_status.tsv", ["sample", "tool", "status", "prediction_fasta", "reason"], status)
    lb.write_table(work / "provenance.tsv", ["sample", "reference_tier", "evaluation_independence", "base_level_metrics_valid"],
                   [{"sample": s, "reference_tier": "2", "evaluation_independence": "independent", "base_level_metrics_valid": "yes"} for s in samples])
    table = lb.aggregate(work, ROOT / panel["cohort_sheet"], ["--capabilities", str(ROOT / "config" / "tool_capabilities.tsv"), "--truth-provenance", str(work / "provenance.tsv")])
    got = {r["tool"]: r for r in read_tsv(table)[0]}
    check("the real aggregation ranks both on all isolates", set(got) == {"platon", "genomad"} and int(got["genomad"]["n_completed"]) + int(got["genomad"]["n_failed"]) == len(samples), got.get("genomad"))
    check("failures lower the score: they are scored zero", float(got["genomad"]["ranking_score"]) < 0.79 and float(got["platon"]["ranking_score"]) > 0.89,
          (got["genomad"].get("ranking_score"), got["platon"].get("ranking_score")))
    check("the columns the board reads exist", {"rank", "is_baseline", "ranking_ci_low", "ranking_ci_high", "significant_vs_runner_up", "leader_confirmed_strict",
                                                 "strict_significant_vs_runner_up"} <= set(got["platon"]), sorted(got["platon"])[:10])
    try:
        lb.build(work, work, work / "out", allowed=set())
    except (lb.LeaderboardError, ValueError, OSError):
        check("a folder that is not a submissions repository is refused", True)
    else:
        check("a folder that is not a submissions repository is refused", False)

with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    (base / "data" / "s1").mkdir(parents=True)
    (base / "results" / "s1").mkdir(parents=True)
    (base / "data" / "s1" / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t5000\np1\tPLASMID\t2000\np2\tPLASMID\t1000\n", encoding="utf-8")
    (base / "results" / "s1" / "pred_t.plasmid.fasta").write_text(">c1\n" + "A" * 800 + "\n", encoding="utf-8")
    hit = ["c1", "800", "0", "800", "+", "p1", "2000", "100", "900", "800", "800", "60"]
    (base / "results" / "s1" / "t.pred_vs_ref.paf").write_text("\t".join(hit) + "\n", encoding="utf-8")
    got = lb.coverage(base / "results", "t", base / "data", ["s1", "s2"])
    check("recovered positions come from the scored alignment; a missed plasmid has none; chromosomes are left out",
          [(r["plasmid"], r["intervals"]) for r in got] == [("p1", "100-900"), ("p2", "")], got)

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("OPBI LEADERBOARD TESTS PASSED")
