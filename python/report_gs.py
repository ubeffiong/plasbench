#!/usr/bin/env python3
"""
report_gs.py -- the chart engine and card scaffolding of the Evidence atlas (view `atlas`).

Hand-written SVG, no library. Every chart is returned as a static, well-formed SVG string that already reads without JavaScript (print, PDF, no-JS);
the shared kit (assets/report/gs_kit.html) only adds behaviour on top: linked highlighting by tool, a filter bar, exports, a pinned tooltip.

Rules every chart here follows (the report's honesty rules)
  * a blank or non-numeric value is NOT drawn as zero: the row is left out of the marks and counted in `omitted`, and the card says "n of N rows had no value";
  * every mark carries <title> text (the number behind it), `data-tool` when it belongs to a tool, and `data-key` for linked selection;
  * colour never carries meaning alone: each series has a shape or a label too; the palette is the Okabe-Ito colour-blind-safe set;
  * a derived arm (consensus, fused, baseline) is drawn hollow with a dashed outline.

  load(results_dir, name)                      rows of benchmark.<name>.tsv ([] when absent)
  num(value)                                    float or None
  chart builders  range_chart, bar_chart, stack_chart, heat_chart, scatter_chart, curve_chart, alluvial_chart
  card(figure_id, title, svg_html, ...)        the card: evidence chip, chart, table behind it, export buttons
  evidence_chip(...)                           source table, producer, claim tier, exploratory flag, sample/cluster counts, scoring version

Standard library only.
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_common as rc  # noqa: E402

PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442", "#000000"]
SHAPES = ("circle", "square", "diamond", "triangle")
TIER_COLOURS = {"1": "#1b7837", "2": "#d9b84a", "3": "#b2182b", "": "#999999"}
DERIVED_PREFIXES = ("consensus", "baseline", "fused")
SECTION_BUDGET = 600_000          # bytes of one section's HTML (a test fails above it)
CARD_ROW_CAP = 400                # rows of the table behind a card before it is cut with "show all" via CSV
MAX_ROWS = 60                     # rows (bars, ranges) one chart draws; the table and the CSV carry all of them
MAX_COLS = 40                     # columns of a matrix
MAX_POINTS = 500                  # points of a scatter or a curve

esc = rc.esc


def load(results_dir, name):
    """Rows of results/benchmark.<name>.tsv, or [] when the file is absent or empty."""
    if not results_dir:
        return []
    path = os.path.join(str(results_dir), "benchmark." + name + ".tsv")
    return rc.read_tsv(path) or []


def load_json(results_dir, filename):
    return rc.read_json(os.path.join(str(results_dir), filename)) if results_dir else None


def num(value):
    """A finite float, or None for blank / text / nan / inf: a blank is never zero."""
    try:
        if value is None or str(value).strip() == "":
            return None
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def is_derived(tool):
    return str(tool or "").lower().startswith(DERIVED_PREFIXES)


def short(text, n=22):
    text = str(text if text is not None else "")
    return text if len(text) <= n else text[: n - 1] + "…"


def colour_of(index):
    return PALETTE[index % len(PALETTE)]


def tool_colours(tools):
    return {t: colour_of(i) for i, t in enumerate(sorted(set(tools)))}


# ------------------------------------------------------------------------------------------------ svg scaffolding
def _open(width, height, title, desc=""):
    return ("<svg class='gs-chart' xmlns='http://www.w3.org/2000/svg' viewBox='0 0 %d %d' role='img' aria-label='%s' width='100%%' preserveAspectRatio='xMidYMid meet'>"
            "<title>%s</title><desc>%s</desc>" % (width, height, esc(title), esc(title), esc(desc or title)))


def _text(x, y, content, size=11, anchor="start", weight="normal", fill="currentColor", extra=""):
    return "<text x='%.1f' y='%.1f' font-size='%s' text-anchor='%s' font-weight='%s' fill='%s' font-family='Arial,sans-serif' %s>%s</text>" % (
        x, y, size, anchor, weight, fill, extra, esc(content))


def _line(x1, y1, x2, y2, stroke="#9aa59d", width=1, dash=""):
    d = " stroke-dasharray='%s'" % dash if dash else ""
    return "<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='%s' stroke-width='%s'%s/>" % (x1, y1, x2, y2, stroke, width, d)


def _index_rows(rows):
    """Position of each row in the list a chart returns as its rows (by identity, used only while drawing; no address reaches the output)."""
    return {id(r): i for i, r in enumerate(rows)}


def _row_attr(index, r):
    """data-row='i' on a mark: i is the row's position in the chart's rows; card() turns it into a position in the table behind the chart so that the command bar can dim the marks of rows it hides."""
    i = index.get(id(r))
    return "data-row='%d'" % i if i is not None else ""


def marker(shape, x, y, size, fill, stroke="#222", derived=False, title="", tool="", key="", extra=""):
    """One mark with a shape (so a series is never colour alone); derived arms are hollow and dashed."""
    fill_attr = "none" if derived else fill
    dash = " stroke-dasharray='3 2'" if derived else ""
    data = (" data-tool='%s'" % esc(tool) if tool else "") + (" data-key='%s'" % esc(key) if key else "")
    head = "<g class='gs-mark'%s %s>" % (data, extra)
    tip = "<title>%s</title>" % esc(title) if title else ""
    r = size / 2.0
    if shape == "square":
        body = "<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s' stroke='%s' stroke-width='1.4'%s/>" % (x - r, y - r, size, size, fill_attr, stroke, dash)
    elif shape == "diamond":
        body = "<polygon points='%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f' fill='%s' stroke='%s' stroke-width='1.4'%s/>" % (
            x, y - r, x + r, y, x, y + r, x - r, y, fill_attr, stroke, dash)
    elif shape == "triangle":
        body = "<polygon points='%.1f,%.1f %.1f,%.1f %.1f,%.1f' fill='%s' stroke='%s' stroke-width='1.4'%s/>" % (
            x, y - r, x + r, y + r, x - r, y + r, fill_attr, stroke, dash)
    else:
        body = "<circle cx='%.1f' cy='%.1f' r='%.1f' fill='%s' stroke='%s' stroke-width='1.4'%s/>" % (x, y, r, fill_attr, stroke, dash)
    return head + tip + body + "</g>"


def _axis_ticks(lo, hi, count=5):
    if hi <= lo:
        return [lo]
    step = (hi - lo) / float(count)
    mag = 10 ** math.floor(math.log10(step)) if step > 0 else 1
    for mult in (1, 2, 2.5, 5, 10):
        if step <= mult * mag:
            step = mult * mag
            break
    first = math.ceil(lo / step) * step
    ticks, v = [], first
    while v <= hi + 1e-9 and len(ticks) < 12:
        ticks.append(round(v, 10))
        v += step
    return ticks


def _fmt_tick(v):
    return ("%.2f" % v).rstrip("0").rstrip(".") if abs(v) < 100 else "%d" % round(v)


def _domain(values, pad=0.05, floor=None, ceil=None):
    values = [v for v in values if v is not None]
    if not values:
        return 0.0, 1.0
    lo, hi = min(values), max(values)
    if lo == hi:
        lo, hi = lo - 0.5, hi + 0.5
    span = hi - lo
    lo, hi = lo - span * pad, hi + span * pad
    if floor is not None:
        lo = max(lo, floor) if lo < floor else lo
        lo = floor if values and min(values) >= floor and lo < floor else lo
    if ceil is not None and hi > ceil:
        hi = ceil
    return lo, hi


class Chart:
    """What a builder returns: the SVG, how many rows were drawn, how many had no value, and the rows behind it (for the CSV export)."""

    def __init__(self, svg, drawn, omitted, rows=None, note="", truncated=0):
        self.svg, self.drawn, self.omitted, self.rows, self.note, self.truncated = svg, drawn, omitted, rows or [], note, truncated


def empty_chart(reason):
    return Chart("", 0, 0, [], reason)


# ------------------------------------------------------------------------------------------------ range / forest / dumbbell
def range_chart(rows, label, point=None, lo=None, hi=None, extra=None, title="", ref=None, domain=None, tool_key=None, sort=True, xlabel="", derived=None):
    """Horizontal ranges: one row per item, a bar lo..hi, a mark at `point`, optional second mark `extra` (a dumbbell when lo/hi are None).

    rows       list of dicts; label/point/lo/hi/extra are column names. A row with no numeric value in any of them is omitted (never zero).
    ref        a reference value drawn as a dashed vertical line (for example 0 for a difference, 0.5 for a share).
    """
    cols = [c for c in (point, lo, hi, extra) if c]
    kept = []
    for r in rows:
        vals = {c: num(r.get(c)) for c in cols}
        if all(v is None for v in vals.values()):
            continue
        kept.append((r, vals))
    omitted = len(rows) - len(kept)
    if not kept:
        return Chart("", 0, omitted, [], "no row has a value")
    if sort and point:
        kept.sort(key=lambda it: (it[1][point] is None, -(it[1][point] or 0)))
    all_kept = [r for r, _ in kept]
    ix = _index_rows(all_kept)
    cut = max(0, len(kept) - MAX_ROWS)
    kept = kept[:MAX_ROWS]
    allv = [v for _, vals in kept for v in vals.values() if v is not None] + ([ref] if ref is not None else [])
    d0, d1 = domain if domain else _domain(allv)
    left, right, top, rowh = 170, 60, 26, 24
    width = 760
    height = top + rowh * len(kept) + 34
    plot = width - left - right
    xs = lambda v: left + (v - d0) / (d1 - d0) * plot if d1 > d0 else left
    out = [_open(width, height, title or "Range chart", "One row per item: range bar, point value and, where given, a second value.")]
    for t in _axis_ticks(d0, d1):
        x = xs(t)
        out.append(_line(x, top - 6, x, height - 28, "#e3e8e4"))
        out.append(_text(x, height - 14, _fmt_tick(t), 10, "middle", fill="#555"))
    if ref is not None and d0 <= ref <= d1:
        out.append(_line(xs(ref), top - 8, xs(ref), height - 28, "#444", 1.2, "4 3"))
    if xlabel:
        out.append(_text(left + plot / 2.0, height - 2, xlabel, 10, "middle", fill="#555"))
    colours = tool_colours([str(r.get(tool_key or label, "")) for r, _ in kept])
    for i, (r, vals) in enumerate(kept):
        y = top + i * rowh + rowh / 2.0
        name = str(r.get(label, ""))
        tool = str(r.get(tool_key or label, ""))
        drv = is_derived(tool) if derived is None else derived
        col = colours.get(tool, PALETTE[0])
        ra = _row_attr(ix, r)
        out.append(_text(left - 8, y + 4, short(name, 26), 11, "end", extra="data-tool='%s' %s" % (esc(tool), ra)))
        l, h, p, e = (vals.get(c) if c else None for c in (lo, hi, point, extra))
        if l is not None and h is not None:
            out.append("<g class='gs-mark' data-tool='%s' " % esc(tool) + ra + "><title>%s</title><rect x='%.1f' y='%.1f' width='%.1f' height='8' rx='2' fill='%s' fill-opacity='0.30' stroke='%s'%s/></g>" % (
                esc("%s: %s to %s" % (name, _fmt_tick(l), _fmt_tick(h))), xs(min(l, h)), y - 4, abs(xs(h) - xs(l)), col, col, " stroke-dasharray='3 2'" if drv else ""))
        if l is not None and h is None and p is not None:
            out.append(_line(xs(min(l, p)), y, xs(max(l, p)), y, col, 3))
        if p is not None:
            out.append(marker("circle", xs(p), y, 9, col, derived=drv, title="%s: %s" % (name, _fmt_tick(p)), tool=tool, key=name, extra=ra))
        if e is not None:
            out.append(marker("diamond", xs(e), y, 9, "#ffffff", stroke=col, derived=drv, title="%s (%s): %s" % (name, extra, _fmt_tick(e)), tool=tool, key=name, extra=ra))
    out.append("</svg>")
    return Chart("".join(out), len(kept), omitted, all_kept, truncated=cut)


# ------------------------------------------------------------------------------------------------ bars
def bar_chart(rows, label, value, title="", domain=None, ref=None, xlabel="", tool_key=None, sort=True, flag=None):
    """Horizontal bars (a lollipop when the bars are thin): one row per item. `flag` is a column whose truthy value gets a ring and a text mark."""
    kept = [(r, num(r.get(value))) for r in rows]
    omitted = sum(1 for _, v in kept if v is None)
    kept = [(r, v) for r, v in kept if v is not None]
    if not kept:
        return Chart("", 0, omitted, [], "no row has a value")
    if sort:
        kept.sort(key=lambda it: -it[1])
    all_kept = [r for r, _ in kept]
    ix = _index_rows(all_kept)
    cut = max(0, len(kept) - MAX_ROWS)
    kept = kept[:MAX_ROWS]
    d0, d1 = domain if domain else (min(0.0, min(v for _, v in kept)), max(v for _, v in kept) or 1.0)
    if d1 <= d0:
        d1 = d0 + 1
    left, right, top, rowh, width = 170, 70, 18, 22, 760
    height = top + rowh * len(kept) + 34
    plot = width - left - right
    xs = lambda v: left + (v - d0) / (d1 - d0) * plot
    out = [_open(width, height, title or "Bar chart")]
    for t in _axis_ticks(d0, d1):
        out.append(_line(xs(t), top - 4, xs(t), height - 28, "#e3e8e4"))
        out.append(_text(xs(t), height - 14, _fmt_tick(t), 10, "middle", fill="#555"))
    if ref is not None and d0 <= ref <= d1:
        out.append(_line(xs(ref), top - 6, xs(ref), height - 28, "#444", 1.2, "4 3"))
    if xlabel:
        out.append(_text(left + plot / 2.0, height - 2, xlabel, 10, "middle", fill="#555"))
    colours = tool_colours([str(r.get(tool_key or label, "")) for r, _ in kept])
    for i, (r, v) in enumerate(kept):
        y = top + i * rowh
        tool = str(r.get(tool_key or label, ""))
        drv = is_derived(tool)
        col = colours.get(tool, PALETTE[0])
        x0, x1 = xs(min(0.0, v) if d0 < 0 else d0), xs(v)
        ra = _row_attr(ix, r)
        out.append(_text(left - 8, y + 14, short(r.get(label, ""), 26), 11, "end", extra="data-tool='%s' %s" % (esc(tool), ra)))
        out.append("<g class='gs-mark' data-tool='%s' data-key='%s' %s><title>%s</title><rect x='%.1f' y='%.1f' width='%.1f' height='13' fill='%s' fill-opacity='%s' stroke='%s'%s/></g>" % (
            esc(tool), esc(r.get(label, "")), ra, esc("%s: %s" % (r.get(label, ""), _fmt_tick(v))), min(x0, x1), y + 3, abs(x1 - x0), col,
            "0" if drv else "0.85", col, " stroke-dasharray='3 2'" if drv else ""))
        out.append(_text(x1 + 5, y + 14, _fmt_tick(v), 10, fill="#333"))
        if flag and str(r.get(flag, "")).strip().lower() in ("1", "true", "yes", "y"):
            out.append(_text(width - right + 8, y + 14, "▲ " + flag.replace("_", " "), 9, fill="#8c2018"))
    out.append("</svg>")
    return Chart("".join(out), len(kept), omitted, all_kept, truncated=cut)


def stack_chart(rows, label, parts, title="", normalise=True, xlabel="", tool_key=None):
    """Stacked horizontal bars. parts = [(column, legend name, colour)]; a blank part is a gap (not zero) and is listed in the omitted count."""
    kept, omitted = [], 0
    for r in rows:
        vals = [num(r.get(c)) for c, _, _ in parts]
        if all(v is None for v in vals):
            omitted += 1
            continue
        kept.append((r, vals))
    if not kept:
        return Chart("", 0, omitted, [], "no row has a value")
    all_kept = [r for r, _ in kept]
    ix = _index_rows(all_kept)
    cut = max(0, len(kept) - MAX_ROWS)
    kept = kept[:MAX_ROWS]
    left, right, top, rowh, width = 170, 30, 34, 22, 760
    height = top + rowh * len(kept) + 30
    plot = width - left - right
    out = [_open(width, height, title or "Stacked bars")]
    lx = left
    for c, name, col in parts:
        out.append("<rect x='%.1f' y='8' width='11' height='11' fill='%s'/>" % (lx, col))
        out.append(_text(lx + 15, 18, name, 10))
        lx += 24 + 6.2 * len(name)
    for i, (r, vals) in enumerate(kept):
        y = top + i * rowh
        total = sum(v for v in vals if v is not None) or 1.0
        denom = total if normalise else max(sum(v for v in vs if v is not None) for _, vs in kept) or 1.0
        ra = _row_attr(ix, r)
        out.append(_text(left - 8, y + 14, short(r.get(label, ""), 26), 11, "end", extra="data-tool='%s' %s" % (esc(r.get(tool_key or label, "")), ra)))
        x = left
        for (c, name, col), v in zip(parts, vals):
            if v is None or v <= 0:
                continue
            w = v / denom * plot
            out.append("<g class='gs-mark' data-tool='%s' data-key='%s' %s><title>%s</title><rect x='%.1f' y='%.1f' width='%.1f' height='14' fill='%s' stroke='#fff' stroke-width='0.6'/></g>" % (
                esc(r.get(tool_key or label, "")), esc(r.get(label, "")), ra, esc("%s, %s: %s of %s" % (r.get(label, ""), name, _fmt_tick(v), _fmt_tick(total))), x, y + 3, w, col))
            x += w
    if xlabel:
        out.append(_text(left + plot / 2.0, height - 4, xlabel, 10, "middle", fill="#555"))
    out.append("</svg>")
    return Chart("".join(out), len(kept), omitted, all_kept, truncated=cut)


# ------------------------------------------------------------------------------------------------ heat matrix
def _ramp(t, lo="#f7fbff", hi="#08519c"):
    def h(c):
        return [int(c[i:i + 2], 16) for i in (1, 3, 5)]
    a, b = h(lo), h(hi)
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _diverge(t):
    """0..1 -> blue (0) through white (0.5) to orange (1)."""
    return _ramp(t * 2, "#2166ac", "#f7f7f7") if t < 0.5 else _ramp((t - 0.5) * 2, "#f7f7f7", "#b35806")


def heat_chart(rows, row_key, col_key, value, title="", diverging=False, domain=None, glyph=None, text=True, tool_key=None):
    """A matrix. rows -> row_key x col_key cells coloured by `value`; a blank cell is hatched ("not available"), never zero. `glyph` is a column whose text is drawn in the cell."""
    cells, rkeys, ckeys = {}, [], []
    omitted = 0
    for r in rows:
        rk, ck = str(r.get(row_key, "")), str(r.get(col_key, ""))
        v = num(r.get(value))
        if v is None and not (glyph and str(r.get(glyph, "")).strip()):
            omitted += 1                       # the cell stays in the matrix, drawn as "not available" (never a colour for zero)
        if rk not in rkeys:
            rkeys.append(rk)
        if ck not in ckeys:
            ckeys.append(ck)
        cells[(rk, ck)] = (v, r)
    if not cells:
        return Chart("", 0, omitted, [], "no row has a value")
    all_rows = [r for _, r in cells.values()]
    ix = _index_rows(all_rows)
    cut = max(0, len(rkeys) - MAX_ROWS) + max(0, len(ckeys) - MAX_COLS)
    rkeys, ckeys = rkeys[:MAX_ROWS], ckeys[:MAX_COLS]
    cells = {k: v for k, v in cells.items() if k[0] in rkeys and k[1] in ckeys}
    vals = [v for v, _ in cells.values() if v is not None]
    d0, d1 = domain if domain else ((min(vals), max(vals)) if vals else (0, 1))
    if d1 <= d0:
        d1 = d0 + 1
    left, top, cw, ch = 150, 70, (66 if len(ckeys) <= 8 else 46), 26
    width = max(560, left + cw * len(ckeys) + 30)
    height = top + ch * len(rkeys) + 30
    out = [_open(width, height, title or "Matrix")]
    for j, ck in enumerate(ckeys):
        out.append("<text transform='translate(%.1f,%.1f) rotate(-45)' font-size='10' font-family='Arial,sans-serif' fill='currentColor'>%s</text>" % (left + j * cw + cw / 2.0, top - 6, esc(short(ck, 22))))
    for i, rk in enumerate(rkeys):
        y = top + i * ch
        out.append(_text(left - 8, y + 16, short(rk, 24), 11, "end", extra="data-tool='%s'" % esc(rk)))
        for j, ck in enumerate(ckeys):
            x = left + j * cw
            got = cells.get((rk, ck))
            if got is None:
                out.append("<rect x='%.1f' y='%.1f' width='%d' height='%d' fill='#f4f4f4' stroke='#fff'><title>%s</title></rect>" % (x, y, cw, ch, esc("%s | %s: not available" % (rk, ck))))
                continue
            v, r = got
            t = 0.5 if v is None else (v - d0) / (d1 - d0)
            fill = "#ececec" if v is None else (_diverge(t) if diverging else _ramp(t))
            tip = "%s | %s: %s" % (rk, ck, "not available" if v is None else _fmt_tick(v))
            label = str(r.get(glyph, "")) if glyph else ("" if (v is None or not text) else _fmt_tick(v))
            dark = v is not None and t > 0.62 and not diverging
            out.append("<g class='gs-mark' data-tool='%s' data-key='%s|%s' %s><title>%s</title><rect x='%.1f' y='%.1f' width='%d' height='%d' fill='%s' stroke='#fff'/>%s</g>" % (
                esc(r.get(tool_key, rk) if tool_key else rk), esc(rk), esc(ck), _row_attr(ix, r), esc(tip), x, y, cw, ch, fill,
                _text(x + cw / 2.0, y + 17, label, 10, "middle", fill="#fff" if dark else "#222") if label else ""))
    out.append("</svg>")
    return Chart("".join(out), len(cells), omitted, all_rows, truncated=cut)


# ------------------------------------------------------------------------------------------------ scatter
def scatter_chart(rows, x, y, label=None, size=None, group=None, title="", xlabel="", ylabel="", xdomain=None, ydomain=None, diagonal=False, tool_key=None, hline=None):
    """Points; `size` a numeric column for bubble size; `group` a column choosing colour and shape. A point missing x or y is omitted and counted."""
    pts, omitted = [], 0
    for r in rows:
        xv, yv = num(r.get(x)), num(r.get(y))
        if xv is None or yv is None:
            omitted += 1
            continue
        pts.append((r, xv, yv))
    if not pts:
        return Chart("", 0, omitted, [], "no row has both values")
    all_rows = [r for r, _, _ in pts]
    ix = _index_rows(all_rows)
    cut = max(0, len(pts) - MAX_POINTS)
    if cut:
        step = len(pts) / float(MAX_POINTS)
        pts = [pts[int(i * step)] for i in range(MAX_POINTS)]
    x0, x1 = xdomain if xdomain else _domain([p[1] for p in pts])
    y0, y1 = ydomain if ydomain else _domain([p[2] for p in pts])
    left, right, top, bottom, width, height = 62, 26, 18, 46, 760, 380
    px, py = width - left - right, height - top - bottom
    xs = lambda v: left + (v - x0) / (x1 - x0) * px if x1 > x0 else left
    ys = lambda v: top + py - (v - y0) / (y1 - y0) * py if y1 > y0 else top + py
    out = [_open(width, height, title or "Scatter")]
    for t in _axis_ticks(x0, x1):
        out.append(_line(xs(t), top, xs(t), top + py, "#e3e8e4"))
        out.append(_text(xs(t), top + py + 15, _fmt_tick(t), 10, "middle", fill="#555"))
    for t in _axis_ticks(y0, y1):
        out.append(_line(left, ys(t), left + px, ys(t), "#e3e8e4"))
        out.append(_text(left - 6, ys(t) + 3, _fmt_tick(t), 10, "end", fill="#555"))
    if diagonal:
        lo, hi = max(x0, y0), min(x1, y1)
        out.append(_line(xs(lo), ys(lo), xs(hi), ys(hi), "#444", 1.2, "4 3"))
    if hline is not None and y0 <= hline <= y1:
        out.append(_line(left, ys(hline), left + px, ys(hline), "#444", 1.2, "4 3"))
    out.append(_text(left + px / 2.0, height - 8, xlabel or x, 11, "middle", fill="#444"))
    out.append("<text transform='translate(14,%.1f) rotate(-90)' font-size='11' text-anchor='middle' font-family='Arial,sans-serif' fill='#444'>%s</text>" % (top + py / 2.0, esc(ylabel or y)))
    groups = sorted({str(r.get(group, "")) for r, _, _ in pts}) if group else [""]
    sizes = [num(r.get(size)) for r, _, _ in pts] if size else []
    smax = max([s for s in sizes if s is not None] or [1.0]) or 1.0
    for r, xv, yv in pts:
        g = str(r.get(group, "")) if group else ""
        gi = groups.index(g)
        sv = num(r.get(size)) if size else None
        d = 9 if sv is None else 7 + 14 * math.sqrt(max(sv, 0) / smax)
        tool = str(r.get(tool_key, r.get(label, ""))) if (tool_key or label) else ""
        tip = "%s (%s, %s)" % (r.get(label, ""), _fmt_tick(xv), _fmt_tick(yv)) + ("; " + size + " " + _fmt_tick(sv) if sv is not None else "")
        out.append(marker(SHAPES[gi % 4], xs(xv), ys(yv), d, colour_of(gi), derived=is_derived(tool), title=tip, tool=tool, key=str(r.get(label, "")), extra=_row_attr(ix, r)))
        if label and len(pts) <= 40:
            out.append(_text(xs(xv) + d / 2.0 + 3, ys(yv) + 3, short(r.get(label, ""), 16), 9, fill="#333", extra=_row_attr(ix, r)))
    if group and len(groups) > 1:
        lx = left
        for gi, g in enumerate(groups[:8]):
            out.append(marker(SHAPES[gi % 4], lx + 5, 9, 9, colour_of(gi)))
            out.append(_text(lx + 13, 12, short(g, 18), 9))
            lx += 30 + 6 * len(short(g, 18))
    out.append("</svg>")
    return Chart("".join(out), len(pts), omitted, all_rows, truncated=cut)


# ------------------------------------------------------------------------------------------------ curves
def curve_chart(series, title="", xlabel="", ylabel="", diagonal=False, xdomain=None, ydomain=None, step=False):
    """Lines. series = [(name, [(x, y), ...])]; points with a missing coordinate are dropped before drawing and counted."""
    clean, omitted = [], 0
    for name, pts in series:
        good = [(num(a), num(b)) for a, b in pts]
        omitted += sum(1 for a, b in good if a is None or b is None)
        good = [(a, b) for a, b in good if a is not None and b is not None]
        if good:
            good = sorted(good)
            if len(good) > MAX_POINTS // 2:
                step = len(good) / float(MAX_POINTS // 2)
                good = [good[int(i * step)] for i in range(MAX_POINTS // 2)]
            clean.append((name, good))
    if not clean:
        return Chart("", 0, omitted, [], "no point has both coordinates")
    allx = [a for _, p in clean for a, _ in p]
    ally = [b for _, p in clean for _, b in p]
    x0, x1 = xdomain if xdomain else _domain(allx)
    y0, y1 = ydomain if ydomain else _domain(ally)
    left, right, top, bottom, width, height = 62, 26, 24, 46, 760, 360
    px, py = width - left - right, height - top - bottom
    xs = lambda v: left + (v - x0) / (x1 - x0) * px if x1 > x0 else left
    ys = lambda v: top + py - (v - y0) / (y1 - y0) * py if y1 > y0 else top + py
    out = [_open(width, height, title or "Curves")]
    for t in _axis_ticks(x0, x1):
        out.append(_line(xs(t), top, xs(t), top + py, "#e3e8e4"))
        out.append(_text(xs(t), top + py + 15, _fmt_tick(t), 10, "middle", fill="#555"))
    for t in _axis_ticks(y0, y1):
        out.append(_line(left, ys(t), left + px, ys(t), "#e3e8e4"))
        out.append(_text(left - 6, ys(t) + 3, _fmt_tick(t), 10, "end", fill="#555"))
    if diagonal:
        lo, hi = max(x0, y0), min(x1, y1)
        out.append(_line(xs(lo), ys(lo), xs(hi), ys(hi), "#444", 1.2, "4 3"))
    out.append(_text(left + px / 2.0, height - 8, xlabel, 11, "middle", fill="#444"))
    out.append("<text transform='translate(14,%.1f) rotate(-90)' font-size='11' text-anchor='middle' font-family='Arial,sans-serif' fill='#444'>%s</text>" % (top + py / 2.0, esc(ylabel)))
    lx = left
    for i, (name, pts) in enumerate(clean):
        col, drv = colour_of(i), is_derived(name)
        if step:
            d = "M%.1f,%.1f" % (xs(pts[0][0]), ys(pts[0][1])) + "".join("H%.1fV%.1f" % (xs(a), ys(b)) for a, b in pts[1:])
        else:
            d = "M" + " L".join("%.1f,%.1f" % (xs(a), ys(b)) for a, b in pts)
        out.append("<g class='gs-mark' data-tool='%s'><title>%s</title><path d='%s' fill='none' stroke='%s' stroke-width='2'%s/></g>" % (
            esc(name), esc(name), d, col, " stroke-dasharray='5 3'" if drv else ""))
        for a, b in (pts if len(pts) <= 40 else []):
            out.append(marker(SHAPES[i % 4], xs(a), ys(b), 6, col, derived=drv, title="%s (%s, %s)" % (name, _fmt_tick(a), _fmt_tick(b)), tool=name))
        out.append(marker(SHAPES[i % 4], lx + 5, 12, 8, col, derived=drv))
        out.append(_text(lx + 13, 16, short(name, 18), 10))
        lx += 34 + 6 * len(short(name, 18))
    out.append("</svg>")
    return Chart("".join(out), sum(len(p) for _, p in clean), omitted)


# ------------------------------------------------------------------------------------------------ alluvial
def alluvial_chart(links, title="", left_title="", right_title="", highlight=None):
    """Two columns of nodes joined by ribbons. links = [(left_name, right_name, weight, tip)]; weight <= 0 or blank is omitted.

    Node height is proportional to its total weight; a ribbon's thickness to its weight, so the picture is a flow of the same unit (bases) end to end.
    """
    good = [(a, b, num(w), tip) for a, b, w, tip in links]
    omitted = sum(1 for _, _, w, _ in good if w is None or w <= 0)
    good = [(a, b, w, t) for a, b, w, t in good if w is not None and w > 0]
    if not good:
        return Chart("", 0, omitted, [], "no link has a positive weight")
    lnames = sorted({a for a, _, _, _ in good}, key=lambda n: -sum(w for a, _, w, _ in good if a == n))
    rnames = sorted({b for _, b, _, _ in good}, key=lambda n: -sum(w for _, b, w, _ in good if b == n))
    total = sum(w for _, _, w, _ in good)
    width, top, gap = 760, 34, 6
    avail = max(160, 30 * max(len(lnames), len(rnames)))
    scale = (avail - gap * (max(len(lnames), len(rnames)) - 1)) / total if total else 1
    scale = max(scale, 0.0001)
    height = top + int(total * scale) + gap * max(len(lnames), len(rnames)) + 30
    xl, xr, nw = 190, width - 190, 14

    def layout(names, side):
        pos, y = {}, top
        for n in names:
            w = sum(w_ for a, b, w_, _ in good if (a if side == "l" else b) == n)
            pos[n] = [y, y + w * scale, y]
            y += w * scale + gap
        return pos
    lp, rp = layout(lnames, "l"), layout(rnames, "r")
    out = [_open(width, height, title or "Flow between two sets of bins")]
    out.append(_text(xl, 18, left_title, 11, "end", "bold"))
    out.append(_text(xr, 18, right_title, 11, "start", "bold"))
    for a, b, w, tip in sorted(good, key=lambda g: -g[2]):
        th = max(w * scale, 1.0)
        ly0, ry0 = lp[a][2], rp[b][2]
        lp[a][2] += th
        rp[b][2] += th
        x0, x1 = xl + nw, xr
        cx = (x0 + x1) / 2.0
        d = "M%.1f,%.1f C%.1f,%.1f %.1f,%.1f %.1f,%.1f L%.1f,%.1f C%.1f,%.1f %.1f,%.1f %.1f,%.1f Z" % (
            x0, ly0, cx, ly0, cx, ry0, x1, ry0, x1, ry0 + th, cx, ry0 + th, cx, ly0 + th, x0, ly0 + th)
        hot = highlight is not None and (a == highlight or b == highlight)
        out.append("<g class='gs-mark' data-key='%s|%s'><title>%s</title><path d='%s' fill='%s' fill-opacity='%s' stroke='%s' stroke-opacity='0.6'/></g>" % (
            esc(a), esc(b), esc(tip), d, "#E69F00" if hot else "#56B4E9", "0.75" if hot else "0.40", "#0072B2"))
    for names, pos, x, anchor in ((lnames, lp, xl, "end"), (rnames, rp, xr, "start")):
        for n in names:
            y0, y1 = pos[n][0], pos[n][1]
            out.append("<rect x='%.1f' y='%.1f' width='%d' height='%.1f' fill='#333'/>" % (x if anchor == "start" else x, y0, nw if anchor == "start" else nw, max(y1 - y0, 1.0)))
            out.append(_text(x - 5 if anchor == "end" else x + nw + 5, (y0 + y1) / 2.0 + 4, short(n, 24), 10, anchor))
    out.append("</svg>")
    return Chart("".join(out), len(good), omitted, [{"left": a, "right": b, "weight": w} for a, b, w, _ in good])


# ------------------------------------------------------------------------------------------------ layered graph
def layered_graph(layers, edges, title="", layer_titles=None, node_class=None):
    """A left-to-right layered directed graph, hand laid out: layers = [[node, ...], ...], edges = [(a, b, label)]. Used for provenance (nothing is computed here)."""
    names = [n for layer in layers for n in layer]
    if not names:
        return Chart("", 0, 0, [], "no node to draw")
    width, top, colw, nh, gap = 760, 34, 0, 22, 10
    colw = (width - 40) / float(len(layers))
    height = top + max(len(layer) for layer in layers) * (nh + gap) + 20
    pos = {}
    for li, layer in enumerate(layers):
        for ni, n in enumerate(layer):
            pos[n] = (20 + li * colw, top + ni * (nh + gap))
    out = [_open(width, height, title or "Provenance graph")]
    for li, lt in enumerate(layer_titles or []):
        out.append(_text(20 + li * colw, 18, lt, 11, "start", "bold"))
    for a, b, lab in edges:
        if a in pos and b in pos:
            x1, y1, x2, y2 = pos[a][0] + colw * 0.78, pos[a][1] + nh / 2.0, pos[b][0], pos[b][1] + nh / 2.0
            cx = (x1 + x2) / 2.0
            out.append("<path d='M%.1f,%.1f C%.1f,%.1f %.1f,%.1f %.1f,%.1f' fill='none' stroke='#7a8b80' stroke-width='1.3'><title>%s</title></path>" % (x1, y1, cx, y1, cx, y2, x2, y2, esc("%s -> %s%s" % (a, b, (": " + lab) if lab else ""))))
    for n, (x, y) in pos.items():
        cls = (node_class or {}).get(n, "")
        out.append("<g class='gs-mark' data-tool='%s'><title>%s</title><rect x='%.1f' y='%.1f' width='%.1f' height='%d' rx='4' fill='%s' stroke='#33443a'/>%s</g>" % (
            esc(n), esc(n), x, y, colw * 0.78, nh, "#fdf5e3" if cls == "warn" else ("#eef8f0" if cls == "ok" else "#f4f7f5"), _text(x + 6, y + 15, short(n, int(colw * 0.78 / 6.2)), 10)))
    out.append("</svg>")
    return Chart("".join(out), len(names), 0, [{"from": a, "to": b, "label": lab} for a, b, lab in edges])


# ------------------------------------------------------------------------------------------------ evidence chip, card, export
def claim_tier_of(command, root=None):
    """(tier, evidence) of an analysis command from config/claim_tiers.tsv, or ("", "") when it has no row."""
    base = root or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    rows = rc.read_tsv(os.path.join(base, "config", "claim_tiers.tsv")) or []
    for r in rows:
        if r.get("command") == command:
            return r.get("tier", ""), r.get("evidence", "")
    return "", ""


def scoring_version():
    try:
        import plasbench_common as pc
        return str(pc.SCORING_VERSION)
    except Exception:
        return ""


def evidence_chip(sources, producer="", command="", exploratory=True, n_isolates=None, n_clusters=None):
    """One line under the title: where the data came from and how far it may be read. Exploratory unless the table is registered."""
    tier, evidence = claim_tier_of(command) if command else ("", "")
    bits = ["<span class='gs-chip' title='source table'>%s</span>" % esc(", ".join("benchmark.%s.tsv" % s for s in sources))]
    if producer:
        bits.append("<span class='gs-chip' title='the script that wrote it'>%s</span>" % esc(producer))
    if tier:
        bits.append("<span class='gs-chip gs-tier' title='what the numbers may be said to show'>%s%s</span>" % (esc(tier.replace("_", " ")), (" · " + esc(evidence) + " evidence") if evidence else ""))
    bits.append("<span class='gs-chip %s'>%s</span>" % ("gs-exp" if exploratory else "gs-reg", "exploratory" if exploratory else "registered"))
    if n_isolates is not None:
        bits.append("<span class='gs-chip'>%s isolates</span>" % esc(n_isolates))
    if n_clusters is not None:
        bits.append("<span class='gs-chip'>%s independent clusters</span>" % esc(n_clusters))
    sv = scoring_version()
    if sv:
        bits.append("<span class='gs-chip'>scoring version %s</span>" % esc(sv))
    return "<div class='gs-chips'>%s</div>" % "".join(bits)


def table_html(rows, columns, cap=None):
    """The table behind a chart: plain, sortable, capped (the CSV export carries every row)."""
    if not rows:
        return ""
    cap = cap or CARD_ROW_CAP
    shown = rows[:cap]
    head = "".join("<th>%s</th>" % esc(c) for c in columns)
    body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % (esc(r.get(c, "")) if str(r.get(c, "")).strip() != "" else "<span class='rpt-missing' title='not available'>—</span>") for c in columns) for r in shown)
    more = "<p class='note'>Showing %d of %d rows. The whole table is in the results folder; the CSV button saves the first %d.</p>" % (len(shown), len(rows), min(len(rows), CARD_ROW_CAP * 3)) if len(rows) > cap else ""
    return "<div class='panel'><table class='sortable'><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>%s" % (head, body, more)


def _link_rows(svg, chart_rows, rows, cap):
    """Turn the marks' data-row (a position in chart.rows) into a position in the rows behind the card (the table and the JSON the command bar reads).

    A mark whose row is not among the first `cap` of those rows (a chart built from derived rows, or a row past the cap) loses the attribute: it is then never dimmed, and the
    page says how many marks the bar can reach. Returns the new svg and the number of marks that stay linked."""
    if "data-row='" not in svg:
        return svg, 0
    if rows is chart_rows:
        to_table = {i: i for i in range(min(len(chart_rows), cap))}
    else:
        pos = {id(r): j for j, r in enumerate(rows[:cap])}
        to_table = {i: pos[id(r)] for i, r in enumerate(chart_rows) if id(r) in pos}
    linked = [0]

    def sub(match):
        j = to_table.get(int(match.group(1)))
        if j is None:
            return ""
        linked[0] += 1
        return " data-row='%d'" % j
    return re.sub(r" ?data-row='(\d+)'", sub, svg), linked[0]


def card(figure_id, title, chart, sources, columns, producer="", command="", how="", n_isolates=None, n_clusters=None, exploratory=True, derived_note=False, source_rows=None):
    """The unit of the atlas: title, evidence chip, chart (or a visible "Not run" reason), its caption, the table behind it, and the export row."""
    rows = source_rows if source_rows is not None else chart.rows
    linked = 0
    if not chart.svg:
        body = str(rc.not_run(chart.note or "no row had a value for this chart"))
        exports = ""
    else:
        omitted = ("<p class='note'>%d of %d row(s) had no value for this chart and are not drawn (a blank is not a zero).</p>" % (chart.omitted, chart.drawn + chart.omitted)) if chart.omitted else ""
        if chart.truncated:
            omitted += "<p class='note'>The chart draws the first %d; %d more are in the table (and in the CSV, up to %d rows).</p>" % (chart.drawn, chart.truncated, CARD_ROW_CAP * 3)
        dnote = "<p class='note'>Dashed, hollow marks are a derived arm: built from tools already ranked, drawn for comparison only, in no ranking.</p>" if derived_note else ""
        svg, linked = _link_rows(chart.svg, chart.rows, rows, CARD_ROW_CAP * 3)
        payload = json.dumps(rows[:CARD_ROW_CAP * 3], separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
        cut_note = ("<p class='note'>The CSV holds the first %d of %d rows; the whole table is in the results folder.</p>" % (min(len(rows), CARD_ROW_CAP * 3), len(rows))) if len(rows) > CARD_ROW_CAP * 3 else ""
        body = ("<div class='gs-plot'>%s</div>%s%s%s<details><summary>Table behind this chart (%d rows)</summary>%s</details>"
                "<script type='application/json' class='gs-data' data-figure='%s' data-total='%d'>%s</script>" % (
                    svg, omitted + cut_note, dnote, ("<p class='note'>%s</p>" % how) if how else "", len(rows), table_html(rows, columns), esc(figure_id), len(rows), payload))
        exports = ("<div class='gs-exports' role='group' aria-label='Export %s'><button type='button' data-gs-export='svg'>SVG</button>"
                   "<button type='button' data-gs-export='png'>PNG</button><button type='button' data-gs-export='csv'>CSV</button></div>" % esc(title))
    return ("<article class='gs-card' id='gs-%s' data-figure='%s' data-sources='%s' data-linked='%d'><header><h3>%s</h3>%s</header>%s%s</article>" % (
        esc(figure_id), esc(figure_id), esc(",".join(sources)), linked, esc(title), evidence_chip(sources, producer, command, exploratory, n_isolates, n_clusters), body, exports))


def kpi_strip(items):
    """items = [(label, value, hint)]. A blank value is shown as 'not available'."""
    cells = "".join("<div class='gs-kpi'><b>%s</b><span>%s</span>%s</div>" % (
        esc(v) if str(v) != "" else "—", esc(l), ("<i>%s</i>" % esc(h)) if h else "") for l, v, h in items)
    return "<div class='gs-kpis'>%s</div>" % cells


STYLE = """
.gs-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(520px,100%),1fr));gap:16px;margin:12px 0}
.gs-compact .gs-grid{grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr));gap:8px}
.gs-compact .gs-card{padding:8px 10px}
.gs-compact .gs-card svg{max-height:230px}
.gs-card{border:1px solid #cfd8d1;border-radius:8px;padding:12px 14px;background:#fff;min-width:0}
.gs-card h3{margin:0 0 6px;font:bold 15px Arial,sans-serif}
.gs-chips{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 8px}
.gs-chip{font:11px Arial,sans-serif;border:1px solid #b9c6bd;border-radius:10px;padding:1px 7px;background:#f4f7f5;color:#33443a}
.gs-exp{background:#f6ead1;border-color:#a35c05;color:#765000}.gs-reg{background:#dcefdc;border-color:#17805a;color:#07573e}.gs-tier{background:#e8eef9;border-color:#4a6fb0;color:#1f3f7a}
.gs-plot{overflow:auto}.gs-chart{max-width:100%;height:auto;color:#1f2a24}
.gs-exports{display:flex;gap:6px;margin-top:8px}.gs-exports button{font:12px Arial,sans-serif;padding:3px 10px;border:1px solid #8aa196;border-radius:4px;background:#f4f7f5;cursor:pointer}
.gs-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:10px 0}
.gs-kpi{border:1px solid #cfd8d1;border-radius:8px;padding:8px 10px;background:#f9fbfa;font:12px Arial,sans-serif}.gs-kpi b{display:block;font-size:20px}.gs-kpi i{display:block;color:#5b6b61}
.gs-bar{position:sticky;top:0;z-index:5;display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding:8px 10px;background:#eef3f0;border:1px solid #cfd8d1;border-radius:6px;font:12px Arial,sans-serif}
.gs-bar label{display:flex;gap:4px;align-items:center}.gs-dim{opacity:.18}.gs-hot{outline:2px solid #D55E00}
.gs-sub{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.gs-sub a{font:12px Arial,sans-serif;padding:3px 10px;border:1px solid #8aa196;border-radius:14px;text-decoration:none;color:#1f3f2a}
.gs-tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px}.gs-tile{border:1px solid #cfd8d1;border-radius:6px;padding:6px 8px;font:12px Arial,sans-serif}.gs-tile h4{margin:0 0 4px;font-size:13px}.gs-tile table{width:100%;border-collapse:collapse}.gs-tile th{text-align:left;font-weight:normal;color:#5b6b61;padding-right:6px}.gs-ok{background:#eef8f0}.gs-warn{background:#fdf5e3}.gs-bad{background:#fbeceb}
@media print{.gs-bar,.gs-exports{display:none}.gs-card{break-inside:avoid}}
"""


def kit_script():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "report", "gs_kit.html")
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def filter_bar(tools):
    """The sticky bar: tool filter (hide others), a clear button, density. Works through data-tool on marks; without JavaScript it is simply not shown."""
    opts = "".join("<label><input type='checkbox' class='gs-tool' value='%s' checked> %s</label>" % (esc(t), esc(short(t, 20))) for t in sorted(set(tools)))
    return ("<div class='gs-bar' id='gs-bar' hidden role='toolbar' aria-label='Evidence atlas filters'><strong>Tools</strong>%s"
            "<button type='button' id='gs-clear'>Show all</button><label><input type='checkbox' id='gs-dense'> Compact</label></div>" % opts)


# ------------------------------------------------------------------------------------------------ figure registry
REGISTRY = {}          # figure_id -> dict(theme, title, tables, producer, command, requires, join_keys, module, func)


def figure(figure_id, theme, title, tables, producer="", command="", requires=None, join_keys="", how=""):
    """Register one atlas card. `requires` = {table: [column, ...]} is checked against config/table_contracts.tsv by the tests."""
    def wrap(func):
        REGISTRY[figure_id] = {"figure_id": figure_id, "theme": theme, "title": title, "tables": list(tables), "producer": producer, "command": command,
                               "requires": requires or {}, "join_keys": join_keys, "how": how, "module": func.__module__, "func": func}
        return func
    return wrap


class Ctx:
    """What a builder reads from: tables by name (loaded once, remembered), the first isolate, and the isolate count."""

    def __init__(self, results_dir):
        self.results_dir, self._cache, self.used = results_dir, {}, set()

    def t(self, name):
        self.used.add(name)
        if name not in self._cache:
            self._cache[name] = load(self.results_dir, name)
        return self._cache[name]

    def json(self, filename):
        return load_json(self.results_dir, filename)

    def file(self, filename):
        """Rows of a results file that is not a benchmark.* table (scores.tsv, scores.derived.tsv); read once, remembered under files_used."""
        self.files_used = getattr(self, "files_used", set()) | {filename}
        if filename not in self._cache:
            self._cache[filename] = (rc.read_tsv(os.path.join(str(self.results_dir), filename)) or []) if self.results_dir else []
        return self._cache[filename]


def first_sample(rows, key="sample"):
    """The first isolate that has rows (the atlas draws one isolate at a time for per-contig and per-bin views)."""
    for r in rows:
        if str(r.get(key, "")).strip():
            return str(r.get(key))
    return ""


def tag(rows, label, *parts, sep=" · "):
    """Copies of rows with a composed label column (so one chart can draw a table with several tracks or metrics)."""
    out = []
    for r in rows:
        c = dict(r)
        c[label] = sep.join(str(r.get(p, "")) for p in parts if str(r.get(p, "")).strip())
        out.append(c)
    return out


def count_by(rows, key, *, sub=None):
    """[{key: value, count: n}] or, with `sub`, a wide table [{key: value, <each sub value>: n}] (a stacked-bar input)."""
    if sub is None:
        counts = {}
        for r in rows:
            counts[str(r.get(key, ""))] = counts.get(str(r.get(key, "")), 0) + 1
        return [{key: k, "count": v} for k, v in sorted(counts.items())]
    table, subs = {}, []
    for r in rows:
        k, s = str(r.get(key, "")), str(r.get(sub, ""))
        if s not in subs:
            subs.append(s)
        table.setdefault(k, {})[s] = table.get(k, {}).get(s, 0) + 1
    return [dict({key: k}, **{s: table[k].get(s, 0) for s in subs}) for k in sorted(table)], subs


def board_chart(items, title=""):
    """A grid of status cards (hypotheses, tool cards): items = [(heading, [(label, value)], status_class)]. HTML, no SVG; exports CSV only."""
    cells, total = [], len(items)
    items = items[:MAX_ROWS]
    for head, facts, cls in items:
        rows = "".join("<tr><th scope='row'>%s</th><td>%s</td></tr>" % (esc(l), esc(v) if str(v).strip() else "<span class='rpt-missing' title='not available'>—</span>") for l, v in facts)
        cells.append("<div class='gs-tile %s'><h4>%s</h4><table>%s</table></div>" % (esc(cls), esc(head), rows))
    html_ = "<div class='gs-tiles' role='list' aria-label='%s'>%s</div>" % (esc(title), "".join(cells))
    return Chart(html_, len(items), 0, [], truncated=max(0, total - len(items)))


if __name__ == "__main__":
    print(__doc__)
