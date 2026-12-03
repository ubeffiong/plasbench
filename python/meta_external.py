"""Truth from external benchmark material: CAMISIM gold-standard mappings (CAMI II) and folders of reference genomes (e.g. MBARC-26).

Plasmids are recognised from the FASTA header of the SOURCE record (it says "plasmid"). That is a heuristic of the sequence databases' naming, so every
call is written out for review, and an override table (record_id, biological_class) settles the ones that matter. Some CAMI reference files treat a plasmid
as part of its host genome; here the record, not the genome, decides.
"""
from __future__ import annotations

import re
from pathlib import Path

from meta_common import TRUTH_COLUMNS, atomic_text, fasta_records, file_identity, open_text, read_tsv, to_json, write_tsv

FASTA_SUFFIXES = (".fa", ".fna", ".fasta", ".fa.gz", ".fna.gz", ".fasta.gz")
PLASMID_WORD = re.compile(r"\bplasmid\b", re.IGNORECASE)
CLASSES = {"plasmid", "chromosome", "virus"}


def genome_records(folder: Path) -> list[dict]:
    """Every record of every FASTA in the folder, with its header."""
    out, seen = [], set()
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name.lower().endswith(FASTA_SUFFIXES))
    if not files:
        raise ValueError(f"{folder}: no FASTA files")
    for path in files:
        with open_text(path) as handle:
            headers = {line[1:].split()[0]: line[1:].strip() for line in handle if line.startswith(">") and line[1:].split()}
        for name, sequence in fasta_records(path):
            if name in seen:
                raise ValueError(f"{path}: record id {name!r} appears in more than one genome file")
            seen.add(name)
            out.append({"record": name, "path": path, "header": headers.get(name, name), "length": len(sequence),
                        "genome_id": path.name.split(".")[0]})
    return out


def classify_records(records: list[dict], overrides: Path | None) -> None:
    chosen = {}
    if overrides:
        for row in read_tsv(overrides):
            if row.get("biological_class") not in CLASSES or not row.get("record_id"):
                raise ValueError(f"{overrides}: needs record_id and biological_class (plasmid, chromosome or virus)")
            chosen[row["record_id"]] = row["biological_class"]
        unknown = set(chosen) - {r["record"] for r in records}
        if unknown:
            raise ValueError(f"{overrides}: record(s) not in the genomes: {', '.join(sorted(unknown)[:5])}")
    for record in records:
        if record["record"] in chosen:
            record["biological_class"], record["basis"] = chosen[record["record"]], "override"
        else:
            plasmid = bool(PLASMID_WORD.search(record["header"]))
            record["biological_class"], record["basis"] = ("plasmid" if plasmid else "chromosome"), "header"


def replicons_from_genomes(genomes: Path, out: Path, overrides: Path | None = None) -> dict:
    """A replicon table for `meta simulate` / `meta build-truth` from reference genome files."""
    records = genome_records(genomes)
    classify_records(records, overrides)
    rows = [{"replicon_id": re.sub(r"[^A-Za-z0-9._-]", "_", r["record"]), "fasta": str(r["path"].resolve()), "biological_class": r["biological_class"],
             "genome_id": r["genome_id"], "record": r["record"], "circular": "yes" if r["biological_class"] == "plasmid" else "no",
             "copy_number": 1, "abundance": 1} for r in records]
    write_tsv(out, rows, ["replicon_id", "fasta", "biological_class", "genome_id", "record", "circular", "copy_number", "abundance"])
    write_tsv(out.with_suffix(".review.tsv"), [{"record_id": r["record"], "biological_class": r["biological_class"], "basis": r["basis"],
                                               "length": r["length"], "header": r["header"]} for r in records],
              ["record_id", "biological_class", "basis", "length", "header"])
    return {"records": len(rows), "plasmids": sum(r["biological_class"] == "plasmid" for r in rows)}


def camisim_truth(mapping: Path, genomes: Path, out: Path, sequence_id_map: Path | None = None, overrides: Path | None = None) -> dict:
    """CAMISIM gsa_mapping.tsv: contig, genome, taxon, source sequence id, reads, start, end (tab-separated, no header or '#' lines)."""
    records = genome_records(genomes)
    classify_records(records, overrides)
    by_id = {r["record"]: r for r in records}
    renamed = {}
    if sequence_id_map:
        with open_text(sequence_id_map) as handle:
            for line in handle:
                fields = line.rstrip("\n").split("\t")
                if len(fields) >= 3 and not line.startswith("#"):
                    renamed[fields[2]] = fields[1]           # genome, original id, new id
    truth: dict[str, dict] = {}
    unknown_sources: set[str] = set()
    with open_text(mapping) as handle:
        for number, line in enumerate(handle, start=1):
            if line.startswith("#") or not line.strip():
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 7:
                raise ValueError(f"{mapping}: line {number} has {len(fields)} columns; CAMISIM's gold mapping has 7")
            contig, genome, source = fields[0], fields[1], fields[3]
            try:
                length = abs(int(fields[6]) - int(fields[5])) + 1
            except ValueError as exc:
                raise ValueError(f"{mapping}: line {number} start and end are not numbers") from exc
            if contig in truth:
                raise ValueError(f"{mapping}: contig {contig} appears twice")
            record = by_id.get(source) or by_id.get(renamed.get(source, ""))
            if record is None:
                unknown_sources.add(source)
                truth[contig] = {"contig_id": contig, "truth_bin_id": "", "biological_class": "unknown", "length": length}
                continue
            plasmid = record["biological_class"] == "plasmid"
            truth[contig] = {"contig_id": contig, "truth_bin_id": record["record"] if plasmid else genome,
                             "biological_class": record["biological_class"], "length": length, "circular": "yes" if plasmid else "no"}
    if not truth:
        raise ValueError(f"{mapping}: no contigs")
    if all(row["biological_class"] == "unknown" for row in truth.values()):
        raise ValueError(f"{mapping}: no source sequence id matches a genome record; give --sequence-id-map or the right genomes folder")
    write_tsv(out, list(truth.values()), TRUTH_COLUMNS)
    summary = {"contigs": len(truth), "contigs_by_class": {c: sum(r["biological_class"] == c for r in truth.values())
                                                          for c in ("plasmid", "chromosome", "virus", "unknown")},
               "source_ids_without_a_genome_record": len(unknown_sources), "plasmid_calls": "from source record headers" + (" and overrides" if overrides else ""),
               "mapping": file_identity(mapping)}
    atomic_text(out.with_suffix(".provenance.json"), to_json(summary))
    return summary


def _replicons(args) -> int:
    summary = replicons_from_genomes(args.genomes, args.out, args.overrides)
    print(f"[metagenomics] {summary['records']} record(s), {summary['plasmids']} taken as plasmid. Check {args.out.with_suffix('.review.tsv')}.")
    return 0


def _camisim(args) -> int:
    summary = camisim_truth(args.mapping, args.genomes, args.out, args.sequence_id_map, args.overrides)
    print(f"[metagenomics] truth written: {args.out} ({summary['contigs_by_class']})")
    return 0


def add_commands(sub) -> None:
    replicons = sub.add_parser("replicons-from-genomes", help="Replicon table from a folder of reference genomes.")
    replicons.add_argument("--genomes", type=Path, required=True)
    replicons.add_argument("--out", type=Path, required=True)
    replicons.add_argument("--overrides", type=Path)
    replicons.set_defaults(handler=_replicons)
    camisim = sub.add_parser("camisim-truth", help="Contig truth from a CAMISIM gold-standard assembly mapping.")
    camisim.add_argument("--mapping", type=Path, required=True)
    camisim.add_argument("--genomes", type=Path, required=True)
    camisim.add_argument("--out", type=Path, required=True)
    camisim.add_argument("--sequence-id-map", type=Path)
    camisim.add_argument("--overrides", type=Path)
    camisim.set_defaults(handler=_camisim)
