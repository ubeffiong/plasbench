#!/usr/bin/env python3
"""The performance profile drawing of the report section 'Choosing a tool' (python/report_fig_profile.py): drawn from benchmark.performance_profile.tsv, with its numbers,
a not-run notice when it cannot be drawn honestly, and present in the offline demo's report."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import report_common as rc  # noqa: E402
import report_fig_decision as decision  # noqa: E402
import report_fig_profile as profile  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:200]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def rows(tool_shares, isolates=12, track="short_read", task="binning_reconstruction"):
    out = []
    for tool, shares in tool_shares.items():
        for margin, share in zip((0.0, 0.01, 0.05, 0.10, 0.20), shares):
            out.append({"analysis_track": track, "evaluation_task": task, "endpoint": "lw_bin_f1", "tool": tool, "margin_below_best": f"{margin:.2f}",
                        "share_of_isolates": "" if share is None else f"{share:.4f}", "isolates": str(isolates)})
    return out


data = rows({"mob_recon": (0.5, 0.6, 0.8, 0.9, 1.0), "platon": (0.1, 0.2, 0.4, 0.7, 0.9), "baseline": (0.0, 0.0, 0.1, 0.3, 0.6)})
parts = profile.figures(data, decision.figure, decision.table, rc.not_run)
html = "".join(parts)
check("one figure for the track and task", len(parts) == 1 and "<svg" in html and "Which tool is consistently near the best?" in html, html[:200])
check("every tool has a line and a legend entry", all(html.count(name) >= 2 for name in ("mob_recon", "platon", "baseline")))
check("it says what the figure is and is not", "not a ranking" in html and "consistency" in html)
check("the numbers are repeated under it", "The numbers" in html and "within 0.05" in html and "80%" in html)
check("the figure is accessible", "role='img'" in html and "<title" in html and "<desc" in html)

few = profile.figures(rows({"a": (0.5,) * 5, "b": (0.4,) * 5}, isolates=3), decision.figure, decision.table, rc.not_run)
check("fewer than five shared isolates is a not-run notice, not a drawing", len(few) == 1 and "<svg" not in few[0] and "at least 5 are needed" in few[0], few)
single = profile.figures(rows({"a": (0.5,) * 5}), decision.figure, decision.table, rc.not_run)
check("a single tool draws nothing", all("<svg" not in p for p in single), single)
empty = profile.figures([], decision.figure, decision.table, rc.not_run)
check("no table is a not-run notice", len(empty) == 1 and "No performance profile" in empty[0], empty)
blank = profile.figures(rows({"a": (0.5, None, 0.6, 0.7, 0.8), "b": (0.4, 0.5, None, 0.7, 0.8)}), decision.figure, decision.table, rc.not_run)
check("a value that was not measured is left out, not drawn as zero", "<svg" in "".join(blank) and "—" in "".join(blank), blank)
many = profile.figures(rows({f"tool_{i}": (0.1 * i % 1, 0.2, 0.4, 0.6, 0.8) for i in range(11)}), decision.figure, decision.table, rc.not_run)
check("more tools than colours still draws, with dashed lines", "stroke-dasharray='6 3'" in "".join(many))

demo = ROOT / "results_demo"
if (demo / "benchmark.performance_profile.tsv").is_file() and (demo / "benchmark.report.html").is_file():
    report = (demo / "benchmark.report.html").read_text(encoding="utf-8")
    check("the offline demo's report carries the profile", "consistently near the best" in report)
else:
    print("  n/a   results_demo is not built here")

if FAILURES:
    print("REPORT PROFILE FIGURE TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL REPORT PROFILE FIGURE TESTS PASSED")
