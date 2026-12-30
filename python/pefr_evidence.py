#!/usr/bin/env python3
"""
pefr_evidence.py -- the extra evidence of PEFR stage 2: corrected depth, per-junction likelihoods with sequence masks, and cross-isolate recurrence (docs/PEFR.md).

It reads what stage 6 already holds (the reference-free evidence table for which isolates and tools there are, the isolate's contigs and reads, each tool's predicted FASTA and bins) and writes
rows in the evidence table's own format, so pefr_audit.py reads them beside the rest, plus the detail tables behind them. It changes no score and nothing reads it as a ranking.

  prefix.pefr_extra_evidence.tsv   sample, tool, analysis_track, category, metric, value, evidence_source, tool_uses_same_evidence, status   (copy_number, junction_reads, cross_isolate)
  prefix.pefr_depth.tsv            sample, contig, length, gc, depth, corrected_depth, copy_ratio, copy_class, status: every contig's depth corrected for the isolate's GC bias (pefr_depth.py)
  prefix.pefr_junctions.tsv        sample, tool, end_a, end_b, pairs, expected_if_joined, expected_if_not, llr, probability: every candidate junction between record ends (pefr_junctions.py)
  prefix.pefr_masks.tsv            sample, tool, record, start, end, reason, value: where the reads cannot vouch for the prediction (uncovered, low_depth, excess_depth, ambiguous)
  prefix.pefr_cross_isolate.tsv    sample, tool, hashes, recurrence, clusters_sharing, status: the share of the prediction's sketch found in predictions for other independence clusters (pefr_cross.py)

A blank value is "not measured", never zero. The read mapping uses at most REFERENCE_FREE_MAP_MAX_PAIRS read pairs (default 500000) and says so in the isolate rows
(`junction_pairs_used`, `junction_pairs_capped`).

  pefr_evidence.py --results-dir results --data-dir data --sample-sheet samples.tsv --out-prefix results/benchmark
"""
import argparse
import os
import statistics
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pefr_guard import guarded, positive_int, safe_name  # noqa: E402
import copy_number  # noqa: E402
import pefr_composition  # noqa: E402
import pefr_cross  # noqa: E402
import pefr_depth  # noqa: E402
import pefr_junctions  # noqa: E402
import reference_free_checks as checks  # noqa: E402
import reference_free_evidence as rfe  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

EXTRA_SUFFIX = ".pefr_extra_evidence.tsv"
DEPTH_FIELDS = ["sample", "contig", "length", "gc", "depth", "corrected_depth", "copy_ratio", "copy_class", "status"]
JUNCTION_FIELDS = ["sample", "tool", "end_a", "end_b", "pairs", "expected_if_joined", "expected_if_not", "llr", "probability"]
MASK_FIELDS = ["sample", "tool", "record", "start", "end", "reason", "value"]
CROSS_FIELDS = ["sample", "tool", "hashes", "recurrence", "clusters_sharing", "status"]


def fmt(value):
    return "" if value is None or value == "" else (f"{value:.4f}" if isinstance(value, float) else str(value))


def _row(sample, tool, track, category, metric, value, source, status="ok", same=None):
    return rfe.row(sample, tool, track, category, metric, value, source, status, same)


def depth_for_isolate(sample, sample_dir):
    """(detail rows, isolate evidence rows' values, depth result, classes, contig table) for one isolate; empty when it has no contigs."""
    path = Path(sample_dir) / "contigs.fasta"
    if not path.is_file():
        return [], None, None, None
    sequences = checks.read_fasta(str(path))
    headers = copy_number.read_contigs(str(path))
    contigs = {c: {"length": len(sequences.get(c, "")) or headers[c]["length"], "gc": pefr_depth.gc_content(sequences.get(c, "")), "depth": headers[c]["depth"]} for c in headers}
    result = pefr_depth.correct_depth(contigs)
    classes = pefr_depth.copy_classes(result["table"])
    rows = []
    for c in sorted(contigs):
        e = result["table"].get(c)
        rows.append({"sample": sample, "contig": c, "length": contigs[c]["length"], "gc": fmt(contigs[c]["gc"]), "depth": fmt(contigs[c]["depth"]),
                     "corrected_depth": fmt(e["corrected"]) if e else "", "copy_ratio": fmt(e["ratio"]) if e else "",
                     "copy_class": classes["labels"].get(c, "") if e else "", "status": result["status"] if e else "no_depth_in_header"})
    return rows, result, classes, contigs


def bin_depth_rows(sample, tool, track, bins, result, classes):
    """Evidence rows for one prediction: the worst bin's depth spread and class count (a bin is one molecule's claim)."""
    src = "assembler depth, GC-corrected"
    same = rfe.uses("depth_consistency", tool)
    names = ("bin_corrected_depth_cv", "bin_copy_class_count", "bin_median_copy_ratio")
    if not bins or not result or not result["table"]:
        return [_row(sample, tool, track, "copy_number", m, "", src, "no_assembly_depth" if bins else "no_bins", same) for m in names]
    per = [pefr_depth.bin_metrics(members, result["table"], classes["labels"]) for members in bins.values()]
    rows = []
    for m in names:
        good = [(v, s) for p in per for v, s in [p[m]] if v != ""]
        if not good:
            rows.append(_row(sample, tool, track, "copy_number", m, "", src, per[0][m][1], same))
        elif m == "bin_median_copy_ratio":
            rows.append(_row(sample, tool, track, "copy_number", m, statistics.median(v for v, _ in good), src, "ok", same))
        else:
            rows.append(_row(sample, tool, track, "copy_number", m, max(v for v, _ in good), src, "ok", same))
    return rows


def gc_rows(sample, tool, track, bins, contigs, result):
    """Evidence rows for GC consistency inside the prediction's bins (soft evidence; pefr_composition.py)."""
    same = "no"
    src = "GC of the contigs of the isolate's own assembly"
    if not contigs or not result or not result["table"]:
        return [_row(sample, tool, track, "composition", m, "", src, "no_assembly_contigs", same) for m in ("bin_gc_spread_z", "gc_offset_z")]
    return [_row(sample, tool, track, "composition", m, v, src, s, same) for m, (v, s) in pefr_composition.gc_metrics(bins, contigs, result["table"]).items()]


def junction_rows(sample, tool, track, fasta, mate1, mate2, threads, groups):
    """(evidence rows, junction detail rows, mask rows) for one prediction, from the reads mapped onto it."""
    src = "reads mapped with minimap2"
    same = rfe.uses("read_mapping", tool)
    names = ("ends_joined_fraction", "bin_linked_fraction", "masked_fraction", "ambiguous_read_fraction", "junction_pairs_assessed")
    kmer_names = ("kmer_read_completeness",)
    records = checks.read_fasta(str(fasta))
    lengths = {n: len(s) for n, s in records.items()}
    try:
        raw = pefr_junctions.scan(checks.run_minimap2(str(fasta), mate1, mate2, threads), lengths, kmers=Counter())
    except OSError:
        return [_row(sample, tool, track, "junction_reads", m, "", src, "minimap2_not_installed", same) for m in names] + [_row(sample, tool, track, "kmer_support", m, "", src, "minimap2_not_installed", same) for m in kmer_names], [], []
    except RuntimeError:
        return [_row(sample, tool, track, "junction_reads", m, "", src, "mapping_failed", same) for m in names] + [_row(sample, tool, track, "kmer_support", m, "", src, "mapping_failed", same) for m in kmer_names], [], []
    out = pefr_junctions.summarise(raw, lengths, [[r for r in g if r in lengths] for g in groups])
    ev = [_row(sample, tool, track, "junction_reads", m, v, src, s, same) for m, (v, s) in out["metrics"].items()]
    value, status = pefr_composition.completeness(raw["kmers"], records.values())
    ev.append(_row(sample, tool, track, "kmer_support", "kmer_read_completeness", value, "k-mers of the reads that map onto the prediction (internal consistency)", status, same))
    jr = [{"sample": sample, "tool": tool, "end_a": "%s:%s" % j["a"], "end_b": "%s:%s" % j["b"], "pairs": j["pairs"], "expected_if_joined": fmt(j["lambda_true"]),
           "expected_if_not": fmt(j["lambda_null"]), "llr": fmt(j["llr"]), "probability": fmt(j["probability"])} for j in out["junctions"]]
    mr = [{"sample": sample, "tool": tool, **{k: fmt(v) if k == "value" else v for k, v in m.items()}} for m in out["masks"]]
    return ev, jr, mr


def collect(evidence_rows, results_dir, data_dir, sheet, read_pairs, use_reads=True):
    """(extra evidence rows, depth rows, junction rows, mask rows, cross rows)."""
    by_sample = {}
    track = {}
    for r in evidence_rows:
        if r.get("tool"):
            by_sample.setdefault(r["sample"], set()).add(r["tool"])
        track[r.get("sample", "")] = r.get("analysis_track") or "short_read"
    meta = {r.get("sample_id"): r for r in sheet}
    threads = os.environ.get("THREADS") or os.environ.get("PLASBENCH_THREADS") or "4"
    threads = int(threads) if str(threads).isdigit() else 4
    extra, depth_out, junc_out, mask_out, sketches = [], [], [], [], {}
    for sample in sorted(by_sample):
        if not safe_name(sample):
            continue                              # a name such as ../x would be read from outside the data folder
        sample_dir = Path(data_dir) / sample
        tr = track.get(sample, "short_read")
        try:
            detail, result, classes, contigs = depth_for_isolate(sample, sample_dir)
        except (OSError, ValueError, KeyError):
            detail, result, classes, contigs = [], None, None, None
        depth_out += detail
        if result and result["table"]:
            extra += [_row(sample, "", tr, "isolate", "gc_depth_slope", result["slope"], "assembler depth", result["status"], "not_applicable"),
                      _row(sample, "", tr, "isolate", "chromosome_depth_x", result["chromosome_depth"], "assembler depth", result["status"], "not_applicable"),
                      _row(sample, "", tr, "isolate", "copy_classes", classes["k"], "assembler depth", classes["status"], "not_applicable")]
        index = copy_number.build_lookup_index(contigs) if contigs else {}
        pairs = None
        work = tempfile.TemporaryDirectory(prefix="pefr_ev_")
        try:
            reads = checks.find_reads(sample_dir, (meta.get(sample, {}).get("sra_run") or "").strip()) if use_reads and tr == "short_read" else None
            if reads:
                mate1, mate2, pairs = checks.sample_pairs(reads[0], reads[1], read_pairs, work.name)
                extra += [_row(sample, "", tr, "isolate", "junction_pairs_used", pairs, "reads", "ok", "not_applicable"),
                          _row(sample, "", tr, "isolate", "junction_pairs_capped", int(pairs >= read_pairs), "reads", "ok", "not_applicable")]
            for tool in sorted(t for t in by_sample[sample] if safe_name(t)):
                fasta = Path(results_dir) / sample / f"pred_{tool}.plasmid.fasta"
                bins_path = Path(results_dir) / sample / f"pred_{tool}.bins.tsv"
                bins = rfe.resolved_bins(str(bins_path), contigs, index) if contigs and bins_path.is_file() else None
                extra += bin_depth_rows(sample, tool, tr, bins, result, classes)
                extra += gc_rows(sample, tool, tr, bins, contigs, result)
                if not (fasta.is_file() and fasta.stat().st_size):
                    continue
                sketches[(sample, tool)] = pefr_cross.sketch(checks.read_fasta(str(fasta)).values())
                if reads and pairs:
                    groups = [m for m in (bins or {}).values()]
                    ev, jr, mr = junction_rows(sample, tool, tr, fasta, mate1, mate2, threads, groups)
                    extra += ev
                    junc_out += jr
                    mask_out += mr
                else:
                    status = "not_applicable_long_reads" if tr != "short_read" else ("no_reads" if use_reads else "reads_not_used")
                    extra += [_row(sample, tool, tr, "junction_reads", m, "", "reads", status, rfe.uses("read_mapping", tool))
                              for m in ("ends_joined_fraction", "bin_linked_fraction", "masked_fraction", "ambiguous_read_fraction", "junction_pairs_assessed")]
        finally:
            work.cleanup()
    clusters = {s: (meta.get(s, {}).get("bioproject") or meta.get(s, {}).get("source_study") or "").strip() for s in by_sample}
    cross = pefr_cross.recurrence(sketches, clusters)
    cross_out = []
    for (sample, tool), v in sorted(cross.items()):
        tr = track.get(sample, "short_read")
        extra += [_row(sample, tool, tr, "cross_isolate", "recurrence_fraction", v["recurrence"], "predictions for other independence clusters", v["status"], "yes"),
                  _row(sample, tool, tr, "cross_isolate", "clusters_sharing", v["clusters_sharing"] if v["recurrence"] is not None else "", "predictions for other independence clusters", v["status"], "yes")]
        cross_out.append({"sample": sample, "tool": tool, "hashes": v["hashes"], "recurrence": fmt(v["recurrence"]), "clusters_sharing": v["clusters_sharing"], "status": v["status"]})
    return extra, depth_out, junc_out, mask_out, cross_out


def write_all(prefix, extra, depth_rows, junc_rows, mask_rows, cross_rows):
    from evidence_coverage import write_tsv
    Path(prefix).parent.mkdir(parents=True, exist_ok=True)
    write_tsv(prefix + EXTRA_SUFFIX, rfe.FIELDS, extra)
    write_tsv(prefix + ".pefr_depth.tsv", DEPTH_FIELDS, depth_rows)
    write_tsv(prefix + ".pefr_junctions.tsv", JUNCTION_FIELDS, junc_rows)
    write_tsv(prefix + ".pefr_masks.tsv", MASK_FIELDS, mask_rows)
    write_tsv(prefix + ".pefr_cross_isolate.tsv", CROSS_FIELDS, cross_rows)


@guarded
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--sample-sheet", help="for the sequencing run accession and the independence clusters (bioproject, else source_study)")
    parser.add_argument("--evidence", help="benchmark.reference_free_evidence.tsv (default: <results-dir>/benchmark.reference_free_evidence.tsv)")
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark")
    parser.add_argument("--map-pairs", type=int, help="read pairs the mapping may use (default: REFERENCE_FREE_MAP_MAX_PAIRS or 500000)")
    parser.add_argument("--no-reads", action="store_true", help="skip the read mapping (junctions and masks); depth and recurrence still run")
    args = parser.parse_args(argv)
    prefix = args.out_prefix or str(Path(args.results_dir) / "benchmark")
    evidence_path = args.evidence or str(Path(args.results_dir) / "benchmark.reference_free_evidence.tsv")
    if not Path(evidence_path).is_file():
        print(f"pefr_evidence: {evidence_path} does not exist; run stage 6 first", file=sys.stderr)
        return 2
    evidence = read_tsv_rows(evidence_path, missing=list, empty_is_missing=True)
    sheet = read_tsv_rows(args.sample_sheet, missing=list) if args.sample_sheet else []
    pairs = positive_int(args.map_pairs, None) or positive_int(os.environ.get("REFERENCE_FREE_MAP_MAX_PAIRS"), checks.DEFAULT_MAP_PAIRS)
    out = collect(evidence, args.results_dir, args.data_dir, sheet, pairs, not args.no_reads)
    write_all(prefix, *out)
    print(f"pefr_evidence: {len(out[0])} evidence row(s), {len(out[1])} contig(s) corrected, {len(out[2])} junction(s), {len(out[3])} mask interval(s), "
          f"{len(out[4])} sketch(es) -> {prefix}{EXTRA_SUFFIX} (descriptive; not a score)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
