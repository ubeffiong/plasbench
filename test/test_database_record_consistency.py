#!/usr/bin/env python3
"""The MOB-suite database the leakage screen dates must be the record the install route downloads."""

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
script = (ROOT / "env" / "download_mobsuite_db.sh").read_text(encoding="utf-8")
record = re.search(r"zenodo\.org/records/(\d+)/files/data\.tar\.gz", script).group(1)
failures = []
with open(ROOT / "config" / "tool_database_releases.tsv", newline="", encoding="utf-8") as handle:
    rows = [r for r in csv.DictReader(handle, delimiter="\t") if "MOB-suite database" in r["database"]]
for row in rows:
    ok = record in row["source_url"] and record in (row["database"] + row["source_url"])
    print(f"  {'PASS' if ok else 'FAIL'} {row['tool']} dates the record the download script uses ({record})")
    failures += [] if ok else [row["tool"]]
with open(ROOT / "config" / "download_checksums.tsv", newline="", encoding="utf-8") as handle:
    urls = [r["url"] for r in csv.DictReader(handle, delimiter="\t") if r["label"] == "MOB-suite database"]
ok = bool(rows) and len(urls) == 1 and f"/records/{record}/" in urls[0]
print(f"  {'PASS' if ok else 'FAIL'} the checksum register names the same record")
if failures or not ok:
    print("DATABASE RECORD CONSISTENCY TESTS FAILED")
    sys.exit(1)
print("ALL DATABASE RECORD CONSISTENCY TESTS PASSED")
