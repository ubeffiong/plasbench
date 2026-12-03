"""Plasmid-positive truth: simulate a community from complete references, and project assembled contigs back onto those references.

One replicon table drives both steps (docs/METAGENOMICS.md):

    replicon_id  fasta  biological_class  genome_id  record  circular  copy_number  abundance

`record` picks one record of a multi-record FASTA (blank: the file must hold one). `abundance` is the genome's relative abundance (0-1), `copy_number` the
copies per chromosome. The simulator here is a small, deterministic one (uniform substitution errors, no coverage bias): it proves a pipeline and gives
known truth. It is not a model of a real sequencer, and results from it are labelled synthetic.
"""
from __future__ import annotations

import gzip
import io
import math
import random
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from meta_common import (TRUTH_COLUMNS, atomic_text, fasta_records, file_identity, read_tsv, resolve, thresholds, to_json, write_tsv)

REPLICON_REQUIRED = {"replicon_id", "fasta", "biological_class"}
SHEET_FIELDS = ["community_id", "sample_id", "information_regime", "truth_status", "reads_1", "reads_2", "assembly_fasta", "assembly_graph_gfa",
                "truth_contigs_tsv", "replicons_tsv", "dataset_class", "dataset_license", "truth_provenance", "independence_status", "database_overlap_status",
                "tool_mode", "comparability_group", "database_identity", "read_depth_x", "reference_cluster_id", "input_read_technology",
                "community_complexity", "notes"]
COMPLEMENT = str.maketrans("ACGTN", "TGCAN")
TIE_IDENTITY = 0.005


def read_replicons(path: Path) -> list[dict]:
    rows = read_tsv(path)
    if not rows:
        raise ValueError(f"{path}: no replicons")
    missing = REPLICON_REQUIRED - set(rows[0])
    if missing:
        raise ValueError(f"{path}: missing replicon columns: {', '.join(sorted(missing))}")
    cache: dict[Path, dict[str, str]] = {}
    seen: set[str] = set()
    out = []
    for index, row in enumerate(rows, start=2):
        name = row["replicon_id"]
        if not name or name in seen or any(c in name for c in "|\t "):
            raise ValueError(f"{path}: row {index} needs a unique replicon_id without spaces or '|'")
        seen.add(name)
        if row["biological_class"] not in {"plasmid", "chromosome", "virus"}:
            raise ValueError(f"{path}: row {index} biological_class must be plasmid, chromosome or virus")
        fasta = resolve(path, row["fasta"])
        if fasta is None or not fasta.is_file():
            raise ValueError(f"{path}: row {index} fasta does not exist: {row['fasta']}")
        if fasta not in cache:
            cache[fasta] = dict(fasta_records(fasta))
        records = cache[fasta]
        record = row.get("record", "")
        if record:
            if record not in records:
                raise ValueError(f"{path}: row {index} record '{record}' is not in {fasta.name}")
            sequence = records[record]
        elif len(records) == 1:
            sequence = next(iter(records.values()))
        else:
            raise ValueError(f"{path}: row {index} {fasta.name} holds {len(records)} records; name one in the record column")
        try:
            copy = float(row.get("copy_number") or 1)
            abundance = float(row.get("abundance") or 1)
            if copy <= 0 or not 0 < abundance <= 1:
                raise ValueError
        except ValueError as exc:
            raise ValueError(f"{path}: row {index} copy_number must be positive and abundance in (0, 1]") from exc
        if row.get("region"):
            try:
                start, end = (int(v) for v in row["region"].split("-"))
                if not 1 <= start < end <= len(sequence):
                    raise ValueError
            except ValueError as exc:
                raise ValueError(f"{path}: row {index} region must be start-end (1-based) inside the {len(sequence)} bp sequence") from exc
            sequence = sequence[start - 1:end]
        novelty = row.get("novelty", "")
        if novelty not in ("", "known", "related", "novel"):
            raise ValueError(f"{path}: row {index} novelty must be known, related, novel or blank")
        circular = (row.get("circular") or ("yes" if row["biological_class"] == "plasmid" else "no")).lower() in {"yes", "true", "1"}
        out.append({"replicon_id": name, "fasta": fasta, "biological_class": row["biological_class"], "genome_id": row.get("genome_id") or name,
                    "sequence": sequence.upper(), "circular": circular and not row.get("region"), "copy_number": copy, "abundance": abundance,
                    "novelty": novelty})
    return out


# -- simulation ----------------------------------------------------------------------

def _mutate(read: str, rng: random.Random, rate: float) -> str:
    if rate <= 0:
        return read
    chars = list(read)
    for index, base in enumerate(chars):
        if rng.random() < rate:
            chars[index] = rng.choice([b for b in "ACGT" if b != base])
    return "".join(chars)


def _qualities(read: str, template: str) -> str:
    """Q40, falling to Q20 over the last bases and at substituted bases. Assemblers need some low values to recognise the Phred+33 encoding."""
    tail = len(read) - 5
    return "".join("5" if index >= tail or base != original else "I" for index, (base, original) in enumerate(zip(read, template)))


def simulate_pairs(replicon: dict, depth: float, read_length: int, insert: int, error_rate: float, rng: random.Random):
    sequence = replicon["sequence"]
    size = len(sequence)
    if size < read_length:
        raise ValueError(f"{replicon['replicon_id']}: shorter ({size} bp) than the read length ({read_length} bp)")
    fragment = min(max(insert, read_length), size)
    template = sequence + sequence[:fragment] if replicon["circular"] else sequence
    count = max(1, round(depth * size / (2 * read_length)))
    for _ in range(count):
        length = min(size, max(read_length, int(rng.gauss(fragment, fragment * 0.1))))
        start = rng.randrange(size) if replicon["circular"] else rng.randrange(size - length + 1)
        piece = (template + template[:length])[start:start + length] if replicon["circular"] else template[start:start + length]
        if rng.random() < 0.5:
            piece = piece.translate(COMPLEMENT)[::-1]
        pair = []
        for original in (piece[:read_length], piece.translate(COMPLEMENT)[::-1][:read_length]):
            read = _mutate(original, rng, error_rate)
            pair.append((read, _qualities(read, original)))
        yield tuple(pair)


def simulate_long(replicons_path: Path, out_dir: Path, community: str, seed: int, depth: float, error_rate: float, mean_length: int = 8000) -> dict:
    """Long reads with log-normal lengths and substitution errors only (no indels, so easier than a real sequencer: plumbing tests only)."""
    replicons = read_replicons(replicons_path)
    if depth <= 0 or not 0 <= error_rate < 0.3:
        raise ValueError("depth must be positive and the error rate in [0, 0.3)")
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{community}_long.fastq.gz"
    part = target.with_name(target.name + ".part")
    top = max(r["abundance"] for r in replicons)
    with open(part, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as packed:
        for replicon in replicons:
            sequence, size = replicon["sequence"], len(replicon["sequence"])
            wanted = depth * replicon["abundance"] / top * replicon["copy_number"] * size
            made = number = 0
            while made < wanted:
                length = max(500, int(rng.lognormvariate(math.log(mean_length), 0.5)))
                if replicon["circular"]:
                    length = min(length, size)
                    start = rng.randrange(size)
                    piece = (sequence + sequence)[start:start + length]
                else:
                    length = min(length, size)
                    start = rng.randrange(size - length + 1)
                    piece = sequence[start:start + length]
                if rng.random() < 0.5:
                    piece = piece.translate(COMPLEMENT)[::-1]
                read = _mutate(piece, rng, error_rate)
                number += 1
                made += len(read)
                packed.write(f"@{replicon['replicon_id']}:{number}\n{read}\n+\n{'5' * len(read)}\n".encode("ascii"))
    part.replace(target)
    provenance = {"community_id": community, "seed": seed, "long_reads": True, "chromosome_depth_at_top_abundance": depth, "mean_length": mean_length,
                  "error_rate": error_rate, "simulator": "plasbench meta simulate --long-reads (substitutions only)",
                  "replicons": file_identity(replicons_path), "reads": [file_identity(target)]}
    atomic_text(out_dir / "simulation_provenance.json", to_json(provenance))
    write_tsv(out_dir / "metagenomics.simulated.tsv", [{
        "community_id": community, "sample_id": community, "information_regime": "single_sample", "truth_status": "synthetic",
        "long_reads": target.name, "replicons_tsv": str(replicons_path.resolve()), "dataset_class": "synthetic_community",
        "truth_provenance": "simulated_from_declared_complete_references", "independence_status": "synthetic_not_operational",
        "comparability_group": "synthetic_long_read", "read_depth_x": depth, "input_read_technology": "simulated_long_reads",
        "long_read_type": "nano-hq", "notes": "Simulated long reads without indels; plumbing tests only."}],
        SHEET_FIELDS + ["long_reads", "long_read_type"])
    return provenance


def simulate(replicons_path: Path, out_dir: Path, community: str, seed: int, depth: float, read_length: int, insert: int, error_rate: float) -> dict:
    replicons = read_replicons(replicons_path)
    if depth <= 0 or read_length < 30 or not 0 <= error_rate < 0.5:
        raise ValueError("depth must be positive, read length at least 30 and error rate in [0, 0.5)")
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    top = max(r["abundance"] for r in replicons)
    targets = [out_dir / f"{community}_1.fastq.gz", out_dir / f"{community}_2.fastq.gz"]
    parts = [t.with_name(t.name + ".part") for t in targets]
    summary = []
    with open(parts[0], "wb") as raw1, open(parts[1], "wb") as raw2:
        # mtime=0 and no stored name keep the files identical for the same seed.
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw1, mtime=0) as zip1, gzip.GzipFile(filename="", mode="wb", fileobj=raw2, mtime=0) as zip2:
            one, two = io.TextIOWrapper(zip1, encoding="ascii", newline="\n"), io.TextIOWrapper(zip2, encoding="ascii", newline="\n")
            for replicon in replicons:
                replicon_depth = depth * replicon["abundance"] / top * replicon["copy_number"]
                n = 0
                for n, (left, right) in enumerate(simulate_pairs(replicon, replicon_depth, read_length, insert, error_rate, rng), start=1):
                    for handle, read, mate in ((one, left, 1), (two, right, 2)):
                        handle.write(f"@{replicon['replicon_id']}:{n}/{mate}\n{read[0]}\n+\n{read[1]}\n")
                summary.append({"replicon_id": replicon["replicon_id"], "biological_class": replicon["biological_class"],
                                "length": len(replicon["sequence"]), "depth": round(replicon_depth, 2), "pairs": n})
            one.flush()
            two.flush()
            one.detach()
            two.detach()
    for part, target in zip(parts, targets):
        part.replace(target)
    write_tsv(out_dir / "simulated_replicons.tsv", summary, ["replicon_id", "biological_class", "length", "depth", "pairs"])
    provenance = {"community_id": community, "seed": seed, "chromosome_depth_at_top_abundance": depth, "read_length": read_length, "insert": insert,
                  "error_rate": error_rate, "simulator": "plasbench meta simulate (uniform substitution errors; no coverage or GC bias)",
                  "replicons": file_identity(replicons_path),
                  "references": [file_identity(p) for p in sorted({r["fasta"] for r in replicons})],
                  "reads": [file_identity(t) for t in targets]}
    atomic_text(out_dir / "simulation_provenance.json", to_json(provenance))
    plasmids = sorted(r["replicon_id"] for r in replicons if r["biological_class"] == "plasmid")
    write_tsv(out_dir / "metagenomics.simulated.tsv", [{
        "community_id": community, "sample_id": community, "information_regime": "single_sample", "truth_status": "synthetic",
        "reads_1": targets[0].name, "reads_2": targets[1].name, "replicons_tsv": str(replicons_path.resolve()), "dataset_class": "synthetic_community", "dataset_license": "as_for_the_references",
        "truth_provenance": "simulated_from_declared_complete_references", "independence_status": "synthetic_not_operational",
        "database_overlap_status": "review_required", "tool_mode": "community_benchmark", "comparability_group": "synthetic_short_read",
        "database_identity": "not_applicable_before_tool_run", "read_depth_x": depth,
        "reference_cluster_id": "synthetic:" + (",".join(plasmids) or community), "input_read_technology": "simulated_short_reads",
        "community_complexity": "low" if len(replicons) < 10 else "medium" if len(replicons) < 100 else "high",
        "notes": "Simulated reads. `plasbench run --mode meta -s <this sheet> --tool ...` assembles, builds truth from replicons_tsv and scores."}], SHEET_FIELDS)
    return provenance


# -- truth projection -----------------------------------------------------------------

def _merged_length(intervals) -> int:
    total = end = 0
    for start, stop in sorted(intervals):
        if stop > end:
            total += stop - max(start, end)
            end = stop
    return total


def read_paf(path: Path):
    """{(contig, replicon): {"intervals", "matches", "block", "target"}} from a PAF of contigs against the replicons."""
    hits: dict[tuple[str, str], dict] = {}
    lengths: dict[str, int] = {}
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 12:
                raise ValueError(f"{path}: line {number} is not PAF (12 columns expected)")
            contig, replicon = fields[0], fields[5]
            lengths[contig] = int(fields[1])
            entry = hits.setdefault((contig, replicon), {"intervals": [], "target": [], "matches": 0, "block": 0})
            entry["intervals"].append((int(fields[2]), int(fields[3])))
            entry["target"].append((int(fields[7]), int(fields[8]), int(fields[6])))
            entry["matches"] += int(fields[9])
            entry["block"] += int(fields[10])
    return hits, lengths


def run_minimap2(assembly: Path, replicons: list[dict], work: Path, threads: int) -> Path:
    binary = shutil.which("minimap2")
    if not binary:
        raise ValueError("minimap2 is not on PATH. Install it (plasbench install-tools metagenomics) or give an alignment with --paf")
    references = work / "replicons.fasta"
    with references.open("w", encoding="ascii", newline="\n") as handle:
        for replicon in replicons:
            # A circular molecule is written twice end to end, so a contig crossing the origin aligns in one piece.
            sequence = replicon["sequence"] * 2 if replicon["circular"] else replicon["sequence"]
            handle.write(f">{replicon['replicon_id']}\n{sequence}\n")
    paf = work / "contigs_vs_replicons.paf"
    with paf.open("w", encoding="utf-8") as handle:
        result = subprocess.run([binary, "-c", "-x", "asm10", "--secondary=yes", "-N", "100", "-p", "0.5", "-t", str(threads), str(references),
                                 str(assembly)], stdout=handle, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        raise ValueError(f"minimap2 failed (exit {result.returncode}): {result.stderr.strip()[-500:]}")
    return paf


def project_truth(assembly_lengths: dict[str, int], replicons: list[dict], hits: dict, min_identity: float, min_coverage: float):
    """Label every assembly contig. Shared between plasmids: all their ids. Shared between a plasmid and another class: unknown (not scored either way)."""
    by_name = {r["replicon_id"]: r for r in replicons}
    per_contig: dict[str, list] = defaultdict(list)
    for (contig, replicon), entry in hits.items():
        if replicon not in by_name or contig not in assembly_lengths:
            continue
        identity = entry["matches"] / entry["block"] if entry["block"] else 0.0
        coverage = _merged_length(entry["intervals"]) / assembly_lengths[contig] if assembly_lengths[contig] else 0.0
        if identity >= min_identity and coverage >= min_coverage:
            per_contig[contig].append((identity, replicon))
    truth, notes = [], []
    covered: dict[str, list] = defaultdict(list)
    for contig, length in assembly_lengths.items():
        passing = per_contig.get(contig, [])
        row = {"contig_id": contig, "truth_bin_id": "", "biological_class": "unknown", "length": length, "abundance": "", "copy_number": "",
               "circular": "", "novelty": ""}
        if not passing:
            notes.append({"contig_id": contig, "reason": "no reference passes the identity and coverage thresholds", "references": ""})
            truth.append(row)
            continue
        best = max(identity for identity, _ in passing)
        names = sorted(name for identity, name in passing if identity >= best - TIE_IDENTITY)
        classes = {by_name[name]["biological_class"] for name in names}
        if len(classes) == 1:
            row["biological_class"] = classes.pop()
            row["truth_bin_id"] = "|".join(names) if row["biological_class"] == "plasmid" else by_name[names[0]]["genome_id"]
            if row["biological_class"] == "plasmid":
                row["abundance"] = round(sum(by_name[n]["abundance"] for n in names) / len(names), 6)
                row["copy_number"] = round(sum(by_name[n]["copy_number"] for n in names) / len(names), 6)
                row["circular"] = "yes" if all(by_name[n]["circular"] for n in names) else "no" if not any(by_name[n]["circular"] for n in names) else ""
                row["novelty"] = "|".join(sorted({by_name[n]["novelty"] for n in names} - {""}))
            if len(names) > 1:
                notes.append({"contig_id": contig, "reason": "shared sequence", "references": "|".join(names)})
        else:
            notes.append({"contig_id": contig, "reason": "matches more than one biological class", "references": "|".join(names)})
        for name in names:
            # sequence left unlabelled (it also matches another class) is not recoverable, so it does not raise a replicon's ceiling
            if row["biological_class"] != by_name[name]["biological_class"]:
                continue
            size = len(by_name[name]["sequence"])
            for start, stop, _ in hits[contig, name]["target"]:
                if start >= size:
                    start, stop = start - size, stop - size
                covered[name].append((max(0, start), min(size, stop)))
                if stop > size:
                    covered[name].append((0, stop - size))
        truth.append(row)
    ceiling = []
    for replicon in replicons:
        name, size = replicon["replicon_id"], len(replicon["sequence"])
        contigs = [r for r in truth if r["biological_class"] == replicon["biological_class"] and name in r["truth_bin_id"].split("|")]
        ceiling.append({"replicon_id": name, "biological_class": replicon["biological_class"], "length": size,
                        "assigned_contigs": len(contigs) if replicon["biological_class"] == "plasmid" else "",
                        "fraction_in_assembly": round(_merged_length(covered.get(name, [])) / size, 4) if size else 0})
    return truth, notes, ceiling


def novelty_against(replicons: list[dict], database: Path, work: Path, threads: int, paf: Path | None = None) -> None:
    """known / related / novel of every plasmid against a plasmid database FASTA (e.g. PLSDB), with plsdb_novelty.py's rule and thresholds."""
    from plsdb_novelty import classify
    if paf is None:
        binary = shutil.which("minimap2")
        if not binary:
            raise ValueError("minimap2 is needed for --novelty-database")
        query = work / "plasmids.fasta"
        query.write_text("".join(f">{r['replicon_id']}\n{r['sequence']}\n" for r in replicons if r["biological_class"] == "plasmid"), encoding="ascii")
        paf = work / "novelty.paf"
        with paf.open("w", encoding="utf-8") as handle:
            result = subprocess.run([binary, "-c", "-x", "asm20", "--secondary=yes", "-N", "50", "-t", str(threads), str(database), str(query)],
                                    stdout=handle, stderr=subprocess.PIPE, text=True)
        if result.returncode:
            raise ValueError(f"minimap2 failed against the novelty database: {result.stderr.strip()[-300:]}")
    hits, _ = read_paf(paf)
    for replicon in replicons:
        if replicon["biological_class"] != "plasmid":
            continue
        size = len(replicon["sequence"])
        best = (0.0, 0.0)
        for (query, _), entry in hits.items():
            if query == replicon["replicon_id"] and entry["block"]:
                found = (_merged_length(entry["intervals"]) / size, entry["matches"] / entry["block"])
                best = max(best, found)
        replicon["novelty"] = classify(best[0], best[1], 0.80, 0.95, 0.30)


def build_truth(assembly: Path, replicons_path: Path, out: Path, paf: Path | None, min_identity: float | None, min_coverage: float | None,
                threads: int, novelty_database: Path | None = None) -> dict:
    limits = thresholds()
    min_identity = limits["truth_min_identity"] if min_identity is None else min_identity
    min_coverage = limits["truth_min_query_coverage"] if min_coverage is None else min_coverage
    if not 0 < min_identity <= 1 or not 0 < min_coverage <= 1:
        raise ValueError("--min-identity and --min-coverage are fractions in (0, 1]")
    replicons = read_replicons(replicons_path)
    lengths = {name: len(sequence) for name, sequence in fasta_records(assembly)}
    if not lengths:
        raise ValueError(f"{assembly}: no contigs")
    with tempfile.TemporaryDirectory() as work:
        if novelty_database:
            novelty_against(replicons, novelty_database, Path(work), threads)
        alignment = paf or run_minimap2(assembly, replicons, Path(work), threads)
        hits, _ = read_paf(alignment)
        truth, notes, ceiling = project_truth(lengths, replicons, hits, min_identity, min_coverage)
    if not any(row["biological_class"] != "unknown" for row in truth):
        raise ValueError("no contig passed the thresholds against any reference; check that the references are the ones behind this assembly")
    write_tsv(out, truth, TRUTH_COLUMNS)
    stem = out.with_suffix("")
    write_tsv(Path(f"{stem}.notes.tsv"), notes, ["contig_id", "reason", "references"])
    write_tsv(Path(f"{stem}.replicons.tsv"), ceiling, ["replicon_id", "biological_class", "length", "assigned_contigs", "fraction_in_assembly"])
    summary = {"min_identity": min_identity, "min_query_coverage": min_coverage, "alignment": "supplied PAF" if paf else "minimap2 -x asm10",
               "assembly": file_identity(assembly), "replicons": file_identity(replicons_path),
               "contigs": len(truth), "contigs_by_class": {c: sum(r["biological_class"] == c for r in truth)
                                                          for c in ("plasmid", "chromosome", "virus", "unknown")},
               "plasmids_without_any_contig": [r["replicon_id"] for r in ceiling if r["biological_class"] == "plasmid" and not r["assigned_contigs"]]}
    if novelty_database:
        summary["novelty_database"] = file_identity(novelty_database)
    atomic_text(Path(f"{stem}.provenance.json"), to_json(summary))
    return summary


# -- command line ------------------------------------------------------------------

def _build(args) -> int:
    summary = build_truth(args.assembly, args.replicons, args.out, args.paf, args.min_identity, args.min_coverage, args.threads,
                          args.novelty_database)
    counts = ", ".join(f"{k} {v}" for k, v in summary["contigs_by_class"].items())
    print(f"[metagenomics] truth written: {args.out} ({counts})")
    if summary["plasmids_without_any_contig"]:
        print("[metagenomics] WARNING: these plasmids have no contig in the assembly, so no tool can recover them from it and they are not in the "
              f"recall denominator: {', '.join(summary['plasmids_without_any_contig'])}")
    return 0


def _simulate(args) -> int:
    if args.long_reads:
        simulate_long(args.replicons, args.out_dir, args.community, args.seed, args.depth, 0.02 if args.error_rate is None else args.error_rate)
    else:
        simulate(args.replicons, args.out_dir, args.community, args.seed, args.depth, args.read_length, args.insert,
                 0.002 if args.error_rate is None else args.error_rate)
    print(f"[metagenomics] simulated reads and a community sheet written to {args.out_dir.resolve()}")
    return 0


def add_commands(sub) -> None:
    build = sub.add_parser("build-truth", help="Label assembly contigs by aligning them to complete reference replicons.")
    build.add_argument("--assembly", type=Path, required=True)
    build.add_argument("--replicons", type=Path, required=True, help="Replicon table (replicon_id, fasta, biological_class, ...).")
    build.add_argument("--out", type=Path, required=True, help="Truth table to write (truth_contigs.tsv).")
    build.add_argument("--paf", type=Path, help="Use this alignment of contigs to replicons instead of running minimap2.")
    build.add_argument("--min-identity", type=float)
    build.add_argument("--min-coverage", type=float)
    build.add_argument("--threads", type=int, default=4)
    build.add_argument("--novelty-database", type=Path, help="Plasmid database FASTA (e.g. PLSDB): label each truth plasmid known, related or novel.")
    build.set_defaults(handler=_build)
    sim = sub.add_parser("simulate", help="Simulate paired reads of a community with known replicons.")
    sim.add_argument("--replicons", type=Path, required=True)
    sim.add_argument("--out-dir", type=Path, required=True)
    sim.add_argument("--community", default="synthetic_community_01")
    sim.add_argument("--seed", type=int, required=True)
    sim.add_argument("--depth", type=float, default=30.0, help="Chromosome depth of the most abundant genome.")
    sim.add_argument("--read-length", type=int, default=150)
    sim.add_argument("--insert", type=int, default=350)
    sim.add_argument("--error-rate", type=float)
    sim.add_argument("--long-reads", action="store_true")
    sim.set_defaults(handler=_simulate)
