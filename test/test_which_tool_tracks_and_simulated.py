#!/usr/bin/env python3
"""Tracks are never merged in the which-tool strata (PB-008), evidence chips say what the data are (PB-024), simulated isolates stay out of the descriptive tables of a
real cohort (PB-023) and a failure on an isolate with nothing to find is not a zero in the cost table (PB-044)."""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import cost_accuracy  # noqa: E402
import plasbench_common as common  # noqa: E402
import plasmid_diagnosis  # noqa: E402
import report_which_tool as rwt  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  [{str(detail)[:300]}]"))
    if not ok:
        FAILED.append(name)


rows = [{"analysis_track": track, "tool": "x", "feature_type": "size_band", "label": "<10kb", "n_plasmids": "9", "n_samples": "9", "mean_completeness": value, "underpowered": "false"}
        for track, value in (("short_read", "0.20"), ("long_read", "0.95"))]
html = str(rwt.stratum_block(rows))
check("one line per track, both values shown", "20% of the plasmid" in html and "95% of the plasmid" in html and "short_read" in html and "long_read" in html, html)
check("a simulated cohort is not called measured", "Simulated only" in str(rwt.stratum_block(rows, simulated=True)) and "Measured" not in str(rwt.stratum_block(rows, simulated=True)))
one = [{"analysis_track": "short_read", "tool": "x", "plasmids": "1", "share_whole": "1"}]
check("an error profile of one plasmid is underpowered", "Underpowered" in str(rwt.diagnosis_block(one)))
cost = [{"tool": "x", "status": "no_runs_with_runtime"}]
check("a cost that could not be computed is not assessed", "Not assessed" in str(rwt.cost_block(cost)) and "Underpowered" not in str(rwt.cost_block(cost)))

sheet = [{"sample_id": "real"}, {"sample_id": "sim", "truth_source": "simulated"}]
check("simulated isolates are left out beside real ones", common.simulated_to_exclude(sheet) == {"sim"})
check("a wholly simulated cohort is described as it is", common.simulated_to_exclude(sheet[1:]) == set())
mult = [{"sample": s, "tool": "x", "combined_coverage": "1", "best_candidate_coverage": "1", "n_chimeric_touching": "0"} for s in ("real", "sim")]
check("the error profile counts the real isolate only", plasmid_diagnosis.build(mult, [], leave_out={"sim"})[0]["plasmids"] == 1)


def write(path, fields, data):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(data)


with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    write(t / "scores.tsv", ["sample", "tool", "analysis_track", "f1"], [{"sample": f"s{i}", "tool": "x", "analysis_track": "short_read", "f1": "0.9"} for i in range(5)])
    status = [{"sample": f"s{i}", "tool": "x", "status": "completed", "runtime_seconds": "3600"} for i in range(5)]
    status.append({"sample": "empty", "tool": "x", "status": "failed", "runtime_seconds": "3600"})
    write(t / "sheet.tsv", ["sample_id"], [{"sample_id": s} for s in ["s0", "s1", "s2", "s3", "s4", "empty"]])
    got = cost_accuracy.build(str(t / "scores.tsv"), "", status, [], str(t / "sheet.tsv"), 1)
    check("a failure with nothing to find is not a zero", got and got[0]["mean_endpoint"] == "0.9000", got)
if FAILED:
    sys.exit("FAILED: " + ", ".join(FAILED))
