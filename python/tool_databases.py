#!/usr/bin/env python3
"""
tool_databases.py -- installing a tool sets up its database.

  python3 python/tool_databases.py after-install PROFILE [--dry-run]

Run by `plasbench install-tools PROFILE --yes` after the tool installed. For a built-in profile it runs the managed database downloads the profile needs
(each script skips a database that is already there); for a tool you added, it fetches `[database] url` into `[database] path`, verified against
`[database] sha256`. A download that would not fit on the disk is not started. PLASBENCH_SKIP_TOOL_DB=1 skips all of it. Standard library only.
"""
import argparse
import gzip
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from plasbench_common import sha256  # noqa: E402

# managed database -> (download script, arguments, GB needed while it is fetched and unpacked)
DATABASES = {
    "mobsuite": ("download_mobsuite_db.sh", ["--yes"], 4), "platon": ("download_platon_db.sh", [], 6), "genomad": ("download_genomad_db.sh", ["--yes"], 5),
    "plasme": ("download_plasme_db.sh", ["--yes"], 28), "plassembler": ("download_plassembler_db.sh", ["--yes"], 2), "plascope": ("download_plascope_db.sh", [], 4),
}
PROFILE_DATABASES = {
    "reconstruction": ("mobsuite", "platon"), "mobsuite": ("mobsuite",), "long-read": ("mobsuite",), "genomad": ("genomad",), "metagenomics": ("genomad",),
    "plasme": ("plasme",), "plassembler": ("plassembler",), "hybracter": ("plassembler",), "plascope": ("plascope",),
    "all": ("mobsuite", "platon", "genomad", "plassembler", "plascope"),
}


def database_root():
    return Path(os.environ.get("PLASBENCH_DB_DIR") or Path.home() / ".plasbench" / "databases")


def free_gb(path):
    probe = Path(path)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return shutil.disk_usage(probe).free / 1e9


def builtin(profile, run=subprocess.run, free=free_gb, log=print):
    """Fetch the profile's managed databases. Returns the names that could not be fetched."""
    failed = []
    for name in PROFILE_DATABASES.get(profile, ()):
        script, args, need = DATABASES[name]
        have = free(database_root())
        if have < need:
            log(f"[plasbench] NOT fetching the {name} database: it needs about {need} GB and {have:.0f} GB are free at {database_root()}. "
                f"Free space or set PLASBENCH_DB_DIR to a bigger drive, then: plasbench databases install {name}")
            failed.append(name)
            continue
        log(f"[plasbench] setting up the {name} database ...")
        done = run(["bash", str(ROOT / "env" / script)] + args, stdin=subprocess.DEVNULL, check=False)
        if done.returncode:
            log(f"[plasbench] ERROR: the {name} database was not set up (exit {done.returncode}). Retry: plasbench databases install {name}")
            failed.append(name)
    return failed


def user_tool(tool, fetch=None, log=print, free=free_gb):
    """True when the tool's database is in place (or it declares no download)."""
    import user_tool_source as source
    url, wanted = tool.get("database", "url"), tool.get("database", "sha256").lower()
    if not url:
        return True
    target = Path(os.path.abspath(os.path.expandvars(os.path.expanduser(tool.get("database", "path")))))
    if target.is_file() and target.stat().st_size or target.is_dir() and any(target.iterdir()):
        log(f"[plasbench] {tool.name}: its database is already at {target}")
        return True
    limit = source.max_bytes(tool.get("install", "max_download_mb"))
    if free(target.parent) < 2:
        log(f"[plasbench] NOT fetching the {tool.name} database: less than 2 GB are free at {target.parent}")
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    download = target.parent / (target.name + ".download")
    try:
        log(f"[plasbench] {tool.name}: fetching its database from {url} ...")
        (fetch or source.http_fetch)(url, download, limit)
        got = sha256(str(download))
        if got.lower() != wanted:
            log(f"[plasbench] ERROR: {tool.name}: the database's SHA-256 is {got}, the manifest says {wanted}. Nothing was installed.")
            return False
        name = url.split("?")[0].lower()
        if zipfile.is_zipfile(download) or (name.endswith((".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")) and tarfile.is_tarfile(download)):
            staging = target.parent / (target.name + ".unpacking")
            shutil.rmtree(staging, ignore_errors=True)
            source.safe_extract(download, staging, limit)
            if target.is_dir():
                target.rmdir()
            os.replace(staging, target)
        elif name.endswith(".gz") and not target.name.endswith(".gz"):
            with gzip.open(download, "rb") as packed, open(str(target) + ".tmp", "wb") as out:
                shutil.copyfileobj(packed, out)
            os.replace(str(target) + ".tmp", target)
        else:
            os.replace(download, target)
        log(f"[plasbench] {tool.name}: database verified and installed at {target}")
        return True
    except (OSError, source.SourceError) as exc:
        log(f"[plasbench] ERROR: {tool.name}: the database was not installed: {exc}")
        return False
    finally:
        if download.exists():
            download.unlink()


def hint(profile, tools=None, log=print):
    """After an install without --yes: say so when a tool you added still has a database to download."""
    if tools is None:
        import user_tools
        tools = user_tools.discover()
    tool = tools.get(profile)
    if tool is None or not tool.get("database", "url"):
        return
    target = Path(os.path.abspath(os.path.expandvars(os.path.expanduser(tool.get("database", "path")))))
    if not (target.is_file() and target.stat().st_size or target.is_dir() and any(target.iterdir())):
        log(f"[plasbench] {profile}: its database was NOT downloaded (it would go to {target}). Download it with: plasbench install-tools {profile} --yes")


def after_install(profile, dry_run=False, tools=None, run=subprocess.run, log=print, user_only=False):
    if os.environ.get("PLASBENCH_SKIP_TOOL_DB") == "1":
        log("[plasbench] PLASBENCH_SKIP_TOOL_DB=1: databases were not set up")
        return 0
    if tools is None:
        import user_tools
        tools = user_tools.discover()
    if profile in tools:
        if dry_run:
            log(f"[plasbench] would fetch the database of {profile}" if tools[profile].get("database", "url") else f"[plasbench] {profile} declares no database download")
            return 0
        return 0 if user_tool(tools[profile], log=log) else 1
    if user_only:
        return 0
    if dry_run:
        log(f"[plasbench] databases for {profile}: {', '.join(PROFILE_DATABASES.get(profile, ())) or 'none managed'}")
        return 0
    return 1 if builtin(profile, run=run, log=log) else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["after-install", "hint"])
    parser.add_argument("profile")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--user-only", action="store_true", help="only a tool you added (plasbench check --yes sets up the built-in databases itself)")
    args = parser.parse_args(argv)
    if args.command == "hint":
        hint(args.profile)
        return 0
    return after_install(args.profile, args.dry_run, user_only=args.user_only)


if __name__ == "__main__":
    sys.exit(main())
