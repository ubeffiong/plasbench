#!/usr/bin/env python3
"""The window's Storage endpoints (GET /api/storage/usage, POST /api/storage/clean): token and origin checks, named studies only, dry run by default, and a typed byte total to apply."""
import importlib
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
FAILED = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


def main():
    import test_cleanup as T
    from plasbench import cleanup
    cleanup.RETRY_SLEEP = 0
    tmp = Path(tempfile.mkdtemp())
    os.environ["PLASBENCH_UI_HOME"] = str(tmp / "ui")
    os.environ["PLASBENCH_LOCAL_SETTINGS"] = str(tmp / "local.env")
    os.environ["PLASBENCH_WORKSPACE"] = str(tmp)
    os.environ["HOME"] = os.environ["USERPROFILE"] = str(tmp / "home")
    (tmp / "home").mkdir()
    (tmp / "local.env").write_text("# x\n", encoding="utf-8")
    data, results, logs = T.make_study(tmp)
    (tmp / "study" / "study.json").write_text(json.dumps({"name": "study", "data_location": "custom", "data_dir": str(data)}), encoding="utf-8")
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
        data_ = json.dumps(body).encode() if body is not None else None
        if data_ is not None:
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(base + path, data=data_, headers=h, method="POST" if data_ is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, {}

    before = (T.tree(data), T.tree(results))
    check("usage needs the token", call("/api/storage/usage?study=study", tok=False)[0] == 403)
    check("clean needs the token", call("/api/storage/clean", {"study": "study"}, tok=False)[0] == 403)
    check("a cross-origin clean is refused", call("/api/storage/clean", {"study": "study", "policy": "reads"}, headers={"Origin": "http://evil.example"})[0] == 403)
    code, usage = call("/api/storage/usage?study=study&policy=reads")
    check("usage lists categories, policies and isolates", code == 200 and usage["isolates"]["examined"] == 3 and usage["policies_free"]["reads"] > 0
          and any(c["name"] == "raw_reads" and not c["protected"] for c in usage["categories"]), usage)
    check("usage is read-only", (T.tree(data), T.tree(results)) == before)
    check("a path is not accepted as a study", call("/api/storage/usage?study=" + urllib.request.quote(str(data)))[0] == 400
          and call("/api/storage/usage?study=..%2F..")[0] == 400 and call("/api/storage/usage")[0] == 400)
    check("an unknown study: 400", call("/api/storage/usage?study=nope")[0] == 400)
    code, dry = call("/api/storage/clean", {"study": "study", "policy": "reads"})
    check("clean is a dry run by default", code == 200 and dry["applied"] is False and dry["plan"]["total_bytes"] > 0 and (T.tree(data), T.tree(results)) == before)
    total = dry["plan"]["total_bytes"]
    check("apply without the confirmation: 400, nothing deleted", call("/api/storage/clean", {"study": "study", "policy": "reads", "apply": True})[0] == 400 and (T.tree(data), T.tree(results)) == before)
    code, body = call("/api/storage/clean", {"study": "study", "policy": "reads", "apply": True, "confirm_bytes": total + 1})
    check("a wrong byte total: 400, nothing deleted", code == 400 and "does not match" in body["error"] and (T.tree(data), T.tree(results)) == before, body)
    check("a protected category is refused", call("/api/storage/clean", {"study": "study", "what": "predictions"})[0] == 400)
    code, done = call("/api/storage/clean", {"study": "study", "policy": "reads", "apply": True, "confirm_bytes": str(total)})
    check("the exact byte total applies", code == 200 and done["applied"] and done["result"]["freed_bytes"] > 0 and not done["result"]["errors"], done)
    check("reads of the complete isolate are gone, predictions stay", not list((data / "S1").glob("*_[12].fastq.gz")) and (results / "S1" / "pred_mob_recon.plasmid.fasta").is_file())
    server.shutdown()
    page = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
    check("the page has a Storage panel that escapes its data", "storage/usage" in page and "storage/clean" in page and "Free disk space after the run" in page)
    print("ALL STORAGE WINDOW TESTS " + ("PASSED" if not FAILED else "FAILED: " + ", ".join(FAILED)))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
