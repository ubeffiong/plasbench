#!/usr/bin/env python3
"""Globally optimal predicted-bin versus true-plasmid matching from PAF.

Eligible edges require truth-plasmid completeness and predicted-bin purity. The
one-to-one assignment maximises total aligned plasmid bases with a Hungarian
maximum-weight bipartite match; it is not a greedy overlap heuristic.

Two further outputs implement the benchmark's headline and secondary
endpoints (docs/METHODS.md, "Endpoints"):

* Length-weighted binning precision / recall / F1 (lw_bin_*). A second,
  UNGATED Hungarian match pairs every predicted bin with at most one truth
  plasmid, maximising aligned plasmid bases. recall = bases placed in the
  correct (matched) bin / total truth-plasmid bases; precision = those same
  bases / all bases the tool's bins align to the reference (chromosome,
  other plasmids and unmatched bins all count against it). Unlike the
  count-based bin_f1, a tiny correct bin cannot outweigh a large plasmid.
* Correct Plasmid Reconstruction (CPRR, per truth plasmid, --cprr-out): a
  plasmid is correctly reconstructed only if it is identified (matched to a
  bin), covered to --cprr-min-coverage, dominates its bin to
  --cprr-min-share (no chromosome contamination or merged plasmids), is not
  split (no other bin holds >= --split-threshold of it), and -- only where
  base-level comparison is valid -- its matched alignments reach
  --cprr-min-identity. The identity criterion is reported separately so the
  aggregate can drop it for truth polished with the benchmark's own reads.
"""
import argparse
import csv
import math
import os
import sys
from collections import defaultdict
from plasbench_common import (  # noqa: E402
    merge_intervals, interval_overlap_bp as overlap, iter_paf, paf_identity, CPRR_SWEEP_THRESHOLDS, union_length, read_bin_membership, iter_fasta,
    read_truth_split, query_coverage_filter,
)
from matching import max_weight_matching  # noqa: E402
import repeat_resolution  # noqa: E402


def read_truth(path):
    """(plasmid id -> length, chromosome id -> length), with the scorer's validation."""
    return read_truth_split(path)


def read_bins(path):
    return read_bin_membership(path)


def merge(intervals):
    """Covered length of the union of [start, stop) intervals; empty or reversed ones count 0."""
    return union_length(intervals)


def chromosome_bases(intervals):
    """{bin: chromosome bases it covers} from {(bin, chromosome sequence): intervals}. The union is taken per sequence and then
    summed: intervals on two chromosomes that happen to share coordinates are different bases."""
    total = defaultdict(int)
    for (bin_id, _), values in intervals.items():
        total[bin_id] += merge(values)
    return dict(total)


def resolved_binning(resolution, membership, plasmid_intervals, chromosome_intervals, plasmids, chromosomes, all_bins):
    """Length-weighted binning F1 with the predicted bases the registered filters leave out resolved (repeat_resolution.py):
    (lower, upper, strict) F1, strict also charging bases with no placement at all."""
    results = {}
    for bound in ("lower", "upper"):
        plasmid = {key: list(values) for key, values in plasmid_intervals.items()}
        chromosome = {key: list(values) for key, values in chromosome_intervals.items()}
        for record, added in resolution[bound].items():
            if record not in membership:
                continue
            for target, start, end in added:
                store = plasmid if target in plasmids else chromosome
                store.setdefault((membership[record], target), []).append((start, end))
        overlaps = {key: merge(values) for key, values in plasmid.items()}
        mapped = defaultdict(int, chromosome_bases(chromosome))
        for (bin_id, _), bp in overlaps.items():
            mapped[bin_id] += bp
        results[bound] = (length_weighted_binning(overlaps, plasmids, {b: mapped[b] for b in all_bins}, all_bins), sum(mapped.values()))
    low, mapped_total = results["lower"]
    strict = None
    if low["recall"] is not None:
        correct = sum(bp for _, _, bp in low["matched"])
        denominator = mapped_total + resolution["counts"]["noalignment_pred_bp"]
        precision = safe_div(correct, denominator)
        strict = 2 * precision * low["recall"] / (precision + low["recall"]) if precision + low["recall"] else 0.0
    return low["f1"], results["upper"][0]["f1"], strict


def maximum_weight(edges, bins_list, plasmids_list):
    """Maximum-weight one-to-one bin <-> plasmid assignment: [(bin, plasmid, aligned bp)].

    The shared rectangular Hungarian (matching.py). It replaced a square O(max(B, P)^3)
    solver here; the optimum is the same, at a fraction of the cost when a tool emits
    many bins (docs/PERFORMANCE_AUDIT.md).
    """
    return max_weight_matching(edges, bins_list, plasmids_list)


def bin_ambiguity(path, membership, plasmids, chromosomes, min_length=1, min_identity=0.0,
                   min_mapq=0, min_query_coverage=0.0):
    """Return secondary-map plasmid/chromosome ambiguity bp per predicted bin."""
    if not path:
        return {}
    by_query = defaultdict(lambda: defaultdict(list))
    passing = []
    # Secondary rows are KEPT here on purpose: this PAF is the all-mapping one and the
    # secondary placements are exactly what the ambiguity measure counts.
    for row in iter_paf(path, label="ambiguity PAF"):
        if row["qname"] not in membership: continue
        # No MAPQ filter here: a sequence placed on several molecules has MAPQ 0, and that is exactly what this measure reports.
        if row["block_length"] < min_length or paf_identity(row["matches"], row["block_length"]) < min_identity: continue
        passing.append(row)
    for row in query_coverage_filter(passing, min_query_coverage):
        start, stop = sorted((row["qstart"], row["qend"]))
        target = row["tname"]
        if target in plasmids: by_query[row["qname"]]["PLASMID"].append((start, stop))
        elif target in chromosomes: by_query[row["qname"]]["CHROMOSOME"].append((start, stop))
    by_bin = defaultdict(int)
    for query, types in by_query.items():
        if types["PLASMID"] and types["CHROMOSOME"]:
            by_bin[membership[query]] += overlap(merge_intervals(types["PLASMID"]), merge_intervals(types["CHROMOSOME"]))
    return by_bin


def safe_div(a, b):
    return a / b if b else 0.0


def blank_none(value):
    """4-decimal text, or "" for an undefined value (never "0.0000" for something that is undefined)."""
    return "" if value is None else f"{value:.4f}"


def bp_entropy(weights_by_label):
    """Shannon entropy (natural log) of a discrete bp-weighted distribution."""
    total = sum(weights_by_label.values())
    if total <= 0:
        return 0.0
    entropy = 0.0
    for weight in weights_by_label.values():
        if weight <= 0:
            continue
        p = weight / total
        entropy -= p * math.log(p)
    return entropy


def _contingency(overlaps, plasmids, chromosome_bp):
    """(rows, singleton_bp) of the bp-weighted contingency table the clustering metrics use.

    rows: {bin: {truth class: bp}} for every real bin (truth classes are the true plasmids plus a virtual "CHROMOSOME" for chromosome bp a bin wrongly claims).
    singleton_bp: {plasmid: bp} for true-plasmid bases NO bin covers. Each such base is a prediction cluster of its own (a "noise point"): it was not placed with
    anything. The earlier version put all missed bases of one run in a single "__unassigned__" cluster, so exactly one wholly missed plasmid formed a cluster that
    matched that plasmid one-to-one and scored a PERFECT NMI, VI and ARI (the 17 November audit's fixture: two exact bins and one missed plasmid gave 1.0, 0.0, 1.0),
    contradicting the documented rule that unassigned sequence is penalised.
    """
    rows = defaultdict(lambda: defaultdict(int))
    claimed = defaultdict(int)
    for (bin_id, plasmid), bp in overlaps.items():
        if bp > 0:
            rows[bin_id][plasmid] += bp
            claimed[plasmid] += bp
    for bin_id, bp in chromosome_bp.items():
        if bp > 0:
            rows[bin_id]["CHROMOSOME"] += bp
    singleton_bp = {plasmid: length - claimed.get(plasmid, 0) for plasmid, length in plasmids.items() if length - claimed.get(plasmid, 0) > 0}
    return rows, singleton_bp


def clustering_agreement(overlaps, plasmids, chromosome_bp, all_bins):
    """NMI and Variation of Information over a deliberately scoped bp-weighted contingency table -- NOT just the matched-pair bins the Hungarian assignment picked, so a
    tool that over-merges everything into one bin, or leaves plasmid sequence completely unassigned, is actually penalized here rather than invisible to it.

    Rows (predicted clusters): every real bin, plus one singleton cluster per UNASSIGNED true-plasmid base (see _contingency: sequence that no bin covers was placed
    with nothing). Columns (truth clusters): every true plasmid, plus a virtual "CHROMOSOME" column for chromosome bp a bin wrongly claims.

    Deliberately excluded: chromosome bp that no bin ever claims. That is the correct, desired outcome for most of a bacterial genome, not a clustering decision;
    including it would swamp the table with a huge true-negative mass (matches the precision/recall/f1 above, which are computed only over bins and plasmids).

    The singleton terms are added analytically (a missed plasmid of m bases adds m clusters of size 1), so a megabase miss costs no memory.
    Returns (nmi, vi), or (None, None) if the table is empty (no true plasmid bp and no wrongly-claimed chromosome bp at all).
    """
    rows, singleton_bp = _contingency(overlaps, plasmids, chromosome_bp)
    total = sum(sum(cols.values()) for cols in rows.values()) + sum(singleton_bp.values())
    if total <= 0:
        return None, None
    row_totals = {row: sum(cols.values()) for row, cols in rows.items()}
    col_totals = defaultdict(int)
    for cols in rows.values():
        for col, bp in cols.items():
            col_totals[col] += bp
    for plasmid, bp in singleton_bp.items():
        col_totals[plasmid] += bp
    singleton_total = sum(singleton_bp.values())
    log_total = math.log(total)
    h_row = -sum((r / total) * math.log(r / total) for r in row_totals.values() if r > 0) + (singleton_total / total) * log_total
    h_col = -sum((c / total) * math.log(c / total) for c in col_totals.values() if c > 0)
    mutual_information = 0.0
    for row, cols in rows.items():
        for col, bp in cols.items():
            if bp > 0:
                p_joint = bp / total
                mutual_information += p_joint * math.log(p_joint / ((row_totals[row] / total) * (col_totals[col] / total)))
    for plasmid, bp in singleton_bp.items():
        # each base is its own row (p_row = 1/total), so its term is (1/total) * log(1 / p_col), summed over its bp
        mutual_information += (bp / total) * math.log(total / col_totals[plasmid])
    # Normalization: arithmetic mean of the two entropies (scikit-learn's default). Both sides a single point mass: perfect by construction; only one side:
    # no information can be shared, NMI 0 by convention (matches scikit-learn).
    if h_row <= 1e-12 and h_col <= 1e-12:
        nmi = 1.0
    elif h_row <= 1e-12 or h_col <= 1e-12:
        nmi = 0.0
    else:
        nmi = max(0.0, min(1.0, 2 * mutual_information / (h_row + h_col)))
    vi = max(0.0, h_row + h_col - 2 * mutual_information)
    return nmi, vi


def adjusted_rand(overlaps, plasmids, chromosome_bp):
    """Base-pair-weighted Adjusted Rand Index over the same contingency table clustering_agreement() uses. Each base is an item, so pair counts are C(n, 2) of base
    counts; unassigned true-plasmid bases are singleton clusters (they pair with nothing, which counts against the tool). None when undefined (fewer than two bases, or
    a degenerate table where expected == maximum)."""
    rows, singleton_bp = _contingency(overlaps, plasmids, chromosome_bp)

    def pairs(n):
        return n * (n - 1) / 2

    total = sum(sum(c.values()) for c in rows.values()) + sum(singleton_bp.values())
    if total < 2:
        return None
    col_totals = defaultdict(int)
    for cols in rows.values():
        for col, bp in cols.items():
            col_totals[col] += bp
    for plasmid, bp in singleton_bp.items():
        col_totals[plasmid] += bp
    index = sum(pairs(bp) for cols in rows.values() for bp in cols.values())     # singleton clusters hold no pair
    row_sum = sum(pairs(sum(cols.values())) for cols in rows.values())
    col_sum = sum(pairs(bp) for bp in col_totals.values())
    expected = row_sum * col_sum / pairs(total)
    maximum = (row_sum + col_sum) / 2
    if maximum == expected:
        return None
    return (index - expected) / (maximum - expected)


def read_assembly_coverage(path, plasmids):
    """sequence_id -> bases of the plasmid covered by the assembly's plasmid contigs."""
    covered = {}
    if not path:
        return covered
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row.get("sequence_id") in plasmids:
                covered[row["sequence_id"]] = min(plasmids[row["sequence_id"]], int(row["assembly_covered_bp"]))
    return covered


OUTCOME_FIELDS = ["true_plasmid", "length", "best_bin", "best_bin_recall", "best_bin_precision",
                  "bins_holding_share", "merged_with", "contamination_fraction", "outcome"]
OUTCOMES = ("perfect", "fragmented", "merged", "fragmented_and_merged", "partial", "missed")


def plasmid_outcomes(overlaps, plasmids, total_mapped, chromosome_bp, perfect=0.95, fragment_share=0.20,
                     missed_recall=0.50):
    """One outcome per truth plasmid (scoring specification, WP1).

    best bin   the bin holding most of the plasmid's bases
    missed     best-bin recall < missed_recall (or no bin at all)
    fragmented another bin also holds >= fragment_share of the plasmid
    merged     the best bin also holds >= fragment_share of another truth plasmid
    perfect    best-bin recall and precision >= perfect, neither fragmented nor merged
    partial    anything else
    contamination_fraction = chromosome bases / all mapped bases of the best bin.
    """
    by_plasmid, by_bin = {}, {}
    for (bin_id, plasmid), bp in overlaps.items():
        by_plasmid.setdefault(plasmid, {})[bin_id] = bp
        by_bin.setdefault(bin_id, {})[plasmid] = bp
    rows = []
    for plasmid in sorted(plasmids):
        length = plasmids[plasmid]
        bins = by_plasmid.get(plasmid, {})
        if not bins:
            rows.append({"true_plasmid": plasmid, "length": length, "best_bin": "", "best_bin_recall": "0.0000",
                         "best_bin_precision": "", "bins_holding_share": 0, "merged_with": "",
                         "contamination_fraction": "", "outcome": "missed"})
            continue
        best = max(bins, key=lambda b: (bins[b], b))
        recall = safe_div(bins[best], length)
        precision = safe_div(bins[best], total_mapped.get(best, 0))
        holding = sorted(b for b, bp in bins.items() if safe_div(bp, length) >= fragment_share)
        others = sorted(p for p, bp in by_bin.get(best, {}).items()
                        if p != plasmid and safe_div(bp, plasmids[p]) >= fragment_share)
        fragmented, merged = len(holding) > 1, bool(others)
        if recall < missed_recall:
            outcome = "missed"
        elif fragmented and merged:
            outcome = "fragmented_and_merged"
        elif fragmented:
            outcome = "fragmented"
        elif merged:
            outcome = "merged"
        elif recall >= perfect and precision >= perfect:
            outcome = "perfect"
        else:
            outcome = "partial"
        rows.append({"true_plasmid": plasmid, "length": length, "best_bin": best,
                     "best_bin_recall": f"{recall:.4f}", "best_bin_precision": f"{precision:.4f}",
                     "bins_holding_share": len(holding), "merged_with": ",".join(others),
                     "contamination_fraction": f"{safe_div(chromosome_bp.get(best, 0), total_mapped.get(best, 0)):.4f}",
                     "outcome": outcome})
    return rows


CPRR_FIELDS = ["true_plasmid", "length", "matched_bin", "coverage", "bin_share", "identity",
               "split", "identified", "coverage_ok", "share_ok", "not_split", "identity_ok",
               "correct_without_identity", "correct"]


def unaligned_in_bins(pred_fasta, membership, query_aligned):
    """Bases of every binned contig that align to no truth sequence, or None when the predicted sequences were not given.

    The bin scores above count only aligned bases, so sequence that cannot align (contamination, a plasmid the truth lacks, assembly junk)
    costs a bin nothing. This is the amount that went uncounted; python/score_bins.py reports it beside the headline, never inside it.
    """
    if not pred_fasta or not os.path.exists(pred_fasta):
        return None
    total = 0
    for name, _, sequence in iter_fasta(pred_fasta, set(membership)):
        total += max(0, len(sequence) - merge(query_aligned.get(name, [])))
    return total


def length_weighted_binning(overlaps, plasmids, total_mapped, all_bins):
    """Length-weighted binning precision/recall/F1 from an ungated Hungarian match."""
    matched = maximum_weight(dict(overlaps), sorted(all_bins), sorted(plasmids))
    correct_bp = sum(bp for _, _, bp in matched)
    truth_bp = sum(plasmids.values())
    mapped_bp = sum(total_mapped.values())
    if not truth_bp:
        # No true plasmid on this isolate (docs/METHODS.md, "Zero-true-plasmid isolates"): recall and F1 are 0/0, so they are undefined (None -> "").
        # A 0.0 would score a tool that correctly predicted nothing like one that failed. Precision is a real 0.0 when something was mapped
        # into a bin (nothing in it can be correct) and undefined when nothing was.
        return {"matched": matched, "precision": 0.0 if mapped_bp else None, "recall": None, "f1": None}
    precision = safe_div(correct_bp, mapped_bp)
    recall = safe_div(correct_bp, truth_bp)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"matched": matched, "precision": precision, "recall": recall, "f1": f1}


def correct_reconstruction(matched, overlaps, plasmids, total_mapped, identity_counts, fragments,
                           min_coverage, min_share, min_identity):
    """Per truth plasmid: does it meet every pre-specified CPRR criterion?"""
    by_plasmid = {plasmid: (bin_id, bp) for bin_id, plasmid, bp in matched}
    rows = []
    for plasmid in sorted(plasmids):
        length = plasmids[plasmid]
        bin_id, bp = by_plasmid.get(plasmid, ("", 0))
        coverage = safe_div(bp, length)
        share = safe_div(bp, total_mapped.get(bin_id, 0)) if bin_id else 0.0
        matches, block = identity_counts.get((bin_id, plasmid), (0, 0)) if bin_id else (0, 0)
        identity = safe_div(matches, block)
        split = len(fragments.get(plasmid, set()) - {bin_id}) > 0
        checks = {"identified": bool(bin_id), "coverage_ok": coverage >= min_coverage,
                  "share_ok": share >= min_share, "not_split": not split,
                  "identity_ok": identity >= min_identity}
        structural = all(checks[key] for key in ("identified", "coverage_ok", "share_ok", "not_split"))
        rows.append({
            "true_plasmid": plasmid, "length": length, "matched_bin": bin_id,
            "coverage": f"{coverage:.4f}", "bin_share": f"{share:.4f}", "identity": f"{identity:.4f}",
            "split": "yes" if split else "no",
            **{key: "yes" if value else "no" for key, value in checks.items()},
            "correct_without_identity": "yes" if structural else "no",
            "correct": "yes" if structural and checks["identity_ok"] else "no",
            # Unrounded values for the threshold sweep; not written to the TSV.
            "_coverage": coverage, "_share": share, "_identity_ok": checks["identity_ok"],
        })
    return rows


def cprr_sweep(rows, thresholds=CPRR_SWEEP_THRESHOLDS):
    """Correct-plasmid counts at each sweep threshold: (with identity, without identity).

    At threshold t a plasmid passes when it is identified, not split, and both its
    coverage and its bin share are >= t; the identity criterion is unchanged.
    """
    with_identity, without_identity = [], []
    for t in thresholds:
        passing = [r for r in rows if r["identified"] == "yes" and r["not_split"] == "yes"
                   and r["_coverage"] >= t and r["_share"] >= t]
        without_identity.append(len(passing))
        with_identity.append(sum(1 for r in passing if r["_identity_ok"]))
    return with_identity, without_identity


def collect_bin_intervals(path, membership, plasmids, chromosomes, min_length=1, min_identity=0.0, min_mapq=0, min_query_coverage=0.0):
    """The alignments the binning scores are built from, under one set of filters.

    Returns (plasmid intervals, chromosome intervals, identity counts, retained query intervals, secondary rows ignored). The scorer and the
    filter sweeps (rank_sensitivity.py) both use this function, so a sweep at the configured filters reproduces the recorded score.
    """
    plasmid_intervals, chromosome_intervals = defaultdict(list), defaultdict(list)
    identity_counts = defaultdict(lambda: [0, 0])  # (bin, plasmid) -> [matches, block length]
    query_aligned = defaultdict(list)  # predicted record -> retained query intervals on a truth sequence
    # Applies the same alignment-quality gate as score_plasmids.py (base-level
    # scoring), so a short, low-identity, or low-MAPQ placement that the base
    # score discards cannot still count toward bin completeness/purity.
    # Shared reader: a malformed row is dropped, counted and warned about once (AU-021).
    secondary_ignored = 0
    passing = []
    for paf_row in iter_paf(path, label="bin PAF"):
        if paf_row["qname"] not in membership: continue
        # Primary-only, as score_plasmids.py: a user-supplied PAF may hold secondary rows
        # (tp:A:S), which would let a repeat claim bases on several replicons (AU-048).
        if "tp:A:S" in paf_row["tags"]:
            secondary_ignored += 1
            continue
        if (paf_row["block_length"] < min_length or paf_identity(paf_row["matches"], paf_row["block_length"]) < min_identity
                or paf_row["mapq"] < min_mapq):
            continue
        passing.append(paf_row)
    for paf_row in query_coverage_filter(passing, min_query_coverage):
        qname, target = paf_row["qname"], paf_row["tname"]
        qlen, qstart, qend = paf_row["qlen"], paf_row["qstart"], paf_row["qend"]
        start, stop = paf_row["tstart"], paf_row["tend"]
        matches, block_length = paf_row["matches"], paf_row["block_length"]
        bin_id = membership[qname]
        # Same rule as score_plasmids.py: a target length that disagrees with the truth means
        # the PAF was made against a different reference, so refuse rather than score it (AU-048).
        truth_length = plasmids.get(target, chromosomes.get(target))
        if truth_length is not None and paf_row["tlen"] != truth_length:
            raise ValueError(f"PAF target length for '{target}' ({paf_row['tlen']}) disagrees with truth "
                             f"({truth_length})")
        if target in plasmids:
            identity_counts[(bin_id, target)][0] += matches
            identity_counts[(bin_id, target)][1] += block_length
        if target in plasmids or target in chromosomes:
            query_aligned[qname].append((max(0, min(qstart, qend)), min(qlen, max(qstart, qend))))
        if target in plasmids: plasmid_intervals[(bin_id, target)].append((max(0, start), min(plasmids[target], stop)))
        elif target in chromosomes: chromosome_intervals[(bin_id, target)].append((max(0, start), min(chromosomes[target], stop)))
    return plasmid_intervals, chromosome_intervals, identity_counts, query_aligned, secondary_ignored


def headline_binning_f1(paf, truth_path, bins_path, **filters):
    """lw_bin_f1 (the binning headline) re-matched under `filters`, or None when it is undefined (no true plasmid)."""
    plasmids, chromosomes = read_truth(truth_path)
    membership = read_bins(bins_path)
    plasmid_intervals, chromosome_intervals, *_ = collect_bin_intervals(paf, membership, plasmids, chromosomes, **filters)
    overlaps = {key: merge(value) for key, value in plasmid_intervals.items()}
    chromosome_bp = chromosome_bases(chromosome_intervals)
    mapped = defaultdict(int, chromosome_bp)
    for (bin_id, _), bp in overlaps.items():
        mapped[bin_id] += bp
    all_bins = set(membership.values())
    return length_weighted_binning(overlaps, plasmids, {b: mapped[b] for b in all_bins}, all_bins)["f1"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("truth", "paf", "bins", "out", "summary"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--threshold", type=float, default=.9, help="minimum truth-plasmid completeness")
    parser.add_argument("--min-bin-purity", type=float, default=.9, help="minimum plasmid bp / mapped bin bp")
    parser.add_argument("--split-threshold", type=float, default=.1)
    parser.add_argument("--ambiguity-paf", help="Optional all-mapping PAF for repeat-associated bin ambiguity.")
    parser.add_argument("--cprr-out", help="Per-truth-plasmid correct-reconstruction table (CPRR).")
    parser.add_argument("--outcomes-out", help="Per-truth-plasmid outcome table (perfect/fragmented/merged/missed).")
    parser.add_argument("--perfect-threshold", type=float, default=float(os.environ.get("PERFECT_THRESHOLD", 0.95)))
    parser.add_argument("--fragment-share", type=float, default=float(os.environ.get("FRAGMENT_SHARE", 0.20)))
    parser.add_argument("--missed-recall", type=float, default=float(os.environ.get("MISSED_RECALL", 0.50)))
    parser.add_argument("--assembly-coverage", help="contig_classification.py coverage table: per truth plasmid, bases "
                                                    "the assembly covers (assembly-aware binning recall).")
    parser.add_argument("--cprr-min-coverage", type=float, default=0.95,
                        help="CPRR: minimum fraction of the plasmid covered by its matched bin.")
    parser.add_argument("--cprr-min-share", type=float, default=0.95,
                        help="CPRR: minimum fraction of the matched bin's aligned bases that belong to this plasmid.")
    parser.add_argument("--cprr-min-identity", type=float, default=0.99,
                        help="CPRR: minimum alignment identity of the matched bin on the plasmid.")
    parser.add_argument("--min-alignment-length", type=int, default=1,
                        help="Minimum PAF block length retained for bin scoring (default: 1).")
    parser.add_argument("--min-alignment-identity", type=float, default=0.0,
                        help="Minimum PAF matches/block-length retained for bin scoring (default: 0).")
    parser.add_argument("--min-alignment-mapq", type=int, default=0,
                        help="Minimum PAF mapping quality retained for bin scoring (default: 0).")
    parser.add_argument("--min-alignment-query-coverage", type=float, default=0.0,
                        help="Minimum fraction of a predicted record that its alignments to one reference sequence cover together (default: 0).")
    parser.add_argument("--pred-fasta", help="The predicted sequences. With it, the bases of a bin's contigs that align to no truth "
                        "sequence are counted (bin_unaligned_bp) and a stricter length-weighted precision that charges them is written "
                        "(lw_bin_precision_strict). Without it those columns are blank, never 0.")
    args = parser.parse_args()
    if not 0 < args.threshold <= 1 or not 0 < args.min_bin_purity <= 1:
        raise SystemExit("ERROR: matching thresholds must be in (0, 1].")
    if (args.min_alignment_length < 1 or not 0 <= args.min_alignment_identity <= 1
            or args.min_alignment_mapq < 0 or not 0 <= args.min_alignment_query_coverage <= 1):
        raise SystemExit("ERROR: alignment thresholds must be min-length >= 1, "
                          "identity/query coverage in [0, 1], and MAPQ >= 0")
    plasmids, chromosomes = read_truth(args.truth)
    membership = read_bins(args.bins)
    plasmid_intervals, chromosome_intervals, identity_counts, query_aligned, secondary_ignored = collect_bin_intervals(
        args.paf, membership, plasmids, chromosomes, args.min_alignment_length, args.min_alignment_identity,
        args.min_alignment_mapq, args.min_alignment_query_coverage)
    if secondary_ignored:
        sys.stderr.write(f"[score_bins] ignored {secondary_ignored} secondary alignment row(s) (tp:A:S) "
                         f"in {args.paf}; scoring is primary-only.\n")
    overlaps = {key: merge(value) for key, value in plasmid_intervals.items()}
    plasmid_bp = defaultdict(int)
    for (bin_id, _), bp in overlaps.items(): plasmid_bp[bin_id] += bp
    chromosome_bp = chromosome_bases(chromosome_intervals)
    all_bins = set(membership.values())
    ambiguity_bp = bin_ambiguity(args.ambiguity_paf, membership, plasmids, chromosomes,
                                 args.min_alignment_length, args.min_alignment_identity,
                                 args.min_alignment_mapq, args.min_alignment_query_coverage)
    total_mapped = {bin_id: plasmid_bp[bin_id] + chromosome_bp.get(bin_id, 0) for bin_id in all_bins}
    purity = {bin_id: plasmid_bp[bin_id] / total_mapped[bin_id] if total_mapped[bin_id] else 0.0 for bin_id in all_bins}
    edges = {(bin_id, plasmid): bp for (bin_id, plasmid), bp in overlaps.items() if safe_div(bp, plasmids[plasmid]) >= args.threshold and purity[bin_id] >= args.min_bin_purity}
    matched = maximum_weight(edges, sorted(all_bins), sorted(plasmids))
    used_bins, used_plasmids = {item[0] for item in matched}, {item[1] for item in matched}
    fragments, merged = defaultdict(set), defaultdict(set)
    for (bin_id, plasmid), bp in overlaps.items():
        if safe_div(bp, plasmids[plasmid]) >= args.split_threshold:
            fragments[plasmid].add(bin_id); merged[bin_id].add(plasmid)
    splits = sum(len(value) - 1 for value in fragments.values() if len(value) > 1)
    merges = sum(len(value) - 1 for value in merged.values() if len(value) > 1)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["bin_id", "true_plasmid", "aligned_bp", "truth_completeness", "bin_purity", "chromosome_aligned_bp", "repeat_ambiguity_bp", "contamination_fraction", "match_status"])
        for bin_id, plasmid, bp in matched:
            writer.writerow([bin_id, plasmid, bp, f"{safe_div(bp, plasmids[plasmid]):.4f}", f"{purity[bin_id]:.4f}", chromosome_bp.get(bin_id, 0), ambiguity_bp.get(bin_id, 0), f"{1 - purity[bin_id]:.4f}", "matched"])
        for bin_id in sorted(all_bins - used_bins): writer.writerow([bin_id, "", 0, "", f"{purity[bin_id]:.4f}", chromosome_bp.get(bin_id, 0), ambiguity_bp.get(bin_id, 0), f"{1 - purity[bin_id]:.4f}", "unmatched_bin"])
        for plasmid in sorted(set(plasmids) - used_plasmids): writer.writerow(["", plasmid, 0, "", "", "", "", "", "missed_plasmid"])
    if plasmids:
        # Nothing binned: precision is undefined (blank), as score_plasmids.py leaves it when nothing was predicted; recall is 0 and so is F1 (audit AU-048).
        precision = len(matched) / len(all_bins) if all_bins else None; recall = len(matched) / len(plasmids)
        f1 = (2 * precision * recall / (precision + recall) if precision + recall else 0.0) if precision is not None else 0.0
    else:  # no true plasmid: same undefined-not-zero rule as the length-weighted metrics above
        precision, recall, f1 = (0.0 if all_bins else None), None, None
    total_bp, chromosome_total = sum(total_mapped.values()), sum(chromosome_bp.values())
    # Supplementary to bin_f1/split_events/merge_events/contamination_fraction
    # above -- never a replacement for them. "" (not 0) when the contingency
    # table is empty (no true plasmid bp and nothing wrongly claimed as
    # plasmid), matching this file's existing availability-aware convention.
    nmi, vi = clustering_agreement(overlaps, plasmids, chromosome_bp, all_bins)
    lw = length_weighted_binning(overlaps, plasmids, total_mapped, all_bins)
    unaligned_bp, strict = unaligned_in_bins(args.pred_fasta, membership, query_aligned), {"precision": None, "f1": None}
    if unaligned_bp is not None:
        correct_bp = sum(bp for _, _, bp in lw["matched"])
        strict_denominator = sum(total_mapped.values()) + unaligned_bp
        strict["precision"] = safe_div(correct_bp, strict_denominator) if strict_denominator or lw["recall"] is not None else None
        p_s, r_s = strict["precision"], lw["recall"]
        if p_s is not None and r_s is not None:  # undefined when there is no true plasmid (r_s is None) or nothing was binned on such an isolate
            strict["f1"] = 2 * p_s * r_s / (p_s + r_s) if p_s + r_s else 0.0
    resolved = (None, None, None)
    if args.ambiguity_paf and args.pred_fasta and os.path.exists(args.pred_fasta):
        lengths = {name: len(sequence) for name, _, sequence in iter_fasta(args.pred_fasta, set(membership))}
        molecules = {**{name: ("PLASMID", length) for name, length in plasmids.items()},
                     **{name: ("CHROMOSOME", length) for name, length in chromosomes.items()}}
        covered_by_record = defaultdict(list)
        for store in (plasmid_intervals, chromosome_intervals):
            for (bin_id, target), values in store.items():
                covered_by_record[target].extend((bin_id, start, end) for start, end in values)
        resolution = repeat_resolution.resolve(args.paf, args.ambiguity_paf, molecules, lengths, covered_by_record,
                                               args.min_alignment_length, args.min_alignment_identity,
                                               args.min_alignment_mapq, args.min_alignment_query_coverage)
        if resolution is not None:
            resolved = resolved_binning(resolution, membership, plasmid_intervals, chromosome_intervals, plasmids, chromosomes, all_bins)
    ari = adjusted_rand(overlaps, plasmids, chromosome_bp)
    # Assembly-aware recall: the denominator is the plasmid length the assembly
    # actually covers, so a tool is not blamed for bases no contig contains.
    assembly_covered = read_assembly_coverage(args.assembly_coverage, plasmids)
    lw_recall_assembly = lw_f1_assembly = None
    if assembly_covered:
        reachable = sum(assembly_covered.values())
        correct_bp = sum(bp for _, _, bp in lw["matched"])
        lw_recall_assembly = min(1.0, safe_div(correct_bp, reachable)) if reachable else None
        if lw_recall_assembly is not None and lw["precision"] is not None:
            p = lw["precision"]
            lw_f1_assembly = 2 * p * lw_recall_assembly / (p + lw_recall_assembly) if p + lw_recall_assembly else 0.0
    cprr_rows = correct_reconstruction(lw["matched"], overlaps, plasmids, total_mapped, identity_counts,
                                       fragments, args.cprr_min_coverage, args.cprr_min_share,
                                       args.cprr_min_identity)
    if args.cprr_out:
        with open(args.cprr_out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
            writer.writerow(CPRR_FIELDS)
            for row in cprr_rows:
                writer.writerow([row[field] for field in CPRR_FIELDS])
    outcomes = plasmid_outcomes(overlaps, plasmids, total_mapped, chromosome_bp, args.perfect_threshold,
                                args.fragment_share, args.missed_recall)
    if args.outcomes_out:
        with open(args.outcomes_out, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=OUTCOME_FIELDS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(outcomes)
    outcome_counts = {name: sum(row["outcome"] == name for row in outcomes) for name in OUTCOMES}
    cprr_total = len(cprr_rows)
    cprr_correct = sum(row["correct"] == "yes" for row in cprr_rows)
    cprr_correct_no_identity = sum(row["correct_without_identity"] == "yes" for row in cprr_rows)
    sweep_with, sweep_without = cprr_sweep(cprr_rows)
    with open(args.summary, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["bin_precision", "bin_recall", "bin_f1", "matched_bins", "unmatched_bins", "missed_plasmids", "split_events", "merge_events", "contaminated_bins", "chromosome_aligned_bp", "repeat_ambiguity_bp", "bin_total_mapped_bp", "contamination_fraction", "nmi", "variation_of_information",
                         "lw_bin_precision", "lw_bin_recall", "lw_bin_f1",
                         "cprr_plasmids", "cprr_correct", "cprr_correct_without_identity",
                         "bin_ari", "lw_bin_recall_assembly_aware", "lw_bin_f1_assembly_aware",
                         "bin_unaligned_bp", "bin_unaligned_fraction", "lw_bin_precision_strict", "lw_bin_f1_strict",
                         "lw_bin_f1_resolved_lower", "lw_bin_f1_resolved_upper", "lw_bin_f1_resolved_strict"]
                        + [f"outcome_{name}" for name in OUTCOMES]
                        + ["cprr_sweep_correct", "cprr_sweep_correct_without_identity"])
        writer.writerow([blank_none(precision), blank_none(recall), blank_none(f1), len(matched), len(all_bins - used_bins), len(set(plasmids) - used_plasmids), splits, merges, sum(chromosome_bp.get(bin_id, 0) > 0 for bin_id in all_bins), chromosome_total, sum(ambiguity_bp.values()), total_bp, f"{chromosome_total / total_bp if total_bp else 0.0:.4f}", f"{nmi:.4f}" if nmi is not None else "", f"{vi:.4f}" if vi is not None else "",
                         blank_none(lw["precision"]), blank_none(lw["recall"]), blank_none(lw["f1"]),
                         cprr_total, cprr_correct, cprr_correct_no_identity,
                         f"{ari:.4f}" if ari is not None else "",
                         f"{lw_recall_assembly:.4f}" if lw_recall_assembly is not None else "",
                         f"{lw_f1_assembly:.4f}" if lw_f1_assembly is not None else "",
                         unaligned_bp if unaligned_bp is not None else "",
                         f"{safe_div(unaligned_bp, total_bp + unaligned_bp):.4f}" if unaligned_bp is not None else "",
                         f"{strict['precision']:.4f}" if strict["precision"] is not None else "",
                         f"{strict['f1']:.4f}" if strict["f1"] is not None else ""]
                        + [f"{value:.4f}" if value is not None else "" for value in resolved]
                        + [outcome_counts[name] for name in OUTCOMES]
                        # Comma-separated counts, one per CPRR_SWEEP_THRESHOLDS value (0.80..0.99).
                        + [",".join(map(str, sweep_with)), ",".join(map(str, sweep_without))])
    shown = lambda value: blank_none(value) or "undefined"
    print(f"bin precision={shown(precision)} bin recall={shown(recall)} bin f1={shown(f1)} matches={len(matched)} "
          f"lw_bin_f1={shown(lw['f1'])} cprr={cprr_correct}/{cprr_total}")


if __name__ == "__main__": main()
