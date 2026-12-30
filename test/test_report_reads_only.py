#!/usr/bin/env python3
"""The report section for isolates without a reference (python/report_reads_only.py): what it shows, and that it never reads as a score."""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import report_reads_only as rro  # noqa: E402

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


COVER = ["sample", "analysis_track", "overall", "dimension", "value", "state", "scored_isolates", "range_min", "range_max", "reason"]
EVID = ["sample", "tool", "analysis_track", "category", "metric", "value", "evidence_source", "tool_uses_same_evidence", "status"]


def ev(tool, category, metric, value, status="ok", same="unknown"):
    return {"sample": "iso<1>", "tool": tool, "analysis_track": "short_read", "category": category, "metric": metric, "value": value, "evidence_source": "x",
            "tool_uses_same_evidence": same, "status": status}


BIN = ["sample", "tool", "bin_id", "length_bp", "rep_names", "replicon_status", "mobility_status", "maintenance_status", "contamination_status", "depth_status", "structure_status", "summary"]


def bin_panel():
    print("per-bin biological check")
    row = {"sample": "iso<1>", "tool": "t<1>", "bin_id": "b1", "length_bp": "80000", "rep_names": "IncFII", "replicon_status": "ok", "mobility_status": "flag", "maintenance_status": "not_measured",
           "contamination_status": "fail", "depth_status": "ok", "structure_status": "ok", "summary": "suspect"}
    html = str(rro.bin_block([row]))
    check("a table row per bin with the status of each category", "80,000 bp" in html and "IncFII" in html and "FAIL" in html and "not measured" in html and "flag" in html, html[:500])
    check("it says what it is not, and escapes the names", "not a score" in html and "t&lt;1&gt;" in html and "t<1>" not in html, html[:300])
    check("no rows: nothing is drawn", str(rro.bin_block([])) == "")


def truth_panel():
    print("per-bin check against the truth")
    outcomes = [{"sample": "i1", "tool": "t<1>", "bin_id": "b1", "outcome": "merged"}, {"sample": "i1", "tool": "t<1>", "bin_id": "b2", "outcome": "clean"},
                {"sample": "i1", "tool": "t<1>", "bin_id": "b3", "outcome": "clean"}]
    bins = [{"sample": "i1", "tool": "t<1>", "bin_id": "b1", "summary": "suspect"}, {"sample": "i1", "tool": "t<1>", "bin_id": "b2", "summary": "no_flags"}]
    rules = [{"rule": "replicon_conflict", "predicts": "merged", "size_band": "all", "isolates": "1", "bins": "3", "sensitivity": "", "specificity": "", "ppv": ""}]
    html = str(rro.bin_truth_block(outcomes, bins, rules))
    check("outcome rows count the summaries; a bin the check did not see counts as not assessed", "two plasmids in one bin" in html and ">1<" in html, html[:700])
    check("a rule with no estimate says too few, not zero", "too few" in html and ">0.00<" not in html, html[:700])
    check("it names its limits", "uncalibrated" in html and "circular" in html, html[:300])
    check("no outcomes: nothing is drawn", str(rro.bin_truth_block([], bins, rules)) == "")


def main():
    bin_panel()
    truth_panel()
    esc = lambda text: str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "&#x27;")
    link = lambda path: Path(path).name
    with tempfile.TemporaryDirectory() as tmp:
        prefix = str(Path(tmp) / "benchmark")
        nav, empty = rro.render(prefix, esc, link)
        check("with no reads-only isolate the section still exists and says every isolate was scored", "id='reads-only'" in empty and "Every isolate here was scored" in empty
              and "href='#reads-only'" in nav, empty[:300])

        write(prefix + ".evidence_coverage.tsv", COVER, [
            {"sample": "iso<1>", "analysis_track": "short_read", "overall": "partial", "dimension": "platform", "value": "short_read", "state": "within", "scored_isolates": "9",
             "reason": "9 scored isolate(s) on the short_read track; 5 are needed"},
            {"sample": "iso<1>", "analysis_track": "short_read", "overall": "partial", "dimension": "organism", "value": "Klebsiella", "state": "outside", "scored_isolates": "0",
             "reason": "0 of 9 scored isolate(s) on this track are Klebsiella"},
            {"sample": "iso<1>", "analysis_track": "short_read", "overall": "partial", "dimension": "read_depth_x", "value": "", "state": "not_assessed", "scored_isolates": "9",
             "reason": "not measured for this isolate"}])
        write(prefix + ".reference_free_evidence.tsv", EVID, [
            ev("mlplasmids", "agreement", "mean_pairwise_dissimilarity", "0.2500", same="yes"), ev("mlplasmids", "agreement", "eligible_tools", "2", same="yes"),
            ev("gplas2_mob", "agreement", "mean_pairwise_dissimilarity", "0.2500", same="yes"), ev("gplas2_mob", "agreement", "eligible_tools", "2", same="yes"),
            ev("platon", "agreement", "mean_pairwise_dissimilarity", "", "not_applicable_not_assembly_contigs", "yes"),
            ev("gplas2_mob", "depth_consistency", "max_depth_cv", "0.4082", same="yes"), ev("platon", "content", "rrna_loci", "", "not_evaluated", "yes"), ev("mob_recon", "content", "replicon_types", "1", same="unknown"),
            ev("", "isolate", "input_assembly_size_bp", "3000", same="not_applicable")])
        nav, html = rro.render(prefix, esc, link)
        check("the section opens by saying nothing is a score", "None of this is a score" in html and "nothing was compared with a truth" in html)
        check("the coverage state carries a word and a shape, not colour alone", "rpt-cover-partial" in html and "Partly within" in html and "◐" in html and "■" in html and "Outside" in html)
        check("each dimension's reason is given", "0 of 9 scored isolate(s) on this track are Klebsiella" in html and "not measured for this isolate" in html)
        check("coverage is not presented as correctness", "does not say a reconstruction is correct" in html)
        check("agreement says it is not independent evidence", "agreement is not independent evidence" in html and "wrong together" in html)
        check("the dissimilarity is shown as a number beside a bar", "0.250" in html and "rpt-dis-bar" in html)
        check("a tool that cannot be compared says why, with no number", "not_applicable_not_assembly_contigs" in html)
        check("a value that was not measured shows its reason, never a zero", "rpt-missing" in html and "not_evaluated" in html)
        check("circular evidence is named as circular, unknown as not independent", "yes: circular" in html and "unknown: not independent" in html)
        check("the isolate's name is escaped", "iso&lt;1&gt;" in html and "iso<1>" not in html)
        check("the tables are linked for download", "evidence_coverage.tsv" in html and "reference_free_evidence.tsv" in html)
        check("the isolate's own descriptors are listed beside its name", "assembly size bp 3000" in html, html[html.find("rpt-isolate"):][:300])
        check("with no hidden-reference validation there is no block for it", "Hidden-reference validation" not in html)
        (Path(tmp) / "benchmark.hidden_reference_validation.provenance.json").write_text(
            '{"cohort_status": "too_few_clusters", "scored_isolates": 10, "independence_clusters": 7, "status_counts": {"too_few_clusters": 12, "no_data": 0}, "metrics_validated": []}', encoding="utf-8")
        (Path(tmp) / "benchmark.hidden_reference_validation.tsv").write_text("variant\tcategory\n", encoding="utf-8")
        nav, html = rro.render(prefix, esc, link)
        check("the validation block names the cohort status and says nothing is validated", "Hidden-reference validation" in html and "too_few_clusters" in html and "No metric is validated" in html, html[html.find("Hidden"):][:300])
        check("it counts isolates and clusters and links the table and the record", "10 scored isolate(s) in 7 cluster(s)" in html and "hidden_reference_validation.tsv" in html and "provenance.json" in html)
        check("it says it is descriptive and changes no score", "changes no score" in html)
        (Path(tmp) / "benchmark.hidden_reference_validation.provenance.json").write_text("{not json", encoding="utf-8")
        nav, html = rro.render(prefix, esc, link)
        check("an unreadable record is reported, never drawn as a pass", "could not be read" in html and "No metric is validated" not in html)


main()
if FAILURES:
    print("REPORT READS-ONLY TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL REPORT READS-ONLY TESTS PASSED")
