#!/usr/bin/env python3
"""
disk_usage_record.py -- how much disk a run holds, recorded at the start and end of every stage (results/disk_usage.tsv).

Planning a large cohort needs one number the runs did not give: how much space the results, the downloaded data and the temporary files take, and how it grows.
scripts/lib.sh calls this at the start and end of each stage. Each call appends one row; `high_water_kb` is the largest total seen so far in the file, and
`kb_per_sample` divides the total by the number of sample folders in the data folder.

What it is: a measurement at stage boundaries, in allocated kilobytes (what the disk actually holds, not the apparent size), without following links. What it is not:
the peak WITHIN a stage; a stage can use more space between its two rows (assembly scratch space, for example) than either row shows, so the high-water mark is a lower bound.
RECORD_DISK_USAGE=0 turns it off (walking a very large tree takes time). It never fails a run: any error prints one line and exits 0.

Usage: python disk_usage_record.py --stage 5 --point end --results-dir R [--data-dir D] [--tmp-dir T]

Standard library only.
"""

import argparse
import csv
import os
import sys
import time

FIELDS = ["recorded_at", "stage", "point", "results_kb", "data_kb", "tmp_kb", "total_kb", "high_water_kb", "samples", "kb_per_sample", "free_kb"]


def tree_kb(path):
    """Allocated kilobytes under `path`, links not followed; 0 for a missing folder."""
    total = 0
    if not path or not os.path.isdir(path):
        return 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        else:
                            info = entry.stat(follow_symlinks=False)
                            total += getattr(info, "st_blocks", 0) * 512 if hasattr(info, "st_blocks") else info.st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return (total + 1023) // 1024


def sample_count(data_dir):
    try:
        return sum(1 for e in os.scandir(data_dir) if e.is_dir(follow_symlinks=False) and not e.name.startswith("."))
    except OSError:
        return 0


def record(path, stage, point, results_dir, data_dir="", tmp_dir="", now=None):
    """Append one row and return it. The high-water mark is the largest total of this file so far, this row included."""
    results, data, tmp = tree_kb(results_dir), tree_kb(data_dir), tree_kb(tmp_dir)
    total = results + data + tmp
    earlier = 0
    if os.path.isfile(path):
        with open(path, newline="", encoding="utf-8") as handle:
            earlier = max([int(r["total_kb"]) for r in csv.DictReader(handle, delimiter="\t") if (r.get("total_kb") or "").isdigit()] or [0])
    samples = sample_count(data_dir) if data_dir else 0
    try:
        stat = os.statvfs(results_dir)
        free = stat.f_bavail * stat.f_frsize // 1024
    except (AttributeError, OSError):
        free = ""
    row = {"recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)), "stage": stage, "point": point, "results_kb": results, "data_kb": data, "tmp_kb": tmp,
           "total_kb": total, "high_water_kb": max(total, earlier), "samples": samples, "kb_per_sample": (total // samples) if samples else "", "free_kb": free}
    new = not os.path.isfile(path)
    with open(path, "a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow(row)
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--point", choices=("start", "end"), required=True)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--tmp-dir", default="")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    if os.environ.get("RECORD_DISK_USAGE", "1") == "0":
        return 0
    try:
        record(args.out or os.path.join(args.results_dir, "disk_usage.tsv"), args.stage, args.point, args.results_dir, args.data_dir, args.tmp_dir)
    except Exception as exc:  # noqa: BLE001 - a disk figure must never stop a run
        print(f"[disk_usage_record] not recorded: {type(exc).__name__}: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
