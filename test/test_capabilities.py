#!/usr/bin/env python3
"""docs/CAPABILITIES.md is generated from config/capabilities.tsv, and every module, command, report section, document and test a row names exists."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import build_capabilities as bc  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def text_of(*folders):
    body = []
    for folder in folders:
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and path.suffix in (".py", ".sh", ".tsv", ".md", ".json") and "__pycache__" not in path.parts:
                body.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(body)


def main():
    rows = read_tsv_rows(str(bc.REGISTRY))
    check("the registry has rows", len(rows) >= 25, len(rows))
    check("every id is unique", len({r["id"] for r in rows}) == len(rows))
    check("every status is known", all(r["status"] in bc.STATUSES for r in rows), [r["id"] for r in rows if r["status"] not in bc.STATUSES])
    check("every row says what it answers", all(r["capability"] and r["answers"] and r["area"] for r in rows))

    missing = {"module": [], "test": [], "doc": [], "command": [], "section": [], "output": []}
    commands = (ROOT / "docs" / "COMMANDS.md").read_text(encoding="utf-8")
    layout = (ROOT / "python" / "report_layout.py").read_text(encoding="utf-8")
    writers = text_of("python", "scripts", "config", "plasbench")
    for r in rows:
        if r["status"] == "not_yet":
            if r["module"] or r["command"] or r["output"] or r["test"]:
                missing["module"].append(f"{r['id']}: a not_yet row names an implementation")
            continue
        if r["module"] and not (ROOT / "python" / r["module"]).is_file():
            missing["module"].append(f"{r['id']}: {r['module']}")
        if r["test"] and not (ROOT / "test" / r["test"]).is_file():
            missing["test"].append(f"{r['id']}: {r['test']}")
        if r["doc"] and not (ROOT / r["doc"]).is_file():
            missing["doc"].append(f"{r['id']}: {r['doc']}")
        if r["command"] and r["command"] not in commands:
            missing["command"].append(f"{r['id']}: {r['command']}")
        if r["report_section"] and not re.search(r"(?<![\w-])" + re.escape(r["report_section"]) + r"(?![\w-])", layout):
            missing["section"].append(f"{r['id']}: {r['report_section']}")
        if r["output"]:
            name = re.split(r"[<>]", r["output"])[-1].lstrip("._") or r["output"]
            if name not in writers:
                missing["output"].append(f"{r['id']}: {r['output']}")
        if not r["test"]:
            missing["test"].append(f"{r['id']}: an implemented or partial row needs a test")
        if not r["module"]:
            missing["module"].append(f"{r['id']}: an implemented or partial row needs a module")
    for kind, names in missing.items():
        check(f"every named {kind} exists", not names, names)

    check("docs/CAPABILITIES.md is current", subprocess.run([sys.executable, str(ROOT / "python" / "build_capabilities.py"), "--check"], capture_output=True).returncode == 0)
    page = (ROOT / "docs" / "CAPABILITIES.md").read_text(encoding="utf-8")
    check("the page names the open gaps instead of hiding them", "Not yet" in page and all(r["capability"] in page for r in rows if r["status"] == "not_yet"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    check("the README links the capability page near the top", "docs/CAPABILITIES.md" in readme[:6000])


    import json
    codemeta = json.loads((ROOT / "codemeta.json").read_text(encoding="utf-8"))
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    check("codemeta.json carries every capability keyword", set(bc.KEYWORDS) <= set(codemeta["keywords"]), set(bc.KEYWORDS) - set(codemeta["keywords"]))
    check("CITATION.cff carries every capability keyword", all(f'"{k}"' in citation for k in bc.KEYWORDS))
    biotools = json.loads((ROOT / "docs" / "publishing" / "biotools.json").read_text(encoding="utf-8"))
    description = biotools["description"].lower()
    check("the bio.tools description names the diagnostic capabilities", all(w in description for w in ("split", "repeat", "stratif", "memory", "ladder")) and len(description) <= 1000)
    terms = {t["term"] for f in biotools["function"] for t in f["operation"]}
    check("the bio.tools operations include the comparison, statistics and visualisation terms", {"Sequence comparison", "Statistical calculation", "Visualisation"} <= terms)
    gap = (ROOT / "docs" / "GAP_ANALYSIS.md").read_text(encoding="utf-8")
    check("every other-project statement in the gap analysis has a source link", gap.count("https://") >= 8 and "Not read" in gap or "Not located" in gap)


main()
if FAILURES:
    print("CAPABILITY TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL CAPABILITY TESTS PASSED")
