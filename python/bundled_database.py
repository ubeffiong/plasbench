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
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request

PLASMIDHUNTER_URL = "https://zenodo.org/records/10431696/files/database.dmnd.gz?download=1"
PLASMIDHUNTER_MD5 = "75f27fefe742ce57278a004c58591044"      # of database.dmnd.gz, as published by the Zenodo record 10431696
# RFPlasmid runs CheckM, which needs its own reference data (288 MB, published in 2015, unchanged since). The checksum is of the file as downloaded on 6 December 2026.
CHECKM_URL = "https://data.ace.uq.edu.au/public/CheckM_databases/checkm_data_2015_01_16.tar.gz"
CHECKM_SHA256 = "971ec469348bd6c3d9eb96142f567f12443310fa06c1892643940f35f86ac92c"
CHECKM_MARKER_FILE = "taxon_marker_sets.tsv"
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


def checkm_config(executable):
    """CheckM's DATA_CONFIG file, in the environment RFPlasmid was installed in; None when CheckM is not found there."""
    prefix = os.path.dirname(os.path.dirname(os.path.abspath(real_executable(executable))))
    found = sorted(glob.glob(os.path.join(prefix, "lib", "python*", "site-packages", "checkm", "DATA_CONFIG")))
    return found[-1] if found else None


def checkm_root(executable):
    config = checkm_config(executable)
    if config is None:
        return None
    try:
        with open(config, encoding="utf-8") as handle:
            return json.load(handle).get("dataRoot") or None
    except (OSError, ValueError):
        return None


def missing(tool, executable):
    path = database_file(tool, executable)
    if path and not (os.path.isfile(path) and os.path.getsize(path) > 0):
        return path
    if tool == "rfplasmid":
        root = checkm_root(executable)
        marker = os.path.join(root, CHECKM_MARKER_FILE) if root else None
        if marker and not os.path.isfile(marker):
            return marker                # CheckM's reference data: RFPlasmid stops with "Checkm is not working properly" without it
    return None


def fetch_checkm(executable, opener=urllib.request.urlopen, sha256=CHECKM_SHA256):
    """Download CheckM's reference data into the PlasBench database folder, verify it, and point CheckM at it. True when it is there afterwards."""
    config = checkm_config(executable)
    if config is None:
        return True
    store = os.path.join(os.environ.get("PLASBENCH_DB_DIR") or os.path.join(os.path.expanduser("~"), ".plasbench", "databases"), "checkm")
    os.makedirs(store, exist_ok=True)
    if os.path.isfile(os.path.join(store, CHECKM_MARKER_FILE)):          # downloaded earlier (for another environment): only point CheckM at it
        with open(config, encoding="utf-8") as handle:
            settings = json.load(handle)
        settings["dataRoot"] = store
        with open(config, "w", encoding="utf-8") as handle:
            json.dump(settings, handle)
        return True
    archive = os.path.join(store, "checkm_data.tar.gz.part")
    digest = hashlib.sha256()
    with opener(urllib.request.Request(CHECKM_URL, headers={"User-Agent": "plasbench-install"}), timeout=120) as reply, open(archive, "wb") as out:
        for block in iter(lambda: reply.read(1 << 20), b""):
            digest.update(block)
            out.write(block)
    if digest.hexdigest() != sha256:
        os.remove(archive)
        print("ERROR: the CheckM data download does not match its checksum; nothing was installed", file=sys.stderr)
        return False
    unsafe = None
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            target = os.path.realpath(os.path.join(store, member.name))
            if not (target == os.path.realpath(store) or target.startswith(os.path.realpath(store) + os.sep)) or member.issym() or member.islnk():
                unsafe = member.name
                break
        if unsafe is None:
            tar.extractall(store)
    os.remove(archive)
    if unsafe is not None:
        print(f"ERROR: the CheckM data archive holds an unsafe entry ({unsafe}); nothing was installed", file=sys.stderr)
        return False
    with open(config, encoding="utf-8") as handle:
        settings = json.load(handle)
    settings["dataRoot"] = store
    with open(config, "w", encoding="utf-8") as handle:
        json.dump(settings, handle)
    return os.path.isfile(os.path.join(store, CHECKM_MARKER_FILE))


def fetch(tool, executable, run=subprocess.run, opener=urllib.request.urlopen, md5=PLASMIDHUNTER_MD5):
    """True when the database is there afterwards."""
    path = database_file(tool, executable)
    if path is None or missing(tool, executable) is None:
        return True
    if tool == "rfplasmid" and not missing(tool, executable) == path and checkm_root(executable):
        return fetch_checkm(executable) and missing(tool, executable) is None      # the model is there, only CheckM's data is not
    if tool == "rfplasmid":
        real = real_executable(executable)
        environment = {**os.environ, "PATH": os.path.dirname(real) + os.pathsep + os.environ.get("PATH", "")}     # its own blast, diamond, ... first
        run([real, "--initialize"], check=False, stdin=subprocess.DEVNULL, env=environment)      # exits 1 even when it worked: the file decides
        if database_file(tool, executable) and not os.path.isfile(database_file(tool, executable)):
            return False
        return fetch_checkm(executable) and missing(tool, executable) is None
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
