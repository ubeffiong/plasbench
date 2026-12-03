"""Sheet creation, Bioboxes interchange (the CAMI/AMBER format) and comparison of two metagenomic result folders."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from meta_common import (PREDICTION_COLUMNS, REGIMES, atomic_text, fasta_lengths, read_tsv, truth_labels, validate_manifest, validate_prediction,
                         validate_truth, write_tsv)

BIOBOXES_VERSION = "0.9.1"
READ_PAIR = re.compile(r"^(?P<name>.+?)(?:_R?(?P<mate>[12]))(?:_001)?\.(?:fastq|fq)(?:\.gz)?$", re.IGNORECASE)
INIT_FIELDS = ["community_id", "sample_id", "information_regime", "truth_status", "reads_1", "reads_2", "assembly_fasta", "assembly_graph_gfa",
               "truth_contigs_tsv", "dataset_class", "source_environment", "input_read_technology", "comparability_group", "notes"]


def find_samples(reads_dir: Path):
    """{sample: (r1, r2)} for paired files, and the names of files that have no mate."""
    pairs: dict[str, dict[str, Path]] = defaultdict(dict)
    for path in sorted(reads_dir.iterdir()):
        match = READ_PAIR.match(path.name) if path.is_file() else None
        if match:
            pairs[match["name"]][match["mate"]] = path
    complete = {name: (mates["1"], mates["2"]) for name, mates in pairs.items() if set(mates) == {"1", "2"}}
    unpaired = sorted(str(p.name) for name, mates in pairs.items() if name not in complete for p in mates.values())
    return complete, unpaired


def init_sheet(reads_dir: Path, out: Path, regime: str, community: str | None, environment: str) -> list[dict]:
    if not reads_dir.is_dir():
        raise ValueError(f"no such folder: {reads_dir}")
    samples, unpaired = find_samples(reads_dir)
    if not samples:
        raise ValueError(f"{reads_dir}: no paired FASTQ files named <sample>_R1/_R2 or <sample>_1/_2 (.fastq or .fq, optionally .gz)")
    if out.exists():
        raise ValueError(f"{out} already exists; choose another name so an edited sheet is not overwritten")
    rows = [{"community_id": community or name, "sample_id": name, "information_regime": regime, "truth_status": "unavailable",
             "reads_1": str(r1.resolve()), "reads_2": str(r2.resolve()), "dataset_class": "real_observational_community",
             "source_environment": environment, "input_read_technology": "Illumina paired-end", "comparability_group": "short_read",
             "notes": "Created by meta init-sheet. Set truth_status and truth_contigs_tsv only when independent truth exists."}
            for name, (r1, r2) in sorted(samples.items())]
    write_tsv(out, rows, INIT_FIELDS)
    for name in unpaired:
        print(f"[metagenomics] WARNING: {name} has no mate and was left out")
    return rows


def write_bioboxes(path: Path, sample: str, rows: list[tuple], with_length: bool) -> None:
    columns = ["@@SEQUENCEID", "BINID"] + (["LENGTH"] if with_length else [])
    lines = [f"@Version:{BIOBOXES_VERSION}", f"@SampleID:{sample}", "", "\t".join(columns)]
    lines += ["\t".join(str(v) for v in row) for row in rows]
    atomic_text(path, "\n".join(lines) + "\n")


def read_bioboxes(path: Path) -> dict[str, list[tuple[str, str]]]:
    """{sample: [(sequence id, bin id)]}"""
    samples: dict[str, list] = defaultdict(list)
    sample, columns = "", None
    with open(path, encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.startswith("#"):
                continue
            if line.startswith("@@"):
                columns = [c.lstrip("@").upper() for c in line.split("\t")]
                if "SEQUENCEID" not in columns or "BINID" not in columns:
                    raise ValueError(f"{path}: the column line needs SEQUENCEID and BINID")
            elif line.startswith("@"):
                key, _, value = line[1:].partition(":")
                if key.lower() == "sampleid":
                    sample, columns = value.strip(), None
            else:
                if columns is None:
                    raise ValueError(f"{path}: line {number} comes before the @@SEQUENCEID column line")
                fields = dict(zip(columns, line.split("\t")))
                if not fields.get("SEQUENCEID") or not fields.get("BINID"):
                    raise ValueError(f"{path}: line {number} lacks SEQUENCEID or BINID")
                samples[sample].append((fields["SEQUENCEID"], fields["BINID"]))
    if not samples:
        raise ValueError(f"{path}: no binning rows")
    return samples


def export_bioboxes(manifest: Path, predictions_dir: Path | None, out_dir: Path) -> list[Path]:
    from meta_common import resolve
    rows, errors = validate_manifest(manifest)
    if errors:
        raise ValueError("invalid sheet: " + "; ".join(errors[:3]))
    written = []
    communities: dict[str, list] = defaultdict(list)
    for row in rows:
        communities[row["community_id"]].append(row)
    for community, members in sorted(communities.items()):
        truth: dict = {}
        lengths: dict = {}
        for row in members:
            if row.get("truth_contigs_tsv"):
                truth.update(validate_truth(resolve(manifest, row["truth_contigs_tsv"])))
            if row.get("assembly_fasta"):
                lengths.update(fasta_lengths(resolve(manifest, row["assembly_fasta"])))
        if truth:
            gold = []
            known = all(c in lengths or truth[c].get("length") for c in truth)
            for contig, value in truth.items():
                for label in truth_labels(value) or [f"unbinned:{contig}"]:
                    gold.append((contig, label) + ((lengths.get(contig) or int(float(value["length"])),) if known else ()))
            path = out_dir / f"{community}.gold.binning"
            write_bioboxes(path, community, gold, known)
            written.append(path)
        if predictions_dir:
            for table in sorted(predictions_dir.glob(f"*/{community}.bins.tsv")):
                prediction = validate_prediction(table)
                path = out_dir / f"{community}.{table.parent.name}.binning"
                write_bioboxes(path, community, [(r["contig_id"], r["predicted_bin_id"]) for r in prediction], False)
                written.append(path)
    if not written:
        raise ValueError("nothing to export: no truth in the sheet and no bins tables")
    return written


def import_bioboxes(source: Path, tool: str, predictions_dir: Path, community: str | None) -> list[Path]:
    """Bins only: every bin in the file is taken as a plasmid candidate, so give it a file that holds plasmid bins."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", tool) or tool.startswith("."):
        raise ValueError("--tool is a folder name: letters, digits, '.', '_' and '-'")
    samples = read_bioboxes(source)
    if community and len(samples) != 1:
        raise ValueError("--community only applies to a file with one sample")
    written = []
    for sample, entries in samples.items():
        name = community or sample
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name) or name.startswith("."):
            raise ValueError(f"sample id {name!r} cannot be a file name; give --community")
        path = predictions_dir / tool / f"{name}.bins.tsv"
        write_tsv(path, [{"predicted_bin_id": b, "contig_id": c, "graph_path": "", "orientation": "?", "path_confidence": 0, "plasmid_score": 0,
                          "ambiguity_status": "unknown", "source_tool": tool} for c, b in sorted(set(entries))], PREDICTION_COLUMNS)
        written.append(path)
    return written


HOST_FIELDS = ["community_id", "contig_id", "host", "method", "evidence_kind", "source"]
INDEPENDENT_METHODS = ("long_read", "hic", "methylation", "validated_coabundance")


def import_host_evidence(table: Path, community: str, source: str, out: Path) -> int:
    """Host claims as labelled evidence. They are never scored, and a prediction is never presented as a linkage."""
    rows = read_tsv(table)
    if not rows or not {"contig_id", "host", "method"} <= set(rows[0]):
        raise ValueError(f"{table}: needs the columns contig_id, host and method")
    allowed = INDEPENDENT_METHODS + ("prediction",)
    added = []
    for index, row in enumerate(rows, start=2):
        if row["method"] not in allowed:
            raise ValueError(f"{table}: row {index} method must be one of {', '.join(allowed)}")
        if not row["contig_id"] or not row["host"]:
            raise ValueError(f"{table}: row {index} needs contig_id and host")
        added.append({"community_id": community, "contig_id": row["contig_id"], "host": row["host"], "method": row["method"],
                      "evidence_kind": "prediction_only" if row["method"] == "prediction" else "independent_declared", "source": source})
    existing = read_tsv(out) if out.is_file() else []
    seen = {tuple(r.get(f, "") for f in HOST_FIELDS) for r in existing}
    new = [r for r in added if tuple(r[f] for f in HOST_FIELDS) not in seen]
    write_tsv(out, existing + new, HOST_FIELDS)
    return len(new)


def compare_results(first: Path, second: Path, out: Path | None) -> list[dict]:
    """Per community and tool, the primary metric in two result folders."""
    def load(folder):
        table = {}
        for name, kind, metric in (("metagenomics.summary.tsv", "reconstruction", "bin_f1"),
                                   ("metagenomics.classification_metrics.tsv", "classification", "macro_f1")):
            path = folder / name
            if path.is_file():
                for row in read_tsv(path):
                    table[row["community_id"], row["tool"], kind] = (row.get("status", "scored"), row.get(metric, ""))
        if not table:
            raise ValueError(f"{folder}: no metagenomic result tables")
        manifest = folder / "metagenomics.run_manifest.json"
        record = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
        hashes = {Path(i["path"]).name: i["sha256"] for i in record.get("input_identities", []) if Path(i["path"]).name.endswith(".tsv")
                  and "truth" in Path(i["path"]).name}
        return table, hashes

    a, truth_a = load(first)
    b, truth_b = load(second)
    if any(truth_a[name] != truth_b[name] for name in set(truth_a) & set(truth_b)):
        print("[metagenomics] WARNING: the two runs used different truth tables; differences are not only the tools' or settings'")
    rows = []
    for key in sorted(set(a) | set(b)):
        left, right = a.get(key, ("absent", "")), b.get(key, ("absent", ""))
        difference = round(float(right[1]) - float(left[1]), 6) if left[1] and right[1] else ""
        rows.append({"community_id": key[0], "tool": key[1], "evaluation_type": key[2], "first_status": left[0], "first_value": left[1],
                     "second_status": right[0], "second_value": right[1], "difference": difference})
    if out:
        write_tsv(out, rows, list(rows[0]))
    return rows


# -- command line ------------------------------------------------------------------


def _hosts(args) -> int:
    count = import_host_evidence(args.table, args.community, args.source, args.out)
    print(f"[metagenomics] {count} host evidence row(s) added to {args.out}; they are never scored")
    return 0

def _init(args) -> int:
    rows = init_sheet(args.reads_dir, args.out, args.regime, args.community, args.environment)
    print(f"[metagenomics] wrote {len(rows)} sample row(s) to {args.out}. Check it with: plasbench meta validate -s {args.out}")
    return 0


def _export(args) -> int:
    for path in export_bioboxes(args.manifest, args.predictions_dir, args.out_dir):
        print(f"[metagenomics] wrote {path}")
    return 0


def _import(args) -> int:
    for path in import_bioboxes(args.input, args.tool, args.predictions_dir, args.community):
        print(f"[metagenomics] wrote {path}")
    return 0


def _compare(args) -> int:
    rows = compare_results(args.first, args.second, args.out)
    print("\t".join(rows[0]))
    for row in rows:
        print("\t".join(str(v) for v in row.values()))
    return 0


def add_commands(sub) -> None:
    init = sub.add_parser("init-sheet", help="Write a community sheet from a folder of paired reads.")
    init.add_argument("--reads-dir", type=Path, required=True)
    init.add_argument("--out", type=Path, required=True)
    init.add_argument("--regime", choices=sorted(REGIMES), default="single_sample")
    init.add_argument("--community", help="Put every sample in this one community (co-assembly).")
    init.add_argument("--environment", default="unknown")
    init.set_defaults(handler=_init)
    export = sub.add_parser("export-bioboxes", help="Write truth and bins in the CAMI/AMBER binning format.")
    export.add_argument("--manifest", type=Path, required=True)
    export.add_argument("--predictions-dir", type=Path)
    export.add_argument("--out-dir", type=Path, required=True)
    export.set_defaults(handler=_export)
    imported = sub.add_parser("import-bioboxes", help="Turn a Bioboxes binning file of plasmid bins into bins tables.")
    imported.add_argument("--input", type=Path, required=True)
    imported.add_argument("--tool", required=True)
    imported.add_argument("--predictions-dir", type=Path, required=True)
    imported.add_argument("--community")
    imported.set_defaults(handler=_import)
    hosts = sub.add_parser("import-host-evidence", help="Add host claims (contig_id, host, method) as non-scoring evidence.")
    hosts.add_argument("--table", type=Path, required=True)
    hosts.add_argument("--community", required=True)
    hosts.add_argument("--source", required=True)
    hosts.add_argument("--out", type=Path, required=True)
    hosts.set_defaults(handler=_hosts)
    compare = sub.add_parser("compare", help="Compare two metagenomic result folders.")
    compare.add_argument("--first", type=Path, required=True)
    compare.add_argument("--second", type=Path, required=True)
    compare.add_argument("--out", type=Path)
    compare.set_defaults(handler=_compare)
