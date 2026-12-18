#!/usr/bin/env python3
"""A user tool cannot name, and so replace, PlasBench's own conda environment or a built-in tool's."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import user_tools  # noqa: E402

TEMPLATE = """[tool]
name = mytool
task = classification
analysis_track = short_read
[run]
mode = command
command = mytool {contigs}
requires = contigs
[output]
format = fasta
path = out.fasta
[install]
method = conda
packages = mytool
env_name = %s
"""
FAILED = []
with tempfile.TemporaryDirectory() as tmp:
    for env, refused in (("plasbench", True), ("base", True), ("plasbench-mob_recon", True), ("plasbench-mytool", False), ("plasbench-user-mytool", False)):
        folder = Path(tmp) / env / "mytool"
        folder.mkdir(parents=True)
        (folder / "plasbench-tool.ini").write_text(TEMPLATE % env, encoding="utf-8")
        manifest = user_tools.Manifest(user_tools.parse_text((folder / "plasbench-tool.ini").read_text(encoding="utf-8")))
        problems = []
        manifest._check_install(problems, [], [])
        got = any("env_name" in p for p in problems)
        print(("ok    " if got == refused else "FAIL  ") + f"env_name {env}: {'refused' if refused else 'allowed'}")
        if got != refused:
            FAILED.append(env)
if FAILED:
    sys.exit("FAILED: " + ", ".join(FAILED))
