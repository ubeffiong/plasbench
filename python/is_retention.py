#!/usr/bin/env python3
"""What each tool keeps of the insertion sequences (IS) on the reference plasmids (docs/INSERTION_SEQUENCE_PLAN.md, phase 3).

  python python/is_retention.py --results-dir results --data-dir data --samples sheet.tsv --scores results/scores.tsv \
      --out-prefix results/benchmark

For every annotated IS copy and tool (benchmark.mge_recovery.tsv, one row per reference locus and tool, keyed by the feature_id of
benchmark.truth_mge_features.tsv) it gives one outcome (joined, one_side_joined, unjoined, truncated, unplaceable, missed), the
bases missing at each end, and where the record was put (which bin). For each resistance gene within 1 kb of an IS it says whether the
two are still linked. It reads only alignments that stage 5 already wrote. It changes no score or ranking, and nothing is written when
no isolate has annotated IS copies (IS calling is opt-in).

Rules
  * A record covers a locus with one alignment chain: pieces of the same record that continue each other on both the reference and the
    record, including across the origin of a circular plasmid. The registered length, identity, MAPQ and query-coverage filters apply.
  * "unplaceable": a predicted sequence matches the whole copy only in the all-placements alignment, and its bases are not already
    credited elsewhere. Without that alignment (REPORT_MAPPING_AMBIGUITY=0) a copy with no retained alignment has a blank outcome.
  * A failed run on an isolate recovered nothing (as on the leaderboard). Infrastructure failures are not counted.
  * Ends are in the element's orientation when the table records a strand, otherwise in reference orientation (column `orientation`).
  * The thresholds are in config/is_retention.tsv and were fixed before any tool result was seen. The sensitivity table repeats the
    joined fraction at other flank lengths and coverage thresholds.

Standard library only.
"""

import argparse
import csv
import os
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
import is_loci  # noqa: E402
from aggregate_results import holm_adjust, read_failed_samples  # noqa: E402
from plasbench_common import iter_paf, paf_identity, query_coverage_filter, read_bin_membership, read_truth_table  # noqa: E402
from resampling import interval, paired_permutation_pvalue  # noqa: E402
from stratify_recovery import NEAR_IS_BP, is_band, read_feature_rows  # noqa: E402

IS = "insertion_sequence"
OUTCOMES = ("joined", "one_side_joined", "unjoined", "truncated", "unplaceable", "missed")
LINKS = ("linked", "rearranged", "same_bin_not_joined", "different_bins", "separate_records", "unplaceable", "unrecovered")
PLACEMENTS = ("own_plasmid_bin", "other_plasmid_bin", "unmatched_bin", "no_bin", "predicted_plasmid", "not_in_prediction", "unplaceable")
MIN_PLASMIDS = 5          # the underpowered rule of stratify_recovery.py
SENSITIVITY_FLANKS = (50, 200, 500)
SENSITIVITY_COVERAGES = (0.90, 0.95, 1.0)

COPY_FIELDS = ("feature_id", "feature_type", "sample", "study", "tool", "analysis_track", "molecule", "sequence_id", "start", "end", "element", "family", "outcome",
               "placements_checked", "missing_5", "missing_3", "orientation", "ends_within_tolerance", "placement", "record",
               "bins_holding", "reason", "confidence")
LINK_FIELDS = ("feature_id", "sample", "study", "tool", "analysis_track", "sequence_id", "gene", "gene_start", "gene_end", "element", "is_start",
               "is_end", "distance", "linkage", "family", "confidence")
SUMMARY_FIELDS = ("tool", "analysis_track", "family", "n_copies", "n_plasmids", "n_studies") + OUTCOMES + (
    "not_assessed", "recovered_fraction", "full_length_fraction", "truncated_fraction", "unplaceable_fraction", "missed_fraction",
    "joined_fraction", "ci_low", "ci_high", "ends_within_fraction", "chromosomal_copies_reported_as_plasmid", "underpowered")
PAIR_FIELDS = ("family", "analysis_track", "tool_a", "tool_b", "paired_plasmids", "paired_studies", "mean_joined_difference",
               "p_value", "p_value_holm", "underpowered")
SENSITIVITY_FIELDS = ("tool", "analysis_track", "flank_bp", "full_coverage", "n_copies", "joined_fraction")
SUFFIXES = ("mge_recovery", "is_linkage", "is_retention_summary", "is_retention_pairs", "is_retention_sensitivity",
            "arg_mge_preservation", "mge_placement", "mge_stratification", "mge_boundaries", "arg_mge_pairs", "mge_map_blocks")
# One row per retained alignment chain: where a tool's record lies on the reference plasmid (the maps in the report draw these; they score nothing).
BLOCK_FIELDS = ("sample", "tool", "analysis_track", "sequence_id", "start", "end", "record", "bin_id", "plasmid_length", "circular")
BOUNDARY_FIELDS = ("tool", "analysis_track", "n_measured", "n_plasmids", "full_length", "partial", "exact_both_ends",
                   "within_tolerance", "mean_missing_5", "max_missing_5", "mean_missing_3", "max_missing_3", "underpowered")
ASSOCIATION_FIELDS = ("tool", "analysis_track", "family", "n_pairs", "n_plasmids", "n_studies") + LINKS + (
    "preserved_fraction", "ci_low", "ci_high", "underpowered")
PLACEMENT_FIELDS = ("tool", "analysis_track", "n_copies") + PLACEMENTS + ("in_several_bins", "correct_fraction",
                                                                          "chromosomal_copies_reported_as_plasmid", "underpowered")
STRATUM_FIELDS = ("tool", "analysis_track", "stratifier", "stratum", "n_copies", "n_plasmids", "n_studies", "joined_fraction", "ci_low",
                  "ci_high", "underpowered", "status")
DENSITY_EDGES = (1.0, 2.0)          # IS copies per 10 kb: below the first, between, at or above the second


def settings(path=ROOT / "config" / "is_retention.tsv"):
    values = {row["key"]: row["value"] for row in census.read_tsv(path)}
    return {"flank_bp": int(values["flank_bp"]), "full_coverage": float(values["full_coverage"]),
            "end_tolerance_bp": int(values["end_tolerance_bp"]), "join_gap_bp": int(values["join_gap_bp"]),
            "lost_below": float(values.get("lost_below", 0))}


def alignment_filters(environ=os.environ):
    return {"min_length": int(environ.get("MIN_ALIGNMENT_LENGTH", 200)), "min_identity": float(environ.get("MIN_ALIGNMENT_IDENTITY", 0.90)),
            "min_mapq": int(environ.get("MIN_ALIGNMENT_MAPQ", 20)), "min_query_coverage": float(environ.get("MIN_ALIGNMENT_QUERY_COVERAGE", 0.20))}


def read_paf_rows(path, filters, primary_only):
    """Rows passing length and identity; with primary_only also MAPQ, the primary rule and query coverage (the scorer's filters)."""
    rows = [r for r in iter_paf(path, label="IS PAF") if r["block_length"] >= filters["min_length"]
            and paf_identity(r["matches"], r["block_length"]) >= filters["min_identity"]
            and (not primary_only or (r["mapq"] >= filters["min_mapq"] and "tp:A:S" not in r["tags"]))]
    return query_coverage_filter(rows, filters["min_query_coverage"]) if primary_only else rows


def chains(rows, lengths, circular, gap):
    """{reference id: [(start, end, record)]}: each record's alignments joined where one continues the other.

    On a circular reference every alignment is also placed one reference length before and after, so a chain can cross the origin;
    coordinates outside [0, length) are kept for that reason."""
    grouped = defaultdict(list)
    for row in rows:
        start, end = sorted((row["tstart"], row["tend"]))
        qstart, qend = sorted((row["qstart"], row["qend"]))
        length = lengths.get(row["tname"], 0)
        for shift in ((-length, 0, length) if row["tname"] in circular else (0,)):
            grouped[(row["tname"], row["qname"], row["strand"])].append((start + shift, end + shift, qstart, qend))
    out = defaultdict(list)
    for (target, record, strand), pieces in grouped.items():
        current = None
        for start, end, qstart, qend in sorted(pieces):
            if current:
                step = qstart - current[3] if strand == "+" else current[2] - qend
                if start - current[1] <= gap and abs(step) <= gap:
                    current = [current[0], max(current[1], end), min(current[2], qstart), max(current[3], qend)]
                    continue
                out[target].append((current[0], current[1], record))
            current = [start, end, qstart, qend]
        out[target].append((current[0], current[1], record))
    return out


def covered(chain, start, end):
    return max(0, min(chain[1], end) - max(chain[0], start)) / (end - start)


def best_chain(found, start, end):
    """The chain covering most of [start, end), then reaching furthest beyond it on its shorter side; None when none touches it."""
    touching = [c for c in found if covered(c, start, end) > 0]
    return max(touching, key=lambda c: (covered(c, start, end), min(start - c[0], c[1] - end), c[1] - c[0], c[2])) if touching else None


class Prediction:
    """One tool's prediction on one isolate, as alignments to the reference."""

    def __init__(self, paf, all_paf, lengths, circular, filters, options, failed=False):
        self.lengths, self.circular, self.options = lengths, circular, options
        self.retained, self.placements, self.used, self.checked = {}, [], defaultdict(list), True
        if failed:
            return
        rows = read_paf_rows(paf, filters, primary_only=True)
        self.retained = chains(rows, lengths, circular, options["join_gap_bp"])
        for row in rows:
            self.used[row["qname"]].append(tuple(sorted((row["qstart"], row["qend"]))))
        self.checked = bool(all_paf) and os.path.isfile(all_paf)
        if self.checked:
            self.placements = read_paf_rows(all_paf, filters, primary_only=False) + read_paf_rows(paf, filters, primary_only=False)

    def unplaceable(self, sequence_id, start, end, full, taken=None):
        """A record whose unused bases match the whole locus. `taken` (record -> query intervals) lets one base be credited once."""
        for row in sorted(self.placements, key=lambda r: (r["qname"], r["qstart"], r["tstart"])):
            if row["tname"] != sequence_id:
                continue
            left, right = sorted((row["tstart"], row["tend"]))
            length = self.lengths.get(sequence_id, 0) if sequence_id in self.circular else 0
            # A locus that crosses the origin has a negative start: the alignment may hold either of its two parts, or the whole on a repeat of the circle.
            held = sum(max(0, min(right + shift, end) - max(left + shift, start)) for shift in ((-length, 0) if length and start < 0 else (0,)))
            if held / (end - start) < full:
                continue
            qstart, qend = sorted((row["qstart"], row["qend"]))
            busy = self.used.get(row["qname"], []) + (taken.get(row["qname"], []) if taken is not None else [])
            if any(min(qend, b) - max(qstart, a) > 0.5 * (qend - qstart) for a, b in busy):
                continue
            if taken is not None:
                taken.setdefault(row["qname"], []).append((qstart, qend))
            return row["qname"]
        return None

    def copy_outcome(self, sequence_id, start, end, taken=None, flank=None, full=None):
        """(outcome or "", chain or None, record or "") of one truth copy."""
        flank = self.options["flank_bp"] if flank is None else flank
        full = self.options["full_coverage"] if full is None else full
        chain = best_chain(self.retained.get(sequence_id, []), start, end)
        if chain and covered(chain, start, end) >= full:
            length, ring = self.lengths[sequence_id], sequence_id in self.circular
            need_left = flank if ring else min(flank, start)
            need_right = flank if ring else min(flank, length - end)
            left = not need_left or chain[0] <= start - need_left
            right = not need_right or chain[1] >= end + need_right
            return ("joined" if left and right else "one_side_joined" if left or right else "unjoined"), chain, chain[2]
        record = self.unplaceable(sequence_id, start, end, full, taken)
        if record:
            return "unplaceable", None, record
        if chain and covered(chain, start, end) >= self.options.get("lost_below", 0):
            return "truncated", chain, chain[2]
        return ("missed" if self.checked else ""), None, ""


def placement(outcome, record, sequence_id, membership, matches):
    if outcome == "missed":
        return "not_in_prediction"
    if outcome == "unplaceable":
        return "unplaceable"
    if not record:
        return ""
    if membership is None:
        return "predicted_plasmid"
    if record not in membership:
        return "no_bin"
    matched = matches.get(membership[record])
    return "unmatched_bin" if not matched else "own_plasmid_bin" if matched == sequence_id else "other_plasmid_bin"


def linkage(prediction, sequence_id, gene, element, membership):
    """How a resistance gene and a neighbouring IS come out of one prediction."""
    full = prediction.options["full_coverage"]
    found = prediction.retained.get(sequence_id, [])
    both = (min(gene[0], element[0]), max(gene[1], element[1]))
    if any(covered(c, *gene) >= full and covered(c, *element) >= full and covered(c, *both) >= full for c in found):
        return "linked"
    holders = []
    for start, end in (gene, element):
        chain = best_chain(found, start, end)
        if not chain or covered(chain, start, end) < full:
            return "unplaceable" if prediction.unplaceable(sequence_id, start, end, full) else "unrecovered"
        holders.append(chain[2])
    if holders[0] == holders[1]:
        return "rearranged"
    if membership is None:
        return "separate_records"
    bins = [membership.get(record) for record in holders]
    return "same_bin_not_joined" if bins[0] and bins[0] == bins[1] else "different_bins"


def resistance_genes(sample_dir, rows):
    """[(sequence_id, start, end, name)]: the curated truth_amr.tsv when present, else the AMR rows of truth_features.tsv."""
    curated = Path(sample_dir) / "truth_amr.tsv"
    source = read_feature_rows(str(curated)) if curated.is_file() else [r for r in rows if r.get("feature_type") == "amr"]
    return sorted({(r.get("sequence_id"), min(r["start"], r["end"]), max(r["start"], r["end"]), r.get("gene") or r.get("label") or "")
                   for r in source if r["start"] != r["end"]})


def isolate_truth(sample_dir):
    """(truth {id: (molecule, length)}, circular ids, IS loci, resistance genes) or None when the isolate has no annotated IS."""
    sample_dir = Path(sample_dir)
    if not (sample_dir / "truth.tsv").is_file():
        return None
    rows = read_feature_rows(str(sample_dir / "truth_features.tsv"))
    loci = is_loci.resolve([r for r in rows if r.get("feature_type") == IS])[0]
    if not loci:
        return None
    truth = read_truth_table(str(sample_dir / "truth.tsv"))[0]
    circular = set()
    if (sample_dir / "truth_circular.tsv").is_file():
        circular = {r["sequence_id"] for r in census.read_tsv(sample_dir / "truth_circular.tsv") if r.get("sequence_id")}
    loci = is_loci.join_at_origin(loci, {name: length for name, (_, length) in truth.items()}, circular)
    return truth, circular, loci, resistance_genes(sample_dir, rows)


def unplaceable_reason(prediction, sequence_id, record):
    """Why a matching record was not credited to this place."""
    places = {(r["tname"], min(r["tstart"], r["tend"]), max(r["tstart"], r["tend"])) for r in prediction.placements if r["qname"] == record}
    return "several_reference_locations" if len(places) > 1 else "below_placement_filters"


def bins_holding(prediction, sequence_id, start, end, membership):
    """How many different bins hold a record that covers the whole copy (more than one: the copy was put in several predicted plasmids)."""
    if membership is None:
        return ""
    full = prediction.options["full_coverage"]
    return len({membership[c[2]] for c in prediction.retained.get(sequence_id, []) if covered(c, start, end) >= full and c[2] in membership})


def strata_of(loci, sequence_id, length, genes, composites):
    """The descriptors of one reference plasmid that results are split by; fixed before any tool result."""
    mine = [f for f in loci if f["sequence_id"] == sequence_id]
    labels = [f.get("label", "") for f in mine]
    density = len(mine) * 10000.0 / length if length else 0.0
    families = {family_of(f) for f in mine} - {"not_recorded"}
    near = any(g[0] == sequence_id and max(0, max(g[1], f["start"]) - min(g[2], f["end"])) <= NEAR_IS_BP for g in genes for f in mine)
    return {"is_burden": is_band(len(mine)),
            "is_density_per_10kb": "<%g" % DENSITY_EDGES[0] if density < DENSITY_EDGES[0] else
                                   ">=%g" % DENSITY_EDGES[1] if density >= DENSITY_EDGES[1] else "%g-%g" % DENSITY_EDGES,
            "is_families": "not_recorded" if not families else "1" if len(families) == 1 else "2+",
            "repeated_element": "yes" if any(labels.count(n) > 1 for n in set(labels) if n) else "no",
            "arg_near_is": "yes" if near else "no",
            "composite_transposon": "not_curated" if composites is None else "yes" if sequence_id in composites else "no"}


def curated_composites(sample_dir):
    """Sequences with a curated composite transposon; None when nothing was curated (which is not the same as none)."""
    path = Path(sample_dir) / "truth_mobile_elements.tsv"
    if not path.is_file():
        return None
    return {r.get("sequence_id") for r in census.read_tsv(path) if (r.get("element_type") or "").strip().lower() == "composite_transposon"}


def family_of(locus):
    family = locus.get("family") or (locus.get("label", "") if locus.get("source") == "isescan" else "")
    return family or "not_recorded"


def groups_of(locus_row):
    """The summary rows a copy counts in: all, its family, and IS26 on its own when ISFinder named it. An uncertain reference call
    counts only in uncertain_annotation, so it is never silently part of a headline figure."""
    if locus_row.get("confidence") == "uncertain":
        return ["uncertain_annotation"]
    names = ["all", locus_row["family"]]
    if locus_row["element"].upper().startswith("IS26"):
        names.append("IS26")
    return names


def read_matches(path):
    if not path.is_file():
        return {}
    return {r["bin_id"]: r["true_plasmid"] for r in census.read_tsv(path) if r.get("match_status") == "matched" and r.get("bin_id")}


def predictions(results_dir, sample, tool, lengths, circular, filters, options, failed):
    """(Prediction, bin membership or None, bin -> truth plasmid) or None when the run has no alignment and did not fail."""
    folder = Path(results_dir) / sample
    paf = folder / ("%s.pred_vs_ref.paf" % tool)
    if failed:
        return Prediction(None, None, lengths, circular, filters, options, failed=True), None, {}
    if not paf.is_file():
        return None
    bins = folder / ("pred_%s.bins.tsv" % tool)
    membership = None
    if bins.is_file() and bins.stat().st_size:
        try:
            membership = read_bin_membership(str(bins)) or None
        except ValueError:
            membership = None
    return (Prediction(str(paf), str(folder / ("%s.pred_vs_ref.all.paf" % tool)), lengths, circular, filters, options), membership,
            read_matches(folder / ("%s.bin_matches.tsv" % tool)))


def assess(results_dir, data_dir, runs, studies, failed, filters, options, blocks=None):
    """(copy rows, linkage rows, sensitivity counts) over [(sample, tool, analysis track)]."""
    copies, links, grid = [], [], defaultdict(lambda: [0, 0])
    cache = {}
    for sample, tool, track in sorted(runs):
        if sample not in cache:
            cache[sample] = isolate_truth(Path(data_dir) / sample)
        if cache[sample] is None:
            continue
        truth, circular, loci, genes = cache[sample]
        lengths = {name: length for name, (_, length) in truth.items()}
        loaded = predictions(results_dir, sample, tool, lengths, circular, filters, options, sample in failed.get(tool, ()))
        if loaded is None:
            continue
        prediction, membership, matches = loaded
        base = {"sample": sample, "study": studies.get(sample, (census.UNKNOWN_STUDY, ""))[0], "tool": tool, "analysis_track": track}
        if blocks is not None:
            for sequence_id, found in sorted(prediction.retained.items()):
                if sequence_id not in truth or truth[sequence_id][0] != "PLASMID":
                    continue
                for start, end, record in sorted(found):
                    start, end = max(0, start), min(lengths[sequence_id], end)       # a chain placed one turn round a circle is clipped back
                    if end > start:
                        blocks.append({"sample": sample, "tool": tool, "analysis_track": track, "sequence_id": sequence_id, "start": start,
                                       "end": end, "record": record, "bin_id": (membership or {}).get(record, ""),
                                       "plasmid_length": lengths[sequence_id], "circular": "yes" if sequence_id in circular else "no"})
        taken, grid_taken = {}, {}
        composites = curated_composites(Path(data_dir) / sample)
        for locus in sorted(loci, key=lambda f: (f["sequence_id"], f["start"])):
            sequence_id, start, end = locus["sequence_id"], locus["start"], locus["end"]
            if sequence_id not in truth or end <= start or end > lengths[sequence_id]:
                continue
            molecule = truth[sequence_id][0]
            level = is_loci.confidence(locus.get("source", ""), locus.get("completeness", ""), start, end, lengths[sequence_id],
                                       sequence_id in circular)
            row = dict(base, confidence=level, feature_type=IS,
                       feature_id=is_loci.feature_id(sample, sequence_id, IS, locus.get("label", ""), start, end), molecule=molecule, sequence_id=sequence_id, start=start, end=end, element=locus.get("label", ""),
                       family=family_of(locus), placements_checked="yes" if prediction.checked else "no")
            if molecule != "PLASMID":
                # A chromosomal copy only matters when a tool reports it as plasmid, and only a uniquely placed one can be said to be.
                chain = best_chain(prediction.retained.get(sequence_id, []), start, end)
                if chain and covered(chain, start, end) >= options["full_coverage"]:
                    copies.append(dict(row, outcome="", placement="reported_as_plasmid", record=chain[2]))
                continue
            outcome, chain, record = prediction.copy_outcome(sequence_id, start, end, taken)
            row.update(outcome=outcome, record=record, placement=placement(outcome, record, sequence_id, membership, matches),
                       bins_holding=bins_holding(prediction, sequence_id, start, end, membership) if chain else "",
                       reason=unplaceable_reason(prediction, sequence_id, record) if outcome == "unplaceable"
                       else "no_all_placements_alignment" if not outcome else "",
                       _strata=strata_of(loci, sequence_id, lengths[sequence_id], genes, composites))
            if chain:
                left, right = max(0, chain[0] - start), max(0, end - chain[1])
                reverse = locus.get("strand") == "-"
                row.update(missing_5=right if reverse else left, missing_3=left if reverse else right,
                           orientation="element" if locus.get("strand") in ("+", "-") else "reference",
                           ends_within_tolerance="yes" if max(left, right) <= options["end_tolerance_bp"] else "no")
            copies.append(row)
            for flank in SENSITIVITY_FLANKS:
                for full in SENSITIVITY_COVERAGES:
                    result = prediction.copy_outcome(sequence_id, start, end, grid_taken.setdefault((flank, full), {}), flank, full)[0]
                    if result:
                        cell = grid[(tool, track, flank, full)]
                        cell[0] += result == "joined"
                        cell[1] += 1
        plasmid_loci = [f for f in loci if truth.get(f["sequence_id"], ("",))[0] == "PLASMID" and f["end"] > f["start"]]
        for sequence_id, gene_start, gene_end, name in genes:
            for locus in plasmid_loci:
                distance = max(0, max(gene_start, locus["start"]) - min(gene_end, locus["end"]))
                if locus["sequence_id"] != sequence_id or distance > NEAR_IS_BP:
                    continue
                links.append(dict(base, feature_id=is_loci.feature_id(sample, sequence_id, IS, locus.get("label", ""), locus["start"], locus["end"]),
                                  confidence=is_loci.confidence(locus.get("source", ""), locus.get("completeness", ""), locus["start"],
                                  locus["end"], lengths[sequence_id], sequence_id in circular), family=family_of(locus), sequence_id=sequence_id, gene=name, gene_start=gene_start, gene_end=gene_end,
                                  element=locus.get("label", ""), is_start=locus["start"], is_end=locus["end"], distance=distance,
                                  linkage=linkage(prediction, sequence_id, (gene_start, gene_end), (locus["start"], locus["end"]), membership)))
    return copies, links, grid


def per_plasmid(rows):
    """{(sample, sequence): share of its assessed copies that are joined}."""
    counts = defaultdict(lambda: [0, 0])
    for r in rows:
        if r["outcome"]:
            cell = counts[(r["sample"], r["sequence_id"])]
            cell[0] += r["outcome"] == "joined"
            cell[1] += 1
    return {key: joined / total for key, (joined, total) in counts.items()}


def mean(values):
    return sum(values) / len(values) if values else None


def number(value):
    return "" if value is None else "%.4f" % value


def summarise(copies, studies):
    plasmid_rows, chromosomal = defaultdict(list), defaultdict(int)
    for row in copies:
        for family in groups_of(row):
            key = (row["tool"], row["analysis_track"], family)
            if row["molecule"] == "PLASMID":
                plasmid_rows[key].append(row)
            else:
                chromosomal[key] += 1
    study = lambda sample: studies.get(sample, (census.UNKNOWN_STUDY, ""))[0]
    table = []
    for (tool, track, family), rows in sorted(plasmid_rows.items()):
        shares = per_plasmid(rows)
        keys = sorted(shares)
        values = [shares[k] for k in keys]
        groups = [study(sample) for sample, _ in keys]
        low, high = interval(values, groups, bounds=(0.0, 1.0)) if values else (None, None)
        ends = [r["ends_within_tolerance"] == "yes" for r in rows if r.get("ends_within_tolerance")]
        out = {"tool": tool, "analysis_track": track, "family": family, "n_copies": len(rows), "n_plasmids": len(keys),
               "n_studies": len(set(groups)), "not_assessed": sum(not r["outcome"] for r in rows), "joined_fraction": number(mean(values)),
               "ci_low": number(low), "ci_high": number(high), "ends_within_fraction": number(mean(ends)),
               "chromosomal_copies_reported_as_plasmid": chromosomal.get((tool, track, family), 0),
               "underpowered": "true" if len(keys) < MIN_PLASMIDS else "false"}
        out.update({name: sum(r["outcome"] == name for r in rows) for name in OUTCOMES})
        # Rates over the assessed copies, pooled. "Recovered" is any sequence at the locus; unplaceable is counted on its own.
        assessed = len(rows) - out["not_assessed"]
        for name, members in (("recovered_fraction", ("joined", "one_side_joined", "unjoined", "truncated")),
                              ("full_length_fraction", ("joined", "one_side_joined", "unjoined")), ("truncated_fraction", ("truncated",)),
                              ("unplaceable_fraction", ("unplaceable",)), ("missed_fraction", ("missed",))):
            out[name] = number(sum(out[m] for m in members) / assessed if assessed else None)
        table.append(out)
    return table


def compare_linkage(links, studies):
    """The same paired test on the per-plasmid share of resistance gene and IS pairs kept linked (unplaceable pairs left out)."""
    rows = [{"tool": r["tool"], "analysis_track": r["analysis_track"], "family": r["family"], "confidence": r["confidence"],
             "element": "", "molecule": "PLASMID", "sample": r["sample"], "sequence_id": r["sequence_id"],
             "outcome": "joined" if r["linkage"] == "linked" else r["linkage"]} for r in links if r["linkage"] != "unplaceable"]
    return compare(rows, studies)


def compare(copies, studies):
    """Paired sign-flip tests on the per-plasmid joined share, for every pair of tools within a track and family."""
    values = defaultdict(list)
    for row in copies:
        if row["molecule"] == "PLASMID":
            for family in groups_of(row):
                values[(family, row["analysis_track"], row["tool"])].append(row)
    shares = {key: per_plasmid(rows) for key, rows in values.items()}
    table = []
    for family, track in sorted({(f, t) for f, t, _ in shares}):
        tools = sorted(tool for f, t, tool in shares if (f, t) == (family, track))
        family_rows = []
        for i, a in enumerate(tools):
            for b in tools[i + 1:]:
                common = sorted(set(shares[(family, track, a)]) & set(shares[(family, track, b)]))
                if not common:
                    continue
                differences = [shares[(family, track, a)][k] - shares[(family, track, b)][k] for k in common]
                groups = [studies.get(sample, (census.UNKNOWN_STUDY, ""))[0] for sample, _ in common]
                family_rows.append({"family": family, "analysis_track": track, "tool_a": a, "tool_b": b, "paired_plasmids": len(common),
                                    "paired_studies": len(set(groups)), "mean_joined_difference": number(mean(differences)),
                                    "p": paired_permutation_pvalue(differences, groups=groups),
                                    "underpowered": "true" if len(common) < MIN_PLASMIDS else "false"})
        adjusted = holm_adjust([r["p"] for r in family_rows])
        for row, value in zip(family_rows, adjusted):
            row["p_value"], row["p_value_holm"] = number(row.pop("p")), number(value)
        table.extend(family_rows)
    return table


def proportion(marks, groups):
    """(mean, low, high) of per-plasmid shares, with the study-clustered interval."""
    if not marks:
        return None, None, None
    low, high = interval(marks, groups, bounds=(0.0, 1.0))
    return mean(marks), low, high


def association_table(links):
    """Resistance gene and IS pairs per tool and family. The preserved share leaves unplaceable pairs out: they are not failures."""
    grouped = defaultdict(list)
    for row in links:
        for family in (("uncertain_annotation",) if row["confidence"] == "uncertain" else ("all", row["family"])):
            grouped[(row["tool"], row["analysis_track"], family)].append(row)
    table = []
    for (tool, track, family), rows in sorted(grouped.items()):
        shares = defaultdict(list)
        for r in rows:
            if r["linkage"] != "unplaceable":
                shares[(r["sample"], r["sequence_id"], r["study"])].append(r["linkage"] == "linked")
        keys = sorted(shares)
        value, low, high = proportion([sum(shares[k]) / len(shares[k]) for k in keys], [k[2] for k in keys])
        out = {"tool": tool, "analysis_track": track, "family": family, "n_pairs": len(rows), "n_plasmids": len(keys),
               "n_studies": len({k[2] for k in keys}), "preserved_fraction": number(value), "ci_low": number(low), "ci_high": number(high),
               "underpowered": "true" if len(keys) < MIN_PLASMIDS else "false"}
        out.update({name: sum(r["linkage"] == name for r in rows) for name in LINKS})
        table.append(out)
    return table


def placement_table(copies):
    """Where each recovered copy was put. correct_fraction is own-plasmid bin over the copies placed in a bin or left out of every bin."""
    grouped = defaultdict(list)
    for row in copies:
        grouped[(row["tool"], row["analysis_track"])].append(row)
    table = []
    for (tool, track), rows in sorted(grouped.items()):
        plasmid = [r for r in rows if r["molecule"] == "PLASMID"]
        out = {"tool": tool, "analysis_track": track, "n_copies": len(plasmid),
               "in_several_bins": sum(int(r.get("bins_holding") or 0) > 1 for r in plasmid),
               "chromosomal_copies_reported_as_plasmid": len(rows) - len(plasmid),
               "underpowered": "true" if len({(r["sample"], r["sequence_id"]) for r in plasmid}) < MIN_PLASMIDS else "false"}
        out.update({name: sum(r.get("placement") == name for r in plasmid) for name in PLACEMENTS})
        judged = sum(out[n] for n in ("own_plasmid_bin", "other_plasmid_bin", "unmatched_bin", "no_bin"))
        out["correct_fraction"] = number(out["own_plasmid_bin"] / judged if judged else None)
        table.append(out)
    return table


def boundary_table(copies):
    """Truth bases missing at each end, over the plasmid copies an alignment reaches (missed and unplaceable ones have no boundary)."""
    grouped = defaultdict(list)
    for row in copies:
        if row["molecule"] == "PLASMID" and row["confidence"] != "uncertain" and row.get("missing_5", "") != "":
            grouped[(row["tool"], row["analysis_track"])].append(row)
    table = []
    for (tool, track), rows in sorted(grouped.items()):
        plasmids = len({(r["sample"], r["sequence_id"]) for r in rows})
        five, three = [r["missing_5"] for r in rows], [r["missing_3"] for r in rows]
        table.append({"tool": tool, "analysis_track": track, "n_measured": len(rows), "n_plasmids": plasmids,
                      "full_length": sum(r["outcome"] != "truncated" for r in rows), "partial": sum(r["outcome"] == "truncated" for r in rows),
                      "exact_both_ends": sum(a == 0 and b == 0 for a, b in zip(five, three)),
                      "within_tolerance": sum(r["ends_within_tolerance"] == "yes" for r in rows),
                      "mean_missing_5": number(mean(five)), "max_missing_5": max(five), "mean_missing_3": number(mean(three)),
                      "max_missing_3": max(three), "underpowered": "true" if plasmids < MIN_PLASMIDS else "false"})
    return table


def stratification(copies, studies):
    """Joined share by reference plasmid descriptors. Exploratory: the strata are not independent and no test is run."""
    grouped = defaultdict(list)
    for row in copies:
        if row["molecule"] == "PLASMID" and row["confidence"] != "uncertain":
            for stratifier, stratum in row["_strata"].items():
                grouped[(row["tool"], row["analysis_track"], stratifier, stratum)].append(row)
    table = []
    for (tool, track, stratifier, stratum), rows in sorted(grouped.items()):
        shares = per_plasmid(rows)
        keys = sorted(shares)
        groups = [studies.get(sample, (census.UNKNOWN_STUDY, ""))[0] for sample, _ in keys]
        value, low, high = proportion([shares[k] for k in keys], groups)
        table.append({"tool": tool, "analysis_track": track, "stratifier": stratifier, "stratum": stratum, "n_copies": len(rows),
                      "n_plasmids": len(keys), "n_studies": len(set(groups)), "joined_fraction": number(value), "ci_low": number(low),
                      "ci_high": number(high), "underpowered": "true" if len(keys) < MIN_PLASMIDS else "false", "status": "exploratory"})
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
    options = settings()
    blocks = []
    copies, links, grid = assess(results_dir, data_dir, runs, studies, failed, alignment_filters(), options, blocks)
    paths = {name: Path("%s.%s.tsv" % (out_prefix, name)) for name in SUFFIXES}
    if not copies:
        for path in paths.values():
            if path.is_file():
                path.unlink()
        return 0
    census.write_tsv(paths["arg_mge_preservation"], ASSOCIATION_FIELDS, association_table(links))
    census.write_tsv(paths["mge_placement"], PLACEMENT_FIELDS, placement_table(copies))
    census.write_tsv(paths["mge_stratification"], STRATUM_FIELDS, stratification(copies, studies))
    census.write_tsv(paths["mge_boundaries"], BOUNDARY_FIELDS, boundary_table(copies))
    census.write_tsv(paths["arg_mge_pairs"], PAIR_FIELDS, compare_linkage(links, studies))
    census.write_tsv(paths["mge_map_blocks"], BLOCK_FIELDS, blocks)
    census.write_tsv(paths["mge_recovery"], COPY_FIELDS, copies)
    census.write_tsv(paths["is_linkage"], LINK_FIELDS, links)
    census.write_tsv(paths["is_retention_summary"], SUMMARY_FIELDS, summarise(copies, studies))
    census.write_tsv(paths["is_retention_pairs"], PAIR_FIELDS, compare(copies, studies))
    census.write_tsv(paths["is_retention_sensitivity"], SENSITIVITY_FIELDS,
                     [{"tool": tool, "analysis_track": track, "flank_bp": flank, "full_coverage": full, "n_copies": total,
                       "joined_fraction": number(joined / total)} for (tool, track, flank, full), (joined, total) in sorted(grid.items())])
    return len(copies)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--samples", default="", help="the run's sample sheet (the study of each isolate)")
    parser.add_argument("--scores", required=True, help="scores.tsv: which tools ran on which isolates")
    parser.add_argument("--tool-status", default="", help="tool_status.tsv: a failed run recovered nothing")
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    copies = run(args.results_dir, args.data_dir, args.samples, args.scores, args.tool_status, args.out_prefix)
    print("IS retention: %d copy assessment(s)%s" % (copies, "" if copies else "; no table written (no annotated IS copy)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
