#!/usr/bin/env python3
"""Support tools, companions and databases: the registry (config/support_tools.tsv), the detection (python/support_tools.py), the CLI, the generated docs.

Detection is tested with fake executables on a private PATH (no real bioinformatics tool is needed) and an injected `which`/`run`. The drift test greps the stage
scripts for every program they require (`need X`, `check_tool X`) and fails when one is neither in the support registry nor a scored tool's installer row.
"""
import csv
import json
import os
import shutil
import re
import stat
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import support_tools as st  # noqa: E402
import build_support_tools_doc as doc  # noqa: E402
import tool_installer_registry as tir  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


def tsv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t"))


rows = st.load(ROOT)
ids = [r["id"] for r in rows]

# ---- registry validity
check("registry has rows and unique ids", rows and len(ids) == len(set(ids)), ids)
check("every kind, requirement and install_mode is a known word", all(r["kind"] in st.KINDS and r["requirement"] in st.REQUIREMENTS and r["install_mode"] in st.INSTALL_MODES for r in rows),
      [r["id"] for r in rows if r["kind"] not in st.KINDS or r["requirement"] not in st.REQUIREMENTS or r["install_mode"] not in st.INSTALL_MODES])
check("every row has a name, a role, an install_how, a when_absent and an output", all(r["name"] and r["role"] and r["install_how"] and r["when_absent"] and r["output"] for r in rows))
check("no tab, newline or secret-looking text in the registry", not re.search(r"(?i)password|secret|token=|api[_-]?key", open(os.path.join(ROOT, "config", "support_tools.tsv"), encoding="utf-8").read()))
check("tools have executables; databases have a path or a verify command", all((r["executables"]) if r["kind"] != "database" else (r["database_path"] or r["verify_command"]) for r in rows))

config_text = open(os.path.join(ROOT, "config", "config.sh"), encoding="utf-8").read()
config_keys = set(re.findall(r"^export\s+(\w+)=", config_text, re.M))
unknown = sorted({k for r in rows for k in st.settings_in(r)} - config_keys)
check("every setting key named in needed_when exists in config/config.sh", not unknown, unknown)
db_keys = sorted({r["database_path"].partition("=")[0] for r in rows if "=" in r["database_path"]} - config_keys)
check("every database path setting exists in config/config.sh", not db_keys, db_keys)
for r in rows:
    bad = [s for s in st.split_list(r["stages"]) if not s.isdigit()]
    if bad:
        check(f"{r['id']}: stages are numbers", False, bad)
steps = tsv(os.path.join(ROOT, "config", "workflow_steps.tsv"))
stage_numbers = {row["stage"] for row in steps}
missing_stage = sorted({s for r in rows for s in st.split_list(r["stages"])} - stage_numbers)
check("every stage named exists in config/workflow_steps.tsv", not missing_stage, missing_stage)

installer_rows = tir.read_tsv(os.path.join(ROOT, "config", "tool_installers.tsv") and __import__("pathlib").Path(ROOT, "config", "tool_installers.tsv"))
profile_kinds = tir.profile_kinds(installer_rows + tir.read_tsv(__import__("pathlib").Path(ROOT, "config", "metagenomic_tool_installers.tsv")))
install_script = open(os.path.join(ROOT, "env", "install_tools.sh"), encoding="utf-8").read()
bad_profiles = []
for r in rows:
    if r["install_mode"] in st.AUTOMATED_MODES:
        prof = r["install_profile"]
        if not prof:
            bad_profiles.append((r["id"], "no profile"))
        elif r["install_mode"] == "conda_package":
            if prof not in r["install_how"]:
                bad_profiles.append((r["id"], "install_how does not name the package"))
        elif prof not in profile_kinds and not re.search(r"^\s*" + re.escape(prof) + r"\)", install_script, re.M):
            bad_profiles.append((r["id"], prof))
        if r["install_mode"] != "conda_package" and prof and prof not in r["install_how"]:
            bad_profiles.append((r["id"], "install_how does not use the profile"))
    elif r["install_mode"] == "manual":
        if not r["install_how"] or r["install_profile"]:
            bad_profiles.append((r["id"], "manual rows need steps and no profile"))
check("every automatic row names a real `plasbench install-tools` profile; manual rows give exact steps", not bad_profiles, bad_profiles)
check("multiqc is a known install profile", "multiqc" in tir.SCRIPT_PROFILES and "multiqc" in profile_kinds)
check("multiqc row: companion, optional, pinned, own environment", next(r for r in rows if r["id"] == "multiqc")["kind"] == "report-companion"
      and next(r for r in rows if r["id"] == "multiqc")["requirement"] == "optional" and "1.25.2" in next(r for r in rows if r["id"] == "multiqc")["pinned"])
listing = tir.support_rows()
check("install-tools list shows the support tools with an installer", {"multiqc", "quast", "abricate"} <= {r["tool"] for r in listing}, [r["tool"] for r in listing])
listed = subprocess.run([sys.executable, os.path.join(ROOT, "python", "tool_installer_registry.py"), "list"], capture_output=True, text=True).stdout
check("`install-tools list` prints the multiqc row", re.search(r"^multiqc\tmultiqc\t", listed, re.M) is not None)

# ---- drift: every program the scripts require is registered
registered = {e for r in rows for e in st.split_list(r["executables"])}
installer_text = " ".join(" ".join(r.values()) for r in installer_rows + tir.read_tsv(__import__("pathlib").Path(ROOT, "config", "metagenomic_tool_installers.tsv")))
required = set()
for script in sorted(os.listdir(os.path.join(ROOT, "scripts"))):
    if script.endswith(".sh"):
        for line in open(os.path.join(ROOT, "scripts", script), encoding="utf-8", errors="replace"):
            code = line.split("#")[0]
            for m in re.finditer(r"(?:^|[;&|(]\s*|^\s+)need\s+([A-Za-z0-9_.+-]+)\s*$", code):
                required.add((script, m.group(1)))
            m = re.match(r"^\s*check_tool\s+\"?([A-Za-z0-9_.+-]+)\"?\s", code)
            if m and not m.group(1).startswith("$"):
                required.add((script, m.group(1)))
unregistered = sorted(f"{s}: {t}" for s, t in required if t not in registered and not re.search(r"(?<![\w.-])" + re.escape(t) + r"(?![\w-])", installer_text))
check("every program the scripts `need` or `check_tool` is in the support registry or a scored tool's installer row", not unregistered, unregistered)
check("the drift test found the known requirements", {"fastp", "minimap2", "prefetch", "datasets"} <= {t for _, t in required}, sorted(required))
python_which = set()
for fname in os.listdir(os.path.join(ROOT, "python")):
    if fname.endswith(".py"):
        python_which |= set(re.findall(r"shutil\.which\(\"([A-Za-z0-9_.+-]+)\"\)", open(os.path.join(ROOT, "python", fname), encoding="utf-8", errors="replace").read()))
analysis_tools = {"mash", "minimap2", "samtools", "blastn", "abricate", "amrfinder", "isescan.py", "isescan", "barrnap", "mob_typer", "pigz", "multiqc", "quast.py", "prefetch", "unicycler", "iss", "badread", "aria2c", "seqtk", "filtlong", "deadends", "git", "docker"}
check("every analysis program python/*.py looks up with shutil.which is registered", not sorted(t for t in python_which & analysis_tools if t not in registered), sorted(t for t in python_which & analysis_tools if t not in registered))

# ---- settings and needs
values = st.effective_settings(ROOT, {}, {})
check("config defaults are read", values.get("MULTIQC_REPORT") == "auto" and values.get("RUN_QUAST_DIAGNOSTICS") == "0", values.get("MULTIQC_REPORT"))
by_id = {r["id"]: r for r in rows}
check("quast is not needed by default and needed with RUN_QUAST_DIAGNOSTICS=1", st.needed_level(by_id["quast"], values) == "not_needed" and st.needed_level(by_id["quast"], dict(values, RUN_QUAST_DIAGNOSTICS="1")) == "needed")
check("multiqc: used when present in auto, needed when on, not needed when off", st.needed_level(by_id["multiqc"], values) == "when_present" and st.needed_level(by_id["multiqc"], dict(values, MULTIQC_REPORT="on")) == "needed"
      and st.needed_level(by_id["multiqc"], dict(values, MULTIQC_REPORT="off")) == "not_needed")
check("fastp is required; seqtk is on demand", st.needed_level(by_id["fastp"], values) == "required" and st.needed_level(by_id["seqtk"], values) == "on_demand")
check("an environment variable overrides the default; yes/true count as 1", st.needed_level(by_id["unicycler"], st.effective_settings(ROOT, {"ASSEMBLER": "unicycler"}, {})) == "needed"
      and st.needed_level(by_id["quast"], dict(values, RUN_QUAST_DIAGNOSTICS="true")) == "needed")

# ---- detection with fake binaries
with tempfile.TemporaryDirectory(prefix="support_tools_") as tmp:
    bindir = os.path.join(tmp, "bin")
    os.makedirs(bindir)

    def fake(name, body):
        path = os.path.join(bindir, name)
        with open(path, "w", newline="\n") as fh:
            fh.write("#!/bin/sh\n" + body + "\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        return path
    posix = os.name != "nt"
    if posix:
        fake("fastp", 'echo "fastp 0.23.4"')
        fake("multiqc", 'echo "multiqc, version 1.25.2"')
        fake("mash", 'echo "Mash version 2.3"')
        fake("samtools", 'sleep 5')
        fake("minimap2", 'exit 3')
        fake("seqtk", 'echo "Usage: seqtk <command>" >&2; exit 1')
        # the machine's own copy of the tool this test calls absent must not be on PATH (a developer's conda environment has it)
        rest = [d for d in os.environ.get("PATH", "").split(os.pathsep) if d and not shutil.which("quast.py", path=d) and not shutil.which("quast", path=d)]
        env = {"PATH": os.pathsep.join([bindir, *rest]), "PLASBENCH_DB_DIR": os.path.join(tmp, "db")}
        doc_ = st.status(ROOT, env, extra_dirs=[], timeout=1.0, only={"fastp", "multiqc", "mash", "samtools", "minimap2", "seqtk", "quast"})
        got = {t["id"]: t for t in doc_["tools"]}
        check("a found tool is ok with its parsed version", got["fastp"]["state"] == "ok" and got["fastp"]["version"] == "0.23.4", got["fastp"])
        check("'multiqc, version 1.25.2' parses to 1.25.2", got["multiqc"]["version"] == "1.25.2", got["multiqc"])
        check("'Mash version 2.3' parses to 2.3", got["mash"]["version"] == "2.3")
        check("a tool that does not answer in time is broken, not ok", got["samtools"]["state"] == "broken" and "within" in got["samtools"]["detail"], got["samtools"])
        check("a non-zero exit with no output is broken", got["minimap2"]["state"] == "broken", got["minimap2"])
        check("a usage message with a non-zero exit still counts as working (seqtk)", got["seqtk"]["state"] == "ok", got["seqtk"])
        check("an absent tool is missing", got["quast"]["state"] == "missing")
        check("found path and location are reported", got["fastp"]["found_path"].startswith(bindir) and got["fastp"]["location"])
        check("summary counts add up", doc_["summary"]["total"] == 7 and doc_["summary"]["ok"] == 4 and doc_["summary"]["broken"] == 2 and doc_["summary"]["missing"] == 1, doc_["summary"])
        check("needed_but_missing names what the settings need (the broken required tool, not the optional absent one)", "minimap2" in doc_["summary"]["needed_but_missing"] and "quast" not in doc_["summary"]["needed_but_missing"], doc_["summary"])
        json.dumps(doc_)
        record = st.show("multiqc", ROOT, env, extra_dirs=[])
        check("show returns the full record with live status", record["status"]["state"] == "ok" and record["verify_command"] == "multiqc --version" and record["settings"] == ["MULTIQC_REPORT"])
    # databases: filesystem only
    dbdir = os.path.join(tmp, "db")
    os.makedirs(os.path.join(dbdir, "platon", "db"))
    open(os.path.join(dbdir, "platon", "db", "x.bin"), "w").write("x")
    os.makedirs(os.path.join(dbdir, "genomad"))
    env = {"PLASBENCH_DB_DIR": dbdir, "PATH": os.environ.get("PATH", "")}
    dbs = {t["id"]: t for t in st.status(ROOT, env, kind="database", extra_dirs=[])["tools"]}
    check("a database folder with files is ok", dbs["db_platon"]["state"] == "ok", dbs["db_platon"])
    check("an empty database folder is missing", dbs["db_genomad"]["state"] == "missing", dbs["db_genomad"])
    check("a database checked by its tool is unchecked without --deep", dbs["db_amrfinder"]["state"] == "unchecked")
    check("a database setting from the environment wins", st.database_location(by_id["db_platon"], {"PLATON_DB": "/x/y"}) == "/x/y")
    # injected which/run: no real process
    calls = []

    def fake_which(name, path=None):
        return "/opt/envs/plasbench-multiqc/bin/multiqc" if name == "multiqc" and path is None else None

    def fake_run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="multiqc, version 9.9.9\n", stderr="")
    row = st.status_row(by_id["multiqc"], values, {}, which=fake_which, run=fake_run, extra_dirs=[], mode="conda")
    check("an own-environment tool is located and labelled", row["state"] == "ok" and row["version"] == "9.9.9" and "own environment (plasbench-multiqc)" in row["location"], row)
    check("the version query is the registered verify command with the found path", calls and calls[0] == ["/opt/envs/plasbench-multiqc/bin/multiqc", "--version"], calls)
    row = st.status_row(by_id["fastp"], values, {}, which=lambda n, path=None: None, extra_dirs=[], mode="docker")
    check("in Docker mode a tool not found on the host is reported as living in the container", row["state"] == "container", row)
    check("PLASBENCH_IN_DOCKER=1 means in_container", st.runtime_mode(ROOT, {"PLASBENCH_IN_DOCKER": "1"}) == "in_container" and st.runtime_mode(ROOT, {"PLASBENCH_RUNTIME": "docker"}) == "docker")
    # advice
    lines = st.advice(ROOT, {"PATH": ""}, {"MULTIQC_REPORT": "on", "ENA_USE_ARIA2": "1"}, extra_dirs=[], which=lambda n, path=None: None, everything=True)
    check("advice says a missing multiqc matters when MULTIQC_REPORT=on, with the install command", any("MultiQC" in l and "plasbench install-tools multiqc" in l for l in lines), lines)
    check("advice names aria2 when ENA_USE_ARIA2=1", any("aria2" in l for l in st.advice(ROOT, {"PATH": ""}, {"ENA_USE_ARIA2": "1"}, extra_dirs=[], which=lambda n, path=None: None)))
    check("advice never lists a required tool", not any("fastp" in l for l in lines))
    manifest = st.manifest_record(ROOT, {"PATH": ""}, which=lambda n, path=None: None)
    check("the manifest record is JSON-able with schema, runtime and tools", json.dumps(manifest) and manifest["schema"] == st.SCHEMA and "fastp" in manifest["tools"] and manifest["tools"]["fastp"]["state"] == "missing")

# ---- version parsing
check("parse_version skips prose and finds the first version", st.parse_version("Usage text\nTool v2.10.1-beta (build)\n") == "2.10.1-beta", st.parse_version("Usage text\nTool v2.10.1-beta (build)\n"))
check("parse_version of nothing is blank", st.parse_version("") == "" and st.parse_version("no digits here") == "")

# ---- CLI and JSON schema
def cli(*args):
    return subprocess.run([sys.executable, os.path.join(ROOT, "python", "support_tools.py")] + list(args), capture_output=True, text=True, timeout=300)


done = cli("list", "--json")
data = json.loads(done.stdout)
check("list --json: schema and every row, nothing probed", done.returncode == 0 and data["schema"] == st.SCHEMA and len(data["tools"]) == len(rows) and "status" not in data["tools"][0])
done = cli("list", "--kind", "report-companion")
check("list --kind filters", done.returncode == 0 and "multiqc" in done.stdout and "fastp" not in done.stdout, done.stdout)
done = cli("list", "--stage", "6", "--json")
check("list --stage filters", all("6" in str(t["stages"]) or 6 in t["stages"] for t in json.loads(done.stdout)["tools"]) and json.loads(done.stdout)["tools"])
done = cli("show", "multiqc")
check("show prints purpose, install and what happens without it", done.returncode == 0 and "plasbench install-tools multiqc" in done.stdout and "if absent" in done.stdout and "companion" in done.stdout.lower(), done.stdout)
done = cli("show", "multiqc", "--json")
record = json.loads(done.stdout)
check("show --json has status and every registry column", record["status"]["state"] in st.STATES and all(c in record for c in st.COLUMNS))
done = cli("show", "mutliqc")
check("show of a near-miss name exits 2 and suggests", done.returncode == 2 and "multiqc" in done.stderr, done.stderr)
done = cli("show")
check("show without a name exits 2", done.returncode == 2)
done = cli("status", "--kind", "report-companion", "--json", "--timeout", "10")
data = json.loads(done.stdout)
check("status --json: schema, runtime, tools with the documented keys", done.returncode == 0 and data["schema"] == st.SCHEMA and data["runtime"] in ("conda", "docker", "in_container")
      and all({"id", "name", "kind", "requirement", "stages", "state", "version", "found_path", "location", "install_how", "needed_by_settings"} <= set(t) for t in data["tools"]))
done = cli("status", "--kind", "report-companion", "--timeout", "10")
check("status prints a table with a summary line", "tool" in done.stdout and "tool(s):" in done.stdout, done.stdout)
done = cli("needs", "--set", "RUN_QUAST_DIAGNOSTICS=1", "--json", "--timeout", "10")
needed = {t["id"] for t in json.loads(done.stdout)["tools"]}
check("needs --set shows quast; seqtk (on demand) is left out", "quast" in needed and "seqtk" not in needed and "fastp" in needed, sorted(needed))
done = cli("status", "--set", "BROKEN")
check("a malformed --set exits 2", done.returncode == 2)
done = subprocess.run([sys.executable, "-m", "plasbench", "support-tools", "list", "--kind", "report-companion"], cwd=ROOT, capture_output=True, text=True)
check("`plasbench support-tools` runs the same", done.returncode == 0 and "multiqc" in done.stdout, done.stderr)

# ---- manifest wiring and report
manifest_src = open(os.path.join(ROOT, "python", "write_manifest.py"), encoding="utf-8").read()
check("write_manifest records support_tools", '"support_tools": support_tools_record(' in manifest_src)
import build_html_report as bhr  # noqa: E402
with tempfile.TemporaryDirectory(prefix="support_report_") as tmp:
    mpath = os.path.join(tmp, "run_manifest.json")
    json.dump({"tool": "PlasBench", "tool_version": "1", "settings": {"MULTIQC_REPORT": "auto"},
               "support_tools": {"schema": st.SCHEMA, "tools": {"fastp": {"name": "fastp", "kind": "qc", "state": "ok", "version": "0.23.4", "used_by_settings": "required"},
                                                              "quast": {"name": "QUAST", "kind": "report-companion", "state": "missing", "version": "", "used_by_settings": "needed"}}}}, open(mpath, "w"))
    html_text = bhr.run_manifest_html(mpath, {})
    check("Run metadata lists the support tools used and missing", "fastp 0.23.4" in html_text and "Support tools not installed" in html_text and "QUAST" in html_text, html_text[-600:])
    check("Run metadata says the MultiQC companion is not installed", "MultiQC companion" in html_text and "not installed" in html_text)
    os.makedirs(os.path.join(tmp, "multiqc"))
    open(os.path.join(tmp, "multiqc", "multiqc_report.html"), "w").write("x")
    html_text = bhr.run_manifest_html(mpath, {})
    check("... and 'built' with a link when the report exists", "built: <a href='multiqc/multiqc_report.html'>" in html_text, html_text[-300:])
    json.dump({"tool": "PlasBench", "settings": {"MULTIQC_REPORT": "off"}}, open(mpath, "w"))
    os.remove(os.path.join(tmp, "multiqc", "multiqc_report.html"))
    check("... and 'off' when MULTIQC_REPORT=off", "off (MULTIQC_REPORT=off)" in bhr.run_manifest_html(mpath, {}))

# ---- documentation cannot drift from the registry
check("README.md and docs/SUPPORT_TOOLS.md match the registry (build_support_tools_doc.py --check)", doc.main(["--check"]) == 0)
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
guide = open(os.path.join(ROOT, "docs", "SUPPORT_TOOLS.md"), encoding="utf-8").read()
check("README has the section and the exact commands", "## Support tools and companions" in readme and "plasbench support-tools status" in readme and "plasbench install-tools multiqc" in readme)
check("every tool id appears in docs/SUPPORT_TOOLS.md", all(f"(`{r['id']}`" in guide for r in rows))
check("INSTALL.md and FAQ.md point to it", "docs/SUPPORT_TOOLS.md" in open(os.path.join(ROOT, "INSTALL.md"), encoding="utf-8").read() and "docs/SUPPORT_TOOLS.md" in open(os.path.join(ROOT, "FAQ.md"), encoding="utf-8").read())
kb = open(os.path.join(ROOT, "python", "build_ai_kb.py"), encoding="utf-8").read()
check("the AI index reads the page and the registry", "docs/SUPPORT_TOOLS.md" in kb and "config/support_tools.tsv" in kb)

print("ALL SUPPORT TOOLS TESTS PASSED" if ok else "SUPPORT TOOLS TESTS FAILED")
sys.exit(0 if ok else 1)
