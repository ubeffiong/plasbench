"""`plasbench commands`: the command dictionary, generated from the real command line plus plasbench/command_notes.py.

    plasbench commands                    every command with its one-line purpose
    plasbench commands run                purpose, options, examples, exit codes, what to do when it fails
    plasbench commands --search "disk"    the commands that match, best first
    plasbench commands --write docs/COMMANDS.md        regenerate the document (--check says whether it is current)

Offline, standard library only. Because the options come from the parser, the dictionary cannot drift from the program.
"""
from __future__ import annotations

import argparse
import json
import re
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


def entries(parser):
    out = []
    rows = troubleshooting_rows()
    for command, child, short in walk(parser):
        examples, fails, related = notes.NOTES.get(command, ("", "", ""))
        options = []
        for action in option_actions(child):
            name = ", ".join(action.option_strings) if action.option_strings else action.dest
            choices = [str(c) for c in action.choices] if action.choices else []
            options.append({"name": name, "help": _plain(action.help), "choices": choices, "required": bool(getattr(action, "required", False))})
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
    items = entries(parser)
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
            out += ["| Option | Meaning |", "|---|---|"]
            for o in i["options"]:
                choices = (" Choices: " + ", ".join(o["choices"]) + ".") if o["choices"] else ""
                out.append(f"| `{o['name']}` | {(o['help'] + choices).replace('|', '/')} |")
            out.append("")
        out += [f"- **Exit codes:** {i['exit_codes']}", f"- **If it fails:** {i['if_it_fails']}", f"- **Related:** {i['related']}"]
        if i["troubleshooting"]:
            out += ["", "| When | Diagnose | Fix |", "|---|---|---|"]
            out += ["| " + " | ".join(t[k].replace("|", "\\|") for k in ("title", "diagnose", "fix")) + " |" for t in i["troubleshooting"]]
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
            Path(args.write).write_text(text, encoding="utf-8", newline="\n")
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
