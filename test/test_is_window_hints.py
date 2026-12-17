#!/usr/bin/env python3
"""The window's usage hints for the insertion sequence analyses (plasbench/data/ui.html ANALYSIS_USAGE) name real analyses and real flags."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plasbench import cli  # noqa: E402

page = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
block = page[page.index("const ANALYSIS_USAGE = {"):page.index("function analysisHint()")]
hints = dict(re.findall(r'"([a-z-]+)": \["((?:[^"\\]|\\.)*)"', block))
failures = []


def check(label, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + label + ("" if ok else "  [%s]" % (detail,)))
    if not ok:
        failures.append(label)


is_names = sorted(n for n in cli.ANALYSES if n.startswith("is-") or n in ("mobile-context", "mge-handcheck", "import-mefinder", "import-integronfinder", "import-conjscan", "repeat-aware", "curate-is-real"))
check("every insertion sequence analysis has a hint, and no hint names a missing analysis", sorted(hints) == is_names, (sorted(hints), is_names))
for name, usage in sorted(hints.items()):
    script = ROOT / "python" / cli.ANALYSES[name][0]
    out = ""
    for extra in ([[]] if name != "is-detection" else [[], ["build"], ["run"], ["assemble"], ["run-mefinder"], ["score"]]):
        out += subprocess.run([sys.executable, str(script), *extra, "--help"], capture_output=True, text=True, cwd=ROOT, timeout=120).stdout
    flags = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", usage))
    known = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", out))
    check("%s: the hint uses only flags the script has" % name, flags <= known, sorted(flags - known))
check("the hint is shown under the analysis form", "analysisHint();" in page and 'id="cmdhint"' in page)
if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL WINDOW HINT TESTS PASSED")
