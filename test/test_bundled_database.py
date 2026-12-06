#!/usr/bin/env python3
"""A tool's own database: found or reported missing, fetched only when it verifies; and the PlaScope index and installer-prompt fixes. No network."""
import gzip
import hashlib
import io
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))
import bundled_database as bd  # noqa: E402
import source_install  # noqa: E402
from plasbench import webui  # noqa: E402


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}: {label}" + ("" if ok else f"  {detail}"))
    assert ok, label


with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    env = t / "envs" / "plasbench-plasmidhunter"
    (env / "bin").mkdir(parents=True)
    real = env / "bin" / "plasmidhunter"
    real.write_text("#!/usr/bin/env python\n")
    (t / "main" / "bin").mkdir(parents=True)
    wrapper = t / "main" / "bin" / "plasmidhunter"
    wrapper.write_text(f'#!/bin/sh\nPATH="{real.parent.as_posix()}:$PATH"\nexec "{real.as_posix()}" "$@"\n')
    check("no package found: nothing is claimed", bd.missing("plasmidhunter", str(wrapper)) is None)
    package = env / "lib" / "python3.10" / "site-packages" / "PlasmidHunter"
    package.mkdir(parents=True)
    where = bd.missing("plasmidhunter", str(wrapper))
    check("the wrapper is followed to the tool's own environment and the missing file named", where and where.replace("\\", "/").endswith("PlasmidHunter/database/database.dmnd"), where)
    payload = gzip.compress(b"DIAMOND")
    good = hashlib.md5(payload).hexdigest()
    check("a download that does not match its checksum installs nothing",
          not bd.fetch("plasmidhunter", str(wrapper), opener=lambda *a, **k: io.BytesIO(payload), md5="0" * 32) and bd.missing("plasmidhunter", str(wrapper)) and not list(package.rglob("*.part")))
    check("a verified download is installed", bd.fetch("plasmidhunter", str(wrapper), opener=lambda *a, **k: io.BytesIO(payload), md5=good) and bd.missing("plasmidhunter", str(wrapper)) is None
          and (package / "database" / "database.dmnd").read_bytes() == b"DIAMOND")
    rf = t / "rf" / "bin" / "rfplasmid"
    rf.parent.mkdir(parents=True)
    rf.write_text("x")
    pkg = t / "rf" / "lib" / "python3.11" / "site-packages" / "RFPlasmid"
    pkg.mkdir(parents=True)
    calls = []

    def initialise(argv, **kwargs):
        calls.append(argv)
        (pkg / "plasmiddb_cge.dmnd").write_bytes(b"db")

    check("rfplasmid is asked to initialise, and the file decides", bd.fetch("rfplasmid", str(rf), run=initialise) and calls[0][1] == "--initialize")
    # CheckM's own reference data (found on a real run: RFPlasmid stopped with "Checkm is not working properly" because ~/.checkm was empty).
    import json  # noqa: E402
    import os  # noqa: E402
    import tarfile  # noqa: E402
    checkm = t / "rf" / "lib" / "python3.11" / "site-packages" / "checkm"
    checkm.mkdir(parents=True)
    (checkm / "DATA_CONFIG").write_text(json.dumps({"dataRoot": str(t / "nowhere"), "manifestType": "CheckM"}))
    check("a model that is there but CheckM's data is not: the marker file is named",
          (bd.missing("rfplasmid", str(rf)) or "").replace("\\", "/").endswith("nowhere/taxon_marker_sets.tsv"), bd.missing("rfplasmid", str(rf)))
    source = t / "src"
    (source / "hmms").mkdir(parents=True)
    (source / "taxon_marker_sets.tsv").write_text("x")
    archive = t / "checkm.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(source, arcname=".")
    payload = archive.read_bytes()
    os.environ["PLASBENCH_DB_DIR"] = str(t / "store")
    check("a CheckM download that does not match its checksum installs nothing",
          not bd.fetch_checkm(str(rf), opener=lambda *a, **k: io.BytesIO(payload), sha256="0" * 64) and not (t / "store" / "checkm" / "taxon_marker_sets.tsv").exists())
    check("a verified CheckM download is installed and CheckM is pointed at it",
          bd.fetch_checkm(str(rf), opener=lambda *a, **k: io.BytesIO(payload), sha256=hashlib.sha256(payload).hexdigest()) and bd.missing("rfplasmid", str(rf)) is None
          and json.loads((checkm / "DATA_CONFIG").read_text())["dataRoot"] == str(t / "store" / "checkm"))
    check("data already downloaded is reused: CheckM is only pointed at it",
          (checkm / "DATA_CONFIG").write_text(json.dumps({"dataRoot": str(t / "nowhere")})) > 0
          and bd.fetch_checkm(str(rf), opener=lambda *a, **k: (_ for _ in ()).throw(AssertionError("downloaded again")), sha256="0" * 64)
          and json.loads((checkm / "DATA_CONFIG").read_text())["dataRoot"] == str(t / "store" / "checkm"))
    (t / "store" / "checkm" / "taxon_marker_sets.tsv").unlink()                  # an empty store again for the next case
    evil = t / "evil.tar.gz"
    with tarfile.open(evil, "w:gz") as tar:
        entry = tarfile.TarInfo("../escaped.txt")
        entry.size = 1
        tar.addfile(entry, io.BytesIO(b"x"))
    (checkm / "DATA_CONFIG").write_text(json.dumps({"dataRoot": str(t / "nowhere")}))
    bad = evil.read_bytes()
    check("an archive entry that leaves the folder is refused", not bd.fetch_checkm(str(rf), opener=lambda *a, **k: io.BytesIO(bad), sha256=hashlib.sha256(bad).hexdigest()) and not (t / "store" / "escaped.txt").exists())
    del os.environ["PLASBENCH_DB_DIR"]
    check("another tool is not judged", bd.missing("platon", str(rf)) is None)
    index = t / "plascope" / "chromosome_plasmid_db"
    index.parent.mkdir()
    check("a Centrifuge database that is not there is not installed", not webui.Project.installed(index) if hasattr(webui, "Project") else True)
    installed = next(getattr(c, "installed") for c in vars(webui).values() if isinstance(c, type) and "installed" in vars(c))
    check("a database named by its index prefix is found", not installed(index))
    (index.parent / "chromosome_plasmid_db.1.cf").write_bytes(b"cf")
    check("... once its index files are there", installed(index))

seen = {}
real_run = source_install.subprocess.run
source_install.subprocess.run = lambda argv, **kw: seen.update(kw)
try:
    source_install.run(["true"], env={"MAMBA_ALWAYS_YES": "true"})
finally:
    source_install.subprocess.run = real_run
check("installer commands get no terminal to wait on", seen.get("stdin") == source_install.subprocess.DEVNULL and seen["env"]["MAMBA_ALWAYS_YES"] == "true", seen.keys())
text = (ROOT / "python" / "source_install.py").read_text(encoding="utf-8")
check("the conda step says yes for conda and mamba", '"CONDA_ALWAYS_YES": "true", "MAMBA_ALWAYS_YES": "true"' in text)
import os  # noqa: E402

os.environ["_CONDA_PYTHON_SYSCONFIGDATA_NAME"] = "_sysconfigdata_x86_64_conda_linux_gnu"
seen.clear()
source_install.subprocess.run = lambda argv, **kw: seen.update(kw)
try:
    source_install.run(["true"])
finally:
    source_install.subprocess.run = real_run
    del os.environ["_CONDA_PYTHON_SYSCONFIGDATA_NAME"]
check("an activated environment's Python build setting is not passed to another environment", "_CONDA_PYTHON_SYSCONFIGDATA_NAME" not in seen["env"])
for script in ("env/install_tools.sh", "scripts/lib.sh"):
    check(f"{script} drops it too", "unset _CONDA_PYTHON_SYSCONFIGDATA_NAME" in (ROOT / script).read_text(encoding="utf-8"))
print("BUNDLED DATABASE TESTS PASSED")
