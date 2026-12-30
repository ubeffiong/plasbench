#!/usr/bin/env python3
"""
reference_free_evidence.py -- what can be observed about the predictions for an isolate that has no reference.

This is evidence, never a score. It is not "quality" or "accuracy": nothing here is compared with a truth, no value is combined into a number, and no scorer, ranking
or recommender reads the table (test/test_reads_only_wall.py enforces that). Until it has been validated against hidden references (the P3 gate of the plan), each
metric is a description to read next to the others, not a ranking of tools.

One long table, benchmark.reference_free_evidence.tsv, one row per sample, tool and metric (tool is blank for a property of the isolate):

  sample, tool, analysis_track, category, metric, value, evidence_source, tool_uses_same_evidence, status

  category            metrics (all at bin level, from files that are already there)
  agreement           mean_pairwise_dissimilarity, eligible_tools: how far the tool's bins are from the other tools' bins (PlasEval-style, bin_agreement.py).
                      Only tools that group contigs of the isolate's own assembly can be compared; a tool that writes other sequences is not_applicable.
                      Every tool bins the same stage 3 assembly, so agreement is not independent evidence (tool_uses_same_evidence = yes).
  depth_consistency   bins_assessed, weighted_mean_depth_cv, max_depth_cv: how much the read depth of a bin's contigs varies (headers of SPAdes and Unicycler).
  graph_closure       bins_assessed, bins_closed, open_ends: bins whose contigs have a link on every end inside the bin, in assembly_graph.gfa. Only when the graph exists.
  content             replicon_loci, relaxase_loci, amr_loci, rrna_loci found on the predicted sequences (annotate_reference.py, under the existing caller switches).
                      A caller that did not run leaves the value blank and says why; it is never read as zero. rRNA on a predicted plasmid points at chromosome.
  structural          validated_closure_items from pred_<tool>.structural_evidence.validation.json, when one was supplied.
  isolate             the truth-free descriptors of the isolate: own-assembly size, contigs, N50, GC, read depth; and, when the read checks ran, map_pairs_used,
                      map_pairs_capped, kmer_pairs_used and kmer_pairs_capped (1 = the check stopped at its cap, so reads beyond it were not looked at).
  read_mapping        the isolate's reads mapped back onto each predicted FASTA: mean depth, uncovered share, spread and drops of the depth, discordant pairs.
  kmer_support        how the reads support the prediction's own k-mers (Merqury-style QV, unsupported, collapsed and excess k-mers).
  core_genes          universal single-copy marker genes found on the predicted sequence (chromosomal content).
  These three come from reference_free_checks.py (REFERENCE_FREE_CHECKS=on, the default; --no-checks). A second table, benchmark.reference_free_consensus.tsv, says per
  contig how many of the tools that bin the isolate's own contigs placed it in a plasmid bin, and flags a contig only one tool placed that carries an AMR gene or an
  insertion sequence as uncertain. Neither is a verdict: short reads cannot say which molecule owns a repeat.

A blank value is "not measured", never zero. tool_uses_same_evidence says whether the tool itself uses that evidence (yes, no or unknown); a yes means agreement with
it proves little, because it is circular. Scope: REFERENCE_FREE_EVIDENCE_SCOPE = reads_only (default: isolates without a reference), all, or off.

  reference_free_evidence.py --scores scores.tsv --tool-status tool_status.tsv --sample-sheet samples.tsv --results-dir results --data-dir data --out-prefix results/benchmark
"""
import argparse
import functools
import json
import math
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_agreement  # noqa: E402
import copy_number  # noqa: E402
import evidence_coverage as coverage  # noqa: E402
import reference_free_checks as checks  # noqa: E402
import tool_evidence_use  # noqa: E402
from plasbench_common import number, read_tsv_rows, reference_free_samples  # noqa: E402

FIELDS = ["sample", "tool", "analysis_track", "category", "metric", "value", "evidence_source", "tool_uses_same_evidence", "status"]
CONSENSUS_FIELDS = checks.CONSENSUS_FIELDS
NOT_APPLICABLE = "not_applicable_not_assembly_contigs"
SCOPES = ("reads_only", "all", "off")
CONTENT_TYPES = {"replicon_loci": ("replicon",), "relaxase_loci": ("mob",), "amr_loci": ("amr",), "rrna_loci": ("rRNA", "rrna")}
ANNOTATE = Path(__file__).resolve().parent / "annotate_reference.py"

# Which kind of evidence (config/tool_evidence_use.tsv) a metric depends on. Agreement is circular for every tool: they all bin the same stage 3 assembly.
EVIDENCE_OF = {("depth_consistency", None): "read_depth", ("graph_closure", None): "assembly_graph", ("content", "replicon_loci"): "replicon_markers",
               ("content", "relaxase_loci"): "relaxase_markers", ("content", "amr_loci"): "amr_genes", ("content", "rrna_loci"): "rrna_genes",
               ("read_mapping", None): "read_depth"}     # k-mer support and core genes have no declared kind: unknown, never read as independent


@functools.lru_cache(maxsize=1)
def _declarations():
    return tool_evidence_use.load()


def uses(category, tool, metric=None):
    """yes, no or unknown: does the tool's own method use the evidence this metric rests on (config/tool_evidence_use.tsv). Unknown is never read as independent."""
    if category == "agreement":
        return "yes"
    if category == "isolate":
        return "not_applicable"
    kind = EVIDENCE_OF.get((category, metric)) or EVIDENCE_OF.get((category, None))
    return tool_evidence_use.circular(tool, kind, _declarations()) if kind else "unknown"


def row(sample, tool, track, category, metric, value, source, status="ok", same=None):
    text = "" if value is None or value == "" else (f"{value:.4f}" if isinstance(value, float) else str(value))
    return {"sample": sample, "tool": tool, "analysis_track": track, "category": category, "metric": metric, "value": text,
            "evidence_source": source, "tool_uses_same_evidence": same or uses(category, tool, metric), "status": status}


def status_only(sample, tool, track, category, metrics, source, status):
    return [row(sample, tool, track, category, metric, "", source, status) for metric in metrics]


# ---- contigs and bins ---------------------------------------------------------------------------------------------------------------------------------------

def resolved_bins(bins_path, contigs, index):
    """bin_id -> [contig ids of the isolate's assembly]; None when the tool's ids are mostly not contigs of it (it wrote other sequences)."""
    bins = bin_agreement.read_bins(bins_path)
    members = [m for ids in bins.values() for m in ids]
    hits = {m: copy_number.lookup(contigs, m, index) for m in members}
    if not members or sum(1 for v in hits.values() if v) * 2 <= len(members):
        return None
    return {b: [hits[m] for m in ids if hits[m]] for b, ids in bins.items() if any(hits[m] for m in ids)}


def agreement_rows(sample, track, eligible, tools_all, lengths):
    """eligible: {tool: resolved bins}. One block of rows per tool in tools_all."""
    rows = []
    for tool in tools_all:
        if tool not in eligible:
            rows += status_only(sample, tool, track, "agreement", ("mean_pairwise_dissimilarity", "eligible_tools"), "contigs.fasta + pred bins", NOT_APPLICABLE)
            continue
        others = [t for t in eligible if t != tool]
        if not others:
            rows += status_only(sample, tool, track, "agreement", ("mean_pairwise_dissimilarity", "eligible_tools"), "contigs.fasta + pred bins", "insufficient_tools")
            continue
        values = [bin_agreement.pairwise_dissimilarity(eligible[tool], eligible[o], lengths) for o in others]
        values = [v for v in values if v is not None]
        rows.append(row(sample, tool, track, "agreement", "mean_pairwise_dissimilarity", sum(values) / len(values) if values else "", "contigs.fasta + pred bins",
                        "ok" if values else "undefined"))
        rows.append(row(sample, tool, track, "agreement", "eligible_tools", len(eligible), "contigs.fasta + pred bins"))
    return rows


def depth_rows(sample, tool, track, bins, contigs):
    metrics = ("bins_assessed", "weighted_mean_depth_cv", "max_depth_cv")
    source = "contig header depth"
    if bins is None:
        return status_only(sample, tool, track, "depth_consistency", metrics, source, NOT_APPLICABLE)
    if not any(contigs[c]["depth"] is not None for cs in bins.values() for c in cs):
        return status_only(sample, tool, track, "depth_consistency", metrics, source, "no_depth_headers")
    cvs = []
    for cs in bins.values():
        members = [contigs[c] for c in cs if contigs[c]["depth"] is not None and contigs[c]["length"]]
        total = sum(m["length"] for m in members)
        if len(members) < 2 or not total:
            continue
        mean = sum(m["length"] * m["depth"] for m in members) / total
        if mean <= 0:
            continue
        variance = sum(m["length"] * (m["depth"] - mean) ** 2 for m in members) / total
        cvs.append((math.sqrt(variance) / mean, total))
    if not cvs:
        return status_only(sample, tool, track, "depth_consistency", metrics, source, "no_multi_contig_bins")
    weight = sum(w for _, w in cvs)
    return [row(sample, tool, track, "depth_consistency", "bins_assessed", len(cvs), source),
            row(sample, tool, track, "depth_consistency", "weighted_mean_depth_cv", sum(c * w for c, w in cvs) / weight, source),
            row(sample, tool, track, "depth_consistency", "max_depth_cv", max(c for c, _ in cvs), source)]


# ---- assembly graph -----------------------------------------------------------------------------------------------------------------------------------------

def read_graph(path):
    """(segment names, {(name, end)} of ends that have a link, links as pairs of ends). End is 'h' (head, the + start) or 't' (tail)."""
    segments, links = set(), []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if parts[0] == "S" and len(parts) > 1:
                segments.add(parts[1])
            elif parts[0] == "L" and len(parts) >= 5:
                a_end = "t" if parts[2] == "+" else "h"
                b_end = "h" if parts[4] == "+" else "t"
                links.append(((parts[1], a_end), (parts[3], b_end)))
    return segments, links


def segment_ids(segments):
    """The first token of a segment name, the way contig ids are (a SPAdes segment is the contig's whole name)."""
    return {s.split()[0]: s for s in segments}


def closure_rows(sample, tool, track, bins, graph):
    metrics = ("bins_assessed", "bins_closed", "open_ends")
    source = "assembly_graph.gfa"
    if graph is None:
        return status_only(sample, tool, track, "graph_closure", metrics, source, "no_graph")
    if bins is None:
        return status_only(sample, tool, track, "graph_closure", metrics, source, NOT_APPLICABLE)
    segments, links = graph
    names = segment_ids(segments)
    assessed = closed = open_ends = 0
    for cs in bins.values():
        members = {names.get(copy_number.normalise_id(c)) or names.get(c) for c in cs}
        members.discard(None)
        if len(members) * 2 <= len(cs):
            continue                       # the graph does not name most of this bin's contigs
        linked = set()
        for a, b in links:
            if a[0] in members and b[0] in members:
                linked.add(a)
                linked.add(b)
        ends = {(m, e) for m in members for e in ("h", "t")}
        missing = len(ends - linked)
        assessed += 1
        closed += missing == 0
        open_ends += missing
    if not assessed:
        return status_only(sample, tool, track, "graph_closure", metrics, source, "names_not_matched")
    return [row(sample, tool, track, "graph_closure", "bins_assessed", assessed, source),
            row(sample, tool, track, "graph_closure", "bins_closed", closed, source),
            row(sample, tool, track, "graph_closure", "open_ends", open_ends, source)]


# ---- content ------------------------------------------------------------------------------------------------------------------------------------------------

def annotate(fasta, workdir):
    """(feature rows, provenance dict) from annotate_reference.py on a predicted FASTA, or ([], {"error": ...}). Replaced by the tests."""
    out, provenance = Path(workdir) / "features.tsv", Path(workdir) / "provenance.json"
    command = [sys.executable, str(ANNOTATE), "--reference", str(fasta), "--out", str(out), "--provenance", str(provenance), "--isescan-scope", "all", "--cache-dir", ""]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=int(os.environ.get("REFERENCE_FREE_ANNOTATION_TIMEOUT", "3600")))
    except (OSError, subprocess.TimeoutExpired) as error:
        return [], {"error": str(error)}
    if done.returncode or not provenance.is_file():
        return [], {"error": (done.stderr or done.stdout)[-300:]}
    features = read_tsv_rows(out, comments=False, missing=list) if out.is_file() else []
    return features, json.loads(provenance.read_text(encoding="utf-8"))


def callers_of(provenance):
    """{caller: its record} from annotate_reference.py's provenance. The file nests them under "callers" (next to amr_calls, insertion_sequence_loci ...); a flat dict of callers, which
    older callers of this function passed, is accepted too. Reading the top level of the real file found no caller, so every content metric came out blank (not_evaluated)."""
    nested = provenance.get("callers")
    return nested if isinstance(nested, dict) else provenance


def content_rows(sample, tool, track, fasta, enabled=True):
    source = "annotate_reference.py"
    if not enabled:
        return status_only(sample, tool, track, "content", tuple(CONTENT_TYPES), source, "not_evaluated")
    with tempfile.TemporaryDirectory(prefix="rfe_annotation_") as workdir:
        features, provenance = annotate(fasta, workdir)
    if "error" in provenance:
        return status_only(sample, tool, track, "content", tuple(CONTENT_TYPES), source, "failed")
    rows = []
    for metric, kinds in CONTENT_TYPES.items():
        callers = {name: info for name, info in callers_of(provenance).items() if isinstance(info, dict) and _handles(name, kinds)}
        ran = [i for i in callers.values() if i.get("status") == "ok"]
        if not ran:
            reasons = sorted({str(i.get("status", "not_evaluated")) for i in callers.values()}) or ["not_evaluated"]
            rows.append(row(sample, tool, track, "content", metric, "", source, reasons[0]))
            continue
        count = sum(1 for f in features if f.get("feature_type") in kinds)
        rows.append(row(sample, tool, track, "content", metric, count, source + " (" + ", ".join(sorted(n for n, i in callers.items() if i.get("status") == "ok")) + ")"))
    return rows


def _handles(caller, kinds):
    """Which callers can find the feature types in `kinds` (annotate_reference.py names them)."""
    if "replicon" in kinds:
        return caller == "mob_typer" or caller.startswith("abricate_replicon")
    if "mob" in kinds:
        return caller == "mob_typer"
    if "amr" in kinds:
        return caller in ("abricate_amr", "amrfinder")
    if "insertion_sequence" in kinds:
        return caller in ("isescan", "isfinder")
    return caller == "barrnap"


# ---- structural evidence and the isolate ---------------------------------------------------------------------------------------------------------------------

def structural_rows(sample, tool, track, results_dir):
    path = Path(results_dir) / sample / f"pred_{tool}.structural_evidence.validation.json"
    if not path.is_file():
        return []
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return status_only(sample, tool, track, "structural", ("validated_closure_items",), path.name, "unreadable")
    sources = sorted({i.get("evidence_source", "") for i in report.get("validated_closure_items", []) if i.get("evidence_source")})
    return [row(sample, tool, track, "structural", "validated_closure_items", len(report.get("validated_closure_items", [])), ", ".join(sources) or path.name,
                "ok" if report.get("status") == "validated" else str(report.get("status", "invalid")))]


def isolate_rows(sample, track, data_dir, meta):
    sample_dir = Path(data_dir) / sample
    bases = coverage.stored_read_bases(sample_dir)
    if bases is None and track == "short_read":
        bases = coverage.counted_read_bases(sample_dir, (meta.get("sra_run") or "").strip())
    features = coverage.features_of(sample_dir, meta.get("organism"), meta.get("gram_group"), bases)
    rows = []
    for metric in coverage.MEASURED:
        value = number(features.get(metric))
        rows.append(row(sample, "", track, "isolate", metric, features.get(metric, ""), "contigs.fasta" if metric != "read_depth_x" else "reads / own assembly",
                        "ok" if value is not None else "not_measured"))
    return rows


# ---- consensus between tools --------------------------------------------------------------------------------------------------------------------------------

def single_tool_loci(sample_dir, bins_by_tool, annotate_content):
    """{contig: {"amr_loci": n, "is_loci": n}} for the contigs only one tool placed, or None when none of them was annotated (no caller ran, or annotation is off).

    Only those contigs are annotated, so the cost does not grow with the assembly. A count the callers could not give is left out of the dict (the column stays blank)."""
    if not annotate_content:
        return None
    members = {}
    for tool, bins in bins_by_tool.items():
        for contigs in bins.values():
            for contig in contigs:
                members.setdefault(contig, set()).add(tool)
    singles = sorted(c for c, tools in members.items() if len(tools) == 1)
    path = Path(sample_dir) / "contigs.fasta"
    if len(bins_by_tool) < 2 or not singles or not path.is_file():
        return None
    sequences = checks.read_fasta(path)
    with tempfile.TemporaryDirectory(prefix="rfe_consensus_") as workdir:
        fasta = Path(workdir) / "single_tool_contigs.fasta"
        fasta.write_text("".join(f">{c}\n{sequences[c]}\n" for c in singles if c in sequences), encoding="utf-8")
        features, provenance = annotate(fasta, workdir)
    if "error" in provenance:
        return None
    ran = lambda kinds: any(i.get("status") == "ok" for n, i in callers_of(provenance).items() if isinstance(i, dict) and _handles(n, kinds))
    have_amr, have_is = ran(("amr",)), ran(("insertion_sequence",))
    if not (have_amr or have_is):
        return None
    loci = {}
    for contig in singles:
        found = {}
        if have_amr:
            found["amr_loci"] = sum(1 for f in features if f.get("sequence_id") == contig and f.get("feature_type") == "amr")
        if have_is:
            found["is_loci"] = sum(1 for f in features if f.get("sequence_id") == contig and f.get("feature_type") == "insertion_sequence")
        loci[contig] = found
    return loci


# ---- the isolate's tools ------------------------------------------------------------------------------------------------------------------------------------

def one_isolate(sample, track, tools, meta, results_dir, data_dir, annotate_content, run_checks=False, consensus=None):
    sample_dir = Path(data_dir) / sample
    contigs_path = sample_dir / "contigs.fasta"
    contigs = copy_number.read_contigs(str(contigs_path)) if contigs_path.is_file() else {}
    index = copy_number.build_lookup_index(contigs)
    graph_path = sample_dir / "assembly_graph.gfa"
    graph = read_graph(graph_path) if graph_path.is_file() else None
    rows = isolate_rows(sample, track, data_dir, meta)
    bins = {}
    for tool in tools:
        path = Path(results_dir) / sample / f"pred_{tool}.bins.tsv"
        bins[tool] = resolved_bins(str(path), contigs, index) if contigs and path.is_file() else None
    eligible = {t: b for t, b in bins.items() if b}
    lengths = {c: v["length"] for c, v in contigs.items() if v["length"]}
    rows += agreement_rows(sample, track, eligible, tools, lengths)
    for tool in tools:
        rows += depth_rows(sample, tool, track, bins[tool], contigs) if contigs else status_only(sample, tool, track, "depth_consistency", ("bins_assessed",), "contigs.fasta", "no_assembly")
        rows += closure_rows(sample, tool, track, bins[tool], graph)
        fasta = Path(results_dir) / sample / f"pred_{tool}.plasmid.fasta"
        rows += content_rows(sample, tool, track, fasta, annotate_content) if fasta.is_file() and fasta.stat().st_size else status_only(
            sample, tool, track, "content", tuple(CONTENT_TYPES), "annotate_reference.py", "no_prediction")
        rows += structural_rows(sample, tool, track, results_dir)
    if run_checks:
        fastas = {t: Path(results_dir) / sample / f"pred_{t}.plasmid.fasta" for t in tools}
        threads = os.environ.get("THREADS") or os.environ.get("PLASBENCH_THREADS") or "4"
        info = {}
        observed = checks.observe(fastas, sample_dir, (meta.get("sra_run") or "").strip(), track, threads=int(threads) if str(threads).isdigit() else 4, info=info)
        if info:     # whether a check stopped at its cap: the reads beyond it were not looked at
            rows += [row(sample, "", track, "isolate", metric, value, "reads") for metric, value in (
                ("map_pairs_used", info["pairs"]), ("map_pairs_capped", int(info["pairs"] >= info["map_pairs"])),
                ("kmer_pairs_used", min(info["pairs"], info["kmer_pairs"])), ("kmer_pairs_capped", int(info["pairs"] >= info["kmer_pairs"])))]
        for tool in tools:
            rows += [row(sample, tool, track, category, metric, value, source, status) for category, metric, value, source, status in observed.get(tool, [])]
    if consensus is not None and eligible:
        loci = single_tool_loci(sample_dir, eligible, annotate_content)
        consensus += checks.consensus_rows(sample, eligible, contigs, loci)
    return rows


def checks_enabled():
    """REFERENCE_FREE_CHECKS: on (default) or off."""
    return os.environ.get("REFERENCE_FREE_CHECKS", "on").strip().lower() != "off"


def build(scores, tool_status, sample_sheet, results_dir, data_dir, scope, annotate_content=True, run_checks=None, consensus=None):
    """(rows, samples). run_checks: read mapping, k-mer support and core genes (default: REFERENCE_FREE_CHECKS). consensus: a list that receives the consensus rows."""
    run_checks = checks_enabled() if run_checks is None else run_checks
    sheet = read_tsv_rows(sample_sheet, missing=list)
    meta = {r.get("sample_id"): r for r in sheet}
    scored = {r.get("sample") for r in read_tsv_rows(scores, comments=False, missing=list)}
    wanted = reference_free_samples(sheet, scored) if scope == "reads_only" else {r.get("sample_id") for r in sheet} if scope == "all" else set()
    tools = {}
    for r in read_tsv_rows(tool_status, comments=False, missing=list):
        if r.get("sample") in wanted and r.get("status") in ("completed", "reused"):
            tools.setdefault(r["sample"], set()).add(r["tool"])
    track = os.environ.get("ANALYSIS_TRACK", "short_read")
    rows = []
    for sample in sorted(wanted):
        if sample in tools:
            rows += one_isolate(sample, track, sorted(tools[sample]), meta.get(sample, {}), results_dir, data_dir, annotate_content, run_checks, consensus)
    return rows, sorted(s for s in wanted if s in tools)


def write(prefix, rows, samples, scope, consensus=None):
    from evidence_coverage import write_tsv
    write_tsv(prefix + ".reference_free_evidence.tsv", FIELDS, rows)
    if consensus is not None:
        write_tsv(prefix + ".reference_free_consensus.tsv", CONSENSUS_FIELDS, consensus)
    record = {"generated_at": datetime.now(timezone.utc).isoformat(), "scope": scope, "samples": samples, "rows": len(rows),
              "meaning": "Descriptive evidence about predictions for isolates without a reference. Not a score, not accuracy, and read by no scorer, ranking or recommender. "
                         "Not validated against hidden references yet.",
              "consensus_rows": None if consensus is None else len(consensus),
              "categories": sorted({r["category"] for r in rows}), "blank_value": "not measured, never zero"}
    Path(prefix + ".reference_free_evidence.provenance.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("scores", "tool-status", "sample-sheet", "results-dir", "data-dir", "out-prefix"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--scope", choices=SCOPES, default=os.environ.get("REFERENCE_FREE_EVIDENCE_SCOPE", "reads_only"))
    parser.add_argument("--no-annotation", action="store_true", help="leave the content category not_evaluated (no annotation caller is run)")
    parser.add_argument("--no-checks", action="store_true", help="skip read mapping, k-mer support and core genes (REFERENCE_FREE_CHECKS=off does the same)")
    args = parser.parse_args(argv)
    if args.scope == "off":
        print("[reference_free_evidence] REFERENCE_FREE_EVIDENCE_SCOPE=off: not written")
        return 0
    consensus = []
    rows, samples = build(args.scores, args.tool_status, args.sample_sheet, args.results_dir, args.data_dir, args.scope, not args.no_annotation,
                          False if args.no_checks else None, consensus)
    write(args.out_prefix, rows, samples, args.scope, consensus)
    print(f"[reference_free_evidence] {len(samples)} isolate(s), {len(rows)} row(s) -> {args.out_prefix}.reference_free_evidence.tsv; {len(consensus)} contig(s) in "
          f"{args.out_prefix}.reference_free_consensus.tsv (descriptive; not a score)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
