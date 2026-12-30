#!/usr/bin/env python3
"""
amr_gene_integrity.py -- is each recovered resistance gene copy still in frame in the tool's sequence? (descriptive; never ranks a tool)

A tool can recover a gene and still break it: a homopolymer error in a long-read assembly, or a base lost in polishing, shifts the reading frame and the annotation then calls a
pseudogene. Per gene copy (curated truth_amr.tsv, or the `amr` rows of truth_features.tsv with --features) this script takes the alignment of the tool's sequence to the reference
that covers the gene best and reads its CIGAR inside the gene:

  not_covered   no single alignment covers at least --min-gene-coverage of the gene (the gene is not recovered by one record, so its frame cannot be read)
  intact        the insertions and deletions inside the gene add up to a multiple of three (none, or a whole codon, or a pair that cancels)
  frameshift    they add up to anything else: the reference allele is read out of frame in the tool's sequence

`frameshift_free_rate` = intact / (intact + frameshift) over the covered copies; blank, never 0, when no copy is covered. It is a statement about the alignment to the
reference allele, so a true allele difference that is a frameshift in the reference would be missed, and a tool whose alignment is clipped inside the gene is `not_covered`.
It changes no score and nothing in ranking reads it. Standard library only; needs a PAF made with `-c` (cg tags).
"""

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plasbench_common import iter_paf, read_guarded, read_tsv_rows, require_columns, valid_intervals  # noqa: E402

FIELDS = ["sample", "tool", "sequence_id", "start", "end", "label", "covering_record", "status", "indel_net_bp", "indel_events"]
CIGAR = re.compile(r"(\d+)([MIDNSHP=X])")


def indels_in_window(cigar, tstart, window_start, window_end):
    """[(position_on_target, signed_length)] of the insertions (+) and deletions (-) of one alignment that fall inside [window_start, window_end) on the target.
    A deletion counts when it overlaps the window (clipped to it); an insertion counts at the target position where it sits."""
    events, t = [], tstart
    for length, op in ((int(n), o) for n, o in CIGAR.findall(cigar)):
        if op in "M=XN":
            t += length
        elif op == "I":
            if window_start <= t < window_end:
                events.append((t, length))
        elif op == "D":
            lo, hi = max(t, window_start), min(t + length, window_end)
            if hi > lo:
                events.append((lo, -(hi - lo)))
            t += length
    return events


def classify(genes, alignments, min_cov):
    """alignments: {target: [(query, tstart, tend, cigar)]}. One row per gene copy."""
    out = []
    for gene in genes:
        sid, start, end = gene["sequence_id"], int(gene["start"]), int(gene["end"])
        length = max(1, end - start)
        best, best_cov = None, 0
        for query, ts, te, cigar in alignments.get(sid, []):
            cov = max(0, min(te, end) - max(ts, start))
            if cov > best_cov:
                best, best_cov = (query, ts, te, cigar), cov
        row = {"sequence_id": sid, "start": start, "end": end, "label": gene.get("label") or gene.get("gene_name", ""), "covering_record": "",
               "status": "not_covered", "indel_net_bp": "", "indel_events": ""}
        if best and best_cov / length >= min_cov and best[3]:
            events = indels_in_window(best[3], best[1], start, end)
            net = sum(n for _p, n in events)
            row.update(covering_record=best[0], indel_net_bp=net, indel_events=len(events), status="intact" if net % 3 == 0 else "frameshift")
        out.append(row)
    return out


def summarise(rows):
    intact = sum(r["status"] == "intact" for r in rows)
    shifted = sum(r["status"] == "frameshift" for r in rows)
    return {"genes": len(rows), "intact": intact, "frameshift": shifted, "rate": (intact / (intact + shifted)) if (intact + shifted) else None}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample", required=True)
    ap.add_argument("--tool", required=True)
    ap.add_argument("--paf", required=True)
    ap.add_argument("--amr-truth", default="", help="truth_amr.tsv (sequence_id, start, end, gene_name)")
    ap.add_argument("--features", default="", help="truth_features.tsv: the amr rows are used when there is no --amr-truth")
    ap.add_argument("--min-gene-coverage", type=float, default=0.90)
    ap.add_argument("--min-alignment-length", type=int, default=1)
    ap.add_argument("--min-alignment-identity", type=float, default=0.0)
    ap.add_argument("--min-alignment-mapq", type=int, default=0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.amr_truth and Path(args.amr_truth).is_file():
        genes = valid_intervals(require_columns(read_tsv_rows(args.amr_truth), ("sequence_id", "start", "end"), "the amr truth table"), "the amr truth table")[0]
    elif args.features and Path(args.features).is_file():
        features = valid_intervals(require_columns(read_tsv_rows(args.features), ("sequence_id", "start", "end", "feature_type"), "the features table"),
                                   "the features table")[0]
        genes = [r for r in features if r.get("feature_type") == "amr"]
    else:
        sys.exit("ERROR: give --amr-truth or --features")
    alignments = defaultdict(list)
    for row in read_guarded("the prediction's PAF", lambda: list(iter_paf(args.paf, strict=True))):
        block = row["block_length"] or 0
        identity = (row["matches"] / block) if block else 0.0
        cigar = next((t[5:] for t in row["tags"] if t.startswith("cg:Z:")), "")
        if row["mapq"] < args.min_alignment_mapq or block < args.min_alignment_length or identity < args.min_alignment_identity:
            continue
        alignments[row["tname"]].append((row["qname"], row["tstart"], row["tend"], cigar))
    rows = classify(genes, alignments, args.min_gene_coverage)
    for r in rows:
        r.update(sample=args.sample, tool=args.tool)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    s = summarise(rows)
    sys.stderr.write(f"[amr_gene_integrity] {args.sample}/{args.tool}: {s['frameshift']} frameshifted and {s['intact']} intact of {s['genes']} gene cop(ies)\n")


if __name__ == "__main__":
    main()
