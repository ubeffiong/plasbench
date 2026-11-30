#!/usr/bin/env python3
"""The window's "Filter isolates" step: /api/sheet/preview (plasbench/sheet_preview.py) against a real server, and the page's wiring.

Token / Host / Origin checks, path confinement, summary and counts from the same engine as `plasbench run --organism ...`, errors that are answers
(not crashes), and the filter step in ui.html (escaped output, summary row, flags the real parser accepts)."""
import json
import os
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FAILED = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


tmp = Path(tempfile.mkdtemp())
os.environ["PLASBENCH_UI_HOME"] = str(tmp / "ui")
os.environ["PLASBENCH_LOCAL_SETTINGS"] = str(tmp / "local.env")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(tmp / "home")
(tmp / "home").mkdir()
(tmp / "local.env").write_text("", encoding="utf-8")

import importlib  # noqa: E402
from plasbench import sheet_filter, ui_schema  # noqa: E402
webui = importlib.import_module("plasbench.webui")
webui.UI_HOME = tmp / "ui"
project = webui.Project(ROOT)
jobs = webui.Jobs(project)
server = ThreadingHTTPServer(("127.0.0.1", 0), webui.make_handler(project, jobs))
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_address[1]}"


def call(path, body=None, headers=None, tok=True):
    h = {"Host": f"127.0.0.1:{server.server_address[1]}"}
    if tok:
        h["X-PlasBench-Token"] = webui.TOKEN
    h.update(headers or {})
    data = json.dumps(body).encode() if body is not None else None
    if data is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, headers=h, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"raw": raw[:200]}


print("security")
check("without the token the endpoint is refused", call("/api/sheet/preview?cohort=public-v4", tok=False)[0] == 403 and call("/api/sheet/preview", {"cohort": "public-v4"}, tok=False)[0] == 403)
check("a foreign Host header is refused", call("/api/sheet/preview?cohort=public-v4", headers={"Host": "evil.example:80"})[0] == 403)
check("a cross-origin POST is refused", call("/api/sheet/preview", {"cohort": "public-v4"}, headers={"Origin": "http://evil.example"})[0] == 403)

print("summary and counts")
code, r = call("/api/sheet/preview", {"cohort": "public-v4", "summary": True})
dates = {d["field"]: d for d in r.get("summary", {}).get("dates", [])}
check("the summary gives the cohort's oldest and latest dates", code == 200 and r["total"] == 7227 and r["kept"] == 7227
      and dates["truth_release_date"]["oldest"]["value"] == "2013-11-25" and dates["collection_date"]["latest"]["value"], (code, str(r)[:200]))
check("organism choices come with counts", r["summary"]["values"]["organism"]["all"][0] == {"value": "Escherichia coli", "n": 1168})
code, r = call("/api/sheet/preview", {"cohort": "public-v4", "filters": {"organism": ["E. coli"], "country": ["Switzerland"], "date_from": "2022"}})
direct = sheet_filter.filter_sheet(ROOT / "cohorts" / "public-v4.tsv", sheet_filter.FilterSpec(organism=["E. coli"], country=["Switzerland"], date_from="2022"))
check("POST counts equal the engine's (what the run will get)", code == 200 and r["kept"] == direct.kept and r["total"] == 7227 and r["date_field"] == "collection_date", (r.get("kept"), direct.kept))
check("per-filter lines are returned", len(r["lines"]) == 3 and "--organism" in r["lines"][0])
code, g = call("/api/sheet/preview?cohort=public-v4&filters=" + urllib.parse.quote(json.dumps({"organism": ["E. coli"], "country": ["Switzerland"], "date_from": "2022"})))
check("GET with filters=<json> gives the same count", code == 200 and g["kept"] == direct.kept)
code, g = call("/api/sheet/preview?cohort=public-v4&summary=1")
check("GET summary=1 returns the summary", code == 200 and "summary" in g)
code, r = call("/api/sheet/preview", {"cohort": "public-v4", "filters": {"organism": ["Nothingella"]}})
check("zero matches is an answer with the explanation, not an error", code == 200 and r["kept"] == 0 and "match this filter alone" in r["message"], r)
code, r = call("/api/sheet/preview", {"cohort": "public-v4", "filters": {"where": ["no_such_column > 1"]}})
check("a bad filter is an answer with the message", code == 200 and r["ok"] is False and "no column" in r["message"], r)
code, r = call("/api/sheet/preview", {"cohort": "public-v4", "filters": {"date_from": "yesterday"}})
check("a bad date is an answer with the message", code == 200 and r["ok"] is False and "YYYY" in r["message"], r)

print("confinement")
check("a cohort name cannot be a path", call("/api/sheet/preview", {"cohort": "../config/local"})[0] == 400 and call("/api/sheet/preview", {"cohort": "..\\x"})[0] == 400)
check("an unknown cohort is a 404", call("/api/sheet/preview", {"cohort": "nope"})[0] == 404)
check("a file that is not a sample sheet type is refused", call("/api/sheet/preview", {"samples": str(ROOT / "config" / "network_services.tsv.bak")})[0] in (400, 404)
      and call("/api/sheet/preview", {"samples": str(ROOT / "README.md")})[0] == 400)
secret = tmp / "notes.txt.tsv"
secret.write_text("a\tb\nsecret\tvalue\n")
code, r = call("/api/sheet/preview", {"samples": str(secret)})
check("a .tsv that is not a sample sheet (no sample_id) is refused and its content is not echoed", code == 400 and "secret" not in json.dumps(r), (code, r))
own = tmp / "own.tsv"
own.write_text("sample_id\torganism\tcollection_date\nq1\tEscherichia coli\t2020-01\nq2\tKlebsiella pneumoniae\t2018\nq3\tEscherichia coli\tmissing\n")
code, r = call("/api/sheet/preview", {"samples": str(own), "summary": True, "filters": {"organism": ["Escherichia"], "date_from": "2019"}})
check("a sheet of your own works, with the missing policy", code == 200 and r["total"] == 3 and r["kept"] == 1 and r["steps"][1]["dropped_missing"] == 1, r)
code, r = call("/api/sheet/preview", {"samples": str(own), "filters": {"organism": ["Escherichia"], "date_from": "2019", "include_missing": True}})
check("include_missing keeps the missing date", r["kept"] == 2)

print("the page")
html = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
block = html[html.index("/* Filter isolates (docs/FILTERS.md)"):html.index("function wizArgv()")]
check("the wizard has the Filter isolates card, backed by /api/sheet/preview", "Filter isolates" in block and 'api("sheet/preview"' in block)
PAT = r"\$\{(?:(?:d|r|l|w)(?:\.\w+)*|p\.message|WFLT\.err|sum\.default_date_field)\}"
check("no sheet-derived value is inserted into HTML without esc()", not re.findall(PAT, block), re.findall(PAT, block))
check("the review summary shows the filters", '["Filters", wizFilterText()]' in html and "WIZ_FILTER_DESTS.forEach(d => delete vals[d])" in html)
check("the card loads nothing from outside the window", "http://" not in block and "https://" not in block and "fetch(" not in block)
ok, msg = ui_schema.validate_argv(["run", "--cohort", "public-v4", "--organism", "Escherichia coli", "--region", "Western Europe", "--country", "Switzerland", "--source-category", "Human clinical",
                                  "--source-study", "PRJNA", "--technology", "hybrid", "--date-field", "collection_date", "--date-from", "2020", "--date-to", "2023-06",
                                  "--where", "read_depth_x >= 50", "--include-missing", "--max-isolates", "20"])
check("ui_schema.validate_argv accepts every filter flag (it uses the real parser)", ok, msg)
ok, msg = ui_schema.validate_argv(["run", "--where"])
check("and still rejects an incomplete one", not ok)
run = next(c for c in ui_schema.schema()["commands"] if c["name"] == "run")
args = {a["dest"]: a for a in run["args"]}
check("the schema lists the filter options as lists/flags with help", all(d in args and args[d]["help"] for d in sheet_filter.FilterSpec.LISTS if d != "where") and args["where"]["kind"] == "list"
      and args["include_missing"]["kind"] == "flag" and args["date_from"]["kind"] == "text", {d: args.get(d, {}).get("kind") for d in ("organism", "where", "date_from")})
check("both new commands are in the window's Cohorts category", all(c in next(k for k in ui_schema.schema()["categories"] if k["id"] == "cohorts")["commands"] for c in ("cohort-summary", "enrich-sheet")))

print("FAILED: " + ", ".join(FAILED) if FAILED else "all passed")
server.shutdown()
sys.exit(1 if FAILED else 0)
