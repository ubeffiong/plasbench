"""Command-line entry point for the source checkout and container image."""

import argparse
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path

from . import cli_meta
from . import __version__, batching, roots


STAGE_HELP = """stage numbers: 0=setup, 1=download, 2=truth, 3=assemble,
4=reconstruct, 5=score, 6=aggregate and HTML report, 7=optional long-read reconstruction."""

DOC_TOPICS = {
    "overview": "What PlasBench Is",
    "what-it-does": "What It Does",
    "how-it-works": "How It Works",
    "when-to-use": "When To Use It",
    "limits": "Requirements and Limits",
    "example": "Simulated End-to-End Research Example",
    "install": "Install",
    "inputs": "Inputs",
    "commands": "Commands",
    "options": "Run Options",
    "workflow": "Workflow",
    "outputs": "Outputs",
    "metrics": "Metric Definitions",
    "selection": "Operational Selection",
    "long-reads": "Long-Read Reconstruction",
    "metagenomics": "Metagenomic Plasmid Benchmarking",
    "orthogonal-validation": "Orthogonal Validation Evidence",
    "console": "Console Messages",
    "troubleshooting": "Troubleshooting",
    "reproducibility": "Reproducibility and Citation",
    "benchmark-panels": "External Benchmark Panels and Submissions",
    "deployment": "Public Deployment",
}


def project_root(value):
    root = Path(value).resolve()
    if not (root / "scripts" / "run_all.sh").is_file():
        raise argparse.ArgumentTypeError(
            f"{root} is not a PlasBench source checkout (scripts/run_all.sh missing)"
        )
    return root


def is_project_root(root):
    """Whether *root* contains the runnable pipeline, not merely the CLI wheel."""
    return (root / "scripts" / "run_all.sh").is_file()


def verify_after_upgrade(root, python=None, run_pip=None, verify=None) -> int:
    """After update.sh: is the program Python imports (outside the folder) the version the folder holds? If an old installed copy is left behind (the usual cause of 'the window says it is
    older than the page'), install the folder into this Python (pip install --no-deps) and check again. 0 when they match, 4 with the command to run otherwise."""
    verify = verify or roots.verify
    run_pip = run_pip or (lambda cmd: subprocess.run(cmd).returncode)
    res = verify(root, python)
    if res["ok"]:
        roots.record_install(root, res.get("folder_version", ""), python)
        print(f"[plasbench] Verified: {res['message']}.")
    else:
        print(f"[plasbench] The installed program does not match the folder: {res['message']}")
        print(f"[plasbench] Installing the folder into this Python: {' '.join(roots.pip_command(root, python))}")
        if run_pip(roots.pip_command(root, python)) == 0:
            res = verify(root, python)
        if not res["ok"]:
            print("[plasbench] ERROR: still not matching. In the plasbench environment run:  "
                  f"conda activate plasbench && cd \"{root}\" && python -m pip install --no-deps .   then start PlasBench again.", file=sys.stderr)
            return 4
        roots.record_install(root, res.get("folder_version", ""), python)
        print(f"[plasbench] Repaired: {res['message']}.")
    path, message = roots.write_launcher(python)
    print(f"[plasbench] {message}")
    print(f"[plasbench] Folder: {root}. If a PlasBench window is open, restart it (Restart window in the window, or run `plasbench ui` again).")
    return 0


def ui_state_command(args, root, how) -> int:
    """`plasbench ui-state`: the evidence behind the window's 'older than the page' banner, in one paste-able block."""
    import importlib.metadata as md
    info = {"running": {"version": __version__, "path": str(Path(__file__).resolve().parent), "python": sys.executable, "frozen": bool(getattr(sys, "frozen", False))},
            "project_root": {"path": str(root) if root else None, "how": how, "version": roots.read_version(root) if root else ""},
            "install_record": roots.read_install(), "copies": [], "pip": {}, "server": None}
    seen = set()
    env_dirs = glob.glob(os.path.join(os.path.dirname(os.path.dirname(sys.executable)), "..", "*", "lib", "python*", "site-packages"))
    for entry in list(sys.path) + env_dirs:
        try:
            pkg = (Path(entry or ".") / "plasbench").resolve()
        except OSError:
            continue
        if pkg in seen or not (pkg / "__init__.py").is_file():
            continue
        seen.add(pkg)
        info["copies"].append({"path": str(pkg), "version": roots.read_version(pkg.parent), "this_process": pkg == Path(__file__).resolve().parent})
    try:
        dist = md.distribution("plasbench")
        info["pip"] = {"version": dist.version, "location": str(dist.locate_file(""))}
    except Exception:  # noqa: BLE001 - not installed with pip: the report says so
        info["pip"] = {"version": None, "location": None}
    try:
        from . import webui
        rec = json.loads(webui._instance_file().read_text(encoding="utf-8"))
        info["server"] = {"record": {k: rec.get(k) for k in ("port", "pid", "root", "started")}, "state": webui._call_old_server(rec["url"], "server-state")}
    except (OSError, ValueError, KeyError):
        info["server"] = None
    try:   # window stability: every running window server, the windows that reported in, and anything else on their ports (no keys)
        from . import webui
        info["servers"] = webui.running_servers()
    except Exception as exc:  # noqa: BLE001 - diagnostics must not fail the report
        info["servers"] = {"servers": [], "windows_alive": 0, "warnings": [f"could not list the running servers: {exc}"]}
    problems = []
    for c in info["copies"]:
        if root and c["version"] and info["project_root"]["version"] and c["version"] != info["project_root"]["version"]:
            problems.append(f"the plasbench at {c['path']} is {c['version']} but the PlasBench folder holds {info['project_root']['version']}")
    st = (info["server"] or {}).get("state") or {}
    if st.get("stale"):
        problems.append("the running window reports: " + (st.get("reason") or st.get("kind", "stale")))
    info["problems"] = problems
    if args.json:
        print(json.dumps(info, indent=2, default=str))
        return 0
    r, p = info["running"], info["project_root"]
    print(f"This command: PlasBench {r['version']} from {r['path']}\n  Python: {r['python']}")
    print(f"PlasBench folder: {p['path'] or 'NOT FOUND'}" + (f" ({p['how']}), version {p['version'] or '?'}" if p["path"] else ""))
    rec = info["install_record"]
    print("Recorded at install: " + (f"{rec.get('root')} (version {rec.get('version')}, {rec.get('recorded_at')})" if rec else "nothing (run ./install.sh or plasbench upgrade)"))
    print(f"pip says: {info['pip'].get('version') or 'not installed with pip'}" + (f" at {info['pip']['location']}" if info["pip"].get("location") else ""))
    print("Copies of plasbench visible to this Python and the conda environments next to it:")
    for c in info["copies"] or [{"path": "(none found)", "version": "", "this_process": False}]:
        print(f"  {c['path']}  version {c['version'] or '?'}" + ("  <- this command" if c["this_process"] else ""))
    if info["server"]:
        sv = info["server"]["record"]
        print(f"Running window: pid {sv.get('pid')}, port {sv.get('port')}, folder {sv.get('root')}")
        if st:
            print(f"  version {st.get('running_version')} from {st.get('running_path')}; stale: {st.get('stale')} ({st.get('kind')}); changed modules: {len(st.get('changed_modules') or [])}")
        else:
            print("  it did not answer /api/server-state (a window from before 0.5.2, or it has stopped)")
    else:
        print("Running window: none recorded")
    srv = info["servers"]
    print(f"PlasBench servers running on this computer (keys are never shown): {sum(1 for e in srv['servers'] if e['running'])}; windows that reported in recently: {srv['windows_alive']}")
    for e in srv["servers"]:
        print(f"  port {e['port']}  pid {e.get('pid') or '?'}  version {e.get('version') or '?'}  " + ("running" if e["running"] else "NOT answering")
              + (f"  started {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(e['started']))}" if e.get("started") else "")
              + (f"  windows alive {e['windows_alive']}" if e.get("windows_alive") is not None else ""))
    for w in srv["warnings"]:
        print("  note: " + w)
    print("Problems: " + ("none found" if not problems else ""))
    for line in problems:
        print("  - " + line)
    if problems and root:
        print(f"Fix: conda activate plasbench && cd \"{root}\" && python -m pip install --no-deps .   (or: plasbench upgrade), then restart the window")
    return 0


def _expand_vars(value):
    """$HOME, ${HOME} and other environment variables in a local.env value (HOME is the user's folder even where the variable is not set, as on Windows)."""
    home = os.path.expanduser("~")
    value = re.sub(r"\$\{HOME\}|\$HOME(?![A-Za-z0-9_])", lambda m: home, value)
    return os.path.expandvars(value)


def configured_data_dir(root):
    """Return the persistent data location configured by install.sh.

    The Bash workflow reads config/local.env itself. This small equivalent keeps
    CLI commands that manage input FASTQs (notably init-local) in the same
    storage location without evaluating arbitrary shell content in Python.
    """
    local = {}
    settings = root / "config" / "local.env"
    if settings.is_file():
        for line in settings.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^(?:export\s+)?(DATA_DIR|PLASBENCH_DATA_DIR)=(.*)$", line.strip())
            if match and match.group(1) not in local:
                try:
                    values = shlex.split(match.group(2).strip())
                except ValueError:
                    continue
                if len(values) == 1:
                    # install.sh writes values such as "$HOME/plasbench-data" (shlex does not expand variables): expand them as the Bash configuration does
                    local[match.group(1)] = _expand_vars(values[0])
    configured = roots.data_dir_value(os.environ, local)
    if configured:
        return Path(configured).expanduser()
    return root / "data"


def anchor_user_paths(args, argv, root):
    """Make relative paths the person typed absolute against their own folder. Scripts run in the PlasBench folder, so a relative
    path would otherwise mean a file there. A path that exists only in the PlasBench folder keeps meaning that file."""
    cwd = Path.cwd()
    if root is None or cwd.resolve() == Path(root).resolve():
        return
    typed = {Path(token) for token in argv}
    typed |= {Path(token.split("=", 1)[1]) for token in argv if token.startswith("--") and "=" in token}

    def anchor(value):
        if not isinstance(value, Path) or value not in typed or value.expanduser().is_absolute():
            return value
        if not (cwd / value).exists() and (Path(root) / value).exists():
            return value
        return cwd / value

    for name, value in vars(args).items():
        if name == "project_root":
            continue
        if isinstance(value, list):
            setattr(args, name, [anchor(item) for item in value])
        else:
            setattr(args, name, anchor(value))


def run(command, root, env=None):
    merged_env = os.environ.copy()
    # The Bash configuration derives PROJECT_ROOT from its script location. Do
    # not inject a Windows path here: Git Bash would interpret its backslashes.
    if env:
        merged_env.update(env)
    code = subprocess.run(command, cwd=root, env=merged_env, check=False).returncode
    if code < 0 or code in (137, 139, 134):
        # Killed from outside (out of memory, WSL or the system stopping it): the command itself could not say so.
        from .exitcodes import explain
        sys.stderr.write(f"\nERROR: PlasBench stopped: {explain(code)} (exit {code}). Finished work is kept; run the "
                         "same command again to continue. The logs folder has the last messages.\n")
    return code


def amr_truth_command(args) -> list:
    """The script and arguments behind `plasbench amr-truth ...`. Paths are the user's: resolved here, because the script runs in the PlasBench folder."""
    script = "python/amr_truth_store.py" if args.amr_action == "check" else "python/amr_truth_curation.py"
    command = [sys.executable, script, args.amr_action]
    for name, value in vars(args).items():
        if value in (None, False, []) or name not in ("features", "truth", "reference", "accession", "out", "gff", "annotation_provenance", "force", "record", "review", "tier", "date",
                        "curator", "database_version", "store", "confirm_reviewed"):
            continue
        option = "--" + name.replace("_", "-")
        for item in value if isinstance(value, list) else [value]:
            command.append(option)
            if item is not True:
                command.append(str(item.expanduser().resolve()) if isinstance(item, Path) else str(item))
    return command


def submission_command(args) -> list:
    """The script and arguments behind `plasbench submission ...`. Paths are the user's: resolved here, because the script runs in the PlasBench folder."""
    path = lambda value: str(Path(value).expanduser().resolve())
    if args.submission_action == "add":
        source = path(args.source) if Path(args.source).expanduser().is_file() else args.source
        command = [sys.executable, "python/submission_add.py", source, "--checkout", path(args.checkout), f"--submitter={args.submitter}"]
        command += [f"--{name.replace('_', '-')}={getattr(args, name)}" for name in ("received_via", "file") if getattr(args, name)]
        if args.archive:
            command += ["--archive", path(args.archive)]
        return command + [f"--{name.replace('_', '-')}" for name in ("permission_confirmed", "open_pr", "yes") if getattr(args, name)]
    if args.submission_action in ("ingest", "state", "list", "export"):
        command = [sys.executable, "python/submission_intake.py", args.submission_action]
        if args.submission_action == "ingest":
            command += [path(args.source), "--panel", path(args.panel)] + (["--trust-history"] if args.trust_history else [])
        elif args.submission_action in ("state", "export"):
            command.append(args.submission_id)
        command += [f"--{name}={getattr(args, name)}" for name in ("to", "actor", "reason") if getattr(args, name, None)]
        for name in ("archive", "out"):
            if getattr(args, name, None):
                command += [f"--{name}", path(getattr(args, name))]
        return command + (["--write-doc"] if getattr(args, "write_doc", False) else [])
    if args.submission_action == "offer":
        command = [sys.executable, "python/submission_offer.py"]
        if args.results_dir:
            command += ["--results-dir", str(args.results_dir.expanduser().resolve())]
        return command + (["--json"] if args.json else [])
    if args.submission_action == "validate":          # the validator itself takes no subcommand
        command = [sys.executable, "python/benchmark_submission.py", path(args.manifest)]
    else:
        command = [sys.executable, "python/submission_bundle.py", args.submission_action]
        if getattr(args, "manifest", None):
            command.append(path(args.manifest))
    command += ["--panel", path(args.panel)]
    for dest, flag in (("bundle_dir", "--bundle-dir"), ("out", "--out"), ("results_dir", "--results-dir"), ("submission_profile", "--profile")):
        if getattr(args, dest, None):
            command += [flag, path(getattr(args, dest))]
    for dest in ("tool", "tool_source", "tool_version", "output_unit", "license", "contact", "citation", "selection_rule", "submission_id", "repo"):
        if getattr(args, dest, None):
            command.append(f"--{dest.replace('_', '-')}={getattr(args, dest)}")
    for dest in ("database", "param"):
        command += [f"--{dest}={value}" for value in getattr(args, dest, None) or []]
    return command + [f"--{dest.replace('_', '-')}" for dest in ("json", "yes", "dry_run") if getattr(args, dest, False)]


BENCHMARK_TASKS = {"policy": "benchmark_policy.py", "baseline": "panel_baseline.py", "exposure": "panel_exposure_audit.py", "metric-cards": "metric_cards.py",
                   "gate": "release_gate.py", "rehearsal": "release_rehearsal.py", "panel-report": "panel_report.py",
                   "submissions-repo": "make_submissions_repo.py", "sync-submissions": "sync_submissions.py"}


def benchmark_command(args) -> list:
    """`plasbench benchmark TASK ...`. Relative paths in the options are the user's, so they are resolved before the script runs in the PlasBench folder."""
    passed, resolve = [], False
    for value in args.benchmark_args:
        if resolve and not value.startswith("-"):
            value, resolve = str(Path(value).expanduser().resolve()), False
        elif value in ("--panel", "--results-dir", "--out-dir", "--out", "--holdout", "--key-file", "--log", "--records", "--waivers", "--policy", "--checkout", "--doc", "--report"):
            resolve = True
        passed.append(value)
    if args.task == "baseline" and passed[:1] == ["compare"]:
        passed = ["compare"] + [v if v.startswith("-") else str(Path(v).expanduser().resolve()) for v in passed[1:]]
    return [sys.executable, f"python/{BENCHMARK_TASKS[args.task]}", *passed]


def score_submission(args, root) -> int:
    """`plasbench submission score`: lay the bundle out as results (python), score it with stage 5 where the tools run, summarise (python)."""
    manifest = args.manifest.expanduser().resolve()
    out = (args.out.expanduser() if args.out else Path(root) / "submissions" / "scores" / f"{manifest.parent.name}-{time.strftime('%Y%m%dT%H%M%S')}").resolve()
    handle, name = tempfile.mkstemp(prefix="pb-score-", suffix=".json")
    os.close(handle)
    env_file = Path(name)
    try:
        code = run([sys.executable, "python/submission_intake.py", "prepare", str(manifest), "--panel", str(args.panel.expanduser().resolve()),
                    "--out", str(out), "--env-out", str(env_file)], root)
        if code:
            return code
        env = json.loads(env_file.read_text(encoding="utf-8"))
    finally:
        env_file.unlink(missing_ok=True)
    for key in ("SAMPLE_SHEET", "RESULTS_DIR", "LOG_DIR", "PLASBENCH_CAPABILITIES"):
        env[key] = (out / env[key]).as_posix()
    if args.data_dir:
        env["DATA_DIR"] = args.data_dir.expanduser().resolve().as_posix()
    runtime = chosen_runtime(args, root)
    code = run_in_runtime(runtime, [bash_command(), "scripts/run_all.sh", "5"], ["bash", "scripts/run_all.sh", "5"], root, env, False, "plasbench submission score")
    if code:
        print(f"[plasbench] Scoring stopped (see above). The prepared folder is {out}.")
        return code
    return run([sys.executable, "python/submission_intake.py", "summarise", str(out)], root)


def command_in_container(command, root):
    """The reconstruct script's command as a container runs it: `bash`, and file arguments relative to the PlasBench folder, which is mounted.
    None when a file lies outside that folder, where the container would not see it."""
    out, is_file = ["bash"], False
    for value in command[1:]:
        if is_file:
            try:
                value = (Path(root) / value).resolve().relative_to(Path(root).resolve()).as_posix()
            except ValueError:
                return None
        is_file = value in ("--recommendations", "--recommendation-model")
        out.append(value)
    return out


def bash_command():
    """Find a Bash executable without accidentally preferring the broken WSL shim."""
    explicit = os.environ.get("PLASBENCH_BASH")
    if explicit:
        return explicit
    if os.name != "nt":
        return "bash"
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            candidate = Path(base) / "Git" / "bin" / "bash.exe"
            if candidate.is_file():
                return str(candidate)
    return shutil.which("bash") or "bash"


def chosen_runtime(args, root):
    """conda or docker for this command: --runtime, else PLASBENCH_RUNTIME (environment, config/local.env), else conda. A wrong value stops the command."""
    from . import docker_helper, docker_runtime
    if docker_helper.in_docker():
        return "conda"      # already inside the container: its own tools are the ones that run
    from . import apptainer_runtime
    asked = apptainer_runtime.canonical(getattr(args, "runtime", None) or docker_runtime.setting(root, "PLASBENCH_RUNTIME", ""))
    if asked:
        return asked
    try:
        return docker_runtime.runtime_setting(root, getattr(args, "runtime", None))
    except ValueError as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)


def run_in_runtime(runtime, host_command, container_command, root, env=None, yes=False, action="a container run"):
    """conda: exactly the host command, as before. docker: the same work as `container_command`, started in a container of the PlasBench image (plasbench/docker_runtime.py);
    the exit code is the container's."""
    if runtime == "apptainer":
        from . import apptainer_runtime
        return apptainer_runtime.execute(root, container_command, env, out=lambda text: print(text, flush=True))
    if runtime != "docker":
        return run(host_command, root, env)
    from . import docker_runtime, netcheck

    def need(services):
        netcheck.require(list(services), action=action)
    code = docker_runtime.execute(root, container_command, env, assume_yes=yes, out=lambda text: print(text, flush=True), net_require=need)
    if code < 0 or code in (137, 139, 134):
        from .exitcodes import explain
        sys.stderr.write(f"\nERROR: PlasBench stopped: {explain(code)} (exit {code}). Finished work is kept; run the same command again to continue.\n")
    return code


def runtime_doctor(args, root):
    """`plasbench runtime doctor`: the engine health checks with evidence, the environment, proxies and a numbered plan. Exit 0 healthy, 3 problems found, 2 a wrong option."""
    from . import docker_health as dh, docker_runtime as dr, docker_helper
    if args.choice:
        print("[plasbench] ERROR: `runtime doctor` takes no conda|docker argument.", file=sys.stderr)
        return 2
    exe = dr.docker_exe()
    image = dr.configured_image(root, exe=exe)[0] if exe else None
    result = dh.check(root, purpose="doctor", image=image, budget=45.0)
    result["in_container"] = bool(docker_helper.in_docker())
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print("plasbench runtime doctor: Docker engine health")
        if result["in_container"]:
            print("Note: this command runs inside a container; Docker is normally on the computer outside.")
        print(dh.render(result))
    return 0 if result["healthy"] else 3


def runtime_command(args, root):
    """`plasbench runtime ...`: status, use, check, pull, build."""
    from . import docker_runtime as dr, netcheck
    action = args.action
    from . import apptainer_runtime as ar
    apt = ar.canonical(args.choice) or ((ar.canonical(getattr(args, "runtime", None)) or ar.canonical(dr.setting(root, "PLASBENCH_RUNTIME", ""))) if action in ("pull", "doctor", "check") else None)
    if apt and action == "use":
        dr.save_local_setting(root, "PLASBENCH_RUNTIME", "apptainer")
        st = ar.status(root)
        print("[plasbench] The tools now run in: apptainer (saved as PLASBENCH_RUNTIME in config/local.env).")
        print(f"[plasbench] {st['name'] or 'apptainer'}: " + (f"{st['exe']} {st['version']}" if st["installed"] else "not on PATH (module load apptainer?)") + f"; image {st['sif']} " + ("present" if st["sif_present"] else "missing: plasbench runtime pull apptainer"))
        return 0
    if apt and action in ("doctor", "check"):
        rows = ar.doctor(root)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for r in rows:
                print(f"  [{'ok' if r['ok'] else 'FAIL'}] {r['step']}: {r['detail']}" + ("" if r["ok"] else f"\n         fix: {r['fix']}"))
        return 0 if all(r["ok"] for r in rows) else 3
    if apt and action == "pull":
        netcheck.require(["ghcr"], action="plasbench runtime pull")
        return ar.pull(root, out=lambda t: print(t, flush=True), force=args.rebuild)
    if action == "status" and ar.canonical(dr.setting(root, "PLASBENCH_RUNTIME", "")):
        st = ar.status(root)
        if args.json:
            print(json.dumps({"runtime": "apptainer", "apptainer": st}, indent=2))
        else:
            print("Runtime: apptainer  (change with: plasbench runtime use conda|docker|apptainer)")
            print(f"Apptainer: {st['exe'] or 'not found'} {st['version']}\nImage    : {st['sif']} " + ("present" if st["sif_present"] else "missing (plasbench runtime pull apptainer)"))
        return 0
    if action == "use":
        if not args.choice:
            print("[plasbench] ERROR: say which: plasbench runtime use conda   or   plasbench runtime use docker", file=sys.stderr)
            return 2
        dr.save_local_setting(root, "PLASBENCH_RUNTIME", args.choice)
        print(f"[plasbench] The tools now run in: {args.choice} (saved as PLASBENCH_RUNTIME in config/local.env). Runs already in progress keep the runtime they started with.")
        if args.choice == "docker":
            st = dr.probe(root)
            print(f"[plasbench] Docker: {st['state'].replace('_', ' ')}" + (f". {st['hint']}" if st["hint"] else ""))
            if st["state"] == "ready" and not (st["image"] or {}).get("present"):
                print("[plasbench] The image is not on this computer yet: `plasbench runtime pull` (or `plasbench runtime build --yes` to build it here).")
            if st["state"] == "ready":
                from . import docker_health
                docker_health.explain(docker_health.cached(root, purpose="run"), lambda text: print(text, flush=True))     # a note, not a refusal: the choice stays saved
        return 0
    if action == "doctor":
        return runtime_doctor(args, root)
    if action == "status":
        chosen = dr.runtime_setting(root)
        st = dr.probe(root)
        out = {"runtime": chosen, "docker": st, "default_image": dr.published_image(), "local_image": dr.local_tag(), "extras": dr.extras_listing(root)}
        if args.json:
            print(json.dumps(out, indent=2))
            return 0
        img = st.get("image") or {}
        print(f"Runtime: {chosen}  (change with: plasbench runtime use conda|docker)")
        print(f"Docker : {st['state'].replace('_', ' ')}" + (f" (version {st['version']})" if st["version"] else "") + (f"\n         {st['hint']}" if st["hint"] else ""))
        if img:
            where = ("on this computer" + (f", {img['size_bytes'] / 2**30:.1f} GB" if img.get("size_bytes") else "")) if img.get("present") else "not on this computer (plasbench runtime pull, or build)"
            print(f"Image  : {img['name']}  {where}")
        print(f"Extras : {out['extras']['home']}  ({len(out['extras']['tools'])} extra tool command(s))")
        return 0
    if action == "check":
        rows = dr.check_steps(root)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            print("Docker setup check:")
            print(dr.format_steps(rows))
            print("All steps passed." if all(r["ok"] for r in rows) else "Some steps FAILED: fix the first one above and run the check again.")
        return 0 if all(r["ok"] for r in rows) else 1

    def need(services):
        netcheck.require(list(services), action=f"plasbench runtime {action}")

    def ask(question):
        return input(f"[plasbench] {question} [y/N] ").strip().lower() in ("y", "yes")
    ensure = dr.ensure_image(root, assume_yes=args.yes, ask=ask if (sys.stdin and sys.stdin.isatty()) else None, out=lambda t: print(t, flush=True),
                             rebuild=(action == "build" and args.rebuild), net_require=need,
                             policy="always" if action == "pull" else ("never" if action == "build" else None))
    if not ensure["ok"]:
        print("[plasbench] " + ensure["message"])
        return ensure["code"]
    if action == "build" and ensure["source"] == "present" and not args.rebuild:
        print(f"[plasbench] {ensure['image']} is already here (use --rebuild to build it again).")
    check = dr.verify_image(ensure["image"], dr.docker_exe())
    print(f"[plasbench] {ensure['message']} " + (f"Verified: it holds PlasBench {check['version']}." if check["ok"] else "WARNING: " + check["message"]))
    return 0 if check["ok"] else 1


def open_report_in_browser(report):
    """Open a local report with the host's browser, including WSL hosts."""
    report = Path(report).resolve()
    if not report.is_file():
        raise SystemExit(f"ERROR: report not found: {report}")
    from . import cmd_hpc
    why = cmd_hpc.no_browser_reason()
    if why:
        print(f"[plasbench] Not opening a browser: {why}.\n[plasbench] Report file: {report}\n[plasbench] Copy it to a computer with a browser, e.g.  scp HOST:{report} .")
        return False
    if os.name == "nt":
        os.startfile(str(report))  # type: ignore[attr-defined]
        return True
    # wslview translates the Linux pathname to Windows before opening it.
    if os.environ.get("WSL_DISTRO_NAME") and shutil.which("wslview"):
        subprocess.Popen(["wslview", str(report)], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        return True
    if not webbrowser.open(report.as_uri()):
        print(f"[plasbench] No browser could be started. Report file: {report}")
        return False
    return True


def invite_submission(results_dir):
    """After a completed run: an optional, no-pressure invitation. Prints only; nothing is read from the run or sent."""
    results = Path(results_dir).resolve()
    print("\n[plasbench] Would you like to contribute this run? It is optional, you keep the credit, and nothing is sent unless you choose to.")
    print("[plasbench] Shared results are public: never include patient or personal data, or sequences you may not share.")
    print(f"[plasbench] See what can be submitted and how: plasbench submission offer --results-dir {shlex.quote(str(results))}")


def announce_report(report, open_now=False, prompt=True):
    """Give every completed benchmark the same clear report handoff."""
    report = Path(report).resolve()
    if not report.is_file():
        return
    print("\n[plasbench] Benchmark report ready")
    print(f"[plasbench] Report file : {report}")
    print(f"[plasbench] Open command: plasbench open-report --report {shlex.quote(str(report))}")
    if open_now:
        if open_report_in_browser(report):
            print("[plasbench] Opening the report in your default browser.")
    elif prompt and sys.stdin.isatty():
        try:
            answer = input("[plasbench] Open the report now? [y/N] ").strip().lower()
        except EOFError:
            answer = ""
        if answer in {"y", "yes"}:
            open_report_in_browser(report)
            print("[plasbench] Opening the report in your default browser.")
        else:
            print("[plasbench] Report was not opened. Run the Open command above whenever you are ready.")


def print_docs(root, topic):
    guide = root / "docs" / "USER_GUIDE.md"
    if not guide.is_file():
        raise SystemExit(f"ERROR: user guide not found at {guide}")
    text = guide.read_text(encoding="utf-8")
    if topic == "all":
        print(text, end="" if text.endswith("\n") else "\n")
        return
    heading = "## " + DOC_TOPICS[topic]
    start = text.find(heading)
    if start < 0:
        raise SystemExit(f"ERROR: documentation section not found: {topic}")
    end = text.find("\n## ", start + len(heading))
    print(text[start:] if end < 0 else text[start:end])


def write_run_script(path, root, command_args, env):
    """Write the exact resolved invocation as a standalone, editable, runnable
    bash script instead of executing it -- so the underlying commands PlasBench
    would run are visible and changeable, not hidden behind the CLI wrapper.
    """
    lines = [
        "#!/usr/bin/env bash",
        f"# Generated by 'plasbench ... --write-script {path.name}'.",
        "# This is a plain, editable batch script, not a hidden CLI internal: change",
        "# any exported value below, add or remove stages, or add your own commands,",
        f"# then run it directly: bash {path.name}",
        "set -euo pipefail",
        f"cd {shlex.quote(root.as_posix())}",
        "",
    ]
    for key, value in env.items():
        lines.append(f"export {key}={shlex.quote(str(value))}")
    if env:
        lines.append("")
    lines.append(" ".join(shlex.quote(str(a)) for a in command_args))
    text = "\n".join(lines) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    try:
        path.chmod(path.stat().st_mode | 0o111)
    except OSError:
        pass  # best-effort; harmless on platforms/filesystems without exec bits
    print(f"Wrote {path}\n")
    print(text, end="")
    print(f"\nReview or edit it, then run: bash {path}")


def print_concept_note(root):
    """Print the non-technical project concept note from the source checkout."""
    note = root / "docs" / "CONCEPT_NOTE.md"
    if not note.is_file():
        raise SystemExit(f"ERROR: concept note not found: {note}")
    print(note.read_text(encoding="utf-8"), end="")


VALID_STAGES = frozenset(str(i) for i in range(8))


# Standalone analysis scripts reachable through `plasbench analysis <name>`. Each keeps its own
# argument parser, so there is one place that defines its options. Stage scripts call the same files.
ANALYSES = {
    "is-census": ("is_census.py", "Count insertion sequences on the reference plasmids of an annotated cohort"),
    "import-integronfinder": ("import_integronfinder.py", "Turn IntegronFinder's integrons and gene cassettes into a truth_mobile_elements.tsv (a caller's predictions, not curated truth)"),
    "import-conjscan": ("import_conjscan.py", "Turn MacSyFinder/CONJScan conjugation systems into ICE and IME rows of a truth_mobile_elements.tsv (module predictions, not curated truth)"),
    "import-mefinder": ("import_mefinder.py", "Turn MobileElementFinder's composite and unit transposon calls into a truth_mobile_elements.tsv (a caller's predictions, not curated truth)"),
    "mobile-context": ("mobile_context.py", "Describe the mobile element context of annotated reference plasmids: candidate composite transposons, genes beside each IS, replicon and MOB types, sharing with the chromosome"),
    "is-retention": ("is_retention.py", "What each tool keeps of the insertion sequences on the reference plasmids, and of resistance gene linkage"),
    "repeat-aware": ("repeat_aware.py", "Repeat-aware evaluation: identical insertion sequence copies kept apart, collapse told from ambiguity (stages copies, fragmentation, arg, complexity)"),
    "is-context": ("is_context.py", "Mobile elements and genes beside insertion sequences: kept whole, broken or lost; plasmid and chromosome sharing"),
    "is-truth": ("is_truth.py", "The reference catalogue of insertion sequences and curated mobile elements, with confidence and resistance gene links"),
    "mge-handcheck": ("mge_handcheck.py", "A fixed-seed sample of mobile element outcomes, judged again from the raw alignments (kept whole, broken, lost, unplaceable), with the agreement rate"),
    "is-curate": ("is_curate.py", "Evidence for curating composite transposons on reference plasmids, and a check of a curated table"),
    "stratify-recovery": ("stratify_recovery.py", "Per-plasmid recovery by replicon, MOB, size band and AMR carriage"),
    "rank-sensitivity": ("rank_sensitivity.py", "How much the ranking depends on scoring choices"),
    "archive-run": ("archive_run.py", "Archive a finished run with checksums (create), check it (verify) and re-score it from the archived files alone (rebuild)"),
    "build-literature-cohorts": ("build_literature_cohorts.py", "Build the Connor 2025 and Teixeira 2025 self-built-truth cohorts from public metadata, with an audit"),
    "propose-independent-cohort": ("propose_independent_cohort.py", "Propose a cohort of isolates whose truth was assembled from long reads alone and not polished with reads, with enough studies per species"),
    "biosample-source-lookup": ("biosample_source_lookup.py", "Read the isolation source and host of a cohort's unclassified isolates from their NCBI BioSample records and propose categories"),
    "reproduce-teixeira": ("reproduce_teixeira_reconstruction.py", "Run PlasBench's contig-clustering code on the published Teixeira 2025 predictions (no tool is run)"),
    "validate-outputs": ("validate_outputs.py", "Check that a run's result tables hold only possible values (ranges, arithmetic identities, plausibility)"),
    "build-reference-docs": ("build_reference_docs.py", "Regenerate docs/SETTINGS.md and docs/COMPATIBILITY.md from the registries (--check tests that they are current)"),
    "simulate-stress": ("simulate_stress.py", "Build simulated isolates from one real complete reference with ONE biological condition changed (copy number, plasmid count, similarity, inserted repeats, chromosomal contamination); truth_source=simulated, never in the primary headline"),
    "stress-thresholds": ("stress_thresholds.py", "Find, per tool and condition, the first value (going toward the harder end: lower copy number or similarity) at which the tool's ranking metric falls below a share of the unchanged isolate (benchmark.stress_thresholds.tsv; simulated truth only, not real-world accuracy)"),
    "build-capabilities": ("build_capabilities.py", "Regenerate docs/CAPABILITIES.md, the table of what PlasBench measures, from config/capabilities.tsv (--check tests that it is current)"),
    "evidence-status": ("evidence_status.py", "Which conclusions a finished run supports, claim by claim, and what is missing for the others"),
    "safeguard-ablation": ("safeguard_ablation.py", "Whether each safeguard (failure accounting, reference filter, clustering, strict scoring) changes the ranking"),
    "registration-bundle": ("registration_bundle.py", "Collect the files a public protocol registration needs into one reproducible zip, and list what still blocks it (submits nothing)"),
    "make-sbom": ("make_sbom.py", "Write the CycloneDX software bill of materials of the pinned environment and base image (--check validates only)"),
    "record-disk-usage": ("disk_usage_record.py", "Append one row to results/disk_usage.tsv: the disk the results, data and temporary folders hold (stages call it at their start and end)"),
    "split-leaderboard": ("leaderboard_split.py", "Write the leaderboard as a short core table and detail tables by column group (stage 6 does this automatically)"),
    "panel-cards": ("panel_cards.py", "Write (or --check) a dataset card for every released benchmark panel: counts from the sheet, what it can and cannot support, what is not recorded"),
    "tool-complementarity": ("tool_complementarity.py", "Which tools recover which plasmids, which only one tool recovers, and the upper bounds of combining tools (best tool, union, best tool per isolate)"),
    "decision-summary": ("decision_summary.py", "The first page of a finished run: endpoint with interval, failures and causes, spread, strict value, leader status, trade-offs, size classes, configuration, references"),
    "contig-clustering": ("contig_clustering.py", "Contig-level homogeneity, completeness and NMI as published benchmarks compute them, and agreement between metric families"),
    "bin-agreement": ("bin_agreement.py", "PlasEval-style best-match scores and split/join dissimilarity between bin sets"),
    "plaseval-replication": ("plaseval_replication.py", "Score the PlasEval paper's published bins (53 E. coli isolates) with PlasBench and draw the error profile; optionally compare with the original program"),
    "build-published-outcomes": ("build_published_outcomes.py", "Rebuild the published-outcome tables (cohorts/published/) from the plsMD and Teixeira supplementary workbooks"),
    "performance-drivers": ("performance_drivers.py", "A multivariable, study-clustered regression of per-plasmid recovery on size, repeats, replicon family, resistance genes, species, depth and arm"),
    "plsdb-novelty": ("plsdb_novelty.py", "Classify each truth plasmid as known, related or novel against PLSDB and compare recovery across the classes"),
    "discover-plasmid-free": ("discover_plasmid_free.py", "Find plasmid-free negative controls (single-replicon complete genomes with long-read truth and a paired Illumina run) at NCBI"),
    "assembly-adequacy": ("assembly_adequacy.py", "Whether each short-read assembly contains the plasmids it is judged against"),
    "copy-number": ("copy_number.py", "Tool versus truth plasmid copy number per matched bin"),
    "repeat-content": ("repeat_content.py", "K-mer repeat content of the truth replicons"),
    "truth-depth-anomalies": ("truth_depth_anomalies.py", "Windows of unusual read depth on the truth reference"),
    "prereg": ("prereg_admin.py", "List, confirm and change the pre-registered scoring decisions, with a record of who decided what and when"),
    "freeze-prereg": ("freeze_prereg.py", "Freeze (--write) or verify (--verify) the pre-registered scoring parameters"),
    "label-schemes": ("label_schemes.py", "Truth labels under the three labelling schemes (NCBI primary)"),
    "detect-dimers": ("detect_dimers.py", "Find (and optionally collapse) tandem-dimer truth plasmids"),
    "recommender-eval": ("evaluate_recommender.py", "Leave-one-study-out regret, gap closed and oracle-gap verdict"),
    "warning-eval": ("evaluate_warnings.py", "PPV, sensitivity and firing rate of each operational warning"),
    "contig-crosscheck": ("contig_crosscheck.py", "Independent alignment-free second scorer for the contig layer"),
    "amr-placement": ("score_amr_placement.py", "AMR gene copies placed on the right plasmid, by gene class"),
    "leave-taxon-out": ("leave_taxon_out.py", "Leave-one-genus/phylum-out regret; --confirm-holdout evaluates the holdout once"),
    "assembly-qc": ("assembly_qc_gate.py", "Flag mixed or contaminated assemblies before ranking (advisory)"),
    "flag-database-overlap": ("flag_database_overlap.py", "Screen truth genomes that may already be in a tool's database"),
    "flag-cohort-outliers": ("flag_cohort_outliers.py", "Advisory outlier flags for cohort assembly statistics"),
    "validate-truth-table": ("validate_truth_table.py", "Check a truth table against its reference before scoring"),
    "call-structural-variants": ("call_structural_variants.py", "Alignment-derived structural discordance calls"),
    "run-quast-diagnostics": ("run_quast_diagnostics.py", "Optional QUAST structural diagnostics"),
    "compare-scoring": ("compare_scoring_methods.py", "One-off BLASTN versus minimap2 scoring cross-check"),
    "audit-three-class-scoring": ("audit_three_class_scoring.py", "Check whether binary scoring hides a third class"),
    "alignment-accuracy": ("alignment_accuracy.py", "Identity, mismatch and indel rates and missing regions for one sample and tool"),
    "feature-preservation": ("feature_preservation.py", "Gene, replicon, mobility and AMR preservation and NGOC for one sample and tool"),
    "bin-quality": ("bin_quality.py", "High and medium quality bin yield, homogeneity and completeness for one sample and tool"),
    "mask-accuracy": ("mask_accuracy.py", "Blank accuracy rates where truth was polished with the benchmark's reads"),
    "merge-tables": ("merge_tables.py", "Merge per-run shard tables into one"),
    "performance-summary": ("performance_summary.py", "Runtime, memory, reliability, cost per plasmid and scaling per tool"),
    "irt-rank": ("irt_rank.py", "Rank posteriors from an additive tool-and-isolate model with study effects (exploratory)"),
    "rank-equivalence": ("rank_equivalence.py", "Pairwise verdicts against a practical margin: equivalent, better, ahead or undecided (exploratory)"),
    "attest": ("attest.py", "Create or verify a SHA-256 hash-chain attestation of a run's input and output files"),
    "truth-ledger": ("truth_ledger.py", "Summarise a truth evidence ledger: tiers, alternatives for a scorer, and reviewer agreement (kappa)"),
    "claims-ledger": ("claims_ledger.py", "Write or check docs/CLAIMS_LEDGER.md from config/claims_ledger.tsv (--check)"),
    "defect-injection": ("defect_injection.py", "Merge, split, chimera, drop and contaminant defects on one assembly: contained or collateral per tool"),
    "reproduce-check": ("reproduce_check.py", "Compare rebuilt result tables with the published ones, naming every difference (exit 1 on any)"),
    "real-record-review": ("real_record_review.py", "Who reviewed each committed real-run record, and may a tool be called real_binary_checked"),
    "dissim-exact": ("dissim_exact.py", "Exact repeat-aware dissimilarity beside the registered bin_dissimilarity: the search is split over independent components; the registered value is never replaced"),
    "cohort-run-kit": ("cohort_run_kit.py", "Prepare, never run, an independent-truth cohort: run plan, resumable run script, after-run script and the cluster-gate arithmetic"),
    "reproduction-kit": ("reproduction_kit.py", "One command an outside group runs to rebuild the evaluation-side analyses and compare them with recorded hashes; writes a pass/fail sheet"),
    "model-validation": ("model_validation_report.py", "Write or check (--check) docs/MODEL_VALIDATION.md: what each evaluation-side number means, its gates, and which models are withheld on the data that ships"),
    "model-ablation": ("model_ablation.py", "Shadow-mode matrix: each evaluation-side layer against the simplest baseline on the same labelled contigs, with the worst genus and an adds_value verdict from a cluster-bootstrap interval"),
    "feature-models": ("feature_model_comparison.py", "Compare the ridge baseline with naive Bayes and boosted stumps by leave-one-group-out AUC; a challenger is adopted only when its interval of improvement excludes zero"),
    "conformal-confidence": ("conformal_confidence.py", "A reference-free reliability bound calibrated on isolates with a reference: exact split-conformal quantile per stratum, backoff to a parent that passes, and a held-out coverage audit"),
    "repeat-depth": ("repeat_depth_decomposition.py", "Every integer copy assignment of a repeat that its read depth supports, with ranges, relative likelihoods and an underdetermined flag; checks a tool's own placement against depth"),
    "latent-class-tools": ("latent_class_tools.py", "Estimate how often each independent evidence family is wrong from the votes alone (Dawid-Skene), with a dependence test; withheld below the cluster gate"),
    "consensus-calibration": ("consensus_calibration.py", "How often each consensus tier is right, with cluster intervals, and out-of-fold calibrated probabilities validated leaving one genus out (withheld below the cluster gate)"),
    "calibration-simulation": ("calibration_tools.py", "Rerun the simulation that sets the isotonic-versus-Platt size gate, or check config/model_gates.tsv against the committed one (--check-gates)"),
    "selective-prediction": ("selective_prediction.py", "Log score, risk-coverage area and coverage at 95% and 99% precision for tools that emit scores"),
    "trivial-baseline": ("trivial_baseline.py", "Write rule-based baseline predictions in the normal tool output format so the ordinary scorer scores them"),
    "generalisation-curve": ("generalisation_curve.py", "Recovery by distance to the best PLSDB record, per tool, with the slope of recovery on distance"),
    "arm-gap": ("arm_gap.py", "Per-tool mean gap between two scores.tsv files with a cluster bootstrap interval (twin gap, database ablation)"),
    "boundary-classes": ("boundary_classes.py", "Sort truth-ledger replicons into headline and boundary, naming the reason for every exclusion"),
    "failure-causes": ("failure_causes.py", "Tag each failing truth plasmid with inferred causes (length filter, chimeric join, fragmentation, duplicates)"),
    "cost-estimate": ("cost_estimate.py", "Price the measured thread-hours per isolate with assumed rates and flag tools over a laptop's memory"),
    "epi-fidelity": ("epi_fidelity.py", "K-mer distance preservation (Spearman) and nearest-neighbour agreement between truth and reconstructed plasmids"),
    "holdout": ("holdout_governance.py", "Hash-chained access log, canary leak check and blind truth-audit packet (log-add, log-verify, leak-check, audit-packet)"),
    "tool-cards": ("tool_cards.py", "One row (and one markdown section) per tool, joined from the capability, installer and database registries"),
    "graph-eval": ("graph_eval.py", "Node-level and path-level scoring on a GFA, with a tool-free ceiling (represented fraction, connected components)"),
    "flow-posterior": ("flow_posterior.py", "Reference sampler: copy numbers of closed walks on a GFA, written as a posterior_graph file with switch entropy and abstention masks (experimental)"),
    "classifier-for-gplas": ("classifier_table_for_gplas.py", "Turn a contig classifier's calls (PlasmidEC, Platon, geNomad ...) into the table gplas2_external is seeded with, through the assembly graph, and record which tool seeded it so the consensus module counts gplas2_external as repeating that tool"),
    "derived-arm": ("derived_arm.py", "Keep the fused (consensus) methods out of scores.tsv (split) and show them beside the tools they are built from (summarise): no rank, no test"),
    "consensus-evaluate": ("consensus_evaluate.py", "Evaluate the fused (consensus) methods on a finished run, on a copy: make them from the recorded tool outputs, score them with stage 5, check no other score changed, and show them beside their parents (descriptive; exploratory below five isolates)"),
    "consensus-fuse": ("consensus_fuse.py", "One fused (consensus) prediction for one isolate from the recorded outputs of the tools that ran: consensus_k, consensus_k_rules or consensus_mob_gplas2 (what RUN_CONSENSUS_K=1 and the others do in stage 4)"),
    "consensus-evidence": ("consensus_evidence.py", "Do the tools repeat each other's evidence and do they make different mistakes: the shared assembly's identity by hash, how each tool's bins overlap the others', the tool-by-tool diversity of right and wrong calls, and a tier for every plasmid contig with bin diagnostics and a typical-size check, counting independent evidence families (descriptive; no score or rank changes)"),
    "pefr-audit": ("pefr_audit.py", "Evidence-fusion audit of each prediction for an isolate with no reference: six claims as states (supported, contradicted, prior only, shared only), identifiability, open alternatives, next steps, an ablation and a threshold sensitivity table (experimental, uncalibrated)"),
    "pefr-evidence": ("pefr_evidence.py", "PEFR stage 2 evidence for each prediction: GC-corrected depth and copy-number classes, per-junction likelihoods with sequence masks from the reads, and cross-isolate recurrence (experimental, descriptive)"),
    "pefr-posterior": ("pefr_posterior.py", "Five explanations of each prediction scored against each other (plasmid, chromosomal segment, chimeric join, collapsed or duplicated repeat, unsupported sequence) with abstention; `decoy-fdr` gives the target-decoy table on labelled predictions; `calibrate` learns weights and measures held-out calibration on labelled predictions (experimental, uncalibrated)"),
    "pefr-structure": ("pefr_structure.py", "PEFR stage 3: the graph-level cycle model (which repeat switches the reads can pair, which closed walks are locked or abstained), long-read bridges and Hi-C cohesion where those reads exist, and the conditional reconstruction that writes only locked walks bridged by separate data (experimental, descriptive)"),
    "pefr-training-data": ("pefr_training_data.py", "PEFR real data: fetch complete RefSeq genomes of several genera, split into plasmid and chromosome sequence by record header, never a benchmark cohort's assembly or BioSample; writes the label table `pefr-encoder train` reads (needs the network)"),
    "pefr-orthogonal-check": ("pefr_orthogonal_check.py", "PEFR real data: place a real isolate's contigs on its closed assembly and judge each long-read bridge as joining one molecule or crossing molecules (a check of the evidence, not a score)"),
    "pefr-encoder": ("pefr_encoder.py", "PEFR stage 3: a sequence-composition encoder trained on labelled plasmid and chromosome sequence and validated by leaving whole isolates out; `train` fits and validates, `score` adds a prior-only evidence row; no model is shipped (experimental)"),
    "pefr-export": ("pefr_export.py", "PEFR stage 4: equivalence_classes.json (locked core, abstained regions with their alternative walks, identifiability, next steps, posterior) and bandage_nodes.csv for every isolate with an assembly graph (descriptive)"),
    "pefr-inference": ("pefr_inference.py", "PEFR stage 4: the whole reference-free inference chain on one results folder in order (evidence, structure, audit, posterior, export; with --labels also calibration and the target-decoy table); experimental, descriptive, changes no score"),
    "pefr-panel": ("pefr_panel.py", "Seeded synthetic repeat panel: isolates with a repeat shared by chromosome and plasmids, known-wrong predictions, the whole PEFR chain, the identifiability check, a calibration run and, with --perturb N, the same predictions on thinner reads (software test, not evidence about real isolates)"),
    "posterior-graph-run": ("posterior_graph_run.py", "Stage 6 of a run, by hand: the posterior-graph track for every sample with an assembly graph (what RUN_POSTERIOR_GRAPH=1 does)"),
    "bin-scorecard": ("bin_scorecard.py", "Does each predicted plasmid bin make biological sense? Replicon, mobility, partition and toxin-antitoxin genes, chromosomal markers and copy-number spread per bin, for benchmark predictions or any FASTA you give it (descriptive, uncalibrated; never a score)"),
    "bin-scorecard-validate": ("bin_scorecard_validation.py", "How each rule of the per-bin check behaves against the truth on isolates with a reference: sensitivity, specificity and positive predictive value by size band, with isolate-resampled intervals and a guard against marker-labelled truth"),
    "alignment-gate-audit": ("alignment_gate_audit.py", "How much of each prediction the alignment-quality gate leaves out of the binning scores, and why: predicted bases kept, bases lost to the row-identity floor on alignments that cross a large gap, and truth bases covered if gap-compressed identity were used (a diagnostic; changes no score)"),
    "bin-scorecard-calibrate": ("bin_scorecard_calibrate.py", "Sweep each numeric threshold of the per-bin check over the values the cohort produced and report sensitivity, specificity and Youden's J against the truth, with a PROPOSAL row per threshold (never applied; too_few when the cohort is small)"),
    "replicon-cooccurrence": ("replicon_cooccurrence.py", "Count which replicon types sit together on one complete plasmid in the MOB-suite database and write config/replicon_cooccurrence.tsv (data-derived, with the database checksum and the thresholds)"),
    "maintenance-hmm": ("maintenance_hmm.py", "Partition and toxin-antitoxin genes without Bakta or Prokka: `fetch` downloads and verifies the Pfam family HMMs, `search` runs prodigal and hmmsearch on a FASTA"),
    "posterior-graph-validate": ("posterior_graph.py", "Check a posterior_graph JSON against the contract and, with --gfa, against the assembly graph"),
    "posterior-graph-score": ("posterior_graph_score.py", "Score posterior_graph files: junction calibration, selective accuracy and an identifiability-stratified table with abstention gates (experimental)"),
    "export-definition": ("export_definition.py", "Write a run as a plain JSON benchmark definition (datasets, methods, metrics, results, data id)"),
    "blind-release": ("blind_release.py", "Release aggregate scores from a hidden-truth run after checking the log, the frozen version, the cap, the isolate minimum and a canary"),
    "validate-reference-materials": ("validate_reference_materials.py", "Check a reference-material truth table (columns, topology, positive lengths, two different technologies, no repeats)"),
    "smoke": ("smoke_check.py", "Run tools validate for one tool and the offline demo, with PASS or FAIL and the time of each step"),
    "ladder": ("reconstruction_ladder.py", "Per plasmid correctness level L0 to L4, chimera and split classes, and payload-weighted recovery as a sensitivity range"),
    "truth-uncertainty": ("truth_uncertainty.py", "Per tool: point, core, inside and outside the confident tier, and the lowest and highest score over every plausible reading of the contested replicons"),
    "plasmid-lineage": ("plasmid_lineage.py", "Group truth plasmids by shared k-mers; write lineage weights and a sample-level cluster file the resampling reads"),
    "difficulty-model": ("difficulty_model.py", "Per-tool logistic model of recovery on plasmid features with leave-one-sample-out AUC; advisory only above the AUC floor"),
    "claim-tiers": ("claim_tiers.py", "Attach a claim tier and its evidence to each plan analysis; refuse structural support from k-mer or alignment evidence"),
    "baseline-skill": ("baseline_skill.py", "Per tool: skill = (tool - best baseline) / (1 - best baseline) per sample, averaged by study, with an interval from 5 clusters"),
    "boundary-stratum": ("boundary_stratum.py", "Per tool and boundary class: replicons scored, recovered, share recovered, with headline and boundary roll-ups"),
    "class-agreement": ("class_agreement.py", "Per tool and feature kind: exact label agreement, label recall and precision, and the share typed with another plasmid's label"),
    "deposition-split": ("deposition_split.py", "Per tool: recovery before and after the database release (or one common cutoff), and the gap"),
    "cite": ("cite.py", "Print the citation block for a run: the release and DOI, the cohort lock, the run's versions and the neutrality statement"),
    "irt-calibration": ("irt_calibration.py", "Simulate cohorts of 5, 10 and 20 clusters and report how often each interval covers the true tool ability"),
    "adaptive-design": ("adaptive_design.py", "Rank candidate isolates for sequencing by the predicted gap on uncertain tool pairs, preferring new clusters"),
    "ledger-readings": ("ledger_readings.py", "Re-score every tool through the unchanged scorer with each contested replicon labelled plasmid or not; write a variants table truth-region reads"),
    "digital-twin": ("digital_twin.py", "Build a simulated twin of each real isolate with its own reference, truth, measured depth, read length and plasmid copy numbers"),
    "plan-analyses": ("plan_analyses.py", "Run the plan's descriptive analyses a finished run has inputs for; write what ran, was skipped (with the reason) or failed"),
    "outbreak-linkage": ("outbreak_linkage.py", "Per tool: true and false links and missed links against the outbreak truth, with the oracle that applies the same rule to the truth sequences"),
    "cluster-sensitivity": ("cluster_sensitivity.py", "Per tool: the interval under the study clusters beside the interval under the plasmid-lineage clusters, and the ratio of their widths"),
    "plasmid-transport": ("plasmid_transport.py", "Per tool: the minimum cost of turning the reconstructed records into the truth plasmids, moving bases at their k-mer Jaccard distance (experimental)"),
    "right-of-reply": ("right_of_reply.py", "Open a reply round with a fixed results hash and per-tool packets, record replies in a hash-chained log, show status and check whether publication is allowed (proposed policy)"),
    "hypothesis-tests": ("hypothesis_tests.py", "Judge H8, H9 and H10 from their own evidence into supported, not_supported or not_assessable (proposed, not registered)"),
    "power-analysis": ("power_analysis.py", "Minimum detectable difference and clusters needed per tool pair"),
    "truth-region": ("truth_region.py", "How far a tool's score and a pair's order move across the plausible truths and scoring settings"),
    "metric-axioms": ("metric_axioms.py", "Which sensible properties the NMI, VI and ARI bin-agreement metrics keep, with counterexamples"),
    "metamorphic-audit": ("metamorphic_audit.py", "Does a tool give the same answer when contig order, strand, names, threads or a rerun change?"),
    "scenario-tags": ("scenario_tags.py", "Tag isolates by scenario and report performance per scenario"),
    "composite-score": ("composite_score.py", "Optional five-dimension composite with gates and weight sensitivity"),
    "compare-runs": ("compare_runs.py", "Compare repeated runs for reproducibility"),
    "simulate-validation": ("simulate_validation.py", "Check by simulation that the intervals and tests are calibrated (smoke or full)"),
    "characterise-dataset": ("characterise_dataset.py", "One table of every isolate's characteristics, each marked knowable without a reference or not"),
    "truth-marker-overlap": ("truth_marker_overlap.py", "Which tools share a database with the truth's marker evidence"),
    "truth-exclusion-sensitivity": ("truth_exclusion_sensitivity.py", "The headline F1 with and without the evidence-based truth exclusion"),
    "database-provenance": ("database_provenance.py", "Tool and database provenance table (collect), or the checksum of a database (checksum PATH)"),
}


def build_parser():
    """The complete command-line interface. `plasbench ui` renders a form for every command from this parser,
    so the window and the command line can never disagree about what a command accepts."""
    parser = argparse.ArgumentParser(
        prog="plasbench",
        description="PlasBench: benchmark plasmid-reconstruction tools against complete references.",
        epilog="Examples:\n"
               "  plasbench install-conda\n"
               "  plasbench upgrade                 (latest release; also: Set up this computer > Updates in the window; --archive FILE installs a downloaded release)\n"
               "  plasbench ui --tab                (open the window in a normal browser tab)\n"
               "  plasbench desktop-icon            (put the PlasBench icon on the desktop; --remove undoes it)\n"
               "  plasbench picker-check            (why does Browse not open the folder window? PASS or FAIL per step)\n"
               "  bash install_latest.sh --archive plasbench-<version>.tar.gz   (install a downloaded release with no network)\n"
               "  plasbench runtime use docker      (run the tools in a container instead of conda; `plasbench runtime check` tests it)\n"
               "  plasbench check --yes\n"
               "  plasbench install-tools core\n"
               "  plasbench install-tools all\n"
               "  plasbench ui                      (the same, in a window)\n"
               "  plasbench demo\n"
               "  plasbench run --cohort public-v1 --threads 8\n"
               "  plasbench run --samples samples.tsv --threads 8\n"
               "  plasbench run --mode metagenomics --samples meta_samples.tsv --predictions-dir predictions_meta --results-dir results_meta\n"
               "  plasbench run --mode meta --cohort bmock12 --predictions-dir predictions_meta --results-dir results_meta\n"
               "  plasbench metagenomics validate --manifest meta_samples.tsv\n"
               "  plasbench materialize-meta-bmock12 --out-dir data/metagenomics\n"
               "  plasbench validate-orthogonal-evidence --evidence evidence.tsv --out results/orthogonal_validation.summary.json\n"
               "  plasbench run --cohort public-v1 --write-script run_public_v1.sh\n"
               "  plasbench run 3 4 5 6 --platon off --assembler unicycler\n"
               "  plasbench select-candidates --scores results/scores.tsv --samples config/accessions.tsv --results-dir results --out-prefix results/benchmark\n"
               "  plasbench reconstruct --sample new_isolate_01 --sra SRR12345678\n"
               "  plasbench metagenomics validate --manifest meta_samples.tsv\n"
               "  plasbench report --results-dir results\n"
               "\n"
               "Run 'plasbench docs' for the full guide, or 'plasbench docs --topic TOPIC'\n"
               "for one section (see --topic choices on 'plasbench docs --help').",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"plasbench {__version__}")
    parser.add_argument("--project-root", type=project_root, default=None,
                        help="The PlasBench folder. Default: the current folder (or a parent), else PLASBENCH_HOME, the folder recorded at install time, the folder this program was "
                             "installed from, or ~/PlasBench; the one used is named when it is not the current folder.")
    sub = parser.add_subparsers(dest="command", required=True)
    from . import cmd_hpc
    cmd_hpc.register(sub)
    ui_parser = sub.add_parser(
        "ui", help="Open the PlasBench window: set up, add tools, run benchmarks and read results without the command line.")
    ui_parser.add_argument("--port", type=int, default=8770, help="Local port (default 8770; the next free one is used).")
    ui_parser.add_argument("--no-browser", action="store_true", help="Print the address instead of opening a window.")
    ui_parser.add_argument("--tab", action="store_true",
                           help="Open the page in a normal browser tab instead of an app-style window.")
    ui_parser.add_argument("--new-instance", action="store_true",
                           help="Start another server even if a PlasBench window is already running for this folder.")
    ui_parser.add_argument("--port-wait", type=float, default=0.0, help=argparse.SUPPRESS)       # a restart's replacement waits this long for the old server's port
    ui_parser.add_argument("--handoff-file", default="", help=argparse.SUPPRESS)                  # created just before it binds: the old server releases its port then
    git_parser = sub.add_parser(
        "install-git",
        help="Install Git (optional): Git for Windows with Git Bash on Windows, conda-forge git elsewhere.")
    git_parser.add_argument("--force", action="store_true", help="Install even if git is already found.")
    git_parser.add_argument("--dry-run", action="store_true", help="Only say what would be done.")
    state_parser = sub.add_parser(
        "ui-state",
        help="Say which PlasBench the window runs: version and folder of the running program, every installed copy, the PlasBench folder, and the running window's state (paste it when asking for help).")
    state_parser.add_argument("--json", action="store_true", help="Print the evidence as JSON.")
    stop_parser = sub.add_parser(
        "stop",
        help="End every PlasBench window server of this user on this computer (safety net for stale windows and servers); runs keep going unless --runs.")
    from . import stopall
    stopall.add_arguments(stop_parser)
    report_issue_parser = sub.add_parser(
        "issue-report",
        help="Print one ready-to-paste block for a GitHub issue: versions, computer, Docker, the study's run status and the last lines of its logs, with secrets, e-mail and IP addresses and your user name removed.")
    report_issue_parser.add_argument("--study", help="The study to describe (default: the most recently updated study).")
    report_issue_parser.add_argument("--out", metavar="FILE", help="Also write the report to this file (to attach or paste).")
    report_issue_parser.add_argument("--include-logs", type=int, default=60, metavar="N", help="How many last lines of each log to include (default 60; 0 leaves logs out).")
    report_issue_parser.add_argument("--net", action="store_true", help="Also test which online services can be reached (the only part that uses the network).")
    report_issue_parser.add_argument("--hostname", action="store_true", help="Keep this computer's name in the report (it is removed by default).")
    report_issue_parser.add_argument("--open", action="store_true", help="Open the GitHub new-issue form in your browser with the version and a short summary filled in.")
    report_issue_parser.add_argument("--title", help="With --open: the issue title to fill in (default: a template sentence to complete).")
    peap_parser = sub.add_parser(
        "peap",
        help="PlasBench Early Access Pilot helpers: `peap pack` zips a study's full results and logs (redacted, path columns dropped) for your return; "
             "`peap draw` gives your personal 3 to 10 isolates for the optional task T7.",
        description="pack: one zip, peap_return_<ID>.zip, of the study's results/ and logs/ folders, your return files and the environment, with secrets, e-mail, "
                    "your user name and file-path columns removed and a manifest of every file; nothing is uploaded. draw: a reproducible personal sample sheet "
                    "from the pool the owner supplied, never an excluded isolate and never one drawn for another participant. Guide: docs/initiative/peap/PILOT_GUIDE.md.")
    from . import peap as peap_cli
    peap_cli.add_arguments(peap_parser)
    from . import ai_cli
    ai_cli.add_parsers(sub)
    from . import cmd_parity
    cmd_parity.register(sub)       # settings, setup/doctor, databases, study, workspace, runs, cohorts, computer, explain, troubleshoot (plasbench/cmd_parity.py)
    icon_parser = sub.add_parser(
        "desktop-icon",
        help="Put a PlasBench icon on the desktop and in the applications/Start menu; clicking it starts PlasBench.")
    icon_parser.add_argument("--remove", action="store_true", help="Remove the PlasBench icons instead.")
    icon_parser.add_argument("--no-desktop", action="store_true",
                             help="Only the applications/Start menu entry, not an icon on the desktop.")
    picker_parser = sub.add_parser(
        "picker-check",
        help="Check step by step why Browse does or does not open this computer's own folder window (WSL, Windows, macOS, Linux, Docker); prints PASS or FAIL per step.")
    picker_parser.add_argument("--interactive", action="store_true",
                               help="Leave the folder window open so you can choose a folder; prints the path that comes back.")
    picker_parser.add_argument("--seconds", type=int, default=2, help="How long the self-test leaves its window open before closing it (default 2).")
    picker_parser.add_argument("--json", action="store_true", help="Print the report as JSON.")
    runtime_parser = sub.add_parser(
        "runtime",
        help="Choose where PlasBench's tools run, conda or Docker: status, use, check, doctor, pull, build.",
        description="status: the current choice and what Docker looks like.  use conda|docker: save the choice (PLASBENCH_RUNTIME in config/local.env).  "
                    "check: step-by-step self-test of Docker (PASS or FAIL per step).  doctor: the Docker engine health checks with evidence and a plan (exit 0 healthy, 3 problems).  pull: get the published image.  build: build the image from this folder's Dockerfile "
                    "(when it cannot be pulled).  Guide: docs/USER_GUIDE.md, 'Choosing where tools run'.")
    runtime_parser.add_argument("action", nargs="?", choices=("status", "use", "check", "doctor", "pull", "build"), default="status", help="What to do (default: status).")
    runtime_parser.add_argument("choice", nargs="?", choices=("conda", "docker", "apptainer", "singularity"), help="With `use`: conda, docker or apptainer (alias singularity).")
    runtime_parser.add_argument("--yes", action="store_true", help="Agree to a pull or build without asking.")
    runtime_parser.add_argument("--rebuild", action="store_true", help="With `build`: build again even if an image of this version exists.")
    runtime_parser.add_argument("--json", action="store_true", help="Print status, check or doctor as JSON.")
    demo_parser = sub.add_parser("demo", help="Run the offline synthetic scoring and report demo.")
    demo_parser.add_argument("--open-report", action="store_true",
                             help="Open the completed demo report in your browser without asking.")
    demo_parser.add_argument("--no-report-prompt", action="store_true",
                             help="Do not ask whether to open the demo report when it finishes; just print its path.")
    open_report_parser = sub.add_parser("open-report", help="Open a completed HTML report in the default browser.")
    open_report_group = open_report_parser.add_mutually_exclusive_group(required=True)
    open_report_group.add_argument("--report", type=Path, help="Path to benchmark.report.html.")
    open_report_group.add_argument("--results-dir", type=Path,
                                   help="Results directory containing benchmark.report.html.")
    report_pdf_parser = sub.add_parser("report-pdf", help="Export a completed HTML report to a PDF with headless Edge or Chrome.")
    report_pdf_group = report_pdf_parser.add_mutually_exclusive_group(required=True)
    report_pdf_group.add_argument("--report", type=Path, help="Path to benchmark.report.html.")
    report_pdf_group.add_argument("--results-dir", type=Path, help="Results directory containing benchmark.report.html.")
    report_pdf_parser.add_argument("--out", type=Path, help="PDF to write (default: next to the report, same name with .pdf).")
    regen_parser = sub.add_parser(
        "regenerate-visuals", aliases=["rebuild-report"],
        help="Rebuild the per-sample files the report's figures need (alignments, truth tables, read QC) in an old or published results folder.")
    regen_parser.add_argument("results_dir", type=Path, help="The finished run's results folder.")
    regen_parser.add_argument("--data-dir", type=Path, help="The run's data folder (reference FASTAs, truth tables, reads); needed for what the results folder did not keep.")
    regen_parser.add_argument("--cohort", type=Path, help="The cohort or sample-sheet TSV of the run (same as --samples).")
    regen_parser.add_argument("--samples", type=Path, help="The sample-sheet TSV of the run.")
    regen_parser.add_argument("--only", help="Comma-separated parts to rebuild: truth, paf, alignments, truth-features, qc, keep (default: all of these; scores is never rebuilt here).")
    regen_parser.add_argument("--predictions-dir", type=Path,
                              help="The original results folder, when this one did not keep the predictions; they are checked against scores.tsv before use.")
    regen_parser.add_argument("--dry-run", action="store_true", help="Only say which sections are missing, which files cause it and which can be rebuilt; write nothing.")
    regen_parser.add_argument("--yes", action="store_true", help="Rebuild without asking first.")
    regen_parser.add_argument("--force", action="store_true", help="Rebuild files that are already present (never scores.tsv or the benchmark.* tables).")
    regen_parser.add_argument("--report", action="store_true", help="Rebuild the HTML report afterwards (plasbench report on this folder).")
    regen_parser.add_argument("--json", action="store_true", help="Print the result as JSON.")
    check_results_parser = sub.add_parser(
        "check-results", help="Say which report sections a finished results folder can draw, and which missing files stop the rest.")
    check_results_parser.add_argument("results_dir", type=Path, help="The finished run's results folder.")
    check_results_parser.add_argument("--data-dir", type=Path, help="The run's data folder, if it is still available.")
    check_results_parser.add_argument("--cohort", type=Path, help="The cohort or sample-sheet TSV of the run (same as --samples).")
    check_results_parser.add_argument("--samples", type=Path, help="The sample-sheet TSV of the run.")
    check_results_parser.add_argument("--json", action="store_true", help="Print the result as JSON.")
    for status_name, status_help in (
            ("status", "Show what a run is doing now: stage, isolate and step, for how long, CPU and memory, progress so far, and plain hints when it looks stuck."),
            ("diagnose", "Like status, plus the busiest processes of the run: use it when a run seems stuck.")):
        status_parser = sub.add_parser(status_name, help=status_help)
        status_group = status_parser.add_mutually_exclusive_group()
        status_group.add_argument("--study", help="The study whose run to inspect (default: the most recently updated study).")
        status_group.add_argument("--results-dir", type=Path, help="A results folder to inspect (its run_events.jsonl and .run.lock are read).")
        status_parser.add_argument("--json", action="store_true", help="Print the summary as JSON, for scripts and the window.")
        status_parser.add_argument("--watch", type=int, metavar="SECONDS", help="Repeat every SECONDS until you press Ctrl+C.")
        status_parser.add_argument("--exit-code", action="store_true", help="Exit 0 finished clean, 1 failed or finished with warnings, 2 running, 3 stale or unknown (for job scripts).")
        status_parser.add_argument("--all", action="store_true", help="One line per study, with the same exit-code rule (worst wins).")
    profile_parser = sub.add_parser(
        "profile-run",
        help="Where did the time of a run go: a per-stage, per-step and per-isolate table, the time the computer was asleep, and the five biggest costs with a plain suggestion for each.")
    profile_group = profile_parser.add_mutually_exclusive_group()
    profile_group.add_argument("--study", help="The study whose run to profile (default: the most recently updated study).")
    profile_group.add_argument("--results-dir", type=Path, help="A results folder to profile (its run_events.jsonl is read; ../logs and the study's data folder are used when present).")
    profile_parser.add_argument("--data-dir", type=Path, help="The data folder (default: the study's).")
    profile_parser.add_argument("--json", action="store_true", help="Print the profile as JSON.")
    profile_parser.add_argument("--summary", action="store_true", help="Only the short 'time spent' lines.")
    sub.add_parser("test", help="Run the complete offline regression suite.")
    net_parser = sub.add_parser(
        "net", help="Check which online services this computer can reach (NCBI, ENA, GitHub, conda, ...) and what to do when one is not.")
    net_parser.add_argument("--service", action="append", default=[], metavar="NAME",
                            help="Check only this service (repeatable; names are in config/network_services.tsv). Default: all.")
    net_parser.add_argument("--json", action="store_true", help="Print the answer as JSON, for scripts and the window.")
    bench_parser = sub.add_parser(
        "net-bench", help="Measure how fast ENA delivers to this computer with 1, 4, 8 and 16 connections (small time-boxed ranges, nothing saved) and recommend ENA_MAX_CONNECTIONS.")
    bench_parser.add_argument("--run", default="SRR36114699", help="The ENA run whose first FASTQ file is read (default SRR36114699).")
    bench_parser.add_argument("--url", help="A file URL that honours HTTP Range, instead of looking one up.")
    bench_parser.add_argument("--mib", type=float, default=32.0, help="MiB fetched per setting (default 32).")
    bench_parser.add_argument("--seconds", type=float, default=20.0, help="Time limit per setting (default 20).")
    bench_parser.add_argument("--settings", default="1,4,8,16", help="Connection counts to try (default 1,4,8,16; at most 16).")
    bench_parser.add_argument("--json", action="store_true", help="Print the result as JSON.")
    upgrade_parser = sub.add_parser(
        "upgrade",
        help="Download the latest release and reuse this install's shared reads and databases.",
    )
    upgrade_parser.add_argument("--yes", action="store_true", help="Pass --yes to the new release installer.")
    upgrade_parser.add_argument("--refresh-tools", action="store_true",
                                help="Also refresh Conda packages/tools; normally unnecessary and may download channel indexes.")
    upgrade_parser.add_argument("--check-only", action="store_true",
                                help="Only say whether a newer release exists (asks GitHub; nothing is downloaded or changed).")
    upgrade_parser.add_argument("--version", metavar="X.Y.Z",
                                help="Install this exact release instead of the latest. An older one is a deliberate downgrade and is announced as such.")
    upgrade_parser.add_argument("--archive", metavar="FILE",
                                help="Install a release file you already downloaded (plasbench-<version>.tar.gz, with its .sha256 beside it). Needs no internet.")
    upgrade_parser.add_argument("--rollback", action="store_true",
                                help="Go back to the release this folder had before the last update (a copy is kept in .plasbench-rollback/). Needs no internet.")
    check_parser = sub.add_parser(
        "check",
        help="Check configured runtime dependencies (tools and databases); offers to install what's missing.",
    )
    check_parser.add_argument("--yes", action="store_true",
                              help="Install missing tools/databases without an interactive confirmation prompt.")
    check_parser.add_argument("--with-addons", metavar="NAME[,NAME]", default="",
                              help="Also check and install these optional add-on tools: any folder of tools.d/available (for example hyasp,gplascc) and plsmd. "
                                   "They are installed, not switched on for a run (use `plasbench run --tool NAME`). Default: none (the SETUP_ADDONS setting).")
    local_parser = sub.add_parser("init-local",
                                  help="Set up one of your own isolates: file layout, truth-table template, sheet row.")
    local_parser.add_argument("--sample", required=True, help="Sample id; becomes the directory name.")
    local_parser.add_argument("--reads-1", required=True, help="Forward reads (gzipped FASTQ).")
    local_parser.add_argument("--reads-2", required=True, help="Reverse reads (gzipped FASTQ).")
    local_parser.add_argument("--reference", help="Complete assembly FASTA for this isolate (the ground truth).")
    local_parser.add_argument("--sequence-report", help="NCBI sequence_report.jsonl, if you have one.")
    local_parser.add_argument("--data-dir", type=Path,
                              help="Where sample directories live (default: the configured shared data directory).")
    local_parser.add_argument("--samples", default="config/local.tsv", help="Sample sheet to create or append to.")
    local_parser.add_argument("--prefix", help="Read filename prefix (default: the sample id).")
    local_parser.add_argument("--accession", default="LOCAL", help="assembly_accession column value.")
    local_parser.add_argument("--link", choices=("copy", "symlink", "hardlink"), default="copy",
                              help="How to place the input files (default: copy).")
    local_parser.add_argument("--force", action="store_true", help="Overwrite an existing truth.tsv.")
    local_parser.add_argument("--long-reads", help="Nanopore or PacBio reads of this isolate (gzipped FASTQ), placed as long_reads.fastq.gz for the long-read and hybrid tools.")
    local_parser.add_argument("--truth-independent-of-long-reads", action="store_true",
                              help="Say the reference was NOT built from --long-reads (a different run or platform). Without it, long-read and hybrid tools skip the isolate.")

    scan_parser = sub.add_parser(
        "scan-isolates",
        help="Point at ONE folder: find each isolate's paired reads and complete reference in it (changes nothing unless --write-sheet).",
        description="Looks through FOLDER and its sub-folders for paired FASTQ reads, reference genomes, sequence reports and truth tables, and shows what it "
                    "would use for each isolate, how sure it is and what needs your attention. Exit code 0: every isolate is complete; 3: some need attention. "
                    "With --write-sheet the complete ones are placed exactly as init-local would. Guide: docs/USER_GUIDE.md, 'Add isolates from a folder'. See also `plasbench intake scan/stage`, the sheet-first route to the same placement (docs/INPUT_GUIDE.md).")
    scan_parser.add_argument("folder", type=Path, help="The folder to look through (sub-folders are searched).")
    scan_parser.add_argument("--json", action="store_true", help="Print the full result as JSON instead of a table.")
    scan_parser.add_argument("--max-depth", type=int, default=6, help="How many folder levels down to look (default 6).")
    scan_parser.add_argument("--max-files", type=int, default=200000, help="Stop after this many files (default 200000).")
    scan_parser.add_argument("--write-sheet", metavar="SHEET", help="Also place the isolates and write/append this sample sheet (for example config/local.tsv), through the same code as init-local.")
    scan_parser.add_argument("--data-dir", type=Path, help="Where sample directories live (default: the configured shared data directory).")
    scan_parser.add_argument("--link", choices=("copy", "symlink", "hardlink"), default="copy", help="How to place the input files with --write-sheet (default: copy).")
    scan_parser.add_argument("--yes", action="store_true", help="With --write-sheet, also place isolates that only need review (never ones with an error).")

    intake_parser = sub.add_parser(
        "intake",
        help="Your own isolates: write a sheet template, find isolates in a folder, place them, and quick-test that PlasBench can use them.",
        description="template: write a sheet to fill in.  scan FOLDER...: find isolates (changes nothing).  stage FOLDER...: place them and write the sheet.  "
                    "check [--fix]: open every file the way a run will. Guide: docs/INPUT_GUIDE.md",
    )
    intake_parser.add_argument("action", choices=("template", "scan", "stage", "check"), help="What to do.")
    intake_parser.add_argument("intake_args", nargs=argparse.REMAINDER, help="Arguments of that action (try: plasbench intake scan --help).")

    cohort_parser = sub.add_parser("validate-cohort", help="Validate a cohort schema or verify its NCBI-linked pairs.")
    cohort_parser.add_argument("--samples", type=Path, required=True, help="Cohort TSV to validate.")
    cohort_parser.add_argument("--online", action="store_true", help="Verify NCBI assembly/SRA linkage and library metadata.")
    cohort_parser.add_argument("--email", help="Contact email sent to NCBI E-utilities.")
    cohort_parser.add_argument("--api-key", help="NCBI API key; defaults to NCBI_API_KEY when omitted.")
    cohort_parser.add_argument("--workers", type=int, help="Parallel NCBI verifications with --online (default 1; 4 is safe with an API key).")
    cohort_parser.add_argument("--write-lock", type=Path, help="Write NCBI verification evidence as JSON; requires --online.")
    cohort_parser.add_argument("--verify-lock", type=Path, help="Require a verification lock that matches the cohort TSV.")
    cohort_parser.add_argument("--ledger", type=Path, help="cohorts/accepted_accessions.tsv (build-ledger); "
                                                            "rejects a row whose BioSample is already in a prior released cohort.")
    panels_parser = sub.add_parser("panels", help="List, validate, or lock versioned public benchmark-panel releases.")
    panels_sub = panels_parser.add_subparsers(dest="panels_action", required=True)
    panels_sub.add_parser("list", help="List the registered panel releases and validation state.")
    panel_validate = panels_sub.add_parser("validate", help="Check a panel manifest, cohort sheet, strata, and immutable file lock.")
    panel_validate.add_argument("manifest", nargs="?", type=Path, help="panel.json; omit to validate all releases under cohorts/panels.")
    panel_validate.add_argument("--no-lock", action="store_true", help="Allow an unlocked candidate while curating; never a release check.")
    panel_validate.add_argument("--online", action="store_true", help="Also check that the cited sources answer (needs the internet).")
    panel_draft = panels_sub.add_parser("draft", help="Start a new candidate release from an existing one, with its selection and limitations reports.")
    panel_draft.add_argument("manifest", type=Path, help="An existing panel.json")
    panel_draft.add_argument("release", help="The new version, for example 1.1.0")
    panel_lock = panels_sub.add_parser("lock", help="Write the SHA-256 lock for a reviewed public_regression release (only once).")
    panel_lock.add_argument("manifest", type=Path, help="panel.json to lock")
    submission_parser = sub.add_parser("submission", help="Create, validate, package or submit an external benchmark result bundle.")
    submission_sub = submission_parser.add_subparsers(dest="submission_action", required=True)
    submission_validate = submission_sub.add_parser("validate", help="Validate manifest, panel membership, sample accounting, and output hashes.")
    submission_validate.add_argument("manifest", type=Path, help="submission.json inside the bundle directory")
    submission_validate.add_argument("--bundle-dir", type=Path, help="Bundle root (default: the manifest's directory).")
    submission_validate.add_argument("--panel", type=Path, required=True, help="The matching versioned panel.json release.")
    submission_validate.add_argument("--out", type=Path, help="Also write the JSON report (for example validation.json).")
    submission_validate.add_argument("--json", action="store_true", help="Print the JSON report instead of the plain summary with fixes.")

    def add_submission_profile(command_parser):
        command_parser.add_argument("--results-dir", type=Path, help="Results folder of the finished run.")
        command_parser.add_argument("--tool", help="Tool ID as it appears in the run (for example mob_recon).")
        command_parser.add_argument("--tool-source", help="commit:<hash>, release:<tag> or container:<image>@sha256:<digest>.")
        command_parser.add_argument("--tool-version", help="Default: the version the run recorded.")
        command_parser.add_argument("--output-unit", help="Only for a tool that is not built in.")
        command_parser.add_argument("--license", help="License of the submitted files (required to publish), for example CC-BY-4.0.")
        command_parser.add_argument("--contact", help="Public contact for the submission.")
        command_parser.add_argument("--citation", help="How to cite the tool or the run.")
        command_parser.add_argument("--database", action="append", help="ID=VERSION=SHA256 of a database the tool used (repeatable).")
        command_parser.add_argument("--param", action="append", help="NAME=VALUE of a non-default tool parameter (repeatable).")
        command_parser.add_argument("--selection-rule", help="How the samples were chosen.")
        command_parser.add_argument("--submission-id", help="Default: made from the tool, panel and time.")
        command_parser.add_argument("--profile", dest="submission_profile", type=Path, help="JSON file holding these options, to reuse them.")

    submission_create = submission_sub.add_parser("create", help="Make a bundle from a finished run: predictions, checksums and run details, then validate it.")
    submission_create.add_argument("--panel", type=Path, required=True, help="The panel.json release the run evaluated.")
    submission_create.add_argument("--out", type=Path, help="New bundle folder (default: submissions/<tool>-<panel>-<time>).")
    add_submission_profile(submission_create)
    submission_offering = submission_sub.add_parser("offer", help="What a finished run could contribute, how to protect data, and how to submit it. Sends nothing.")
    submission_offering.add_argument("--results-dir", type=Path, help="The run's results folder (default: results).")
    submission_offering.add_argument("--json", action="store_true", help="Print the answer as JSON.")
    submission_package = submission_sub.add_parser("package", help="Zip an accepted bundle. Nothing is sent anywhere.")
    submission_package.add_argument("manifest", type=Path, help="submission.json inside the bundle directory")
    submission_package.add_argument("--panel", type=Path, required=True, help="The matching versioned panel.json release.")
    submission_package.add_argument("--out", type=Path, help="Archive to write (default: next to the bundle folder).")
    submission_submit = submission_sub.add_parser("submit", help="Show what would become public, then (after you confirm) open a GitHub pull request on the submissions repository.")
    submission_submit.add_argument("manifest", type=Path, nargs="?", help="An existing bundle's submission.json; omit to create one from --results-dir.")
    submission_submit.add_argument("--panel", type=Path, required=True, help="The matching versioned panel.json release.")
    submission_submit.add_argument("--out", type=Path, help="Bundle folder to create (with --results-dir).")
    submission_submit.add_argument("--repo", help="Submissions repository, owner/name (default: PLASBENCH_SUBMISSION_REPO).")
    submission_submit.add_argument("--yes", action="store_true", help="Publish without asking: you have checked what becomes public.")
    submission_submit.add_argument("--dry-run", action="store_true", help="Show what would be published and stop.")
    add_submission_profile(submission_submit)
    submission_ingest = submission_sub.add_parser("ingest", help="Verify a bundle or .zip and keep a read-only copy in an intake archive, with duplicate detection.")
    submission_ingest.add_argument("source", type=Path, help="submission.json, or a .zip of a bundle")
    submission_ingest.add_argument("--panel", type=Path, required=True, help="The matching versioned panel.json release.")
    submission_ingest.add_argument("--archive", type=Path, help="Intake archive folder (default: submissions/archive).")
    submission_ingest.add_argument("--trust-history", action="store_true", help="Restore the states carried by an export of your own archive.")
    submission_ingest.add_argument("--actor", help="Who is taking it in (recorded in its history).")
    submission_add = submission_sub.add_parser("add", help="Curator: add a Zenodo record or a zip sent to you to your checkout of the submissions repository.")
    submission_add.add_argument("source", help="A submission .zip, or a Zenodo version DOI or record address.")
    submission_add.add_argument("--checkout", type=Path, required=True, help="Your clean checkout of the submissions repository.")
    submission_add.add_argument("--submitter", required=True, help="Public name of who made the results.")
    submission_add.add_argument("--permission-confirmed", action="store_true", help="You hold the contributor's permission to publish under the stated license.")
    submission_add.add_argument("--received-via", choices=("email", "other"), help="How a file reached you (default: other).")
    submission_add.add_argument("--file", help="Which .zip of a Zenodo record, when it holds several.")
    submission_add.add_argument("--archive", type=Path, help="Intake archive folder (default: submissions/archive).")
    submission_add.add_argument("--open-pr", action="store_true", help="Also commit, push and open the pull request, after confirmation.")
    submission_add.add_argument("--yes", action="store_true", help="With --open-pr: do not ask.")
    submission_state = submission_sub.add_parser("state", help="Change an archived submission's state, recording who and why.")
    submission_state.add_argument("submission_id")
    submission_state.add_argument("--to", required=True, help="schema_valid, provenance_incomplete, scientifically_ineligible, scored_private, published, withdrawn")
    submission_state.add_argument("--actor", required=True)
    submission_state.add_argument("--reason", required=True)
    submission_state.add_argument("--archive", type=Path, help="Intake archive folder (default: submissions/archive).")
    submission_list = submission_sub.add_parser("list", help="List archived submissions and their states; --write-doc writes the public listing of published ones.")
    submission_list.add_argument("--archive", type=Path, help="Intake archive folder (default: submissions/archive).")
    submission_list.add_argument("--write-doc", action="store_true", help="Write LISTING.md in the archive (published submissions only).")
    submission_export = submission_sub.add_parser("export", help="Zip an archived submission with its history.")
    submission_export.add_argument("submission_id")
    submission_export.add_argument("--out", type=Path, required=True)
    submission_export.add_argument("--archive", type=Path, help="Intake archive folder (default: submissions/archive).")
    submission_score = submission_sub.add_parser("score", help="Recompute scores for a bundle's predictions against the reference truth on this computer (stage 5).")
    submission_score.add_argument("manifest", type=Path, help="submission.json inside the bundle directory")
    submission_score.add_argument("--panel", type=Path, required=True, help="The matching versioned panel.json release.")
    submission_score.add_argument("--data-dir", type=Path, help="Folder holding each panel sample's reference.fna and truth.tsv (default: the shared data folder). "
                                                               "Make them with: plasbench run 1 2 --cohort <panel cohort>.")
    submission_score.add_argument("--out", type=Path, help="New scoring folder (default: submissions/scores/<bundle>-<time>).")
    submission_score.add_argument("--runtime", choices=("conda", "docker"), help="Where the aligner runs (default: PLASBENCH_RUNTIME, else conda).")
    benchmark_parser = sub.add_parser(
        "benchmark", help="External benchmark program: protocol decisions, baselines, holdout exposure audit, metric cards, release gate and rehearsal.",
        description="Each task has its own options: 'plasbench benchmark baseline --help'.")
    benchmark_parser.add_argument("task", nargs="?", choices=sorted(BENCHMARK_TASKS), help="Which part to run.")
    benchmark_parser.add_argument("benchmark_args", nargs=argparse.REMAINDER, help="Options passed to that part.")
    metric_audit_parser = sub.add_parser("metric-audit", help="Show the independent review state of binning metric definitions.")
    metric_audit_parser.add_argument("action", nargs="?", choices=("list", "validate", "brief"), default="list",
                                     help="list: show each metric's review state; validate: check the registry file (default: list).")
    metric_audit_parser.add_argument("--registry", type=Path, help="Audit registry TSV (default: config/metric_audit.tsv).")
    orthogonal_parser = sub.add_parser("validate-orthogonal-evidence", help="Validate optional laboratory or independent-technology evidence without changing computational scores.")
    orthogonal_parser.add_argument("--evidence", type=Path, required=True, help="TSV described in docs/ORTHOGONAL_VALIDATION.md.")
    orthogonal_parser.add_argument("--out", type=Path, help="Optional summary JSON, normally results/orthogonal_validation.summary.json.")
    analysis_parser = sub.add_parser(
        "analysis",
        help="Run one standalone analysis script on a completed run (see 'plasbench analysis --list').",
        description="Run a standalone analysis script with its own options, e.g. "
                    "'plasbench analysis stratify-recovery --results-dir results --data-dir data --out out.tsv'. "
                    "Use 'plasbench analysis <name> --help' for that script's options.")
    analysis_parser.add_argument("name", nargs="?", choices=sorted(ANALYSES), help="Analysis to run.")
    analysis_parser.add_argument("--list", action="store_true", help="List the available analyses and exit.")
    analysis_parser.add_argument("analysis_args", nargs=argparse.REMAINDER, help="Arguments passed to the script.")
    amr_draft_parser = sub.add_parser("derive-amr-truth", help="Draft AMR truth from reference annotation (never writes truth_amr.tsv).")
    amr_draft_parser.add_argument("--features", type=Path, required=True, help="truth_features.tsv from annotate_reference.py.")
    amr_draft_parser.add_argument("--truth", type=Path, required=True, help="truth.tsv for the same reference.")
    amr_draft_parser.add_argument("--out", type=Path, required=True, help="Draft TSV, e.g. data/<sample>/truth_amr.draft.tsv.")
    store_parser = sub.add_parser("amr-truth", help="Curate AMR truth for a reference genome and manage the AMR truth store (docs/AMR_CURATION.md).")
    store_sub = store_parser.add_subparsers(dest="amr_action", required=True)
    at = store_sub.add_parser("draft", help="Compare automated AMR calls for one reference and write a review table for curators.")
    at.add_argument("--features", type=Path, required=True, help="truth_features.tsv from annotate_reference.py.")
    at.add_argument("--truth", type=Path, required=True, help="truth.tsv for the same reference.")
    at.add_argument("--reference", type=Path, required=True, help="reference.fna the annotation was made on.")
    at.add_argument("--accession", required=True, help="Versioned assembly accession, e.g. GCF_000000000.1.")
    at.add_argument("--out", type=Path, required=True, help="Review table to write; its record is written beside it as <out>.record.json.")
    at.add_argument("--gff", type=Path, help="Optional local NCBI RefSeq/PGAP GFF3 of the same assembly.")
    at.add_argument("--annotation-provenance", type=Path, help="Default: annotation_provenance.json beside --features.")
    at.add_argument("--force", action="store_true", help="Replace an existing review table.")
    at = store_sub.add_parser("compare", help="Count the loci on which two curators' review tables agree.")
    at.add_argument("--record", type=Path, required=True, help="<draft>.record.json written by draft.")
    at.add_argument("--review", type=Path, action="append", required=True, help="A filled review table; give twice.")
    at = store_sub.add_parser("promote", help="Put a reviewed table into the AMR truth store (a deliberate human step).")
    at.add_argument("--record", type=Path, required=True, help="<draft>.record.json written by draft.")
    at.add_argument("--truth", type=Path, required=True, help="truth.tsv for the same reference.")
    at.add_argument("--reference", type=Path, required=True, help="The reference FASTA the draft was made from.")
    at.add_argument("--tier", required=True, choices=("draft", "curated", "curated_double"), help="draft is never used as truth.")
    at.add_argument("--date", required=True, help="Review date, YYYY-MM-DD.")
    at.add_argument("--review", type=Path, action="append", default=[], help="Filled review table: one for curated, two for curated_double, none for draft.")
    at.add_argument("--curator", action="append", default=[], help="Curator's name, in the order of --review.")
    at.add_argument("--database-version", action="append", default=[], help="SOURCE=VERSION for each source with a call (amrfinderplus, abricate_ncbi, pgap).")
    at.add_argument("--store", type=Path, help="Store folder (default: cohorts/amr_truth).")
    at.add_argument("--confirm-reviewed", action="store_true", help="States that the rows were reviewed gene by gene.")
    at.add_argument("--force", action="store_true", help="Replace an existing store entry.")
    at = store_sub.add_parser("check", help="Check every entry of the AMR truth store.")
    at.add_argument("--store", type=Path, help="Store folder (default: cohorts/amr_truth).")
    promote_parser = sub.add_parser("promote-amr-truth", help="Promote a reviewed AMR truth draft to truth_amr.tsv (a deliberate human step).")
    promote_parser.add_argument("--draft", type=Path, required=True, help="truth_amr.draft.tsv from derive-amr-truth, after you have reviewed it.")
    promote_parser.add_argument("--truth", type=Path, required=True, help="truth.tsv for the same reference.")
    promote_parser.add_argument("--out", type=Path, help="Default: truth_amr.tsv beside the draft.")
    promote_parser.add_argument("--reviewed-by", required=True, help="Who reviewed the draft.")
    promote_parser.add_argument("--database-version", required=True, help="The real AMR database version (the draft holds only the caller's version).")
    promote_parser.add_argument("--confirm-reviewed", action="store_true", help="Required: states that the draft was reviewed gene by gene.")
    promote_parser.add_argument("--force", action="store_true", help="Overwrite an existing truth_amr.tsv.")
    audit_labels_parser = sub.add_parser("audit-truth-labels", help="Screen PLASMID/CHROMOSOME truth labels against replicon/MOB evidence (advisory).")
    audit_labels_parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Directory of per-sample truth folders.")
    audit_labels_parser.add_argument("--out", type=Path, default=Path("results/benchmark.truth_label_audit.tsv"))
    curate_parser = sub.add_parser(
        "curate-cohort",
        help="Strictly screen candidate assembly/SRA pairs and write accepted/rejected tables.",
        epilog="Candidates need assembly_accession AND sra_run populated. If a source only "
               "gives a BioSample (no assembly at all was ever deposited), first run "
               "'python3 python/resolve_ncbi_accessions.py --candidates ... --out-dir ...' -- "
               "its resolved.tsv is curate-cohort-ready, and its self_build_candidates.tsv "
               "identifies isolates PlasBench can build its own truth for instead (see "
               "docs/COHORTS.md's truth_source=self_assembled_hybrid section).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    curate_parser.add_argument("--candidates", type=Path, required=True)
    curate_parser.add_argument("--out-dir", type=Path, required=True)
    curate_parser.add_argument("--email")
    curate_parser.add_argument("--api-key")
    curate_parser.add_argument("--ledger", type=Path, help="cohorts/accepted_accessions.tsv (build-ledger); "
                                                           "rejects a candidate whose BioSample is already in a prior released cohort.")
    ledger_parser = sub.add_parser("build-ledger", help="Regenerate the cross-cohort accession ledger from cohorts/*.lock.json.")
    ledger_parser.add_argument("--cohorts-dir", type=Path, default=Path("cohorts"), help="Directory containing *.lock.json files (default: cohorts).")
    ledger_parser.add_argument("--out", type=Path, default=Path("cohorts/accepted_accessions.tsv"))
    contrib_parser = sub.add_parser(
        "prepare-contribution",
        help="Validate a new-isolate contribution and stage it on a local git branch for manual PR "
             "(schema, NCBI-linked evidence, cross-cohort dedup, privacy screen, metric bounds; "
             "nothing is pushed automatically).",
    )
    contrib_parser.add_argument("--cohort", required=True, help="Target cohort name, e.g. public-v2 (must already exist as cohorts/<NAME>.tsv).")
    contrib_parser.add_argument("--new-rows", type=Path, required=True, help="TSV of new cohort rows; columns must be a subset of cohorts/<NAME>.tsv's own header.")
    contrib_parser.add_argument("--scores", type=Path, required=True, help="Your own locally-produced scores.tsv containing row(s) for the new sample_id(s), and nothing else.")
    contrib_parser.add_argument("--tool-status", type=Path, help="Optional locally-produced tool_status.tsv for the new sample_id(s).")
    contrib_parser.add_argument("--cohorts-dir", type=Path, default=Path("cohorts"))
    contrib_parser.add_argument("--branch-label", help="contrib/<label> branch name; required when contributing more than one sample.")
    contrib_parser.add_argument("--email", help="Contact email sent to NCBI E-utilities.")
    contrib_parser.add_argument("--api-key", help="NCBI API key; defaults to NCBI_API_KEY when omitted.")
    summary_parser = sub.add_parser("cohort-summary", help="Show what a cohort or sample sheet holds for choosing isolates: oldest and latest of every date field, missing counts, top organisms, regions, countries, sources, studies, technologies.")
    summary_parser.add_argument("-c", "--cohort", help="A shipped cohort, e.g. public-v4 (cohorts/NAME.tsv; its lock supplies collection date, country and host).")
    summary_parser.add_argument("-s", "--samples", type=Path, help="Any sample-sheet TSV.")
    summary_parser.add_argument("--json", action="store_true", help="Print the summary as JSON.")
    coverage_parser = sub.add_parser("coverage", help="Which taxa the cohorts hold enough truth for: isolates, independent-truth isolates and independent studies per species, genus, family or phylum. Offline.")
    coverage_parser.add_argument("--rank", default="genus", choices=["species", "genus", "family", "phylum"], help="Taxonomic rank to tabulate (default genus).")
    coverage_parser.add_argument("--cohort", action="append", help="A shipped cohort; repeat for several (default public-v4).")
    coverage_parser.add_argument("--samples", action="append", help="Any sample-sheet TSV; repeat for several.")
    coverage_parser.add_argument("--lineage", help="A TSV (genus, family, phylum) that adds to config/taxon_lineage.tsv.")
    coverage_parser.add_argument("--min-samples", type=int, help="Evidence gate (default RECOMMENDATION_MIN_SAMPLES = 5).")
    coverage_parser.add_argument("--top", type=int, default=0, help="Show only the best-served N taxa (default all).")
    coverage_parser.add_argument("--json", action="store_true", help="Print the table as JSON.")
    enrich_parser = sub.add_parser("enrich-sheet", help="Add collection date, release dates, country, host and source to a sample sheet from NCBI (online; never changes the input).")
    enrich_parser.add_argument("-s", "--samples", type=Path, required=True, help="The sample sheet to enrich (needs assembly_accession, sra_run or biosample columns).")
    enrich_parser.add_argument("--out", type=Path, help="Where to write the enriched sheet; default: NAME.enriched.tsv beside the input.")
    enrich_parser.add_argument("--cache", type=Path, help="Folder that keeps every answer from NCBI, so an interrupted or repeated run fetches only what is missing; default: NAME.enrich_cache beside the output.")
    enrich_parser.add_argument("--email", help="Contact e-mail sent to NCBI (default NCBI_EMAIL).")
    enrich_parser.add_argument("--api-key", help="NCBI API key (default NCBI_API_KEY); raises the request allowance from 3 to 10 per second.")
    discover_parser = sub.add_parser("discover-cohort", help="Discover strict assembly/paired-Illumina candidate pairs from NCBI.")
    discover_parser.add_argument("--organism", action="append", required=True, help="Scientific name; repeat for each taxon.")
    discover_parser.add_argument("--out-dir", type=Path, required=True)
    discover_parser.add_argument("--country", action="append", default=[],
                                 help="Require deposited BioSample geo_loc_name to contain this country/place; repeat as needed.")
    discover_parser.add_argument("--max-assemblies", type=int, default=30)
    discover_parser.add_argument("--negative-controls", action="store_true",
                                 help="Look for plasmid-free isolates (complete genomes whose record declares no plasmid, with a paired Illumina run) to use as negative controls.")
    discover_parser.add_argument("--email")
    discover_parser.add_argument("--api-key")
    provenance_parser = sub.add_parser(
        "collect-truth-provenance",
        help="Record each truth assembly's construction (long-read-first/short-read-first) and polishing reads from NCBI evidence.")
    provenance_parser.add_argument("--samples", type=Path, required=True, help="Cohort TSV.")
    provenance_parser.add_argument("--evidence-out", type=Path, required=True)
    provenance_parser.add_argument("--sheet-out", type=Path, help="Copy of --samples with the provenance columns filled.")
    provenance_parser.add_argument("--api-key")
    design_parser = sub.add_parser(
        "discover-design-cohort",
        help="Find long-read-first, one-per-BioProject NCBI isolates until each species reaches a cluster target.")
    design_parser.add_argument("--species", action="append", required=True, help="Taxon name; repeat per species.")
    design_parser.add_argument("--existing", type=Path, help="Current cohort TSV with provenance columns.")
    design_parser.add_argument("--ledger", type=Path, default=Path("cohorts/accepted_accessions.tsv"))
    design_parser.add_argument("--target-clusters", type=int, default=22)
    design_parser.add_argument("--max-reports", type=int, default=4000)
    design_parser.add_argument("--max-checks", type=int, default=300)
    design_parser.add_argument("--out", type=Path, required=True)
    design_parser.add_argument("--evidence-out", type=Path, required=True)
    design_parser.add_argument("--api-key")
    review_parser = sub.add_parser("review-candidates", help="Create an additive, non-release balanced shortlist from NCBI candidates.")
    review_parser.add_argument("--candidates", type=Path, required=True)
    review_parser.add_argument("--out-dir", type=Path, required=True)
    review_parser.add_argument("--max-per-bioproject", type=int, default=3)
    review_parser.add_argument("--max-per-organism", type=int, default=8)
    import_parser = sub.add_parser("import-contributed-cohort", help="Select a seeded, cluster-aware candidate cohort from the contributed RefSeq/SRA pool (unverified until validate-cohort --online).")
    import_parser.add_argument("--out-dir", type=Path, required=True)
    import_parser.add_argument("--pool", type=Path, help="Candidate pool TSV or .gz (default: the copy shipped in cohorts/candidates/contributed-refseq-sra).")
    import_parser.add_argument("--released-after", default="", help="YYYY-MM-DD; keep genomes public on or after this date (on --date-basis).")
    import_parser.add_argument("--released-before", default="", help="YYYY-MM-DD; build the older comparison arm.")
    import_parser.add_argument("--date-basis", choices=("earliest_public", "assembly", "read"), help="Default: LEAKAGE_DATE_BASIS, else earliest_public.")
    import_parser.add_argument("--species", action="append", default=[])
    import_parser.add_argument("--country", action="append", default=[])
    import_parser.add_argument("--region", action="append", default=[])
    import_parser.add_argument("--allow-short-read-first", action="store_true")
    import_parser.add_argument("--all-members", action="store_true", help="Keep every passing isolate: no one-per-cluster rule and no per-species cap.")
    import_parser.add_argument("--max-clusters-per-species", type=int, default=0)
    import_parser.add_argument("--min-clusters", type=int, default=20)
    import_parser.add_argument("--seed", type=int, default=20260916)
    import_parser.add_argument("--arm", default="", help="Label for selection_arm (for example recent or older) so two runs can be combined by resolve-contributed-cohort.")
    report_parser = sub.add_parser("selection-report", help="Write cohorts/<name>.selection.json: how a cohort was selected (shown as the Selection report pop-up in the window).")
    report_parser.add_argument("--name", required=True)
    report_parser.add_argument("--sheet", type=Path, required=True)
    report_parser.add_argument("--importer-dir", type=Path, required=True)
    report_parser.add_argument("--resolver-dir", type=Path, required=True)
    report_parser.add_argument("--out", type=Path, required=True)
    report_parser.add_argument("--importer-command", default="")
    report_parser.add_argument("--resolver-command", default="")
    report_parser.add_argument("--validate-command", default="")
    compare_parser = sub.add_parser("compare-published", help="Put PlasBench's results on a publication's isolates beside the publication's own outcomes (tables, JSON and an optional page).")
    compare_parser.add_argument("--results-dir", type=Path, required=True, help="The finished run's results directory.")
    compare_parser.add_argument("--samples", type=Path, required=True, help="The cohort sheet that was run (matched to the publication by BioSample).")
    compare_parser.add_argument("--scores", type=Path, help="Defaults to <results-dir>/scores.tsv.")
    compare_parser.add_argument("--out-prefix", type=Path, help="Defaults to <results-dir>/benchmark.published_comparison.")
    compare_parser.add_argument("--html", type=Path, help="Also write a stand-alone page.")
    pubcohort_parser = sub.add_parser("build-publication-cohorts", help="Build the publication cohorts (pub-*.tsv and publication-v1.tsv) from the candidate ledgers, public-v4 and NCBI resolution.")
    pubcohort_parser.add_argument("--resolved", type=Path, action="append", default=[], metavar="STUDY=resolved.tsv", help="Resolver output per study, for example mobsuite=work/mobsuite/resolved.tsv (repeatable).")
    pubcohort_parser.add_argument("--out-dir", type=Path, default=Path("cohorts"))
    pubcohort_parser.add_argument("--audit", type=Path, help="Write the per-candidate outcome table here.")
    resolve_parser = sub.add_parser("resolve-contributed-cohort", help="Verify importer candidates at NCBI, run the pre-download read-QC check, and choose the final per-species rows.")
    resolve_parser.add_argument("--candidates", type=Path, action="append", required=True, help="Importer candidates.tsv; repeat for the recent and older arms.")
    resolve_parser.add_argument("--out-dir", type=Path, required=True)
    resolve_parser.add_argument("--target-per-species", type=int, default=20)
    resolve_parser.add_argument("--min-recent", type=int, default=10)
    resolve_parser.add_argument("--cache", type=Path, help="JSON cache of earlier per-candidate results.")
    resolve_parser.add_argument("--allow-shared-bioproject", action="store_true", help="Allow several selected isolates from one BioProject (the analysis then has to resample studies).")
    resolve_parser.add_argument("--workers", type=int, help="Parallel NCBI lookups (default 4).")
    conda_parser = sub.add_parser(
        "install-conda",
        help="Check for conda/mamba/micromamba; offer to install Miniforge if none is found.",
    )
    conda_parser.add_argument("--yes", action="store_true", help="Install without an interactive confirmation prompt.")
    conda_parser.add_argument("--prefix", type=Path, help="Install location (default: $HOME/miniforge3).")
    from . import tool_update
    tool_update.add_parser(sub)
    install_parser = sub.add_parser("install-tools", help="Install, inspect, or verify registered bioinformatics tool profiles.")
    install_parser.add_argument("profile", nargs="?", default="core", help="list, plan, validate, locked, core, assembly, metagenomics, reconstruction, simulate, quast, multiqc, long-read, annotation, annotation-prokka, ppr-meta, plsmd, mobilome-map, gplas, gplas2, plassembler, hybracter, trycycler, truth-route, genomad, plasme, plasgraph2, plasbin_flow, plasmidec, baseline, rfplasmid, plasmidhunter, plasmer, plascope, docker, all, or a conda package name. docker is the container engine: winget or Homebrew with --yes, else the exact steps, never sudo. Exit codes: 0 installed or nothing to do (docker: verified working), 20 a manual install is needed or steps were handed to you (nothing failed), 21 consent needed (add --yes), 2 unknown name or wrong option, 1 the install failed.")
    install_parser.add_argument("--env", default="plasbench", help="Conda/mamba environment name (default: plasbench).")
    install_parser.add_argument("--yes", action="store_true", help="Use non-interactive mode for supported installer profiles; the tool's database is then set up too (PLASBENCH_SKIP_TOOL_DB=1 skips it).")
    install_parser.add_argument("--dry-run", action="store_true", help="Say what the profile is (automatic, built in, or a manual install) and stop: no conda, no network, nothing installed.")
    install_parser.add_argument("--hello-world", action="store_true", help="docker profile only: after Docker answers, also run `docker run --rm hello-world` (pulls a small image; needs the internet; off by default).")
    install_parser.add_argument("--start", action="store_true", help="docker profile only: start Docker Desktop when it is installed but not running (Windows, WSL 2, macOS), then poll the engine. It never accepts the licence for you.")
    install_parser.add_argument("--wait", type=float, default=None, metavar="SECONDS", help="docker profile only: seconds to poll the engine afterwards (default 90 where Docker Desktop is running or was just started, 0 where you have to act first).")
    install_parser.add_argument("--open-integration", action="store_true", help="docker profile, WSL 2 only: open Docker Desktop's WSL integration settings and check every 5 seconds (up to 3 minutes) for you to switch it on.")
    support_parser = sub.add_parser(
        "support-tools", help="List the support tools, companions and databases PlasBench uses besides the scored tools (MultiQC, fastp, SPAdes, abricate, databases ...): what each is for, whether it is installed here, how to install it. Actions: list, status (default), show NAME, needs.")
    support_parser.add_argument("rest", nargs=argparse.REMAINDER, help="[list|status|show NAME|needs] [--json] [--kind K] [--stage N] [--missing] [--deep] [--set KEY=VALUE] [--profile P]")
    tools_parser = sub.add_parser(
        "tools", help="Add your own plasmid tool (one or several tasks; from conda, pip, an https URL or a folder on this computer): create, validate, list and install user tool manifests (docs/ADDING_TOOLS.md).")
    tools_sub = tools_parser.add_subparsers(dest="tools_command", required=True)
    tools_sub.add_parser("list", help="Every user tool PlasBench can see, with its task, track, run mode and output format.")
    tools_validate = tools_sub.add_parser("validate", help="Check every manifest (or one); exit 1 with each problem listed. Prints, per task, whether it is native, derived or not possible from the declared output, and the tool's source.")
    tools_validate.add_argument("name", nargs="?")
    tools_remove = tools_sub.add_parser("remove", help="Delete a tool you added (its folder, downloaded source and provenance). Built-in tools and the shipped examples are refused.")
    tools_remove.add_argument("name")
    tools_show = tools_sub.add_parser("show", help="Print one tool's manifest as PlasBench reads it.")
    tools_show.add_argument("name")
    tools_new = tools_sub.add_parser("new", help="Write a commented manifest template to fill in.")
    tools_new.add_argument("name", help="Tool name: lower-case letters, digits and _.")
    tools_new.add_argument("--dir", type=Path, help="Where to create it (default: ~/.plasbench/tools).")
    tools_new.add_argument("--task", default="binning_reconstruction", metavar="A[,B]",
                           help="What the tool does: binning_reconstruction, sequence_reassembly, classification; a comma list for a tool that does several "
                                "(the command runs once; each task gets its own leaderboard row). Default: binning_reconstruction.")
    tools_new.add_argument("--source", choices=("installed", "conda", "pip", "url", "local", "script"), default="conda",
                           help="Where the tool comes from: installed (already on PATH), conda, pip, url (an https download), local (a folder or file on this "
                                "computer) or script (an install script beside the manifest). Default: conda.")
    tools_new.add_argument("--url", default="", help="With --source url: the https URL of an archive (.zip .tar.gz .tgz .tar.xz .tar.bz2), a git repository or a file. http, ftp and file are refused.")
    tools_new.add_argument("--sha256", default="", help="With --source url: the SHA-256 the download must have (a different file is refused; without it a warning is shown).")
    tools_new.add_argument("--local-path", default="", help="With --source local: the file or folder on this computer ('~' and Windows paths work).")
    tools_new.add_argument("--output-format", default="", metavar="F[,F]|auto",
                           help="What the tool writes: contig_bins, contig_labels, plasmid_fasta, fasta_dir, adapter; a comma list for several, or auto to let "
                                "PlasBench recognise the files by content. Default: what the task needs.")
    tools_add = tools_sub.add_parser("add", help="Validate a tool folder (or manifest) and copy it to ~/.plasbench/tools.")
    tools_add.add_argument("path", type=Path)
    tools_install = tools_sub.add_parser("install", help="Install a user tool from its [install] section (same as install-tools NAME).")
    tools_install.add_argument("name")
    tools_install.add_argument("--env", default="plasbench", help="Conda environment holding PlasBench itself (default: plasbench).")
    candidate_dataset_parser = sub.add_parser("candidate-dataset", help="Build an auditable, label-safe candidate-quality dataset from a completed run.")
    candidate_dataset_parser.add_argument("--scores", type=Path, required=True)
    candidate_dataset_parser.add_argument("--samples", type=Path, required=True)
    candidate_dataset_parser.add_argument("--results-dir", type=Path, required=True)
    candidate_dataset_parser.add_argument("--out-prefix", type=Path, required=True)
    candidate_dataset_parser.add_argument("--tool-status", type=Path)
    import_external_parser = sub.add_parser("import-external-benchmark", help="Archive source-labelled external benchmark evidence without altering native ranks.")
    import_external_parser.add_argument("--predictions", type=Path, required=True)
    import_external_parser.add_argument("--ani", type=Path)
    import_external_parser.add_argument("--out-dir", type=Path, required=True)
    import_external_parser.add_argument("--source-repository", required=True)
    import_external_parser.add_argument("--source-revision", required=True)
    import_external_parser.add_argument("--citation", required=True)
    docs_parser = sub.add_parser("docs", help="Print the comprehensive user guide or a topic.")
    docs_parser.add_argument("--topic", choices=("all", *DOC_TOPICS), default="all",
                             help="Guide topic to print (default: all).")
    sub.add_parser("concept-note", help="Print the non-technical researcher and donor concept note.")
    cli_meta.add_parser(sub)
    meta_audit = sub.add_parser("audit-meta-cohort", help="Audit a community manifest for regime coverage and duplicate-reference leakage.")
    meta_audit.add_argument("--manifest", type=Path, required=True)
    meta_audit.add_argument("--out", type=Path, required=True)
    meta_audit.add_argument("--release-ready", action="store_true")
    meta_design = sub.add_parser("design-meta-synthetic", help="Write a deterministic, provenance-pinned synthetic-community design; it does not fabricate reads.")
    meta_design.add_argument("--members", type=Path, required=True, help="TSV following cohorts/metagenomics.synthetic-members.example.tsv.")
    meta_design.add_argument("--out-dir", type=Path, required=True)
    meta_design.add_argument("--seed", type=int, required=True)
    meta_design.add_argument("--simulator", default="CAMISIM")
    meta_design.add_argument("--simulator-version", required=True)
    meta_design.add_argument("--container-image", required=True)
    meta_design.add_argument("--container-digest", required=True)
    meta_intake = sub.add_parser("validate-meta-intake", help="Validate an external metagenomic tool/dataset intake decision before implementation.")
    meta_intake.add_argument("--intake", type=Path, default=Path("config/metagenomic_ecosystem_intake.tsv"))
    bmock_parser = sub.add_parser("materialize-meta-bmock12", help="Download, checksum-verify, and convert BMock12's real physical-community gold standard.")
    bmock_parser.add_argument("--out-dir", type=Path, required=True, help="Directory for BMock12 assembly, graph, truth TSV, and executable manifest.")
    bmock_parser.add_argument("--source-manifest", type=Path, default=Path("config/metagenomic_truth_sources.tsv"), help="Checksum-pinned artifact registry.")
    bmock_parser.add_argument("--retries", type=int, default=3, help="Download attempts per artifact (default: 3).")
    meta_normalize = sub.add_parser("normalize-meta-classifier", help="Normalize PPR-Meta, PlasmidHunter or geNomad output for the meta track.")
    meta_normalize.add_argument("--tool", choices=("ppr_meta", "plasmidhunter", "genomad"), required=True)
    meta_normalize.add_argument("--input", type=Path, required=True)
    meta_normalize.add_argument("--out", type=Path, required=True)
    meta_normalize.add_argument("--threshold", type=float, default=0.5)
    mobilome_parser = sub.add_parser("import-mobilome-evidence", help="Import MAP-compatible GFF3 as non-scoring metagenomic evidence.")
    mobilome_parser.add_argument("--gff", type=Path, required=True)
    mobilome_parser.add_argument("--community", required=True)
    mobilome_parser.add_argument("--sample", required=True)
    mobilome_parser.add_argument("--out", type=Path, required=True)
    report_parser = sub.add_parser("report", help="Regenerate the leaderboard and HTML report from scores.")
    select_parser = sub.add_parser("select-candidates", help="Create conservative recommendations and copy existing selected candidates.")
    select_parser.add_argument("--scores", type=Path, required=True)
    select_parser.add_argument("--samples", type=Path, required=True)
    select_parser.add_argument("--results-dir", type=Path, required=True)
    select_parser.add_argument("--out-prefix", type=Path, required=True)
    select_parser.add_argument("--tool-status", type=Path)
    select_parser.add_argument("--min-samples", type=int, default=5)
    select_parser.add_argument("--min-coverage", type=float, default=0.80)
    select_parser.add_argument("--analysis-track", choices=("short_read", "long_read", "hybrid"), default="short_read")
    unknown_parser = sub.add_parser("select-unknown", help="Choose an evidence-gated benchmark method for an unlabelled operational sample.")
    unknown_parser.add_argument("--recommendations", type=Path, required=True, help="benchmark.recommendations.tsv from a validated benchmark.")
    unknown_parser.add_argument("--sample-id", required=True)
    unknown_parser.add_argument("--results-dir", type=Path, required=True)
    unknown_parser.add_argument("--out", type=Path, help="Selection JSON path; defaults to results/<sample>/selection_report.json.")
    unknown_parser.add_argument("--organism", default="", help="Scientific name, used to select an organism-specific recommendation.")
    unknown_parser.add_argument("--gram-group", default="", help="Gram group, used if no organism-specific recommendation exists.")
    unknown_parser.add_argument("--analysis-track", choices=("short_read", "long_read", "hybrid"), default="short_read")
    reconstruct_parser = sub.add_parser(
        "reconstruct",
        help="Reconstruct plasmids for ONE new operational sample using only the selected method, "
             "not every benchmarked tool.",
    )
    reconstruct_parser.add_argument("--sample", required=True, help="New sample id (letters, digits, dot, dash, underscore only).")
    reconstruct_parser.add_argument("--sra", required=True, help="SRA run accession for this sample's Illumina reads.")
    reconstruct_parser.add_argument("--tool", choices=("mob_recon", "platon", "plasmidspades", "gplas2_mob", "gplas2_external",
                                                       "genomad", "plasme", "plasgraph2", "rfplasmid", "plasmidhunter",
                                                       "plasmer", "plascope", "plasmidec"),
                                    help="Run exactly this tool, skipping the benchmark recommendation lookup.")
    reconstruct_parser.add_argument("--recommendation-model", type=Path,
                                    help="Optional fitted recommendation-model JSON (default: <results-dir>/benchmark.recommendation_model.json "
                                         "when RUN_RECOMMENDATION_MODEL=1). Used only if model_ready is true.")
    reconstruct_parser.add_argument("--read-depth-x", type=float,
                                    help="This isolate's own read depth, if known, for live model prediction (see --recommendation-model).")
    reconstruct_parser.add_argument("--recommendations", type=Path,
                                    help="benchmark.recommendations.tsv to consult when --tool is omitted "
                                         "(default: <results-dir>/benchmark.recommendations.tsv).")
    reconstruct_parser.add_argument("--organism", default="", help="Scientific name, used to match an organism-specific recommendation.")
    reconstruct_parser.add_argument("--gram-group", default="", help="Gram group, used if no organism-specific recommendation exists.")
    reconstruct_parser.add_argument("--analysis-track", choices=("short_read", "long_read", "hybrid"), default="short_read")
    reconstruct_parser.add_argument("--data-dir", type=Path, help="Directory for downloaded reads and assembly (default: config value).")
    reconstruct_parser.add_argument("--results-dir", type=Path, help="Directory for predictions and the selection report (default: config value).")
    reconstruct_parser.add_argument("--log-dir", type=Path, help="Directory for tool logs (default: config value).")
    ladder_parser = sub.add_parser("depth-ladder", help="Create deterministic local-input depth-ladder cohorts using seqtk.")
    ladder_parser.add_argument("--samples", type=Path, required=True)
    ladder_parser.add_argument("--data-dir", type=Path, required=True)
    ladder_parser.add_argument("--out-dir", type=Path, required=True)
    ladder_parser.add_argument("--depths", default="20,40,80,160")
    ladder_parser.add_argument("--seed", type=int, default=20260901)
    depth_report_parser = sub.add_parser("depth-report", help="Summarize a completed depth-ladder benchmark and create an SVG plot.")
    depth_report_parser.add_argument("--scores", type=Path, required=True)
    depth_report_parser.add_argument("--manifest", type=Path, required=True)
    depth_report_parser.add_argument("--out-prefix", type=Path, required=True)
    depth_report_parser.add_argument("--metric", choices=("precision", "recall", "f1", "plasmid_recall"), default="f1")
    rq_ladder_parser = sub.add_parser("read-quality-ladder", help="Create deterministic local-input read-quality-ladder cohorts using filtlong.")
    rq_ladder_parser.add_argument("--samples", type=Path, required=True)
    rq_ladder_parser.add_argument("--data-dir", type=Path, required=True)
    rq_ladder_parser.add_argument("--out-dir", type=Path, required=True)
    rq_ladder_parser.add_argument("--rungs", default="1000:8,5000:10,20000:15",
                                  help="Comma-separated MIN_LENGTH:MIN_MEAN_Q pairs.")
    rq_report_parser = sub.add_parser("read-quality-report", help="Summarize a completed read-quality-ladder benchmark and create an SVG plot.")
    rq_report_parser.add_argument("--scores", type=Path, required=True)
    rq_report_parser.add_argument("--manifest", type=Path, required=True)
    rq_report_parser.add_argument("--out-prefix", type=Path, required=True)
    rq_report_parser.add_argument("--metric", choices=("precision", "recall", "f1", "plasmid_recall"), default="f1")
    from . import cleanup as _cleanup
    _cleanup.add_parsers(sub)
    run_parser = sub.add_parser(
        "run",
        help="Run the full benchmark or selected stages.",
        epilog="Examples:\n"
               "  plasbench run --cohort public-v1 --threads 8\n"
               "  plasbench run --samples my_samples.tsv --threads 8\n"
               "  plasbench run --cohort public-v4 --max-isolates 40   (a balanced 40 of its isolates; any N)\n"
               "  plasbench run --cohort pub-teixeira2025 --panel-manifest cohorts/panels/teixeira2025-detection/1.0.1/panel.json\n"
               "  plasbench run --cohort public-v1 --write-script run_public_v1.sh\n"
               "  plasbench run 3 4 5 6 --platon off --assembler unicycler\n"
               "  plasbench run --parallel-samples 3 --parallel-tools 2\n"
               "\n"
               "--cohort NAME picks a curated panel from cohorts/NAME.tsv (see cohorts/README.md\n"
               "for what ships, e.g. public-v1 and public-v2); --write-script writes the exact\n"
               "commands this invocation would run to a file you can read, edit, and run yourself\n"
               "with bash, instead of running them now. Versioned panels and external result\n"
               "bundles: `plasbench panels --help`, `plasbench submission --help`, and\n"
               "`plasbench docs --topic benchmark-panels`.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    # `choices` is deliberately NOT used here. With nargs="*", argparse on
    # Python <= 3.12 validates the empty default against choices and rejects a
    # bare `plasbench run` with "invalid choice: []". Python 3.13+ fixed that,
    # so the bug only appears for users whose environment is older -- including
    # the Python 3.11 that env/environment.yml currently solves to. Validate
    # the values ourselves instead, which behaves the same on every version.
    run_parser.add_argument("stages", nargs="*", metavar="{0,1,2,3,4,5,6,7}",
                            help=f"Optional {STAGE_HELP}")

    def add_run_options(command_parser):
        inputs = command_parser.add_argument_group("inputs and outputs")
        samples_or_cohort = inputs.add_mutually_exclusive_group()
        samples_or_cohort.add_argument("-s", "--samples", type=Path, help="Sample-sheet TSV; defaults to config/accessions.tsv.")
        samples_or_cohort.add_argument("-c", "--cohort", help="Isolate: shorthand for --samples cohorts/<NAME>.tsv (e.g. public-v1). Meta: a cohorts/metagenomics-*.tsv name, or bmock12 to materialize the bundled physical control.")
        inputs.add_argument("--max-isolates", type=int, metavar="N",
                            help="Run only N isolates of the cohort or sample sheet (N is any number you choose). By default they are "
                                 "a balanced selection, spread across species, studies and recent / older genomes, so a small run is a "
                                 "fair miniature of the cohort; --isolate-order file takes the first N rows instead. The sheet itself is "
                                 "not changed: a copy with those rows is written next to the results and used for this run.")
        inputs.add_argument("--panel-manifest", type=Path,
                            help="Attach a validated versioned cohorts/panels/.../panel.json release to the run manifest. The panel must be public_regression; this records provenance and does not make the data independent.")
        inputs.add_argument("--independent-truth-only", action="store_true",
                            help="Run only the isolates whose truth is independent of the benchmark's reads (long-read-only or long-read-first, polished with no reads "
                                 "or independent reads). With public-v4 that is about 15%% of the cohort. Combine with --max-isolates for a balanced N of them. "
                                 "The cohort file is not changed; a copy is written next to the results.")
        from . import sheet_filter
        sheet_filter.add_filter_options(command_parser.add_argument_group("filter isolates by metadata (docs/FILTERS.md)"))
        inputs.add_argument("--isolate-order", choices=("balanced", "file"), default="balanced",
                            help="With --max-isolates: balanced (default) spreads the N isolates across species, studies and "
                                 "recent / older genomes; file takes the first N rows exactly as they appear in the sheet.")
        inputs.add_argument("--write-script", type=Path,
                            help="Write the exact resolved commands to this file instead of running them, "
                                 "so you can review or edit them before running it yourself with bash.")
        inputs.add_argument("-d", "--data-dir", type=Path,
                            help="Folder for downloaded references, reads and assemblies. By default every study uses ONE shared folder (DATA_DIR in config/config.sh, "
                                 "~/.local/share/plasbench/data when installed by install.sh): it is reused by every study, so nothing is downloaded twice, and it is kept "
                                 "when a study is deleted. Give a folder here to use another one for this run; the study remembers it for its later runs.")
        inputs.add_argument("--keep-data-in-study", action="store_true",
                            help="Keep this run's downloaded reads and assemblies inside the study folder, in <study>/data, instead of the shared folder. That folder is "
                                 "git-ignored and is deleted together with the study. The study remembers the choice, so Resume and later runs find the reads. "
                                 "Cannot be combined with --data-dir.")
        inputs.add_argument("-o", "--results-dir", type=Path,
                            help="Directory for predictions, scores, and reports (instead of a study folder).")
        inputs.add_argument("--study", metavar="NAME",
                            help="Keep this run in its own study folder, <workspace>/NAME/ (results, logs, tmp and a "
                                 "study.json record). A run names its study after the cohort or sample sheet when this "
                                 "is not given; `report --study NAME` rebuilds that study's report. The workspace is "
                                 "PLASBENCH_WORKSPACE, default <PlasBench folder>/studies.")
        inputs.add_argument("--study-location", type=Path, metavar="PARENT_DIR",
                            help="Create the study folder as PARENT_DIR/NAME instead of in the workspace: on another drive, or anywhere you choose. PlasBench remembers where "
                                 "it is (a hidden list in the workspace), so `--study NAME` finds it again. The folder must already exist; it is never created for you, "
                                 "so a disconnected drive is not silently replaced by a folder on this computer's disk.")
        inputs.add_argument("--open-report", action="store_true",
                            help="Open benchmark.report.html in your browser when the run finishes, without asking. With --mode meta it opens metagenomics.report.html.")
        inputs.add_argument("--no-report-prompt", action="store_true",
                            help="Never stop at the end of the run to ask whether to open the report: it prints the report path and exits, so the run can go unattended. "
                                 "It changes nothing about what is run or written (the window always sets it).")
        inputs.add_argument("--log-dir", type=Path, help="Directory for tool and mapping logs.")
        inputs.add_argument("--platon-db", type=Path, help="Path to the installed Platon database.")
        inputs.add_argument("--genomad-db", type=Path, help="Path to the installed geNomad database directory (containing genomad_db/).")
        inputs.add_argument("--plasme-db", type=Path, help="Path to the installed PLASMe database directory.")
        inputs.add_argument("--plasgraph2-model-dir", type=Path, help="Path to plASgraph2's pretrained model directory (e.g. its cloned repo's model/ESKAPEE_model/).")
        inputs.add_argument("--gplas2-external-predictions-dir", type=Path,
                            help="Directory containing <sample>.tsv external gplas2 classifier files.")
        inputs.add_argument("--local-inputs", action="store_true",
                            help="Use pre-staged data/<sample>/ inputs only; never download from NCBI or SRA.")
        inputs.add_argument("--long-reads-file", help="Long-read filename within each sample directory (default: long_reads.fastq.gz).")
        inputs.add_argument("--analysis-track", choices=("short_read", "long_read", "hybrid"),
                            help="Score only tools declared under this track this run (each tool's own "
                                 "track is still stamped correctly regardless); leave unset to score "
                                 "every enabled tool under its own correct track in one run.")
        inputs.add_argument("--read-depth-cap", metavar="off|N",
                            help="Stage 1: for a short paired Illumina run deeper than N x coverage over the reference, download only the first read pairs that give N x "
                                 "(default 150, config READ_DEPTH_CAP_X). 'off' (also 0, none, false) downloads whole files, MD5-checked as before. Recorded for the study.")
        inputs.add_argument("--decision-profile", choices=("accuracy_first", "amr_surveillance", "rapid_screening"),
                            help="Named decision_score weight set for operational recommendations (default: "
                                 "accuracy_first, today's original formula). A different profile only changes "
                                 "which tool ranks highest; it never changes which tools are eligible.")
        inputs.add_argument("--cleanup", choices=("minimal", "reads", "aggressive"), metavar="POLICY",
                            help="After the whole run finishes successfully, delete files the finished isolates will not need again to free disk space: minimal = download leftovers and tool "
                                 "output folders; reads = minimal + downloaded and trimmed reads; aggressive = reads + assembler work folders + old logs. Predictions, scores, truth and "
                                 "contigs are never deleted, and isolates whose results are incomplete are left alone. See `plasbench disk-usage` and docs/CLEANUP.md.")
        resources = command_parser.add_argument_group("resources and assembly")
        resources.add_argument("--profile", choices=("fast", "standard", "thorough"),
                               help="Run profile (RUN_PROFILE). standard (default) is today's behaviour; fast switches off optional analyses that never change the leaderboard "
                                    "(ISEScan, ranking-stability and rank-sensitivity sweeps, performance drivers, MultiQC, ...) and says what it turned off and the time it saves; "
                                    "thorough turns optional extras on. The profile is recorded in the run manifest and the report. See config/run_profiles.tsv.")
        resources.add_argument("-t", "--threads", type=int, help="CPU threads per tool (default: config value, normally 4).")
        resources.add_argument("--memory-gb", type=int, help="SPAdes memory limit in GB (default: config value, normally 16).")
        resources.add_argument("--parallel-samples", type=int,
                               help="Samples to download/assemble/reconstruct/score concurrently "
                                    "(default: AUTO_PARALLEL sizes stages 2 to 5 to this computer with the threads divided, stage 4 by the memory its tools need; "
                                    "assembly one at a time unless memory allows; a number given here is used as set).")
        resources.add_argument("--parallel-tools", type=int,
                               help="Independent reconstruction tools to run concurrently per sample in "
                                    "stage 4 -- mob_recon, platon, plasmidspades, gplas2_external; "
                                    "gplas2_mob still always waits for mob_recon (default: config value, "
                                    "normally 1 = sequential).")
        resources.add_argument("--assembler", choices=("spades", "unicycler"), help="Short-read assembler.")
        resources.add_argument("--min-read-len", type=int, help="Discard reads shorter than this after fastp.")
        resources.add_argument("--minimap2-preset", help="minimap2 assembly preset (default: asm5).")
        resources.add_argument("--flye-read-type", choices=("nano-raw", "nano-hq", "pacbio-raw", "pacbio-hifi"), help="Flye technology for optional stage 7.")
        resources.add_argument("--trycycler-assembly-count", type=int,
                               help="Independent Flye assemblies Trycycler reconciles per sample "
                                    "(default: config value, normally 4). Higher is more robust but "
                                    "multiplies stage-7 runtime for trycycler_mob_recon proportionally.")
        tools = command_parser.add_argument_group("tools")
        tools.add_argument("--runtime", choices=("conda", "docker", "apptainer", "singularity"),
                           help="Where the tools run: conda (the plasbench environment on this computer) or docker (a container of the PlasBench image; see `plasbench runtime`). "
                                "Default: the PLASBENCH_RUNTIME setting, else conda.")
        for option, destination, label in (
            ("--mob-recon", "mob_recon", "Enable or disable MOB-suite reconstruction."),
            ("--platon", "platon", "Enable or disable Platon classification."),
            ("--plasmidspades", "plasmidspades", "Enable or disable plasmidSPAdes."),
            ("--gplas2-mob", "gplas2_mob", "Enable or disable gplas seeded by MOB-recon membership."),
            ("--gplas2-external", "gplas2_external", "Enable or disable gplas with external classifier TSVs."),
            ("--flye-mob-recon", "flye_mob_recon", "Enable or disable optional Flye plus MOB-Recon long-read reconstruction."),
            ("--plassembler", "plassembler", "Enable or disable optional Plassembler hybrid (long+short) plasmid assembly."),
            ("--hybracter-long", "hybracter_long", "Enable or disable optional Hybracter long-read-only assembly with plasmid recovery."),
            ("--hybracter-hybrid", "hybracter_hybrid", "Enable or disable optional Hybracter hybrid (long+short) assembly with plasmid recovery."),
            ("--trycycler-mob-recon", "trycycler_mob_recon", "Enable or disable optional Trycycler consensus long-read assembly plus MOB-Recon."),
            ("--genomad", "genomad", "Enable or disable optional geNomad ML classification."),
            ("--plasme", "plasme", "Enable or disable optional PLASMe alignment+transformer classification."),
            ("--plasgraph2", "plasgraph2", "Enable or disable optional plASgraph2 GNN classification (assembly graph)."),
            ("--rfplasmid", "rfplasmid", "Enable or disable optional RFPlasmid random-forest classification (assembly contigs)."),
            ("--plasmidhunter", "plasmidhunter", "Enable or disable optional PlasmidHunter gene-content Naive Bayes classification (assembly contigs)."),
            ("--plasmer", "plasmer", "Enable or disable optional Plasmer ensemble classification (assembly contigs; requires ~32GB RAM)."),
            ("--plascope", "plascope", "Enable or disable optional PlaScope Centrifuge classification (E. coli/Klebsiella only)."),
            ("--plasmidec", "plasmidec", "Enable or disable optional PlasmidEC majority-vote ensemble classification (eight species only)."),
        ):
            tools.add_argument(option, dest=destination, choices=("on", "off"), help=label)
        tools.add_argument("--tool", dest="user_tools", action="append", metavar="NAME",
                           help="Also benchmark a user-added tool (see `plasbench tools list`); repeat for several, "
                                "or give 'all'. Sets USER_TOOLS.")
        tools.add_argument("--accept-tool-changes", action="store_true",
                           help="Accept user tools that are new or whose manifest or command changed since you last accepted them (sets USER_TOOLS_ACCEPT_CHANGED=1).")
        tools.add_argument("--force-rerun-tools", action="store_true",
                           help="Discard completed tool results and execute them again.")
        tools.add_argument("--install-missing-tools", action="store_true",
                           help="Install any enabled tool that is not installed before the run starts (each from its pinned release or commit, in its own environment; "
                                "needs the internet). Without it a run with a missing enabled tool stops at the first check, before any sample work, naming every "
                                "missing tool and the command that installs it. Sets INSTALL_MISSING_TOOLS=1.")
        tools.add_argument("--set", action="append", metavar="KEY=VALUE",
                           help="One-off setting for this run only, checked like `plasbench settings set` and not saved (repeatable). `plasbench settings describe KEY` explains a setting.")

    add_run_options(run_parser)
    submit_group = run_parser.add_argument_group("submit the results afterwards (optional)")
    submit_group.add_argument("--submit-profile", type=Path, metavar="FILE",
                              help="After a successful run, make a submission bundle for --panel-manifest from this JSON profile (tool, tool_source, license, ...), "
                                   "show what would become public and ask before opening a pull request.")
    submit_group.add_argument("--submit-yes", action="store_true", help="With --submit-profile: publish without asking, for an unattended run.")
    add_run_options(report_parser)
    batching.add_batch_options(run_parser)
    batching.add_batches_parser(sub)
    run_parser.add_argument("-m", "--mode", choices=("isolate", "metagenomics", "meta", "beta"), default="isolate",
                            help="Workflow mode (default: isolate). meta runs the metagenomic track: its stages are 0 check, 3 assemble, 2 build truth, "
                                 "4 run tools, 5 score, 6 report (docs/METAGENOMICS.md).")
    cli_meta.add_run_options(run_parser)

    from . import command_dictionary
    command_dictionary.add_parsers(sub)
    command_dictionary.apply_help(parser)
    return parser


def cmd_parity_commands():
    from . import cmd_parity
    return cmd_parity.COMMANDS


def network_commands(root):
    """{(command, sub): {"flag": str, "services": set}} from the `used_by` column of config/network_services.tsv.

    A used_by entry that starts with "plasbench " names a command: "plasbench upgrade", "plasbench tools add" (a sub-command),
    "plasbench validate-cohort --online" (only with that flag). Entries that are file paths are for test/test_network_declared.py."""
    from . import netcheck
    return netcheck.command_table(Path(root) / "config" / netcheck.CATALOGUE_NAME)


def installer_needs_network(root, profile):
    """True when `install-tools PROFILE` would really install something (python/tool_installer_registry.needs_network); unreadable registry: assume yes."""
    try:
        sys.path.insert(0, str(Path(root) / "python"))
        import tool_installer_registry as registry
        rows = registry.read_tsv(Path(root) / "config" / "tool_installers.tsv")
        return registry.needs_network(profile, rows)
    except Exception:  # noqa: BLE001 - the pre-flight is a courtesy, never a blocker
        return True


def network_preflight(args, root):
    """Refuse an online-only command before it does anything when the services it needs are unreachable. Returns the message, or None.

    Only the cases that certainly go online are checked: an action that can be done from files on disk must not demand the internet
    (`run` and `check` decide that themselves, in stage 1 and scripts/00_setup.sh)."""
    command = args.command
    if command == "upgrade" and (getattr(args, "archive", None) or getattr(args, "rollback", False)):
        return None                          # installing a file that is already on this computer needs no internet
    table = network_commands(root)
    sub_name = ""
    if command == "tools":
        sub_name = getattr(args, "tools_command", "") or ""
        source = str(getattr(args, "path", "") or "").replace("\\", "/")
        if sub_name == "add" and not re.match(r"^(https?|git|ssh):/|^git@", source):
            return None                      # a folder or manifest on disk
    elif command == "analysis":
        sub_name = getattr(args, "name", "") or ""
    elif command == "update-tools":
        if getattr(args, "dry_run", False) or not getattr(args, "yes", False):      # looking at versions or printing the plan needs no internet
            return None
    elif command == "install-tools":
        # Nothing is fetched for an inspection action, a dry run, a built-in profile, a manual profile (exit 20) or an unknown name (exit 2): say so, do not demand the internet.
        if getattr(args, "dry_run", False) or not installer_needs_network(root, getattr(args, "profile", "core")):
            return None
    entry = table.get((command, sub_name))
    if entry is None:
        return None
    if entry["flag"] and not getattr(args, entry["flag"].lstrip("-").replace("-", "_"), False):
        return None
    from . import netcheck
    try:
        netcheck.require(sorted(entry["services"]), action=f"plasbench {command}" + (f" {sub_name}" if sub_name else ""))
    except netcheck.NoInternet as exc:
        return exc.message
    return None


def net_command(args):
    from . import netcheck
    answer = netcheck.check(args.service or None)
    if args.json:
        print(json.dumps(answer, indent=2))
    else:
        print(netcheck.status_table(answer))
    return 0 if answer["state"] in ("online", "assumed_online") else 3


def scan_isolates_command(args, root):
    """plasbench scan-isolates FOLDER: print what was found; with --write-sheet place the isolates in-process (same function as init-local)."""
    from . import isolate_scan
    res = isolate_scan.scan(args.folder, max_depth=args.max_depth, max_files=args.max_files)
    samples = res["samples"]
    need = [s for s in samples if s["status"] != "ready"]
    if args.json:
        print(isolate_scan.dump(res))
    else:
        short = lambda p: Path(p).name if p else "-"  # noqa: E731
        print(f"{'sample':<22}{'reads 1':<28}{'reads 2':<28}{'reference':<26}{'confidence':<11}status / issues")
        for s in samples:
            issues = "; ".join(i["message"] for i in s["issues"] if i["level"] != "info")
            print(f"{s['sample_id']:<22.21}{short(s['reads_1']):<28.27}{short(s['reads_2']):<28.27}{short(s['reference']):<26.25}{s['confidence']:<11}{s['status']}" + (f": {issues}" if issues else ""))
        for u in res["unrecognised"]:
            print(f"  ignored/unmatched: {u['count']} x {u['kind']}")
        for key, n in sorted(res["skipped"].items()):
            print(f"  skipped: {n} x {key.replace('_', ' ')}")
        for w in res["warnings"]:
            print(f"  warning: {w}")
        print(f"{len(samples)} isolate(s): {len(samples) - len(need)} complete, {len(need)} need attention.")
    code = 0 if samples and not need and not res["cancelled"] and not res["warnings"] else 3
    if args.write_sheet:
        sheet = Path(args.write_sheet)
        sheet = sheet if sheet.is_absolute() else root / sheet
        data_dir = args.data_dir or configured_data_dir(root)
        review = [s for s in samples if s["status"] == "review"]
        confirm = args.yes
        if review and not confirm and sys.stdin.isatty() and not args.json:
            confirm = input(f"{len(review)} isolate(s) only need review (see above). Place them anyway? [y/N] ").strip().lower() in ("y", "yes")
        done = isolate_scan.stage(samples, data_dir, sheet, link=args.link, confirm=confirm, root=root)
        out = sys.stderr if args.json else sys.stdout
        for r in done["results"]:
            print(f"{'placed ' if r['ok'] else 'skipped'} {r['sample_id']}" + ("" if r["ok"] else ": " + " ".join(r["messages"])), file=out)
        print(f"{len(done['staged'])} placed in {data_dir}; sheet: {sheet}", file=out)
        if len(done["staged"]) < len(samples):
            code = 3
    return code


def main(argv=None):
    plan_argv = batching.rewrite_plan_argv(sys.argv[1:] if argv is None else argv)
    if plan_argv is not None:
        argv = plan_argv
    parser = build_parser()
    args = parser.parse_args(argv)
    # Keep accepted shorthand spellings out of downstream control flow and
    # manifests. The stored mode is always the scientifically explicit name.
    if getattr(args, "mode", "") in {"meta", "beta"}:
        args.mode = "metagenomics"

    # See the note on the "stages" argument above: validated here rather than
    # via argparse's own `choices`.
    invalid_stages = [s for s in getattr(args, "stages", []) or [] if s not in VALID_STAGES]
    if invalid_stages:
        parser.error("argument stages: invalid choice: {} (choose from {})".format(
            ", ".join(repr(s) for s in invalid_stages),
            ", ".join(repr(s) for s in sorted(VALID_STAGES))))
    # The PlasBench folder: --project-root, PLASBENCH_HOME, the current folder (or a parent), the folder recorded at install time, the checkout this program was imported from,
    # ~/PlasBench (plasbench/roots.py). The report opener is deliberately standalone; every other command needs the release tree.
    if args.command == "net":
        raise SystemExit(net_command(args))
    root, how, tried = roots.resolve(args.project_root)
    roots.set_active(root)
    from . import netcheck, netgate
    if netcheck.refresh():
        netgate.SERVICES = tuple(netcheck.SERVICES)
    if args.command == "ui-state":
        raise SystemExit(ui_state_command(args, root, how))
    if args.command == "stop":
        from . import stopall
        raise SystemExit(stopall.command(args, env=stopall.Env(roots=[root] if root else [])))
    if args.command == "issue-report":
        from . import issue_report
        raise SystemExit(issue_report.command(args, root, how))
    if args.command == "peap":
        from . import peap as peap_cli
        raise SystemExit(peap_cli.command(args, root, how))
    if args.command in ("ask", "ai"):   # AI help (plasbench/ai_cli.py): works without a PlasBench folder; settings are read from it when there is one
        from . import ai_cli
        raise SystemExit(ai_cli.command(args, root))
    if args.command != "open-report":
        if root is None:
            print("[plasbench] ERROR: " + roots.not_found_message(tried), file=sys.stderr)
            raise SystemExit(2)
        if not is_project_root(root):
            parser.error(f"{root} is not a PlasBench release/source directory (scripts/run_all.sh missing). Pass --project-root /path/to/PlasBench, or cd into it.")
        mutating = args.command in ("run", "upgrade", "install-tools", "update-tools", "init-local", "reconstruct", "intake")
        if how not in ("the current folder", "given with --project-root") or (mutating and not getattr(args, "json", False)):
            print(f"[plasbench] Using the PlasBench folder {root} ({how})", file=sys.stderr)
    anchor_user_paths(args, sys.argv[1:] if argv is None else argv, root)
    if args.command in cmd_parity_commands():
        from . import cmd_parity
        raise SystemExit(cmd_parity.dispatch(args, root))
    problem = network_preflight(args, root)
    if problem:
        print(f"[plasbench] ERROR: {problem}", file=sys.stderr)
        raise SystemExit(3)
    if args.command in ("hpc", "results", "logs", "tail"):
        from . import cmd_hpc
        raise SystemExit(cmd_hpc.dispatch(args, root, parser))
    if args.command == "ui":
        from .webui import serve
        serve(root, port=args.port, open_browser=not args.no_browser, tab=args.tab, new_instance=args.new_instance, port_wait=args.port_wait, handoff_file=args.handoff_file)
        return 0
    if args.command == "cohort-summary":
        from . import sheet_filter
        raise SystemExit(sheet_filter.cohort_summary_command(args, root))
    if args.command == "coverage":
        roots.ensure_python_on_path()
        import taxon_coverage
        raise SystemExit(taxon_coverage.command(args))
    if args.command == "enrich-sheet":
        from . import enrich_sheet
        raise SystemExit(enrich_sheet.command(args, root))
    if args.command == "runtime":
        raise SystemExit(runtime_command(args, root))
    if args.command == "picker-check":
        from . import picker_check
        return picker_check.main((["--interactive"] if args.interactive else []) + ["--seconds", str(args.seconds)] + (["--json"] if args.json else []))
    if args.command == "install-git":
        from . import install_git
        return install_git.main((["--force"] if args.force else []) + (["--dry-run"] if args.dry_run else []))
    if args.command == "desktop-icon":
        from . import desktop
        return desktop.main(["--project-root", str(root)] + (["--remove"] if args.remove else [])
                            + (["--no-desktop"] if args.no_desktop else []))
    if args.command == "scan-isolates":
        raise SystemExit(scan_isolates_command(args, root))
    if args.command == "batches":
        if args.batches_command == "plan":
            parser.error("use: plasbench batches plan --cohort NAME --batch-size N")
        raise SystemExit(batching.batches_command(args, root, parser))
    if args.command == "commands":
        from . import command_dictionary
        raise SystemExit(command_dictionary.command(args, build_parser()))
    if args.command in ("disk-usage", "clean"):
        from . import cleanup
        raise SystemExit(cleanup.disk_usage_command(args, root) if args.command == "disk-usage" else cleanup.clean_command(args, root))
    if args.command == "demo":
        code = run([bash_command(), "test/run_demo.sh"], root)
    elif args.command == "open-report":
        report = args.report or cli_meta.report_in(args.results_dir)
        if open_report_in_browser(report):
            print(f"[plasbench] Opening report: {Path(report).resolve()}")
            code = 0
        else:
            code = 2
    elif args.command == "report-pdf":
        report = args.report or cli_meta.report_in(args.results_dir)
        command = [sys.executable, str(root / "python" / "export_report_pdf.py"), "--report", str(report)]
        if args.out:
            command += ["--out", str(args.out)]
        code = run(command, root)
    elif args.command in ("regenerate-visuals", "rebuild-report", "check-results"):
        checking = args.command == "check-results"
        command = [sys.executable, str(root / "python" / "regenerate_visuals.py"), "check" if checking else "regenerate", str(Path(args.results_dir).resolve())]
        for flag in ("data_dir", "cohort", "samples"):
            if getattr(args, flag, None):
                command += ["--" + flag.replace("_", "-"), str(Path(getattr(args, flag)).resolve())]
        if args.json:
            command.append("--json")
        if not checking:
            if args.only:
                command += ["--only", args.only]
            if args.predictions_dir:
                command += ["--predictions-dir", str(Path(args.predictions_dir).resolve())]
            for flag in ("dry_run", "yes", "force", "report"):
                if getattr(args, flag):
                    command.append("--" + flag.replace("_", "-"))
        code = run(command, root)
    elif args.command == "profile-run":
        from . import studies
        if args.results_dir:
            results_dir = Path(args.results_dir)
        elif args.study:
            try:
                results_dir = studies.study_path(root, args.study) / "results"
            except ValueError as exc:
                parser.error(str(exc))
        else:
            listed = studies.list_studies(root)
            results_dir = (Path(listed[0]["path"]) / "results") if listed else (root / "results")
        command = [sys.executable, str(root / "python" / "run_profile.py"), "--results-dir", str(results_dir)]
        record = {}
        try:
            record = json.loads((results_dir.parent / "study.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        data_dir = args.data_dir or record.get("data_dir")
        if data_dir:
            command += ["--data-dir", str(data_dir)]
        for flag in ("json", "summary"):
            if getattr(args, flag):
                command.append("--" + flag)
        code = run(command, root)
    elif args.command in ("status", "diagnose"):
        from . import studies
        if args.exit_code or args.all:
            from . import cmd_hpc
            try:
                raise SystemExit(cmd_hpc.status_command(args, root))
            except ValueError as exc:
                print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
                raise SystemExit(2)
        if args.results_dir:
            results_dir = Path(args.results_dir)
        elif args.study:
            try:
                results_dir = studies.study_path(root, args.study) / "results"
            except ValueError as exc:
                parser.error(str(exc))
            if not results_dir.parent.is_dir():
                parser.error(f"there is no study named {args.study} (looked for {results_dir.parent})")
        else:
            listed = studies.list_studies(root)
            results_dir = (Path(listed[0]["path"]) / "results") if listed else (root / "results")
        command = [sys.executable, str(root / "python" / "run_status.py"), "--results-dir", str(results_dir)]
        record = {}
        try:
            record = json.loads((results_dir.parent / "study.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        if record.get("data_dir"):
            command += ["--data-dir", str(record["data_dir"])]
        if args.command == "diagnose":
            command.append("--diagnose")
        if args.json:
            command.append("--json")
        if args.watch:
            command += ["--watch", str(args.watch)]
        code = run(command, root)
    elif args.command == "test":
        code = run([bash_command(), "test/run_tests.sh"], root)
    elif args.command == "upgrade":
        update_script = root / "update.sh"
        if not update_script.is_file():
            parser.error(f"upgrade script not found at {update_script}")
        command = [bash_command(), "update.sh"]
        if args.yes:
            command.append("--yes")
        if args.refresh_tools:
            command.append("--refresh-tools")
        if args.check_only:
            command.append("--check-only")
        if args.version:
            command += ["--version", args.version]
        if args.archive:
            command += ["--archive", str(Path(args.archive).expanduser().resolve())]
        if args.rollback:
            command.append("--rollback")
        code = run(command, root)
        if code == 0 and not args.check_only:
            code = verify_after_upgrade(root)
    elif args.command == "check":
        command = [bash_command(), "scripts/00_setup.sh"]
        if args.yes:
            command.append("--yes")
        if args.with_addons:
            os.environ["SETUP_ADDONS"] = ",".join(name.strip() for name in args.with_addons.split(",") if name.strip())
        check_runtime = chosen_runtime(args, root)
        code = run_in_runtime(check_runtime, command, ["bash"] + command[1:], root, None, args.yes, "plasbench check")
        if check_runtime == "conda":      # optional companions your settings use (MultiQC, QUAST ...): advice only, never changes the exit code
            run([sys.executable, "python/support_tools.py", "advice"], root)
    elif args.command == "init-local":
        data_dir = args.data_dir or configured_data_dir(root)
        command = [sys.executable, "python/init_local_sample.py",
                   "--sample", args.sample, "--reads-1", args.reads_1, "--reads-2", args.reads_2,
                   "--data-dir", str(data_dir), "--samples", args.samples,
                   "--accession", args.accession, "--link", args.link]
        if args.reference:
            command.extend(["--reference", args.reference])
        if args.sequence_report:
            command.extend(["--sequence-report", args.sequence_report])
        if args.prefix:
            command.extend(["--prefix", args.prefix])
        if args.force:
            command.append("--force")
        if args.long_reads:
            command.extend(["--long-reads", args.long_reads])
        if args.truth_independent_of_long_reads:
            command.append("--truth-independent-of-long-reads")
        code = run(command, root)

    elif args.command == "intake":
        extra = list(args.intake_args)
        if args.action in ("stage", "check") and "--data-dir" not in extra and "-h" not in extra and "--help" not in extra:
            extra += ["--data-dir", str(configured_data_dir(root))]
        code = run([sys.executable, "python/intake.py", args.action, *extra], root)
    elif args.command == "validate-cohort":
        command = [sys.executable, "python/validate_cohort.py", "--samples", str(args.samples)]
        if args.online:
            command.append("--online")
        if args.email:
            command.extend(["--email", args.email])
        if args.api_key:
            command.extend(["--api-key", args.api_key])
        if args.write_lock:
            command.extend(["--write-lock", str(args.write_lock)])
        if args.verify_lock:
            command.extend(["--verify-lock", str(args.verify_lock)])
        if args.ledger:
            command.extend(["--ledger", str(args.ledger)])
        if args.workers:
            command.extend(["--workers", str(args.workers)])
        code = run(command, root)
    elif args.command == "panels":
        command = [sys.executable, "python/benchmark_panels.py", args.panels_action]
        if args.panels_action == "validate":
            if args.manifest:
                command.append(str(args.manifest))
            if args.no_lock:
                command.append("--no-lock")
            if args.online:
                command.append("--online")
        elif args.panels_action == "draft":
            command += [str(args.manifest.resolve()), args.release]
        elif args.panels_action == "lock":
            command.append(str(args.manifest))
        code = run(command, root)
    elif args.command == "submission":
        code = score_submission(args, root) if args.submission_action == "score" else run(submission_command(args), root)
    elif args.command == "benchmark":
        if not args.task:
            print("Choose one: " + ", ".join(sorted(BENCHMARK_TASKS)) + ". Example: plasbench benchmark gate")
            code = 0
        else:
            code = run(benchmark_command(args), root)
    elif args.command == "metric-audit":
        command = [sys.executable, "python/metric_audit.py", args.action]
        if args.registry:
            command.extend(["--registry", str(args.registry)])
        code = run(command, root)
    elif args.command == "validate-orthogonal-evidence":
        command = [sys.executable, "python/validate_orthogonal_evidence.py", "--evidence", str(args.evidence)]
        if args.out:
            command.extend(["--out", str(args.out)])
        code = run(command, root)
    elif args.command == "analysis":
        if args.list or not args.name:
            for name, (script, summary) in sorted(ANALYSES.items()):
                print(f"{name:26s} {summary}  [{script}]")
            code = 0
        else:
            code = run([sys.executable, f"python/{ANALYSES[args.name][0]}", *args.analysis_args], root)
    elif args.command == "derive-amr-truth":
        code = run([sys.executable, "python/derive_amr_truth.py", "--features", str(args.features),
                    "--truth", str(args.truth), "--out", str(args.out)], root)
    elif args.command == "amr-truth":
        code = run(amr_truth_command(args), root)
    elif args.command == "promote-amr-truth":
        command = [sys.executable, "python/promote_amr_truth.py", "--draft", str(args.draft), "--truth", str(args.truth), "--reviewed-by", args.reviewed_by,
                   "--database-version", args.database_version]
        if args.out:
            command.extend(["--out", str(args.out)])
        if args.confirm_reviewed:
            command.append("--confirm-reviewed")
        if args.force:
            command.append("--force")
        code = run(command, root)
    elif args.command == "audit-truth-labels":
        code = run([sys.executable, "python/audit_truth_labels.py", "--data-dir", str(args.data_dir),
                    "--out", str(args.out)], root)
    elif args.command == "curate-cohort":
        command = [sys.executable, "python/curate_cohort.py", "--candidates", str(args.candidates),
                   "--out-dir", str(args.out_dir)]
        if args.email:
            command.extend(["--email", args.email])
        if args.api_key:
            command.extend(["--api-key", args.api_key])
        if args.ledger:
            command.extend(["--ledger", str(args.ledger)])
        code = run(command, root)
    elif args.command == "build-ledger":
        command = [sys.executable, "python/build_accession_ledger.py",
                   "--cohorts-dir", str(args.cohorts_dir), "--out", str(args.out)]
        code = run(command, root)
    elif args.command == "prepare-contribution":
        command = [sys.executable, "python/prepare_contribution.py", "--cohort", args.cohort,
                   "--new-rows", str(args.new_rows), "--scores", str(args.scores),
                   "--cohorts-dir", str(args.cohorts_dir)]
        if args.tool_status:
            command.extend(["--tool-status", str(args.tool_status)])
        if args.branch_label:
            command.extend(["--branch-label", args.branch_label])
        if args.email:
            command.extend(["--email", args.email])
        if args.api_key:
            command.extend(["--api-key", args.api_key])
        code = run(command, root)
    elif args.command == "discover-cohort":
        command = [sys.executable, "python/discover_ncbi_cohort.py", "--out-dir", str(args.out_dir),
                   "--max-assemblies", str(args.max_assemblies)]
        for organism in args.organism:
            command.extend(["--organism", organism])
        for country in args.country:
            command.extend(["--country", country])
        if args.negative_controls:
            command.append("--negative-controls")
        if args.email:
            command.extend(["--email", args.email])
        if args.api_key:
            command.extend(["--api-key", args.api_key])
        code = run(command, root)
    elif args.command == "collect-truth-provenance":
        command = [sys.executable, "python/collect_truth_provenance.py", "--samples", str(args.samples),
                   "--evidence-out", str(args.evidence_out)]
        if args.sheet_out:
            command.extend(["--sheet-out", str(args.sheet_out)])
        if args.api_key:
            command.extend(["--api-key", args.api_key])
        code = run(command, root)
    elif args.command == "net-bench":
        command = [sys.executable, "python/net_bench.py", "--run", args.run, "--mib", str(args.mib), "--seconds", str(args.seconds), "--settings", args.settings]
        if args.url:
            command.extend(["--url", args.url])
        if args.json:
            command.append("--json")
        code = run(command, root)
    elif args.command == "discover-design-cohort":
        command = [sys.executable, "python/discover_design_cohort.py", "--out", str(args.out),
                   "--evidence-out", str(args.evidence_out), "--ledger", str(args.ledger),
                   "--target-clusters", str(args.target_clusters), "--max-reports", str(args.max_reports),
                   "--max-checks", str(args.max_checks)]
        for species in args.species:
            command.extend(["--species", species])
        if args.existing:
            command.extend(["--existing", str(args.existing)])
        if args.api_key:
            command.extend(["--api-key", args.api_key])
        code = run(command, root)
    elif args.command == "review-candidates":
        code = run([sys.executable, "python/review_candidate_cohort.py", "--candidates", str(args.candidates), "--out-dir", str(args.out_dir), "--max-per-bioproject", str(args.max_per_bioproject), "--max-per-organism", str(args.max_per_organism)], root)
    elif args.command == "import-contributed-cohort":
        command = [sys.executable, "python/import_contributed_cohort.py", "--out-dir", str(args.out_dir),
                   "--released-after", args.released_after, "--released-before", args.released_before,
                   "--min-clusters", str(args.min_clusters), "--max-clusters-per-species", str(args.max_clusters_per_species),
                   "--seed", str(args.seed)]
        if args.pool:
            command.extend(["--pool", str(args.pool)])
        if args.date_basis:
            command.extend(["--date-basis", args.date_basis])
        for flag, values in (("--species", args.species), ("--country", args.country), ("--region", args.region)):
            for value in values:
                command.extend([flag, value])
        if args.allow_short_read_first:
            command.append("--allow-short-read-first")
        if args.all_members:
            command.append("--all-members")
        if args.arm:
            command.extend(["--arm", args.arm])
        code = run(command, root)
    elif args.command == "compare-published":
        command = [sys.executable, "python/compare_published.py", "--results-dir", str(args.results_dir), "--samples", str(args.samples)]
        for flag, value in (("--scores", args.scores), ("--out-prefix", args.out_prefix), ("--html", args.html)):
            if value:
                command.extend([flag, str(value)])
        code = run(command, root)
    elif args.command == "build-publication-cohorts":
        command = [sys.executable, "python/build_publication_cohorts.py", "--out-dir", str(args.out_dir)]
        for item in args.resolved:
            command.extend(["--resolved", str(item)])
        if args.audit:
            command.extend(["--audit", str(args.audit)])
        code = run(command, root)
    elif args.command == "selection-report":
        command = [sys.executable, "python/build_selection_report.py", "--name", args.name, "--sheet", str(args.sheet),
                   "--importer-dir", str(args.importer_dir), "--resolver-dir", str(args.resolver_dir), "--out", str(args.out)]
        for flag, value in (("--importer-command", args.importer_command), ("--resolver-command", args.resolver_command), ("--validate-command", args.validate_command)):
            if value:
                command.extend([flag, value])
        code = run(command, root)
    elif args.command == "resolve-contributed-cohort":
        command = [sys.executable, "python/resolve_contributed_cohort.py", "--out-dir", str(args.out_dir),
                   "--target-per-species", str(args.target_per_species), "--min-recent", str(args.min_recent)]
        for path in args.candidates:
            command.extend(["--candidates", str(path)])
        if args.cache:
            command.extend(["--cache", str(args.cache)])
        if args.allow_shared_bioproject:
            command.append("--allow-shared-bioproject")
        if args.workers:
            command.extend(["--workers", str(args.workers)])
        code = run(command, root)
    elif args.command == "install-conda":
        command = [bash_command(), "env/bootstrap_conda.sh"]
        if args.yes:
            command.append("--yes")
        if args.prefix:
            command.extend(["--prefix", str(args.prefix)])
        code = run(command, root)
    elif args.command == "update-tools":
        from . import tool_update
        code = tool_update.command(args, root, runtime=chosen_runtime(args, root))
    elif args.command == "install-tools":
        command = [bash_command(), "env/install_tools.sh", "--env", args.env]
        if args.yes:
            command.append("--yes")
        command.append(args.profile)
        # `install-tools docker` installs Docker itself on this computer and the inspection actions touch no environment: those never go into a container.
        host_only = args.profile in ("docker", "list", "plan", "validate", "locked") or args.dry_run
        runtime = "conda" if host_only else chosen_runtime(args, root)
        extra = {"PLASBENCH_INSTALL_DRY_RUN": "1"} if args.dry_run else {}
        if getattr(args, "hello_world", False):
            extra["PLASBENCH_DOCKER_HELLO"] = "1"
        if getattr(args, "start", False):
            extra["PLASBENCH_DOCKER_START"] = "1"
        if getattr(args, "open_integration", False):
            extra["PLASBENCH_DOCKER_OPEN_INTEGRATION"] = "1"
        if getattr(args, "wait", None) is not None:
            extra["PLASBENCH_DOCKER_WAIT"] = str(args.wait)
        code = run_in_runtime(runtime, command, ["bash"] + command[1:], root, extra or None, args.yes, "plasbench install-tools")
        # Installing a tool sets up its database too (python/tool_databases.py); each download script skips what is already there.
        if code == 0 and args.yes and not host_only:
            db_command = [sys.executable, "python/tool_databases.py", "after-install", args.profile]
            code = run_in_runtime(runtime, db_command, ["python3"] + db_command[1:], root, None, args.yes, "plasbench install-tools")
        elif code == 0 and not args.yes and not host_only:
            run([sys.executable, "python/tool_databases.py", "hint", args.profile], root)       # a tool you added may still have a database to download

    elif args.command == "support-tools":
        code = run([sys.executable, "python/support_tools.py"] + list(args.rest), root)
    elif args.command == "tools":
        if args.tools_command == "install":
            command = [bash_command(), "env/install_tools.sh", "--env", args.env, args.name]
            runtime = chosen_runtime(args, root)
            code = run_in_runtime(runtime, command, ["bash"] + command[1:], root, None, False, "plasbench tools install")
            if code == 0:
                db_command = [sys.executable, "python/tool_databases.py", "after-install", args.name]
                code = run_in_runtime(runtime, db_command, ["python3"] + db_command[1:], root, None, False, "plasbench tools install")
        else:
            command = [sys.executable, "python/user_tools.py", args.tools_command]
            if args.tools_command in ("validate", "show", "new", "remove") and getattr(args, "name", None):
                command.append(args.name)
            if args.tools_command == "new" and args.dir:
                command.extend(["--dir", str(args.dir)])
            if args.tools_command == "new":
                for flag, value in (("--task", args.task), ("--source", args.source), ("--url", args.url), ("--sha256", args.sha256),
                                    ("--local-path", args.local_path), ("--output-format", args.output_format)):
                    if value:
                        command.extend([flag, value])
            if args.tools_command == "add":
                command.append(str(args.path.resolve()))
            code = run(command, root)
    elif args.command == "candidate-dataset":
        command = [sys.executable, "python/build_candidate_quality_dataset.py", "--scores", str(args.scores),
                   "--sample-sheet", str(args.samples), "--results-dir", str(args.results_dir),
                   "--out-prefix", str(args.out_prefix)]
        if args.tool_status:
            command.extend(["--tool-status", str(args.tool_status)])
        code = run(command, root)
    elif args.command == "import-external-benchmark":
        command = [sys.executable, "python/import_external_benchmark.py", "--predictions", str(args.predictions),
                   "--out-dir", str(args.out_dir), "--source-repository", args.source_repository,
                   "--source-revision", args.source_revision, "--citation", args.citation]
        if args.ani:
            command.extend(["--ani", str(args.ani)])
        code = run(command, root)
    elif args.command == "depth-ladder":
        code = run([sys.executable, "python/make_depth_ladder.py", "--samples", str(args.samples),
                    "--data-dir", str(args.data_dir), "--out-dir", str(args.out_dir),
                    "--depths", args.depths, "--seed", str(args.seed)], root)
    elif args.command == "depth-report":
        code = run([sys.executable, "python/summarize_depth_ladder.py", "--scores", str(args.scores),
                    "--manifest", str(args.manifest), "--out-prefix", str(args.out_prefix),
                    "--metric", args.metric], root)
    elif args.command == "read-quality-ladder":
        code = run([sys.executable, "python/make_read_quality_ladder.py", "--samples", str(args.samples),
                    "--data-dir", str(args.data_dir), "--out-dir", str(args.out_dir),
                    "--rungs", args.rungs], root)
    elif args.command == "read-quality-report":
        code = run([sys.executable, "python/summarize_read_quality_ladder.py", "--scores", str(args.scores),
                    "--manifest", str(args.manifest), "--out-prefix", str(args.out_prefix),
                    "--metric", args.metric], root)
    elif args.command == "select-candidates":
        command = [sys.executable, "python/select_operational_method.py", "--scores", str(args.scores),
                   "--sample-sheet", str(args.samples), "--results-dir", str(args.results_dir),
                   "--out-prefix", str(args.out_prefix), "--min-samples", str(args.min_samples),
                   "--min-coverage", str(args.min_coverage), "--analysis-track", args.analysis_track]
        if args.tool_status:
            command.extend(["--tool-status", str(args.tool_status)])
        code = run(command, root)
    elif args.command == "select-unknown":
        command = [sys.executable, "python/select_unknown_sample.py", "--recommendations", str(args.recommendations),
                   "--sample-id", args.sample_id, "--results-dir", str(args.results_dir),
                   "--organism", args.organism, "--gram-group", args.gram_group,
                   "--analysis-track", args.analysis_track]
        if args.out:
            command.extend(["--out", str(args.out)])
        code = run(command, root)
    elif args.command == "reconstruct":
        command = [bash_command(), "scripts/08_operational_reconstruct.sh",
                   "--sample", args.sample, "--sra", args.sra,
                   "--organism", args.organism, "--gram-group", args.gram_group,
                   "--analysis-track", args.analysis_track]
        if args.tool:
            command.extend(["--tool", args.tool])
        if args.recommendations:
            command.extend(["--recommendations", str(args.recommendations)])
        if args.recommendation_model:
            command.extend(["--recommendation-model", str(args.recommendation_model)])
        if args.read_depth_x is not None:
            command.extend(["--read-depth-x", str(args.read_depth_x)])
        env = {}
        for argument, variable in (("data_dir", "DATA_DIR"), ("results_dir", "RESULTS_DIR"), ("log_dir", "LOG_DIR")):
            value = getattr(args, argument)
            if value:
                env[variable] = value.resolve().as_posix()
        runtime = chosen_runtime(args, root)     # the tools run where `plasbench run` would run them (conda, or the container)
        container = command_in_container(command, root) if runtime != "conda" else command
        if container is None:
            print(f"[plasbench] ERROR: with the {runtime} runtime, --recommendations and --recommendation-model files must be inside the PlasBench "
                  f"folder ({root}). Copy the file there, or run with the conda runtime.", file=sys.stderr)
            code = 2
        else:
            code = run_in_runtime(runtime, command, container, root, env, False, "plasbench reconstruct")
    elif args.command == "docs":
        print_docs(root, args.topic)
        code = 0
    elif args.command == "concept-note":
        print_concept_note(root)
        code = 0
    elif args.command in cli_meta.NAMES:
        code = cli_meta.forward(args, root, parser, run, announce_report)
    elif args.command == "audit-meta-cohort":
        command = [sys.executable, "python/audit_metagenomic_cohort.py", "--manifest", str(args.manifest), "--out", str(args.out)]
        if args.release_ready:
            command.append("--release-ready")
        code = run(command, root)
    elif args.command == "design-meta-synthetic":
        code = run([sys.executable, "python/design_synthetic_communities.py", "--members", str(args.members),
                    "--out-dir", str(args.out_dir), "--seed", str(args.seed), "--simulator", args.simulator,
                    "--simulator-version", args.simulator_version, "--container-image", args.container_image,
                    "--container-digest", args.container_digest], root)
    elif args.command == "validate-meta-intake":
        code = run([sys.executable, "python/validate_metagenomic_intake.py", "--intake", str(args.intake)], root)
    elif args.command == "materialize-meta-bmock12":
        code = run([sys.executable, "python/materialize_bmock12_truth.py", "--out-dir", str(args.out_dir),
                    "--source-manifest", str(args.source_manifest), "--retries", str(args.retries)], root)
    elif args.command == "normalize-meta-classifier":
        command = [sys.executable, "python/normalize_metagenomic_classifier.py", "--tool", args.tool,
                   "--input", str(args.input), "--out", str(args.out), "--threshold", str(args.threshold)]
        code = run(command, root)
    elif args.command == "import-mobilome-evidence":
        command = [sys.executable, "python/import_mobilome_evidence.py", "--gff", str(args.gff),
                   "--community", args.community, "--sample", args.sample, "--out", str(args.out)]
        code = run(command, root)
    elif args.command == "run" and args.mode == "metagenomics":
        code = cli_meta.run_mode(args, root, argv or sys.argv[1:], parser, {
            "run": run, "bash_command": bash_command, "write_run_script": write_run_script, "announce_report": announce_report,
            "configured_data_dir": configured_data_dir, "runtime": chosen_runtime, "defaults": vars(build_parser().parse_args(["run"]))})
    else:
        if getattr(args, "meta_tools", None) or getattr(args, "meta_assembler", None) or getattr(args, "predictions_dir", None) and args.command == "run":
            parser.error("--meta-tools, --meta-assembler and --predictions-dir need --mode meta")
        if args.command == "report":
            named = args.results_dir
            if not named and args.study:
                from . import studies
                try:
                    named = studies.study_path(root, args.study) / "results"
                except ValueError as exc:
                    parser.error(str(exc))
            if named and cli_meta.is_meta_results(named):
                code = cli_meta.rebuild_report(named, root, run)
                if code == 0:
                    announce_report(Path(named) / cli_meta.REPORT_NAME, args.open_report, not args.no_report_prompt)
                raise SystemExit(code)
        # Where the tools run is decided first: the study record and the run manifest say it (an explicit --runtime wins over PLASBENCH_RUNTIME).
        os.environ["PLASBENCH_RUNTIME_EFFECTIVE"] = chosen_runtime(args, root)
        if os.environ["PLASBENCH_RUNTIME_EFFECTIVE"] in ("docker", "apptainer") and args.write_script:
            parser.error("--write-script writes a script for the conda environment on this computer; use it with --runtime conda (a Docker run is started by plasbench itself)")
        if args.cohort:
            from . import sheetcheck
            cohort_path = root / "cohorts" / f"{args.cohort}.tsv"
            # Only real benchmark sheets are offered: the accession ledger and the metagenomic tables sit in cohorts/ too.
            available = sheetcheck.cohort_sheets(root / "cohorts") if (root / "cohorts").is_dir() else []
            if not cohort_path.is_file():
                parser.error(
                    f"no such cohort '{args.cohort}' ({cohort_path} not found); "
                    f"available: {', '.join(available) if available else 'none'}"
                )
            # A file that is not a benchmark sheet (the accession ledger, for one) is refused here, once, before a study folder is made,
            # instead of failing stage 0 with one error per row. Only what is certainly not a cohort is refused (the ledger, a table with no sample_id);
            # whether a sheet has the curated columns stays stage 0's decision, because REQUIRE_CURATED_METADATA can be switched off in config/local.env.
            problem = sheetcheck.refusal(cohort_path, available)
            if problem:
                parser.error(problem)
            args.samples = cohort_path
        elif args.samples and Path(args.samples).is_file():
            from . import sheetcheck
            if sheetcheck.is_ledger(sheetcheck.header(args.samples)):
                parser.error(sheetcheck.refusal(args.samples, sheetcheck.cohort_sheets(root / "cohorts") if (root / "cohorts").is_dir() else []))
        if args.study and args.results_dir:
            parser.error("give --study or --results-dir, not both")
        if args.write_script:
            dropped = [flag for flag, given in (("--cleanup", getattr(args, "cleanup", None)), ("--submit-profile", getattr(args, "submit_profile", None))) if given]
            if dropped:
                parser.error(f"--write-script writes the stages only and would leave out {', '.join(dropped)}; run without --write-script")
        if getattr(args, "cleanup", None) and args.command != "run":
            parser.error("--cleanup frees disk space after a run: use it with `plasbench run`, or run `plasbench clean` on its own")
        if getattr(args, "keep_data_in_study", False) and args.data_dir:
            parser.error("give --keep-data-in-study or --data-dir, not both")
        if getattr(args, "keep_data_in_study", False) and args.results_dir:
            parser.error("--keep-data-in-study needs a study folder: give it without --results-dir")
        if getattr(args, "study_location", None) and args.results_dir:
            parser.error("--study-location needs a study folder: give it without --results-dir")
        # Every run keeps what it produces in its own study folder (plasbench/studies.py); downloads stay shared.
        # `report` uses a study only when named, so `report --results-dir DIR` and the old layout keep working.
        study_tmp = None
        study_folder = None
        # An explicit RESULTS_DIR in the environment (a script, a container) is honoured like --results-dir.
        explicit_results = bool(os.environ.get("RESULTS_DIR")) and not args.study
        if not args.results_dir and not explicit_results and (args.study or args.command == "run"):
            from . import studies
            try:
                study_name = args.study or studies.default_name(args.cohort, args.samples)
                if args.command == "report" and not studies.study_path(root, study_name).is_dir():
                    parser.error(f"there is no study named {study_name} (looked for {studies.study_path(root, study_name)}); `plasbench runs list` shows the known ones")
                folder = studies.prepare(root, study_name, args.samples if args.command == "run" else None,
                                         args.cohort, argv or sys.argv[1:], location=getattr(args, "study_location", None))
                if args.command == "run":
                    depth_cap, depth_note = studies.resolve_depth_cap(folder, getattr(args, "read_depth_cap", None))
                    if depth_cap is not None:
                        args.read_depth_cap = depth_cap
                    if depth_note:
                        print(f"[plasbench] {depth_note}")
                    data_folder, data_note = studies.resolve_data(root, folder, getattr(args, "keep_data_in_study", False), args.data_dir, configured_data_dir(root))
                    if data_folder is not None:
                        args.data_dir = data_folder
            except ValueError as exc:
                parser.error(str(exc))
            if args.command == "run" and data_note:
                print(f"[plasbench] {data_note}")
            args.results_dir = folder / "results"
            study_folder = folder
            if not args.log_dir:
                args.log_dir = folder / "logs"
            study_tmp = (folder / "tmp").resolve().as_posix()
            print(f"[plasbench] Study folder: {folder}")
        from . import sheet_filter
        if sheet_filter.has_filters(args):      # metadata filters first: --independent-truth-only and --max-isolates then work on the filtered sheet
            source_sheet = args.samples or Path(os.environ.get("SAMPLE_SHEET") or root / "config" / "accessions.tsv")
            try:
                filtered = sheet_filter.apply_cli(args, source_sheet, args.results_dir or Path(os.environ.get("RESULTS_DIR") or root / "results"))
            except sheet_filter.FilterError as exc:
                parser.error(str(exc))
            args.samples = filtered.path or args.samples
        if getattr(args, "independent_truth_only", False):
            from . import sheet_limit
            source_sheet = args.samples or Path(os.environ.get("SAMPLE_SHEET") or root / "config" / "accessions.tsv")
            try:
                only = sheet_limit.independent_truth_only(source_sheet, args.results_dir or Path(os.environ.get("RESULTS_DIR") or root / "results"))
            except ValueError as exc:
                parser.error(str(exc))
            args.samples = only.path
            print(f"[plasbench] --independent-truth-only: running {only.kept} of {only.total} isolates of {Path(source_sheet).name} (copy: {only.path})")
        if getattr(args, "max_isolates", None) is not None:
            from . import sheet_limit
            source_sheet = args.samples or Path(os.environ.get("SAMPLE_SHEET") or root / "config" / "accessions.tsv")
            limit_dir = args.results_dir or Path(os.environ.get("RESULTS_DIR") or root / "results")
            try:
                limited = sheet_limit.limit_sheet(source_sheet, args.max_isolates, limit_dir, args.isolate_order)
            except ValueError as exc:
                parser.error(str(exc))
            if limited.path:
                args.samples = limited.path
                how = "a balanced selection" if ".balanced_" in limited.path.name else "the first rows, in file order"
                print(f"[plasbench] --max-isolates {args.max_isolates}: running {limited.kept} of {limited.total} "
                      f"isolates of {Path(source_sheet).name}, {how} (copy: {limited.path})")
            else:
                print(f"[plasbench] --max-isolates {args.max_isolates}: {Path(source_sheet).name} has only {limited.total}; running all of them")
        if args.command == "run" and batching.wants_batches(args):
            # Batched run (plasbench/batching.py): the sheet, filters and limits above have produced the isolates to cut into batches; each batch re-runs this command in its own results folder.
            raise SystemExit(batching.command_run(
                args, parser, root, argv or sys.argv[1:], study_folder,
                args.samples or Path(os.environ.get("SAMPLE_SHEET") or root / "config" / "accessions.tsv"),
                args.results_dir or Path(os.environ.get("RESULTS_DIR") or root / "results"), args.data_dir, study_tmp))
        env = {}
        if getattr(args, "submit_profile", None) or getattr(args, "submit_yes", False):
            # checked before the run starts: hours later is too late to learn the profile was unusable
            if not (args.submit_profile and args.panel_manifest):
                parser.error("--submit-profile needs --panel-manifest (the panel the results are submitted to), and --submit-yes needs --submit-profile")
            sys.path.insert(0, str(root / "python"))
            import submission_bundle
            try:
                profile = submission_bundle.load_profile(args.submit_profile)
            except submission_bundle.BundleError as exc:
                parser.error(str(exc))
            absent = [key for key in ("tool", "tool_source", "license") if not str(profile.get(key) or "").strip()]
            if absent:
                parser.error(f"--submit-profile {args.submit_profile} lacks: {', '.join(absent)}")
        if getattr(args, "panel_manifest", None):
            sys.path.insert(0, str(root / "python"))
            from benchmark_panels import read_tsv as read_panel_tsv, validate as validate_panel
            panel_path = Path(args.panel_manifest).resolve()
            if not panel_path.is_file():
                parser.error(f"--panel-manifest: there is no file at {panel_path}")
            panel_result = validate_panel(panel_path)
            if not panel_result["valid"]:
                parser.error("--panel-manifest is not a valid locked public panel:\n  " + "\n  ".join(panel_result["errors"]))
            panel_data = json.loads(panel_path.read_text(encoding="utf-8"))
            if panel_data["status"] != "public_regression":
                parser.error("--panel-manifest must identify a public_regression release")
            if args.analysis_track and args.analysis_track != panel_data["analysis_track"]:
                parser.error(f"--analysis-track {args.analysis_track} does not match the panel's declared track {panel_data['analysis_track']}")
            declared_rows, _ = read_panel_tsv(root / panel_data["cohort_sheet"])
            declared_ids = {row["sample_id"] for row in declared_rows}
            selected_sheet = args.samples or Path(os.environ.get("SAMPLE_SHEET") or root / "config" / "accessions.tsv")
            selected_rows, _ = read_panel_tsv(selected_sheet)
            selected_ids = {row["sample_id"] for row in selected_rows}
            unknown_ids = sorted(selected_ids - declared_ids)
            if unknown_ids:
                parser.error("--panel-manifest does not cover every selected sample: " + ", ".join(unknown_ids[:20]))
            selection_rules = []
            if getattr(args, "independent_truth_only", False):
                selection_rules.append("--independent-truth-only")
            if getattr(args, "max_isolates", None) is not None:
                selection_rules.append(f"--max-isolates {args.max_isolates}, order={args.isolate_order}")
            selection_rule = ("; ".join(selection_rules) + "; exact selected sample IDs are in the run manifest"
                              if selection_rules else "all rows in the selected cohort sheet")
            # Repository-relative where possible: the same value then names the file on the host, in WSL and inside the container.
            try:
                env["PLASBENCH_PANEL_MANIFEST"] = panel_path.relative_to(Path(root).resolve()).as_posix()
            except ValueError:
                env["PLASBENCH_PANEL_MANIFEST"] = panel_path.as_posix()
            env["PLASBENCH_PANEL_SELECTION_RULE"] = selection_rule
            env["ANALYSIS_TRACK_FILTER"] = panel_data["analysis_track"]
        path_options = {
            "samples": "SAMPLE_SHEET", "data_dir": "DATA_DIR", "results_dir": "RESULTS_DIR",
            "log_dir": "LOG_DIR", "platon_db": "PLATON_DB", "genomad_db": "GENOMAD_DB", "plasme_db": "PLASME_DB",
            "plasgraph2_model_dir": "PLASGRAPH2_MODEL_DIR",
            "gplas2_external_predictions_dir": "GPLAS2_EXTERNAL_PREDICTIONS_DIR",
        }
        for argument, variable in path_options.items():
            value = getattr(args, argument)
            if value:
                # .as_posix() (not str()) so a Windows drive-letter path like
                # F:\foo becomes F:/foo: bash interprets backslashes as escape
                # characters, so an env var carrying raw Windows separators
                # breaks the moment scripts/*.sh use it as a path. A no-op on
                # POSIX hosts, where paths already use forward slashes.
                env[variable] = value.resolve().as_posix()
        if study_tmp:
            env["TMP_DIR"] = study_tmp
        if args.local_inputs:
            env["LOCAL_INPUTS_ONLY"] = "1"
            # A sheet of your own isolates (written by `plasbench intake stage` or init-local) has sample_id, assembly_accession, sra_run and perhaps organism: none of the
            # curated columns of a public cohort. Stage 0 would refuse every row of it unless REQUIRE_CURATED_METADATA=0, which the guides told people to type in front of the
            # command. With --local-inputs and such a sheet that is now the default; a sheet with any curated column is still checked in full, and an explicit setting wins.
            if "REQUIRE_CURATED_METADATA" not in os.environ and args.samples and Path(args.samples).is_file():
                from . import sheetcheck
                cols = sheetcheck.header(args.samples)
                if cols and "sample_id" in cols and not any(c in cols for c in sheetcheck.CURATED_COLUMNS if c != "organism"):
                    env["REQUIRE_CURATED_METADATA"] = "0"
        if args.long_reads_file:
            env["LONG_READS_FILE"] = args.long_reads_file
        if getattr(args, "profile", None):
            env["RUN_PROFILE"] = args.profile
        if args.analysis_track:
            env["ANALYSIS_TRACK_FILTER"] = args.analysis_track
        if args.decision_profile:
            env["DECISION_PROFILE"] = args.decision_profile
        if getattr(args, "read_depth_cap", None):
            from . import studies as _studies
            try:
                env["READ_DEPTH_CAP_X"] = _studies.parse_depth_cap(args.read_depth_cap)
            except ValueError as exc:
                parser.error(str(exc))
        positive_options = {"threads": "THREADS", "memory_gb": "MEMORY_GB", "min_read_len": "MIN_READ_LEN",
                            "parallel_samples": "MAX_PARALLEL_SAMPLES", "parallel_tools": "MAX_PARALLEL_TOOLS",
                            "trycycler_assembly_count": "TRYCYCLER_ASSEMBLY_COUNT"}
        for argument, variable in positive_options.items():
            value = getattr(args, argument)
            if value is not None:
                if value < 1:
                    parser.error(f"--{argument.replace('_', '-')} must be positive")
                env[variable] = str(value)
        for argument, variable in (("assembler", "ASSEMBLER"), ("minimap2_preset", "MINIMAP2_PRESET"), ("flye_read_type", "FLYE_READ_TYPE")):
            value = getattr(args, argument)
            if value:
                env[variable] = value
        for argument, variable in (("mob_recon", "RUN_MOB_RECON"), ("platon", "RUN_PLATON"),
                                   ("plasmidspades", "RUN_PLASMIDSPADES"),
                                   ("gplas2_mob", "RUN_GPLAS2_MOB"), ("gplas2_external", "RUN_GPLAS2_EXTERNAL"),
                                   ("flye_mob_recon", "RUN_FLYE_MOB_RECON"),
                                   ("plassembler", "RUN_PLASSEMBLER"),
                                   ("hybracter_long", "RUN_HYBRACTER_LONG"),
                                   ("hybracter_hybrid", "RUN_HYBRACTER_HYBRID"),
                                   ("trycycler_mob_recon", "RUN_TRYCYCLER_MOB_RECON"),
                                   ("genomad", "RUN_GENOMAD"),
                                   ("plasme", "RUN_PLASME"),
                                   ("plasgraph2", "RUN_PLASGRAPH2"),
                                   ("rfplasmid", "RUN_RFPLASMID"),
                                   ("plasmidhunter", "RUN_PLASMIDHUNTER"),
                                   ("plasmer", "RUN_PLASMER"),
                                   ("plascope", "RUN_PLASCOPE"),
                                   ("plasmidec", "RUN_PLASMIDEC")):
            value = getattr(args, argument)
            if value:
                env[variable] = "1" if value == "on" else "0"
        if getattr(args, "user_tools", None):
            env["USER_TOOLS"] = ",".join(name.strip() for value in args.user_tools for name in value.split(",") if name.strip())
        if getattr(args, "accept_tool_changes", False):
            env["USER_TOOLS_ACCEPT_CHANGED"] = "1"
        if args.force_rerun_tools:
            env["FORCE_RERUN_TOOLS"] = "1"
        if getattr(args, "install_missing_tools", False):
            env["INSTALL_MISSING_TOOLS"] = "1"
        if getattr(args, "set", None):
            from . import cmd_parity
            one_off_env, one_off_file = cmd_parity.run_set_env(args, parser, root)
            env.update(one_off_env)
            if one_off_file:
                env["PLASBENCH_LOCAL_SETTINGS"] = one_off_file
        stages = ["6"] if args.command == "report" else args.stages
        if args.write_script:
            # A generic "bash", not bash_command()'s Windows-bash.exe-path
            # lookup: that lookup exists only to invoke bash reliably FROM
            # Python's subprocess, which does not apply once the generated
            # file is already itself a bash script.
            write_run_script(args.write_script, root, ["bash", "scripts/run_all.sh", *stages], env)
            code = 0
        else:
            runtime = chosen_runtime(args, root)
            from . import data_use
            data_folder = env.get("DATA_DIR") or os.environ.get("DATA_DIR") or configured_data_dir(root) or root / "data"
            sheet = env.get("SAMPLE_SHEET") or os.environ.get("SAMPLE_SHEET") or root / "config" / "accessions.tsv"
            with data_use.using(data_folder if args.command == "run" else None, sheet):     # cleanup elsewhere leaves these isolates alone
                code = run_in_runtime(runtime, [bash_command(), "scripts/run_all.sh", *stages], ["bash", "scripts/run_all.sh", *stages], root, env, False, f"plasbench {args.command}")
    # A report is an end product, not an unadvertised file. Keep this handoff
    # in the Python CLI so demo, local-isolate, and cohort benchmark workflows
    # behave identically even though they use different Bash entry points.
    if code == 0 and args.command == "demo":
        announce_report(root / "results_demo" / "benchmark.report.html", args.open_report,
                        not args.no_report_prompt)
    elif code == 0 and args.command in {"run", "report"} and not args.write_script and getattr(args, "mode", "isolate") == "isolate":
        stages = ["6"] if args.command == "report" else (args.stages or ["0", "1", "2", "3", "4", "7", "5", "6"])
        if "6" in stages:
            results_dir = args.results_dir or (root / "results")
            announce_report(results_dir / "benchmark.report.html", args.open_report,
                            not args.no_report_prompt)
    if code == 0 and getattr(args, "submit_profile", None) and not args.write_script:
        results_dir = args.results_dir or Path(os.environ.get("RESULTS_DIR") or root / "results")
        print("\n[plasbench] The run finished. Preparing the submission you asked for with --submit-profile.")
        code = run([sys.executable, "python/submission_bundle.py", "submit", "--panel", str(Path(args.panel_manifest).resolve()),
                    "--results-dir", str(Path(results_dir).resolve()), "--profile", str(args.submit_profile.expanduser().resolve())]
                   + (["--yes"] if args.submit_yes else []), root)
        if code:
            print(f"[plasbench] The run's results are complete in {results_dir}; only the submission step stopped (see above).")
    if code == 0 and args.command == "run" and not args.write_script and getattr(args, "mode", "isolate") == "isolate" and not getattr(args, "submit_profile", None):
        invite_submission(args.results_dir or Path(os.environ.get("RESULTS_DIR") or root / "results"))
    if code == 0 and args.command == "run" and getattr(args, "cleanup", None) and not args.write_script and getattr(args, "mode", "isolate") == "isolate":
        from . import cleanup
        code = cleanup.after_run(root, args, args.data_dir or configured_data_dir(root), args.results_dir or (root / "results"), args.log_dir, args.cleanup)
    if code not in (0, None, 20, 21) and args.command == "run" and not args.write_script:
        print("[plasbench] Why did it stop? Run `plasbench explain --last` (offline: the cause and the commands to try).", file=sys.stderr)
    raise SystemExit(code)
