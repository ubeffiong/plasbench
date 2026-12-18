#!/usr/bin/env python3
"""A relative path typed on the command line means the folder the person is in, not the PlasBench folder the scripts run in."""
import os
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from plasbench import cli  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp).resolve()
    root, here = tmp / "root", tmp / "mine"
    (root / "config").mkdir(parents=True)
    here.mkdir()
    (root / "config" / "accessions.tsv").write_text("x\n")
    (here / "sheet.tsv").write_text("x\n")
    old = os.getcwd()
    os.chdir(here)
    try:
        def anchored(value, typed=True):
            args = Namespace(value=Path(value), many=[Path(value)], text=value, project_root=None)
            cli.anchor_user_paths(args, ["x", "--value=" + value] if typed else ["x"], root)
            assert args.many[0] == args.value and args.text == value, args
            return args.value
        assert anchored("sheet.tsv") == here / "sheet.tsv"
        assert anchored("new_results") == here / "new_results", "a new output goes where the person is"
        assert anchored("config/accessions.tsv") == Path("config/accessions.tsv"), "a file only the PlasBench folder has still works"
        assert anchored("sheet.tsv", typed=False) == Path("sheet.tsv"), "defaults stay relative to the PlasBench folder"
        os.chdir(root)
        assert anchored("new_results") == Path("new_results")
    finally:
        os.chdir(old)
print("PASS: typed relative paths resolve against the caller's folder")
