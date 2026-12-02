#!/usr/bin/env python3
"""
copy_number_recall.py -- recall counted by plasmid copy number, beside the usual count of plasmids.

The ordinary recall counts every plasmid once. A cell holds many copies of a high-copy plasmid and one of a large low-copy plasmid, so a tool that recovers
only the low-copy ones can score well on the count and poorly on what is actually in the cell. This table weights each truth plasmid by its copy number:

  copy_number_recall   sum(copy number of the plasmids the tool recovered) / sum(copy number of all truth plasmids that have a known copy number)
  count_recall_same    the ordinary recall over the SAME plasmids, so the two numbers are comparable (the gap is the finding)
  known_share          plasmids with a known copy number, as a share of all truth plasmids scored for the tool

Copy number of a truth plasmid = its mean read depth divided by the length-weighted median depth of the chromosome replicons (python/copy_number.truth_pcn),
read from truth_long_read_depth.tsv, which exists only for isolates whose long reads were staged. Isolates without it take no part and are counted
(isolates_without_depth); a tool is never given a copy number from its own estimate. "Recovered" is the per-plasmid definition of score_plasmids.py (completeness at
or above PLASMID_RECOVERY_THRESHOLD), the same for every tool.

What it does not show: that depth equals copy number (it is a ratio of coverage, which sequencing bias bends), or anything about isolates without a depth table.
Where known_share is low the number rests on few plasmids and the row says so (note). Descriptive; changes no score and no rank. Baselines and demo stand-ins are
left out, as in tool_complementarity.py. Standard library only.

Usage:
  python python/copy_number_recall.py --results-dir results --data-dir data [--out-prefix results/benchmark]
"""

import argparse
import glob
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import copy_number  # noqa: E402
import run_inputs  # noqa: E402
import tool_complementarity as tc  # noqa: E402

MIN_KNOWN_SHARE = 0.5
FIELDS = ["analysis_track", "tool", "isolates", "isolates_without_depth", "plasmids_scored", "plasmids_with_copy_number", "known_share", "copy_number_recall",
          "count_recall_same", "difference", "note"]


def truth_copy_numbers(data_dir, samples):
    """{sample: {plasmid: copy number}} for the samples that have a per-replicon depth table."""
    found = {}
    for sample in samples:
        folder = os.path.join(data_dir, sample)
        got = copy_number.truth_pcn(os.path.join(folder, "truth.tsv"), os.path.join(folder, "truth_long_read_depth.tsv"))
        if got:
            found[sample] = got
    return found


def read_recovery(results_dir, tools):
    """{(track, tool): {(sample, plasmid): recovered 0/1}} from the per-plasmid files."""
    found = defaultdict(dict)
    for path in sorted(glob.glob(os.path.join(results_dir, "*", "*.per_plasmid.tsv"))):
        for row in run_inputs.read_table(path):
            tool, recovered = row.get("tool"), run_inputs.number(row.get("recovered"))
            if tool in tools and recovered is not None and row.get("sequence_id"):
                found[(row.get("analysis_track") or "short_read", tool)][(row.get("sample"), row["sequence_id"])] = int(recovered >= 1)
    return found


def rows_for(recovery, copies):
    rows = []
    for (track, tool), plasmids in sorted(recovery.items()):
        samples = {s for s, _ in plasmids}
        known = {key: v for key, v in plasmids.items() if key[1] in copies.get(key[0], {})}
        weight = sum(copies[s][p] for (s, p) in known)
        row = {key: "" for key in FIELDS}
        row |= {"analysis_track": track, "tool": tool, "isolates": len(samples), "isolates_without_depth": len(samples - set(copies)),
               "plasmids_scored": len(plasmids), "plasmids_with_copy_number": len(known)}
        if known and weight > 0:
            share = len(known) / len(plasmids)
            weighted = sum(copies[s][p] for (s, p), v in known.items() if v) / weight
            plain = sum(known.values()) / len(known)
            row.update({"known_share": f"{share:.4f}", "copy_number_recall": f"{weighted:.4f}", "count_recall_same": f"{plain:.4f}", "difference": f"{weighted - plain:.4f}",
                        "note": "" if share >= MIN_KNOWN_SHARE else f"copy number known for under {int(MIN_KNOWN_SHARE * 100)} percent of the plasmids: read with care"})
        else:
            row["note"] = "no plasmid of this tool has a known copy number (no truth depth table)"
        rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark")
    args = parser.parse_args(argv)
    recovery = read_recovery(args.results_dir, tc.real_tools())
    if not recovery:
        print("[copy_number_recall] no per-plasmid results of real tools; nothing written")
        return 0
    copies = truth_copy_numbers(args.data_dir, sorted({s for plasmids in recovery.values() for s, _ in plasmids}))
    rows = rows_for(recovery, copies)
    prefix = args.out_prefix or os.path.join(args.results_dir, "benchmark")
    run_inputs.write_table(prefix + ".copy_number_recall.tsv", FIELDS, rows)
    print(f"[copy_number_recall] {len(rows)} tool row(s); {len(copies)} isolate(s) with a truth depth table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
