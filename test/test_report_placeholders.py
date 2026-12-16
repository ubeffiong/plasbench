#!/usr/bin/env python3
"""The report's "Side by side" rows carry tool names, not unfilled {placeholders} (PB-001): .format() had bound to the last string of a concatenation only."""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import build_html_report as report  # noqa: E402

CARDS = [{"tool": "mob_recon", "grade": "B", "parts": {"mean_f1": 0.9, "mean_plasmid_recall": 0.5, "contamination": None, "completion": 1.0}}]
FAILED = []
for composites in ("0", "1"):
    os.environ["REPORT_COMPOSITES"] = composites
    row = report.grade_rows_html(CARDS)
    if "<td>mob_recon</td>" not in row or re.search(r"\{[a-z_0-9]*\}", row):
        FAILED.append(f"REPORT_COMPOSITES={composites}: {row}")
    if composites == "1" and "grade-b'>B<" not in row:
        FAILED.append(f"grade not filled: {row}")
if FAILED:
    sys.exit("FAIL\n" + "\n".join(FAILED))
print("ok report placeholders")
