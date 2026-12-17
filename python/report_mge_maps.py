#!/usr/bin/env python3
"""Maps of the mobile elements of each reference plasmid and what each tool kept (report section `mge-maps`).

Drawn only from tables PlasBench has already written: the reference catalogue (is_truth.py), the per-copy outcomes and the alignment
blocks (is_retention.py) and the structure outcomes (is_context.py). Nothing here calls an annotation tool or scores anything, and an
annotation caller's output is never shown as proof that a reconstruction is right.

Three views of one plasmid, chosen from a list:
  linear    the reference as the top row, one row per tool beneath it on the same coordinates (a Clinker-style comparison). Insertion
            sequences are arrows coloured by family, resistance genes red, composite transposons bracketed; each tool's row shows the stretch
            each of its records aligns to, and a frame round every copy coloured by its outcome.
  circular  the same plasmid as rings (a CGView-style map): reference elements outside, one ring per tool inside; click a copy for the
            outcome of every tool.
  structure each curated composite transposon: left insertion sequence, cargo, right insertion sequence, per tool.

Missing evidence is not drawn as absence: a tool with no aligned record on a plasmid is labelled so, never given an empty-looking success.
"""
import html
import json
import math

OUTCOMES = (("joined", "#1b7837"), ("one_side_joined", "#7fbf7b"), ("unjoined", "#d9d98c"), ("truncated", "#e08214"),
            ("unplaceable", "#999999"), ("missed", "#b2182b"))
OUTCOME_COLOUR = dict(OUTCOMES)
FAMILY_COLOURS = ("#4e79a7", "#f28e2b", "#59a14f", "#b07aa1", "#edc948", "#76b7b2", "#9c755f", "#ff9da7", "#86bcb6", "#bab0ac")
RECORD_COLOURS = ("#5b8db8", "#8fb8d9")
ARG_COLOUR = "#b2182b"
MAX_PLASMIDS = 24
LEFT, WIDTH = 150, 820


def esc(text):
    return html.escape(str(text), quote=True)


def family_colour(family, order):
    return FAMILY_COLOURS[order.index(family) % len(FAMILY_COLOURS)] if family in order else "#888888"


def number(value, default=None):
    """An integer from a table cell; blank, missing or not a finite number gives `default` (never 0)."""
    if value in ("", None):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return default


def spans(start, end, length):
    """A locus as pieces inside [0, length): one with a negative start (across the origin of a circular plasmid) is two."""
    if start < 0:
        return [(start + length, length), (0, end)]
    return [(start, min(end, length))]


def nice_step(length):
    for step in (500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 500000):
        if length / step <= 12:
            return step
    return 1000000


def prepare(features, links, context, recovery, blocks, structural):
    """[plasmid dict], the most IS-rich first. Rows are the report's own table rows (dicts of text)."""
    lengths = {(r.get("isolate_id"), r.get("plasmid_id")): number(r.get("length")) for r in context}
    plasmids = {}
    for f in features:
        key = (f.get("isolate_id"), f.get("plasmid_id"))
        start, end = number(f.get("start")), number(f.get("end"))
        if start is None or end is None or not lengths.get(key):
            continue
        p = plasmids.setdefault(key, {"sample": key[0], "plasmid": key[1], "length": lengths[key], "elements": [], "args": {}, "tools": {},
                                      "circular": any(b.get("circular") == "yes" for b in blocks
                                                      if b.get("sample") == key[0] and b.get("sequence_id") == key[1])})
        p["elements"].append(dict(f, start=start, end=end))
    for link in links:
        p = plasmids.get((link.get("isolate_id"), link.get("plasmid_id")))
        if p is not None and number(link.get("gene_start")) is not None and number(link.get("gene_end")) is not None:
            p["args"][(link.get("gene"), number(link.get("gene_start")), number(link.get("gene_end")))] = link
    by_feature = {}
    for r in recovery:
        by_feature.setdefault(r.get("feature_id"), {})[r.get("tool")] = r
    for p in plasmids.values():
        p["outcomes"] = {e["feature_id"]: by_feature.get(e["feature_id"], {}) for e in p["elements"]}
        p["tools"] = {t: [] for t in sorted({t for o in p["outcomes"].values() for t in o})}
    for b in blocks:
        p = plasmids.get((b.get("sample"), b.get("sequence_id")))
        if p is not None and b.get("tool") in p["tools"] and number(b.get("start")) is not None and number(b.get("end")) is not None:
            p["tools"][b["tool"]].append((number(b["start"]), number(b["end"]), b.get("record", ""), b.get("bin_id", "")))
    for r in structural:
        for p in plasmids.values():
            if p["sample"] == r.get("sample"):
                p.setdefault("structure", {}).setdefault(r.get("feature_id"), {})[r.get("tool")] = r
    count = lambda p: sum(e["feature_type"] == "insertion_sequence" for e in p["elements"])
    return sorted((p for p in plasmids.values() if p["tools"] and count(p)), key=lambda p: (-count(p), p["sample"], p["plasmid"]))


def element_label(e):
    return "%s %s-%s (%s)" % (e.get("element_name") or e.get("family") or e.get("feature_type"), e["start"], e["end"], e.get("strand") or "?")


def axis(length, x, y):
    out = []
    for tick in range(0, length + 1, nice_step(length)):
        out.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='#999'/><text x='%.1f' y='%d' font-size='9' text-anchor='middle' fill='#555'>%g kb</text>"
                   % (x(tick), x(tick), y, y + 4, x(tick), y + 14, tick / 1000.0))
    return "".join(out)


def arrow(x0, x1, y, h, strand):
    x1 = max(x1, x0 + 4)
    tip = min(6, (x1 - x0) * 0.6)
    if strand == "-":
        return "%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" % (x0, y + h / 2, x0 + tip, y, x1, y, x1, y + h, x0 + tip, y + h)
    return "%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" % (x0, y, x1 - tip, y, x1, y + h / 2, x1 - tip, y + h, x0, y + h)


def linear_svg(p, families):
    length = p["length"]
    x = lambda v: LEFT + WIDTH * v / length
    tools = sorted(p["tools"])
    rows, top = 66, 48
    out = ["<svg viewBox='0 0 1000 %d' role='img' aria-label='Reference plasmid and each tool, on reference coordinates' class='mge-svg'>"
           % (top + rows * (len(tools) + 1) + 24)]
    for e in p["elements"]:                      # guides through every row at each insertion sequence, so a copy can be followed down
        if e["feature_type"] == "insertion_sequence":
            for a, b in spans(e["start"], e["end"], length):
                out.append("<rect x='%.1f' y='%d' width='%.1f' height='%d' fill='#000' opacity='.05'/>"
                           % (x(a), top - 8, max(1.5, x(b) - x(a)), rows * (len(tools) + 1)))
    out.append("<text x='4' y='%d' font-size='12' font-weight='600'>Reference</text><rect x='%d' y='%d' width='%d' height='6' fill='#ccc'/>"
               % (top + 14, LEFT, top + 12, WIDTH))
    for e in p["elements"]:
        if e["feature_type"] == "insertion_sequence":
            for a, b in spans(e["start"], e["end"], length):
                out.append("<polygon points='%s' fill='%s'><title>%s · %s confidence</title></polygon>"
                           % (arrow(x(a), x(b), top + 3, 20, e.get("strand")), family_colour(e.get("family", ""), families),
                              esc(element_label(e)), esc(e.get("confidence", ""))))
        elif e["feature_type"] in ("composite_transposon", "unit_transposon", "resistance_island", "integron", "gene_cassette", "ice", "ime"):
            for a, b in spans(e["start"], e["end"], length):
                out.append("<path d='M%.1f %d v-7 H%.1f v7' fill='none' stroke='#333' stroke-width='1.4'><title>%s</title></path>"
                           % (x(a), top - 1, x(b), esc("%s %s %s-%s" % (e["feature_type"].replace("_", " "), e.get("element_name", ""), e["start"], e["end"]))))
    genes = list(p["args"].values())
    for link in genes:
        a, b = number(link["gene_start"]), number(link["gene_end"])
        out.append("<rect x='%.1f' y='%d' width='%.1f' height='8' rx='2' fill='%s'><title>%s %s-%s (within 1 kb of an insertion sequence)</title></rect>"
                   % (x(a), top + 27, max(2, x(b) - x(a)), ARG_COLOUR, esc(link.get("gene")), a, b))
        if len(genes) <= 10:
            out.append("<text x='%.1f' y='%d' font-size='8' fill='%s' text-anchor='middle'>%s</text>" % ((x(a) + x(b)) / 2, top + 46, ARG_COLOUR, esc(link.get("gene"))))
    out.append(axis(length, x, top + 46))
    for index, tool in enumerate(tools):
        y = top + rows * (index + 1) + 6
        found = p["tools"][tool]
        out.append("<text x='4' y='%d' font-size='12'>%s</text><rect x='%d' y='%d' width='%d' height='16' fill='#f2f2f2' stroke='#ddd'/>"
                   % (y + 14, esc(tool), LEFT, y + 4, WIDTH))
        if not found:
            out.append("<text x='%d' y='%d' font-size='10' fill='#777'>no record of this tool aligns to this plasmid (the run failed, was not run, or recovered nothing here)</text>"
                       % (LEFT + 6, y + 16))
        records = {}
        for a, b, record, bin_id in sorted(found):
            records.setdefault(record, len(records))
            out.append("<rect x='%.1f' y='%d' width='%.1f' height='16' fill='%s' stroke='#fff' stroke-width='.6'><title>%s%s · %s-%s</title></rect>"
                       % (x(a), y + 4, max(1, x(b) - x(a)), RECORD_COLOURS[records[record] % 2], esc(record),
                          esc(" · bin " + bin_id) if bin_id else "", a, b))
        for e in p["elements"]:
            row = p["outcomes"].get(e["feature_id"], {}).get(tool) if e["feature_type"] == "insertion_sequence" else None
            outcome = (row or {}).get("outcome", "")
            if not outcome:
                continue
            for a, b in spans(e["start"], e["end"], length):
                if not found:      # nothing of this tool aligns here: a failed or unrun tool must not look like a measured zero
                    out.append("<rect x='%.1f' y='%d' width='%.1f' height='24' fill='none' stroke='#aaa' stroke-width='1.5' stroke-dasharray='1 3'>"
                               "<title>%s: no aligned record on this plasmid (recovered nothing, or the run failed or was not run); the tables give the outcome (%s)</title></rect>"
                               % (x(a) - 1, y, max(3, x(b) - x(a)) + 2, esc(tool), esc(outcome.replace("_", " "))))
                    continue
                out.append("<rect x='%.1f' y='%d' width='%.1f' height='24' fill='none' stroke='%s' stroke-width='2'%s><title>%s: %s%s</title></rect>"
                           % (x(a) - 1, y, max(3, x(b) - x(a)) + 2, OUTCOME_COLOUR.get(outcome, "#555"),
                              " stroke-dasharray='3 2'" if outcome == "missed" else "", esc(tool), esc(outcome.replace("_", " ")),
                              esc(" (%s)" % row["reason"].replace("_", " ")) if row.get("reason") else ""))
    out.append("</svg>")
    return "".join(out)


def legend(p, families):
    used = sorted({e.get("family", "") for e in p["elements"] if e["feature_type"] == "insertion_sequence"} - {""})
    parts = ["<span><i style='background:%s'></i>%s</span>" % (family_colour(f, families), esc(f)) for f in used]
    parts.append("<span><i style='background:%s'></i>resistance gene near an IS</span>" % ARG_COLOUR)
    parts.append("<span><i style='background:%s'></i>stretch of one tool record that aligns here (colour alternates between records)</span>" % RECORD_COLOURS[0])
    parts += ["<span><i class='frame' style='border-color:%s'></i>%s</span>" % (c, k.replace("_", " ")) for k, c in OUTCOMES]
    parts.append("<span>(a frame on the linear map and a dot on the circular map show each copy's outcome; a dotted grey frame means nothing of that tool aligns here)</span>")
    return "<p class='mge-legend'>%s</p>" % " ".join(parts)


def polar(cx, cy, radius, angle):
    return cx + radius * math.cos(angle), cy + radius * math.sin(angle)


def arc(cx, cy, r0, r1, a0, a1):
    a1 = max(a1, a0 + 0.012)
    large = 1 if a1 - a0 > math.pi else 0
    p0, p1, p2, p3 = polar(cx, cy, r1, a0), polar(cx, cy, r1, a1), polar(cx, cy, r0, a1), polar(cx, cy, r0, a0)
    return "M%.1f %.1f A%.1f %.1f 0 %d 1 %.1f %.1f L%.1f %.1f A%.1f %.1f 0 %d 0 %.1f %.1f Z" % (
        p0[0], p0[1], r1, r1, large, p1[0], p1[1], p2[0], p2[1], r0, r0, large, p3[0], p3[1])


def circular_svg(p, families):
    length, cx, cy = p["length"], 270, 270
    angle = lambda v: 2 * math.pi * v / length - math.pi / 2
    tools = sorted(p["tools"])
    out = ["<svg viewBox='0 0 540 540' role='img' aria-label='Circular map of the reference plasmid and each tool' class='mge-svg mge-circle'>",
           "<circle cx='%d' cy='%d' r='222' fill='none' stroke='#ccc'/>" % (cx, cy)]
    for tick in range(0, length, nice_step(length) * (1 if length < 60000 else 2)):
        x0, y0 = polar(cx, cy, 222, angle(tick))
        x1, y1 = polar(cx, cy, 228, angle(tick))
        tx, ty = polar(cx, cy, 238, angle(tick))
        out.append("<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='#888'/><text x='%.1f' y='%.1f' font-size='8' text-anchor='middle' fill='#555'>%g</text>"
                   % (x0, y0, x1, y1, tx, ty + 3, tick / 1000.0))
    out.append("<text x='%d' y='%d' text-anchor='middle' font-size='12'>%s</text><text x='%d' y='%d' text-anchor='middle' font-size='10' fill='#555'>%s bp%s</text>"
               % (cx, cy - 4, esc(p["plasmid"]), cx, cy + 12, format(length, ","), "" if p["circular"] else " (linear record)"))
    infos = {}
    for e in p["elements"]:
        if e["feature_type"] == "insertion_sequence":
            rows = []
            for tool in tools:
                r = p["outcomes"].get(e["feature_id"], {}).get(tool) or {}
                rows.append([tool, (r.get("outcome") or "").replace("_", " ") or "not assessed", (r.get("reason") or "").replace("_", " ")])
            infos[e["feature_id"]] = esc(json.dumps({"title": "%s · %s confidence" % (element_label(e), e.get("confidence") or "?"), "rows": rows}))
    for e in p["elements"]:
        if e["feature_type"] == "insertion_sequence":
            for a, b in spans(e["start"], e["end"], length):
                out.append("<path class='mge-hit' d='%s' fill='%s' data-info='%s'><title>%s</title></path>"
                           % (arc(cx, cy, 204, 220, angle(a), angle(b)), family_colour(e.get("family", ""), families), infos[e["feature_id"]], esc(element_label(e))))
    for link in p["args"].values():
        out.append("<path d='%s' fill='%s'><title>%s</title></path>"
                   % (arc(cx, cy, 192, 202, angle(number(link["gene_start"])), angle(number(link["gene_end"]))), ARG_COLOUR, esc(link.get("gene"))))
    radius = 184
    for tool in tools:
        r1, r0 = radius, radius - 14
        out.append("<circle cx='%d' cy='%d' r='%.1f' fill='none' stroke='#eee' stroke-width='14'/>" % (cx, cy, (r0 + r1) / 2))
        records = {}
        for a, b, record, bin_id in sorted(p["tools"][tool]):
            records.setdefault(record, len(records))
            out.append("<path d='%s' fill='%s'><title>%s</title></path>" % (arc(cx, cy, r0, r1, angle(a), angle(b)), RECORD_COLOURS[records[record] % 2], esc(tool + " · " + record)))
        for e in p["elements"]:
            row = p["outcomes"].get(e["feature_id"], {}).get(tool) if e["feature_type"] == "insertion_sequence" else None
            if row and row.get("outcome"):
                a, b = spans(e["start"], e["end"], length)[0]
                mx, my = polar(cx, cy, (r0 + r1) / 2, angle((a + b) / 2))
                out.append("<circle class='mge-hit' cx='%.1f' cy='%.1f' r='4' fill='%s' stroke='#fff' data-info='%s'><title>%s: %s</title></circle>"
                           % (mx, my, OUTCOME_COLOUR.get(row["outcome"], "#555"), infos[e["feature_id"]], esc(tool), esc(row["outcome"].replace("_", " "))))
        radius -= 17
    out.append("</svg>")
    key = "<ol class='mge-rings'><li>Outermost: reference insertion sequences (family colours) and resistance genes (red).</li>%s</ol>" % "".join(
        "<li>Ring %d: %s</li>" % (i + 1, esc(t)) for i, t in enumerate(tools))
    return "".join(out) + key


def composites_of(p):
    """[(composite, left IS, right IS)] where the catalogue holds the structure and insertion sequences sit at both its ends."""
    inside = [e for e in p["elements"] if e["feature_type"] == "insertion_sequence"]
    out = []
    for e in p["elements"]:
        if e["feature_type"] in ("composite_transposon", "resistance_island"):
            ends = sorted((i for i in inside if i["start"] >= e["start"] - 50 and i["end"] <= e["end"] + 50), key=lambda i: i["start"])
            if len(ends) >= 2:
                out.append((e, ends[0], ends[-1]))
    return out


def structure_html(p, families):
    found = composites_of(p)
    if not found:
        return ("<p class='lead'>No curated composite transposon is recorded on this plasmid, so no structure is judged. PlasBench does not infer one "
                "from two neighbouring copies.</p>")
    tools = sorted(p["tools"])
    out = []
    for comp, left, right in found:
        span = max(1, comp["end"] - comp["start"])
        x = lambda v: 120 + 700.0 * (v - comp["start"]) / span
        cargo = [g for g in p["args"].values() if comp["start"] <= number(g["gene_start"]) and number(g["gene_end"]) <= comp["end"]]
        svg = ["<svg viewBox='0 0 900 %d' class='mge-svg' role='img' aria-label='Composite transposon structure per tool'>" % (40 + 40 * (len(tools) + 1))]

        def draw(y, label, left_state, right_state, cargo_state, verdict):
            colour = OUTCOME_COLOUR["joined"] if cargo_state == "kept" else ARG_COLOUR if cargo_state == "absent" else "#999"
            svg.append("<text x='4' y='%d' font-size='11'>%s</text><line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='3'%s/>"
                       % (y + 14, esc(label), x(left["end"]), x(right["start"]), y + 10, y + 10, colour, "" if cargo_state == "kept" else " stroke-dasharray='5 3'"))
            for e, state in ((left, left_state), (right, right_state)):
                svg.append("<polygon points='%s' fill='%s' fill-opacity='%s' stroke='%s' stroke-width='2'><title>%s: %s</title></polygon>"
                           % (arrow(x(e["start"]), x(e["end"]), y, 20, e.get("strand")), family_colour(e.get("family", ""), families),
                              "1" if state == "reference" else ".45", OUTCOME_COLOUR.get(state, "#1f78b4" if state == "reference" else "#555"),
                              esc(element_label(e)), esc((state or "not assessed").replace("_", " "))))
            if verdict:
                svg.append("<text x='830' y='%d' font-size='11'>%s</text>" % (y + 14, esc(verdict.replace("_", " "))))

        draw(30, "Reference", "reference", "reference", "kept", "")
        for g in cargo:
            a, b = number(g["gene_start"]), number(g["gene_end"])
            svg.append("<rect x='%.1f' y='54' width='%.1f' height='8' rx='2' fill='%s'><title>%s</title></rect>" % (x(a), max(2, x(b) - x(a)), ARG_COLOUR, esc(g.get("gene"))))
        for index, tool in enumerate(tools):
            outcomes = p["outcomes"]
            left_out = (outcomes.get(left["feature_id"], {}).get(tool) or {}).get("outcome", "")
            right_out = (outcomes.get(right["feature_id"], {}).get(tool) or {}).get("outcome", "")
            records = [(a, b) for a, b, _, _ in p["tools"][tool]]
            cover = max((min(b, right["start"]) - max(a, left["end"]) for a, b in records), default=0) / max(1, right["start"] - left["end"])
            state = "kept" if cover >= 0.95 else "absent" if cover <= 0 else "partial"
            verdict = (p.get("structure", {}).get(comp["feature_id"], {}).get(tool) or {}).get("outcome") or "not assessed"
            draw(30 + 40 * (index + 1), tool, left_out, right_out, state, verdict)
        svg.append("</svg>")
        status = comp.get("review_status") or ""
        said = {"reviewed": "; reviewed by a person", "reviewed_changed": "; changed by a person's review: not a plain composite transposon, a resistance island",
                "reviewed_ambiguous": "; a person could not confirm the boundaries (uncertain, not in headline figures)",
                "caller_prediction": "; a caller's prediction, not curated", "": ""}.get(status, "; curated by an AI assistant, awaiting review by a person")
        out.append("<h4>%s <small>%s-%s, %d resistance gene(s) between the copies%s</small></h4>%s"
                   % (esc(comp.get("element_name") or comp.get("feature_type", "composite_transposon").replace("_", " ")), comp["start"], comp["end"], len(cargo),
                      said, "".join(svg)))
    out.append("<p class='lead'>Frames: the outcome of each flanking copy. The line between them is solid green when one record of the tool covers the whole cargo, "
               "dashed grey when it covers only part, dashed red when none of it. The word at the right is the structure's outcome from the structural table.</p>")
    return "".join(out)


def burden_plot(rows):
    """Joined share by number of IS copies on the plasmid, per tool: a dot with its 95 % interval, and the copies and plasmids behind it.

    Rows are mge_stratification rows with stratifier is_burden. A stratum with no interval is drawn as a hollow dot; an underpowered one is
    starred. Nothing is drawn for a stratum with no assessed copies."""
    rows = [r for r in rows if r.get("stratifier") == "is_burden" and r.get("joined_fraction") not in ("", None)]
    if not rows:
        return ""
    tools = sorted({r.get("tool", "") for r in rows})
    strata = sorted({r.get("stratum", "") for r in rows}, key=lambda v: (number(v.split("-")[0].rstrip("+")) if v[:1].isdigit() else -1, v))
    cell, left, top = 150, 130, 26
    width = left + cell * len(strata) + 20
    out = ["<svg viewBox='0 0 %d %d' style='max-width:%dpx' class='mge-svg' role='img' aria-label='Joined share by insertion sequence burden, with 95 percent intervals'>"
           % (width, top + 36 * len(tools) + 36, width)]
    for i, name in enumerate(strata):
        out.append("<text x='%d' y='16' font-size='11' text-anchor='middle'>%s IS</text>" % (left + cell * i + cell / 2, esc(name)))
    out.append("<text x='%d' y='%d' font-size='9' fill='#555'>0</text><text x='%d' y='%d' font-size='9' fill='#555'>1</text>"
               % (left - 14, top + 36 * len(tools) + 12, left + cell * len(strata) + 4, top + 36 * len(tools) + 12))
    for j, tool in enumerate(tools):
        y = top + 36 * j + 14
        out.append("<text x='4' y='%d' font-size='11'>%s</text>" % (y + 4, esc(tool)))
        for i, name in enumerate(strata):
            r = next((q for q in rows if q.get("tool") == tool and q.get("stratum") == name), None)
            base = left + cell * i
            out.append("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='#ddd'/>" % (base + 10, base + cell - 10, y, y))
            if not r:
                continue
            value = float(r["joined_fraction"])
            x = lambda v: base + 10 + (cell - 20) * v
            low, high = r.get("ci_low"), r.get("ci_high")
            if low not in ("", None) and high not in ("", None):
                out.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='#2166ac' stroke-width='2'/>" % (x(float(low)), x(float(high)), y, y))
            out.append("<circle cx='%.1f' cy='%d' r='5' fill='%s' stroke='#2166ac' stroke-width='2'><title>%s, %s IS: %.2f joined; %s copies on %s plasmid(s); 95%% interval %s to %s%s</title></circle>"
                       % (x(value), y, "#2166ac" if low not in ("", None) else "#fff", esc(tool), esc(name), value, esc(r.get("n_copies", "?")),
                          esc(r.get("n_plasmids", "?")), esc(low or "n/a"), esc(high or "n/a"), "; underpowered (fewer than 5 plasmids)" if r.get("underpowered") == "true" else ""))
            out.append("<text x='%d' y='%d' font-size='9' fill='#555' text-anchor='middle'>n=%s/%s%s</text>"
                       % (base + cell / 2, y + 16, esc(r.get("n_copies", "?")), esc(r.get("n_plasmids", "?")), " *" if r.get("underpowered") == "true" else ""))
    out.append("</svg>")
    return ("<p class='lead'>Joined share against the number of IS copies on the plasmid: dot = share, line = 95%% interval over studies, n = copies / plasmids, "
            "* = fewer than 5 plasmids (exploratory). A hollow dot has no interval.</p>%s" % "".join(out))


CSS = ("<style>.mge-svg{width:100%;height:auto;background:#fff;border:1px solid #ddd}.mge-circle{max-width:560px}.mge-legend span{margin-right:1em;white-space:nowrap}"
       ".mge-legend i{display:inline-block;width:.8em;height:.8em;margin-right:.3em;vertical-align:-1px}.mge-legend i.frame{background:none;border:2px solid}"
       ".mge-hit{cursor:pointer}.mge-info{border:1px solid #ccc;padding:.5em;min-height:4em;background:#fafafa}.mge-rings{font-size:.85em;color:#555}"
       ".mge-panel[hidden]{display:none}</style>")
SCRIPT = ("<script>(()=>{const s=document.getElementById('mge-maps');if(!s)return;const pick=s.querySelector('#mge-pick');"
          "const show=()=>s.querySelectorAll('.mge-panel').forEach(p=>{p.hidden=p.dataset.key!==pick.value});if(pick){pick.addEventListener('change',show);show()}"
          "s.addEventListener('click',e=>{const t=e.target.closest('.mge-hit');if(!t)return;const box=t.closest('.mge-panel').querySelector('.mge-info');"
          "let d;try{d=JSON.parse(t.dataset.info)}catch(x){return}box.textContent='';const h=document.createElement('strong');h.textContent=d.title;box.appendChild(h);"
          "const tb=document.createElement('table');d.rows.forEach(r=>{const tr=document.createElement('tr');r.forEach(c=>{const td=document.createElement('td');"
          "td.textContent=c;tr.appendChild(td)});tb.appendChild(tr)});box.appendChild(tb)})})();</script>")


def section(features, links, context, recovery, blocks, structural):
    """The report section's HTML, or "" when no plasmid has both reference insertion sequences and at least one tool's outcomes."""
    plasmids = prepare(features, links, context, recovery, blocks, structural)
    if not plasmids:
        return ""
    chosen = plasmids[:MAX_PLASMIDS]
    families = sorted({e.get("family", "") for p in chosen for e in p["elements"] if e["feature_type"] == "insertion_sequence"} - {""})
    options = "".join("<option value='%s'>%s · %s (%d IS, %s bp)</option>" % (
        esc("%s|%s" % (p["sample"], p["plasmid"])), esc(p["sample"]), esc(p["plasmid"]),
        sum(e["feature_type"] == "insertion_sequence" for e in p["elements"]), format(p["length"], ",")) for p in chosen)
    panels = "".join(
        "<div class='mge-panel' data-key='%s'%s><h3>Linear comparison on reference coordinates</h3>%s%s<h3>Circular map</h3>%s"
        "<div class='mge-info' aria-live='polite'>Click a copy on the circular map to see what every tool did with it.</div>"
        "<h3>Composite transposon structure</h3>%s</div>"
        % (esc("%s|%s" % (p["sample"], p["plasmid"])), "" if p is chosen[0] else " hidden", legend(p, families), linear_svg(p, families),
           circular_svg(p, families), structure_html(p, families)) for p in chosen)
    note = "" if len(plasmids) <= MAX_PLASMIDS else " Showing the %d most insertion-sequence-rich of %d plasmids; the tables hold the rest." % (MAX_PLASMIDS, len(plasmids))
    return ("<section id='mge-maps'>%s<h2>Where each tool kept or lost the mobile elements</h2><p class='lead'>Reference plasmid as the top row, every tool beneath it "
            "on the same coordinates. Drawn from the reference catalogue and the stage 5 alignments, not from any caller's opinion of the reconstruction. "
            "<strong>Descriptive: it changes no score or rank.</strong>%s</p><label>Plasmid <select id='mge-pick'>%s</select></label>%s%s</section>"
            % (CSS, note, options, panels, SCRIPT))
