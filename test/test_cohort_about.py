#!/usr/bin/env python3
"""The "About this cohort" card (plasbench/cohort_about.py): every shipped cohort sheet has a curated description, the description names real documents, the card's counts are the
sheet's own, and the window and the command line both show it."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from plasbench import cohort_about, cohort_info, cohort_notes  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


sheets = sorted(p.stem for p in (ROOT / "cohorts").glob("*.tsv"))
notes = cohort_notes.ABOUT
check("every shipped cohort sheet has a curated description", not [n for n in sheets if n not in notes], [n for n in sheets if n not in notes])
check("no description names a cohort that is gone", not [n for n in notes if n not in sheets], [n for n in notes if n not in sheets])
FIELDS = ("title", "kind", "why", "where_from", "how", "decided", "grade", "independence", "use_for", "not_for", "limits", "docs")
empty = [(n, f) for n, e in notes.items() for f in FIELDS if not e.get(f)]
check("every description has every field filled", not empty, empty)
missing_docs = sorted({(n, d) for n, e in notes.items() for d in e.get("docs", []) if not (ROOT / d).is_file()})
check("every document a description names exists", not missing_docs, missing_docs)
numbers = [n for n, e in notes.items() if re.search(r"(\b\d{1,3},\d{3}|\b(?!(?:19|20)\d\d\b)\d{4,})\s+(isolates|species|genomes)\b", " ".join(str(v) for v in e.values()))]
check("no description types a thousands-sized count (counts are computed from the sheet)", not numbers, numbers)

cards = {}
for name in sheets:
    try:
        cards[name] = cohort_about.about(ROOT, name)
    except Exception as exc:  # noqa: BLE001 - the failure is the test result
        check(f"the card of {name} builds", False, repr(exc))
check("a card builds for every sheet", len(cards) == len(sheets), sorted(set(sheets) - set(cards)))
check("every card is a curated one", all(c["known"] for c in cards.values()))
text = [cohort_about.render_text(c) for c in cards.values()]
check("every card prints as text", all(t.startswith("ABOUT ") for t in text))

# the counts are the sheet's own
v4 = cards["public-v4"]["facts"]
rows = cohort_info._sheet(ROOT / "cohorts" / "public-v4.tsv")[2]
check("public-v4: the isolate count is the sheet's", v4["isolates"] == len(rows), (v4["isolates"], len(rows)))
by = {i["class"]: i["n"] for i in v4["independence"]}
want = {"independent": sum(1 for r in rows if r["truth_assembly_strategy"] == "long_read_only" and r["truth_polish_reads"] == "none"),
        "dependent": sum(1 for r in rows if r["truth_assembly_strategy"] == "short_read_first_hybrid")}
check("public-v4: truth independence counts every row (not the first 3000)", all(by.get(k) == v for k, v in want.items()) and sum(by.values()) == len(rows), (by, want))
check("public-v4: the species count is the selection run's", v4.get("species") == 943, v4.get("species"))
check("public-v4: the card carries the selection rules, funnel and failures", bool(cards["public-v4"]["selection"]["rules"]) and cards["public-v4"]["selection"]["funnel"] and cards["public-v4"]["selection"]["failures"])
check("a publication cohort carries its citation and compare command", bool(cards["pub-plsmd-novel"]["publication"]["citation"]) and "compare-published" in cards["pub-plsmd-novel"]["publication"]["compare_command"])
check("a panel release is listed with its status", any(p["panel_id"] == "teixeira2025-detection" for p in cards["pub-teixeira2025"]["panels"]))
check("a metagenomic sheet's card says so", cards["metagenomics-real-v1"]["facts"]["kind"] == "metagenomic" and cards["metagenomics-real-v1"]["facts"]["samples"])

# insertion sequences: counted only from a census record, never shown as zero
import shutil, tempfile  # noqa: E401,E402
sys.path.insert(0, str(ROOT / "python"))
import is_census  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="pb-about-is-"))
(tmp / "cohorts").mkdir()
sheet = tmp / "cohorts" / "mine.tsv"
sheet.write_text("sample_id\torganism\ns1\tA b\ns2\tA b\ns3\tA b\n", encoding="utf-8")
none = cohort_about._insertion_sequences(tmp, "mine")
check("no census record means not counted, with no number", none["counted"] is False and not re.search(r"\d", none["text"]), none)
prefix = tmp / "census"
Path(f"{prefix}.isolates.tsv").write_text("sample\tcallers\ns1\tisescan\ns2\tisescan\n", encoding="utf-8")
Path(f"{prefix}.groups.tsv").write_text("group\tn_plasmids\tn_studies\nis_bearing\t4\t2\nis_5_plus\t1\t1\narg_near_is\t3\t2\n", encoding="utf-8")
record = is_census.cohort_card(str(prefix), sheet, {"decision": "incomplete", "isolates_measured": 2, "plasmids": 6})
(tmp / "cohorts" / "mine.is_census.json").write_text(json.dumps(record), encoding="utf-8")
got = cohort_about._insertion_sequences(tmp, "mine")
check("a census record is shown with its counts and what it left out", got["counted"] and not got["stale"] and "2 of 3 isolates" in got["text"] and "4 (from 2 studies)" in got["text"] and "other 1 isolates are not counted" in got["text"], got)
sheet.write_text(sheet.read_text(encoding="utf-8").replace("\n", "\r\n"), encoding="utf-8", newline="")
check("other line endings are not a changed sheet", cohort_about._insertion_sequences(tmp, "mine")["stale"] is False)
with open(sheet, "a", encoding="utf-8") as handle:
    handle.write("s4\tA b\n")
got = cohort_about._insertion_sequences(tmp, "mine")
check("a changed sheet is said to be changed", got["stale"] and "changed since" in got["text"], got)
sheet.write_text("sample_id\ns1\n", encoding="utf-8")
try:
    is_census.cohort_card(str(prefix), sheet, {"decision": "go", "isolates_measured": 2, "plasmids": 6})
    check("a census wider than the cohort is refused", False)
except SystemExit:
    check("a census wider than the cohort is refused", True)
(tmp / "cohorts" / "mine.is_census.json").write_text("{broken", encoding="utf-8")
check("a broken record is not counted, not an error", cohort_about._insertion_sequences(tmp, "mine")["counted"] is False)
shutil.rmtree(tmp, ignore_errors=True)
check("an isolate cohort's card has the line", "Insertion sequences on the plasmids:" in cohort_about.render_text(cards["public-v1"]))

# the command line and the window show it
done = subprocess.run([sys.executable, "-m", "plasbench", "cohorts", "info", "public-v1"], cwd=ROOT, capture_output=True, text=True, timeout=120)
check("plasbench cohorts info prints the card first", done.returncode == 0 and done.stdout.startswith("ABOUT public-v1") and "Why it exists" in done.stdout, done.stdout[:200] + done.stderr[-200:])
done = subprocess.run([sys.executable, "-m", "plasbench", "cohorts", "info", "public-v1", "--json"], cwd=ROOT, capture_output=True, text=True, timeout=120)
check("--json carries the card", done.returncode == 0 and json.loads(done.stdout)["about"]["name"] == "public-v1", done.stderr[-200:])
page = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
check("the window shows the card under the cohort picker of New benchmark", 'id="wcohabout"' in page and "wizLoadAbout();" in page and "cohorts/about?name=" in page)
check("the window shows the card on the Cohorts page", "${aboutCard(d.about)}" in page)
web = (ROOT / "plasbench" / "webui.py").read_text(encoding="utf-8")
check("the server has the cohorts/about route and attaches the card to cohorts/info", 'route == "cohorts/about"' in web and 'info["about"]' in web)

# the README table of shipped cohorts lists every benchmark cohort with its real row count; the window explains the card in a tooltip
readme = (ROOT / "README.md").read_text(encoding="utf-8")
table = {m.group(1): int(m.group(2)) for m in re.finditer(r"^\| `([A-Za-z0-9._-]+)` \| (\d+) \|", readme, re.M)}
benchmark = [n for n in sheets if re.match(r"(benchmark|control|replication|publication|proposed) cohort", notes[n]["kind"])]
check("README 4.1 lists every benchmark cohort", not [n for n in benchmark if n not in table], [n for n in benchmark if n not in table])
counts = {n: len(cohort_info._sheet(ROOT / "cohorts" / f"{n}.tsv")[2]) for n in benchmark}
check("README 4.1 gives each cohort's real number of isolates", all(table.get(n) == counts[n] for n in benchmark), {n: (table.get(n), counts[n]) for n in benchmark if table.get(n) != counts[n]})
from plasbench import ui_help  # noqa: E402
tip = ui_help.PAGE.get("coh_about", {})
check("the window has a tooltip for the About card that explains each row and the independence classes", tip.get("summary") and len(tip.get("bullets", [])) >= 6 and "independent" in " ".join(tip["bullets"]) and "tier A" in " ".join(tip["bullets"]), tip)
check("the card header uses that tooltip, and the cohort picker's help mentions the card", 'pageTip("coh_about")' in page and "About card" in ui_help.WIZARD["cohort"]["summary"])

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("COHORT ABOUT TESTS PASSED")
