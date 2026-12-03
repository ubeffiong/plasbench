"""Turn a reconstruction tool's native output into PlasBench bins tables (<tool>/<community>.bins.tsv).

Two shapes of output exist:
  plasmid sequences (metaplasmidSPAdes, SCAPP, long-read assemblers): each sequence is one bin; community assembly contigs are assigned to it by
      alignment (`from_plasmid_fasta`), because scoring is always over the community assembly's contig IDs;
  contig clusters (PlasMAAG, general binners): the cluster is the bin, and is kept only when a plasmid classifier supports it (`from_clusters`).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from meta_common import PREDICTION_COLUMNS, fasta_records, thresholds, validate_classification, write_tsv
from meta_truth import _merged_length, read_paf


BIN_COLUMNS = PREDICTION_COLUMNS + ["circular"]


def _row(bin_id, contig, tool, score=0.0, confidence=0.0, status="unknown", path="", orientation="?", circular=""):
    return {"circular": circular, "predicted_bin_id": bin_id, "contig_id": contig, "graph_path": path, "orientation": orientation, "path_confidence": confidence,
            "plasmid_score": score, "ambiguity_status": status, "source_tool": tool}


def align(assembly: Path, plasmids: Path, work: Path, threads: int) -> Path:
    """Community contigs (queries) against predicted plasmid sequences (targets), each target doubled so a contig over a circle's join aligns."""
    binary = shutil.which("minimap2")
    if not binary:
        raise ValueError("minimap2 is not on PATH. Install it (plasbench install-tools metagenomics) or give an alignment with --paf")
    target = work / "predicted.fasta"
    with target.open("w", encoding="ascii", newline="\n") as handle:
        for name, sequence in fasta_records(plasmids):
            handle.write(f">{name}\n{sequence * 2}\n")
    paf = work / "contigs_vs_predicted.paf"
    with paf.open("w", encoding="utf-8") as handle:
        result = subprocess.run([binary, "-c", "-x", "asm10", "--secondary=yes", "-N", "100", "-p", "0.5", "-t", str(threads), str(target),
                                 str(assembly)], stdout=handle, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        raise ValueError(f"minimap2 failed (exit {result.returncode}): {result.stderr.strip()[-500:]}")
    return paf


def from_plasmid_fasta(assembly: Path, plasmids: Path, tool: str, out: Path, paf: Path | None = None, threads: int = 4,
                       circular: bool = False) -> int:
    """A header-only table when the tool produced no sequence: that is a real answer (no plasmid found), not a failure."""
    limits = thresholds()
    names = [name for name, _ in fasta_records(plasmids)]
    if len(set(names)) != len(names):
        raise ValueError(f"{plasmids}: duplicate sequence names")
    rows = []
    if names:
        contigs = {name: len(sequence) for name, sequence in fasta_records(assembly)}
        with tempfile.TemporaryDirectory() as work:
            hits, _ = read_paf(paf or align(assembly, plasmids, Path(work), threads))
        known = set(names)
        for (contig, plasmid), entry in sorted(hits.items(), key=lambda item: (item[0][1], item[0][0])):
            if contig not in contigs or plasmid not in known or not contigs[contig]:
                continue
            identity = entry["matches"] / entry["block"] if entry["block"] else 0.0
            coverage = _merged_length(entry["intervals"]) / contigs[contig]
            if identity >= limits["truth_min_identity"] and coverage >= limits["truth_min_query_coverage"]:
                rows.append(_row(plasmid, contig, tool, score=1.0, confidence=round(min(1.0, identity), 6), status="resolved",
                                 circular="yes" if circular else ""))
        if not rows:
            raise ValueError(f"{plasmids} holds {len(names)} sequence(s) but no assembly contig maps to any of them; check that the assembly is the "
                             "one the tool was run on")
    write_tsv(out, rows, BIN_COLUMNS)
    return len({row["predicted_bin_id"] for row in rows})


def read_clusters(path: Path) -> dict[str, list[str]]:
    """Two tab-separated columns, bin then contig (PlasMAAG and VAMB `clusters.tsv`) or contig then bin with a contig/bin header."""
    clusters: dict[str, list[str]] = defaultdict(list)
    with open(path, encoding="utf-8-sig") as handle:
        lines = [line.rstrip("\r\n").split("\t") for line in handle if line.strip() and not line.startswith("#")]
    if not lines:
        return clusters
    header = [value.lower() for value in lines[0]]
    swapped = header[:1] in (["contig"], ["contig_id"], ["contigname"], ["sequence"])
    if swapped or header[:1] in (["clustername"], ["cluster"], ["bin"], ["bin_id"]):
        lines = lines[1:]
    for number, fields in enumerate(lines, start=1):
        if len(fields) < 2:
            raise ValueError(f"{path}: line {number} needs two tab-separated columns")
        cluster, contig = (fields[1], fields[0]) if swapped else (fields[0], fields[1])
        clusters[cluster].append(contig.split()[0])
    return clusters


def from_clusters(clusters_path: Path, classification: Path, assembly: Path, tool: str, out: Path, min_score: float | None = None) -> int:
    """Keep a cluster as a plasmid bin when its length-weighted mean plasmid probability reaches the declared threshold."""
    min_score = thresholds()["plasmid_bin_min_score"] if min_score is None else min_score
    scores = {row["contig_id"]: float(row["plasmid_probability"]) for row in validate_classification(classification)}
    lengths = {name: len(sequence) for name, sequence in fasta_records(assembly)}
    clusters = read_clusters(clusters_path)
    if not clusters:
        raise ValueError(f"{clusters_path}: no cluster memberships. A binner lists every contig it considered, so an empty file is a failed run")
    unknown = {c for members in clusters.values() for c in members} - set(lengths)
    if unknown:
        raise ValueError(f"{clusters_path}: {len(unknown)} contig(s) are not in the assembly, e.g. {sorted(unknown)[0]!r}")
    rows = []
    for name, members in sorted(clusters.items()):
        size = sum(lengths[c] for c in members)
        score = sum(scores.get(c, 0.0) * lengths[c] for c in members) / size if size else 0.0
        if score >= min_score:
            rows.extend(_row(name, contig, tool, score=round(score, 6), status="resolved") for contig in sorted(set(members)))
    write_tsv(out, rows, BIN_COLUMNS)
    return len({row["predicted_bin_id"] for row in rows})


def from_plasmaag(candidates: Path, assembly: Path, out: Path, tool: str = "plasmaag") -> int:
    """PlasMAAG's results/candidate_plasmids.tsv (cluster, contig; contig names carry an `S<sample>C` prefix). Its clusters are already the plasmid
    candidates, so no further classifier filter is applied. Every contig must be one of this community assembly's."""
    names = {name for name, _ in fasta_records(assembly)}
    rows, unknown = [], []
    for cluster, contigs in sorted(read_clusters(candidates).items()):
        for contig in sorted(set(contigs)):
            if contig not in names:
                contig = re.sub(r"^S[^C]*C", "", contig, count=1)
            if contig not in names:
                unknown.append(contig)
                continue
            rows.append(_row(cluster, contig, tool, status="resolved"))
    if unknown:
        raise ValueError(f"{candidates}: {len(unknown)} contig(s) are not in the community assembly, e.g. {unknown[0]!r}. Run PlasMAAG on this assembly "
                         "(--reads_and_contigs)")
    write_tsv(out, rows, BIN_COLUMNS)
    return len({row["predicted_bin_id"] for row in rows})


def depth_from_paf(paf: Path, lengths: dict[str, int]) -> dict[str, float]:
    """Mean read depth per contig: aligned target bases over contig length, one best alignment per read."""
    best: dict[str, tuple[int, str, int]] = {}
    with open(paf, encoding="utf-8") as handle:
        for line in handle:
            f = line.split("\t")
            if len(f) < 12 or f[5] not in lengths:
                continue
            matches = int(f[9])
            if f[0] not in best or matches > best[f[0]][0]:
                best[f[0]] = (matches, f[5], int(f[8]) - int(f[7]))
    total: dict[str, int] = defaultdict(int)
    for _, contig, span in best.values():
        total[contig] += span
    return {contig: total[contig] / size if size else 0.0 for contig, size in lengths.items()}


def coverage(assembly: Path, samples: list[tuple[str, Path, Path]], out: Path, threads: int = 4, metabat: Path | None = None) -> None:
    """Per-sample depth of every contig of the community assembly (the multisample signal binners use). Mates align as single reads."""
    binary = shutil.which("minimap2")
    if not binary:
        raise ValueError("minimap2 is not on PATH (plasbench install-tools metagenomics)")
    lengths = {name: len(sequence) for name, sequence in fasta_records(assembly)}
    depths: dict[str, dict[str, float]] = {}
    with tempfile.TemporaryDirectory(dir=out.parent if out.parent.is_dir() else None) as work:
        for name, reads_1, reads_2 in samples:
            paf = Path(work) / f"{name}.paf"
            total: dict[str, float] = defaultdict(float)
            for reads in (reads_1, reads_2):
                with paf.open("w", encoding="utf-8") as handle:
                    result = subprocess.run([binary, "-x", "sr", "-c", "--secondary=no", "-t", str(threads), str(assembly), str(reads)],
                                            stdout=handle, stderr=subprocess.PIPE, text=True)
                if result.returncode:
                    raise ValueError(f"minimap2 failed for sample {name}: {result.stderr.strip()[-300:]}")
                # mates share a read name in some files, so each file is counted on its own
                for contig, value in depth_from_paf(paf, lengths).items():
                    total[contig] += value
            depths[name] = total
    names = [name for name, _, _ in samples]
    write_tsv(out, [{"contig_id": c, **{n: round(depths[n].get(c, 0.0), 3) for n in names}} for c in lengths], ["contig_id"] + names)
    if metabat:
        # jgi_summarize_bam_contig_depths layout; minimap2 PAF gives no per-base variance, so the Poisson variance (= mean) is declared
        columns = ["contigName", "contigLen", "totalAvgDepth"] + [c for n in names for c in (n, f"{n}-var")]
        rows = []
        for contig, size in lengths.items():
            row = {"contigName": contig, "contigLen": size, "totalAvgDepth": round(sum(depths[n].get(contig, 0.0) for n in names), 3)}
            for n in names:
                row[n] = row[f"{n}-var"] = round(depths[n].get(contig, 0.0), 3)
            rows.append(row)
        write_tsv(metabat, rows, columns)


# -- command line ------------------------------------------------------------------

def _plasmids(args) -> int:
    count = from_plasmid_fasta(args.assembly, args.plasmids, args.tool, args.out, args.paf, args.threads, args.circular)
    print(f"[metagenomics] {count} plasmid bin(s) written to {args.out}")
    return 0


def _clusters(args) -> int:
    count = from_clusters(args.clusters, args.classification, args.assembly, args.tool, args.out, args.min_score)
    print(f"[metagenomics] {count} plasmid bin(s) written to {args.out}")
    return 0


def _plasmaag(args) -> int:
    count = from_plasmaag(args.candidates, args.assembly, args.out)
    print(f"[metagenomics] {count} plasmid bin(s) written to {args.out}")
    return 0


def _coverage(args) -> int:
    samples = []
    for item in args.sample:
        parts = item.split(",")
        if len(parts) != 3:
            raise ValueError("--sample is NAME,READS_1,READS_2")
        samples.append((parts[0], Path(parts[1]), Path(parts[2])))
    coverage(args.assembly, samples, args.out, args.threads, args.metabat_depth)
    print(f"[metagenomics] coverage of {len(samples)} sample(s) written to {args.out}")
    return 0


def add_commands(sub) -> None:
    maag = sub.add_parser("import-plasmaag", help="Bins table from PlasMAAG's candidate_plasmids.tsv.")
    maag.add_argument("--candidates", type=Path, required=True)
    maag.add_argument("--assembly", type=Path, required=True)
    maag.add_argument("--out", type=Path, required=True)
    maag.set_defaults(handler=_plasmaag)
    cov = sub.add_parser("coverage", help="Per-sample contig depth of a community assembly.")
    cov.add_argument("--assembly", type=Path, required=True)
    cov.add_argument("--sample", action="append", required=True, help="NAME,READS_1,READS_2 (repeatable).")
    cov.add_argument("--out", type=Path, required=True)
    cov.add_argument("--metabat-depth", type=Path)
    cov.add_argument("--threads", type=int, default=4)
    cov.set_defaults(handler=_coverage)
    plasmids = sub.add_parser("normalize-plasmids", help="Bins table from a tool's plasmid sequences, by mapping assembly contigs onto them.")
    plasmids.add_argument("--assembly", type=Path, required=True, help="The community assembly the predictions are scored on.")
    plasmids.add_argument("--plasmids", type=Path, required=True, help="FASTA of predicted plasmids (may be empty).")
    plasmids.add_argument("--tool", required=True)
    plasmids.add_argument("--out", type=Path, required=True, help="<predictions>/<tool>/<community>.bins.tsv")
    plasmids.add_argument("--paf", type=Path, help="Use this alignment instead of running minimap2.")
    plasmids.add_argument("--threads", type=int, default=4)
    plasmids.add_argument("--circular", action="store_true", help="The tool states every sequence is circular (checked against truth).")
    plasmids.set_defaults(handler=_plasmids)
    clusters = sub.add_parser("bin-classifier", help="Bins table from contig clusters that a plasmid classifier supports.")
    clusters.add_argument("--clusters", type=Path, required=True, help="Bin and contig, tab-separated.")
    clusters.add_argument("--classification", type=Path, required=True, help="A normalized .classification.tsv.")
    clusters.add_argument("--assembly", type=Path, required=True)
    clusters.add_argument("--tool", required=True)
    clusters.add_argument("--out", type=Path, required=True)
    clusters.add_argument("--min-score", type=float)
    clusters.set_defaults(handler=_clusters)
