#!/usr/bin/env python3
"""
report_evidence_graph.py -- the assembly graph around one truth plasmid (section ev-graph of the evidence view).

For each isolate with an assembly graph (<results>/<sample>/assembly_graph.gfa), each truth plasmid gets the segments that carry it and their neighbours
within two links. A segment is labelled only when a contig of the same sequence (either strand) aligns to a truth molecule (contigs.fasta and
contigs_vs_ref.paf); otherwise it stays unlabelled. A tool is named on a segment when one of its plasmid records has that sequence. The layout is by
breadth-first distance and segment name, so the same graph always draws the same way. Nothing is scored. Standard library only.
"""
import math
import os

import pefr_graph
import report_common as rc
import report_evidence as ev
import report_evidence_charts as ch
import report_evidence_panels as panels
import report_svg as svg
from failure_causes import fasta_sequences

GRAPH_ID = "ev-graph"
PLASMID_LIMIT, NODE_LIMIT, HOPS = 30, 60, 2
COMPLEMENT = str.maketrans("ACGT", "TGCA")
KINDS = {"this plasmid": "#0072b2", "another plasmid": "#d55e00", "chromosome": "#999999", "not labelled": "#ffffff"}


def both_strands(seq):
    return seq, seq.translate(COMPLEMENT)[::-1]


def alignments(path):
    """{query: (target, start, end)}: the longest primary alignment of each contig that covers at least half of it."""
    best = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            c = line.rstrip("\r\n").split("\t")
            if len(c) < 12 or "tp:A:S" in c[12:]:
                continue
            aligned, length = int(c[3]) - int(c[2]), int(c[1])
            if length and aligned / length >= 0.5 and aligned > best.get(c[0], (0,))[0]:
                best[c[0]] = (aligned, c[5], int(c[7]), int(c[8]))
    return {query: found[1:] for query, found in best.items()}


def load_sample(results_dir, sample):
    """The graph of one isolate with what is known about each segment, or None without a graph."""
    folder = os.path.join(str(results_dir), sample)
    gfa = os.path.join(folder, "assembly_graph.gfa")
    if not os.path.isfile(gfa):
        return None
    graph = pefr_graph.read_gfa(gfa)
    segments = graph["segments"]
    near = {name: set() for name in segments}
    linked = set()
    for (name, sign), targets in graph["succ"].items():
        for other, _other_sign in targets:
            near[name].add(other)
            near[other].add(name)
            linked.add((name, "end" if sign == "+" else "start"))
    by_sequence = {}
    for name, segment in segments.items():
        for seq in both_strands(segment["seq"].upper()):
            by_sequence.setdefault(seq, name)
    molecules = {r.get("sequence_id"): r.get("molecule_type") for r in rc.read_tsv(os.path.join(folder, "truth.tsv")) or []}
    features = rc.read_tsv(os.path.join(folder, "truth_features.tsv")) or []
    truth, marks = {}, {}
    contigs, paf = os.path.join(folder, "contigs.fasta"), os.path.join(folder, "contigs_vs_ref.paf")
    if os.path.isfile(contigs) and os.path.isfile(paf):
        placed = alignments(paf)
        for contig, seq in fasta_sequences(contigs).items():
            name, found = by_sequence.get(seq), placed.get(contig)
            if name and found:
                target, start, end = found
                truth[name] = target
                marks[name] = sorted({f"{f.get('feature_type')} {f.get('label')}" for f in features
                                      if f.get("sequence_id") == target and int(f.get("start") or 0) < end and int(f.get("end") or 0) > start})
    tools = {}
    for entry in sorted(os.listdir(folder)):
        if entry.startswith("pred_") and entry.endswith(".plasmid.fasta"):
            tool = entry[len("pred_"):-len(".plasmid.fasta")]
            for seq in fasta_sequences(os.path.join(folder, entry)).values():
                if seq in by_sequence:
                    tools.setdefault(by_sequence[seq], set()).add(tool)
    dead = {name for name in segments if (name, "start") not in linked or (name, "end") not in linked}
    return {"segments": segments, "near": near, "molecules": molecules, "truth": truth, "marks": marks, "tools": tools, "dead": dead}


def neighbourhood(data, plasmid):
    """({segment: distance from the plasmid's segments}, how many were left out), nearest first and by name."""
    found = {name: 0 for name, target in data["truth"].items() if target == plasmid}
    frontier = sorted(found)
    for hop in range(1, HOPS + 1):
        frontier = sorted({other for name in frontier for other in data["near"][name] if other not in found})
        found.update({name: hop for name in frontier})
    kept = dict(sorted(found.items(), key=lambda kv: (kv[1], kv[0]))[:NODE_LIMIT])
    return kept, len(found) - len(kept)


def layout(data, kept):
    """{segment: (column, row)}: breadth-first layers from the first segment of each connected part, rows in name order."""
    column, offset = {}, 0
    for start in sorted(kept):
        if start in column:
            continue
        layer, depth = [start], offset
        column[start] = depth
        while layer:
            depth += 1
            layer = sorted({o for n in layer for o in data["near"][n] if o in kept and o not in column})
            column.update({name: depth for name in layer})
    rows, position = {}, {}
    for name in sorted(column, key=lambda n: (column[n], n)):
        position[name] = (column[name], rows.get(column[name], 0))
        rows[column[name]] = position[name][1] + 1
    return position


def kind_of(data, name, plasmid):
    target = data["truth"].get(name)
    if target == plasmid:
        return "this plasmid"
    if target is None:
        return "not labelled"
    return "another plasmid" if data["molecules"].get(target) == "PLASMID" else "chromosome"


def draw(data, kept, plasmid, title):
    position = layout(data, kept)
    columns = max(c for c, _r in position.values()) + 1
    rows = max(r for _c, r in position.values()) + 1
    width, height = max(ch.WIDTH, 40 + columns * 90), 40 + rows * 56 + 36

    def at(name):
        c, r = position[name]
        return 40 + c * 90, 30 + r * 56
    body = []
    for name in sorted(kept):
        for other in sorted(data["near"][name]):
            if other in kept and name <= other:
                (x1, y1), (x2, y2) = at(name), at(other)
                body.append(svg.line(x1, y1, x2, y2, ch.GREY, 2) if name != other else
                            f"<circle cx='{x1}' cy='{y1 - 17}' r='9' fill='none' stroke='{ch.GREY}' stroke-width='2'/>")
    for name in sorted(kept):
        x, y = at(name)
        segment, kind = data["segments"][name], kind_of(data, name, plasmid)
        radius = max(6, min(18, 3 * math.log10(max(segment["length"], 10)) + 1))
        ring = " stroke-dasharray='3 2'" if name in data["dead"] else ""
        marks, tools = data["marks"].get(name, []), sorted(data["tools"].get(name, ()))
        depth = "depth not recorded" if segment["depth"] is None else f"depth {segment['depth']:g}"
        words = [f"{name}: {segment['length']} bp, {depth}, {kind}" + (f" ({data['truth'][name]})" if name in data["truth"] else ""),
                 "dead end" if name in data["dead"] else "", "; ".join(marks), ("in the plasmid records of " + ", ".join(tools)) if tools else ""]
        mark = (f"<circle cx='{x}' cy='{y}' r='{svg.num(radius)}' fill='{KINDS[kind]}' stroke='{ch.INK}' stroke-width='1.5'{ring}/>"
                + svg.text(x, y + radius + 11, ch.short(name, 12), 9, "middle", fill=ch.INK)
                + (svg.text(x, y + 4, "★", 11, "middle", fill="#ffffff" if kind != "not labelled" else ch.INK) if marks else ""))
        body.append(ch._mark(". ".join(w for w in words if w), mark, tools=";".join(tools)))
    for k, (label, colour) in enumerate(KINDS.items()):
        body.append(f"<circle cx='{46 + k * 130}' cy='{height - 26}' r='5' fill='{colour}' stroke='{ch.INK}'/>" + svg.text(56 + k * 130, height - 22, label, 10, fill=ch.INK))
    body.append(svg.text(46, height - 6, "★ annotated feature; dashed ring: dead end", 10, fill=ch.INK))
    return ch._figure(width, height, title, f"{title}. {len(kept)} segments; the table below lists them.", body)


def section(results_dir, status, tiers):
    names = sorted(n for n in os.listdir(str(results_dir)) if os.path.isfile(os.path.join(str(results_dir), n, "assembly_graph.gfa")))
    cards, choices, unlabelled = [], [], 0
    for sample in names:
        if len(cards) >= PLASMID_LIMIT:
            break
        try:
            data = load_sample(results_dir, sample)
        except (OSError, ValueError, KeyError) as exc:
            cards.append(f"<div class='ev-card'><p>{ev.state_chip('invalid')}</p><p class='ev-note'>{rc.esc(sample)}: the graph could not be read ({rc.esc(exc)}).</p></div>")
            continue
        plasmids = sorted({t for t in data["truth"].values() if data["molecules"].get(t) == "PLASMID"})
        unlabelled += not plasmids
        for plasmid in plasmids[:PLASMID_LIMIT - len(cards)]:
            kept, left_out = neighbourhood(data, plasmid)
            key = f"{sample}/{plasmid}"
            rows = [[name, data["segments"][name]["length"], "" if data["segments"][name]["depth"] is None else data["segments"][name]["depth"], kind_of(data, name, plasmid),
                     "; ".join(data["marks"].get(name, [])), ", ".join(sorted(data["tools"].get(name, ())))] for name in sorted(kept, key=lambda n: (kept[n], n))]
            attrs = [{"source": f"{sample}/assembly_graph.gfa", "sample": sample, "files": ";".join(panels.evidence_files(results_dir, sample, "")),
                      "map": panels.map_link(key)} for _ in rows]
            note = f"{left_out} segments beyond the {NODE_LIMIT}-segment limit are not drawn." if left_out else ""
            card = str(ev.card(f"ev-graph-{len(cards) + 1}", f"Assembly graph around {key}", ["Segment", "Length", "Depth", "Truth", "Features", "In plasmid records of"], rows, attrs,
                               sources=(f"{sample}/assembly_graph.gfa",), note=note, figure=draw(data, kept, plasmid, f"Segments around {key}"),
                               lead=f"<p>{ev.state_chip('exploratory')} <a href='{rc.esc(panels.map_link(key))}'>Open on the plasmid map</a></p>"))
            cards.append(card.replace("<div class='ev-card'", f"<div class='ev-card' data-ev-graph='{rc.esc(key)}'", 1))
            choices.append(key)
    tools = sorted({r.get("tool") for r in rc.read_tsv(os.path.join(str(results_dir), "tool_status.tsv")) or [] if r.get("tool")})
    controls = ""
    if choices:
        options = "".join(f"<option value='{rc.esc(c)}'>{rc.esc(c)}</option>" for c in choices)        # no "All": one neighbourhood at a time
        controls = (f"<div class='ev-filters' data-needs-js hidden><label>Plasmid <select data-ev-filter='graph'>{options}</select></label>"
                    + (ev.filter_select("tool", "Highlight tool", [(t, t) for t in tools]) if tools else "") + "</div>")
    else:
        reason = ("No assembly graph (assembly_graph.gfa) is in any isolate's results folder, so there is nothing to draw." if not names else
                  "An assembly graph is present, but no segment could be matched to a truth plasmid through contigs of the same sequence.")
        state = "unavailable" if not names else "not_applicable"
        cards.append(f"<div class='ev-card' id='ev-graph-none'><div class='ev-card-head'><h3>Assembly graph around a plasmid</h3></div><p>{ev.state_chip(state)}</p>"
                     f"<p class='ev-note'>{rc.esc(reason)}</p></div>")
    more = f" The first {PLASMID_LIMIT} plasmids are drawn." if len(choices) >= PLASMID_LIMIT else ""
    lead = ("What does the assembly leave a tool to work with? Each drawing shows the segments that carry one truth plasmid and their neighbours, one plasmid at a time." + more)
    return rc.section(GRAPH_ID, "Assembly graph: what surrounds a plasmid?", lead, controls + "".join(cards))


def sections(results_dir, status, tiers):
    return [(GRAPH_ID, "Assembly graph", str(section(results_dir, status, tiers)))]
