#!/usr/bin/env python3
"""The statements an external review found contradictory stay consistent; the new pages exist, link and match the code."""

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


readme = text("README.md")
print("the three contradictions")
check("the README does not say F1 alone ranks tools", "only metrics used to rank tools" not in readme)
lock = json.loads(text("config/prereg.lock.json"))
check("the README does not list an unfrozen pre-registration while the lock is frozen",
      lock["to_fix"] or "Freeze the pre-registration" not in readme)
with open(ROOT / "config" / "tool_capabilities.tsv", newline="", encoding="utf-8") as handle:
    task = {r["tool"]: r["evaluation_task"] for r in csv.DictReader(handle, delimiter="\t")}
check("the historical task labels of cohort 1 are declared",
      task["plasmidspades"] != "classification" and "Task labels in this folder are historical" in text("results_real_cohort1/README.md"))

print("claims the independent review named")
front = {name: text(name) for name in ("README.md", "CITATION.cff", "pyproject.toml")}
joined = chr(10).join(front.values())
check("no document says F1 alone ranks the tools", "F1 ranks" not in readme and "single number the leaderboard ranks" not in readme
      and "never replace F1" not in readme)
check("'Evidence-Calibrated' is not a title or a demonstrated property",
      all("evidence-calibrated" not in v.lower() for v in front.values()))
check("the protocol is never called pre-registered without 'not externally registered' or 'self-frozen'",
      not re.search(r"Pre-registered,", readme))
check("integrated tools are not described as evaluated counts",
      not re.search(r"\b\d+ tools (were |are )?evaluated|evaluated \d+ tools", joined, re.I))
claimed = re.findall(r"\b([0-9][0-9,]*)-line README", readme)
real_lines = len(readme.splitlines())
check("no README line count is stated unless it is the real one",
      all(int(c.replace(",", "")) == real_lines for c in claimed), (claimed, real_lines))

print("pages and links")
pages = ["QUICKSTART", "ARCHITECTURE", "SCORING_CHANGES", "MAINTENANCE", "EXTERNAL_PILOT", "AMR_CURATION", "RESEARCH_QUESTION",
         "PRIOR_WORK_ADOPTION", "PROTOCOL_REGISTRATION", "FEATURE_FREEZE", "REVIEW_STATUS", "SETTINGS", "COMPATIBILITY"]
for name in pages:
    path = ROOT / "docs" / f"{name}.md"
    if not path.is_file():
        check(f"docs/{name}.md exists", False)
        continue
    broken = []
    for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", path.read_text(encoding="utf-8")):
        if not target.startswith(("http://", "https://")) and not (path.parent / target).exists():
            broken.append(target)
    check(f"docs/{name}.md: every relative link resolves", not broken, broken)
check("the README points to the quick start and the review status", "docs/QUICKSTART.md" in readme and "docs/REVIEW_STATUS.md" in readme)

print("generated pages and quoted commands")
done = subprocess.run([sys.executable, str(ROOT / "python" / "build_reference_docs.py"), "--check"], capture_output=True, text=True)
check("SETTINGS.md and COMPATIBILITY.md are current", done.returncode == 0, done.stdout + done.stderr)
from plasbench import cli  # noqa: E402

commands = set()
for action in cli.build_parser()._actions:
    if hasattr(action, "choices") and isinstance(action.choices, dict):
        commands |= set(action.choices)
for name in ("QUICKSTART", "EXTERNAL_PILOT", "MAINTENANCE", "AMR_CURATION", "PROTOCOL_REGISTRATION", "RESEARCH_QUESTION"):
    page = text(f"docs/{name}.md")
    quoted = re.findall(r"(?:^|`)plasbench ([a-z][a-z-]+)", page, re.M)
    check(f"docs/{name}.md quotes only real commands", set(quoted) <= commands, sorted(set(quoted) - commands))
    analyses = re.findall(r"plasbench analysis ([a-z][a-z-]+)", page)
    check(f"docs/{name}.md quotes only real analyses", set(analyses) <= set(cli.ANALYSES), sorted(set(analyses) - set(cli.ANALYSES)))

print("the scoring version")
from_code = re.search(r'^SCORING_VERSION = "([^"]+)"', text("python/plasbench_common.py"), re.M).group(1)
check("the current scoring version is documented", f"## {from_code}" in text("docs/SCORING_CHANGES.md"), from_code)

if FAILURES:
    print("REVIEW DOCUMENTATION TESTS FAILED")
    sys.exit(1)
print("ALL REVIEW DOCUMENTATION TESTS PASSED")
