#!/usr/bin/env python3
"""`plasbench update-tools` (plasbench/tool_update.py): looking changes nothing, changes need --yes, --latest never moves a pinned tool and always saves the package list first.
Conda is replaced by a fake: nothing is installed and nothing touches the network."""
import argparse
import contextlib
import io
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from plasbench import cli, tool_update as tu  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


class Done:
    def __init__(self, code=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


def fake_run(argv, timeout=120):
    if "list" in argv and "--explicit" in argv:
        return Done(0, "@EXPLICIT\nhttps://conda.anaconda.org/bioconda/linux-64/platon-1.7.conda\n")
    return Done(0, "platon 1.7.1") if "platon" in argv else Done(1, "", "not found")


def run(*argv, runner=fake_run, which=lambda n: "/x/mamba" if n == "mamba" else None, runtime="conda", home=None):
    args = cli.build_parser().parse_args(["update-tools", *argv])
    ran = []
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = tu.command(args, ROOT, runtime=runtime, which=which, run=runner, call=lambda a: ran.append(a) or 0, backup_home=home or Path(tempfile.mkdtemp()), net=lambda: None)
    return code, buf.getvalue(), ran


code, text, ran = run()
check("with no profile: a table of installed versions, nothing run", code == 0 and "platon" in text and "1.7.1" in text and "missing" in text and not ran, text[:300])
code, text, ran = run("genomad")
check("without --yes the commands are only printed", code == 0 and "install-tools genomad" in text and "Nothing was changed" in text and not ran, text)
code, text, ran = run("genomad", "--dry-run", "--yes")
check("--dry-run changes nothing even with --yes", code == 0 and not ran, text)
code, text, ran = run("genomad", "assembly", "--yes")
check("the default follows the release: install-tools per profile", code == 0 and len(ran) == 2 and all("install-tools" in a for a in ran), ran)
home = Path(tempfile.mkdtemp())
code, text, ran = run("genomad", "assembly", "--latest", "--yes", home=home)
check("--latest asks the solver to update only the profiles' unpinned packages", code == 0 and len(ran) == 1 and ran[0][1] == "update" and {"genomad", "spades", "unicycler"} <= set(ran[0]) and "mob_suite" not in ran[0], ran)
saved = list(home.glob("plasbench-*.txt"))
check("the package list is saved before the change, with the way back", saved and "@EXPLICIT" in saved[0].read_text(encoding="utf-8") and "To go back" in text and "scores can differ" in text, text)
code, text, ran = run("genomad", "--latest", "--yes", runner=lambda a, timeout=120: Done(1))
check("--latest is refused when the package list cannot be saved", code == 1 and not ran, text)
code, text, ran = run("gplas2", "--latest", "--yes")
check("--latest never moves a pinned or source-built tool, and says why", code == 0 and not ran and "pin changes only with a PlasBench release" in text, text)
code, text, ran = run("nosuch")
check("an unknown profile is refused with the known ones", code == 2 and "unknown profile" in text and "genomad" in text, text)
code, text, ran = run("--latest")
check("--latest without a profile is refused", code == 2, text)
code, text, ran = run("genomad", "--yes", runtime="docker")
check("a container runtime says to update the image and changes nothing", code == 0 and "runtime pull" in text and not ran, text)
code, text, ran = run(which=lambda n: None)
check("no conda on this computer: exit 3 and says so", code == 3 and "install-conda" in text, text)
steps, skipped = tu.plan(ROOT, ["all"], False, "mamba", "plasbench")
parser = cli.build_parser()
bad = []
for step in steps:
    try:
        parser.parse_args(step[3:])
    except SystemExit:
        bad.append(step)
check("every step of `update-tools all` is a command line PlasBench accepts", steps and not bad, bad)
check("builtin baselines are not reinstalled", any(p == "baseline" for p, _ in skipped), skipped)

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("TOOL UPDATE TESTS PASSED")
