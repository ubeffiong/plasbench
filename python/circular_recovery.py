#!/usr/bin/env python3
"""
circular_recovery.py -- did the tool return each truth plasmid as ONE record, and did it say that record is closed? (descriptive; never ranks a tool)

Per truth plasmid:
  single_record      one predicted record aligns over at least --min-coverage (0.95) of the plasmid, and that record is no more than --max-length-ratio (1.05) times the
                     plasmid's length (a record that also carries other sequence is not "the plasmid")
  topology_reported  the tool wrote a topology flag in a FASTA header (`circular=true|false`, or `circular=Y|N`) for any predicted record at all; without one the question
                     "did it call this closed?" has no answer and is left blank, never counted as no
  record_circular    yes / no for the covering record, blank when the tool reports no topology
  truth_circular     yes / no from --circularity (circularity_manifest.tsv or the truth_read_support closure), blank when the truth topology is not recorded

`circular_recovery` = plasmids that are truth-circular, returned as one record AND flagged circular, over the truth-circular plasmids; blank unless the tool reports topology
and the truth topology is recorded. `single_record_rate` (no topology needed) = plasmids returned as one record over all truth plasmids; blank with no truth plasmid.
Alignment filters are the scorer's, through score_plasmids.parse_paf_intervals. Nothing here changes a score or a rank. Standard library only.
"""

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_plasmids as sp  # noqa: E402
from plasbench_common import read_guarded, read_tsv_rows, union_length  # noqa: E402

FIELDS = ["sample", "tool", "sequence_id", "length", "truth_circular", "single_record", "covering_record", "record_length", "coverage", "topology_reported", "record_circular"]
TOPOLOGY = re.compile(r"\bcircular=(true|false|y|n|yes|no)\b", re.IGNORECASE)


def read_headers(path):
    """{record id: header} for a FASTA file (first token is the id)."""
    headers = {}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(">"):
                text = line[1:].strip()
                headers[text.split()[0] if text else ""] = text
    return headers


def circular_flag(header):
    """'yes', 'no' or '' from a `circular=` token of a FASTA header."""
    match = TOPOLOGY.search(header or "")
    if not match:
        return ""
    return "yes" if match.group(1).lower() in ("true", "y", "yes") else "no"


def clipped_bp(intervals, start, end):
    """Bases of [start, end) covered by the union of the (s, e) intervals."""
    return union_length((max(s, start), min(e, end)) for s, e in intervals)


def topology_from_rows(rows):
    """{sequence_id: yes|no} from circularity_manifest.tsv (`is_circular`) or truth_read_support.tsv (`junction_status`: only `supported` is yes, only `not_supported` is no;
    anything else leaves the topology unrecorded)."""
    topo = {}
    for r in rows:
        if "is_circular" in r:
            topo[r["sequence_id"]] = "yes" if (r.get("is_circular") or "").lower() in ("yes", "true", "y") else "no"
        elif r.get("junction_status") == "supported":
            topo[r["sequence_id"]] = "yes"
        elif r.get("junction_status") == "not_supported":
            topo[r["sequence_id"]] = "no"
    return topo


def classify(plasmids, covered_by_query, pred_lengths, headers, truth_circular, min_cov, max_ratio):
    """plasmids: {id: length}. covered_by_query: target -> [(query, start, end)]. One row per truth plasmid."""
    reports = any(circular_flag(h) for h in headers.values())
    out = []
    for sid, length in plasmids.items():
        per_query = defaultdict(list)
        for query, qs, qe in covered_by_query.get(sid, []):
            per_query[query].append((qs, qe))
        best, best_bp = "", 0
        for query, spans in per_query.items():
            bp = clipped_bp(spans, 0, length)
            if bp > best_bp:
                best, best_bp = query, bp
        cov = best_bp / length if length else 0.0
        rec_len = pred_lengths.get(best, 0) if best else 0
        single = bool(best) and cov >= min_cov and rec_len <= max_ratio * length
        row = {"sequence_id": sid, "length": length, "truth_circular": truth_circular.get(sid, ""), "single_record": "yes" if single else "no",
               "covering_record": best if single else "", "record_length": rec_len if single else "", "coverage": round(cov, 4),
               "topology_reported": "yes" if reports else "no", "record_circular": ""}
        if single and reports:
            row["record_circular"] = circular_flag(headers.get(best, "")) or "no"
        out.append(row)
    return out


def summarise(rows):
    n = len(rows)
    single = sum(r["single_record"] == "yes" for r in rows)
    known = [r for r in rows if r["truth_circular"] == "yes"]
    reports = any(r["topology_reported"] == "yes" for r in rows)
    rate = None
    if known and reports:
        rate = sum(r["single_record"] == "yes" and r["record_circular"] == "yes" for r in known) / len(known)
    return {"plasmids": n, "single_record": single, "single_record_rate": (single / n) if n else None, "circular_recovery": rate}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample", required=True)
    ap.add_argument("--tool", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--paf", required=True)
    ap.add_argument("--pred-fasta", required=True)
    ap.add_argument("--circularity", default="", help="circularity_manifest.tsv (sequence_id, is_circular); without it the truth topology is not recorded")
    ap.add_argument("--min-coverage", type=float, default=0.95)
    ap.add_argument("--max-length-ratio", type=float, default=1.05)
    ap.add_argument("--min-alignment-length", type=int, default=1)
    ap.add_argument("--min-alignment-identity", type=float, default=0.0)
    ap.add_argument("--min-alignment-mapq", type=int, default=0)
    ap.add_argument("--min-alignment-query-coverage", type=float, default=0.0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    truth, _, _ = read_guarded("the truth table", sp.read_truth, args.truth)
    plasmids = {sid: length for sid, (mol, length) in truth.items() if mol == "PLASMID"}
    pred_lengths = read_guarded("the predicted FASTA", sp.read_fasta_lengths, args.pred_fasta) if Path(args.pred_fasta).stat().st_size else {}
    covered = read_guarded("the prediction's PAF", sp.parse_paf_intervals, args.paf, truth, pred_lengths, args.min_alignment_length, args.min_alignment_identity,
                           args.min_alignment_mapq, args.min_alignment_query_coverage)[5] if pred_lengths else {}
    headers = read_headers(args.pred_fasta) if pred_lengths else {}
    topo = {}
    if args.circularity and Path(args.circularity).is_file():
        topo = topology_from_rows(read_tsv_rows(args.circularity))
    rows = classify(plasmids, covered, pred_lengths, headers, topo, args.min_coverage, args.max_length_ratio)
    for r in rows:
        r.update(sample=args.sample, tool=args.tool)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    s = summarise(rows)
    sys.stderr.write(f"[circular_recovery] {args.sample}/{args.tool}: {s['single_record']} of {s['plasmids']} truth plasmid(s) returned as one record\n")


if __name__ == "__main__":
    main()
