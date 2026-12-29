#!/usr/bin/env python3
"""Report section `repeat-aware`: repeat complexity and reconstruction (panels A to E), drawn only from the tables repeat_aware.py wrote.

Nothing here scores or ranks a tool. Every figure carries its denominator; zero, missing, ambiguous and not evaluable are different things
(a blank cell is "not available", never 0), a shared bin is never shown as physical linkage, and there is no composite mobile element score.
"""
import html
import math

COPY_CLASSES = (("fully_recovered", "#1b7837"), ("partially_recovered", "#7fbf7b"), ("split_across_contigs", "#d9d98c"),
                ("ambiguous_copy_assignment", "#8da0cb"), ("potentially_collapsed", "#e08214"), ("unplaced", "#999999"),
                ("missed", "#b2182b"), ("not_evaluable", "#dddddd"))
WINDOW_CLASSES = (("continuous", "#1b7837"), ("fragmented_same_bin", "#d9d98c"), ("fragmented_different_bins", "#e08214"),
                  ("fragmented_bin_unknown", "#f2c46d"), ("one_flank_missing", "#c2a5cf"), ("both_flanks_missing", "#b2182b"),
                  ("unplaced", "#999999"), ("not_evaluable", "#dddddd"))
RESOLUTION_CLASSES = (("uniquely_resolved", "#1b7837"), ("partially_resolved", "#7fbf7b"), ("repeat_ambiguous", "#8da0cb"),
                      ("replicon_ambiguous", "#c2a5cf"), ("insufficient_evidence", "#b2182b"), ("not_evaluable", "#dddddd"))
LINK_CLASSES = (("physical_linkage_preserved", "#1b7837"), ("same_bin_not_linked", "#d9d98c"), ("different_bins", "#e08214"),
                ("separate_records", "#c2a5cf"), ("gene_lost", "#b2182b"), ("element_lost", "#d6604d"), ("unplaced", "#999999"),
                ("not_evaluable", "#dddddd"))
ARG_CLASSES = (("fully_recovered", "#1b7837"), ("partially_recovered", "#7fbf7b"), ("split_across_contigs", "#d9d98c"),
               ("unplaced", "#999999"), ("missed", "#b2182b"), ("not_evaluable", "#dddddd"))
STRATUM_ORDER = {"none": 0, "low": 1, "high": 2, "<10": 0, "10-20": 1, ">=20": 2, "0": 0, "1": 1, "2+": 2, "1-3": 1, "4+": 2, "no": 0, "yes": 1}
OUTCOME_NAMES = {"completeness": "Plasmid completeness", "recovered": "Plasmid recovered", "replicon_correct": "Replicon assigned correctly",
                 "is_copy_recovery": "IS copies recovered on their own", "repeat_collapse": "Repeated copies collapsed",
                 "window_continuity": "IS windows continuous", "arg_recovery": "Resistance genes recovered",
                 "arg_is_linkage_1kb": "Gene to IS linkage kept (1 kb)"}
HOW = ("<details><summary>How to read this section</summary><p>Each plasmid is placed in a stratum by what the <em>reference</em> carries: no "
       "insertion sequence (IS), one to four, or five or more. A tool is then compared with itself across strata and with other tools on the "
       "same plasmids. Intervals come from resampling whole isolates, so several plasmids of one isolate count once. Where fewer than 5 plasmids, "
       "10 isolates or 10 events stand behind a number it is marked <em>exploratory</em> and should not be used to rank tools. <strong>These are "
       "associations, not causes.</strong></p><p>A copy is called <em>potentially collapsed</em> only when the tool returned fewer regions than "
       "the reference has copies; when the alignments cannot tell copies apart the call is <em>ambiguous</em>, which is a property of the repeat "
       "and not a failure of the tool. On simulated SPAdes assemblies with a known repeat count the <em>potentially collapsed</em> call never fired (0 of 103 collapsed or broken repeats), while &ldquo;any copy not fully recovered&rdquo; flagged 79 % with no false alarm: read the collapse rate as a lower bound and the incomplete-copy classes as the informative signal (docs/validation/REPEAT_COLLAPSE.md). A resistance gene and an IS in the same bin are <em>not</em> counted as linked unless one record holds "
       "both. Blank means not available; it is never shown as zero. There is no combined mobile element score and no change to any primary "
       "score or rank.</p></details>")


def esc(text):
    return html.escape(str(text), quote=True)


def num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def cell(value, digits=3):
    number = num(value)
    return "<span title='not available'>–</span>" if number is None else ("%d" % number if number == int(number) and "." not in str(value) else "%.*f" % (digits, number))


def table(rows, columns, caption=""):
    if not rows:
        return ""
    head = "".join("<th>%s</th>" % esc(c[1]) for c in columns)
    body = "".join("<tr>%s</tr>" % "".join(
        "<td>%s</td>" % (esc(r.get(c[0], "")) if len(c) < 3 else cell(r.get(c[0], "")))
        for c in columns) for r in rows)
    return "<div class='panel'>%s<table class='sortable'><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>" % (
        "<p><small>%s</small></p>" % esc(caption) if caption else "", head, body)


def legend(classes):
    return "<p>%s</p>" % " ".join("<span style='display:inline-block;width:.8em;height:.8em;background:%s'></span> %s" % (c, esc(k.replace("_", " "))) for k, c in classes)


def bars(rows, classes, label):
    """One stacked bar per row; the width is the share of the row's own total and the denominator is printed beside the label."""
    out = []
    for r in rows:
        counts = [(int(num(r.get(k)) or 0), c, k) for k, c in classes]
        total = sum(n for n, _, _ in counts)
        if not total:
            continue
        parts = "".join("<span title='%s: %d of %d' style='display:inline-block;height:1.1em;width:%.2f%%;background:%s'></span>"
                        % (esc(k.replace("_", " ")), n, total, 100.0 * n / total, c) for n, c, k in counts if n)
        out.append("<div style='display:flex;gap:.6em;align-items:center'><span style='min-width:16em'>%s (n=%d)%s</span>"
                   "<span style='flex:1;white-space:nowrap;font-size:0;line-height:1rem'>%s</span></div>"
                   % (esc(label(r)), total, " <em>exploratory</em>" if r.get("underpowered") == "true" else "", parts))
    return "<div class='panel'>%s%s</div>" % (legend(classes), "".join(out)) if out else ""


def forest(rows, title):
    """Value with its interval per tool and stratum, one row each, on a 0 to 1 axis. A row with no interval draws the point only."""
    rows = [r for r in rows if num(r.get("value")) is not None]
    if not rows:
        return ""
    rows = sorted(rows, key=lambda r: (r["tool_id"], STRATUM_ORDER.get(r["stratum"], 9), r["stratum"]))
    left, width, step = 250, 420, 20
    height = step * len(rows) + 34
    svg = ["<svg role='img' aria-label='%s' viewBox='0 0 %d %d' width='100%%' style='max-width:760px'>" % (esc(title), left + width + 90, height)]
    for tick in (0, .25, .5, .75, 1):
        x = left + tick * width
        svg.append("<line x1='%.1f' x2='%.1f' y1='4' y2='%d' stroke='#ccc'/><text x='%.1f' y='%d' font-size='10' text-anchor='middle'>%g</text>"
                   % (x, x, height - 20, x, height - 6, tick))
    for i, r in enumerate(rows):
        y = 14 + i * step
        value, low, high = num(r["value"]), num(r.get("ci_low")), num(r.get("ci_high"))
        weak = r.get("underpowered") == "true"
        colour = "#999" if weak else "#2b5d8a"
        if low is not None and high is not None:
            svg.append("<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='2'/>" % (left + low * width, left + high * width, y, y, colour))
        svg.append("<circle cx='%.1f' cy='%d' r='4' fill='%s'%s><title>%s</title></circle>" % (
            left + min(max(value, 0), 1) * width, y, "none" if weak else colour, " stroke='%s'" % colour, esc("%s, %s: %s" % (r["tool_id"], r["stratum"], r["value"]))))
        svg.append("<text x='%d' y='%d' font-size='11' text-anchor='end'>%s · %s (n=%s)</text>" % (left - 8, y + 4, esc(r["tool_id"]), esc(r["stratum"]), esc(r.get("n_plasmids", ""))))
    svg.append("</svg>")
    return "<div class='panel'><p><small>%s. Hollow grey = exploratory (too few plasmids, isolates or events). Bars are 95%% intervals from resampling isolates.</small></p>%s</div>" % (esc(title), "".join(svg))


def pick(rows, **conditions):
    return [r for r in rows if all(r.get(k) == v for k, v in conditions.items())]


def panel_a(t):
    out = ["<h3 id='ra-a'>A. Repeat complexity and performance</h3>"]
    profile, performance = t.get("repeat_complexity", []), t.get("repeat_complexity_performance", [])
    if profile:
        strata = {}
        for r in profile:
            strata.setdefault(r.get("is_stratum", ""), []).append(r)
        isolates = {r["isolate_id"] for r in profile}
        out.append("<p class='lead'>%d reference plasmid(s) from %d isolate(s). Reference plasmids with no IS: %d; with 1 to 4: %d; with 5 or more: %d. "
                   "Isolates with no IS annotation are not listed here and are not counted as zero.</p>" % (
                       len(profile), len(isolates), len(strata.get("none", [])), len(strata.get("low", [])), len(strata.get("high", []))))
    else:
        out.append("<div class='panel'><p>Not available: the repeat complexity table was not written (it needs annotated insertion sequences).</p></div>")
    for outcome in ("recovered", "completeness", "replicon_correct", "is_copy_recovery", "window_continuity", "arg_recovery"):
        rows = pick(performance, stratifier="is_burden", outcome=outcome)
        if rows:
            out.append(forest(rows, "%s by IS burden of the reference plasmid" % OUTCOME_NAMES.get(outcome, outcome)))
    out.append(table(pick(performance, stratifier="is_burden"), (
        ("tool_id", "Tool"), ("analysis_track", "Track"), ("stratum", "IS stratum"), ("outcome", "Measure"), ("n_plasmids", "Plasmids", "number"),
        ("n_isolates", "Isolates", "number"), ("n_studies", "Studies", "number"), ("value", "Value", "number"), ("ci_low", "95% low", "number"),
        ("ci_high", "95% high", "number"), ("underpowered", "Exploratory")), "Every cell with its denominators."))
    pairs = [r for r in t.get("repeat_complexity_pairs", []) if r.get("p_value") not in ("", None)]
    if pairs:
        out.append("<h4>Tools compared on the same plasmids</h4>" + table(pairs, (
            ("stratifier", "Split by"), ("stratum", "Group"), ("outcome", "Measure"), ("tool_a", "Tool A"), ("tool_b", "Tool B"),
            ("paired_plasmids", "Paired plasmids", "number"), ("mean_difference", "Mean difference", "number"), ("p_value", "p", "number"),
            ("p_value_holm", "p (Holm)", "number"), ("underpowered", "Exploratory")), "Paired permutation test within each group; Holm adjustment over the family."))
    models = t.get("repeat_complexity_models", [])
    if models:
        out.append("<h4>Association with repeat burden (exploratory)</h4>" + table(models, (
            ("tool_id", "Tool"), ("outcome", "Measure"), ("predictor", "Predictor"), ("model", "Model"), ("n_plasmids", "Plasmids", "number"),
            ("n_isolates", "Isolates", "number"), ("estimate", "Estimate", "number"), ("odds_ratio", "Odds ratio", "number"), ("ci_low", "95% low", "number"),
            ("ci_high", "95% high", "number"), ("p_value", "p", "number"), ("converged", "Converged"), ("exploratory", "Exploratory"), ("note", "Note")),
            "Logistic or linear fit with standard errors clustered by isolate. An association, not a cause; a fit that did not converge or has perfect separation is not reported as an estimate."))
    sens = t.get("repeat_complexity_sensitivity", [])
    if sens:
        out.append("<details><summary>Sensitivity to the similarity threshold used to group identical copies</summary>" + table(sens, (
            ("group_identity", "Identity", "number"), ("group_coverage", "Coverage", "number"), ("n_plasmids_with_repeated_groups", "Plasmids with repeats", "number"),
            ("n_repeated_groups", "Repeated groups", "number"), ("n_grouped_copies", "Grouped copies", "number"), ("n_identical_copies", "Identical copies", "number"))) + "</details>")
    return "".join(out)


def panel_b(t):
    out = ["<h3 id='ra-b'>B. Insertion sequence copy recovery and collapse</h3>"]
    rows = [r for r in t.get("is_copy_recovery_summary", []) if r.get("scope") == "all"] or t.get("is_copy_recovery_summary", [])
    if not rows:
        out.append("<div class='panel'><p>Not available: no copy recovery summary was written.</p></div>")
    else:
        out.append("<p class='lead'>Each reference copy is followed into the tool's records by sequence similarity, not by family label. <em>Ambiguous</em> means "
                   "several copies fit the same region and cannot be told apart; it is not counted as a loss.</p>")
        out.append(bars(rows, COPY_CLASSES, lambda r: "%s · %s" % (r["tool_id"], r.get("analysis_track", ""))))
        out.append(table(rows, (("tool_id", "Tool"), ("analysis_track", "Track"), ("scope", "Scope"), ("n_copies", "Copies", "number"), ("n_plasmids", "Plasmids", "number"),
                                ("n_repeated_groups", "Repeated groups", "number"), ("copy_recovery_rate", "Copy recovery", "number"),
                                ("ci_low", "95% low", "number"), ("ci_high", "95% high", "number"), ("family_recovery_rate", "Family recovery", "number"),
                                ("collapse_rate", "Potential collapse", "number"), ("missing_rate", "Missing", "number"),
                                ("copy_number_difference_mean", "Regions minus copies", "number"), ("underpowered", "Exploratory")),
                         "Copy recovery is stricter than family recovery: a family counts as recovered if any copy is, a copy only if that copy is."))
    ambiguity = t.get("repeat_resolution_ambiguity_summary", [])
    if ambiguity:
        out.append("<h4>Could the repeats be resolved at all?</h4>" + bars(ambiguity, RESOLUTION_CLASSES, lambda r: "%s · %s" % (r["tool_id"], r.get("analysis_track", ""))))
        out.append(table(ambiguity, (("tool_id", "Tool"), ("analysis_track", "Track"), ("n_groups", "Groups", "number"), ("n_plasmids", "Plasmids", "number"),
                                     ("uniquely_resolved_rate", "Uniquely resolved", "number"), ("repeat_ambiguous_rate", "Repeat ambiguous", "number"),
                                     ("ambiguous_among_unresolved", "Ambiguous among unresolved", "number"), ("underpowered", "Exploratory")),
                         "A high ambiguous share points at the repeat structure, not at the tool."))
    return "".join(out)


def panel_c(t):
    out = ["<h3 id='ra-c'>C. Fragmentation around insertion sequences</h3>"]
    rows = t.get("is_region_fragmentation_summary", [])
    if not rows:
        out.append("<div class='panel'><p>Not available: no fragmentation summary was written.</p></div>")
        return "".join(out)
    out.append("<p class='lead'>Each window is the insertion sequence plus the stated flank on each side, set beside length-matched control windows "
               "elsewhere on the same plasmids, so a break is not blamed on the IS when the plasmid breaks everywhere.</p>")
    for width in sorted({r["window_bp"] for r in rows}, key=lambda w: int(num(w) or 0)):
        subset = pick(rows, window_bp=width)
        out.append("<h4>Window of %s bp</h4>" % esc(width) + bars(subset, WINDOW_CLASSES, lambda r: "%s · %s windows" % (r["tool_id"], r["window_type"])))
    out.append(table(rows, (("tool_id", "Tool"), ("window_bp", "Window bp", "number"), ("window_type", "Window"), ("n_windows", "Windows", "number"), ("n_plasmids", "Plasmids", "number"),
                            ("continuous_rate", "Continuous", "number"), ("ci_low", "95% low", "number"), ("ci_high", "95% high", "number"),
                            ("break_in_is_rate", "Break inside IS", "number"), ("break_in_window_rate", "Break in window", "number"),
                            ("continuous_difference_vs_control", "IS minus control", "number"), ("difference_ci_low", "95% low", "number"),
                            ("difference_ci_high", "95% high", "number"), ("underpowered", "Exploratory")),
                     "A negative difference means the IS windows are less continuous than the control windows."))
    return "".join(out)


def panel_d(t):
    out = ["<h3 id='ra-d'>D. Resistance gene recovery and linkage to mobile elements</h3>"]
    summary, links = t.get("arg_mge_summary", []), t.get("arg_mge_linkage", [])
    if not summary and not links:
        out.append("<div class='panel'><p>Not available: no resistance gene table was written (it needs resistance genes in the reference annotation).</p></div>")
        return "".join(out)
    out.append("<p class='lead'>Genes are followed by sequence, not by name. A gene and an IS that fall in the same bin are shown separately as "
               "<em>same bin, not linked</em>: only one record holding both counts as physical linkage.</p>")
    if links:
        counts = {}
        for r in links:
            key = (r.get("tool_id", ""), r.get("analysis_track", ""), r.get("proximity_tier", ""))
            counts.setdefault(key, {"tool_id": r.get("tool_id", ""), "analysis_track": r.get("analysis_track", ""), "tier": r.get("proximity_tier", "")})
            counts[key][r.get("linkage_class", "")] = counts[key].get(r.get("linkage_class", ""), 0) + 1
        ordered = [counts[k] for k in sorted(counts)]
        out.append(bars(ordered, LINK_CLASSES, lambda r: "%s · within %s" % (r["tool_id"], r["tier"])))
    out.append(table(summary, (("tool_id", "Tool"), ("analysis_track", "Track"), ("measure", "Measure"), ("group", "Group"), ("numerator", "Kept", "number"),
                               ("denominator", "Of", "number"), ("n_plasmids", "Plasmids", "number"), ("n_studies", "Studies", "number"), ("rate", "Rate", "number"),
                               ("ci_low", "95% low", "number"), ("ci_high", "95% high", "number"), ("underpowered", "Exploratory")),
                     "Counts of genes and gene to element pairs, with the number evaluated; pairs where a gene or element was lost are separate classes."))
    return "".join(out)


def panel_e(t, maps_present):
    link = "<a href='#mge-maps'>the maps section</a>" if maps_present else "the maps (not drawn in this run)"
    return ("<h3 id='ra-e'>E. Reference and reconstruction maps</h3><div class='panel'><p>The reference-versus-reconstruction maps, with each copy framed by its "
            "outcome, are in %s. Ambiguous and unplaced copies are drawn differently from missed ones there.</p></div>" % link)


def section(tables, maps_present=False):
    """The report section's HTML, or "" when none of the repeat-aware tables exists."""
    key = ("repeat_complexity", "repeat_complexity_performance", "is_copy_recovery_summary", "is_region_fragmentation_summary", "arg_mge_summary", "arg_mge_linkage")
    if not any(tables.get(k) for k in key):
        return ""
    downloads = tables.get("_links", "")
    return ("<section id='repeat-aware'><h2>Repeat complexity and reconstruction</h2><p class='lead'>Does a plasmid with more insertion sequences, or identical "
            "copies of them, reconstruct worse, and is the loss real or only ambiguity? <strong>Descriptive: it changes no score or rank.</strong> %s</p>%s%s%s%s%s%s%s</section>"
            % (downloads, HOW, panel_a(tables), panel_b(tables), panel_c(tables), panel_d(tables), panel_e(tables, maps_present), ""))


def missing():
    return ("<section id='repeat-aware'><h2>Repeat complexity and reconstruction</h2><div class='panel'><p>Not run: no repeat-aware table was available "
            "(stage 6 writes them with python/repeat_aware.py when the references have insertion sequence calls).</p></div></section>")
