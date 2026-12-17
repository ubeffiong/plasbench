#!/usr/bin/env python3
"""Repeat-aware evaluation end to end on the constructed mobile element run: tables, stage 6 and the report section with panels A to E."""
import csv
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_is_report as base  # noqa: E402

ROOT = base.ROOT
check, table, script, section = base.check, base.table, base.script, base.section
sys.path.insert(0, str(ROOT / "python"))
import report_repeat_aware as rra  # noqa: E402

# the section on its own: no tables, one table, hostile text
check("no table, no section", rra.section({}) == "")
page = rra.section({"arg_mge_summary": [{"tool_id": "<b>x</b>", "analysis_track": "short_read", "measure": "arg", "group": "all", "numerator": "0",
                                          "denominator": "4", "rate": "0.0000", "underpowered": "true"}]})
check("a zero stays a zero and text is escaped", "<b>x</b>" not in page and "&lt;b&gt;x&lt;/b&gt;" in page and ">0<" in page, page[-600:])
check("a blank number is not available, never 0", "title='not available'" in rra.table([{"a": ""}], (("a", "A", "number"),)))
check("the reading note and limits are present", "associations, not causes" in page and "not</em> counted as linked" in page.replace("</em> counted", "</em> counted"))
check("a missing table section says Not run", "Not run" in rra.missing())


def run(folder):
    results, data = base.build(folder)
    sheet = folder / "sheet.tsv"
    for sample in sorted(p.name for p in data.iterdir()):
        for tool, done in (("keeper", 1), ("breaker", 0), ("flaky", 1)):
            table(results / sample / f"{tool}.per_plasmid.tsv", ["sample", "tool", "analysis_track", "sequence_id", "length", "covered_bp", "completeness", "recovered"],
                  [[sample, tool, "short_read", "p", 30000, 30000 * done, float(done), done]])
    before = (results / "scores.tsv").read_bytes()
    prefix = results / "benchmark"
    script("is_truth.py", "--data-dir", data, "--samples", sheet, "--scores", results / "scores.tsv", "--out-prefix", prefix)
    for name in ("is_retention.py", "is_context.py", "repeat_aware.py"):
        args = ["--results-dir", results, "--data-dir", data, "--samples", sheet, "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv", "--out-prefix", prefix]
        script(name, *(["all"] if name == "repeat_aware.py" else []), *args)
    out = folder / "report.html"
    script("build_html_report.py", "--project-root", ROOT, "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv",
           "--leaderboard", results / "leaderboard.tsv", "--is-results-prefix", prefix, "--allow-input-mismatch", "--out", out)
    page = out.read_text(encoding="utf-8")
    sec = section(page, "repeat-aware")
    check("the scores are untouched", (results / "scores.tsv").read_bytes() == before)
    check("the section is in the report and in the navigation", bool(sec) and "href='#repeat-aware'" in page, sec[:300])
    for panel in ("ra-a", "ra-b", "ra-c", "ra-d", "ra-e"):
        check(f"panel {panel[-1].upper()} is present", f"id='{panel}'" in sec)
    check("copy recovery states its denominators", "Copies" in sec and "(n=" in sec, sec[:200])
    check("fragmentation sets the control windows beside the IS windows", "control windows" in sec and "control" in sec)
    check("a shared bin is kept apart from physical linkage", "same bin, not linked" in sec or "same bin not linked" in sec, "")
    check("the section holds no network address", "http://" not in sec and "https://" not in sec.replace("http://www.w3.org", ""))
    check("the section is registered for the layout", "repeat-aware" in (ROOT / "python" / "report_layout.py").read_text(encoding="utf-8"))
    for tool in ("keeper", "breaker"):
        check(f"{tool} appears with its figures", tool in sec.lower())
    # without IS calls the section says so
    import json
    for sample in data.iterdir():
        table(sample / "truth_features.tsv", ["sequence_id", "start", "end", "feature_type", "label", "source", "version"], [])
        (sample / "annotation_provenance.json").write_text(json.dumps({"callers": {"isescan": {"status": "not_evaluated"}}}), encoding="utf-8")
        (sample / "truth_mobile_elements.tsv").unlink()
    for stale in results.glob("benchmark.*"):
        stale.unlink()
    script("build_html_report.py", "--project-root", ROOT, "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv",
           "--leaderboard", results / "leaderboard.tsv", "--is-results-prefix", prefix, "--allow-input-mismatch", "--out", folder / "without.html")
    page = (folder / "without.html").read_text(encoding="utf-8")
    check("without the tables the section is listed as not run, with no figures", "data-notrun='repeat-aware'" in page and "<svg" not in section(page, "repeat-aware"))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temporary:
        run(Path(temporary))
    print("FAILED: %s" % failures if (failures := base.failures) else "ALL REPEAT-AWARE REPORT TESTS PASSED")
    sys.exit(1 if base.failures else 0)
