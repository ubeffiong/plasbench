#!/usr/bin/env python3
"""
report_bins_view.py -- the Bins view of the HTML report (#bins): the per-bin biological check drawn from its tables, with a filterable matrix, a detail panel for
each bin (contig ring, copy-number strip, every check with its reason, the contigs), the rules against the truth, the thresholds, and the provenance.

  python/bin_scorecard.py, bin_scorecard_validation.py, bin_scorecard_calibrate.py   write the tables read here
  python/report_bin_charts.py                                                         the chart primitives (ring, strip, UpSet, slope, sweep)
  python/report_gs.py                                                                 the card, the evidence chip, the shared charts
  assets/report/bins_kit.html                                                         the browser kit: filters, sort, search, detail panel, URL state, exports
  config/bin_report_wiring.tsv                                                        every table and column and where this page shows it (a test keeps it complete)

Descriptive and uncalibrated: nothing here scores or ranks a tool, and no scorer, ranking or recommender reads it. A blank is "not measured", never zero; a flag asks for a
look and is never a verdict. The page opens from file:// and prints; the matrix table is the no-JavaScript view.

  sections(results_dir)            the report sections of the view (empty when no bin was checked)
  detail_island(results_dir)       {bin key: html of its detail panel}, within a size budget, most in need of a look first
  inject(page, results_dir, ...)   adds the sections before Recommendations (called by report_figures)
  FIGURE_SECTIONS                  the section ids this module adds

Standard library only.
"""
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_common as rc  # noqa: E402
import report_gs as gs  # noqa: E402
import report_bin_charts as bc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SECTION_ID = "bins"
SECTION_IDS = ["bins", "bins-truth", "bins-thresholds", "bins-provenance"]
FIGURE_SECTIONS = list(SECTION_IDS)
GROUP = "Bins"
ISLAND_BUDGET = 480_000            # bytes of embedded bin detail (the drawer data), outside any section's budget
SCHEMA_VERSION = 1                 # of the embedded detail island (config/bin_report_wiring.tsv names what each part holds)
CATS = [("replicon", "replicon_status", "Replicon"), ("mobility", "mobility_status", "Mobility"), ("maintenance", "maintenance_status", "Maintenance"),
        ("contamination", "contamination_status", "Chromosomal markers"), ("depth", "depth_status", "Copy number"), ("structure", "structure_status", "Structure")]
CAT_LABEL = {k: label for k, _, label in CATS}
SUMMARY_ORDER = ("suspect", "review", "not_assessed", "no_flags")
SUMMARY_WORD = {"no_flags": "no flags", "review": "review", "suspect": "suspect", "not_assessed": "not assessed"}
SUMMARY_COLOUR = {"suspect": "#b2182b", "review": "#b8860b", "no_flags": "#1b7837", "not_assessed": "#8a8a8a"}
ID_COLUMNS = ("sample", "tool", "bin_id")
esc = rc.esc


# ------------------------------------------------------------------------------------------------ small helpers
def key_of(row):
    """The identity of a bin across the tables: sample/tool/bin. Read back as one opaque string."""
    return "%s/%s/%s" % (row.get("sample", ""), row.get("tool", ""), row.get("bin_id", ""))


def circular_of(row):
    """{category: True} for the categories whose evidence the tool itself used (tool_uses_evidence = 'replicon=yes|mobility=no|...')."""
    out = {}
    for part in str(row.get("tool_uses_evidence", "")).split("|"):
        name, _, value = part.partition("=")
        if value.strip().lower() == "yes":
            out[name.strip()] = True
    return out


def status_of(row, column):
    return str(row.get(column, "") or "not_measured")


def flagged_categories(row):
    return [k for k, col, _ in CATS if status_of(row, col) in ("flag", "fail")]


def length_of(row):
    v = gs.num(row.get("length_bp"))
    return int(v) if v is not None else 0


def summary_of(row):
    s = str(row.get("summary", "") or "not_assessed")
    return s if s in SUMMARY_WORD else "not_assessed"


def contract_columns(table):
    """The columns of benchmark.<table>.tsv from config/table_contracts.tsv, so the table behind a chart lists every one of them (and a column appended later shows up here without an edit)."""
    import table_contracts
    got = table_contracts.load().get("benchmark.%s.tsv" % table)
    return list(got[1]) if got else []


def read_config_tsv(name):
    """Rows of config/<name> (comment lines starting with # skipped), or [] when absent."""
    path = os.path.join(HERE, "..", "config", name)
    try:
        with open(path, encoding="utf-8", newline="") as handle:
            lines = [ln.rstrip("\r\n") for ln in handle if ln.strip() and not ln.startswith("#")]
    except OSError:
        return []
    if not lines:
        return []
    head = lines[0].split("\t")
    return [dict(zip(head, ln.split("\t"))) for ln in lines[1:]]


def glyph_cell(status, circular=False, cat=""):
    word = bc.STATUS_WORD.get(status, status)
    badge = "<sup class='bn-circ' title='The tool used this evidence itself, so it does not independently support the bin.'>\u21bb</sup>" if circular else ""
    return ("<td class='bn-c bn-%s' data-cat='%s' data-v='%d'><span class='bn-glyph' aria-hidden='true'>%s</span> %s%s</td>" % (
        esc(status), esc(cat), {"fail": 3, "flag": 2, "ok": 1}.get(status, 0), bc.STATUS_GLYPH.get(status, "?"), esc(word), badge))


def sort_rows(rows):
    return sorted(rows, key=lambda r: (SUMMARY_ORDER.index(summary_of(r)), -length_of(r), key_of(r)))


class Data:
    """The tables of the view, read once."""

    def __init__(self, results_dir):
        self.ctx = gs.Ctx(results_dir)
        self.dir = results_dir
        self.bins = self.ctx.t("bin_scorecard")
        self.checks = self.ctx.t("bin_checks")
        self.contigs = self.ctx.t("bin_scorecard_contigs")
        self.features = self.ctx.t("bin_features")
        self.validation = self.ctx.t("bin_scorecard_validation")
        self.whatif = self.ctx.t("bin_scorecard_whatif")
        self.calibration = self.ctx.t("bin_scorecard_calibration")
        self.proposal = self.ctx.t("bin_scorecard_calibration_proposal")
        self.truth = self.ctx.t("bin_truth_outcomes")
        self.provenance = self.ctx.json("benchmark.bin_scorecard.provenance.json") or {}
        self.checks_by = defaultdict(list)
        for r in self.checks:
            self.checks_by[key_of(r)].append(r)
        self.contigs_by = defaultdict(list)
        for r in self.contigs:
            self.contigs_by[key_of(r)].append(r)
        self.features_by = defaultdict(list)
        for r in self.features:
            self.features_by[key_of(r)].append(r)
        self.ref_samples = {r.get("sample") for r in self.truth}
        self._island = None

    def island(self):
        """The embedded detail panels, built once: {bin key: html}."""
        if self._island is None:
            self._island = detail_island(self.dir, self)
        return self._island


# ------------------------------------------------------------------------------------------------ the detail panel of one bin
def rules_text(rules):
    """{category: 'parameter = value unit: meaning; ...'}, the text of the popover on a check's 'rules' link (the whole table is in the provenance section)."""
    out = {}
    for r in rules:
        out.setdefault(r.get("category", ""), []).append("%s = %s %s: %s" % (r.get("parameter", ""), r.get("value", ""), r.get("unit", ""), r.get("meaning", "")))
    return {k: " | ".join(v) for k, v in out.items()}


def checks_table(checks, rules_cats):
    if not checks:
        return "<p class='note'>No check rows were written for this bin.</p>"
    body = []
    for r in checks:
        status = str(r.get("status", "") or "not_measured")
        cat = str(r.get("category", ""))
        link = "<a href='#bn-rules-%s' title='%s'>rules</a>" % (esc(cat), esc(rules_cats[cat] if isinstance(rules_cats, dict) and rules_cats.get(cat) else "the rules of this category")) if cat in rules_cats else ""
        body.append("<tr><td>%s</td><td>%s</td><td class='bn-c bn-%s'>%s %s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            esc(CAT_LABEL.get(cat, cat)), esc(str(r.get("check", "")).replace("_", " ")), esc(status), bc.STATUS_GLYPH.get(status, "?"), esc(bc.STATUS_WORD.get(status, status)),
            esc(r.get("value", "")) or "<span class='rpt-missing' title='not measured'>\u2014</span>", esc(str(r.get("reason", "")).replace("_", " ")) or "\u2014",
            esc(r.get("evidence_source", "")), esc({"yes": "the tool used it", "no": "independent", "unknown": "unknown"}.get(str(r.get("tool_uses_evidence", "")).strip().lower(), r.get("tool_uses_evidence", "") or "unknown")), link))
    return ("<div class='panel'><table class='bn-checks'><thead><tr><th>Category</th><th>Check</th><th>Status</th><th>Value</th><th>Reason</th><th>Evidence</th><th>Tool's own evidence?</th><th>Rule</th></tr></thead>"
            "<tbody>%s</tbody></table></div>" % "".join(body))


def contig_table(contigs):
    if not contigs:
        return "<p class='note'>No per-contig rows were written for this bin.</p>"
    def cell(v, fmt=None):
        n = gs.num(v)
        if str(v).strip() == "" or n is None:
            return "<td><span class='rpt-missing' title='not measured'>\u2014</span></td>"
        return "<td>%s</td>" % (fmt % n if fmt else esc(v))
    body = []
    for r in sorted(contigs, key=lambda r: -(gs.num(r.get("length_bp")) or 0)):
        masked = str(r.get("repeat_masked", "")).strip().lower() in ("1", "true", "yes", "y")
        body.append("<tr data-key='%s'><td>%s</td>%s%s%s%s%s%s%s%s%s%s<td>%s</td></tr>" % (
            esc(r.get("contig", "")), esc(r.get("contig", "")), cell(r.get("length_bp"), "%d"), cell(r.get("depth"), "%.1f"), cell(r.get("copy_number"), "%.2f"), cell(r.get("depth_source")),
            cell(r.get("low_mapq_share"), "%.2f"), cell(r.get("discordant_share"), "%.3f"), cell(r.get("low_window_share"), "%.3f"), cell(r.get("is_loci"), "%d"),
            cell(r.get("rrna_hits"), "%d"), cell(r.get("core_marker_hits"), "%d"), "yes" if masked else ""))
    return ("<div class='panel'><table class='bn-contigs'><thead><tr><th>Contig</th><th>Length (bp)</th><th>Depth</th><th>Copy number</th><th>Depth source</th><th>Multi-mapped share</th><th>Discordant pairs</th><th>Low-depth windows</th><th>IS loci</th><th>rRNA</th><th>Markers</th><th>Repeat-masked</th></tr></thead>"
            "<tbody>%s</tbody></table></div>" % "".join(body))


def detail_html(row, checks, contigs, rules_cats, features=None, data_has_features=False):
    """The detail panel of one bin: header, ring, strip, every check with its reason, the contigs."""
    summary = summary_of(row)
    centre = ("%s" % row.get("bin_id", ""), "{:,} bp".format(length_of(row)))
    ring = bc.ring_chart(contigs, "Contigs of %s" % row.get("bin_id", ""), centre)
    strip = bc.strip_chart(contigs, row.get("median_cn"), row.get("cn_mad"), "Copy number of the contigs of %s" % row.get("bin_id", ""))
    circ = circular_of(row)
    head = ("<h3>%s <span class='bn-sum' style='background:%s'>%s</span></h3><p class='note'>%s \u00b7 isolate %s \u00b7 %s bp in %s contig(s)%s. Descriptive and uncalibrated: a flag asks for a look and is never a verdict.</p>" % (
        esc(row.get("bin_id", "")), SUMMARY_COLOUR[summary], esc(SUMMARY_WORD[summary]), esc(row.get("tool", "")), esc(row.get("sample", "")), "{:,}".format(length_of(row)),
        esc(row.get("n_contigs", "?")), (" \u00b7 the tool used its own evidence for: %s" % esc(", ".join(CAT_LABEL.get(c, c) for c in circ))) if circ else ""))
    facts = []
    for label, col in (("Replicons", "rep_names"), ("Replicon count", "rep_count"), ("Conflicting replicons", "rep_conflict"), ("Mobility class", "mobility_class"), ("Relaxase", "relaxase"), ("Mate-pair formation", "mpf"),
                       ("oriT", "orit"), ("Size does not match mobility", "size_mobility_mismatch"), ("Maintenance genes", "maintenance_genes"), ("rRNA hits", "rrna_hits"), ("Single-copy marker hits", "core_marker_hits"),
                       ("Contamination flag", "contamination_flag"), ("Median copy number", "median_cn"), ("Copy-number MAD", "cn_mad"), ("Depth split ratio", "depth_split_ratio"),
                       ("Repeat-masked contigs", "repeat_masked_contigs"), ("Depth source", "depth_source"), ("Graph closed", "graph_closed"), ("GC difference to chromosome", "gc_difference"),
                       ("Discordant read-pair share", "discordant_share"), ("Low-depth window share", "low_window_share"), ("k-mers collapsed", "kmer_collapsed_fraction"), ("k-mers in excess", "kmer_excess_fraction"),
                       ("Checks measured", "checks_measured")):
        v = str(row.get(col, "")).strip()
        facts.append("<li><b>%s</b> %s</li>" % (esc(label), esc(v) if v else "<span class='rpt-missing' title='not measured'>not measured</span>"))
    figs = ""
    figs += "<figure class='bn-fig'>%s</figure>" % ring.svg if ring.svg else "<p class='note'>%s</p>" % esc(ring.note)
    figs += "<figure class='bn-fig'>%s%s</figure>" % (strip.svg, ("<p class='note'>%d contig(s) without a copy number are not drawn (a blank is not a zero).</p>" % strip.omitted) if strip.omitted and strip.svg else "") if strip.svg else "<p class='note'>%s</p>" % esc(strip.note)
    fmap = bc.feature_map(features or [], contigs, row.get("graph_closed", ""), "Features of %s" % row.get("bin_id", ""))
    if fmap.svg:
        figs += "<figure class='bn-fig'>%s<p class='note'>Where the annotated features lie%s. %d feature(s) without a position are not drawn. Maintenance genes come from a protein table without positions and are not on this map.</p></figure>" % (
            fmap.svg, " (a circle, because the assembly graph closes this bin)" if str(row.get("graph_closed", "")).strip().lower() == "yes" else " (contigs laid end to end; a boundary is not a join)", fmap.omitted)
    elif data_has_features:
        figs += "<p class='note'>%s</p>" % esc(fmap.note)
    compat = {(r.get("kind", ""), r.get("type_a", ""), r.get("type_b", "")) for r in read_config_tsv("replicon_compatibility.tsv")}
    net = bc.replicon_network([n for n in str(row.get("rep_names", "")).split(";")], compat, "Replicons of %s" % row.get("bin_id", ""))
    if net.svg:
        figs += "<figure class='bn-fig'>%s<p class='note'>An edge is a pair of replicons in this bin. Green: listed as found together. Red: two alleles of one type that are not listed. Grey dashed: not in the table of known pairs, so unverified (never treated as compatible).</p></figure>" % net.svg
    return (head + "<div class='bn-figs'>%s</div><ul class='bn-facts'>%s</ul><h4>Every check, with its reason</h4>%s<h4>Contigs</h4>%s" % (
        figs, "".join(facts), checks_table(checks, rules_cats), contig_table(contigs)))


def detail_island(results_dir, data=None):
    """{bin key: detail html} within ISLAND_BUDGET, the bins that most need a look first. Also the count of bins that did not fit."""
    data = data or Data(results_dir)
    rules_cats = rules_text(read_config_tsv("bin_scorecard_rules.tsv"))
    out, used = {}, 0
    for row in sort_rows(data.bins):
        k = key_of(row)
        html_ = detail_html(row, data.checks_by.get(k, []), data.contigs_by.get(k, []), rules_cats, data.features_by.get(k, []), bool(data.features))
        if used + len(html_) > ISLAND_BUDGET:
            continue
        out[k] = html_
        used += len(html_)
    return out


# ------------------------------------------------------------------------------------------------ the overview section
# (short name used by the page's script, column of benchmark.bin_scorecard.tsv): the numbers the linked charts draw. A blank stays blank and is never read as zero.
FEATURES = (("len", "length_bp"), ("rc", "rep_count"), ("cn", "median_cn"), ("mad", "cn_mad"), ("gc", "gc_difference"), ("disc", "discordant_share"), ("low", "low_window_share"))


def matrix_row(r, ref_samples):
    k = key_of(r)
    flags = flagged_categories(r)
    circ = circular_of(r)
    flags_ind = [c for c in flags if c not in circ]
    cells = []
    for cat, col, _ in CATS:
        cells.append(glyph_cell(status_of(r, col), circ.get(cat, False), cat))
    summary = summary_of(r)
    flagkey = " + ".join(CAT_LABEL[c] for c, _, _ in CATS if c in flags)
    nums = " ".join("data-f%s='%s'" % (a, ("%.6g" % n) if (n := gs.num(r.get(c))) is not None else "") for a, c in FEATURES)
    return ("<tr class='bn-row' tabindex='0' data-key='%s' data-sample='%s' data-tool='%s' data-summary='%s' data-flags='%s' data-flagsind='%s' data-circ='%s' data-flagkey='%s' data-len='%d' data-ref='%d' %s>"
            "<td data-v='%s'>%s</td><td data-v='%s'>%s</td><td data-v='%s'>%s</td><td class='bn-num' data-v='%d'>%s</td><td>%s</td>%s<td class='bn-s bn-s-%s' data-v='%d'>%s</td></tr>" % (
                esc(k), esc(r.get("sample", "")), esc(r.get("tool", "")), esc(summary), esc(" ".join(flags)), esc(" ".join(flags_ind)), esc(" ".join(circ)), esc(flagkey), length_of(r), 1 if r.get("sample") in ref_samples else 0, nums,
                esc(r.get("tool", "")), esc(r.get("tool", "")), esc(r.get("sample", "")), esc(r.get("sample", "")), esc(r.get("bin_id", "")), esc(r.get("bin_id", "")), length_of(r), "{:,}".format(length_of(r)),
                esc(r.get("rep_names", "")) or "\u2014", "".join(cells), esc(summary), 3 - SUMMARY_ORDER.index(summary), esc(SUMMARY_WORD[summary])))


def embedded_note(data):
    """Says how many bins have a detail panel in the page (the rest are in the table files)."""
    have, total = len(data.island()), len(data.bins)
    if have >= total:
        return "Every bin has a detail panel (click its row)."
    return ("Detail panels are embedded for %d of %d bins (those that most need a look first, within a %d kB budget); the rest are in benchmark.bin_scorecard.tsv, benchmark.bin_checks.tsv and "
            "benchmark.bin_scorecard_contigs.tsv." % (have, total, ISLAND_BUDGET // 1000))


def matrix_card(data, cap):
    rows = sort_rows(data.bins)
    shown = rows[:cap]
    head = ("<thead><tr><th data-sort='text'>Tool</th><th data-sort='text'>Isolate</th><th data-sort='text'>Bin</th><th data-sort='num'>Length (bp)</th><th>Replicons</th>%s<th data-sort='num'>Summary</th></tr></thead>" %
            "".join("<th data-sort='num'>%s</th>" % esc(label) for _, _, label in CATS))
    body = "<tbody id='bn-body'>%s</tbody>" % "".join(matrix_row(r, data.ref_samples) for r in shown)
    more = ("<p class='note'>The matrix lists %d of %d bins (the ones that most need a look first); benchmark.bin_scorecard.tsv has all of them.</p>" % (len(shown), len(rows))) if len(rows) > len(shown) else ""
    kept = rows[:gs.CARD_ROW_CAP * 3]
    if len(kept) < len(rows):
        more += "<p class='note'>The CSV button saves the first %d of %d bins; benchmark.bin_scorecard.tsv has all of them.</p>" % (len(kept), len(rows))
    payload = json.dumps(kept, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    return ("<article class='gs-card' id='gs-bins_matrix' data-figure='bins_matrix' data-sources='bin_scorecard'><header><h3>Does each predicted bin make biological sense?</h3>%s</header>"
            "<p class='note'>Each cell is <b>ok</b>, a <b>flag</b> (look at it), a <b>FAIL</b> (a chimera or contamination candidate) or <b>not measured</b> (never read it as ok). "
            "\u21bb marks evidence the tool used itself. Click a row for its detail; click a column title to sort.</p>"
            "<div class='panel bn-scroll'><table class='bn-matrix'><caption class='bn-sr'>Predicted plasmid bins and the status of each check</caption>%s%s</table></div>%s<p class='note'>%s</p>"
            "<script type='application/json' class='gs-data' data-figure='bins_matrix'>%s</script>"
            "<div class='gs-exports' role='group' aria-label='Export the bin table'><button type='button' data-gs-export='csv'>CSV</button></div></article>" % (
                gs.evidence_chip(["bin_scorecard"], "bin_scorecard.py", "bin-scorecard"), head, body, more, esc(embedded_note(data)), payload))


def filter_bar(data):
    def opts(values, all_label):
        return "<option value=''>%s</option>%s" % (esc(all_label), "".join("<option value='%s'>%s</option>" % (esc(v), esc(v)) for v in sorted(set(values)) if v))
    cats = "".join("<option value='%s'>%s</option>" % (k, esc(label)) for k, _, label in CATS)
    return ("<div class='gs-bar bn-bar' id='bn-bar' hidden role='search' aria-label='Filter the bins'>"
            "<label>Isolate <select id='bn-sample'>%s</select></label><label>Tool <select id='bn-tool'>%s</select></label>"
            "<label>Summary <select id='bn-summary'><option value=''>all</option><option value='flagged'>review or suspect</option><option value='suspect'>suspect</option>"
            "<option value='review'>review</option><option value='no_flags'>no flags</option><option value='not_assessed'>not assessed</option></select></label>"
            "<label>Flagged in <select id='bn-cat'><option value=''>any</option>%s</select></label>"
            "<label>Length <select id='bn-band'><option value=''>any</option><option value='small'>under 15 kb</option><option value='mid'>15 to 50 kb</option><option value='large'>50 kb and over</option></select></label>"
            "<label><input type='checkbox' id='bn-indep'> independent evidence only</label>%s"
            "<label>Search <input type='search' id='bn-q' placeholder='bin, contig, replicon'></label><button type='button' id='bn-clear'>Show all</button><button type='button' id='bn-pack'>Figure pack (zip)</button>"
            "<span id='bn-count' class='bn-count' aria-live='polite'></span></div>" % (
                opts([r.get("sample", "") for r in data.bins], "all"), opts([r.get("tool", "") for r in data.bins], "all"), cats,
                "<label><input type='checkbox' id='bn-ref'> isolates with a reference only</label>" if data.ref_samples else ""))


def status_by_tool_rows(bins):
    out = []
    for tool in sorted({r.get("tool", "") for r in bins}):
        sub = [r for r in bins if r.get("tool", "") == tool]
        for cat, col, label in CATS:
            counts = Counter(status_of(r, col) for r in sub)
            out.append({"tool": tool, "category": label, "label": "%s \u00b7 %s" % (tool, label), "ok": counts["ok"], "flag": counts["flag"], "fail": counts["fail"], "not_measured": counts["not_measured"]})
    return out


def overview_cards(data):
    cards = []
    sets = [label for _, _, label in CATS]
    flagsets = [{CAT_LABEL[c] for c in flagged_categories(r)} for r in data.bins if any(status_of(r, col) != "not_measured" for _, col, _ in CATS)]
    n_flagged = sum(1 for s in flagsets if s)
    cards.append(gs.card("bins_flag_sets", "Which flags occur together", bc.upset_chart(flagsets, sets, "Flags that occur together"), ["bin_scorecard"],
                         ["flags", "bins"], "bin_scorecard.py", "bin-scorecard",
                         how="Bars count the bins with exactly that combination of flags (%d of %d measured bins carry at least one). Click a bar to filter the table above to it." % (n_flagged, len(flagsets))))
    rows = status_by_tool_rows(data.bins)
    parts = [("ok", "ok", "#1b7837"), ("flag", "flag", "#e6ab02"), ("fail", "FAIL", "#b2182b"), ("not_measured", "not measured", "#bdbdbd")]
    cards.append(gs.card("bins_status_by_tool", "Status of each check, by tool", gs.stack_chart(rows, "label", parts, "Status of each check by tool", tool_key="tool"), ["bin_scorecard"],
                         ["tool", "category", "ok", "flag", "fail", "not_measured"], "bin_scorecard.py", "bin-scorecard", how="Bars are shares of that tool's bins; grey is not measured, never counted as ok."))
    classes = sorted({str(r.get("mobility_class", "")).strip() or "not measured" for r in data.bins})
    palette = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#bdbdbd"]
    mix = []
    for tool in sorted({r.get("tool", "") for r in data.bins}):
        counts = Counter((str(r.get("mobility_class", "")).strip() or "not measured") for r in data.bins if r.get("tool", "") == tool)
        mix.append(dict({"tool": tool}, **{c: counts[c] for c in classes}))
    cards.append(gs.card("bins_mobility_mix", "Mobility class of the bins, by tool", gs.stack_chart(mix, "tool", [(c, c, palette[i % len(palette)]) for i, c in enumerate(classes)], "Mobility class by tool", tool_key="tool"),
                         ["bin_scorecard"], ["tool"] + classes, "bin_scorecard.py", "bin-scorecard", how="Conjugative, mobilizable or non-mobilizable from MOB-typer; blank means the caller did not run."))
    cards.append(gs.card("bins_gc_depth", "GC difference against copy number", gs.scatter_chart(data.bins, "gc_difference", "median_cn", label="bin_id", size="length_bp", group="summary",
                                                                                                title="GC difference and copy number of each bin", xlabel="GC difference to the chromosome estimate", ylabel="median copy number", tool_key="tool"),
                         ["bin_scorecard"], ["sample", "tool", "bin_id", "length_bp", "gc_difference", "median_cn", "summary"], "bin_scorecard.py", "bin-scorecard",
                         how="Descriptive only: plasmid GC usually differs from the chromosome, so no threshold is drawn until the truth validation shows one separates the classes."))
    return cards


def kpis(data):
    n = len(data.bins)
    counts = Counter(summary_of(r) for r in data.bins)
    def share(k):
        return "%d (%.0f%%)" % (counts[k], 100.0 * counts[k] / n) if n else "\u2014"
    nm = sum(1 for r in data.bins if all(status_of(r, col) == "not_measured" for _, col, _ in CATS))
    return gs.kpi_strip([("bins", "{:,}".format(n), "%d isolate(s), %d tool(s)" % (len({r.get("sample") for r in data.bins}), len({r.get("tool") for r in data.bins}))),
                         ("suspect", share("suspect"), "a chimera or contamination candidate"), ("review", share("review"), "worth a look"), ("no flags", share("no_flags"), "not a verdict"),
                         ("not assessed", share("not_assessed"), "%d bin(s) with no check measured" % nm), ("rules", "uncalibrated", "see Thresholds and Provenance")])


STYLE = """
.bn-explore{margin:12px 0}.bn-xp{margin:10px 0}.bn-xp svg{max-width:100%;height:auto}.bn-xp-plot text{font:10px Arial,sans-serif}.bn-axis-brush{fill:#0072B2;fill-opacity:.18;stroke:#0072B2}.bn-pc-line{fill:none;stroke-width:1.1;opacity:.55}.bn-cmp{border-collapse:collapse;font:12px Arial,sans-serif}.bn-cmp th,.bn-cmp td{border:1px solid #e3e8e4;padding:3px 8px;text-align:left}@media print{#bn-brush-clear,.bn-pin{display:none}}
.bn-badge{display:inline-block;margin-left:8px;font:bold 11px Arial,sans-serif;padding:2px 9px;border-radius:12px;background:#f6ead1;border:2px solid #a35c05;color:#765000}
.bn-bar select,.bn-bar input[type=search]{font:12px Arial,sans-serif;padding:2px 4px}.bn-count{margin-left:auto;font-weight:bold}
.bn-scroll{max-height:560px;overflow:auto}.bn-matrix{border-collapse:collapse;width:100%;font:12px Arial,sans-serif}
.bn-matrix th{position:sticky;top:0;background:#eef3f0;padding:5px 7px;border-bottom:2px solid #8aa196;text-align:left;cursor:pointer;white-space:nowrap}
.bn-matrix td{padding:4px 7px;border-bottom:1px solid #e3e8e4;white-space:nowrap}.bn-row{cursor:pointer}.bn-row:hover,.bn-row:focus{background:#f0f6f2;outline:none}.bn-row.bn-sel{background:#e3eefb}
.bn-row:focus-visible{outline:2px solid #0072B2}.bn-num{text-align:right}.bn-glyph{font-weight:bold}
.bn-ok{color:#1b7837}.bn-flag{color:#8a6500;background:#fdf6df}.bn-fail{color:#b2182b;background:#fbe5e3;font-weight:bold}.bn-not_measured{color:#6b6b6b;background:repeating-linear-gradient(45deg,#f6f6f6,#f6f6f6 4px,#ececec 4px,#ececec 8px)}
.bn-off{opacity:.35;text-decoration:line-through}.bn-circ{margin-left:2px;color:#6a3d9a;font-weight:bold}
.bn-s-3{color:#b2182b;font-weight:bold}.bn-s-2{color:#8a6500;font-weight:bold}.bn-s-1{color:#6b6b6b}.bn-s-0{color:#1b7837}
.bn-sr{position:absolute;left:-9999px}
.bn-drawer{border:2px solid #4a6fb0;border-radius:8px;padding:12px 14px;margin:14px 0;background:#fcfdff;position:relative}.bn-drawer[hidden]{display:none}
.bn-close{position:absolute;right:10px;top:10px;font:12px Arial,sans-serif;padding:3px 10px;border:1px solid #8aa196;border-radius:4px;background:#f4f7f5;cursor:pointer}
.bn-sum{font:bold 11px Arial,sans-serif;color:#fff;padding:2px 8px;border-radius:10px;vertical-align:middle}
.bn-figs{display:flex;flex-wrap:wrap;gap:16px}.bn-fig{margin:0;flex:1 1 380px;min-width:300px}.bn-facts{columns:2 260px;list-style:none;padding:0;font:12px Arial,sans-serif}.bn-facts li{margin:2px 0}.bn-facts b{display:inline-block;min-width:170px}
.bn-checks td,.bn-contigs td{font:12px Arial,sans-serif;padding:3px 6px;border-bottom:1px solid #e3e8e4}
.gs-hot{outline:2px solid #D55E00}tr.gs-hot{background:#fff1e0}
.bn-slide{margin:8px 0}.bn-slide input[type=range]{width:min(420px,90%)}
@media print{.bn-bar,.bn-close{display:none}.bn-scroll{max-height:none;overflow:visible}.bn-drawer[hidden]{display:none}}
"""


def explore_panel():
    """The linked charts, drawn by the page's script from the rows of the matrix above (bins_explore.html): brushing an axis or a rectangle hides the other rows everywhere. Hidden without JavaScript."""
    def box(i, title, note=""):
        return "<div class='bn-xp' id='%s'><h4>%s</h4><div class='bn-xp-plot' role='img' aria-label='%s'></div>%s</div>" % (i, esc(title), esc(title), ("<p class='note'>%s</p>" % note) if note else "")
    return ("<div id='bn-explore' class='bn-explore' hidden><h3>Explore the bins</h3>"
            "<p class='note'>These charts are drawn from the rows of the table above and follow its filters. Drag on an axis or inside the scatter to keep only bins in that range; click an axis or press Clear brush to release it. "
            "A bin with no value for an axis is left out of that range and its line has a gap: a blank is never a zero. Nothing here is a score.</p>"
            "<p><button type='button' id='bn-brush-clear'>Clear brush</button> <span id='bn-brush-note' class='note'></span></p>"
            + box("bn-xp-pc", "Parallel coordinates of the bins", "One line per bin; colour is the summary. The table above has the same rows.")
            + box("bn-xp-sc", "GC difference against median copy number", "Drag a rectangle to brush both axes.")
            + box("bn-xp-rl", "Copy number of the bins, by tool", "A smoothed density of each tool's median copy number (log2 axis) over the bins shown; a tool with fewer than two bins shows dots.")
            + box("bn-xp-tm", "Bases in the bins, by tool and summary", "Area is the bases of the bins shown. Click a block to filter the table to that tool and summary.")
            + box("bn-xp-sm", "Across the bins shown", "Flagged share by size band, how often each check is flagged, and the spread of copy-number MAD by size band.")
            + "<div id='bn-compare' class='bn-compare'><h4>Compare bins</h4><p class='note'>Open a bin and press Pin to compare up to four side by side.</p><div class='bn-xp-plot'></div></div></div>")


def overview_section(data, cap):
    lead = ("For every bin a tool predicted: does its content make sense for a self-replicating plasmid, and do its contigs belong together? Six checks per bin "
            "(replicon, mobility, maintenance genes, chromosomal markers, copy number against the chromosome, structure).<span class='bn-badge' title='The thresholds are the maintainer&#39;s checklist numbers, not fitted'>experimental \u00b7 uncalibrated rules</span> "
            "<strong>Nothing here is a score or a rank, and no score, ranking or recommendation reads it.</strong> A flag asks for a look and is never a verdict; \u201cno flags\u201d does not mean correct.")
    body = (str(kpis(data)) + filter_bar(data) + matrix_card(data, cap) +
            "<div id='bn-drawer' class='bn-drawer' hidden aria-live='polite'></div>" +
            explore_panel() +
            "<h3>Across all bins</h3><div class='gs-grid'>%s</div>" % "".join(overview_cards(data)))
    return rc.section(SECTION_ID, "Bins: do the predicted plasmid bins make biological sense?", lead, rc.Raw(body), group=GROUP)


# ------------------------------------------------------------------------------------------------ rules against the truth
def sweep_at(rows, value):
    """The stored sweep row nearest to `value` (the Python twin of the slider: it re-reads a stored row and recomputes nothing); None when there is none."""
    best = None
    for r in rows:
        c = gs.num(r.get("candidate"))
        if c is None:
            continue
        if best is None or abs(c - value) < abs(best[0] - value):
            best = (c, r)
    return best[1] if best else None


def truth_section(data):
    if not data.truth and not data.validation:
        return rc.section("bins-truth", "Bins: how the checks behave against the truth", "No isolate in this run has a reference, so there is nothing to set the checks against. "
                          "Run with isolates that have a reference (see the Evidence section of the README).", rc.Raw(str(rc.not_run("needs isolates with a reference genome"))), group=GROUP)
    cards = []
    allband = [r for r in data.validation if r.get("size_band") in ("all", "")]
    tagged = gs.tag(allband, "_label", "rule", "predicts")
    for fid, title, col, lo, hi in (("bins_rule_sensitivity", "Does a flag catch a wrong bin? (sensitivity)", "sensitivity", "sensitivity_low", "sensitivity_high"),
                                    ("bins_rule_specificity", "Does a clean bin stay unflagged? (specificity)", "specificity", "specificity_low", "specificity_high"),
                                    ("bins_rule_ppv", "When a flag is raised, is the bin wrong? (positive predictive value)", "ppv", "ppv_low", "ppv_high")):
        cards.append(gs.card(fid, title, gs.range_chart(tagged, "_label", point=col, lo=lo, hi=hi, title=title, xlabel="share", domain=(0, 1)), ["bin_scorecard_validation"],
                             contract_columns("bin_scorecard_validation"), "bin_scorecard_validation.py", "bin-scorecard-validation",
                             how="Intervals are resampled over isolates; a rule with too few isolates or bins has no point and is listed in the table with its reason, not drawn."))
    summary = {key_of(r): summary_of(r) for r in data.bins}
    flows = defaultdict(float)
    for r in data.truth:
        k = key_of(r)
        if k in summary:
            flows[(SUMMARY_WORD[summary[k]], {"clean": "clean", "merged": "two plasmids in one bin", "contaminated": "chromosome in the bin"}.get(r.get("outcome", ""), r.get("outcome", "")))] += gs.num(r.get("length_bp")) or 0
    links = [(a, b, w, "%s -> %s: %s bp" % (a, b, "{:,}".format(int(w)))) for (a, b), w in sorted(flows.items())]
    cards.append(gs.card("bins_summary_to_truth", "From the check summary to what the bin really is", gs.alluvial_chart(links, "Check summary to truth outcome", "check summary", "truth outcome"), ["bin_scorecard", "bin_truth_outcomes"],
                         contract_columns("bin_truth_outcomes"), "bin_scorecard_validation.py", "bin-scorecard-validation", source_rows=data.truth,
                         how="Ribbons are bases. A good screen sends 'suspect' to merged or contaminated and 'no flags' to clean; it does not have to. Rows whose truth was labelled with the same markers are marked marker_labelled_truth."))
    pooled = [r for r in data.whatif if r.get("sample") == "ALL"]
    for name in sorted({r.get("filter", "") for r in pooled})[:2]:
        pairs = []
        for r in pooled:
            if r.get("filter") != name:
                continue
            for meas in ("precision", "recall", "f1"):
                pairs.append({"label": "%s \u00b7 %s" % (r.get("tool", ""), meas), "tool": r.get("tool", ""), "before": r.get("%s_before" % meas), "after": r.get("%s_after" % meas),
                              "tip": "%s %s: %s -> %s (approximate, derived; not the scorer's figure)" % (r.get("tool", ""), meas, r.get("%s_before" % meas), r.get("%s_after" % meas))})
        cards.append(gs.card("bins_whatif_" + name, "What if the %s bins were left out? (%s)" % (name.replace("_", " "), "approximate"),
                             bc.slope_chart(pairs, "Precision, recall and F1 with the flagged bins left out", "all bins", "bins in '%s' left out" % name.replace("_", " ")), ["bin_scorecard_whatif"],
                             contract_columns("bin_scorecard_whatif"),
                             "bin_scorecard_validation.py", "bin-scorecard-validation", source_rows=[r for r in pooled if r.get("filter") == name],
                             how="Derived and approximate, pooled over isolates; the headline scores are unchanged. A tool is not better because we left bins out; this shows what the flags would have removed."))
    return rc.section("bins-truth", "Bins: how the checks behave against the truth", "Only isolates that have a reference. The reference is read after the checks; it changes no check and no score. "
                      "Replicon and mobility rules are judged on truth that is not labelled by the same markers where the table says so.", rc.Raw("<div class='gs-grid'>%s</div>" % "".join(cards)), group=GROUP)


# ------------------------------------------------------------------------------------------------ thresholds
def threshold_section(data):
    if not data.calibration:
        return rc.section("bins-thresholds", "Bins: where each threshold sits", "A sweep of every numeric threshold needs isolates with a reference.", rc.Raw(str(rc.not_run("no calibration table: needs isolates with a reference"))), group=GROUP)
    proposals = {r.get("parameter"): r for r in data.proposal}
    by = defaultdict(list)
    for r in data.calibration:
        by[(r.get("parameter", ""), r.get("predicts", ""))].append(r)
    cards, slid = [], 0
    for (param, predicts), rows in sorted(by.items())[:8]:
        prop = proposals.get(param, {})
        cur = next((r.get("candidate") for r in rows if str(r.get("is_current", "")) in ("1", "true", "yes")), prop.get("current"))
        chart = bc.sweep_chart(rows, cur, prop.get("suggested"), "%s (predicts %s)" % (param, predicts), param)
        note = "A proposal only: the rules table is never changed. %s" % esc(prop.get("note", "")) if prop else "No proposal row for this threshold."
        cand_rows = sorted([r for r in rows if gs.num(r.get("candidate")) is not None], key=lambda r: gs.num(r.get("candidate")))
        slider = ""
        if chart.svg and len(cand_rows) > 1:
            slid += 1
            data_attr = json.dumps([{k: r.get(k, "") for k in ("candidate", "sensitivity", "specificity", "youden_j", "is_current")} for r in cand_rows], separators=(",", ":")).replace("'", "&#39;")
            slider = ("<div class='bn-slide'><label>Candidate value <input type='range' class='bn-slider' min='0' max='%d' step='1' value='0' data-sweep='%s' data-out='bn-out-%d' aria-label='Candidate value of %s'></label>"
                      "<output id='bn-out-%d' aria-live='polite'></output><p class='note'>The slider reads a stored row of the sweep; nothing is recomputed and nothing is saved.</p></div>" % (
                          len(cand_rows) - 1, data_attr, slid, esc(param), slid))
        cards.append(gs.card("bins_sweep_%s_%s" % (param, predicts), "%s: sensitivity and specificity at each candidate" % param.replace("_", " "), chart, ["bin_scorecard_calibration"],
                             contract_columns("bin_scorecard_calibration"), "bin_scorecard_calibrate.py", "bin-scorecard-calibrate",
                             how=note, source_rows=rows).replace("<div class='gs-exports'", slider + "<div class='gs-exports'", 1))
    cols = contract_columns("bin_scorecard_calibration_proposal")
    table = ("<h3>A proposal for each threshold</h3><p class='note'>A proposal only: the rules table is never changed. A status of too_few or no_data says why no value is suggested.</p>" +
             str(rc.panel(cols, [[r.get(c, "") for c in cols] for r in data.proposal], "No proposal rows were written.", sortable=True)))
    return rc.section("bins-thresholds", "Bins: where each threshold sits", "Each numeric threshold swept over the values this cohort produced. A curve to read, not a setting: the cohort that suggests a value also judges it, "
                      "so check a proposal on other isolates before using it. The rules table is never changed by this page.", rc.Raw("<div class='gs-grid'>%s</div>%s" % ("".join(cards), table)), group=GROUP)


# ------------------------------------------------------------------------------------------------ provenance
def provenance_section(data):
    p = data.provenance
    versions = p.get("tool_versions") or {}
    vrows = [[esc(n), esc(v.get("version", "") or "unreported"), esc(v.get("database", "") or ""), esc(v.get("status", "") or "")] for n, v in sorted(versions.items())] if isinstance(versions, dict) else []
    hashes = [["bin_scorecard_rules.tsv", p.get("rules_sha256", "")], ["replicon_compatibility.tsv", p.get("replicon_compatibility_sha256", "")], ["replicon_cooccurrence.tsv", p.get("replicon_cooccurrence_sha256", "")]]
    rules = read_config_tsv("bin_scorecard_rules.tsv")
    cats = []
    for r in rules:
        if r.get("category") not in cats:
            cats.append(r.get("category"))
    rule_html = "".join("<h4 id='bn-rules-%s'>%s</h4>%s" % (esc(c), esc(c), rc.panel(["Parameter", "Value", "Unit", "Meaning"], [[r.get("parameter", ""), r.get("value", ""), r.get("unit", ""), r.get("meaning", "")] for r in rules if r.get("category") == c], sortable=False)) for c in cats)
    compat = read_config_tsv("replicon_compatibility.tsv")
    use = read_config_tsv("tool_evidence_use.tsv")
    tools_u = sorted({r.get("tool", "") for r in use})
    evid_u = sorted({r.get("evidence", "") for r in use})
    cell_u = {(r.get("tool", ""), r.get("evidence", "")): r.get("uses", "") for r in use}
    word_u = {"yes": "\u2713 uses it", "no": "independent", "unknown": "unknown"}
    use_html = str(rc.panel(["Tool"] + evid_u, [[t] + [word_u.get(cell_u.get((t, e), ""), "not reviewed") for e in evid_u] for t in tools_u], "No tool-evidence table is present.", sortable=False)) if use else ""
    sha = getattr(data, "scores_sha", "")
    scores_note = ("<p class='note'>The checks are descriptive and change no score: the SHA-256 of <code>scores.tsv</code> at the time of this report is <code>%s</code>. Nothing in this view reads that file to produce a flag, and the what-if "
                   "(leaving flagged bins out) re-reads stored rows only, so it cannot change it.</p>" % esc(sha)) if sha else ""
    shown_keys = {"generated_at", "bins", "meaning", "components", "tool_versions", "rules_sha256", "replicon_compatibility_sha256", "replicon_cooccurrence_sha256"}
    other = [[k, json.dumps(v) if not isinstance(v, str) else v] for k, v in sorted(p.items()) if k not in shown_keys]
    nm = Counter()
    for r in data.checks:
        if r.get("status") == "not_measured":
            nm[(CAT_LABEL.get(r.get("category"), r.get("category")), str(r.get("reason", "")).replace("_", " "))] += 1
    body = ("<p>%s</p><p class='note'>Generated %s for %s bin(s); components run: %s. %s</p>" % (
        esc(p.get("meaning", "") or "No provenance file was written for this run."), esc(p.get("generated_at", "")), esc(p.get("bins", "")), esc(", ".join(p.get("components", [])) or "all"), esc(embedded_note(data)))
        + "<h3>Tools and databases</h3>" + str(rc.panel(["Program", "Version", "Database", "Status"], [[rc.Raw(c) for c in r] for r in vrows], "No tool versions were recorded for this run (it predates the record).", sortable=False))
        + "<h3>Other settings recorded</h3>" + str(rc.panel(["Setting", "Value"], other, "None.", sortable=False))
        + "<h3>The rules in force</h3>" + str(rc.panel(["File", "SHA-256"], hashes, sortable=False)) + rule_html
        + scores_note + ("<h3>Which tools use which evidence themselves</h3><p class='note'>A reference-free check is circular for a tool that uses the same evidence (marked in the checks table).</p>" + use_html if use_html else "")
        + "<h3>Replicon pairs known to sit together</h3>" + str(rc.panel(["Kind", "Type", "Type", "Source", "Note"], [[r.get("kind", ""), r.get("type_a", ""), r.get("type_b", ""), r.get("source", ""), r.get("note", "")] for r in compat], "No pair is listed.", sortable=False))
        + "<h3>What was not measured, and why</h3>" + str(rc.panel(["Check", "Reason", "Bins"], [[a, b, str(n)] for (a, b), n in sorted(nm.items(), key=lambda kv: -kv[1])], "Every check was measured for every bin.", sortable=True)))
    return rc.section("bins-provenance", "Bins: provenance and rules", "What produced these checks: program versions, the rules and their hashes, and what could not be measured.", rc.Raw(body), group=GROUP)


# ------------------------------------------------------------------------------------------------ assembly
SHRINK = ((600, 400, 60, 500, 40), (300, 80, 40, 250, 30), (150, 40, 25, 100, 20), (60, 15, 25, 100, 20))      # matrix rows, rows behind a chart, chart rows, chart points, chart columns


def sections(results_dir, data=None, shrink=SHRINK):
    """The four sections. A large run shrinks what is drawn (matrix rows, the rows behind each chart, chart rows) step by step until every section fits the budget; the table files carry the rest."""
    data = data or Data(results_dir)
    if not data.bins:
        return []
    saved = (gs.CARD_ROW_CAP, gs.MAX_ROWS, gs.MAX_POINTS, gs.MAX_COLS)
    try:
        for step in shrink:
            cap, gs.CARD_ROW_CAP, gs.MAX_ROWS, gs.MAX_POINTS, gs.MAX_COLS = step
            out = [overview_section(data, cap), truth_section(data), threshold_section(data), provenance_section(data)]
            if all(len(str(x)) <= gs.SECTION_BUDGET for x in out):
                break
    finally:
        gs.CARD_ROW_CAP, gs.MAX_ROWS, gs.MAX_POINTS, gs.MAX_COLS = saved
    return out


def kit_script():
    out = ""
    for name in ("figure_pack.html", "bins_kit.html", "bins_explore.html"):
        with open(os.path.join(HERE, "..", "assets", "report", name), encoding="utf-8", newline="") as handle:
            out += handle.read()
    return out


def inject(page, results_dir, data_dir=None, scores_path=None):
    if "id='bins'" in page:                 # already injected: never add the view twice
        return page
    data = Data(results_dir)
    data.scores_sha = ""
    if scores_path and os.path.isfile(str(scores_path)):
        h = hashlib.sha256()
        with open(str(scores_path), "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                h.update(chunk)
        data.scores_sha = h.hexdigest()
    secs = sections(results_dir, data)
    if not secs:
        return page
    page = rc.add_style(page)
    if "gs-chip{" not in page:
        page = page.replace("</style>", gs.STYLE + "</style>", 1)
    if ".bn-matrix{" not in page:
        page = page.replace("</style>", STYLE + "</style>", 1)
    page = rc.inject_sections(page, "".join(str(s) for s in secs), [(SECTION_ID, "Bins")])
    if "pbBins" not in page:
        island = json.dumps(data.island(), separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
        page = page.replace("</body>", "<script type='application/json' id='bn-detail' data-schema-version='%d'>%s</script>%s</body>" % (SCHEMA_VERSION, island, kit_script()), 1)
    return page


if __name__ == "__main__":
    print(__doc__)
