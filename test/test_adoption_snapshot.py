#!/usr/bin/env python3
"""python/adoption_snapshot.py: an unreadable figure stays empty (never 0), a repeated date replaces its row. No network."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import adoption_snapshot as snap  # noqa: E402


def gh(path):
    if "traffic" in path:
        raise RuntimeError("Resource not accessible")
    return [{"assets": [{"download_count": 2}, {"download_count": 3}]}] if "releases" in path else {"stargazers_count": 0, "forks_count": 1}


def get(url):
    return {"stats": {"views": 5, "downloads": 4}} if "zenodo.org" in url else {"data": {"attributes": {"citationCount": 0}}}


def check(label, good):
    print(f"  {'ok  ' if good else 'FAIL'}  {label}")
    assert good, label


values, raw, errors = snap.collect(gh=gh, get=get)
check("readable figures are collected", values["release_downloads"] == 5 and values["forks"] == 1 and values["stars"] == 0)
check("an unreadable figure is absent and its reason kept", "clones_14d" not in values and "clones" in errors)
with tempfile.TemporaryDirectory() as folder:
    snap.save(folder, "2026-01-02", values, raw, errors)
    snap.save(folder, "2026-01-01", values, raw, errors)
    snap.save(folder, "2026-01-02", values, raw, errors)
    lines = (Path(folder) / "summary.tsv").read_text(encoding="utf-8").splitlines()
    check("one row per date, in date order", [line.split("\t")[0] for line in lines[1:]] == ["2026-01-01", "2026-01-02"])
    row = dict(zip(lines[0].split("\t"), lines[1].split("\t")))
    check("empty, not 0, when not read", row["clones_14d"] == "" and row["stars"] == "0")
print("ADOPTION SNAPSHOT TESTS PASSED")
