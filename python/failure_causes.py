#!/usr/bin/env python3
"""Why did a tool fail on a truth plasmid? Named causes, each labelled as inferred.

`plasmid_diagnosis.py` says HOW a plasmid failed (missed, fragmented, duplicated, chimeric).
This adds a likely WHY, from evidence the run already holds, in a fixed order:

  length_filter_dropout   missed, and the plasmid is shorter than the tool's own minimum contig
                          length (--min-length tool=bp, repeatable, or --default-min-length)
  chimeric_join           a candidate joins it to another replicon (n_chimeric_touching > 0)
  fragmentation           covered by several candidates and none whole
  duplicate_calls         more than one candidate repeats the same part
  low_coverage_recovery   covered, but below --whole of the plasmid by any single candidate,
                          with no cause above
  no_cause_inferred       missed, and none of the above explains it

Every cause is `inferred`: it is what the run's own numbers are consistent with, not something
shown by experiment. A plasmid can carry several causes (comma list). Causes that need evidence
this script does not read (graph-tip truncation, database-bias false merge, read-depth dropout)
are not tagged, and an unexplained miss says so instead of guessing. Input: the merged
benchmark.candidate_multiplicity.tsv. Output: --out (one row per tool and plasmid with causes)
and --summary (counts per tool and cause). Descriptive; no score or rank changes.
Standard library only.
"""
import argparse
import csv
import sys
from collections import Counter, defaultdict

OUT_FIELDS = ("sample", "tool", "plasmid", "plasmid_length", "outcome", "causes", "evidence")
SUMMARY_FIELDS = ("tool", "cause", "plasmids", "share_of_tool_failures")


def num(value):
    from plasbench_common import number as shared
    return shared(value)


def causes_of(row, min_length, whole=0.9, missed=0.1):
    combined, best = num(row.get("combined_coverage")), num(row.get("best_candidate_coverage"))
    chim, frags, redundant = num(row.get("n_chimeric_touching")), num(row.get("n_fragments")), num(row.get("n_redundant"))
    length = num(row.get("plasmid_length"))
    if combined is None:
        return [], "coverage not recorded"
    out, why = [], []
    is_missed = combined < missed
    if is_missed and length is not None and min_length and length < min_length:
        out.append("length_filter_dropout")
        why.append(f"length {length:.0f} < tool minimum {min_length:.0f}")
    if chim and chim > 0:
        out.append("chimeric_join")
        why.append(f"{chim:.0f} chimeric candidate(s)")
    if (frags or 0) > 0 and not (best is not None and best >= whole):
        out.append("fragmentation")
        why.append(f"{frags:.0f} fragment(s), best single {best if best is not None else 'n/a'}")
    if (redundant or 0) > 0:
        out.append("duplicate_calls")
        why.append(f"{redundant:.0f} redundant candidate(s)")
    if not out and not is_missed and best is not None and best < whole:
        out.append("low_coverage_recovery")
        why.append(f"best single candidate {best:.2f} of the plasmid")
    if not out and is_missed:
        out.append("no_cause_inferred")
        why.append(f"combined coverage {combined:.2f}")
    return out, "; ".join(why)


def analyse(rows, min_lengths, default_min, whole=0.9, missed=0.1):
    detail, counts, failures = [], defaultdict(Counter), Counter()
    for row in rows:
        tool = row.get("tool", "")
        causes, evidence = causes_of(row, min_lengths.get(tool, default_min), whole, missed)
        if not causes:
            continue
        detail.append({"sample": row.get("sample", ""), "tool": tool, "plasmid": row.get("plasmid", ""), "plasmid_length": row.get("plasmid_length", ""),
                       "outcome": row.get("outcome", ""), "causes": ",".join(causes), "evidence": evidence + " (inferred)"})
        failures[tool] += 1
        for c in causes:
            counts[tool][c] += 1
    summary = [{"tool": t, "cause": c, "plasmids": n, "share_of_tool_failures": f"{n / failures[t]:.4f}"}
               for t in sorted(counts) for c, n in sorted(counts[t].items())]
    return detail, summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--multiplicity", required=True, help="benchmark.candidate_multiplicity.tsv")
    ap.add_argument("--min-length", action="append", default=[], help="tool=bp, the tool's own minimum contig length; repeatable")
    ap.add_argument("--default-min-length", type=float, default=0, help="minimum length for tools not listed (0 = none known)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--summary", required=True)
    args = ap.parse_args(argv)
    min_lengths = {}
    for item in args.min_length:
        tool, _, bp = item.partition("=")
        if not tool or num(bp) is None:
            print(f"--min-length expects tool=bp, got {item!r}", file=sys.stderr)
            return 2
        min_lengths[tool] = float(bp)
    with open(args.multiplicity, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    detail, summary = analyse(rows, min_lengths, args.default_min_length)
    for path, fields, data in ((args.out, OUT_FIELDS, detail), (args.summary, SUMMARY_FIELDS, summary)):
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    print(f"{len(detail)} failing plasmids tagged across {len({d['tool'] for d in detail})} tools")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
