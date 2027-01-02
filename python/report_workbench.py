#!/usr/bin/env python3
"""
report_workbench.py -- the "Evidence workbench" view of the HTML report (#wb-overview and the sections the later packages add): every PEFR, posterior-graph and model
table in one place, with a selection that every panel follows.

  config/workbench_wiring.tsv          every column of every PEFR and posterior-graph table and the element that shows it (test/test_workbench_wiring.py keeps it complete)
  config/model_report_wiring.tsv       the model tables, drawn by the Reliability and models view; this view links to them and does not draw them twice
  python/report_models_view.py         the model list and the state of each model
  assets/report/workbench_kit.html     the browser kit: the selection bus (pb:select), the detail drawer, the filter bar, the address hash

The view lives in the one report file, is built by the normal report step (`plasbench report`) and has no command of its own. It is descriptive and exploratory: nothing here
scores or ranks a tool, no scorer, ranking or recommender reads it, and the browser never recomputes a number. A table a run did not write is "not run", a blank is
"not measured", never zero. The page opens from file:// and prints; every panel is plain HTML with its table, so it reads without JavaScript.

  BUILT                        how many work packages of the view are built; a wiring row of a built package may not say "planned"
  sections(results_dir)        the sections of the view (empty when no workbench table, model table or model card exists: the page then comes back byte for byte)
  inject(page, results_dir, ...) adds the sections before Recommendations (called by report_figures)
  FIGURE_SECTIONS              the section ids this module adds

Standard library only.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_common as rc  # noqa: E402
import report_gs as gs  # noqa: E402
import report_models_view as mv  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
esc = rc.esc

BUILT = 0                                     # work packages built so far (W1 claims and posterior, W2 structure, W3 depth and reliability, W4 lineage)
OVERVIEW_ID = "wb-overview"
SECTION_IDS = [OVERVIEW_ID]
FIGURE_SECTIONS = list(SECTION_IDS)
PACKAGE_TITLE = {"W1": "Claims and posterior", "W2": "Structure", "W3": "Depth, masks and reliability", "W4": "Lineage and recurrence"}
TAB_TITLE = {"claims": "Claims", "structure": "Structure", "reliability": "Reliability", "lineage": "Lineage"}


# ------------------------------------------------------------------------------------------------ reading
def read_wiring():
    """Rows of config/workbench_wiring.tsv (comment lines skipped); [] when the file is absent."""
    path = os.path.join(ROOT, "config", "workbench_wiring.tsv")
    try:
        with open(path, encoding="utf-8", newline="") as handle:
            lines = [ln.rstrip("\r\n") for ln in handle if ln.strip() and not ln.startswith("#")]
    except OSError:
        return []
    if not lines:
        return []
    head = lines[0].split("\t")
    return [dict(zip(head, ln.split("\t"))) for ln in lines[1:]]


def package_number(package):
    try:
        return int(str(package).lstrip("W"))
    except ValueError:
        return 99


def model_wiring_elements():
    """{table: first element} of config/model_report_wiring.tsv: where the Reliability and models view draws a model table."""
    path = os.path.join(ROOT, "config", "model_report_wiring.tsv")
    out = {}
    try:
        with open(path, encoding="utf-8", newline="") as handle:
            for line in handle:
                if line.startswith("#") or not line.strip() or line.startswith("source\t"):
                    continue
                parts = line.rstrip("\r\n").split("\t")
                if len(parts) > 2 and parts[0] != "card.json":
                    out.setdefault(parts[0], parts[2])
    except OSError:
        pass
    return out


class Data:
    """The tables, cards and the wiring of the view, read once. Rows are counted, not kept: a table of thousands of rows is not held twice."""

    def __init__(self, results_dir):
        self.dir = results_dir
        self.ctx = gs.Ctx(results_dir)
        wiring = read_wiring()
        self.tables = {}                      # table -> {"tab", "package", "columns": [..], "rows": n}
        for row in wiring:
            t = self.tables.setdefault(row["source"], {"tab": row["tab"], "package": row["package"], "columns": [], "planned": 0, "rows": None})
            t["columns"].append(row["column"])
            if row["element"] == "not_drawn":
                t["planned"] += 1
        for name, info in self.tables.items():
            info["rows"] = len(self.ctx.t(name) or [])
        self.models = mv.Data(results_dir)
        self.model_elements = model_wiring_elements()

    def has_any(self):
        return any(info["rows"] for info in self.tables.values()) or self.models.has_any()

    def samples(self):
        """The isolates and predictions the PEFR audit covers: distinct (sample) and (sample, tool) of the claims table, or of the posterior summary."""
        for name in ("pefr_claims", "pefr_posterior_summary", "pefr_panel"):
            rows = self.ctx.t(name) or []
            if rows:
                return sorted({r.get("sample") for r in rows if r.get("sample")}), sorted({(r.get("sample"), r.get("tool")) for r in rows if r.get("sample") and r.get("tool")})
        return [], []


# ------------------------------------------------------------------------------------------------ small pieces
def chip(state):
    tone = {"drawn": "ok", "drawn elsewhere": "ok", "not run": "off"}.get(state, "warn")
    return "<span class='wb-chip wb-%s'>%s</span>" % (tone, esc(state))


def table_state(info):
    """drawn when its package is built and it has rows; not run when it has no rows; planned when its package is not built yet."""
    if not info["rows"]:
        return "not run"
    return "drawn" if package_number(info["package"]) <= BUILT and not info["planned"] else "planned %s" % info["package"]


def coverage_rows(data):
    rows = []
    for name in sorted(data.tables, key=lambda n: (package_number(data.tables[n]["package"]), n)):
        info = data.tables[name]
        state = table_state(info)
        where = "%s tab" % TAB_TITLE.get(info["tab"], info["tab"])
        rows.append((PACKAGE_TITLE.get(info["package"], info["package"]), name, info["rows"], state, where, "wb-cov-%s" % name))
    for m in mv.MODELS:
        for t in m["tables"]:
            n = len(data.models.tables[m["id"]].get(t) or [])
            state = "not run" if not n else "drawn elsewhere"
            element = data.model_elements.get(t, "id='rel-cards'").replace("id='", "").rstrip("'")
            rows.append(("Model: %s" % m["label"], t, n, state, "Reliability and models (%s)" % element, "wb-cov-%s" % t))
    return rows


def coverage_board(data):
    body = "".join(
        "<tr id='%s' data-table='%s' data-state='%s' data-source='%s' data-title='%s' data-wb-select><th scope='row'>%s</th><td><code>benchmark.%s.tsv</code></td><td class='wb-num'>%s</td><td>%s</td><td>%s</td></tr>" % (
            esc(rid), esc(name), esc(state), esc(name), "benchmark.%s.tsv" % esc(name), esc(group), esc(name), "not run" if not n else n, chip(state), esc(where))
        for group, name, n, state, where, rid in coverage_rows(data))
    return ("<div class='panel'><table class='wb-board'><thead><tr><th>Stage</th><th>Table</th><th>Rows</th><th>State</th><th>Where it is drawn</th></tr></thead><tbody>%s</tbody></table>"
            "<p class='note'>A table a run did not write is <em>not run</em>, never an empty panel read as zero. <em>planned</em> names the work package that draws it; "
            "every row of every table is still in the Artifact explorer and the Data in this report appendix.</p></div>" % body)


def kpis(data):
    samples, predictions = data.samples()
    present = [n for n, i in data.tables.items() if i["rows"]]
    planned = [n for n in present if table_state(data.tables[n]).startswith("planned")]
    withheld = sum(1 for m in mv.MODELS if mv.status_of(m, data.models) not in ("ok", "not_run"))
    return gs.kpi_strip([
        ("Isolates audited", len(samples) if samples else "not measured", "from the PEFR claims"),
        ("Predictions audited", len(predictions) if predictions else "not measured", "isolate x tool"),
        ("Workbench tables written", "%d of %d" % (len(present), len(data.tables)), "PEFR and posterior graph"),
        ("Tables still to draw", len(planned), "planned, in the explorer meanwhile"),
        ("Models withheld", withheld, "below a gate, with the reason")])


def filter_bar(data):
    """The bar over the view. Shown by JavaScript; without it the view is simply whole. It selects (an isolate, a tool); every panel of the view follows the selection."""
    samples, predictions = data.samples()
    tools = sorted({t for _, t in predictions})
    s_opts = "<option value=''>all isolates</option>" + "".join("<option value='%s'>%s</option>" % (esc(s), esc(s)) for s in samples)
    t_opts = "<option value=''>all tools</option>" + "".join("<option value='%s'>%s</option>" % (esc(t), esc(t)) for t in tools)
    return ("<div class='wb-bar' id='wb-bar' hidden role='search' aria-label='Select what the Evidence workbench shows'>"
            "<label>Isolate <select id='wb-sample'>%s</select></label><label>Tool <select id='wb-tool'>%s</select></label>"
            "<label>Find <input type='search' id='wb-text' placeholder='text in a row' autocomplete='off'></label>"
            "<button type='button' id='wb-clear'>Clear</button><button type='button' id='wb-link'>Copy link</button>"
            "<span id='wb-count' class='note' aria-live='polite'></span></div>" % (s_opts, t_opts))


def drawer():
    """The detail drawer: the record a click selected, its source table and row key, and the model card that wrote it. Filled by the kit; empty without JavaScript."""
    return ("<aside class='wb-drawer' id='wb-drawer' hidden aria-live='polite' aria-label='Selected record'><button type='button' id='wb-drawer-close' aria-label='Close'>\u00d7</button>"
            "<h3 id='wb-drawer-title'>Selected record</h3><dl id='wb-drawer-body'></dl><p class='note' id='wb-drawer-note'></p></aside>")


def overview_section(data):
    lead = ("Every PEFR, posterior-graph and model table of the run, whether it was written, and where it is drawn. Pick an isolate or a tool and every panel of this view follows. "
            "Descriptive and exploratory: nothing here scores or ranks a tool, and the browser never recomputes a number.")
    body = filter_bar(data) + kpis(data) + coverage_board(data) + drawer()
    return rc.section(OVERVIEW_ID, "Evidence workbench: what the run wrote and where it is drawn", lead, body)


# ------------------------------------------------------------------------------------------------ assembly
STYLE = """
.wb-bar{position:sticky;top:0;z-index:5;display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;background:#fff;border:1px solid #cfd8d2;border-radius:8px;padding:8px 10px;margin:0 0 10px;font:12px Arial,sans-serif}
.wb-bar input,.wb-bar select{font:12px Arial,sans-serif;padding:3px 6px;border:1px solid #8aa196;border-radius:4px}.wb-bar button{font:12px Arial,sans-serif;padding:3px 10px;border:1px solid #8aa196;border-radius:4px;background:#f4f7f5;cursor:pointer}
.wb-board{border-collapse:collapse;width:100%;font:12px Arial,sans-serif}.wb-board th,.wb-board td{padding:5px 8px;border-bottom:1px solid #e3e8e4;vertical-align:top;text-align:left}
.wb-board thead th{background:#eef3f0;border-bottom:2px solid #8aa196}.wb-num{text-align:right;font-variant-numeric:tabular-nums}
.wb-chip{display:inline-block;font:bold 11px Arial,sans-serif;padding:2px 9px;border-radius:12px;border:2px solid #777;background:#f2f2f2;color:#333;white-space:nowrap}
.wb-chip.wb-ok{border-color:#1b7837;background:#e6f2e9;color:#145a2a}.wb-chip.wb-warn{border-color:#a35c05;background:#f6ead1;color:#765000}.wb-chip.wb-off{border-color:#8a8a8a;background:#f2f2f2;color:#555}
.wb-dim{opacity:.18}.wb-hot{outline:2px solid #D55E00}
.wb-drawer{position:fixed;right:12px;bottom:12px;width:min(380px,92vw);max-height:60vh;overflow:auto;z-index:20;background:#fff;border:1px solid #8aa196;border-radius:8px;box-shadow:0 4px 18px rgba(0,0,0,.18);padding:10px 14px;font:12px Arial,sans-serif}
.wb-drawer h3{margin:0 0 6px;font:bold 14px Arial,sans-serif}.wb-drawer dl{margin:0;display:grid;grid-template-columns:auto 1fr;gap:3px 10px}.wb-drawer dt{font-weight:bold}.wb-drawer dd{margin:0;word-break:break-word}
.wb-drawer #wb-drawer-close{position:absolute;right:6px;top:4px;border:0;background:none;font-size:18px;cursor:pointer}
@media print{.wb-bar,.wb-drawer{display:none}}
"""


def sections(results_dir, data=None):
    data = data or Data(results_dir)
    if not data.has_any():
        return []
    return [overview_section(data)]


def kit_script():
    with open(os.path.join(ROOT, "assets", "report", "workbench_kit.html"), encoding="utf-8", newline="") as handle:
        return handle.read()


def inject(page, results_dir, data_dir=None, scores_path=None):
    if "id='%s'" % OVERVIEW_ID in page:                 # already injected: never add the view twice
        return page
    data = Data(results_dir)
    secs = sections(results_dir, data)
    if not secs:
        return page
    page = rc.add_style(page)
    if "gs-chip{" not in page:
        page = page.replace("</style>", gs.STYLE + "</style>", 1)
    if ".wb-board{" not in page:
        page = page.replace("</style>", STYLE + "</style>", 1)
    page = rc.inject_sections(page, "".join(str(s) for s in secs), [(OVERVIEW_ID, "Evidence workbench")])
    if "pbWorkbench" not in page:
        page = page.replace("</body>", kit_script() + "</body>", 1)
    return page


if __name__ == "__main__":
    print(__doc__)
