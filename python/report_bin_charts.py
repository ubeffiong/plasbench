#!/usr/bin/env python3
"""
report_bin_charts.py -- the chart primitives of the Bins view: hand-written SVG, no library, the same honesty rules as report_gs.py.

  ring_chart(contigs, ...)       the contigs of one bin as arcs of a ring, arc length = bases, colour = copy number against the chromosome estimate (log2,
                                 diverging, 1x is white), outer glyphs = markers on the contig, inner track = share of reads that map to several places.
                                 The order is by length: it is NOT a genome map, the scorecard has no coordinates, and the chart says so.
  strip_chart(contigs, ...)      copy number of each contig (log2), dot area = length, the 1x line and the median +- MAD band of the bin
  upset_chart(bins, sets, ...)   which flags occur together: bars of the commonest combinations over a dot matrix
  slope_chart(pairs, ...)        a value before and after, one line per measure

Every function returns a report_gs.Chart (svg, drawn, omitted, rows, note). A blank is never drawn as zero: a contig without a copy number is a hatched arc (ring) or is
left out and counted (strip). Nothing here scores or ranks anything.

Standard library only.
"""
import math
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_gs as gs  # noqa: E402

esc = gs.esc
num = gs.num
MAX_ARCS = 40            # contigs drawn as arcs; the rest are one grey arc, named in its tooltip (the table behind the chart lists them all)
STATUS_GLYPH = {"ok": "\u2713", "flag": "\u26a0", "fail": "\u2718", "not_measured": "\u00b7"}
STATUS_WORD = {"ok": "ok", "flag": "flag", "fail": "FAIL", "not_measured": "not measured"}
STATUS_COLOUR = {"ok": "#1b7837", "flag": "#b8860b", "fail": "#b2182b", "not_measured": "#8a8a8a"}


def log2_copy(value):
    """log2 of a copy number, or None for a blank, a non-number or a value that is not above zero."""
    v = num(value)
    return math.log2(v) if v is not None and v > 0 else None


def copy_colour(value):
    """Diverging colour of a copy number against the chromosome: 0.25x blue ... 1x white ... 4x orange; None for a blank."""
    lg = log2_copy(value)
    if lg is None:
        return None
    return gs._diverge((max(-2.0, min(2.0, lg)) + 2.0) / 4.0)


def _xy(cx, cy, r, angle):
    return cx + r * math.sin(angle), cy - r * math.cos(angle)


def _arc(cx, cy, r_out, r_in, a0, a1):
    """The path of a ring segment between two angles (radians, clockwise from the top)."""
    large = 1 if (a1 - a0) > math.pi else 0
    x0, y0 = _xy(cx, cy, r_out, a0)
    x1, y1 = _xy(cx, cy, r_out, a1)
    x2, y2 = _xy(cx, cy, r_in, a1)
    x3, y3 = _xy(cx, cy, r_in, a0)
    return "M%.2f,%.2f A%.2f,%.2f 0 %d 1 %.2f,%.2f L%.2f,%.2f A%.2f,%.2f 0 %d 0 %.2f,%.2f Z" % (x0, y0, r_out, r_out, large, x1, y1, x2, y2, r_in, r_in, large, x3, y3)


def arc_label(name):
    """A short label for an arc: NODE_12_length_... -> #12, else the first 8 characters of the part after '::'."""
    tail = str(name).split("::")[-1]
    m = re.match(r"NODE_(\d+)", tail)
    return "#" + m.group(1) if m else gs.short(tail, 8)


def contig_rows(rows):
    """Contigs of one bin with numbers parsed: [(row, length, copy number or None)], longest first; rows without a length are dropped."""
    out = []
    for r in rows:
        length = num(r.get("length_bp"))
        if length is None or length <= 0:
            continue
        out.append((r, length, num(r.get("copy_number"))))
    out.sort(key=lambda t: (-t[1], str(t[0].get("contig", ""))))
    return out


def _is_yes(value):
    return str(value or "").strip().lower() in ("1", "true", "yes", "y")


def _count(value):
    v = num(value)
    return v if v is not None else 0


def ring_chart(contigs, title="", centre=("", "")):
    """The bin as a ring. `contigs` = rows of benchmark.bin_scorecard_contigs.tsv for ONE bin. Arcs are drawn longest first, at most MAX_ARCS of them."""
    items = contig_rows(contigs)
    if not items:
        return gs.empty_chart("this bin has no contig with a length")
    omitted = sum(1 for _, _, cn in items if cn is None)
    shown, rest = items[:MAX_ARCS], items[MAX_ARCS:]
    total = sum(l for _, l, _ in items)
    gap = math.radians(1.6)
    n_arcs = len(shown) + (1 if rest else 0)
    span = 2 * math.pi - gap * n_arcs
    cx, cy, r_out, r_in = 215.0, 215.0, 150.0, 112.0
    sizes = [l for _, l, _ in shown] + ([sum(l for _, l, _ in rest)] if rest else [])
    floor = 0.012 * total                                   # an arc is never thinner than 1.2% of the ring, so a short contig stays visible
    sized = [max(s, floor) for s in sizes]
    scale = span / float(sum(sized))
    out = [gs._open(430, 540, title or "Contigs of a bin", "Contigs of one predicted bin as arcs of a ring, longest first; colour is copy number against the chromosome estimate. The order is by length, not genome coordinates.")]
    out.append("<defs><pattern id='gs-hatch' width='6' height='6' patternUnits='userSpaceOnUse' patternTransform='rotate(45)'><rect width='6' height='6' fill='#f1f1f1'/>"
               "<line x1='0' y1='0' x2='0' y2='6' stroke='#9a9a9a' stroke-width='2'/></pattern></defs>")
    angle = gap / 2.0
    glyph_rows = 0
    for k, size in enumerate(sized):
        a0, a1 = angle, angle + size * scale
        angle = a1 + gap
        if k < len(shown):
            r, length, cn = shown[k]
            name = str(r.get("contig", ""))
            colour = copy_colour(cn)
            tip = "%s | %s bp | copy number %s" % (name, "{:,}".format(int(length)), "not measured" if cn is None else "%.2fx the chromosome estimate" % cn)
            share = num(r.get("low_mapq_share"))
            tip += " | multi-mapped read share %s" % ("not measured" if share is None else "%.0f%%" % (100 * share))
            out.append("<g class='gs-mark' data-key='%s'><title>%s</title><path d='%s' fill='%s' stroke='%s' stroke-width='%s'%s/></g>" % (
                esc(name), esc(tip), _arc(cx, cy, r_out, r_in, a0, a1), colour or "url(#gs-hatch)", "#222" if colour else "#777", "1.4" if colour else "1",
                " stroke-dasharray='4 2'" if _is_yes(r.get("repeat_masked")) else ""))
            if share is not None and share > 0:
                out.append("<path d='%s' fill='#6a3d9a' fill-opacity='%.2f'><title>%s</title></path>" % (_arc(cx, cy, r_in - 4, r_in - 12, a0, a1), min(1.0, share), esc("multi-mapped reads: %.0f%% of the reads of %s" % (100 * share, name))))
            mid = (a0 + a1) / 2.0
            marks = []
            if _count(r.get("rrna_hits")) > 0:
                marks.append(("triangle", "#b2182b", "rRNA gene on %s" % name))
            if _count(r.get("core_marker_hits")) > 0:
                marks.append(("diamond", "#000000", "universal single-copy marker on %s" % name))
            if _count(r.get("is_loci")) > 0:
                marks.append(("square", "#7f7f7f", "insertion sequence on %s" % name))
            for j, (shape, fill, why) in enumerate(marks):
                x, y = _xy(cx, cy, r_out + 14 + 14 * j, mid)
                out.append(gs.marker(shape, x, y, 10, fill, title=why, key=name))
            glyph_rows = max(glyph_rows, len(marks))
            if (a1 - a0) > 0.16:
                x, y = _xy(cx, cy, (r_out + r_in) / 2.0, mid)
                out.append(gs._text(x, y + 3, arc_label(name), 8, "middle", fill="#111" if (colour is None or log2_copy(cn) is None or abs(log2_copy(cn)) < 1.2) else "#fff"))
        else:
            names = ", ".join(str(r.get("contig", "")) for r, _, _ in rest[:6]) + ("..." if len(rest) > 6 else "")
            out.append("<g class='gs-mark'><title>%s</title><path d='%s' fill='#cfcfcf' stroke='#777'/></g>" % (esc("%d more contigs (%s bp): %s" % (len(rest), "{:,}".format(int(sum(l for _, l, _ in rest))), names)), _arc(cx, cy, r_out, r_in, a0, a1)))
    out.append(gs._text(cx, cy - 6, centre[0] or "", 13, "middle", "bold"))
    out.append(gs._text(cx, cy + 12, centre[1] or "", 11, "middle", fill="#555"))
    ly = 428
    out.append(gs._text(20, ly, "copy number vs the chromosome estimate (log2)", 10, fill="#555"))
    for i in range(9):
        out.append("<rect x='%d' y='%d' width='22' height='10' fill='%s'/>" % (20 + i * 22, ly + 6, gs._diverge(i / 8.0)))
    out.append(gs._text(20, ly + 29, "0.25x", 9, fill="#555"))
    out.append(gs._text(20 + 4 * 22 + 11, ly + 29, "1x", 9, "middle", fill="#555"))
    out.append(gs._text(20 + 9 * 22, ly + 29, "4x+", 9, "end", fill="#555"))
    out.append("<rect x='236' y='%d' width='14' height='10' fill='url(#gs-hatch)' stroke='#777'/>" % (ly + 6))
    out.append(gs._text(254, ly + 15, "copy number not measured", 10, fill="#555"))
    out.append(gs.marker("triangle", 242, ly + 33, 9, "#b2182b", title="rRNA gene"))
    out.append(gs._text(250, ly + 37, "rRNA", 10, fill="#555"))
    out.append(gs.marker("diamond", 292, ly + 33, 9, "#000000", title="single-copy marker"))
    out.append(gs._text(300, ly + 37, "marker", 10, fill="#555"))
    out.append(gs.marker("square", 346, ly + 33, 9, "#7f7f7f", title="insertion sequence"))
    out.append(gs._text(354, ly + 37, "IS", 10, fill="#555"))
    for k, line in enumerate(("Arcs run longest first: an order by length, not a genome map", "(the checks have no coordinates).",
                              "Purple inner band: share of reads that map to more than one place.", "Dashed arc: repeat-masked in the depth check.")):
        out.append(gs._text(20, ly + 62 + 13 * k, line, 10, fill="#555"))
    out.append("</svg>")
    rows = [dict(r) for r, _, _ in items]
    return gs.Chart("".join(out), len(items), omitted, rows, truncated=len(rest))


def strip_chart(contigs, median_cn=None, cn_mad=None, title=""):
    """Copy number of every contig of a bin (log2 axis): dot area = length, the 1x line, the median and the +-MAD band. A contig without a copy number is left out and counted."""
    items = contig_rows(contigs)
    if not items:
        return gs.empty_chart("this bin has no contig with a length")
    have = [(r, l, cn) for r, l, cn in items if cn is not None and cn > 0]
    omitted = len(items) - len(have)
    if not have:
        return gs.Chart("", 0, omitted, [dict(r) for r, _, _ in items], "no contig of this bin has a copy number (no read mapping and no assembler depth)")
    lg = [math.log2(cn) for _, _, cn in have]
    med, mad = num(median_cn), num(cn_mad)
    lo = min(lg + [-1.0] + ([math.log2(med)] if med and med > 0 else [])) - 0.4
    hi = max(lg + [1.0] + ([math.log2(med)] if med and med > 0 else [])) + 0.4
    width, height, left, right, top, bottom = 560, 270, 64, 20, 28, 46
    px, py = width - left - right, height - top - bottom
    shown = have[:gs.MAX_POINTS]
    ys = lambda v: top + py - (v - lo) / (hi - lo) * py
    xs = lambda i: left + (i + 0.5) / max(1, len(shown)) * px
    out = [gs._open(width, height, title or "Copy number of the contigs of a bin", "Copy number of each contig against the chromosome estimate, log2 axis, dot area = length.")]
    for t in range(int(math.floor(lo)), int(math.ceil(hi)) + 1):
        if lo <= t <= hi:
            out.append(gs._line(left, ys(t), left + px, ys(t), "#e3e8e4"))
            out.append(gs._text(left - 6, ys(t) + 4, ("%gx" % (2 ** t)), 10, "end", fill="#555"))
    if med and med > 0 and mad is not None:
        a, b = max(med - mad, med * 0.05), med + mad
        out.append("<rect x='%.1f' y='%.1f' width='%d' height='%.1f' fill='#0072B2' fill-opacity='0.10'><title>%s</title></rect>" % (
            left, ys(math.log2(b)), px, max(1.0, ys(math.log2(a)) - ys(math.log2(b))), esc("median %.2fx, MAD %.2f" % (med, mad))))
    if med and med > 0:
        out.append(gs._line(left, ys(math.log2(med)), left + px, ys(math.log2(med)), "#0072B2", 1.4, "5 3"))
        out.append(gs._text(left + px, ys(math.log2(med)) - 4, "median %.2fx" % med, 10, "end", fill="#0072B2"))
    out.append(gs._line(left, ys(0), left + px, ys(0), "#222", 1.6))
    out.append(gs._text(left + 4, ys(0) - 4, "1x chromosome estimate", 10, fill="#222"))
    biggest = max(l for _, l, _ in shown)
    for i, (r, length, cn) in enumerate(shown):
        name = str(r.get("contig", ""))
        radius = 3.5 + 8.5 * math.sqrt(length / biggest)
        masked = _is_yes(r.get("repeat_masked"))
        tip = "%s | %s bp | copy number %.2fx%s" % (name, "{:,}".format(int(length)), cn, " | repeat-masked in the depth check" if masked else "")
        out.append("<g class='gs-mark' data-key='%s'><title>%s</title><circle cx='%.1f' cy='%.1f' r='%.1f' fill='%s' stroke='#222' stroke-width='1.2'%s/></g>" % (
            esc(name), esc(tip), xs(i), ys(math.log2(cn)), radius, copy_colour(cn) or "#ddd", " stroke-dasharray='3 2' fill-opacity='0.55'" if masked else ""))
    out.append(gs._text(left + px / 2.0, height - 10, "contigs, longest first (dot area = length; dashed = repeat-masked)", 10, "middle", fill="#555"))
    out.append("</svg>")
    return gs.Chart("".join(out), len(shown), omitted, [dict(r) for r, _, _ in items], truncated=max(0, len(have) - len(shown)))


def upset_chart(bins, sets, title="", top=14):
    """Which flags occur together. `bins` = list of sets of flag names (one set per bin that is measured and has at least one flag); `sets` = the flag names, in drawing order."""
    combos = Counter(frozenset(b) for b in bins if b)
    if not combos:
        return gs.empty_chart("no measured bin carries a flag")
    ranked = sorted(combos.items(), key=lambda kv: (-kv[1], sorted(kv[0])))
    cut = max(0, len(ranked) - top)
    ranked = ranked[:top]
    sets = [s for s in sets if any(s in c for c, _ in ranked)] or list(sets)
    cw, left, bar_top, bar_h, rowh = 44, 150, 30, 150, 22
    width = left + cw * len(ranked) + 24
    height = bar_top + bar_h + 16 + rowh * len(sets) + 24
    biggest = max(n for _, n in ranked)
    out = [gs._open(width, height, title or "Flags that occur together", "Bars: number of bins with exactly this combination of flags. Dots below: which flags the combination holds.")]
    for t in gs._axis_ticks(0, biggest, 4):
        y = bar_top + bar_h - t / float(biggest) * bar_h
        out.append(gs._line(left - 4, y, width - 16, y, "#e3e8e4"))
        out.append(gs._text(left - 8, y + 4, gs._fmt_tick(t), 10, "end", fill="#555"))
    for j, (combo, n) in enumerate(ranked):
        x = left + j * cw + cw / 2.0
        h = n / float(biggest) * bar_h
        names = " + ".join(s for s in sets if s in combo)
        out.append("<g class='gs-mark' data-flagset='1' data-key='%s'><title>%s</title><rect x='%.1f' y='%.1f' width='%d' height='%.1f' fill='%s' stroke='#222'/></g>" % (
            esc(names), esc("%s: %d bin(s) (click to filter the table to this combination)" % (names, n)), x - 13, bar_top + bar_h - h, 26, h, "#D55E00" if len(combo) > 1 else "#0072B2"))
        out.append(gs._text(x, bar_top + bar_h - h - 4, str(n), 10, "middle"))
        in_rows = [i for i, s in enumerate(sets) if s in combo]
        for i, s in enumerate(sets):
            y = bar_top + bar_h + 16 + i * rowh + rowh / 2.0
            out.append("<circle cx='%.1f' cy='%.1f' r='5' fill='%s'/>" % (x, y, "#222" if s in combo else "#e3e8e4"))
        if len(in_rows) > 1:
            y0 = bar_top + bar_h + 16 + in_rows[0] * rowh + rowh / 2.0
            y1 = bar_top + bar_h + 16 + in_rows[-1] * rowh + rowh / 2.0
            out.append(gs._line(x, y0, x, y1, "#222", 2))
    for i, s in enumerate(sets):
        out.append(gs._text(left - 12, bar_top + bar_h + 16 + i * rowh + rowh / 2.0 + 4, s, 11, "end"))
    out.append("</svg>")
    rows = [{"flags": " + ".join(s for s in sets if s in c), "bins": n} for c, n in ranked]
    return gs.Chart("".join(out).replace("width='100%'", "width='%d'" % width, 1), len(ranked), 0, rows, truncated=cut)


def slope_chart(pairs, title="", before_label="all bins", after_label="flagged bins left out"):
    """A value before and after, one line per measure. pairs = [{label, before, after, tip}]; a pair with a blank end is left out and counted. Values are shares (0..1)."""
    good, omitted = [], 0
    for p in pairs:
        b, a = num(p.get("before")), num(p.get("after"))
        if b is None or a is None:
            omitted += 1
            continue
        good.append((p, b, a))
    if not good:
        return gs.Chart("", 0, omitted, [], "no pair has both a before and an after value")
    good = good[:gs.MAX_ROWS]
    left, right, top, rowh, width = 190, 190, 46, 26, 700
    height = top + rowh * len(good) + 30
    xb, xa = left, width - right
    out = [gs._open(width, height, title or "Before and after", "Each line joins a measure computed on all bins to the same measure with the flagged bins left out.")]
    out.append(gs._text(xb, 24, before_label, 11, "middle", "bold"))
    out.append(gs._text(xa, 24, after_label, 11, "middle", "bold"))
    for i, (p, b, a) in enumerate(good):
        y = top + i * rowh + 10
        up = a >= b
        colour = "#1b7837" if up else "#b2182b"
        tip = p.get("tip") or "%s: %.3f -> %.3f" % (p.get("label"), b, a)
        out.append("<g class='gs-mark' data-tool='%s' data-key='%s'><title>%s</title>%s%s%s</g>" % (
            esc(p.get("tool", "")), esc(p.get("label")), esc(tip), gs._line(xb, y, xa, y, colour, 2.2), gs.marker("circle", xb, y, 9, "#fff", "#222"),
            gs.marker("diamond" if up else "triangle", xa, y, 10, colour, "#222")))
        out.append(gs._text(xb - 12, y + 4, "%s  %.2f" % (gs.short(p.get("label"), 26), b), 11, "end"))
        out.append(gs._text(xa + 14, y + 4, "%.2f" % a, 11))
    out.append("</svg>")
    return gs.Chart("".join(out), len(good), omitted, [dict(p) for p, _, _ in good])


def sweep_chart(rows, current=None, suggested=None, title="", xlabel=""):
    """One threshold swept over the values the cohort produced: sensitivity, specificity and Youden's J against the candidate, a solid line at the current value and a dashed one at the
    value a proposal suggests (a proposal only: the rules table is never changed). A candidate with a blank is a gap in the line, never zero."""
    pts = []
    for r in rows:
        x = num(r.get("candidate"))
        if x is not None:
            pts.append((x, num(r.get("sensitivity")), num(r.get("specificity")), num(r.get("youden_j"))))
    pts.sort(key=lambda t: t[0])
    omitted = sum(1 for _, a, b, c in pts if a is None and b is None and c is None)
    if not pts or omitted == len(pts):
        return gs.Chart("", 0, omitted, [], "no candidate value has a sensitivity or a specificity (too few isolates with a reference)")
    width, height, left, right, top, bottom = 620, 300, 56, 20, 30, 50
    px, py = width - left - right, height - top - bottom
    x0, x1 = pts[0][0], pts[-1][0]
    xs = lambda v: left + ((v - x0) / (x1 - x0) * px if x1 > x0 else px / 2.0)
    ys = lambda v: top + py - v * py                      # sensitivity and specificity are shares; J is in -1..1 and drawn on the same 0..1 axis only where it is above 0
    out = [gs._open(width, height, title or "Threshold sweep", "Sensitivity, specificity and Youden's J of one threshold at each candidate value.")]
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        out.append(gs._line(left, ys(t), left + px, ys(t), "#e3e8e4"))
        out.append(gs._text(left - 6, ys(t) + 4, "%g" % t, 10, "end", fill="#555"))
    for t in gs._axis_ticks(x0, x1, 5):
        out.append(gs._text(xs(t), top + py + 16, gs._fmt_tick(t), 10, "middle", fill="#555"))
    out.append(gs._text(left + px / 2.0, height - 8, xlabel or "candidate value", 10, "middle", fill="#555"))
    for k, (name, colour, dash) in enumerate((("sensitivity", "#0072B2", ""), ("specificity", "#D55E00", "6 3"), ("Youden J", "#009E73", "2 3"))):
        run = []
        for p in pts:
            v = p[k + 1]
            if v is None or (k == 2 and v < 0):
                if len(run) > 1:
                    out.append("<polyline fill='none' stroke='%s' stroke-width='2' %s points='%s'/>" % (colour, ("stroke-dasharray='%s'" % dash) if dash else "", " ".join("%.1f,%.1f" % q for q in run)))
                run = []
                continue
            run.append((xs(p[0]), ys(v)))
            out.append("<g class='gs-mark'><title>%s</title><circle cx='%.1f' cy='%.1f' r='3' fill='%s'/></g>" % (esc("%s at %s: %.3f" % (name, gs._fmt_tick(p[0]), v)), xs(p[0]), ys(v), colour))
        if len(run) > 1:
            out.append("<polyline fill='none' stroke='%s' stroke-width='2' %s points='%s'/>" % (colour, ("stroke-dasharray='%s'" % dash) if dash else "", " ".join("%.1f,%.1f" % q for q in run)))
        out.append(gs._line(left + 8 + k * 110, 16, left + 30 + k * 110, 16, colour, 2, dash))
        out.append(gs._text(left + 34 + k * 110, 20, name, 10))
    cur, sug = num(current), num(suggested)
    if cur is not None and x0 <= cur <= x1:
        out.append(gs._line(xs(cur), top, xs(cur), top + py, "#222", 1.6))
        out.append(gs._text(xs(cur) + 4, top + 12, "current", 10))
    if sug is not None and x0 <= sug <= x1 and sug != cur:
        out.append(gs._line(xs(sug), top, xs(sug), top + py, "#7b3294", 1.6, "4 3"))
        out.append(gs._text(xs(sug) + 4, top + 26, "proposal", 10, fill="#7b3294"))
    out.append("</svg>")
    return gs.Chart("".join(out), len(pts) - omitted, omitted, [dict(r) for r in rows])


def replicon_type(label):
    """'IncFIB(AP001918)' -> 'IncFIB': the type a replicon name belongs to (the same reduction the scorecard uses)."""
    return str(label).split("(")[0].split("_")[0].strip()


def replicon_pair_state(a, b, compat):
    """How the table of known pairs sees two replicons of one bin: co_resident_ok, multi_allele_ok, incompatible (same type, different alleles, not listed) or unverified (different types, not listed; never guessed)."""
    ta, tb = replicon_type(a), replicon_type(b)
    if ta == tb:
        return "multi_allele_ok" if ("multi_allele_ok", ta, ta) in compat else "incompatible"
    return "co_resident_ok" if ("co_resident_ok", ta, tb) in compat or ("co_resident_ok", tb, ta) in compat else "unverified"


def replicon_network(names, compat, title=""):
    """The replicons of one bin as nodes on a circle, one edge per pair: green = a listed co-resident pair, blue dashed = same type listed as multi-allele, red = two alleles of one type that are
    not listed, grey dashed = a pair the table does not list ('unverified', never drawn as compatible). Fewer than two replicons: nothing to draw."""
    names = [n for n in dict.fromkeys(str(x).strip() for x in names) if n]
    if len(names) < 2:
        return gs.empty_chart("this bin has fewer than two replicons")
    names = names[:10]
    width, height, cx, cy, radius = 360, 300, 180, 150, 100
    pos = {}
    for i, n in enumerate(names):
        a = -math.pi / 2 + 2 * math.pi * i / len(names)
        pos[n] = (cx + radius * math.cos(a), cy + radius * math.sin(a))
    style = {"co_resident_ok": ("#1a7f4b", "", "listed as found together"), "multi_allele_ok": ("#0072B2", "4 3", "same type, several alleles listed as normal"),
             "incompatible": ("#b3261e", "", "two alleles of one type, not listed: a chimera candidate"), "unverified": ("#8a8f8c", "5 4", "not in the table of known pairs: unverified")}
    out = [gs._open(width, height, title or "Replicons of a bin", "The replicons of a bin and whether each pair is a known co-resident pair.")]
    rows = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            state = replicon_pair_state(a, b, compat)
            colour, dash, why = style[state]
            (x1, y1), (x2, y2) = pos[a], pos[b]
            out.append("<g class='gs-mark' data-replicon='%s %s'><title>%s</title>%s</g>" % (esc(a), esc(b), esc("%s + %s: %s" % (a, b, why)), gs._line(x1, y1, x2, y2, colour, 2.2, dash)))
            rows.append({"replicon_a": a, "replicon_b": b, "pair": state})
    for n, (x, y) in pos.items():
        out.append("<g class='gs-mark' data-replicon='%s'><circle cx='%.1f' cy='%.1f' r='6' fill='#fff' stroke='#222' stroke-width='1.6'/>%s</g>" % (
            esc(n), x, y, gs._text(x + (9 if x >= cx else -9), y + 4, gs.short(n, 16), 10, "start" if x >= cx else "end")))
    out.append(gs._text(10, height - 6, "green listed pair \u00b7 blue dashed multi-allele \u00b7 red not listed (chimera candidate) \u00b7 grey dashed unverified", 9, fill="#555"))
    out.append("</svg>")
    return gs.Chart("".join(out), len(names), 0, rows)


FEATURE_LANES = (("replicon", "Replicon", "#0072B2", ("replicon",)), ("mobility", "Mobility", "#009E73", ("mob", "mpf", "orit", "mobility", "relaxase")),
                 ("amr", "Resistance", "#D55E00", ("amr",)), ("is", "Insertion sequence", "#E69F00", ("insertion_sequence", "transposase")), ("rrna", "Chromosomal rRNA", "#b2182b", ("rRNA", "rrna")))


def lane_of(feature_type):
    for key, label, colour, types in FEATURE_LANES:
        if feature_type in types:
            return key
    return "other"


def feature_map(features, contigs, closed, title=""):
    """Where the annotated features lie on one bin. `contigs` = the bin's contig rows (contig, length_bp), laid end to end longest first; `features` = its bin_features rows.
    A circle only when the assembly graph closes the bin (closed == 'yes'); otherwise the contigs sit on a line and nothing implies they are adjacent. A feature without a start and an end
    is left out and counted, never placed at zero. Each kind of feature has its own lane."""
    order = sorted(((str(c.get("contig", "")), int(num(c.get("length_bp")) or 0)) for c in contigs), key=lambda t: (-t[1], t[0]))
    total = sum(l for _, l in order)
    if not order or total <= 0:
        return gs.empty_chart("this bin has no contig with a length")
    offset, at = {}, 0
    for name, length in order:
        offset[name] = at
        at += length
    placed, omitted = [], 0
    for f in features:
        s0, e0, name = num(f.get("start")), num(f.get("end")), str(f.get("contig", ""))
        if s0 is None or e0 is None or name not in offset:
            omitted += 1
            continue
        placed.append((offset[name] + min(s0, e0), offset[name] + max(s0, e0), f))
    if not placed:
        return gs.Chart("", 0, omitted, [], "no annotated feature with a position was written for this bin (the annotation did not run, or found none)" if not features else "no feature has a position")
    lanes = [key for key, _, _, _ in FEATURE_LANES if any(lane_of(f.get("feature_type")) == key for _, _, f in placed)]
    if any(lane_of(f.get("feature_type")) == "other" for _, _, f in placed):
        lanes.append("other")
    meta = {key: (label, colour) for key, label, colour, _ in FEATURE_LANES}
    meta["other"] = ("Other", "#8a8f8c")
    circle = str(closed).strip().lower() == "yes"
    out = []
    rows = [{"contig": f.get("contig"), "feature_type": f.get("feature_type"), "label": f.get("label"), "source": f.get("source"), "position_in_bin": "%d-%d" % (a, b), "lane": meta[lane_of(f.get("feature_type"))][0]}
            for a, b, f in placed]
    if circle:
        width, height, cx, cy, r0 = 420, 420, 210, 210, 150
        out.append(gs._open(width, height, title or "Features of a closed bin", "The annotated features of a bin whose assembly graph closes it, as arcs on a circle."))
        out.append("<circle cx='%d' cy='%d' r='%d' fill='none' stroke='#cfd8d2' stroke-width='1'/>" % (cx, cy, r0))
        frac = lambda pos: 2.0 * math.pi * pos / total       # clockwise from the top, as _arc and _xy expect
        for name, length in order:
            x1, y1 = _xy(cx, cy, r0 - 6, frac(offset[name]))
            x2, y2 = _xy(cx, cy, r0 + 6 + 14 * len(lanes), frac(offset[name]))
            out.append(gs._line(x1, y1, x2, y2, "#555", 0.8, "2 2"))
        for i, key in enumerate(lanes):
            ro, ri = r0 + 6 + 14 * (i + 1), r0 + 6 + 14 * i + 2
            for a0, b0, f in placed:
                if lane_of(f.get("feature_type")) != key:
                    continue
                b1 = max(b0, a0 + total * 0.004)
                tip = "%s | %s | %s | %d-%d" % (f.get("label"), meta[key][0], f.get("source"), a0, b0)
                out.append("<g class='gs-mark' data-key='%s'><title>%s</title><path d='%s' fill='%s'/></g>" % (esc(f.get("contig", "")), esc(tip), _arc(cx, cy, ro, ri, frac(a0), frac(b1)), meta[key][1]))
        out.append(gs._text(cx, cy - 4, "%s bp" % "{:,}".format(total), 13, "middle", "bold"))
        out.append(gs._text(cx, cy + 14, "closed by the assembly graph", 10, "middle", fill="#555"))
    else:
        left, right, lane_h = 150, 20, 18
        width, height = 760, 50 + lane_h * len(lanes) + 40
        px = width - left - right
        xs = lambda pos: left + pos / float(total) * px
        out.append(gs._open(width, height, title or "Features of a bin", "The annotated features of a bin, with its contigs laid end to end, longest first."))
        base = 30 + lane_h * len(lanes)
        for i, key in enumerate(lanes):
            y = 24 + i * lane_h
            out.append(gs._line(left, y + lane_h / 2.0, left + px, y + lane_h / 2.0, "#eef1ef"))
            out.append(gs._text(left - 6, y + lane_h / 2.0 + 4, meta[key][0], 10, "end", fill="#333"))
            for a0, b0, f in placed:
                if lane_of(f.get("feature_type")) != key:
                    continue
                out.append("<g class='gs-mark' data-key='%s'><title>%s</title><rect x='%.1f' y='%.1f' width='%.1f' height='%d' fill='%s'/></g>" % (
                    esc(f.get("contig", "")), esc("%s | %s | %s | %d-%d" % (f.get("label"), meta[key][0], f.get("source"), a0, b0)), xs(a0), y + 2, max(2.0, xs(b0) - xs(a0)), lane_h - 5, meta[key][1]))
        for j, (name, length) in enumerate(order):
            x0, x1 = xs(offset[name]), xs(offset[name] + length)
            out.append("<g class='gs-mark' data-key='%s'><title>%s</title><rect x='%.1f' y='%d' width='%.1f' height='10' fill='%s' stroke='#fff'/></g>" % (
                esc(name), esc("%s, %s bp" % (name, "{:,}".format(length))), x0, base, max(1.0, x1 - x0), "#9aa59d" if j % 2 else "#6b7770"))
        out.append(gs._text(left + px / 2.0, base + 28, "contigs laid end to end, longest first; a boundary is not a join (%s bp)" % "{:,}".format(total), 10, "middle", fill="#555"))
    out.append("</svg>")
    return gs.Chart("".join(out), len(placed), omitted, rows)

