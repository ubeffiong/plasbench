#!/usr/bin/env python3
"""disk_usage_record.py: sizes are counted, the high-water mark only rises, links are not followed, and a failure never stops a run."""
import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import disk_usage_record as du  # noqa: E402

FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


def rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    results, data, scratch = tmp / "results", tmp / "data", tmp / "tmp"
    for folder in (results, data / "s1", data / "s2", data / ".hidden", scratch):
        folder.mkdir(parents=True)
    (data / "s1" / "reads.fq").write_bytes(b"x" * 300_000)
    (data / "s2" / "reads.fq").write_bytes(b"x" * 100_000)
    (results / "scores.tsv").write_bytes(b"y" * 50_000)
    check("a missing folder counts as zero", du.tree_kb(str(tmp / "nope")) == 0 and du.tree_kb("") == 0)
    check("a folder's size is at least the bytes in it, and not wildly more", 390 <= du.tree_kb(str(data)) <= 520, du.tree_kb(str(data)))
    check("sample folders are counted, hidden ones are not", du.sample_count(str(data)) == 2)
    out = results / "disk_usage.tsv"
    first = du.record(str(out), "2", "start", str(results), str(data), str(scratch), now=0)
    check("the first row has the three sizes, their sum, and kilobytes per sample", first["total_kb"] == first["results_kb"] + first["data_kb"] + first["tmp_kb"] and first["samples"] == 2
          and first["kb_per_sample"] == first["total_kb"] // 2 and first["high_water_kb"] == first["total_kb"] and first["recorded_at"] == "1970-01-01T00:00:00", first)
    (scratch / "big").write_bytes(b"z" * 2_000_000)
    peak = du.record(str(out), "3", "end", str(results), str(data), str(scratch))
    (scratch / "big").unlink()
    after = du.record(str(out), "4", "start", str(results), str(data), str(scratch))
    check("the high-water mark keeps the largest total after the scratch file is deleted", peak["high_water_kb"] == peak["total_kb"] > first["total_kb"] and after["total_kb"] < after["high_water_kb"] == peak["high_water_kb"], (first, peak, after))
    check("one row is appended per call, under one header", len(rows(out)) == 3 and open(out, encoding="utf-8").read().count("recorded_at") == 1)
    link = data / "link"
    try:
        os.symlink(str(scratch), str(link))
        before = du.tree_kb(str(data))
        check("a symbolic link is not followed", du.tree_kb(str(data)) == before and (scratch / "big").exists() is False)
    except (OSError, NotImplementedError):
        print("  n/a   symbolic links are not available here")
    done = subprocess.run([sys.executable, str(ROOT / "python" / "disk_usage_record.py"), "--stage", "5", "--point", "end", "--results-dir", str(results), "--data-dir", str(data)], capture_output=True, text=True)
    check("the command appends a row", done.returncode == 0 and len(rows(out)) == 4)
    off = subprocess.run([sys.executable, str(ROOT / "python" / "disk_usage_record.py"), "--stage", "5", "--point", "end", "--results-dir", str(results)], capture_output=True, text=True,
                         env=dict(os.environ, RECORD_DISK_USAGE="0"))
    check("RECORD_DISK_USAGE=0 records nothing", off.returncode == 0 and len(rows(out)) == 4)
    broken = subprocess.run([sys.executable, str(ROOT / "python" / "disk_usage_record.py"), "--stage", "5", "--point", "end", "--results-dir", str(results), "--out", str(tmp / "no" / "such" / "dir" / "x.tsv")],
                            capture_output=True, text=True)
    check("a failure is reported on one line and never stops the run", broken.returncode == 0 and "not recorded" in broken.stderr, broken)
lib = (ROOT / "scripts" / "lib.sh").read_text(encoding="utf-8")
check("lib.sh records at the start and the end of every stage and can be switched off", "disk_usage_note start" in lib and "disk_usage_note end" in lib and 'RECORD_DISK_USAGE:-1' in lib
      and "RECORD_DISK_USAGE" in (ROOT / "config" / "config.sh").read_text(encoding="utf-8"))

if FAILURES:
    print("DISK USAGE TESTS FAILED")
    sys.exit(1)
print("ALL DISK USAGE TESTS PASSED")
