#!/usr/bin/env python3
"""
report_fig_decision.py -- FIGURES 'Choosing a tool' (section fig-decision): six drawings that answer the questions a reader brings to a finished run.

  1  Is A really better than B?       paired differences with their intervals, one panel per task (benchmark.paired_comparisons.tsv)
  2  What do I give up for accuracy?  endpoint against runtime, marker size = failure rate, tools nobody beats on all three outlined (benchmark.decision.tsv)
  2b Which tool is consistently near the best?  share of shared isolates within a margin of the best tool, one stepped line per tool (benchmark.performance_profile.tsv; report_fig_profile.py)
  3  Where does each tool fail?       recovered share of truth plasmids by plasmid size and species, one panel per tool (<sample>/<tool>.per_plasmid.tsv + samples.tsv)
  4  Does it split, merge or miss?    the outcome of every truth plasmid, per tool, as shares of one bar (benchmark.leaderboard.tsv total_outcome_* columns)
  5  How trustworthy is the truth?    the cohort's reference groups and which evidence about each reference is recorded (benchmark.truth_provenance.tsv)

Each drawing is a VIEW of tables the pipeline already writes; nothing is recomputed except the display transform, and a drawing says what it is missing
instead of staying silent. Every drawing carries its numbers in a table under it. A cell or point with too few units is hatched or labelled with its n, a missing
value is never drawn as zero, and nothing here ranks anything: ranks and tests come from the leaderboard and evidence_status.py.

Standard library only.
"""
import glob
import math
import os
import random
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import report_common as rc  # noqa: E402
import report_fig_profile as prof  # noqa: E402
import report_svg as sv  # noqa: E402
from plasbench_common import FINE_SIZE_BAND_EDGES, SIZE_BAND_LAST, size_band as shared_size_band, species_name  # noqa: E402

SECTION_ID = "fig-decision"
TITLE = "Choosing a tool: differences, trade-offs, failures and evidence"
LEAD = ("Six drawings of what a reader needs before choosing a tool: whether one tool is really better than another, what accuracy costs in failures and time, which tool is consistently near the best, "
        "where each tool fails (by plasmid size and species), whether it splits, merges or misses plasmids, and how far the references can be trusted. "
        "Each is drawn from tables of this run and repeated as numbers below it. A hatched cell has fewer than five plasmids and is not a result; "
        "a value that was not measured is left out, never drawn as zero.")
WIDTH = 640
GOOD, BAD, NEUTRAL, GRID = "#0072B2", "#D55E00", "#8a8f98", "#d9ded9"
MIN_CELL = 5
# Four classes, so that "small" (under 20 kb, the class short-read tools and long-read references both lose) is the first two and the registered 10 kb and 50 kb cuts are kept.
_LOWS = (0,) + tuple(upper for upper, _ in FINE_SIZE_BAND_EDGES)
SIZE_BANDS = tuple((name, low, high) for (_, name), low, high in zip(FINE_SIZE_BAND_EDGES + ((float("inf"), SIZE_BAND_LAST),), _LOWS, _LOWS[1:] + (float("inf"),)))
OUTCOMES = (("perfect", "perfect", "#009E73"), ("fragmented", "fragmented", "#E69F00"), ("merged", "merged", "#CC79A7"),
            ("fragmented_and_merged", "fragmented and merged", "#9A8700"), ("partial", "partial", "#56B4E9"), ("missed", "missed", "#D55E00"))
EVIDENCE_FIELDS = ("assembly_technology", "circularity_evidence", "read_support", "replicon_evidence", "structural_integrity", "independent_validation")


def num(value):
    return rc.number(value)


def species_of(organism):
    return species_name(organism)


def shade(share):
    """White to the report's blue for a share in 0..1."""
    share = min(1.0, max(0.0, share))
    start, end = (255, 255, 255), (0, 114, 178)
    return "#%02x%02x%02x" % tuple(round(a + (b - a) * share) for a, b in zip(start, end))


def ink(share):
    return "#ffffff" if share > 0.55 else "#17231d"


def table(headers, rows):
    return str(rc.panel(headers, rows, empty="No numbers.", sortable=True))


def figure(svg, title, caption, numbers):
    return (f"<figure class='rpt-figure'><figcaption><strong>{rc.esc(title)}</strong> {rc.esc(caption)}</figcaption>{svg}"
            f"<details class='rpt-collapsible'><summary>The numbers</summary>{numbers}</details></figure>")


# 1 -- paired differences ------------------------------------------------------------------------------------------------------------------

def forest(rows, task, limit=24):
    """SVG forest of paired differences for one task, or '' without an interval. rows: paired_comparisons rows of that task."""
    usable = []
    for r in rows:
        diff, low, high = num(r.get("mean_f1_difference")), num(r.get("difference_ci_low")), num(r.get("difference_ci_high"))
        if diff is None or low is None or high is None:
            continue
        p = num(r.get("permutation_p_value_holm"))
        usable.append((abs(diff), f"{r.get('tool_a')} - {r.get('tool_b')}", diff, low, high, p, r.get("paired_clusters")))
    if not usable:
        return ""
    usable = sorted(usable, key=lambda item: -item[0])[:limit]
    usable.sort(key=lambda item: item[2])
    span = max(max(abs(u[3]), abs(u[4]), abs(u[2])) for u in usable) or 1.0
    span *= 1.1
    left, right, top, row_h = 190, 30, 24, 22
    height = top + row_h * len(usable) + 36
    plot = WIDTH - left - right

    def x(value):
        return left + (value + span) / (2 * span) * plot

    out = [sv.svg_open(WIDTH, height, f"Paired differences, {task}", "Each row is a pair of tools: the mean difference with its interval; the line at zero means no difference.")]
    out.append(sv.line(x(0), top - 8, x(0), top + row_h * len(usable), "#17231d", 1.2))
    for k, (_, label, diff, low, high, p, clusters) in enumerate(usable):
        y = top + row_h * k + row_h / 2
        separated = low > 0 or high < 0
        colour = GOOD if separated else NEUTRAL
        out.append(sv.text(left - 8, y + 4, label, 11, "end"))
        out.append(sv.line(x(low), y, x(high), y, colour, 2.2))
        out.append(f"<circle cx='{sv.num(x(diff))}' cy='{sv.num(y)}' r='4.2' fill='{colour}'><title>{rc.esc(label)}: {diff:+.3f} ({low:+.3f} to {high:+.3f}), "
                   f"{rc.esc(clusters or '?')} cluster(s)</title></circle>")
    axis_y = top + row_h * len(usable) + 6
    out.append(sv.line(left, axis_y, left + plot, axis_y, GRID, 1))
    for tick in (-span, -span / 2, 0, span / 2, span):
        out.append(sv.text(x(tick), axis_y + 14, f"{tick:+.2f}", 10, "middle", fill="#536158"))
    out.append(sv.text(left + plot / 2, axis_y + 28, "difference in the endpoint (first tool minus second); blue: the interval excludes zero", 10, "middle", fill="#536158"))
    out.append(sv.svg_close())
    return "".join(out)


def forest_numbers(rows):
    return table(["Pair", "Difference", "Interval", "Holm p", "Clusters"],
                 [[f"{r.get('tool_a')} - {r.get('tool_b')}", r.get("mean_f1_difference"), f"{r.get('difference_ci_low') or '—'} to {r.get('difference_ci_high') or '—'}",
                   r.get("permutation_p_value_holm") or "—", r.get("paired_clusters")] for r in rows])


# 2 -- trade-offs --------------------------------------------------------------------------------------------------------------------------

def pareto_plot(rows, task):
    """SVG of endpoint against median runtime (log scale), marker size = failure rate. Tools without both values are not drawn."""
    points = []
    for r in rows:
        score, runtime, failure = num(r.get("score")), num(r.get("median_runtime_s")), num(r.get("failure_rate"))
        if score is None or runtime is None or runtime <= 0:
            continue
        points.append({"tool": r["tool"], "score": score, "runtime": runtime, "failure": failure or 0.0, "baseline": r.get("is_baseline") == "yes", "front": r.get("pareto") == "yes"})
    if len(points) < 2:
        return ""
    low, high = math.log10(min(p["runtime"] for p in points)), math.log10(max(p["runtime"] for p in points))
    if high - low < 1e-9:
        low, high = low - 0.5, high + 0.5
    left, right, top, bottom = 60, 30, 20, 50
    height = 360
    plot_w, plot_h = WIDTH - left - right, height - top - bottom
    y_low = min(0.0, min(p["score"] for p in points))
    y_high = max(1.0, max(p["score"] for p in points))

    def x(runtime):
        return left + (math.log10(runtime) - low) / (high - low) * plot_w

    def y(score):
        return top + (1 - (score - y_low) / (y_high - y_low)) * plot_h

    out = [sv.svg_open(WIDTH, height, f"Endpoint against runtime, {task}", "Each point is a tool; higher is better, further left is faster; larger markers failed more often.")]
    for tick in (0, 0.25, 0.5, 0.75, 1):
        if y_low <= tick <= y_high:
            out.append(sv.line(left, y(tick), left + plot_w, y(tick), GRID, 1))
            out.append(sv.text(left - 6, y(tick) + 4, f"{tick:g}", 10, "end", fill="#536158"))
    for exponent in range(math.floor(low), math.ceil(high) + 1):
        if low - 1e-9 <= exponent <= high + 1e-9:
            out.append(sv.line(x(10 ** exponent), top, x(10 ** exponent), top + plot_h, GRID, 1))
            out.append(sv.text(x(10 ** exponent), top + plot_h + 16, f"{10 ** exponent:g} s", 10, "middle", fill="#536158"))
    front = sorted((p for p in points if p["front"]), key=lambda p: p["runtime"])
    if len(front) > 1:
        out.append(sv.path("M" + " L".join(f"{sv.num(x(p['runtime']))} {sv.num(y(p['score']))}" for p in front), stroke=GOOD, width=1.2, extra="stroke-dasharray='4 3'"))
    for p in points:
        radius = 5 + 16 * min(1.0, p["failure"])
        fill = "none" if p["baseline"] else GOOD if p["front"] else NEUTRAL
        stroke = "#17231d" if p["front"] else NEUTRAL
        out.append(f"<circle cx='{sv.num(x(p['runtime']))}' cy='{sv.num(y(p['score']))}' r='{sv.num(radius)}' fill='{fill}' fill-opacity='.75' stroke='{stroke}' "
                   f"stroke-width='{2.2 if p['front'] else 1.2}'><title>{rc.esc(p['tool'])}: endpoint {p['score']:.3f}, median {p['runtime']:g} s, "
                   f"failure rate {p['failure']:.1%}{' (baseline)' if p['baseline'] else ''}</title></circle>")
        out.append(sv.text(x(p["runtime"]) + radius + 3, y(p["score"]) + 4, p["tool"], 10))
    out.append(sv.text(left + plot_w / 2, height - 8, "median runtime per isolate (log scale)", 10, "middle", fill="#536158"))
    out.append(sv.text(14, top + plot_h / 2, "endpoint", 10, "middle", fill="#536158", extra=f"transform='rotate(-90 14 {sv.num(top + plot_h / 2)})'"))
    out.append(sv.svg_close())
    return "".join(out)


def pareto_numbers(rows):
    return table(["Tool", "Endpoint", "Median runtime (s)", "Failure rate", "Not beaten on all three"],
                 [[r["tool"] + (" (baseline)" if r.get("is_baseline") == "yes" else ""), r.get("score") or "—", r.get("median_runtime_s") or "—", r.get("failure_rate") or "—",
                   r.get("pareto") or "—"] for r in rows])


# 3 -- where each tool fails ---------------------------------------------------------------------------------------------------------------

def size_band(length):
    return shared_size_band(length, FINE_SIZE_BAND_EDGES)


MIN_ISOLATES_FOR_INTERVAL = 5     # the same floor as a bootstrap interval of the leaderboard (resampling.MIN_CLUSTERS_CI)
BOOTSTRAP_DRAWS = 1000
BOOTSTRAP_SEED = 20261202


def isolate_interval(per_isolate, draws=BOOTSTRAP_DRAWS, seed=BOOTSTRAP_SEED):
    """95 percent interval (low, high) of a recovered share, by resampling WHOLE ISOLATES: the plasmids of one isolate are not independent of each other, so the isolate is the unit.

    per_isolate: {sample: (recovered, total)}. None with fewer than MIN_ISOLATES_FOR_INTERVAL isolates: an interval from fewer would only look precise. Seeded, so the same data
    give the same interval.
    """
    items = [v for v in per_isolate.values() if v[1] > 0]
    if len(items) < MIN_ISOLATES_FOR_INTERVAL:
        return None
    rng = random.Random(seed)
    shares = []
    for _ in range(draws):
        pick = [items[rng.randrange(len(items))] for _ in items]
        total = sum(t for _, t in pick)
        shares.append(sum(r for r, _ in pick) / total)
    shares.sort()
    return shares[int(0.025 * (draws - 1))], shares[int(round(0.975 * (draws - 1)))]


def failure_members(per_plasmid_rows, species_by_sample):
    """{tool: {(species, band): {sample: (recovered, total)}}}: the same cells as failure_cells, kept by isolate so an interval can resample isolates."""
    members = defaultdict(lambda: defaultdict(dict))
    for r in per_plasmid_rows:
        length, recovered = num(r.get("length")), num(r.get("recovered"))
        if length is None or recovered is None or not r.get("tool"):
            continue
        species = species_by_sample.get(r.get("sample"), "") or "not recorded"
        cell = members[r["tool"]][(species, size_band(length))]
        old = cell.get(r.get("sample"), (0, 0))
        cell[r.get("sample")] = (old[0] + int(recovered >= 1), old[1] + 1)
    return members


def failure_cells(per_plasmid_rows, species_by_sample, max_species=8):
    """({tool: {(species, band): (recovered, total)}}, species order) from per-plasmid rows. A plasmid counts once; a missing species is 'not recorded'."""
    cells = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    counts = defaultdict(int)
    for r in per_plasmid_rows:
        length, recovered = num(r.get("length")), num(r.get("recovered"))
        if length is None or recovered is None or not r.get("tool"):
            continue
        species = species_by_sample.get(r.get("sample"), "") or "not recorded"
        cell = cells[r["tool"]][(species, size_band(length))]
        cell[0] += int(recovered >= 1)
        cell[1] += 1
        counts[species] += 1
    order = [s for s, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))][:max_species]
    return {tool: {k: tuple(v) for k, v in by.items()} for tool, by in cells.items()}, order


def heatmap(tool_cells, order, tools):
    """Small multiples: one grid per tool, species down, size bands across, colour = recovered share, hatching = fewer than MIN_CELL plasmids."""
    tools = [t for t in tools if t in tool_cells]
    if not tools or not order:
        return ""
    cell_w, cell_h, left, top, gap = 44, 22, 110, 40, 18
    panel_w = left + cell_w * len(SIZE_BANDS)
    per_row = max(1, WIDTH // (panel_w + gap))
    rows_of_panels = math.ceil(len(tools) / per_row)
    panel_h = top + cell_h * len(order) + 12
    out = [sv.svg_open(WIDTH, rows_of_panels * panel_h + 8, "Recovery by plasmid size and species", "One grid per tool: rows are species, columns are plasmid size classes, colour is the share of plasmids recovered.")]
    out.append("<defs><pattern id='fd-hatch' width='5' height='5' patternUnits='userSpaceOnUse' patternTransform='rotate(45)'><line x1='0' y1='0' x2='0' y2='5' stroke='#8a8f98' stroke-width='1.2'/></pattern></defs>")
    for k, tool in enumerate(tools):
        ox, oy = (k % per_row) * (panel_w + gap), (k // per_row) * panel_h
        out.append(sv.text(ox + left, oy + 14, tool, 12, "start", "bold"))
        for j, (name, _, _) in enumerate(SIZE_BANDS):
            out.append(sv.text(ox + left + cell_w * j + cell_w / 2, oy + top - 6, name, 10, "middle", fill="#536158"))
        for i, species in enumerate(order):
            y = oy + top + cell_h * i
            out.append(sv.text(ox + left - 6, y + cell_h / 2 + 4, species, 10, "end"))
            for j, (band, _, _) in enumerate(SIZE_BANDS):
                got = tool_cells[tool].get((species, band))
                x = ox + left + cell_w * j
                if not got:
                    out.append(f"<rect x='{x}' y='{y}' width='{cell_w - 2}' height='{cell_h - 2}' fill='none' stroke='{GRID}' stroke-dasharray='3 2'><title>{rc.esc(tool)}, {rc.esc(species)}, {rc.esc(band)}: no plasmids</title></rect>")
                    continue
                recovered, total = got
                share = recovered / total
                out.append(f"<rect x='{x}' y='{y}' width='{cell_w - 2}' height='{cell_h - 2}' fill='{shade(share)}' stroke='#fff'>"
                           f"<title>{rc.esc(tool)}, {rc.esc(species)}, {rc.esc(band)}: {recovered} of {total} recovered</title></rect>")
                if total < MIN_CELL:
                    out.append(f"<rect x='{x}' y='{y}' width='{cell_w - 2}' height='{cell_h - 2}' fill='url(#fd-hatch)' opacity='.55'/>")
                out.append(sv.text(x + (cell_w - 2) / 2, y + cell_h / 2 + 3, f"{share:.0%} n={total}", 9, "middle", fill=ink(share)))
    out.append(sv.svg_close())
    return "".join(out)


def failure_numbers(tool_cells, order, members=None):
    """The grid as a table. With `members` (failure_members) each share carries an isolate-clustered 95 percent interval, or says why it has none."""
    rows = []
    for tool in sorted(tool_cells):
        for species in order:
            for band, _, _ in SIZE_BANDS:
                got = tool_cells[tool].get((species, band))
                if not got:
                    continue
                interval = ""
                if members is not None:
                    span = isolate_interval(members.get(tool, {}).get((species, band), {}))
                    interval = f"{span[0]:.3f} to {span[1]:.3f}" if span else f"none: fewer than {MIN_ISOLATES_FOR_INTERVAL} isolates"
                rows.append([tool, species, band, got[1], got[0], f"{got[0] / got[1]:.3f}"] + ([interval] if members is not None else []) + ["few" if got[1] < MIN_CELL else ""])
    return table(["Tool", "Species", "Size class", "Plasmids", "Recovered", "Share"] + (["95% interval (isolates resampled)"] if members is not None else []) + ["Note"], rows)


# 4 -- outcomes ----------------------------------------------------------------------------------------------------------------------------

def outcome_shares(leaderboard):
    """[(tool, {outcome: count}, total)] for leaderboard rows that carry total_outcome_* columns; baselines are kept and labelled by the caller."""
    items = []
    for r in leaderboard:
        counts = {key: num(r.get(f"total_outcome_{key}")) for key, _, _ in OUTCOMES}
        if all(v is None for v in counts.values()):
            continue
        counts = {k: int(v or 0) for k, v in counts.items()}
        total = sum(counts.values())
        if total:
            items.append((r.get("tool"), counts, total, r.get("analysis_track", ""), r.get("task", "")))
    return items


def outcome_bars(items):
    if not items:
        return ""
    left, right, top, row_h = 150, 40, 30, 24
    height = top + row_h * len(items) + 40
    plot = WIDTH - left - right
    out = [sv.svg_open(WIDTH, height, "Outcome of every truth plasmid, by tool", "Each bar is 100 percent of the truth plasmids a tool was scored on, split by what happened to them.")]
    for k, (tool, counts, total, _, _) in enumerate(items):
        y = top + row_h * k
        out.append(sv.text(left - 8, y + 15, f"{tool} (n={total})", 11, "end"))
        x = left
        for key, label, colour in OUTCOMES:
            width = counts[key] / total * plot
            if width <= 0:
                continue
            out.append(f"<rect x='{sv.num(x)}' y='{y}' width='{sv.num(width)}' height='{row_h - 6}' fill='{colour}'><title>{rc.esc(tool)}: {counts[key]} of {total} {rc.esc(label)}</title></rect>")
            x += width
    legend_x = left
    for key, label, colour in OUTCOMES:
        out.append(f"<rect x='{legend_x}' y='{height - 26}' width='10' height='10' fill='{colour}'/>")
        out.append(sv.text(legend_x + 14, height - 17, label, 10))
        legend_x += 24 + 6.2 * len(label)
    out.append(sv.svg_close())
    return "".join(out)


def outcome_numbers(items):
    return table(["Tool", "Track", "Task", "Plasmids"] + [label for _, label, _ in OUTCOMES],
                 [[tool, track, task, total] + [f"{counts[key]} ({counts[key] / total:.0%})" for key, _, _ in OUTCOMES] for tool, counts, total, track, task in items])


# 5 -- evidence ----------------------------------------------------------------------------------------------------------------------------

GROUP_COLOURS = {"tier1_independent": "#009E73", "tier2_independent": "#56B4E9", "tier2_partially_independent": "#E69F00", "tier2_unknown": "#CC79A7", "tier3": "#D55E00"}


def evidence_profile(provenance):
    """({reference_group: count}, {field: (recorded, total)}) from truth-provenance rows."""
    groups, fields = defaultdict(int), {f: [0, 0] for f in EVIDENCE_FIELDS}
    for r in provenance:
        groups[r.get("reference_group") or "not recorded"] += 1
        for field in EVIDENCE_FIELDS:
            if field in r:
                fields[field][1] += 1
                fields[field][0] += int((r.get(field) or "unknown") != "unknown")
    return dict(groups), {k: tuple(v) for k, v in fields.items() if v[1]}


def evidence_svg(groups, fields):
    if not groups:
        return ""
    total = sum(groups.values())
    left, right, top = 170, 40, 26
    height = top + 44 + 24 * len(fields) + 28
    plot = WIDTH - left - right
    out = [sv.svg_open(WIDTH, height, "Evidence about the references", "Top: how many isolates fall in each reference group. Below: how much of the evidence about each reference is recorded.")]
    out.append(sv.text(left - 8, top + 12, f"reference group (n={total})", 11, "end"))
    x = left
    for group, count in sorted(groups.items(), key=lambda item: item[0]):
        width = count / total * plot
        out.append(f"<rect x='{sv.num(x)}' y='{top}' width='{sv.num(width)}' height='20' fill='{GROUP_COLOURS.get(group, NEUTRAL)}'><title>{rc.esc(group)}: {count}</title></rect>")
        if width > 56:
            out.append(sv.text(x + width / 2, top + 14, f"{group.replace('_', ' ')} {count}", 9, "middle", fill="#17231d"))
        x += width
    for k, (field, (recorded, count)) in enumerate(fields.items()):
        y = top + 44 + 24 * k
        out.append(sv.text(left - 8, y + 12, field.replace("_", " "), 11, "end"))
        out.append(f"<rect x='{left}' y='{y}' width='{sv.num(plot)}' height='16' fill='#eef2ee' stroke='{GRID}'/>")
        out.append(f"<rect x='{left}' y='{y}' width='{sv.num(plot * recorded / count)}' height='16' fill='{GOOD}'><title>{field}: recorded for {recorded} of {count}</title></rect>")
        out.append(sv.text(left + plot + 6, y + 12, f"{recorded}/{count}", 10))
    out.append(sv.svg_close())
    return "".join(out)


def evidence_numbers(groups, fields):
    rows = [[group.replace("_", " "), count] for group, count in sorted(groups.items())]
    rows += [[f"{field.replace('_', ' ')} recorded", f"{recorded} of {count}"] for field, (recorded, count) in fields.items()]
    return table(["Item", "Isolates"], rows)


# the section -------------------------------------------------------------------------------------------------------------------------------

def read(results_dir, name):
    return rc.read_tsv(os.path.join(results_dir, name)) or []


def per_plasmid_rows(results_dir):
    rows = []
    for path in sorted(glob.glob(os.path.join(results_dir, "*", "*.per_plasmid.tsv"))):
        rows.extend(rc.read_tsv(path) or [])
    return rows


def build(results_dir):
    """The five figures as one HTML string, or None when the run has none of their tables."""
    paired = read(results_dir, "benchmark.paired_comparisons.tsv")
    decision = read(results_dir, "benchmark.decision.tsv")
    leaderboard = read(results_dir, "benchmark.leaderboard.tsv")
    provenance = read(results_dir, "benchmark.truth_provenance.tsv")
    sheet = {r.get("sample_id") or r.get("sample"): species_of(r.get("organism")) for r in read(results_dir, "samples.tsv")}
    plasmid_rows = per_plasmid_rows(results_dir)
    if not (paired or decision or leaderboard or provenance or plasmid_rows):
        return None
    parts = []
    tasks = sorted({(r.get("analysis_track", ""), r.get("task", "")) for r in paired})
    drawn = [(task, forest([r for r in paired if (r.get("analysis_track", ""), r.get("task", "")) == task], "/".join(task))) for task in tasks]
    drawn = [(task, svg) for task, svg in drawn if svg]
    if drawn:
        for (track, task), svg in drawn:
            subset = [r for r in paired if (r.get("analysis_track", ""), r.get("task", "")) == (track, task)]
            parts.append(figure(svg, f"Is one tool really better? {track} / {task}.", "Mean paired difference with its interval, over the isolates both tools share; clustered by study.", forest_numbers(subset)))
    else:
        parts.append(rc.not_run("No paired comparison with an interval: it needs two or more tools and enough independent clusters (benchmark.paired_comparisons.tsv)."))
    kinds = sorted({(r.get("analysis_track", ""), r.get("evaluation_task", "")) for r in decision})
    any_pareto = False
    for track, task in kinds:
        subset = [r for r in decision if (r.get("analysis_track", ""), r.get("evaluation_task", "")) == (track, task)]
        svg = pareto_plot(subset, f"{track}/{task}")
        if svg:
            any_pareto = True
            parts.append(figure(svg, f"What accuracy costs. {track} / {task}.", "Higher is better, left is faster, a larger marker means more failures. Outlined tools are not beaten by another tool on endpoint, failures and runtime together; "
                                "runtimes compare only within one machine.", pareto_numbers(subset)))
    if not any_pareto:
        parts.append(rc.not_run("No trade-off drawing: it needs benchmark.decision.tsv with an endpoint and a runtime for at least two tools."))
    parts.extend(prof.figures(read(results_dir, "benchmark.performance_profile.tsv"), figure, table, rc.not_run))
    cells, order = failure_cells(plasmid_rows, sheet)
    tools = sorted(cells)
    svg = heatmap(cells, order, tools)
    parts.append(figure(svg, "Where each tool fails.", "Share of truth plasmids recovered, by plasmid size and species; a hatched cell has fewer than five plasmids. The table gives each share an interval "
                        "that resamples whole isolates (the plasmids of one isolate are not independent), shown only from five isolates.", failure_numbers(cells, order, failure_members(plasmid_rows, sheet)))
                 if svg else rc.not_run("No per-plasmid results (<sample>/<tool>.per_plasmid.tsv) in this run."))
    items = outcome_shares(leaderboard)
    svg = outcome_bars(items)
    parts.append(figure(svg, "Does a tool split, merge or miss plasmids?", "Each bar is every truth plasmid the tool was scored on, split into perfect, fragmented, merged, both, partial and missed.", outcome_numbers(items))
                 if svg else rc.not_run("No plasmid outcomes: the leaderboard has no total_outcome_* columns (only tools that group contigs into bins have them)."))
    groups, fields = evidence_profile(provenance)
    svg = evidence_svg(groups, fields)
    parts.append(figure(svg, "How trustworthy is the truth?", "Reference groups of the isolates, and how much of the evidence about each reference is recorded; unrecorded evidence never counts as adverse.", evidence_numbers(groups, fields))
                 if svg else rc.not_run("No truth provenance (benchmark.truth_provenance.tsv)."))
    return "".join(parts)


def inject(page, results_dir, data_dir, scores_path):
    body = build(results_dir)
    if body is None:
        return page
    nav = [(SECTION_ID, "Choosing a tool")]
    page = rc.add_style(page)
    return rc.inject_sections(page, rc.section(SECTION_ID, TITLE, LEAD, rc.Raw(body), group="Figures"), nav)
