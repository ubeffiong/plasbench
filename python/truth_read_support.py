#!/usr/bin/env python3
"""
truth_read_support.py -- what the long reads say about the structure of each truth replicon (advisory; never edits truth, never scored).

The six evidence fields of a reference (circularity, read support, structural integrity, ...) are declared or inferred from metadata. This script
MEASURES three things from long reads mapped back onto the reference (a minimap2 PAF, one alignment per row, secondary alignments removed):

  closure    reads that cross the origin of the replicon: two alignments of one read, one ending at the end of the replicon and one starting at its start,
             contiguous in the read. Also the duplicated end (the last bases repeat the first bases) and the depth around the junction.
  spanning   for each annotated locus (insertion sequences and resistance genes by default): reads that cover the locus AND at least `min_flank_bp` of
             flank on both sides in ONE alignment. A read inside an element supports nothing. If the flank itself repeats elsewhere in the replicon
             (for example the next copy of IS26) the locus is `ambiguous_flank`: reads cannot say which copy they cover. Reads that also carry a
             large unaligned or elsewhere-aligned part are counted as chimeric, apart from the clean ones.
  depth      long-read depth of the replicon against the chromosome, in bands (`very_low`, `low_copy`, `multi_copy`, `very_high`). Descriptive: copy
             number differs by plasmid, so a band is a fact to read, not a pass or fail.

Counts are kept beside every status. A four-level summary (high, moderate, low, unresolved; `not_assessed` when there are no reads) is derived from them by the
documented rules in `level_of` and recorded with its reason. THE REASON IS ALWAYS A STATEMENT ABOUT CONSISTENCY: when the reads were also used to build
the assembly (the default here: `--evidence-basis consistency_only`) they cannot validate it. Pass `--independent-reads` only for a second library or platform.

Nothing here reads or changes scores.tsv, ranks, tiers or the registered headline; no scorer, ranking or recommender reads these tables
(test/test_truth_read_support.py enforces that). Missing input gives `not_assessed` with a reason, never a pass.

Thresholds are provisional and live in config/truth_read_support.tsv; the values used are written to the output header comment and the summary.
Coordinates are 0-based half-open, as everywhere in PlasBench. Standard library only.
"""

import argparse
import csv
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plasbench_common import iter_paf, read_tsv as read_rows, read_guarded, read_tsv_rows, read_truth_rows, valid_intervals  # noqa: E402

DEFAULTS = {
    "min_mapq": 20,
    "min_part_bp": 200,            # each side of a split read must align at least this long (the scorer's own minimum alignment length)
    "min_junction_reads": 3,
    "junction_slack_bp": 100,      # an alignment "reaches" the end of the replicon when it stops within this many bases of it
    "query_gap_slack_bp": 300,     # the two parts of a split read must be contiguous in the read within this many bases
    "end_overlap_min_bp": 100,     # a replicon whose last bases repeat its first bases by at least this many is reported as end_overlap
    "end_overlap_max_scan_bp": 2000,
    "end_window_bp": 500,
    "min_flank_bp": 1000,
    "min_spanning_reads": 3,
    "flank_kmer": 21,
    "flank_unique_fraction": 0.90,
    "chimeric_fraction": 0.10,     # a read with more than this share of its length aligned elsewhere (or not at all) is chimeric for spanning
    "depth_very_low": 0.30,        # replicon depth / chromosome depth bands
    "depth_multi_copy": 1.50,
    "depth_very_high": 20.0,
    "max_locus_replicon_bp": 600000,
    "feature_kinds": "insertion_sequence,amr",
}
INT_KEYS = {"min_mapq", "min_part_bp", "min_junction_reads", "junction_slack_bp", "query_gap_slack_bp", "end_overlap_min_bp", "end_overlap_max_scan_bp",
            "end_window_bp", "min_flank_bp", "min_spanning_reads", "flank_kmer", "max_locus_replicon_bp"}
FLOAT_KEYS = {"flank_unique_fraction", "chimeric_fraction", "depth_very_low", "depth_multi_copy", "depth_very_high"}

REPLICON_FIELDS = ["sequence_id", "molecule_type", "length", "mean_long_read_depth", "reads", "depth_ratio_to_chromosome", "depth_band",
                   "junction_reads", "junction_status", "end_overlap_bp", "end_depth_ratio",
                   "loci_assessed", "loci_spanned", "loci_weakly_spanned", "loci_ambiguous_flank", "loci_unspanned", "loci_not_assessed",
                   "evidence_basis", "level", "level_reason"]
LOCUS_FIELDS = ["sequence_id", "start", "end", "feature_type", "label", "family", "copies_of_label", "flank_left_unique", "flank_right_unique",
                "touching_reads", "clean_spanning_reads", "chimeric_spanning_reads", "status", "reason"]

COMPLEMENT = str.maketrans("ACGTacgt", "TGCAtgca")


def load_thresholds(path):
    """The defaults, overridden by `parameter<TAB>value` rows of config/truth_read_support.tsv. An unknown or unparsable row is an error, not ignored."""
    values = dict(DEFAULTS)
    if path and os.path.isfile(path):
        for row in read_tsv_rows(path):
            key = (row.get("parameter") or "").strip()
            if not key:
                continue
            if key not in DEFAULTS:
                raise ValueError(f"{path}: unknown parameter '{key}'")
            text = (row.get("value") or "").strip()
            try:
                values[key] = int(text) if key in INT_KEYS else float(text) if key in FLOAT_KEYS else text
            except ValueError:
                raise ValueError(f"{path}: parameter '{key}' has the value '{text}', which is not a number")
    return values


def read_fasta(path):
    seqs, name, parts = {}, None, []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line.startswith(">"):
                if name is not None:
                    seqs[name] = "".join(parts).upper()
                name, parts = line[1:].split()[0], []
            elif line:
                parts.append(line)
    if name is not None:
        seqs[name] = "".join(parts).upper()
    return seqs


def weighted_median(pairs):
    """pairs of (value, weight); the value below which half of the weight lies."""
    pairs = sorted(pairs)
    total = sum(w for _, w in pairs)
    if total <= 0:
        return 0.0
    run = 0.0
    for value, weight in pairs:
        run += weight
        if run >= total / 2:
            return value
    return pairs[-1][0]


def end_overlap(sequence, minimum, maximum):
    """Longest k (minimum <= k <= maximum) with sequence[-k:] == sequence[:k]; 0 when none. A circular replicon written with a repeated end."""
    top = min(maximum, len(sequence) // 2)
    for k in range(top, minimum - 1, -1):
        if sequence[-k:] == sequence[:k]:
            return k
    return 0


def canonical_counts(sequence, k):
    counts = defaultdict(int)
    for i in range(len(sequence) - k + 1):
        kmer = sequence[i:i + k]
        if "N" in kmer:
            continue
        rc = kmer.translate(COMPLEMENT)[::-1]
        counts[kmer if kmer <= rc else rc] += 1
    return counts


def window_unique_fraction(sequence, counts, start, end, k):
    """Share of the k-mers of sequence[start:end] that occur once in the whole replicon (None when the window is shorter than a k-mer)."""
    total = unique = 0
    for i in range(max(start, 0), min(end, len(sequence)) - k + 1):
        kmer = sequence[i:i + k]
        if "N" in kmer:
            continue
        rc = kmer.translate(COMPLEMENT)[::-1]
        total += 1
        if counts.get(kmer if kmer <= rc else rc, 0) == 1:
            unique += 1
    return None if total == 0 else unique / total


def depth_band(ratio, cfg):
    if ratio is None:
        return "not_assessed"
    if ratio < cfg["depth_very_low"]:
        return "very_low"
    if ratio < cfg["depth_multi_copy"]:
        return "low_copy"
    if ratio < cfg["depth_very_high"]:
        return "multi_copy"
    return "very_high"


def level_of(rep, cfg):
    """(level, reason). Every branch says what was counted; none claims validation."""
    if rep["reads"] == 0:
        return "not_assessed", "no long read aligns to this replicon"
    notes = []
    if rep["junction_status"] == "insufficient_depth":
        return "low", f"depth {rep['mean_long_read_depth']} is below the {cfg['min_junction_reads']} reads needed to expect a closure read"
    if rep["depth_band"] == "very_low":
        return "low", "long-read depth is under the very-low band of the chromosome depth (possible lost plasmid, contaminant or misjoin)"
    overlap_known = rep["end_overlap_bp"] != ""
    overlap = overlap_known and rep["end_overlap_bp"] >= cfg["end_overlap_min_bp"]
    if rep["junction_status"] == "supported" and overlap:
        return "unresolved", f"reads cross the origin ({rep['junction_reads']}) but the sequence also repeats its own end by {rep['end_overlap_bp']} bp: closure and length disagree"
    if rep["junction_status"] == "not_supported":
        return "unresolved", "enough reads cover this replicon to expect closure reads, and none crosses the origin"
    assessed, spanned = rep["loci_assessed"], rep["loci_spanned"]
    unspanned, ambiguous, weak = rep["loci_unspanned"], rep["loci_ambiguous_flank"], rep["loci_weakly_spanned"]
    if assessed and unspanned * 2 >= assessed:
        return "low", f"{unspanned} of {assessed} assessed loci have no spanning read"
    if not overlap_known:
        notes.append("duplicated end not assessed (no reference sequence)")
    if rep["junction_status"] == "supported" and overlap_known and not overlap and unspanned == 0 and ambiguous == 0 and weak == 0:
        return "high", (f"{rep['junction_reads']} reads cross the origin; " + (f"all {spanned} assessed loci are spanned" if assessed else "no locus needed spanning"))
    if rep["junction_status"] == "supported":
        if unspanned:
            notes.append(f"{unspanned} locus(es) unspanned")
        if ambiguous:
            notes.append(f"{ambiguous} locus(es) with a repeated flank")
        if weak:
            notes.append(f"{weak} locus(es) with fewer than {cfg['min_spanning_reads']} spanning reads")
        return "moderate", "reads cross the origin; " + ", ".join(notes)
    return "moderate", "closure not assessed (" + rep["junction_status"] + "); " + (", ".join(notes) or "no locus problem found")


def load_alignments(paf_path, replicons, cfg):
    """(by_replicon, read_total_aligned, stats): the alignments passing mapq per replicon as (read, read length, qstart, qend, strand, tstart, tend, mapq),
    and for every read the query bases aligned over ALL alignments (any mapq, any replicon), which is what tells a chimeric read from a clean one."""
    by_replicon = defaultdict(list)
    read_total_aligned = defaultdict(int)
    stats = {}
    if paf_path:
        # strict: a row that cannot be read would lower the depth and the closure counts and read as "the reads do not support it"
        for row in iter_paf(paf_path, strict=True, stats=stats, label="long-read PAF"):
            if row["tname"] in replicons and row["tlen"] != replicons[row["tname"]][1]:
                raise ValueError(f"long-read PAF line {row['line']}: {row['tname']} is {row['tlen']} bp in the PAF but {replicons[row['tname']][1]} bp in the truth table "
                                 f"(the reads were mapped to another version of the reference)")
            if row["tname"] in replicons and not (0 <= row["tstart"] < row["tend"] <= row["tlen"] and 0 <= row["qstart"] < row["qend"] <= row["qlen"]):
                raise ValueError(f"long-read PAF line {row['line']}: the alignment coordinates are impossible (target {row['tstart']}-{row['tend']} of {row['tlen']}, "
                                 f"read {row['qstart']}-{row['qend']} of {row['qlen']})")
            read_total_aligned[row["qname"]] += max(row["qend"] - row["qstart"], 0)
            if row["tname"] in replicons and row["mapq"] >= cfg["min_mapq"]:
                by_replicon[row["tname"]].append((row["qname"], row["qlen"], row["qstart"], row["qend"], row["strand"], row["tstart"], row["tend"], row["mapq"]))
    return by_replicon, read_total_aligned, stats


def span_class(aln, locus_start, locus_end, flank, read_total_aligned, cfg):
    """How one alignment relates to a locus: "" (does not touch it), "touching" (overlaps it without the flank on both sides), "clean" (covers it and `flank`
    bp each side) or "chimeric" (covers it, but more than `chimeric_fraction` of the read aligns somewhere else; an unaligned tail alone is not evidence of a join)."""
    qname, qlen, qs, qe, _strand, ts, te = aln[:7]
    if te <= locus_start or ts >= locus_end:
        return ""
    if ts <= locus_start - flank and te >= locus_end + flank:
        other = read_total_aligned[qname] - (qe - qs)
        return "chimeric" if other > cfg["chimeric_fraction"] * qlen else "clean"
    return "touching"


def build(truth_rows, paf_path, reference, features, cfg, independent):
    replicons = {r["sequence_id"]: (r.get("molecule_type", ""), int(r["length"])) for r in truth_rows}
    by_replicon, read_total_aligned, stats = load_alignments(paf_path, replicons, cfg)
    # depth per replicon from aligned bases
    depth, nreads = {}, {}
    for sid, (_, length) in replicons.items():
        aligned = sum(abs(a[6] - a[5]) for a in by_replicon.get(sid, ()))
        depth[sid] = aligned / length if length else 0.0
        nreads[sid] = len({a[0] for a in by_replicon.get(sid, ())})
    chromosome = [(depth[s], l) for s, (t, l) in replicons.items() if t.upper() == "CHROMOSOME" and depth[s] > 0]
    chrom_depth = weighted_median(chromosome) if chromosome else 0.0

    kinds = {k.strip() for k in str(cfg["feature_kinds"]).split(",") if k.strip()}
    loci_by_replicon = defaultdict(list)
    for f in features:
        if f.get("feature_type") in kinds and f.get("sequence_id") in replicons:
            try:
                loci_by_replicon[f["sequence_id"]].append(f | {"start": int(f["start"]), "end": int(f["end"])})
            except (TypeError, ValueError):
                continue

    replicon_rows, locus_rows = [], []
    basis = "independent_reads" if independent else "consistency_only"
    for sid, (mtype, length) in replicons.items():
        alns = by_replicon.get(sid, [])
        ratio = (depth[sid] / chrom_depth) if chrom_depth > 0 else None
        rep = {"sequence_id": sid, "molecule_type": mtype, "length": length, "mean_long_read_depth": round(depth[sid], 2), "reads": nreads[sid],
               "depth_ratio_to_chromosome": "" if ratio is None else round(ratio, 3), "depth_band": depth_band(ratio, cfg)}
        # --- closure: reads that cross the origin
        ends, starts = defaultdict(list), defaultdict(list)
        for qname, qlen, qs, qe, strand, ts, te, _mapq in alns:
            if te - ts < cfg["min_part_bp"]:
                continue
            if te >= length - cfg["junction_slack_bp"]:
                ends[qname].append((qs, qe, strand))
            if ts <= cfg["junction_slack_bp"]:
                starts[qname].append((qs, qe, strand))
        crossing = set()
        for qname, end_parts in ends.items():
            for a_qs, a_qe, a_strand in end_parts:
                for b_qs, b_qe, b_strand in starts.get(qname, ()):
                    if a_strand != b_strand:
                        continue
                    gap = (b_qs - a_qe) if a_strand == "+" else (a_qs - b_qe)
                    if abs(gap) <= cfg["query_gap_slack_bp"]:
                        crossing.add(qname)
        rep["junction_reads"] = len(crossing)
        if nreads[sid] == 0:
            status = "not_assessed"
        elif len(crossing) >= cfg["min_junction_reads"]:
            status = "supported"
        elif depth[sid] < cfg["min_junction_reads"]:
            status = "insufficient_depth"
        else:
            status = "not_supported"
        rep["junction_status"] = status
        sequence = reference.get(sid) if reference else None
        rep["end_overlap_bp"] = end_overlap(sequence, cfg["end_overlap_min_bp"], cfg["end_overlap_max_scan_bp"]) if sequence else ""
        # depth near the junction against the replicon's own mean (only for replicons small enough to hold a depth array)
        rep["end_depth_ratio"] = ""
        if alns and length <= cfg["max_locus_replicon_bp"] and depth[sid] > 0:
            diff = [0] * (length + 1)
            for _, _, _, _, _, ts, te, _mapq in alns:
                diff[max(ts, 0)] += 1
                diff[min(te, length)] -= 1
            run, per_base = 0, []
            for i in range(length):
                run += diff[i]
                per_base.append(run)
            w = min(cfg["end_window_bp"], length // 4)
            if w > 0:
                edge = per_base[:w] + per_base[-w:]
                rep["end_depth_ratio"] = round((sum(edge) / len(edge)) / depth[sid], 3)
        # --- spanning of annotated loci
        counts = {k: 0 for k in ("assessed", "spanned", "weak", "ambiguous", "unspanned", "not_assessed")}
        loci = loci_by_replicon.get(sid, [])
        label_copies = defaultdict(int)
        for f in loci:
            label_copies[(f.get("label"), f.get("family", ""))] += 1
        kmer_counts = None
        if loci and sequence and length <= cfg["max_locus_replicon_bp"]:
            kmer_counts = canonical_counts(sequence, cfg["flank_kmer"])
        flank = cfg["min_flank_bp"]
        for f in sorted(loci, key=lambda x: (x["start"], x["end"])):
            row = {"sequence_id": sid, "start": f["start"], "end": f["end"], "feature_type": f.get("feature_type", ""), "label": f.get("label", ""),
                   "family": f.get("family", ""), "copies_of_label": label_copies[(f.get("label"), f.get("family", ""))],
                   "flank_left_unique": "", "flank_right_unique": "", "touching_reads": 0, "clean_spanning_reads": 0, "chimeric_spanning_reads": 0}
            if length > cfg["max_locus_replicon_bp"]:
                row["status"], row["reason"] = "not_assessed", f"replicon longer than {cfg['max_locus_replicon_bp']} bp"
            elif nreads[sid] == 0:
                row["status"], row["reason"] = "no_long_reads", "no long read aligns to this replicon"
            elif f["start"] - flank < 0 or f["end"] + flank > length:
                row["status"], row["reason"] = "near_replicon_end", f"less than {flank} bp of flank before the end of the replicon (a read crossing the origin is counted under closure)"
            else:
                clean, chimeric, touching = set(), set(), set()
                for aln in alns:
                    kind = span_class(aln, f["start"], f["end"], flank, read_total_aligned, cfg)
                    if not kind:
                        continue
                    touching.add(aln[0])
                    if kind == "clean":
                        clean.add(aln[0])
                    elif kind == "chimeric":
                        chimeric.add(aln[0])
                row["touching_reads"], row["clean_spanning_reads"], row["chimeric_spanning_reads"] = len(touching), len(clean), len(chimeric)
                left = right = None
                if kmer_counts is not None:
                    left = window_unique_fraction(sequence, kmer_counts, f["start"] - flank, f["start"], cfg["flank_kmer"])
                    right = window_unique_fraction(sequence, kmer_counts, f["end"], f["end"] + flank, cfg["flank_kmer"])
                    row["flank_left_unique"] = "" if left is None else round(left, 3)
                    row["flank_right_unique"] = "" if right is None else round(right, 3)
                repeated = kmer_counts is not None and any(v is not None and v < cfg["flank_unique_fraction"] for v in (left, right))
                if repeated:
                    row["status"] = "ambiguous_flank"
                    row["reason"] = "a flank repeats elsewhere in the replicon: a read cannot say which copy it covers"
                elif len(clean) >= cfg["min_spanning_reads"]:
                    row["status"], row["reason"] = "spanned", f"{len(clean)} reads cover the locus and {flank} bp of flank on both sides"
                elif clean:
                    row["status"], row["reason"] = "weakly_spanned", f"{len(clean)} spanning read(s); {cfg['min_spanning_reads']} needed"
                elif chimeric:
                    row["status"], row["reason"] = "unspanned", f"only chimeric reads span it ({len(chimeric)})"
                else:
                    row["status"], row["reason"] = "unspanned", "no read covers the locus with the required flank"
            counts_key = {"spanned": "spanned", "weakly_spanned": "weak", "ambiguous_flank": "ambiguous", "unspanned": "unspanned"}.get(row["status"], "not_assessed")
            counts[counts_key] += 1
            if counts_key != "not_assessed":
                counts["assessed"] += 1
            locus_rows.append(row)
        rep.update({"loci_assessed": counts["assessed"], "loci_spanned": counts["spanned"], "loci_weakly_spanned": counts["weak"],
                    "loci_ambiguous_flank": counts["ambiguous"], "loci_unspanned": counts["unspanned"], "loci_not_assessed": counts["not_assessed"],
                    "evidence_basis": basis})
        rep["level"], rep["level_reason"] = level_of(rep, cfg)
        if basis == "consistency_only" and rep["level"] != "not_assessed":
            rep["level_reason"] += " (reads that may have built the assembly: consistency, not validation)"
        replicon_rows.append(rep)
    return replicon_rows, locus_rows, stats


def write_table(path, fields, rows, cfg, header_note):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        handle.write(f"# {header_note}; thresholds: " + ", ".join(f"{k}={cfg[k]}" for k in sorted(cfg)) + "\n")
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--paf", required=True, help="long reads mapped to the truth reference (minimap2 --secondary=no), PAF")
    ap.add_argument("--truth", required=True, help="truth.tsv (sequence_id, molecule_type, length)")
    ap.add_argument("--reference", default="", help="reference FASTA (for the duplicated end and flank uniqueness; without it those checks are not_assessed)")
    ap.add_argument("--features", default="", help="truth_features.tsv (insertion sequences, resistance genes); without it no locus is assessed")
    ap.add_argument("--config", default=str(Path(__file__).resolve().parents[1] / "config" / "truth_read_support.tsv"))
    ap.add_argument("--independent-reads", action="store_true", help="the reads were NOT used to build the assembly (a second library or platform)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--loci-out", required=True)
    args = ap.parse_args()
    try:
        cfg = load_thresholds(args.config)
    except ValueError as exc:
        sys.exit(f"ERROR: {exc}")
    if not os.path.isfile(args.paf):
        sys.exit(f"ERROR: PAF not found: {args.paf}")
    truth = read_truth_rows(args.truth)
    reference = read_fasta(args.reference) if args.reference and os.path.isfile(args.reference) else None
    reps, loci, stats = read_guarded('the long-read PAF', build, truth, args.paf, reference, valid_intervals(read_rows(args.features), 'the features table')[0], cfg, args.independent_reads)
    note = "truth_read_support: measured from long reads; advisory, consistency evidence unless the reads are independent"
    write_table(args.out, REPLICON_FIELDS, reps, cfg, note)
    write_table(args.loci_out, LOCUS_FIELDS, loci, cfg, note)
    if stats.get("dropped"):
        print(f"WARNING: {stats['dropped']} malformed PAF row(s) were dropped", file=sys.stderr)


if __name__ == "__main__":
    main()
