#!/usr/bin/env python3
"""Join per-sample bin summaries into the canonical PlasBench score table.

Note on the graded plasmid-recovery completeness tiers
(recovered_plasmid_count_ge50/ge90, complete_circular_plasmid_recall, ...):
those fields are computed and written directly by score_plasmids.py, not
here. This file deliberately needed NO changes for them: `main()` below
reads scores.tsv with `fieldnames = list(rows[0])` (whatever columns are
already present) and only APPENDS the FIELDS this file itself owns (the
bin-matching fields below), so score_plasmids.py's own columns -- old or
new -- pass through this join completely unchanged.
"""

import argparse
import csv
import os
from pathlib import Path

FIELDS = [
    "bin_precision", "bin_recall", "bin_f1", "matched_bins", "unmatched_bins",
    "missed_plasmids", "split_events", "merge_events", "contaminated_bins",
    "chromosome_aligned_bp", "repeat_ambiguity_bp", "bin_total_mapped_bp", "contamination_fraction",
    # Supplementary to bin_f1/split_events/merge_events/contamination_fraction
    # above, never a replacement -- see score_bins.py's clustering_agreement().
    "nmi", "variation_of_information",
    "perfect_reference_recovery", "strict_reference_reconstruction",
    # Headline and secondary endpoints (score_bins.py): length-weighted
    # binning metrics and correct-plasmid-reconstruction counts.
    "lw_bin_precision", "lw_bin_recall", "lw_bin_f1",
    "cprr_plasmids", "cprr_correct", "cprr_correct_without_identity",
    # Clustering agreement (bp-weighted ARI) and assembly-aware binning recall.
    "bin_ari", "lw_bin_recall_assembly_aware", "lw_bin_f1_assembly_aware",
    # Bases of a bin's contigs that align to no truth sequence (score_bins.py --pred-fasta) and the precision/F1 that charge them.
    "bin_unaligned_bp", "bin_unaligned_fraction", "lw_bin_precision_strict", "lw_bin_f1_strict",
    # The same with predicted bases the registered filters leave out resolved (repeat_resolution.py); added columns, never the headline.
    "lw_bin_f1_resolved_lower", "lw_bin_f1_resolved_upper", "lw_bin_f1_resolved_strict",
    # Per-plasmid outcome counts (score_bins.py --outcomes-out).
    "outcome_perfect", "outcome_fragmented", "outcome_merged", "outcome_fragmented_and_merged",
    "outcome_partial", "outcome_missed",
    # CPRR threshold sweep (score_bins.py): comma-separated correct counts, one per
    # plasbench_common.CPRR_SWEEP_THRESHOLDS value.
    "cprr_sweep_correct", "cprr_sweep_correct_without_identity",
]


# Owned by call_structural_variants.py (structural_summary.tsv, one file per sample, one row per tool): SV-PRR counts.
SV_FIELDS = ["sv_prr_correct", "sv_prr_correct_without_identity", "sv_prr_plasmids"]


def value(row, field):
    try:
        return float(row.get(field, ""))
    except (TypeError, ValueError):
        return None


def perfect_metrics(row):
    """Return availability-aware reference-perfect labels.

    These labels are deliberately stricter than high F1, but are not claims of
    nucleotide-identical sequence or circular closure.  The structural label
    is withheld rather than guessed when a tool did not provide bin evidence.
    """
    required = ("f1", "plasmid_recall", "unmapped_pred_bp", "off_truth_pred_bp",
                "ambiguously_mapped_pred_bp")
    if any(value(row, field) is None for field in required):
        return "", ""
    recovery = (value(row, "f1") >= 0.99995 and value(row, "plasmid_recall") >= 0.99995
                and all(value(row, field) == 0 for field in required[2:]))
    recovery_label = "yes" if recovery else "no"
    structural = ("bin_f1", "split_events", "merge_events", "contaminated_bins",
                  "contamination_fraction", "repeat_ambiguity_bp")
    if any(value(row, field) is None for field in structural):
        return recovery_label, ""
    strict = recovery and value(row, "bin_f1") >= 0.99995 and all(
        value(row, field) == 0 for field in structural[1:])
    return recovery_label, "yes" if strict else "no"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores", required=True)
    parser.add_argument("--results-dir", required=True)
    args = parser.parse_args()
    summaries = {}
    for path in Path(args.results_dir).glob("*/*.bin_summary.tsv"):
        tool = path.name.removesuffix(".bin_summary.tsv")
        sample = path.parent.name
        with open(path) as handle:
            summaries[(sample, tool)] = next(csv.DictReader(handle, delimiter="\t"))
    structural = {}
    for path in Path(args.results_dir).glob("*/structural_summary.tsv"):
        with open(path, newline="") as handle:
            for record in csv.DictReader(handle, delimiter="\t"):
                structural[(path.parent.name, record.get("tool", ""))] = record
    with open(args.scores) as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
        fieldnames = list(rows[0]) if rows else []
    for field in SV_FIELDS:
        if field not in fieldnames:
            fieldnames.append(field)
    for row in rows:
        record = structural.get((row["sample"], row["tool"]), {})
        for field in SV_FIELDS:
            row[field] = record.get(field, "")
    for field in FIELDS:
        if field not in fieldnames:
            fieldnames.append(field)
    for row in rows:
        summary = summaries.get((row["sample"], row["tool"]), {})
        for field in FIELDS:
            row[field] = summary.get(field, "")
        row["perfect_reference_recovery"], row["strict_reference_reconstruction"] = perfect_metrics(row)
    # Written beside the table and renamed over it, so a kill mid-write leaves the previous file intact (AU-049).
    tmp_path = str(args.scores) + ".tmp"
    with open(tmp_path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp_path, args.scores)


if __name__ == "__main__":
    main()
