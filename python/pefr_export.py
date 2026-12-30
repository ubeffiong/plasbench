#!/usr/bin/env python3
"""
pefr_export.py -- PEFR stage 4: the results a person can open (docs/PEFR.md). For each isolate that has an assembly graph it writes, under results/<sample>/pefr_inference/:

  equivalence_classes.json   the locked core (closed walks every repeat switch of which the reads pair), the abstained regions (each repeat switch whose pairings the reads cannot tell apart,
                             with the alternative walks through it), the isolate's identifiability and why, the next steps, and the posterior of each prediction, with the SHA-256 of the graph.
                             Several walks that the data cannot tell apart are one equivalence class, not a failure: the short reads do not carry the information.
  bandage_nodes.csv          node, colour, label in the layout Bandage reads when it loads CSV data (the file can be loaded beside assembly_graph.gfa); colours: green = in a locked walk,
                             orange = in an abstained walk only, grey = chromosome-like (not offered as a plasmid), blue = other. Opening it in Bandage has not been checked here.

and one table, prefix.pefr_exports.tsv (sample, file, kind, sha256, status), listing what was written. Descriptive; read by no scorer, ranking or recommender. A prediction that has no graph
gets no file and a row saying why.

  pefr_export.py --results-dir results --data-dir data --out-prefix results/benchmark
"""
import argparse
import csv
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pefr_guard import guarded, safe_name  # noqa: E402
import pefr_audit  # noqa: E402
import pefr_graph as pg  # noqa: E402
import pefr_structure as ps  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

EXPORT_FIELDS = ["sample", "file", "kind", "sha256", "status"]
COLOURS = {"locked": "#2e9e44", "abstained": "#e8892b", "chromosome": "#9a9a9a", "other": "#3b78c4"}


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _rows(prefix, name):
    return read_tsv_rows(f"{prefix}.{name}.tsv", missing=list, empty_is_missing=True)


def _count(text):
    """A whole number from a table cell: 3, '3', '3.0'; anything else (blank, text, nan, a negative) is 0."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return 0
    return int(value) if value == value and 0 <= value < 1e15 else 0


def _segments(text):
    return [t for t in (text or "").replace(",", ";").split(";") if t]


def build(sample, gfa_path, tables):
    """(json document, node rows) for one isolate. tables: {name: [rows]} from the benchmark tables."""
    graph = pg.read_gfa(str(gfa_path))
    mine = lambda name: [r for r in tables.get(name, []) if r.get("sample") == sample]
    walks = mine("pefr_walks")
    locked = [w for w in walks if w.get("state") == "locked"]
    abstained = [w for w in walks if w.get("state") == "abstained"]
    switches = mine("pefr_switches")
    ident = mine("pefr_graph_identifiability") + mine("pefr_identifiability")
    order = ("not_identifiable", "supported_not_unique", "resolved")
    shown = sorted((r for r in ident if r.get("state") in order), key=lambda r: order.index(r["state"]))
    open_switches = [s for s in switches if s.get("state") in ("ambiguous", "partly_resolved", "short_bridgeable")]
    doc = {
        "sample": sample,
        "graph_sha256": sha256_of(gfa_path),
        "identifiability": {"state": shown[0]["state"] if shown else "not_assessed", "reason": shown[0].get("reason", "") if shown else "no identifiability row",
                            "producers": sorted({r.get("producer", "") for r in ident if r.get("producer")})},
        "locked_core": [{"walk": w.get("walk", ""), "segments": _segments(w.get("segments")), "length": _count(w.get("length")), "copy_ratio": w.get("copy_ratio", "")} for w in locked],
        "equivalence_classes": [{"switch": s.get("segment", ""), "state": s["state"], "pairings": _count(s.get("pairings")), "bridged": len(_segments(s.get("bridged"))),      # the table holds the bridged pairings as text, a;b;c
                                 "alternatives": [{"walk": w.get("walk", ""), "segments": _segments(w.get("segments"))} for w in abstained if s.get("segment") in _segments(w.get("segments"))]}
                                for s in open_switches],
        "abstained_walks": [{"walk": w.get("walk", ""), "segments": _segments(w.get("segments")), "reason": w.get("reason", ""), "alternatives": _segments(w.get("alternatives", ""))} for w in abstained],
        "next_steps": sorted({r["step"] for r in mine("pefr_next_steps") if r.get("step")}),
        "predictions": [{"tool": r.get("tool", ""), "top_hypothesis": r.get("top_hypothesis", ""), "p_plasmid_single": r.get("p_plasmid_single", ""), "log10_bayes_factor_plasmid": r.get("log10_bayes_factor_plasmid", ""),
                         "resolved": r.get("resolved", "")} for r in mine("pefr_posterior_summary")],
        "note": "Descriptive evidence, not a verdict. A locked walk is one the reads pair at every repeat; an equivalence class is a set of walks the reads cannot tell apart.",
    }
    in_locked = {s for w in locked for s in _segments(w["segments"])}
    in_abstained = {s for w in abstained for s in _segments(w["segments"])}
    chromosome = pg.chromosome_like(graph, ps.ratios_of(graph))
    nodes = []
    for name in sorted(graph["segments"]):
        kind = "locked" if name in in_locked else "abstained" if name in in_abstained else "chromosome" if name in chromosome else "other"
        nodes.append({"node": name, "colour": COLOURS[kind], "label": f"{kind} len={graph['segments'][name]['length']}"})
    return doc, nodes


def run(results_dir, data_dir, prefix):
    tables = {n: _rows(prefix, n) for n in ("pefr_walks", "pefr_switches", "pefr_graph_identifiability", "pefr_identifiability", "pefr_next_steps", "pefr_posterior_summary")}
    samples = sorted({r["sample"] for rows in tables.values() for r in rows if r.get("sample")})
    out = []
    for sample in samples:
        if not safe_name(sample):
            out.append({"sample": sample, "file": "", "kind": "equivalence_classes", "sha256": "", "status": "unsafe_sample_name"})
            continue
        gfa = Path(data_dir) / sample / "assembly_graph.gfa"
        if not gfa.is_file():
            out.append({"sample": sample, "file": "", "kind": "equivalence_classes", "sha256": "", "status": "no_assembly_graph"})
            continue
        folder = Path(results_dir) / sample / "pefr_inference"
        folder.mkdir(parents=True, exist_ok=True)
        doc, nodes = build(sample, gfa, tables)
        jpath, cpath = folder / "equivalence_classes.json", folder / "bandage_nodes.csv"
        jpath.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        with open(cpath, "w", encoding="utf-8", newline="") as handle:         # csv quoting: a segment name may hold a comma or a quote
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["node", "colour", "label"])
            writer.writerows([n["node"], n["colour"], n["label"]] for n in nodes)
        out += [{"sample": sample, "file": str(jpath), "kind": "equivalence_classes", "sha256": sha256_of(jpath), "status": "written"},
                {"sample": sample, "file": str(cpath), "kind": "bandage_nodes", "sha256": sha256_of(cpath), "status": "written"}]
    return out


@guarded
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark (the PEFR tables are read from here too)")
    args = parser.parse_args(argv)
    prefix = args.out_prefix or str(Path(args.results_dir) / "benchmark")
    rows = run(args.results_dir, args.data_dir, prefix)
    write_tsv(prefix + ".pefr_exports.tsv", EXPORT_FIELDS, rows)
    print(f"pefr_export: {sum(1 for r in rows if r['status'] == 'written')} file(s) written, {sum(1 for r in rows if r['status'] != 'written')} isolate(s) without a graph "
          f"-> {prefix}.pefr_exports.tsv (descriptive; not a score)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
