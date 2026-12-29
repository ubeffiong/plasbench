#!/usr/bin/env python3
"""Score plasmid reconstruction on the assembly graph, and bound it by what the graph allows.

Most tools label contigs; some (gplas2, plASgraph2) label graph segments, and a contig-level score
cannot say whether a plasmid's segments were joined into one molecule. This scores on the graph
itself, and also gives a ceiling: the best any tool could do from this graph.

Inputs: an assembly graph (GFA 1: S lines with a sequence or LN:i, L lines), a table naming the
truth label of each segment (`node`, `truth`: a plasmid id, or `chromosome`), optionally each truth
plasmid's true length (`plasmid`, `length_bp`), and per tool a table of predicted bins
(`node`, `bin`; an empty bin, `0`, `chromosome` or `unbinned` means not plasmid).

Per tool, node level (bases of segments, plasmid against not): precision, recall, F1.
Per tool and truth plasmid, path level:
  whole       every truth segment of the plasmid sits in ONE predicted bin, and the bin holds nothing else
  merged      all its segments are in one bin that also holds other plasmids' or chromosome segments
  fragmented  its segments are spread over several bins (or some are unbinned)
  missed      none of its segments is called plasmid
plus `connected_in_bin`: whether the segments in its best bin are linked to each other in the graph.
Ceiling per truth plasmid (tool-free): `represented_fraction` (segment bases over true length, when
lengths are given), `components` (connected pieces its segments form in the graph) and
`single_molecule_ceiling` (bases of its largest connected piece over true length). A plasmid with
components > 1 cannot be returned as one piece from this graph by any tool, so its loss is the
assembly's, not the tool's. Segment labels come from the truth table the user supplies; this does
not align anything. Descriptive; no score or rank changes. Standard library only.
"""
import argparse
import csv
import re
import sys
from collections import defaultdict

NOT_PLASMID = ("", "0", "chromosome", "unbinned", "none", "NA")
PATH_FIELDS = ("tool", "plasmid", "segments", "bases", "status", "bins", "connected_in_bin", "represented_fraction", "components", "single_molecule_ceiling", "assembly_limited")
NODE_FIELDS = ("tool", "tp_bp", "fp_bp", "fn_bp", "precision", "recall", "f1", "plasmids", "whole", "merged", "fragmented", "missed")


def read_gfa(path):
    lengths, links = {}, defaultdict(set)
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            f = line.rstrip("\n").split("\t")
            if f[0] == "S":
                if len(f) < 3:
                    raise ValueError(f"GFA line {number}: segment needs a name and a sequence")
                tag = next((x for x in f[3:] if x.startswith("LN:i:")), None)
                length = int(tag[5:]) if tag else (len(f[2]) if f[2] != "*" else None)
                if length is None:
                    raise ValueError(f"GFA line {number}: segment {f[1]!r} has neither a sequence nor LN:i")
                lengths[f[1]] = length
            elif f[0] == "L" and len(f) >= 5:
                links[f[1]].add(f[3])
                links[f[3]].add(f[1])
    return lengths, links


def read_labels(path, key, value):
    out = {}
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            out[row[key]] = (row.get(value) or "").strip()
    return out


def components(nodes, links):
    nodes, seen, parts = set(nodes), set(), []
    for start in sorted(nodes):
        if start in seen:
            continue
        stack, part = [start], set()
        while stack:
            n = stack.pop()
            if n in part:
                continue
            part.add(n)
            stack.extend(m for m in links.get(n, ()) if m in nodes and m not in part)
        seen |= part
        parts.append(part)
    return parts


def evaluate(lengths, links, truth, true_lengths, preds):
    plasmids = defaultdict(set)
    for node, label in truth.items():
        if node in lengths and label not in NOT_PLASMID:
            plasmids[label].add(node)
    ceiling = {}
    for p, nodes in plasmids.items():
        parts = components(nodes, links)
        bases = sum(lengths[n] for n in nodes)
        biggest = max(sum(lengths[n] for n in part) for part in parts)
        total = true_lengths.get(p)
        ceiling[p] = {"represented_fraction": min(1.0, bases / total) if total else None, "components": len(parts),
                      "single_molecule_ceiling": min(1.0, biggest / total) if total else None}
    path_rows, node_rows = [], []
    for tool, bins in sorted(preds.items()):
        called = {n for n in lengths if bins.get(n, "") not in NOT_PLASMID}
        is_plasmid = {n for n, lab in truth.items() if n in lengths and lab not in NOT_PLASMID}
        tp = sum(lengths[n] for n in called & is_plasmid)
        fp = sum(lengths[n] for n in called - is_plasmid)
        fn = sum(lengths[n] for n in is_plasmid - called)
        prec = tp / (tp + fp) if tp + fp else None
        rec = tp / (tp + fn) if tp + fn else None
        f1 = 2 * prec * rec / (prec + rec) if prec and rec else (0.0 if prec is not None and rec is not None else None)
        counts = defaultdict(int)
        for p, nodes in sorted(plasmids.items()):
            labels = {bins.get(n, "") for n in nodes}
            called_bins = {b for b in labels if b not in NOT_PLASMID}
            if not called_bins:
                status, best = "missed", ""
            elif len(called_bins) == 1 and labels == called_bins:
                best = next(iter(called_bins))
                members = {n for n in lengths if bins.get(n, "") == best}
                status = "whole" if members <= nodes else "merged"
            else:
                status = "fragmented"
                best = max(called_bins, key=lambda b: sum(lengths[n] for n in nodes if bins.get(n, "") == b))
            counts[status] += 1
            in_best = {n for n in nodes if best and bins.get(n, "") == best}
            connected = "" if not in_best else ("yes" if len(components(in_best, links)) == 1 else "no")
            c = ceiling[p]
            path_rows.append({"tool": tool, "plasmid": p, "segments": len(nodes), "bases": sum(lengths[n] for n in nodes), "status": status,
                              "bins": len(called_bins), "connected_in_bin": connected,
                              "represented_fraction": "" if c["represented_fraction"] is None else f"{c['represented_fraction']:.4f}",
                              "components": c["components"],
                              "single_molecule_ceiling": "" if c["single_molecule_ceiling"] is None else f"{c['single_molecule_ceiling']:.4f}",
                              "assembly_limited": "yes" if c["components"] > 1 else "no"})
        fmt = lambda v: "" if v is None else f"{v:.4f}"  # noqa: E731
        node_rows.append({"tool": tool, "tp_bp": tp, "fp_bp": fp, "fn_bp": fn, "precision": fmt(prec), "recall": fmt(rec), "f1": fmt(f1),
                          "plasmids": len(plasmids), "whole": counts["whole"], "merged": counts["merged"], "fragmented": counts["fragmented"], "missed": counts["missed"]})
    return node_rows, path_rows


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gfa", required=True)
    ap.add_argument("--truth-nodes", required=True, help="TSV: node, truth (plasmid id or chromosome)")
    ap.add_argument("--truth-lengths", help="TSV: plasmid, length_bp")
    ap.add_argument("--pred", action="append", required=True, help="tool=TSV of node, bin; repeatable")
    ap.add_argument("--out", required=True, help="node-level table per tool")
    ap.add_argument("--paths-out", required=True, help="path-level and ceiling table per tool and plasmid")
    args = ap.parse_args(argv)
    try:
        lengths, links = read_gfa(args.gfa)
        truth = read_labels(args.truth_nodes, "node", "truth")
        true_lengths = {k: float(v) for k, v in read_labels(args.truth_lengths, "plasmid", "length_bp").items() if v} if args.truth_lengths else {}
        preds = {}
        for item in args.pred:
            tool, _, path = item.partition("=")
            if not path:
                raise ValueError(f"--pred expects tool=TSV, got {item!r}")
            preds[tool] = read_labels(path, "node", "bin")
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    unknown = sorted(set(truth) - set(lengths))
    if unknown:
        print(f"WARNING: {len(unknown)} truth node(s) are not in the graph and were left out (e.g. {unknown[0]})", file=sys.stderr)
    node_rows, path_rows = evaluate(lengths, links, truth, true_lengths, preds)
    write(args.out, NODE_FIELDS, node_rows)
    write(args.paths_out, PATH_FIELDS, path_rows)
    print(f"wrote {args.out} ({len(node_rows)} tools) and {args.paths_out} ({len(path_rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
