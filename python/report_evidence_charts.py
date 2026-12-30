#!/usr/bin/env python3
"""
report_evidence_charts.py -- the static SVG charts of the evidence view (python/report_evidence.py).

Every chart draws numbers a table already holds; none computes a score, a rank or an interval. A value that is blank is not drawn, and a row whose status says
there is not enough independent evidence is hatched and shows no rank, interval or verdict. Marks carry a <title> (hover) and data-tool / data-item (the tool
filter highlights them). The charts need no JavaScript and print as drawn.

  interval_chart   one row per label: a point and its interval, with an optional reference band (rank ranges, score ranges, paired differences)
  matrix_chart     label x label values in [0, 1], diverging around 0.5
  blob_chart       tool x rank, the dot area being the probability of that rank
  scatter_chart    two measures per item
  bar_chart        counts or shares per label

Standard library only.
"""
import math

import report_svg as svg

BLUE, ORANGE, GREY, INK = svg.OKABE_ITO["blue"], svg.OKABE_ITO["vermillion"], "#8c968f", "#17231d"
ROW, LEFT, WIDTH = 24, 190, 760
HATCH = ("<defs><pattern id='ev-hatch' patternUnits='userSpaceOnUse' width='6' height='6' patternTransform='rotate(45)'>"
         "<line x1='0' y1='0' x2='0' y2='6' stroke='#c9a227' stroke-width='2'/></pattern></defs>")


def number(value):
    """A finite float, or None for a blank or anything else: never 0 for a missing value."""
    try:
        x = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def short(label, limit=28):
    label = str(label)
    return label if len(label) <= limit else label[:limit - 1] + "…"


def _mark(title, body, **data):
    attrs = "".join(f" data-{k}='{svg.esc(v)}'" for k, v in data.items())
    return f"<g class='ev-mark'{attrs}><title>{svg.esc(title)}</title>{body}</g>"


def _figure(width, height, title, desc, body):
    return (svg.svg_open(width, height, title, desc, "ev-chart", f"style='max-width:{width}px;width:100%;height:auto'") + HATCH
            + "".join(body) + svg.svg_close())


def _span(values, lo=None, hi=None):
    low = min(values) if lo is None else lo
    high = max(values) if hi is None else hi
    if high <= low:
        low, high = low - 0.5, high + 0.5
    pad = 0 if lo is not None and hi is not None else (high - low) * 0.06
    return low - (0 if lo is not None else pad), high + (0 if hi is not None else pad)


def interval_chart(title, rows, axis, lo=None, hi=None, band=None, zero=None):
    """rows: {label, tool, value, low, high, thin (text, or '')}. `band` = (from, to) shaded, `zero` = a reference line."""
    known = [x for r in rows if not r.get("thin") for x in (r.get("value"), r.get("low"), r.get("high")) if x is not None]
    known += list(band or ()) + ([zero] if zero is not None else [])
    if not rows or not (known or any(r.get("thin") for r in rows)):
        return ""
    low, high = _span(known or [0, 1], lo, hi)
    plot, height = WIDTH - LEFT - 20, len(rows) * ROW + 40

    def at(x):
        return LEFT + (min(max(x, low), high) - low) / (high - low) * plot

    body = []
    if band:
        body.append(f"<rect x='{svg.num(at(band[0]))}' y='4' width='{svg.num(max(at(band[1]) - at(band[0]), 0))}' height='{len(rows) * ROW}' fill='#dcefdc'/>")
    if zero is not None:
        body.append(svg.line(at(zero), 4, at(zero), len(rows) * ROW + 4, INK, 1, "stroke-dasharray='3 3'"))
    for k in range(5):
        x = low + (high - low) * k / 4
        body.append(svg.line(at(x), len(rows) * ROW + 4, at(x), len(rows) * ROW + 8, GREY))
        body.append(svg.text(at(x), len(rows) * ROW + 20, f"{x:.3g}", 10, "middle", fill=INK))
    body.append(svg.text(LEFT + plot / 2, height - 3, axis, 11, "middle", fill=INK))
    for i, r in enumerate(rows):
        y = 4 + i * ROW + ROW / 2
        body.append(svg.text(LEFT - 8, y + 4, short(r["label"]), 11, "end", fill=INK))
        if r.get("thin"):
            body.append(_mark(f"{r['label']}: {r['thin']}", f"<rect x='{LEFT}' y='{svg.num(y - 8)}' width='{plot}' height='16' fill='url(#ev-hatch)' opacity='.45'/>"
                              + svg.text(LEFT + 8, y + 4, r["thin"], 10, fill=INK), tool=r.get("tool", "")))
            continue
        value, a, b = r.get("value"), r.get("low"), r.get("high")
        if value is None:
            body.append(svg.text(LEFT + 8, y + 4, "not available", 10, fill="#536158"))
            continue
        mark = ""
        if a is not None and b is not None:
            mark += svg.line(at(a), y, at(b), y, BLUE, 3) + svg.line(at(a), y - 5, at(a), y + 5, BLUE, 1.5) + svg.line(at(b), y - 5, at(b), y + 5, BLUE, 1.5)
        mark += f"<circle cx='{svg.num(at(value))}' cy='{svg.num(y)}' r='5' fill='{BLUE}' stroke='#fff' stroke-width='2'/>"
        span = "" if a is None or b is None else f" (from {a:.4g} to {b:.4g})"
        body.append(_mark(f"{r['label']}: {value:.4g}{span}", mark, tool=r.get("tool", "")))
    return _figure(WIDTH, height, title, f"{title}. {len(rows)} rows; the table below holds the same values.", body)


def _diverging(p):
    """0 -> orange, 0.5 -> light grey, 1 -> blue."""
    end = (0, 114, 178) if p >= 0.5 else (213, 94, 0)
    t = min(abs(p - 0.5) * 2, 1.0)
    mid = (236, 238, 236)
    return "#" + "".join(f"{round(m + (e - m) * t):02x}" for m, e in zip(mid, end)), t > 0.55


def matrix_chart(title, cells, thin, caption):
    """cells: {(a, b): value in [0, 1] or None}, the value being about row a against column b. thin: {(a, b): reason}."""
    names = sorted({n for key in list(cells) + list(thin) for n in key})
    if not names:
        return ""
    side = min(64, max(34, int((WIDTH - LEFT) / len(names))))
    top, width = 96, LEFT + side * len(names) + 80
    height = top + side * len(names) + 26
    body = []
    for j, name in enumerate(names):
        x = LEFT + j * side + side / 2
        body.append(svg.text(x, top - 8, short(name, 16), 10, "start", fill=INK, extra=f"transform='rotate(-45 {svg.num(x)} {top - 8})'"))
    for i, a in enumerate(names):
        y = top + i * side
        body.append(svg.text(LEFT - 8, y + side / 2 + 4, short(a), 11, "end", fill=INK))
        for j, b in enumerate(names):
            x = LEFT + j * side
            box = f"<rect x='{svg.num(x + 1)}' y='{svg.num(y + 1)}' width='{side - 2}' height='{side - 2}' rx='3' "
            if a == b:
                body.append(box + "fill='#f4f6f4'/>")
                continue
            value, why = cells.get((a, b)), thin.get((a, b))
            if why:
                body.append(_mark(f"{a} against {b}: {why}", box + "fill='url(#ev-hatch)' opacity='.6'/>", tool=a, item=b))
            elif value is None:
                body.append(_mark(f"{a} against {b}: not available", box + "fill='#fff' stroke='#c5cdc7' stroke-dasharray='3 3'/>", tool=a, item=b))
            else:
                fill, dark = _diverging(value)
                body.append(_mark(f"{a} above {b}: {value:.3f}", box + f"fill='{fill}'/>"
                                  + svg.text(x + side / 2, y + side / 2 + 4, f"{value:.2f}", 10, "middle", fill="#fff" if dark else INK), tool=a, item=b))
    body.append(svg.text(LEFT, height - 6, caption, 10, fill=INK))
    return _figure(width, height, title, f"{title}. {caption}", body)


def blob_chart(title, tools, probability, thin):
    """probability: {(tool, rank): share of draws}. Tools listed in `thin` are hatched and show no dot."""
    ranks = sorted({r for _t, r in probability}) or list(range(1, len(tools) + 1))
    if not tools:
        return ""
    step = min(80, (WIDTH - LEFT - 20) / max(len(ranks), 1))
    height = len(tools) * 34 + 42
    body = []
    for j, rank in enumerate(ranks):
        body.append(svg.text(LEFT + j * step + step / 2, len(tools) * 34 + 18, rank, 11, "middle", fill=INK))
    body.append(svg.text(LEFT + len(ranks) * step / 2, height - 4, "rank (1 is highest)", 11, "middle", fill=INK))
    for i, tool in enumerate(tools):
        y = 4 + i * 34 + 17
        body.append(svg.text(LEFT - 8, y + 4, short(tool), 11, "end", fill=INK))
        if tool in thin:
            body.append(_mark(f"{tool}: {thin[tool]}", f"<rect x='{LEFT}' y='{svg.num(y - 12)}' width='{svg.num(step * len(ranks))}' height='24' fill='url(#ev-hatch)' opacity='.45'/>"
                              + svg.text(LEFT + 8, y + 4, thin[tool], 10, fill=INK), tool=tool))
            continue
        for j, rank in enumerate(ranks):
            p = probability.get((tool, rank))
            if p:
                radius = max(1.5, 15 * math.sqrt(p))
                body.append(_mark(f"{tool}: rank {rank} in {p:.1%} of draws",
                                  f"<circle cx='{svg.num(LEFT + j * step + step / 2)}' cy='{svg.num(y)}' r='{svg.num(radius)}' fill='{BLUE}'/>", tool=tool))
    return _figure(WIDTH, height, title, f"{title}. The area of a dot is the share of posterior draws in which the tool took that rank.", body)


def scatter_chart(title, points, x_axis, y_axis):
    """points: {label, x, y}; a point with a blank coordinate is left out (the table keeps it)."""
    drawn = [p for p in points if p["x"] is not None and p["y"] is not None]
    if not drawn:
        return ""
    x0, x1 = _span([p["x"] for p in drawn])
    y0, y1 = _span([p["y"] for p in drawn])
    left, top, plot_w, plot_h = 60, 10, WIDTH - 80, 300
    body = [svg.line(left, top + plot_h, left + plot_w, top + plot_h, GREY), svg.line(left, top, left, top + plot_h, GREY)]
    for k in range(5):
        x, y = x0 + (x1 - x0) * k / 4, y0 + (y1 - y0) * k / 4
        body.append(svg.text(left + plot_w * k / 4, top + plot_h + 16, f"{x:.3g}", 10, "middle", fill=INK))
        body.append(svg.text(left - 6, top + plot_h - plot_h * k / 4 + 4, f"{y:.3g}", 10, "end", fill=INK))
    body.append(svg.text(left + plot_w / 2, top + plot_h + 34, x_axis, 11, "middle", fill=INK))
    body.append(svg.text(14, top + plot_h / 2, y_axis, 11, "middle", fill=INK, extra=f"transform='rotate(-90 14 {svg.num(top + plot_h / 2)})'"))
    for p in drawn:
        cx, cy = left + (p["x"] - x0) / (x1 - x0) * plot_w, top + plot_h - (p["y"] - y0) / (y1 - y0) * plot_h
        mark = f"<circle cx='{svg.num(cx)}' cy='{svg.num(cy)}' r='5' fill='{BLUE}' stroke='#fff' stroke-width='2'/>"
        if len(drawn) <= 30:
            mark += svg.text(cx + 8, cy + 4, short(p["label"], 18), 9, fill=INK)
        body.append(_mark(f"{p['label']}: {x_axis} {p['x']:.3g}, {y_axis} {p['y']:.3g}", mark, item=p["label"]))
    return _figure(WIDTH, top + plot_h + 44, title, f"{title}. {len(drawn)} points; the table below holds the same values.", body)


def bar_chart(title, bars, axis, hi=None):
    """bars: {label, tool, value, note}. `value` None is written as not available, never as an empty bar."""
    known = [b["value"] for b in bars if b["value"] is not None]
    if not bars:
        return ""
    top = hi if hi is not None else (max(known) if known else 1) or 1
    plot, height = WIDTH - LEFT - 90, len(bars) * ROW + 24
    body = []
    for i, b in enumerate(bars):
        y = 4 + i * ROW
        body.append(svg.text(LEFT - 8, y + ROW / 2 + 4, short(b["label"]), 11, "end", fill=INK))
        if b["value"] is None:
            body.append(svg.text(LEFT + 6, y + ROW / 2 + 4, "not available", 10, fill="#536158"))
            continue
        width = max(0.0, min(b["value"] / top, 1.0)) * plot
        shown = f"{b['value']:.3g}" + (f" {b['note']}" if b.get("note") else "")
        body.append(_mark(f"{b['label']}: {shown}", f"<rect x='{LEFT}' y='{y + 4}' width='{svg.num(width)}' height='{ROW - 8}' rx='3' fill='{BLUE}'/>"
                          + svg.text(LEFT + width + 6, y + ROW / 2 + 4, shown, 10, fill=INK), tool=b.get("tool", "")))
    body.append(svg.text(LEFT + plot / 2, height - 5, axis, 11, "middle", fill=INK))
    return _figure(WIDTH, height, title, f"{title}. {len(bars)} rows; the table below holds the same values.", body)
