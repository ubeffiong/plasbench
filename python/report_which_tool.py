#!/usr/bin/env python3
"""HTML section "Which tool, for what": the report's existing tables read together, so a reader can ask which tool does well for which plasmids, how it fails, and at what cost.

build_html_report.py calls `render(prefix, esc, link)` once and places the returned (nav, sections) in the page. Nothing is computed here that the tables do not already say, and
nothing is added up: there is no composite score, no "best tool" and no recommendation. Every cell carries an evidence status, as a word and a shape (never colour alone):

  measured       from isolates with a reference, with enough plasmids or genomes to read
  underpowered   from too few plasmids to read (the stratum's own flag); shown, never hidden
  simulated      from simulated isolates only: a controlled condition, not accuracy on real isolates
  not assessed   the table or the cell was not written, so nothing is claimed

Tables read (all written beside the leaderboard by stage 6, or by python/stress_thresholds.py for the last):
  <prefix>.recovery_by_replicon.tsv recovery by plasmid size, replicon, insertion sequences, resistance genes ... (python/stratify_recovery.py)
  <prefix>.plasmid_diagnosis.tsv   how each tool's plasmids fail: whole, fragmented, duplicated, chimeric, missed (python/plasmid_diagnosis.py)
  <prefix>.cost_accuracy.tsv       endpoint per thread-hour, with an interval (python/cost_accuracy.py)
  <prefix>.stress_thresholds.tsv   where a tool stops working under one simulated condition (python/stress_thresholds.py)
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_common as rc  # noqa: E402
from plasbench_common import display_tool_name, number  # noqa: E402

SECTION = "which-tool"
STATUS = {"measured": ("●", "Measured"), "underpowered": ("◐", "Underpowered"), "simulated": ("▲", "Simulated only"), "not_assessed": ("○", "Not assessed")}
NOT_A_RANKING = ("This is a reading aid, not a ranking. Nothing here is added into a score, no tool is called best, and no recommendation reads it. Each cell says how it was "
                 "obtained, and a blank was not measured; it is not zero. A stratum is a descriptive subgroup: many were examined, so one stratum is a lead to check, not a finding.")
FEATURE_TITLES = {"size_band": "Plasmid size", "replicon": "Replicon type", "mob": "Mobility (MOB) type", "amr": "Carries a resistance gene", "insertion_sequences": "Insertion sequences on the plasmid",
                  "arg_context": "Resistance gene and insertion sequences", "chromosome_shared": "Sequence shared with the chromosome", "assembly_n50": "Contiguity of the isolate's own assembly"}
FEW_PLASMIDS = 5        # the same floor stratify_recovery.py uses for a stratum
OUTCOMES = (("whole", "Whole"), ("fragmented", "Fragmented"), ("duplicated", "Duplicated"), ("chimeric", "Chimeric with chromosome"), ("missed", "Missed"))


def chip(state):
    glyph, word = STATUS.get(state, ("○", "Not assessed"))
    return rc.Raw(f"<span class='rpt-cover rpt-cover-{rc.esc('partial' if state == 'underpowered' else 'within' if state == 'measured' else 'not_assessed')}'>"
                  f"<span aria-hidden='true'>{glyph}</span> {rc.esc(word)}</span>")


def pct(value):
    v = number(value)
    return "" if v is None else f"{100 * v:.0f}%"


def count(value, noun):
    return f"{value} {noun}" + ("" if str(value) == "1" else "s")


def stratum_block(rows, simulated=False):
    if not rows:
        return rc.note("Performance by plasmid characteristic was not written for this run (recovery_by_replicon table absent). Nothing is claimed.")
    tools = sorted({r["tool"] for r in rows if r.get("tool")})
    cells = defaultdict(dict)
    for r in rows:
        # One line per analysis track: tools of different tracks see different reads, so their values are never read side by side as one.
        cells[(r.get("analysis_track", ""), r.get("feature_type", ""), r.get("label", ""))][r["tool"]] = r
    table = []
    for (track, feature, label) in sorted(cells):
        row = [track, FEATURE_TITLES.get(feature, feature.replace("_", " ")), label]
        for tool in tools:
            r = cells[(track, feature, label)].get(tool)
            if r is None or number(r.get("mean_completeness")) is None:
                row.append(rc.Raw("<span class='muted'>no value " + str(chip("not_assessed")) + "</span>"))
                continue
            state = "simulated" if simulated else "underpowered" if r.get("underpowered") == "true" else "measured"
            row.append(rc.Raw(f"{rc.esc(pct(r['mean_completeness']))} of the plasmid recovered, {rc.esc(count(r.get('n_plasmids'), 'plasmid'))} from {rc.esc(count(r.get('n_samples'), 'isolate'))} {chip(state)}"))
        table.append(row)
    return rc.Raw("<p>Mean share of each plasmid recovered (completeness), by a characteristic of the plasmid. Underpowered means the stratum has too few plasmids to read; it is shown, "
                  "never hidden. A failed run is not part of these means; see the tool status table.</p>" + rc.panel(["Track", "Characteristic", "Group"] + [display_tool_name(t) for t in tools], table, sortable=True))


def diagnosis_block(rows, simulated=False):
    if not rows:
        return rc.note("The error profile was not written for this run (plasmid_diagnosis table absent). Nothing is claimed.")
    table = []
    for r in sorted(rows, key=lambda r: (r.get("analysis_track", ""), r.get("tool", ""))):
        table.append([r.get("analysis_track", ""), display_tool_name(r.get("tool", "")), r.get("plasmids", "")] + [pct(r.get(f"share_{key}")) or rc.missing("not measured") for key, _ in OUTCOMES]
                     + [chip("simulated" if simulated else "underpowered" if (number(r.get("plasmids")) or 0) < FEW_PLASMIDS else "measured")])
    return rc.Raw("<p>What happens to each reference plasmid, for every tool alike (binners and tools that write sequences). The shares need not add to 100%: a plasmid can be both "
                  "fragmented and duplicated.</p>" + rc.panel(["Track", "Tool", "Plasmids"] + [title for _, title in OUTCOMES] + ["Evidence"], table, sortable=True))


def cost_block(rows, simulated=False):
    if not rows:
        return rc.note("Accuracy per unit of compute was not written for this run (cost table absent). Nothing is claimed.")
    table = []
    for r in sorted(rows, key=lambda r: (r.get("analysis_track", ""), r.get("task", ""), r.get("tool", ""))):
        value = number(r.get("endpoint_per_thread_hour"))
        interval = f" ({number(r.get('ci_low')):.3f} to {number(r.get('ci_high')):.3f})" if number(r.get("ci_low")) is not None and number(r.get("ci_high")) is not None else ""
        state = "measured" if r.get("status") == "ok" else "underpowered" if value is not None else "not_assessed"
        table.append([r.get("analysis_track", ""), r.get("task", ""), display_tool_name(r.get("tool", "")), r.get("isolates", ""), f"{value:.3f}{interval}" if value is not None else rc.missing(r.get("status", "not measured")),
                      r.get("peak_memory_gb", "") or rc.missing("not measured"), r.get("dominated_by", "") or "—", r.get("status", ""), chip("simulated" if simulated and state == "measured" else state)])
    return rc.Raw("<p>The ranking metric per thread-hour, with a study-clustered interval. A runtime is only comparable when the runs were on the same kind of machine. Tools are compared only when measured on the same isolates; results the ranking excludes for possible database overlap are excluded here too.</p>"
                  + rc.panel(["Track", "Task", "Tool", "Isolates", "Endpoint per thread-hour", "Peak memory (GB)", "Dominated by", "Status", "Evidence"], table, sortable=True))


def stress_block(rows):
    rows = [r for r in rows if r.get("row_type") == "threshold"]
    if not rows:
        return rc.note("No stress simulation was run for this report, so there are no failure thresholds. This is not evidence that a tool does not fail.")
    table = [[display_tool_name(r.get("tool", "")), r.get("knob", "").replace("_", " "), r.get("threshold", "") or rc.missing(r.get("status", "not reached")), r.get("status", ""), chip("simulated")]
             for r in sorted(rows, key=lambda r: (r.get("tool", ""), r.get("knob", "")))]
    return rc.Raw("<p><strong>Simulated truth only.</strong> The first value of one controlled condition at which a tool's endpoint fell below the share of the unchanged isolate "
                  "that was asked for. It shows where a tool breaks in that condition; it is not accuracy on real isolates and is never pooled with them.</p>"
                  + rc.panel(["Tool", "Condition", "First value below the level", "Status", "Evidence"], table, sortable=True))


def overlap_note(rows):
    """The strata and failure tables describe every run, including those the ranking leaves out; say which tools that affects."""
    tools = sorted({r.get("tool", "") for r in rows if r.get("overlap_status") == "possible_overlap"})
    if not tools:
        return ""
    return ("<p><strong>Possible database overlap:</strong> " + ", ".join(rc.esc(display_tool_name(t)) for t in tools) + " may have some of these plasmids in its own reference database. "
            "The two tables below include those runs, so read its figures there as possibly higher than on unseen plasmids; the ranking and the cost table leave them out "
            "when that exclusion is on.</p>")


def render(prefix, esc, link):
    """(nav_html, sections_html): always one section, so a reader of any report sees which questions this run could and could not answer."""
    read = lambda name: rc.read_tsv(f"{prefix}.{name}.tsv") or []  # noqa: E731
    downloads = "".join(f" <a href='{esc(link(f'{prefix}.{name}.tsv'))}' download>{esc(name.replace('_', ' '))} table</a>"
                        for name in ("recovery_by_replicon", "plasmid_diagnosis", "cost_accuracy", "stress_thresholds") if os.path.isfile(f"{prefix}.{name}.tsv"))
    lead = "Which tool does well for which plasmids, how it fails, and at what cost. " + esc(NOT_A_RANKING) + (" Download:" + downloads + "." if downloads else "")
    sheet = rc.read_tsv(os.path.join(os.path.dirname(os.path.abspath(prefix)), "samples.tsv")) or []
    simulated = bool(sheet) and all((r.get("truth_source") or "").strip() == "simulated" for r in sheet)
    body = (overlap_note(read("database_overlap")) + "<h3>By plasmid characteristic</h3>" + str(stratum_block(read("recovery_by_replicon"), simulated))
            + "<h3>How plasmids fail</h3>" + str(diagnosis_block(read("plasmid_diagnosis"), simulated))
            + "<h3>What it costs</h3>" + str(cost_block(read("cost_accuracy"), simulated))
            + "<h3>Where it breaks (simulated)</h3>" + str(stress_block(read("stress_thresholds"))))
    sections = str(rc.section(SECTION, "Which tool, for what", lead, body))
    return f"<a href='#{SECTION}'>Which tool, for what</a>", sections
