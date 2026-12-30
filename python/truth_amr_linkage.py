#!/usr/bin/env python3
"""
truth_amr_linkage.py -- how far the evidence goes for "this resistance gene sits on this plasmid" on the truth reference (advisory; never scored).

One row per resistance-gene call on the truth (`feature_type = amr` in truth_features.tsv). The ladder has five rungs; a gene's rung is the
highest one reached with every lower one also reached, and `stopped_at` names the first rung it did not reach, with the reason.

  1 on_reference               the gene is called on the reference sequence at all
  2 on_plasmid                 the replicon that carries it is labelled a plasmid (not the chromosome)
  3 plasmid_closed_by_reads    long reads cross the origin of that plasmid (truth_read_support: junction_status = supported)
  4 locus_spanned_by_reads     reads cover the gene and its flank in one alignment, with unique flank (truth_read_support_loci: status = spanned)
  5 independent_reads          rung 4 holds AND the reads are independent of the assembly (evidence_basis = independent_reads)

Rung 5 is rarely reached: reads that built the assembly cannot validate it, so most genes stop at 4 with the note "consistency only". Missing read
evidence stops the ladder at rung 2 with the reason (`no_read_support_table`, `no_long_reads`), never at a higher rung. A gene on the chromosome stops at rung 1
because it is not on a plasmid. A gene on a replicon labelled AMBIGUOUS or UNKNOWN stops at 1 with that reason.

Nothing here reads or changes scores; no scorer, ranking, selection or recommender reads this table (test/test_truth_read_support.py enforces it).
Standard library only; coordinates are 0-based half-open.
"""

import argparse
import csv
import sys

FIELDS = ["sequence_id", "start", "end", "label", "molecule_type", "rung", "rung_name", "stopped_at", "stopped_because", "evidence_basis", "spanning_reads"]
RUNGS = ["on_reference", "on_plasmid", "plasmid_closed_by_reads", "locus_spanned_by_reads", "independent_reads"]


def read_rows(path):
    from plasbench_common import read_tsv_rows
    return read_tsv_rows(path, missing=None)


def checked(rows, label, columns):
    from plasbench_common import require_columns
    return require_columns(rows, columns, label) if rows is not None else rows


def ladder(feature, replicon, rep_support, locus_row):
    """(rung, stopped_at, because, basis, spanning_reads) for one resistance-gene call."""
    mtype = (replicon or {}).get("molecule_type", "").upper()
    if replicon is None:
        return 0, RUNGS[0], "the replicon is not in truth.tsv", "", ""
    if mtype != "PLASMID":
        why = "on the chromosome" if mtype == "CHROMOSOME" else f"the replicon is labelled {mtype or 'unlabelled'}, not a plasmid"
        return 1, RUNGS[1], why, "", ""
    if rep_support is None:
        return 2, RUNGS[2], "no_read_support_table (no long reads, or the check was not run)", "", ""
    basis = rep_support.get("evidence_basis", "")
    if rep_support.get("level") == "not_assessed" or rep_support.get("junction_status") == "not_assessed":
        return 2, RUNGS[2], "no_long_reads (no long read aligns to this plasmid)", basis, ""
    if rep_support.get("junction_status") != "supported":
        return 2, RUNGS[2], f"closure {rep_support.get('junction_status')}: {rep_support.get('junction_reads')} read(s) cross the origin", basis, ""
    if locus_row is None:
        return 3, RUNGS[3], "this gene was not checked for spanning (replicon too long, or not in the loci table)", basis, ""
    spanning = locus_row.get("clean_spanning_reads", "")
    if locus_row.get("status") != "spanned":
        return 3, RUNGS[3], f"{locus_row.get('status')}: {locus_row.get('reason')}", basis, spanning
    if basis != "independent_reads":
        return 4, RUNGS[4], "consistency only: the reads may have built the assembly", basis, spanning
    return 5, "", "", basis, spanning


def build(truth, features, support, loci):
    replicons = {r["sequence_id"]: r for r in truth}
    sup = {r["sequence_id"]: r for r in support} if support is not None else None
    lmap = {}
    for r in loci or []:
        lmap[(r["sequence_id"], int(r["start"]), int(r["end"]))] = r
    rows = []
    for f in features:
        if f.get("feature_type") != "amr":
            continue
        rep = replicons.get(f["sequence_id"])
        rung, stop, why, basis, spans = ladder(f, rep, None if sup is None else sup.get(f["sequence_id"]),
                                               lmap.get((f["sequence_id"], int(f["start"]), int(f["end"]))))
        rows.append({"sequence_id": f["sequence_id"], "start": f["start"], "end": f["end"], "label": f.get("label", ""),
                     "molecule_type": (rep or {}).get("molecule_type", ""), "rung": rung, "rung_name": RUNGS[rung - 1] if rung else "none",
                     "stopped_at": stop, "stopped_because": why, "evidence_basis": basis, "spanning_reads": spans})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--features", required=True, help="truth_features.tsv")
    ap.add_argument("--read-support", default="", help="truth_read_support.tsv (absent: every plasmid gene stops at rung 2)")
    ap.add_argument("--read-support-loci", default="", help="truth_read_support_loci.tsv")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    from plasbench_common import read_truth_rows, valid_intervals
    truth = read_truth_rows(args.truth, extra_types=("AMBIGUOUS",))
    features = read_rows(args.features)
    if features is None:
        sys.exit("ERROR: --features must exist")
    features, _dropped = valid_intervals(checked(features, "the features table", ("sequence_id", "start", "end", "feature_type")), "the features table")
    support = checked(read_rows(args.read_support), "the read-support table", ("sequence_id", "junction_status"))
    loci = checked(read_rows(args.read_support_loci), "the read-support loci table", ("sequence_id", "start", "end", "status"))
    loci = valid_intervals(loci, "the read-support loci table")[0] if loci else loci
    rows = build(truth, features, support, loci)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        handle.write("# truth_amr_linkage: ladder of evidence per resistance gene; advisory, consistency evidence unless the reads are independent\n")
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
