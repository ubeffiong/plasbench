#!/usr/bin/env python3
"""Regression checks for the linked visual explorer in the HTML report.

The offline demo produces no visualization payload, so this exercises the
build_visualization_data -> build_html_report path directly.
"""

import csv
import re
import os
os.environ.setdefault("REPORT_COMPOSITES", "1")   # these checks cover the letter grade and the weighted scorecard, which are opt-in (REPORT_COMPOSITES=1)
import subprocess
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
VISUAL = os.path.join(ROOT, "python", "build_visualization_data.py")
REPORT = os.path.join(ROOT, "python", "build_html_report.py")

PAF = [
    # q1 recovers pA cleanly; q2 recovers pB; q3 is a chromosomal record wrongly
    # called plasmid; q4 is chimeric -- it supports pA but also maps to pB.
    ("q1", 2000, 0, 2000, "+", "pA", 2000, 0, 2000),
    ("q2", 1500, 0, 1500, "+", "pB", 1500, 0, 1500),
    ("q3", 400, 0, 400, "+", "chr1", 8000, 0, 400),
    ("q4", 300, 0, 300, "-", "pA", 2000, 100, 400),
    ("q4", 300, 0, 300, "+", "pB", 1500, 10, 310),
]


def write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        csv.writer(handle, delimiter="\t").writerows(rows)


def main():
    with tempfile.TemporaryDirectory(prefix="visual_report_") as tmp:
        results = os.path.join(tmp, "results")
        sample_dir = os.path.join(results, "s1")
        os.makedirs(sample_dir)
        truth = os.path.join(tmp, "truth.tsv")
        write(truth, [["sequence_id", "molecule_type", "length"],
                      ["chr1", "CHROMOSOME", 8000], ["pA", "PLASMID", 2000], ["pB", "PLASMID", 1500]])
        circular = os.path.join(tmp, "circular.tsv")
        write(circular, [["sequence_id"], ["pA"]])
        with open(os.path.join(sample_dir, "toolx.pred_vs_ref.paf"), "w", encoding="utf-8") as handle:
            for row in PAF:
                handle.write("\t".join(str(x) for x in row) + "\t100\t100\t60\n")

        blocks = os.path.join(sample_dir, "visualization", "alignment_blocks.json")
        subprocess.run([sys.executable, VISUAL, "--truth", truth, "--results-dir", results,
                        "--sample", "s1", "--circular-truth", circular, "--out", blocks], check=True)
        assert os.path.isfile(blocks), "visualization payload was not written"

        scores = os.path.join(results, "scores.tsv")
        write(scores, [["sample", "tool", "true_plasmid_bp", "TP_bp", "FP_bp", "FN_bp",
                        "unmapped_pred_bp", "plasmid_recall", "precision", "recall", "f1"],
                       ["s1", "toolx", 3500, 3500, 400, 0, 0, "1.0000", "0.8974", "1.0000", "0.9459"]])
        leaderboard = os.path.join(results, "benchmark.leaderboard.tsv")
        write(leaderboard, [["rank", "tool", "n_samples", "n_completed", "n_failed", "n_skipped",
                             "mean_precision", "mean_recall", "mean_plasmid_recall", "mean_bin_f1",
                             "mean_f1", "f1_ci_low", "f1_ci_high", "median_f1"],
                            [1, "toolx", 1, 1, 0, 0, "0.8974", "1.0000", "1.0000", "",
                             "0.9459", "0.9459", "0.9459", "0.9459"]])
        out = os.path.join(results, "report.html")
        subprocess.run([sys.executable, REPORT, "--project-root", ROOT, "--scores", scores,
                        "--tool-status", os.path.join(results, "absent.tsv"),
                        "--leaderboard", leaderboard, "--embed-dashboard", "--out", out], check=True)
        page = open(out, encoding="utf-8").read()

    # The retained canvas matrix exposes an accessible description, receives
    # keyboard focus, and supports keyboard movement and modal drilldown.
    for needed in ("tabindex=\"0\"", "aria-label", "ArrowDown", "focus-visible",
                   "openDrilldown"):
        assert needed in page, f"accessibility affordance missing: {needed}"
    # Selections must be shareable.
    assert "history.replaceState" in page and "URLSearchParams" in page, "URL state missing"
    # Cohort narrowing and the visible-record count are owned by the retained
    # dashboard, including every former metadata filter.
    for needed in ("originFilter", "tierFilter", "sampleSearch", "resetFiltersBtn", "Showing "):
        assert needed in page, f"filter affordance missing: {needed}"
    assert 'id="vq-filter"' not in page, "legacy duplicate visual filters must not be emitted"
    # Per-plasmid summary and the contamination surfacing that completeness hides.
    for needed in ("vq-summary", "Impure records", "Chromosomal contamination for",
                   "not attributable to any truth plasmid", "vq-impure"):
        assert needed in page, f"plasmid summary affordance missing: {needed}"
    # Dot plots retain one query-coordinate system per selected predicted record,
    # while diagnostics and curated context are visibly wired into the report.
    for needed in ("Predicted record", "One predicted-record coordinate system",
                   "Structural alignment diagnostics", "data-context-feature",
                   "Concordance proxy"):
        assert needed in page, f"visual diagnostic affordance missing: {needed}"
    # The adopted enterprise iframe has its own unrelated renderer names. Check
    # the retired mixed-query-coordinate implementation by its old semantics.
    assert "Reference coordinate is horizontal; predicted-record coordinate is vertical." not in page, \
        "legacy mixed-coordinate dot-plot renderer must not be emitted"
    for needed in ("Protein annotations and coordinate recovery", "vq-protein-category",
                   "coordinate-complete", "not amino-acid identity"):
        assert needed in page, f"protein viewer affordance missing: {needed}"

    # The embedded cohort dashboard owns summary cards and distribution plots.
    # The legacy renderer must not add a second copy below it.
    for needed in ("Best Tool", "Top Sample", "Failures", "Plasmids",
                   "Protein coordinate recovery", "Runtime (min)", "Memory (GB)"):
        assert needed in page, f"cohort dashboard affordance missing: {needed}"
    assert 'id="vq-stats"' not in page and 'id="vq-dist"' not in page, \
        "legacy overview cards and distribution plots must not be emitted"
    # An unmeasured metric must say so rather than plot fabricated zeros.
    assert "not measured" in page, "missing-metric wording absent"
    assert "not counted as zero" in page or "rather than as zero" in page or         "excluded rather than counted as zero" in page, "zero-substitution caveat absent"
    # The programme rename must hold in the shipped page.
    assert "PlasBench: A Reproducible, Evidence-Calibrated Benchmarking Framework for Plasmid Reconstruction Tools" in page, "report title not updated"
    # Only the report's own branding is asserted: a user's directory may legitimately
    # contain "SPREAD" and would surface through the artifact explorer's file paths.
    for banner in ("SPREAD plasmid benchmark report", "SPREAD plasmid reconstruction benchmark"):
        assert banner not in page, f"legacy programme branding remains: {banner}"

    # The enterprise Sample-Tool Heatmap is the single matrix. It retains
    # filtering, canvas tooltip, clustering, and drilldown; the detailed tracks
    # now live beneath the same dashboard rather than beside another matrix.
    for needed in ("Sample–Tool Heatmap", "heatmapCanvas", "heatmapTooltip",
                   "clusterBtn", "drilldownModal", "getContext", "heatmapLegend",
                   "devicePixelRatio", "horizontal scrollbar"):
        assert needed in page, f"sample-tool heatmap affordance missing: {needed}"
    assert "cv-canvas" not in page, "duplicate Sample x method matrix must not be emitted"
    assert "vq-heatmap" not in page and "vq-cell" not in page, \
        "legacy Sample x method matrix must not be emitted"
    assert "cohort-evidence-explorer" in page, "detailed evidence must be nested in the cohort dashboard"
    assert "href='#enterprise'>Interactive dashboard" in page, \
        "report navigation must target the consolidated dashboard"
    # Vendored faces: no CDN request may remain, and the fonts must be embedded.
    for banned in ("fonts.googleapis.com", "cdnjs.cloudflare.com", "fonts.gstatic.com"):
        assert banned not in page, f"report still references a CDN: {banned}"
    assert "data:font/woff2;base64," in page, "web fonts are not vendored into the report"
    assert "PlasBenchIcons" in page, "icon face not vendored"
    # The retained dashboard owns keyboard navigation from a document listener.
    assert "document.addEventListener('keydown'" in page, "dashboard keyboard navigation missing"

    # Adopted enterprise dashboard: present, isolated, and driven by measurements.
    for needed in ("pb-enterprise", "pb-enterprise-doc", "pb-data", "heatmapCanvas",
                   "drilldownModal", "PlasBench · Enterprise Report"):
        assert needed in page, f"enterprise dashboard affordance missing: {needed}"
    assert "srcdoc" in page, "dashboard must be isolated in a frame"
    # A trusted frame-only handshake grows the embedded dashboard for long
    # drilldowns and responsive chart layouts rather than clipping its content.
    for needed in ("plasbench-enterprise-height", "ResizeObserver", "f.contentWindow",
                   "Math.min(50000,Math.ceil(height)+24)", "content.getBoundingClientRect().height"):
        assert needed in page, f"responsive enterprise frame sizing missing: {needed}"
    # Nothing in the adopted view may simulate data. The upstream prototype
    # generated its dataset, highlighted random mismatches, jittered dot plots
    # and added noise to sorting; none of that may survive.
    assert "Math.random" not in page, "the report must not contain any random data generation"
    assert "generateContigs(" not in page, "contig fabrication fallback must be removed"
    assert '"simulated":false' in page or '"simulated": false' in page,         "dashboard payload must declare it is not simulated"
    # Helpers the removed generator owned must still be defined for the renderer.
    assert "function clamp(" in page, "clamp helper missing after generator removal"
    for needed in ("Protein coordinate recovery", "Named proteins", "totalProteins",
                   "Metric Distribution by Tool", "Per-Sample Distribution"):
        assert needed in page, f"consolidated dashboard feature missing: {needed}"

    # The embedded dashboard matches the surrounding light report and carries no
    # prototype branding or hardcoded cohort figures.
    assert "--bg-primary: #f3f6f4" in page, "dashboard must use the light surface set"
    assert "#080b11" not in page and "#151e2b" not in page, "dark prototype surfaces remain"
    assert "logo-icon" not in page, "prototype badge mark must be removed"
    assert "Reconstruction quality explorer" in page, "dashboard heading not retitled"
    for stale in ("132 samples", "487 plasmids", "v3.0"):
        assert stale not in page, f"prototype header figure remains: {stale}"
    assert "hdrScope" in page and "hdrPlasmids" in page, "header must be run-driven"
    # Heatmap and plasmid panels share a row down to laptop widths.
    assert "@media (max-width: 900px)" in page, "grid must stay two-column above 900px"

    # Layout: equal desktop columns keep the matrix and plasmid-level recovery
    # view equally prominent without compromising the full-width drilldown.
    assert "calc((100% - 18px) / 2) calc((100% - 18px) / 2)" in page, \
        "heatmap/plasmid split must be an explicit 50/50 allocation"
    # Row one is matrix beside plasmid recovery at equal height; the drilldown
    # spans the full width beneath, so contig evidence gets the horizontal room.
    assert "grid-column: 1 / -1" in page, "drilldown must span both columns"
    assert "left-stack" not in page, "the stacked left column has been replaced by explicit placement"
    for needed in ("id=\"heatmapPanel\"", "id=\"recoveryPanel\"",
                   "#heatmapPanel { grid-column: 1; grid-row: 1; }",
                   "#recoveryPanel { grid-column: 2; grid-row: 1; }"):
        assert needed in page, f"balanced heatmap/recovery placement missing: {needed}"
    # The drilldown belongs to the layout; only .expanded promotes it to an overlay.
    assert ".modal-overlay.expanded" in page, "drilldown must have an expanded state"
    assert "expandDrilldownBtn" in page, "drilldown must offer a full-screen control"
    assert "collapseDrilldown" in page, "escape and close must collapse, not hide"
    assert "#drilldownModal:not(.expanded)" in page and "max-height: 400px" in page, \
        "inline drilldown must stay compact until explicitly expanded"
    # Heading is readable on the light surface; the gradient fill was invisible.
    assert "-webkit-text-fill-color: transparent" not in page,         "gradient text fill is unreadable on the light surface"
    assert "color: #000;" in page, "dashboard heading must be black"

    # Capabilities restored after the consolidation regression.
    for needed in ("vq-nav", "vq-q", "vq-rows", "pointerdown", "vq-next-ev", "vq-sankey"):
        assert needed in page, f"restored explorer capability missing: {needed}"
    # Per-region agreement is a support count, never a correctness claim.
    for needed in ("vq-agree", "Method agreement across",
                   "Agreement is shared support, not evidence of correctness"):
        assert needed in page, f"tool agreement affordance missing: {needed}"
    # Baseline versus comparator, with the small-n caveat attached.
    for needed in ("vq-base", "vq-comp", "is not evidence of superiority"):
        assert needed in page, f"method comparison affordance missing: {needed}"
    # Accessibility and interoperability gaps closed.
    assert "prefers-reduced-motion" in page, "reduced-motion support missing"
    assert "vq-bed" in page, "BED export missing"
    assert "Arrow keys pan" in page, "tracks must be keyboard reachable"
    # Full segment and recovery vocabularies.
    for needed in ("seg-duplicated", "unsupported_join", "wrong_plasmid",
                   "complete_discordant", "chromosomal_contam"):
        assert needed in page, f"vocabulary term missing: {needed}"

    # The analysis panels are presented as the adopted tabbed dashboard: a
    # context bar carrying the shared selection, a tab per analysis, and cards
    # that can be opened full screen.
    for needed in ("pb-analyses", "pb-context", "pb-tabs", "pb-card", "pb-scrim",
                   "pb-body", "pb-grid", "tablist", "tabpanel", "aria-selected", "Truth plasmids", "Method agreement",
                   "Bin assignment", "Proteins and structure"):
        assert needed in page, f"analyses dashboard affordance missing: {needed}"
    # Tabs are keyboard operable, which a plain click handler would not give.
    for needed in ("ArrowRight", "ArrowLeft", "'Home'", "'End'"):
        assert needed in page, f"tab keyboard navigation missing: {needed}"
    # A hidden pane is laid out at zero width, so a panel that measures its box
    # at draw time has to be told once the pane is visible -- after layout has
    # settled, which a synchronous dispatch inside the click handler is not.
    assert "requestAnimationFrame(()=>window.dispatchEvent(new Event('resize')))" in page,         "the reveal nudge must run after layout, not during the click"

    # Tabs and panels must name each other, or a reader announces seven
    # unlabelled regions, and the strip needs one tab stop rather than seven.
    for needed in ("aria-controls", "aria-labelledby", "aria-label",
                   "tabindex',on?'0':'-1'"):
        assert needed in page, f"tab accessibility wiring missing: {needed}"
    # The expand control reports its own state.
    assert 'aria-expanded="false"' in page and "aria-expanded',String(on)" in page,         "the card expand control does not report its state"
    # The accordion it replaced must not linger alongside it.
    for gone in ("vq-shell", "vq-toolbar", "vq-expand-all", "vq-collapse-all"):
        assert gone not in page, f"replaced accordion chrome remains: {gone}"

    # The selected block reports the evidence measured from the alignment
    # record. Only the nucleotide view needs a CIGAR, so a block without one
    # must still show its spans, orientation, identity and mapping quality.
    for needed in ("Selected alignment block", "vq-kv", "Mapping quality",
                   "matching bases", "Orientation"):
        assert needed in page, f"selected-block evidence missing: {needed}"
    assert "No bounded CIGAR local alignment is available" not in page,         "a missing CIGAR must not replace the block's measured evidence"

    # Distribution plots are part of the default view, not hidden behind a toggle.
    for needed in ("boxPlotCanvas", "dotPlotCanvas", "Metric Distribution by Tool",
                   "Per-Sample Distribution"):
        assert needed in page, f"distribution plot missing: {needed}"
    assert 'id="statsPanel" style="display:none;"' not in page,         "distribution plots must not start hidden"
    assert "statsVisible: true" in page, "distribution plots must default to visible"

    # The adopted evidence explorer: its own chrome, controls and sub-views,
    # rendered in an isolated frame and driven by this report's selection.
    for needed in ("pb-explorer", "pb-explorer-doc", "explorerSample", "explorerPlasmid",
                   "splitMergeCanvas", "mainCanvas", "jumpMismatch", "jumpGap",
                   "jumpInversion", "jumpBreakpoint", "categoryChips", "colorMode",
                   "minAlignLen", "pinReference", "collapseContigs",
                   "modeToggle", "detailsOverlay", "exportModal"):
        assert needed in page, f"explorer affordance missing: {needed}"
    assert "pbExplorer" in page, "report-to-explorer selection link missing"
    # The design shipped a dark application palette; the report is a light page.
    assert "--bg-primary: #f4f7f5" in page, "explorer must use the report's light ground"
    assert "--bg-primary: #080b11" not in page, "dark palette leaked into the report"
    # Nine measured segment types, not the design's six.
    for needed in ("low_identity", "unsupported_join", "wrong_plasmid", "chromosomal"):
        assert needed in page, f"explorer segment vocabulary incomplete: {needed}"
    # Unmeasured fields must say so.
    assert "read depth is not computed by projection scoring" in page,         "the unmeasured coverage field is not explained"
    assert "not measured" in page

    # Every method gets its own labelled row, sized to the space available.
    # The design used a fixed 20px track and a 7px label: with five methods the
    # rows were drawn but unreadable, so the view looked like it held one.
    assert "const trackH = state.mode === 'A' ? 20 : 32;" not in page,         "fixed track height must not come back; rows have to fit the container"
    for needed in ("const rowGap", "const rowCount", "clamp(fitted",
                   "state.rowOrder.map(id => TOOL_TRACKS.find"):
        assert needed in page, f"adaptive row layout missing: {needed}"
    # Scope the type checks to the explorer document: the report embeds two
    # vendored designs and only this one was rescaled.
    start = page.index("id='pb-explorer-doc'")
    explorer_doc = page[start:page.index("</script>", start)]
    # Canvas labels are drawn in JS and cannot inherit the CSS scale.
    assert "'7px Inter" not in explorer_doc and "'6px Inter" not in explorer_doc,         "explorer canvas labels must not be drawn at 6-7px"
    # A floor on the explorer's type. 10px is reserved for the uppercase micro
    # labels above a picker, which are read together with the value beneath
    # them; body text and data never go below 11px.
    sizes = [int(m) for m in re.findall(r"font-size: ?(\d+)px", explorer_doc)]
    assert sizes, "no font sizes found; the extraction is wrong"
    small = sorted({s for s in sizes if s < 10})
    assert not small, f"explorer type scale has unreadable sizes: {small}px"
    assert sizes.count(10) <= 3,         "10px is for picker micro-labels only; it has spread into the interface"

    # No inert controls. Every display option must be read by the renderer, not
    # merely stored: "Show gaps" and "Show mismatches" shipped as checkboxes
    # that set state nothing ever consulted, and the two Synchronization boxes
    # had no listener at all.
    for option in ("showGaps", "showMismatches", "minAlignLen",
                   "collapseContigs", "pinReference", "colorMode"):
        uses = explorer_doc.count("state." + option)
        assert uses >= 3, (
            f"display option {option} is set but never read by the renderer "
            f"({uses} references); wire it or remove the control")
    assert "syncZoom" not in explorer_doc and "syncPan" not in explorer_doc, (
        "the Synchronization controls do nothing -- every track shares one "
        "coordinate system -- and must not be reinstated")

    # The length filter has to span the data. A 10-200 bp range over kilobase
    # alignment blocks filtered nothing and looked broken.
    assert "syncMinAlignRange" in explorer_doc, "length filter range is not data-driven"
    assert "segments shown" in explorer_doc, "length filter does not report what it hides"
    assert 'id="minAlignLen" min="10" max="200"' not in explorer_doc,         "the fixed 10-200 bp filter range must not come back"

    # Contig records from every method land on one row, so they must be packed
    # into lanes; drawn on top of each other the labels were unreadable.
    for needed in ("laneEnds", "laneCount", "laneH"):
        assert needed in explorer_doc, f"contig lane packing missing: {needed}"

    # The sidebar is a scrolling flex column. Without this its panels are
    # shrinkable, and the split/merge map collapsed to an 18px sliver.
    assert explorer_doc.count("flex: 0 0 auto") >= 2,         "sidebar panels must keep their natural height in the flex column"

    # The split/merge map is a graph of this sample's evidence, so it belongs
    # in the viewport column with the tracks, not among the sidebar controls.
    sidebar_start = explorer_doc.index('class="sidebar"')
    sidebar_end = explorer_doc.index('class="viewport"')
    assert "splitMergeCanvas" not in explorer_doc[sidebar_start:sidebar_end],         "the split/merge graph must not sit among the sidebar controls"
    assert "splitMergeCanvas" in explorer_doc[sidebar_end:],         "the split/merge graph must sit in the viewport column"

    # Block and feature detail is a hover tooltip, not a panel to dismiss.
    for needed in ("mousemove", "mouseleave", "placeTip", "hitTest"):
        assert needed in explorer_doc, f"hover tooltip missing: {needed}"
    assert "closeDetailsBtn" not in explorer_doc,         "a tooltip has nothing to close; the dismiss button must not return"
    assert "pointer-events: none" in explorer_doc,         "the tooltip must not intercept the pointer it follows"
    # The overlay was still dark: an rgba literal the palette pass did not reach.
    assert "rgba(21,30,43" not in explorer_doc, "dark tooltip ground remains"

    # The tracks take the surplus column height and the graph sizes to its own
    # rows: the graph had been absorbing the space, leaving the evidence thin.
    assert "preferredRow" in explorer_doc, "row height is not preference-driven"
    assert "clamp(rows * 30 + 30, 110, 260)" in explorer_doc,         "the split/merge graph must size to its rows, not absorb the column"
    assert "flex: 1 1 auto; position: relative" in explorer_doc,         "the plot must take the height the graph does not need"

    # Navigation works on both axes. The design shipped with horizontal zoom
    # only, no wheel handler and no drag: the reference interval could be
    # narrowed but the rows could not be scrolled or scaled at all.
    for needed in ("zoomY", "panY", "zoomBy", "panBy", "dragFrom",
                   "mousedown", "wheel", "contentH", "viewH"):
        assert needed in explorer_doc, f"two-axis navigation missing: {needed}"
    assert "canvas._vbar" in explorer_doc and "canvas._hbar" in explorer_doc,         "each scrollable axis must show how much is off screen"
    assert "state.zoomY = clamp" in explorer_doc or "zoomY: clamp" in explorer_doc         or "state.zoomY * factor" in explorer_doc, "zoom must act on the vertical axis too"

    # Contig records are mostly too narrow to label, so hovering one has to
    # report it.
    assert "showContigDetails" in explorer_doc, "contig tooltip missing"
    assert "canvas._contigs" in explorer_doc, "contig hit boxes are not recorded"
    assert "kind: 'contig'" in explorer_doc, "contigs are not hit-tested"

    # One explorer, not two. The adopted design and the analysis panels that
    # share its selection live in a single container under a single heading.
    # (the heading now carries an info icon before its closing tag, so match the opening tag and text)
    assert page.count("<h2>Reconstruction evidence explorer<") == 1,        "the evidence explorer heading must appear exactly once"
    start = page.index("id='pb-explorer-view'")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'python'))
    import report_layout   # the dashboard section ends where its own </section> does (the views are laid out in the story order)
    end = next(e for sid, a, e in report_layout.find_sections(page) if sid == "evidence-explorer")   # the explorer is its own section, listed with the plasmid maps
    container = page[start:end]
    assert "id='cohort-evidence-explorer'" in container,         "the analysis panels must sit inside the explorer container"
    for panel in ("vq-summary", "vq-agree", "vq-sankey", "vq-flow", "vq-compare",
                  "vq-dotplot", "vq-context"):
        assert panel in container, f"panel lost in the merge: {panel}"
    # The three the adopted explorer replaced stay as anchors but are not drawn.
    assert "['vq-tracks','vq-detail'].forEach" in page,         "the replaced track and detail panels must be hidden, not deleted"
    assert "'vq-q','vq-bed','vq-prev-ev'" in page,         "duplicated navigation controls must be hidden"
    assert "vq-back" in page, "selection history is not duplicated and must survive"

    # The explorer picks its own method and record, and shapes its own rows.
    # These lived only in the outer control row, which meant the explorer could
    # not focus a method at all.
    for needed in ("explorerTool", "explorerRecord", "trackHeight", "rowDensity",
                   "trackHeightValue", "rowDensityValue"):
        assert needed in explorer_doc, f"explorer control missing: {needed}"
    # Focus is a filter over the measured tracks, not a separate data path.
    assert "allToolTracks" in explorer_doc and "recordsForFocus" in explorer_doc,         "method and record focus must derive from the tracks actually present"
    assert "state.density" in explorer_doc, "density must drive the row gap"
    assert "const rowGap = state.density;" in explorer_doc,         "the row gap must be the density control, not a constant"
    assert "syncTrackHeightSlider" in explorer_doc,         "zooming must move the track-height slider, or the two disagree"
    # Focus chosen in the frame reaches the panels below it.
    assert "pbExplorerSelected" in page, "the explorer's focus is not sent to the report"
    assert "set('vq-tool',m.tool)" in page, "the shared tool selection does not follow"

    # Every control explains itself, and controls built later by other
    # fragments are described when they appear rather than raced with a timer.
    for needed in ("const HELP", "function describe()", "MutationObserver",
                   "'vq-base'", "'vq-protein-category'", "TAB_HELP"):
        assert needed in page, f"control help missing: {needed}"
    for needed in ("explorerTool:", "trackHeight:", "rowDensity:", "jumpInversion:",
                   "plasmidPur:"):
        assert needed in explorer_doc, f"explorer control help missing: {needed}"

    # The colour key sits with the tracks, not only in the sidebar.
    for needed in ("trackLegend", "SEGMENT_KEY", "CATEGORY_KEY", "renderTrackLegend"):
        assert needed in explorer_doc, f"inline track legend missing: {needed}"
    # It has to follow the colour mode: naming event colours while the bars are
    # an identity gradient would key something that is not on screen.
    assert "state.colorMode === 'event'" in explorer_doc,         "the legend must follow the colour mode"

    # One status palette. The design's bright accents must not leak back in.
    for stray in ("#4ade80", "#f87171", "#fbbf24", "#4a8cf7", "#22d3ee",
                  "#a78bfa", "#f472b6", "#fb923c"):
        assert stray not in explorer_doc, f"off-palette colour in the explorer: {stray}"
    for needed in ("#17805a", "#b3261e", "#a35c05", "#2563c9"):
        assert needed in explorer_doc, f"status palette colour missing: {needed}"

    # The "Legend and limits" block was removed: the glossary defines every
    # term where it is used, and both keys explain the colours in place.
    assert "Legend and limits" not in page,         "the retired legend-and-limits block must not return"

    # One glossary, rendered into the keys section and attached to every
    # occurrence of the term. A definition only on a reference page is not an
    # explanation: the reader meets the term in a column header.
    assert "pb-glossary" in page, "the glossary payload is not emitted"
    for term in ("Base F1", "Structural concordance", "Split", "Merge",
                 "Chromosomal contamination", "Purity"):
        assert term in page, f"glossary term missing: {term}"
    assert page.count("Why it matters") >= 18,         "every term must say why it matters, not only what it measures"
    assert "class='sortable glossary'" in page or "sortable glossary" in page,         "the keys section must render from the glossary"

    # Summary first: headline numbers, a graded report card, and where to look.
    assert page.index("<section id='summary'>") < page.index("<section id='metadata'>"),         "the summary must come first"
    for needed in ("sum-stat", "Report card", "grade-a", "Start here", "findings",
                   "Base F1 (40%)", "plasmid recall (25%)"):
        assert needed in page, f"summary affordance missing: {needed}"
    # The grade is an opinion, so its rule and its parts are both on screen.
    assert "not an acceptance threshold" in page, "the grade must not read as a verdict"
    assert "reweighted, never counted as zero" in page or "never counted as zero" in page,         "an unmeasured grade component must not be scored as zero"

    # Colour is never the only channel, and the palette can be swapped.
    for needed in ("pb-cvd", 'data-cvd="1"', "pb-print", "pbPalette"):
        assert needed in page, f"accessibility affordance missing: {needed}"
    assert "@media print" in page, "there is no printable form"
    assert ".pb-tab[hidden]{display:block!important}" in page,         "printing must expand every tab, or six of seven panes are lost"

    # Click-to-explain: one panel every chart speaks into, giving the reading
    # rather than repeating the fact the mark already carries.
    for needed in ("pb-explain", "window.pbExplain", "READINGS",
                   "vq-agree rect.agr", "vq-sankey path.lnk",
                   "vq-dotplot line.dpl", "vq-summary tbody tr"):
        assert needed in page, f"explain wiring missing: {needed}"
    for reading in ("shared support, not evidence of correctness",
                    "assembled into one unit", "not structural validation",
                    "Impure records"):
        assert reading in page, f"chart reading missing: {reading}"
    # SVG elements have no click() method, so keyboard activation dispatches.
    assert "dispatchEvent(new MouseEvent('click',{bubbles:true}))" in page,         "keyboard activation must dispatch, since SVG marks have no click()"
    # The embedded dashboard uses the same panel rather than its own popup.
    assert "pbExplain: true" in page, "the embedded charts do not use the shared panel"

    # Two methods on one band, with the intervals where they disagree.
    for needed in ("explorerOverlay", "overlayPair", "function divergence",
                   "differing intervals", "'differs'"):
        assert needed in explorer_doc, f"overlay affordance missing: {needed}"
    assert "sel.overlay" in explorer_doc, "the overlay has no state"
    # The overlay no longer refuses to act until a Tool is chosen: gating it
    # that way made a working control read as broken.
    assert "Pick a Tool first" not in explorer_doc,         "the overlay must not gate itself behind another control"
    # The divergence hues avoid the green/red pair the palette toggle exists for.
    assert "'#b25309'" in explorer_doc and "'#2563c9'" in explorer_doc,         "divergence must not be drawn in the green/red pair"

    # The candidate link is resolved from the file list the selection report
    # actually wrote. A filename convention went stale once and the link died.
    builder = open(os.path.join(ROOT, "python", "build_html_report.py"),
                   encoding="utf-8").read()
    assert 'report.get("copied_files")' in builder, (
        "the candidate FASTA must be resolved from the file list the selection "
        "report actually wrote; a filename convention went stale once and the "
        "download link silently died")

    # Section navigation is a real tab bar, in document order, covering every
    # section. The stylesheet targeted .nav while the markup emitted a bare
    # <nav>, so none of it applied.
    assert "<nav class='rpt-rail'" in page, "the view rail (python/report_layout.py) is missing"
    nav_start = page.index("<nav class='rpt-rail'")
    nav_html = page[nav_start:page.index("</nav>", nav_start)]
    nav_ids = re.findall(r"href='#([a-z-]+)'", nav_html)
    section_ids = re.findall(r"<section id='([a-z-]+)'", page)
    view_links = re.findall(r"href='#view-([a-z]+)'", nav_html)
    # The rail lists each view once and every section once, under its view; the views come in the story order and the sections follow the
    # document order (the page is laid out view by view, so the rail order IS the document order).
    section_links = [i for i in nav_ids if not i.startswith("view-")]
    assert sorted(section_links) == sorted(section_ids) and len(set(section_links)) == len(section_links), (
        "the navigation must link every section exactly once; "
        f"nav={section_links} sections={section_ids}")
    assert section_links == section_ids, "the rail must list the sections in document order"
    assert len(view_links) == len(set(view_links)) and view_links[0] == "overview", view_links
    assert "aria-current" in page, "the bar never says which section you are in"
    # The tracker is emitted inside a section, so it must wait for the rest.
    assert "DOMContentLoaded" in page,         "section tracking must be built after the document is parsed, not mid-page"

    # Sentence case, with the colon the programme name takes.
    assert "<title>PlasBench report:" in page, \
        "the document title must identify the named benchmark run"
    assert "<h1>PlasBench: A Reproducible, Evidence-Calibrated Benchmarking Framework for Plasmid Reconstruction Tools</h1>" in page

    # Every icon class the explorer uses must be able to draw. Eighteen had no
    # glyph in the vendored subset and rendered as nothing at all, including
    # three of the four structural-navigation buttons and both plasmid pagers.
    used = set(re.findall(r"fa-[a-z-]+", explorer_doc))
    subset = open(os.path.join(ROOT, "assets", "vendor", "fontawesome-subset.css"),
                  encoding="utf-8").read()
    for name in sorted(used):
        drawable = (name in subset) or (f".fas.{name}::before" in explorer_doc)
        assert drawable, f"icon {name} has no glyph and no fallback; it renders as nothing"

    # A structural jump has to say what it found and where, and mark it.
    for needed in ("state.highlight", "MEANING", "jcMismatch", "jump-readout",
                   "departures from the reference"):
        assert needed in explorer_doc, f"structural navigation affordance missing: {needed}"
    assert "button.disabled = counts[kind] === 0" in explorer_doc,         "a jump button with nothing to find must not look active"

    # The search belongs with the plasmid it searches, and the navigation card
    # only restated the viewport toolbar.
    assert explorer_doc.index('id="searchInput"') < explorer_doc.index('id="categoryChips"'),         "the search must sit in the plasmid overview, above the filters"
    assert '<i class="fas fa-arrows-alt-h"></i> Navigation' not in explorer_doc,         "the duplicated navigation card must not return"

    # The overlay is pickable on its own and its halves are hoverable.
    assert "if (sel.overlay && !sel.tool)" in explorer_doc,         "choosing an overlay alone must select a first method rather than do nothing"
    assert "canvas._segments = overlayBoxes" in explorer_doc,         "overlay halves must register hit boxes, or nothing in them can be hovered"

    # The legend selects as well as explains: a key that only names colours
    # leaves the reader scanning for the one it named.
    for needed in ("segmentFilter", "SEGMENT_KIND", "toggleSegmentType",
                   "legendClear", "syncCategoryChips", "aria-pressed"):
        assert needed in explorer_doc, f"legend filter affordance missing: {needed}"
    # The sidebar chips are the same filter and must not disagree with it.
    assert "if (typeof renderTrackLegend === 'function') renderTrackLegend();" in explorer_doc,         "the category chips must keep the legend in step"
    # Filtering hides nothing outright: the rest stays visible but quiet.
    assert "state.segmentFilter && !state.segmentFilter.has(seg.type)" in explorer_doc,         "a legend filter must dim the other types rather than remove them"

    # A pointer that can be dragged along the agreement track and says what is
    # under it, including which methods do not cover that position.
    for needed in ("agr-pointer", "agr-readout", "function supportAt",
                   "pointerdown", "getScreenCTM", "no cover"):
        assert needed in page, f"agreement pointer affordance missing: {needed}"
    assert "role','slider'" in page.replace('"', "'"),         "the pointer must expose itself as a slider"
    for key in ("ArrowLeft", "ArrowRight", "'Home'", "'End'"):
        assert key in page, f"agreement pointer keyboard step missing: {key}"
    # The reading is the point: a count alone does not say which method differs.
    assert "The methods disagree here" in page,         "the pointer must interpret disagreement, not just count it"

    # The sidebar key lists the same nine types as the key under the tracks.
    # Both are one control with two placements, rendered from one function and
    # sharing one state, so they cannot disagree about what is shown.
    assert "segmentLegend" in explorer_doc, "the sidebar key is not wired to the filter"
    assert "function renderSegmentKey" in explorer_doc,         "both keys must render from one function"
    assert '<span><span class="swatch" style="background:#17805a;"></span> Good</span>'         not in explorer_doc, "the sidebar key must not be inert spans again"
    # A filter by type implies the type vocabulary, whatever the bars are
    # coloured by, so the inline key shows the toggles either way.
    assert "state.colorMode === 'event' || state.segmentFilter" in explorer_doc,         "the inline key must show type toggles while a type filter is on"

    # The event lists are named, not built by appending an "s": that worked for
    # gaps, inversions and breakpoints and silently failed for mismatches, so
    # the button reported a count it could never step through.
    assert "const EVENT_KEY = { mismatch: 'mismatches'" in explorer_doc,         "structural jump lists must be looked up by name, not by concatenation"
    assert "STRUCTURAL_EVENTS[type + 's']" not in explorer_doc,         "the concatenated event key must not return"

    # Every method's records share the contig row, so its height follows the
    # lane count. Holding it to one method row squeezed ten lanes into five
    # pixels each and the record labels stopped drawing.
    assert "contigRowH" in explorer_doc, "the contig row does not size to its lanes"
    assert "laneH >= 10" in explorer_doc,         "a short lane must still carry its record id, at a smaller size"

    print("ALL VISUAL REPORT TESTS PASSED")


if __name__ == "__main__":
    main()
