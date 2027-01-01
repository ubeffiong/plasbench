#!/usr/bin/env python3
"""
alignment_gate_audit.py -- how much of a prediction does the alignment-quality gate leave out of the binning scores, and why?

The bin scores (python/score_bins.py) count a predicted base only if its alignment to the truth passes three gates: a minimum length, a minimum
MAPQ and a minimum identity, where identity is matches / block_length of the PAF row. block_length counts every gap column, so ONE alignment
that crosses a large insertion or deletion (typical for a tool that joins contigs in the order of a reference plasmid, as plsMD does) has a low
row identity even when every aligned base matches. Such a row is dropped whole, and its bases are then "unaligned": they leave the numerator of
recall AND the denominator of the headline precision. lw_bin_precision can read 1.000 while most of the prediction was never scored;
lw_bin_precision_strict (which puts those bases back) and bin_unaligned_fraction show it.

This command makes the gate visible for every tool of a results folder. It changes no score and writes no stage table. For each sample and
tool it reads <results>/<sample>/<tool>.pred_vs_ref.all.paf (the unfiltered alignments) and reports, under the gates the scorer uses:

  predicted_bp                    bases of the prediction (pred_<tool>.plasmid.fasta when present, so a record with no alignment at all counts)
  retained_query_bp               query bases inside rows that pass all three gates (what the headline precision sees)
  rejected_query_bp               query bases inside primary rows that fail a gate
  rejected_by_row_identity_bp     of those, bases in rows that fail ONLY the row-identity gate, i.e. pass length and MAPQ
  rescued_by_gap_compressed_bp    of those, bases in rows whose gap-compressed identity (1 - the de tag) would pass the same floor
  truth_bp_retained               truth bases covered by the retained rows (span on the truth, as the scorer counts them)
  truth_bp_if_gap_compressed      truth bases covered by matched columns (cigar M) of every row that passes length, MAPQ and the gap-compressed floor
  rows_without_de_tag             rows that carry no de tag, which cannot be judged by gap-compressed identity

Truth bases are counted on plasmid sequences of <data-dir>/<sample>/truth.tsv when it exists, else on every target.
The last two columns are a DIAGNOSTIC. A gap-compressed identity is not the scorer's rule and a row with a 20 kb gap is not the same claim as an
ungapped one; the maintainer decides whether the scorer should change (it would change every published number and need a scoring version).

  alignment_gate_audit.py --results-dir results [--data-dir data] [--out audit.tsv]
"""
import argparse
import csv
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plasbench_common import iter_paf, paf_identity, query_coverage_filter  # noqa: E402

FIELDS = ["sample", "tool", "predicted_bp", "retained_query_bp", "retained_fraction", "rejected_query_bp",
          "rejected_by_row_identity_bp", "rescued_by_gap_compressed_bp", "truth_bp_retained", "truth_bp_if_gap_compressed",
          "rows_without_de_tag", "note"]
CIGAR_OP = re.compile(r"(\d+)([MIDNSHP=X])")


def union_bp(intervals):
    total, end = 0, None
    for start, stop in sorted(intervals):
        if end is None or start > end:
            total += stop - start
            end = stop
        elif stop > end:
            total += stop - end
            end = stop
    return total


def tag(row, name):
    prefix = name + ":"
    for field in row["tags"]:
        if field.startswith(prefix):
            return field.split(":", 2)[2]
    return None


def matched_blocks(row):
    """Target intervals covered by M/=/X columns of the row's cigar; the whole span when the row has no cigar."""
    cigar = tag(row, "cg")
    if not cigar:
        return [(min(row["tstart"], row["tend"]), max(row["tstart"], row["tend"]))]
    position, blocks = min(row["tstart"], row["tend"]), []
    for length, op in CIGAR_OP.findall(cigar):
        length = int(length)
        if op in "M=X":
            blocks.append((position, position + length))
            position += length
        elif op in "DN":
            position += length
    return blocks


def plasmid_names(truth_path):
    if not os.path.isfile(truth_path):
        return None
    with open(truth_path, encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    names = {r.get("sequence_id") for r in rows if (r.get("molecule_type") or "").upper() == "PLASMID"}
    return names or None


def fasta_lengths(path):
    lengths, name = {}, None
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                name = line[1:].split()[0]
                lengths[name] = 0
            elif name is not None:
                lengths[name] += len(line.strip())
    return lengths


def audit_one(paf, plasmids, min_length, min_identity, min_mapq, min_query_coverage, fasta=""):
    rows = [r for r in iter_paf(paf, label="PAF") if "tp:A:S" not in r["tags"]]
    qlen = {}
    for r in rows:
        qlen[r["qname"]] = max(qlen.get(r["qname"], 0), r["qlen"])

    def on_truth(r):
        return plasmids is None or r["tname"] in plasmids

    def gates(r):
        return r["block_length"] >= min_length, r["mapq"] >= min_mapq, paf_identity(r["matches"], r["block_length"]) >= min_identity

    passing = [r for r in rows if all(gates(r))]
    retained = query_coverage_filter(passing, min_query_coverage)
    kept = {r["line"] for r in retained}
    q_kept, q_rejected, q_identity_only, q_rescued = {}, {}, {}, {}
    truth_kept, truth_rescued, no_de = {}, {}, 0
    for r in rows:
        q = (min(r["qstart"], r["qend"]), max(r["qstart"], r["qend"]))
        length_ok, mapq_ok, identity_ok = gates(r)
        de = tag(r, "de")
        if de is None:
            no_de += 1
        gap_identity = None if de is None else 1.0 - float(de)
        if r["line"] in kept:
            q_kept.setdefault(r["qname"], []).append(q)
            if on_truth(r):
                truth_kept.setdefault(r["tname"], []).append((min(r["tstart"], r["tend"]), max(r["tstart"], r["tend"])))
        else:
            q_rejected.setdefault(r["qname"], []).append(q)
            if length_ok and mapq_ok and not identity_ok:
                q_identity_only.setdefault(r["qname"], []).append(q)
        if length_ok and mapq_ok and gap_identity is not None and gap_identity >= min_identity and on_truth(r):
            truth_rescued.setdefault(r["tname"], []).extend(matched_blocks(r))
        if r["line"] not in kept and length_ok and mapq_ok and not identity_ok and gap_identity is not None and gap_identity >= min_identity:
            q_rescued.setdefault(r["qname"], []).append(q)

    def total(by_name):
        return sum(union_bp(v) for v in by_name.values())

    if fasta and os.path.isfile(fasta):
        qlen = fasta_lengths(fasta)  # records with no alignment at all still count as predicted
    predicted = sum(qlen.values())
    return {"predicted_bp": predicted, "retained_query_bp": total(q_kept),
            "retained_fraction": "" if not predicted else f"{total(q_kept) / predicted:.4f}",
            "rejected_query_bp": total(q_rejected), "rejected_by_row_identity_bp": total(q_identity_only),
            "rescued_by_gap_compressed_bp": total(q_rescued), "truth_bp_retained": total(truth_kept),
            "truth_bp_if_gap_compressed": total(truth_rescued), "rows_without_de_tag": no_de}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", required=True, help="a results folder with <sample>/<tool>.pred_vs_ref.all.paf")
    parser.add_argument("--data-dir", default="", help="the data folder with <sample>/truth.tsv (plasmid sequences only); optional")
    parser.add_argument("--out", default="", help="write the table here as well as printing it")
    parser.add_argument("--min-alignment-length", type=int, default=int(os.environ.get("MIN_ALIGNMENT_LENGTH", "200")))
    parser.add_argument("--min-alignment-identity", type=float, default=float(os.environ.get("MIN_ALIGNMENT_IDENTITY", "0.90")))
    parser.add_argument("--min-alignment-mapq", type=int, default=int(os.environ.get("MIN_ALIGNMENT_MAPQ", "20")))
    parser.add_argument("--min-alignment-query-coverage", type=float, default=float(os.environ.get("MIN_ALIGNMENT_QUERY_COVERAGE", "0.20")))
    args = parser.parse_args(argv)
    pafs = sorted(glob.glob(os.path.join(args.results_dir, "*", "*.pred_vs_ref.all.paf")))
    if not pafs:
        print(f"ERROR: no <sample>/<tool>.pred_vs_ref.all.paf under {args.results_dir}; run stage 5 first.", file=sys.stderr)
        return 1
    table = []
    for paf in pafs:
        sample = os.path.basename(os.path.dirname(paf))
        tool = os.path.basename(paf)[: -len(".pred_vs_ref.all.paf")]
        plasmids = plasmid_names(os.path.join(args.data_dir, sample, "truth.tsv")) if args.data_dir else None
        row = {"sample": sample, "tool": tool}
        row.update(audit_one(paf, plasmids, args.min_alignment_length, args.min_alignment_identity,
                             args.min_alignment_mapq, args.min_alignment_query_coverage,
                             os.path.join(os.path.dirname(paf), f"pred_{tool}.plasmid.fasta")))
        row["note"] = "truth bases counted on plasmid sequences" if plasmids else "truth bases counted on every target (no truth.tsv)"
        table.append(row)
    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(table)
    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8") as handle:
            out = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
            out.writeheader()
            out.writerows(table)
    return 0


if __name__ == "__main__":
    sys.exit(main())
