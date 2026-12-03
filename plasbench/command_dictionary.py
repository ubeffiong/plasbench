"""`plasbench commands`: the command dictionary, generated from the real command line plus plasbench/command_notes.py.

    plasbench commands                    every command with its one-line purpose
    plasbench commands run                purpose, options, examples, exit codes, what to do when it fails
    plasbench commands --search "disk"    the commands that match, best first
    plasbench commands --write docs/COMMANDS.md        regenerate the document (--check says whether it is current)

Offline, standard library only. Because the options come from the parser, the dictionary cannot drift from the program.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import itertools
import json
import re
import shlex
import sys
from pathlib import Path

from . import command_notes as notes


def walk(parser, path=()):
    """(command, parser, one-line help) for every command and sub-command; aliases are listed once."""
    for action in parser._actions:  # noqa: SLF001 - argparse has no public way to list sub-commands
        if not isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            continue
        helps = {c.dest: c.help or "" for c in action._choices_actions}  # noqa: SLF001
        seen = set()
        for name, child in action.choices.items():
            if id(child) in seen:
                continue
            seen.add(id(child))
            full = path + (name,)
            yield " ".join(full), child, helps.get(name, "")
            yield from walk(child, full)


def option_actions(parser):
    for action in parser._actions:  # noqa: SLF001
        if isinstance(action, (argparse._HelpAction, argparse._SubParsersAction)) or action.help == argparse.SUPPRESS:  # noqa: SLF001
            continue
        yield action


def option_key(action):
    return action.option_strings[-1] if action.option_strings else action.dest


# ---- one working line per option, built from the parser itself and checked by parsing it (so no option is left without a usage line) ----
def _hint(action, flag, command=""):
    """Candidate values for an option, best first: the curated one in command_notes.VALUES, a choice, then a guess from its type and metavar."""
    out = []
    for key in (f"{command}:{flag}", flag):
        if key in notes.VALUES:
            out.append(notes.VALUES[key])
    if action.choices:
        out += [str(c) for c in action.choices]
    meta = str(action.metavar or action.dest or "").upper()
    typ = getattr(action.type, "__name__", "")
    if typ == "int":
        out += ["4", "1", "100"]
    if typ == "float":
        out += ["0.5", "1.0"]
    if "KEY=VALUE" in meta or meta.endswith("=VALUE"):
        out.append("THREADS=8")
    if any(w in meta for w in ("DIR", "FOLDER", "PATH")):
        out += ["folder", "/path/to/folder"]
    if any(w in meta for w in ("FILE", "TSV", "JSON", "CSV", "SHEET", "FASTA")) and "PROFILE" not in meta:
        out += ["file.tsv", "file.json"]
    meta_word = str(action.metavar).lower() if action.metavar and not isinstance(action.metavar, tuple) and not str(action.metavar).startswith("{") else str(action.dest).lower()
    out += [meta_word, "NAME", "1", "value"]
    seen = set()
    return [v for v in out if not (v in seen or seen.add(v))]


def _parses(parser, argv):
    from . import batching
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            parser.parse_args(batching.rewrite_plan_argv(argv) or argv)
        return True
    except SystemExit:
        return False


def option_usage(root_parser, command, child, action):
    """`plasbench COMMAND [required arguments] OPTION [value]` as one line that the command line accepts, or "" when no value was found that parses."""
    words = command.split()
    needs = []
    for a in child._actions:  # noqa: SLF001
        if isinstance(a, (argparse._HelpAction, argparse._SubParsersAction)) or a is action:  # noqa: SLF001
            continue
        # a positional is needed by its nargs, not by `required`: Python before 3.12 marks `*` and REMAINDER positionals required, which would make the line depend on the interpreter
        if (a.option_strings and getattr(a, "required", False)) or (not a.option_strings and a.nargs not in ("?", "*", argparse.REMAINDER)):
            needs.append(a)
    for group in child._mutually_exclusive_groups:  # noqa: SLF001 - a required either-or: one member must be present besides this option
        if group.required and action not in group._group_actions and not any(m in needs for m in group._group_actions):  # noqa: SLF001
            needs.append(group._group_actions[0])  # noqa: SLF001
    flag = option_key(action)
    for pick in itertools.product(*[(_hint(a, option_key(a), command)[:3] or ["NAME"]) for a in needs]) if needs else [()]:
        base = []
        for a, value in zip(needs, pick):
            base += ([a.option_strings[-1]] if a.option_strings else []) + ([] if a.nargs == 0 else value.split() if not a.option_strings else [value])
        if action.nargs == 0 or (action.nargs in ("?",) and False):
            tails = [[flag]]
        elif not action.option_strings:
            tails = [v.split() for v in _hint(action, flag, command)[:6]]
        else:
            tails = [[flag, v] for v in _hint(action, flag, command)[:8]] + [[flag]]
        for tail in tails:
            argv = words + base + tail
            if _parses(root_parser, argv):
                return "plasbench " + " ".join(shlex.quote(w) if w != "--" else w for w in argv)
    return ""


# ---- the analysis scripts (`plasbench analysis NAME`) and benchmark tasks (`plasbench benchmark TASK`): each has its own options, read from its own --help ----
def _script_help(root, script, *sub):
    import os
    import subprocess
    env = dict(os.environ, COLUMNS="100", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    done = subprocess.run([sys.executable, str(Path(root) / "python" / script), *sub, "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                          stdin=subprocess.DEVNULL, timeout=120, cwd=str(root))
    if done.returncode != 0:
        raise RuntimeError(f"python/{script} {' '.join(sub)} --help failed (exit {done.returncode}): {done.stderr.strip()[-200:]}")
    return done.stdout


def parse_help_options(text):
    """[(flags, meaning)] from an argparse --help page: an option starts a line with a dash; deeper-indented lines continue its meaning."""
    out, cur = [], None
    in_options = False
    for line in text.splitlines():
        if re.match(r"^\S.*:\s*$", line):
            in_options = True
            cur = None
            continue
        match = re.match(r"^  (-\S.*?)(?:\s{2,}(.*))?$", line) if in_options else None
        if match:
            cur = [match.group(1).strip(), (match.group(2) or "").strip()]
            out.append(cur)
        elif cur is not None and line.startswith("   ") and line.strip():
            cur[1] = (cur[1] + " " + line.strip()).strip()
        elif not line.strip():
            cur = None
    # "-o OUT, --out OUT" (Python < 3.13) and "-o, --out OUT" (3.13 on) are the same option: written one way, so the page does not depend on the interpreter
    return [(re.sub(r"^(-\w) [^,]+, (--)", r"\1, \2", flags), _plain(meaning)) for flags, meaning in out if not flags.startswith(("-h,", "-h "))]


def script_entries(root=None):
    """Entries (like entries()) for every analysis and benchmark task, in the order of their registries. Run in parallel: each is one `--help` of a script."""
    from concurrent.futures import ThreadPoolExecutor
    from . import cli, roots
    base = roots.project_root(root)
    jobs = [(f"analysis {name}", script, desc) for name, (script, desc) in sorted(cli.ANALYSES.items())]
    jobs += [(f"benchmark {name}", script, "Part of the benchmark programme: " + name.replace("-", " ") + ".") for name, script in sorted(cli.BENCHMARK_TASKS.items())]
    with ThreadPoolExecutor(max_workers=8) as pool:
        pages = list(pool.map(lambda j: _script_help(base, j[1]), jobs))
        subs = []      # a script that is itself a set of sub-commands (`archive_run.py create|verify|rebuild`): one more entry for each
        for (command, script, desc), page in zip(jobs, pages):
            usage = re.search(r"^usage:.*?\{([\w,-]+)\}", page, re.S | re.M)
            subs += [(command, script, name) for name in (usage.group(1).split(",") if usage else []) if re.search(r"\b" + re.escape(name) + r"\b", page)]
        sub_pages = list(pool.map(lambda j: _script_help(base, j[1], j[2]), subs))
    items = []
    for (command, script, desc), page in zip(jobs, pages):
        items.append({"command": command, "summary": _plain(desc), "script": f"python/{script}", "options": [{"name": f, "help": m, "choices": [], "required": False, "usage": ""} for f, m in parse_help_options(page)]})
    for (command, script, name), page in zip(subs, sub_pages):
        head = next((line.strip() for line in page.splitlines()[2:] if line.strip() and not line.startswith(("usage", " ")) and not line.rstrip().endswith(":")), "")   # a heading ("options:", 3.9 "optional arguments:") is not a summary
        items.append({"command": f"{command} {name}", "summary": _plain(head) or f"The {name} step of {command}.", "script": f"python/{script} {name}",
                      "options": [{"name": f, "help": m, "choices": [], "required": False, "usage": ""} for f, m in parse_help_options(page)]})
    return items


def apply_help(parser):
    """Give every command a description and every option a help line, where the parser has none, so `--help` is complete too."""
    for command, child, short in walk(parser):
        entry = notes.NOTES.get(command)
        if not child.description and short:
            child.description = short
        if not child.epilog and entry:
            child.epilog = "Examples:\n" + "\n".join("  " + e for e in entry[0].split("\n")) + f"\nMore: plasbench commands {command}"
            child.formatter_class = argparse.RawDescriptionHelpFormatter
        for action in option_actions(child):
            if not action.help:
                action.help = notes.FLAGS.get(option_key(action), "").replace("%", "%%") or None
    return parser


def _plain(text):
    return re.sub(r"\s+", " ", (text or "").replace("%%", "%")).strip()


def troubleshooting_rows(root=None):
    """{id: row} of config/troubleshooting.tsv; empty when the file is not there (an installed package without the pipeline tree)."""
    from . import roots
    path = Path(roots.project_root(root)) / "config" / "troubleshooting.tsv"
    try:
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
    except OSError:
        return {}
    header = lines[0].split("\t") if lines else []
    return {row["id"]: row for row in (dict(zip(header, line.split("\t"))) for line in lines[1:])}


def entries(parser, usage=False):
    out = []
    rows = troubleshooting_rows()
    for command, child, short in walk(parser):
        examples, fails, related = notes.NOTES.get(command, ("", "", ""))
        options = []
        for action in option_actions(child):
            name = ", ".join(action.option_strings) if action.option_strings else action.dest
            choices = [str(c) for c in action.choices] if action.choices else []
            options.append({"name": name, "help": _plain(action.help), "choices": choices, "required": bool(getattr(action, "required", False)),
                            "usage": option_usage(parser, command, child, action) if usage else ""})
        out.append({"command": command, "summary": _plain(short), "examples": [e for e in examples.split("\n") if e],
                    "exit_codes": notes.EXITS.get(command, notes.DEFAULT_EXIT), "if_it_fails": fails, "related": related, "options": options,
                    "troubleshooting": [{k: rows[i][k] for k in ("id", "title", "diagnose", "fix")} for i in notes.TOPICS.get(command, ()) if i in rows]})
    return out


def search(items, text):
    words = [w for w in re.findall(r"[a-z0-9_-]+", text.lower()) if len(w) > 1]
    scored = []
    for item in items:
        strong = f"{item['command']} {item['summary']}".lower()
        weak = " ".join([*item["examples"], item["if_it_fails"], *[o["name"] + " " + o["help"] for o in item["options"]]]).lower()
        score = sum(5 * (w in strong) + (w in weak) for w in words)
        if score:
            scored.append((-score, item["command"], item))
    return [i for _, _, i in sorted(scored, key=lambda s: (s[0], s[1]))]


def render_text(item):
    lines = [f"plasbench {item['command']}", "  " + item["summary"], ""]
    if item["examples"]:
        lines += ["Examples:"] + ["  " + e for e in item["examples"]] + [""]
    if item["options"]:
        lines.append("Options:")
        for o in item["options"]:
            extra = (" {" + ",".join(o["choices"]) + "}" if o["choices"] else "") + (" (required)" if o["required"] else "")
            lines.append(f"  {o['name']}{extra}\n      {o['help']}")
        lines.append("")
    if item["troubleshooting"]:
        lines.append("Troubleshooting:")
        for t in item["troubleshooting"]:
            lines.append(f"  * {t['title']}\n      diagnose: {t['diagnose']}\n      fix:      {t['fix']}")
        lines.append("")
    lines += ["Exit codes: " + item["exit_codes"], "If it fails: " + item["if_it_fails"], "Related: " + item["related"]]
    return "\n".join(lines)


def _anchor(command):
    return "plasbench-" + command.replace(" ", "-")


def render_markdown(parser):
    items = entries(parser, usage=True)
    out = ["# PlasBench command dictionary", "",
           "Generated by `plasbench commands --write docs/COMMANDS.md`; do not edit by hand. The same content is available offline with",
           "`plasbench commands NAME` and `plasbench commands --search TEXT`. When something goes wrong: `plasbench explain --last`,",
           "`plasbench troubleshoot TEXT`, [Troubleshooting](TROUBLESHOOTING.md). On a cluster: [HPC](HPC.md). Working with the result files directly:",
           "[command-line recipes](CLI_RECIPES.md).", "",
           "| Command | What it does |", "|---|---|"]
    out += [f"| [`plasbench {i['command']}`](#{_anchor(i['command'])}) | {i['summary'].replace('|', '/')} |" for i in items]
    for i in items:
        out += ["", f"## plasbench {i['command']}", "", i["summary"], ""]
        if i["examples"]:
            out += ["```bash", *i["examples"], "```", ""]
        if i["options"]:
            out += ["| Option | Meaning | Usage |", "|---|---|---|"]
            for o in i["options"]:
                choices = (" Choices: " + ", ".join(o["choices"]) + ".") if o["choices"] else ""
                out.append(f"| `{o['name']}` | {(o['help'] + choices).replace('|', '/')} | " + (f"`{o['usage']}`".replace("|", "\\|") if o["usage"] else "") + " |")
            out.append("")
        out += [f"- **Exit codes:** {i['exit_codes']}", f"- **If it fails:** {i['if_it_fails']}", f"- **Related:** {i['related']}"]
        if i["troubleshooting"]:
            out += ["", "| When | Diagnose | Fix |", "|---|---|---|"]
            out += ["| " + " | ".join(t[k].replace("|", "\\|") for k in ("title", "diagnose", "fix")) + " |" for t in i["troubleshooting"]]
    scripts = script_entries()
    out += ["", "## The analysis and benchmark scripts", "",
            "`plasbench analysis NAME [options]` and `plasbench benchmark TASK [options]` run one script each; the options below are read from each script's own `--help`, "
            "and every one accepts `--help`.", "", "| Command | What it does |", "|---|---|"]
    out += [f"| [`plasbench {i['command']}`](#{_anchor(i['command'])}) | {i['summary'].replace('|', '/')} |" for i in scripts]
    for i in scripts:
        out += ["", f"## plasbench {i['command']}", "", i["summary"], "", "```bash", f"plasbench {i['command']} --help", "```", ""]
        if i["options"]:
            out += ["| Option | Meaning |", "|---|---|"] + [f"| `{o['name']}` | {o['help'].replace('|', '/')} |" for o in i["options"]]
            out.append("")
        out.append(f"- **Script:** `{i['script']}`")
    return "\n".join(out) + "\n"


def add_parsers(sub):
    p = sub.add_parser("commands", help="The command dictionary: every command with examples, options, exit codes and what to do when it fails.")
    p.add_argument("name", nargs="*", help="A command, for example: run, or: batches status.")
    p.add_argument("--search", metavar="TEXT", help="List the commands that match these words, best first.")
    p.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    p.add_argument("--write", metavar="FILE", help="Write the whole dictionary as Markdown.")
    p.add_argument("--check", metavar="FILE", help="Exit 1 when that Markdown file is out of date.")


def command(args, parser):
    items = entries(parser)
    if args.write or args.check:
        text = render_markdown(parser)
        if args.write:
            Path(args.write).write_bytes((text).encode("utf-8"))
            print(f"wrote {args.write} ({len(items)} commands)")
            return 0
        current = Path(args.check).read_text(encoding="utf-8").replace("\r\n", "\n") if Path(args.check).is_file() else ""
        if current != text:
            print(f"{args.check} is out of date: plasbench commands --write {args.check}", file=sys.stderr)
            return 1
        return 0
    if args.search:
        items = search(items, args.search)
        if not items:
            print(f"no command matches '{args.search}'; try fewer words, or: plasbench troubleshoot {args.search}", file=sys.stderr)
            return 1
        items = items[:12]
    elif args.name:
        wanted = " ".join(args.name)
        items = [i for i in items if i["command"] == wanted]
        if not items:
            close = [i["command"] for i in search(entries(parser), wanted)][:5]
            print(f"no command called '{wanted}'" + (f"; did you mean: {', '.join(close)}" if close else ""), file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps(items, indent=2))
    elif args.name and not args.search:
        print(render_text(items[0]))
    else:
        width = max(len(i["command"]) for i in items)
        for i in items:
            print(f"{i['command']:<{width}}  {i['summary']}")
        print("\nDetails: plasbench commands NAME    Search: plasbench commands --search TEXT")
    return 0
