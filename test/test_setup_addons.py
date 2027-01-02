#!/usr/bin/env python3
"""Setup installs add-on tools only when asked (SETUP_ADDONS / `plasbench check --with-addons`).

Offline: stage 0 runs with a scratch HOME and no terminal. It must (1) install nothing and say nothing about add-ons by default, (2) put a named shipped add-on on the search
path and queue its install, (3) refuse a name that is not an add-on, with the reason, and (4) treat plsmd as a profile, not a manifest. The option on `plasbench check` must set
the setting. Nothing is downloaded: a missing tool only prints the MISS line and the install command that would run.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILED = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        print("     ", detail)
        FAILED.append(label)


def setup(home, addons=None, extra=None):
    env = dict(os.environ, HOME=home, USERPROFILE=home, SETUP_ADDONS=addons or "", USER_TOOLS="")
    env.update(extra or {})
    work = Path(home) / "work"
    env.update({"DATA_DIR": str(work / "data"), "RESULTS_DIR": str(work / "results"), "LOG_DIR": str(work / "logs"), "TMP_DIR": str(work / "tmp"), "PLASBENCH_NO_NETWORK": "1"})
    done = subprocess.run(["bash", str(ROOT / "scripts" / "00_setup.sh")], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    return done.stdout + done.stderr


config = (ROOT / "config" / "config.sh").read_text(encoding="utf-8")
check("SETUP_ADDONS is a setting, empty by default (opt-in)", 'export SETUP_ADDONS="${SETUP_ADDONS:-}"' in config)
check("the shipped add-ons the issue names exist", all((ROOT / "tools.d" / "available" / n / "plasbench-tool.ini").is_file() for n in ("hyasp", "gplascc")))

cli = (ROOT / "plasbench" / "cli.py").read_text(encoding="utf-8")
check("plasbench check has --with-addons and passes it as SETUP_ADDONS", '"--with-addons"' in cli and 'os.environ["SETUP_ADDONS"]' in cli)
done = subprocess.run([sys.executable, "-m", "plasbench", "check", "--help"], cwd=ROOT, capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(ROOT)))
check("`plasbench check --help` documents --with-addons", "--with-addons" in done.stdout, done.stdout + done.stderr)

with tempfile.TemporaryDirectory() as home:
    out = setup(home)
    check("by default setup does not mention add-ons and adds none", "add-on" not in out.lower() and not (Path(home) / ".plasbench" / "tools" / "hyasp").exists(), out[-600:])

with tempfile.TemporaryDirectory() as home:
    out = setup(home, "hyasp")
    added = Path(home) / ".plasbench" / "tools" / "hyasp" / "plasbench-tool.ini"
    check("SETUP_ADDONS=hyasp puts the shipped manifest on the search path", added.is_file(), out[-800:])
    check("and checks it as a user tool, with its install queued when it is not installed", "add-on" in out.lower() and "hyasp" in out and "install-tools hyasp" in out, out[-1500:])

with tempfile.TemporaryDirectory() as home:
    out = setup(home, "nosuchtool")
    check("a name that is not a shipped add-on is refused with the reason", "not a shipped add-on" in out and "nosuchtool" in out, out[-800:])

with tempfile.TemporaryDirectory() as home:
    out = setup(home, "plsmd", {"PLSMD_CMD": "plsmd-not-installed"})   # a name no machine has, so a machine with plsMD installed still sees it missing
    check("plsmd is checked as an installer profile, not as a manifest", "(plsmd)" in out and not (Path(home) / ".plasbench" / "tools" / "plsmd").exists(), out[-800:])
    check("a missing plsMD queues `install-tools plsmd`, not a Docker recipe", "install-tools plsmd" in out and "Docker image" not in out, out[-1500:])

sys.exit(1 if FAILED else 0)
