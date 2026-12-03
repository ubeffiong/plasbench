#!/usr/bin/env python3
"""Normalize probability-bearing contig classifiers for the PlasBench meta track.

This is deliberately an import boundary, not an executor.  PlasBench does not
silently install or run legacy third-party runtimes.  The user runs a pinned
tool/container, then this command preserves the raw source and writes the
portable three-class contract consumed by ``metagenomics.py``.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


FIELDS = ["contig_id", "predicted_class", "plasmid_probability", "chromosome_probability", "phage_probability", "uncertainty_status", "source_tool", "supported_classes"]


def normalize_id(value: str) -> str:
    """Match FASTA-style source headers to contig IDs without retaining prose."""
    words = value.strip().lstrip(">").split()
    return words[0] if words else ""


def number(value: str, label: str) -> float:
    try:
        result = float(value)
    except ValueError as exc:
        raise ValueError(f"{label} is not numeric: {value!r}") from exc
    if not 0 <= result <= 1:
        raise ValueError(f"{label} must be between 0 and 1: {value!r}")
    return result


def read(path: Path, delimiter: str) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: expected a header")
        return [{str(key): (value or "").strip() for key, value in row.items()} for row in reader]


def normalize_ppr_meta(rows: list[dict[str, str]], threshold: float) -> list[dict[str, object]]:
    required = {"Header", "phage_score", "chromosome_score", "plasmid_score", "Possible_source"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("PPR-Meta input must have Header, phage_score, chromosome_score, plasmid_score, and Possible_source")
    result = []
    for row in rows:
        scores = {"plasmid": number(row["plasmid_score"], "plasmid_score"), "chromosome": number(row["chromosome_score"], "chromosome_score"), "virus": number(row["phage_score"], "phage_score")}
        best = max(scores, key=scores.get)
        uncertain = scores[best] < threshold or row["Possible_source"].strip().lower() == "uncertain"
        result.append({"contig_id": normalize_id(row["Header"]), "predicted_class": "uncertain" if uncertain else best, "plasmid_probability": scores["plasmid"], "chromosome_probability": scores["chromosome"], "phage_probability": scores["virus"], "uncertainty_status": "uncertain" if uncertain else "resolved", "source_tool": "ppr_meta", "supported_classes": "plasmid|chromosome|virus"})
    return result


def normalize_plasmidhunter(rows: list[dict[str, str]], threshold: float) -> list[dict[str, object]]:
    if not rows or "Probability of 1" not in rows[0]:
        raise ValueError("PlasmidHunter input must have a 'Probability of 1' column")
    result = []
    for row in rows:
        # pandas writes the contig id in an unnamed index column.  Accept a
        # named contig_id too so a user can make the source explicit.
        contig = row.get("contig_id") or row.get("") or row.get("Unnamed: 0") or next(iter(row.values()), "")
        plasmid = number(row["Probability of 1"], "Probability of 1")
        uncertain = max(plasmid, 1 - plasmid) < threshold
        result.append({"contig_id": normalize_id(contig), "predicted_class": "uncertain" if uncertain else ("plasmid" if plasmid >= 0.5 else "chromosome"), "plasmid_probability": plasmid, "chromosome_probability": round(1 - plasmid, 8), "phage_probability": 0.0, "uncertainty_status": "uncertain" if uncertain else "resolved", "source_tool": "plasmidhunter", "supported_classes": "plasmid|chromosome"})
    return result


def normalize_genomad(rows: list[dict[str, str]], threshold: float) -> list[dict[str, object]]:
    """geNomad's <prefix>_aggregated_classification.tsv: one chromosome, plasmid and virus score for every sequence."""
    required = {"seq_name", "chromosome_score", "plasmid_score", "virus_score"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("geNomad input must be the *_aggregated_classification.tsv table (seq_name, chromosome_score, plasmid_score, virus_score)")
    result = []
    for row in rows:
        scores = {"plasmid": number(row["plasmid_score"], "plasmid_score"), "chromosome": number(row["chromosome_score"], "chromosome_score"), "virus": number(row["virus_score"], "virus_score")}
        best = max(scores, key=scores.get)
        uncertain = scores[best] < threshold
        result.append({"contig_id": normalize_id(row["seq_name"]), "predicted_class": "uncertain" if uncertain else best, "plasmid_probability": scores["plasmid"], "chromosome_probability": scores["chromosome"], "phage_probability": scores["virus"], "uncertainty_status": "uncertain" if uncertain else "resolved", "source_tool": "genomad", "supported_classes": "plasmid|chromosome|virus"})
    return result


NORMALIZERS = {"ppr_meta": (normalize_ppr_meta, ","), "plasmidhunter": (normalize_plasmidhunter, "\t"), "genomad": (normalize_genomad, "\t")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", choices=tuple(NORMALIZERS), required=True)
    parser.add_argument("--input", type=Path, required=True, help="Raw classifier CSV/TSV output.")
    parser.add_argument("--out", type=Path, required=True, help="Normalized <community>.classification.tsv output.")
    parser.add_argument("--threshold", type=float, default=0.5, help="Minimum winning probability for a resolved call.")
    args = parser.parse_args(argv)
    if not 0 <= args.threshold <= 1:
        parser.error("--threshold must be between 0 and 1")
    try:
        normalizer, delimiter = NORMALIZERS[args.tool]
        normalized = normalizer(read(args.input, delimiter), args.threshold)
        if any(not row["contig_id"] for row in normalized):
            raise ValueError("source output contains an empty contig identifier")
        seen: set[str] = set()
        for row in normalized:
            if row["contig_id"] in seen:
                raise ValueError(f"two source rows give the contig identifier {row['contig_id']!r} (identifiers are the first word of the header)")
            seen.add(row["contig_id"])
        args.out.parent.mkdir(parents=True, exist_ok=True)
        partial = args.out.with_name(args.out.name + ".part")
        with partial.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, delimiter="\t", fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(normalized)
        partial.replace(args.out)
    except (OSError, ValueError) as exc:
        print(f"METAGENOMIC NORMALIZATION FAILED: {args.input}: {exc}", file=sys.stderr)
        return 2
    print(f"[metagenomics] normalized {len(normalized)} {args.tool} calls to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
