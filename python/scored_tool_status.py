#!/usr/bin/env python3
"""
scored_tool_status.py -- tool_status.tsv without the runs on reads-only isolates.

A reads-only isolate (no reference expected, no score) is reconstructed but says nothing about accuracy. Its failures, runtime and memory must not move a
tool's failure rate, recommendation or cost, so stage 6 hands every statistic of the scored cohort this view. The full table is left as it is.

  python3 python/scored_tool_status.py --tool-status tool_status.tsv --sample-sheet samples.tsv --scores scores.tsv --out .tool_status.scored.tsv

The rule is plasbench_common.reference_free_samples. Standard library only.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plasbench_common import read_tsv_rows, reference_free_samples  # noqa: E402


def write_view(tool_status, sample_sheet, scores, out):
    """Write the view and return the sorted reads-only sample_ids left out."""
    scored = {row.get("sample") for row in read_tsv_rows(scores, comments=False)} if os.path.isfile(scores) else set()
    excluded = reference_free_samples(read_tsv_rows(sample_sheet), scored)
    with open(tool_status, newline="", encoding="utf-8") as handle:
        lines = handle.read().splitlines(keepends=True)
    header = lines[0].rstrip("\r\n").split("\t") if lines else []
    column = header.index("sample") if "sample" in header else 0
    def sample_of(line):
        fields = line.rstrip("\r\n").split("\t")
        return fields[column] if column < len(fields) else ""

    kept = lines[:1] + [line for line in lines[1:] if sample_of(line) not in excluded]
    with open(out + ".tmp", "w", newline="", encoding="utf-8") as handle:
        handle.write("".join(kept))
    os.replace(out + ".tmp", out)
    return sorted(excluded)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("tool-status", "sample-sheet", "scores", "out"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args(argv)
    excluded = write_view(args.tool_status, args.sample_sheet, args.scores, args.out)
    if excluded:
        print(f"[reads-only] {len(excluded)} reads-only isolate(s) are left out of the accuracy, reliability and cost statistics")
    return 0


if __name__ == "__main__":
    sys.exit(main())
