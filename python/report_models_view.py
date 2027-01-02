#!/usr/bin/env python3
"""
report_models_view.py -- the "Reliability and models" view of the HTML report (#rel-overview and the sections after it): what each evaluation-side model
says, whether it may say anything yet, and how far the run is from the gates that let it.

  python/consensus_calibration.py, latent_class_tools.py, repeat_depth_decomposition.py, conformal_confidence.py,
  feature_model_comparison.py, model_ablation.py, dissim_exact.py      write the tables and the model cards read here
  config/model_gates.tsv                                               the gates, fixed before any real result
  <results>/batches/state.json                                         the cohort run (pending, running, done ...), when a run was split into batches
  python/report_model_charts.py                                        the charts of the later sections
  assets/report/models_kit.html                                        the browser kit: copy a hash, filter the cards
  config/model_report_wiring.tsv                                       every column of every table and key of every card and where this page shows it (a test keeps it complete)

Descriptive and exploratory: nothing here scores or ranks a tool, and no scorer, ranking or recommender reads it. A model below its gate is WITHHELD and says
why; a blank is "not measured", never zero. The page opens from file:// and prints; every panel is plain HTML with its table, so it works without JavaScript.

  sections(results_dir)        the sections of the view (empty when no model wrote a table or card and no cohort run was split into batches)
  inject(page, results_dir, ...) adds the sections before Recommendations (called by report_figures)
  FIGURE_SECTIONS              the section ids this module adds

Standard library only.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_common as rc  # noqa: E402
import report_gs as gs  # noqa: E402
import report_model_charts as mc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
esc = rc.esc

OVERVIEW_ID, CARDS_ID = "rel-overview", "rel-cards"
SECTION_IDS = [OVERVIEW_ID] + list(mc.SECTION_IDS) + [CARDS_ID]
FIGURE_SECTIONS = list(SECTION_IDS)
SCHEMA_VERSION = 1

# One row per model: id, label, the command that runs it, the script, the tables it writes (benchmark.<name>.tsv), the card file, where the run-size for the gate is read.
MODELS = [
    {"id": "tier_calibration", "label": "Consensus tier calibration", "command": "consensus-calibration", "script": "consensus_calibration.py",
     "tables": ["tier_calibration", "score_calibration", "tier_calibration_contigs"], "card": "tier_calibration", "unit": "clusters", "gate": "min_clusters"},
    {"id": "latent_class", "label": "Latent-class error rates of the evidence families", "command": "latent-class-tools", "script": "latent_class_tools.py",
     "tables": ["latent_class_tools", "latent_class_contigs", "latent_class_pairs"], "card": "latent_class", "unit": "clusters", "gate": "min_clusters"},
    {"id": "repeat_multiplicity", "label": "Repeat copy numbers from read depth", "command": "repeat-depth", "script": "repeat_depth_decomposition.py",
     "tables": ["repeat_multiplicity", "repeat_alternatives"], "card": "repeat_multiplicity", "unit": "repeats", "gate": ""},
    {"id": "conformal", "label": "Conformal reliability of a prediction", "command": "conformal-confidence", "script": "conformal_confidence.py",
     "tables": ["conformal_risk", "conformal_coverage"], "card": "conformal", "unit": "held-out units", "gate": "conformal_min_units"},
    {"id": "feature_model", "label": "Feature models against the ridge baseline", "command": "feature-models", "script": "feature_model_comparison.py",
     "tables": ["feature_model_comparison", "feature_model_units"], "card": "feature_model", "unit": "groups", "gate": "min_clusters"},
    {"id": "model_ablation", "label": "Shadow-mode ablation of the evidence layers", "command": "model-ablation", "script": "model_ablation.py",
     "tables": ["model_ablation", "model_ablation_strata"], "card": "model_ablation", "unit": "clusters", "gate": "min_clusters"},
    {"id": "dissim_exact", "label": "Exact dissimilarity beside the registered value", "command": "dissim-exact", "script": "dissim_exact.py",
     "tables": ["dissim_exact"], "card": "dissim_exact", "unit": "rows", "gate": ""},
]
STATUS_WORD = {"ok": "ran", "withheld": "withheld", "too_few_clusters": "withheld: too few clusters", "underdetermined": "withheld: underdetermined",
               "ambiguous": "ambiguous", "not_run": "not run"}
STATUS_CLASS = {"ok": "ok", "not_run": "off"}


# ------------------------------------------------------------------------------------------------ reading
def read_gates():
    """{gate: float} from config/model_gates.tsv (append only; the last row of a name wins)."""
    path = os.path.join(ROOT, "config", "model_gates.tsv")
    out = {}
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("#") or not line.strip() or line.startswith("gate\t"):
                    continue
                parts = line.rstrip("\n").split("\t")
                try:
                    out[parts[0]] = float(parts[1])
                except (IndexError, ValueError):
                    pass
    except OSError:
        pass
    return out


def read_card(results_dir, name):
    data = rc.read_json(os.path.join(str(results_dir), "benchmark.%s.card.json" % name)) if results_dir else None
    return data if isinstance(data, dict) else None


def read_batches(results_dir):
    """{state: count} of the cohort run when it was split into batches, else {}. Looks beside and above the results folder."""
    if not results_dir:
        return {}
    for base in (str(results_dir), os.path.dirname(os.path.abspath(str(results_dir)))):
        data = rc.read_json(os.path.join(base, "batches", "state.json"))
        if isinstance(data, dict) and isinstance(data.get("batches"), dict):
            counts = {}
            for entry in data["batches"].values():
                state = (entry or {}).get("state", "pending") if isinstance(entry, dict) else "pending"
                counts[state] = counts.get(state, 0) + 1
            plan = rc.read_json(os.path.join(base, "batches", "plan.json"))
            total = len(plan.get("batches", [])) if isinstance(plan, dict) and isinstance(plan.get("batches"), list) else sum(counts.values())
            counts["_total"] = max(total, sum(counts.values()))
            return counts
    return {}


class Data:
    """The cards, tables, gates and batch state of the view, read once."""

    def __init__(self, results_dir):
        self.dir = results_dir
        self.ctx = gs.Ctx(results_dir)
        self.gates = read_gates()
        self.cards = {m["id"]: read_card(results_dir, m["card"]) for m in MODELS}
        self.tables = {m["id"]: {t: self.ctx.t(t) for t in m["tables"]} for m in MODELS}
        self.batches = read_batches(results_dir)

    def has_any(self):
        return bool(self.batches) or any(self.cards.values()) or any(rows for tabs in self.tables.values() for rows in tabs.values())


def seen(model, data):
    """(n seen, unit) for the gate of a model: read from its card, or its tables when the card has no count."""
    card = data.cards.get(model["id"]) or {}
    strata, work = card.get("strata") or {}, card.get("work") or {}
    mid = model["id"]
    if mid in ("tier_calibration", "latent_class", "model_ablation"):
        return strata.get("clusters"), "clusters"
    if mid == "feature_model":
        return strata.get("groups"), "groups"
    if mid == "conformal":
        rows = data.tables[mid].get("conformal_coverage") or []
        total = 0
        for r in rows:
            n = gs.num(r.get("heldout_units"))
            total += int(n) if n is not None else 0
        return (total if rows else None), "held-out units"
    if mid == "repeat_multiplicity":
        return work.get("repeats"), "repeats"
    if mid == "dissim_exact":
        return len(data.tables[mid].get("dissim_exact") or []) or None, "rows"
    return None, model["unit"]


def status_of(model, data):
    card = data.cards.get(model["id"])
    if card is None:
        return "ok" if any(data.tables[model["id"]].values()) else "not_run"
    return str(card.get("status") or "ok")


# ------------------------------------------------------------------------------------------------ small pieces
def chip(status):
    word = STATUS_WORD.get(status, status.replace("_", " "))
    return "<span class='rel-chip rel-%s'>%s</span>" % (esc(STATUS_CLASS.get(status, "warn")), esc(word))


def progress(value, target, unit, label):
    """A labelled progress bar toward a gate. A missing value is 'not measured', never an empty bar read as zero."""
    if value is None:
        return "<div class='rel-prog rel-prog-off'><span class='rel-prog-text'>%s: not measured</span></div>" % esc(label)
    share = 1.0 if not target else max(0.0, min(1.0, float(value) / float(target)))
    text = "%s of %s %s" % (int(value), int(target), esc(unit)) if target else "%s %s" % (int(value), esc(unit))
    return ("<div class='rel-prog' role='progressbar' aria-label='%s' aria-valuemin='0' aria-valuemax='%s' aria-valuenow='%s'>"
            "<span class='rel-prog-bar %s' style='width:%.1f%%'></span><span class='rel-prog-text'>%s</span></div>" % (
                esc(label), int(target) if target else int(value) or 1, int(value), "rel-met" if share >= 1 else "rel-short", share * 100, text))


def gate_board(data):
    rows = []
    for m in MODELS:
        status = status_of(m, data)
        n, unit = seen(m, data)
        target = data.gates.get(m["gate"]) if m["gate"] else None
        card = data.cards.get(m["id"]) or {}
        reason = card.get("notes") or ""
        tables = "".join("<li><code>benchmark.%s.tsv</code>: %s rows</li>" % (esc(t), len(data.tables[m["id"]].get(t) or [])) for t in m["tables"])
        cmd = "plasbench analysis %s" % m["command"]
        rows.append(
            "<tr data-model='%s' data-status='%s'><th scope='row'>%s<br><small>%s</small></th><td>%s</td><td>%s</td><td>%s</td><td><ul class='rel-list'>%s</ul></td></tr>" % (
                esc(m["id"]), esc(status), esc(m["label"]), esc(m["script"]), chip(status), progress(n, target, unit, m["label"]),
                esc(reason) if reason else ("<span class='rpt-missing' title='no note'>\u2014</span>" if status != "not_run" else "Run <code>%s</code>." % esc(cmd)), tables))
    return ("<div class='panel'><table class='rel-board'><thead><tr><th>Model</th><th>State</th><th>Progress toward its gate</th><th>Why</th><th>Tables written</th></tr></thead>"
            "<tbody>%s</tbody></table></div>" % "".join(rows))


def cohort_panel(data):
    b = data.batches
    if not b:
        return ""
    total = b.get("_total", 0)
    done = b.get("done", 0)
    parts = "".join("<li>%s: %d</li>" % (esc(k), v) for k, v in sorted(b.items()) if not k.startswith("_"))
    return ("<div class='panel rel-cohort'><h3>How far the cohort run is</h3>%s<ul class='rel-list'>%s</ul>"
            "<p class='note'>The independent-truth cohort must finish enough clusters before a fitted model may report numbers (%d clusters, %d in each half).</p></div>" % (
                progress(done, total, "batches done", "Cohort batches finished"), parts, int(data.gates.get("min_clusters", 20)), int(data.gates.get("min_clusters_per_half", 10))))


def kpis(data):
    ran = sum(1 for m in MODELS if status_of(m, data) == "ok")
    withheld = sum(1 for m in MODELS if status_of(m, data) not in ("ok", "not_run"))
    not_run = sum(1 for m in MODELS if status_of(m, data) == "not_run")
    items = [("Models that ran", ran, ""), ("Models withheld", withheld, "below a gate, with the reason"), ("Models not run", not_run, "the command is in the table")]
    if data.batches:
        items.append(("Cohort batches done", "%d of %d" % (data.batches.get("done", 0), data.batches.get("_total", 0)), "independent-truth cohort"))
    return gs.kpi_strip(items)


def command_bar(data):
    """The bar over the view: text search, model state, and a query over table columns (for example  stratum = all and heldout_units >= 200 ). It only hides rows
    already on the page and is shown by JavaScript; without it the page is simply the whole view. The grammar is in python/report_query.py."""
    states = sorted({status_of(m, data) for m in MODELS})
    opts = "<option value=''>any state</option>" + "".join("<option value='%s'>%s</option>" % (esc(x), esc(STATUS_WORD.get(x, x.replace("_", " ")))) for x in states)
    return ("<div class='rel-bar' id='rel-bar' hidden role='search' aria-label='Filter the Reliability and models view'>"
            "<label>Find <input type='search' id='rel-text' placeholder='text in a row' autocomplete='off'></label>"
            "<label>State <select id='rel-status'>%s</select></label>"
            "<label class='rel-q'>Query <input type='text' id='rel-q' placeholder='stratum = all and heldout_units >= 200' spellcheck='false' autocomplete='off' aria-describedby='rel-err'></label>"
            "<button type='button' id='rel-clear'>Clear</button><button type='button' id='rel-link'>Copy link</button><button type='button' id='rel-json'>Export rows (JSON)</button><button type='button' id='rel-pack'>Figure pack (zip)</button>"
            "<span id='rel-count' class='note' aria-live='polite'></span><span id='rel-err' class='rel-err' role='alert' hidden></span>"
            "<p class='note'>Hides table rows, dims the chart marks of the rows it hides (a curve or a cell that sums several rows cannot be dimmed, and the card says so), and folds away a card when none of its rows match. Nothing is recomputed: the axes stay where they are. The text box is shared with the Bins search. Columns are matched by header; operators = != &lt; &lt;= &gt; &gt;= ~ joined by <em>and</em>; a blank never satisfies a number test.</p></div>" % opts)


def overview_section(data):
    lead = ("Every evaluation-side model, whether it may speak yet and how far the run is from its gate. Descriptive and exploratory: nothing here scores or ranks a tool, "
            "and a withheld model is a result, not a failure.")
    body = command_bar(data) + kpis(data) + gate_board(data) + cohort_panel(data)
    return rc.section(OVERVIEW_ID, "Reliability and models: what may be said yet", lead, body)


def card_detail(m, data):
    card = data.cards.get(m["id"])
    if not card:
        return "<details class='rel-card' data-model='%s'><summary>%s %s</summary><p>No model card was written. Run <code>plasbench analysis %s</code>.</p></details>" % (
            esc(m["id"]), esc(m["label"]), chip("not_run"), esc(m["command"]))

    def kv(title, obj):
        if not obj:
            return "<p class='note'>%s: none recorded.</p>" % esc(title)
        rows = "".join("<tr><th scope='row'>%s</th><td>%s</td></tr>" % (esc(k), esc(json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)) for k, v in sorted(obj.items()))
        return "<h4>%s</h4><table class='rel-kv'><tbody>%s</tbody></table>" % (esc(title), rows)

    inputs = card.get("inputs") or {}
    hashes = "".join("<tr><th scope='row'>%s</th><td><code>%s</code> <button type='button' class='rel-copy' data-copy='%s' aria-label='Copy the hash of %s'>copy</button></td></tr>" % (
        esc(k), esc(v), esc(v), esc(k)) for k, v in sorted(inputs.items()))
    facts = [("Algorithm", card.get("algorithm")), ("Version", card.get("version")), ("Contract version", card.get("contract_version")), ("Iterations", card.get("iterations")),
             ("Converged", card.get("converged")), ("Seeds", ", ".join(map(str, card.get("seeds") or [])) or None), ("Python", card.get("python")), ("Platform", card.get("platform"))]
    facts_html = "".join("<tr><th scope='row'>%s</th><td>%s</td></tr>" % (esc(k), esc(v) if v not in (None, "") else "<span class='rpt-missing' title='not recorded'>\u2014</span>") for k, v in facts)
    return ("<details class='rel-card' data-model='%s' data-status='%s'><summary>%s %s</summary><table class='rel-kv'><tbody>%s</tbody></table>%s%s%s%s"
            "<h4>Input hashes (SHA-256)</h4><table class='rel-kv'><tbody>%s</tbody></table><p class='note'>%s</p></details>" % (
                esc(m["id"]), esc(str(card.get("status"))), esc(m["label"]), chip(str(card.get("status") or "ok")), facts_html, kv("Parameters", card.get("params")),
                kv("Work done", card.get("work")), kv("Strata seen", card.get("strata")), kv("Gates applied", card.get("gates")),
                hashes or "<tr><td>none recorded</td></tr>", esc(card.get("notes") or "")))


def cards_section(data):
    lead = "The card each model wrote beside its tables: what ran, with which settings and seeds, whether it converged, what it saw, which gates applied, and the hash of every input."
    body = "".join(card_detail(m, data) for m in MODELS)
    return rc.section(CARDS_ID, "Model cards", lead, body)


# ------------------------------------------------------------------------------------------------ assembly
STYLE = """
.rel-bar{position:sticky;top:0;z-index:5;display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;background:#fff;border:1px solid #cfd8d2;border-radius:8px;padding:8px 10px;margin:0 0 10px;font:12px Arial,sans-serif}.rel-bar input,.rel-bar select{font:12px Arial,sans-serif;padding:3px 5px}.rel-bar .rel-q input{width:24em;max-width:100%}.rel-err{color:#8a1f11;font-weight:bold}.rel-bar p{flex-basis:100%;margin:0}@media print{.rel-bar{display:none}}
.rel-chip{display:inline-block;font:bold 11px Arial,sans-serif;padding:2px 9px;border-radius:12px;border:2px solid #777;background:#f2f2f2;color:#333;white-space:nowrap}
.rel-chip.rel-ok{border-color:#1b7837;background:#e6f2e9;color:#145a2a}.rel-chip.rel-warn{border-color:#a35c05;background:#f6ead1;color:#765000}.rel-chip.rel-off{border-color:#8a8a8a;background:#f2f2f2;color:#555}
.rel-board{border-collapse:collapse;width:100%;font:12px Arial,sans-serif}.rel-board th,.rel-board td{padding:6px 8px;border-bottom:1px solid #e3e8e4;vertical-align:top;text-align:left}
.rel-board thead th{background:#eef3f0;border-bottom:2px solid #8aa196}.rel-list{margin:0;padding-left:16px}
.rel-prog{position:relative;min-width:180px;height:20px;border:1px solid #8aa196;border-radius:4px;background:#f6f8f7;overflow:hidden}
.rel-prog-bar{position:absolute;left:0;top:0;bottom:0}.rel-prog-bar.rel-met{background:#a8d5b4}.rel-prog-bar.rel-short{background:repeating-linear-gradient(45deg,#f2d7a3,#f2d7a3 6px,#f9ebcf 6px,#f9ebcf 12px)}
.rel-prog-text{position:relative;display:block;padding:2px 6px;font:12px Arial,sans-serif;color:#222}.rel-prog-off .rel-prog-text{color:#666;font-style:italic}
.rel-card{border:1px solid #c9d5ce;border-radius:6px;margin:8px 0;padding:6px 10px;background:#fcfdfc}.rel-card summary{cursor:pointer;font:bold 13px Arial,sans-serif}
.rel-kv{border-collapse:collapse;font:12px Arial,sans-serif;margin:4px 0 10px}.rel-kv th,.rel-kv td{padding:3px 10px 3px 0;text-align:left;vertical-align:top;border-bottom:1px solid #eef1ef}
.rel-copy{font:11px Arial,sans-serif;padding:1px 7px;border:1px solid #8aa196;border-radius:4px;background:#f4f7f5;cursor:pointer}
.rel-cohort{margin-top:12px}
"""


def sections(results_dir, data=None):
    data = data or Data(results_dir)
    if not data.has_any():
        return []
    return [overview_section(data)] + mc.sections(data.dir) + [cards_section(data)]


def kit_script():
    out = ""
    for name in ("figure_pack.html", "models_kit.html"):
        with open(os.path.join(ROOT, "assets", "report", name), encoding="utf-8", newline="") as handle:
            out += handle.read()
    return out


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
    if ".rel-board{" not in page:
        page = page.replace("</style>", STYLE + "</style>", 1)
    page = rc.inject_sections(page, "".join(str(s) for s in secs), [(OVERVIEW_ID, "Reliability and models")])
    if "pbModels" not in page:
        page = page.replace("</body>", kit_script() + "</body>", 1)
    return page


if __name__ == "__main__":
    print(__doc__)
