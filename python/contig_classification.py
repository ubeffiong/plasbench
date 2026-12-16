#!/usr/bin/env python3
"""
contig_classification.py -- contig-level plasmid/chromosome classification
metrics, alongside PlasBench's reference-base scoring.

The base-level scorer projects predictions onto the reference. Most tools,
though, classify the contigs of a short-read assembly, and reviewers expect the
classification task scored on those contigs: each contig counts once
(count-based), and again weighted by its length (length-weighted). Both are
reported, with MCC because plasmid contigs are a small minority and accuracy is
misleading under that imbalance.

Contig labels (subcommand `label`), from an all-alignments PAF of the assembly
contigs against the truth reference (minimap2 -x asm5 -c --secondary=yes):

  SHORT      shorter than --min-length (default 1000 bp): excluded, counted.
  PLASMID    >= --min-coverage (0.80) of the contig aligns to PLASMID truth at
             >= --min-identity (0.95), and it does not also align that well to
             CHROMOSOME.
  CHROMOSOME the same, for CHROMOSOME truth.
  AMBIGUOUS  aligns that well to BOTH (IS elements, transposons, rRNA repeats):
             excluded from scoring -- not multi-membership -- and counted.
  CHIMERIC   a plasmid segment and a chromosome segment, each at least
             --chimeric-min-segment (0.20) of the contig, together covering
             >= --min-coverage, but neither alone reaching it: an assembly
             misjoin of two replicons, not a repeat. Excluded, counted
             separately from UNPLACED so assembly-induced loss can be told
             apart from sequence the truth does not contain (idea from
             GAEMR's scaffold-accuracy check; GAEMR is GPL-2, no code used).
  UNPLACED   aligns well to neither (misassembly, contamination, truth gap):
             excluded, counted.

`plasmids` (label table) lists every truth plasmid the contig meets
--min-coverage on, so a contig shared by several plasmids is visible; the
single-valued `best_plasmid` is unchanged.

Truth is the file of the scored labelling scheme (stage 5 passes the same
TRUTH_LABEL_SCHEME truth it scores against; truth.tsv under the primary NCBI
scheme, truth.scored.tsv under the evidence scheme, where AMBIGUOUS replicons do
not label contigs either). `label` also writes, per truth
plasmid, how many of its bases the assembly's PLASMID contigs cover -- the
assembly-aware denominator for binning recall (score_bins.py
--assembly-coverage), so tools are not blamed for gaps in the assembly itself.

Per tool (subcommand `score`), a contig is called plasmid when its id appears in
the tool's predicted-plasmid FASTA. Tools that output reassembled sequences
rather than assembly contigs (no more than half of the predicted ids match an assembly contig) are
marked not applicable rather than scored as calling nothing. Abstention: tools
in this pipeline do not report an explicit "unclassified" call, so abstention
is not measured; a contig a tool did not call plasmid counts as called
chromosome.

Standard library only.
"""

import argparse
import csv
import math
import os
import sys
from collections import defaultdict

from plasbench_common import merge_intervals as merge  # noqa: E402  (was an identical local copy)

LABEL_FIELDS = ["contig", "length", "label", "plasmid_fraction", "chromosome_fraction", "best_plasmid", "reason",
                "plasmids"]
SCORE_FIELDS = ["contig_min_length", "contigs_evaluable", "contigs_short", "contigs_ambiguous", "contigs_unplaced",
                "contigs_chimeric", "contigs_chimeric_bp",
                "contig_tp", "contig_fp", "contig_fn", "contig_tn",
                "contig_precision_count", "contig_recall_count", "contig_f1_count", "contig_mcc_count",
                "contig_tp_bp", "contig_fp_bp", "contig_fn_bp", "contig_tn_bp",
                "contig_precision_bp", "contig_recall_bp", "contig_f1_bp", "contig_mcc_bp",
                "contig_classification_status",
                # Scoring specification (WP3): lengths of the excluded categories, and
                # contig-level binning (length-weighted, Hungarian one-to-one matching
                # over PLASMID contigs; |P| = summed PLASMID-contig length per plasmid,
                # a contig-layer-only denominator).
                "contigs_ambiguous_bp", "contigs_unplaced_bp",
                "contig_bin_precision_bp", "contig_bin_recall_bp", "contig_bin_f1_bp"]


from plasbench_common import read_truth_table, read_fasta_length_map, iter_paf, paf_identity, union_length  # noqa: E402


def read_truth(path):
    """sequence_id -> (molecule_type, length), validated as the scorer validates it."""
    return read_truth_table(path)[0]


def read_fasta_lengths(path):
    """id -> length; a duplicate id or an empty header is an error (shared validated reader)."""
    return read_fasta_length_map(path)


merged_length = union_length  # the one shared interval-union (plasbench_common.union_length)


def cmd_label(args):
    lengths = read_fasta_lengths(args.contigs)
    truth = read_truth(args.truth)
    query_intervals = defaultdict(lambda: defaultdict(list))   # contig -> kind -> query intervals
    plasmid_bp = defaultdict(lambda: defaultdict(int))          # contig -> plasmid -> aligned bp
    plasmid_query = defaultdict(list)                           # (contig, plasmid) -> query intervals
    target_intervals = defaultdict(list)                        # (contig, plasmid) -> target intervals
    # Shared reader: a malformed row is dropped, counted and warned about once (AU-021).
    for row in iter_paf(args.paf, label="labelling PAF"):
        contig, target = row["qname"], row["tname"]
        if contig not in lengths or target not in truth:
            continue
        if not row["block_length"] or paf_identity(row["matches"], row["block_length"]) < args.min_identity:
            continue
        kind = truth[target][0]
        q = (min(row["qstart"], row["qend"]), max(row["qstart"], row["qend"]))
        t = (min(row["tstart"], row["tend"]), max(row["tstart"], row["tend"]))
        query_intervals[contig][kind].append(q)
        if kind == "PLASMID":
            plasmid_bp[contig][target] += q[1] - q[0]
            target_intervals[(contig, target)].append(t)
            plasmid_query[(contig, target)].append(q)
    rows, covered = [], defaultdict(list)
    for contig, length in lengths.items():
        p_frac = merged_length(query_intervals[contig]["PLASMID"]) / length if length else 0.0
        c_frac = merged_length(query_intervals[contig]["CHROMOSOME"]) / length if length else 0.0
        # by union of the contig's bases, so overlapping alignments do not count twice
        best = max(plasmid_bp[contig], key=lambda pl: merged_length(plasmid_query[(contig, pl)])) if plasmid_bp[contig] else ""
        union_frac = (merged_length(query_intervals[contig]["PLASMID"] + query_intervals[contig]["CHROMOSOME"]) / length
                      if length else 0.0)
        member_plasmids = sorted(pl for pl in plasmid_bp[contig]
                                 if length and merged_length(plasmid_query[(contig, pl)]) / length >= args.min_coverage)
        if length < args.min_length:
            label, reason = "SHORT", f"shorter than {args.min_length} bp"
        elif p_frac >= args.min_coverage and c_frac >= args.min_coverage:
            label, reason = "AMBIGUOUS", "aligns to both plasmid and chromosome truth"
        elif p_frac >= args.min_coverage:
            label, reason = "PLASMID", f"{p_frac:.0%} aligned to plasmid truth"
        elif c_frac >= args.min_coverage:
            label, reason = "CHROMOSOME", f"{c_frac:.0%} aligned to chromosome truth"
        elif (min(p_frac, c_frac) >= args.chimeric_min_segment and union_frac >= args.min_coverage):
            label, reason = "CHIMERIC", (f"{p_frac:.0%} plasmid + {c_frac:.0%} chromosome segments: "
                                         "assembly misjoin of two replicons")
        else:
            label, reason = "UNPLACED", f"aligned fraction below {args.min_coverage:.0%} to either"
        if label == "PLASMID":
            for plasmid in plasmid_bp[contig]:
                covered[plasmid].extend(target_intervals[(contig, plasmid)])
        rows.append({"contig": contig, "length": length, "label": label, "plasmid_fraction": f"{p_frac:.4f}",
                     "chromosome_fraction": f"{c_frac:.4f}", "best_plasmid": best, "reason": reason,
                     "plasmids": ",".join(member_plasmids) if label == "PLASMID" else ""})
    with open(args.labels_out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=LABEL_FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if args.coverage_out:
        with open(args.coverage_out, "w", newline="", encoding="utf-8") as handle:
            handle.write("sequence_id\tlength\tassembly_covered_bp\n")
            for seq_id, (kind, length) in sorted(truth.items()):
                if kind == "PLASMID":
                    bp = min(length, merged_length([tuple(i) for i in merge(covered[seq_id])]))
                    handle.write(f"{seq_id}\t{length}\t{bp}\n")
    counts = defaultdict(int)
    for row in rows:
        counts[row["label"]] += 1
    sys.stderr.write("[contig_classification] " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())) + "\n")


def ratios(tp, fp, fn, tn):
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (2 * precision * recall / (precision + recall)
          if precision is not None and recall is not None and precision + recall else
          (0.0 if recall is not None else None))
    denominator = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    mcc = (tp * tn - fp * fn) / denominator if denominator else None
    return precision, recall, f1, mcc


def fmt(value):
    return f"{value:.4f}" if value is not None else ""


def cmd_score(args):
    with open(args.labels, newline="", encoding="utf-8") as handle:
        labels = list(csv.DictReader(handle, delimiter="\t"))
    called = set(read_fasta_lengths(args.pred_fasta)) if os.path.getsize(args.pred_fasta) else set()
    contig_ids = {row["contig"] for row in labels}
    row = {field: "" for field in SCORE_FIELDS}
    row["contig_min_length"] = args.min_length
    if getattr(args, "analysis_track", ""):
        row["analysis_track"] = args.analysis_track
    # a majority of the predicted ids must be assembly contigs; one stray matching id does not make reassembled sequences contigs
    if called and 2 * len(called & contig_ids) <= len(called):
        row["contig_classification_status"] = "not_applicable: predictions are not assembly contigs"
    else:
        tallies = {"n": [0, 0, 0, 0], "bp": [0, 0, 0, 0]}  # tp, fp, fn, tn
        excluded = defaultdict(int)
        for label in labels:
            kind, length = label["label"], int(label["length"])
            if kind not in ("PLASMID", "CHROMOSOME"):
                excluded[kind] += 1
                continue
            is_called = label["contig"] in called
            index = (0 if is_called else 2) if kind == "PLASMID" else (1 if is_called else 3)
            tallies["n"][index] += 1
            tallies["bp"][index] += length
        excluded_bp = defaultdict(int)
        for label in labels:
            if label["label"] in ("AMBIGUOUS", "UNPLACED", "CHIMERIC"):
                excluded_bp[label["label"]] += int(label["length"])
        row.update({"contigs_ambiguous_bp": excluded_bp["AMBIGUOUS"], "contigs_unplaced_bp": excluded_bp["UNPLACED"],
                    "contigs_chimeric_bp": excluded_bp["CHIMERIC"]})
        if args.bins and os.path.isfile(args.bins) and os.path.getsize(args.bins):
            p, r, f1 = contig_binning(labels, args.bins)
            row.update({"contig_bin_precision_bp": fmt(p), "contig_bin_recall_bp": fmt(r), "contig_bin_f1_bp": fmt(f1)})
        row.update({"contigs_evaluable": sum(tallies["n"]), "contigs_short": excluded["SHORT"],
                    "contigs_ambiguous": excluded["AMBIGUOUS"], "contigs_unplaced": excluded["UNPLACED"],
                    "contigs_chimeric": excluded["CHIMERIC"]})
        for key, suffix, fields in (("n", "count", ("contig_tp", "contig_fp", "contig_fn", "contig_tn")),
                                    ("bp", "bp", ("contig_tp_bp", "contig_fp_bp", "contig_fn_bp", "contig_tn_bp"))):
            for field, value in zip(fields, tallies[key]):
                row[field] = value
            p, r, f1, mcc = ratios(*tallies[key])
            row.update({f"contig_precision_{suffix}": fmt(p), f"contig_recall_{suffix}": fmt(r),
                        f"contig_f1_{suffix}": fmt(f1), f"contig_mcc_{suffix}": fmt(mcc)})
        row["contig_classification_status"] = "scored"
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SCORE_FIELDS + (["analysis_track"] if "analysis_track" in row else []),
                                delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerow(row)


def contig_binning(labels, bins_path):
    """Length-weighted binning P/R/F1 at contig level (score_bins.length_weighted_binning).
    A PLASMID contig belongs to its best_plasmid; a CHROMOSOME contig placed in a
    bin is wrongly binned material; contigs in no bin are not predicted."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import score_bins
    membership = score_bins.read_bins(bins_path)
    overlaps, plasmids, total_mapped = defaultdict(int), defaultdict(int), defaultdict(int)
    for label in labels:
        kind, length, contig = label["label"], int(label["length"]), label["contig"]
        if kind == "PLASMID" and label.get("best_plasmid"):
            plasmids[label["best_plasmid"]] += length
        bin_id = membership.get(contig)
        if bin_id is None or kind not in ("PLASMID", "CHROMOSOME"):
            continue
        total_mapped[bin_id] += length
        if kind == "PLASMID" and label.get("best_plasmid"):
            overlaps[(bin_id, label["best_plasmid"])] += length
    if not plasmids:
        return None, None, None
    all_bins = set(membership.values())
    for bin_id in all_bins:
        total_mapped.setdefault(bin_id, 0)
    lw = score_bins.length_weighted_binning(dict(overlaps), dict(plasmids), dict(total_mapped), all_bins)
    return lw["precision"], lw["recall"], lw["f1"]


def cmd_merge(args):
    """Append each <sample>/<tool>.contig_classification.tsv row to scores.tsv."""
    from pathlib import Path
    summaries = {}
    for path in Path(args.results_dir).glob("*/*.contig_classification.tsv"):
        tool = path.name.removesuffix(".contig_classification.tsv")
        with open(path, newline="", encoding="utf-8") as handle:
            summary = next(csv.DictReader(handle, delimiter="\t"), {})
        # a shard written with --analysis-track belongs to that track only; one without it matches whichever track the tool has
        summaries[(path.parent.name, tool, summary.get("analysis_track", ""))] = summary
    with open(args.scores, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    fields = list(rows[0]) if rows else []
    fields += [f for f in SCORE_FIELDS if f not in fields]
    for row in rows:
        summary = (summaries.get((row["sample"], row["tool"], row.get("analysis_track", "")))
                   or summaries.get((row["sample"], row["tool"], "")) or {})
        for field in SCORE_FIELDS:
            row[field] = summary.get(field, "")
    with open(args.scores, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    lab = sub.add_parser("label", help="label assembly contigs against truth")
    lab.add_argument("--contigs", required=True)
    lab.add_argument("--paf", required=True, help="contigs vs truth reference, all alignments")
    lab.add_argument("--truth", required=True)
    lab.add_argument("--labels-out", required=True)
    lab.add_argument("--coverage-out", help="per truth plasmid: bases covered by the assembly's plasmid contigs")
    lab.add_argument("--min-length", type=int, default=1000)
    lab.add_argument("--min-identity", type=float, default=0.95)
    lab.add_argument("--min-coverage", type=float, default=0.80)
    lab.add_argument("--chimeric-min-segment", type=float, default=0.20,
                     help="each of the plasmid and chromosome segments must cover at least this fraction of the "
                          "contig for it to be called CHIMERIC (an assembly misjoin)")
    lab.set_defaults(func=cmd_label)
    sco = sub.add_parser("score", help="count-based and length-weighted metrics for one tool")
    sco.add_argument("--labels", required=True)
    sco.add_argument("--pred-fasta", required=True)
    sco.add_argument("--out", required=True)
    sco.add_argument("--min-length", type=int, default=1000)
    sco.add_argument("--analysis-track", default="",
                     help="record the tool's analysis track in the shard so merge never joins it to another track's row")
    sco.add_argument("--bins", help="the tool's bins TSV (sequence_id, bin_id): adds contig-level binning F1")
    sco.set_defaults(func=cmd_score)
    mer = sub.add_parser("merge", help="join per-tool rows into scores.tsv")
    mer.add_argument("--scores", required=True)
    mer.add_argument("--results-dir", required=True)
    mer.set_defaults(func=cmd_merge)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
