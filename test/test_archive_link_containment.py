#!/usr/bin/env python3
"""Extracting a tool's source archive never writes outside its folder, whatever order its links arrive in. Needs symlinks (POSIX); skips where they cannot be made."""
import io
import os
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import user_tool_source as uts  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


def make(path, members):
    with tarfile.open(path, "w") as tar:
        for name, kind, value in members:
            info = tarfile.TarInfo(name)
            if kind == "link":
                info.type, info.linkname = tarfile.SYMTYPE, value
                tar.addfile(info)
            else:
                data = value.encode()
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    try:
        os.symlink("x", base / "probe")
    except OSError:
        print("SKIP: symlinks cannot be made here")
        sys.exit(0)
    root = base / "a" / "b" / "c"
    root.mkdir(parents=True)
    victim = base / "a" / "victim.txt"
    victim.write_text("original")
    archive = base / "crafted.tar"
    make(archive, [("payload", "file", "replaced"), ("up", "link", "p/q/r/../../.."), ("p", "link", "."), ("q", "link", "."), ("r", "link", "."),
                   ("up/victim.txt", "link", "b/c/src/payload")])
    try:
        uts.safe_extract(archive, root / "src", 10 ** 7)
        refused = False
    except uts.SourceError:
        refused = True
    check("the crafted archive is refused", refused)
    check("the file outside the folder is untouched", victim.read_text() == "original" and not victim.is_symlink(), victim.read_text())
    good = base / "good.tar"
    make(good, [("pkg/bin/run", "file", "#!/bin/sh\n"), ("pkg/run", "link", "bin/run"), ("pkg/lib", "link", "bin")])
    uts.safe_extract(good, base / "good", 10 ** 7)
    check("links that stay inside still work", (base / "good" / "run").read_text().startswith("#!") and (base / "good" / "lib" / "run").is_file())
if FAILED:
    sys.exit("FAILED: " + ", ".join(FAILED))
