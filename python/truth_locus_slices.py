#!/usr/bin/env python3
"""Small regional slices of the long-read alignments around each assessed locus, for looking at by hand.

python/truth_read_support.py says whether reads span a locus. This writes what a person needs to check that answer without opening a whole alignment:
for each locus a table of the reads that touch it (how each one relates to the locus, where it starts and ends, how much of it aligns elsewhere) and
the PAF lines of those reads, capped in size; plus a manifest with the region string to type into a genome viewer and the command that cuts the same
region out of a BAM, if you have one.

  python3 python/truth_locus_slices.py --paf truth_long_reads.paf --truth truth.tsv --loci truth_read_support_loci.tsv --out-dir locus_slices

Loci whose status is not `spanned` come first (they are the ones worth a look), then spanned ones, up to --max-loci. Each slice holds at most --max-reads
reads (clean spanning reads first, then chimeric, then the rest) and covers the locus plus its flank, never more than --max-region-bp. Nothing here is a score.
"""
import argparse
import csv
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import truth_read_support as trs  # noqa: E402
from plasbench_common import read_guarded, read_tsv_rows, read_truth_rows, require_columns, valid_intervals  # noqa: E402

READ_FIELDS = ["read", "read_length", "target_start", "target_end", "strand", "mapq", "aligned_elsewhere_bp", "class"]
MANIFEST_FIELDS = ["slice", "sequence_id", "start", "end", "feature_type", "label", "status", "region", "reads_touching", "reads_written", "reads_not_written",
                   "bam_command"]
ORDER = {"clean": 0, "chimeric": 1, "touching": 2}


def safe(text):
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in str(text))[:60]


def pick_loci(rows, max_loci):
    """Loci to slice: those not spanned first, then spanned, each group in genome order, at most `max_loci`."""
    usable = [r for r in rows if r.get("status") not in ("not_assessed", "no_long_reads", "near_replicon_end")]
    usable.sort(key=lambda r: (r.get("status") == "spanned", r["sequence_id"], int(r["start"])))
    return usable[:max_loci]


def slice_one(locus, alns, read_total_aligned, cfg, max_reads, max_region_bp):
    flank = cfg["min_flank_bp"]
    start, end = int(locus["start"]), int(locus["end"])
    region = (max(0, start - flank), end + flank)
    if region[1] - region[0] > max_region_bp:
        return None, None, f"region {region[1] - region[0]} bp is over {max_region_bp} bp"
    rows = []
    for aln in alns:
        kind = trs.span_class(aln, start, end, flank, read_total_aligned, cfg)
        if kind:
            rows.append((ORDER[kind], aln, kind))
    rows.sort(key=lambda t: (t[0], -(t[1][6] - t[1][5])))
    return region, rows, ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--paf", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--loci", required=True, help="truth_read_support_loci.tsv")
    ap.add_argument("--config", default=str(Path(__file__).resolve().parents[1] / "config" / "truth_read_support.tsv"))
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--max-loci", type=int, default=40)
    ap.add_argument("--max-reads", type=int, default=100)
    ap.add_argument("--max-region-bp", type=int, default=300_000)
    ap.add_argument("--bam", default="", help="a BAM of the same alignments, only to print the samtools command that cuts each region")
    args = ap.parse_args()
    cfg = trs.load_thresholds(args.config)
    replicons = {r["sequence_id"]: (r["molecule_type"], r["length"]) for r in read_truth_rows(args.truth)}
    loci = read_tsv_rows(args.loci, missing=None)
    if loci is None:
        sys.exit(f"ERROR: loci table not found: {args.loci}")
    loci, _dropped = valid_intervals(require_columns(loci, ("sequence_id", "start", "end"), "the loci table"), "the loci table")
    by_replicon, read_total_aligned, _ = read_guarded("the long-read PAF", trs.load_alignments, args.paf, replicons, cfg)
    os.makedirs(args.out_dir, exist_ok=True)
    paf_lines = defaultdict(list)
    wanted = {r["sequence_id"] for r in loci}
    with open(args.paf, encoding="utf-8") as handle:
        for line in handle:
            fields = line.split("\t", 6)
            if len(fields) > 5 and fields[5] in wanted:
                paf_lines[fields[5]].append(line.rstrip("\n"))
    manifest = []
    for locus in pick_loci(loci, args.max_loci):
        sid, start, end = locus["sequence_id"], int(locus["start"]), int(locus["end"])
        region, rows, why = slice_one(locus, by_replicon.get(sid, []), read_total_aligned, cfg, args.max_reads, args.max_region_bp)
        name = f"{safe(sid)}_{start}_{end}_{safe(locus.get('label', ''))}"
        entry = {"slice": name, "sequence_id": sid, "start": start, "end": end, "feature_type": locus.get("feature_type", ""),
                 "label": locus.get("label", ""), "status": locus.get("status", ""), "region": "", "reads_touching": 0, "reads_written": 0,
                 "reads_not_written": 0, "bam_command": ""}
        if rows is None:
            entry["status"] = f"{entry['status']} (no slice: {why})"
            manifest.append(entry)
            continue
        kept = rows[:args.max_reads]
        entry.update(region=f"{sid}:{region[0] + 1}-{region[1]}", reads_touching=len(rows), reads_written=len(kept), reads_not_written=len(rows) - len(kept))
        if args.bam:
            entry["bam_command"] = f"samtools view -b {args.bam} {entry['region']} > {name}.bam && samtools index {name}.bam"
        with open(os.path.join(args.out_dir, name + ".reads.tsv"), "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=READ_FIELDS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            for _rank, aln, kind in kept:
                qname, qlen, qs, qe, strand, ts, te, mapq = aln
                writer.writerow({"read": qname, "read_length": qlen, "target_start": ts, "target_end": te, "strand": strand, "mapq": mapq,
                                 "aligned_elsewhere_bp": max(read_total_aligned[qname] - (qe - qs), 0), "class": kind})
        names = {aln[0] for _r, aln, _k in kept}
        with open(os.path.join(args.out_dir, name + ".paf"), "w", encoding="utf-8") as handle:
            for line in paf_lines.get(sid, []):
                if line.split("\t", 1)[0] in names:
                    handle.write(line + "\n")
        manifest.append(entry)
    with open(os.path.join(args.out_dir, "manifest.tsv"), "w", newline="", encoding="utf-8") as handle:
        handle.write("# truth_locus_slices: for looking at by hand; not a score. Reads: clean spanning first, then chimeric, then the rest.\n")
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(manifest)
    print(f"[truth_locus_slices] {len(manifest)} slice(s) in {args.out_dir}", file=sys.stderr)


if __name__ == "__main__":
    main()
