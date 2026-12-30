#!/usr/bin/env python3
"""
pefr_structure.py -- stage 3 of PEFR for an isolate with no reference: the repeat switches of the assembly graph, the bridges that long reads give them, Hi-C cohesion of each bin, the walks the
evidence locks, and a conditional reconstruction (docs/PEFR.md; formulas in the README section "Phase three"; pefr_graph.py, pefr_orthogonal.py).

It reads the isolate's data folder (contigs.fasta, assembly_graph.gfa, optional long_reads.fastq and hic_R1/R2.fastq), each tool's bins, and writes beside the other benchmark tables:

  prefix.pefr_bridges.tsv                sample, prev, node, next, support, source        long-read bridges across a contig (oriented, as name+ / name-)
  prefix.pefr_hic.tsv                    sample, contig_a, contig_b, contacts             Hi-C pairs between contigs
  prefix.pefr_switches.tsv               sample, segment, length, predecessors, successors, pairings, bridged, state     every repeat switch of the graph and whether its pairing is known
  prefix.pefr_walks.tsv                  sample, walk, segments, length, copy_ratio, state, reason, alternatives         plasmid-candidate cycles: locked or abstained
  prefix.pefr_reconstruction.tsv         sample, walk, segments, length, status, reason                                   what was written, and what was not and why
  prefix.pefr_graph_identifiability.tsv  the audit's identifiability columns, producer plasbench-pefr-graph
  prefix.pefr_orthogonal_evidence.tsv    sample, tool, ... in the evidence table's format: locked_walk_share, long_read_closed_walks, hic_cohesion_enrichment
  results/<sample>/pefr_reconstruct/pefr_reconstruct.plasmid.fasta and .bins.tsv     the LOCKED walks only; never scored as a tool unless a person registers it

The reconstruction is conditional: a walk is written only if every repeat passage it makes is bridged by data other than the assembly's own reads, and the list of what was NOT written, with
the pairings that remain open, is part of the output. Nothing is guessed between alternatives. A blank value is "not measured", never zero.

  pefr_structure.py --results-dir results --data-dir data --sample-sheet samples.tsv --out-prefix results/benchmark
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pefr_guard import guarded, safe_name  # noqa: E402
import copy_number  # noqa: E402
import pefr_audit  # noqa: E402
import pefr_depth  # noqa: E402
import pefr_graph as pg  # noqa: E402
import pefr_orthogonal as orth  # noqa: E402
import reference_free_checks as checks  # noqa: E402
import reference_free_evidence as rfe  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

REACH = 600
SWITCH_FIELDS = ["sample", "segment", "length", "predecessors", "successors", "pairings", "bridged", "state"]
WALK_FIELDS = ["sample", "walk", "segments", "length", "copy_ratio", "state", "reason", "alternatives"]
RECON_FIELDS = ["sample", "walk", "segments", "length", "status", "reason"]
IDENT_FIELDS = ["sample", "producer", "state", "switches", "abstained", "reason", "status"]
PRODUCER = "plasbench-pefr-graph"
SEPARATE = ("long_reads",)


def fmt(v):
    return "" if v is None or v == "" else (f"{v:.4f}" if isinstance(v, float) else str(v))


def ratios_of(graph):
    """Copy ratio of each segment to the chromosome, from the GFA's depth tags and the sequences (GC-corrected as pefr_depth does); {} when no depth."""
    contigs = {n: {"length": s["length"], "gc": pefr_depth.gc_content(s["seq"]) if s["seq"] else None, "depth": s["depth"]} for n, s in graph["segments"].items()}
    result = pefr_depth.correct_depth(contigs)
    return {n: e["ratio"] for n, e in result["table"].items()}


def match(name, graph_names):
    if name in graph_names:
        return name
    words = name.split()
    if not words:
        return None
    for g in graph_names:
        if g.split() and g.split()[0] == words[0]:
            return g
    return None


def sample_rows(sample, sample_dir, results_dir, tools, track, threads, reach, use_long=True, use_hic=True):
    """Everything for one isolate: returns a dict of row lists (None-safe)."""
    out = {k: [] for k in ("bridges", "hic", "switches", "walks", "recon", "ident", "evidence")}
    gfa, contigs_path = Path(sample_dir) / "assembly_graph.gfa", Path(sample_dir) / "contigs.fasta"
    if not gfa.is_file():
        out["ident"].append({"sample": sample, "producer": PRODUCER, "state": "not_assessed", "switches": "", "abstained": "", "reason": "no assembly graph for this isolate", "status": "not_written"})
        return out
    graph = pg.read_gfa(str(gfa))
    if not graph["segments"] or not any(s["seq"] for s in graph["segments"].values()):
        out["ident"].append({"sample": sample, "producer": PRODUCER, "state": "not_assessed", "switches": "", "abstained": "", "reason": "the graph carries no segment sequences", "status": "not_written"})
        return out
    ratios = ratios_of(graph)
    bridges, source = {}, ""
    long_reads = orth.find_long_reads(sample_dir) if use_long else None
    if long_reads and contigs_path.is_file():
        try:
            reads = orth.parse_paf(orth.run_long(str(contigs_path), str(long_reads), threads))
            for (p, m, s), n in sorted(orth.bridges(reads).items()):
                out["bridges"].append({"sample": sample, "prev": p, "node": m, "next": s, "support": n, "source": "long_reads"})
            bridges = pg.read_bridges(out["bridges"])
            source = "long_reads"
        except (OSError, RuntimeError):
            pass
    sw = pg.switches(graph, reach, bridges)
    state, reason = pg.identifiability(sw)
    for s in sw:
        out["switches"].append({"sample": sample, "segment": s["node"][0], "length": s["length"], "predecessors": ";".join(f"{a}{b}" for a, b in s["predecessors"]),
                                "successors": ";".join(f"{a}{b}" for a, b in s["successors"]), "pairings": s["pairings"],
                                "bridged": ";".join(f"{p[0]}{p[1]}>{q[0]}{q[1]}" for p, q in s["bridged"]), "state": s["state"]})
    out["ident"].append({"sample": sample, "producer": PRODUCER, "state": state, "switches": len(sw), "abstained": sum(1 for s in sw if s["state"] in ("ambiguous", "partly_resolved")),
                         "reason": reason + ("" if source else "; no long reads or other separate data were available to bridge them"), "status": "written"})
    walks, cut = pg.walks(graph, sw, bridges, ratios)
    for w in walks:
        out["walks"].append({"sample": sample, "walk": w["id"], "segments": ";".join(f"{n}{o}" for n, o in w["cycle"]), "length": w["length"], "copy_ratio": fmt(w["copy_ratio"]),
                             "state": w["state"], "reason": w["reason"] + ("; the cycle search was cut short" if cut else ""), "alternatives": ";".join(w["alternatives"])})
    fasta = []
    for w in walks:
        sequence = pg.sequence_of(graph, w["cycle"]) if w["state"] == "locked" and source in SEPARATE else None
        if sequence:
            fasta.append((w["id"], sequence, w))
            out["recon"].append({"sample": sample, "walk": w["id"], "segments": ";".join(w["segments"]), "length": len(sequence), "status": "written", "reason": "every repeat passage is bridged by long reads"})
        elif w["state"] == "locked" and source in SEPARATE:
            out["recon"].append({"sample": sample, "walk": w["id"], "segments": ";".join(w["segments"]), "length": w["length"], "status": "not_written",
                                 "reason": "locked, but a segment has no sequence or a link overlaps by more than plain matches, so the sequence cannot be built correctly"})
        else:
            why = ("no separate data (long reads) bridged its repeat passages" if w["state"] == "locked" else w["reason"])
            out["recon"].append({"sample": sample, "walk": w["id"], "segments": ";".join(w["segments"]), "length": w["length"], "status": "not_written", "reason": why})
    if fasta:
        folder = Path(results_dir) / sample / "pefr_reconstruct"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "pefr_reconstruct.plasmid.fasta").write_text("".join(f">{wid}\n{seq}\n" for wid, seq, _ in fasta), encoding="utf-8")
        (folder / "pefr_reconstruct.bins.tsv").write_text("bin_id\tsequence_id\n" + "".join(f"{wid}\t{n}\n" for wid, _, w in fasta for n in dict.fromkeys(w["segments"])), encoding="utf-8")
    # contacts
    counts, lengths = {}, {n: s["length"] for n, s in graph["segments"].items()}
    hic = orth.find_hic(sample_dir) if use_hic else None
    if hic and contigs_path.is_file():
        try:
            counts = orth.contacts(orth.run_hic(str(contigs_path), str(hic[0]), str(hic[1]), threads))
            out["hic"] = [{"sample": sample, "contig_a": a, "contig_b": b, "contacts": n, "expected_share_weight": ""} for (a, b), n in sorted(counts.items())]
        except (OSError, RuntimeError):
            counts = {}
    # per tool evidence
    contigs = copy_number.read_contigs(str(contigs_path)) if contigs_path.is_file() else {}
    index = copy_number.build_lookup_index(contigs) if contigs else {}
    names = set(graph["segments"])
    for tool in (t for t in tools if safe_name(t)):
        bins_path = Path(results_dir) / sample / f"pred_{tool}.bins.tsv"
        bins = rfe.resolved_bins(str(bins_path), contigs, index) if contigs and bins_path.is_file() else None
        same = rfe.uses("graph_closure", tool)
        segs = {b: {match(c, names) for c in members} - {None} for b, members in (bins or {}).items()}
        shares, closed, enrich = [], 0, []
        for b, members in segs.items():
            if not members:
                continue
            share = pg.locked_share(members, walks, graph)
            if share is not None:
                shares.append(share)
            closed += sum(1 for w in walks if w["state"] == "locked" and set(w["segments"]) <= members)
            if counts:
                e = orth.min_pair_enrichment(members, lengths, counts)
                if e:
                    enrich.append(e[0])
        base = lambda cat, metric, value, status, src: rfe.row(sample, tool, track, cat, metric, value, src, status, same if cat != "hic" else "no")
        if source in SEPARATE and shares:
            out["evidence"] += [base("locked_walks", "locked_walk_share", min(shares), "ok", "long-read bridges across the graph's repeats"),
                                base("structural", "long_read_closed_walks", closed, "ok", "long-read bridges across the graph's repeats")]
        else:
            status = "no_orthogonal_bridges" if source not in SEPARATE else ("no_bins" if not bins else "no_walk_evidence")
            out["evidence"] += [base("locked_walks", "locked_walk_share", "", status, "long reads"), base("structural", "long_read_closed_walks", "", status, "long reads")]
        out["evidence"].append(base("hic", "hic_cohesion_enrichment", min(enrich) if enrich else "", "ok" if enrich else ("no_hic" if not counts else "single_contig_bins"), "Hi-C contacts"))
    return out


def collect(evidence_rows, results_dir, data_dir, sheet, threads=4, reach=REACH, use_long=True, use_hic=True):
    meta = {r.get("sample_id"): r for r in sheet}
    by_sample, track = {}, {}
    for r in evidence_rows:
        if r.get("tool"):
            by_sample.setdefault(r["sample"], set()).add(r["tool"])
        track[r.get("sample", "")] = r.get("analysis_track") or "short_read"
    acc = {k: [] for k in ("bridges", "hic", "switches", "walks", "recon", "ident", "evidence")}
    for sample in sorted(by_sample):
        if not safe_name(sample):
            acc["ident"].append({"sample": sample, "producer": PRODUCER, "state": "not_assessed", "switches": "", "abstained": "", "reason": "the sample name is not a plain folder name, so no folder is read or written for it", "status": "not_written"})
            continue
        got = sample_rows(sample, Path(data_dir) / sample, results_dir, sorted(by_sample[sample]), track.get(sample, "short_read"), threads, reach, use_long, use_hic)
        for k in acc:
            acc[k] += got[k]
    return acc


def write_all(prefix, acc):
    from evidence_coverage import write_tsv
    Path(prefix).parent.mkdir(parents=True, exist_ok=True)
    for name, fields, key in (("pefr_bridges", orth.BRIDGE_FIELDS, "bridges"), ("pefr_hic", orth.HIC_FIELDS, "hic"), ("pefr_switches", SWITCH_FIELDS, "switches"),
                              ("pefr_walks", WALK_FIELDS, "walks"), ("pefr_reconstruction", RECON_FIELDS, "recon"), ("pefr_graph_identifiability", IDENT_FIELDS, "ident"),
                              ("pefr_orthogonal_evidence", rfe.FIELDS, "evidence")):
        write_tsv(f"{prefix}.{name}.tsv", fields, acc[key])


@guarded
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--sample-sheet")
    parser.add_argument("--evidence", help="default: <results-dir>/benchmark.reference_free_evidence.tsv")
    parser.add_argument("--out-prefix")
    parser.add_argument("--reach", type=int, default=REACH, help="bases a short-read pair can span across a repeat (default %d: about twice the insert)" % REACH)
    parser.add_argument("--threads", type=int, default=int(os.environ.get("THREADS", "4") if str(os.environ.get("THREADS", "4")).isdigit() else 4))
    parser.add_argument("--no-long-reads", action="store_true")
    parser.add_argument("--no-hic", action="store_true")
    args = parser.parse_args(argv)
    if args.reach < 1:
        print("pefr_structure: --reach must be at least 1 base", file=sys.stderr)
        return 2
    prefix = args.out_prefix or str(Path(args.results_dir) / "benchmark")
    path = args.evidence or str(Path(args.results_dir) / "benchmark.reference_free_evidence.tsv")
    if not Path(path).is_file():
        print(f"pefr_structure: {path} does not exist; run stage 6 first", file=sys.stderr)
        return 2
    sheet = read_tsv_rows(args.sample_sheet, missing=list) if args.sample_sheet else []
    acc = collect(read_tsv_rows(path, missing=list, empty_is_missing=True), args.results_dir, args.data_dir, sheet, args.threads, args.reach, not args.no_long_reads, not args.no_hic)
    write_all(prefix, acc)
    locked = sum(1 for w in acc["walks"] if w["state"] == "locked")
    print(f"pefr_structure: {len(acc['switches'])} switch(es), {len(acc['walks'])} candidate walk(s) ({locked} locked), {sum(1 for r in acc['recon'] if r['status'] == 'written')} written, "
          f"{len(acc['bridges'])} bridge(s) -> {prefix}.pefr_*.tsv (descriptive; not a score)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
