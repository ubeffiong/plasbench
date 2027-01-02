#!/usr/bin/env python3
"""
bin_scorecard.py -- does each predicted plasmid BIN make biological sense? (descriptive; never a score)

Reference-based scoring asks "how accurate was the reconstruction". This asks, for every predicted bin and without any reference, whether its content is what a
self-replicating plasmid would hold and whether its contigs belong together. It reads the same predictions the benchmark scores, or any FASTA you give it, and it
changes no score, rank or recommendation (test/test_bin_scorecard.py enforces that). Three questions, kept apart: reconstruction (can the tool recover plasmids?),
biological validation (this file: do the recovered plasmids make sense?) and benchmarking (how accurately, against a reference?).

Six categories per bin, each with a status: ok, flag (look at it), fail (a chimera or contamination candidate) or not_measured (and why). Nothing is added into a number.

  replicon       replicons found; none is a flag (novel and incomplete plasmids can lack one); two alleles of one type, or two types not known to co-reside, point at a chimera
  mobility       relaxase, mate-pair formation, oriT and MOB-typer's mobility call; a large bin with no mobility genes is flagged (a small one never is)
  maintenance    partition and toxin-antitoxin genes by exact gene name, when a protein annotation exists; a large bin with none is flagged
  contamination  16S or 23S rRNA and universal single-copy markers on the bin's contigs; one is a flag, several a fail. tRNA is not used (plasmids carry tRNA genes)
  depth          read depth of each contig over the chromosome estimate (copy number), length-weighted median and MAD; repeats are left out; a bin whose long contigs split
                 into two depth groups is a fail. Depth is relative to a chromosome ESTIMATE (long contigs in no bin), not absolute
  structure      graph closure, discordant read pairs and low-depth windows of the bin's contigs; GC difference from the chromosome estimate (descriptive, no threshold)

A blank is "not measured", never zero. tool_uses_evidence says whether the tool's own method uses the evidence (config/tool_evidence_use.tsv); a yes means agreement with it
proves little. The thresholds are in config/bin_scorecard_rules.tsv and are UNCALIBRATED; the replicon pairs known to co-reside are in config/replicon_compatibility.tsv.
Summary per bin: no_flags, review (any flag), suspect (any fail) or not_assessed (nothing was measured). Never "pass" or "correct".

Tables (prefix.): bin_scorecard.tsv (one row per bin), bin_checks.tsv (long: bin, category, check, status, value, reason), bin_scorecard_contigs.tsv (per contig),
bin_scorecard.provenance.json. Standard library only; minimap2, prodigal, hmmsearch and the annotation callers are used when installed.

  bin_scorecard.py --scores scores.tsv --tool-status tool_status.tsv --sample-sheet samples.tsv --results-dir results --data-dir data --out-prefix results/benchmark
  bin_scorecard.py --plasmids bins_dir_or.fasta [--assembly contigs.fasta] [--bins bins.tsv] [--reads R1.fq.gz R2.fq.gz] [--graph assembly_graph.gfa] --out-prefix out/mine
"""
import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from itertools import accumulate
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import copy_number  # noqa: E402
import reference_free_checks as checks  # noqa: E402
from reference_free_evidence import callers_of  # noqa: E402
import tool_evidence_use  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import read_tsv_rows, reference_free_samples, sha256  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "config" / "bin_scorecard_rules.tsv"
COMPAT_PATH = ROOT / "config" / "replicon_compatibility.tsv"
OBSERVED_PATH = ROOT / "config" / "replicon_cooccurrence.tsv"      # data-derived pairs from python/replicon_cooccurrence.py
ANNOTATE = Path(__file__).resolve().parent / "annotate_reference.py"

CHECK_FIELDS = ["sample", "tool", "bin_id", "category", "check", "status", "value", "reason", "evidence_source", "tool_uses_evidence"]
WIDE_FIELDS = ["sample", "tool", "bin_id", "n_contigs", "length_bp", "rep_count", "rep_names", "rep_conflict", "mobility_class", "relaxase", "mpf", "orit",
               "size_mobility_mismatch", "maintenance_genes", "rrna_hits", "core_marker_hits", "contamination_flag", "median_cn", "cn_mad", "repeat_masked_contigs",
               "depth_source", "graph_closed", "discordant_share", "low_window_share", "kmer_collapsed_fraction", "kmer_excess_fraction", "gc_difference", "depth_split_ratio", "replicon_status", "mobility_status", "maintenance_status",
               "contamination_status", "depth_status", "structure_status", "checks_measured", "summary", "tool_uses_evidence"]
CONTIG_FIELDS = ["sample", "tool", "bin_id", "contig", "length_bp", "depth", "copy_number", "depth_source", "low_mapq_share", "discordant_share", "low_window_share",
                 "is_loci", "rrna_hits", "core_marker_hits", "repeat_masked"]
FEATURE_FIELDS = ["sample", "tool", "bin_id", "contig", "contig_length", "contig_offset", "feature_type", "label", "source", "start", "end", "strand"]
CATEGORIES = ("replicon", "mobility", "maintenance", "contamination", "depth", "structure")
EVIDENCE_KIND = {"replicon": "replicon_markers", "mobility": "relaxase_markers", "contamination": "rrna_genes", "depth": "read_depth", "structure": "assembly_graph"}
# Gene symbols (lower case, trailing allele numbers removed) of partition and toxin-antitoxin systems. parC, parD and parE are left out: they are also chromosomal topoisomerase genes.
MAINTENANCE_GENES = frozenset("para parb parm stba stbb stbd stbe ccda ccdb hok sok rele relb vapb vapc maze mazf higa higb pemi pemk".split())
CHROMOSOMAL_RRNA = ("16s", "23s")
SUMMARY = ("no_flags", "review", "suspect", "not_assessed")


# ---- rules ------------------------------------------------------------------------------------------------------------------------------------------------

def load_rules(path=RULES_PATH):
    """{parameter: float}. A missing or malformed value is an error: a threshold is never guessed."""
    rules = {}
    for r in read_tsv_rows(path, missing=list):
        rules[r["parameter"]] = float(r["value"])
    return rules


OBSERVED_MIN_PLASMIDS = 20      # a data-derived pair is accepted only when seen on at least this many plasmids ...
OBSERVED_MIN_SHARE = 0.10       # ... and on at least this share of the rarer type's plasmids; listed pairs below this stay "unreviewed". The maintainer chose this rule instead of a pair-by-pair reading.


def load_compatibility(path=COMPAT_PATH, observed=None, min_plasmids=OBSERVED_MIN_PLASMIDS, min_share=OBSERVED_MIN_SHARE):
    """({frozenset({type_a, type_b})} that may co-reside, {types with several alleles allowed}). The curated table is read from `path`; the data-derived pairs of
    python/replicon_cooccurrence.py (kind co_resident_observed) from `observed` (default: config/replicon_cooccurrence.tsv beside the repository, when it exists and `path`
    is the default table, so a test or a user table is never mixed with it unasked)."""
    pairs, multi = set(), set()
    sources = [path]
    if observed is None and Path(path) == COMPAT_PATH:
        observed = OBSERVED_PATH
    if observed and Path(observed).is_file():
        sources.append(observed)
    for source in sources:
        for r in read_tsv_rows(source, missing=list):
            if r.get("kind") == "co_resident_observed":
                try:
                    strong = int(r.get("n_both") or 0) >= min_plasmids and float(r.get("share_of_rarer") or 0) >= min_share
                except ValueError:
                    strong = False
                if strong:
                    pairs.add(frozenset((r["type_a"], r["type_b"])))
            elif r.get("kind") == "co_resident_ok":
                pairs.add(frozenset((r["type_a"], r["type_b"])))
            elif r.get("kind") == "multi_allele_ok":
                multi.add(r["type_a"])
    return pairs, multi


def replicon_parts(label):
    """(type, allele) of a replicon label: IncFII(pCoo)_1_pCoo -> ('IncFII', 'pCoo'); IncX3 -> ('IncX3', '')."""
    label = label.strip()
    base = label.split("(")[0].split("_")[0].strip()
    match = re.search(r"\(([^)]*)\)", label)
    return base, (match.group(1).strip() if match else "")


def gene_symbol(name):
    return re.sub(r"[_-]?\d+$", "", (name or "").strip().lower())


# ---- one bin ----------------------------------------------------------------------------------------------------------------------------------------------

def result(category, check, status, value="", reason=""):
    return {"category": category, "check": check, "status": status, "value": value, "reason": reason}


def check_replicon(labels_by_source, measured, compat, rules=None):
    """labels_by_source: {caller: [replicon labels]}. measured: whether any replicon caller ran. -> (result, names, conflict)"""
    pairs, multi = compat
    if not measured:
        return result("replicon", "replicon", "not_measured", "", "no_replicon_caller_ran"), [], ""
    names = sorted({l for ls in labels_by_source.values() for l in ls})
    types = defaultdict(set)
    for labels in labels_by_source.values():
        per_source = defaultdict(set)
        for label in labels:
            base, allele = replicon_parts(label)
            if base:
                types.setdefault(base, set())
                if allele:
                    per_source[base].add(allele)
        for base, alleles in per_source.items():
            if len(alleles) >= 2 and base not in multi:
                return result("replicon", "replicon", "fail", len(names), "incompatible_replicons"), names, f"{base}:{'+'.join(sorted(alleles))}"
    kinds = sorted(types)
    if not kinds:
        return result("replicon", "replicon", "flag", 0, "no_replicon"), names, ""
    unreviewed = [f"{a}+{b}" for i, a in enumerate(kinds) for b in kinds[i + 1:] if frozenset((a, b)) not in pairs]
    if unreviewed:
        return result("replicon", "replicon", "flag", len(kinds), "multiple_replicon_types_unreviewed"), names, ";".join(unreviewed)
    return result("replicon", "replicon", "ok", len(kinds)), names, ""


def check_mobility(features, mob_ran, length, has_replicon, maintenance, rules):
    """features: this bin's rows of type mob, mpf, orit, mobility. -> (result, class, relaxase, mpf, orit, mismatch)"""
    if not mob_ran:
        return result("mobility", "mobility", "not_measured", "", "mob_typer_not_run"), "", "", "", "", ""
    take = lambda kind: sorted({f["label"] for f in features if f.get("feature_type") == kind and f.get("label") not in ("", "-")})
    relaxase, mpf, orit, klass = take("mob"), take("mpf"), take("orit"), take("mobility")
    klass = klass[0].lower() if klass else ""
    large = length >= rules["large_bin_bp"]
    mismatch = ""
    if large and not relaxase and not mpf:
        mismatch = "large_without_mobility"
        if not has_replicon and not maintenance:
            mismatch = "large_without_machinery"
    status = "flag" if mismatch else "ok"
    return (result("mobility", "mobility", status, klass or ("mobility_genes" if relaxase or mpf else "none"), mismatch),
            klass, ";".join(relaxase), ";".join(mpf), ";".join(orit), mismatch)


def check_maintenance(genes, length, rules):
    """genes: set of gene symbols from a protein annotation, or None when there is none. -> (result, found)"""
    if genes is None:
        return result("maintenance", "maintenance", "not_measured", "", "no_protein_annotation"), []
    found = sorted({g for g in genes if g in MAINTENANCE_GENES})
    if not found and length >= rules["large_bin_bp"]:
        return result("maintenance", "maintenance", "flag", 0, "large_without_maintenance"), found
    return result("maintenance", "maintenance", "ok", len(found)), found


def check_contamination(rrna, markers, markers_measured, rrna_measured, length, rules):
    """rrna: 16S/23S gene labels on the bin; markers: distinct universal markers. -> (result, n_rrna, n_markers)"""
    markers_measured = markers_measured and length >= rules["min_marker_bin_bp"]
    hits = len(rrna) + (len(markers) if markers_measured else 0)
    if hits >= rules["fail_distinct_hits"]:
        return result("contamination", "chromosomal_markers", "fail", hits, "several_chromosomal_markers"), len(rrna), len(markers) if markers_measured else ""
    if hits:
        return result("contamination", "chromosomal_markers", "flag", hits, "one_chromosomal_marker"), len(rrna), len(markers) if markers_measured else ""
    if rrna_measured and markers_measured:
        return result("contamination", "chromosomal_markers", "ok", 0), 0, 0
    why = [n for n, ok in (("rrna_not_measured", rrna_measured), ("markers_not_measured", markers_measured)) if not ok]
    return (result("contamination", "chromosomal_markers", "not_measured", "", "+".join(why)), 0 if rrna_measured else "", 0 if markers_measured else "")


def weighted_median(pairs):
    return copy_number.weighted_median(pairs)


def split_groups(points, rules):
    """The largest ratio between the median copy numbers of a lower and an upper group of (cn, length) points, or None. Each group must hold bimodal_min_group_bp."""
    points = sorted(points)
    best = None
    for i in range(1, len(points)):
        lo, hi = points[:i], points[i:]
        if sum(w for _, w in lo) < rules["bimodal_min_group_bp"] or sum(w for _, w in hi) < rules["bimodal_min_group_bp"]:
            continue
        a, b = weighted_median(lo), weighted_median(hi)
        if a and a > 0:
            ratio = b / a
            best = ratio if best is None or ratio > best else best
    return best


def contig_is_repeat(contig, rules):
    return contig["length"] < rules["short_contig_bp"] and (contig.get("is_loci", 0) > 0 or (contig.get("low_mapq_share") or 0) >= rules["repeat_lowmapq_share"])


def check_depth(contigs, chromosome_depth, depth_source, rules):
    """contigs: [{id, length, depth, low_mapq_share, is_loci}] of the bin. -> (result, median_cn, mad, masked ids)"""
    have = [c for c in contigs if c.get("depth") is not None and c["length"]]
    if not have:
        return result("depth", "copy_number_spread", "not_measured", "", "contigs_not_in_mapped_assembly" if depth_source else "no_depth"), "", "", []
    if not chromosome_depth:
        return result("depth", "copy_number_spread", "not_measured", "", "no_chromosome_estimate"), "", "", []
    masked = [c["id"] for c in have if contig_is_repeat(c, rules)]
    kept = [c for c in have if c["id"] not in masked] or have
    points = [(c["depth"] / chromosome_depth, c["length"]) for c in kept]
    median = weighted_median(points)
    mad = weighted_median([(abs(v - median), w) for v, w in points])
    ratio = split_groups(points, rules) if len(points) >= 2 else None
    if ratio is not None and ratio >= rules["bimodal_ratio"]:
        return {**result("depth", "copy_number_spread", "fail", round(ratio, 3), "bimodal_depth"), "_ratio": ratio}, median, mad, masked
    return {**result("depth", "copy_number_spread", "ok", round(median, 3), "single_contig" if len(points) == 1 else ""), "_ratio": ratio}, median, mad, masked


def check_structure(contigs, closed, rules, kmer=None):
    """-> (result, discordant share, low-window share). closed: True, False or None (no graph). kmer: {metric: (value, status)} of reference_free_checks.kmer_metrics for this bin, or None."""
    pairs = sum(c.get("pairs", 0) for c in contigs)
    windows = sum(c.get("windows", 0) for c in contigs)
    discordant = sum(c.get("discordant", 0) for c in contigs) / pairs if pairs else ""
    low = sum(c.get("low_windows", 0) for c in contigs) / windows if windows else ""
    notes = []
    if discordant != "" and discordant >= rules["discordant_flag"]:
        notes.append("discordant_pairs")
    if low != "" and low >= rules["low_window_flag"]:
        notes.append("low_depth_windows")
    values = {m: v for m, (v, status) in (kmer or {}).items() if status == "ok" and v != ""}
    if values.get("kmer_collapsed_fraction", 0) >= rules["kmer_collapsed_flag"]:
        notes.append("kmer_collapsed")
    if values.get("kmer_excess_fraction", 0) >= rules["kmer_excess_flag"]:
        notes.append("kmer_excess")
    if notes:
        return result("structure", "reads_and_graph", "flag", "", "+".join(notes)), discordant, low
    if discordant == "" and low == "" and closed is None and not values:
        return result("structure", "reads_and_graph", "not_measured", "", "no_reads_and_no_graph"), "", ""
    return result("structure", "reads_and_graph", "ok", "", "" if closed is not False else "open_graph_ends"), discordant, low


def summarise(results):
    statuses = [r["status"] for r in results]
    if "fail" in statuses:
        return "suspect"
    if "flag" in statuses:
        return "review"
    return "no_flags" if "ok" in statuses else "not_assessed"


def _pos(value):
    """A coordinate as a number (an integer when it is one); a blank or unreadable value stays blank, never 0."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return ""
    return int(n) if n == int(n) else n


def bin_feature_rows(unit, ev):
    """One row per annotated feature of a bin, with where it lies: the contig, the contig's offset in the bin (contigs laid end to end, longest first), and start and end on the contig.
    Only features the annotators gave coordinates to are here (replicons, mobility and conjugation genes, oriT, rRNA, resistance, insertion sequences); the maintenance genes come from a
    protein table without coordinates and are not. A bin without annotation has no rows: a blank is not 'no features'."""
    if ev.features is None:
        return []
    members = sorted((m for m in unit["members"] if m in ev.sequences), key=lambda m: (-len(ev.sequences[m]), m))
    rows, offset = [], 0
    for m in members:
        for f in sorted(ev.features.get(m, []), key=lambda f: (_pos(f.get("start")) if _pos(f.get("start")) != "" else -1, str(f.get("label", "")))):
            rows.append({"sample": unit["sample"], "tool": unit["tool"], "bin_id": unit["bin_id"], "contig": m, "contig_length": len(ev.sequences[m]), "contig_offset": offset,
                         "feature_type": f.get("feature_type", ""), "label": f.get("label", ""), "source": f.get("source", ""),
                         "start": _pos(f.get("start")), "end": _pos(f.get("end")), "strand": f.get("strand", "") or ""})
        offset += len(ev.sequences[m])
    return rows


def score_bin(unit, ev, rules, compat):
    """(wide row, long rows, contig rows) for one bin. unit: {"sample", "tool", "bin_id", "members": [keys]}. ev: an Evidence (below)."""
    members = [m for m in unit["members"] if m in ev.sequences]
    length = sum(len(ev.sequences[m]) for m in members)
    feats = [f for m in members for f in ev.features.get(m, [])] if ev.features is not None else []
    rep_sources = defaultdict(list)
    for f in feats:
        if f.get("feature_type") == "replicon":
            rep_sources[f.get("source", "")].append(f["label"])
    rep, names, conflict = check_replicon(rep_sources, ev.replicon_measured(), ev.compat or compat, rules)
    keys = members + [unit["bin_id"]]
    # Annotated means the protein table has rows for the bin or its contigs; a bin the table never mentions was not annotated, which is not the same as having no genes.
    genes = {gene_symbol(g) for m in keys for g in ev.proteins.get(m, ())} if ev.proteins is not None and any(m in ev.proteins for m in keys) else None
    maint, found = check_maintenance(genes, length, rules)
    mob, klass, relaxase, mpf, orit, mismatch = check_mobility([f for f in feats if f.get("feature_type") in ("mob", "mpf", "orit", "mobility")], ev.mob_ran(), length,
                                                              bool(names), found, rules)
    rrna = [f["label"] for f in feats if f.get("feature_type") in ("rRNA", "rrna") and any(k in f["label"].lower() for k in CHROMOSOMAL_RRNA)]
    markers = set().union(*(ev.core.get(m, set()) for m in members)) if ev.core is not None else set()
    cont, n_rrna, n_markers = check_contamination(rrna, markers, ev.core is not None, ev.rrna_measured(), length, rules)
    contigs = [ev.contig_row(m, rules) for m in members]
    dep, median, mad, masked = check_depth([{"id": c["contig"], "length": c["length_bp"], "depth": c["depth"], "low_mapq_share": c["low_mapq_share"], "is_loci": c["is_loci"]}
                                            for c in contigs if c["depth"] is not None], ev.chromosome_depth, ev.depth_source, rules)
    closed = ev.closed(members)
    ratio = dep.pop("_ratio", None)
    kmer = ev.kmer.get((unit["tool"], unit["bin_id"]))
    stru, discordant, low = check_structure([ev.depth.get(m, {}) for m in members] if ev.depth else [], closed, rules, kmer)
    gc = ev.gc_difference(members)
    results = [rep, mob, maint, cont, dep, stru]
    use = lambda cat: tool_evidence_use.circular(unit["tool"], EVIDENCE_KIND[cat], ev.declarations) if unit["tool"] and cat in EVIDENCE_KIND else "unknown"
    longs = [{"sample": unit["sample"], "tool": unit["tool"], "bin_id": unit["bin_id"], **r, "evidence_source": ev.source_of(r["category"]),
              "tool_uses_evidence": use(r["category"])} for r in results]
    summary = summarise(results)
    for c in contigs:
        c.update(sample=unit["sample"], tool=unit["tool"], bin_id=unit["bin_id"], repeat_masked="yes" if c["contig"] in masked else "")
    wide = {"sample": unit["sample"], "tool": unit["tool"], "bin_id": unit["bin_id"], "n_contigs": len(members), "length_bp": length,
            "rep_count": rep["value"], "rep_names": ";".join(names), "rep_conflict": conflict, "mobility_class": klass, "relaxase": relaxase, "mpf": mpf, "orit": orit,
            "size_mobility_mismatch": mismatch, "maintenance_genes": ";".join(found), "rrna_hits": n_rrna, "core_marker_hits": n_markers,
            "contamination_flag": cont["reason"] if cont["status"] in ("flag", "fail") else "", "median_cn": _num(median), "cn_mad": _num(mad),
            "repeat_masked_contigs": ";".join(masked), "depth_source": ev.depth_source, "graph_closed": "" if closed is None else ("yes" if closed else "no"),
            "discordant_share": _num(discordant), "low_window_share": _num(low),
            "kmer_collapsed_fraction": _num((kmer or {}).get("kmer_collapsed_fraction", ("", ""))[0]), "kmer_excess_fraction": _num((kmer or {}).get("kmer_excess_fraction", ("", ""))[0]),
            "gc_difference": _num(gc), "depth_split_ratio": _num(ratio),
            "replicon_status": rep["status"], "mobility_status": mob["status"], "maintenance_status": maint["status"], "contamination_status": cont["status"],
            "depth_status": dep["status"], "structure_status": stru["status"], "checks_measured": sum(1 for r in results if r["status"] != "not_measured"), "summary": summary,
            "tool_uses_evidence": "|".join(f"{c}={use(c)}" for c in EVIDENCE_KIND)}
    return wide, longs, contigs


def _num(value):
    return "" if value is None or value == "" else (f"{value:.4f}" if isinstance(value, float) else value)


# ---- the evidence of one isolate or one set of FASTA files -----------------------------------------------------------------------------------------------------

class Evidence:
    """What was observed for the sequences of the bins of one isolate. Everything is optional: None or empty means "not measured"."""

    def __init__(self, sequences, features=None, callers=None, core=None, proteins=None, depth=None, header_depth=None, depth_source="", chromosome_depth=None,
                 chromosome_gc=None, graph=None, compat=None, declarations=None, maintenance_source="", kmer=None):
        self.sequences = sequences
        self.features = features          # {key: [feature rows]} or None when no annotation ran
        self.callers = callers or {}      # {caller: status}
        self.core = core                  # {key: set(markers)} or None
        self.proteins = proteins          # {key: set(gene symbols)} or None
        self.depth = depth                # {key: {"depth", "low_mapq_share", "pairs", "discordant", "windows", "low_windows"}} or None
        self.header_depth = header_depth or {}
        self.depth_source = depth_source
        self.chromosome_depth = chromosome_depth
        self.chromosome_gc = chromosome_gc
        self.graph = graph
        self.compat = compat
        self.declarations = declarations if declarations is not None else tool_evidence_use.load()
        self.maintenance_source = maintenance_source or "protein annotation (exact gene names)"
        self.kmer = kmer or {}            # {(tool, bin_id): {metric: (value, status)}} from bin_kmer_metrics

    def replicon_measured(self):
        return any(i == "ok" for n, i in self.callers.items() if n == "mob_typer" or n.startswith("abricate_replicon"))

    def mob_ran(self):
        return self.callers.get("mob_typer") == "ok"

    def rrna_measured(self):
        return self.callers.get("barrnap") == "ok"

    def source_of(self, category):
        return {"replicon": "mob_typer and abricate (PlasmidFinder)", "mobility": "mob_typer", "maintenance": self.maintenance_source,
                "contamination": "barrnap and prodigal + hmmsearch (CheckM markers)", "depth": self.depth_source or "none", "structure": "read mapping, k-mer support and assembly graph"}[category]

    def contig_row(self, key, rules):
        info = (self.depth or {}).get(key, {})
        depth = info.get("depth") if info else self.header_depth.get(key)
        feats = (self.features or {}).get(key, [])
        chrom = self.chromosome_depth
        return {"contig": key, "length_bp": len(self.sequences[key]), "depth": depth, "copy_number": _num(depth / chrom) if depth is not None and chrom else "",
                "depth_source": self.depth_source if depth is not None else "", "low_mapq_share": info.get("low_mapq_share") if info else None,
                "discordant_share": _num(info["discordant"] / info["pairs"]) if info and info.get("pairs") else "",
                "low_window_share": _num(info["low_windows"] / info["windows"]) if info and info.get("windows") else "",
                "is_loci": sum(1 for f in feats if f.get("feature_type") in ("insertion_sequence", "transposase")),
                "rrna_hits": sum(1 for f in feats if f.get("feature_type") in ("rRNA", "rrna") and any(k in f["label"].lower() for k in CHROMOSOMAL_RRNA)),
                "core_marker_hits": len((self.core or {}).get(key, ())) if self.core is not None else ""}

    def closed(self, members):
        """True when every end of every contig of the bin has a link inside the bin, False when one does not, None without a graph or when the names do not match."""
        if self.graph is None:
            return None
        segments, links = self.graph
        names = {s.split()[0]: s for s in segments}
        found = {names.get(copy_number.normalise_id(m)) or names.get(m) for m in members}
        found.discard(None)
        if not members or len(found) * 2 <= len(members):
            return None
        linked = {end for a, b in links if a[0] in found and b[0] in found for end in (a, b)}
        return not ({(m, e) for m in found for e in ("h", "t")} - linked)

    def gc_difference(self, members):
        seq = "".join(self.sequences[m] for m in members).upper()
        if not seq or self.chromosome_gc is None:
            return None
        return (seq.count("G") + seq.count("C")) / len(seq) - self.chromosome_gc


def gc_content(sequences):
    seq = "".join(sequences).upper()
    return (seq.count("G") + seq.count("C")) / len(seq) if seq else None


# ---- reads ---------------------------------------------------------------------------------------------------------------------------------------------

def sam_contig_stats(lines, lengths):
    """Per record from SAM lines: depth (median over windows), the share of reads under the mapping-quality cutoff, pair and window counts. Only primary alignments count;
    a read under checks.MIN_MAPQ adds no depth and counts as multi-mapped. Depth is the median of the window means, so a short insertion does not move it."""
    diff = {n: [0] * (l + 1) for n, l in lengths.items()}
    reads, ambiguous, pairs, discordant = defaultdict(int), defaultdict(int), defaultdict(int), defaultdict(int)
    for line in lines:
        if not line or line[0] == "@":
            continue
        f = line.split("\t", 9)
        if len(f) < 9:
            continue
        flag, name = int(f[1]), f[2]
        if flag & 0x904 or name not in diff:
            continue
        reads[name] += 1
        if flag & 1 and not flag & 8 and (f[6] == "=" or f[6] == name):
            pairs[name] += 1
            discordant[name] += not flag & 2
        if int(f[4]) < checks.MIN_MAPQ:
            ambiguous[name] += 1
            continue
        span = sum(int(n) for n, op in checks._CIGAR.findall(f[5]) if op in "MDN=X")
        start = int(f[3]) - 1
        end = min(start + span, lengths[name])
        if span and 0 <= start < end:
            diff[name][start] += 1
            diff[name][end] -= 1
    out = {}
    for name, length in lengths.items():
        if not reads[name]:
            continue
        per_base = list(accumulate(diff[name]))[:-1]
        count = max(1, length // checks.WINDOW)
        means = [sum(per_base[i * checks.WINDOW:(length if i == count - 1 else (i + 1) * checks.WINDOW)]) / ((length if i == count - 1 else (i + 1) * checks.WINDOW) - i * checks.WINDOW)
                 for i in range(count)]
        median = statistics.median(means)
        low = sum(1 for m in means if m < checks.LOW_WINDOW * median) if median >= 2 and count >= 2 else 0
        out[name] = {"depth": median, "low_mapq_share": ambiguous[name] / reads[name], "pairs": pairs[name], "discordant": discordant[name],
                     "windows": count if median >= 2 and count >= 2 else 0, "low_windows": low}
    return out


LONG_PRESETS = ("map-ont", "map-hifi", "map-pb", "lr:hq")
DEFAULT_LONG_READS = 200_000


def sample_long_reads(path, max_reads, out_dir):
    """The first max_reads reads of a FASTQ (plain or gzip) written as plain FASTQ in out_dir; (path, reads written)."""
    out, written = Path(out_dir) / "long_reads.fastq", 0
    with checks._open_text(path) as source, open(out, "w", encoding="utf-8") as sink:
        while written < max_reads:
            record = [source.readline() for _ in range(4)]
            if not record[0] or not record[1].strip():
                break
            sink.writelines(record)
            written += 1
    return out, written


def run_minimap2_long(fasta, reads, preset, threads):
    """The SAM lines of long reads mapped onto the FASTA with the given minimap2 preset. Raises OSError when minimap2 is missing and RuntimeError when it fails. Replaced by the tests."""
    process = subprocess.Popen(["minimap2", "-ax", preset, "--secondary=no", "-t", str(max(1, int(threads))), str(fasta), str(reads)],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
    for line in process.stdout:
        yield line
    if process.wait():
        raise RuntimeError(f"minimap2 exited {process.returncode}")


def bin_kmer_metrics(tool_units, sequences, mate1, max_reads):
    """{(tool, bin_id): {metric: (value, status)}}: the k-mer collapse and excess of reference_free_checks.kmer_metrics, per bin instead of per prediction. Only the k-mers of the bins
    are counted in the reads, so memory follows the bins and not the reads; a bin larger than MAX_PREDICTED_BASES is left out with the reason."""
    wanted, universe = {}, {}
    for tool, bins in tool_units.items():
        for bin_id, members in bins.items():
            records = {m: sequences[m] for m in members if m in sequences}
            if sum(len(s) for s in records.values()) > checks.MAX_PREDICTED_BASES:
                wanted[(tool, bin_id)] = None
                continue
            wanted[(tool, bin_id)] = checks.prediction_kmers(records)
            universe.update(dict.fromkeys(wanted[(tool, bin_id)], 0))
    counts = checks.count_reads(checks.read_sequences(mate1, max_reads), universe) if universe else {}
    return {key: ({m: ("", "prediction_too_large") for m in checks.KMER_SUPPORT} if kmers is None else checks.kmer_metrics(kmers, counts)) for key, kmers in wanted.items()}


def chromosome_estimate(depths, lengths, binned, minimum):
    """Length-weighted median depth of the contigs of at least `minimum` bp that are in no bin (python/copy_number.py does the same on assembly headers), or None."""
    pairs = [(depths[c], lengths[c]) for c in depths if c not in binned and lengths.get(c, 0) >= minimum and depths[c] is not None]
    return weighted_median(pairs)


# ---- annotation ---------------------------------------------------------------------------------------------------------------------------------------

def conjscan_available():
    """True when MacSyFinder is installed (MACSYFINDER=/full/path or on PATH)."""
    given = os.environ.get("MACSYFINDER", "").strip()
    return bool(given and Path(given).is_file()) or shutil.which("macsyfinder") is not None


def annotate(fasta, workdir, threads=4):
    """(feature rows, provenance dict) from annotate_reference.py with the extended MOB-typer columns, or ([], {"error": ...}). Replaced by the tests."""
    out, provenance = Path(workdir) / "features.tsv", Path(workdir) / "provenance.json"
    command = [sys.executable, str(ANNOTATE), "--reference", str(fasta), "--out", str(out), "--provenance", str(provenance), "--isescan-scope", "all", "--cache-dir", "",
               "--mob-extended", "--threads", str(threads)]
    env = dict(os.environ)
    if shutil.which("isescan.py") or shutil.which("isescan"):
        # The scorecard asks for the IS search over all contigs (--isescan-scope all) to mask repeats, but the annotator leaves ISEScan off unless told; switch it on when it is
        # installed, and BIN_SCORECARD_ISESCAN=0 keeps it off (it takes minutes per isolate).
        if env.get("BIN_SCORECARD_ISESCAN", "1") != "0":
            env.setdefault("ANNOTATE_WITH_ISESCAN", "1")
    if conjscan_available() and env.get("ANNOTATE_WITH_CONJSCAN") != "0":
        # CONJScan's plasmid models give conjugation systems by system, not by gene-name text; opt-in in the annotator, so it is switched on here only when MacSyFinder is installed.
        command.append("--conjscan-plasmids")
        env["ANNOTATE_WITH_CONJSCAN"] = "1"
    try:
        done = subprocess.run(command, capture_output=True, text=True, env=env, timeout=int(os.environ.get("REFERENCE_FREE_ANNOTATION_TIMEOUT", "3600")))
    except (OSError, subprocess.TimeoutExpired) as error:
        return [], {"error": str(error)}
    if done.returncode or not provenance.is_file():
        return [], {"error": (done.stderr or done.stdout)[-300:]}
    features = read_tsv_rows(out, comments=False, missing=list) if out.is_file() else []
    return features, json.loads(provenance.read_text(encoding="utf-8"))


def core_markers(fasta, work, threads=4):
    """({record: set(markers)}, status). Replaced by the tests."""
    hmm = checks.default_core_hmm()
    if hmm is None:
        return None, "marker_hmm_not_found"
    try:
        hits = checks.run_core_genes(fasta, hmm, work, threads)
    except OSError:
        return None, "prodigal_or_hmmsearch_not_installed"
    except RuntimeError:
        return None, "core_gene_search_failed"
    found = defaultdict(set)
    for protein, marker in hits:
        found[protein.rsplit("_", 1)[0]].add(marker)
    return found, "ok"


def maintenance_markers(sequences, threads=4):
    """({record: set(symbols)}, status) from the Pfam family search of python/maintenance_hmm.py, or (None, why). Replaced by the tests."""
    import maintenance_hmm
    if maintenance_hmm.default_hmm() is None:
        return None, "maintenance_hmm_not_found"
    with tempfile.TemporaryDirectory(prefix="binqc_maint_") as work:
        fasta = Path(work) / "bins.fasta"
        fasta.write_text("".join(f">{k}\n{s}\n" for k, s in sequences.items()), encoding="utf-8")
        return maintenance_hmm.search(fasta, workdir=work, threads=threads)


TOOL_VERSIONS = {}      # caller name -> {status, version, database}, collected from the annotation runs of this process and written to the provenance file


def remember_versions(provenance):
    """Keep what each caller reported about itself (status, version, database) for the provenance file. The first record of a caller with a version wins; a blank is never invented."""
    for name, info in callers_of(provenance).items():
        if not isinstance(info, dict):
            continue
        keep = {k: str(info[k]) for k in ("status", "version", "database") if str(info.get(k, "")).strip() != ""}
        if info.get("status") == "not_evaluated" and str(info.get("reason", "")).strip():
            keep["reason"] = str(info["reason"]).strip()[:300]      # why it did not run: a program that is not switched on is not a program that found nothing
        if keep and (name not in TOOL_VERSIONS or ("version" in keep and "version" not in TOOL_VERSIONS[name])):
            TOOL_VERSIONS[name] = keep


PROGRAM_VERSION_FLAGS = {"prodigal": ("-v",), "hmmsearch": ("-h",), "minimap2": ("--version",)}


def program_version(name):
    """The version a program reports, or 'unreported' (never an error message taken for a version: prodigal rejects --version and hmmsearch has no such option)."""
    import subprocess
    if not shutil.which(name):
        return "not installed"
    for flag in PROGRAM_VERSION_FLAGS.get(name, ("--version", "-v", "-h")):
        try:
            done = subprocess.run([name, flag], text=True, capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            continue
        for line in ((done.stdout or "") + "\n" + (done.stderr or "")).splitlines():
            if re.search(r"\d+\.\d+", line) and "option" not in line.lower() and "usage" not in line.lower():
                return line.strip().lstrip("# ").strip()
    return "unreported"


def observed_versions(extra_tools=("minimap2", "prodigal", "hmmsearch")):
    """{caller: {...}} for the provenance file: the annotation callers that ran plus the three programs of the evidence steps, 'unreported' when a program is not installed."""
    out = {k: dict(v) for k, v in sorted(TOOL_VERSIONS.items())}
    for name in extra_tools:
        out.setdefault(name, {"version": program_version(name)})
    return out


_COMPLEMENT = str.maketrans("ACGTacgtN", "TGCAtgcaN")


def sequence_index(assembly):
    """{upper-case sequence: contig id} of the shared assembly, for matching a tool's records to contigs by sequence. A sequence shared by two contigs keeps the first id."""
    index = {}
    for name, seq in sorted((assembly or {}).items()):
        index.setdefault(seq.upper(), name)
    return index


def assembly_contig_of(sequence, index):
    """The assembly contig whose sequence equals this record on either strand, else None. Whole-sequence identity only: a record that is part of a contig or several merged is not matched."""
    upper = sequence.upper()
    return index.get(upper) or index.get(upper.translate(_COMPLEMENT)[::-1])


def map_own_records(sequences, assembly, reads, long_reads, long_preset, threads):
    """Read depth for the records that are not contigs of the shared assembly (an assembler's own contigs, merged or trimmed records): the reads are mapped onto those records alone,
    so they do not compete with the assembly for reads. -> ({record: stats}, source text) or ({}, '')."""
    own = {k: s for k, s in sequences.items() if k not in (assembly or {})}
    if not own or not (reads or long_reads):
        return {}, ""
    names = {f"r{i}": k for i, k in enumerate(sorted(own))}
    lengths = {n: len(own[k]) for n, k in names.items()}
    try:
        with tempfile.TemporaryDirectory(prefix="binqc_own_") as tmp:
            fasta = Path(tmp) / "own.fasta"
            fasta.write_text("".join(f">{n}\n{own[k]}\n" for n, k in names.items()), encoding="utf-8")
            if long_reads:
                sample_file, count = sample_long_reads(long_reads, int(os.environ.get("BIN_SCORECARD_LONG_READS", DEFAULT_LONG_READS)), tmp)
                if not count:
                    return {}, ""
                stats = sam_contig_stats(run_minimap2_long(fasta, sample_file, long_preset, threads), lengths)
            else:
                mate1, mate2, pairs = checks.sample_pairs(reads[0], reads[1], int(os.environ.get("REFERENCE_FREE_MAP_MAX_PAIRS", checks.DEFAULT_MAP_PAIRS)), tmp)
                if not pairs:
                    return {}, ""
                stats = sam_contig_stats(checks.run_minimap2(fasta, mate1, mate2, threads), lengths)
    except (OSError, RuntimeError):
        return {}, ""
    return {names[n]: v for n, v in stats.items()}, "the tool's own records, with the reads mapped onto them alone"


def observe(sequences, with_annotation=True, with_core=True, workdir=None, threads=4):
    """(features by record, callers, core by record) for the given {record: sequence}. A record without a hit is an empty list or set; a step that did not run is None."""
    with tempfile.TemporaryDirectory(prefix="binqc_") as tmp:
        work = Path(workdir or tmp)
        fasta = work / "bins.fasta"
        fasta.write_text("".join(f">{k}\n{s}\n" for k, s in sequences.items()), encoding="utf-8")
        features = callers = core = None
        if with_annotation:
            rows, provenance = annotate(fasta, str(work), threads)
            if "error" not in provenance:
                remember_versions(provenance)
                callers = {n: i.get("status", "") for n, i in callers_of(provenance).items() if isinstance(i, dict)}
                features = defaultdict(list)
                for r in rows:
                    features[r["sequence_id"]].append(r)
        if with_core:
            core, _ = core_markers(fasta, str(work), threads)
            if core is not None:
                core = {k: core.get(k, set()) for k in sequences}
    return features, callers or {}, core


# ---- units and drivers --------------------------------------------------------------------------------------------------------------------------------

def read_fasta_dict(path):
    return checks.read_fasta(path)


def duplicate_ids(path):
    """Record ids that appear more than once in a FASTA (the dictionary reader would keep only the last)."""
    seen, repeated = set(), []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(">"):
                name = line[1:].split()[0] if line[1:].split() else ""
                if name in seen and name not in repeated:
                    repeated.append(name)
                seen.add(name)
    return repeated


def read_proteins(path):
    """{record: set of gene symbols} from an annotate_proteins.py table (sequence_id, gene), or None."""
    if not path or not Path(path).is_file():
        return None
    genes = defaultdict(set)
    for r in read_tsv_rows(path, comments=False, missing=list):
        if r.get("sequence_id"):
            genes[r["sequence_id"]]                      # every annotated sequence is recorded, with or without a gene symbol
            if r.get("gene"):
                genes[r["sequence_id"]].add(r["gene"])
    return genes


def build_isolate(sample, tool_units, sequences_of, assembly, graph, reads, rules, compat, proteins=None, with_annotation=True, with_core=True, threads=4, track="short_read",
                  header_depths=None, long_reads=None, long_preset="map-ont", feature_rows=None):
    """Score the bins of one isolate. tool_units: {tool: {bin_id: [record keys]}}; sequences_of: {key: sequence} for every key; assembly: {contig: sequence} or None;
    reads: (mate1, mate2) or None. long_reads: a long-read FASTQ path or None; it replaces the short reads for depth (the pair and k-mer checks need short reads and stay blank).
    -> (wide rows, long rows, contig rows)."""
    keys = sorted({k for bins in tool_units.values() for ks in bins.values() for k in ks if k in sequences_of})
    sequences = {k: sequences_of[k] for k in keys}
    features, callers, core = observe(sequences, with_annotation, with_core, threads=threads) if sequences else (None, {}, None)
    maintenance_source = ""
    if with_annotation and sequences:
        # No Bakta or Prokka table for a record: fall back to the Pfam family search (python/maintenance_hmm.py) when its HMMs are installed.
        found, _ = maintenance_markers({k: s for k, s in sequences.items() if not (proteins and k in proteins)}, threads)
        if found is not None:
            proteins = dict(proteins or {})
            for k in sequences:
                if k not in proteins:
                    proteins[k] = set(found.get(k, ()))
            maintenance_source = "protein annotation (exact gene names), else Pfam family search (domain-level, see config/maintenance_families.tsv)"
    lengths = {c: len(s) for c, s in (assembly or {}).items()}
    depth, source, chromosome, kmer = None, "", None, {}
    header = dict(header_depths or {})
    if assembly and long_reads:
        try:
            with tempfile.TemporaryDirectory(prefix="binqc_long_") as tmp:
                fasta = Path(tmp) / "assembly.fasta"
                fasta.write_text("".join(f">{c}\n{s}\n" for c, s in assembly.items()), encoding="utf-8")
                sample_file, count = sample_long_reads(long_reads, int(os.environ.get("BIN_SCORECARD_LONG_READS", DEFAULT_LONG_READS)), tmp)
                if count:
                    depth = sam_contig_stats(run_minimap2_long(fasta, sample_file, long_preset, threads), lengths)
                    source = f"long reads mapped with minimap2 -x {long_preset} (median of window means, mapping quality filtered)"
        except (OSError, RuntimeError):
            depth, source = None, ""
    elif assembly and reads and track == "short_read":
        try:
            with tempfile.TemporaryDirectory(prefix="binqc_reads_") as tmp:
                fasta = Path(tmp) / "assembly.fasta"
                fasta.write_text("".join(f">{c}\n{s}\n" for c, s in assembly.items()), encoding="utf-8")
                mate1, mate2, pairs = checks.sample_pairs(reads[0], reads[1], int(os.environ.get("REFERENCE_FREE_MAP_MAX_PAIRS", checks.DEFAULT_MAP_PAIRS)), tmp)
                if pairs:
                    depth = sam_contig_stats(checks.run_minimap2(fasta, mate1, mate2, threads), lengths)
                    source = "reads mapped with minimap2 (median of window means, mapping quality filtered)"
                    kmer = bin_kmer_metrics(tool_units, sequences_of, mate1, int(os.environ.get("REFERENCE_FREE_KMER_MAX_PAIRS", checks.DEFAULT_KMER_PAIRS)))
        except (OSError, RuntimeError):
            depth, source = None, ""
    binned = {k for bins in tool_units.values() for ks in bins.values() for k in ks}
    if depth is not None:
        own, own_source = map_own_records(sequences, assembly, reads if track == "short_read" else None, long_reads, long_preset, threads)
        if own:
            depth = {**depth, **own}
            source += "; records that are not contigs of the assembly: " + own_source
    if depth is not None:
        chromosome = chromosome_estimate({c: v["depth"] for c, v in depth.items()}, lengths, binned, rules["chromosome_min_bp"])
    elif header:
        source = "assembly header (the assembler's own estimate; not read mapping)"
        chromosome = chromosome_estimate(header, lengths, binned, rules["chromosome_min_bp"])
    gc = gc_content([s for c, s in (assembly or {}).items() if c not in binned and len(s) >= rules["chromosome_min_bp"]])
    ev = Evidence(sequences, features, callers, core, proteins, depth, header, source, chromosome, gc, graph, compat, maintenance_source=maintenance_source, kmer=kmer)
    wide, longs, per_contig = [], [], []
    for tool, bins in sorted(tool_units.items()):
        for bin_id, members in sorted(bins.items()):
            w, l, c = score_bin({"sample": sample, "tool": tool, "bin_id": bin_id, "members": members}, ev, rules, compat)
            wide.append(w)
            longs += l
            per_contig += c
            if feature_rows is not None:
                feature_rows += bin_feature_rows({"sample": sample, "tool": tool, "bin_id": bin_id, "members": members}, ev)
    return wide, longs, per_contig


def write_outputs(prefix, wide, longs, contigs, rules_path=RULES_PATH, compat_path=COMPAT_PATH, extra=None, features=None):
    write_tsv(prefix + ".bin_scorecard.tsv", WIDE_FIELDS, wide)
    write_tsv(prefix + ".bin_checks.tsv", CHECK_FIELDS, longs)
    write_tsv(prefix + ".bin_scorecard_contigs.tsv", CONTIG_FIELDS, contigs)
    write_tsv(prefix + ".bin_features.tsv", FEATURE_FIELDS, sorted(features or [], key=lambda r: (r["sample"], r["tool"], r["bin_id"], -int(r["contig_length"]), r["contig"], (r["start"] if r["start"] != "" else -1), str(r["label"]))))
    record = {"generated_at": datetime.now(timezone.utc).isoformat(), "bins": len(wide), "rules_sha256": sha256(str(rules_path)), "replicon_compatibility_sha256": sha256(str(compat_path)), "replicon_cooccurrence_sha256": sha256(str(OBSERVED_PATH)) if OBSERVED_PATH.is_file() else "", "observed_pair_min_plasmids": OBSERVED_MIN_PLASMIDS, "observed_pair_min_share": OBSERVED_MIN_SHARE,
              "meaning": "Descriptive checks of whether each predicted bin makes biological sense. Not a score, not accuracy, and read by no scorer, ranking or recommender. "
                         "The thresholds are uncalibrated; a flag asks for a look and is never a verdict. A blank is not measured, never zero.",
              "categories": list(CATEGORIES), "summary_values": list(SUMMARY)}
    record.update(extra or {})
    Path(prefix + ".bin_scorecard.provenance.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def write_json_reports(directory, wide, longs):
    """One JSON per bin: the row, and the checks with their status and reason."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    by = defaultdict(list)
    for r in longs:
        by[(r["sample"], r["tool"], r["bin_id"])].append({k: r[k] for k in ("category", "check", "status", "value", "reason", "evidence_source", "tool_uses_evidence")})
    for w in wide:
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", "_".join(x for x in (w["sample"], w["tool"], w["bin_id"]) if x))
        (directory / f"{name}.json").write_text(json.dumps({"bin": w, "checks": by[(w["sample"], w["tool"], w["bin_id"])]}, indent=2) + "\n", encoding="utf-8")


def stage_six(args, rules, compat, feature_rows=None):
    """The benchmark mode: bins of every tool of every isolate in the sample sheet (BIN_SCORECARD_SCOPE: all, reads_only or off)."""
    import reference_free_evidence as rfe
    sheet = read_tsv_rows(args.sample_sheet, missing=list)
    scored = {r.get("sample") for r in read_tsv_rows(args.scores, comments=False, missing=list)}
    wanted = {r.get("sample_id") for r in sheet} if args.scope == "all" else reference_free_samples(sheet, scored) if args.scope == "reads_only" else set()
    meta = {r.get("sample_id"): r for r in sheet}
    tools = defaultdict(set)
    for r in read_tsv_rows(args.tool_status, comments=False, missing=list):
        if r.get("sample") in wanted and r.get("status") in ("completed", "reused"):
            tools[r["sample"]].add(r["tool"])
    track = os.environ.get("ANALYSIS_TRACK", "short_read")
    wide, longs, contigs = [], [], []
    for sample in sorted(s for s in wanted if s in tools):
        sample_dir = Path(args.data_dir) / sample
        path = sample_dir / "contigs.fasta"
        assembly = read_fasta_dict(path) if path.is_file() else {}
        meta_contigs = copy_number.read_contigs(str(path)) if path.is_file() else {}
        index = copy_number.build_lookup_index(meta_contigs)
        units, sequences = {}, dict(assembly)
        by_sequence = sequence_index(assembly)
        for tool in sorted(tools[sample]):
            bins = rfe.resolved_bins(str(Path(args.results_dir) / sample / f"pred_{tool}.bins.tsv"), meta_contigs, index) if meta_contigs and (Path(args.results_dir) / sample / f"pred_{tool}.bins.tsv").is_file() else None
            if bins:
                units[tool] = {b: [c for c in cs if c in assembly] for b, cs in bins.items()}
                continue
            fasta = Path(args.results_dir) / sample / f"pred_{tool}.plasmid.fasta"
            if fasta.is_file() and fasta.stat().st_size:
                records = read_fasta_dict(fasta)
                units[tool] = {}
                for r, s in records.items():
                    # A record that is a whole contig of the shared assembly (same sequence, either strand) is that contig, so it gets the contig's depth and graph.
                    key = assembly_contig_of(s, by_sequence) or f"{tool}::{r}"
                    units[tool][r] = [key]
                    sequences[key] = assembly.get(key, s)
        graph = rfe.read_graph(sample_dir / "assembly_graph.gfa") if (sample_dir / "assembly_graph.gfa").is_file() else None
        reads = checks.find_reads(sample_dir, (meta.get(sample, {}).get("sra_run") or "").strip()) if track == "short_read" else None
        long_file = sample_dir / os.environ.get("LONG_READS_FILE", "long_reads.fastq.gz")
        long_reads = str(long_file) if long_file.is_file() and long_file.stat().st_size and track != "short_read" else None
        proteins = None
        for tool in units:
            table = read_proteins(Path(args.results_dir) / sample / f"{tool}.proteins.tsv")
            if table:
                proteins = {**(proteins or {}), **table}
        header = {c: v["depth"] for c, v in meta_contigs.items() if v.get("depth") is not None}
        w, l, c = build_isolate(sample, units, sequences, assembly, graph, reads[:2] if reads else None, rules, compat, proteins, args.annotate, args.core, args.threads, track, header,
                                long_reads=long_reads, long_preset=os.environ.get("TRUTH_LONG_READ_PRESET", "map-ont"), feature_rows=feature_rows)
        wide += w
        longs += l
        contigs += c
    return wide, longs, contigs


def standalone(args, rules, compat, feature_rows=None):
    """Any predicted plasmid FASTA: a directory (one bin per file) or one file (one bin per record), with an optional assembly, bins table, reads and graph."""
    import reference_free_evidence as rfe
    if args.plasmids and not Path(args.plasmids).exists():
        raise ValueError(f"--plasmids {args.plasmids} does not exist")
    for given in (args.assembly, args.bins, args.graph):
        if given and not Path(given).is_file():
            raise ValueError(f"{given} does not exist")
    assembly = read_fasta_dict(args.assembly) if args.assembly else {}
    source = Path(args.plasmids or ".")
    files = sorted(p for p in source.iterdir() if p.suffix.lower() in (".fa", ".fasta", ".fna", ".fas")) if source.is_dir() else [source]
    bins, sequences = {}, dict(assembly)
    if args.bins:
        table = copy_number.read_bins(args.bins)
        for b, ids in table.items():
            bins[b] = [i for i in ids if i in assembly]
            if len(bins[b]) < len(ids):
                print(f"warning: bin {b} names {len(ids) - len(bins[b])} sequence(s) that are not in --assembly; they are left out of the bin", file=sys.stderr)
    else:
        for path in files:
            repeated = duplicate_ids(path)
            if repeated:
                raise ValueError(f"{path} repeats the record id {repeated[0]!r} ({len(repeated)} repeated id(s)); a repeated id would silently replace the earlier sequence, so give every record its own id")
            records = read_fasta_dict(path)
            if source.is_dir():
                name = path.stem
                bins[name] = []
                for r, s in records.items():
                    key = r if r in assembly and assembly[r] == s else f"{name}::{r}"
                    sequences[key] = s
                    bins[name].append(key)
            else:
                for r, s in records.items():
                    key = r if r in assembly and assembly[r] == s else f"bin::{r}"
                    sequences[key] = s
                    bins[r] = [key]
    graph = rfe.read_graph(args.graph) if args.graph else None
    reads = tuple(args.reads) if args.reads and len(args.reads) == 2 else None
    proteins = read_proteins(args.proteins)
    return build_isolate(args.sample or "", {"": bins}, sequences, assembly or None, graph, reads, rules, compat, proteins, args.annotate, args.core, args.threads,
                         long_reads=args.long_reads, long_preset=args.long_preset, feature_rows=feature_rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--rules", default=str(RULES_PATH), help="the rules table (default: config/bin_scorecard_rules.tsv)")
    parser.add_argument("--compatibility", default=str(COMPAT_PATH), help="replicon types that may co-reside (default: config/replicon_compatibility.tsv)")
    parser.add_argument("--threads", type=int, default=int(os.environ.get("THREADS") or os.cpu_count() or 1))
    parser.add_argument("--components", default="markers,contamination,depth,structure", help="comma list of what to run: markers (annotation), contamination (core genes), depth, structure")
    parser.add_argument("--json-dir", help="also write one JSON report per bin into this folder")
    benchmark = parser.add_argument_group("benchmark mode (stage 6)")
    benchmark.add_argument("--scores")
    benchmark.add_argument("--tool-status")
    benchmark.add_argument("--sample-sheet")
    benchmark.add_argument("--results-dir")
    benchmark.add_argument("--data-dir")
    benchmark.add_argument("--scope", choices=("all", "reads_only", "off"), default=os.environ.get("BIN_SCORECARD_SCOPE", "all"))
    own = parser.add_argument_group("your own bins")
    own.add_argument("--plasmids", help="a folder of FASTA files (one bin per file) or one FASTA (one bin per record)")
    own.add_argument("--assembly", help="the assembly the bins came from; gives depth, the chromosome estimate and GC")
    own.add_argument("--bins", help="a bins table (bin_id, sequence_id) naming the assembly contigs of each bin, instead of --plasmids")
    own.add_argument("--reads", nargs=2, metavar=("R1", "R2"), help="paired short reads mapped onto the assembly for depth")
    own.add_argument("--long-reads", help="ONT or PacBio reads (FASTQ, plain or gzip) mapped onto the assembly for depth instead of short reads; the pair and k-mer checks stay blank")
    own.add_argument("--long-preset", default=os.environ.get("TRUTH_LONG_READ_PRESET", "map-ont"), choices=LONG_PRESETS, help="minimap2 preset for --long-reads (default: TRUTH_LONG_READ_PRESET, else map-ont)")
    own.add_argument("--graph", help="assembly_graph.gfa, for graph closure")
    own.add_argument("--proteins", help="an annotate_proteins.py table, for partition and toxin-antitoxin genes")
    own.add_argument("--sample", default="")
    args = parser.parse_args(argv)
    feature_rows = []
    parts = {p.strip() for p in args.components.split(",") if p.strip()}
    args.annotate, args.core = "markers" in parts, "contamination" in parts
    rules, compat = load_rules(args.rules), load_compatibility(args.compatibility)
    if args.plasmids or args.bins:
        try:
            wide, longs, contigs = standalone(args, rules, compat, feature_rows)
        except ValueError as problem:
            parser.error(str(problem))
        if not wide:
            print("error: no plasmid sequences were found in the input (is it empty, or a folder without .fa/.fasta/.fna/.fas files?)", file=sys.stderr)
            return 1
    elif args.scores and args.tool_status and args.sample_sheet and args.results_dir and args.data_dir:
        if args.scope == "off":
            return 0
        wide, longs, contigs = stage_six(args, rules, compat, feature_rows)
    else:
        parser.error("give --plasmids (or --bins), or the benchmark inputs --scores --tool-status --sample-sheet --results-dir --data-dir")
    Path(args.out_prefix).parent.mkdir(parents=True, exist_ok=True)
    write_outputs(args.out_prefix, wide, longs, contigs, args.rules, args.compatibility, {"components": sorted(parts), "tool_versions": observed_versions(),
                                                                                         "schema_version": 1}, features=feature_rows)
    if args.json_dir:
        write_json_reports(args.json_dir, wide, longs)
    counts = defaultdict(int)
    for w in wide:
        counts[w["summary"]] += 1
    print(f"{len(wide)} bins: " + ", ".join(f"{counts[s]} {s}" for s in SUMMARY if counts[s]) + f" -> {args.out_prefix}.bin_scorecard.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
