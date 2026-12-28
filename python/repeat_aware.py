#!/usr/bin/env python3
"""Repeat-aware evaluation of what each tool keeps of repeated insertion sequences (docs/REPEAT_AWARE_DESIGN.md).

  python python/repeat_aware.py copies --results-dir results --data-dir data --samples sheet.tsv --scores results/scores.tsv \
      --out-prefix results/benchmark

This sits on top of is_retention.py: it reads the same truth tables and the same alignments (stage 5) with the same registered filters and writes
NEW tables only; no existing table, score or ranking is read back, rewritten or changed. Nothing is written when no isolate has annotated IS.

copies  (benchmark.reference_repeat_groups.tsv, benchmark.is_copy_recovery.tsv, benchmark.is_copy_recovery_summary.tsv)
  A reference COPY GROUP is a set of IS copies of one plasmid whose sequences are alike (pairwise identity and coverage from config/repeat_aware.tsv),
  whatever family they are labelled with. Identical copies cannot be told apart by their own sequence, so one reconstructed region may match several of
  them; a family label never stands for a copy. Each reference copy gets ONE primary outcome:
    fully_recovered            one record holds the whole copy (and, for a copy in a group of several, its unique flank anchors it to this copy)
    partially_recovered        part of the copy only
    split_across_contigs       the whole copy is covered, but only by several records together
    ambiguous_copy_assignment  a reconstructed region matches this copy, but nothing anchors it to this copy rather than a sister copy, and there are
                               enough regions for every copy (so no copy need be missing)
    potentially_collapsed      the group has fewer reconstructed regions than reference copies, and this copy is among those that regions cannot be
                               assigned to. This is the arithmetic of the output (fewer copies than the reference), not proof of what the assembler did
    unplaced                   a record matches the whole copy but cannot be placed on this plasmid under the registered filters
    missed                     no qualifying reconstructed representation
    not_evaluable              no all-placements alignment was written, so the record cannot be looked at beyond the primary alignment
  and flags (flank_state, group size, reconstructed regions). A collapse needs flank evidence: regions that ARE anchored to one copy each are taken
  out first; only the rest are counted. A failed run recovered nothing (as on the leaderboard).

fragmentation  (benchmark.is_region_fragmentation.tsv, benchmark.is_region_fragmentation_summary.tsv)
  For every IS copy on a reference plasmid and every window size (config/repeat_aware.tsv), the reference window [start - w, end + w] (wrapping on a circular
  plasmid) is looked at: how many records and alignment blocks cover it, whether one record holds it whole, whether a record ends inside the IS or inside
  the flank, and whether the two flanks are on one record, on records of one bin or of different bins. Windows of the same size centred where no IS lies
  are measured the same way, so that a break near an IS is compared with a break anywhere. A break near an IS is never put down to the IS: the control
  windows and the number of reference copies of that sequence are beside it. Classes: continuous, fragmented_same_bin, fragmented_different_bins,
  fragmented_bin_unknown (no bin file), one_flank_missing, both_flanks_missing, unplaced, not_evaluable.

arg  (benchmark.arg_recovery.tsv, benchmark.arg_mge_linkage.tsv, benchmark.arg_mge_summary.tsv)
  ARG recovery is by sequence: a reference resistance gene is recovered when one record's alignment chain covers it (fully_recovered, partially_recovered,
  split_across_contigs, unplaced, missed, not_evaluable); a gene name in a reconstructed annotation is never used. Linkage is judged on pairs of a gene and
  a mobile element on the same plasmid: an IS copy within 1, 5 or 10 kb (the tier is the smallest that holds the distance; the exact distance, relative
  orientation and the features between them are kept) and any curated structure (composite transposon, resistance island, integron) that holds the gene.
  Classes: physical_linkage_preserved (one chain holds both and what lies between), same_bin_not_linked, different_bins, separate_records (no bin file),
  linkage_disrupted (both recovered on one record but not as one colinear chain, or a broken curated structure), arg_recovered_mge_missing,
  mge_recovered_arg_missing, both_missing, unplaced, not_evaluable. A shared bin is never reported as physical linkage. The proximity tiers are
  analytical distances, not evidence of mobility.

Standard library only.
"""

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
import is_loci  # noqa: E402
import is_retention as retention  # noqa: E402
from aggregate_results import read_failed_samples  # noqa: E402
from plasbench_common import iter_fasta  # noqa: E402
from resampling import interval  # noqa: E402

ALGORITHM_REVISION = 1           # raise when the grouping, matching or classification changes (cached results then stop matching)
IS = "insertion_sequence"
CLASSES = ("fully_recovered", "partially_recovered", "split_across_contigs", "ambiguous_copy_assignment", "potentially_collapsed", "unplaced", "missed",
           "not_evaluable")
GROUP_FIELDS = ("study_id", "isolate_id", "reference_replicon_id", "group_id", "feature_id", "element", "family", "start", "end", "group_size",
                "group_families", "identity_min", "identity_max", "genome_group_size")
COPY_FIELDS = ("study_id", "isolate_id", "reference_replicon_id", "tool_id", "analysis_track", "feature_id", "element", "family", "start", "end",
               "group_id", "reference_copies_in_group", "reconstructed_regions_in_group", "recovery_class", "flank_state", "alignment_identity",
               "reference_coverage", "query_coverage", "reconstructed_record", "replicon_assignment", "assignment_confidence", "collapse_event_id",
               "confidence", "evidence")
SUMMARY_FIELDS = ("tool_id", "analysis_track", "scope", "n_copies", "n_plasmids", "n_studies", "n_repeated_copies", "n_repeated_groups") + CLASSES + (
    "copy_recovery_rate", "ci_low", "ci_high", "collapse_rate", "missing_rate", "partial_rate", "copy_number_difference_mean", "family_recovery_rate",
    "full_length_rate", "underpowered")
FRAGMENT_CLASSES = ("continuous", "fragmented_same_bin", "fragmented_different_bins", "fragmented_bin_unknown", "one_flank_missing", "both_flanks_missing",
                    "unplaced", "not_evaluable")
FRAGMENT_FIELDS = ("study_id", "isolate_id", "reference_replicon_id", "tool_id", "analysis_track", "feature_id", "window_type", "window_bp", "window_start",
                   "window_end", "reference_copies_in_group", "n_records", "n_blocks", "covered_fraction", "left_flank_fraction", "right_flank_fraction",
                   "fragmentation_class", "break_in_is", "break_in_window", "nearest_break_bp", "bins", "has_gap", "evidence")
FRAGMENT_SUMMARY_FIELDS = ("tool_id", "analysis_track", "window_bp", "window_type", "n_windows", "n_plasmids", "n_studies") + FRAGMENT_CLASSES + (
    "continuous_rate", "ci_low", "ci_high", "records_mean", "records_median", "break_in_is_rate", "break_in_window_rate", "both_flanks_rate",
    "continuous_difference_vs_control", "difference_ci_low", "difference_ci_high", "underpowered")
ARG_CLASSES = ("fully_recovered", "partially_recovered", "split_across_contigs", "unplaced", "missed", "not_evaluable")
LINK_CLASSES = ("physical_linkage_preserved", "same_bin_not_linked", "different_bins", "separate_records", "linkage_disrupted", "arg_recovered_mge_missing",
                "mge_recovered_arg_missing", "both_missing", "unplaced", "not_evaluable")
ARG_FIELDS = ("study_id", "isolate_id", "reference_replicon_id", "tool_id", "analysis_track", "arg_id", "gene", "start", "end", "recovery_class",
              "reference_coverage", "reconstructed_record", "bin_id", "replicon_assignment", "nearest_is_tier", "in_curated_structure", "evidence")
LINK_FIELDS = ("study_id", "isolate_id", "reference_replicon_id", "tool_id", "analysis_track", "arg_id", "gene", "mge_id", "mge_type", "mge_name", "proximity_tier",
               "distance_bp", "orientation", "features_between", "in_curated_structure", "arg_state", "mge_state", "linkage_class", "arg_replicon_assignment",
               "mge_replicon_assignment", "correct_replicon", "evidence")
ARG_SUMMARY_FIELDS = ("tool_id", "analysis_track", "measure", "group", "numerator", "denominator", "n_plasmids", "n_studies", "rate", "ci_low", "ci_high", "underpowered")
TIERS = ("1kb", "5kb", "10kb")
COMPLEXITY_FIELDS = ("study_id", "isolate_id", "reference_replicon_id", "length", "is_copy_count", "is_family_count", "is_density_per_100kb", "repeat_burden_bp",
                     "repeat_burden_fraction", "repeated_family_count", "repeated_group_count", "grouped_copy_count", "identical_copy_count", "arg_count",
                     "arg_associated_is_count", "composite_transposon_count", "shared_with_chromosome_count", "is_stratum")
PERFORMANCE_FIELDS = ("tool_id", "analysis_track", "stratifier", "stratum", "outcome", "n_plasmids", "n_isolates", "n_studies", "value", "ci_low", "ci_high",
                      "underpowered")
MODEL_FIELDS = ("tool_id", "analysis_track", "outcome", "predictor", "model", "n_plasmids", "n_isolates", "estimate", "odds_ratio", "ci_low", "ci_high", "se", "p_value",
                "converged", "exploratory", "note")
PAIR_FIELDS = ("analysis_track", "stratifier", "stratum", "outcome", "tool_a", "tool_b", "paired_plasmids", "paired_studies", "mean_difference", "p_value",
               "p_value_holm", "underpowered")
AMBIGUITY_CLASSES = ("uniquely_resolved", "partially_resolved", "repeat_ambiguous", "replicon_ambiguous", "insufficient_evidence", "not_evaluable")
AMBIGUITY_FIELDS = ("study_id", "isolate_id", "reference_replicon_id", "tool_id", "analysis_track", "group_id", "reference_copies", "identity_min", "identity_max",
                    "group_families", "reconstructed_regions", "n_anchored", "n_ambiguous", "n_collapsed", "n_missed", "n_partial", "resolution_class", "evidence")
AMBIGUITY_SUMMARY_FIELDS = ("tool_id", "analysis_track") + AMBIGUITY_CLASSES + ("n_groups", "n_plasmids", "uniquely_resolved_rate", "repeat_ambiguous_rate",
                                                                               "ambiguous_among_unresolved", "underpowered")
SENSITIVITY_FIELDS = ("group_identity", "group_coverage", "n_plasmids_with_repeated_groups", "n_repeated_groups", "n_grouped_copies", "n_identical_copies")
SUFFIXES = ("reference_repeat_groups", "is_copy_recovery", "is_copy_recovery_summary", "is_region_fragmentation", "is_region_fragmentation_summary",
            "arg_recovery", "arg_mge_linkage", "arg_mge_summary",
            "repeat_complexity", "repeat_complexity_sensitivity", "repeat_resolution_ambiguity", "repeat_resolution_ambiguity_summary",
            "repeat_complexity_performance", "repeat_complexity_models", "repeat_complexity_pairs")
COPY_TABLES = ("reference_repeat_groups", "is_copy_recovery", "is_copy_recovery_summary")
ARG_TABLES = ("arg_recovery", "arg_mge_linkage", "arg_mge_summary")
COMPLEXITY_TABLES = ("repeat_complexity", "repeat_complexity_sensitivity", "repeat_resolution_ambiguity", "repeat_resolution_ambiguity_summary",
                     "repeat_complexity_performance", "repeat_complexity_models", "repeat_complexity_pairs")


def settings(path=ROOT / "config" / "repeat_aware.tsv"):
    with open(path, newline="", encoding="utf-8") as handle:
        return {r["key"]: r["value"] for r in csv.DictReader(handle, delimiter="\t")}


# ---- reference copy groups ----

COMPLEMENT = str.maketrans("ACGTacgtN", "TGCAtgcaN")


def revcomp(sequence):
    return sequence.translate(COMPLEMENT)[::-1]


def kmer_set(sequence, k=12):
    return {sequence[i:i + k] for i in range(len(sequence) - k + 1)}


def banded_identity(first, second):
    """Identity of the aligned part of two sequences: 1 - (edit distance - length difference) / shorter length, by a banded alignment whose band is about 8%
    of the longer plus the length difference. The length difference is not counted as a difference here; the coverage test of the grouping is for that."""
    n, m = len(first), len(second)
    if not n or not m:
        return 0.0
    if first == second:
        return 1.0
    diff = abs(n - m)
    band = max(16, int(0.08 * max(n, m))) + diff
    big = n + m + 1
    previous = {j: j for j in range(0, min(m, band) + 1)}
    for i in range(1, n + 1):
        low, high = max(0, i - band), min(m, i + band)
        current = {}
        for j in range(low, high + 1):
            if j == 0:
                current[j] = i
                continue
            cost = 0 if first[i - 1] == second[j - 1] else 1
            current[j] = min(previous.get(j - 1, big) + cost, previous.get(j, big) + 1, current.get(j - 1, big) + 1)
        previous = current
    edit = previous.get(m, big)
    return max(0.0, 1.0 - max(0, edit - diff) / min(n, m))


def pair_similarity(first, second):
    """(identity, coverage) of two copies, the better strand. Coverage is the shorter length over the longer: a copy and a truncated sister are not one group."""
    if not first or not second:
        return 0.0, 0.0
    coverage = min(len(first), len(second)) / max(len(first), len(second))
    best = 0.0
    other = revcomp(second)
    for candidate in (second, other):
        if first == candidate:
            return 1.0, coverage
        shared = len(kmer_set(first) & kmer_set(candidate)) / max(1, min(len(kmer_set(first)), len(kmer_set(candidate))))
        if shared < 0.4:
            continue
        best = max(best, banded_identity(first, candidate))
    return best, coverage


def locus_sequence(reference, locus, circular_ids):
    """The bases of a locus; a negative start is a copy across the origin of a circular sequence."""
    sequence = reference.get(locus["sequence_id"], "")
    start, end = locus["start"], locus["end"]
    if start < 0:
        return sequence[start:] + sequence[:end]
    return sequence[start:end]


def group_identity(size, low, high):
    """(minimum, maximum) pairwise identity of a copy group as table cells. A copy with no similar sister has no pair to compare: blank, never 1.0."""
    return (retention.number(low), retention.number(high)) if size > 1 else ("", "")


def copy_groups(loci, reference, circular_ids, identity, coverage, sims_out=None):
    """{feature index: (group id, group size, min identity, max identity)}: connected sets of copies of one sequence, grouped by similarity."""
    by_sequence = defaultdict(list)
    for index, locus in enumerate(loci):
        by_sequence[locus["sequence_id"]].append(index)
    parent = list(range(len(loci)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    sims, covers = {}, {}
    texts = {i: locus_sequence(reference, loci[i], circular_ids).upper() for i in range(len(loci))}
    for members in by_sequence.values():
        for a_pos, a in enumerate(members):
            for b in members[a_pos + 1:]:
                ident, cover = pair_similarity(texts[a], texts[b])
                sims[(a, b)] = ident
                covers[(a, b)] = cover
                if ident >= identity and cover >= coverage:
                    parent[find(a)] = find(b)
    if sims_out is not None:
        sims_out.update({k: (v, covers[k]) for k, v in sims.items()})
    groups = defaultdict(list)
    for i in range(len(loci)):
        groups[find(i)].append(i)
    out = {}
    for number, (_, members) in enumerate(sorted(groups.items(), key=lambda kv: min(kv[1])), start=1):
        values = [sims[(a, b)] for a in members for b in members if a < b and (a, b) in sims]
        for i in members:
            out[i] = ("G%d" % number, len(members), min(values) if values else 1.0, max(values) if values else 1.0)
    return out


# ---- reconstructed regions and the primary outcome of each copy ----

def representations(prediction, sequence_id, intervals, full):
    """[{record, qstart, qend, candidates}]: each distinct reconstructed region that covers at least `full` of some reference copy of the group.
    `intervals` is {member index: (start, end)}. Rows of one record that share more than half their bases are one region. Needs the all-placements PAF."""
    length = prediction.lengths.get(sequence_id, 0) if sequence_id in prediction.circular else 0
    found = []
    for row in prediction.placements:
        if row["tname"] != sequence_id:
            continue
        left, right = sorted((row["tstart"], row["tend"]))
        candidates = set()
        for index, (start, end) in intervals.items():
            shifts = (-length, 0, length) if length else (0,)
            held = max(max(0, min(right + s, end) - max(left + s, start)) for s in shifts)
            if end > start and held / (end - start) >= full:
                candidates.add(index)
        if candidates:
            q0, q1 = sorted((row["qstart"], row["qend"]))
            found.append({"record": row["qname"], "qstart": q0, "qend": q1, "candidates": candidates, "row": row})
    regions = []
    for item in sorted(found, key=lambda r: (r["record"], r["qstart"], r["qend"])):
        for region in regions:
            if region["record"] == item["record"] and min(region["qend"], item["qend"]) - max(region["qstart"], item["qstart"]) > 0.5 * min(
                    region["qend"] - region["qstart"], item["qend"] - item["qstart"]):
                region["candidates"] |= item["candidates"]
                region["qstart"], region["qend"] = min(region["qstart"], item["qstart"]), max(region["qend"], item["qend"])
                break
        else:
            regions.append(dict(item))
    return regions


def classify_group(members, regions, checked):
    """{member index: (class, flank_state, confidence, collapse?, evidence)} for one copy group of one tool.

    members: {index: {"outcome": is_retention outcome, "record": record, "split": whole copy covered only by several records}}
    regions: the group's reconstructed regions ({"record", "candidates"}); checked: whether the all-placements PAF was written."""
    n = len(members)
    out, pending = {}, []
    anchored_records = {}
    for index, m in members.items():
        outcome = m["outcome"]
        if not outcome:
            out[index] = ("not_evaluable", "", "", False, "no all-placements alignment, so a record holding the copy cannot be seen")
        elif outcome in ("joined", "one_side_joined"):
            out[index] = ("fully_recovered", outcome, "high", False, "one record holds the copy with unique sequence beside it")
            anchored_records[index] = m["record"]
        elif outcome == "unjoined" and n == 1:
            out[index] = ("fully_recovered", "unjoined", "medium", False, "one record holds the copy; the record ends at it, but no sister copy competes")
        elif outcome == "truncated":
            out[index] = (("split_across_contigs", "", "medium", False, "the whole copy is covered only by several records")
                          if m.get("split") else ("partially_recovered", "", "medium", False, "part of the copy is covered"))
        elif outcome == "unplaceable" and n == 1:
            out[index] = ("unplaced", "", "low", False, "a record matches the whole copy but cannot be placed on this plasmid under the filters")
        else:
            pending.append(index)         # unjoined, unplaceable or missed copy of a group of several, or a missed copy that a region may still match
    # regions anchored to one copy are taken out first: a record with unique flank on a copy is that copy
    regions = [dict(r) for r in regions]
    used = []
    for index, record in anchored_records.items():
        match = next((r for r in regions if r["record"] == record and index in r["candidates"] and id(r) not in used), None)
        if match is None:
            match = {"record": record, "candidates": {index}}
            regions.append(match)
        used.append(id(match))
    free = [r for r in regions if id(r) not in used]
    sisters = set()
    for r in regions:
        sisters |= r["candidates"]
    still = [i for i in pending if members[i]["outcome"] != "missed" or i in sisters]
    for i in pending:
        if i not in still:
            out[i] = ("missed", "", "high" if checked else "low", False, "no reconstructed region covers the copy")
    if not checked:
        for i in still:
            out[i] = ("not_evaluable", "", "", False, "no all-placements alignment, so a shared region cannot be told from a missing copy")
        return out, len(regions)
    deficit = len(still) - len(free)
    covered_by_free = set()
    for r in free:
        covered_by_free |= r["candidates"]
    for i in still:
        if deficit > 0 and i in sisters:
            out[i] = ("potentially_collapsed", "", "medium", True,
                      "the group has %d reference copies and %d reconstructed regions; this copy has no region of its own (an argument from counts, not a proof of what the assembler did)" % (n, len(regions)))
        elif i in covered_by_free:
            out[i] = ("ambiguous_copy_assignment", "", "low", False, "a region matches this copy but nothing anchors it to this copy rather than a sister; there are enough regions for every copy")
        elif i in sisters:
            out[i] = ("ambiguous_copy_assignment", "", "low", False, "its sequence is held by a region anchored to a sister copy; counts do not show a missing copy")
        else:
            out[i] = ("missed", "", "high", False, "no reconstructed region covers the copy")
    return out, len(regions)


def split_across_records(prediction, sequence_id, start, end, full):
    """Whether the whole copy is covered only by several records together (no single chain reaches `full`)."""
    chains_here = prediction.retained.get(sequence_id, [])
    if any(retention.covered(c, start, end) >= full for c in chains_here):
        return False
    pieces = sorted((max(c[0], start), min(c[1], end)) for c in chains_here if retention.covered(c, start, end) > 0)
    records = {c[2] for c in chains_here if retention.covered(c, start, end) > 0}
    if len(records) < 2:
        return False
    covered, edge = 0, start
    for a, b in pieces:
        if b > edge:
            covered += b - max(a, edge)
            edge = b
    return covered / (end - start) >= full


# ---- per isolate and tool ----

def best_row(prediction, sequence_id, start, end, record):
    """The alignment row of `record` that holds most of the locus (for identity and coverage columns); None when there is none."""
    best, best_held = None, 0
    for row in prediction.placements:
        if row["tname"] != sequence_id or row["qname"] != record:
            continue
        left, right = sorted((row["tstart"], row["tend"]))
        held = max(0, min(right, end) - max(left, start))
        if held > best_held:
            best, best_held = row, held
    return best


def read_reference(sample_dir):
    path = Path(sample_dir) / "reference.fna"
    if not path.is_file():
        return {}
    return {name: sequence for name, _, sequence in iter_fasta(str(path))}


def load_isolate(data_dir, sample, params):
    """(truth tuple, plasmid IS loci, copy groups) of one isolate, or None when it has no annotated IS."""
    truth = retention.isolate_truth(Path(data_dir) / sample)
    if truth is None:
        return None
    reference = read_reference(Path(data_dir) / sample)
    loci = [l for l in truth[2] if l["sequence_id"] in truth[0] and truth[0][l["sequence_id"]][0] == "PLASMID"
            and l["end"] > l["start"] and l["end"] <= truth[0][l["sequence_id"]][1]]
    loci.sort(key=lambda f: (f["sequence_id"], f["start"]))
    sims = {}
    grouped = copy_groups(loci, reference, truth[1], params["identity"], params["coverage"], sims) if reference else {}
    return truth, loci, grouped, sims


def assess(results_dir, data_dir, runs, studies, failed, filters, options, params, groups_out=None, cache=None):
    """(copy rows) over [(sample, tool, analysis track)]; groups_out receives the reference group rows once per isolate."""
    rows, seen_groups = [], set()
    cache = {} if cache is None else cache
    full = options["full_coverage"]
    for sample, tool, track in sorted(runs):
        if sample not in cache:
            cache[sample] = load_isolate(data_dir, sample, params)
        if cache[sample] is None:
            continue
        (truth_table, circular, all_loci, _), loci, grouped, _sims = cache[sample]
        lengths = {name: length for name, (_, length) in truth_table.items()}
        loaded = retention.predictions(results_dir, sample, tool, lengths, circular, filters, options, sample in failed.get(tool, ()))
        if loaded is None:
            continue
        prediction, membership, matches = loaded
        study = studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
        ids = {i: is_loci.feature_id(sample, l["sequence_id"], IS, l.get("label", ""), l["start"], l["end"]) for i, l in enumerate(loci)}
        if groups_out is not None and sample not in seen_groups:
            seen_groups.add(sample)
            chromosomal = [l for l in all_loci if truth_table.get(l["sequence_id"], ("",))[0] != "PLASMID"]
            for i, l in enumerate(loci):
                gid, size, lo, hi = grouped.get(i, ("", 1, 1.0, 1.0))
                members = [loci[j] for j in range(len(loci)) if grouped.get(j, ("",))[0] == gid] if gid else [l]
                groups_out.append({"study_id": study, "isolate_id": sample, "reference_replicon_id": l["sequence_id"], "group_id": gid, "feature_id": ids[i],
                                   "element": l.get("label", ""), "family": retention.family_of(l), "start": l["start"], "end": l["end"], "group_size": size,
                                   "group_families": ";".join(sorted({retention.family_of(m) for m in members})), "identity_min": group_identity(size, lo, hi)[0],
                                   "identity_max": group_identity(size, lo, hi)[1], "genome_group_size": size + (len(chromosomal) if chromosomal and size > 1 else 0)
                                   if grouped.get(i) else 1})
        taken = {}
        outcomes = {}
        for i, l in enumerate(loci):
            outcomes[i] = prediction.copy_outcome(l["sequence_id"], l["start"], l["end"], taken)
        by_group = defaultdict(list)
        for i in range(len(loci)):
            by_group[grouped.get(i, ("S%d" % i,))[0]].append(i)
        for gid, indexes in sorted(by_group.items()):
            sequence_id = loci[indexes[0]]["sequence_id"]
            members = {i: {"outcome": outcomes[i][0], "record": outcomes[i][2], "split": False} for i in indexes}
            for i in indexes:
                if members[i]["outcome"] == "truncated":
                    members[i]["split"] = split_across_records(prediction, sequence_id, loci[i]["start"], loci[i]["end"], full)
            intervals = {i: (loci[i]["start"], loci[i]["end"]) for i in indexes}
            regions = representations(prediction, sequence_id, intervals, full) if prediction.checked else []
            result, region_count = classify_group(members, regions, prediction.checked)
            event = "%s:%s:%s" % (sample, tool, gid)
            for i in indexes:
                klass, flank, confidence, collapse, evidence = result[i]
                l = loci[i]
                outcome, chain, record = outcomes[i]
                row = best_row(prediction, l["sequence_id"], l["start"], l["end"], record) if record else None
                level = is_loci.confidence(l.get("source", ""), l.get("completeness", ""), l["start"], l["end"], lengths[l["sequence_id"]],
                                           l["sequence_id"] in circular)
                rows.append({
                    "study_id": study, "isolate_id": sample, "reference_replicon_id": l["sequence_id"], "tool_id": tool, "analysis_track": track,
                    "feature_id": ids[i], "element": l.get("label", ""), "family": retention.family_of(l), "start": l["start"], "end": l["end"],
                    "group_id": gid, "reference_copies_in_group": len(indexes), "reconstructed_regions_in_group": region_count if prediction.checked else "",
                    "recovery_class": klass, "flank_state": flank,
                    "alignment_identity": retention.number(row["matches"] / row["block_length"]) if row and row["block_length"] else "",
                    "reference_coverage": retention.number(retention.covered(chain, l["start"], l["end"])) if chain else "",
                    "query_coverage": retention.number((abs(row["qend"] - row["qstart"]) / row["qlen"])) if row and row.get("qlen") else "",
                    "reconstructed_record": record,
                    "replicon_assignment": retention.placement(outcome, record, l["sequence_id"], membership, matches) if outcome else "",
                    "assignment_confidence": confidence, "collapse_event_id": event if collapse else "", "confidence": level, "evidence": evidence})
    return rows


# ---- fragmentation of the reference window around each IS copy ----

MISSING_FLANK = 0.05      # a flank with less than this share covered by any record counts as not recovered


def union_length(pieces, start, end):
    covered, edge = 0, start
    for a, b in sorted((max(a, start), min(b, end)) for a, b in pieces if min(b, end) > max(a, start)):
        if b > edge:
            covered += b - max(a, edge)
            edge = b
    return covered


def distinct_chains(chains_here, length, ring):
    """Chains once each: on a ring every chain also sits one turn before and after, so two copies of one chain are one."""
    seen, out = set(), []
    for c in sorted(chains_here, key=lambda c: (c[2], c[0], c[1])):
        key = (c[2], c[0] % length if ring and length else c[0], c[1] - c[0])
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def window_state(prediction, membership, sequence_id, start, end, w, full):
    """The dict of one window [start - w, end + w] of one plasmid under one tool; None when the window cannot be assessed (larger than a ring, or empty)."""
    length = prediction.lengths.get(sequence_id, 0)
    ring = sequence_id in prediction.circular
    ws, we = start - w, end + w
    if not ring:
        ws, we = max(0, ws), min(length, we)
    if we <= ws or (ring and we - ws > length):
        return None
    chains_here = [c for c in prediction.retained.get(sequence_id, []) if min(c[1], we) > max(c[0], ws)]
    chains_here = distinct_chains(chains_here, length, ring)
    pieces = [(c[0], c[1]) for c in chains_here]
    left_len, right_len = max(0, start - ws), max(0, we - end)
    covered = union_length(pieces, ws, we) / (we - ws)
    left = union_length(pieces, ws, start) / left_len if left_len else None
    right = union_length(pieces, end, we) / right_len if right_len else None
    records = sorted({c[2] for c in chains_here})
    breaks = [b for c in chains_here for b in (c[0], c[1]) if ws < b < we and (ring or 0 < b < length)]
    distance = min((0 if start <= b <= end else min(abs(b - start), abs(b - end)) for b in breaks), default=None)
    gap = covered < 1.0
    if not chains_here:
        near = prediction.checked and any(r["tname"] == sequence_id and min(max(r["tstart"], r["tend"]), we) - max(min(r["tstart"], r["tend"]), ws) > 0.5 * (end - start)
                                          for r in prediction.placements)
        klass = "unplaced" if near else "both_flanks_missing"
    elif (left is not None and left < MISSING_FLANK) and (right is not None and right < MISSING_FLANK):
        klass = "both_flanks_missing"
    elif (left is not None and left < MISSING_FLANK) or (right is not None and right < MISSING_FLANK):
        klass = "one_flank_missing"
    elif any(retention.covered(c, ws, we) >= full for c in chains_here):
        klass = "continuous"
    elif membership is None:
        klass = "fragmented_bin_unknown"
    else:
        bins = {membership.get(r, "") for r in records}
        klass = "fragmented_same_bin" if len(bins) == 1 and "" not in bins else "fragmented_different_bins"
    return {"start": ws, "end": we, "records": records, "blocks": len(chains_here), "covered": covered, "left": left, "right": right, "class": klass,
            "break_in_is": any(start <= b <= end for b in breaks), "break_in_window": bool(breaks), "distance": distance, "gap": gap,
            "bins": sorted({membership.get(r, "") for r in records}) if membership is not None else []}


def control_windows(sample, sequence_id, length, ring, loci, w):
    """[(start, end)]: one window per IS copy of the same size, centred where no IS window lies; fixed by the names, so every tool is measured on the same ones."""
    import random
    rng = random.Random("%s|%s|%d" % (sample, sequence_id, w))
    taken = [(l["start"] - w, l["end"] + w) for l in loci]
    out = []
    for l in loci:
        size = l["end"] - l["start"]
        for _ in range(200):
            centre = rng.randrange(length)
            a, b = centre - size // 2, centre - size // 2 + size
            if not ring and (a - w < 0 or b + w > length):
                continue
            if ring and size + 2 * w > length:
                break
            if all(min(b + w, y) - max(a - w, x) <= 0 and (not ring or (min(b + w + length, y) - max(a - w + length, x) <= 0 and min(b + w - length, y) - max(a - w - length, x) <= 0))
                   for x, y in taken + [(c[0] - w, c[1] + w) for c in out]):
                out.append((a, b))
                break
    return out


def assess_fragmentation(results_dir, data_dir, runs, studies, failed, filters, options, params, windows, cache=None):
    """Window rows (IS windows and control windows) over [(sample, tool, analysis track)]."""
    rows = []
    cache = {} if cache is None else cache
    full = options["full_coverage"]
    for sample, tool, track in sorted(runs):
        if sample not in cache:
            cache[sample] = load_isolate(data_dir, sample, params)
        if cache[sample] is None:
            continue
        (truth_table, circular, _, _), loci, grouped, _sims = cache[sample]
        lengths = {name: length for name, (_, length) in truth_table.items()}
        loaded = retention.predictions(results_dir, sample, tool, lengths, circular, filters, options, sample in failed.get(tool, ()))
        if loaded is None:
            continue
        prediction, membership, _ = loaded
        study = studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
        by_sequence = defaultdict(list)
        for i, l in enumerate(loci):
            by_sequence[l["sequence_id"]].append(i)
        for sequence_id, indexes in sorted(by_sequence.items()):
            members = [loci[i] for i in indexes]
            for w in windows:
                items = [("is", is_loci.feature_id(sample, sequence_id, IS, loci[i].get("label", ""), loci[i]["start"], loci[i]["end"]), loci[i]["start"],
                          loci[i]["end"], grouped.get(i, ("", 1))[1]) for i in indexes]
                items += [("control", "CTRL_%s_%d_%d" % (sequence_id, a, w), a, b, "")
                          for a, b in control_windows(sample, sequence_id, lengths[sequence_id], sequence_id in circular, members, w)]
                for kind, fid, a, b, size in items:
                    state = window_state(prediction, membership, sequence_id, a, b, w, full)
                    base = {"study_id": study, "isolate_id": sample, "reference_replicon_id": sequence_id, "tool_id": tool, "analysis_track": track,
                            "feature_id": fid, "window_type": kind, "window_bp": w, "reference_copies_in_group": size}
                    if state is None:
                        rows.append(dict(base, window_start="", window_end="", fragmentation_class="not_evaluable",
                                         evidence="the window is empty or larger than the circular plasmid"))
                        continue
                    num = retention.number
                    rows.append(dict(base, window_start=state["start"], window_end=state["end"], n_records=len(state["records"]), n_blocks=state["blocks"],
                                     covered_fraction=num(state["covered"]), left_flank_fraction=num(state["left"]), right_flank_fraction=num(state["right"]),
                                     fragmentation_class=state["class"], break_in_is="yes" if state["break_in_is"] else "no",
                                     break_in_window="yes" if state["break_in_window"] else "no",
                                     nearest_break_bp="" if state["distance"] is None else state["distance"], bins=";".join(state["bins"]),
                                     has_gap="yes" if state["gap"] else "no",
                                     evidence="a record end inside the window is not by itself caused by the IS; compare the control windows" if state["break_in_window"] else ""))
    return rows


def summarise_fragmentation(rows, studies, minimum):
    cells = defaultdict(list)
    for r in rows:
        cells[(r["tool_id"], r["analysis_track"], r["window_bp"], r["window_type"])].append(r)
    study = lambda sample: studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
    per_plasmid = {}
    for key, members in cells.items():
        shares = defaultdict(lambda: [0, 0])
        for m in members:
            if m["fragmentation_class"] != "not_evaluable":
                cell = shares[(m["isolate_id"], m["reference_replicon_id"])]
                cell[0] += m["fragmentation_class"] == "continuous"
                cell[1] += 1
        per_plasmid[key] = {k: v[0] / v[1] for k, v in shares.items()}
    table = []
    for key, members in sorted(cells.items(), key=lambda kv: (kv[0][0], kv[0][1], int(kv[0][2]), kv[0][3])):
        tool, track, w, kind = key
        counts = {name: sum(m["fragmentation_class"] == name for m in members) for name in FRAGMENT_CLASSES}
        assessed = [m for m in members if m["fragmentation_class"] != "not_evaluable"]
        shares = per_plasmid[key]
        keys = sorted(shares)
        values = [shares[k] for k in keys]
        low, high = interval(values, [study(sample) for sample, _ in keys], bounds=(0.0, 1.0)) if values else (None, None)
        counts_records = sorted(m["n_records"] for m in assessed if m.get("n_records") not in ("", None))
        rate = lambda n, d: retention.number(n / d if d else None)
        out = {"tool_id": tool, "analysis_track": track, "window_bp": w, "window_type": kind, "n_windows": len(members), "n_plasmids": len(keys),
               "n_studies": len({study(s) for s, _ in keys}), "continuous_rate": retention.number(retention.mean(values)), "ci_low": retention.number(low),
               "ci_high": retention.number(high),
               "records_mean": retention.number(retention.mean(counts_records)),
               "records_median": retention.number((counts_records[len(counts_records) // 2] if len(counts_records) % 2 else
                                                   (counts_records[len(counts_records) // 2 - 1] + counts_records[len(counts_records) // 2]) / 2) if counts_records else None),
               "break_in_is_rate": rate(sum(m.get("break_in_is") == "yes" for m in assessed), len(assessed)),
               "break_in_window_rate": rate(sum(m.get("break_in_window") == "yes" for m in assessed), len(assessed)),
               "both_flanks_rate": rate(sum(m["fragmentation_class"] not in ("one_flank_missing", "both_flanks_missing", "unplaced") for m in assessed), len(assessed)),
               "underpowered": "true" if len(keys) < minimum else "false"}
        out.update(counts)
        if kind == "is":
            control = per_plasmid.get((tool, track, w, "control"), {})
            shared = [k for k in keys if k in control]
            if shared:
                diffs = [shares[k] - control[k] for k in shared]
                dlow, dhigh = interval(diffs, [study(sample) for sample, _ in shared], bounds=(-1.0, 1.0))
                out.update(continuous_difference_vs_control=retention.number(retention.mean(diffs)), difference_ci_low=retention.number(dlow),
                           difference_ci_high=retention.number(dhigh))
        table.append(out)
    return table


# ---- resistance genes: recovery, and linkage to the mobile elements beside them ----

import hashlib  # noqa: E402
import is_context  # noqa: E402


def arg_features(sample_dir):
    """[{sequence_id, start, end, gene, strand}] from the curated truth_amr.tsv when present, else the AMR rows of truth_features.tsv."""
    path = Path(sample_dir) / "truth_amr.tsv"
    source = retention.read_feature_rows(str(path)) if path.is_file() else [r for r in retention.read_feature_rows(str(Path(sample_dir) / "truth_features.tsv"))
                                                                         if r.get("feature_type") == "amr"]
    out = {}
    for r in source:
        if r["start"] == r["end"]:
            continue
        key = (r.get("sequence_id"), min(r["start"], r["end"]), max(r["start"], r["end"]), r.get("gene") or r.get("label") or "")
        out[key] = {"sequence_id": key[0], "start": key[1], "end": key[2], "gene": key[3], "strand": (r.get("strand") or "").strip()}
    return sorted(out.values(), key=lambda g: (g["sequence_id"], g["start"], g["gene"]))


def interval_state(prediction, sequence_id, start, end, full):
    """(class, chain or None, record) of one reference interval, as the copy outcome does for an IS copy but with the classes of the brief."""
    chain = retention.best_chain(prediction.retained.get(sequence_id, []), start, end)
    if chain and retention.covered(chain, start, end) >= full:
        return "fully_recovered", chain, chain[2]
    if split_across_records(prediction, sequence_id, start, end, full):
        return "split_across_contigs", chain, chain[2] if chain else ""
    record = prediction.unplaceable(sequence_id, start, end, full)
    if record:
        return "unplaced", None, record
    if chain:
        return "partially_recovered", chain, chain[2]
    return ("missed" if prediction.checked else "not_evaluable"), None, ""


def replicon_assignment(state, record, sequence_id, membership, matches):
    if state == "fully_recovered" or state == "partially_recovered" or state == "split_across_contigs":
        return retention.placement("joined", record, sequence_id, membership, matches)
    if state == "missed":
        return "not_in_prediction"
    return "unplaced" if state == "unplaced" else ""


def tier_of(distance):
    for tier, limit in zip(TIERS, (1000, 5000, 10000)):
        if distance <= limit:
            return tier
    return ""


def orientation(first, second):
    if first in ("+", "-") and second in ("+", "-"):
        return "same" if first == second else "opposite"
    return ""


def link_class(arg_state, mge_state, same_chain, same_record, bins):
    """The linkage class of one pair from the two recovery states and how the records relate (bins: (arg bin, mge bin) or None when there is no bin file)."""
    states = (arg_state, mge_state)
    if "not_evaluable" in states:
        return "not_evaluable"
    if "unplaced" in states:
        return "unplaced"
    if arg_state == "fully_recovered" and mge_state == "fully_recovered":
        if same_chain:
            return "physical_linkage_preserved"
        if same_record:
            return "linkage_disrupted"
        if bins is None:
            return "separate_records"
        return "same_bin_not_linked" if bins[0] and bins[0] == bins[1] else "different_bins"
    if arg_state == "fully_recovered":
        return "arg_recovered_mge_missing"
    if mge_state == "fully_recovered":
        return "mge_recovered_arg_missing"
    return "both_missing"


def structure_state(outcome):
    """The element outcome of is_context.py in the vocabulary of recovery states."""
    return {"preserved": "fully_recovered", "partially_preserved": "partially_recovered", "broken": "partially_recovered", "unplaceable": "unplaced",
            "missing": "missed", "": "not_evaluable"}.get(outcome, "not_evaluable")


def assess_args(results_dir, data_dir, runs, studies, failed, filters, options, params, cache=None):
    """(ARG rows, linkage rows) over [(sample, tool, analysis track)]."""
    arg_rows, link_rows = [], []
    cache = {} if cache is None else cache
    full = options["full_coverage"]
    for sample, tool, track in sorted(runs):
        if sample not in cache:
            cache[sample] = load_isolate(data_dir, sample, params)
        if cache[sample] is None:
            continue
        (truth_table, circular, _, _), loci, grouped, _sims = cache[sample]
        lengths = {name: length for name, (_, length) in truth_table.items()}
        loaded = retention.predictions(results_dir, sample, tool, lengths, circular, filters, options, sample in failed.get(tool, ()))
        if loaded is None:
            continue
        prediction, membership, matches = loaded
        study = studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
        sample_dir = Path(data_dir) / sample
        genes = [g for g in arg_features(sample_dir) if truth_table.get(g["sequence_id"], ("",))[0] == "PLASMID" and 0 <= g["start"] and g["end"] <= lengths[g["sequence_id"]]]
        try:
            elements = [e for e in is_context.read_elements(sample_dir, lengths) if e["element_type"] in ("composite_transposon", "unit_transposon", "resistance_island", "integron")]
            curated = (sample_dir / "truth_mobile_elements.tsv").is_file()
        except ValueError:
            elements, curated = [], False
        states = {}
        for g in genes:
            g["id"] = "ARG_" + hashlib.sha256(("|".join(map(str, (sample, g["sequence_id"], g["start"], g["end"], g["gene"])))).encode("utf-8")).hexdigest()[:12]
            states[g["id"]] = interval_state(prediction, g["sequence_id"], g["start"], g["end"], full)
        mge_states = {}
        for i, l in enumerate(loci):
            mge_states[i] = interval_state(prediction, l["sequence_id"], l["start"], l["end"], full)
        for g in genes:
            state, chain, record = states[g["id"]]
            inside = [e for e in elements if e["sequence_id"] == g["sequence_id"] and e["start"] <= g["start"] and g["end"] <= e["end"]]
            near = [(max(0, max(g["start"], l["start"]) - min(g["end"], l["end"])), i) for i, l in enumerate(loci) if l["sequence_id"] == g["sequence_id"]]
            near = [(d, i) for d, i in near if d <= 10000]
            assignment = replicon_assignment(state, record, g["sequence_id"], membership, matches)
            arg_rows.append({
                "study_id": study, "isolate_id": sample, "reference_replicon_id": g["sequence_id"], "tool_id": tool, "analysis_track": track, "arg_id": g["id"],
                "gene": g["gene"], "start": g["start"], "end": g["end"], "recovery_class": state,
                "reference_coverage": retention.number(retention.covered(chain, g["start"], g["end"])) if chain else "", "reconstructed_record": record,
                "bin_id": (membership or {}).get(record, "") if record else "", "replicon_assignment": assignment,
                "nearest_is_tier": tier_of(min(d for d, _ in near)) if near else "",
                "in_curated_structure": ("yes" if inside else "no") if curated else "not_curated",
                "evidence": "" if prediction.checked else "no all-placements alignment: a record held outside the primary alignment cannot be seen"})
            for d, i in sorted(near):
                l = loci[i]
                mstate, mchain, mrecord = mge_states[i]
                span = (min(g["start"], l["start"]), max(g["end"], l["end"]))
                same_chain = state == mstate == "fully_recovered" and any(
                    retention.covered(c, g["start"], g["end"]) >= full and retention.covered(c, l["start"], l["end"]) >= full and retention.covered(c, *span) >= full
                    for c in prediction.retained.get(g["sequence_id"], []))
                bins = None if membership is None else (membership.get(record, ""), membership.get(mrecord, ""))
                between = sum(1 for j, o in enumerate(loci) if j != i and o["sequence_id"] == g["sequence_id"] and o["start"] >= span[0] and o["end"] <= span[1]) + sum(
                    1 for o in genes if o is not g and o["sequence_id"] == g["sequence_id"] and o["start"] >= span[0] and o["end"] <= span[1])
                klass = link_class(state, mstate, same_chain, bool(record) and record == mrecord, bins)
                massign = replicon_assignment(mstate, mrecord, l["sequence_id"], membership, matches)
                link_rows.append({
                    "study_id": study, "isolate_id": sample, "reference_replicon_id": g["sequence_id"], "tool_id": tool, "analysis_track": track,
                    "arg_id": g["id"], "gene": g["gene"], "mge_id": is_loci.feature_id(sample, l["sequence_id"], IS, l.get("label", ""), l["start"], l["end"]),
                    "mge_type": "insertion_sequence", "mge_name": l.get("label", ""), "proximity_tier": tier_of(d), "distance_bp": d,
                    "orientation": orientation(g["strand"], (l.get("strand") or "").strip()), "features_between": between,
                    "in_curated_structure": ("yes" if inside else "no") if curated else "not_curated", "arg_state": state, "mge_state": mstate, "linkage_class": klass,
                    "arg_replicon_assignment": assignment, "mge_replicon_assignment": massign,
                    "correct_replicon": "" if not massign else "yes" if massign == "own_plasmid_bin" else "no",
                    "evidence": "a shared bin is not physical linkage" if klass == "same_bin_not_linked" else ""})
            for e in inside:
                outcome = is_context.element_outcome(prediction, e, loci)
                mstate = structure_state(outcome)
                same_chain = outcome == "preserved" and state == "fully_recovered"
                klass = link_class(state, mstate, same_chain, outcome in ("partially_preserved", "broken") and state == "fully_recovered", None if membership is None else ("x", "x"))
                if outcome in ("partially_preserved", "broken") and state == "fully_recovered":
                    klass = "linkage_disrupted"
                holder = retention.best_chain(prediction.retained.get(e["sequence_id"], []), e["start"], e["end"])
                massign = replicon_assignment(mstate, holder[2] if holder else "", e["sequence_id"], membership, matches)
                link_rows.append({
                    "study_id": study, "isolate_id": sample, "reference_replicon_id": g["sequence_id"], "tool_id": tool, "analysis_track": track,
                    "arg_id": g["id"], "gene": g["gene"], "mge_id": "%s:%s:%d-%d" % (sample, e["name"], e["start"], e["end"]), "mge_type": e["element_type"],
                    "mge_name": e["name"], "proximity_tier": "in_structure", "distance_bp": 0, "orientation": "", "features_between": "",
                    "in_curated_structure": "yes", "arg_state": state, "mge_state": mstate, "linkage_class": klass, "arg_replicon_assignment": assignment,
                    "mge_replicon_assignment": massign, "correct_replicon": "" if not massign else "yes" if massign == "own_plasmid_bin" else "no",
                    "evidence": "curated structure outcome: %s" % (outcome or "not assessed")})
    return arg_rows, link_rows


def rate_row(tool, track, measure, group, items, studies, minimum):
    """items: [(sample, plasmid, success)]; the rate is the mean of per-plasmid shares with an isolate-clustered interval."""
    if not items:
        return None
    per = defaultdict(lambda: [0, 0])
    for sample, plasmid, ok in items:
        cell = per[(sample, plasmid)]
        cell[0] += bool(ok)
        cell[1] += 1
    keys = sorted(per)
    study = lambda sample: studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
    values = [per[k][0] / per[k][1] for k in keys]
    low, high = interval(values, [study(sample) for sample, _ in keys], bounds=(0.0, 1.0))
    return {"tool_id": tool, "analysis_track": track, "measure": measure, "group": group, "numerator": sum(bool(i[2]) for i in items), "denominator": len(items),
            "n_plasmids": len(keys), "n_studies": len({study(s) for s, _ in keys}), "rate": retention.number(retention.mean(values)), "ci_low": retention.number(low),
            "ci_high": retention.number(high), "underpowered": "true" if len(keys) < minimum else "false"}


def summarise_args(arg_rows, link_rows, studies, minimum):
    table = []
    for tool, track in sorted({(r["tool_id"], r["analysis_track"]) for r in arg_rows}):
        mine = [r for r in arg_rows if r["tool_id"] == tool and r["analysis_track"] == track and r["recovery_class"] != "not_evaluable"]
        mine_links = [r for r in link_rows if r["tool_id"] == tool and r["analysis_track"] == track and r["linkage_class"] != "not_evaluable"]
        item = lambda rows, test: [(r["isolate_id"], r["reference_replicon_id"], test(r)) for r in rows]
        wanted = [("arg_recovery", "all", item(mine, lambda r: r["recovery_class"] == "fully_recovered")),
                  ("arg_partial_or_split", "all", item(mine, lambda r: r["recovery_class"] in ("partially_recovered", "split_across_contigs"))),
                  ("arg_missed", "all", item(mine, lambda r: r["recovery_class"] == "missed"))]
        for tier in TIERS + ("in_structure", "all"):
            if tier == "all":
                sub = mine_links
            elif tier == "in_structure":
                sub = [r for r in mine_links if r["proximity_tier"] == "in_structure"]
            else:
                limit = (1000, 5000, 10000)[TIERS.index(tier)]
                sub = [r for r in mine_links if r["mge_type"] == "insertion_sequence" and int(r["distance_bp"]) <= limit]     # cumulative: within 5 kb includes within 1 kb
            wanted += [("linkage_preserved", tier, item(sub, lambda r: r["linkage_class"] == "physical_linkage_preserved")),
                       ("linkage_disrupted", tier, item(sub, lambda r: r["linkage_class"] in ("linkage_disrupted", "same_bin_not_linked", "different_bins", "separate_records"))),
                       ("arg_recovered_mge_missing", tier, item(sub, lambda r: r["linkage_class"] == "arg_recovered_mge_missing")),
                       ("mge_recovered_arg_missing", tier, item(sub, lambda r: r["linkage_class"] == "mge_recovered_arg_missing")),
                       ("same_bin_not_linked", tier, item(sub, lambda r: r["linkage_class"] == "same_bin_not_linked"))]
        placed = [r for r in mine_links if r["correct_replicon"]]
        wanted.append(("correct_replicon_of_arg_associated_mge", "all", item(placed, lambda r: r["correct_replicon"] == "yes")))
        for measure, group, items in wanted:
            row = rate_row(tool, track, measure, group, items, studies, minimum)
            if row:
                table.append(row)
    return table


# ---- repeat complexity of each reference plasmid, ambiguity of repeated groups, and performance against both ----

from resampling import paired_permutation_pvalue, t_cdf, t_quantile  # noqa: E402
from aggregate_results import holm_adjust  # noqa: E402
import stratify_recovery  # noqa: E402

IDENTICAL = 0.99          # two copies at least this alike (with the grouping coverage) are called identical


def stratum_of(count, low_max):
    return "none" if count == 0 else "low" if count <= low_max else "high"


def band(value, edges, labels):
    for edge, label in zip(edges, labels):
        if value < edge:
            return label
    return labels[-1]


def complexity_profiles(data_dir, samples, studies, params, config, cache):
    """(profile rows, sensitivity rows): the reference side only, so tool-independent. Isolates with no annotated IS at all are not here (they cannot be told from isolates never annotated)."""
    rows, sens = [], defaultdict(lambda: [set(), 0, 0, 0])
    identity, coverage = params["identity"], params["coverage"]
    low_max = int(config["stratum_low_max"])
    near_bp = int(config["arg_tier_bp_1"])
    for sample in sorted(samples):
        if sample not in cache:
            cache[sample] = load_isolate(data_dir, sample, params)
        if cache[sample] is None:
            continue
        (truth_table, circular, all_loci, _), loci, grouped, sims = cache[sample]
        study = studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
        sample_dir = Path(data_dir) / sample
        lengths = {name: length for name, (_, length) in truth_table.items()}
        genes = [g for g in arg_features(sample_dir) if truth_table.get(g["sequence_id"], ("",))[0] == "PLASMID"]
        try:
            elements = is_context.read_elements(sample_dir, lengths)
            curated = (sample_dir / "truth_mobile_elements.tsv").is_file()
        except ValueError:
            elements, curated = [], False
        reference = read_reference(sample_dir)
        chromosome = [l for l in all_loci if truth_table.get(l["sequence_id"], ("",))[0] != "PLASMID" and l["end"] > l["start"]]
        chromosome_text = [locus_sequence(reference, l, circular).upper() for l in chromosome] if reference else []
        for threshold in (0.90, 0.95, 0.99):
            parent = list(range(len(loci)))

            def find(i, parent=parent):
                while parent[i] != i:
                    parent[i] = parent[parent[i]]
                    i = parent[i]
                return i
            for (a, b), (ident, cover) in sims.items():
                if ident >= threshold and cover >= coverage:
                    parent[find(a)] = find(b)
            sizes = defaultdict(list)
            for i in range(len(loci)):
                sizes[find(i)].append(i)
            cell = sens[(threshold, coverage)]
            for members in sizes.values():
                if len(members) > 1:
                    cell[0].add((sample, loci[members[0]]["sequence_id"]))
                    cell[1] += 1
                    cell[2] += len(members)
            cell[3] += len({i for (a, b), (ident, cover) in sims.items() if ident >= IDENTICAL and cover >= coverage for i in (a, b)})
        for sequence_id, (molecule, length) in sorted(truth_table.items()):
            if molecule != "PLASMID":
                continue
            indexes = [i for i, l in enumerate(loci) if l["sequence_id"] == sequence_id]
            mine = [loci[i] for i in indexes]
            families = [retention.family_of(l) for l in mine if retention.family_of(l) != "not_recorded"]
            burden = union_length([(l["start"], l["end"]) for l in mine], 0, length)
            sizes = defaultdict(int)
            for i in indexes:
                sizes[grouped.get(i, ("S%d" % i,))[0]] += 1
            identical = {i for (a, b), (ident, cover) in sims.items() if a in indexes and ident >= IDENTICAL and cover >= coverage for i in (a, b)}
            shared = 0
            if chromosome_text and len(indexes) * len(chromosome_text) <= 4000:
                for i in indexes:
                    text = locus_sequence(reference, loci[i], circular).upper()
                    if any((lambda r: r[0] >= identity and r[1] >= coverage)(pair_similarity(text, other)) for other in chromosome_text):
                        shared += 1
            mine_genes = [g for g in genes if g["sequence_id"] == sequence_id]
            near = sum(1 for l in mine if any(max(0, max(g["start"], l["start"]) - min(g["end"], l["end"])) <= near_bp for g in mine_genes))
            composites = sum(1 for e in elements if e["sequence_id"] == sequence_id and e["element_type"] == "composite_transposon")
            rows.append({"study_id": study, "isolate_id": sample, "reference_replicon_id": sequence_id, "length": length, "is_copy_count": len(mine),
                         "is_family_count": len(set(families)), "is_density_per_100kb": retention.number(len(mine) * 100000.0 / length if length else None),
                         "repeat_burden_bp": burden, "repeat_burden_fraction": retention.number(burden / length if length else None),
                         "repeated_family_count": sum(1 for f in set(families) if families.count(f) > 1),
                         "repeated_group_count": sum(1 for v in sizes.values() if v > 1), "grouped_copy_count": sum(v for v in sizes.values() if v > 1),
                         "identical_copy_count": len(identical), "arg_count": len(mine_genes), "arg_associated_is_count": near,
                         "composite_transposon_count": composites if curated else "not_curated", "shared_with_chromosome_count": shared if chromosome_text else "not_assessed",
                         "is_stratum": stratum_of(len(mine), low_max)})
    table = [{"group_identity": t, "group_coverage": c, "n_plasmids_with_repeated_groups": len(cell[0]), "n_repeated_groups": cell[1], "n_grouped_copies": cell[2],
              "n_identical_copies": cell[3]} for (t, c), cell in sorted(sens.items())]
    return rows, table


def resolution_rows(copy_rows):
    """One row per tool and reference copy group of two or more copies: how far its copies are resolved. Built from the copy table; no new alignment."""
    groups = defaultdict(list)
    for r in copy_rows:
        if int(r["reference_copies_in_group"]) > 1:
            groups[(r["study_id"], r["isolate_id"], r["reference_replicon_id"], r["tool_id"], r["analysis_track"], r["group_id"])].append(r)
    out = []
    for key, members in sorted(groups.items()):
        classes = [m["recovery_class"] for m in members]
        count = lambda name: classes.count(name)
        n = len(members)
        anchored = count("fully_recovered")
        ambiguous, collapsed, missed = count("ambiguous_copy_assignment"), count("potentially_collapsed"), count("missed")
        partial = count("partially_recovered") + count("split_across_contigs") + count("unplaced")
        wrong = any(m["recovery_class"] == "fully_recovered" and m["replicon_assignment"] in ("other_plasmid_bin", "unmatched_bin", "no_bin") for m in members)
        if count("not_evaluable") == n:
            klass, why = "not_evaluable", "no all-placements alignment"
        elif anchored == n and wrong:
            klass, why = "replicon_ambiguous", "every copy is recovered, but a record is in another plasmid's bin or none"
        elif anchored == n:
            klass, why = "uniquely_resolved", "every copy is held by a record with unique flank"
        elif anchored:
            klass, why = "partially_resolved", "some copies are anchored; the rest are ambiguous, collapsed, partial or missed"
        elif ambiguous or collapsed:
            klass, why = "repeat_ambiguous", "no copy is anchored by unique flank; the output cannot say which copy is which" + ("; fewer regions than copies" if collapsed else "")
        elif partial:
            klass, why = "partially_resolved", "only parts of the copies are recovered"
        else:
            klass, why = "insufficient_evidence", "no reconstructed evidence of the copies at all"
        first = members[0]
        out.append({"study_id": key[0], "isolate_id": key[1], "reference_replicon_id": key[2], "tool_id": key[3], "analysis_track": key[4], "group_id": key[5],
                    "reference_copies": n, "identity_min": "", "identity_max": "", "group_families": "",
                    "reconstructed_regions": first["reconstructed_regions_in_group"], "n_anchored": anchored, "n_ambiguous": ambiguous, "n_collapsed": collapsed,
                    "n_missed": missed, "n_partial": partial, "resolution_class": klass, "evidence": why})
    return out


def fill_group_identity(rows, groups_table):
    info = {(g["isolate_id"], g["reference_replicon_id"], g["group_id"]): g for g in groups_table}
    for r in rows:
        g = info.get((r["isolate_id"], r["reference_replicon_id"], r["group_id"]))
        if g:
            r["identity_min"], r["identity_max"], r["group_families"] = g["identity_min"], g["identity_max"], g["group_families"]
    return rows


def summarise_resolution(rows, studies, minimum):
    table = []
    for tool, track in sorted({(r["tool_id"], r["analysis_track"]) for r in rows}):
        mine = [r for r in rows if r["tool_id"] == tool and r["analysis_track"] == track]
        counts = {c: sum(r["resolution_class"] == c for r in mine) for c in AMBIGUITY_CLASSES}
        assessed = len(mine) - counts["not_evaluable"]
        unresolved = assessed - counts["uniquely_resolved"]
        rate = lambda n, d: retention.number(n / d if d else None)
        plasmids = {(r["isolate_id"], r["reference_replicon_id"]) for r in mine}
        out = {"tool_id": tool, "analysis_track": track, "n_groups": len(mine), "n_plasmids": len(plasmids),
               "uniquely_resolved_rate": rate(counts["uniquely_resolved"], assessed), "repeat_ambiguous_rate": rate(counts["repeat_ambiguous"], assessed),
               "ambiguous_among_unresolved": rate(counts["repeat_ambiguous"], unresolved), "underpowered": "true" if len(plasmids) < minimum else "false"}
        out.update(counts)
        table.append(out)
    return table


def read_per_plasmid(results_dir, runs):
    """{(sample, tool, track): {sequence_id: (completeness, recovered, replicon_correct or None)}} from the existing per-plasmid scores."""
    out = {}
    for sample, tool, track in sorted(runs):
        path = Path(results_dir) / sample / ("%s.per_plasmid.tsv" % tool)
        if not path.is_file():
            continue
        verdicts = stratify_recovery.read_cprr_verdicts(str(Path(results_dir) / sample / ("%s.cprr.tsv" % tool)))
        table = {}
        for r in census.read_tsv(path):
            try:
                table[r["sequence_id"]] = (float(r["completeness"]), int(r["recovered"]), None if verdicts is None else (r["sequence_id"] in verdicts and verdicts[r["sequence_id"]][0]))
            except (KeyError, ValueError):
                continue
        out[(sample, tool, track)] = table
    return out


def plasmid_outcomes(profile, per_plasmid, copy_rows, fragments, arg_rows, link_rows, window):
    """{(sample, plasmid, tool, track): {outcome: value}}: the existing primary measures and the new ones, one value per plasmid."""
    outcomes = defaultdict(dict)
    for (sample, tool, track), table in per_plasmid.items():
        for plasmid, (completeness, recovered, correct) in table.items():
            cell = outcomes[(sample, plasmid, tool, track)]
            cell["completeness"], cell["recovered"] = completeness, float(recovered)
            if correct is not None:
                cell["replicon_correct"] = float(correct)
    def share(rows, key, test, name):
        per = defaultdict(lambda: [0, 0])
        for r in rows:
            k = (r["isolate_id"], r["reference_replicon_id"], r["tool_id"], r["analysis_track"])
            per[k][0] += bool(test(r))
            per[k][1] += 1
        for k, (n, d) in per.items():
            outcomes[k][name] = n / d
    share([r for r in copy_rows if r["recovery_class"] != "not_evaluable" and r["confidence"] != "uncertain"], None, lambda r: r["recovery_class"] == "fully_recovered", "is_copy_recovery")
    share([r for r in copy_rows if r["recovery_class"] != "not_evaluable" and int(r["reference_copies_in_group"]) > 1], None, lambda r: r["recovery_class"] == "potentially_collapsed", "repeat_collapse")
    share([r for r in fragments if r["window_type"] == "is" and str(r["window_bp"]) == str(window) and r["fragmentation_class"] != "not_evaluable"], None, lambda r: r["fragmentation_class"] == "continuous", "window_continuity")
    share([r for r in arg_rows if r["recovery_class"] != "not_evaluable"], None, lambda r: r["recovery_class"] == "fully_recovered", "arg_recovery")
    share([r for r in link_rows if r["mge_type"] == "insertion_sequence" and r["linkage_class"] != "not_evaluable" and int(r["distance_bp"]) <= 1000], None,
          lambda r: r["linkage_class"] == "physical_linkage_preserved", "arg_is_linkage_1kb")
    return outcomes


def strata_for(row, low_max):
    blank = str(row["is_density_per_100kb"]).strip() == ""     # a plasmid with no length has no density: its own stratum, never "<10"
    density = 0.0 if blank else float(row["is_density_per_100kb"])
    return {"all": "all", "is_burden": row["is_stratum"], "is_density_per_100kb": "not_available" if blank else band(density, (10.0, 20.0), ("<10", "10-20", ">=20")),
            "repeated_families": band(int(row["repeated_family_count"]), (1, 2), ("0", "1", "2+")),
            "identical_copies": band(int(row["identical_copy_count"]), (1, 4), ("0", "1-3", "4+")),
            "arg_associated_is": "yes" if int(row["arg_associated_is_count"]) else "no",
            "composite_transposon": row["composite_transposon_count"] if row["composite_transposon_count"] == "not_curated" else ("yes" if int(row["composite_transposon_count"]) else "no"),
            "shared_with_chromosome": row["shared_with_chromosome_count"] if row["shared_with_chromosome_count"] == "not_assessed" else ("yes" if int(row["shared_with_chromosome_count"]) else "no")}


def performance_rows(profile, outcomes, studies, config):
    low_max, minimum = int(config["stratum_low_max"]), int(config["min_plasmids"])
    by_plasmid = {(r["isolate_id"], r["reference_replicon_id"]): r for r in profile}
    cells = defaultdict(list)
    for (sample, plasmid, tool, track), values in outcomes.items():
        row = by_plasmid.get((sample, plasmid))
        if row is None:
            continue
        for stratifier, stratum in strata_for(row, low_max).items():
            for outcome, value in values.items():
                cells[(tool, track, stratifier, stratum, outcome)].append((sample, plasmid, value))
    study = lambda sample: studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
    table = []
    for key, items in sorted(cells.items()):
        tool, track, stratifier, stratum, outcome = key
        values = [v for _, _, v in items]
        low, high = interval(values, [study(sample) for sample, _, _ in items], bounds=(0.0, 1.0))
        samples = {sample for sample, _, _ in items}
        table.append({"tool_id": tool, "analysis_track": track, "stratifier": stratifier, "stratum": stratum, "outcome": outcome, "n_plasmids": len(items),
                      "n_isolates": len(samples), "n_studies": len({study(x) for x in samples}), "value": retention.number(retention.mean(values)),
                      "ci_low": retention.number(low), "ci_high": retention.number(high), "underpowered": "true" if len(items) < minimum else "false"})
    return table


def _solve2(a, b, c, d, e, f):
    det = a * d - b * c
    if abs(det) < 1e-12:
        return None
    return ((d * e - b * f) / det, (-c * e + a * f) / det)


def fit_model(xs, ys, clusters, logistic):
    """Intercept + one predictor. Returns (b0, b1, se1, converged) with cluster-robust standard errors (isolates are the clusters); None if it cannot be fitted."""
    n = len(xs)
    if n < 3 or len(set(xs)) < 2:
        return None
    b0, b1, converged = 0.0, 0.0, not logistic
    for _ in range(50 if logistic else 1):
        eta = [b0 + b1 * x for x in xs]
        mu = [1 / (1 + pow(2.718281828459045, -max(-30, min(30, e)))) for e in eta] if logistic else eta
        w = [m * (1 - m) for m in mu] if logistic else [1.0] * n
        z = [e + (y - m) / max(wi, 1e-9) for e, y, m, wi in zip(eta, ys, mu, w)] if logistic else ys
        sw, swx, swxx = sum(w), sum(wi * x for wi, x in zip(w, xs)), sum(wi * x * x for wi, x in zip(w, xs))
        swz, swxz = sum(wi * zi for wi, zi in zip(w, z)), sum(wi * x * zi for wi, x, zi in zip(w, xs, z))
        solved = _solve2(sw, swx, swx, swxx, swz, swxz)
        if solved is None:
            return None
        new0, new1 = solved
        if logistic and abs(new0 - b0) + abs(new1 - b1) < 1e-8:
            b0, b1, converged = new0, new1, True
            break
        b0, b1 = new0, new1
        if logistic and (abs(b0) > 25 or abs(b1) > 25):
            return b0, b1, float("nan"), False
    eta = [b0 + b1 * x for x in xs]
    mu = [1 / (1 + pow(2.718281828459045, -max(-30, min(30, e)))) for e in eta] if logistic else eta
    w = [m * (1 - m) for m in mu] if logistic else [1.0] * n
    sw, swx, swxx = sum(w), sum(wi * x for wi, x in zip(w, xs)), sum(wi * x * x for wi, x in zip(w, xs))
    det = sw * swxx - swx * swx
    if abs(det) < 1e-12:
        return b0, b1, float("nan"), converged
    bread = ((swxx / det, -swx / det), (-swx / det, sw / det))
    meat = [[0.0, 0.0], [0.0, 0.0]]
    scores = defaultdict(lambda: [0.0, 0.0])
    for x, y, m, c in zip(xs, ys, mu, clusters):
        scores[c][0] += (y - m)
        scores[c][1] += (y - m) * x
    for u0, u1 in scores.values():
        meat[0][0] += u0 * u0
        meat[0][1] += u0 * u1
        meat[1][0] += u1 * u0
        meat[1][1] += u1 * u1
    g = len(scores)
    if g < 2:
        return b0, b1, float("nan"), converged
    correction = g / (g - 1)
    v11 = sum(bread[1][i] * meat[i][j] * bread[j][1] for i in range(2) for j in range(2)) * correction
    return b0, b1, (v11 ** 0.5 if v11 > 0 else float("nan")), converged


def model_rows(profile, outcomes, minimum):
    by_plasmid = {(r["isolate_id"], r["reference_replicon_id"]): r for r in profile}
    table = []
    predictors = ("is_density_per_100kb", "identical_copy_count", "repeated_family_count")
    binary = ("recovered", "replicon_correct")
    cells = defaultdict(list)
    for (sample, plasmid, tool, track), values in outcomes.items():
        row = by_plasmid.get((sample, plasmid))
        if row is None:
            continue
        for outcome, value in values.items():
            cells[(tool, track, outcome)].append((sample, row, value))
    for (tool, track, outcome), items in sorted(cells.items()):
        for predictor in predictors:
            # A blank predictor means "not available", never zero: those plasmids are left out of this model.
            usable = [(s, r, v) for s, r, v in items if str(r.get(predictor, "")).strip() != ""]
            xs = [float(r[predictor]) for _, r, _ in usable]
            ys = [v for _, _, v in usable]
            clusters = [sample for sample, _, _ in usable]
            items = usable
            logistic = outcome in binary
            fit = fit_model(xs, ys, clusters, logistic)
            base = {"tool_id": tool, "analysis_track": track, "outcome": outcome, "predictor": predictor, "model": "logistic" if logistic else "linear",
                    "n_plasmids": len(items), "n_isolates": len(set(clusters))}
            if fit is None:
                table.append(dict(base, converged="no", exploratory="true", note="not fitted: too few plasmids or the predictor does not vary"))
                continue
            b0, b1, se, converged = fit
            events = sum(1 for y in ys if y >= 0.5) if logistic else None
            exploratory = len(set(clusters)) < 10 or (logistic and min(events, len(ys) - events) < 10) or not converged
            g = len(set(clusters))
            ok = se == se and se > 0
            p = 2 * (1 - t_cdf(abs(b1 / se), max(1, g - 1))) if ok else None
            # Same t distribution as the p-value, so the interval and the p-value agree with few isolates.
            crit = t_quantile(0.975, max(1, g - 1)) if ok else None
            low = b1 - crit * se if ok else None
            high = b1 + crit * se if ok else None
            odds = lambda v: None if v is None else pow(2.718281828459045, v)
            table.append(dict(base, estimate=retention.number(b1), odds_ratio=retention.number(odds(b1)) if logistic else "",
                              ci_low=retention.number(odds(low) if logistic else low), ci_high=retention.number(odds(high) if logistic else high),
                              se=retention.number(se if ok else None), p_value=retention.number(p), converged="yes" if converged else "no",
                              exploratory="true" if exploratory else "false",
                              note="an association with the reference's repeat burden, not a cause; odds ratio per unit of the predictor" if logistic else
                                   "an association with the reference's repeat burden, not a cause; change in the outcome per unit of the predictor"))
    return table


def pair_rows(profile, outcomes, studies, config):
    low_max, minimum = int(config["stratum_low_max"]), int(config["min_plasmids"])
    by_plasmid = {(r["isolate_id"], r["reference_replicon_id"]): r for r in profile}
    values = defaultdict(dict)
    for (sample, plasmid, tool, track), cell in outcomes.items():
        row = by_plasmid.get((sample, plasmid))
        if row is None:
            continue
        for stratifier in ("all", "is_burden"):
            stratum = strata_for(row, low_max)[stratifier]
            for outcome in ("recovered", "is_copy_recovery"):
                if outcome in cell:
                    values[(track, stratifier, stratum, outcome)].setdefault(tool, {})[(sample, plasmid)] = cell[outcome]
    study = lambda sample: studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
    table = []
    for key, tools in sorted(values.items()):
        track, stratifier, stratum, outcome = key
        names = sorted(tools)
        family = []
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                common = sorted(set(tools[a]) & set(tools[b]))
                if not common:
                    continue
                diffs = [tools[a][k] - tools[b][k] for k in common]
                groups = [study(sample) for sample, _ in common]
                family.append({"analysis_track": track, "stratifier": stratifier, "stratum": stratum, "outcome": outcome, "tool_a": a, "tool_b": b,
                               "paired_plasmids": len(common), "paired_studies": len(set(groups)), "mean_difference": retention.number(retention.mean(diffs)),
                               "p": paired_permutation_pvalue(diffs, groups=groups), "underpowered": "true" if len(common) < minimum else "false"})
        adjusted = holm_adjust([r["p"] for r in family])
        for r, v in zip(family, adjusted):
            r["p_value"], r["p_value_holm"] = retention.number(r.pop("p")), retention.number(v)
        table.extend(family)
    return table


def summarise(rows, studies, minimum):
    """One row per tool and scope (all, repeated groups only): rates over the copies that could be assessed, with isolate-clustered intervals."""
    table = []
    cells = defaultdict(list)
    for r in rows:
        if r["confidence"] == "uncertain":
            continue                     # an uncertain reference call is never part of a headline figure
        cells[(r["tool_id"], r["analysis_track"], "all")].append(r)
        if r["reference_copies_in_group"] > 1:
            cells[(r["tool_id"], r["analysis_track"], "repeated_groups")].append(r)
    study = lambda sample: studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
    for (tool, track, scope), members in sorted(cells.items()):
        counts = {name: sum(m["recovery_class"] == name for m in members) for name in CLASSES}
        assessed = len(members) - counts["not_evaluable"]
        per = defaultdict(lambda: [0, 0])
        for m in members:
            if m["recovery_class"] != "not_evaluable":
                cell = per[(m["isolate_id"], m["reference_replicon_id"])]
                cell[0] += m["recovery_class"] == "fully_recovered"
                cell[1] += 1
        keys = sorted(per)
        values = [per[k][0] / per[k][1] for k in keys]
        low, high = interval(values, [study(s) for s, _ in keys], bounds=(0.0, 1.0)) if values else (None, None)
        groups = {(m["isolate_id"], m["reference_replicon_id"], m["group_id"]): m for m in members if m["reference_copies_in_group"] > 1}
        differences = []
        for key, m in groups.items():
            if m["reconstructed_regions_in_group"] != "":
                differences.append(int(m["reconstructed_regions_in_group"]) - int(m["reference_copies_in_group"]))
        families = defaultdict(lambda: [False, False])
        for m in members:
            if m["recovery_class"] != "not_evaluable":
                f = families[(m["isolate_id"], m["family"])]
                f[0] = True
                f[1] = f[1] or m["recovery_class"] == "fully_recovered"
        repeated = [m for m in members if m["reference_copies_in_group"] > 1 and m["recovery_class"] != "not_evaluable"]
        rate = lambda n, d: retention.number(n / d if d else None)
        out = {"tool_id": tool, "analysis_track": track, "scope": scope, "n_copies": len(members), "n_plasmids": len(keys),
               "n_studies": len({study(s) for s, _ in keys}), "n_repeated_copies": sum(m["reference_copies_in_group"] > 1 for m in members),
               "n_repeated_groups": len(groups), "copy_recovery_rate": rate(counts["fully_recovered"], assessed), "ci_low": retention.number(low),
               "ci_high": retention.number(high), "collapse_rate": rate(sum(m["recovery_class"] == "potentially_collapsed" for m in repeated), len(repeated)),
               "missing_rate": rate(counts["missed"], assessed), "partial_rate": rate(counts["partially_recovered"] + counts["split_across_contigs"], assessed),
               "copy_number_difference_mean": retention.number(sum(differences) / len(differences) if differences else None),
               "family_recovery_rate": rate(sum(v[1] for v in families.values()), len(families)),
               "full_length_rate": rate(counts["fully_recovered"], assessed), "underpowered": "true" if len(keys) < minimum else "false"}
        out.update(counts)
        table.append(out)
    return table


def run(results_dir, data_dir, sheet, scores, tool_status, out_prefix, stage="all"):
    studies = census.read_cohort([sheet]) if sheet and Path(sheet).is_file() else {}
    scored = census.read_tsv(scores) if scores and Path(scores).is_file() else []
    runs = {(r["sample"], r["tool"], r.get("analysis_track") or "short_read") for r in scored if r.get("sample") and r.get("tool")}
    failed = read_failed_samples(tool_status) if tool_status else {}
    tracks = {tool: track for _, tool, track in runs}
    scored_pairs = {(s, t) for s, t, _ in runs}
    samples = {s for s, _, _ in runs}
    runs |= {(sample, tool, tracks.get(tool, "short_read")) for tool, names in failed.items() for sample in names
             if sample in samples and (sample, tool) not in scored_pairs}
    config = settings()
    params = {"identity": float(config["group_identity"]), "coverage": float(config["group_coverage"])}
    groups, cache = [], {}
    filters, options = retention.alignment_filters(), retention.settings()
    want = lambda name: stage in (name, "all")
    need = lambda name: want(name) or want("complexity")
    rows = assess(results_dir, data_dir, runs, studies, failed, filters, options, params, groups, cache) if need("copies") else []
    windows = [int(config[k]) for k in ("window_bp_1", "window_bp_2", "window_bp_3")]
    fragments = assess_fragmentation(results_dir, data_dir, runs, studies, failed, filters, options, params, windows, cache) if need("fragmentation") else []
    arg_rows, link_rows = assess_args(results_dir, data_dir, runs, studies, failed, filters, options, params, cache) if need("arg") else ([], [])
    minimum = int(config["min_plasmids"])
    profile, sensitivity, ambiguity, performance, models, pairs = [], [], [], [], [], []
    if want("complexity"):
        profile, sensitivity = complexity_profiles(data_dir, samples, studies, params, config, cache)
        ambiguity = fill_group_identity(resolution_rows(rows), groups)
        outcomes = plasmid_outcomes(profile, read_per_plasmid(results_dir, runs), rows, fragments, arg_rows, link_rows, windows[0])
        performance, models, pairs = performance_rows(profile, outcomes, studies, config), model_rows(profile, outcomes, minimum), pair_rows(profile, outcomes, studies, config)
    paths = {name: Path("%s.%s.tsv" % (out_prefix, name)) for name in SUFFIXES}
    group_of = lambda name: "copies" if name in COPY_TABLES else "arg" if name in ARG_TABLES else "complexity" if name in COMPLEXITY_TABLES else "fragmentation"
    produced = {"copies": rows, "fragmentation": fragments, "arg": arg_rows, "complexity": profile}
    for name, path in paths.items():
        if path.is_file() and want(group_of(name)) and not produced[group_of(name)]:
            path.unlink()
    if not (rows or fragments or arg_rows or profile):
        return 0
    written = 0
    if rows and want("copies"):
        census.write_tsv(paths["reference_repeat_groups"], GROUP_FIELDS, groups)
        census.write_tsv(paths["is_copy_recovery"], COPY_FIELDS, rows)
        census.write_tsv(paths["is_copy_recovery_summary"], SUMMARY_FIELDS, summarise(rows, studies, minimum))
        written += len(rows)
    if fragments and want("fragmentation"):
        census.write_tsv(paths["is_region_fragmentation"], FRAGMENT_FIELDS, fragments)
        census.write_tsv(paths["is_region_fragmentation_summary"], FRAGMENT_SUMMARY_FIELDS, summarise_fragmentation(fragments, studies, minimum))
        written += len(fragments)
    if arg_rows and want("arg"):
        census.write_tsv(paths["arg_recovery"], ARG_FIELDS, arg_rows)
        census.write_tsv(paths["arg_mge_linkage"], LINK_FIELDS, link_rows)
        census.write_tsv(paths["arg_mge_summary"], ARG_SUMMARY_FIELDS, summarise_args(arg_rows, link_rows, studies, minimum))
        written += len(arg_rows)
    if profile and want("complexity"):
        census.write_tsv(paths["repeat_complexity"], COMPLEXITY_FIELDS, profile)
        census.write_tsv(paths["repeat_complexity_sensitivity"], SENSITIVITY_FIELDS, sensitivity)
        census.write_tsv(paths["repeat_resolution_ambiguity"], AMBIGUITY_FIELDS, ambiguity)
        census.write_tsv(paths["repeat_resolution_ambiguity_summary"], AMBIGUITY_SUMMARY_FIELDS, summarise_resolution(ambiguity, studies, minimum))
        census.write_tsv(paths["repeat_complexity_performance"], PERFORMANCE_FIELDS, performance)
        census.write_tsv(paths["repeat_complexity_models"], MODEL_FIELDS, models)
        census.write_tsv(paths["repeat_complexity_pairs"], PAIR_FIELDS, pairs)
        written += len(profile)
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=("copies", "fragmentation", "arg", "complexity", "all"), help="copies: IS copy recovery, collapse and ambiguity; fragmentation: IS windows; arg: resistance gene recovery and linkage; complexity: repeat burden, ambiguity and performance against it; all runs every stage written so far")
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--samples", default="", help="the run's sample sheet (the study of each isolate)")
    parser.add_argument("--scores", required=True, help="scores.tsv: which tools ran on which isolates")
    parser.add_argument("--tool-status", default="", help="tool_status.tsv: a failed run recovered nothing")
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    count = run(args.results_dir, args.data_dir, args.samples, args.scores, args.tool_status, args.out_prefix, args.stage)
    print("Repeat-aware %s: %d assessment(s)%s" % (args.stage, count, "" if count else "; no table written (no annotated IS copy)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
