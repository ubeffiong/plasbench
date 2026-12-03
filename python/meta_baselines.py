#!/usr/bin/env python3
"""Two simple baselines every graph or binning method should beat: every plasmid-called contig as its own bin, and the same restricted to contigs the
long-read assembler reports as circular. A circle is a claim of the assembler; the score against truth says whether it held."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from meta_common import PREDICTION_COLUMNS, fasta_records, validate_classification, write_tsv  # noqa: E402


def circular_contigs(info: Path) -> set[str]:
    """Flye's assembly_info.txt: #seq_name length cov. circ. repeat mult. alt_group graph_path"""
    found = set()
    for line in info.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if line.startswith("#") or len(fields) < 4:
            continue
        if fields[3] == "Y":
            found.add(fields[0])
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", required=True)
    parser.add_argument("--classification", type=Path, required=True)
    parser.add_argument("--assembly", type=Path, required=True)
    parser.add_argument("--circular-info", default="all", help="'all', or Flye's assembly_info.txt to keep circular contigs only.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        names = {name for name, _ in fasta_records(args.assembly)}
        allowed = names if args.circular_info == "all" else circular_contigs(Path(args.circular_info))
        rows = [{"predicted_bin_id": f"contig_{row['contig_id']}", "contig_id": row["contig_id"], "graph_path": "", "orientation": "?",
                 "path_confidence": 0, "plasmid_score": row["plasmid_probability"], "ambiguity_status": "resolved", "source_tool": args.tool,
                 "circular": "" if args.circular_info == "all" else "yes"}
                for row in validate_classification(args.classification) if row["predicted_class"] == "plasmid" and row["contig_id"] in allowed]
        write_tsv(args.out, rows, PREDICTION_COLUMNS + ["circular"])
    except (OSError, ValueError) as exc:
        print(f"METAGENOMIC BASELINE FAILED: {exc}", file=sys.stderr)
        return 2
    print(f"[metagenomics] {len(rows)} plasmid candidate(s) written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
