#!/usr/bin/env python3
"""
score_plasmids.py  --  base-level scoring of plasmid-reconstruction predictions.

Idea (one metric that works for every tool):
  * The COMPLETE (long-read) assembly is ground truth. Every base of every
    reference sequence is labelled PLASMID or CHROMOSOME (from the NCBI
    sequence report -> truth.tsv).
  * A tool under test emits a FASTA of the sequence it *thinks* is plasmid.
  * We map that predicted-plasmid FASTA back onto the reference with minimap2
    (PAF). Every reference base covered by a predicted-plasmid alignment is a
    base the tool "claimed" as plasmid.
  * Confusion matrix over reference bases (positive class = PLASMID):
        TP = reference PLASMID bases covered by prediction
        FP = reference CHROMOSOME bases covered by prediction
        FN = reference PLASMID bases NOT covered by prediction
    precision = TP / (TP + FP)
    recall    = TP / (TP + FN)   (a.k.a. completeness)
    f1        = harmonic mean

This reduces classification tools (Platon, mob_recon) and re-assembly tools
(plasmidSPAdes, gplas) to the SAME comparable metric, because everything is
projected onto the reference.

Predicted-plasmid bases that do not map to the reference at all are reported
separately as `unmapped_pred_bp` (likely mis-assembly / contamination); bases
that DO map, but only to a reference sequence absent from --truth (e.g. a
contig the sequence report never classified), are reported separately again
as `off_truth_pred_bp`. Neither is counted as FP, to keep the core metric
defensible.

Inputs
------
--truth   TSV with header: sequence_id  molecule_type  length
          molecule_type must be PLASMID or CHROMOSOME (case-insensitive).
--paf     minimap2 PAF: predicted-plasmid FASTA (query) vs reference (target).
          If the tool predicted nothing, pass an empty file (0 bytes).
--sample  sample id string (for the output row)
--tool    tool name string (for the output row)
--pred-fasta  predicted-plasmid FASTA, used to measure unaligned query bases.
--out     output TSV path (one row appended; header written if new)

Only the Python standard library is used. No third-party dependencies.
"""

import argparse
import bisect
import math
import os
import sys
from collections import defaultdict

from plasbench_common import interval_overlap_bp as overlap_bp, merge_intervals as _merge_intervals  # noqa: E402


from plasbench_common import read_truth_table as read_truth  # noqa: E402,F401  (moved to the shared module)
from plasbench_common import read_fasta_length_map, paf_identity, iter_paf, query_coverage_filter  # noqa: E402
import repeat_resolution  # noqa: E402


def read_fasta_lengths(path):
    """Return FASTA record id -> length, rejecting ambiguous duplicate ids and empty headers."""
    return read_fasta_length_map(path)


def parse_paf_intervals(path, truth, pred_lengths, min_length=1, min_identity=0.0, min_mapq=0,
                        min_query_coverage=0.0, min_contig_length=0):
    """
    Parse PAF, keep one row per (query, target alignment), and collect covered
    intervals ON THE TARGET (reference) as 0-based half-open [start, end).

    Returns:
      covered: dict target_id -> list of (start, end)
      unmapped_pred_bp: predicted query bases with NO retained alignment at all
      off_truth_pred_bp: predicted query bases whose only retained alignment(s)
          land on a reference sequence absent from --truth. These are not
          scorable either way (not FP: never in truth; not TP/FN: not
          plasmid) and are reported separately from unmapped_pred_bp, since a
          record aligning outside the truth set is a different failure mode
          from one that does not align at all (e.g. a reference contig the
          sequence report never classified).
      mapped_pred_bp: predicted query bases aligned to a truth-labelled target
      covered_by_query: dict target_id -> list of (query_id, start, end), the
          same retained truth-labelled alignments as `covered` but additionally
          tagged with which predicted record each interval came from. Unused by
          the point-estimate score() below; it exists so a PR-curve sweep (see
          filter_covered_by_qname/sweep_thresholds) can recompute coverage for
          an arbitrary subset of records without re-parsing the PAF or
          duplicating this function's alignment-filtering logic.
    """
    covered = defaultdict(list)
    covered_by_query = defaultdict(list)
    query_covered = defaultdict(list)
    query_off_truth = defaultdict(list)

    # secondary_alignment_ignored is deliberately not a scores.tsv column; it only
    # drives the warning below, so the output schema is unchanged.
    counters = {"alignment_total": 0, "alignment_retained": 0, "filtered_alignment_count": 0,
                "secondary_alignment_ignored": 0}
    if os.path.getsize(path) == 0:
        return covered, sum(pred_lengths.values()), 0, 0, counters, covered_by_query

    passing = []      # rows that meet the per-row filters; query coverage is judged over them together
    # Shared strict reader (AU-021): a short or non-integer row raises ValueError, as before.
    # The reader parses every row, so a secondary row (tp:A:S) with damaged numbers now
    # raises too instead of being skipped unread; valid input is scored identically.
    for row in iter_paf(path, strict=True):
        # The scoring PAF is produced with --secondary=no, so it should hold no
        # secondary rows. A user-supplied PAF might; counting them would let a
        # repeat claim bases on several replicons, which the primary-only rule
        # exists to prevent. Primary rows (tp:A:P) and inversions (tp:A:I) are
        # kept: a chimeric query legitimately contributes every one of its pieces.
        if "tp:A:S" in row["tags"]:
            counters["secondary_alignment_ignored"] += 1
            continue
        qname, qlen, qstart, qend = row["qname"], row["qlen"], row["qstart"], row["qend"]
        tname, tlen, tstart, tend = row["tname"], row["tlen"], row["tstart"], row["tend"]
        matches, block_length, mapq = row["matches"], row["block_length"], row["mapq"]
        if min_contig_length and qlen < min_contig_length:
            # Predicted record below the minimum contig length: treated as not
            # predicted (the caller drops it from pred_lengths too).
            continue
        if qname not in pred_lengths:
            raise ValueError(f"PAF query '{qname}' is absent from --pred-fasta")
        if qlen != pred_lengths[qname]:
            raise ValueError(
                f"PAF query length for '{qname}' ({qlen}) disagrees with FASTA "
                f"({pred_lengths[qname]})"
            )
        counters["alignment_total"] += 1
        if block_length < min_length or paf_identity(matches, block_length) < min_identity or mapq < min_mapq:
            continue
        passing.append(row)

    retained = query_coverage_filter(passing, min_query_coverage)
    counters["alignment_retained"] = len(retained)
    counters["filtered_alignment_count"] = counters["alignment_total"] - len(retained)
    for row in retained:
        qname, qlen, qstart, qend = row["qname"], row["qlen"], row["qstart"], row["qend"]
        tname, tlen, tstart, tend = row["tname"], row["tlen"], row["tstart"], row["tend"]
        # Only keep alignments to sequences we actually have truth for.
        if tname in truth:
            truth_length = truth[tname][1]
            if tlen != truth_length:
                raise ValueError(
                    f"PAF target length for '{tname}' ({tlen}) disagrees with truth "
                    f"({truth_length})"
                )
            if tend < tstart:
                tstart, tend = tend, tstart
            tstart = max(0, min(tstart, truth_length))
            tend = max(0, min(tend, truth_length))
            covered[tname].append((tstart, tend))
            covered_by_query[tname].append((qname, tstart, tend))
            if qend < qstart:
                qstart, qend = qend, qstart
            qstart = max(0, min(qstart, qlen))
            qend = max(0, min(qend, qlen))
            query_covered[qname].append((qstart, qend))
        else:
            if qend < qstart:
                qstart, qend = qend, qstart
            qstart = max(0, min(qstart, qlen))
            qend = max(0, min(qend, qlen))
            query_off_truth[qname].append((qstart, qend))

    if counters["secondary_alignment_ignored"]:
        sys.stderr.write(
            f"[score_plasmids] ignored {counters['secondary_alignment_ignored']} secondary "
            f"alignment row(s) (tp:A:S) in {path}; scoring is primary-only.\n")

    unmapped_pred_bp = mapped_pred_bp = off_truth_pred_bp = 0
    for qname, length in pred_lengths.items():
        _, mapped_bp = merge_intervals(query_covered.get(qname, []))
        mapped_bp = min(mapped_bp, length)
        mapped_pred_bp += mapped_bp
        _, any_bp = merge_intervals(query_covered.get(qname, []) + query_off_truth.get(qname, []))
        any_bp = min(any_bp, length)
        off_truth_pred_bp += max(0, any_bp - mapped_bp)
        unmapped_pred_bp += max(0, length - any_bp)
    return covered, unmapped_pred_bp, off_truth_pred_bp, mapped_pred_bp, counters, covered_by_query


def merge_intervals(intervals):
    merged = _merge_intervals(intervals)
    return merged, sum(end - start for start, end in merged)


def ambiguous_query_bp(path, truth, pred_lengths, min_length, min_identity, min_mapq, min_query_coverage):
    """Measure query bases with retained plasmid and chromosome alternatives.

    Primary-only mapping is retained for the core score so repetitive sequence
    cannot inflate claims across multiple replicons. This companion diagnostic
    uses secondary mappings only to expose bases with conflicting molecular
    assignments; it never changes TP, FP, or F1.

    Returns None when the ambiguity alignment was NOT made (no file): the column is then written blank, "not measured", because 0 would claim that no base is
    ambiguous when nobody looked. An EMPTY file is a real result (no secondary alignment at all) and gives 0.
    """
    if not path or not os.path.isfile(path):
        return None
    if os.path.getsize(path) == 0:
        return 0
    by_query = defaultdict(lambda: defaultdict(list))
    passing = []
    for row in iter_paf(path, strict=True, label="ambiguity PAF"):
        qname, target, qlen = row["qname"], row["tname"], row["qlen"]
        qstart, qend = row["qstart"], row["qend"]
        matches, block_length, mapq = row["matches"], row["block_length"], row["mapq"]
        if qname not in pred_lengths or qlen != pred_lengths[qname] or target not in truth:
            continue
        # No MAPQ filter here: a sequence placed on several molecules has MAPQ 0, and that is exactly what this diagnostic reports.
        if block_length < min_length or paf_identity(matches, block_length) < min_identity:
            continue
        passing.append(row)
    for row in query_coverage_filter(passing, min_query_coverage):
        qname, target, qlen, qstart, qend = row["qname"], row["tname"], row["qlen"], row["qstart"], row["qend"]
        qstart, qend = sorted((max(0, min(qstart, qlen)), max(0, min(qend, qlen))))
        by_query[qname][truth[target][0]].append((qstart, qend))
    return sum(
        overlap_bp(merge_intervals(types["PLASMID"])[0], merge_intervals(types["CHROMOSOME"])[0])
        for types in by_query.values() if types["PLASMID"] and types["CHROMOSOME"]
    )


def mcc_from_counts(tp, fp, fn, tn):
    """Matthews correlation coefficient over reference bases; None when any
    marginal is zero (undefined, never reported as 0)."""
    denominator = (tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)
    if denominator <= 0:
        return None
    return (tp * tn - fp * fn) / math.sqrt(denominator)


def f_beta(precision, recall, beta):
    """F-beta with the same undefined rules as F1: undefined without recall,
    0 when nothing was predicted on a plasmid-bearing isolate."""
    if recall is None:
        return None
    if precision is None:
        return 0.0
    b2 = beta * beta
    return safe_div((1 + b2) * precision * recall, b2 * precision + recall)


def score(truth, total_plasmid, covered):
    """Compute TP, FP, FN over reference bases."""
    tp = 0  # plasmid ref bases covered by prediction
    fp = 0  # chromosome ref bases covered by prediction
    for seq_id, (mol, length) in truth.items():
        _, cov_bp = merge_intervals(covered.get(seq_id, []))
        # Guard against over-count if alignments run slightly past tlen.
        cov_bp = min(cov_bp, length)
        if mol == "PLASMID":
            tp += cov_bp
        else:
            fp += cov_bp
    fn = total_plasmid - tp
    if fn < 0:
        fn = 0
    return tp, fp, fn


def redundant_bp(covered, truth):
    """Reference bases claimed more than once by retained alignments.

    score() merges overlapping coverage, so emitting the same plasmid region
    twice (duplicate records, or one record per copy of a repeat) earns no
    extra TP but is also never penalised. This diagnostic exposes that
    redundancy; it never changes TP, FP, or F1.
    """
    total = 0
    for seq_id, intervals in covered.items():
        if seq_id not in truth:
            continue
        length = truth[seq_id][1]
        raw = sum(max(0, min(e, length) - max(s, 0)) for s, e in intervals)
        total += max(0, raw - min(merge_intervals(intervals)[1], length))
    return total


RESOLVED_COLUMNS = list(repeat_resolution.CATEGORIES) + [
    "precision_resolved_lower", "recall_resolved_lower", "f1_resolved_lower", "f1_resolved_upper", "f1_resolved_strict"]


def resolved_values(truth, total_plasmid, covered, resolution):
    """Cells of RESOLVED_COLUMNS: all blank when no all-placements alignment was made (not measured, never zero)."""
    if resolution is None:
        return [""] * len(RESOLVED_COLUMNS)

    def counts(bound):
        merged = {target: list(intervals) for target, intervals in covered.items()}
        for added in resolution[bound].values():
            for target, start, end in added:
                merged.setdefault(target, []).append((start, end))
        return score(truth, total_plasmid, merged)

    def triple(tp, fp, extra_fp=0):
        # The undefined rules of the registered metrics: no recall without true plasmid; F1 0 when nothing was called on a plasmid isolate.
        precision = tp / (tp + fp + extra_fp) if tp + fp + extra_fp else None
        recall = tp / total_plasmid if total_plasmid else None
        if recall is None:
            return precision, None, None
        if precision is None or precision + recall == 0:
            return precision, recall, 0.0
        return precision, recall, 2 * precision * recall / (precision + recall)

    low_tp, low_fp, _ = counts("lower")
    high_tp, high_fp, _ = counts("upper")
    low, high = triple(low_tp, low_fp), triple(high_tp, high_fp)
    strict = triple(low_tp, low_fp, resolution["counts"]["noalignment_pred_bp"])
    cell = lambda value: "" if value is None else f"{value:.4f}"
    return ([resolution["counts"][name] for name in repeat_resolution.CATEGORIES]
            + [cell(low[0]), cell(low[1]), cell(low[2]), cell(high[2]), cell(strict[2])])


def safe_div(a, b):
    return a / b if b else 0.0


def read_pred_scores(path, candidate_ids):
    """Read the SCORES.md contract: a TSV of record_id, probability (extra
    columns tolerated). record_id must exactly match candidate_ids (the
    record ids in --pred-candidates-fasta) -- not --pred-fasta's, since the
    whole point of this file is to cover the wider candidate universe the
    tool's hard call is a subset of (see adapters/SCORES.md)."""
    probabilities = {}
    with open(path) as handle:
        header = handle.readline().rstrip("\n").split("\t")
        required = {"record_id", "probability"}
        if not required.issubset(header):
            raise ValueError("pred-scores TSV must contain record_id, probability")
        indices = {name: header.index(name) for name in required}
        for line_number, line in enumerate(handle, start=2):
            if not line.strip():
                continue
            fields = line.rstrip("\n").split("\t")
            record_id = fields[indices["record_id"]]
            if record_id in probabilities:
                raise ValueError(f"pred-scores line {line_number}: duplicate record_id {record_id!r}")
            try:
                probability = float(fields[indices["probability"]])
            except ValueError as exc:
                raise ValueError(f"pred-scores line {line_number}: probability must be numeric") from exc
            if not 0.0 <= probability <= 1.0:
                raise ValueError(f"pred-scores line {line_number}: probability must be in [0, 1], got {probability}")
            probabilities[record_id] = probability
    missing = candidate_ids - probabilities.keys()
    extra = probabilities.keys() - candidate_ids
    if missing or extra:
        raise ValueError(
            "pred-scores record_id set does not match --pred-candidates-fasta: "
            f"missing={sorted(missing)} extra={sorted(extra)}"
        )
    return probabilities


def filter_covered_by_qname(covered_by_query, included_qnames):
    """Reshape covered_by_query (target -> [(qname, start, end)]) into a plain
    covered dict (target -> [(start, end)]) restricted to included_qnames, so
    the existing score() can be reused unchanged for an arbitrary subset of
    predicted records."""
    covered = defaultdict(list)
    for tname, entries in covered_by_query.items():
        for qname, start, end in entries:
            if qname in included_qnames:
                covered[tname].append((start, end))
    return covered


def fp_record_count(covered_by_query, truth):
    """Count distinct predicted records (by qname) with any retained coverage
    landing on a CHROMOSOME-labelled truth sequence -- a record-level
    complement to chromosome_fp_bp's base-level count, useful for a
    zero-plasmid negative-control isolate where "how many separate contigs
    were wrongly called plasmid" is as informative as "how many bases"."""
    offenders = set()
    for tname, entries in covered_by_query.items():
        if truth.get(tname, (None,))[0] != "CHROMOSOME":
            continue
        for qname, start, end in entries:
            if end > start:
                offenders.add(qname)
    return len(offenders)


def sweep_thresholds(covered_by_query, probabilities, truth, total_plasmid):
    """Compute one (precision, recall) point per distinct probability value,
    high-to-low, plus the empty-inclusion endpoint every threshold above the
    maximum probability shares. That endpoint is defined as precision=1.0,
    recall=0.0 -- the standard precision_recall_curve convention -- rather
    than safe_div's 0/0 -> 0.0 fallback, which would spuriously depress the
    trapezoidal AUC by inserting a low-precision point at zero recall.

    Recall is guaranteed non-decreasing across the sweep (the included set
    only grows as the threshold falls, and merge_intervals-based coverage
    cannot shrink as more intervals are added), so the returned points are
    already ordered by recall ascending -- trapezoidal_auc still re-sorts
    defensively rather than relying on that.
    """
    thresholds = sorted(set(probabilities.values()), reverse=True)
    points = [{"threshold": "inf", "precision": 1.0, "recall": 0.0,
               "tp_bp": 0, "fp_bp": 0, "fn_bp": total_plasmid}]
    # Incremental form of "rebuild coverage for every included record and call
    # score()": records are admitted in descending probability, and each target
    # keeps a sorted list of disjoint merged intervals plus its covered length,
    # so a threshold costs only the intervals of the records it admits
    # (O(E log E) overall instead of O(T * E log E)). Touching intervals merge
    # exactly as merge_intervals does (start <= end), and coverage is clipped to
    # the target length exactly as score() does, so every point is identical.
    by_record = defaultdict(list)
    for tname, entries in covered_by_query.items():
        if tname not in truth:
            continue
        for qname, start, end in entries:
            by_record[qname].append((tname, start, end))
    by_probability = defaultdict(list)
    for qname, probability in probabilities.items():
        by_probability[probability].append(qname)
    starts = defaultdict(list)    # target -> sorted start of each merged interval
    ends = defaultdict(list)      # target -> end of each merged interval (same order)
    covered_bp = defaultdict(int)  # target -> merged covered length (unclipped)
    tp = fp = 0
    for threshold in thresholds:
        for qname in by_probability[threshold]:
            for tname, start, end in by_record.get(qname, ()):
                mol, length = truth[tname]
                tstarts, tends = starts[tname], ends[tname]
                # Merged intervals overlapping or touching [start, end]: those with
                # their end >= start and their start <= end.
                low = bisect.bisect_left(tends, start)
                high = bisect.bisect_right(tstarts, end)
                if low < high:
                    new_start = min(start, tstarts[low])
                    new_end = max(end, tends[high - 1])
                    removed = sum(tends[k] - tstarts[k] for k in range(low, high))
                else:
                    new_start, new_end, removed = start, end, 0
                before = min(covered_bp[tname], length)
                covered_bp[tname] += (new_end - new_start) - removed
                tstarts[low:high] = [new_start]
                tends[low:high] = [new_end]
                delta = min(covered_bp[tname], length) - before
                if mol == "PLASMID":
                    tp += delta
                else:
                    fp += delta
        fn = max(total_plasmid - tp, 0)
        points.append({"threshold": threshold, "precision": safe_div(tp, tp + fp),
                       "recall": safe_div(tp, tp + fn), "tp_bp": tp, "fp_bp": fp, "fn_bp": fn})
    return points


def soft_label_records(covered_by_query, probabilities, truth):
    """Per scored record: (record_id, probability, plasmid_fraction, weight_bp).

    The soft label is the share of a record's truth-aligned bases on PLASMID
    (vs CHROMOSOME) reference sequence; records with no labelled alignment are
    left out. Shared by calibration() and the selective-prediction table.
    """
    plasmid_bp, chromosome_bp = defaultdict(int), defaultdict(int)
    per_query = defaultdict(lambda: defaultdict(list))
    for target, entries in covered_by_query.items():
        kind = truth.get(target, (None,))[0]
        if kind not in ("PLASMID", "CHROMOSOME"):
            continue
        for qname, start, end in entries:
            per_query[qname][(target, kind)].append((start, end))
    for qname, by_target in per_query.items():
        for (_, kind), intervals in by_target.items():
            bp = merge_intervals(intervals)[1]
            if kind == "PLASMID":
                plasmid_bp[qname] += bp
            else:
                chromosome_bp[qname] += bp
    records = []
    for qname, probability in probabilities.items():
        weight = plasmid_bp[qname] + chromosome_bp[qname]
        if weight > 0:
            records.append((qname, probability, plasmid_bp[qname] / weight, weight))
    return records


def calibration(covered_by_query, probabilities, truth, bins=10):
    """Is a tool's plasmid probability right as often as it claims?

    Each scored record gets a soft label: the share of its truth-aligned
    bases that land on PLASMID (vs CHROMOSOME) reference sequence, weighted by
    those aligned bases. Records with no truth-labelled alignment are not
    scorable and are left out (and counted). Returns (brier, ece, n_records,
    reliability rows). Brier = weighted mean (p - y)^2; ECE = weighted mean
    |mean p - mean y| over `bins` equal-width probability bins.
    """
    records = [(p, y, w) for _, p, y, w in soft_label_records(covered_by_query, probabilities, truth)]
    if not records:
        return None, None, 0, []
    total = sum(w for _, _, w in records)
    brier = sum(w * (p - y) ** 2 for p, y, w in records) / total
    table, ece = [], 0.0
    # One pass, one binary search per record over the bin edges (O(n log bins)), instead
    # of a full scan of the records for every bin (O(n * bins)). The edges are the same
    # floats as the half-open bins [b/bins, (b+1)/bins), with 1.0 in the last bin.
    lows = [b / bins for b in range(bins)]
    members_by_bin = [[] for _ in range(bins)]
    for record in records:
        p = record[0]
        b = bisect.bisect_right(lows, p) - 1
        if 0 <= b < bins and (p < (b + 1) / bins or (b == bins - 1 and p == 1.0)):
            members_by_bin[b].append(record)
    for b in range(bins):
        low, high = b / bins, (b + 1) / bins
        members = members_by_bin[b]
        weight = sum(w for _, _, w in members)
        if not weight:
            continue
        mean_p = sum(p * w for p, _, w in members) / weight
        mean_y = sum(y * w for _, y, w in members) / weight
        ece += weight / total * abs(mean_p - mean_y)
        table.append({"bin_low": low, "bin_high": high, "records": len(members), "weight_bp": weight,
                      "mean_probability": mean_p, "observed_plasmid_fraction": mean_y})
    return brier, ece, len(records), table


def trapezoidal_auc(points):
    # A threshold that admits only unaligned records places nothing: it has no precision, so it is not a point of the curve.
    placed = [p for p in points if p.get("threshold") == "inf" or "tp_bp" not in p or p["tp_bp"] + p["fp_bp"] > 0]
    ordered = sorted(placed, key=lambda point: point["recall"])
    auc = 0.0
    for previous, current in zip(ordered, ordered[1:]):
        auc += (current["recall"] - previous["recall"]) * (previous["precision"] + current["precision"]) / 2
    return auc


def read_amr_genes(path, truth):
    """Read curated 0-based half-open AMR intervals: sequence_id, start, end."""
    if not path:
        return []
    genes = []
    with open(path) as handle:
        header = handle.readline().rstrip("\n").split("\t")
        required = {"sequence_id", "start", "end"}
        if not required.issubset(header):
            raise ValueError("AMR truth TSV must contain sequence_id, start, end")
        indices = {name: header.index(name) for name in required}
        for line_number, line in enumerate(handle, start=2):
            if not line.strip():
                continue
            fields = line.rstrip("\n").split("\t")
            seq_id = fields[indices["sequence_id"]]
            if seq_id not in truth or truth[seq_id][0] != "PLASMID":
                raise ValueError(f"AMR truth line {line_number} is not on a labelled plasmid: {seq_id}")
            start, end = int(fields[indices["start"]]), int(fields[indices["end"]])
            genes.append((seq_id, max(0, start), min(truth[seq_id][1], end)))
    return genes


def read_circular_plasmids(path, truth):
    if not path:
        return []
    circular = []
    with open(path) as handle:
        header = handle.readline().rstrip("\n").split("\t")
        if "sequence_id" not in header:
            raise ValueError("circular truth TSV must contain sequence_id")
        index = header.index("sequence_id")
        for line_number, line in enumerate(handle, start=2):
            if not line.strip():
                continue
            seq_id = line.rstrip("\n").split("\t")[index]
            if seq_id not in truth or truth[seq_id][0] != "PLASMID":
                raise ValueError(f"circular truth line {line_number} is not a labelled plasmid: {seq_id}")
            circular.append(seq_id)
    return circular


def read_scorable_truth(path, truth):
    """Read scorable_truth.py intervals: sequence_id, start, end (0-based, half-open)."""
    scorable = defaultdict(list)
    with open(path) as handle:
        header = handle.readline().rstrip("\n").split("\t")
        required = {"sequence_id", "start", "end"}
        if not required.issubset(header):
            raise ValueError("scorable truth TSV must contain sequence_id, start, end")
        idx = {name: header.index(name) for name in required}
        for line_number, line in enumerate(handle, start=2):
            if not line.strip():
                continue
            fields = line.rstrip("\n").split("\t")
            seq_id = fields[idx["sequence_id"]]
            if seq_id not in truth or truth[seq_id][0] != "PLASMID":
                raise ValueError(f"scorable truth line {line_number} is not on a labelled plasmid: {seq_id}")
            length = truth[seq_id][1]
            start, end = max(0, int(fields[idx["start"]])), min(length, int(fields[idx["end"]]))
            if end > start:
                scorable[seq_id].append((start, end))
    return scorable


def recall_ceiling_metrics(covered, scorable, truth, total_plasmid):
    """(scorable_plasmid_bp, recall_ceiling, ceiling_adjusted_recall).

    recall_ceiling is the largest recall any prediction could reach under the
    scoring filters; ceiling_adjusted_recall is TP within scorable bases over
    scorable bases. Diagnostic only -- recall and F1 are unchanged.
    """
    scorable_bp = tp_scorable = 0
    for seq_id, (mol, _) in truth.items():
        if mol != "PLASMID":
            continue
        merged_scorable, bp = merge_intervals(scorable.get(seq_id, []))
        scorable_bp += bp
        if merged_scorable:
            tp_scorable += overlap_bp(merge_intervals(covered.get(seq_id, []))[0], merged_scorable)
    ceiling = safe_div(scorable_bp, total_plasmid) if total_plasmid else None
    adjusted = safe_div(tp_scorable, scorable_bp) if scorable_bp else None
    return scorable_bp, ceiling, adjusted


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--paf", required=True)
    ap.add_argument("--ambiguity-paf", help="Optional all-mapping PAF used only for ambiguous molecular-assignment diagnostics.")
    ap.add_argument("--pred-fasta", required=True)
    ap.add_argument("--sample", required=True)
    ap.add_argument("--tool", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--plasmid-recovery-threshold", type=float, default=0.90,
                    help="Fraction of a true plasmid that counts as recovered (default: 0.90).")
    ap.add_argument("--amr-genes", help="Optional curated AMR truth TSV (sequence_id, start, end).")
    ap.add_argument("--amr-gene-recovery-threshold", type=float, default=0.90)
    ap.add_argument("--scorable-truth", help="Optional scorable_truth.py intervals TSV; adds recall_ceiling "
                                             "and ceiling_adjusted_recall diagnostics (never changes F1).")
    ap.add_argument("--circular-plasmids", help="Optional curated circular-plasmid TSV (sequence_id).")
    ap.add_argument("--min-alignment-length", type=int, default=1,
                    help="Minimum PAF block length retained for scoring (default: 1).")
    ap.add_argument("--min-alignment-identity", type=float, default=0.0,
                    help="Minimum PAF matches/block-length retained for scoring (default: 0).")
    ap.add_argument("--min-alignment-mapq", type=int, default=0,
                    help="Minimum PAF mapping quality retained for scoring (default: 0).")
    ap.add_argument("--min-alignment-query-coverage", type=float, default=0.0,
                    help="Minimum fraction of a predicted record that its alignments to one reference sequence cover together (default: 0).")
    ap.add_argument("--min-contig-length", type=int, default=0,
                    help="Ignore predicted records shorter than this many bp (treated as not predicted; "
                         "default 0 = off). Used by the rank-sensitivity min-contig axis.")
    ap.add_argument("--analysis-track", choices=("short_read", "long_read", "hybrid"), default="short_read")
    ap.add_argument("--pred-scores", help="Optional adapters/SCORES.md-format TSV (record_id, probability) "
                                          "covering every record in --pred-candidates-fasta; enables a PR-curve "
                                          "sweep alongside the point-estimate score above. Omitting this (and "
                                          "the two options below) reproduces today's exact single-point behavior.")
    ap.add_argument("--pred-candidates-fasta", help="Every contig/node the tool scored (superset of --pred-fasta's "
                                                     "records); required together with --pred-scores.")
    ap.add_argument("--pred-candidates-paf", help="minimap2 PAF of --pred-candidates-fasta against the reference "
                                                   "(mapped the same way as --paf); required together with --pred-scores.")
    ap.add_argument("--pr-curve-out", help="Write the swept (threshold, precision, recall) points here.")
    ap.add_argument("--pr-summary-out", help="Write a one-row (pr_auc, pr_n_thresholds, calibration) summary here.")
    ap.add_argument("--calibration-out", help="Write the probability reliability table (one row per bin) here.")
    ap.add_argument("--records-out", help="Write one row per scored record (record_id, probability, plasmid_fraction, weight_bp) here; "
                                          "input to the selective-prediction analysis.")
    ap.add_argument("--per-plasmid-out", help="Optional side file: one row per true plasmid with its covered bp and "
                                              "completeness (used by stratify_recovery.py). Never alters scores.tsv.")
    args = ap.parse_args()
    # The script defaults keep every alignment (a pure function of its inputs, which the
    # tests rely on); the pipeline, the Galaxy wrapper and `plasbench-score` all pass the
    # pre-registered filters. Say so when a direct run passes none of them.
    if not any(arg.startswith("--min-alignment-") for arg in sys.argv[1:]):
        sys.stderr.write("[score_plasmids] note: no --min-alignment-* filters given, so every alignment is "
                         "kept. The pre-registered filters (length 200, identity 0.90, MAPQ 20, query "
                         "coverage 0.20) are applied by the pipeline and by `plasbench-score`.\n")

    truth, total_plasmid, total_chromosome = read_truth(args.truth)
    try:
        pred_lengths = read_fasta_lengths(args.pred_fasta)
        if args.min_contig_length < 0:
            raise ValueError("--min-contig-length must be >= 0")
        if args.min_contig_length:
            pred_lengths = {k: v for k, v in pred_lengths.items() if v >= args.min_contig_length}
        if (args.min_alignment_length < 1 or not 0 <= args.min_alignment_identity <= 1
                or args.min_alignment_mapq < 0 or not 0 <= args.min_alignment_query_coverage <= 1):
            raise ValueError("alignment thresholds must be min-length >= 1, identity/query coverage in [0, 1], and MAPQ >= 0")
        covered, unmapped_pred_bp, off_truth_pred_bp, mapped_pred_bp, alignment, covered_by_query = parse_paf_intervals(
            args.paf, truth, pred_lengths, args.min_alignment_length,
            args.min_alignment_identity, args.min_alignment_mapq, args.min_alignment_query_coverage,
            args.min_contig_length)
        ambiguous_bp = ambiguous_query_bp(args.ambiguity_paf, truth, pred_lengths,
                                          args.min_alignment_length, args.min_alignment_identity,
                                          args.min_alignment_mapq, args.min_alignment_query_coverage)
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}")
    tp, fp, fn = score(truth, total_plasmid, covered)
    # Added columns only (repeat_resolution.py): the registered TP, FP, precision, recall and F1 above are unchanged.
    try:
        resolution = repeat_resolution.resolve(args.paf, args.ambiguity_paf, truth, pred_lengths, covered_by_query,
                                               args.min_alignment_length, args.min_alignment_identity,
                                               args.min_alignment_mapq, args.min_alignment_query_coverage)
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}")
    resolved = resolved_values(truth, total_plasmid, covered, resolution)

    # Optional PR-curve sweep. Entirely additive: omitting --pred-scores (and
    # the two options it requires) touches none of the point-estimate code
    # above or the header/row below, reproducing today's exact output. A
    # missing companion flag is a caller-contract bug (05_score.sh always
    # passes all three or none), so that stays a hard failure; a malformed
    # scores/candidates FILE is instead treated as an adapter data-quality
    # problem -- warn and skip the curve rather than losing this tool's
    # otherwise-valid point-estimate score below over an optional extra.
    if args.pred_scores:
        if not (args.pred_candidates_fasta and args.pred_candidates_paf):
            raise SystemExit("ERROR: --pred-scores requires --pred-candidates-fasta and --pred-candidates-paf")
        try:
            candidate_lengths = read_fasta_lengths(args.pred_candidates_fasta)
            probabilities = read_pred_scores(args.pred_scores, set(candidate_lengths))
            _, _, _, _, _, candidates_covered_by_query = parse_paf_intervals(
                args.pred_candidates_paf, truth, candidate_lengths, args.min_alignment_length,
                args.min_alignment_identity, args.min_alignment_mapq, args.min_alignment_query_coverage,
                args.min_contig_length)
        except ValueError as exc:
            sys.stderr.write(f"WARNING: PR-curve sweep skipped for {args.sample}/{args.tool}: {exc}\n")
        else:
            points = sweep_thresholds(candidates_covered_by_query, probabilities, truth, total_plasmid)
            pr_auc = trapezoidal_auc(points) if total_plasmid else None      # no true plasmid: undefined, not 0
            brier, ece, n_calibrated, reliability = calibration(candidates_covered_by_query, probabilities, truth)
            if args.records_out:
                with open(args.records_out, "w") as handle:
                    handle.write("record_id\tprobability\tplasmid_fraction\tweight_bp\n")
                    for rid, prob, frac, weight in soft_label_records(candidates_covered_by_query, probabilities, truth):
                        handle.write(f"{rid}\t{prob:.6f}\t{frac:.6f}\t{weight}\n")
            if args.calibration_out:
                with open(args.calibration_out, "w") as handle:
                    handle.write("bin_low\tbin_high\trecords\tweight_bp\tmean_probability\tobserved_plasmid_fraction\n")
                    for row in reliability:
                        handle.write(f"{row['bin_low']:.1f}\t{row['bin_high']:.1f}\t{row['records']}\t{row['weight_bp']}\t"
                                     f"{row['mean_probability']:.4f}\t{row['observed_plasmid_fraction']:.4f}\n")
            if args.pr_curve_out:
                with open(args.pr_curve_out, "w") as handle:
                    handle.write("threshold\tprecision\trecall\ttp_bp\tfp_bp\tfn_bp\n")
                    for point in sorted(points, key=lambda p: p["recall"]):
                        handle.write(
                            f"{point['threshold']}\t{point['precision']:.4f}\t{point['recall']:.4f}\t"
                            f"{point['tp_bp']}\t{point['fp_bp']}\t{point['fn_bp']}\n"
                        )
            if args.pr_summary_out:
                with open(args.pr_summary_out, "w") as handle:
                    handle.write("pr_auc\tpr_n_thresholds\tbrier_score\texpected_calibration_error\tcalibration_records\n")
                    handle.write(f"{'' if pr_auc is None else f'{pr_auc:.6f}'}\t{len(points) - 1}\t"
                                 f"{'' if brier is None else f'{brier:.6f}'}\t"
                                 f"{'' if ece is None else f'{ece:.6f}'}\t{n_calibrated}\n")

    if not 0 < args.plasmid_recovery_threshold <= 1:
        raise SystemExit("ERROR: --plasmid-recovery-threshold must be in (0, 1].")
    if not 0 < args.amr_gene_recovery_threshold <= 1:
        raise SystemExit("ERROR: --amr-gene-recovery-threshold must be in (0, 1].")
    true_plasmids = [seq_id for seq_id, (mol, _) in truth.items() if mol == "PLASMID"]
    # Per-plasmid completeness fraction, computed once and reused below for
    # every tier (the configurable --plasmid-recovery-threshold gate, plus
    # the two fixed graded bands) rather than re-running merge_intervals per
    # threshold. A genuine intermediate gap this fills: the existing
    # recovered_plasmid_count/plasmid_recall answer only "recovered at the
    # configured threshold or not", with no visibility into a plasmid that
    # is, say, half-assembled versus barely started -- these graded bands
    # are purely supplementary breakdowns, never a replacement for the
    # existing single-threshold recall or for F1 as the ranking metric.
    completeness = {
        seq_id: safe_div(merge_intervals(covered.get(seq_id, []))[1], truth[seq_id][1])
        for seq_id in true_plasmids
    }
    if args.per_plasmid_out:
        with open(args.per_plasmid_out, "w") as handle:
            handle.write("sample\ttool\tanalysis_track\tsequence_id\tlength\tcovered_bp\tcompleteness\trecovered\n")
            for seq_id in true_plasmids:
                length = truth[seq_id][1]
                frac = completeness[seq_id]
                handle.write(f"{args.sample}\t{args.tool}\t{args.analysis_track}\t{seq_id}\t{length}\t"
                             f"{int(round(frac * length))}\t{frac:.4f}\t"
                             f"{int(frac >= args.plasmid_recovery_threshold)}\n")
    recovered_plasmids = sum(1 for frac in completeness.values() if frac >= args.plasmid_recovery_threshold)
    recovered_plasmids_ge50 = sum(1 for frac in completeness.values() if frac >= 0.5)
    recovered_plasmids_ge90 = sum(1 for frac in completeness.values() if frac >= 0.9)
    predicted_records = len(pred_lengths)
    try:
        amr_genes = read_amr_genes(args.amr_genes, truth)
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}")
    recovered_amr = 0
    for seq_id, start, end in amr_genes:
        merged, _ = merge_intervals(covered.get(seq_id, []))
        overlap = sum(max(0, min(end, e) - max(start, s)) for s, e in merged)
        if end > start and overlap / (end - start) >= args.amr_gene_recovery_threshold:
            recovered_amr += 1
    try:
        circular_plasmids = read_circular_plasmids(args.circular_plasmids, truth)
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}")
    recovered_circular = sum(1 for seq_id in circular_plasmids if completeness[seq_id] >= args.plasmid_recovery_threshold)
    # The top graded band: essentially fully covered (matching
    # merge_bin_metrics.py's own "essentially 1.0" convention for its
    # perfect-recovery label) AND circular -- the strictest per-plasmid
    # completeness claim this script makes, distinct from (and never a
    # replacement for) the sample-wide "Perfect reference recovery"/"Strict
    # reconstruction" labels merge_bin_metrics.py computes across the WHOLE
    # sample, not per plasmid. Only defined when circular truth is known.
    recovered_complete_circular = sum(
        1 for seq_id in circular_plasmids if completeness[seq_id] >= 0.99995
    ) if args.circular_plasmids else None

    # Undefined ratios are reported as "" (not-applicable), never a misleading
    # 0.0/0.0000 -- matching this file's own existing convention for
    # amr_gene_recall/circular_plasmid_recall below. Without this, a tool that
    # correctly predicts nothing on a zero-true-plasmid isolate (tp=0, fn=0)
    # and a tool that wrongly hallucinates plasmid content on that same
    # isolate (tp=0, fp>0) were previously indistinguishable: both scored
    # precision=recall=f1=0.0, which reads as total failure for the tool that
    # actually did the correct thing. precision is undefined when nothing was
    # predicted at all (tp+fp == 0); recall is undefined when there was no
    # true plasmid to recall (tp+fn == 0, i.e. total_plasmid == 0).
    #
    # f1 is undefined only when there was nothing to recall. When true
    # plasmid exists but the tool claimed nothing (empty output, or every
    # alignment filtered out), recall is 0 and f1 is 0 -- NOT undefined.
    # Leaving it undefined there let aggregation drop exactly the samples a
    # tool failed on from its mean F1, so a tool that abstained on every
    # hard isolate could tie a tool that was perfect everywhere.
    precision_defined = (tp + fp) > 0
    recall_defined = (tp + fn) > 0
    precision = safe_div(tp, tp + fp) if precision_defined else None
    recall = safe_div(tp, tp + fn) if recall_defined else None          # completeness
    if recall is None:
        f1 = None
    elif precision is None:
        f1 = 0.0
    else:
        f1 = safe_div(2 * precision * recall, precision + recall)

    # isolate_specificity/chromosome_fp_bp/fp_predicted_record_count are
    # always defined (every real isolate has a non-zero chromosome) and are
    # most informative precisely for a zero-true-plasmid negative-control
    # isolate, where they are the ONLY metrics that can measure a tool's
    # false-positive behaviour -- precision/recall/f1 above are undefined
    # there. specificity = fraction of the (all-)chromosome NOT wrongly
    # claimed as plasmid; the classic true-negative-rate definition.
    scorable_plasmid_bp = recall_ceiling = ceiling_adjusted_recall = None
    if args.scorable_truth:
        try:
            scorable = read_scorable_truth(args.scorable_truth, truth)
        except ValueError as exc:
            raise SystemExit(f"ERROR: {exc}")
        scorable_plasmid_bp, recall_ceiling, ceiling_adjusted_recall = recall_ceiling_metrics(
            covered, scorable, truth, total_plasmid)

    strict_denominator = tp + fp + unmapped_pred_bp
    strict_precision = safe_div(tp, strict_denominator) if strict_denominator > 0 else None

    isolate_specificity = safe_div(total_chromosome - fp, total_chromosome) if total_chromosome > 0 else None
    # Scoring-specification additions (docs/PANEL_ALIGNMENT.md, WP1). TN is the
    # chromosome bases not predicted as plasmid. MCC is undefined (blank) when a
    # marginal is zero, e.g. on a plasmid-free isolate. F2 favours recall, F0.5
    # precision. abstention_rate is 1 when the tool returned nothing at all on
    # this isolate (averaged across isolates it is the abstention rate).
    tn = max(0, total_chromosome - fp)
    mcc = mcc_from_counts(tp, fp, fn, tn) if total_plasmid > 0 else None
    f2 = f_beta(precision, recall, 2.0)
    f0_5 = f_beta(precision, recall, 0.5)
    abstention_rate = 1.0 if len(pred_lengths) == 0 else 0.0
    chromosome_fp_bp = fp
    fp_predicted_record_count = fp_record_count(covered_by_query, truth)

    header = [
        "sample", "tool", "analysis_track", "true_plasmid_bp", "TP_bp", "FP_bp", "FN_bp",
        "mapped_pred_bp", "unambiguously_mapped_pred_bp", "unmapped_pred_bp", "off_truth_pred_bp", "ambiguously_mapped_pred_bp", "true_plasmid_count", "recovered_plasmid_count",
        "plasmid_recall", "predicted_record_count", "true_amr_gene_count",
        "recovered_amr_gene_count", "amr_gene_recall", "true_circular_plasmid_count",
        "recovered_circular_plasmid_count", "circular_truth_plasmid_recovery", "circular_plasmid_recall", "alignment_total",
        "alignment_retained", "filtered_alignment_count", "precision", "recall", "f1",
        "isolate_specificity", "chromosome_fp_bp", "fp_predicted_record_count",
        "recovered_plasmid_count_ge50", "plasmid_recall_ge50",
        "recovered_plasmid_count_ge90", "plasmid_recall_ge90",
        "recovered_complete_circular_plasmid_count", "complete_circular_plasmid_recall",
        "redundant_pred_bp", "strict_precision",
        "scorable_plasmid_bp", "recall_ceiling", "ceiling_adjusted_recall",
        "TN_bp", "mcc", "f2", "f0_5", "abstention_rate",
    ]
    header += RESOLVED_COLUMNS
    row = [
        args.sample, args.tool, args.analysis_track, total_plasmid, tp, fp, fn,
        mapped_pred_bp, "" if ambiguous_bp is None else max(0, mapped_pred_bp - ambiguous_bp), unmapped_pred_bp, off_truth_pred_bp, "" if ambiguous_bp is None else ambiguous_bp,
        len(true_plasmids), recovered_plasmids,
        f"{safe_div(recovered_plasmids, len(true_plasmids)):.4f}" if true_plasmids else "", predicted_records,
        len(amr_genes) if args.amr_genes else "", recovered_amr if args.amr_genes else "",
        f"{safe_div(recovered_amr, len(amr_genes)):.4f}" if args.amr_genes else "",
        len(circular_plasmids) if args.circular_plasmids else "", recovered_circular if args.circular_plasmids else "",
        f"{safe_div(recovered_circular, len(circular_plasmids)):.4f}" if args.circular_plasmids else "",
        # Compatibility alias. New consumers should use the explicitly scoped
        # circular_truth_plasmid_recovery field, which does not claim closure.
        f"{safe_div(recovered_circular, len(circular_plasmids)):.4f}" if args.circular_plasmids else "",
        alignment["alignment_total"], alignment["alignment_retained"], alignment["filtered_alignment_count"],
        f"{precision:.4f}" if precision is not None else "",
        f"{recall:.4f}" if recall is not None else "",
        f"{f1:.4f}" if f1 is not None else "",
        f"{isolate_specificity:.4f}" if isolate_specificity is not None else "",
        chromosome_fp_bp, fp_predicted_record_count,
        # Graded plasmid-recovery completeness bands (supplementary to
        # plasmid_recall's single configured threshold above, never a
        # replacement for it or for F1 as the ranking metric): an
        # intermediate view between "any recall" and perfect recovery.
        recovered_plasmids_ge50,
        f"{safe_div(recovered_plasmids_ge50, len(true_plasmids)):.4f}" if true_plasmids else "",
        recovered_plasmids_ge90,
        f"{safe_div(recovered_plasmids_ge90, len(true_plasmids)):.4f}" if true_plasmids else "",
        recovered_complete_circular if recovered_complete_circular is not None else "",
        f"{safe_div(recovered_complete_circular, len(circular_plasmids)):.4f}" if recovered_complete_circular is not None else "",
        # Diagnostic only: reference bases claimed more than once (duplicate
        # predicted records). Never changes TP/FP/F1.
        redundant_bp(covered, truth),
        # Supplementary, never a ranking metric: precision that ALSO charges
        # predicted bases with no retained alignment (unmapped, or every
        # alignment rejected by the length/identity/MAPQ/coverage filters)
        # as wrong. Standard precision ignores them, so noisy, chimeric or
        # contaminant output is invisible there. Mixed units (reference bp
        # for TP/FP, query bp for unmapped) make this an approximation.
        f"{strict_precision:.4f}" if strict_precision is not None else "",
        scorable_plasmid_bp if scorable_plasmid_bp is not None else "",
        f"{recall_ceiling:.4f}" if recall_ceiling is not None else "",
        f"{ceiling_adjusted_recall:.4f}" if ceiling_adjusted_recall is not None else "",
        tn,
        f"{mcc:.4f}" if mcc is not None else "",
        f"{f2:.4f}" if f2 is not None else "",
        f"{f0_5:.4f}" if f0_5 is not None else "",
        f"{abstention_rate:.1f}",
    ] + resolved

    new_file = not os.path.exists(args.out) or os.path.getsize(args.out) == 0
    with open(args.out, "a") as fh:
        if new_file:
            fh.write("\t".join(header) + "\n")
        fh.write("\t".join(str(x) for x in row) + "\n")

    # Also echo a human-readable line to stderr for the logs.
    def fmt3(value):
        return f"{value:.3f}" if value is not None else "n/a"
    sys.stderr.write(
        f"[score] {args.sample} / {args.tool}: "
        f"precision={fmt3(precision)} recall={fmt3(recall)} f1={fmt3(f1)} "
        f"(TP={tp} FP={fp} FN={fn})\n"
    )


if __name__ == "__main__":
    main()
