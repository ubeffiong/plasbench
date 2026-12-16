#!/usr/bin/env python3
"""Every `plasbench ...` command shown in a code block of the documentation is accepted by the command line parser. Nothing is run."""
import contextlib
import glob
import io
import os
import re
import shlex
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from plasbench import batching, cli  # noqa: E402


def commands(path):
    """(line number, words) for each command line in the fenced blocks of one file."""
    fenced, pending, start = False, "", 0
    with open(path, encoding="utf-8") as handle:
        for number, raw in enumerate(handle, 1):
            line = raw.strip()
            if line.startswith("```"):
                fenced, pending = not fenced, ""
                continue
            if not fenced:
                continue
            if not pending:
                start = number
            if line.endswith("\\"):
                pending += line[:-1] + " "
                continue
            line, pending = pending + line, ""
            line = re.sub(r"^(\$ |[A-Z_]+=\S+ )+", "", line)
            if not line.startswith("plasbench ") or line.startswith("plasbench <") or "/path/to" in line:
                continue
            line = re.sub(r"<[^<>|]*>", "X", line)               # <placeholder>
            if re.search(r"\.\.\.|…|\[|\{|\|", line.split(" #")[0]) or "$(" in line:
                continue                                          # a syntax summary, not a command to type
            try:
                words = shlex.split(line, comments=True)[1:]
            except ValueError:
                continue
            for position, word in enumerate(words):             # "plasbench a; bash b.sh"
                if word.endswith(";"):
                    words = words[:position] + [word[:-1]]
                    break
            for stop in ("&&", "||", ";", ">", ">>", "&", "2>&1"):
                if stop in words:
                    words = words[:words.index(stop)]
            yield start, words


def refusal(words):
    words = batching.rewrite_plan_argv(words) or words
    errors = io.StringIO()
    try:
        with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
            args = cli.build_parser().parse_args(words)
    except SystemExit as exc:
        return errors.getvalue().strip().splitlines()[-1] if exc.code else ""
    bad = [s for s in getattr(args, "stages", []) or [] if s not in cli.VALID_STAGES]
    return f"unknown stage {bad}" if bad else ""


files = glob.glob(os.path.join(ROOT, "*.md")) + glob.glob(os.path.join(ROOT, "docs", "**", "*.md"), recursive=True)
total, failures = 0, []
for path in sorted(files):
    name = os.path.relpath(path, ROOT).replace(os.sep, "/")
    if name.startswith(("CHANGELOG", "docs/decisions/", "docs/releases/")):
        continue                                                  # history: it shows the commands of its own time
    for number, words in commands(path):
        total += 1
        error = refusal(words)
        if error:
            failures.append(f"{name}:{number}: plasbench {' '.join(words)}\n    {error}")
if total < 50:
    sys.exit(f"FAIL: only {total} commands were found; the reader of code blocks is broken")
if failures:
    sys.exit("FAIL: documented commands the parser refuses:\n" + "\n".join(failures))
print(f"PASS: {total} documented commands parse")
