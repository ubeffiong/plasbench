#!/usr/bin/env python3
"""Sheet handling for the metagenomic workflow (scripts/meta/meta_run.sh); the shell script runs the tools, this keeps the sheet logic testable.

  plan      one line per community for the shell script (unit-separator delimited, so empty fields survive)
  sheet     write the run sheet that is scored: the sample sheet with this run's assembly, graph and truth filled in
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from meta_common import FILE_FIELDS, resolve, validate_manifest, write_tsv  # noqa: E402

SEP = "\x1f"
PLAN_FIELDS = ["community", "regime", "reads_1", "reads_2", "long_reads", "long_read_type", "assembly", "graph", "replicons", "truth"]


def communities(manifest: Path) -> list[dict[str, str]]:
    rows, errors = validate_manifest(manifest)
    if errors:
        raise ValueError("invalid community sheet:\n  - " + "\n  - ".join(errors))
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row["community_id"], []).append(row)
    out = []
    for community, members in grouped.items():
        def paths(name):
            values = [str(resolve(manifest, r[name]).resolve()) for r in members if r.get(name)]
            return list(dict.fromkeys(values))

        reads_1, reads_2 = paths("reads_1"), paths("reads_2")
        if len(reads_1) != len(reads_2):
            raise ValueError(f"{community}: every sample with reads_1 needs reads_2")
        for name in ("assembly_fasta", "assembly_graph_gfa", "replicons_tsv", "truth_contigs_tsv"):
            if len(paths(name)) > 1:
                raise ValueError(f"{community}: the workflow needs one {name} per community (a co-assembly), the sheet gives {len(paths(name))}")
        first = lambda name: (paths(name) or [""])[0]  # noqa: E731
        assembly, truth, replicons = first("assembly_fasta"), first("truth_contigs_tsv"), first("replicons_tsv")
        if truth and not assembly:
            raise ValueError(f"{community}: truth_contigs_tsv labels the contigs of one assembly, so give that assembly_fasta too (or use "
                             "replicons_tsv, and the truth is built for the assembly made here)")
        if not assembly and not reads_1 and not paths("long_reads"):
            raise ValueError(f"{community}: nothing to work from: give reads_1/reads_2, long_reads or assembly_fasta")
        if any("," in p for p in reads_1 + reads_2 + paths("long_reads")):
            raise ValueError(f"{community}: read file paths cannot contain commas")
        long_type = next((r["long_read_type"] for r in members if r.get("long_read_type")), "")
        if long_type not in ("", "nano-hq", "nano-raw", "pacbio-hifi", "pacbio-raw"):
            raise ValueError(f"{community}: long_read_type must be nano-hq, nano-raw, pacbio-hifi or pacbio-raw")
        out.append({"community": community, "regime": members[0]["information_regime"], "reads_1": ",".join(reads_1),
                    "reads_2": ",".join(reads_2), "long_reads": ",".join(paths("long_reads")), "long_read_type": long_type or "nano-hq",
                    "assembly": assembly, "graph": first("assembly_graph_gfa"), "replicons": replicons, "truth": truth})
    return out


def run_sheet(manifest: Path, results_dir: Path, out: Path) -> None:
    rows, errors = validate_manifest(manifest)
    if errors:
        raise ValueError("invalid community sheet")
    fields = list(rows[0])
    for name in ("assembly_fasta", "assembly_graph_gfa", "truth_contigs_tsv", "assembler"):
        if name not in fields:
            fields.append(name)
    for row in rows:
        for name in FILE_FIELDS:
            if row.get(name):
                row[name] = str(resolve(manifest, row[name]).resolve())
        base = results_dir / "community" / row["community_id"]
        for name, made in (("assembly_fasta", base / "assembly" / "assembly.fasta"), ("assembly_graph_gfa", base / "assembly" / "assembly_graph.gfa"),
                           ("truth_contigs_tsv", base / "truth" / "truth_contigs.tsv")):
            if not row.get(name) and made.is_file():
                row[name] = str(made.resolve())
        record = base / "assembly" / "assembler.txt"
        if record.is_file() and not row.get("assembler"):
            row["assembler"] = record.read_text(encoding="utf-8").strip()
    write_tsv(out, rows, fields)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("--manifest", type=Path, required=True)
    sheet = sub.add_parser("sheet")
    sheet.add_argument("--manifest", type=Path, required=True)
    sheet.add_argument("--results-dir", type=Path, required=True)
    sheet.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            for row in communities(args.manifest):
                sys.stdout.write(SEP.join(row[name] for name in PLAN_FIELDS) + "\n")
        else:
            run_sheet(args.manifest, args.results_dir, args.out)
    except (OSError, ValueError) as exc:
        print(f"METAGENOMIC WORKFLOW: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
