#!/usr/bin/env python3
"""The command dictionary cannot drift from the command line: every command and option is documented, examples parse,
docs/COMMANDS.md is current, and `plasbench commands` finds things."""
import contextlib
import io
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from plasbench import batching, cli, command_dictionary as cd, command_notes as notes  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


parser = cli.build_parser()
items = cd.entries(parser)
commands = {i["command"] for i in items}

missing = sorted(commands - set(notes.NOTES))
check("every command has examples, failure advice and related commands", not missing, missing)
stale = sorted((set(notes.NOTES) | set(notes.EXITS)) - commands)
check("no note names a command that does not exist", not stale, stale)
check("no note is empty", all(all(part.strip() for part in entry) for entry in notes.NOTES.values()),
      [c for c, e in notes.NOTES.items() if not all(p.strip() for p in e)])
bare = sorted({f"{i['command']} {o['name']}" for i in items for o in i["options"] if not o["help"]})
check("every option has help", not bare, bare)
check("every command has a one-line purpose", all(i["summary"] for i in items), [i["command"] for i in items if not i["summary"]])

bad = []
for command, entry in notes.NOTES.items():
    for example in entry[0].split("\n"):
        argv = shlex.split(example.split(" > ")[0], comments=True)
        if not argv or argv[0] != "plasbench":
            bad.append((example, "does not start with plasbench"))
            continue
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                parser.parse_args(batching.rewrite_plan_argv(argv[1:]) or argv[1:])   # the same rewrite main() does for `batches plan`
        except SystemExit as exc:
            if not ("--help" in argv and not exc.code):
                bad.append((example, out.getvalue().strip().splitlines()[-1:] ))
check("every example is accepted by the command line", not bad, bad)

named = []
for command, entry in notes.NOTES.items():
    for related in entry[2].split(","):
        if related.strip() and related.strip() not in commands:
            named.append((command, related.strip()))
check("related commands exist", not named, named)

rows = cd.troubleshooting_rows(ROOT)
unknown = sorted({(c, i) for c, ids in notes.TOPICS.items() for i in ids if i not in rows or c not in commands})
check("every troubleshooting link names a command and a row that exist", rows and not unknown, unknown)
unlinked = sorted(set(rows) - {i for ids in notes.TOPICS.values() for i in ids} - {"compare_runs", "wsl"})
check("every troubleshooting row is reachable from a command", not unlinked, unlinked)

document = ROOT / "docs" / "COMMANDS.md"
current = document.read_text(encoding="utf-8").replace("\r\n", "\n") if document.is_file() else ""
built = cd.render_markdown(cli.build_parser())
import difflib  # noqa: E402 - only to say WHICH lines differ (a page built by another Python version can differ where this one cannot show it)
differs = [line[:200] for line in difflib.unified_diff(current.splitlines(), built.splitlines(), "committed", "built now", n=0, lineterm="")][:14]
check("docs/COMMANDS.md is current (plasbench commands --write docs/COMMANDS.md)", current == built, differs)


# Every option has a usage line that the command line accepts (the generated one-line example in docs/COMMANDS.md), and every command shows its --help.
with_usage = cd.entries(cli.build_parser(), usage=True)
no_usage = sorted(f"{i['command']} {o['name']}" for i in with_usage for o in i["options"] if not o["usage"])
check("every option of every command has a usage line the command line accepts", not no_usage, no_usage)
helpless = []
for item in with_usage:
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            cli.build_parser().parse_args(item["command"].split() + ["--help"])
    except SystemExit as exc:
        if exc.code:
            helpless.append(item["command"])
check("every command answers --help", not helpless, helpless)


def run(*args):
    return subprocess.run([sys.executable, "-m", "plasbench", "commands", *args], cwd=ROOT, capture_output=True, text=True, timeout=120)


one = run("clean")
check("one command shows examples, options, exit codes and failure advice",
      one.returncode == 0 and all(w in one.stdout for w in ("Examples:", "Options:", "Exit codes:", "If it fails:", "--policy")), one.stdout + one.stderr)
found = run("--search", "batch")
check("search finds the batch commands", found.returncode == 0 and "batches consolidate" in found.stdout, found.stdout + found.stderr)
check("an unknown command exits 2 with a suggestion", run("batchez").returncode == 2)

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("COMMAND DICTIONARY TESTS PASSED")
