#!/usr/bin/env python3
"""
amr_chromosomal_leak.py -- does a tool put a CHROMOSOMAL resistance gene into its plasmid prediction? (descriptive; never ranks a tool)

score_amr_placement.py asks whether a gene on a truth plasmid lands on the right plasmid. It cannot see the opposite and, for a resistance question, more
dangerous mistake: a gene that sits on the chromosome being reported as plasmid-borne. This script counts that. Per resistance-gene call that the reference
annotation (truth_features.tsv, feature_type `amr`) places on a CHROMOSOME replicon:

  not_in_prediction         no predicted plasmid record covers at least --min-gene-coverage of the gene
  leaked_into_prediction    a predicted plasmid record does: the tool would report this chromosomal gene as plasmid-borne
  shared_record             the covering record is labelled AMBIGUOUS (one record shared with another replicon), counted apart, never as a leak or a miss

What counts as a predicted plasmid record: for a tool that writes bins, a record that is in a bin; for a tool that does not, every record of its predicted FASTA
(a classifier or reassembler writes only what it calls plasmid). The alignment filters are those of the scorer (same minimum length, identity, mapping quality and
query coverage), through score_plasmids.parse_paf_intervals, so the two scripts agree on what aligned.

The rate is `leaked / assessed` over the chromosomal gene calls of the isolate; with no chromosomal resistance gene it is blank, never 0. It rests on an annotation
of the reference, not on curated truth, and is only as good as that annotation. It changes no score and nothing in ranking reads it.
Standard library only.
"""

import argparse
import csv
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_bins  # noqa: E402
import score_plasmids as sp  # noqa: E402
from plasbench_common import read_guarded, read_tsv_rows, require_columns, union_length, valid_intervals  # noqa: E402

FIELDS = ["sample", "tool", "sequence_id", "start", "end", "label", "covering_record", "assigned_bin", "status"]


def clipped_bp(intervals, start, end):
    """Bases of [start, end) covered by the union of the (s, e) intervals."""
    return union_length((max(s, start), min(e, end)) for s, e in intervals)


def classify(calls, covered_by_query, membership, binner, labels, min_cov):
    """Rows for the chromosomal gene calls. covered_by_query: reference id -> [(query, start, end)] already filtered like the scorer."""
    out = []
    for call in calls:
        sid, start, end = call["sequence_id"], int(call["start"]), int(call["end"])
        length = max(1, end - start)
        per_query = defaultdict(list)
        for query, qs, qe in covered_by_query.get(sid, []):
            if (binner or membership) and query not in membership:
                continue   # a record in no bin is not a predicted plasmid record
            per_query[query].append((qs, qe))
        best, best_bp = "", 0
        for query, spans in per_query.items():
            bp = clipped_bp(spans, start, end)
            if bp > best_bp:
                best, best_bp = query, bp
        row = {"sequence_id": sid, "start": start, "end": end, "label": call.get("label", ""), "covering_record": "", "assigned_bin": "",
               "status": "not_in_prediction"}
        if best and best_bp / length >= min_cov:
            row["covering_record"] = best
            row["assigned_bin"] = membership.get(best, "")
            row["status"] = "shared_record" if labels.get(best) == "AMBIGUOUS" else "leaked_into_prediction"
        out.append(row)
    return out


def summarise(rows):
    leaked = sum(r["status"] == "leaked_into_prediction" for r in rows)
    shared = sum(r["status"] == "shared_record" for r in rows)
    assessed = len(rows) - shared
    return {"calls": len(rows), "leaked": leaked, "shared": shared, "rate": (leaked / assessed) if assessed else None}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample", required=True)
    ap.add_argument("--tool", required=True)
    ap.add_argument("--truth", required=True, help="truth.tsv or truth.scored.tsv (sequence_id, molecule_type, length)")
    ap.add_argument("--features", required=True, help="truth_features.tsv")
    ap.add_argument("--paf", required=True)
    ap.add_argument("--pred-fasta", required=True)
    ap.add_argument("--bins", default="")
    ap.add_argument("--contig-labels", default="")
    ap.add_argument("--min-gene-coverage", type=float, default=0.90)
    ap.add_argument("--min-alignment-length", type=int, default=1)
    ap.add_argument("--min-alignment-identity", type=float, default=0.0)
    ap.add_argument("--min-alignment-mapq", type=int, default=0)
    ap.add_argument("--min-alignment-query-coverage", type=float, default=0.0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    truth, _, _ = read_guarded("the truth table", sp.read_truth, args.truth)
    chromosomes = {sid for sid, (mol, _length) in truth.items() if mol == "CHROMOSOME"}
    features, _dropped = valid_intervals(require_columns(read_tsv_rows(args.features), ("sequence_id", "start", "end", "feature_type"), "the features table"),
                                         "the features table")
    calls = [r for r in features if r.get("feature_type") == "amr" and r.get("sequence_id") in chromosomes]
    pred_lengths = read_guarded("the predicted FASTA", sp.read_fasta_lengths, args.pred_fasta) if os.path.getsize(args.pred_fasta) else {}
    covered = read_guarded("the prediction's PAF", sp.parse_paf_intervals, args.paf, truth, pred_lengths, args.min_alignment_length, args.min_alignment_identity,
                           args.min_alignment_mapq, args.min_alignment_query_coverage)[5] if pred_lengths else {}
    binner = bool(args.bins) and os.path.isfile(args.bins)
    membership = read_guarded("the bins table", score_bins.read_bins, args.bins) if binner else {}
    labels = {r["contig"]: r["label"] for r in read_tsv_rows(args.contig_labels)} if args.contig_labels and os.path.isfile(args.contig_labels) else {}
    rows = classify(calls, covered, membership, binner, labels, args.min_gene_coverage)
    for r in rows:
        r.update(sample=args.sample, tool=args.tool)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    s = summarise(rows)
    sys.stderr.write(f"[amr_chromosomal_leak] {args.sample}/{args.tool}: {s['leaked']} of {s['calls']} chromosomal resistance-gene call(s) "
                     f"reported as plasmid-borne ({s['shared']} in a shared record)\n")


if __name__ == "__main__":
    main()
