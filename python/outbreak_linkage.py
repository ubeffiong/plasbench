#!/usr/bin/env python3
"""Would a reconstructed plasmid link the isolates of an outbreak the way the true plasmid does?

Plasmid-based outbreak investigation calls two isolates linked when they carry plasmids that are
nearly identical. A reconstruction that splits, merges or loses a plasmid changes those calls. Given
a table of truth plasmids with their outbreak (`outbreak_truth.tsv`: sample_id, replicon_id,
outbreak_id, optional collection_date; an empty outbreak_id or `none` is a sporadic isolate), this
asks, for each tool, of every pair of truth plasmids from DIFFERENT isolates:

  truth linked      both belong to the same outbreak
  called linked     the two reconstructed records that best match them (at least --min-containment of
                    the truth plasmid's k-mers) are closer than --threshold in k-mer Jaccard distance

and reports true and false positives and false negatives of the linked calls, precision, recall and
F1. A truth plasmid with no matching record is `unmatched`: every truth-linked pair it is in is a
missed link, never dropped. The `oracle` row applies the same distance rule to the truth sequences
themselves: it is the best any reconstruction could do with this rule, so a gap between a tool and
the oracle is the reconstruction's cost and a gap between the oracle and 1 is the rule's. The
collection dates, when given, only report the longest time span of a truth-linked pair, so a rule
that links plasmids years apart is visible. This does not decide an outbreak, does not use SNP
distances, and does not model plasmids that move between lineages: it is the linkage a distance
threshold would give. Under --min-pairs truth-linked pairs the status is `too_few_pairs`. Descriptive;
it changes no score or rank. Standard library only.
"""
import argparse
import csv
import datetime
import itertools
import sys
from collections import defaultdict

from epi_fidelity import jaccard_distance, kmers, read_fasta

FIELDS = ("tool", "truth_plasmids", "matched", "unmatched", "truth_linked_pairs", "called_pairs", "tp", "fp", "fn", "precision", "recall", "f1",
          "threshold", "max_linked_span_days", "status")
NONE_VALUES = {"", "none", "na", "n/a", "sporadic"}


def read_outbreaks(path):
    """{<sample>/<replicon>: (outbreak or None, date or None)}."""
    out = {}
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader((l for l in handle if l.strip() and not l.lstrip().startswith("#")), delimiter="\t"):
            key = f"{row['sample_id']}/{row['replicon_id']}"
            outbreak = (row.get("outbreak_id") or "").strip()
            date = None
            try:
                date = datetime.date.fromisoformat((row.get("collection_date") or "").strip()[:10])
            except ValueError:
                pass
            out[key] = (None if outbreak.lower() in NONE_VALUES else outbreak, date)
    return out


def best_matches(truth_kmers, pred_kmers, min_containment):
    match = {}
    for name, ks in truth_kmers.items():
        best, best_c = None, 0.0
        for pn, pks in pred_kmers.items():
            if pn.split("/")[0] != name.split("/")[0]:
                continue  # a record only stands for a plasmid of its own isolate
            c = len(ks & pks) / len(ks) if ks else 0.0
            if c > best_c:
                best, best_c = pn, c
        if best is not None and best_c >= min_containment:
            match[name] = best
    return match


def score(truth_names, outbreaks, distance, threshold):
    """Counts of linked calls over pairs from different isolates. `distance(a, b)` is None when either side has no record."""
    tp = fp = fn = linked = called = 0
    spans = []
    for a, b in itertools.combinations(sorted(truth_names), 2):
        if a.split("/")[0] == b.split("/")[0]:
            continue
        (oa, da), (ob, db) = outbreaks[a], outbreaks[b]
        truth_linked = oa is not None and oa == ob
        d = distance(a, b)
        call = d is not None and d <= threshold
        linked += truth_linked
        called += call
        if truth_linked and da and db:
            spans.append(abs((da - db).days))
        if truth_linked and call:
            tp += 1
        elif call:
            fp += 1
        elif truth_linked:
            fn += 1
    return {"tp": tp, "fp": fp, "fn": fn, "linked": linked, "called": called, "span": max(spans) if spans else None}


def row_for(tool, truth_names, matched, counts, threshold, min_pairs):
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else (0.0 if precision is not None and recall is not None else None)
    fmt = lambda v: "" if v is None else f"{v:.4f}"
    return {"tool": tool, "truth_plasmids": len(truth_names), "matched": matched, "unmatched": len(truth_names) - matched, "truth_linked_pairs": counts["linked"],
            "called_pairs": counts["called"], "tp": tp, "fp": fp, "fn": fn, "precision": fmt(precision), "recall": fmt(recall), "f1": fmt(f1), "threshold": threshold,
            "max_linked_span_days": "" if counts["span"] is None else counts["span"],
            "status": "no_outbreaks" if not counts["linked"] else "too_few_pairs" if counts["linked"] < min_pairs else "exploratory"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth", required=True, help="FASTA of the truth plasmids named <sample>/<replicon>")
    ap.add_argument("--outbreaks", required=True, help="outbreak_truth.tsv: sample_id, replicon_id, outbreak_id[, collection_date]")
    ap.add_argument("--pred", action="append", required=True, help="tool=FASTA of a tool's reconstructed plasmids named <sample>/<record>; repeatable")
    ap.add_argument("--threshold", type=float, default=0.10, help="k-mer Jaccard distance at or under which two plasmids are called linked (default 0.10)")
    ap.add_argument("--k", type=int, default=15)
    ap.add_argument("--min-containment", type=float, default=0.5)
    ap.add_argument("--min-pairs", type=int, default=5)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    truth = read_fasta(args.truth)
    outbreaks = read_outbreaks(args.outbreaks)
    names = sorted(n for n in truth if n in outbreaks)
    if len(names) < 2:
        print("fewer than two truth plasmids appear in the outbreak table (names must be <sample>/<replicon>)", file=sys.stderr)
        return 1
    tk = {n: kmers(truth[n], args.k) for n in names}
    rows = [row_for("oracle", names, len(names), score(names, outbreaks, lambda a, b: jaccard_distance(tk[a], tk[b]), args.threshold), args.threshold, args.min_pairs)]
    for item in args.pred:
        tool, _, path = item.partition("=")
        if not path:
            print(f"--pred expects tool=FASTA, got {item!r}", file=sys.stderr)
            return 2
        pred = read_fasta(path)
        pk = {n: kmers(s, args.k) for n, s in pred.items()}
        match = best_matches(tk, pk, args.min_containment)

        def distance(a, b, match=match, pk=pk):
            if a not in match or b not in match:
                return None
            return 0.0 if match[a] == match[b] else jaccard_distance(pk[match[a]], pk[match[b]])

        rows.append(row_for(tool, names, len(match), score(names, outbreaks, distance, args.threshold), args.threshold, args.min_pairs))
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}: {len(rows) - 1} tool(s) and the oracle")
    return 0


if __name__ == "__main__":
    sys.exit(main())
