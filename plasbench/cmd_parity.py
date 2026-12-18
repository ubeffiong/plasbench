"""The command-line twins of the window: settings, setup/doctor, databases, study, workspace, runs, cohorts, computer, explain and troubleshoot.

cli.py calls `register(sub)` once when it builds its parser and `dispatch(args, root)` for the commands in COMMANDS. The logic lives in settings_core, envcheck,
cmd_setup, cmd_study and explain_core; docs/CLI_PARITY.md maps every window page and action to a command here or elsewhere.
Exit codes: 0 ok, 1 error, 2 wrong usage, 3 problems found. Nothing here asks a question: what destroys or installs needs --yes.
"""
from __future__ import annotations

import json
import os
import sys

COMMANDS = {"settings", "setup", "doctor", "databases", "study", "workspace", "runs", "cohorts", "computer", "explain", "troubleshoot"}


def register(sub):
    p = sub.add_parser("settings", help="The Settings page without the window: list, get, set, unset and describe the settings of this computer (config/local.env).",
                       description="settings [list|get|set|unset|describe] ... Values are checked as the window checks them. `set KEY=-` reads the value from standard input "
                                   "(keeps a key out of the shell history). A secret (NCBI_API_KEY) is never printed.")
    p.add_argument("action", nargs="?", default="list", choices=("list", "get", "set", "unset", "describe"))
    p.add_argument("items", nargs="*", metavar="KEY|KEY=VALUE")
    p.add_argument("--json", action="store_true", help="Print as JSON.")
    p.add_argument("--all", action="store_true", help="list: every setting, not only the ones changed on this computer.")
    p.add_argument("--filter", metavar="TEXT", help="list: only settings whose name or description contains TEXT.")
    p.add_argument("--local-env", metavar="FILE", help="Use this settings file instead of config/local.env.")
    p.add_argument("--dry-run", action="store_true", help="set/unset: check and show the change without writing it.")

    for name, helptext in (("setup", "The window's setup checklist (Python, bash, conda, tools, databases, NCBI, disk) with the fix for each; --fix --yes installs what is missing."),
                           ("doctor", "Alias of setup.")):
        s = sub.add_parser(name, help=helptext, description="Exit 0 when everything required is in place, 3 when something required is missing, 1 when a fix failed.")
        s.add_argument("--json", action="store_true")
        s.add_argument("--fix", action="store_true", help="Run the fix of each missing item (the commands the window's buttons run). Without --yes it only lists them.")
        s.add_argument("--yes", action="store_true", help="With --fix: really run them. No question is ever asked.")
        s.add_argument("--only", action="append", metavar="ID", help="Only this check (repeatable): python, bash, conda, plasbench_env, git, datasets, fastp, ncbi_email, ncbi_key, disk, databases ...")
        s.add_argument("--include-optional", action="store_true", help="With --fix: also fix optional items.")

    d = sub.add_parser("databases", help="The managed tool databases (MOB-suite, Platon, geNomad, PLASMe, Plassembler, PLSDB, Bakta, PlaScope, AMRFinder): where they are, whether installed, install one.")
    d.add_argument("action", nargs="?", default="list", choices=("list", "status", "install"))
    d.add_argument("name", nargs="*", help="Database name(s), for install (or to check with status).")
    d.add_argument("--json", action="store_true")
    d.add_argument("--yes", action="store_true", help="install: go ahead without being asked (nothing is ever asked).")

    st = sub.add_parser("study", help="Manage studies without the window: list, show, path, create, rename, clone, archive, restore, delete, delete-data, export, import, resume, meta, add, forget.")
    st.add_argument("action", choices=("list", "show", "path", "create", "rename", "clone", "archive", "restore", "delete", "delete-data", "export", "import", "resume", "meta", "add", "forget"))
    st.add_argument("names", nargs="*", metavar="NAME")
    st.add_argument("--workspace", metavar="DIR", help="Use this workspace folder for this command.")
    st.add_argument("--json", action="store_true")
    st.add_argument("--yes", action="store_true", help="delete / delete-data: confirm. Nothing is deleted without it.")
    st.add_argument("--keep-data", action="store_true", help="delete: keep the downloaded data kept inside the study (moved to <workspace>/.kept-data/NAME).")
    st.add_argument("--with-results", action="store_true", help="clone / export: include the results.")
    st.add_argument("--archived", action="store_true", help="list: also show archived studies.")
    st.add_argument("--dry-run", action="store_true", help="resume: print the command that would be run.")
    st.add_argument("--note", help="create / meta: the study note.")
    st.add_argument("--tags", help="meta: comma-separated tags.")
    st.add_argument("--location", help="create: a folder outside the workspace to hold the study.")
    st.add_argument("--name", help="import: a new name for the imported study.")

    w = sub.add_parser("workspace", help="Where studies are kept: show, check a folder, set it.")
    w.add_argument("workspace_action", nargs="?", default="show", choices=("show", "set", "check"))
    w.add_argument("path", nargs="?")
    w.add_argument("--create", action="store_true", help="set: create the folder when it does not exist.")
    w.add_argument("--json", action="store_true")

    r = sub.add_parser("runs", help="The Runs page without the window: list, show, add, forget, delete run result folders.")
    r.add_argument("runs_action", nargs="?", default="list", choices=("list", "show", "add", "forget", "delete"))
    r.add_argument("target", nargs="?", metavar="PATH_OR_STUDY")
    r.add_argument("--json", action="store_true")
    r.add_argument("--yes", action="store_true", help="delete: confirm.")

    c = sub.add_parser("cohorts", help="The bundled cohorts: list (rows, kind, lock) or info NAME (species, verification lock, selection).")
    c.add_argument("cohorts_action", nargs="?", default="list", choices=("list", "info"))
    c.add_argument("name", nargs="?")
    c.add_argument("--json", action="store_true")

    k = sub.add_parser("computer", help="This computer as PlasBench sees it: CPU, memory and limits (WSL, container, cgroup), drives and free space.")
    k.add_argument("--json", action="store_true")

    for name in ("explain", "troubleshoot"):
        e = sub.add_parser(name, help="Why did it fail, offline and without a model: exit code, a log, text or a study's logs, with evidence and safe next commands."
                           if name == "explain" else "Search the troubleshooting table (symptom, how to diagnose, how to fix); no argument lists every entry.")
        e.add_argument("code_or_text", nargs="*", metavar="EXIT_CODE|TEXT")
        e.add_argument("--log", metavar="FILE", help="Explain the end of this log file.")
        e.add_argument("--text", help="Explain this text.")
        e.add_argument("--study", help="Explain a study's newest logs and failure tables.")
        e.add_argument("--last", action="store_true", help="Explain the most recently updated study.")
        e.add_argument("--search", metavar="TEXT", help="Search the troubleshooting table instead.")
        e.add_argument("--json", action="store_true")


def _settings(args, root) -> int:
    from . import settings_core as sc
    if args.local_env:
        os.environ["PLASBENCH_LOCAL_SETTINGS"] = args.local_env
    proj = sc.project(root)
    try:
        if args.action == "list":
            rows = sc.listing(root, proj, only_changed=not args.all and not args.filter, pattern=args.filter or "")
            if args.json:
                print(json.dumps({"settings": rows, "file": str(proj.local_env_path())}, indent=2))
            else:
                print(f"# {len(rows)} setting(s); saved in {proj.local_env_path()}" + ("" if args.all or args.filter else "  (--all shows every setting)"))
                for r in rows:
                    print(f"{r['key']}={r['value']}   [{r['source']}]")
            return 0
        if not args.items:
            print(f"usage: plasbench settings {args.action} KEY" + ("=VALUE ..." if args.action == "set" else ""), file=sys.stderr)
            return 2
        if args.action in ("get", "describe"):
            code = 0
            for key in args.items:
                d = sc.describe(root, key, proj)
                if args.action == "get":
                    print(json.dumps(d) if args.json else d["value"])
                elif args.json:
                    print(json.dumps(d, indent=2))
                else:
                    print(f"{d['key']}  ({d['type']}; group: {d['group']})\n  value: {d['value'] or '(empty)'}  [from {d['source']}]\n  default: {d['default_resolved'] or d['default']}")
                    if d["range"]:
                        print(f"  range: {d['range']}")
                    if d["options"]:
                        print("  options: " + "; ".join(f"{o['value'] or '(empty)'}: {o['meaning']}" if o["meaning"] else (o["value"] or "(empty)") for o in d["options"]))
                    if d["number"]:
                        print(f"  or a number {d['number'].get('min')}..{d['number'].get('max')} {d['number'].get('unit') or ''}")
                    if d["meaning"]:
                        print(f"  meaning: {d['meaning']}")
                    if d.get("help"):
                        print(f"  help: {d['help']}")
                    print(f"  AI help may change it: {'yes' if d['ai_settable'] else 'no'}")
            return code
        changes = {}
        if args.action == "set":
            for item in args.items:
                key, value = sc.parse_assignment(item)
                if value == "-":
                    value = sys.stdin.readline().rstrip("\r\n")
                changes[key.strip()] = value
        else:
            for key in args.items:
                changes[sc.find(root, key, proj)["key"]] = None
        result = sc.apply(root, changes, proj, dry_run=args.dry_run)
        if args.json:
            print(json.dumps({"changed": result, "dry_run": args.dry_run, "file": str(proj.local_env_path())}, indent=2))
        else:
            for k, v in result.items():
                print(f"{k}: {v['old'] or '(default)'} -> {v['new'] or '(empty)'}" + ("   (dry run: nothing written)" if args.dry_run else ""))
        return 0
    except sc.SettingError as exc:
        print(f"plasbench settings: {exc}", file=sys.stderr)
        return 1


def _explain(args, root) -> int:
    from . import explain_core as ec
    words = list(args.code_or_text or [])
    query = args.search
    # given something to explain (a log, text, a study), troubleshoot explains it rather than listing the table
    listing = args.command == "troubleshoot" and not (args.log or args.text or args.study or args.last)
    if listing and not query:
        query = " ".join(words) or None
    if listing and not query:
        rows = ec.table(root)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for r in rows:
                print(f"* {r['title']}  [{r['applies_to']}]\n    diagnose: {r['diagnose']}\n    fix:      {r['fix']}")
        return 0
    if query:
        hits = ec.search(root, query)
        print(json.dumps(hits, indent=2) if args.json else ec.render_search(hits))
        return 0 if hits else 3
    code, text = None, args.text
    if words:
        if len(words) == 1 and words[0].lstrip("-").isdigit():
            code = int(words[0])
        else:
            text = (text + "\n" if text else "") + " ".join(words)
    try:
        result = ec.explain(root, code=code, text=text, log=args.log, study=args.study, last=args.last)
    except (ValueError, OSError) as exc:
        print(f"plasbench explain: {exc}", file=sys.stderr)
        return 2 if "nothing to explain" in str(exc) else 1
    print(json.dumps(result, indent=2) if args.json else ec.render(result))
    return 0 if result["recognised"] else 3


def dispatch(args, root) -> int:
    cmd = args.command
    if cmd == "settings":
        return _settings(args, root)
    if cmd in ("setup", "doctor"):
        from . import cmd_setup
        return cmd_setup.setup(args, root)
    if cmd == "databases":
        from . import cmd_setup
        return cmd_setup.databases(args, root)
    from . import cmd_study
    if cmd == "study":
        return cmd_study.study_command(args, root)
    if cmd == "workspace":
        return cmd_study.workspace_command(args, root)
    if cmd == "runs":
        return cmd_study.runs_command(args, root)
    if cmd == "cohorts":
        return cmd_study.cohorts_command(args, root)
    if cmd == "computer":
        return cmd_study.computer_command(args, root)
    return _explain(args, root)


def run_set_env(args, parser, root):
    """For `plasbench run --set KEY=VALUE`: (env, settings_file) validated like `settings set`; a refused value is a usage error (exit 2)."""
    from . import settings_core as sc
    try:
        script = getattr(args, "write_script", None)
        return sc.one_off(root, getattr(args, "set", None), keep_as=f"{script}.settings.env" if script else None)
    except sc.SettingError as exc:
        parser.error(f"--set: {exc}")
