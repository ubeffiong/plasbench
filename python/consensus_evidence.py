#!/usr/bin/env python3
"""
consensus_evidence.py -- how much do the benchmarked tools AGREE, and do they make DIFFERENT mistakes? (descriptive; never a score)

A consensus of tools is only worth building when (1) the tools that agree are not repeating each other's evidence and (2) their errors differ. This module
measures both from files the pipeline already wrote; it runs no tool and changes no score or rank.

  manifest    benchmark.contig_manifest.tsv         one row per contig of the shared assembly: length, depth, sequence hash, whether the assembly graph's segment
                                                    holds the same sequence (identity checked by hash, not by name), and whether the contig is below the length floor.
  overlap     benchmark.bin_overlap_edges.tsv       for every pair of tools that group contigs into bins: how much each bin of one tool overlaps each bin of the other
                                                    (length-weighted Jaccard), so bins are matched by content and never by name.
  diversity   benchmark.tool_diversity.tsv          for every pair of tools, on contigs whose truth label is plasmid or chromosome: Yule's Q and Cohen's kappa of the two
                                                    tools being right or wrong, the share of plasmid bases only one tool found, and the recall of the union and the
                                                    precision of the intersection. Per isolate set pooled, with an interval resampled over isolates.
  conflict_summary.json                               tools used, families, thresholds, manifest hashes and counts: what the run read and what it left out and why.

Evidence families (config/tool_families.tsv): support is counted in independent FAMILIES, not tools. gplas2_mob repeats MOB-recon's own labels and PlasmidEC is
a vote of RFPlasmid, PlaScope and Platon, so neither adds a family. A tool that writes sequences or works on another assembly cannot vote on the shared contigs
and is left out with its reason. Thresholds are fixed in config/consensus_rules.tsv before any result is looked at.

Standard library only.

  consensus_evidence.py --scores scores.tsv --tool-status tool_status.tsv --sample-sheet samples.tsv --results-dir results --data-dir data --out-prefix results/benchmark
"""
import argparse
import csv
import hashlib
import json
import os
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_agreement  # noqa: E402
import consensus_tiers as tiers  # noqa: E402
import copy_number  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from resampling import MIN_CLUSTERS_CI  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FAMILIES_PATH = ROOT / "config" / "tool_families.tsv"
RULES_PATH = ROOT / "config" / "consensus_rules.tsv"
ALGORITHM_REVISION = 2

CALLS = ("plasmid", "not_plasmid", "not_assessed", "filtered_out")
VOTES = ("independent", "dependent", "reference", "excluded")
LEVELS = ("contig_class", "contig_bins", "sequence", "other_assembly", "none")
USABLE_STATUS = ("completed", "reused")

MANIFEST_FIELDS = ["sample", "contig", "length", "depth", "sequence_sha256", "in_graph", "graph_identity", "segments_inside", "filtered_out", "assembly_identity"]
OVERLAP_FIELDS = ["sample", "tool_a", "bin_a", "tool_b", "bin_b", "shared_contigs", "shared_bp", "bp_a", "bp_b", "jaccard_bp", "best_match", "status"]
DIVERSITY_FIELDS = ["tool_a", "tool_b", "family_a", "family_b", "same_family", "n_isolates", "n_contigs", "bp_both_right", "bp_only_a_right", "bp_only_b_right", "bp_both_wrong",
                    "yule_q", "yule_q_ci_low", "yule_q_ci_high", "kappa", "kappa_ci_low", "kappa_ci_high", "truth_plasmid_bp", "bp_found_by_only_one",
                    "share_found_by_only_one", "union_recall_bp", "intersection_precision_bp", "status"]


# ---- configuration --------------------------------------------------------------------------------------------------------------------------------------

def _rows(path):
    from plasbench_common import read_tsv_rows
    return read_tsv_rows(path)


def read_families(path=None):
    """tool -> {family, level, vote, depends_on [tools], note}. A bad value is an error: a typo would silently change which tools vote."""
    families = {}
    for row in _rows(path or FAMILIES_PATH):
        tool = row["tool"].strip()
        if row["vote"] not in VOTES:
            raise ValueError(f"{tool}: vote {row['vote']!r} is not one of {', '.join(VOTES)}")
        if row["output_level"] not in LEVELS:
            raise ValueError(f"{tool}: output_level {row['output_level']!r} is not one of {', '.join(LEVELS)}")
        if not tool:
            raise ValueError("a row of the families file has no tool name")
        if tool in families:
            raise ValueError(f"{tool}: has two rows in the families file")
        if not row["evidence_family"].strip():
            raise ValueError(f"{tool}: evidence_family is empty")
        families[tool] = {"family": row["evidence_family"].strip(), "level": row["output_level"], "vote": row["vote"],
                          "depends_on": [t for t in row["depends_on"].split(";") if t.strip()], "note": row["note"]}
    for tool, info in families.items():
        for parent in info["depends_on"]:
            if parent not in families:
                raise ValueError(f"{tool} depends on {parent}, which has no row")
    for tool in families:                       # a dependence that leads back to the tool itself would make every vote vanish or loop
        seen, stack = set(), list(families[tool]["depends_on"])
        while stack:
            parent = stack.pop()
            if parent == tool:
                raise ValueError(f"{tool} depends on itself through its parents")
            if parent not in seen:
                seen.add(parent)
                stack.extend(families[parent]["depends_on"])
    return families


# setting -> (type, lowest, highest). A value outside its range is an error: a negative k-mer length, a depth band written backwards or a Jaccard above 1 would change every
# tier silently, so the file is checked when it is read, the way the PEFR rules are.
RULE_RANGES = {"min_contig_length": (int, 1, None), "bootstrap_iterations": (int, 1, None), "min_diversity_isolates": (int, 2, None), "graph_index_kmer": (int, 8, None),
               "graph_identity_min_mapped": (float, 0.0, 1.0), "graph_identity_partial_mapped": (float, 0.0, 1.0), "graph_call_min_fraction": (float, 0.0, 1.0),
               "short_repeat_max_length": (int, 1, None), "repeat_depth_ratio": (float, 1.0, None), "chromosomal_depth_low": (float, 0.0, None),
               "chromosomal_depth_high": (float, 0.0, None), "bin_incompatible_jaccard": (float, 0.0, 1.0), "fragment_min_share": (float, 0.0, 1.0),
               "split_depth_ratio": (float, 1.0, None)}


def read_rules(path=None):
    """The thresholds of config/consensus_rules.tsv. A missing, non-numeric, non-finite or out-of-range setting, a depth band written backwards, or a partial-mapping share
    above the full-mapping one is a ValueError that names the setting."""
    import math
    raw = {}
    for row in _rows(path or RULES_PATH):
        if row["setting"] in raw:
            raise ValueError(f"{row['setting']}: set twice in the rules file")
        raw[row["setting"]] = row["value"]
    out = {}
    for name, (kind, low, high) in RULE_RANGES.items():
        if name not in raw:
            raise ValueError(f"{name}: missing from the rules file")
        try:
            value = kind(raw[name])
        except (TypeError, ValueError):
            raise ValueError(f"{name}: {raw[name]!r} is not a number")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"{name}: {raw[name]!r} is not finite")
        if value < low or (high is not None and value > high):
            raise ValueError(f"{name}: {value} is outside {low} to {high if high is not None else 'any'}")
        out[name] = value
    if out["chromosomal_depth_low"] >= out["chromosomal_depth_high"]:
        raise ValueError("chromosomal_depth_low must be below chromosomal_depth_high")
    if out["graph_identity_partial_mapped"] >= out["graph_identity_min_mapped"]:
        raise ValueError("graph_identity_partial_mapped must be below graph_identity_min_mapped")
    return out


def independent_families(callers, families, eligible=None):
    """The evidence families behind a set of tools that all called a contig plasmid. A dependent tool adds nothing while any tool it depends on could assess the isolate
    (eligible: the tools that did; default, the callers themselves); a reference arm (baseline) or an excluded tool is never a vote."""
    eligible = set(callers) if eligible is None else set(eligible)
    return {fam for fam in (tiers.vote_family(t, families, eligible) for t in callers) if fam}


def can_vote_on_contigs(tool, families):
    info = families.get(tool)
    return bool(info) and info["level"] in ("contig_class", "contig_bins") and info["vote"] in ("independent", "dependent", "reference")


# ---- the shared assembly: identity by hash ---------------------------------------------------------------------------------------------------------------

def _sha(text):
    return hashlib.sha256(text.encode("ascii", "replace")).hexdigest()


def _file_sha(path):
    from plasbench_common import sha256_file as shared
    return shared(path)


_COMPLEMENT = str.maketrans("ACGTNacgtn", "TGCANtgcan")


def _revcomp(sequence):
    return sequence.translate(_COMPLEMENT)[::-1]


def read_fasta_sequences(path):
    """id (first header token) -> uppercase sequence. Whole genomes of contigs fit in memory."""
    sequences, name, parts = {}, None, []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                if name is not None:
                    sequences[name] = "".join(parts).upper()
                header = line[1:].strip()
                name, parts = (header.split()[0] if header else ""), []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        sequences[name] = "".join(parts).upper()
    return sequences


def read_graph_sequences(path):
    """segment name (first token) -> uppercase sequence, or '' when the graph holds none ('*')."""
    segments = {}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("S\t"):
                parts = line.rstrip("\n").split("\t")
                if len(parts) > 2:
                    name = parts[1].split()[0]
                    segments[name] = "" if parts[2] == "*" else parts[2].upper()
    return segments


GRAPH_NODE = re.compile(r"^S(.+?)_(?:DP:f|KC:i):")     # how gplas2 names the segments it labels: S<segment>_KC:i:<kmers>_ (mob_to_gplas_classifier.py)


def place_segments(sequences, segments, k):
    """{segment: [(contig, start, strand)]}: where each graph segment sits inside the contigs, found by sequence, on either strand. A segment can sit in several contigs (a repeat).
    A segment shorter than k cannot be placed. The first k bases of each segment (and of its reverse complement) are looked up at every position of every contig, and a hit is
    kept only when the whole segment matches there."""
    index = defaultdict(list)
    for name, segment in segments.items():
        if len(segment) >= k:
            index[segment[:k]].append((name, segment, "+"))
            reverse = _revcomp(segment)
            index[reverse[:k]].append((name, reverse, "-"))
    placed = defaultdict(list)
    if not index:
        return placed
    for contig, sequence in sequences.items():
        for i in range(len(sequence) - k + 1):
            hits = index.get(sequence[i:i + k])
            if hits:
                for name, target, strand in hits:
                    if sequence.startswith(target, i):
                        placed[name].append((contig, i, strand))
    return placed


def load_assembly(sample, sample_dir, rules):
    """(manifest rows, summary, assembly). assembly: {sequences, segments, placed} for tools that name graph segments, or None without an assembly.
    Identity of the graph: when its segment names are contig names, by sequence hash on either strand; when they are not (SPAdes names its segments 5, 7, 19 and its contigs
    NODE_1_length_...), by where the segments sit inside the contigs. A graph of another assembly is stated, never used."""
    sample_dir = Path(sample_dir)
    contigs_path, graph_path = sample_dir / "contigs.fasta", sample_dir / "assembly_graph.gfa"
    if not contigs_path.is_file():
        return [], {"sample": sample, "assembly_identity": "no_assembly", "contigs": 0}, None
    min_length, k = rules["min_contig_length"], rules["graph_index_kmer"]
    sequences = read_fasta_sequences(contigs_path)
    depths = copy_number.read_contigs(str(contigs_path))
    segments = read_graph_sequences(graph_path) if graph_path.is_file() else None
    by_name = {"matched": 0, "mismatched": 0, "with_sequence": 0}
    states = {}
    for contig, sequence in sequences.items():
        if segments is None:
            states[contig] = "no_graph"
        elif contig not in segments:
            states[contig] = "not_in_graph"
        elif not segments[contig]:
            states[contig] = "no_sequence"
        else:
            by_name["with_sequence"] += 1
            same = segments[contig] == sequence or segments[contig] == _revcomp(sequence)
            by_name["matched" if same else "mismatched"] += 1
            states[contig] = "same_sequence" if same else "different_sequence"
    placed, mapped_share, inside = None, None, defaultdict(int)
    named = by_name["matched"] + by_name["mismatched"]
    if segments is None:
        identity = "no_graph"
    elif named:
        identity = "identity_mismatch" if by_name["mismatched"] else "identity_ok"
    elif not any(segments.values()):
        identity = "graph_without_sequence"
    else:
        placed = place_segments(sequences, segments, k)
        long_segments = {n: seq for n, seq in segments.items() if len(seq) >= k}
        total = sum(len(seq) for seq in long_segments.values())
        mapped = sum(len(long_segments[n]) for n in placed)
        mapped_share = mapped / total if total else 0.0
        for name, places in placed.items():
            for contig in {c for c, _, _ in places}:
                inside[contig] += 1
        identity = ("identity_ok_by_segments" if mapped_share >= rules["graph_identity_min_mapped"] else
                    "graph_partly_mapped" if mapped_share >= rules["graph_identity_partial_mapped"] else "graph_not_this_assembly")
        for contig in sequences:
            states[contig] = "built_from_segments" if inside.get(contig) else "no_segment_inside"
    rows = []
    for contig, sequence in sequences.items():
        depth = depths.get(contig, {}).get("depth")
        rows.append({"sample": sample, "contig": contig, "length": len(sequence), "depth": "" if depth is None else f"{depth:.4f}", "sequence_sha256": _sha(sequence),
                     "in_graph": "" if segments is None else int(contig in segments), "graph_identity": states[contig], "segments_inside": inside.get(contig, "") if placed is not None else "",
                     "filtered_out": int(len(sequence) < min_length), "assembly_identity": identity})
    summary = {"sample": sample, "assembly_identity": identity, "contigs": len(rows), "contigs_fasta_sha256": _file_sha(contigs_path),
               "assembly_graph_sha256": _file_sha(graph_path) if graph_path.is_file() else None, "contigs_matching_graph": by_name["matched"],
               "contigs_differing_from_graph": by_name["mismatched"],
               "segment_bases_found_in_contigs": None if mapped_share is None else round(mapped_share, 6)}
    return rows, summary, {"sequences": sequences, "segments": segments, "placed": placed}


def build_manifest(sample, sample_dir, min_length, rules=None):
    """(rows, summary): load_assembly without the placement data; kept for callers that only need the manifest."""
    rules = dict(rules or read_rules())
    rules["min_contig_length"] = min_length
    rows, summary, _ = load_assembly(sample, sample_dir, rules)
    return rows, summary


# ---- what each tool said about each contig ---------------------------------------------------------------------------------------------------------------

def _fasta_ids(path):
    ids = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                header = line[1:].strip()
                ids.append(header.split()[0] if header else "")
    return ids


def _union_bp(intervals):
    covered, end = 0, -1
    for a, b in sorted(intervals):
        if b <= end:
            continue
        covered += b - max(a, end)
        end = b
    return covered


def _segment_name(member, segments):
    """The graph segment a tool's id names: the id itself, or the S<segment>_KC:i:.. form gplas2 writes. None when it is neither."""
    if member in segments:
        return member
    match = GRAPH_NODE.match(member)
    return match.group(1) if match and match.group(1) in segments else None


def _project(named, assembly, lengths, min_fraction):
    """{contig: share of its bases inside the given graph segments}, plus how many of the segments could not be placed in any contig."""
    intervals = defaultdict(list)
    unplaced = 0
    for name in named:
        places = assembly["placed"].get(name)
        if not places:
            unplaced += 1
            continue
        size = len(assembly["segments"][name])
        for contig, start, _ in places:
            intervals[contig].append((start, start + size))
    return {contig: _union_bp(spans) / lengths[contig] for contig, spans in intervals.items() if lengths.get(contig)}, unplaced


def tool_calls(results_dir, sample, tool, contigs, index, rules, assembly=None):
    """(calls, bins, reason, detail). calls: contig -> plasmid | not_plasmid | filtered_out for a tool that worked on the shared assembly, else None with a reason.
    bins: bin id -> contigs when the tool writes them, else None. detail: {namespace, fractions, segments_called, segments_unplaced}.
    A tool that names contigs is read directly. A tool that names graph segments (gplas2: S<segment>_KC:i:..) is projected onto the contigs by where its segments sit inside
    them: a contig is plasmid when at least graph_call_min_fraction of its bases lie in segments the tool called plasmid. A prediction that is neither (reassembled
    sequence) is not a vote on these contigs."""
    min_length, min_fraction = rules["min_contig_length"], rules["graph_call_min_fraction"]
    folder = Path(results_dir) / sample
    bins_path, fasta_path = folder / f"pred_{tool}.bins.tsv", folder / f"pred_{tool}.plasmid.fasta"
    raw = None
    if bins_path.is_file() and bins_path.stat().st_size:
        raw = bin_agreement.read_bins(str(bins_path))
        members = [m for ids in raw.values() for m in ids]
        if not members and fasta_path.is_file() and fasta_path.stat().st_size:
            # a classifier writes a bins file with a header and no rows: its plasmid contigs are in the FASTA, so a header-only table is not "predicted nothing"
            raw, members = None, _fasta_ids(fasta_path)
    elif fasta_path.is_file():
        members = _fasta_ids(fasta_path) if fasta_path.stat().st_size else []
    else:
        return None, None, "no_prediction", {}
    hits = {m: copy_number.lookup(contigs, m, index) for m in members}
    lengths = {c: v["length"] for c, v in contigs.items()}
    if not members or sum(1 for v in hits.values() if v) * 2 > len(members):
        called = {v for v in hits.values() if v}
        bins = None
        if raw is not None:
            bins = {b: [hits[m] for m in ids if hits.get(m)] for b, ids in raw.items()}
            bins = {b: cs for b, cs in bins.items() if cs}
        calls = {c: "filtered_out" if n < min_length else ("plasmid" if c in called else "not_plasmid") for c, n in lengths.items()}
        return calls, bins, "", {"namespace": "contig", "fractions": {}, "segments_called": 0, "segments_unplaced": 0}
    segments = assembly["segments"] if assembly else None
    if not segments:
        return None, None, "not_assembly_contigs", {}
    named = {m: _segment_name(m, segments) for m in members}
    if sum(1 for v in named.values() if v) * 2 <= len(members):
        return None, None, "not_assembly_contigs", {}
    if assembly["placed"] is None:
        return None, None, "graph_names_match_contigs_but_prediction_does_not", {}
    identity = assembly.get("identity", "")
    if identity in ("graph_not_this_assembly", "graph_partly_mapped"):
        return None, None, f"graph_not_usable_{identity}", {}
    fractions, unplaced = _project({v for v in named.values() if v}, assembly, lengths, min_fraction)
    calls = {c: "filtered_out" if n < min_length else ("plasmid" if fractions.get(c, 0) >= min_fraction else "not_plasmid") for c, n in lengths.items()}
    bins = None
    if raw is not None:
        bins = {}
        for bin_id, ids in raw.items():
            share, _ = _project({named[m] for m in ids if named.get(m)}, assembly, lengths, min_fraction)
            members_of_bin = sorted(c for c, v in share.items() if v >= min_fraction and lengths[c] >= min_length)
            if members_of_bin:
                bins[bin_id] = members_of_bin
    return calls, bins, "", {"namespace": "graph_segment", "fractions": fractions, "segments_called": len({v for v in named.values() if v}), "segments_unplaced": unplaced}


# ---- bin overlap edges -----------------------------------------------------------------------------------------------------------------------------------

def overlap_rows(sample, bins_by_tool, lengths):
    """Length-weighted Jaccard between every bin of one tool and every bin of another, for each pair of tools. best_match: 'mutual' when each bin is the other's
    best partner, 'a_best' or 'b_best' when only one of them chose the other, '' otherwise. Bins are matched by their contents; names mean nothing across tools."""
    rows, tools = [], sorted(bins_by_tool)
    for i, a in enumerate(tools):
        for b in tools[i + 1:]:
            sets_a = {k: set(v) for k, v in bins_by_tool[a].items()}
            sets_b = {k: set(v) for k, v in bins_by_tool[b].items()}
            size_a = {k: sum(lengths.get(c, 0) for c in v) for k, v in sets_a.items()}
            size_b = {k: sum(lengths.get(c, 0) for c in v) for k, v in sets_b.items()}
            edges = []
            for ka, va in sets_a.items():
                for kb, vb in sets_b.items():
                    shared = va & vb
                    if not shared:
                        continue
                    bp = sum(lengths.get(c, 0) for c in shared)
                    union = size_a[ka] + size_b[kb] - bp
                    edges.append((ka, kb, len(shared), bp, (bp / union) if union else 0.0))
            best_a, best_b = {}, {}
            for ka, kb, _, _, j in edges:
                if j > best_a.get(ka, (-1, None))[0]:
                    best_a[ka] = (j, kb)
                if j > best_b.get(kb, (-1, None))[0]:
                    best_b[kb] = (j, ka)
            for ka, kb, n, bp, j in sorted(edges, key=lambda e: (e[0], e[1])):
                a_chose, b_chose = best_a[ka][1] == kb, best_b[kb][1] == ka
                rows.append({"sample": sample, "tool_a": a, "bin_a": ka, "tool_b": b, "bin_b": kb, "shared_contigs": n, "shared_bp": bp, "bp_a": size_a[ka], "bp_b": size_b[kb],
                             "jaccard_bp": f"{j:.6f}", "best_match": "mutual" if a_chose and b_chose else "a_best" if a_chose else "b_best" if b_chose else "", "status": "ok"})
            overlapping_a = {e[0] for e in edges}
            overlapping_b = {e[1] for e in edges}
            for ka in sorted(set(sets_a) - overlapping_a):
                rows.append({"sample": sample, "tool_a": a, "bin_a": ka, "tool_b": b, "bin_b": "", "shared_contigs": 0, "shared_bp": 0, "bp_a": size_a[ka], "bp_b": "",
                             "jaccard_bp": "0.000000", "best_match": "", "status": "no_overlapping_bin"})
            for kb in sorted(set(sets_b) - overlapping_b):
                rows.append({"sample": sample, "tool_a": a, "bin_a": "", "tool_b": b, "bin_b": kb, "shared_contigs": 0, "shared_bp": 0, "bp_a": "", "bp_b": size_b[kb],
                             "jaccard_bp": "0.000000", "best_match": "", "status": "no_overlapping_bin"})
    return rows


# ---- diversity: do two tools make different mistakes? -----------------------------------------------------------------------------------------------------

def yule_q(a, b, c, d):
    """(ad - bc)/(ad + bc); None when undefined. 1 = the tools are right and wrong together, 0 = unrelated, -1 = one is right where the other is wrong."""
    denominator = a * d + b * c
    return None if denominator == 0 else (a * d - b * c) / denominator


def kappa(a, b, c, d):
    """Cohen's kappa of the two tools' right/wrong outcomes; None when undefined."""
    n = a + b + c + d
    if n == 0:
        return None
    observed = (a + d) / n
    expected = ((a + b) * (a + c) + (c + d) * (b + d)) / (n * n)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def read_labels(path):
    return bin_agreement.read_labels(str(path))


def _truth(label):
    return {"PLASMID": "plasmid", "CHROMOSOME": "not_plasmid"}.get(label)


def _pair_counts(calls_a, calls_b, labels):
    """bp counts [both right, only A right, only B right, both wrong] and the plasmid tallies, over contigs the labels call plasmid or chromosome and neither tool filtered."""
    cells = [0, 0, 0, 0]
    plasmid_bp = only_one = a_found = b_found = both_found = 0
    n = 0
    for contig, info in labels.items():
        truth = _truth(info["label"])
        if truth is None or contig not in calls_a or contig not in calls_b:
            continue
        ca, cb = calls_a[contig], calls_b[contig]
        if ca == "filtered_out" or cb == "filtered_out":
            continue
        bp = info["length"]
        right_a, right_b = ca == truth, cb == truth
        index = 0 if (right_a and right_b) else 1 if right_a else 2 if right_b else 3
        cells[index] += bp
        n += 1
        if truth == "plasmid":
            plasmid_bp += bp
            fa, fb = ca == "plasmid", cb == "plasmid"
            a_found += bp * fa
            b_found += bp * fb
            both_found += bp * (fa and fb)
            only_one += bp * (fa != fb)
    return cells, {"plasmid_bp": plasmid_bp, "only_one": only_one, "a_found": a_found, "b_found": b_found, "both_found": both_found, "n": n}


def _predicted_plasmid_bp(calls_a, calls_b, labels):
    """(bp both called plasmid, bp both called plasmid that truth says plasmid): the intersection's precision numerator and denominator."""
    both = right = 0
    for contig, info in labels.items():
        truth = _truth(info["label"])
        if truth is None or contig not in calls_a or contig not in calls_b:
            continue
        if calls_a[contig] == "plasmid" and calls_b[contig] == "plasmid":
            both += info["length"]
            right += info["length"] * (truth == "plasmid")
    return both, right


def _percentile_ci(per_isolate, iterations, function, seed):
    """Cluster bootstrap over isolates of a statistic of the pooled four counts. (None, None) when fewer isolates than the project's floor for an interval."""
    if len(per_isolate) < MIN_CLUSTERS_CI:
        return None, None
    rng = random.Random(seed)
    draws = []
    for _ in range(iterations):
        chosen = rng.choices(per_isolate, k=len(per_isolate))
        pooled = [sum(x[i] for x in chosen) for i in range(4)]
        value = function(*pooled)
        if value is not None:
            draws.append(value)
    if len(draws) < iterations // 2:
        return None, None
    draws.sort()
    return draws[int(0.025 * len(draws))], draws[max(int(0.975 * len(draws)) - 1, 0)]


def _fmt(value):
    return "" if value is None else f"{value:.6f}"


def diversity_rows(isolates, families, iterations, min_isolates, seed=20261230):
    """isolates: list of {sample, calls: {tool: {contig: call}}, labels}. One row per pair of tools that can vote on the shared contigs, pooled over the isolates where
    both are eligible. Interval: cluster bootstrap over isolates, only with at least MIN_CLUSTERS_CI of them."""
    tools = sorted({t for iso in isolates for t in iso["calls"] if can_vote_on_contigs(t, families)})
    rows = []
    for i, a in enumerate(tools):
        for b in tools[i + 1:]:
            per_isolate, totals = [], defaultdict(int)
            inter_both = inter_right = 0
            for iso in isolates:
                ca, cb = iso["calls"].get(a), iso["calls"].get(b)
                if ca is None or cb is None or not iso["labels"]:
                    continue
                cells, tally = _pair_counts(ca, cb, iso["labels"])
                if not tally["n"]:
                    continue
                per_isolate.append(cells)
                for key, value in tally.items():
                    totals[key] += value
                both, right = _predicted_plasmid_bp(ca, cb, iso["labels"])
                inter_both += both
                inter_right += right
            row = {"tool_a": a, "tool_b": b, "family_a": families[a]["family"], "family_b": families[b]["family"],
                   "same_family": int(families[a]["family"] == families[b]["family"] or a in families[b]["depends_on"] or b in families[a]["depends_on"]),
                   "n_isolates": len(per_isolate), "n_contigs": totals["n"]}
            if not per_isolate:
                rows.append({**row, "status": "no_isolate_with_both_tools_and_truth"})
                continue
            pooled = [sum(x[k] for x in per_isolate) for k in range(4)]
            q, kap = yule_q(*pooled), kappa(*pooled)
            q_lo, q_hi = _percentile_ci(per_isolate, iterations, yule_q, seed) if len(per_isolate) >= min_isolates else (None, None)
            k_lo, k_hi = _percentile_ci(per_isolate, iterations, kappa, seed + 1) if len(per_isolate) >= min_isolates else (None, None)
            plasmid_bp = totals["plasmid_bp"]
            union = totals["a_found"] + totals["b_found"] - totals["both_found"]
            row.update({"bp_both_right": pooled[0], "bp_only_a_right": pooled[1], "bp_only_b_right": pooled[2], "bp_both_wrong": pooled[3],
                        "yule_q": _fmt(q), "yule_q_ci_low": _fmt(q_lo), "yule_q_ci_high": _fmt(q_hi), "kappa": _fmt(kap), "kappa_ci_low": _fmt(k_lo), "kappa_ci_high": _fmt(k_hi),
                        "truth_plasmid_bp": plasmid_bp, "bp_found_by_only_one": totals["only_one"],
                        "share_found_by_only_one": _fmt(totals["only_one"] / plasmid_bp) if plasmid_bp else "",
                        "union_recall_bp": _fmt(union / plasmid_bp) if plasmid_bp else "",
                        "intersection_precision_bp": _fmt(inter_right / inter_both) if inter_both else "",
                        "status": "ok" if len(per_isolate) >= min_isolates else "descriptive_few_isolates"})
            rows.append(row)
    return rows


# ---- one run ---------------------------------------------------------------------------------------------------------------------------------------------

def read_status(path):
    """sample -> tools whose run completed or was reused."""
    usable = defaultdict(set)
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row.get("status") in USABLE_STATUS:
                usable[row["sample"]].add(row["tool"])
    return usable


def read_seed(results_dir, sample):
    """The tool that seeded gplas2_external for this isolate, from the provenance record classifier_table_for_gplas.py wrote and stage 4 copied beside the run
    (results/<sample>/gplas2_external/seed_provenance.json), or None when nothing was recorded (a seed the user supplied by hand)."""
    path = Path(results_dir) / sample / "gplas2_external" / "seed_provenance.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get("seed_tool")
    except (OSError, ValueError, AttributeError):
        return None
    return value if isinstance(value, str) and value else None


def isolate_families(families, results_dir, sample):
    """The families table for one isolate: gplas2_external repeats whichever tool seeded it, so with the seed recorded it depends on that tool instead of on nobody."""
    seed = read_seed(results_dir, sample)
    if seed and seed in families and "gplas2_external" in families and seed != "gplas2_external":
        families = dict(families)
        families["gplas2_external"] = dict(families["gplas2_external"], depends_on=[seed], note=f"seeded by {seed} (recorded)")
    return families, seed


def one_isolate(sample, tools, families, rules, results_dir, data_dir):
    """(manifest rows, manifest summary, overlap rows, calls {tool: calls}, labels or None, tools left out {tool: reason}, namespaces {tool: namespace}, context for the tiers)."""
    sample_dir = Path(data_dir) / sample
    families, seed = isolate_families(families, results_dir, sample)
    manifest, summary, assembly = load_assembly(sample, sample_dir, rules)
    if assembly is not None:
        assembly["identity"] = summary["assembly_identity"]
    left_out, calls_by_tool, bins_by_tool, namespaces = {}, {}, {}, {}
    contigs = copy_number.read_contigs(str(sample_dir / "contigs.fasta")) if manifest else {}
    index = copy_number.build_lookup_index(contigs)
    for tool in sorted(tools):
        info = families.get(tool)
        if info is None:
            left_out[tool] = "no_family_row"
        elif not can_vote_on_contigs(tool, families):
            left_out[tool] = f"{info['level']}_cannot_vote_on_shared_contigs"
        elif not contigs:
            left_out[tool] = "no_assembly"
        elif summary["assembly_identity"] == "identity_mismatch":
            left_out[tool] = "assembly_identity_mismatch"
        else:
            calls, bins, reason, detail = tool_calls(results_dir, sample, tool, contigs, index, rules, assembly)
            if calls is None:
                left_out[tool] = reason
                continue
            calls_by_tool[tool] = calls
            namespaces[tool] = detail["namespace"]
            if bins:
                bins_by_tool[tool] = bins
    lengths = {c: v["length"] for c, v in contigs.items()}
    overlaps = overlap_rows(sample, bins_by_tool, lengths) if len(bins_by_tool) >= 2 else []
    labels_path = sample_dir / "contig_labels.tsv"
    labels = read_labels(labels_path) if labels_path.is_file() else None
    mob = tiers.read_mob_report(str(Path(results_dir) / sample / "mob_recon" / "contig_report.txt"), contigs, index) if contigs else None
    context = {"contigs": contigs, "bins_by_tool": bins_by_tool, "mob": mob, "families": families, "gplas2_external_seed": seed}
    return manifest, summary, overlaps, calls_by_tool, labels, left_out, namespaces, context


def _locus_count(text):
    """A whole, non-negative count, or None (not assessed) for a blank, garbled, negative or non-finite cell."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return int(value) if value == value and 0 <= value < 1e9 and value == int(value) else None


def read_loci(path):
    """(sample, contig) -> (amr_loci, is_loci) from benchmark.reference_free_consensus.tsv when it exists. It annotates only contigs one tool placed, so the rest are absent
    (a rule that needs them then says 'not assessed' rather than 'none')."""
    found = {}
    if not os.path.isfile(path):
        return found
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            amr, ins = _locus_count(row.get("amr_loci", "")), _locus_count(row.get("is_loci", ""))
            if amr is not None or ins is not None:
                found[(row.get("sample", ""), row.get("contig", ""))] = (amr, ins)
    return found


def build(tool_status, results_dir, data_dir, out_prefix, families=None, rules=None, samples=None):
    families = families or read_families()
    rules = rules or read_rules()
    size_table = tiers.read_sizes()
    usable = read_status(tool_status) if tool_status and os.path.isfile(tool_status) else {}
    wanted = sorted(set(usable) & set(samples)) if samples else sorted(usable)
    loci = read_loci(out_prefix + ".reference_free_consensus.tsv")
    manifest_rows, overlap_all, isolates, summaries, left_out_all = [], [], [], [], {}
    contig_all, bin_all, tier_skipped = [], [], {}
    for sample in wanted:
        manifest, summary, overlaps, calls, labels, left_out, namespaces, context = one_isolate(sample, usable[sample], families, rules, results_dir, data_dir)
        manifest_rows += manifest
        isolate_fams = context["families"]
        overlap_all += overlaps
        isolates.append({"sample": sample, "calls": calls, "labels": labels})
        tier_info = {}
        eligible = {fam for fam in (tiers.vote_family(t, isolate_fams, set(calls)) for t in calls) if fam}
        if len(eligible) < 2:
            tier_skipped[sample] = f"{len(eligible)} independent evidence family could assess it; tiers need two" if eligible else "no independent evidence family could assess it; tiers need two"
        else:
            rows, tiers_of, tier_info = tiers.contig_rows(sample, context["contigs"], calls, context["bins_by_tool"], isolate_fams, rules, context["mob"],
                                                          {c: v for (smp, c), v in loci.items() if smp == sample} or None, labels, overlaps)
            contig_all += rows
            bin_all += tiers.bin_rows(sample, context["contigs"], context["bins_by_tool"], isolate_fams, rules, context["mob"], tiers_of, overlaps, size_table)
            tier_info["tier_counts"] = {t: sum(1 for r in rows if r["tier"] == t) for t in ("1", "2", "3")}
            tier_info["mob_report"] = context["mob"] is not None
        summaries.append({**summary, **tier_info, "tools_used": sorted(calls), "tool_namespaces": namespaces, "families_voting": sorted(independent_families(calls, isolate_fams)), "has_truth_labels": labels is not None, "gplas2_external_seed": context.get("gplas2_external_seed")})
        if left_out:
            left_out_all[sample] = left_out
    diversity = diversity_rows([i for i in isolates if i["labels"]], families, rules["bootstrap_iterations"], rules["min_diversity_isolates"])
    write_tsv(out_prefix + ".contig_manifest.tsv", MANIFEST_FIELDS, manifest_rows)
    write_tsv(out_prefix + ".bin_overlap_edges.tsv", OVERLAP_FIELDS, overlap_all)
    write_tsv(out_prefix + ".tool_diversity.tsv", DIVERSITY_FIELDS, diversity)
    write_tsv(out_prefix + ".consensus_contigs.tsv", tiers.CONTIG_FIELDS, contig_all)
    write_tsv(out_prefix + ".consensus_bins.tsv", tiers.BIN_FIELDS, bin_all)
    conflict = {"algorithm_revision": ALGORITHM_REVISION, "rules": rules, "families_file": str(FAMILIES_PATH.name),
                "families_sha256": _file_sha(FAMILIES_PATH), "isolates": summaries, "tools_left_out": left_out_all,
                "isolates_excluded_for_identity": [s["sample"] for s in summaries if s["assembly_identity"] == "identity_mismatch"],
                "isolates_without_tiers": tier_skipped,
                "note": "descriptive; changes no score or rank. Support is counted in independent evidence families, not tools."}
    with open(out_prefix + ".conflict_summary.json", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(conflict, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return {"isolates": len(wanted), "manifest_rows": len(manifest_rows), "overlap_rows": len(overlap_all), "diversity_rows": len(diversity), "contig_rows": len(contig_all), "bin_rows": len(bin_all)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tool-status", required=True)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--samples", default="", help="comma list; default every isolate with a completed tool")
    parser.add_argument("--scores", default="", help="accepted for symmetry with the other stage 6 jobs; not read")
    parser.add_argument("--sample-sheet", default="", help="accepted for symmetry with the other stage 6 jobs; not read")
    args = parser.parse_args(argv)
    try:
        counts = build(args.tool_status, args.results_dir, args.data_dir, args.out_prefix, samples=[s for s in args.samples.split(",") if s] or None)
    except (ValueError, OSError, UnicodeDecodeError) as error:          # a bad rules or families file, or an unreadable input: say which, do not print a traceback
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(f"[consensus_evidence] {counts['isolates']} isolate(s): {counts['manifest_rows']} contig(s), {counts['overlap_rows']} bin overlap row(s), "
          f"{counts['diversity_rows']} tool pair(s), {counts['contig_rows']} tiered contig(s), {counts['bin_rows']} bin(s) -> {args.out_prefix}.contig_manifest.tsv, .bin_overlap_edges.tsv, "
          f".tool_diversity.tsv, .consensus_contigs.tsv, .consensus_bins.tsv, .conflict_summary.json (descriptive; not a score)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
