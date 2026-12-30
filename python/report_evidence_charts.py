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


def tick(value, step):
    """A tick label with enough digits that neighbouring ticks differ."""
    digits = 3
    if step > 0 and value:
        digits = min(12, max(3, math.floor(math.log10(abs(value))) - math.floor(math.log10(step)) + 2))
    return f"{value:.{digits}g}"


def _mark(title, body, **data):
    attrs = "".join(f" data-{k}='{svg.esc(v)}'" for k, v in data.items())
    return f"<g class='ev-mark'{attrs}><title>{svg.esc(title)}</title>{body}</g>"


def _figure(width, height, title, desc, body):
    return (svg.svg_open(width, height, title, desc, "ev-chart", f"style='max-width:{width}px;width:100%;height:auto'") + HATCH
            + "".join(body) + svg.svg_close())


def _preview(label, low, high, value):
    """A slider that moves the chart's dashed reference line. It shows where a limit would fall; nothing is recomputed."""
    return (f"<label class='ev-preview' data-needs-js hidden>{svg.esc(label)} <input type='range' min='{low:.4g}' max='{high:.4g}' step='{(high - low) / 100:.4g}' "
            f"value='{value:.4g}'> <output>{value:.3g}</output> <span>(preview only; no value or verdict changes)</span></label>")


def _span(values, lo=None, hi=None):
    low = min(values) if lo is None else lo
    high = max(values) if hi is None else hi
    if high <= low:                                          # one value: centre it, and do not invent a negative axis for a non-negative one
        half = abs(low) * 0.5 or 0.5
        low, high = low - half, high + half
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
        body.append(f"<rect class='ev-band' data-zero='{svg.num(at(0), 3)}' data-scale='{svg.num(plot / (high - low), 6)}' data-left='{LEFT}' data-right='{LEFT + plot}' "
                    f"x='{svg.num(at(band[0]))}' y='4' width='{svg.num(max(at(band[1]) - at(band[0]), 0))}' height='{len(rows) * ROW}' fill='#dcefdc'/>")
    if zero is not None:
        body.append(svg.line(at(zero), 4, at(zero), len(rows) * ROW + 4, INK, 1, "stroke-dasharray='3 3'"))
    for k in range(5):
        x = low + (high - low) * k / 4
        body.append(svg.line(at(x), len(rows) * ROW + 4, at(x), len(rows) * ROW + 8, GREY))
        body.append(svg.text(at(x), len(rows) * ROW + 20, tick(x, (high - low) / 4), 10, "middle", fill=INK))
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


def matrix_chart(title, cells, thin, caption, detail=None):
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
                extra = {"detail": detail[(a, b)]} if detail and (a, b) in detail else {}
                body.append(_mark(f"{a} above {b}: {value:.3f}", box + f"fill='{fill}'/>"
                                  + svg.text(x + side / 2, y + side / 2 + 4, f"{value:.2f}", 10, "middle", fill="#fff" if dark else INK), tool=a, item=b, **extra))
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


def scatter_chart(title, points, x_axis, y_axis, identity=False):
    """points: {label, x, y}; a point with a blank coordinate is left out (the table keeps it)."""
    drawn = [p for p in points if p["x"] is not None and p["y"] is not None]
    if not drawn:
        return ""
    x0, x1 = _span([p["x"] for p in drawn])
    y0, y1 = _span([p["y"] for p in drawn])
    if identity:                                             # one scale on both axes, so the diagonal means "unchanged"
        x0, x1 = y0, y1 = min(x0, y0), max(x1, y1)
    left, top, plot_w, plot_h = 60, 10, WIDTH - 80, 300
    body = [svg.line(left, top + plot_h, left + plot_w, top + plot_h, GREY), svg.line(left, top, left, top + plot_h, GREY)]
    for k in range(5):
        x, y = x0 + (x1 - x0) * k / 4, y0 + (y1 - y0) * k / 4
        body.append(svg.text(left + plot_w * k / 4, top + plot_h + 16, tick(x, (x1 - x0) / 4), 10, "middle", fill=INK))
        body.append(svg.text(left - 6, top + plot_h - plot_h * k / 4 + 4, tick(y, (y1 - y0) / 4), 10, "end", fill=INK))
    body.append(svg.text(left + plot_w / 2, top + plot_h + 34, x_axis, 11, "middle", fill=INK))
    body.append(svg.text(14, top + plot_h / 2, y_axis, 11, "middle", fill=INK, extra=f"transform='rotate(-90 14 {svg.num(top + plot_h / 2)})'"))
    if identity:
        body.append(svg.line(left, top + plot_h, left + plot_w, top, INK, 1, "stroke-dasharray='4 4'"))
    for p in drawn:
        cx, cy = left + (p["x"] - x0) / (x1 - x0) * plot_w, top + plot_h - (p["y"] - y0) / (y1 - y0) * plot_h
        mark = f"<circle cx='{svg.num(cx)}' cy='{svg.num(cy)}' r='5' fill='{BLUE}' stroke='#fff' stroke-width='2'/>"
        if len(drawn) <= 30:
            mark += svg.text(cx + 8, cy + 4, short(p["label"], 18), 9, fill=INK)
        body.append(_mark(f"{p['label']}: {x_axis} {p['x']:.3g}, {y_axis} {p['y']:.3g}", mark, item=p["label"], **({"tool": p["tool"]} if p.get("tool") else {})))
    return _figure(WIDTH, top + plot_h + 44, title, f"{title}. {len(drawn)} points; the table below holds the same values.", body)


def bar_chart(title, bars, axis, hi=None, preview=""):
    """bars: {label, tool, value, note}. `value` None is written as not available, never as an empty bar."""
    known = [b["value"] for b in bars if b["value"] is not None]
    if not bars:
        return ""
    top = hi if hi is not None else (max(known) if known else 1) or 1
    plot, height = WIDTH - LEFT - 170, len(bars) * ROW + 24                      # room after the longest bar for its value and count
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
    control = ""
    if preview and known:
        body.append(f"<line class='ev-threshold' data-axis='x' data-zero='{LEFT}' data-scale='{svg.num(plot / top, 6)}' x1='{LEFT + plot}' x2='{LEFT + plot}' y1='2' "
                    f"y2='{len(bars) * ROW + 4}' stroke='{INK}' stroke-dasharray='4 4'/>")
        control = _preview(preview, 0, top, top)
    return _figure(WIDTH, height, title, f"{title}. {len(bars)} rows; the table below holds the same values.", body) + control


def line_chart(title, series, x_axis, y_axis, refs=(), preview=""):
    """series: {label: [(x, y)]}, one stepped line per tool, x and y in [0, 1]. `refs` are horizontal reference values."""
    series = {k: sorted(v) for k, v in series.items() if v}
    if not series:
        return ""
    low = max(0.0, min(min(y for v in series.values() for _x, y in v), min(refs, default=1.0)) - 0.05)
    left, top, plot_w, plot_h = 60, 10, WIDTH - 250, 260

    def at(x, y):
        return left + x * plot_w, top + plot_h - (y - low) / (1 - low) * plot_h

    body = [svg.line(left, top + plot_h, left + plot_w, top + plot_h, GREY), svg.line(left, top, left, top + plot_h, GREY)]
    for k in range(5):
        x, y = k / 4, low + (1 - low) * k / 4
        body.append(svg.text(at(x, low)[0], top + plot_h + 16, tick(x, 0.25), 10, "middle", fill=INK))
        body.append(svg.text(left - 6, at(0, y)[1] + 4, tick(y, (1 - low) / 4), 10, "end", fill=INK))
    for ref in refs:
        y = at(0, ref)[1]
        body.append(svg.line(left, y, left + plot_w, y, GREY, 1, "stroke-dasharray='2 4'") + svg.text(left + plot_w - 2, y - 3, f"{ref:g}", 9, "end", fill=INK))
    for k, (label, points) in enumerate(sorted(series.items())):
        colour = PARTS[(k * 2) % len(PARTS)] if k % len(PARTS) != 1 else "#009e73"
        path = " ".join(f"{'M' if i == 0 else 'L'}{svg.num(at(x, y)[0])},{svg.num(at(x, y)[1])}" for i, (x, y) in enumerate(points))
        dots = "".join(f"<circle cx='{svg.num(at(x, y)[0])}' cy='{svg.num(at(x, y)[1])}' r='3' fill='{colour}'/>" for x, y in points) if len(points) <= 40 else ""
        body.append(_mark(f"{label}: {len(points)} points", f"<path d='{path}' fill='none' stroke='{colour}' stroke-width='2'/>" + dots, tool=label))
        body.append(f"<rect x='{left + plot_w + 14}' y='{top + k * 15 + 2}' width='10' height='4' fill='{colour}'/>" + svg.text(left + plot_w + 28, top + k * 15 + 8, short(label, 22), 10, fill=INK))
    body.append(svg.text(left + plot_w / 2, top + plot_h + 34, x_axis, 11, "middle", fill=INK))
    body.append(svg.text(14, top + plot_h / 2, y_axis, 11, "middle", fill=INK, extra=f"transform='rotate(-90 14 {svg.num(top + plot_h / 2)})'"))
    control = ""
    if preview:
        start = max(refs, default=1.0)
        y = at(0, start)[1]
        body.append(f"<line class='ev-threshold' data-axis='y' data-zero='{svg.num(at(0, 0)[1], 3)}' data-scale='{svg.num(-plot_h / (1 - low), 6)}' x1='{left}' x2='{left + plot_w}' "
                    f"y1='{svg.num(y)}' y2='{svg.num(y)}' stroke='{INK}' stroke-dasharray='4 4'/>")
        control = _preview(preview, low, 1.0, start)
    return _figure(WIDTH, max(top + plot_h + 44, top + len(series) * 15 + 20), title, f"{title}. One line per tool; the table below holds the points.", body) + control


# part colours for stacked and ordered values; every part is also named in the legend and in its hover title, so colour is not the only channel
PARTS = ("#d55e00", "#e69f00", "#f0e442", "#56b4e9", "#0072b2", "#999999", "#cc79a7")


def stacked_chart(title, bars, parts, axis):
    """bars: {label, tool, counts: {part: number or None}}; `parts` fixes the order and the colours. Widths are shares of each bar's own total."""
    if not bars:
        return ""
    plot, legend_rows = WIDTH - LEFT - 70, (len(parts) + 3) // 4
    height = len(bars) * ROW + 40 + legend_rows * 16
    body = []
    for i, b in enumerate(bars):
        y = 4 + i * ROW
        body.append(svg.text(LEFT - 8, y + ROW / 2 + 4, short(b["label"]), 11, "end", fill=INK))
        total = sum(b["counts"].get(p) or 0 for p in parts)
        if not total:
            body.append(svg.text(LEFT + 6, y + ROW / 2 + 4, "nothing to show", 10, fill="#536158"))
            continue
        x = LEFT
        for k, part in enumerate(parts):
            n = b["counts"].get(part) or 0
            if not n:
                continue
            width = plot * n / total
            body.append(_mark(f"{b['label']}: {part} {n:g} of {total:g}", f"<rect x='{svg.num(x)}' y='{y + 4}' width='{svg.num(max(width - 2, 1))}' height='{ROW - 8}' fill='{PARTS[k % len(PARTS)]}'/>"
                              + (svg.text(x + width / 2 - 1, y + ROW / 2 + 4, f"{n:g}", 10, "middle", fill="#17231d" if k in (1, 2, 3) else "#fff") if width > 24 else ""),
                              tool=b.get("tool", "")))
            x += width
        body.append(svg.text(LEFT + plot + 6, y + ROW / 2 + 4, f"n={total:g}", 10, fill=INK))
    top = len(bars) * ROW + 16
    for k, part in enumerate(parts):
        x, y = LEFT + (k % 4) * 140, top + (k // 4) * 16
        body.append(f"<rect x='{x}' y='{y - 9}' width='10' height='10' fill='{PARTS[k % len(PARTS)]}'/>" + svg.text(x + 14, y, part, 10, fill=INK))
    body.append(svg.text(LEFT + plot / 2, height - 4, axis, 11, "middle", fill=INK))
    return _figure(WIDTH, height, title, f"{title}. Each bar is split by its own total; the table below holds the same counts.", body)


def level_grid(title, rows, columns, cells, order, caption, colours=None):
    """A plasmid x tool grid of ordered levels. cells: {(row, column): {text, link, title}}; `order` lists the levels from worst to best."""
    if not rows or not columns:
        return ""
    wide = max((len(c["text"]) for c in cells.values()), default=0) * 6 + 12
    side_w, side_h, top = max(34, min(90, int((WIDTH - LEFT) / len(columns))), min(wide, 90)), 22, 92
    width, height = LEFT + side_w * len(columns) + 70, top + side_h * len(rows) + 24
    body = []
    for j, name in enumerate(columns):
        x = LEFT + j * side_w + side_w / 2
        body.append(svg.text(x, top - 8, short(name, 16), 10, fill=INK, extra=f"transform='rotate(-45 {svg.num(x)} {top - 8})'"))
    for i, row in enumerate(rows):
        y = top + i * side_h
        body.append(svg.text(LEFT - 8, y + side_h / 2 + 4, short(row), 11, "end", fill=INK))
        for j, column in enumerate(columns):
            x, cell = LEFT + j * side_w, cells.get((row, column))
            box = f"<rect x='{svg.num(x + 1)}' y='{y + 1}' width='{side_w - 2}' height='{side_h - 2}' rx='3' "
            if not cell:
                body.append(box + "fill='#fff' stroke='#c5cdc7' stroke-dasharray='3 3'/>")
                continue
            k = order.index(cell["text"]) if cell["text"] in order else 0
            if colours:
                k = colours[k] if cell["text"] in order else 5
            mark = box + f"fill='{PARTS[k % len(PARTS)]}'/>" + svg.text(x + side_w / 2, y + side_h / 2 + 4, cell["text"], 10, "middle", fill="#17231d" if k in (1, 2, 3) else "#fff")
            if cell.get("link"):
                mark = f"<a href='{svg.esc(cell['link'])}'>{mark}</a>"
            body.append(_mark(cell["title"], mark, tool=column, item=row))
    body.append(svg.text(LEFT, height - 6, caption, 10, fill=INK))
    return _figure(width, height, title, f"{title}. {caption}", body)


def slope_chart(title, series, stops, axis):
    """series: {label: [value or None per stop]}: one line per tool across the named stops."""
    known = [v for values in series.values() for v in values if v is not None]
    if not known or len(stops) < 2:
        return ""
    low, high = _span(known)
    left, top, plot_w, plot_h = 60, 16, WIDTH - 250, 260
    body = [svg.line(left, top, left, top + plot_h, GREY)]
    for k in range(5):
        v = low + (high - low) * k / 4
        body.append(svg.text(left - 6, top + plot_h - plot_h * k / 4 + 4, tick(v, (high - low) / 4), 10, "end", fill=INK))
    xs = [left + 20 + (plot_w - 40) * j / (len(stops) - 1) for j in range(len(stops))]
    for x, stop in zip(xs, stops):
        body.append(svg.line(x, top, x, top + plot_h, "#e2e6e3"))
        body.append(svg.text(x, top + plot_h + 16, short(stop, 16), 10, "middle", fill=INK))
    ends = []
    for k, (label, values) in enumerate(sorted(series.items())):
        points = [(x, top + plot_h - (v - low) / (high - low) * plot_h, v) for x, v in zip(xs, values) if v is not None]
        if not points:
            continue
        colour = PARTS[(k * 2) % len(PARTS)] if k % len(PARTS) != 1 else "#009e73"
        mark = "".join(svg.line(a[0], a[1], b[0], b[1], colour, 2) for a, b in zip(points, points[1:]))
        mark += "".join(f"<circle cx='{svg.num(x)}' cy='{svg.num(y)}' r='4' fill='{colour}' stroke='#fff' stroke-width='2'/>" for x, y, _v in points)
        body.append(_mark(f"{label}: " + ", ".join(f"{s} {v:.4g}" for s, v in zip(stops, values) if v is not None), mark, tool=label))
        ends.append([points[-1][1], label, colour])
    ends.sort()
    for i in range(1, len(ends)):                            # keep the end labels apart
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 13)
    for y, label, colour in ends:
        body.append(f"<rect x='{left + plot_w}' y='{svg.num(y - 4)}' width='10' height='4' fill='{colour}'/>" + svg.text(left + plot_w + 14, y + 2, short(label, 22), 10, fill=INK))
    height = max(top + plot_h + 40, (ends[-1][0] + 12) if ends else 0)
    body.append(svg.text(left + plot_w / 2, height - 6, axis, 11, "middle", fill=INK))
    return _figure(WIDTH, height, title, f"{title}. One line per tool; the table below holds the same values.", body)
