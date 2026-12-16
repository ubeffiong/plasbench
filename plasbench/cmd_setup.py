"""`plasbench setup` (alias `doctor`) and `plasbench databases`: the window's "Set up this computer" checklist and its databases, from a terminal.

The checks are plasbench/envcheck.py (the window calls the same function). `--fix --yes` runs the very commands the window's buttons run (install-git, install-conda,
install-tools PROFILE, check); without --yes nothing is installed and nothing is asked: it prints what it would run, so it is safe in a script or on a cluster login node.
Exit codes: 0 everything required is in place, 3 something required is missing, 1 an error (a fix failed), 2 a wrong option.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from . import envcheck, settings_core


def _checks(root, only=None) -> list:
    rows = envcheck.checks(settings_core.project(root))
    if only:
        wanted = set(only)
        unknown = wanted - {c["id"] for c in rows}
        if unknown:
            raise ValueError("unknown check: " + ", ".join(sorted(unknown)) + ". Ids: " + ", ".join(c["id"] for c in rows))
        rows = [c for c in rows if c["id"] in wanted]
    return rows


def fix_argv(fix: str):
    """The plasbench arguments that carry out a check's fix, or None when the fix is a setting to fill in or a sentence of advice."""
    fix = (fix or "").strip()
    if fix == "check":
        return ["check", "--yes"]
    if fix == "install-git":
        return ["install-git"]
    if fix == "install-conda":
        return ["install-conda", "--yes"]
    if fix.startswith("install-tools "):
        return ["install-tools", fix.split(None, 1)[1], "--yes"]
    return None


def fix_text(fix: str) -> str:
    argv = fix_argv(fix)
    if argv:
        return "plasbench " + " ".join(argv)
    if fix.startswith("settings:"):
        key = fix.split(":", 1)[1]
        return f"plasbench settings set {key}=VALUE   (plasbench settings describe {key})"
    return fix


def status_of(check: dict) -> str:
    return "ok" if check["ok"] else ("optional" if check.get("optional") else "MISSING")


def setup(args, root) -> int:
    try:
        checks = _checks(root, args.only)
    except ValueError as exc:
        print(f"plasbench setup: {exc}", file=sys.stderr)
        return 2
    required_missing = [c for c in checks if not c["ok"] and not c.get("optional")]
    fixes = []
    if args.fix:
        targets = [c for c in checks if not c["ok"] and (not c.get("optional") or args.only or args.include_optional)]
        seen = set()
        for c in targets:
            argv = fix_argv(c["fix"])
            if argv and tuple(argv) not in seen:
                seen.add(tuple(argv))
                fixes.append({"check": c["id"], "argv": argv, "command": "plasbench " + " ".join(argv)})
    results = []
    if args.fix and args.yes:
        for f in fixes:
            print(f"[plasbench] fixing {f['check']}: {f['command']}", file=sys.stderr)
            code = subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(root)] + f["argv"], check=False).returncode
            results.append(dict(f, exit=code))
        checks = _checks(root, args.only)
        required_missing = [c for c in checks if not c["ok"] and not c.get("optional")]
    if args.json:
        print(json.dumps({"ok": not required_missing, "checks": [dict(c, status=status_of(c), fix_command=fix_text(c["fix"])) for c in checks],
                          "fixes": results or fixes, "fixes_applied": bool(args.fix and args.yes)}, indent=2))
    else:
        group = None
        for c in checks:
            if c["group"] != group:
                group = c["group"]
                print(f"\n{group}")
            print(f"  [{status_of(c):>8}] {c['label']}: {c['detail']}")
            if not c["ok"] and c["fix"]:
                print(f"             fix: {fix_text(c['fix'])}")
        print()
        if args.fix and not args.yes and fixes:
            print("Would run (nothing was changed; add --yes to run them, no question is asked):")
            for f in fixes:
                print("  " + f["command"])
        for r in results:
            print(f"  {'done' if r['exit'] == 0 else 'FAILED (exit %d)' % r['exit']}: {r['command']}")
        if required_missing:
            print(f"{len(required_missing)} required item(s) missing: " + ", ".join(c["id"] for c in required_missing)
                  + ("" if args.fix else ". `plasbench setup --fix --yes` runs the fixes."))
        else:
            print("Everything required is in place.")
    if any(r["exit"] != 0 for r in results):
        return 1
    return 3 if required_missing else 0


# ------------------------------------------------------------------------------------------------------------------------------ databases
def _installer_command(root, row_name: str, yes: bool):
    from .cli import bash_command
    d = next(d for d in envcheck.DATABASES if d["name"] == row_name)
    return [bash_command(), f"env/{d['script']}"] + (["--yes"] if d["yes"] and yes else [])


def databases(args, root) -> int:
    rows = envcheck.database_rows(settings_core.project(root))
    action = args.action
    unknown = [n for n in (args.name or []) if n not in {r["name"] for r in rows}]
    if action in ("list", "status") and unknown:
        print(f"plasbench databases: unknown database '{unknown[0]}'. Names: " + ", ".join(r["name"] for r in rows), file=sys.stderr)
        return 2
    if action in ("list", "status"):
        if args.json:
            print(json.dumps({"store": str(_store(root)), "databases": rows}, indent=2))
        else:
            print(f"Database store: {_store(root)}  (change it with `plasbench settings set PLASBENCH_DB_DIR=/path`)")
            for r in rows:
                state = {True: "installed", False: "missing", None: "unknown"}[r["found"]]
                print(f"  [{state:>9}] {r['name']:<12} {r['label']}  ({r['tools']})")
                print(f"              {r['path'] or '-'}" + (f"  [{r['source']}]" if r["source"] else ""))
                if r["found"] is False and r["install"]:
                    print(f"              install: {r['install']}  ({r['size']})")
        return 0 if not args.name else 3 if any(r["found"] is False for r in rows if r["name"] in args.name) else 0
    if action == "install":
        if not args.name:
            print("plasbench databases install NAME [NAME ...]  (names: " + ", ".join(d["name"] for d in envcheck.DATABASES if d["script"]) + ")", file=sys.stderr)
            return 2
        by = {d["name"]: d for d in envcheck.DATABASES}
        for n in args.name:
            if n not in by:
                print(f"plasbench databases: unknown database '{n}'. Names: " + ", ".join(by), file=sys.stderr)
                return 2
            if not by[n]["script"]:
                print(f"plasbench databases: {n} has no automatic installer ({by[n]['size']}).", file=sys.stderr)
                return 2
        if not args.yes:
            print("This downloads databases (sizes below) and writes under " + str(_store(root)) + ". Nothing was started; add --yes to go ahead (no question is asked):")
            for n in args.name:
                print(f"  {n}: {by[n]['label']}, {by[n]['size']}")
            return 3
        from .cli import run
        status = 0
        for n in args.name:
            print(f"[plasbench] installing {n} ...", file=sys.stderr)
            code = run(_installer_command(root, n, True), root)
            status = status or code
        return 1 if status else 0
    return 2


def _store(root):
    p = settings_core.project(root)
    return Path(os.environ.get("PLASBENCH_DB_DIR") or p.local_env().get("PLASBENCH_DB_DIR") or Path.home() / ".plasbench" / "databases")
