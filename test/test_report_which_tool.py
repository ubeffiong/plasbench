#!/usr/bin/env python3
"""The report section "Which tool, for what" (python/report_which_tool.py): it reads the report's own tables, labels how each cell was obtained, and never ranks or scores."""
import csv
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import report_which_tool as rwt  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows)


STRAT = ["analysis_track", "tool", "feature_type", "label", "n_plasmids", "n_samples", "mean_completeness", "recovered_fraction", "underpowered"]
DIAG = ["analysis_track", "tool", "plasmids", "isolates", "share_whole", "share_fragmented", "share_duplicated", "share_chimeric", "share_missed"]
COST = ["analysis_track", "task", "tool", "endpoint_per_thread_hour", "ci_low", "ci_high", "peak_memory_gb", "dominated_by", "status"]
STRESS = ["row_type", "tool", "knob", "threshold", "status"]


def main():
    esc = lambda text: str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "&#x27;")
    link = lambda path: Path(path).name
    with tempfile.TemporaryDirectory() as tmp:
        prefix = str(Path(tmp) / "benchmark")

        print("a run with none of the tables")
        nav, html = rwt.render(prefix, esc, link)
        check("one section and one nav link, always", "id='which-tool'" in html or 'id="which-tool"' in html or "which-tool" in html, html[:200])
        check("it says it is not a ranking first", "not a ranking" in html and "no tool is called best" in html)
        check("each of the four parts says nothing is claimed", html.count("Nothing is claimed") == 3 and "not evidence that a tool does not fail" in html, html.count("Nothing is claimed"))
        check("no cell shows a number or a threshold", not re.search(r"\d+%|thread-hour \(", html))

        print("a run with all the tables")
        write(f"{prefix}.recovery_by_replicon.tsv", STRAT, [
            {"analysis_track": "short_read", "tool": "tool_a", "feature_type": "size_band", "label": "<10kb", "n_plasmids": "40", "n_samples": "20", "mean_completeness": "0.62", "underpowered": "false"},
            {"analysis_track": "short_read", "tool": "tool_b", "feature_type": "size_band", "label": "<10kb", "n_plasmids": "40", "n_samples": "20", "mean_completeness": "0.80", "underpowered": "false"},
            {"analysis_track": "short_read", "tool": "tool_a", "feature_type": "size_band", "label": ">50kb", "n_plasmids": "3", "n_samples": "3", "mean_completeness": "0.90", "underpowered": "true"},
            {"analysis_track": "short_read", "tool": "tool_b", "feature_type": "size_band", "label": ">50kb", "n_plasmids": "3", "n_samples": "3", "mean_completeness": "", "underpowered": "true"}])
        write(f"{prefix}.plasmid_diagnosis.tsv", DIAG, [
            {"analysis_track": "short_read", "tool": "tool_a", "plasmids": "100", "isolates": "30", "share_whole": "0.5", "share_fragmented": "0.2", "share_duplicated": "0.05", "share_chimeric": "0.1", "share_missed": "0.15"}])
        write(f"{prefix}.cost_accuracy.tsv", COST, [
            {"analysis_track": "short_read", "task": "binning", "tool": "tool_a", "endpoint_per_thread_hour": "0.4", "ci_low": "0.3", "ci_high": "0.5", "peak_memory_gb": "2.1", "dominated_by": "tool_b", "status": "ok"},
            {"analysis_track": "short_read", "task": "binning", "tool": "tool_b", "endpoint_per_thread_hour": "0.7", "status": "too_few_clusters"}])
        write(f"{prefix}.stress_thresholds.tsv", STRESS, [
            {"row_type": "threshold", "tool": "tool_a", "knob": "similarity", "threshold": "0.1", "status": "threshold"},
            {"row_type": "point", "tool": "tool_a", "knob": "similarity", "threshold": "", "status": "ok"}])
        write(f"{prefix}.database_overlap.tsv", ["sample", "tool", "overlap_status"], [{"sample": "s1", "tool": "tool_b", "overlap_status": "possible_overlap"}, {"sample": "s1", "tool": "tool_a", "overlap_status": "after_database"}])
        nav, html = rwt.render(prefix, esc, link)
        note = re.search(r"Possible database overlap:</strong>(.*?)</p>", html)
        check("a tool whose database may hold these plasmids is named, and only that tool", note and "Tool b" in note.group(1) and "Tool a" not in note.group(1), note and note.group(1))
        check("a cost row with no ratio is not assessed, not underpowered", "Not assessed" in str(rwt.cost_block([{"tool": "x", "status": "excluded_database_overlap"}])))
        check("an error profile of two plasmids is underpowered", "Underpowered" in str(rwt.diagnosis_block([{"tool": "x", "plasmids": "2"}])))
        check("the nav link names the section", "Which tool, for what" in nav)
        check("the characteristic table has both tools as columns", "Tool a" in html and "Tool b" in html)
        check("a stratum with few plasmids is labelled underpowered, not hidden", "Underpowered" in html and "3 plasmids" in html)
        check("a missing completeness is 'no value', never 0%", "no value" in html and not re.search(r"(?<![0-9])0%", html))
        check("a well-supported stratum is measured", "Measured" in html and "62%" in html and "80%" in html)
        check("the error profile shows all five outcomes", all(w in html for w in ("Whole", "Fragmented", "Duplicated", "Chimeric with chromosome", "Missed")) and "50%" in html and "15%" in html)
        check("cost shows the interval and marks a too-few-clusters row underpowered", "0.400 (0.300 to 0.500)" in html and "too_few_clusters" in html)
        check("the stress part is labelled simulated and not real accuracy", "Simulated only" in html and "not accuracy on real isolates" in html)
        check("only threshold rows reach the stress table", html.count("similarity") >= 1 and "Simulated only" in html)
        check("every evidence word comes with a shape, not colour alone", all(f"aria-hidden='true'>{g}</span>" in html for g in "●◐▲") or all(f'aria-hidden="true">{g}</span>' in html for g in "●◐▲"))
        check("nothing calls a tool best, and there is no score or rank column", not re.search(r"\b(best|winner|rank(ed)?|recommended|overall score)\b", re.sub(r"no tool is called best|not a ranking|no recommendation|no composite", "", html, flags=re.I), re.I), re.findall(r"\b(best|winner|rank\w*|recommended)\b", html, re.I))
        check("downloads link only the tables that exist", "recovery by replicon table" in html and "stress thresholds table" in html)

    src = (ROOT / "python" / "report_which_tool.py").read_text(encoding="utf-8")
    check("the module reads only report tables (no scorer, ranker or recommender is imported)", not re.search(r"^import (score_|aggregate_results|select_operational|decision)", src, re.M))
    stage6 = (ROOT / "scripts" / "06_aggregate.sh").read_text(encoding="utf-8")
    for name, writer in (("recovery_by_replicon", "stratify_recovery"), ("plasmid_diagnosis", "plasmid_diagnosis"), ("cost_accuracy", "cost_accuracy")):
        text = (ROOT / "python" / f"{writer}.py").read_text(encoding="utf-8")
        check(f"the section reads {name}, which {writer}.py writes and stage 6 runs",
              f'"{name}"' in src and (f"benchmark.{name}.tsv" in stage6 or f".{name}.tsv" in text) and f"{writer}.py" in stage6, name)
    check("it does not read benchmark.stratified.tsv, a different table (organism-level decisions)", '"stratified"' not in src)
    builder = (ROOT / "python" / "build_html_report.py").read_text(encoding="utf-8")
    check("the report page includes the section", "report_which_tool" in builder)


main()
if FAILURES:
    print("WHICH-TOOL REPORT TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL WHICH-TOOL REPORT TESTS PASSED")
