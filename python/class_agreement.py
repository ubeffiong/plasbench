#!/usr/bin/env python3
"""Does a reconstructed plasmid carry the replicon or mobility class a surveillance study would read off it?

Plasmids are typed by the replicon (Inc group) and relaxase (MOB) markers they carry. A merged
record carries two plasmids' markers and is typed as both; a split record can lose the marker and
be typed as nothing. For each truth plasmid that has at least one feature of the asked kind in
`truth_features.tsv` (default kinds: replicon, mobility), this finds the reconstructed record that
holds most of its k-mers (at least --min-containment, as in epi_fidelity.py) and asks which
features of that kind the record carries: a feature is carried when at least
--min-feature-coverage of its k-mers occur in the record. The record's label set is compared with
the truth plasmid's:

  exact agreement      the two label sets are identical
  label recall         share of the truth plasmid's labels the record carries
  label precision      share of the record's labels that belong to the truth plasmid
                       (taken over matched plasmids whose record carries at least one label)
  foreign label share  matched plasmids whose record carries a label of ANOTHER truth plasmid:
                       the typed-as-two signature of a merge

A truth plasmid with no record sharing --min-containment of its k-mers is `unmatched` and is left
out of agreement, never matched to nothing. Features shorter than k are skipped and counted. The
predicted sequence is never annotated: labels are read from the truth features' own sequence, so
there is no second caller to disagree with. Under 5 labelled plasmids the row is `too_few`; with
none, `no_labels`. Descriptive; it changes no score or rank. Standard library only.
"""
import argparse
import csv
import sys
from collections import defaultdict

from epi_fidelity import kmers, read_fasta

FIELDS = ("tool", "kind", "labelled_plasmids", "matched", "unmatched", "exact_agreement", "mean_label_recall", "mean_label_precision",
          "foreign_label_share", "skipped_features", "status")


def read_features(path, kinds, truth, k):
    """{kind: {plasmid: [(label, kmer set)]}} and the number of features skipped as too short or off the sequence."""
    out = {kind: defaultdict(list) for kind in kinds}
    skipped = 0
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            kind, seq_id = row.get("feature_type"), row.get("sequence_id")
            if kind not in out or seq_id not in truth:
                continue
            try:
                start, end = int(row["start"]), int(row["end"])
            except (KeyError, ValueError):
                skipped += 1
                continue
            piece = truth[seq_id][max(start, 1) - 1:end]
            ks = kmers(piece, k) if len(piece) >= k else set()
            if not ks:
                skipped += 1
                continue
            out[kind][seq_id].append(((row.get("label") or kind).strip(), ks))
    return out, skipped


def agreement(truth, pred, features, k=15, min_containment=0.5, min_feature_coverage=0.8):
    """One dict per kind, for one tool."""
    tk = {n: kmers(s, k) for n, s in truth.items()}
    pk = {n: kmers(s, k) for n, s in pred.items()}
    match = {}
    for name, ks in tk.items():
        best, best_c = None, 0.0
        for pn, pks in pk.items():
            c = len(ks & pks) / len(ks) if ks else 0.0
            if c > best_c:
                best, best_c = pn, c
        if best is not None and best_c >= min_containment:
            match[name] = best
    results = {}
    for kind, by_plasmid in features.items():
        all_features = [(plasmid, label, ks) for plasmid, items in by_plasmid.items() for label, ks in items]
        exact = matched = unmatched = foreign = 0
        recalls, precisions = [], []
        for plasmid, items in sorted(by_plasmid.items()):
            if plasmid not in match:
                unmatched += 1
                continue
            matched += 1
            record = pk[match[plasmid]]
            wanted = {label for label, _ in items}
            carried = {label for _, label, ks in all_features if len(ks & record) / len(ks) >= min_feature_coverage}
            own = {label for p, label, _ in all_features if p == plasmid}
            exact += carried == wanted
            recalls.append(len(wanted & carried) / len(wanted))
            if carried:
                precisions.append(len(wanted & carried) / len(carried))
            foreign += bool(carried - own - wanted) and any(p != plasmid and label in carried and label not in wanted for p, label, _ in all_features)
        results[kind] = {"labelled_plasmids": len(by_plasmid), "matched": matched, "unmatched": unmatched,
                         "exact": exact / matched if matched else None, "recall": sum(recalls) / len(recalls) if recalls else None,
                         "precision": sum(precisions) / len(precisions) if precisions else None, "foreign": foreign / matched if matched else None}
    return results


def fmt(v):
    return "" if v is None else f"{v:.4f}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth", required=True, help="FASTA of the truth plasmids")
    ap.add_argument("--features", required=True, help="truth_features.tsv (sequence_id, start, end, feature_type, label)")
    ap.add_argument("--pred", action="append", required=True, help="tool=FASTA of a tool's reconstructed plasmids; repeatable")
    ap.add_argument("--kinds", default="replicon,mobility", help="feature_type values to compare (comma-separated)")
    ap.add_argument("--k", type=int, default=15)
    ap.add_argument("--min-containment", type=float, default=0.5)
    ap.add_argument("--min-feature-coverage", type=float, default=0.8)
    ap.add_argument("--min-plasmids", type=int, default=5)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    kinds = [x.strip() for x in args.kinds.split(",") if x.strip()]
    truth = read_fasta(args.truth)
    features, skipped = read_features(args.features, kinds, truth, args.k)
    rows = []
    for item in args.pred:
        tool, _, path = item.partition("=")
        if not path:
            print(f"--pred expects tool=FASTA, got {item!r}", file=sys.stderr)
            return 2
        result = agreement(truth, read_fasta(path), features, args.k, args.min_containment, args.min_feature_coverage)
        for kind in kinds:
            r = result[kind]
            status = "no_labels" if not r["labelled_plasmids"] else "too_few" if r["labelled_plasmids"] < args.min_plasmids else "exploratory"
            rows.append({"tool": tool, "kind": kind, "labelled_plasmids": r["labelled_plasmids"], "matched": r["matched"], "unmatched": r["unmatched"],
                         "exact_agreement": fmt(r["exact"]), "mean_label_recall": fmt(r["recall"]), "mean_label_precision": fmt(r["precision"]),
                         "foreign_label_share": fmt(r["foreign"]), "skipped_features": skipped, "status": status})
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
