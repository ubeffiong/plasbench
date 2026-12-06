#!/usr/bin/env python3
"""Installing a tool sets up its database: built-in profiles, user tools (verified), every refusal, and the stage-4 handling. No network."""
import gzip
import hashlib
import io
import os
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import tool_databases as td  # noqa: E402
import user_tools  # noqa: E402


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}: {label}" + ("" if ok else f"  {detail}"))
    assert ok, label


class Done:
    def __init__(self, code=0):
        self.returncode = code


quiet = lambda *a: None
calls = []
ran = lambda argv, **kw: calls.append(argv) or Done()
print("built-in profiles")
check("a profile runs its database scripts", td.builtin("reconstruction", run=ran, free=lambda p: 100, log=quiet) == [] and [Path(c[1]).name for c in calls] == ["download_mobsuite_db.sh", "download_platon_db.sh"], calls)
calls.clear()
check("too little disk: nothing is started", td.builtin("plasme", run=ran, free=lambda p: 5, log=quiet) == ["plasme"] and calls == [])
check("a failed download is reported", td.builtin("genomad", run=lambda a, **k: Done(1), free=lambda p: 100, log=quiet) == ["genomad"])
check("a profile without a database does nothing", td.builtin("quast", run=ran, free=lambda p: 100, log=quiet) == [] and calls == [])
for profile, names in td.PROFILE_DATABASES.items():
    assert all(n in td.DATABASES and (ROOT / "env" / td.DATABASES[n][0]).is_file() for n in names), profile
check("every mapped database has its script", True)
check("a profile only fetches a database its own packages can set up: gplas2 installs no MOB-suite", "gplas2" not in td.PROFILE_DATABASES)
os.environ["PLASBENCH_SKIP_TOOL_DB"] = "1"
check("PLASBENCH_SKIP_TOOL_DB=1 skips", td.after_install("genomad", tools={}, run=ran, log=quiet) == 0 and calls == [])
del os.environ["PLASBENCH_SKIP_TOOL_DB"]

print("user tools")
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)

    class Tool:
        def __init__(self, **database):
            self.name, self.database = "mytool", database

        def get(self, section, key, default=""):
            return self.database.get(key, default) if section == "database" else default

    def served(data):
        return lambda url, dest, limit: Path(dest).write_bytes(data)

    plain = b"DATABASE"
    tool = Tool(url="https://example.org/db.bin", sha256=hashlib.sha256(plain).hexdigest(), path=str(t / "one" / "db.bin"))
    said = []
    td.hint("mytool", tools={"mytool": tool}, log=said.append)
    check("an install without --yes says the database was not downloaded and how to get it", len(said) == 1 and "NOT downloaded" in said[0] and "install-tools mytool --yes" in said[0], said)
    (t / "one").mkdir()
    (t / "one" / "db.bin").write_bytes(plain)
    said.clear()
    td.hint("mytool", tools={"mytool": tool}, log=said.append)
    check("nothing is said once the database is there", said == [])
    (t / "one" / "db.bin").unlink()
    (t / "one").rmdir()
    td.hint("mytool", tools={"mytool": Tool()}, log=said.append)
    check("nothing is said for a tool without a download", said == [])
    check("a verified file is installed", td.user_tool(tool, fetch=served(plain), log=quiet, free=lambda p: 100) and (t / "one" / "db.bin").read_bytes() == plain)
    check("a database already there is not fetched again", td.user_tool(tool, fetch=lambda *a: (_ for _ in ()).throw(AssertionError()), log=quiet, free=lambda p: 100))
    bad = Tool(url="https://example.org/db.bin", sha256="0" * 64, path=str(t / "two" / "db.bin"))
    check("a checksum mismatch installs nothing", not td.user_tool(bad, fetch=served(plain), log=quiet, free=lambda p: 100) and not list((t / "two").iterdir()))
    packed = gzip.compress(plain)
    gz = Tool(url="https://example.org/db.dmnd.gz", sha256=hashlib.sha256(packed).hexdigest(), path=str(t / "three" / "db.dmnd"))
    check("a gzip file is unpacked", td.user_tool(gz, fetch=served(packed), log=quiet, free=lambda p: 100) and (t / "three" / "db.dmnd").read_bytes() == plain)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        info = tarfile.TarInfo("inside/a.idx")
        info.size = 3
        archive.addfile(info, io.BytesIO(b"abc"))
    data = buffer.getvalue()
    tar = Tool(url="https://example.org/db.tar.gz", sha256=hashlib.sha256(data).hexdigest(), path=str(t / "four" / "db"))
    check("an archive is unpacked into the folder", td.user_tool(tar, fetch=served(data), log=quiet, free=lambda p: 100) and any((t / "four" / "db").rglob("a.idx")))

    def broken(url, dest, limit):
        raise OSError("connection lost")

    lost = Tool(url="https://example.org/x", sha256="0" * 64, path=str(t / "five" / "x"))
    check("an interrupted download leaves nothing", not td.user_tool(lost, fetch=broken, log=quiet, free=lambda p: 100) and not (t / "five" / "x").exists())
    check("no disk space: not started", not td.user_tool(lost, fetch=served(plain), log=quiet, free=lambda p: 1))
    check("no declared download is fine", td.user_tool(Tool(path="x"), log=quiet))

    print("manifest and run")
    folder = t / "tools" / "demo"
    folder.mkdir(parents=True)
    manifest = folder / user_tools.MANIFEST

    def write(database, command="demo {contigs} {db} {outdir}"):
        manifest.write_text("[tool]\nname = demo\ntask = classification\nanalysis_track = short_read\n[install]\nmethod = none\n[database]\nuses_reference_database = yes\n" + database
                            + f"\n[run]\nmode = command\nrequires = contigs\ncommand = {command}\n[output]\nformat = plasmid_fasta\npath = out.fasta\n", encoding="utf-8")
        return user_tools.UserTool(manifest)

    try:
        write("url = http://example.org/db" + chr(10) + "path = " + str(t / "db"))
        message = ""
    except user_tools.ManifestError as exc:
        message = str(exc)
    check("a download must be https and carry a checksum", "url" in message and "sha256" in message, message)
    good = write("url = https://example.org/db\nsha256 = " + "a" * 64 + "\npath = " + str(t / "db"))
    check("a correct declaration loads", good.get("database", "sha256") == "a" * 64)
    spec = good.run_spec("s1", {k: "x" for k in user_tools.INPUT_PLACEHOLDERS[:-1]}, str(t / "out"), 2)
    check("a missing database is named for stage 4", spec["db_missing"].endswith("db"), spec["db_missing"])
    (t / "db").write_bytes(b"x")
    check("an installed database is not", good.run_spec("s1", {k: "x" for k in user_tools.INPUT_PLACEHOLDERS[:-1]}, str(t / "out"), 2)["db_missing"] == "")
script = (ROOT / "scripts" / "04_run_tools.sh").read_text(encoding="utf-8")
check("stage 4 records it as an infrastructure failure without starting the tool", 'SPEC[db_missing]' in script and 'db_preflight_fail "$SAMPLE" "${pair%%=*}"' in script)
check("install-tools calls it", "tool_databases.py" in (ROOT / "plasbench" / "cli.py").read_text(encoding="utf-8"))
print("TOOL DATABASE TESTS PASSED")
