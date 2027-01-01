#!/usr/bin/env python3
"""
report_atlas.py -- the Evidence atlas: one view that draws the tables the analyses wrote, in two themes of linked, exportable cards.

  python/report_gs.py              the chart engine (hand-written SVG), the card, the evidence chip, the figure registry
  python/report_fig_<theme>.py     the builders: one function per card, registered with @gs.figure
  assets/report/gs_kit.html        the browser kit: linked tool highlighting, filter bar, SVG/PNG/CSV export, URL-hash state
  config/report_figures.tsv        the reviewable mirror of the registry (a test fails if it drifts from the code)

Nothing here scores or ranks a tool; a card with no data says "Not run: <reason>"; a blank is never drawn as zero.

  registry_rows()                  the registry as TSV rows
  build(results_dir, cap)          {theme id: html of its cards}
  inject(page, results_dir, ...)   adds the atlas sections before Recommendations (called by report_figures)
  FIGURE_SECTIONS                  the section ids this module adds

Standard library only.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_common as rc  # noqa: E402
import report_gs as gs  # noqa: E402
import report_fig_mge_arcs  # noqa: E402  (registers its cards on import)
import report_fig_consensus_graph  # noqa: E402  (registers its cards on import)
CARD_MODULES = (report_fig_mge_arcs, report_fig_consensus_graph)      # named so the import is used

SECTION_ID = "atlas"
THEMES = [
    ("mge", "Mobile elements and repeats", "Insertion-sequence copies, resistance genes kept with their element, repeat complexity and where genes ended up."),
    ("consensus", "Consensus, bins and PEFR", "Where tools agree, which rule decided each contig, how their bins overlap, and how the PEFR posterior behaves."),
]
THEME_SECTIONS = ["atlas-" + t for t, _, _ in THEMES]
FIGURE_SECTIONS = [SECTION_ID] + THEME_SECTIONS
REGISTRY_FIELDS = ["figure_id", "theme", "title", "tables", "producer", "command", "requires", "join_keys"]


def registry_rows():
    """The registry as rows of strings, in registration order (the order the cards are drawn)."""
    out = []
    for fid, meta in gs.REGISTRY.items():
        out.append({"figure_id": fid, "theme": meta["theme"], "title": meta["title"], "tables": ",".join(meta["tables"]), "producer": meta["producer"], "command": meta["command"],
                    "requires": ";".join("%s:%s" % (t, "+".join(c)) for t, c in meta["requires"].items()), "join_keys": meta["join_keys"]})
    return out


def registry_tsv():
    lines = ["# The Evidence atlas cards (python/report_atlas.py). Generated from the @gs.figure registrations; test/test_report_atlas_coverage.py fails if this file drifts from the code.",
             "\t".join(REGISTRY_FIELDS)]
    for r in registry_rows():
        lines.append("\t".join(str(r[f]).replace("\t", " ") for f in REGISTRY_FIELDS))
    return "\n".join(lines) + "\n"


def _isolates(ctx):
    """How many isolates and independent clusters the atlas can state, from tables that carry them (None when unknown, never a guess)."""
    n_iso = n_cl = None
    rows = ctx.t("irt_isolates")
    if rows:
        n_iso = len({r.get("sample") for r in rows if r.get("sample")})
        n_cl = len({r.get("cluster") for r in rows if r.get("cluster")}) or None
    if n_iso is None:                                              # without the item-response table, count the isolates of the consensus contigs
        rows = ctx.t("consensus_contigs")
        n_iso = len({r.get("sample") for r in rows if r.get("sample")}) or None
    return n_iso, n_cl


def build_card(figure_id, ctx, n_iso=None, n_cl=None):
    meta = gs.REGISTRY[figure_id]
    try:
        res = meta["func"](ctx)
    except Exception as exc:                                       # a builder bug must be visible, not a silent gap
        raise RuntimeError("atlas card %s failed: %s: %s" % (figure_id, type(exc).__name__, exc)) from exc
    chart = res["chart"]
    if not chart.svg and not chart.note:
        chart.note = "none of the source table(s) (%s) was written for this run" % ", ".join("benchmark.%s.tsv" % t for t in meta["tables"])
    derived = any(gs.is_derived(r.get("tool", r.get("derived_tool", ""))) for r in (chart.rows or [])[:200]) or figure_id == "derived_vs_parents"
    return gs.card(figure_id, meta["title"], chart, meta["tables"], res.get("columns", []), meta["producer"], meta["command"], meta["how"], n_iso, n_cl,
                   exploratory=True, derived_note=derived, source_rows=res.get("source_rows"))


def build(results_dir, cap=None):
    """{theme id: cards html}, and the KPI facts: how many cards drew something."""
    if cap is not None:
        gs.CARD_ROW_CAP = cap
    ctx = gs.Ctx(results_dir)
    n_iso, n_cl = _isolates(ctx)
    themes = {t: [] for t, _, _ in THEMES}
    drawn = 0
    for fid, meta in gs.REGISTRY.items():
        html_ = build_card(fid, ctx, n_iso, n_cl)
        drawn += 0 if "gs-plot" not in html_ and "gs-tiles" not in html_ else 1
        themes[meta["theme"]].append(html_)
    return themes, drawn, ctx


def _tools(ctx):
    tools = set()
    for name in ("is_copy_recovery_summary", "arg_mge_summary", "mge_recovery", "arg_recovery", "derived_arm", "bin_checks", "bin_scorecard", "pefr_decoy_fdr"):
        tools.update(str(r.get("tool", "")) for r in ctx.t(name) if r.get("tool"))
    return sorted(tools)


def sections(results_dir):
    saved = (gs.CARD_ROW_CAP, gs.MAX_ROWS, gs.MAX_POINTS, gs.MAX_COLS)
    try:
        for cap, rows, points, cols in ((400, 60, 500, 40), (80, 40, 250, 30), (15, 25, 100, 20)):      # shrink what is drawn until every section fits the budget
            gs.MAX_ROWS, gs.MAX_POINTS, gs.MAX_COLS = rows, points, cols
            themes, drawn, ctx = build(results_dir, cap)
            if all(len("".join(v)) <= gs.SECTION_BUDGET for v in themes.values()):
                break
    finally:
        gs.CARD_ROW_CAP, gs.MAX_ROWS, gs.MAX_POINTS, gs.MAX_COLS = saved
    total = len(gs.REGISTRY)
    sub = "<nav class='gs-sub' aria-label='Evidence atlas themes'>%s</nav>" % "".join("<a href='#atlas-%s'>%s</a>" % (t, rc.esc(title)) for t, title, _ in THEMES)
    head = ("<div id='atlas'>%s%s<p class='lead'>Every analysis table the run wrote, drawn as one card each. <strong>Descriptive: nothing here scores or ranks a tool.</strong> "
            "Click a mark to highlight that tool in every card; the bar hides tools; each card exports its chart (SVG, PNG) and exactly the rows plotted (CSV). A card with no data says why.</p>%s%s</div>" % (
                gs.kpi_strip([("cards drawn", "%d of %d" % (drawn, total), "the rest say 'Not run'"), ("themes", str(len(THEMES)), ""), ("isolates", str(_isolates(ctx)[0] or ""), "from the run's isolate tables"),
                              ("independent clusters", str(_isolates(ctx)[1] or ""), "")]), sub, gs.filter_bar(_tools(ctx)), ""))
    out = [rc.section(SECTION_ID, "Evidence atlas", head, "", group="Evidence atlas")]
    for t, title, blurb in THEMES:
        body = "<div class='gs-grid'>%s</div>" % "".join(themes[t])
        out.append(rc.section("atlas-" + t, title, rc.esc(blurb), rc.Raw(body), group="Evidence atlas"))
    return out


def inject(page, results_dir, data_dir=None, scores_path=None):
    secs = sections(results_dir)
    stamp = "<meta name='plasbench-stamp' content='PlasBench %s | scoring version %s'>" % (rc.esc(_version()), rc.esc(gs.scoring_version()))
    if "plasbench-stamp" not in page:
        page = page.replace("</head>", stamp + "</head>", 1)
    page = rc.add_style(page)
    if "gs-chip{" not in page:
        page = page.replace("</style>", gs.STYLE + "</style>", 1)
    nav = [(SECTION_ID, "Evidence atlas")]
    page = rc.inject_sections(page, "".join(str(s) for s in secs), nav)
    if "pbAtlas" not in page:
        page = page.replace("</body>", gs.kit_script() + "</body>", 1)
    return page


def _version():
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
        import plasbench
        return getattr(plasbench, "__version__", "")
    except Exception:
        return ""


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--write-registry":
        target = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "report_figures.tsv")
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(registry_tsv())
        print("wrote", target, len(gs.REGISTRY), "figures")
    else:
        print(__doc__)
