#!/usr/bin/env python3
"""Everything the window does, from the command line (plasbench/cmd_parity.py): settings, setup, databases, study, workspace, runs, cohorts, computer, explain and
troubleshoot, run against a temporary workspace, settings file, home and PATH; plus the drift checks of docs/CLI_PARITY.md (every window API route is mapped) and of the
commands written in docs/TROUBLESHOOTING.md and config/troubleshooting.tsv (they must parse with the real parser)."""
import argparse
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="pb-parity-"))
WS, HOME = TMP / "ws", TMP / "home"
HOME.mkdir()
for name in list(os.environ):
    if name in ("NCBI_EMAIL", "NCBI_API_KEY", "RESULTS_DIR", "DATA_DIR", "THREADS", "RUN_PLATON", "PLASBENCH_DB_DIR"):
        del os.environ[name]
os.environ.update(PLASBENCH_LOCAL_SETTINGS=str(TMP / "local.env"), PLASBENCH_WORKSPACE=str(WS), HOME=str(HOME), USERPROFILE=str(HOME),
                  PLASBENCH_DB_DIR=str(TMP / "db"))

from plasbench import cli, cmd_parity, explain_core, studies, webui  # noqa: E402

webui.UI_HOME = TMP / "ui"
fails = []


def check(name, ok, detail=""):
    print(("PASS" if ok else "FAIL"), name, "" if ok else f"-> {str(detail)[:900]}")
    if not ok:
        fails.append(name)


def pb(*argv, stdin=""):
    """(exit code, stdout, stderr) of one parity command, in-process."""
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                args = cli.build_parser().parse_args(list(argv))
                code = cmd_parity.dispatch(args, ROOT)
            except SystemExit as exc:
                code = exc.code
    finally:
        sys.stdin = old
    return code, out.getvalue(), err.getvalue()


# ---------------------------------------------------------------- settings
envfile = TMP / "local.env"
envfile.write_text("# my own comment\nexport MY_OWN=1\nexport THREADS=2\n", encoding="utf-8")
code, out, err = pb("settings", "set", "THREADS=8", "RUN_PLATON=0")
text = envfile.read_text(encoding="utf-8")
check("settings set writes and keeps other lines and comments", code == 0 and "# my own comment" in text and "export MY_OWN=1" in text and "export THREADS=8" in text
      and "export RUN_PLATON=0" in text, (code, text, err))
check("no temporary file is left beside the settings file", not list(TMP.glob("local.env*.tmp")))
code, out, _ = pb("settings", "get", "THREADS")
check("settings get prints the value", code == 0 and out.strip() == "8", out)
before = envfile.read_text(encoding="utf-8")
code, _, err = pb("settings", "set", "THREDS=3")
check("an unknown setting is refused with the nearest name", code == 1 and "THREADS" in err, (code, err))
code, _, err = pb("settings", "set", "THREADS=4", "RUN_PLATON=maybe")
check("a bad switch value is refused and nothing at all is written", code == 1 and envfile.read_text(encoding="utf-8") == before, (code, err))
code, _, err = pb("settings", "set", "PLASBENCH_RUNTIME=podman")
check("a value outside the options is refused", code == 1 and envfile.read_text(encoding="utf-8") == before, (code, err))
code, out, _ = pb("settings", "set", "NCBI_API_KEY=-", stdin="sekret123\n")
check("a key can come from stdin and is never printed", code == 0 and "sekret123" not in out and "sekret123" in envfile.read_text(encoding="utf-8"), out)
for argv in (("settings", "list", "--all", "--json"), ("settings", "describe", "NCBI_API_KEY", "--json"), ("settings", "get", "NCBI_API_KEY"), ("setup", "--only", "ncbi_key", "--json")):
    code, out, err = pb(*argv)
    check(f"the key is masked in: {' '.join(argv)}", "sekret123" not in out + err and code == 0, (code, out[-300:]))
code, out, _ = pb("settings", "describe", "THREADS", "--json")
d = json.loads(out)
check("describe says value and where it comes from", d["value"] == "8" and d["source"] == "local.env" and d["meaning"] + d.get("help", ""), d)
code, out, _ = pb("settings", "unset", "THREADS", "NCBI_API_KEY", "--dry-run")
check("unset --dry-run writes nothing", envfile.read_text(encoding="utf-8").count("THREADS=8") == 1)
pb("settings", "unset", "THREADS", "NCBI_API_KEY", "RUN_PLATON")
check("unset removes only those keys", "THREADS" not in envfile.read_text(encoding="utf-8") and "MY_OWN" in envfile.read_text(encoding="utf-8"))
code, _, _ = pb("settings", "get")
check("get without a name is a usage error", code == 2, code)

# one-off settings of a run
from plasbench import settings_core as sc  # noqa: E402
saved = envfile.read_text(encoding="utf-8")
env, tmpfile = sc.one_off(ROOT, ["MY_OWN=7"])
check("--set overriding a saved key goes through a temporary settings file", env == {"MY_OWN": "7"} and tmpfile and "export MY_OWN=7" in Path(tmpfile).read_text(encoding="utf-8")
      and envfile.read_text(encoding="utf-8") == saved, (env, tmpfile))
env, tmpfile = sc.one_off(ROOT, ["MEMORY_GB=3"])
check("--set of an unsaved key only sets the variable", env == {"MEMORY_GB": "3"} and tmpfile is None, (env, tmpfile))
script = TMP / "run.sh"
r = subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), "run", "--results-dir", str(TMP / "r1"), "--set", "THREADS=3", "--write-script", str(script)],
                   cwd=str(ROOT), capture_output=True, text=True)
check("run --set reaches the written script", r.returncode == 0 and "THREADS=3" in script.read_text(encoding="utf-8"), (r.returncode, r.stderr[-500:]))
r = subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), "run", "--results-dir", str(TMP / "r1"), "--set", "NOPE=1", "--write-script", str(script)],
                   cwd=str(ROOT), capture_output=True, text=True)
check("run --set of an unknown key is exit 2", r.returncode == 2, (r.returncode, r.stderr[-300:]))

# ---------------------------------------------------------------- setup and databases
old_path = os.environ["PATH"]
empty = TMP / "bin"
empty.mkdir()
os.environ["PATH"] = str(empty)
from plasbench import loadcache  # noqa: E402
getattr(loadcache, "clear", lambda: None)()
code, out, _ = pb("setup", "--json")
data = json.loads(out)
ids = {c["id"]: c for c in data["checks"]}
check("setup with an empty PATH: required items missing, exit 3", code == 3 and not data["ok"] and not ids["fastp"]["ok"] and ids["fastp"]["fix_command"] == "plasbench install-tools core --yes", (code, ids.get("fastp")))
code, out, _ = pb("doctor", "--fix", "--only", "fastp")
check("doctor --fix without --yes only lists the command", code == 3 and "nothing was changed" in out and "install-tools core" in out, out)
code, _, err = pb("setup", "--only", "nonsense")
check("an unknown check id is a usage error", code == 2 and "nonsense" in err, err)
os.environ["PATH"] = old_path
getattr(loadcache, "clear", lambda: None)()
(TMP / "db" / "platon" / "db").mkdir(parents=True)
(TMP / "db" / "platon" / "db" / "x").write_text("x")
code, out, _ = pb("databases", "list", "--json")
rows = {r["name"]: r for r in json.loads(out)["databases"]}
check("databases list: installed and missing", code == 0 and rows["platon"]["found"] is True and rows["genomad"]["found"] is False and rows["genomad"]["install"], rows.get("platon"))
code, out, _ = pb("databases", "install", "genomad")
check("databases install without --yes starts nothing", code == 3 and "--yes" in out, (code, out))
code, _, _ = pb("databases", "install", "nothing", "--yes")
check("an unknown database is a usage error", code == 2, code)

# ---------------------------------------------------------------- studies
check("study create", pb("study", "create", "alpha", "--note", "first")[0] == 0 and (WS / "alpha" / "study.json").is_file())
code, out, _ = pb("study", "list", "--json")
check("study list", code == 0 and [s["name"] for s in json.loads(out)["studies"]] == ["alpha"], out)
check("study clone and rename", pb("study", "clone", "alpha", "beta")[0] == 0 and pb("study", "rename", "beta", "gamma")[0] == 0 and (WS / "gamma").is_dir())
check("study meta", pb("study", "meta", "alpha", "--tags", "a,b")[0] == 0 and "a" in json.loads((WS / "alpha" / "study.json").read_text())["tags"])
check("study archive", pb("study", "archive", "gamma")[0] == 0 and not (WS / "gamma").exists())
check("study restore by name", pb("study", "restore", "gamma")[0] == 0 and (WS / "gamma").is_dir())
check("study export and import", pb("study", "export", "alpha", str(TMP / "a.zip"))[0] == 0 and pb("study", "import", str(TMP / "a.zip"), "--name", "alpha2")[0] == 0 and (WS / "alpha2").is_dir())
code, _, err = pb("study", "delete", "gamma")
check("delete without --yes deletes nothing (exit 3)", code == 3 and (WS / "gamma").is_dir(), (code, err))
(WS / "gamma" / "data").mkdir()
(WS / "gamma" / "data" / "reads.gz").write_text("r")
record = json.loads((WS / "gamma" / "study.json").read_text())
record["data_location"] = "study"
(WS / "gamma" / "study.json").write_text(json.dumps(record))
code, out, err = pb("study", "delete", "gamma", "--yes", "--keep-data")
check("delete --keep-data keeps the reads", code == 0 and not (WS / "gamma").exists() and (WS / ".kept-data" / "gamma" / "reads.gz").is_file(), (code, out, err))
code, _, err = pb("study", "show", "nope")
check("an unknown study is exit 1", code == 1 and "nope" in err, (code, err))
code, _, err = pb("study", "resume", "alpha", "--dry-run")
check("resume of a never-run study says so", code == 1 and "no recorded" in err, err)
studies.prepare(ROOT, "alpha", cohort="public-v1", argv=["run", "--cohort", "public-v1", "--study", "alpha", "--threads", "2"])
code, out, err = pb("study", "resume", "alpha", "--dry-run")
check("resume repeats the recorded command", code == 0 and "plasbench run --cohort public-v1 --study alpha --threads 2" in out, (code, out, err))
rec = json.loads((WS / "alpha" / "study.json").read_text())
rec["runs"] = [{"command": "plasbench run --cohort public-v1"}]
(WS / "alpha" / "study.json").write_text(json.dumps(rec))
code, out, _ = pb("study", "resume", "alpha", "--dry-run")
check("resume of an old record adds --study", code == 0 and "--study alpha" in out, out)

# ---------------------------------------------------------------- workspace, runs
code, out, _ = pb("workspace", "show", "--json")
check("workspace show", code == 0 and Path(json.loads(out)["path"]) == WS, out)
check("workspace check of a file path is exit 3", pb("workspace", "check", str(TMP / "a.zip"))[0] == 3)
code, _, err = pb("workspace", "set", str(TMP / "new-ws"))
check("workspace set refuses a missing folder without --create", code == 1 and not (TMP / "new-ws").exists(), err)
check("workspace set --create saves it", pb("workspace", "set", str(TMP / "new-ws"), "--create")[0] == 0 and "PLASBENCH_WORKSPACE" in envfile.read_text(encoding="utf-8"))
pb("settings", "unset", "PLASBENCH_WORKSPACE")
res = TMP / "someresults"
res.mkdir()
(res / "tool_status.tsv").write_text("sample_id\ttool\tstatus\nS1\tplaton\tfailed\n", encoding="utf-8")
(res / "benchmark.leaderboard.tsv").write_text("tool\trank\nplaton\t1\n", encoding="utf-8")
check("runs add", pb("runs", "add", str(res))[0] == 0)
code, out, _ = pb("runs", "list", "--json")
check("runs list holds the added folder", code == 0 and any(Path(r["path"]).resolve() == res.resolve() for r in json.loads(out)["runs"]), out[:400])
check("runs forget keeps the files", pb("runs", "forget", str(res))[0] == 0 and res.is_dir() and pb("runs", "add", str(res))[0] == 0)
code, out, err = pb("runs", "show", str(res))
check("runs show", code == 0 and "files" in out, (code, out, err))
check("runs delete without --yes keeps the folder", pb("runs", "delete", str(res))[0] == 3 and res.is_dir())
check("runs delete --yes removes it", pb("runs", "delete", str(res), "--yes")[0] == 0 and not res.exists())
code, _, err = pb("runs", "delete", str(ROOT), "--yes")
check("runs delete never removes the program folder", code == 1 and ROOT.is_dir(), err)

# ---------------------------------------------------------------- cohorts, computer
code, out, _ = pb("cohorts", "list", "--json")
names = {c["name"]: c for c in json.loads(out)["cohorts"]}
check("cohorts list", code == 0 and names["public-v1"]["rows"] == 10 and names["public-v1"]["locked"], names.get("public-v1"))
code, out, _ = pb("cohorts", "info", "public-v1", "--json")
check("cohorts info", code == 0 and json.loads(out)["lock"]["present"])
check("cohorts info text", "verification lock" in pb("cohorts", "info", "public-v1")[1])
check("unknown cohort is exit 1", pb("cohorts", "info", "nope")[0] == 1)
code, out, _ = pb("computer", "--json")
check("computer --json", code == 0 and "environment" in json.loads(out))
check("computer text", "CPU:" in pb("computer")[1])

# ---------------------------------------------------------------- explain, troubleshoot
CASES = {"oom": ("std::bad_alloc\nERROR K-mer Counting", "memory"), "disk": ("OSError: [Errno 28] No space left on device", "disk"),
         "lock": ("another PlasBench run is already using /x/results (pid 12)", "stale_lock"), "tls": ("prefetch: Failed to create TLS stream", "sra_tls_stream")}
for label, (log, cause) in CASES.items():
    f = TMP / f"{label}.log"
    f.write_text(log + "\n", encoding="utf-8")
    code, out, _ = pb("explain", "--log", str(f), "--json")
    causes = [x["cause"] for x in json.loads(out)["findings"]]
    check(f"explain {label} log finds {cause}", code == 0 and cause in causes, causes)
code, out, _ = pb("explain", "137")
check("explain 137", code == 0 and "SIGKILL" in out and "memory" in out, out)
check("explain with nothing recognised is exit 3", pb("explain", "--text", "zzz qqq")[0] == 3)
check("explain with nothing given is exit 2", pb("explain")[0] == 2)
(WS / "alpha" / "logs" / "S1.spades.log").write_text("std::bad_alloc\n", encoding="utf-8")
code, out, err = pb("explain", "--study", "alpha")
check("explain --study reads its logs", code == 0 and "memory" in out, (code, out, err))
check("explain --last", pb("explain", "--last")[0] in (0, 3))
code, out, _ = pb("troubleshoot", "another", "run", "in", "progress", "--json")
check("troubleshoot ranks the lock first", code == 0 and json.loads(out)[0]["id"] == "stale_lock", out[:300])
check("explain --search", "memory" in pb("explain", "--search", "out of memory")[1].lower())
check("troubleshoot lists everything", len(json.loads(pb("troubleshoot", "--json")[1])) >= 20)

# ---------------------------------------------------------------- one source of truth
rows = explain_core.table(ROOT)
doc = (ROOT / "docs" / "TROUBLESHOOTING.md").read_text(encoding="utf-8")


def slug(h):
    return re.sub(r"[^a-z0-9 _-]", "", h.lower()).replace(" ", "-")


anchors = {slug(h) for h in re.findall(r"^## (.+)$", doc, re.M)}
bad = []
for r in rows:
    try:
        re.compile(r["symptom_regex"])
    except re.error as exc:
        bad.append((r["id"], str(exc)))
    path, _, anchor = r["doc"].partition("#")
    if not (ROOT / path).is_file() or (anchor and path.endswith("TROUBLESHOOTING.md") and anchor not in anchors):
        bad.append((r["id"], r["doc"]))
    if r["applies_to"] not in ("cli", "window", "both") or not r["diagnose"] or not r["fix"]:
        bad.append((r["id"], "columns"))
check("troubleshooting.tsv: regexes compile and doc anchors exist", rows and not bad, bad)

parser = cli.build_parser()
subs = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction)).choices


def parses(text):
    """None when `plasbench ...` written in a document names a real command and real options (placeholders are fine)."""
    try:
        words = shlex.split(text.split(" #")[0])
    except ValueError:
        return None
    for stop in ("|", ">", "&&", ";", "(add"):
        if stop in words:
            words = words[:words.index(stop)]
    words = words[1:]
    if not words or words[0].startswith("-") or words[0] in ("COMMAND", "..."):
        return None
    if words[:2] == ["batches", "plan"]:
        words = ["run"] + words[2:]
    if words[0] not in subs:
        return f"unknown command {words[0]}"
    if words[0] in ("analysis", "intake", "support-tools", "benchmark", "metagenomics"):
        return None
    p, rest = subs[words[0]], words[1:]
    inner = next((a for a in p._actions if isinstance(a, argparse._SubParsersAction)), None)
    if inner and rest and not rest[0].startswith("-"):
        if rest[0] not in inner.choices:
            return f"unknown {words[0]} action {rest[0]}"
        p, rest = inner.choices[rest[0]], rest[1:]
    known = {o for a in p._actions for o in a.option_strings}
    for w in rest:
        if w.startswith("--") and w.split("=")[0].rstrip(",.)") not in known:
            return f"unknown option {w} of {words[0]}"
    for a in p._actions:
        if not a.option_strings and a.choices and rest and not rest[0].startswith("-") and a.nargs in (None, "?") and rest[0] not in a.choices and a is next(x for x in p._actions if not x.option_strings):
            return f"unknown choice {rest[0]} of {words[0]}"
    return None


written = []
for rel in ("docs/TROUBLESHOOTING.md", "docs/CLI_PARITY.md"):
    written += re.findall(r"`(plasbench [^`]+)`", (ROOT / rel).read_text(encoding="utf-8"))
    for block in re.findall(r"```bash\n(.*?)```", (ROOT / rel).read_text(encoding="utf-8"), re.S):
        written += [ln.strip() for ln in block.splitlines() if ln.startswith("plasbench ")]
for r in rows:
    written += [c.strip() for c in (r["diagnose"] + " ; " + r["fix"]).split(";") if c.strip().startswith("plasbench ")]
    written = [w.split(" (")[0] for w in written]
problems = [(w, parses(w)) for w in written if parses(w)]
check(f"every plasbench command written in the guides and the symptom table parses ({len(written)})", len(written) > 80 and not problems, problems[:8])

# ---------------------------------------------------------------- drift: every window route is mapped
sources = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "plasbench").glob("*.py") if p.name == "webui.py")
routes = set()
for m in re.finditer(r'route\s*==\s*"([^"]+)"|route\.startswith\("([^"]+)"\)|route in \(([^)]*)\)', sources):
    if m.group(3) is not None:
        routes |= set(re.findall(r'"([^"]+)"', m.group(3)))
    else:
        routes.add(m.group(1) or m.group(2))
parity = (ROOT / "docs" / "CLI_PARITY.md").read_text(encoding="utf-8")
mapped = set()
for line in parity.splitlines():
    if line.startswith("|"):
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) == 4:
            mapped |= set(re.findall(r"`([^`]+)`", cells[3]))
prefixes = tuple(r for r in mapped if r.endswith("/"))
unmapped = sorted(r for r in routes if r not in mapped and not (not r.endswith("/") and r.startswith(prefixes)))
check(f"every window API route is mapped in docs/CLI_PARITY.md ({len(routes)} routes)", len(routes) > 80 and not unmapped, unmapped)
ui = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
pages = re.findall(r'class="nav" data-view="([a-z]+)"', ui)
titles = {"home": "Home", "setup": "Set up", "workspace": "Workspace & studies", "storage": "Storage", "cohorts": "Cohorts", "isolates": "Your own isolates", "wizard": "New benchmark",
          "runs": "Runs & reports", "submit": "Submit results", "jobs": "Jobs", "tools": "Tools", "addtool": "Add your own tool", "prereg": "Scoring decisions", "git": "Version control",
          "commands": "All commands", "settings": "Settings", "help": "Guides"}
check("every window page has rows in the table", pages and all(p in titles and f"| {titles[p]}" in parity for p in pages), [p for p in pages if p not in titles or f"| {titles[p]}" not in parity])

shutil.rmtree(TMP, ignore_errors=True)
print("ALL CLI PARITY TESTS PASSED" if not fails else f"CLI PARITY TESTS FAILED: {fails}")
sys.exit(1 if fails else 0)
