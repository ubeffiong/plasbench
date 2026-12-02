#!/usr/bin/env python3
"""
report_fig_profile.py -- the PERFORMANCE PROFILE drawing of the report section 'Choosing a tool' (report_fig_decision.py).

Question it answers: which tool is consistently near the best? For every margin (0, 0.01, 0.05, 0.10, 0.20) it shows the share of the isolates, shared by all tools of
the task, on which a tool scores within that margin of the best tool on that isolate (benchmark.performance_profile.tsv, written by decision_summary.py).
A curve that starts high and rises fast is a tool that is usually at or near the top; a tool that is best on a few isolates and far behind on the rest starts low
and climbs slowly. One panel per analysis track and task. It is a VIEW of that table: nothing is recomputed here, a missing value is left out (never drawn as zero),
a panel with fewer than MIN_ISOLATES shared isolates says so instead of drawing, and nothing here ranks anything.

Standard library only.
"""
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import report_common as rc  # noqa: E402
import report_svg as sv  # noqa: E402

WIDTH = 640
MIN_ISOLATES = 5
PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#9A8700", "#000000")
DASHES = ("", "6 3", "2 3")
GRID = "#d9ded9"


def number(value):
    return rc.number(value)


def groups(rows):
    """{(track, task, endpoint): {tool: [(margin, share, isolates), ...] sorted by margin}} from performance_profile rows; unreadable values are skipped."""
    out = defaultdict(lambda: defaultdict(list))
    for r in rows:
        margin, share, isolates = number(r.get("margin_below_best")), number(r.get("share_of_isolates")), number(r.get("isolates"))
        if margin is None or share is None or not r.get("tool"):
            continue
        out[(r.get("analysis_track", ""), r.get("evaluation_task", ""), r.get("endpoint", ""))][r["tool"]].append((margin, min(1.0, max(0.0, share)), isolates or 0))
    for tools in out.values():
        for points in tools.values():
            points.sort()
    return out


def isolates_of(tools):
    return int(max((p[2] for points in tools.values() for p in points), default=0))


def style(index):
    return PALETTE[index % len(PALETTE)], DASHES[(index // len(PALETTE)) % len(DASHES)]


def svg(tools, title):
    """SVG of share of isolates within a margin of the best, one stepped line per tool, or '' when there is nothing honest to draw."""
    names = sorted(tools)
    margins = sorted({m for points in tools.values() for m, _s, _n in points})
    if len(names) < 2 or len(margins) < 2:
        return ""
    left, right, top, bottom = 56, 24, 18, 46
    legend_rows = (len(names) + 3) // 4
    height = 300 + 18 * legend_rows
    plot_w, plot_h = WIDTH - left - right, 300 - top - bottom
    high = margins[-1] or 1.0

    def x(margin):
        return left + margin / high * plot_w

    def y(share):
        return top + (1 - share) * plot_h

    out = [sv.svg_open(WIDTH, height, f"Performance profile, {title}",
                       "Share of isolates on which each tool is within a margin of the best tool; a curve that starts high and rises fast is consistently near the best.")]
    for tick in (0, 0.25, 0.5, 0.75, 1):
        out.append(sv.line(left, y(tick), left + plot_w, y(tick), GRID, 1))
        out.append(sv.text(left - 6, y(tick) + 4, f"{tick:g}", 10, "end", fill="#536158"))
    for margin in margins:
        out.append(sv.line(x(margin), top, x(margin), top + plot_h, GRID, 1))
        out.append(sv.text(x(margin), top + plot_h + 16, f"{margin:g}", 10, "middle", fill="#536158"))
    for index, name in enumerate(names):
        colour, dash = style(index)
        points = tools[name]
        parts = [f"M{sv.num(x(points[0][0]))} {sv.num(y(points[0][1]))}"]
        for (_m0, s0, _n0), (m1, s1, _n1) in zip(points, points[1:]):
            parts.append(f"H{sv.num(x(m1))} V{sv.num(y(s1))}")      # a step: the share holds until the next margin
        extra = f"stroke-dasharray='{dash}'" if dash else ""
        out.append(sv.path(" ".join(parts), stroke=colour, width=2, title=name, extra=extra))
        for m, s, n in points:
            out.append(f"<circle cx='{sv.num(x(m))}' cy='{sv.num(y(s))}' r='3' fill='{colour}'><title>{rc.esc(name)}: within {m:g} of the best on {s:.0%} of {int(n)} isolates</title></circle>")
    for index, name in enumerate(names):
        colour, dash = style(index)
        lx = left + (index % 4) * (plot_w / 4)
        ly = 300 + 18 * (index // 4)
        out.append(sv.line(lx, ly - 4, lx + 22, ly - 4, colour, 2, extra=f"stroke-dasharray='{dash}'" if dash else ""))
        out.append(sv.text(lx + 27, ly, name, 10))
    out.append(sv.text(left + plot_w / 2, 300 - 8, "margin below the best tool on the isolate (endpoint units)", 10, "middle", fill="#536158"))
    out.append(sv.text(14, top + plot_h / 2, "share of isolates", 10, "middle", fill="#536158", extra=f"transform='rotate(-90 14 {sv.num(top + plot_h / 2)})'"))
    out.append(sv.svg_close())
    return "".join(out)


def numbers(tools, table):
    margins = sorted({m for points in tools.values() for m, _s, _n in points})
    rows = []
    for name in sorted(tools):
        by_margin = {m: s for m, s, _n in tools[name]}
        rows.append([name] + [f"{by_margin[m]:.0%}" if m in by_margin else "—" for m in margins])
    return table(["Tool"] + [f"within {m:g}" for m in margins], rows)


def figures(rows, figure, table, not_run):
    """The profile figures of a run as HTML strings: one per track and task, or one not-run notice. `figure` and `table` are report_fig_decision's builders."""
    found = groups(rows)
    parts = []
    for key in sorted(found):
        track, task, endpoint = key
        tools = found[key]
        shared = isolates_of(tools)
        label = f"{track} / {task}" + (f" ({endpoint})" if endpoint else "")
        if shared < MIN_ISOLATES:
            parts.append(not_run(f"Performance profile {label}: only {shared} isolate(s) are shared by all tools; at least {MIN_ISOLATES} are needed before a profile means anything."))
            continue
        drawing = svg(tools, label)
        if not drawing:
            continue
        parts.append(figure(drawing, f"Which tool is consistently near the best? {label}.",
                            f"Share of the {shared} isolates all tools were scored on where a tool is within a margin of the best tool on that isolate; higher and further left is better. "
                            "It shows consistency, not size of the gap, and it is not a ranking.", numbers(tools, table)))
    if not parts:
        parts.append(not_run("No performance profile: it needs benchmark.performance_profile.tsv with two or more tools on shared isolates (decision_summary.py)."))
    return parts
