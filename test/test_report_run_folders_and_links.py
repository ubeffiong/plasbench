#!/usr/bin/env python3
"""The report names the run's own log and data folders, claims no runner-up where there is one tool, and links no section it did not build."""
import os
import sys
import tempfile
from collections import Counter
from html import escape
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
import build_html_report as bhr  # noqa: E402
import report_dimensions  # noqa: E402


def check(name, condition):
    if not condition:
        sys.exit("FAIL: " + name)


one = [{"tool": "solo", "mean_f1": "0.8", "ranking_score": "0.8", "n_scored": "3"}]
text = " ".join(f["text"] for f in bhr.guided_findings(one, bhr.report_cards(one, []), [], Counter()))
check("one tool has no runner-up to speak of", "runner-up" not in text and "competitor" not in text)

roots = dict(bhr.explorer_roots(Path("/repo"), Path("/study/results"), "/study/data", "/study/logs"))
check("the run's logs are listed", roots["Logs"] == Path("/study/logs").resolve())
check("the run's data are listed", roots["Data"] == Path("/study/data").resolve())
check("without them, the project's folders", dict(bhr.explorer_roots(Path("/repo"), Path("/r")))["Logs"] == Path("/repo") / "logs")

with tempfile.TemporaryDirectory() as tmp:
    prefix = os.path.join(tmp, "benchmark")
    scores = os.path.join(tmp, "scores.tsv")
    Path(prefix + ".scenarios.tsv").write_text("sample\tscenario\ns1\tsimple\n", encoding="utf-8")
    Path(scores).write_text("sample\ttool\tanalysis_track\tprecision\trecall\tf1\ns1\tt\ttrack\t1\t1\t1\n", encoding="utf-8")
    for shown in (True, False):
        html = report_dimensions.render(prefix, escape, str, scores_path=scores, scorecard=shown)[1]
        check(f"scorecard link present only with the scorecard ({shown})", ("href='#scorecard-scenarios'" in html) is shown)
print("PASS: run folders, single-tool wording and scorecard link")
