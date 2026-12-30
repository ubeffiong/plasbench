#!/usr/bin/env python3
"""
report_evidence.py -- the "Evidence and robustness" view of the report: the tables of docs/GOLD_STANDARD_PLAN.md, shown with their state and claim tier.

Nothing here scores, ranks or recomputes a result. Every number is read from a table the run wrote; a blank stays "not available" and is never 0.

A panel is in exactly one of these states, and only the first two draw values:

  available       a validated result
  exploratory     the table is there; the analysis is not registered or independently validated
  underpowered    every row says there is not enough independent evidence
  not_applicable  the analysis says it does not apply to this run
  unavailable     the run does not hold the table (the reason and the command are shown)
  failed          the analysis ran and failed (its own message is shown)
  withheld        a hold-out run: nothing about single isolates may be shown
  invalid         the table breaks its column contract

Sections are added before Recommendations; python/report_layout.py groups them into the view. A blind round publishes aggregates only, so for a
hold-out run (PLASBENCH_HOLDOUT=1, or a file named HOLDOUT in the results or data folder) no report is built at all: see holdout_reason().

  holdout_reason(results_dir, data_dir)   why this run must not be reported per isolate, or ""
  withheld_page(reason)                   the page written instead
  load_status(results_dir)                benchmark.plan_analyses.tsv by analysis
  panel_state(results_dir, table, status, analysis)   (state, rows, reason)
  inject(page, results_dir, data_dir, scores_path)    add the sections

Standard library only.
"""
import os

import plan_analyses
import report_common as rc
import table_contracts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATES = ("available", "exploratory", "underpowered", "not_applicable", "unavailable", "failed", "withheld", "invalid")
DRAWS_VALUES = ("available", "exploratory", "underpowered")
STATE_LABEL = {"available": "● Available", "exploratory": "◐ Exploratory", "underpowered": "▲ Underpowered", "not_applicable": "○ Not applicable",
               "unavailable": "○ Unavailable", "failed": "■ Failed", "withheld": "■ Withheld", "invalid": "■ Invalid table"}
THIN_STATUSES = {"too_few_clusters", "too_few_pairs", "too_few_records", "too_few_plasmids", "too_few_samples", "too_few", "thin", "withheld", "not_assessable", "inconclusive"}
BOARD_ID = "evidence-board"
SECTION_IDS = (BOARD_ID, "ev-ranking", "ev-truth", "ev-reconstruction", "ev-amr", "ev-epidemiology",
               "ev-difficulty", "ev-calibration", "ev-robustness", "ev-cost", "ev-design", "ev-graph")

# the tables each analysis writes (benchmark.<name>.tsv), first one first
ANALYSIS_TABLES = {
    "consensus-calibration": ("tier_calibration", "score_calibration", "tier_calibration_contigs"),
    "latent-class-tools": ("latent_class_tools", "latent_class_contigs", "latent_class_pairs"), "repeat-depth": ("repeat_multiplicity", "repeat_alternatives"),
    "metric-axioms": ("metric_axioms",), "tool-cards": ("tool_cards",), "irt-rank": ("irt_rank", "irt_pairs", "irt_isolates", "irt_rank_distribution"),
    "rank-equivalence": ("rank_equivalence",), "baseline-skill": ("baseline_skill",), "deposition-split": ("deposition_split",),
    "selective-prediction": ("selective_prediction", "selective_prediction_curve"), "plasmid-lineage": ("plasmid_lineage", "plasmid_lineage_samples"),
    "cluster-sensitivity": ("cluster_sensitivity",), "plasmid-transport": ("plasmid_transport",), "hypothesis-tests": ("hypothesis_tests",),
    "difficulty-model": ("difficulty_model", "difficulty_plasmids"), "ladder": ("ladder", "ladder_summary"), "epi-fidelity": ("epi_fidelity", "epi_fidelity_pairs"),
    "class-agreement": ("class_agreement",), "outbreak-linkage": ("outbreak_linkage",),
    "truth-ledger": ("truth_ledger", "truth_ledger_agreement", "truth_ledger_variants"), "boundary-classes": ("boundary_classes", "boundary_summary"),
    "boundary-stratum": ("boundary_stratum",), "truth-uncertainty": ("truth_uncertainty", "truth_uncertainty_pairs"),
    "ledger-readings": ("ledger_variants", "ledger_readings", "truth_region_ledger", "rank_stability_ledger"),
    "truth-region": ("truth_region", "rank_stability_truth"), "generalisation-curve": ("generalisation", "generalisation_slope"),
    "failure-causes": ("failure_causes", "failure_causes_summary"), "cost-estimate": ("cost_estimate",), "irt-calibration": ("irt_calibration",),
    "amr-placement": ("amr_placement",), "tool-complementarity": ("tool_complementarity", "complementarity_summary"),
    "leave-taxon-out": ("leave_taxon_out",), "arm-gap": ("arm_gap",), "defect-injection": ("defect_injection",), "metamorphic-audit": ("metamorphic",),
    "graph-eval": ("graph_eval", "graph_paths"), "adaptive-design": ("adaptive_design",),
}
REASONS_MANUAL = "Not written by this run. "


def asset(name):
    with open(os.path.join(ROOT, "assets", "report", name), encoding="utf-8", newline="") as handle:
        return handle.read()


# ------------------------------------------------------------------------------------------------ hold-out
def holdout_reason(results_dir, data_dir=None):
    if os.environ.get("PLASBENCH_HOLDOUT", "") == "1":
        return "PLASBENCH_HOLDOUT=1"
    for root in (results_dir, data_dir):
        if root and os.path.isfile(os.path.join(str(root), "HOLDOUT")):
            return "a file named HOLDOUT is in the run's folder"
    return ""


def withheld_page(reason):
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>PlasBench report withheld</title></head><body><main>"
            "<h1>Report withheld: hold-out run</h1>"
            f"<p>This run is marked as a hold-out ({rc.esc(reason)}). A report holds truth and results for single isolates, so none is built.</p>"
            "<p>A blind round publishes aggregates only: <code>plasbench analysis blind-release</code> (docs/HOLDOUT_OPERATION.md).</p>"
            "</main></body></html>")


# ------------------------------------------------------------------------------------------------ state
def load_status(results_dir):
    rows = rc.read_tsv(os.path.join(str(results_dir), "benchmark.plan_analyses.tsv")) or []
    return {r.get("analysis"): r for r in rows if r.get("analysis")}


def claim_tiers():
    """{analysis: (tier, evidence, note)} from config/claim_tiers.tsv."""
    out = {}
    with open(os.path.join(ROOT, "config", "claim_tiers.tsv"), encoding="utf-8") as handle:
        for line in handle:
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) >= 3 and not line.startswith("#") and parts[0] != "command":
                out[parts[0]] = (parts[1], parts[2], parts[3] if len(parts) > 3 else "")
    return out


def claims_ledger():
    return rc.read_tsv(os.path.join(ROOT, "config", "claims_ledger.tsv")) or []


def table_path(results_dir, name):
    return os.path.join(str(results_dir), f"benchmark.{name}.tsv")


def panel_state(results_dir, name, status=None, analysis=None, contracts=None):
    """(state, rows, reason) for one benchmark.<name>.tsv."""
    status = status or {}
    run = status.get(analysis, {}) if analysis else {}
    how, why = plan_analyses.WIRING.get(analysis, ("", ""))
    if run.get("status") == "failed":
        return "failed", [], run.get("reason") or "the analysis failed"
    path = table_path(results_dir, name)
    if not os.path.isfile(path):
        if run.get("status") == "skipped":
            return "unavailable", [], run.get("reason") or "skipped"
        if how == "manual":
            return "unavailable", [], REASONS_MANUAL + (why.rstrip(".") + "." if why else "") + (f" Command: plasbench analysis {analysis}" if analysis else "")
        return "unavailable", [], f"benchmark.{name}.tsv was not written" + (f" (plasbench analysis {analysis})" if analysis else "")
    with open(path, encoding="utf-8", newline="") as handle:
        header = handle.readline().rstrip("\r\n").split("\t")
    check, message = table_contracts.check_header(f"benchmark.{name}.tsv", header, contracts)
    if check == "changed":
        return "invalid", [], message
    rows = rc.read_tsv(path) or []
    if not rows:
        return "not_applicable", [], "the analysis wrote no row for this run"
    values = {(r.get("status") or "").strip() for r in rows}
    if values and values <= THIN_STATUSES:
        return "underpowered", rows, "every row says: " + ", ".join(sorted(values))
    return "exploratory", rows, ""


# ------------------------------------------------------------------------------------------------ small HTML pieces
def state_chip(state):
    return rc.Raw(f"<span class='ev-state ev-state-{state}'>{STATE_LABEL[state]}</span>")


def tier_badge(analysis, tiers):
    tier, evidence, note = tiers.get(analysis, ("", "", ""))
    if not tier:
        return rc.missing("no claim tier recorded for this analysis")
    title = f"Claim tier: {tier.replace('_', ' ')}; evidence: {evidence}. {note}"
    return rc.Raw(f"<span class='ev-tier ev-tier-{rc.esc(tier)}' title='{rc.esc(title)}'>{rc.esc(tier.replace('_', ' '))}</span>"
                  f" <span class='ev-evidence'>{rc.esc(evidence)}</span>")


def filter_select(key, label, values):
    options = "".join(f"<option value='{rc.esc(v)}'>{rc.esc(t)}</option>" for v, t in values)
    return f"<label>{rc.esc(label)} <select data-ev-filter='{key}'><option value=''>All</option>{options}</select></label>"


def card(figure_id, title, headers, rows, attrs=None, sources=(), note="", tier="", figure="", lead="", track=""):
    """One card: `rows` are lists of cells, `attrs` a matching list of {data-name: value} used by the filters and the drawer. With a `figure` (an SVG
    string) the table is its twin, folded under it; `lead` is HTML above both; `track` lets the track filter hide the whole card."""
    attrs = attrs or [{} for _ in rows]
    head = "".join(f"<th>{rc.esc(h)}</th>" for h in headers)
    body = []
    for cells, extra in zip(rows, attrs):
        data = "".join(f" data-{rc.esc(k)}='{rc.esc(v)}'" for k, v in extra.items())
        body.append(f"<tr tabindex='0'{data}>" + "".join(f"<td>{rc.cell(c)}</td>" for c in cells) + "</tr>")
    meta = (f" data-ev-sources='{rc.esc(';'.join(sources))}'" + (f" data-ev-tier='{rc.esc(tier)}'" if tier else "")
            + (f" data-ev-track='{rc.esc(track)}'" if track else ""))
    table = f"<div class='panel'><table class='sortable ev-table'><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
    if figure:
        table = f"<div class='ev-figure'>{figure}</div><details class='ev-twin'><summary>View as table ({len(body)} rows)</summary>{table}</details>"
    return rc.Raw(f"<div class='ev-card' id='{rc.esc(figure_id)}'{meta}><div class='ev-card-head'><h3>{rc.esc(title)}</h3>"
                  "<span class='ev-actions' data-needs-js hidden><button type='button' data-ev-export='csv'>CSV</button>"
                  "<button type='button' data-ev-export='meta'>Figure record</button>"
                  + ("<button type='button' data-ev-export='svg'>SVG</button><button type='button' data-ev-export='png'>PNG</button>"
                     "<button type='button' data-ev-export='mono'>SVG, grey</button>"
                     "<button type='button' data-ev-zoom='1.25' aria-label='Zoom in'>+</button><button type='button' data-ev-zoom='0.8' aria-label='Zoom out'>−</button>"
                     if figure else "") + "</span></div>"
                  + lead + (f"<p class='ev-note'>{rc.esc(note)}</p>" if note else "")
                  + "<p class='ev-count' aria-live='polite'></p>" + table + "</div>")


def tiles(items):
    return rc.Raw("<div class='ev-tiles'>" + "".join(f"<div class='ev-tile'><b>{rc.esc(v)}</b><span>{rc.esc(t)}</span></div>" for v, t in items) + "</div>")


# ------------------------------------------------------------------------------------------------ the board
def analysis_rows(results_dir, status):
    """One record per analysis of the plan: what happened in this run and what it may be said to show."""
    out = []
    for name, (how, why) in sorted(plan_analyses.WIRING.items()):
        if name == "plan-analyses":
            continue
        tables = [t for t in ANALYSIS_TABLES.get(name, ()) if os.path.isfile(table_path(results_dir, t))]
        if ANALYSIS_TABLES.get(name):
            state, _, reason = panel_state(results_dir, tables[0] if tables else ANALYSIS_TABLES[name][0], status, name)
        else:                       # a command that writes no benchmark table (a construction step or a record)
            state, reason = "not_applicable", why or "writes no table"
        out.append({"analysis": name, "how": "stage 6" if how == "stage6" else "on request", "state": state, "reason": reason, "tables": tables})
    return out


def coverage(results_dir, scores_path):
    """{(track, tier): number of scored isolates}."""
    tier_of = {r.get("sample"): r.get("reference_tier") or "" for r in (rc.read_tsv(table_path(results_dir, "truth_provenance")) or [])}
    found = {}
    for r in rc.read_tsv(str(scores_path)) or []:
        if r.get("sample") and not (r.get("tool") or "").startswith("baseline_"):
            found.setdefault((r.get("analysis_track") or "not recorded", tier_of.get(r["sample"]) or "not recorded"), set()).add(r["sample"])
    return {key: len(samples) for key, samples in found.items()}


def board_section(results_dir, scores_path):
    status, tiers = load_status(results_dir), claim_tiers()
    records = analysis_rows(results_dir, status)
    counts = {s: sum(r["state"] == s for r in records) for s in STATES}
    body = [tiles([(sum(counts[s] for s in DRAWS_VALUES), "analyses with results"), (counts["unavailable"], "not available in this run"),
                   (counts["failed"] + counts["invalid"], "failed or invalid"), (counts["underpowered"], "underpowered")])]
    if not status:
        body.append(rc.note("benchmark.plan_analyses.tsv was not found, so no reason is recorded for a missing analysis.", "caution"))

    cells = coverage(results_dir, scores_path)
    body.append(card("ev-coverage", "What does this run's evidence cover?", ["Analysis track", "Reference tier", "Isolates"],
                     [[t, tier, n] for (t, tier), n in sorted(cells.items())], [{"track": t} for t, _ in sorted(cells)],
                     sources=("scores.tsv", "benchmark.truth_provenance.tsv"),
                     note="Tier 3 is provisional truth. A tier that is absent here has no evidence in this run."))

    body.append(rc.Raw("<div class='ev-filters' data-needs-js hidden>"
                       + filter_select("state", "State", [(s, STATE_LABEL[s][2:]) for s in STATES])
                       + filter_select("tier", "Claim tier", sorted({(t, t.replace("_", " ")) for t, _, _ in tiers.values()}))
                       + "</div>"))
    rows, attrs = [], []
    for r in records:
        links = " ".join(f"<a href='benchmark.{rc.esc(t)}.tsv' download>{rc.esc(t)}</a>" for t in r["tables"])
        rows.append([r["analysis"], state_chip(r["state"]), tier_badge(r["analysis"], tiers), r["how"], r["reason"] or "", rc.Raw(links) if links else rc.missing("no table")])
        attrs.append({"state": r["state"], "tier": tiers.get(r["analysis"], ("",))[0], "source": ";".join(f"benchmark.{t}.tsv" for t in r["tables"])})
    body.append(card("ev-analyses", "Which analyses are part of this run, and what may each one claim?",
                     ["Analysis", "State", "Claim tier and evidence", "Runs", "Reason when there is no result", "Tables"], rows, attrs,
                     sources=("benchmark.plan_analyses.tsv", "config/claim_tiers.tsv"),
                     note="A claim tier says what an analysis could show at most; it is not a statement that the result shows it."))

    ledger = claims_ledger()
    body.append(card("ev-claims", "Which claims does the project make, and on what evidence?", ["Claim", "Level", "Evidence", "Note"],
                     [[r.get("claim", ""), (r.get("level") or "").replace("_", " "), r.get("evidence", ""), r.get("note", "")] for r in ledger],
                     [{"source": r.get("evidence", "")} for r in ledger], sources=("config/claims_ledger.tsv",),
                     note="The project's ledger, not a result of this run."))
    lead = ("What this run can and cannot support, before any ranking: the evidence it covers, every analysis of the gold-standard plan with its state and "
            "claim tier, and the project's claims ledger. Select a row to see its sources.")
    return rc.section(BOARD_ID, "Evidence: coverage, analyses and claims", lead, "".join(body))


def inject(page, results_dir, data_dir, scores_path):
    page = rc.add_style(page)
    import report_evidence_panels                      # these import this module, so they are imported here
    import report_evidence_plasmid
    import report_evidence_rest
    import report_evidence_graph
    built = [(BOARD_ID, "Evidence board", str(board_section(results_dir, scores_path)))]
    built += report_evidence_panels.sections(results_dir, load_status(results_dir), claim_tiers())
    built += report_evidence_plasmid.sections(results_dir, load_status(results_dir), claim_tiers())
    built += report_evidence_rest.sections(results_dir, load_status(results_dir), claim_tiers())
    built += report_evidence_graph.sections(results_dir, load_status(results_dir), claim_tiers())
    html = "".join(section for _i, _l, section in built)
    return rc.inject_sections(page, html + asset("evidence_style.html") + asset("evidence_script.html"), [(i, label) for i, label, _s in built])
