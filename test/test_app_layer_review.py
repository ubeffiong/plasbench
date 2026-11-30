#!/usr/bin/env python3
"""Review fixes in the application layer: job ids from a URL, one owner of the pipeline folder, a quiet argv validator, recycled pids, typed secrets, attached short-option paths,
the browser's opening link, javascript: links, $HOME in local.env and the AI service address.

Each check names the failure it prevents. Standard library only (node is used for the ui.html helper when present; without it that check is skipped)."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
tmp = tempfile.mkdtemp()
os.environ["PLASBENCH_UI_HOME"] = str(Path(tmp) / "ui")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(Path(tmp) / "home")
from plasbench import ai_actions, ai_openrouter, appwindow, cli, jobrunner, netcheck, roots, ui_schema, webui  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


def wait(cond, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


# 1. job ids ---------------------------------------------------------------------------------------------------------------------------------
jobs = webui.Jobs(webui.Project(ROOT))
victim = Path(tmp) / "victim.log"
victim.write_text("keep me", encoding="utf-8")
bad = ["../victim", "..\\victim", "../../victim", "20260101-000000-abcdef/../x", "x", "", "20260101-000000-ABCDEF", "20260101-000000-abcdeg", "20260101-000000-abcdef\n"]
for job_id in bad:
    for name, call in (("delete", lambda i: jobs.delete(i)), ("get", lambda i: jobs.get(i)), ("cancel", lambda i: jobs.cancel(i)), ("activity", lambda i: jobs.activity(i)),
                       ("answer", lambda i: jobs.answer(i, "x"))):
        try:
            call(job_id)
            ok = False
        except (KeyError, ValueError):
            ok = True
        check(f"{name}({job_id!r}) is refused", ok)
check("a traversal id deleted nothing", victim.read_text(encoding="utf-8") == "keep me")
check("a well-formed id passes the shape check", webui.valid_job_id("20260101-000000-abcdef") == "20260101-000000-abcdef")
try:
    jobs.delete("20260101-000000-abcdef")
    unknown_ok = False
except KeyError:
    unknown_ok = True
check("a well-formed id that is not a known job is a 404, not a tombstone", unknown_ok and not (Path(jobs.dir) / "jobs.deleted").exists())

# 2. one owner of the pipeline folder --------------------------------------------------------------------------------------------------------
check("roots.project_root(root) honours an explicit folder", roots.project_root(ROOT / "x") == ROOT / "x")
roots.set_active(ROOT)
check("roots.project_root() gives the active folder", roots.project_root() == ROOT)
check("the catalogue path comes from roots, not from the module's own location", netcheck.catalogue_path() == ROOT / "config" / "network_services.tsv")
check("the catalogue read is the real one, not the three-row fallback", len(netcheck.load_catalogue()) > 3)
src = "".join((ROOT / "plasbench" / f).read_text(encoding="utf-8") for f in ("netcheck.py", "netgate.py", "ui_schema.py", "docker_health.py", "docker_runtime.py", "ui_help.py", "tools.py"))
check("none of those modules derives the pipeline folder from its own file", "Path(__file__).resolve().parent.parent" not in src)
roots.set_active(None)

# 3. validate_argv ----------------------------------------------------------------------------------------------------------------------------
real_out, real_err = sys.stdout, sys.stderr
sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
try:
    ok1 = ui_schema.validate_argv(["run", "--threads", "4", "--tool", "x"])
    bad1 = ui_schema.validate_argv(["run", "--threads", "four"])
    help1 = ui_schema.validate_argv(["run", "--help"])
    wrote = sys.stdout.getvalue() + sys.stderr.getvalue()
finally:
    sys.stdout, sys.stderr = real_out, real_err
check("validate_argv still accepts and rejects", ok1[0] and not bad1[0] and "invalid int value" in bad1[1], (ok1, bad1))
check("-h is not an error and prints nothing", help1[0] and wrote == "", (help1, wrote))
results = []


def worker(argv):
    results.append(ui_schema.validate_argv(argv))


before = sys.stdout
threads = [threading.Thread(target=worker, args=(["run", "--threads", "4"] if i % 2 else ["run", "--threads", "x"],)) for i in range(16)]
[t.start() for t in threads]
[t.join() for t in threads]
check("concurrent validation gives each caller its own answer and leaves sys.stdout alone",
      sys.stdout is before and sum(1 for r in results if r[0]) == 8 and sum(1 for r in results if not r[0]) == 8, results)

# 4. recycled pids ---------------------------------------------------------------------------------------------------------------------------
me = os.getpid()
start = jobrunner.proc_start(me)
check("a process start time can be read for this process", start is not None and start < time.time() + 5, start)
check("same_process: the recorded start matches", jobrunner.same_process(me, start))
check("same_process: a different recorded start is a reused pid", not jobrunner.same_process(me, (start or 0) - 86400 * 3))
check("same_process: no recorded start is trusted as before", jobrunner.same_process(me, None))
if os.name != "nt":
    victim_proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    try:
        wrong = (jobrunner.proc_start(victim_proc.pid) or 0) - 86400 * 3
        check("kill_group refuses a pid whose start differs from the record", jobrunner.kill_group(victim_proc.pid, grace=0.2, start=wrong) is True and victim_proc.poll() is None)
        check("group_alive says no for a reused leader pid", not jobrunner.group_alive(victim_proc.pid, wrong))
        check("kill_group stops the group when the start agrees",
              jobrunner.kill_group(victim_proc.pid, grace=2, start=jobrunner.proc_start(victim_proc.pid)) and wait(lambda: victim_proc.poll() is not None, 5))
    finally:
        victim_proc.kill()

# 5/7. runner: pid file first, early cancel, secrets -----------------------------------------------------------------------------------------
jdir = Path(tmp) / "jobs"
jdir.mkdir()
job_id = "20260101-000000-aaaaaa"
code = "import sys\nline = sys.stdin.readline()\nsys.stdout.write('got:' + line)\nsys.stdout.flush()\n"
runner = subprocess.Popen([sys.executable, "-m", "plasbench.jobrunner", str(jdir), job_id, str(ROOT), "--", sys.executable, "-u", "-c", code], cwd=str(ROOT), stdin=subprocess.DEVNULL)
p = jobrunner.paths(str(jdir), job_id)
check("the pid file records the runner's start time", wait(lambda: (jobrunner.read_json(p["pid"]) or {}).get("runner_start") is not None))
check("the pid file records the command's pid and start", wait(lambda: (jobrunner.read_json(p["pid"]) or {}).get("child_start") is not None))
with open(p["input"], "ab") as handle:
    handle.write((json.dumps({"text": "TOPSECRET", "shown": "*********"}) + "\n").encode())


def log_text():
    return Path(p["log"]).read_text(encoding="utf-8") if os.path.exists(p["log"]) else ""


check("the command received the secret", wait(lambda: "got:TOPSECRET" in log_text()))
check("the log shows only the mask", "TOPSECRET" not in log_text().replace("got:TOPSECRET", ""))
if os.path.exists(p["input"]):
    check("a consumed secret is blanked in the input file", b"TOPSECRET" not in Path(p["input"]).read_bytes())
runner.wait(timeout=30)
check("the input file is gone when the run has ended", not os.path.exists(p["input"]))

jr = (ROOT / "plasbench" / "jobrunner.py").read_text(encoding="utf-8")
check("the handlers are installed before the command is started", jr.index("signal.signal(sig, stop_group)") < jr.index("proc = subprocess.Popen(command"))
check("a runner pid file is written before the command is started", jr.index('_write_json(p["pid"]') < jr.index("proc = subprocess.Popen(command"))
if os.name != "nt":
    import signal
    job2 = "20260101-000000-bbbbbb"
    r2 = subprocess.Popen([sys.executable, "-m", "plasbench.jobrunner", str(jdir), job2, str(ROOT), "--", sys.executable, "-c", "import time; time.sleep(120)"], cwd=str(ROOT))
    p2 = jobrunner.paths(str(jdir), job2)
    wait(lambda: (jobrunner.read_json(p2["pid"]) or {}).get("child"))
    info = jobrunner.read_json(p2["pid"]) or {}
    r2.send_signal(signal.SIGTERM)
    r2.wait(timeout=30)
    check("a cancel signal stops the command, not just the runner", wait(lambda: not jobrunner.pid_alive(info.get("child")), 15), info)

# 6. attached short-option values ------------------------------------------------------------------------------------------------------------
for cmd in ("plasbench run -o/etc/passwd", "plasbench run -o../x", "plasbench run -oC:\\x", "plasbench run -o~/x", "plasbench run -o..\\x"):
    argv, why = ai_actions.parse_command(cmd)
    check(f"{cmd!r} is refused", argv is None, (argv, why))
argv, why = ai_actions.parse_command("plasbench run -t4")
check("a short option with a plain attached value is still fine", argv == ["run", "-t4"], (argv, why))

# 9. the opening link ------------------------------------------------------------------------------------------------------------------------
n = webui.mint_nonce()
check("a nonce is accepted once", webui.consume_nonce(n) and not webui.consume_nonce(n))
check("an unknown nonce is refused", not webui.consume_nonce("nope"))
n2 = webui.mint_nonce()
webui.NONCES[n2] = time.time() - 1
check("an expired nonce is refused", not webui.consume_nonce(n2))
seen = []
orig_launch, orig_find = appwindow._launch, appwindow.find_browser
appwindow._launch = lambda exe, url, profile, from_wsl: seen.append(url)
appwindow.find_browser = lambda: ("/x/chrome", False)
try:
    appwindow.open_app_window(lambda: "http://127.0.0.1:1/?n=ONE", Path(tmp) / "prof", False)
finally:
    appwindow._launch, appwindow.find_browser = orig_launch, orig_find
check("open_app_window takes a function that makes the link", seen == ["http://127.0.0.1:1/?n=ONE"], seen)
check("the server opens the window with a nonce, never the key", "?n={mint_nonce()}" in (ROOT / "plasbench" / "webui.py").read_text(encoding="utf-8"))

# 8. liveness --------------------------------------------------------------------------------------------------------------------------------
check("appwindow uses the one liveness check", appwindow._pid_alive(os.getpid()) and not appwindow._pid_alive(2 ** 22 + 12345))

# 11. local.env ------------------------------------------------------------------------------------------------------------------------------
proj = Path(tmp) / "proj"
(proj / "config").mkdir(parents=True)
for value in ('"$HOME/data"', '"${HOME}/data"'):
    (proj / "config" / "local.env").write_text(f"export PLASBENCH_DATA_DIR={value}\n", encoding="utf-8")
    saved = {k: os.environ.pop(k, None) for k in ("DATA_DIR", "PLASBENCH_DATA_DIR")}
    try:
        got = cli.configured_data_dir(proj)
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
    check(f"local.env {value} expands to the user's folder", got == Path(os.path.expanduser("~")) / "data", got)

# 12. the AI service address ---------------------------------------------------------------------------------------------------------------
check("https may carry the key", ai_openrouter.key_allowed("https://openrouter.ai/api/v1"))
check("http to this computer may carry the key (the test stub)", ai_openrouter.key_allowed("http://127.0.0.1:9/v1") and ai_openrouter.key_allowed("http://localhost:9/v1"))
check("http to another host may not", not ai_openrouter.key_allowed("http://evil.example/v1") and not ai_openrouter.key_allowed("http://127.0.0.1.evil.example/v1"))
try:
    ai_openrouter._headers("sk-secret", "http://evil.example/v1")
    refused = False
except ai_openrouter.AiError:
    refused = True
check("the key is not attached for an insecure base", refused)
check("the key is attached for https", ai_openrouter._headers("sk-secret", "https://openrouter.ai/api/v1").get("Authorization") == "Bearer sk-secret")

# 10. javascript: links ----------------------------------------------------------------------------------------------------------------------
node = shutil.which("node")
if not node:
    print("SKIP: node is not installed; safeUrl in ui.html not run")
else:
    html = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
    line = next(l for l in html.splitlines() if l.startswith("const safeUrl"))
    script = line + r"""
const cases = [["https://a.b/c","https://a.b/c"],["http://a.b","http://a.b"],["/x/y","/x/y"],["docs/a.html","docs/a.html"],["javascript:alert(1)","#"],["JaVaScRiPt:alert(1)","#"],
  ["java\tscript:alert(1)","#"],[" javascript:alert(1)","#"],["data:text/html,x","#"],["//evil.example/x","#"],["vbscript:x","#"],[null,""]];
let bad = 0; for (const [i, o] of cases) { if (safeUrl(i) !== o) { bad++; console.log("BAD", JSON.stringify(i), safeUrl(i)); } }
process.exit(bad ? 1 : 0);"""
    done = subprocess.run([node, "-e", script], capture_output=True, text=True)
    check("safeUrl allows http(s) and relative only", done.returncode == 0, done.stdout + done.stderr)
    check("every href built from server data goes through safeUrl", all("safeUrl(" in l for l in html.splitlines() if 'href="${esc(' in l))

shutil.rmtree(tmp, ignore_errors=True)
if FAILED:
    print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
    sys.exit(1)
print("\nall app-layer review checks passed")
