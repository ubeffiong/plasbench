#!/usr/bin/env python3
"""
leaderboard_split.py -- the leaderboard in pieces a person can read: one short core table, and detail tables written by column name.

benchmark.leaderboard.tsv has more than 120 columns. It stays as it is (outside readers and archives use it, and config/table_contracts.tsv keeps its columns), but nobody
reads 120 columns. This writes, next to it, from the same rows:

  <prefix>.leaderboard.core.tsv                 the columns a reader opens first: the rank, the endpoint with its interval, the counts and failures, the strict value
  <prefix>.leaderboard.detail.<group>.tsv       for every other group of config/leaderboard_groups.tsv, the key columns (rank, analysis_track, task, tool) and that group's columns

With --table scores the same is done for scores.tsv (132 columns: one row per isolate and tool): <prefix>.scores.core.tsv and <prefix>.scores.detail.<group>.tsv from config/scores_groups.tsv.

Every column of the table is in exactly one of them; a column that no group lists goes to `other` and is never dropped. The pieces carry no information the leaderboard does not;
test/test_leaderboard_split.py rebuilds the leaderboard from them and compares. Standard library only.
"""

import argparse
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GROUPS_FILE = os.path.join(HERE, "..", "config", "leaderboard_groups.tsv")
KEY = ("rank", "analysis_track", "task", "tool")
# The tables this splits: name -> (groups file, key columns repeated in every detail table, the stem of the output files after the prefix)
TABLES = {"leaderboard": (GROUPS_FILE, KEY, "leaderboard"),
          "scores": (os.path.join(HERE, "..", "config", "scores_groups.tsv"), ("sample", "tool", "analysis_track"), "scores")}


def load_groups(path=GROUPS_FILE):
    """{column: group} from config/leaderboard_groups.tsv."""
    with open(path, newline="", encoding="utf-8") as handle:
        lines = (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
        return {r["column"]: r["group"] for r in csv.DictReader(lines, delimiter="\t")}


def split(header, groups=None):
    """{group: [columns]} for a leaderboard header, in header order; `core` first. A key column is not repeated in a detail group's own list."""
    groups = load_groups() if groups is None else groups
    found = {}
    for column in header:
        found.setdefault(groups.get(column, "other"), []).append(column)
    return dict(sorted(found.items(), key=lambda item: (item[0] != "core", item[0])))


def write(leaderboard_path, prefix, groups=None, table="leaderboard"):
    """Write the core and detail tables of `table` (leaderboard or scores) beside `leaderboard_path`; returns {group: path}. An absent or empty table writes nothing."""
    groups_file, key, stem = TABLES[table]
    if groups is None:
        groups = load_groups(groups_file)
    if not os.path.isfile(leaderboard_path) or os.path.getsize(leaderboard_path) == 0:
        return {}
    with open(leaderboard_path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        header, rows = list(reader.fieldnames or []), list(reader)
    written = {}
    for group, columns in split(header, groups).items():
        keys = [k for k in key if k in header]
        fields = columns if group == "core" else keys + [c for c in columns if c not in keys]
        path = f"{prefix}.{stem}.core.tsv" if group == "core" else f"{prefix}.{stem}.detail.{group}.tsv"
        temporary = path + ".tmp"
        with open(temporary, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
        written[group] = path
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--leaderboard", required=True, help="the table to split (the leaderboard, or scores.tsv with --table scores)")
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--table", choices=sorted(TABLES), default="leaderboard")
    args = parser.parse_args(argv)
    written = write(args.leaderboard, args.out_prefix, table=args.table)
    print(f"[leaderboard_split] {len(written)} table(s): {', '.join(written) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
