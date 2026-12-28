#!/usr/bin/env python3
"""Does a rebuilt set of result tables match the published ones?

An independent team rebuilds a benchmark from the frozen package. This compares the tables it produced with the reference tables and
names every difference, so "it reproduced" is a checked statement rather than a feeling. For each file that matches --pattern (default
scores.tsv, tool_status.tsv and benchmark.*.tsv) in either folder it reports

  identical          the bytes are the same
  equal_within_tolerance  the same cells, numbers within --tolerance (default 1e-9), after dropping --ignore-columns
  differs            at least one cell differs: the first differing row and column are named
  only_in_reference / only_in_rebuilt   the file is missing from one side

Columns that legitimately change between machines (run time, memory, timestamps) are named with --ignore-columns (default:
runtime_s, peak_memory_mb, cpu_seconds, wall_seconds, created_utc, finished_utc). Rows are matched by position; a different row
count is a difference. The exit code is 0 only when every file is identical or equal within tolerance, so it can gate a release.
Standard library only. It changes nothing in either folder.
"""
import argparse
import csv
import fnmatch
import os
import sys

DEFAULT_PATTERNS = ("scores.tsv", "tool_status.tsv", "benchmark.*.tsv")
DEFAULT_IGNORE = ("runtime_s", "peak_memory_mb", "cpu_seconds", "wall_seconds", "created_utc", "finished_utc")
STATUSES = ("identical", "equal_within_tolerance", "differs", "only_in_reference", "only_in_rebuilt")


def files(folder, patterns):
    found = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if os.path.isfile(path) and any(fnmatch.fnmatch(name, p) for p in patterns):
            found[name] = path
    return found


def same_number(a, b, tolerance):
    try:
        x, y = float(a), float(b)
    except (TypeError, ValueError):
        return a == b
    return abs(x - y) <= tolerance * max(1.0, abs(x), abs(y)) or (x != x and y != y)


def compare_tables(ref_path, new_path, ignore, tolerance):
    with open(ref_path, newline="", encoding="utf-8") as f:
        ref = list(csv.reader(f, delimiter="\t"))
    with open(new_path, newline="", encoding="utf-8") as f:
        new = list(csv.reader(f, delimiter="\t"))
    if not ref or not new:
        return ("differs", "one table is empty") if ref != new else ("equal_within_tolerance", "")
    if ref[0] != new[0]:
        return "differs", f"header differs: {ref[0]} against {new[0]}"
    header = ref[0]
    keep = [i for i, c in enumerate(header) if c not in ignore]
    if len(ref) != len(new):
        return "differs", f"{len(ref) - 1} rows in the reference, {len(new) - 1} rebuilt"
    for r, (a, b) in enumerate(zip(ref[1:], new[1:]), start=2):
        if len(a) != len(b):
            return "differs", f"row {r}: {len(a)} cells against {len(b)}"
        for i in keep:
            if i < len(a) and not same_number(a[i], b[i], tolerance):
                return "differs", f"row {r}, column {header[i]}: {a[i]!r} against {b[i]!r}"
    return "equal_within_tolerance", ""


def check(reference, rebuilt, patterns, ignore, tolerance):
    ref, new = files(reference, patterns), files(rebuilt, patterns)
    rows = []
    for name in sorted(set(ref) | set(new)):
        if name not in new:
            rows.append((name, "only_in_reference", ""))
        elif name not in ref:
            rows.append((name, "only_in_rebuilt", ""))
        else:
            a, b = open(ref[name], "rb").read(), open(new[name], "rb").read()
            if a == b:
                rows.append((name, "identical", ""))
            else:
                status, detail = compare_tables(ref[name], new[name], ignore, tolerance)
                rows.append((name, status, detail))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reference", required=True, help="folder of the published tables")
    ap.add_argument("--rebuilt", required=True, help="folder of the rebuilt tables")
    ap.add_argument("--pattern", action="append", default=None, help="file name pattern; repeatable")
    ap.add_argument("--ignore-columns", default=",".join(DEFAULT_IGNORE))
    ap.add_argument("--tolerance", type=float, default=1e-9)
    ap.add_argument("--out", help="write the result table here")
    args = ap.parse_args(argv)
    for folder in (args.reference, args.rebuilt):
        if not os.path.isdir(folder):
            print(f"not a folder: {folder}", file=sys.stderr)
            return 2
    rows = check(args.reference, args.rebuilt, args.pattern or DEFAULT_PATTERNS, set(filter(None, args.ignore_columns.split(","))), args.tolerance)
    if not rows:
        print("no files matched in either folder", file=sys.stderr)
        return 2
    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
            writer.writerow(("file", "status", "detail"))
            writer.writerows(rows)
    for name, status, detail in rows:
        print(f"{status:<24}{name}" + (f"  ({detail})" if detail else ""))
    bad = [r for r in rows if r[1] not in ("identical", "equal_within_tolerance")]
    print("REPRODUCED" if not bad else f"NOT REPRODUCED: {len(bad)} of {len(rows)} files differ or are missing")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
