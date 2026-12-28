"""`plasbench hpc ...`, `plasbench results show`, `plasbench logs|tail` and the headless-safe helpers the CLI uses on a cluster.

  hpc doctor [--compute] [--json]      what this node offers and what a run would need (exit 0, or 3 with a numbered fix list)
  hpc prestage --cohort X | --samples F  login-node stages 0 and 1 (+ tools, databases), then the exact compute-node command
  hpc script --scheduler slurm|pbs|sge|lsf|condor   write submit scripts (a job array of batches and a dependent consolidate job)
  results show [--study N | --results-dir D] [--tool-status] [--top N] [--tsv]   leaderboard as plain text, no browser
  logs | tail [--study N] [-n N] [--follow] [--events]   the run's console log or event stream
  status --exit-code | --all           scheduler-friendly status (see status_command)

Everything composes existing commands (`python -m plasbench ...` in a subprocess) and reads files; nothing here changes how a run works.
Batches (plasbench/batching.py, docs/BATCHES.md) and sheet filters belong to `plasbench run`; this module only writes them into commands.
Standard library only.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, roots

COMMANDS = ("hpc", "results", "logs", "tail")
SCHEDULERS = ("slurm", "pbs", "sge", "lsf", "condor")
PRESTAGED = ".prestaged.json"
MINUTES_PER_ISOLATE = 60        # planning figure for the default profile, one isolate in one slot; override with --time
MAX_HOURS = 168


# ---------------------------------------------------------------- helpers
def _py(root, name):
    """Import python/<name>.py of the checkout (those modules are scripts, not a package)."""
    import importlib
    path = str(Path(root) / "python")
    if path not in sys.path:
        sys.path.insert(0, path)
    return importlib.import_module(name)


def read_sheet(path):
    """[dict] rows of a sample sheet (comment and blank lines skipped); [] when unreadable."""
    try:
        with open(path, newline="", encoding="utf-8") as handle:
            lines = [ln for ln in handle if ln.strip() and not ln.lstrip().startswith("#")]
    except OSError:
        return []
    return [r for r in csv.DictReader(lines, delimiter="\t") if (r.get("sample_id") or "").strip()]


def sheet_path(root, cohort=None, samples=None):
    if samples:
        return Path(samples)
    if cohort:
        return Path(root) / "cohorts" / f"{cohort}.tsv"
    return Path(root) / "config" / "accessions.tsv"


def no_browser_reason(environ=None, platform=None, which=shutil.which):
    """Why a browser cannot be opened here ('' when it probably can): PLASBENCH_NO_BROWSER=1, or Linux with no display."""
    env = os.environ if environ is None else environ
    platform = platform or sys.platform
    if (env.get("PLASBENCH_NO_BROWSER") or "").strip().lower() in ("1", "true", "yes", "on"):
        return "PLASBENCH_NO_BROWSER=1 is set"
    if platform.startswith("linux") and not env.get("WSL_DISTRO_NAME") and not env.get("DISPLAY") and not env.get("WAYLAND_DISPLAY"):
        return "no display is available (DISPLAY and WAYLAND_DISPLAY are unset: a cluster node or an SSH session without X forwarding)"
    return ""


def _human(n):
    if n is None:
        return "unknown"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def _env_get(root, key, environ=None):
    from . import docker_runtime as dr
    return dr.setting(root, key, "", environ)


def effective_dirs(root, environ=None):
    """{'DATA_DIR','PLASBENCH_DB_DIR','WORKSPACE','TMP_DIR'} as config/config.sh would resolve them."""
    from . import docker_runtime as dr, studies
    env = dict(os.environ if environ is None else environ)
    paths = dr.effective_paths(root, None, env)
    out = {k: paths[k] for k in ("DATA_DIR", "PLASBENCH_DB_DIR", "TMP_DIR")}
    saved = os.environ.get("PLASBENCH_WORKSPACE")
    try:
        if env.get("PLASBENCH_WORKSPACE"):
            os.environ["PLASBENCH_WORKSPACE"] = env["PLASBENCH_WORKSPACE"]
        out["WORKSPACE"] = str(studies.workspace(root))
    finally:
        if saved is None:
            os.environ.pop("PLASBENCH_WORKSPACE", None)
        else:
            os.environ["PLASBENCH_WORKSPACE"] = saved
    return out


def required_inputs(data_dir, rows, local_env=None):
    """Files stage 1 with --local-inputs insists on for each row (scripts/01_download.sh): {sample: [missing paths]} for samples with something missing."""
    missing = {}
    for r in rows:
        sample = (r.get("sample_id") or "").strip()
        asm = (r.get("assembly_accession") or "").strip()
        sra = (r.get("sra_run") or "").strip()
        sdir = Path(data_dir) / sample
        need = []
        if asm and asm != "NA":
            need.append(sdir / "reference.fna")
            if not ((sdir / "sequence_report.jsonl").is_file() and (sdir / "sequence_report.jsonl").stat().st_size) and not (sdir / "truth.tsv").is_file():
                need.append(sdir / "sequence_report.jsonl")
        elif (r.get("truth_source") or "").strip() == "self_assembled_hybrid":
            if not (sdir / (os.environ.get("LONG_READS_FILE") or "long_reads.fastq.gz")).is_file() and not (sdir / "truth.tsv").is_file():
                need.append(sdir / "long_reads.fastq.gz")
        need += [sdir / f"{sra}_1.fastq.gz", sdir / f"{sra}_2.fastq.gz"]
        absent = [str(p) for p in need if not (p.is_file() and p.stat().st_size > 0)]
        if absent:
            missing[sample] = absent
    return missing


DB_RELS = (("Platon", "platon/db"), ("geNomad", "genomad"), ("PLASMe", "plasme"))


def database_status(root, dirs, environ=None):
    """[{'name','path','present'}]: the machine-wide store, unless only DATA_DIR/db has it (config.sh plasbench_db_path)."""
    out = []
    for name, rel in DB_RELS:
        store = Path(dirs["PLASBENCH_DB_DIR"]) / rel
        proj = Path(dirs["DATA_DIR"]) / "db" / rel
        path = proj if (proj.exists() and not store.exists()) else store
        try:
            present = (path.is_dir() and any(path.iterdir())) or (path.is_file() and path.stat().st_size > 0)
        except OSError:
            present = False
        out.append({"name": name, "path": str(path), "present": bool(present)})
    return out


# ---------------------------------------------------------------- doctor
def doctor_checks(root, *, compute=False, cohort=None, samples=None, data_dir=None, conda_env="plasbench", skip_dbs=False, environ=None, net=None, which=shutil.which):
    """The list of checks as dicts {id, title, status ok|warn|fail|info, detail, fix}. `net` replaces the network probe (tests)."""
    he = _py(root, "hpc_env")
    env = dict(os.environ if environ is None else environ)
    checks = []

    def add(cid, title, status, detail="", fix=""):
        checks.append({"id": cid, "title": title, "status": status, "detail": detail, "fix": fix})

    sched = he.scheduler(env, which)
    where = f"inside {sched['name']} job {sched['job_id']}" + (f"_{sched['array_task']}" if sched["array_task"] else "") if sched["in_job"] else \
        ("login/interactive session" + (f" ({sched['name']} commands found)" if sched["name"] != "none" else ", no scheduler found"))
    add("scheduler", "Scheduler", "info", where)
    if compute and not sched["in_job"]:
        add("compute_context", "Running on a compute node", "warn", "--compute was given but this is not a scheduler job, so the allocation below is the login node's",
            "run it inside the job: srun --pty bash (or qsub -I) and repeat, or put `plasbench hpc doctor --compute` in the job script")
    alloc = he.allocation(env)
    add("allocation", "CPUs and memory this job may use", "info", alloc["source"] + (f"; about {alloc['mem_available_mb']} MB free now" if alloc["mem_available_mb"] else ""))
    sc = he.scratch(env)
    if not sc["path"]:
        add("scratch", "Node-local scratch", "fail", "no writable TMPDIR / SLURM_TMPDIR / /tmp", "set TMPDIR to a writable folder (export TMPDIR=$SLURM_TMPDIR)")
    else:
        free = next((c["free_bytes"] for c in sc["candidates"] if c["path"] == sc["path"]), None)
        low = free is not None and free < 10 * 2 ** 30
        add("scratch", "Node-local scratch", "warn" if (low or sc["note"]) else "ok",
            f"{sc['path']} (from {sc['source']}), {_human(free)} free" + (f"; {sc['note']}" if sc["note"] else ""),
            "assemblies write tens of thousands of small files: point WORK_DIR at node-local disk, e.g. export WORK_DIR=${SLURM_TMPDIR:-$TMPDIR}" if (low or sc["note"]) else "")
    home = he.describe_path(os.path.expanduser("~"))
    q = he.quota_hints()
    low_home = home["free_bytes"] is not None and home["free_bytes"] < 5 * 2 ** 30
    add("home", "Home folder", "warn" if low_home else "info", f"{home['path']} on {home['fstype'] or '?'}, {_human(home['free_bytes'])} free" + ("; quota: " + "; ".join(q[:3]) if q else ""),
        "home quotas are small: keep data, databases and studies on project/scratch storage (DATA_DIR, PLASBENCH_DB_DIR, PLASBENCH_WORKSPACE)" if low_home else "")
    dirs = effective_dirs(root, env)
    if data_dir:
        dirs["DATA_DIR"] = str(data_dir)
    for key in ("DATA_DIR", "PLASBENCH_DB_DIR", "WORKSPACE"):
        d = he.describe_path(dirs[key])
        under_home = os.path.realpath(dirs[key]).startswith(os.path.realpath(os.path.expanduser("~")) + os.sep)
        st = "ok" if d["writable"] else "fail"
        detail = f"{dirs[key]} on {d['fstype'] or '?'} ({d['class']}), {_human(d['free_bytes'])} free, " + ("writable" if d["writable"] else "NOT writable")
        fix = ""
        if not d["writable"]:
            fix = f"choose a writable folder: export {'PLASBENCH_DATA_DIR' if key == 'DATA_DIR' else 'PLASBENCH_DB_DIR' if key == 'PLASBENCH_DB_DIR' else 'PLASBENCH_WORKSPACE'}=/path/on/project/storage"
        elif under_home and key != "WORKSPACE":
            st, fix = "warn", f"{key} is under your home folder, which has a small quota; move it to project storage"
        add(key.lower(), key, st, detail, fix)
    # network
    if net is None:
        from . import netcheck
        net = netcheck.check(["ncbi_datasets", "sra", "ena", "conda", "ghcr"], timeout=3)
    online = bool(net.get("online"))
    if compute:
        add("network", "Network (compute node)", "info", ("online" if online else "no internet (expected on a compute node)") + f" [{net.get('state')}]")
    else:
        add("network", "Network", "ok" if online else "fail", f"state: {net.get('state')}",
            "" if online else "stage 1, tool installs and database downloads need the internet: run `plasbench hpc prestage` from a node that has it (usually the login node)")
    offline_flag = (env.get("PLASBENCH_OFFLINE") or "0") not in ("", "0")
    if compute and not offline_flag:
        add("offline", "PLASBENCH_OFFLINE", "warn", "not set", "export PLASBENCH_OFFLINE=1 so no step waits on network probes")
    elif not compute and offline_flag:
        add("offline", "PLASBENCH_OFFLINE", "warn", "set: all online checks are off", "unset PLASBENCH_OFFLINE on the login node before prestaging")
    else:
        add("offline", "PLASBENCH_OFFLINE", "info", "set" if offline_flag else "not set")
    keep = (env.get("KEEP_AWAKE") or _env_get(root, "KEEP_AWAKE", env) or "1")
    if (compute or sched["in_job"]) and keep != "0":
        add("keep_awake", "KEEP_AWAKE", "warn", "1 (default): the run asks the OS not to sleep", "export KEEP_AWAKE=0 in job scripts (a compute node never sleeps)")
    else:
        add("keep_awake", "KEEP_AWAKE", "info", keep)
    # conda and containers
    conda = env.get("CONDA_EXE") or which("conda") or which("mamba") or which("micromamba")
    env_ok = False
    if conda:
        base = Path(conda).resolve().parent.parent
        env_ok = (base / "envs" / conda_env).is_dir() or env.get("CONDA_DEFAULT_ENV") == conda_env or (env.get("CONDA_PREFIX", "").endswith(conda_env))
    add("conda", "conda / mamba", "ok" if conda else "warn", conda or "not found", "" if conda else "install without root: bash install.sh (or `plasbench install-conda`), or `module load` a conda module; or use a container (docs/HPC.md)")
    if conda:
        add("conda_env", f"conda environment '{conda_env}'", "ok" if env_ok else "warn", "present" if env_ok else "not found", "" if env_ok else f"create it: bash install.sh (docs/HPC.md, section 1)")
    from . import apptainer_runtime as ar
    ap = ar.detect(which)
    dk = which("docker")
    add("containers", "Container runtimes", "info", f"apptainer/singularity: {ap['exe'] or 'no'}" + (f" {ap['version']}" if ap["version"] else "") + f"; docker: {dk or 'no'}")
    # databases
    dbs = database_status(root, dirs, env)
    if not skip_dbs:
        for d in dbs:
            miss = not d["present"]
            add("db_" + d["name"].lower(), f"{d['name']} database", ("fail" if compute else "warn") if miss else "ok", d["path"] + ("" if not miss else " (missing)"),
                "on the login node: plasbench hpc prestage --dbs ... (or plasbench check --yes); skip with --no-dbs if you disable that tool" if miss else "")
    # inputs a run would need
    sheet = sheet_path(root, cohort, samples)
    rows = read_sheet(sheet) if (cohort or samples) else []
    if cohort or samples:
        if not rows:
            add("inputs", "Sample sheet", "fail", f"{sheet} has no samples or cannot be read", "check --cohort / --samples")
        else:
            miss = required_inputs(dirs["DATA_DIR"], rows)
            if miss:
                first = next(iter(miss.items()))
                add("inputs", "Inputs staged for --local-inputs", "fail" if compute else "warn", f"{len(miss)} of {len(rows)} samples lack files, e.g. {first[0]}: {first[1][0]}",
                    "on the login node: plasbench hpc prestage " + (f"--cohort {cohort}" if cohort else f"--samples {samples}") + (f" --data-dir {dirs['DATA_DIR']}" if data_dir else ""))
            else:
                add("inputs", "Inputs staged for --local-inputs", "ok", f"all {len(rows)} samples have reference/reads under {dirs['DATA_DIR']}: stage 1 will not use the network")
    elif compute:
        add("inputs", "Inputs staged for --local-inputs", "info", "give --cohort or --samples to verify that every input is present locally")
    marker = Path(dirs["DATA_DIR"]) / PRESTAGED
    if marker.is_file():
        try:
            m = json.loads(marker.read_text(encoding="utf-8"))
            add("prestaged", "Prestage record", "info", f"{marker}: {len(m.get('accessions', []))} accessions, {_human(m.get('bytes'))}, {m.get('time')} on {m.get('host')}")
        except (OSError, ValueError):
            add("prestaged", "Prestage record", "warn", f"{marker} is unreadable", "run plasbench hpc prestage again")
    # locks
    rl = _py(root, "run_lock_host")
    me = socket.gethostname()
    stale_after = rl.stale_seconds(env)
    ws = Path(dirs["WORKSPACE"])
    results_dirs = [d / "results" for d in sorted(ws.iterdir()) if d.is_dir()] if ws.is_dir() else []
    results_dirs += sorted(ws.glob("*/batches/b*/results")) if ws.is_dir() else []
    problems = []
    for lk in (sorted(ws.glob("*/batches/b*/.lock")) if ws.is_dir() else []):
        try:
            owner = json.loads(lk.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            owner = {}
        if owner.get("host") != me:
            problems.append(f"{lk}: batch lock held by {owner.get('host', 'unknown host')} (pid {owner.get('pid')}): delete it if that job is gone")
        elif not rl.pid_alive(owner.get("pid")):
            problems.append(f"{lk}: stale batch lock (taken over on the next run)")
    for rd in results_dirs:
        lock, age = rl.read(str(rd))
        if lock is None:
            continue
        v = rl.decide(lock, age, me, stale_after=stale_after)
        if not v["same_host"] and v["state"] in ("live", "unknown"):
            problems.append(f"{rd}: held by {v['host']} ({v['state']}): {v['reason']}")
        elif v["state"] == "stale":
            problems.append(f"{rd}: stale lock ({v['reason']})")
    add("locks", "Run locks", "warn" if problems else "ok", "; ".join(problems[:5]) if problems else "no lock problems found in the workspace",
        "a lock on another node decided by heartbeat only: wait for that job, or `rm <results>/.run.lock*` once it is gone (see docs/HPC.md)" if problems else "")
    return checks


def render_doctor(checks, compute=False):
    mark = {"ok": "ok  ", "warn": "WARN", "fail": "FAIL", "info": "info"}
    lines = ["plasbench hpc doctor" + (" --compute" if compute else "")]
    for c in checks:
        lines.append(f"  [{mark[c['status']]}] {c['title']}: {c['detail']}")
    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] == "warn" and c["fix"]]
    if fails:
        lines.append("")
        lines.append("Fix these first:")
        for i, c in enumerate(fails, 1):
            lines.append(f"  {i}. {c['title']}: {c['fix']}")
    if warns:
        lines.append("")
        lines.append("Advice:")
        for c in warns:
            lines.append(f"  - {c['title']}: {c['fix']}")
    lines.append("")
    lines.append("Result: " + ("problems found (exit 3)" if fails else "ready"))
    return "\n".join(lines)


def doctor_command(args, root, **kw):
    checks = doctor_checks(root, compute=args.compute, cohort=args.cohort, samples=args.samples, data_dir=args.data_dir, conda_env=args.conda_env, skip_dbs=args.no_dbs, **kw)
    failed = any(c["status"] == "fail" for c in checks)
    if args.json:
        print(json.dumps({"compute": args.compute, "ok": not failed, "checks": checks,
                          "fixes": [c["fix"] for c in checks if c["status"] == "fail"]}, indent=2))
    else:
        print(render_doctor(checks, args.compute))
    return 3 if failed else 0


# ---------------------------------------------------------------- prestage
def _plasbench(root):
    return [sys.executable, "-m", "plasbench", "--project-root", str(root)]


def tool_profiles(root):
    """{tool: install profile} from config/tool_installers.tsv (the registry `install-tools` and the run both read)."""
    roots.ensure_python_on_path(root)
    import plasbench_common
    rows = plasbench_common.read_tsv_rows(Path(root) / "config" / "tool_installers.tsv", missing=list)
    return {r["tool"]: r["profile"] for r in rows}


def enabled_tools(args, root):
    """The tools named by --enable, checked against the registry ([] when none); raises ValueError naming the unknown ones."""
    names = [t.lower() for t in (getattr(args, "enable", None) or [])]
    known = tool_profiles(root)
    bad = [t for t in names if known and t not in known]
    if bad:
        raise ValueError(f"unknown tool(s): {', '.join(bad)}. Known: {', '.join(sorted(known))}")
    return names


def _passthrough(args, root=None):
    """The extra `plasbench run` flags, with `--batch-size N` (given as its own option or after `--`) made to cover EVERY batch: bare `--batch-size` runs only the next batch."""
    extra = [a for a in (args.run_args or []) if a != "--"]
    size = getattr(args, "batch_size", None)
    if size and "--batch-size" not in extra:
        extra += ["--batch-size", str(size)]
    if "--batch-size" in extra and not {"--batch", "--batches", "--all-batches"} & set(extra):
        extra.append("--all-batches")
    for tool in (getattr(args, "enable", None) or []):      # a tool that is installed is not yet switched on: the run needs its RUN_ setting
        setting = f"RUN_{tool.upper()}=1"
        if setting not in extra:
            extra += ["--set", setting]
    return extra


def compute_command(args, data_dir):
    sel = f"--cohort {shlex.quote(args.cohort)}" if args.cohort else (f"--samples {shlex.quote(str(args.samples))}" if args.samples else "")
    extra = "".join(" " + shlex.quote(a) for a in _passthrough(args))
    study = f" --study {shlex.quote(args.study)}" if args.study else ""
    return (f"PLASBENCH_OFFLINE=1 KEEP_AWAKE=0 plasbench run --local-inputs {sel} --data-dir {shlex.quote(str(data_dir))}{study} --no-report-prompt{extra}").replace("  ", " ")


def prestage_plan(args, root, environ=None):
    """[argv] to run, in order."""
    base = _plasbench(root)
    steps = []
    if args.dbs:
        steps.append(base + ["check", "--yes"])
    profiles = list(args.tools or [])
    known = tool_profiles(root)
    for tool in getattr(args, "enable", None) or []:
        if known.get(tool.lower()) and known[tool.lower()] not in profiles and "all" not in profiles:
            profiles.append(known[tool.lower()])
    for profile in profiles:
        steps.append(base + ["install-tools", profile, "--yes"])
    run = base + ["run", "0", "1"]
    if args.cohort:
        run += ["--cohort", args.cohort]
    elif args.samples:
        run += ["--samples", str(args.samples)]
    if args.data_dir:
        run += ["--data-dir", str(args.data_dir)]
    if args.study:
        run += ["--study", args.study]
    extra = _passthrough(args)
    if "--batch-size" in extra and "--no-consolidate" not in extra:
        extra.append("--no-consolidate")     # stages 0-1 only download: the union of results is built by the compute-node run, which scores them
    run += ["--no-report-prompt"] + extra
    steps.append(run)
    return steps


def write_prestaged(root, args, data_dir, dirs, runner_host=None):
    rows = read_sheet(sheet_path(root, args.cohort, args.samples))
    if [a for a in _passthrough(args) if a not in ("--batch-size", "--all-batches", "--no-consolidate", "--set") and not a.isdigit() and not a.startswith("RUN_")]:      # filtered selection: record the isolates that have a data folder
        rows = [r for r in rows if (Path(data_dir) / r["sample_id"]).is_dir()]
    total = 0
    for r in rows:
        for dp, _dn, fn in os.walk(Path(data_dir) / r["sample_id"]):
            for f in fn:
                try:
                    total += os.path.getsize(os.path.join(dp, f))
                except OSError:
                    pass
    record = {"plasbench": __version__, "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "host": runner_host or socket.gethostname(),
              "selection": {"cohort": args.cohort, "samples": str(args.samples) if args.samples else None},
              "accessions": [{"sample": r["sample_id"], "assembly_accession": r.get("assembly_accession", ""), "sra_run": r.get("sra_run", "")} for r in rows],
              "bytes": total,
              "databases": [dict(d, mtime=(os.path.getmtime(d["path"]) if d["present"] else None)) for d in database_status(root, dirs)]}
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    out = Path(data_dir) / PRESTAGED
    out.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return out, record


def prestage_command(args, root, runner=None, environ=None):
    if not (args.cohort or args.samples):
        print("[plasbench] ERROR: give --cohort NAME or --samples FILE.", file=sys.stderr)
        return 2
    try:
        enabled_tools(args, root)
    except ValueError as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    plan = prestage_plan(args, root, environ)
    dirs = effective_dirs(root, environ)
    data_dir = args.data_dir or dirs["DATA_DIR"]
    print("[plasbench] hpc prestage: run this on a node WITH internet (normally the login node). Steps:")
    for i, argv in enumerate(plan, 1):
        print(f"  {i}. {' '.join(shlex.quote(a) for a in argv)}")
    if args.dry_run:
        print("[plasbench] --dry-run: nothing was run or written.")
        print("[plasbench] Afterwards, on the compute node:\n  " + compute_command(args, data_dir))
        return 0
    run = runner or (lambda argv: subprocess.run(argv, check=False).returncode)
    for argv in plan:
        code = run(argv)
        if code != 0:
            print(f"[plasbench] ERROR: step failed (exit {code}); fix it and run the same command again (finished work is kept).", file=sys.stderr)
            return code
    out, rec = write_prestaged(root, args, data_dir, dirs)
    print(f"[plasbench] Prestaged {len(rec['accessions'])} sample(s), {_human(rec['bytes'])}; record: {out}")
    print("[plasbench] Check the compute side:  plasbench hpc doctor --compute " + (f"--cohort {args.cohort}" if args.cohort else f"--samples {args.samples}"))
    print("[plasbench] On the compute node run:\n  " + compute_command(args, data_dir))
    print("[plasbench] Or generate a job:  plasbench hpc script --scheduler slurm " + (f"--cohort {args.cohort}" if args.cohort else f"--samples {args.samples}") + " --batch-size 50")
    return 0


# ---------------------------------------------------------------- script generation
def parse_time(text):
    """'D-HH:MM:SS', 'HH:MM:SS', 'MM:SS' or minutes -> seconds."""
    t = str(text).strip()
    days = 0
    if "-" in t:
        d, t = t.split("-", 1)
        days = int(d)
    parts = [int(p) for p in t.split(":")]
    if len(parts) == 1:
        secs = parts[0] * 60 if days == 0 else parts[0] * 3600
    elif len(parts) == 2:
        secs = parts[0] * 60 + parts[1] if days == 0 else parts[0] * 3600 + parts[1] * 60
    else:
        secs = parts[0] * 3600 + parts[1] * 60 + parts[2]
    return days * 86400 + secs


def fmt_time(seconds, scheduler):
    seconds = int(seconds)
    if scheduler == "lsf":      # bsub -W takes [hours:]minutes
        minutes = -(-seconds // 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    if scheduler == "slurm" and seconds >= 86400:
        d, r = divmod(seconds, 86400)
        return f"{d}-{r // 3600:02d}:{r % 3600 // 60:02d}:{r % 60:02d}"
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def _gb(text):
    """'131072000kb', '188.8G', '1.5T', '64000' (MB, as sinfo prints) -> GB, or 0."""
    m = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([kKmMgGtT]?)[bB]?\+?\s*$", str(text or ""))
    if not m:
        return 0.0
    return float(m.group(1)) * {"k": 1 / 1024 ** 2, "m": 1 / 1024, "": 1 / 1024, "g": 1.0, "t": 1024.0}[m.group(2).lower()]


def node_size(scheduler, partition=None, runner=None, which=shutil.which):
    """(cpus, memory GB, how it was found) of the SMALLEST node the job could land on, as the scheduler reports it, or None when it cannot be asked. The script is written
    on a login node, whose own size says nothing about the compute nodes, so only the scheduler's answer is used."""
    command = {"slurm": ["sinfo", "-h", "-N", "-o", "%c %m"] + (["-p", partition] if partition else []), "pbs": ["pbsnodes", "-a"], "sge": ["qhost"],
               "lsf": ["lshosts", "-w"], "condor": ["condor_status", "-af", "TotalCpus", "TotalMemory"]}.get(scheduler)
    if not command or not which(command[0]):
        return None
    run = runner or (lambda argv: subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=60))
    try:
        done = run(command)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    nodes = []
    if scheduler == "slurm":
        for line in done.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].rstrip("+").isdigit():
                nodes.append((int(parts[0].rstrip("+")), _gb(parts[1])))
    elif scheduler == "pbs":
        for block in re.split(r"\n\s*\n", done.stdout):
            c = re.search(r"resources_available\.ncpus\s*=\s*(\d+)", block)
            m = re.search(r"resources_available\.mem\s*=\s*(\S+)", block)
            if c and m:
                nodes.append((int(c.group(1)), _gb(m.group(1))))
    elif scheduler == "condor":       # one machine per line: TotalCpus TotalMemory(MB)
        for line in done.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                nodes.append((int(parts[0]), _gb(parts[1])))
    elif scheduler == "lsf":          # lshosts -w: HOST_NAME type model cpuf ncpus maxmem maxswp server RESOURCES
        header = None
        for line in done.stdout.splitlines():
            parts = line.split()
            if parts[:1] == ["HOST_NAME"]:
                header = parts
            elif header and len(parts) >= len(header) and "ncpus" in header and "maxmem" in header:
                cpu = parts[header.index("ncpus")]
                if cpu.isdigit():
                    nodes.append((int(cpu), _gb(parts[header.index("maxmem")])))
    else:
        header = None
        for line in done.stdout.splitlines():
            parts = line.split()
            if parts[:1] == ["HOSTNAME"]:
                header = parts
            elif header and len(parts) >= len(header) and parts[0] != "global" and "NCPU" in header and "MEMTOT" in header:
                cpu = parts[header.index("NCPU")]
                if cpu.isdigit():
                    nodes.append((int(cpu), _gb(parts[header.index("MEMTOT")])))
    nodes = [(c, m) for c, m in nodes if c >= 1 and m >= 1]
    if not nodes:
        return None
    cpus, mem = min(c for c, _m in nodes), min(m for _c, m in nodes)
    where = f"partition {partition}" if partition and scheduler == "slurm" else "the cluster"
    return cpus, int(mem), f"{command[0]}: the smallest node of {where} has {cpus} CPUs and {int(mem)} GB"


def derive_resources(root, rows_per_task, cpus=None, mem_gb=None, time_text=None, environ=None, node=None):
    """cpus, mem_gb, seconds and a text saying how each was derived (python/parallel_plan.py assembly slot rule)."""
    pp = _py(root, "parallel_plan")
    env = os.environ if environ is None else environ
    try:
        slot = float(env.get("ASSEMBLY_SLOT_GB") or 8)
    except ValueError:
        slot = 8.0
    why = []
    cpus_given = cpus
    min_threads = pp.STAGES[3][0]
    if cpus_given:
        cpus = int(cpus)
        why.append(f"cpus {cpus}: given")
    elif node:
        cpus = max(1, min(node[0], max(1, rows_per_task) * min_threads))      # a whole node, but no more than the isolates of one task can use
        why.append(f"cpus {cpus}: from the scheduler ({node[2]}); --cpus overrides")
    else:
        cpus = 8
        why.append("cpus 8: default (the scheduler could not be asked for the node size) = two assemblies at the planner's 4-thread minimum; set --cpus to your node's size")
    slots = max(1, min(rows_per_task, cpus // min_threads))
    per_gb = math.ceil(slot * 1.15 + 0.5)
    if mem_gb is None and node and math.ceil(slots * per_gb / 0.85) > int(node[1] * 0.95):
        mem_gb = max(2, int(node[1] * 0.95))
        slots = max(1, min(slots, int(mem_gb * 0.85 // per_gb)))
        why.append(f"mem {mem_gb} GB: 95% of the node's {node[1]} GB, which holds {slots} assembly slot(s) of {per_gb} GB")
    elif mem_gb is None:
        mem_gb = max(8, math.ceil(slots * per_gb / 0.85))
        why.append(f"mem {mem_gb} GB: {slots} parallel assembly slot(s) x {per_gb} GB (ASSEMBLY_SLOT_GB={slot:g} + 15% + 0.5 GB) inside 85% of the allocation")
    else:
        why.append(f"mem {mem_gb} GB: given")
        slots = max(1, min(slots, int(mem_gb * 0.85 // per_gb)))
    job_mem = max(2, int(mem_gb * 0.85 / slots))
    why.append(f"the run is told --parallel-samples {slots} --threads {max(1, cpus // slots)} --memory-gb {job_mem}: its own detection reads the whole node's memory")
    if time_text:
        secs = parse_time(time_text)
        why.append(f"time {time_text}: given")
    else:
        hours = math.ceil(rows_per_task / slots * MINUTES_PER_ISOLATE / 60 * 1.25 + 0.5)
        if hours > MAX_HOURS:
            why.append(f"time capped at {MAX_HOURS} h (estimate {hours} h): use a smaller --batch-size")
            hours = MAX_HOURS
        secs = hours * 3600
        why.append(f"time {hours} h: {rows_per_task} isolate(s) / {slots} slot(s) x {MINUTES_PER_ISOLATE} min planning figure x 1.25 + 30 min (stages 0-1 are prestaged, so no download time)")
    return cpus, int(mem_gb), secs, why, {"slots": slots, "threads": max(1, cpus // slots), "memory_gb": job_mem}


CONDA_BLOCK = '''# conda: batch jobs have no interactive shell setup, so load conda's shell functions first.
if command -v conda >/dev/null 2>&1; then
    source "$(conda info --base)/etc/profile.d/conda.sh"
else
    for _c in "$HOME/miniforge3" "$HOME/mambaforge" "$HOME/miniconda3" "$HOME/anaconda3" "$HOME/.local/miniforge3"; do
        [ -f "$_c/etc/profile.d/conda.sh" ] && { source "$_c/etc/profile.d/conda.sh"; break; }
    done
fi
conda activate {env} || { echo "ERROR: cannot activate conda environment {env} (run plasbench hpc doctor --compute)" >&2; exit 1; }'''


def _safe_words(text, what):
    words = (text or "").split()
    for w in words:
        if not re.fullmatch(r"[A-Za-z0-9_./+:@=-]+", w):
            raise ValueError(f"{what}: {w!r} contains characters that are not allowed")
    return words


def build_script(opts):
    """Pure generator. opts: dict with scheduler, root, name, cohort, samples, batch_size, mode(array|single), n_tasks, run_args, account, partition, time, cpus, mem_gb,
    modules, conda_env, scratch, requeue, workspace, data_dir, sge_pe, resources(tuple). -> {'main': text, 'consolidate': text, 'n_tasks': n}."""
    s = opts["scheduler"]
    root, name = str(opts["root"]), opts["name"]
    array = opts["mode"] == "array"
    n = opts["n_tasks"] if array else 1
    cpus, mem_gb, secs, why, per = opts["resources"]
    walltime = fmt_time(secs, s)
    q = shlex.quote
    sel = f"--cohort {q(opts['cohort'])}" if opts.get("cohort") else (f"--samples {q(str(opts['samples']))}" if opts.get("samples") else "")
    scratch_default = {"slurm": "${SLURM_TMPDIR:-${TMPDIR:-/tmp}}", "pbs": "${PBS_TMPDIR:-${TMPDIR:-/tmp}}", "sge": "${TMPDIR:-/tmp}", "lsf": "${TMPDIR:-/tmp}",
                       "condor": "${_CONDOR_SCRATCH_DIR:-${TMPDIR:-/tmp}}"}[s]
    scratch = opts.get("scratch") or scratch_default
    task_var = {"slurm": "SLURM_ARRAY_TASK_ID", "pbs": "${PBS_ARRAY_INDEX:-${PBS_ARRAYID:-1}}", "sge": "SGE_TASK_ID", "lsf": "LSB_JOBINDEX", "condor": "$1"}[s]
    restart_var = {"slurm": "SLURM_RESTART_COUNT", "pbs": "PBS_RESTART_COUNT", "sge": "RESTARTED", "lsf": "LSB_RESTART", "condor": "PB_RESTARTS"}[s]
    jid_var = {"slurm": "${SLURM_JOB_ID:-}", "pbs": "${PBS_JOBID:-}", "sge": "${JOB_ID:-}", "lsf": "${LSB_JOBID:-}",
               "condor": "$(awk '/^ClusterId/ {print $3}' \"${_CONDOR_JOB_AD:-/dev/null}\" 2>/dev/null)"}[s]
    restart_test = {"lsf": '[ "${LSB_RESTART:-N}" = "Y" ]',
                    "condor": '[ "${PB_RESTARTS:-0}" -gt 0 ] 2>/dev/null'}.get(s, f'[ "${{{restart_var}:-0}}" -gt 0 ] 2>/dev/null')
    mem_unit = (opts.get("lsf_mem_unit") or "MB").upper()
    if s == "lsf" and mem_unit not in ("KB", "MB", "GB"):
        raise ValueError("--lsf-mem-unit must be KB, MB or GB")
    if s == "condor" and (opts.get("partition") or opts.get("sge_pe")):
        raise ValueError("--partition has no meaning for HTCondor; use --account for an accounting group, or edit the .sub file for a requirement")
    mods = _safe_words(opts.get("modules"), "--modules")
    hdr = []

    def header(main=True, label=""):
        h = []
        jn = f"plasbench-{name}" + label
        res = (cpus, mem_gb, walltime) if main else (1, 4, "02:00:00")
        if s == "slurm":
            h += [f"#SBATCH --job-name={jn}", f"#SBATCH --cpus-per-task={res[0]}", f"#SBATCH --mem={res[1]}G", f"#SBATCH --time={res[2] if main else '02:00:00'}"]
            if main and array:
                h.append(f"#SBATCH --array=1-{n}")
            if main:
                h += ["#SBATCH --signal=B:TERM@120"] + (["#SBATCH --requeue"] if opts.get("requeue") else [])
            h.append("#SBATCH --output=%x-%A" + ("_%a" if main and array else "") + ".out")
            if opts.get("account"):
                h.append(f"#SBATCH --account={opts['account']}")
            if opts.get("partition"):
                h.append(f"#SBATCH --partition={opts['partition']}")
        elif s == "pbs":
            h += [f"#PBS -N {jn}", f"#PBS -l select=1:ncpus={res[0]}:mem={res[1]}gb", f"#PBS -l walltime={res[2]}", "#PBS -j oe"]
            if main and array:
                if n > 1:      # PBS refuses a one-element array; the script then runs batch 1
                    h.append(f"#PBS -J 1-{n}")
            if opts.get("account"):
                h.append(f"#PBS -A {opts['account']}")
            if opts.get("partition"):
                h.append(f"#PBS -q {opts['partition']}")
            if opts.get("requeue"):
                h.append("#PBS -r y")
        elif s == "lsf":
            mem = res[1] * {"KB": 1024 ** 2, "MB": 1024, "GB": 1}[mem_unit]
            h += [f"#BSUB -J {jn}" + (f"[1-{n}]" if main and array else ""), f"#BSUB -n {res[0]}", '#BSUB -R "span[hosts=1]"',
                  f"# memory below is in {mem_unit} (the --lsf-mem-unit setting). Whether rusage means per job or per core is a site setting (RESOURCE_RESERVE_PER_TASK).",
                  f'#BSUB -R "rusage[mem={mem}]"',
                  f"#BSUB -W {res[2]}", "#BSUB -o " + jn + ".%J" + (".%I" if main and array else "") + ".out"]
            if main:
                h += ["#BSUB -wa TERM", "#BSUB -wt 2"] + (["#BSUB -r"] if opts.get("requeue") else [])
            if opts.get("account"):
                h.append(f"#BSUB -P {opts['account']}")
            if opts.get("partition"):
                h.append(f"#BSUB -q {opts['partition']}")
        elif s == "condor":
            pass    # HTCondor takes its resources from the .sub file, written below
        else:
            pe = opts.get("sge_pe") or "smp"
            h += [f"#$ -N {jn}", f"#$ -pe {pe} {res[0]}", f"#$ -l h_vmem={max(1, math.ceil(res[1] / res[0]))}G", f"#$ -l h_rt={res[2]}", "#$ -j y", "#$ -notify"]
            if main and array:
                h.append(f"#$ -t 1-{n}")
            if opts.get("account"):
                h.append(f"#$ -A {opts['account']}")
            if opts.get("partition"):
                h.append(f"#$ -q {opts['partition']}")
        return h

    common = ["", "set -o pipefail", f'PLASBENCH_DIR={q(root)}', 'cd "$PLASBENCH_DIR" || exit 1']
    if mods:
        common += ["", "# environment modules (the `module` function is not defined in some batch shells)",
                   "type module >/dev/null 2>&1 || source /etc/profile.d/modules.sh 2>/dev/null || source /usr/share/lmod/lmod/init/bash 2>/dev/null || true"]
        common += [f"module load {m} || {{ echo 'ERROR: module load {m} failed' >&2; exit 1; }}" for m in mods]
    common += ["", CONDA_BLOCK.replace("{env}", q(opts.get("conda_env") or "plasbench")), ""]
    exports = ["# Compute nodes: no internet, no terminal, no sleep. No secrets belong in this file (NCBI_API_KEY is only needed on the login node).",
               "export PLASBENCH_OFFLINE=1 KEEP_AWAKE=0 PLASBENCH_COLOR=never NO_COLOR=1",
               f'export WORK_DIR="{scratch}"']
    if opts.get("workspace"):
        exports.append(f"export PLASBENCH_WORKSPACE={q(str(opts['workspace']))}")
    run_args = " ".join(q(a) for a in (opts.get("run_args") or []) if a != "--")
    data = f" --data-dir {q(str(opts['data_dir']))}" if opts.get("data_dir") else ""
    lines = ["#!/bin/bash"] + header(True) + [
        "#",
        f"# PlasBench {__version__}: generated by `plasbench hpc script`. Resources were derived, not guessed:",
    ] + [f"#   {w}" for w in why]
    if array:
        lines += [f"# Array of {n} task(s): {opts.get('rows_note', '')}",
                  "# Task K (1-based) runs batch K of the study's batch plan, in <study>/batches/bK with its own results, logs and lock (docs/BATCHES.md).",
                  "# The plan must exist before the tasks start (`plasbench batches plan`, the first submit command) so tasks do not race to create it."]
    lines += common + exports + [""]
    if array:
        lines += [('K="$1"' if s == "condor" else f"K=${{{task_var}}}" if s != "pbs" else f"K={task_var}"), f'STUDY="{name}"']
        if s == "condor":
            lines += ["# Starts of this job so far (the pool reruns an evicted job by itself): the job ad counts them.",
                      'PB_RESTARTS=$(( $(awk \'/^NumJobStarts/ {print $3}\' "${_CONDOR_JOB_AD:-/dev/null}" 2>/dev/null || echo 1) - 1 ))']
        batch = f" --batch-size {int(opts['batch_size'])} --batch \"$K\" --no-consolidate"
        lines += [f"BATCH_LOCK={q(str(opts['workspace_dir']))}/\"$STUDY\"/batches/\"$(printf 'b%04d' \"$K\")\"/.lock",
                  "# A requeued task owns its batch: the lock its killed predecessor left (possibly on another node) is removed.",
                  f'if {restart_test}; then rm -f "$BATCH_LOCK"; fi']
    else:
        lines += [f'STUDY="{name}"']
        batch = ""
    cmd = f'plasbench --project-root "$PLASBENCH_DIR" run --local-inputs {sel}{data} --study "$STUDY" --threads {per["threads"]} --parallel-samples {per["slots"]} --memory-gb {per["memory_gb"]} --no-report-prompt{batch}' + (f" {run_args}" if run_args else "")
    resubmit = {"slurm": 'scontrol requeue "$SLURM_JOB_ID"', "pbs": 'qrerun "$PBS_JOBID"', "sge": 'qresub "$JOB_ID"',
                "lsf": ('brequeue "${LSB_JOBID}[${LSB_JOBINDEX}]"' if array else 'brequeue "$LSB_JOBID"'), "condor": ""}[s] if opts.get("requeue") else ""
    lines += [
        'echo "[$(date +%F\\ %T)] host=$(hostname) job=' + jid_var + ' study=$STUDY"',
        "",
        "# Signal handling: the scheduler sends TERM shortly before the time limit (and on cancel). Forward it so the run stops cleanly; finished work is kept",
        "# and running the same job again continues where it stopped.",
        "child=",
        "on_term() {",
        '    echo "[$(date +%F\\ %T)] TERM received: stopping the run (it resumes on the next start)" >&2',
        '    [ -n "$child" ] && { kill -TERM -- "-$child" 2>/dev/null || kill -TERM "$child" 2>/dev/null; wait "$child"; }',
    ]
    if array:
        lines += ['    rm -f "$BATCH_LOCK"    # this task held it; the next start of the same task must not find it']
    if resubmit:
        lines += [f'    {resubmit} && echo "requeued" >&2']
    else:
        lines += ['    echo "To continue: resubmit this script (or add --requeue when generating it)." >&2']
    lines += ["    exit 143", "}", "trap on_term TERM USR1 USR2", "",
              "set -m    # the run gets its own process group, so TERM reaches the tools it started too", cmd + " &", "child=$!", 'wait "$child"', "code=$?", 'echo "[$(date +%F\\ %T)] plasbench exit code $code"', "exit $code", ""]
    main = "\n".join(lines)
    # consolidate job
    c = ["#!/bin/bash"] + header(False, "-consolidate") + ["#", "# Runs after every array task succeeded (afterok). Merges the batches of the study into one leaderboard and report.",
         "# If a task failed this job does not start: run the same command by hand for a report labelled PARTIAL."] + common + exports + [""]
    c += [f'plasbench --project-root "$PLASBENCH_DIR" batches consolidate --study {q(name)}{data} --no-report-prompt', 'exit $?', ""]
    files = {}
    if s == "condor":
        files = condor_files(opts, array, n, (cpus, mem_gb, secs))
    return {"main": main, "consolidate": "\n".join(c), "n_tasks": n, "files": files}


def condor_files(opts, array, n, res):
    """HTCondor wants a submit description (.sub) per job and, for a job that must wait for another, a DAGMan file. -> {Path: text} for the .sub files and the .dag.
    The script itself (opts['main_file'], opts['cons_file']) is the executable; the pool must share the project folder (no file transfer is written)."""
    cpus, mem_gb, secs = res
    main_file, cons_file = Path(opts["main_file"]), Path(opts["cons_file"])
    name = opts["name"]
    root = str(opts["root"])
    sub_main, sub_cons, dag = main_file.with_suffix(".sub"), cons_file.with_suffix(".sub"), main_file.with_suffix(".dag")

    def sub(exe, tag, cpu, mem_mb, run_secs, queue, arguments=""):
        out = ["# HTCondor submit description written by `plasbench hpc script`. It assumes the project and results folders are on a file system every execute node shares",
               "# (no file transfer is written). If your pool needs file transfer, a requirement, or another universe, edit this file.",
               "universe = vanilla", f"executable = {Path(exe).resolve().as_posix()}"]
        if arguments:
            out.append(f"arguments = {arguments}")
        out += [f"initialdir = {root}", f"request_cpus = {cpu}", f"request_memory = {mem_mb}",
                "# The next line is a site convention (seconds); remove it if your pool does not read it. A comment cannot follow a value in a submit file.",
                f"+MaxRuntime = {run_secs}",
                "getenv = True", "should_transfer_files = NO", "kill_sig = SIGTERM",
                f"output = plasbench-{name}{tag}.out", f"error = plasbench-{name}{tag}.err", f"log = plasbench-{name}.condor.log"]
        if opts.get("account"):
            out.append(f"accounting_group = {opts['account']}")
        out += [queue, ""]
        return "\n".join(out)

    files = {}
    if array:
        files[sub_main] = sub(main_file, "-$(batch)", cpus, mem_gb * 1024, secs, f"queue batch from seq 1 {n} |", "$(batch)")
        files[sub_cons] = sub(cons_file, "-consolidate", 1, 4096, 7200, "queue 1")
        files[dag] = "\n".join([f"# Run: condor_submit_dag {dag.name}", f"JOB {re.sub('[^A-Za-z0-9_]', '_', 'batches_' + name)} {sub_main.resolve().as_posix()}",
                                f"JOB consolidate {sub_cons.resolve().as_posix()}", f"PARENT {re.sub('[^A-Za-z0-9_]', '_', 'batches_' + name)} CHILD consolidate", ""])
    else:
        files[sub_main] = sub(main_file, "", cpus, mem_gb * 1024, secs, "queue 1")
    return files


def submit_commands(scheduler, main_file, cons_file, array, plan=None):
    m, c = shlex.quote(str(main_file)), shlex.quote(str(cons_file))
    if scheduler == "slurm":
        cmds = [f"jid=$(sbatch --parsable {m})", f'sbatch --dependency=afterok:"$jid" {c}']
    elif scheduler == "pbs":
        cmds = [f"jid=$(qsub {m})", f'qsub -W depend=afterok:"$jid" {c}']
    elif scheduler == "lsf":      # bsub reads the script from its standard input; done(jid) on an array waits for every element
        cmds = ["jid=$(bsub < " + m + " | sed -n 's/^Job <\\([0-9]*\\)>.*/\\1/p')", 'bsub -w "done($jid)" < ' + c]
    elif scheduler == "condor":
        sub, dag = shlex.quote(str(Path(main_file).with_suffix(".sub"))), shlex.quote(str(Path(main_file).with_suffix(".dag")))
        return ([plan] if (plan and array) else []) + ([f"condor_submit_dag {dag}"] if array else [f"condor_submit {sub}"])
    else:
        cmds = [f"jid=$(qsub -terse {m} | cut -d. -f1)", f'qsub -hold_jid "$jid" {c}']
    if not array:
        return cmds[:1]
    return ([plan] if plan else []) + cmds


def plan_argv(root, args, name):
    """`plasbench batches plan` with exactly the options the array tasks pass to `run`."""
    out = _plasbench(root) + ["batches", "plan"]
    if args.cohort:
        out += ["--cohort", args.cohort]
    elif args.samples:
        out += ["--samples", str(args.samples)]
    out += ["--batch-size", str(args.batch_size), "--study", name]
    if args.data_dir:
        out += ["--data-dir", str(args.data_dir)]
    return out + [a for a in (args.run_args or []) if a != "--"]


def read_plan(workspace_dir, name):
    try:
        return json.loads((Path(workspace_dir) / name / "batches" / "plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def script_command(args, root, runner=None, environ=None, planner=None):
    from . import studies
    if args.array and args.single:
        print("[plasbench] ERROR: --array and --single exclude each other.", file=sys.stderr)
        return 2
    for attr in ("cpus", "mem_gb", "batch_size", "n_tasks"):
        value = getattr(args, attr, None)
        if value is not None and value < 1:
            print(f"[plasbench] ERROR: --{attr.replace('_', '-')} must be at least 1, not {value}.", file=sys.stderr)
            return 2
    if args.out and not Path(args.out).parent.is_dir():
        print(f"[plasbench] ERROR: the folder for --out does not exist: {Path(args.out).parent}", file=sys.stderr)
        return 2
    for attr in ("samples", "data_dir", "workspace"):     # the job runs `cd $PLASBENCH_DIR`, so a relative path would point somewhere else
        value = getattr(args, attr, None)
        if value:
            setattr(args, attr, Path(value).expanduser().resolve().as_posix())
    mode = "single" if args.single else ("array" if (args.array or args.batch_size) else "single")
    if mode == "array" and not args.batch_size:
        print("[plasbench] ERROR: --array needs --batch-size N.", file=sys.stderr)
        return 2
    sheet = sheet_path(root, args.cohort, args.samples)
    rows = read_sheet(sheet)
    if not rows and not args.n_tasks:
        print(f"[plasbench] ERROR: {sheet} has no samples or cannot be read.", file=sys.stderr)
        return 2
    name = args.study or studies.default_name(cohort=args.cohort, samples=args.samples)
    run_args = [a for a in (args.run_args or []) if a != "--"]
    ws = Path(args.workspace) if args.workspace else Path(effective_dirs(root, environ)["WORKSPACE"])
    plan_cmd, note = None, ""
    n_tasks, per_task = 1, max(1, len(rows))
    if mode == "array":
        argv = plan_argv(root, args, name)
        plan = read_plan(ws, name)
        if plan is None and args.plan:
            plan_env = dict(os.environ if environ is None else environ, PLASBENCH_WORKSPACE=str(ws))
            run = planner or (lambda cmd, env: subprocess.run(cmd, env=env, check=False).returncode)
            code = run(argv, plan_env)
            if code != 0:
                print(f"[plasbench] ERROR: `batches plan` failed (exit {code}); no script was written.", file=sys.stderr)
                return code
            plan = read_plan(ws, name)
        if plan is not None:
            if plan.get("batch_size") != args.batch_size:
                print(f"[plasbench] ERROR: study {name} already has a plan with batch size {plan.get('batch_size')}, not {args.batch_size}. Use that size, another --study, "
                      "or re-plan with `plasbench batches plan ... --replan`.", file=sys.stderr)
                return 2
            n_tasks = int(plan["n_batches"])
            per_task = min(args.batch_size, int(plan["source"]["rows"]))
            note = f"from the batch plan of study {name}: {plan['source']['rows']} isolate(s) / batch size {args.batch_size}"
        else:
            n_tasks = args.n_tasks or math.ceil(len(rows) / args.batch_size)
            per_task = min(len(rows), args.batch_size) or args.batch_size
            note = f"{len(rows)} row(s) of {sheet.name} / batch size {args.batch_size}"
            if run_args:
                note += " (UNFILTERED sheet: run filters can make fewer batches; use --plan or --n-tasks)"
                print("[plasbench] note: the task count ignores the run flags after `--`; add --plan (writes the batch plan and counts exactly) or --n-tasks N.")
            plan_cmd = " ".join(shlex.quote(x) for x in ["plasbench"] + argv[3:])
            if args.workspace:
                plan_cmd = f"PLASBENCH_WORKSPACE={shlex.quote(str(ws))} " + plan_cmd
        if args.n_tasks:
            n_tasks, note = args.n_tasks, note + f"; task count set by --n-tasks {args.n_tasks}"
        if n_tasks < 1:
            print("[plasbench] ERROR: nothing to run.", file=sys.stderr)
            return 2
    main_file = Path(args.out or f"plasbench-{name}.{ {'slurm': 'sbatch', 'pbs': 'pbs', 'sge': 'sge', 'lsf': 'lsf', 'condor': 'condor.sh'}[args.scheduler] }")
    cons_file = main_file.with_name(main_file.stem + ".consolidate" + main_file.suffix)
    try:
        opts = dict(scheduler=args.scheduler, root=Path(root).resolve(), name=name, main_file=main_file, cons_file=cons_file, lsf_mem_unit=getattr(args, "lsf_mem_unit", None), cohort=args.cohort, samples=args.samples, batch_size=args.batch_size, mode=mode, n_tasks=n_tasks,
                    run_args=args.run_args, account=args.account, partition=args.partition, modules=args.modules, conda_env=args.conda_env, scratch=args.scratch,
                    requeue=args.requeue, workspace=args.workspace, workspace_dir=ws.resolve(), data_dir=args.data_dir, sge_pe=args.sge_pe, rows_note=note,
                    resources=derive_resources(root, per_task, args.cpus, args.mem_gb, args.time, environ,
                                               node=None if (args.cpus and args.mem_gb) else node_size(args.scheduler, args.partition)))
        out = build_script(opts)
    except ValueError as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    main_file = Path(args.out or f"plasbench-{name}.{ {'slurm': 'sbatch', 'pbs': 'pbs', 'sge': 'sge', 'lsf': 'lsf', 'condor': 'condor.sh'}[args.scheduler] }")
    cons_file = main_file.with_name(main_file.stem + ".consolidate" + main_file.suffix)
    main_file.write_bytes((out["main"]).encode("utf-8"))
    print(f"[plasbench] wrote {main_file} ({out['n_tasks']} task(s))")
    cmds = submit_commands(args.scheduler, main_file, cons_file, mode == "array", plan_cmd)
    if mode == "array":
        cons_file.write_bytes((out["consolidate"]).encode("utf-8"))
        print(f"[plasbench] wrote {cons_file} (runs after all tasks succeed)")
    for path, text in (out.get("files") or {}).items():
        Path(path).write_bytes(text.encode("utf-8"))
        print(f"[plasbench] wrote {path}")
    if args.scheduler == "condor":     # HTCondor runs the file itself
        for path in (main_file, cons_file):
            if Path(path).is_file():
                Path(path).chmod(0o755)
    print("[plasbench] Submit with:")
    for c in cmds:
        print("  " + c)
    if args.submit:
        script = "set -e\n" + "\n".join(cmds) + "\n"
        print("[plasbench] --submit: running the commands above")
        run = runner or (lambda text: subprocess.run(["bash", "-c", text], check=False).returncode)
        return run(script)
    print("[plasbench] Nothing was submitted (add --submit to submit).")
    return 0


# ---------------------------------------------------------------- results, logs, status
def resolve_results_dir(root, study=None, results_dir=None):
    from . import studies
    if results_dir:
        return Path(results_dir)
    if study:
        folder = studies.study_path(root, study)
        if not folder.is_dir():
            raise ValueError(f"there is no study named {study} (looked for {folder})")
        return folder / "results"
    listed = studies.list_studies(root)
    return (Path(listed[0]["path"]) / "results") if listed else (Path(root) / "results")


def _table(rows, cols):
    widths = [max(len(str(c)), *(len(str(r.get(c, ""))) for r in rows)) for c in cols] if rows else [len(c) for c in cols]
    out = ["  ".join(str(c).ljust(w) for c, w in zip(cols, widths)).rstrip()]
    out += ["  ".join(str(r.get(c, "")).ljust(w) for c, w in zip(cols, widths)).rstrip() for r in rows]
    return "\n".join(out)


def _tsv(path):
    try:
        with open(path, newline="", encoding="utf-8") as h:
            return list(csv.DictReader(h, delimiter="\t"))
    except OSError:
        return None


def results_show(root, args, out=print):
    rd = resolve_results_dir(root, args.study, args.results_dir)
    board = _tsv(rd / "benchmark.leaderboard.tsv")
    if board is None:
        out(f"[plasbench] no leaderboard in {rd} (benchmark.leaderboard.tsv): the run has not reached stage 6. Try: plasbench status --results-dir {rd}")
        return 1
    cols = [c for c in ("rank", "analysis_track", "task", "tool", "n_completed", "n_failed", "ranking_metric", "ranking_score", "mean_f1") if board and c in board[0]]
    groups = {}
    for r in board:
        groups.setdefault((r.get("analysis_track", ""), r.get("task", "")), []).append(r)
    shown = [r for g in groups.values() for r in sorted(g, key=lambda x: int(x.get("rank") or 10 ** 6))[:args.top]]
    if args.tsv:
        out("\t".join(cols))
        for r in shown:
            out("\t".join(str(r.get(c, "")) for c in cols))
    else:
        out(f"Results: {rd}")
        out(f"Leaderboard (top {args.top} per track and task):")
        out(_table(shown, cols))
    report = rd / "benchmark.report.html"
    if not args.tsv:
        out(f"HTML report: {report}" + ("" if report.is_file() else " (not written)") + (f"   fetch: scp HOST:{report} ." if report.is_file() else ""))
    status = _tsv(rd / "tool_status.tsv") or []
    bad = [r for r in status if r.get("status") not in ("completed", "skipped")]
    if args.tool_status or bad:
        tools = {}
        for r in status:
            tools.setdefault(r.get("tool", ""), {}).setdefault(r.get("status", ""), 0)
            tools[r.get("tool", "")][r.get("status", "")] += 1
        out("" if not args.tsv else "")
        out("Tool status (runs per status):" if not args.tsv else "tool\tstatus\truns")
        for t, c in sorted(tools.items()):
            if args.tsv:
                for s_, n_ in sorted(c.items()):
                    out(f"{t}\t{s_}\t{n_}")
            else:
                out(f"  {t}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
        for r in bad[:20]:
            out(f"  FAILED {r.get('tool')} on {r.get('sample')}: {r.get('status')} {r.get('reason', '')}".rstrip())
    warns = [r for r in (_tsv(rd / "benchmark.warnings.tsv") or []) if (r.get("fired") or "").lower() == "yes"]
    if warns and not args.tsv:
        out(f"Warnings fired ({len(warns)}):")
        for r in warns[:20]:
            out(f"  {r.get('sample')}: {r.get('warning')}")
    return 0


def tail_lines(path, n):
    try:
        with open(path, "rb") as h:
            h.seek(0, os.SEEK_END)
            size = h.tell()
            h.seek(max(0, size - 262144))
            data = h.read().decode("utf-8", "replace")
    except OSError:
        return None
    return data.splitlines()[-n:] if n > 0 else []


def _event_line(line):
    try:
        e = json.loads(line)
        t = time.strftime("%F %T", time.localtime(float(e.get("epoch")))) if e.get("epoch") else ""
        rest = " ".join(f"{k}={v}" for k, v in e.items() if k not in ("event", "epoch", "time"))
        return f"{t} {e.get('event')} {rest}".strip()
    except (ValueError, TypeError):
        return line


def logs_command(root, args, out=print, sleep=time.sleep, max_polls=None):
    rd = resolve_results_dir(root, args.study, args.results_dir)
    log_dir = rd.parent / "logs"
    batches = rd.parent / "batches"
    if args.batch:
        rd = batches / f"b{args.batch:04d}" / "results"
        log_dir = rd.parent / "logs"
    elif (batches / "plan.json").is_file():       # batched study: the batch whose log changed last
        logs = [p for p in batches.glob("b*/logs/run.latest.log") if p.exists()]
        if logs:
            newest = max(logs, key=lambda p: p.stat().st_mtime)
            log_dir, rd = newest.parent, newest.parent.parent / "results"
            out(f"[plasbench] batched study: showing {newest.parent.parent.name} (choose another with --batch K)")
    path = (rd / "run_events.jsonl") if args.events else (log_dir / "run.latest.log")
    fmt = _event_line if args.events else (lambda s: s)
    lines = tail_lines(path, args.lines)
    if lines is None:
        out(f"[plasbench] no {'event stream' if args.events else 'log'} yet: {path}")
        return 1
    for ln in lines:
        out(fmt(ln))
    if not args.follow:
        return 0
    pos = os.path.getsize(path)
    ino = os.stat(path).st_ino
    polls = 0
    try:
        while max_polls is None or polls < max_polls:
            polls += 1
            sleep(2)
            try:
                st = os.stat(path)
            except OSError:
                continue
            if st.st_ino != ino or st.st_size < pos:
                pos, ino = 0, st.st_ino
            if st.st_size > pos:
                with open(path, "rb") as h:
                    h.seek(pos)
                    chunk = h.read()
                    pos = h.tell()
                for ln in chunk.decode("utf-8", "replace").splitlines():
                    out(fmt(ln))
    except KeyboardInterrupt:
        pass
    return 0


def batch_outcome(results_dir):
    """(code, word, state) for a study that was run in batches (<study>/batches), or None for an ordinary one. Same exit codes as run_outcome."""
    from . import batching
    batches = Path(results_dir).parent / "batches"
    if not (batches / "plan.json").is_file():
        batches = Path(results_dir) / "batches"
    info = batching.status(batches)
    if not info.get("plan"):
        return None
    states = [b["state"] for b in info["batches"]]
    count = ", ".join(f"{states.count(x)} {x}" for x in sorted(set(states)))
    if "running" in states:
        return 2, f"batches: {count}", "running"
    if any(x in ("failed", "partial") for x in states):
        return 1, f"batches: {count}", "finished with problems" if "pending" not in states else "stopped"
    if all(x == "done" for x in states):
        merged = (info.get("consolidated") or {})
        if merged and not merged.get("partial"):
            return 0, f"batches: {count}; consolidated", "finished"
        return 3, f"batches: {count}; not consolidated yet (plasbench batches consolidate)", "unconsolidated"
    return 3, f"batches: {count}", "interrupted" if "interrupted" in states else "pending"


def run_outcome(root, results_dir, summary):
    """(exit code, word) for `status --exit-code`: 0 finished clean, 1 failed or finished with warnings, 2 running, 3 stale or unknown."""
    rs = _py(root, "run_status")
    state = summary.get("state")
    if state == "running":
        return 2, "running"
    events = rs.read_events(os.path.join(str(results_dir), "run_events.jsonl"))
    start = max((i for i, e in enumerate(events) if e["event"] == "run_start"), default=0)
    ev = events[start:]
    names = [e["event"] for e in ev]
    bad_exit = [e for e in ev if e["event"] == "stage_end" and str(e.get("exit") or "0") not in ("0", "")]
    problems = [n for n in names if n in ("warning", "stage_partial", "stage_stopped", "assembly_failed")] or bad_exit
    status_rows = _tsv(Path(results_dir) / "tool_status.tsv") or []
    failed_tools = [r for r in status_rows if r.get("status") not in ("completed", "skipped")]
    if state == "finished":
        marked = os.path.exists(os.path.join(str(results_dir), ".completed_with_warnings"))
        if marked or problems or failed_tools or (summary.get("assembly_failures") or {}).get("failed"):
            return 1, "finished with warnings or failures"
        return 0, "finished"
    if "stage_stopped" in names or bad_exit:
        return 1, "failed"
    return 3, "stale" if state == "stopped" else "unknown"


def status_command(args, root, out=print):
    from . import studies
    rs = _py(root, "run_status")
    if args.all:
        rows, codes = [], []
        for s in studies.list_studies(root):
            rd = Path(s["path"]) / "results"
            summ = rs.summarize(str(rd), log_dir=str(Path(s["path"]) / "logs"))
            batched = batch_outcome(rd)
            if batched:
                code, word, state = batched
            else:
                (code, word), state = run_outcome(root, rd, summ), summ.get("state")
            codes.append(code)
            rows.append({"study": s["name"], "state": state, "stage": summ.get("stage") or "", "outcome": word, "code": code})
        if getattr(args, "json", False):
            out(json.dumps(rows, indent=2))
        else:
            out(_table(rows, ["study", "state", "stage", "outcome", "code"]) if rows else "no studies found")
        if not codes:
            return 3
        return 2 if 2 in codes else 1 if 1 in codes else 3 if 3 in codes else 0
    rd = resolve_results_dir(root, getattr(args, "study", None), getattr(args, "results_dir", None))
    summ = rs.summarize(str(rd), log_dir=str(rd.parent / "logs"))
    batched = batch_outcome(rd)
    code, word = batched[:2] if batched else run_outcome(root, rd, summ)
    if getattr(args, "json", False):
        summ["exit_code"], summ["outcome"] = code, word
        out(json.dumps(summ, indent=2, default=str))
    else:
        if not batched:
            out(rs.render(summ, args.command == "diagnose"))
        else:
            from . import batching
            batches = rd.parent / "batches" if (rd.parent / "batches" / "plan.json").is_file() else rd / "batches"
            out(batching.format_status(batching.status(batches)))
        out(f"exit code {code}: {word}")
    return code


# ---------------------------------------------------------------- parsers
def _selection(p):
    p.add_argument("--cohort", help="Curated cohort NAME (cohorts/NAME.tsv).")
    p.add_argument("--samples", type=Path, help="Sample-sheet TSV.")
    p.add_argument("--data-dir", type=Path, help="Shared data folder (default DATA_DIR).")
    p.add_argument("--study", metavar="NAME", help="Study name (default: from the cohort or sheet name).")


def register(sub):
    hpc = sub.add_parser("hpc", help="Cluster tools: doctor (what this node offers), prestage (login-node downloads), script (SLURM/PBS/SGE job scripts). Guide: docs/HPC.md.")
    hs = hpc.add_subparsers(dest="hpc_command", required=True)
    d = hs.add_parser("doctor", help="Check this node for a run: scheduler, CPUs/memory, scratch, quota, file systems, network, conda, containers, databases. Exit 0 or 3 with a numbered fix list.")
    _selection(d)
    d.add_argument("--compute", action="store_true", help="Check as a compute node: no internet is expected; instead verify every input and database is present locally.")
    d.add_argument("--no-dbs", action="store_true", help="Do not check tool databases.")
    d.add_argument("--conda-env", default="plasbench", help="conda environment name (default plasbench).")
    d.add_argument("--json", action="store_true", help="Print the checks as JSON.")
    p = hs.add_parser("prestage", help="On the login node: run stages 0 and 1 (download) for a cohort, optionally install tools and databases, record .prestaged.json, print the compute-node command.")
    _selection(p)
    p.add_argument("--tools", nargs="+", metavar="PROFILE", help="Tool profiles to install first (plasbench install-tools PROFILE --yes), e.g. core assembly.")
    p.add_argument("--dbs", action="store_true", help="Also run `plasbench check --yes` (installs missing tools and databases).")
    p.add_argument("--enable", nargs="+", metavar="TOOL", help="Tools to benchmark besides the defaults, e.g. genomad plasme: installs each one's profile here and adds `--set RUN_<TOOL>=1` to the compute-node command (installing alone does not switch a tool on).")
    p.add_argument("--dry-run", action="store_true", help="Print the commands and stop.")
    p.add_argument("--batch-size", type=int, metavar="N", help="Download in batches of N isolates (all batches, one after the other, no consolidation yet) and print a compute-node command that runs every batch and consolidates at the end. Same as `-- --batch-size N`.")
    p.add_argument("run_args", nargs=argparse.REMAINDER, help="After `--`: extra `plasbench run` flags (filters, --max-isolates, ...).")
    s = hs.add_parser("script", help="Write SLURM/PBS/SGE/LSF/HTCondor submit scripts: a job array of batches and a dependent consolidate job. Never submits without --submit.")
    s.add_argument("--scheduler", required=True, choices=SCHEDULERS)
    _selection(s)
    s.add_argument("--batch-size", type=int, metavar="N", help="Isolates per array task (array mode).")
    s.add_argument("--plan", action="store_true", help="Array mode: write the batch plan now (`plasbench batches plan`) and count tasks from it (exact with run filters).")
    s.add_argument("--n-tasks", type=int, help="Override the task count (when run filters change the number of rows).")
    s.add_argument("--array", action="store_true", help="One array task per batch (default when --batch-size is given).")
    s.add_argument("--single", action="store_true", help="One job for the whole selection.")
    s.add_argument("--account"); s.add_argument("--partition", help="Partition (slurm) or queue (pbs/sge/lsf); not used by HTCondor.")
    s.add_argument("--time", help="Wall time per task, e.g. 12:00:00 or 2-00:00:00 (default: derived).")
    s.add_argument("--cpus", type=int, help="CPUs per task (default: the node size the scheduler reports, as far as one task can use it; 8 when it cannot be asked).")
    s.add_argument("--mem-gb", type=int, help="Memory per task in GB (default: what the assembly slots need, within the node the scheduler reports).")
    s.add_argument("--modules", help="Space-separated modules to load, e.g. 'apptainer samtools'.")
    s.add_argument("--conda-env", default="plasbench")
    s.add_argument("--scratch", help="WORK_DIR for the job (default: the scheduler's node-local folder).")
    s.add_argument("--workspace", help="PLASBENCH_WORKSPACE for the job (where studies live).")
    s.add_argument("--sge-pe", help="SGE parallel environment name (default smp).")
    s.add_argument("--lsf-mem-unit", choices=("KB", "MB", "GB"), help="LSF only: the unit your site reads memory in (see `lsadmin showconf lim | grep LSF_UNIT_FOR_LIMITS`; default MB).")
    s.add_argument("--requeue", action="store_true", help="Requeue the job when it is stopped by the time-limit signal.")
    s.add_argument("--out", type=Path, help="Script file to write.")
    s.add_argument("--submit", action="store_true", help="Submit after printing the commands.")
    s.add_argument("run_args", nargs=argparse.REMAINDER, help="After `--`: extra `plasbench run` flags (filters ...).")
    r = sub.add_parser("results", help="Print results as plain text (no browser): `results show`.")
    r.add_argument("action", nargs="?", choices=("show",), default="show")
    for name, helptext in (("logs", "Print the end of a run's console log (or --events); --follow keeps reading."), ("tail", "Same as logs.")):
        l = sub.add_parser(name, help=helptext)
        g = l.add_mutually_exclusive_group()
        g.add_argument("--study"); g.add_argument("--results-dir", type=Path)
        l.add_argument("-n", "--lines", type=int, default=40)
        l.add_argument("--follow", "-f", action="store_true", help="Keep printing new lines (Ctrl+C to stop).")
        l.add_argument("--events", action="store_true", help="Show run_events.jsonl instead of the console log.")
        l.add_argument("--batch", type=int, metavar="K", help="In a batched study, batch K (default: the batch whose log changed last).")
    g = r.add_mutually_exclusive_group()
    g.add_argument("--study"); g.add_argument("--results-dir", type=Path)
    r.add_argument("--tool-status", action="store_true", help="Also list per-tool run status.")
    r.add_argument("--top", type=int, default=5, help="Rows per track and task (default 5).")
    r.add_argument("--tsv", action="store_true", help="Tab-separated output.")


def dispatch(args, root, parser=None):
    c = args.command
    if c == "hpc":
        if args.hpc_command == "doctor":
            return doctor_command(args, root)
        if args.hpc_command == "prestage":
            return prestage_command(args, root)
        return script_command(args, root)
    try:
        return results_show(root, args) if c == "results" else logs_command(root, args)
    except ValueError as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
