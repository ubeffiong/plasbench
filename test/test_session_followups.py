#!/usr/bin/env python3
"""Regression tests for the "Reconnected to PlasBench" pop-up and what it exposed:
  * a 403 that is a route's own refusal is not an expired session (the page treats only the key refusal as one);
  * the Run status route keeps refusing a folder it may not read with a 403, which the page now tells apart from a refused key;
  * a run started with --cohort or --samples (no --study) reports the study folder the command really uses as its results folder;
  * a supporting table beside a cohort is not offered, and not accepted, as a cohort."""
import json
import re
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from plasbench import cohort_info, sheetcheck, webui  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


# ---- the page: only a refused key means the session ended
page = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
match = re.search(r"if \(r\.status === 403 && \(txt => \{.*?\}\)\(await r\.clone\(\)\.text\(\)\)\) \{", page, re.S)
check("api(): a 403 ends the session only when it is the key refusal (the 'session token' message or the key page)", bool(match) and "session token" in match.group(0), match and match.group(0)[:200])
check("api(): the old rule (any 403 without 'request refused') is gone", "!/request refused/.test(await r.clone().text())" not in page)

# ---- the server: the Run status route and the 403 body the page tells apart
project = webui.Project(ROOT)
jobs = webui.Jobs(project)
server = ThreadingHTTPServer(("127.0.0.1", 0), webui.make_handler(project, jobs))
threading.Thread(target=server.serve_forever, daemon=True).start()
base, port, token = f"http://127.0.0.1:{server.server_address[1]}", server.server_address[1], webui.TOKEN


def call(path, tok=True):
    headers = {"Host": f"127.0.0.1:{port}"}
    if tok:
        headers["X-PlasBench-Token"] = token
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, headers=headers), timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            return exc.code, json.loads(body)
        except ValueError:
            return exc.code, {"raw": body[:80].decode("utf-8", "replace")}


try:
    code, body = call("/api/runs/status?path=" + urllib.request.quote(str(ROOT / "cohorts")))
    check("runs/status: a folder it will not read is still a 403 (its contract), whose message is not the key refusal", code == 403 and "session token" not in json.dumps(body) and body.get("error"), (code, body))
    code, body = call("/api/runs/status?path=" + urllib.request.quote(str(ROOT / "no" / "such" / "folder")))
    check("runs/status: a folder that does not exist is a 404", code == 404, (code, body))
    code, body = call("/api/server-state", tok=False)
    check("a missing key is still a 403 whose message says 'session token' (what the page treats as a lost session)", code == 403 and "session token" in json.dumps(body) or code == 403 and "raw" in body, (code, body))
    code, body = call("/api/cohorts/about?name=public-v1")
    check("cohorts/about returns the card without the rows", code == 200 and body["name"] == "public-v1" and "rows" not in body and body["facts"]["isolates"] == 10, (code, str(body)[:150]))
    code, body = call("/api/cohorts/about?name=../config")
    check("cohorts/about refuses a name that is not a cohort name", code != 200, (code, body))
finally:
    server.shutdown()

# ---- a run's results folder is the study folder the command will use
class Holder:
    pass


holder = Holder()
holder.project = project
results = lambda argv: webui.Jobs._results_dir(holder, argv)  # noqa: E731
workspace = Path(results(["run", "--study", "zz-followups"])).parent.parent
check("run --study S: <workspace>/S/results", Path(results(["run", "--study", "zz-followups"])) == workspace / "zz-followups" / "results")
check("run --cohort C with no --study: the study is named after the cohort (not the legacy results folder)", Path(results(["run", "--cohort", "public-v4", "--max-isolates", "2"])) == workspace / "public-v4" / "results")
check("run --samples F with no --study: the study is named after the sheet", Path(results(["run", "--samples", "x/my_isolates.tsv"])) == workspace / "my_isolates" / "results")
check("run --results-dir R: R itself", Path(results(["run", "--cohort", "public-v4", "--results-dir", "rr"])) == ROOT / "rr")
check("the metagenomic track names its study meta-<cohort>", Path(results(["run", "-m", "meta", "--cohort", "bmock12"])) == workspace / "meta-bmock12" / "results")
check("demo keeps results_demo; a command that makes no results has no folder", results(["demo"]).endswith("results_demo") and results(["status"]) == "")

# ---- supporting tables are not cohorts
sources = ROOT / "cohorts" / "proposed-independent-v1.sources.tsv"
header = sheetcheck.header(sources)
check("the isolation-source table is recognised as a supporting table", sheetcheck.is_supporting(header) and cohort_info.kind_of(sources.stem, header) == "supporting")
check("it is not a sample sheet, is refused with a reason, and is not listed among the sheets a run can use",
      not sheetcheck.looks_like_sample_sheet(header) and "supporting table" in sheetcheck.refusal(sources) and sources.stem not in sheetcheck.cohort_sheets(ROOT / "cohorts"))
check("a minimal user sheet (sample_id, assembly_accession, sra_run) is still accepted", sheetcheck.looks_like_sample_sheet(["sample_id", "assembly_accession", "sra_run"]) and not sheetcheck.is_supporting(["sample_id", "assembly_accession", "sra_run"]))
check("a sheet with sample_id and biosample plus an accession is still a sample sheet", sheetcheck.looks_like_sample_sheet(["sample_id", "biosample", "assembly_accession", "organism"]))
rows = {c["name"]: c for c in project.cohorts()}
check("the cohorts API flags it, and only it among isolate sheets", rows[sources.stem]["supporting"] and not rows["public-v1"]["supporting"] and not rows["accepted_accessions"]["supporting"])
check("the window offers neither supporting tables, the ledger nor metagenomic sheets as a benchmark cohort", page.count("!c.metagenomic && !c.ledger && !c.supporting") >= 2)

# ---- AI sign-in: the page asks the server until it knows, whatever the pop-up claims
watch = page.split("function aiWatchPop", 1)[1].split("async function aiAuthDone", 1)[0]
check("sign-in watcher: a closed-looking pop-up does not stop the polling", "if (AI.pop && AI.pop.closed) { AI.pop = null;" in watch and watch.count("clearInterval(AI.popTimer)") == 2, watch[:300])
check("sign-in watcher: a saved key counts as signed in, and returning to the window re-checks", "s.signed_in" in watch and 'addEventListener("focus", () => { aiRecheck(); });' in watch)

# ---- add-on tools are discoverable
sys.path.insert(0, str(ROOT / "python"))
import user_tools  # noqa: E402

addons = {a["name"]: a for a in user_tools.shipped_addons(ROOT)}
check("the shipped add-ons are listed, gplasCC among them", {"gplascc", "hyasp"} <= set(addons) and addons["gplascc"]["folder"] == "tools.d/available/gplascc", sorted(addons))
check("docs/TOOL_COMMANDS.md lists the add-ons and how to add them", "plasbench tools add tools.d/available/gplascc" in (ROOT / "docs" / "TOOL_COMMANDS.md").read_text(encoding="utf-8"))
import gzip  # noqa: E402

kb = json.loads(gzip.decompress((ROOT / "plasbench" / "data" / "ai_kb.json.gz").read_bytes()))
check("the AI help index knows gplasCC", any("gplasCC" in c["title"] for c in kb["chunks"]))

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("SESSION FOLLOW-UP TESTS PASSED")
