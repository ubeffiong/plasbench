#!/usr/bin/env python3
"""
plasmid_diagnosis.py -- one error profile per tool, comparable across binners and tools that write sequences.

Binners have per-plasmid outcomes (perfect, fragmented, merged, partial, missed) and a dissimilarity; reassemblers and classifiers have neither (their output is
sequence, not bins), but candidate_multiplicity.py accounts for every predicted record for EVERY tool. This reads that merged table (benchmark.candidate_multiplicity.tsv,
one row per truth plasmid and tool) and states, for each tool, the share of its truth plasmids that were

  whole        one candidate covers at least --whole of the plasmid and nothing is chimeric
  fragmented   the plasmid is covered by several candidates (fragments)
  duplicated   more than one candidate repeats the same part of it
  chimeric     a candidate joins it to chromosome or another plasmid (the sequence-level counterpart of a merged bin)
  missed       almost nothing of it is covered by any candidate (combined coverage below --missed)

A plasmid can be fragmented, duplicated and chimeric at once, so the shares are not a partition and do not sum to one; `whole_only` is the share that is whole and
nothing else. Counts are given beside every share. Everything is descriptive: it never changes a score or a rank, and no scorer, ranking or recommender reads it.

  plasmid_diagnosis.py --multiplicity results/benchmark.candidate_multiplicity.tsv --scores results/scores.tsv --out-prefix results/benchmark
"""
import argparse
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import number, read_tsv_rows, simulated_to_exclude  # noqa: E402

FIELDS = ["analysis_track", "tool", "plasmids", "isolates", "whole", "fragmented", "duplicated", "chimeric", "missed", "whole_only",
          "share_whole", "share_fragmented", "share_duplicated", "share_chimeric", "share_missed", "share_whole_only", "mean_candidates_per_recovered_plasmid"]


def flags(row, whole, missed):
    """The five yes/no diagnoses of one truth plasmid, or None when its coverage is not a number."""
    best, combined = number(row.get("best_candidate_coverage")), number(row.get("combined_coverage"))
    if combined is None or number(row.get("n_chimeric_touching")) is None:
        return None     # a blank count of chimeric candidates is "not known", never "none": the plasmid is skipped, not called whole
    is_missed = combined < missed
    chimeric = number(row.get("n_chimeric_touching")) > 0
    fragmented = (number(row.get("n_fragments")) or 0) > 0 or row.get("outcome") in ("fragmented", "fragmented_and_duplicated")
    duplicated = (number(row.get("n_redundant")) or 0) > 0 or row.get("outcome") in ("duplicated", "fragmented_and_duplicated")
    is_whole = (not is_missed) and best is not None and best >= whole and not chimeric
    return {"whole": is_whole, "fragmented": fragmented and not is_missed, "duplicated": duplicated and not is_missed, "chimeric": chimeric and not is_missed,
            "missed": is_missed, "whole_only": is_whole and not fragmented and not duplicated}


def build(multiplicity, scores, whole=0.95, missed=0.05, leave_out=()):
    track = {}
    for r in scores:
        track[(r.get("sample"), r.get("tool"))] = r.get("analysis_track") or "short_read"
    groups = defaultdict(lambda: {"n": 0, "samples": set(), "whole": 0, "fragmented": 0, "duplicated": 0, "chimeric": 0, "missed": 0, "whole_only": 0, "cand": 0, "rec": 0})
    for r in multiplicity:
        f = flags(r, whole, missed)
        if f is None or r.get("sample") in leave_out:
            continue
        g = groups[(track.get((r.get("sample"), r.get("tool")), "short_read"), r.get("tool"))]
        g["n"] += 1
        g["samples"].add(r.get("sample"))
        for k in ("whole", "fragmented", "duplicated", "chimeric", "missed", "whole_only"):
            g[k] += 1 if f[k] else 0
        if not f["missed"]:
            g["rec"] += 1
            g["cand"] += number(r.get("n_candidates")) or 0
    rows = []
    for (tr, tool), g in sorted(groups.items()):
        n = g["n"]
        row = {"analysis_track": tr, "tool": tool, "plasmids": n, "isolates": len(g["samples"])}
        for k in ("whole", "fragmented", "duplicated", "chimeric", "missed", "whole_only"):
            row[k] = g[k]
            row["share_" + k] = f"{g[k] / n:.4f}"
        if g["rec"]:
            row["mean_candidates_per_recovered_plasmid"] = f"{g['cand'] / g['rec']:.3f}"
        rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--multiplicity", required=True)
    parser.add_argument("--scores", default="")
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--whole", type=float, default=0.95)
    parser.add_argument("--missed", type=float, default=0.05)
    parser.add_argument("--sample-sheet", default="", help="isolates with simulated reads are left out when the sheet also holds real ones")
    args = parser.parse_args(argv)
    sheet = read_tsv_rows(args.sample_sheet, missing=list) if args.sample_sheet else []
    rows = build(read_tsv_rows(args.multiplicity, comments=False, missing=list), read_tsv_rows(args.scores, comments=False, missing=list) if args.scores else [], args.whole, args.missed,
                 leave_out=simulated_to_exclude(sheet))
    write_tsv(args.out_prefix + ".plasmid_diagnosis.tsv", FIELDS, rows)
    print(f"[plasmid_diagnosis] {len(rows)} tool(s) -> {args.out_prefix}.plasmid_diagnosis.tsv (descriptive; read by no scorer, ranking or recommender)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
