"""`plasbench study|workspace|runs|cohorts|computer`: the window's Workspace & studies, Runs & reports, Cohorts and "This computer" pages, from a terminal.

Every command calls the function the window's route calls (study_manage, studies, workspace, runfolders, cohort_info, computer_info), so the two cannot disagree.
A command that destroys something (study delete, runs delete) needs --yes and never asks a question; a command that lists has --json. Exit codes: 0 ok, 1 error or refused,
2 wrong option, 3 a check found problems (workspace check, cohorts check).
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

from . import settings_core, studies, study_manage


def _out(args, data, text=None):
    if getattr(args, "json", False):
        print(json.dumps(data, indent=2, default=str))
    elif text is not None:
        print(text)


def _fail(message, code=1):
    print(f"plasbench: {message}", file=sys.stderr)
    return code


def _busy(root, folder) -> bool:
    try:
        from . import outside_runs
        return outside_runs.run_state(Path(folder) / "results") == "running"
    except Exception:  # noqa: BLE001
        return False


def _human(n) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


# ------------------------------------------------------------------------------------------------------------------------------ study
def last_run_argv(root, name):
    """(argv, cwd) of the last `plasbench run` recorded in study NAME's study.json. `argv` is the exact list when the record has one (studies.prepare keeps it); an older record
    only has the command as one string, which is split the way a shell would."""
    folder = study_manage.study_dir(root, name)
    record = json.loads((folder / "study.json").read_text(encoding="utf-8"))
    for run in reversed(record.get("runs") or []):
        argv = run.get("argv")
        if not isinstance(argv, list):
            try:
                argv = shlex.split(run.get("command") or "")
            except ValueError:
                continue
            if argv and Path(argv[0]).name in ("plasbench", "plasbench.exe"):
                argv = argv[1:]
        argv = [str(a) for a in argv]
        words = [a for a in argv if not a.startswith("-")]
        if "run" in argv and (words[:1] == ["run"] or argv[:1] == ["run"] or "run" in words[:1]) and "--write-script" not in argv and "--help" not in argv and "-h" not in argv:
            return argv, run.get("cwd")
    raise ValueError(f"study {name} has no recorded `plasbench run` to repeat. Start it with `plasbench run --study {name} ...`")


def resume_argv(root, name):
    """The `plasbench` arguments that repeat the study's last run into the same study (finished steps are kept by the run itself)."""
    argv, cwd = last_run_argv(root, name)
    idx = argv.index("run")
    # global options come before the subcommand; leave them, then make sure the same study is used
    if not any(a == "--study" or a.startswith("--study=") for a in argv) and not any(a in ("-o", "--results-dir") or a.startswith("--results-dir=") for a in argv):
        argv = argv + ["--study", name]
    return argv, cwd, idx


def study_command(args, root) -> int:
    if args.workspace:
        os.environ["PLASBENCH_WORKSPACE"] = str(Path(args.workspace).expanduser())
    action, names = args.action, list(args.names or [])

    def need(n, usage):
        if len(names) < n:
            raise ValueError(f"usage: plasbench study {action} {usage}")
    try:
        if action == "list":
            rows = studies.list_studies(root)
            archived = study_manage.list_archived(root) if args.archived else []
            if args.json:
                _out(args, {"workspace": str(studies.workspace(root)), "studies": rows, "archived": archived})
            else:
                print(f"Workspace: {studies.workspace(root)}")
                for s in rows:
                    flag = "" if s["available"] else "  [not available]"
                    print(f"  {s['name']:<30} runs {s['runs']:<3} {'report' if s['report'] else '      '}  {s.get('cohort') or ''}{flag}")
                if not rows:
                    print("  (no studies yet: `plasbench run --study NAME ...` or `plasbench study create NAME`)")
                for a in archived:
                    print(f"  archived: {a['archive']}  (restore: plasbench study restore {a['archive']})")
            return 0
        if action == "path":
            need(1, "NAME")
            print(study_manage.study_dir(root, names[0]))
            return 0
        if action == "show":
            need(1, "NAME")
            f = study_manage.facts(root, names[0])
            record = json.loads((Path(f["path"]) / "study.json").read_text(encoding="utf-8"))
            from . import outside_runs
            f.update(record=record, state=outside_runs.run_state(Path(f["path"]) / "results"), last_command=(record.get("runs") or [{}])[-1].get("command"))
            if args.json:
                _out(args, f)
            else:
                print(f"{f['name']}: {f['path']}\n  state {f['state']}, {f['runs']} run(s), {f['files']} files, {_human(f['bytes'])}; report: {'yes' if f['report'] else 'no'}; "
                      f"data: {f['data_location']}" + (f" ({_human(f['data_bytes'])} inside)" if f["data_in_study"] else ""))
                if record.get("note"):
                    print(f"  note: {record['note']}")
                if record.get("tags"):
                    print(f"  tags: {', '.join(record['tags'])}")
                if f["last_command"]:
                    print(f"  last command: {f['last_command']}\n  repeat it: plasbench study resume {f['name']}")
            return 0
        if action == "create":
            need(1, "NAME [--note TEXT] [--location DIR]")
            print(studies.create(root, names[0], args.note or "", args.location))
            return 0
        if action == "add":
            need(1, "FOLDER")
            print(studies.add_existing(root, names[0]))
            return 0
        if action == "forget":
            need(1, "NAME")
            print("removed from the list (the files stay)" if study_manage.remove_from_list(root, names[0]) else f"{names[0]} was not a listed outside study")
            return 0
        if action == "meta":
            need(1, "NAME [--note TEXT] [--tags a,b]")
            tags = [t for t in (args.tags or "").split(",") if t.strip()] if args.tags is not None else None
            rec = study_manage.update_meta(root, names[0], note=args.note, tags=tags)
            _out(args, rec, f"note: {rec.get('note', '')}\ntags: {', '.join(rec.get('tags', []))}")
            return 0
        if action == "rename":
            need(2, "NAME NEW_NAME")
            print(study_manage.rename(root, names[0], names[1], busy=_busy(root, study_manage.study_dir(root, names[0]))))
            return 0
        if action == "clone":
            need(2, "NAME NEW_NAME [--with-results]")
            print(study_manage.clone(root, names[0], names[1], with_results=args.with_results))
            return 0
        if action == "archive":
            need(1, "NAME")
            print(study_manage.archive(root, names[0], busy=_busy(root, study_manage.study_dir(root, names[0]))))
            return 0
        if action == "restore":
            need(1, "ARCHIVE_NAME   (see: plasbench study list --archived)")
            wanted = names[0]
            listed = study_manage.list_archived(root)
            if wanted not in [a["archive"] for a in listed]:
                same = [a["archive"] for a in listed if a["name"] == wanted]
                if not same:
                    raise ValueError(f"no archived study {wanted}. `plasbench study list --archived` shows them")
                wanted = same[0]                    # the newest archive of that study name (the list is newest first)
            print(study_manage.restore(root, wanted))
            return 0
        if action == "delete-data":
            need(1, "NAME --yes")
            if not args.yes:
                f = study_manage.facts(root, names[0])
                return _fail(f"this would delete {f['data_files']} downloaded file(s), {_human(f['data_bytes'])}, kept inside study {f['name']}. Add --yes to do it.", 3)
            r = study_manage.delete_data(root, names[0], names[0], busy=_busy(root, study_manage.study_dir(root, names[0])))
            _out(args, r, f"deleted {r['files']} file(s), {_human(r['bytes'])} of data; results and report stay")
            return 0
        if action == "delete":
            need(1, "NAME --yes [--keep-data]")
            folder = study_manage.study_dir(root, names[0])
            f = study_manage.facts(root, names[0])
            if not args.yes:
                return _fail(f"this would delete study {f['name']} for good: {f['files']} file(s), {_human(f['bytes'])} at {f['path']}"
                             + (f", including {_human(f['data_bytes'])} of downloaded data kept inside it (--keep-data saves that)" if f["data_in_study"] else "")
                             + ". It cannot be undone. Add --yes to do it (or `plasbench study archive` to keep it).", 3)
            kept = None
            if args.keep_data and f["data_in_study"] and (folder / "data").is_dir():
                if _busy(root, folder):
                    raise ValueError("a run is using this study: wait for it to finish before you delete it")
                kept = Path(studies.workspace(root)) / ".kept-data" / f["name"]
                kept.parent.mkdir(parents=True, exist_ok=True)
                if kept.exists():
                    raise ValueError(f"{kept} already exists: move it away first")
                os.replace(folder / "data", kept)
            r = study_manage.delete(root, names[0], names[0], busy=_busy(root, folder))
            _out(args, dict(r, kept_data=str(kept) if kept else None),
                 f"deleted study {r['name']} ({r['files']} file(s), {_human(r['bytes'])})" + (f"; downloaded data kept at {kept}" if kept else ""))
            return 0
        if action == "export":
            need(1, "NAME [OUT.zip] [--with-results]")
            out = Path(names[1]) if len(names) > 1 else Path(studies.workspace(root)) / ".exports" / f"{studies.valid_name(names[0])}-{__import__('time').strftime('%Y%m%d-%H%M%S')}.zip"
            from . import __version__
            r = study_manage.export_bundle(root, names[0], out, include_results=args.with_results, version=__version__)
            _out(args, r, f"wrote {r['path']} ({r['files']} files, {_human(r['bytes'])})")
            return 0
        if action == "import":
            need(1, "BUNDLE.zip [--name NEW_NAME]")
            print(study_manage.import_bundle(root, names[0], args.name))
            return 0
        if action == "resume":
            need(1, "NAME [--dry-run]")
            argv, cwd, _idx = resume_argv(root, names[0])
            cmd = [sys.executable, "-m", "plasbench"] + ([] if "--project-root" in argv else ["--project-root", str(root)]) + argv
            shown = "plasbench " + " ".join(shlex.quote(a) for a in argv)
            if args.dry_run:
                _out(args, {"command": shown, "argv": argv, "cwd": cwd}, shown + (f"\n(run from {cwd})" if cwd else ""))
                return 0
            print(f"[plasbench] resuming {names[0]}: {shown}", file=sys.stderr)
            return subprocess.run(cmd, cwd=cwd if cwd and Path(cwd).is_dir() else None, check=False).returncode
    except (ValueError, FileNotFoundError, OSError, json.JSONDecodeError) as exc:
        if action == "resume" and isinstance(exc, ValueError):
            return _fail(str(exc))
        return _fail(str(exc))
    return 2


# ------------------------------------------------------------------------------------------------------------------------------ workspace
def workspace_command(args, root) -> int:
    from . import workspace as ws
    if args.workspace_action == "show":
        info = ws.describe(root)
        info["studies"] = sum(1 for s in studies.list_studies(root))
        text = (f"Workspace: {info['path']}\n  from: {info['source']}\n  {'present' if info['available'] else 'NOT AVAILABLE (is the drive connected?)'}; {info['kind_label'] or info['kind']}; "
                + (f"{_human(info['free'])} free" if info["free"] is not None else "free space unknown") + f"; {info['studies']} study(ies)")
        _out(args, info, text)
        return 0 if info["available"] else 3
    path = args.path or ""
    if not path and args.workspace_action != "show":
        return _fail(f"usage: plasbench workspace {args.workspace_action} PATH", 2)
    report = ws.check(path)
    if args.workspace_action == "check":
        if args.json:
            _out(args, report)
        else:
            print(f"{report['path'] or path}: " + ("usable" if report["ok"] else "NOT usable"))
            for e in report["errors"]:
                print("  error: " + e)
            for w in report["warnings"]:
                print("  warning: " + w)
            if report["ok"] and report["will_create"]:
                print("  the folder does not exist yet: `plasbench workspace set PATH --create` creates it")
        return 0 if report["ok"] else 3
    # set
    if not report["ok"]:
        return _fail(report["errors"][0] if report["errors"] else "that folder cannot be used")
    target = Path(report["path"])
    if not target.exists():
        if not args.create:
            return _fail(f"{target} does not exist. Add --create to create it (a disconnected drive is never created for you).")
        target.mkdir(parents=True)
    default = (Path(root) / "studies").resolve()
    proj = settings_core.project(root)
    proj.save_local_env({"PLASBENCH_WORKSPACE": None if target.resolve() == default else str(target)})
    try:
        from . import webui
        state = webui.load_state()
        state["workspaces"] = [str(target)] + [w for w in state.get("workspaces", []) if w != str(target)][:7]
        webui.save_state(state)
    except Exception:  # noqa: BLE001 - the recent list is a convenience
        pass
    info = ws.describe(root)
    info["warnings"] = report["warnings"]
    _out(args, info, f"Workspace is now {info['path']}" + "".join(f"\n  warning: {w}" for w in report["warnings"]))
    return 0


# ------------------------------------------------------------------------------------------------------------------------------ runs
def _resolve_run(root, raw):
    """A run folder from a path, or a study name (its results folder)."""
    p = Path(raw).expanduser()
    if p.exists():
        return p
    try:
        return study_manage.study_dir(root, raw) / "results"
    except ValueError:
        raise ValueError(f"{raw} is neither a folder nor a study name. `plasbench runs list` shows the known runs")


def runs_command(args, root) -> int:
    from . import runfolders, webui
    proj = settings_core.project(root)
    state = webui.load_state()
    extra = state.get("runs", [])
    ws = studies.workspace(root)
    try:
        if args.runs_action == "list":
            rows = proj.runs(extra)
            if args.json:
                _out(args, {"runs": rows})
            else:
                for r in rows:
                    leaders = ", ".join(f"{x['display']} ({x['task']})" for x in r.get("leaders", [])[:2]) if r.get("leaders") else ""
                    print(f"  {r.get('path') or r.get('folder')}\n      {r.get('tools', '?')} tool(s), {r.get('samples', '?')} isolate(s), "
                          f"{'report' if r.get('report') else 'no report'}" + (f"; top: {leaders}" if leaders else ""))
                if not rows:
                    print("  (no runs with results yet)")
            return 0
        if not args.target and args.runs_action != "list":
            return _fail(f"usage: plasbench runs {args.runs_action} PATH_OR_STUDY", 2)
        # a folder that was deleted can still be forgotten: it is named as it was added
        folder = Path(args.target).expanduser() if args.runs_action == "forget" and (args.target in extra or str(Path(args.target).expanduser().resolve()) in {str(Path(r).resolve()) for r in extra}) \
            else _resolve_run(root, args.target)
        if args.runs_action == "add":
            if not folder.is_dir():
                raise FileNotFoundError(f"{folder} is not a folder")
            state["runs"] = sorted(set(extra) | {str(folder.resolve())})
            webui.save_state(state)
            print(f"added {folder.resolve()}")
            return 0
        if args.runs_action == "forget":
            gone = str(folder.resolve())
            state["runs"] = [r for r in extra if r != args.target and str(Path(r).resolve()) != gone]
            webui.save_state(state)
            print("forgotten (the files stay)")
            return 0
        running = [s["results"] for s in studies.list_studies(root) if _busy(root, Path(s["path"]))]
        ext = studies.external_folders(root)
        if args.runs_action == "show":
            real = runfolders.check_deletable(root, ws, Path.home(), str(folder), extra, (), ext)
            facts = runfolders.facts(ws, real)
            study = real.parent if (real.parent / "study.json").is_file() else None
            from .cli import configured_data_dir
            status = webui.run_status_json(root, real, (study / "logs") if study else real.parent / "logs", configured_data_dir(root))
            facts["status"] = {k: status.get(k) for k in ("state", "stage", "sample", "step", "progress", "hints") if k in status}
            if args.json:
                _out(args, dict(facts, run_status=status))
            else:
                print(f"{facts['path']}: {facts.get('files', '?')} files, {_human(facts.get('bytes'))}; report {'yes' if facts['report'] else 'no'}; state {status.get('state')}")
                print(status.get("text", ""))
            return 0
        if args.runs_action == "delete":
            real = runfolders.check_deletable(root, ws, Path.home(), str(folder), extra, running, ext)
            if not args.yes:
                f = runfolders.facts(ws, real)
                return _fail(f"this would delete {real}: {f.get('files', '?')} file(s), {_human(f.get('bytes'))}. It cannot be undone. Add --yes to do it.", 3)
            removed = runfolders.delete(root, ws, Path.home(), str(real), real.name, extra, running, ext)
            state["runs"] = [r for r in extra if str(Path(r).resolve()) != str(real)]
            webui.save_state(state)
            _out(args, removed, f"deleted {real} ({removed.get('files')} files, {_human(removed.get('bytes'))})")
            return 0
    except (runfolders.RunFolderError, ValueError, FileNotFoundError, OSError) as exc:
        return _fail(str(exc))
    return 2


# ------------------------------------------------------------------------------------------------------------------------------ cohorts
def cohorts_command(args, root) -> int:
    from . import cohort_about, cohort_info
    cdir = Path(root) / "cohorts"
    if args.cohorts_action == "list":
        proj = settings_core.project(root)
        rows = []
        for path in sorted(cdir.glob("*.tsv")):
            row = proj._cohort_row(path)
            rows.append(dict(row, kind="metagenomic" if row["metagenomic"] else ("ledger" if row["ledger"] else ("supporting" if row["supporting"] else "isolate"))))
        if args.json:
            _out(args, {"cohorts": rows})
        else:
            for r in rows:
                print(f"  {r['name']:<28} {r['rows']:>5} row(s)  {r['kind']:<11} {'locked' if r['locked'] else 'not locked'}")
        return 0
    if not args.name:
        return _fail("usage: plasbench cohorts info NAME", 2)
    try:
        info = cohort_info.info(root, args.name)
    except (ValueError, FileNotFoundError) as exc:
        return _fail(str(exc))
    card = cohort_about.about(root, info["name"], info)
    if args.json:
        _out(args, dict(info, about=card))
        return 0
    print(cohort_about.render_text(card) + "\n")
    print(f"{info['name']}: {info['kind']}, {info['n']} row(s)  ({info['path']})")
    lock = info["lock"]
    print("  verification lock: " + (f"present, {lock['samples']} sample(s) verified" + ("" if lock["matches_sheet"] else ", but the sheet changed since") if lock["present"] else "none"))
    for k, v in (info.get("summary") or {}).items():
        if isinstance(v, dict) and "min" not in v:
            print(f"  {k}: " + ", ".join(f"{a} {b}" for a, b in list(v.items())[:6]) if all(not isinstance(b, (dict, list)) for b in v.values()) else f"  {k}: {v}")
        elif isinstance(v, list):
            print(f"  {k}: " + ", ".join(f"{i.get('value', i.get('name', i))} {i.get('n', '')}".strip() if isinstance(i, dict) else str(i) for i in v[:6]))
        else:
            print(f"  {k}: {v}")
    if info.get("readme"):
        print("\n" + str(info["readme"]).strip()[:1200])
    return 0


# ------------------------------------------------------------------------------------------------------------------------------ computer
def computer_command(args, root) -> int:
    from . import computer_info
    r = computer_info.report(remember=False)
    if args.json:
        _out(args, r)
        return 0
    e = r["environment"]
    gb = 2 ** 30

    def g(v):
        return "unknown" if v is None else f"{v / gb:.1f} GB"
    print(f"System: {r['os']}{' (WSL)' if r['wsl'] else ''}")
    print(f"CPU: {e.get('cpu_model') or 'unknown'}; {e.get('logical') or '?'} logical, {e.get('physical') or '?'} physical; usable by this process: {e.get('usable_cpus') or '?'}")
    print(f"Memory: {g(e.get('memory_total'))} total, {g(e.get('memory_available'))} available; swap {g(e.get('swap_total'))}")
    for lim in e.get("limits") or []:
        print(f"  limit: {lim}")
    b = r.get("benchmark") or {}
    if b:
        print(f"A benchmark here would use {b.get('threads')} thread(s) and {b.get('memory_gb')} GB for SPAdes")
        for n in b.get("notes") or []:
            print("  note: " + str(n))
    print("Drives:")
    for d in r["drives"]:
        print(f"  {d.get('mount') or d.get('id')}: {g(d.get('free'))} free of {g(d.get('total'))} ({d.get('fs') or ''}, {d.get('type') or ''})")
    return 0
