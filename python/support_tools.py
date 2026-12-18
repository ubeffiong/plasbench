#!/usr/bin/env python3
"""Support tools, companions and databases: the registry (config/support_tools.tsv) and what is installed on this machine.

PlasBench scores plasmid-reconstruction tools (config/tool_installers.tsv, config/tool_capabilities.tsv). Around them it uses other programs and databases that
are not scored: data download (NCBI Datasets, SRA Toolkit), QC and assembly (fastp, SPAdes), scoring helpers (minimap2, Mash, samtools), reference annotation
(abricate, AMRFinderPlus, ISEScan, barrnap), report companions (MultiQC, QUAST), the runtimes (Python, git, Docker, conda) and the databases. This module is the one
list of them and answers, without installing, downloading or running anything heavy: what is it for, which setting needs it, is it installed here and which
version, and how to install it.

  python3 python/support_tools.py list   [--kind K] [--stage N] [--json]                 the registry only; nothing is probed
  python3 python/support_tools.py status [--kind K] [--stage N] [--missing] [--deep] [--json]
  python3 python/support_tools.py show NAME [--json]                                       one full record and its live state
  python3 python/support_tools.py needs  [--set KEY=VALUE ...] [--profile P] [--json]      only what a run with these settings uses
  python3 python/support_tools.py advice                                                   the notes `plasbench check` prints (missing optional tools your settings use)

States: ok (found, answers its verify command), missing, broken (found but cannot run, or did not answer in time), unchecked (a database that is checked with its own
tool: add --deep), container (the runtime is Docker and the tool lives in the container, which is not inspected from here). Exit code: 0, or 2 for a wrong
option or unknown name. Standard library only; never uses the network. The JSON schema is SCHEMA below; plasbench/webui.py and the report read the same functions.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCHEMA = "plasbench.support_tools/1"
ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "config" / "support_tools.tsv"
COLUMNS = ("id name kind role stages requirement needed_when default_state install_mode install_profile install_how pinned executables own_env "
           "verify_command database_path output when_absent notes").split()
KINDS = ("data-acquisition", "qc", "assembly", "scoring", "annotation", "report-companion", "simulation", "runtime", "metagenomics", "database")
REQUIREMENTS = ("required", "conditional", "optional")
INSTALL_MODES = ("conda", "conda_package", "isolated_conda", "isolated_source", "bundled", "managed_db", "guided", "manual")
AUTOMATED_MODES = ("conda", "conda_package", "isolated_conda", "isolated_source", "bundled")
STATES = ("ok", "missing", "broken", "unchecked", "container")
VERSION_RE = re.compile(r"\d+(?:\.\d+)+(?:[-+._a-zA-Z0-9]*)?")
TRUE_WORDS, FALSE_WORDS = {"1", "true", "yes", "on"}, {"0", "false", "no", "off", "none", ""}
DEFAULT_TIMEOUT = 15.0


# ---------------------------------------------------------------- the registry
def load(root=None):
    """The registry rows as dicts of text, in file order. Lists (stages, executables) are split by split_list()."""
    path = Path(root or ROOT) / "config" / "support_tools.tsv"
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames is None or list(reader.fieldnames) != list(COLUMNS):
            raise ValueError(f"{path} must have exactly the columns: {', '.join(COLUMNS)}")
        return [{key: (value or "").strip() for key, value in row.items()} for row in reader]


def split_list(value):
    return [part.strip() for part in (value or "").split("|") if part.strip()]


def find_row(name, rows):
    """A row by id, or by a unique executable or display name (case-insensitive); None when there is none."""
    key = (name or "").strip().lower()
    for row in rows:
        if row["id"].lower() == key:
            return row
    matches = [row for row in rows if key in [e.lower() for e in split_list(row["executables"])] or row["name"].lower() == key]
    return matches[0] if len(matches) == 1 else None


# ------------------------------------------------------------------ settings
def read_defaults(root=None):
    """KEY -> default, from the `export KEY="${KEY:-default}"` lines of config/config.sh (literal defaults only)."""
    out = {}
    try:
        text = (Path(root or ROOT) / "config" / "config.sh").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for match in re.finditer(r'^export\s+(\w+)="\$\{\1:-([^}"$]*)\}"', text, re.M):
        out[match.group(1)] = match.group(2)
    return out


def read_local_env(root=None):
    out = {}
    try:
        text = (Path(root or ROOT) / "config" / "local.env").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            out[key.replace("export ", "").strip()] = value.strip().strip("\"'")
    return out


def effective_settings(root=None, environ=None, overrides=None):
    """The value each setting will have: overrides, then the environment, then config/local.env, then the config.sh default."""
    environ = os.environ if environ is None else environ
    values = dict(read_defaults(root))
    values.update(read_local_env(root))
    for key in list(values):
        if environ.get(key):
            values[key] = environ[key]
    values.update({k: str(v) for k, v in (overrides or {}).items()})
    return values


def _norm(value):
    word = str(value).strip().lower()
    if word in TRUE_WORDS - {""}:
        return "1"
    if word in FALSE_WORDS:
        return "0"
    return word


def settings_in(row):
    """Every config key a row's needed_when names."""
    return sorted({m.group(1) for m in re.finditer(r"(\w+)=", row["needed_when"])})


def needed_level(row, values):
    """How much the current settings need this tool: required | needed | when_present | on_demand | not_needed."""
    text = row["needed_when"].strip()
    if text == "always":
        return "required"
    if text == "~always":
        return "when_present"
    if text == "on_demand":
        return "on_demand"
    level = "not_needed"
    for clause in text.split(";"):
        clause = clause.strip()
        soft = clause.startswith("~")
        clause = clause.lstrip("~")
        ok = bool(clause)
        for term in clause.split("&"):
            key, _, wanted = term.partition("=")
            current = _norm(values.get(key.strip(), ""))
            if current not in [_norm(w) for w in wanted.split("|")]:
                ok = False
        if ok:
            if not soft:
                return "needed" if row["requirement"] != "required" else "required"
            level = "when_present"
    return level


# --------------------------------------------------------- where tools live
def _bin_dirs(prefix):
    return [os.path.join(prefix, "bin"), os.path.join(prefix, "Scripts"), os.path.join(prefix, "Library", "bin"), prefix]


def candidate_dirs(own_env="", environ=None, home=None):
    """Extra folders to look in beyond PATH: the active conda environment, a sibling own environment (plasbench-<own_env>) and the usual conda roots."""
    environ = os.environ if environ is None else environ
    home = home or os.path.expanduser("~")
    prefixes = []
    active = environ.get("CONDA_PREFIX")
    if active:
        prefixes.append(active)
        parent = os.path.dirname(active.rstrip("/\\"))
        prefixes += sorted(glob.glob(os.path.join(parent, "plasbench*")))
    roots = [environ.get("MAMBA_ROOT_PREFIX"), environ.get("CONDA_ROOT")] + [os.path.join(home, d) for d in ("miniforge3", "mambaforge", "miniconda3", "anaconda3", "micromamba", ".local/share/mamba")]
    for root in roots:
        if root and os.path.isdir(root):
            prefixes += sorted(glob.glob(os.path.join(root, "envs", "plasbench*")))
    seen, dirs = set(), []
    for prefix in prefixes:
        for d in _bin_dirs(prefix):
            if d not in seen and os.path.isdir(d):
                seen.add(d)
                dirs.append(d)
    return dirs


def find_executable(names, own_env="", environ=None, which=shutil.which, extra_dirs=None):
    """(path, location) of the first of `names` found, PATH first, then the conda environments; ('', '') when none."""
    environ = os.environ if environ is None else environ
    for name in names:
        found = which(name, path=environ.get("PATH") or None)
        if found:
            return found, location_of(found, environ)
    dirs = candidate_dirs(own_env, environ) if extra_dirs is None else extra_dirs
    for name in names:
        for d in dirs:
            found = which(name, path=d)
            if found:
                return found, location_of(found, environ)
    return "", ""


def location_of(path, environ=None):
    environ = os.environ if environ is None else environ
    norm = path.replace("\\", "/")
    if environ.get("PLASBENCH_IN_DOCKER") == "1":
        return "container"
    match = re.search(r"/envs/(plasbench-[\w.-]+)/|/(plasbench-[\w.-]+)/(?:bin|Scripts)/", norm)
    if match:
        return f"own environment ({match.group(1) or match.group(2)})"
    prefix = (environ.get("CONDA_PREFIX") or "").replace("\\", "/").rstrip("/")
    if (prefix and norm.startswith(prefix + "/")) or re.search(r"/envs/plasbench/", norm):
        return "plasbench environment"
    if re.match(r"^(/usr/|/bin/|/opt/homebrew/|[a-zA-Z]:/windows/)", norm, re.I):
        return "system"
    return "PATH"


def runtime_mode(root=None, environ=None):
    """conda | docker | in_container: where PlasBench's tools run (PLASBENCH_IN_DOCKER, then PLASBENCH_RUNTIME from the environment or config/local.env)."""
    environ = os.environ if environ is None else environ
    if environ.get("PLASBENCH_IN_DOCKER") == "1":
        return "in_container"
    value = effective_settings(root, environ).get("PLASBENCH_RUNTIME", "conda").strip().lower()
    return "docker" if value == "docker" else "conda"


# ------------------------------------------------------------- version probe
def parse_version(text):
    """The first version-looking token of the output (not of a date or a path), or ''."""
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        match = VERSION_RE.search(line)
        if match:
            return match.group(0).rstrip(".-+")
    return ""


def probe(path, verify_command, timeout=DEFAULT_TIMEOUT, run=subprocess.run, environ=None):
    """Run `verify_command` with its program replaced by the found path. Returns (ok, version, detail). ok is False only when the program cannot start or does not
    answer in time; a non-zero exit that still prints something (seqtk, deadends) counts as working."""
    parts = verify_command.split()
    if not path or not parts:
        return False, "", "nothing to run"
    argv = [path] + parts[1:]
    try:
        done = run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, env=environ)
    except subprocess.TimeoutExpired:
        return False, "", f"did not answer within {timeout:g} s"
    except (OSError, ValueError) as exc:
        return False, "", f"cannot start: {exc}"
    text = (getattr(done, "stdout", "") or "") + "\n" + (getattr(done, "stderr", "") or "")
    version = parse_version(text)
    if getattr(done, "returncode", 0) != 0 and not text.strip():
        return False, "", f"exit code {done.returncode} and no output"
    return True, version, ""


# ------------------------------------------------------------------ databases
def db_base(environ=None):
    environ = os.environ if environ is None else environ
    return environ.get("PLASBENCH_DB_DIR") or os.path.join(os.path.expanduser("~"), ".plasbench", "databases")


def database_location(row, environ=None, values=None):
    """The path a database row points at: its setting (KEY=relative) from the environment, else under the databases folder; '' for rows checked through their tool."""
    spec = row["database_path"]
    environ = os.environ if environ is None else environ
    if not spec:
        return ""
    key, sep, rel = spec.partition("=")
    if sep:
        if environ.get(key):
            return environ[key]
        return os.path.join(db_base(environ), *rel.split("/"))
    return os.path.join(db_base(environ), *spec.split("/"))


def _mobsuite_dirs(environ, which=shutil.which):
    dirs = [os.path.join(db_base(environ), "mobsuite"), os.path.join(db_base(environ), "mob_suite")]
    exe = which("mob_recon")
    if exe:
        env_root = os.path.dirname(os.path.dirname(os.path.realpath(exe)))
        dirs += sorted(glob.glob(os.path.join(env_root, "lib", "python*", "site-packages", "mob_suite", "databases")))
    return dirs


def check_database(row, environ=None, which=shutil.which):
    """(state, detail) for a database row by looking at the filesystem only; unchecked for rows that are checked through their own tool."""
    environ = os.environ if environ is None else environ
    if row["id"] == "db_mobsuite":
        for d in _mobsuite_dirs(environ, which):
            if os.path.isfile(os.path.join(d, "status.txt")) and os.path.isfile(os.path.join(d, "ncbi_plasmid_full_seqs.fas")):
                return "ok", d
        return "missing", "no complete MOB-suite database found"
    path = database_location(row, environ)
    if not path:
        return "unchecked", f"checked with `{row['verify_command']}` (use status --deep)"
    if os.path.isfile(path):
        return "ok", path
    if os.path.isdir(path):
        try:
            if any(True for _ in os.scandir(path)):
                return "ok", path
        except OSError as exc:
            return "broken", f"{path}: {exc}"
        return "missing", f"{path} is empty"
    return "missing", f"not found at {path}"


def deep_database_state(row_id):
    """Ask the tool itself (python/tool_readiness.py): (state, detail) or None for a row without a probe. Runs the tool's own light database query."""
    try:
        import tool_readiness
    except ImportError:
        return None
    func = {"db_amrfinder": tool_readiness.amrfinder, "db_abricate": tool_readiness.abricate}.get(row_id)
    if not func:
        return None
    result = func()
    mapping = {"ok": "ok", "miss": "missing", "absent": "missing", "unknown": "unchecked"}
    return mapping.get(result[0], "unchecked"), result[1] + (f" Fix: {result[2]}" if len(result) > 2 and result[2] else "")


# --------------------------------------------------------------------- status
def installer_visibility(row, root=None):
    """Is this row's install command a real `plasbench install-tools` route? automatic | manual | guided | none."""
    if row["install_mode"] in AUTOMATED_MODES and row["install_profile"]:
        return "automatic"
    return {"guided": "guided", "managed_db": "database step"}.get(row["install_mode"], "manual")


def status_row(row, values, environ=None, which=shutil.which, run=subprocess.run, timeout=DEFAULT_TIMEOUT, deep=False, mode=None, extra_dirs=None):
    """One registry row plus its live state on this machine (a JSON-able dict)."""
    environ = os.environ if environ is None else environ
    mode = mode or runtime_mode(None, environ)
    out = {"id": row["id"], "name": row["name"], "kind": row["kind"], "requirement": row["requirement"], "stages": [int(s) for s in split_list(row["stages"]) if s.isdigit()],
           "needed_by_settings": needed_level(row, values), "state": "unchecked", "found_path": "", "location": "", "version": "", "detail": "",
           "install_mode": row["install_mode"], "install_route": installer_visibility(row), "install_how": row["install_how"], "installed_by_plasbench": row["install_mode"] in AUTOMATED_MODES}
    if row["kind"] == "database":
        state, detail = check_database(row, environ, which)
        if state == "unchecked" and deep:
            answer = deep_database_state(row["id"])
            if answer:
                state, detail = answer
        out.update(state=state, detail=detail, found_path=detail if state == "ok" and os.path.exists(detail) else "")
        if mode == "docker" and state == "missing":
            out.update(state="container", detail="the runtime is Docker; databases live in the persistent databases folder, which is not inspected from here")
        return out
    path, location = find_executable(split_list(row["executables"]), row["own_env"], environ, which, extra_dirs)
    if not path:
        if mode == "docker":
            out.update(state="container", detail="the runtime is Docker: the tool lives in the container image, which is not inspected from here")
        else:
            out.update(state="missing", detail="not found on PATH or in a plasbench conda environment")
        return out
    ok, version, detail = probe(path, row["verify_command"], timeout, run, environ) if row["verify_command"] else (True, "", "")
    out.update(found_path=path, location=location, version=version, state="ok" if ok else "broken", detail=detail)
    return out


def status(root=None, environ=None, overrides=None, kind=None, stage=None, only=None, missing_only=False, deep=False, timeout=DEFAULT_TIMEOUT,
           which=shutil.which, run=subprocess.run, extra_dirs=None):
    """The full status document (SCHEMA): platform, runtime, and one entry per tool. Nothing is installed, downloaded or run beyond each tool's version query."""
    environ = os.environ if environ is None else environ
    rows = load(root)
    values = effective_settings(root, environ, overrides)
    mode = runtime_mode(root, environ)
    wanted = []
    for row in rows:
        if kind and row["kind"] != kind:
            continue
        if stage is not None and str(stage) not in split_list(row["stages"]):
            continue
        if only and row["id"] not in only:
            continue
        wanted.append(row)
    # Several at a time: each row waits for a program to report its version. The order of the rows is kept.
    with ThreadPoolExecutor(max_workers=8) as pool:
        tools = list(pool.map(lambda row: status_row(row, values, environ, which, run, timeout, deep, mode, extra_dirs), wanted))
    if missing_only:
        tools = [t for t in tools if t["state"] in ("missing", "broken")]
    counts = {state: sum(1 for t in tools if t["state"] == state) for state in STATES}
    return {"schema": SCHEMA, "platform": sys.platform, "runtime": mode, "tools": tools, "summary": {"total": len(tools), **counts,
            "needed_but_missing": [t["id"] for t in tools if t["state"] in ("missing", "broken") and t["needed_by_settings"] in ("required", "needed")]}}


def show(name, root=None, environ=None, deep=True, **kw):
    """The full record of one tool (every registry column) with its live state; None for an unknown name."""
    rows = load(root)
    row = find_row(name, rows)
    if row is None:
        return None
    environ = os.environ if environ is None else environ
    values = effective_settings(root, environ)
    live = status_row(row, values, environ, deep=deep, mode=runtime_mode(root, environ), **kw)
    record = dict(row)
    record["stages"] = [int(s) for s in split_list(row["stages"]) if s.isdigit()]
    record["executables"] = split_list(row["executables"])
    record["settings"] = settings_in(row)
    record["status"] = live
    return record


def needs(root=None, environ=None, overrides=None, **kw):
    """Only the tools the current settings use: required, needed by an enabled setting, or used when present (on-demand helpers are left out)."""
    document = status(root, environ, overrides, **kw)
    document["tools"] = [t for t in document["tools"] if t["needed_by_settings"] in ("required", "needed", "when_present")]
    document["summary"]["total"] = len(document["tools"])
    return document


# Tools and databases scripts/00_setup.sh already checks and reports itself ([ok]/[MISS] lines): advice() leaves them out so `plasbench check` does not say everything twice.
COVERED_BY_CHECK = frozenset(("ncbi_datasets", "sra_tools", "unzip", "fastp", "spades", "unicycler", "minimap2", "mash", "samtools", "deadends", "abricate", "amrfinder", "isescan",
                              "barrnap", "mob_typer", "bakta", "prokka", "multiqc", "quast", "python3", "db_mobsuite", "db_platon", "db_genomad", "db_plasme", "db_plassembler",
                              "db_bakta", "db_amrfinder", "db_abricate"))


def advice(root=None, environ=None, overrides=None, everything=False, **kw):
    """Lines for `plasbench check`: missing optional tools or databases that the current settings would use and that the setup check does not already report.
    Never an error; [] when all is well. everything=True also lists the ones the setup check covers."""
    document = status(root, environ, overrides, **kw)
    rows = {r["id"]: r for r in load(root)}
    lines = []
    for tool in document["tools"]:
        row = rows[tool["id"]]
        if tool["state"] not in ("missing", "broken") or row["requirement"] == "required" or (tool["id"] in COVERED_BY_CHECK and not everything):
            continue
        if tool["needed_by_settings"] == "needed":
            lines.append(f"[support] {tool['name']} is {tool['state']} but your settings use it ({', '.join(settings_in(row))}). Without it: {row['when_absent']} Install: {row['install_how']}")
        elif row["id"] == "multiqc" and tool["needed_by_settings"] == "when_present":
            lines.append(f"[support] MultiQC is not installed (optional companion; the report's own QC panel does not need it). Install: {row['install_how']}")
    return lines


def manifest_record(root=None, environ=None, which=shutil.which, run=subprocess.run, timeout=5.0):
    """The compact record run_manifest.json keeps: for every support tool that this run's settings use, its state and version (databases are by path only; no tool probes)."""
    document = status(root, environ, which=which, run=run, timeout=timeout)
    record = {}
    for tool in document["tools"]:
        if tool["needed_by_settings"] in ("on_demand", "not_needed") and tool["state"] != "ok":
            continue
        record[tool["id"]] = {"name": tool["name"], "kind": tool["kind"], "state": tool["state"], "version": tool["version"], "used_by_settings": tool["needed_by_settings"],
                              "location": tool["location"]}
    return {"schema": SCHEMA, "runtime": document["runtime"], "tools": record}


# ------------------------------------------------------------------ rendering
def short_install(tool):
    how = tool["install_how"]
    return how if len(how) <= 60 else how[:57] + "..."


def render_table(document, header=True):
    rows = [("tool", "kind", "need", "stages", "state", "version", "install")]
    for t in document["tools"]:
        rows.append((t["id"], t["kind"], t["requirement"], ",".join(str(s) for s in t["stages"]), t["state"], (t["version"] or "-")[:22], short_install(t)))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    lines = ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(r)).rstrip() for r in rows]
    return "\n".join(lines if header else lines[1:])


def render_show(record):
    live = record["status"]
    lines = [f"{record['name']}  ({record['id']})", "", f"  kind:          {record['kind']}", f"  requirement:   {record['requirement']}   (default: {record['default_state']})",
             f"  stages:        {', '.join(str(s) for s in record['stages'])}", f"  settings:      {', '.join(record['settings']) or '(none)'}   needed_when: {record['needed_when']}",
             f"  what it does:  {record['role']}", f"  output:        {record['output']}", f"  if absent:     {record['when_absent']}",
             f"  install:       {record['install_how']}   [{record['install_mode']}{', ' + record['pinned'] if record['pinned'] else ''}]",
             f"  verify:        {record['verify_command'] or '(none)'}"]
    if record["notes"]:
        lines.append(f"  notes:         {record['notes']}")
    lines += ["", f"  on this computer: {live['state']}" + (f", version {live['version']}" if live["version"] else "") + (f", {live['location']}" if live["location"] else "")]
    if live["found_path"]:
        lines.append(f"  path:          {live['found_path']}")
    if live["detail"]:
        lines.append(f"  detail:        {live['detail']}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", nargs="?", default="status", choices=("list", "status", "show", "needs", "advice"))
    parser.add_argument("name", nargs="?", help="show: the tool id, executable or display name")
    parser.add_argument("--json", action="store_true", help="machine-readable output (schema %s)" % SCHEMA)
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--stage", type=int, help="only tools used by this stage number")
    parser.add_argument("--missing", action="store_true", help="status: only tools that are missing or broken")
    parser.add_argument("--deep", action="store_true", help="status: also ask abricate/AMRFinderPlus about their databases (runs their light query)")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="needs/status: pretend this setting has this value")
    parser.add_argument("--profile", help="needs: apply a run profile (fast, standard, thorough)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="seconds each version query may take")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    overrides = {}
    for item in args.set:
        key, sep, value = item.partition("=")
        if not sep or not key.strip():
            print(f"ERROR: --set needs KEY=VALUE, not {item!r}", file=sys.stderr)
            return 2
        overrides[key.strip()] = value
    try:
        if args.profile:
            import run_profiles
            for key, value in run_profiles.settings_for(args.profile).items():
                overrides.setdefault(key, value)
        rows = load(args.root)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if args.action == "show":
        if not args.name:
            print("ERROR: show needs a tool name (plasbench support-tools list shows them)", file=sys.stderr)
            return 2
        record = show(args.name, args.root)
        if record is None:
            import difflib
            near = difflib.get_close_matches(args.name.lower(), [r["id"] for r in rows], n=3, cutoff=0.5)
            print(f"ERROR: no support tool named {args.name!r}." + (f" Did you mean: {', '.join(near)}?" if near else " `plasbench support-tools list` shows every one."), file=sys.stderr)
            return 2
        print(json.dumps(record, indent=2) if args.json else render_show(record))
        return 0
    common = dict(root=args.root, overrides=overrides, kind=args.kind, stage=args.stage)
    if args.action == "list":
        document = {"schema": SCHEMA, "tools": [{**{k: r[k] for k in COLUMNS}, "stages": [int(s) for s in split_list(r["stages"]) if s.isdigit()],
                                                  "executables": split_list(r["executables"]), "settings": settings_in(r)} for r in rows
                                                 if (not args.kind or r["kind"] == args.kind) and (args.stage is None or str(args.stage) in split_list(r["stages"]))]}
        if args.json:
            print(json.dumps(document, indent=2))
        else:
            print("\n".join(f"{r['id']:<22} {r['kind']:<17} {r['requirement']:<11} stages {','.join(str(x) for x in r['stages']):<8} {r['install_how'] if len(r['install_how']) < 60 else r['install_how'][:57] + '...'}" for r in document["tools"]))
        return 0
    if args.action == "advice":
        notes = advice(args.root, overrides=overrides, everything=args.missing, timeout=min(args.timeout, 5.0))
        if notes:
            print("Support tools and companions (optional; nothing here stops a run):")
            for line in notes:
                print("  " + line)
        return 0
    document = (needs if args.action == "needs" else status)(**common, **({"missing_only": args.missing, "deep": args.deep, "timeout": args.timeout}))
    if args.json:
        print(json.dumps(document, indent=2))
        return 0
    print(render_table(document))
    summary = document["summary"]
    print(f"\n{summary['total']} tool(s): {summary['ok']} ok, {summary['missing']} missing, {summary['broken']} broken, {summary['unchecked']} unchecked, {summary['container']} in the container"
          f" (runtime: {document['runtime']}).")
    if summary["needed_but_missing"]:
        print("Missing but used by your settings: " + ", ".join(summary["needed_but_missing"]) + ". `plasbench support-tools show NAME` says how to install each.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
