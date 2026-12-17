#!/usr/bin/env python3
"""A reproducible sample of mobile element outcomes, re-judged from the raw alignments, to see whether the scoring does what it says.

  python python/mge_handcheck.py --results-dir results --out results/benchmark.mge_handcheck.tsv [--seed 12345]

It reads benchmark.mge_recovery.tsv (what the pipeline said about each reference insertion sequence copy, for each tool) and, for a
fixed-seed sample spread over the outcome classes and over the tools, decides again from the tool's own alignments to the reference
(<results>/<sample>/<tool>.pred_vs_ref.paf and .pred_vs_ref.all.paf) WITHOUT using the pipeline's chaining, filters or placement code.

The classes, in the words of the hand-check plan:
  kept_whole   one record covers the copy by at least 95 %        (joined, one_side_joined, unjoined)
  broken       the copy is partly covered, or by several records  (truncated)
  lost         no record covers more than 5 % of it               (missed)
  unplaceable  the record that covers it has no sequence beyond the copy to place it by and also aligns somewhere else on the reference (a repeated
               copy: which copy it is cannot be told), or nothing in the
               prediction's own alignments holds it but another alignment of one record covers it by 95 % or more
Plasmid copies only. Copies with no outcome (a tool that was not run) are not sampled. The sample is ~10 kept whole, ~10 broken, ~5 lost
and ~5 unplaceable, taken round-robin over the tools so that no tool dominates.

The table has the columns `agree` (the script's verdict) and `note`, and a blank `person_agree` for a person to fill in after opening the
alignment. It is a diagnostic: it changes no score and no ranking. Standard library only.
"""

import argparse
import random
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

FULL, LOST_BELOW, ANCHOR_BP = 0.95, 0.05, 200      # a record that runs 200 bp (config/is_retention.tsv flank_bp) or more past the copy is placed by that sequence, not by the copy
TARGETS = (("kept_whole", 10), ("broken", 10), ("lost", 5), ("unplaceable", 5))
PIPELINE_CLASS = {"joined": "kept_whole", "one_side_joined": "kept_whole", "unjoined": "kept_whole", "truncated": "broken",
                  "missed": "lost", "unplaceable": "unplaceable"}
FIELDS = ("sample", "tool", "feature_id", "sequence_id", "start", "end", "family", "pipeline_outcome", "pipeline_class", "independent_class",
          "best_record", "best_record_coverage", "all_records_coverage", "agree", "note", "person_agree")


def read_paf(path):
    """[(query, query start, query end, target, target start, target end)] of a PAF file that may not exist."""
    out = []
    if not Path(path).is_file():
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        cols = line.split("\t")
        if len(cols) > 8:
            out.append((cols[0], min(int(cols[2]), int(cols[3])), max(int(cols[2]), int(cols[3])), cols[5], min(int(cols[7]), int(cols[8])), max(int(cols[7]), int(cols[8]))))
    return out


def covered(intervals, start, end):
    """Share of [start, end) covered by the union of the intervals."""
    clipped = sorted((max(a, start), min(b, end)) for a, b in intervals if b > start and a < end)
    total, last = 0, start
    for a, b in clipped:
        a = max(a, last)
        if b > a:
            total += b - a
            last = b
    return total / (end - start)


def repeated(record, here, alignments, start, end):
    """Whether `record` has nothing but the copy to place it by and the part over the copy also aligns to another place on the reference."""
    if any(ts <= start - ANCHOR_BP or te >= end + ANCHOR_BP for name, qs, qe, tn, ts, te in here if name == record):
        return False
    used = [(qs, qe) for name, qs, qe, tn, ts, te in here if name == record]
    for name, qs, qe, tn, ts, te in alignments:
        if name != record or (name, qs, qe, tn, ts, te) in here:
            continue
        if any(min(qe, b) - max(qs, a) > 0.5 * (b - a) for a, b in used):
            return True
    return False


def judge(sequence, primary, everything, start, end):
    """(class, best record, its coverage, coverage by all records together)."""
    here = [x for x in primary if x[3] == sequence and x[5] > start and x[4] < end]
    by_record = defaultdict(list)
    for name, qs, qe, tn, ts, te in here:
        by_record[name].append((ts, te))
    shares = {name: covered(iv, start, end) for name, iv in by_record.items()}
    best = max(shares, key=shares.get) if shares else ""
    best_share = shares.get(best, 0.0)
    together = covered([(ts, te) for _, _, _, _, ts, te in here], start, end)
    every = primary + everything
    if best_share >= FULL:
        if repeated(best, [x for x in here if x[0] == best], every, start, end):
            return "unplaceable", best, best_share, together
        return "kept_whole", best, best_share, together
    # A record whose bases are already placed by the prediction's own alignments cannot be credited a second time.
    used = defaultdict(list)
    for name, qs, qe, tn, ts, te in primary:
        used[name].append((qs, qe))
    other = defaultdict(list)
    for name, qs, qe, tn, ts, te in everything:
        if tn == sequence and not any(min(qe, b) - max(qs, a) > 0.5 * (qe - qs) for a, b in used[name]):
            other[name].append((ts, te))
    if any(covered(iv, start, end) >= FULL for iv in other.values()):
        return "unplaceable", best, best_share, together
    return ("lost" if together < LOST_BELOW else "broken"), best, best_share, together


def sample_rows(rows, seed):
    """Fixed-seed sample over classes, round-robin over tools."""
    rng = random.Random(seed)
    chosen = []
    for cls, want in TARGETS:
        pool = defaultdict(list)
        for row in sorted(rows, key=lambda r: (r["tool"], r["feature_id"])):
            if PIPELINE_CLASS.get(row["outcome"]) == cls:
                pool[row["tool"]].append(row)
        for items in pool.values():
            rng.shuffle(items)
        tools = sorted(pool)
        rng.shuffle(tools)
        picked = []
        while len(picked) < want and any(pool.values()):
            for tool in tools:
                if pool[tool] and len(picked) < want:
                    picked.append(pool[tool].pop())
        chosen += picked
    return chosen


def check(results_dir, seed=12345):
    rows = [r for r in read_tsv_rows(str(Path(results_dir) / "benchmark.mge_recovery.tsv"), missing=list)
            if r.get("molecule") == "PLASMID" and r.get("outcome") in PIPELINE_CLASS]
    out = []
    for row in sample_rows(rows, seed):
        folder = Path(results_dir) / row["sample"]
        start, end = int(row["start"]), int(row["end"])
        primary = read_paf(folder / ("%s.pred_vs_ref.paf" % row["tool"]))
        everything = read_paf(folder / ("%s.pred_vs_ref.all.paf" % row["tool"]))
        mine, best, share, together = judge(row["sequence_id"], primary, everything, max(start, 0), end)
        theirs = PIPELINE_CLASS[row["outcome"]]
        note = ""
        if mine != theirs:
            note = "the alignments say %s (best record %s covers %.0f %%, all together %.0f %%); the table says %s" % (
                mine.replace("_", " "), best or "none", 100 * share, 100 * together, row["outcome"])
        elif theirs == "broken" and share < FULL <= together:
            note = "covered by several records together, by none alone"
        out.append({"sample": row["sample"], "tool": row["tool"], "feature_id": row["feature_id"], "sequence_id": row["sequence_id"],
                    "start": start, "end": end, "family": row.get("family", ""), "pipeline_outcome": row["outcome"], "pipeline_class": theirs,
                    "independent_class": mine, "best_record": best, "best_record_coverage": "%.3f" % share, "all_records_coverage": "%.3f" % together,
                    "agree": "yes" if mine == theirs else "no", "note": note, "person_agree": ""})
    return out


def summary(rows):
    """{class: (sampled, agreed)} and the totals."""
    table = {}
    for cls, _ in TARGETS:
        mine = [r for r in rows if r["pipeline_class"] == cls]
        table[cls] = (len(mine), sum(r["agree"] == "yes" for r in mine))
    return table, len(rows), sum(r["agree"] == "yes" for r in rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--seed", type=int, default=12345)
    args = parser.parse_args(argv)
    if not (Path(args.results_dir) / "benchmark.mge_recovery.tsv").is_file():
        raise SystemExit("ERROR: no benchmark.mge_recovery.tsv in %s (run is_retention.py first)" % args.results_dir)
    rows = check(args.results_dir, args.seed)
    census.write_tsv(args.out, FIELDS, rows)
    table, total, agreed = summary(rows)
    for cls, (n, ok) in table.items():
        print("%-12s sampled %2d, agree %2d" % (cls, n, ok))
    print("%d of %d agree (seed %d). Underpowered classes: %s" % (agreed, total, args.seed, ", ".join(c for c, (n, _) in table.items() if n < 5) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
