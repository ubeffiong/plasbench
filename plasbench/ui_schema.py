"""Describe the whole PlasBench command line as JSON, for the setup window (plasbench/webui.py).

The window renders one form per command from this description, generated from the very parser `plasbench` uses
(plasbench.cli.build_parser), so every command and option is available in the window and none can drift out of date.
`validate_argv` re-parses a command line the window built before it is run, with the same parser.
"""
from __future__ import annotations

import argparse
import threading
from pathlib import Path

from . import ui_help
from .cli import build_parser

# Where each command appears in the window. A command missing here still appears, under "More commands".
CATEGORIES = [
    ("setup", "Set up", "Install, check and update PlasBench and its tools.",
     ["ui", "setup", "doctor", "databases", "settings", "computer", "support-tools", "ui-state", "stop", "desktop-icon", "picker-check", "runtime", "check", "install-conda", "install-git", "install-tools", "update-tools", "tools", "upgrade", "test"]),
    ("benchmark", "Benchmark", "Run benchmarks on cohorts or your own isolates.",
     ["demo", "run", "batches", "study", "workspace", "init-local", "scan-isolates", "intake", "report", "reconstruct", "select-candidates", "select-unknown"]),
    ("sweeps", "Depth and quality sweeps", "How far sequencing can be cut before recovery degrades.",
     ["depth-ladder", "depth-report", "read-quality-ladder", "read-quality-report"]),
    ("cohorts", "Cohorts and truth", "Find, curate and validate isolates and their reference truth.",
     ["cohorts", "discover-cohort", "discover-design-cohort", "review-candidates", "import-contributed-cohort", "resolve-contributed-cohort", "selection-report", "build-publication-cohorts", "curate-cohort", "validate-cohort",
      "panels", "cohort-summary", "coverage", "enrich-sheet", "build-ledger", "collect-truth-provenance", "derive-amr-truth", "promote-amr-truth", "amr-truth", "audit-truth-labels", "prepare-contribution"]),
    ("results", "Results and analysis", "Reports, PDFs and standalone analyses of a completed run.",
     ["status", "diagnose", "logs", "tail", "results", "profile-run", "open-report", "report-pdf", "runs", "disk-usage", "clean", "check-results", "regenerate-visuals", "analysis", "candidate-dataset", "import-external-benchmark", "submission", "metric-audit", "benchmark", "compare-published",
      "validate-orthogonal-evidence", "peap"]),
    ("meta", "Metagenomics track", "The separate graph-aware metagenomic track.",
     ["metagenomics", "audit-meta-cohort", "design-meta-synthetic", "validate-meta-intake", "materialize-meta-bmock12",
      "normalize-meta-classifier", "import-mobilome-evidence"]),
    ("help", "Help", "Guides and the concept note.", ["commands", "docs", "explain", "troubleshoot", "concept-note", "net", "net-bench", "hpc", "issue-report", "ask", "ai"]),
]
# Shorthand spellings argparse registers as separate choices; the window shows each command once.
# A command-line option that sets a setting with a known set of values offers the same options as the Settings page (config/setting_options.tsv): option dest -> setting key.
ARG_SETTINGS = {"read_depth_cap": "READ_DEPTH_CAP_X"}


def _options_for(dest):
    key = ARG_SETTINGS.get(dest)
    if not key:
        return None
    from . import roots
    roots.ensure_python_on_path()
    import setting_options
    return setting_options.load(roots.project_root()).get(key)


ALIASES = {"meta": "metagenomics", "beta": "metagenomics", "rebuild-report": "regenerate-visuals"}


def _jsonable(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return str(value)


def _kind(action):
    if isinstance(action, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
        return "flag"
    if isinstance(action, argparse._AppendAction) or action.nargs in ("+", "*") or isinstance(action.nargs, int) and action.nargs > 1:
        return "list"
    if action.choices:
        return "choice"
    type_name = getattr(action.type, "__name__", "") if action.type else ""
    if type_name in ("int",):
        return "int"
    if type_name in ("float",):
        return "float"
    # Whole name parts only: "profile" contains "file" but is not a path.
    parts = set(action.dest.lower().split("_"))
    if type_name in ("Path", "project_root") or parts & PATH_WORDS:
        return "path"
    return "text"


PATH_WORDS = {"dir", "path", "file", "out", "sheet", "samples", "manifest", "fasta", "tsv", "report", "scores", "script",
              "ledger", "lock", "evidence", "predictions", "candidates", "contigs", "reference", "truth", "db", "reads"}


def _arg(action, group, command=""):
    kind = _kind(action)
    default = action.default
    if default is argparse.SUPPRESS:
        default = None
    if kind == "flag":
        default = bool(default) if isinstance(action, argparse._StoreFalseAction) else False
    out = {
        "dest": action.dest,
        "flags": list(action.option_strings),
        "positional": not action.option_strings,
        "kind": kind,
        "help": (action.help or "").replace("%(default)s", str(default)) if action.help != argparse.SUPPRESS else "",
        "choices": _jsonable(list(action.choices)) if action.choices and not isinstance(action, argparse._SubParsersAction) else None,
        "default": _jsonable(default),
        "required": bool(action.required) if action.option_strings else action.nargs not in ("?", "*"),
        "nargs": action.nargs if isinstance(action.nargs, (int, str)) else None,
        "metavar": action.metavar if isinstance(action.metavar, str) else None,
        "negates": isinstance(action, argparse._StoreFalseAction),
        "group": group,
    }
    entry = ui_help.ARGS.get(command, {}).get(action.dest)
    out["choice_help"] = dict((entry or {}).get("choices") or {})
    out["tooltip"] = ui_help.tooltip(entry, out)
    options = _options_for(action.dest)
    if options:
        out["options"], out["setting"] = options, ARG_SETTINGS[action.dest]
    return out


def _describe(parser, name, help_text=""):
    args, subcommands = [], []
    for group in parser._action_groups:
        title = group.title or ""
        title = "" if title in ("positional arguments", "options", "optional arguments") else title
        for action in group._group_actions:
            if isinstance(action, (argparse._HelpAction, argparse._VersionAction)):
                continue
            if isinstance(action, argparse._SubParsersAction):
                helps = {c.dest: c.help for c in action._choices_actions}
                seen = set()
                for sub_name, sub_parser in action.choices.items():
                    if id(sub_parser) in seen:
                        continue
                    seen.add(id(sub_parser))
                    subcommands.append(_describe(sub_parser, sub_name, helps.get(sub_name, "")))
                continue
            args.append(_arg(action, title, name))
    return {"name": name, "help": help_text or "", "description": parser.description or "",
            "epilog": parser.epilog or "", "args": args, "subcommands": subcommands}


def schema():
    """{"commands": [...], "categories": [...]} for the window."""
    parser = build_parser()
    top = _describe(parser, "plasbench", parser.description or "")
    commands = [c for c in top["subcommands"] if c["name"] not in ALIASES]
    names = {c["name"] for c in commands}
    placed = set()
    categories = []
    for key, title, blurb, members in CATEGORIES:
        present = [m for m in members if m in names]
        placed.update(present)
        categories.append({"id": key, "title": title, "blurb": blurb, "commands": present})
    rest = sorted(names - placed)
    if rest:
        categories.append({"id": "more", "title": "More commands", "blurb": "Other commands.", "commands": rest})
    globals_ = [a for a in top["args"] if a["dest"] != "command"]
    return {"commands": commands, "categories": categories, "global_args": globals_, "aliases": ALIASES,
            "wizard_help": {k: ui_help.tooltip(v) for k, v in ui_help.WIZARD.items()},
            "github_help": {k: ui_help.tooltip(v) for k, v in ui_help.GITHUB.items()},
            "usertool_help": {k: ui_help.tooltip(v) for k, v in ui_help.USERTOOL.items()},
            "native_picker_help": {k: ui_help.tooltip(v) for k, v in ui_help.NATIVE_PICKER.items()},
            "environment_help": {k: ui_help.tooltip(v) for k, v in ui_help.ENVIRONMENT.items()},
            "report_notes": ui_help.REPORT_NOTES,
            "page_help": {k: ui_help.page_tip(v) for k, v in ui_help.PAGE.items()},
            "troubleshooting": _troubleshooting()}


def _troubleshooting() -> list:
    """config/troubleshooting.tsv rows for the window's help (the same file `plasbench troubleshoot` and the AI help index read)."""
    try:
        from . import explain_core, roots
        return [r for r in explain_core.table(roots.project_root()) if r.get("applies_to") in ("window", "both")]
    except Exception:  # noqa: BLE001 - help text never breaks the page
        return []


class _Refused(Exception):
    """A command line the parser refused (or `-h`): raised by the quiet parsers instead of exiting or printing."""

    def __init__(self, message="", code=2):
        super().__init__(message)
        self.message, self.code = message, code


def _quiet(parser):
    """Make `parser` and every sub-parser report instead of printing or exiting: error() and exit() raise _Refused and nothing is written to sys.stdout / sys.stderr. This replaces
    redirecting the process-wide streams, which is not safe when several request threads validate at once (one thread's output went into another's buffer, or stayed redirected)."""
    def error(message):
        raise _Refused(f"{parser.prog}: error: {message}", 2)

    def exit_(status=0, message=None):
        raise _Refused(message or "", status)
    parser.error, parser.exit = error, exit_
    parser._print_message = lambda *a, **k: None
    for action in parser._actions:
        for sub in (getattr(action, "choices", None) or {}).values() if isinstance(getattr(action, "choices", None), dict) else ():
            _quiet(sub)
    return parser


_PARSER: list = []
_PARSER_LOCK = threading.Lock()


def validate_argv(argv):
    """Parse a command line exactly as `plasbench` would. Returns (ok, message). The parser is built once and reused (under a lock); no global stream is touched."""
    with _PARSER_LOCK:
        if not _PARSER:
            _PARSER.append(_quiet(build_parser()))
        try:
            _PARSER[0].parse_args(list(argv))
        except _Refused as exc:
            if exc.code in (0, None):
                return True, ""
            message = (exc.message or "").strip().splitlines()
            return False, message[-1] if message else "invalid command line"
        except SystemExit as exc:   # a custom action that exits by itself
            return (True, "") if exc.code in (0, None) else (False, "invalid command line")
    return True, ""
