#!/usr/bin/env python3
"""
bundled_database.py -- the databases some tools keep inside their own installation (RFPlasmid, PlasmidHunter).

  python3 python/bundled_database.py missing TOOL EXECUTABLE   print the database file that is not there (nothing when it is there or cannot be told)
  python3 python/bundled_database.py fetch   TOOL EXECUTABLE   get it (downloads; run by env/install_tools.sh), verified before it is used

Stage 4 asks `missing` before it starts the tool: a missing database is an infrastructure failure (rerun, never scored), not a score of zero for the tool, and
no download happens inside a benchmark run. Standard library only.
"""
import glob
import gzip
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.request

PLASMIDHUNTER_URL = "https://zenodo.org/records/10431696/files/database.dmnd.gz?download=1"
PLASMIDHUNTER_MD5 = "75f27fefe742ce57278a004c58591044"      # of database.dmnd.gz, as published by the Zenodo record 10431696
TOOLS = {"rfplasmid": ("RFPlasmid", "plasmiddb_cge.dmnd"), "plasmidhunter": ("PlasmidHunter", os.path.join("database", "database.dmnd"))}


def real_executable(path):
    """The program behind PlasBench's wrapper script (a tool with its own environment), else the path itself."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            head = handle.read(2000)
    except OSError:
        return path
    found = re.search(r'^exec "([^"]+)" "\$@"', head, re.M)
    return found.group(1) if found else path


def database_file(tool, executable):
    """Where the tool expects its database, or None when its package cannot be found (another layout: nothing is claimed)."""
    if tool not in TOOLS or not executable:
        return None
    package, relative = TOOLS[tool]
    prefix = os.path.dirname(os.path.dirname(os.path.abspath(real_executable(executable))))
    found = sorted(glob.glob(os.path.join(prefix, "lib", "python*", "site-packages", package)))
    return os.path.join(found[-1], relative) if found else None


def missing(tool, executable):
    path = database_file(tool, executable)
    return path if path and not (os.path.isfile(path) and os.path.getsize(path) > 0) else None


def fetch(tool, executable, run=subprocess.run, opener=urllib.request.urlopen, md5=PLASMIDHUNTER_MD5):
    """True when the database is there afterwards."""
    path = database_file(tool, executable)
    if path is None or missing(tool, executable) is None:
        return True
    if tool == "rfplasmid":
        run([real_executable(executable), "--initialize"], check=False, stdin=subprocess.DEVNULL)      # exits 1 even when it worked: the file decides
        return missing(tool, executable) is None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = path + ".gz.part"
    digest = hashlib.md5()
    with opener(urllib.request.Request(PLASMIDHUNTER_URL, headers={"User-Agent": "plasbench-install"}), timeout=120) as reply, open(part, "wb") as out:
        for block in iter(lambda: reply.read(1 << 20), b""):
            digest.update(block)
            out.write(block)
    if digest.hexdigest() != md5:
        os.remove(part)
        print(f"ERROR: the PlasmidHunter database download does not match its published checksum; nothing was installed", file=sys.stderr)
        return False
    with gzip.open(part, "rb") as source, open(path + ".tmp", "wb") as out:
        shutil.copyfileobj(source, out)
    os.replace(path + ".tmp", path)
    os.remove(part)
    return True


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 3 or args[0] not in ("missing", "fetch"):
        print("usage: bundled_database.py missing|fetch TOOL EXECUTABLE", file=sys.stderr)
        return 2
    action, tool, executable = args
    if action == "missing":
        print(missing(tool, executable) or "")
        return 0
    return 0 if fetch(tool, executable) else 1


if __name__ == "__main__":
    sys.exit(main())
