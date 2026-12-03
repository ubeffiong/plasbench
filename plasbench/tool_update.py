"""`plasbench update-tools`: see which tool versions are installed, and update them, with or without a new PlasBench release.

    plasbench update-tools                            what is installed, per tool (changes nothing)
    plasbench update-tools PROFILE... --dry-run       the exact commands an update would run
    plasbench update-tools PROFILE... --yes           bring the profile to what THIS PlasBench release installs (runs `install-tools PROFILE` again)
    plasbench update-tools PROFILE... --latest --yes  ask conda for newer versions of the profile's packages

Two different things are called "updating", and they are kept apart because one of them changes results:
  * the default follows the release's own specifications. It repairs and completes an installation; it does not chase newer versions.
  * --latest takes newer upstream versions than this release was tested with. Scores can change, so it is never implicit; the run manifest records the versions that ran.
Before anything is changed, the environment's exact package list is saved under ~/.plasbench/tool-backups/, with the command that puts it back.
Tools PlasBench pins to a version or a commit (MOB-suite, the isolated and source-built environments) are never moved by --latest: their pin changes only with a release.
A container runtime has its tools inside the image: update the image (`plasbench runtime pull`) instead. Standard library only.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import netcheck, roots

BACKUP_HOME = Path.home() / ".plasbench" / "tool-backups"
# The conda packages behind the tools that live in the main environment and are not pinned: what --latest may move. A profile not listed here is pinned or built from source.
LATEST_PACKAGES = {
    "core": ["ncbi-datasets-cli", "sra-tools", "fastp", "minimap2", "samtools", "mash", "platon"],
    "reconstruction": ["platon"],
    "assembly": ["spades", "unicycler"],
    "genomad": ["genomad"],
    "long-read": ["flye"],
    "plassembler": ["plassembler"],
    "hybracter": ["hybracter"],
    "rfplasmid": ["rfplasmid"],
    "quast": ["quast"],
    "multiqc": ["multiqc"],
    "annotation": ["bakta"],
    "annotation-prokka": ["prokka"],
}
PINNED_WHY = "it is installed from a pinned version or commit in its own environment; the pin changes only with a PlasBench release (plasbench upgrade)"
VERSION = re.compile(r"\d+(?:\.\d+)+[A-Za-z0-9.+-]*")


def installers(root) -> list:
    roots.ensure_python_on_path(root)
    import plasbench_common
    return plasbench_common.read_tsv_rows(Path(root) / "config" / "tool_installers.tsv")


def solver(which=shutil.which) -> str:
    return next((name for name in ("mamba", "conda", "micromamba") if which(name)), "")


def _run(argv, timeout=120):
    return subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)


def installed(root, conda: str, env: str, run=_run) -> list:
    """[{tool, profile, runtime, version, state}] from each tool's own verify command. state: installed, missing, not checked (builtin or container)."""
    out = []
    for row in installers(root):
        item = {"tool": row["tool"], "profile": row["profile"], "runtime": row["runtime"], "version": "", "state": "not checked"}
        command = (row.get("verify_command") or "").split()
        if row["install_mode"] in ("builtin", "container_pinned") or not command:
            out.append(item)
            continue
        where = env if row["runtime"] == "plasbench" else row["runtime"]
        try:
            done = run([conda, "run", "-n", where, *command])
        except (OSError, subprocess.SubprocessError):
            item["state"] = "missing"
            out.append(item)
            continue
        found = VERSION.search((done.stdout or "") + "\n" + (done.stderr or ""))
        item["state"] = "installed" if done.returncode == 0 else "missing"
        item["version"] = found.group(0) if found and done.returncode == 0 else ""
        out.append(item)
    return out


def plan(root, profiles: list, latest: bool, conda: str, env: str) -> tuple:
    """(steps, skipped): steps are [argv]; skipped are [(profile, why)]. Raises ValueError for a profile that does not exist."""
    known = {row["profile"] for row in installers(root)} | set(LATEST_PACKAGES)
    wanted = sorted(known) if profiles == ["all"] else profiles
    unknown = [p for p in wanted if p not in known]
    if unknown:
        raise ValueError(f"unknown profile(s): {', '.join(unknown)}. Known: {', '.join(sorted(known))}, all")
    steps, skipped = [], []
    if latest:
        packages = []
        for profile in wanted:
            if profile in LATEST_PACKAGES:
                packages += [p for p in LATEST_PACKAGES[profile] if p not in packages]
            else:
                skipped.append((profile, PINNED_WHY))
        if packages:
            steps.append([conda, "update" if conda != "micromamba" else "update", "-n", env, "-c", "conda-forge", "-c", "bioconda", "-y", *packages])
    else:
        runnable = {row["profile"] for row in installers(root) if row["install_mode"] != "builtin"} | set(LATEST_PACKAGES)
        for profile in wanted:
            if profile in runnable:
                steps.append([sys.executable, "-m", "plasbench", "--project-root", str(root), "install-tools", profile, "--env", env, "--yes"])
            else:
                skipped.append((profile, "built into PlasBench: it updates with PlasBench itself"))
    return steps, skipped


def backup(conda: str, env: str, home: Path = BACKUP_HOME, run=_run, stamp: str = "") -> Path | None:
    """Save the environment's exact package list (what `conda create --file` rebuilds). None when it could not be read."""
    try:
        done = run([conda, "list", "-n", env, "--explicit"])
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0 or "http" not in (done.stdout or ""):
        return None
    home.mkdir(parents=True, exist_ok=True)
    path = home / f"{env}-{stamp or time.strftime('%Y%m%d-%H%M%S')}.txt"
    path.write_text(done.stdout, encoding="utf-8")
    return path


def _require_channels() -> None:
    netcheck.require(["conda"], action="plasbench update-tools")


def command(args, root, runtime: str = "conda", which=shutil.which, run=_run, call=None, backup_home: Path = BACKUP_HOME, net=None) -> int:
    """Exit 0 done (or nothing to change), 1 a step failed, 2 wrong usage, 3 nothing can be checked on this computer."""
    if runtime != "conda":
        print(f"[plasbench] The tools of the {runtime} runtime are inside its image and cannot be changed one by one: update the image with `plasbench runtime pull` "
              "(or switch with `plasbench runtime use conda`).")
        return 0
    conda = solver(which)
    if not conda:
        print("[plasbench] ERROR: no conda, mamba or micromamba on this computer, so there are no installed tools to look at (plasbench install-conda).", file=sys.stderr)
        return 3
    profiles = list(args.profiles or [])
    if not profiles:
        if args.latest:
            print("[plasbench] ERROR: --latest needs the profiles to update (or: all).", file=sys.stderr)
            return 2
        rows = installed(root, conda, args.env, run)
        if args.json:
            import json
            print(json.dumps(rows, indent=2))
            return 0
        print(f"{'tool':<22} {'profile':<14} {'environment':<26} {'state':<12} version")
        for r in rows:
            print(f"{r['tool']:<22} {r['profile']:<14} {r['runtime']:<26} {r['state']:<12} {r['version']}")
        print("\nTo bring a profile to this release's specification: plasbench update-tools PROFILE --yes   (add --latest for newer upstream versions)")
        return 0
    try:
        steps, skipped = plan(root, profiles, args.latest, conda, args.env)
    except ValueError as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    for profile, why in skipped:
        print(f"[plasbench] {profile}: not changed, {why}.")
    if not steps:
        print("[plasbench] Nothing to update.")
        return 0
    if args.latest:
        print("[plasbench] --latest takes newer versions than this PlasBench release was tested with: scores can differ from earlier runs. The run manifest records the versions used.")
    print("[plasbench] Commands:")
    for argv in steps:
        print("  " + " ".join(argv))
    if args.dry_run or not args.yes:
        print("[plasbench] Nothing was changed." + ("" if args.dry_run else " Add --yes to run them."))
        return 0
    try:      # a change downloads packages: stop before touching anything when conda's channels cannot be reached
        (net or _require_channels)()
    except netcheck.NoInternet as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 1
    saved = backup(conda, args.env, backup_home, run)
    if saved:
        print(f"[plasbench] Saved the current package list: {saved}\n[plasbench] To go back: {conda} create -n {args.env}-restored --file {saved}")
    elif args.latest:
        print("[plasbench] ERROR: the current package list could not be saved, so --latest was not run (nothing changed).", file=sys.stderr)
        return 1
    call = call or (lambda argv: subprocess.run(argv, check=False).returncode)
    for argv in steps:
        code = call(argv)
        if code not in (0, 20):      # 20: a manual step is printed by install-tools, nothing failed
            print(f"[plasbench] ERROR: a step failed (exit {code}). The saved package list above restores the previous state.", file=sys.stderr)
            return 1
    print("[plasbench] Done. Check: plasbench update-tools ; plasbench check")
    return 0


def add_parser(sub) -> None:
    p = sub.add_parser("update-tools", help="See installed tool versions and update tools, with or without a new PlasBench release (conda environments).")
    p.add_argument("profiles", nargs="*", metavar="PROFILE", help="Install profiles to update (see `plasbench install-tools list`), or all. None: only show what is installed.")
    p.add_argument("--latest", action="store_true", help="Take newer upstream versions of the profile's unpinned conda packages (results can differ). Default: follow this release's specification.")
    p.add_argument("--env", default="plasbench", help="Conda environment name (default: plasbench).")
    p.add_argument("--dry-run", action="store_true", help="Print the commands and change nothing.")
    p.add_argument("--yes", action="store_true", help="Run the commands. Without it they are only printed.")
    p.add_argument("--json", action="store_true", help="With no profile: print the installed versions as JSON.")
