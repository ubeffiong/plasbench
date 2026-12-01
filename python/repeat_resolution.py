#!/usr/bin/env python3
"""
repeat_resolution.py -- score the predicted sequence that the primary alignment filters leave out.

The registered scorers keep primary alignments that pass length, identity, MAPQ and query-coverage filters. Predicted
bases outside them cost nothing and earn nothing. That includes every repeat present on more than one molecule (MAPQ 0),
such as an insertion sequence shared by the chromosome and a plasmid, and the aligned part of a chimeric record that
fails the coverage filter. This module classifies those bases from an all-placements alignment
(`minimap2 -c --secondary=yes`) and says how the score would move:

  chromosome only   every placement is on a chromosome: the sequence can only be chromosome  -> false positive
  plasmid only      every placement is on a plasmid                                          -> true positive
  mixed             placements on both: undecidable from the sequence                        -> LOWER bound charges it to a
                                                                                               chromosome, UPPER credits a plasmid
  no alignment      no placement passes length and identity                                  -> charged only by the STRICT value

Rules:
  * A predicted base claims at most ONE reference placement, so a repeat can never be credited on several molecules.
  * Among several placements of the same class, the one covering the most reference bases not yet covered is used.
  * Bases aligning only to sequences absent from the truth table are neither charged nor counted as unaligned.
  * The registered metrics are not changed. These are added columns (suffix `_resolved_lower`, `_resolved_upper`,
    `_resolved_strict`); which of them, if any, becomes a headline is a protocol decision (config/prereg.tsv).
  * minimap2 reports a limited number of secondary placements (-N), so a repeat with more copies than that may be
    classified from a subset.

Standard library only.
"""

from collections import defaultdict

from plasbench_common import iter_paf, paf_identity

CATEGORIES = ("multimap_chromosome_bp", "multimap_plasmid_bp", "multimap_mixed_bp", "noalignment_pred_bp")


def merge(intervals):
    merged = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def uncovered(start, end, covered):
    """Bases of [start, end) not in the merged interval list `covered`."""
    free = end - start
    for left, right in covered:
        free -= max(0, min(end, right) - max(start, left))
    return free


def retained(row, min_length, min_identity, min_mapq, min_query_coverage):
    """True when the registered filters of score_plasmids.py keep this primary row."""
    if "tp:A:S" in row["tags"]:
        return False
    coverage = abs(row["qend"] - row["qstart"]) / row["qlen"] if row["qlen"] else 0.0
    return (row["block_length"] >= min_length and paf_identity(row["matches"], row["block_length"]) >= min_identity
            and row["mapq"] >= min_mapq and coverage >= min_query_coverage)


def project(row, start, end):
    """The reference interval of query segment [start, end) under one alignment (linear within the alignment block)."""
    span = row["qend"] - row["qstart"]
    scale = (row["tend"] - row["tstart"]) / span if span else 0.0
    if row["strand"] == "-":
        left, right = row["tend"] - (end - row["qstart"]) * scale, row["tend"] - (start - row["qstart"]) * scale
    else:
        left, right = row["tstart"] + (start - row["qstart"]) * scale, row["tstart"] + (end - row["qstart"]) * scale
    return max(0, int(round(left))), min(row["tlen"], int(round(right)))


def resolve(primary_paf, all_paf, truth, pred_lengths, covered_by_query, min_length=1, min_identity=0.0, min_mapq=0,
            min_query_coverage=0.0):
    """Classify the predicted bases the registered filters leave out.

    truth: {sequence id: (molecule type, length)}. covered_by_query: {target: [(record, start, end)]} of the retained
    primary alignments (what the registered score already counts). Returns {"counts": {category: query bp},
    "lower": {record: [(target, start, end)]}, "upper": {...}}: the extra reference intervals each bound adds, or None
    when either alignment file is missing (not measured, never zero).
    """
    import os
    if not all_paf or not os.path.isfile(all_paf) or not os.path.isfile(primary_paf):
        return None
    taken = defaultdict(list)       # record -> query intervals the registered score already uses
    for row in iter_paf(primary_paf, strict=True):
        if row["qname"] in pred_lengths and row["tname"] in truth and retained(row, min_length, min_identity, min_mapq, min_query_coverage):
            taken[row["qname"]].append(tuple(sorted((row["qstart"], row["qend"]))))
    placements, elsewhere, seen = defaultdict(list), defaultdict(list), set()
    for path in (primary_paf, all_paf):
        for row in iter_paf(path, strict=True, label="all-placements PAF"):
            name = row["qname"]
            if name not in pred_lengths or row["block_length"] < min_length \
                    or paf_identity(row["matches"], row["block_length"]) < min_identity:
                continue
            key = (name, row["qstart"], row["qend"], row["tname"], row["tstart"], row["tend"])
            if key in seen:
                continue
            seen.add(key)
            if row["tname"] in truth:
                placements[name].append(row)
            else:
                elsewhere[name].append((row["qstart"], row["qend"]))

    reference = {"lower": defaultdict(list), "upper": defaultdict(list)}
    for target, entries in covered_by_query.items():
        merged = merge([(s, e) for _, s, e in entries])
        reference["lower"][target] = merged
        reference["upper"][target] = [list(i) for i in merged]
    counts = dict.fromkeys(CATEGORIES, 0)
    extra = {"lower": defaultdict(list), "upper": defaultdict(list)}

    segments = []
    for name, length in pred_lengths.items():
        done = merge(taken.get(name, ()))
        points = {0, length}
        for start, end in done:
            points.update((start, end))
        for row in placements.get(name, ()):
            points.update((max(0, row["qstart"]), min(length, row["qend"])))
        for start, end in elsewhere.get(name, ()):
            points.update((max(0, start), min(length, end)))
        ordered = sorted(p for p in points if 0 <= p <= length)
        for start, end in zip(ordered, ordered[1:]):
            if uncovered(start, end, done) == end - start:
                segments.append((end - start, name, start, end))

    # Longest first, then by name and position: deterministic, and long placements claim reference space before short ones.
    for size, name, start, end in sorted(segments, key=lambda s: (-s[0], s[1], s[2])):
        here = [r for r in placements.get(name, ()) if r["qstart"] <= start and r["qend"] >= end]
        if not here:
            if not any(s <= start and e >= end for s, e in elsewhere.get(name, ())):
                counts["noalignment_pred_bp"] += size
            continue
        by_class = {"CHROMOSOME": [], "PLASMID": []}
        for row in here:
            left, right = project(row, start, end)
            if right > left:
                by_class[truth[row["tname"]][0]].append((row["tname"], left, right))
        chrom, plasmid = by_class["CHROMOSOME"], by_class["PLASMID"]
        if chrom and plasmid:
            counts["multimap_mixed_bp"] += size
        elif plasmid:
            counts["multimap_plasmid_bp"] += size
        elif chrom:
            counts["multimap_chromosome_bp"] += size
        else:
            continue
        for bound, preferred in (("lower", chrom or plasmid), ("upper", plasmid or chrom)):
            covered = reference[bound]
            target, left, right = min(preferred, key=lambda p: (-uncovered(p[1], p[2], covered.get(p[0], [])), p[0], p[1]))
            covered[target] = merge([tuple(i) for i in covered.get(target, [])] + [(left, right)])
            extra[bound][name].append((target, left, right))
    return {"counts": counts, "lower": dict(extra["lower"]), "upper": dict(extra["upper"])}
