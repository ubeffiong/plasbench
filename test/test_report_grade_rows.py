#!/usr/bin/env python3
"""The report-card table prints each tool's own values: its rows were once built with .format applied to only the last string, so every row showed a literal {tool}."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import build_html_report as bhr  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def card(tool, grade, f1):
    return {"tool": tool, "grade": grade, "parts": {"mean_f1": f1, "mean_plasmid_recall": 0.5, "contamination": None, "completion": 1.0}}


def main():
    cards = [card("mob_recon", "B", 0.712), card("gplas2", "C", None)]
    previous = os.environ.pop("REPORT_COMPOSITES", None)
    try:
        plain = bhr.grade_rows_html(cards)
        os.environ["REPORT_COMPOSITES"] = "1"
        graded = bhr.grade_rows_html(cards)
    finally:
        os.environ.pop("REPORT_COMPOSITES", None)
        if previous is not None:
            os.environ["REPORT_COMPOSITES"] = previous
    for label, html in (("without grades", plain), ("with grades", graded)):
        check(f"{label}: no placeholder is left unfilled", "{" not in html and "}" not in html, html)
        check(f"{label}: each tool's name and F1 are printed", "<td>mob_recon</td>" in html and "<td>0.712</td>" in html and "<td>gplas2</td>" in html, html)
        check(f"{label}: a missing F1 is a dash and contamination says it was not measured", "<td>-</td>" in html and "not measured" in html, html)
    check("without grades there is no grade cell", "grade-" not in plain)
    check("with grades each tool has its own grade class", "grade-b" in graded and "grade-c" in graded, graded)
    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED")
        sys.exit(1)
    print("\nALL REPORT GRADE ROW TESTS PASSED")


main()
