#!/usr/bin/env python3
"""Build a simulated twin of each real isolate, so the gap between real and simulated reads can be measured.

A tool that does well on simulated reads and badly on real ones is telling you what the simulator
leaves out. For each real isolate this writes a twin: the SAME reference and truth, reads simulated
from that reference with the isolate's own measured read length and depth, and, when the isolate has
a per-replicon depth table (`truth_long_read_depth.tsv`), each plasmid at its measured copy number
instead of at the chromosome's depth. The twin keeps the isolate's sample id, in its own data
folder, so `arm_gap.py` pairs real and twin scores by sample id:

    digital_twin.py --sample-sheet real.tsv --data-dir data --out-dir twin_data
    (run the pipeline on twin_data -> twin results; then)
    arm_gap.py --scores-a real/scores.tsv --scores-b twin/scores.tsv --label-a real --label-b twin

The twin's reads come from InSilicoSeq with `--model` (default novaseq) through the same helper the
stress simulator uses, and the plasmid depth is held to --max-plasmid-depth. What it measures from
the real reads is the read length (mean of the first --probe-reads reads) and the depth (the sheet's
`base_count` over the truth length, else every base of both read files, which is slow and says
so). What it does NOT copy: the real run's error profile, base-quality distribution, insert-size
distribution, GC bias, adapter and duplicate content, or chimeric read pairs; those are what the gap
exposes, not what the twin reproduces. The simulator model is a fixed InSilicoSeq model, not one
fitted to the real run. A twin whose reads could not be simulated (no InSilicoSeq, or the yield
test failed) is listed `reads_not_simulated`, never scored as a zero. Writes `twin_manifest.tsv` and
`twin_samples.tsv` (rows with truth_source=simulated, never in the primary headline). Nothing in the
real data folders is changed. Standard library only.
"""
import argparse
import csv
import gzip
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simulate_stress as ss  # noqa: E402

MANIFEST_FIELDS = ("sample", "genome_bp", "real_read_length", "real_depth", "depth_source", "twin_depth", "plasmids", "plasmid_depth", "model", "seed", "status", "note")


def read_tsv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader((l for l in handle if l.strip() and not l.lstrip().startswith("#")), delimiter="\t"))


def read_length(path, probe_reads=2000):
    """Mean length of the first `probe_reads` reads of a (gzipped) FASTQ, or None."""
    opener = gzip.open if str(path).endswith(".gz") else open
    total = count = 0
    try:
        with opener(path, "rt") as handle:
            for number, line in enumerate(handle):
                if number % 4 == 1:
                    total += len(line.strip())
                    count += 1
                    if count >= probe_reads:
                        break
    except OSError:
        return None
    return total / count if count else None


def fastq_total_bases(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt") as handle:
        return sum(len(line.strip()) for number, line in enumerate(handle) if number % 4 == 1)


def real_profile(folder, row, genome_bp, probe_reads):
    run = (row.get("sra_run") or row.get("sample_id") or "").strip()
    r1, r2 = Path(folder) / f"{run}_1.fastq.gz", Path(folder) / f"{run}_2.fastq.gz"
    if not r1.is_file():
        return None, None, "no_reads"
    length = read_length(r1, probe_reads)
    bases = None
    try:
        bases = float(row["base_count"]) if (row.get("base_count") or "").strip() else None
    except ValueError:
        bases = None
    source = "sample_sheet"
    if bases is None:
        bases = fastq_total_bases(r1) + (fastq_total_bases(r2) if r2.is_file() else 0)
        source = "counted_from_reads"
    return length, (bases / genome_bp if genome_bp else None), source


def plasmid_multipliers(folder):
    """{plasmid: measured copy number} from the isolate's own depth table, or {} (then every plasmid is simulated at the chromosome's depth)."""
    import copy_number
    return copy_number.truth_pcn(os.path.join(folder, "truth.tsv"), os.path.join(folder, "truth_long_read_depth.tsv"))


def build_twin(sample, row, data_dir, out_dir, args):
    folder = Path(data_dir) / sample
    reference, truth = folder / "reference.fna", folder / "truth.tsv"
    base = {"sample": sample, "model": args.model, "seed": args.seed}
    if not reference.is_file() or not truth.is_file():
        return {**base, "status": "no_truth", "note": "reference.fna or truth.tsv is missing"}, None
    records = ss.read_fasta(reference)
    genome_bp = sum(len(r[2]) for r in records)
    length, depth, source = real_profile(folder, row, genome_bp, args.probe_reads)
    twin_depth = args.depth if args.depth else depth
    if not twin_depth:
        return {**base, "genome_bp": genome_bp, "real_read_length": "" if length is None else f"{length:.1f}", "depth_source": source, "status": "no_depth",
                "note": "the real read depth could not be measured; give --depth"}, None
    truth_types = ss.read_truth(str(truth))
    chromosomes, plasmids = ss.classify(records, truth_types)
    multipliers = plasmid_multipliers(str(folder))
    got = {p: multipliers[p] for p in plasmids if p in multipliers}
    condition = {"records": records, "chromosomes": chromosomes, "plasmids": plasmids, "multipliers": got, "measured": 1.0, "note": "twin of a real isolate"}
    twin = Path(out_dir) / sample
    twin.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(reference, twin / "reference.fna")
    shutil.copyfile(truth, twin / "truth.tsv")
    made = False if args.no_reads else ss.simulate_reads(twin, sample, condition, twin_depth, args.seed, args.model, args.threads, args.max_plasmid_depth)
    status = "twin_made" if made else ("reads_not_simulated" if not args.no_reads else "planned")
    note = ("each plasmid at its measured copy number" if got else "no per-replicon depth table: every plasmid at the chromosome's depth") + condition.get("depth_note", "")
    return ({**base, "genome_bp": genome_bp, "real_read_length": "" if length is None else f"{length:.1f}", "real_depth": "" if depth is None else f"{depth:.2f}",
             "depth_source": source if not args.depth else "given", "twin_depth": f"{twin_depth:.2f}", "plasmids": len(plasmids),
             "plasmid_depth": ";".join(f"{p}={v:.2f}" for p, v in sorted(got.items())), "status": status, "note": note},
            {"sample_id": sample, "assembly_accession": "LOCAL", "sra_run": sample, "organism": row.get("organism", ""), "truth_source": "simulated",
             "source_study": row.get("source_study") or row.get("bioproject") or f"twin:{sample}", "twin_of": sample})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample-sheet", required=True, help="the real cohort's sample sheet")
    ap.add_argument("--data-dir", required=True, help="the real cohort's data folder (<sample>/reference.fna, truth.tsv, reads)")
    ap.add_argument("--out-dir", required=True, help="where the twins are written (<sample>/...); never the real data folder")
    ap.add_argument("--samples", help="comma-separated sample ids (default: every sample on the sheet)")
    ap.add_argument("--depth", type=float, help="simulate every twin at this chromosome depth instead of the isolate's measured depth")
    ap.add_argument("--model", default="novaseq")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--probe-reads", type=int, default=2000)
    ap.add_argument("--max-plasmid-depth", type=float, default=ss.DEFAULT_MAX_PLASMID_DEPTH)
    ap.add_argument("--no-reads", action="store_true", help="write the plan and the twin references only (no read simulation)")
    args = ap.parse_args(argv)
    if os.path.abspath(args.out_dir) == os.path.abspath(args.data_dir):
        print("--out-dir must not be the real data folder", file=sys.stderr)
        return 2
    sheet = [r for r in read_tsv(args.sample_sheet) if r.get("sample_id")]
    wanted = {s.strip() for s in args.samples.split(",")} if args.samples else None
    manifest, rows = [], []
    for row in sheet:
        if wanted and row["sample_id"] not in wanted:
            continue
        record, sheet_row = build_twin(row["sample_id"], row, args.data_dir, args.out_dir, args)
        manifest.append(record)
        if sheet_row:
            rows.append(sheet_row)
    if not manifest:
        print("no sample matched", file=sys.stderr)
        return 1
    os.makedirs(args.out_dir, exist_ok=True)
    for name, fields, data in (("twin_manifest.tsv", MANIFEST_FIELDS, manifest), ("twin_samples.tsv", list(rows[0]) if rows else ["sample_id"], rows)):
        with open(os.path.join(args.out_dir, name), "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", restval="")
            writer.writeheader()
            writer.writerows(data)
    made = sum(r["status"] == "twin_made" for r in manifest)
    print(f"{len(manifest)} isolate(s): {made} twin(s) with reads, {sum(r['status'] in ('planned', 'reads_not_simulated') for r in manifest)} without; manifest in {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
