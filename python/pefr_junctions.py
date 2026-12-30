#!/usr/bin/env python3
"""
pefr_junctions.py -- per-junction likelihoods and sequence masks from the reads mapped onto a predicted plasmid (a library of PEFR stage 2, run by pefr_evidence.py).

A prediction is one or more records. Whether two record ends are joined (including the two ends of one record: a circle), and whether the pieces of one bin belong together,
are questions about read PAIRS: a pair whose mates lie on either side of a join maps across it. For every pair whose first mate has MAPQ >= MIN_MAPQ and whose mate maps, the
end each mate faces is read from its strand (a forward mate faces the right end of its record, a reverse mate the left end) and the pair is a candidate for the junction
between those two ends when the distances to the two ends add up to no more than the reach of the library's own fitted insert model (`insert_model`: median plus 4 robust standard deviations of this isolate's proper pairs, 300 to 2000).
Pairs on one record count only when they wrap (the reverse mate lies left of the forward one), which is a circle's origin.

Poisson model of one candidate junction, n spanning pairs observed:

  lambda_true = lambda_interior * min(depth at the two ends) / depth_interior       (pairs that would straddle a real join: the average number straddling an interior point)
  lambda_null = max(f_null * lambda_true, NULL_FLOOR)                                 (pairs that straddle a place that is NOT a join; f_null is the library's own share of improper same-record pairs, 0.005 to 0.20, 0.02 when too few pairs)
  LLR         = n * ln(lambda_true / lambda_null) - (lambda_true - lambda_null)
  P(joined)   = 1 / (1 + exp(-LLR))                                                   (flat prior; NOT calibrated, see docs/PEFR.md)

A record end with no candidate has no evidence of a join: it counts as open. `ends_joined_fraction` is the share of record ends with a junction of P >= JOINED; for a bin of
several records, `bin_linked_fraction` is the share of its bases in the largest set of records linked by such junctions.

Masks are windows (WINDOW bases) where the reads cannot vouch for the sequence, merged where they touch: uncovered (no depth), low_depth (under LOW_WINDOW of the record's median
window depth), excess_depth (over EXCESS_WINDOW times it: a repeat folded into one copy) and ambiguous (half or more of the reads there have MAPQ under MIN_MAPQ, so the placement
is not unique). A masked window is where this prediction is not checked, not where it is wrong.
"""
import math
import os
import statistics
import sys
from collections import Counter  # noqa: F401  (callers pass a Counter to scan)
from itertools import accumulate

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pefr_composition as composition  # noqa: E402

MIN_MAPQ = 1
WINDOW = 250
LOW_WINDOW = 0.25
EXCESS_WINDOW = 1.8
AMBIGUOUS_SHARE = 0.5
MIN_WINDOW_READS = 5
NULL_FRACTION = 0.02
NULL_FLOOR = 0.05
JOINED = 0.5
MIN_INSERT, MAX_INSERT = 300, 2000
MIN_FIT_PAIRS = 20
NULL_MIN, NULL_MAX = 0.005, 0.20
_CIGAR_SPAN = "MDN=X"


def _aligned_query(cigar):
    """Bases of the read that are aligned (M, = or X) in a CIGAR."""
    total, number = 0, ""
    for ch in cigar:
        if ch.isdigit():
            number += ch
        else:
            if ch in "M=X" and number:
                total += int(number)
            number = ""
    return total


def _span(cigar):
    total, number = 0, ""
    for ch in cigar:
        if ch.isdigit():
            number += ch
        else:
            if ch in _CIGAR_SPAN and number:
                total += int(number)
            number = ""
    return total


def scan(lines, lengths, kmers=None):
    """One pass over SAM lines. lengths: {record: length}. kmers: an optional Counter that receives the canonical k-mers of the first READ_CAP mapped reads (pefr_composition.py). Returns the raw material: depth per base, per-window read counts, proper-pair spans and end-facing candidate pairs."""
    diff = {r: [0] * (n + 1) for r, n in lengths.items()}
    span = {r: [0] * (n + 1) for r, n in lengths.items()}
    amb = {r: [0] * (n // WINDOW + 1) for r, n in lengths.items()}
    tot = {r: [0] * (n // WINDOW + 1) for r, n in lengths.items()}
    inserts, candidates = [], []
    same_pairs = improper_pairs = 0
    kmer_reads = 0
    for line in lines:
        if not line or line[0] == "@":
            continue
        f = line.split("\t", 9)
        if len(f) < 9:
            continue
        try:
            flag, pos, mapq = int(f[1]), int(f[3]), int(f[4])
        except ValueError:
            continue                                  # a truncated or garbled line (minimap2 stopped part way): skipped, never a crash
        rec = f[2]
        if flag & 0x904 or rec not in diff or pos < 1:
            continue
        start = pos - 1
        end = min(start + _span(f[5]), lengths[rec])
        window = max(0, min(start // WINDOW, len(amb[rec]) - 1))
        tot[rec][window] += 1
        if mapq < MIN_MAPQ:
            amb[rec][window] += 1
            continue
        if kmers is not None and kmer_reads < composition.READ_CAP and len(f) > 9:
            read_seq = f[9].split("\t", 1)[0]      # the split above left the base qualities and tags in the last field
            if read_seq != "*" and _aligned_query(f[5]) >= composition.WHOLE_READ * len(read_seq):
                kmer_reads += 1
                composition.add_read(kmers, read_seq)
        if end > start >= 0:
            diff[rec][start] += 1
            diff[rec][end] -= 1
        if not (flag & 1) or flag & 8 or not flag & 0x40:      # candidates are read from the first mate of a pair whose mate mapped
            continue
        mate = rec if f[6] == "=" else f[6]
        if mate not in diff:
            continue
        try:
            mate_start, tlen = int(f[7]) - 1, abs(int(f[8]))
        except ValueError:
            continue
        reverse, mate_reverse = bool(flag & 0x10), bool(flag & 0x20)
        if mate == rec and tlen:
            same_pairs += 1
            improper_pairs += 0 if flag & 2 else 1
        if mate == rec and flag & 2 and tlen and not reverse and mate_start >= start:       # an ordinary proper pair: its span is what straddles an interior point
            a, b = start, min(start + tlen, lengths[rec])
            span[rec][a] += 1
            span[rec][b] -= 1
            inserts.append(tlen)
        read_len = max(1, end - start)
        candidates.append((rec, start, end, reverse, mate, mate_start, mate_start + read_len, mate_reverse))
    return {"depth": {r: list(accumulate(d))[:-1] for r, d in diff.items()}, "span": {r: list(accumulate(d))[:-1] for r, d in span.items()},
            "ambiguous": amb, "reads": tot, "inserts": inserts, "candidates": candidates, "same_pairs": same_pairs, "improper_pairs": improper_pairs, "kmers": kmers}


def insert_model(raw):
    """The library's own insert-size and orientation model: {"median", "sd", "reach", "null_fraction", "pairs", "source"}.

    median and sd (1.4826 times the median absolute deviation, robust to the tail of chimeric pairs) come from the proper pairs of this isolate; reach = median + 4 sd, kept between
    MIN_INSERT and MAX_INSERT; null_fraction is the library's own share of same-record pairs that the aligner called improper (wrong orientation or distance), kept between NULL_MIN and
    NULL_MAX, and is the rate at which a pair straddles a place that is not a join. With fewer than MIN_FIT_PAIRS pairs the fixed defaults are used and `source` says so."""
    inserts = raw["inserts"]
    if len(inserts) < MIN_FIT_PAIRS:
        return {"median": None, "sd": None, "reach": MIN_INSERT * 2, "null_fraction": NULL_FRACTION, "pairs": len(inserts), "source": "default"}
    median = statistics.median(inserts)
    sd = 1.4826 * statistics.median(abs(x - median) for x in inserts)
    reach = max(MIN_INSERT, min(MAX_INSERT, int(math.ceil(median + 4 * sd))))
    same = raw.get("same_pairs", 0)
    null = max(NULL_MIN, min(NULL_MAX, raw.get("improper_pairs", 0) / same)) if same >= MIN_FIT_PAIRS else NULL_FRACTION
    return {"median": median, "sd": sd, "reach": reach, "null_fraction": null, "pairs": len(inserts), "source": "fitted"}


def insert_maximum(inserts):
    """Kept for callers that only have the insert sizes: the fitted reach."""
    return insert_model({"inserts": inserts})["reach"]


def _end_depth(depth, side, reach):
    """Mean depth of the stretch from `reach` to twice `reach` bases in from an end (the very edge of a record is always thin), or of the whole record when it is short."""
    if len(depth) < 4 * reach:
        region = depth
    else:
        region = depth[reach:2 * reach] if side == "L" else depth[-2 * reach:-reach]
    return sum(region) / len(region) if region else 0.0


def junctions(raw, lengths):
    """[junction dict], insert maximum, lambda_interior. A junction: {"a": (record, side), "b": (record, side), "pairs", "lambda_true", "lambda_null", "llr", "probability"}."""
    model = insert_model(raw)
    reach, null_fraction = model["reach"], model["null_fraction"]
    interior_span, interior_depth = [], []
    for rec, n in lengths.items():
        if n >= 4 * reach:
            interior_span += raw["span"][rec][reach:n - reach]
            interior_depth += raw["depth"][rec][reach:n - reach]
    lam = sum(interior_span) / len(interior_span) if interior_span else None
    dint = sum(interior_depth) / len(interior_depth) if interior_depth else None
    counts = {}
    for rec, start, end, reverse, mate, mate_start, mate_end, mate_reverse in raw["candidates"]:
        d1 = lengths[rec] - start if not reverse else end
        d2 = lengths[mate] - mate_start if not mate_reverse else mate_end
        if d1 + d2 > reach:
            continue
        side1, side2 = ("L" if reverse else "R"), ("L" if mate_reverse else "R")
        if rec == mate and not (side1 == "R" and side2 == "L" and start > mate_start or side1 == "L" and side2 == "R" and mate_start > start):
            continue
        key = tuple(sorted([(rec, side1), (mate, side2)]))
        counts[key] = counts.get(key, 0) + 1
    out = []
    for (a, b), n in sorted(counts.items()):
        row = {"a": a, "b": b, "pairs": n, "lambda_true": None, "lambda_null": None, "llr": None, "probability": None}
        if lam and dint:
            ends = min(_end_depth(raw["depth"][a[0]], a[1], reach), _end_depth(raw["depth"][b[0]], b[1], reach))
            lt = lam * ends / dint
            if lt > 0:
                ln = max(null_fraction * lt, NULL_FLOOR)
                llr = n * math.log(lt / ln) - (lt - ln)
                row.update(lambda_true=lt, lambda_null=ln, llr=llr, probability=1 / (1 + math.exp(-max(-700, min(700, llr)))))
        out.append(row)
    return out, model, lam


def masks(raw, lengths):
    """([{"record", "start", "end", "reason", "value"}], masked windows, windows assessed, ambiguous reads, reads)."""
    merged, masked, windows = [], 0, 0
    for rec, n in lengths.items():
        depth = raw["depth"][rec]
        count = max(1, n // WINDOW)
        means = []
        for i in range(count):
            lo, hi = i * WINDOW, (n if i == count - 1 else (i + 1) * WINDOW)
            means.append(sum(depth[lo:hi]) / max(1, hi - lo))
        median = statistics.median(means) if means else 0
        reasons = []
        for i, m in enumerate(means):
            a, t = raw["ambiguous"][rec][min(i, len(raw["ambiguous"][rec]) - 1)], raw["reads"][rec][min(i, len(raw["reads"][rec]) - 1)]
            if m < 0.5:
                reasons.append(("uncovered", m))
            elif median >= 2 and m < LOW_WINDOW * median:
                reasons.append(("low_depth", m))
            elif median >= 2 and m > EXCESS_WINDOW * median:
                reasons.append(("excess_depth", m))
            elif t >= MIN_WINDOW_READS and a / t >= AMBIGUOUS_SHARE:
                reasons.append(("ambiguous", a / t))
            else:
                reasons.append(None)
        windows += count
        masked += sum(1 for r in reasons if r)
        i = 0
        while i < count:
            if reasons[i] is None:
                i += 1
                continue
            j = i
            while j + 1 < count and reasons[j + 1] and reasons[j + 1][0] == reasons[i][0]:
                j += 1
            merged.append({"record": rec, "start": i * WINDOW, "end": n if j == count - 1 else (j + 1) * WINDOW, "reason": reasons[i][0],
                           "value": sum(r[1] for r in reasons[i:j + 1]) / (j - i + 1)})
            i = j + 1
    return merged, masked, windows, sum(sum(v) for v in raw["ambiguous"].values()), sum(sum(v) for v in raw["reads"].values())


def link_fraction(group, lengths, joined):
    """Share of the group's bases in its largest set of records linked by a joined junction between two different records."""
    parent = {r: r for r in group}

    def find(x):
        from plasbench_common import union_find_root
        return union_find_root(parent, x)
    for j in joined:
        a, b = j["a"][0], j["b"][0]
        if a in parent and b in parent and a != b:
            parent[find(a)] = find(b)
    size = {}
    for r in group:
        size[find(r)] = size.get(find(r), 0) + lengths[r]
    total = sum(lengths[r] for r in group)
    return max(size.values()) / total if total else 0.0


def summarise(raw, lengths, groups=None):
    """Everything one prediction's reads say about its joins and masks.

    groups: [[record, ...]] (the bins that hold more than one record); default none. Returns {"junctions", "masks", "metrics": {metric: (value, status)}}."""
    junc, model, lam = junctions(raw, lengths)
    mask, masked, windows, amb, reads = masks(raw, lengths)
    joined = [j for j in junc if j["probability"] is not None and j["probability"] >= JOINED]
    ends = {(r, s) for r in lengths for s in "LR"}
    touched = {j["a"] for j in joined} | {j["b"] for j in joined}
    metrics = {}
    if lam is None:
        metrics["ends_joined_fraction"] = ("", "records_too_short_for_a_pair_rate")
    else:
        metrics["ends_joined_fraction"] = (len(ends & touched) / len(ends), "ok")
    multi = [g for g in (groups or []) if len(g) > 1]
    metrics["bin_linked_fraction"] = (min(link_fraction(g, lengths, joined) for g in multi), "ok") if multi and lam is not None else ("", "no_multi_contig_bin" if not multi else "records_too_short_for_a_pair_rate")
    metrics["masked_fraction"] = (masked / windows, "ok") if windows else ("", "no_prediction")
    metrics["ambiguous_read_fraction"] = (amb / reads, "ok") if reads else ("", "no_reads_mapped")
    metrics["junction_pairs_assessed"] = (sum(j["pairs"] for j in junc), "ok")
    return {"junctions": junc, "masks": mask, "metrics": metrics, "insert_maximum": model["reach"], "insert_model": model}
