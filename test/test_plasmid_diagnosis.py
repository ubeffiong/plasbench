#!/usr/bin/env python3
"""plasmid_diagnosis.py: one comparable error profile per tool from the candidate-multiplicity table."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import plasmid_diagnosis as pd  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def row(tool, plasmid, outcome, best, combined, frags=0, redundant=0, chimeric=0, touching=1, sample="s1"):
    return {"sample": sample, "tool": tool, "plasmid": plasmid, "outcome": outcome, "best_candidate_coverage": str(best), "combined_coverage": str(combined), "n_fragments": str(frags),
            "n_redundant": str(redundant), "n_chimeric_touching": str(chimeric), "n_touching": str(touching), "n_candidates": str(max(touching - chimeric, 0))}


def main():
    f = pd.flags(row("t", "p", "single", 1.0, 1.0), 0.95, 0.05)
    check("a single complete record is whole and only whole", f["whole"] and f["whole_only"] and not f["fragmented"] and not f["chimeric"], f)
    f = pd.flags(row("t", "p", "fragmented", 0.4, 0.9, frags=2, touching=3), 0.95, 0.05)
    check("fragments are fragmented, not whole", f["fragmented"] and not f["whole"], f)
    f = pd.flags(row("t", "p", "single", 1.0, 1.0, chimeric=1), 0.95, 0.05)
    check("a complete record fused to chromosome is chimeric and not whole", f["chimeric"] and not f["whole"], f)
    f = pd.flags(row("t", "p", "missed", 0.0, 0.0, touching=0), 0.95, 0.05)
    check("a missed plasmid is only missed", f["missed"] and not f["whole"] and not f["fragmented"], f)
    f = pd.flags(row("t", "p", "fragmented_and_duplicated", 0.5, 0.9, frags=1, redundant=1, touching=3), 0.95, 0.05)
    check("a plasmid can be fragmented and duplicated at once", f["fragmented"] and f["duplicated"], f)
    check("an unreadable coverage is skipped, not zero", pd.flags({"combined_coverage": ""}, 0.95, 0.05) is None)
    check("a blank count of chimeric candidates is skipped, never read as none", pd.flags({"combined_coverage": "1.0", "best_candidate_coverage": "1.0", "n_chimeric_touching": ""}, 0.95, 0.05) is None)

    table = [row("binner", "p1", "single", 1.0, 1.0), row("binner", "p2", "fragmented", 0.5, 0.95, frags=1, touching=2),
             row("seq", "p1", "single", 1.0, 1.0), row("seq", "p2", "missed", 0.0, 0.0, touching=0), row("seq", "p3", "single", 1.0, 1.0, chimeric=1)]
    rows = {r["tool"]: r for r in pd.build(table, [{"sample": "s1", "tool": "binner", "analysis_track": "hybrid"}])}
    check("shares are per truth plasmid", rows["binner"]["plasmids"] == 2 and rows["binner"]["share_whole"] == "0.5000" and rows["binner"]["share_fragmented"] == "0.5000", rows["binner"])
    check("the track comes from the scores, else short_read", rows["binner"]["analysis_track"] == "hybrid" and rows["seq"]["analysis_track"] == "short_read")
    check("a tool that writes sequences gets the same columns", rows["seq"]["share_missed"] == "0.3333" and rows["seq"]["share_chimeric"] == "0.3333" and rows["seq"]["whole"] == 1, rows["seq"])
    check("shares are not forced to sum to one", float(rows["binner"]["share_whole"]) + float(rows["binner"]["share_fragmented"]) == 1.0 and rows["seq"]["whole_only"] == 1)

    one = pd.build([row("t", "p", "single", 1.0, 1.0, chimeric=1, touching=2)], [])[0]
    check("candidates per recovered plasmid counts its candidates, not a chimera that only touches it", one["mean_candidates_per_recovered_plasmid"] == "1.000", one)

    scorers = ("aggregate_results.py", "select_operational_method.py", "recommendation_model.py", "decision_summary.py")
    check("no scorer, ranking or recommender reads the diagnosis table", not any("plasmid_diagnosis" in (ROOT / "python" / s).read_text(encoding="utf-8") for s in scorers))


main()
if FAILURES:
    print("PLASMID DIAGNOSIS TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL PLASMID DIAGNOSIS TESTS PASSED")
