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
SUFFIXES = ("reference_repeat_groups", "is_copy_recovery", "is_copy_recovery_summary")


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


def copy_groups(loci, reference, circular_ids, identity, coverage):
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

    sims = {}
    texts = {i: locus_sequence(reference, loci[i], circular_ids).upper() for i in range(len(loci))}
    for members in by_sequence.values():
        for a_pos, a in enumerate(members):
            for b in members[a_pos + 1:]:
                ident, cover = pair_similarity(texts[a], texts[b])
                sims[(a, b)] = ident
                if ident >= identity and cover >= coverage:
                    parent[find(a)] = find(b)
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


def assess(results_dir, data_dir, runs, studies, failed, filters, options, params, groups_out=None):
    """(copy rows) over [(sample, tool, analysis track)]; groups_out receives the reference group rows once per isolate."""
    rows, cache, seen_groups = [], {}, set()
    full = options["full_coverage"]
    for sample, tool, track in sorted(runs):
        if sample not in cache:
            truth = retention.isolate_truth(Path(data_dir) / sample)
            if truth is None:
                cache[sample] = None
            else:
                reference = read_reference(Path(data_dir) / sample)
                loci = [l for l in truth[2] if l["sequence_id"] in truth[0] and truth[0][l["sequence_id"]][0] == "PLASMID"
                        and l["end"] > l["start"] and l["end"] <= truth[0][l["sequence_id"]][1]]
                loci.sort(key=lambda f: (f["sequence_id"], f["start"]))
                grouped = copy_groups(loci, reference, truth[1], params["identity"], params["coverage"]) if reference else {}
                cache[sample] = (truth, loci, grouped)
        if cache[sample] is None:
            continue
        (truth_table, circular, all_loci, _), loci, grouped = cache[sample]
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
                                   "group_families": ";".join(sorted({retention.family_of(m) for m in members})), "identity_min": retention.number(lo),
                                   "identity_max": retention.number(hi), "genome_group_size": size + (len(chromosomal) if chromosomal and size > 1 else 0)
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


def run(results_dir, data_dir, sheet, scores, tool_status, out_prefix):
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
    groups = []
    rows = assess(results_dir, data_dir, runs, studies, failed, retention.alignment_filters(), retention.settings(), params, groups)
    paths = {name: Path("%s.%s.tsv" % (out_prefix, name)) for name in SUFFIXES}
    if not rows:
        for path in paths.values():
            if path.is_file():
                path.unlink()
        return 0
    census.write_tsv(paths["reference_repeat_groups"], GROUP_FIELDS, groups)
    census.write_tsv(paths["is_copy_recovery"], COPY_FIELDS, rows)
    census.write_tsv(paths["is_copy_recovery_summary"], SUMMARY_FIELDS, summarise(rows, studies, int(config["min_plasmids"])))
    return len(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=("copies", "all"), help="copies: IS copy recovery, collapse and ambiguity (all runs every stage written so far)")
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--samples", default="", help="the run's sample sheet (the study of each isolate)")
    parser.add_argument("--scores", required=True, help="scores.tsv: which tools ran on which isolates")
    parser.add_argument("--tool-status", default="", help="tool_status.tsv: a failed run recovered nothing")
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    count = run(args.results_dir, args.data_dir, args.samples, args.scores, args.tool_status, args.out_prefix)
    print("Repeat-aware copy recovery: %d copy assessment(s)%s" % (count, "" if count else "; no table written (no annotated IS copy)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
