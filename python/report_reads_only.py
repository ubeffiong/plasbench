#!/usr/bin/env python3
"""HTML section for isolates without a reference (reads-only): what can be said about them, and what cannot.

build_html_report.py calls `render(prefix, esc, link)` once and places the returned (nav, sections) in the page. Nothing here is a score: the section says so first, every
chip carries a word and a shape (never colour alone), and a value that was not measured shows its reason, never a zero.

Tables read, written beside the leaderboard by stage 6:
  <prefix>.evidence_coverage.tsv          is the isolate within, partly within or outside the isolates the benchmark scored (python/evidence_coverage.py)
  <prefix>.reference_free_evidence.tsv    what can be observed about the predictions: tool agreement, depth consistency, graph closure, content (python/reference_free_evidence.py)
  <prefix>.reference_free_evidence.provenance.json
  <prefix>.reference_free_consensus.tsv   per contig that a tool put in a plasmid bin: how many of the tools that bin the isolate's own contigs agree (python/reference_free_checks.py)

Per isolate: the coverage state and the reason for each dimension; how far each tool's bins are from the other tools' (and why that is not independent evidence); then every
other evidence row, with whether the tool itself uses that evidence (python/tool_evidence_use.py). With no reads-only isolate the section says so and nothing else.
"""
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_common as rc  # noqa: E402
import report_evidence_charts as ch  # noqa: E402
from plasbench_common import display_tool_name, number  # noqa: E402

SECTION = "reads-only"
STATES = {"within": ("●", "Within"), "partial": ("◐", "Partly within"), "outside": ("■", "Outside"), "not_assessed": ("○", "Not assessed")}
CIRCULAR = {"yes": "yes: circular", "no": "no", "unknown": "unknown: not independent", "not_applicable": "-"}
CATEGORY_TITLES = {"depth_consistency": "Depth consistency within bins", "graph_closure": "Assembly-graph closure of bins", "content": "Replicon, relaxase, AMR and rRNA loci",
                   "structural": "Validated structural evidence", "isolate": "The isolate itself", "agreement": "Agreement between tools",
                   "read_mapping": "The reads mapped back onto the prediction", "kmer_support": "k-mer support of the prediction by the reads",
                   "core_genes": "Universal single-copy marker genes on the prediction"}
NOT_SCORE = ("None of this is a score or a measure of accuracy. There is no reference for these isolates, so nothing was compared with a truth; no ranking, comparison or "
             "recommendation reads it, and it has not been checked against isolates whose reference is known. Read it as description.")


def chip(state):
    glyph, word = STATES.get(state, ("○", state or "Not assessed"))
    return rc.Raw(f"<span class='rpt-cover rpt-cover-{rc.esc(state)}'><span aria-hidden='true'>{glyph}</span> {rc.esc(word)}</span>")


def bar(value, text):
    """A 0 to 1 dissimilarity as a bar with its number beside it (the number is the information; the bar is an aid)."""
    width = max(0.0, min(1.0, value)) * 100
    return rc.Raw(f"<span class='rpt-dis'><span class='rpt-dis-bar'><i style='width:{width:.0f}%'></i></span> {rc.esc(text)}</span>")


def shown(value, status):
    return value if value != "" else rc.missing(status or "not measured", "—")


def coverage_block(rows):
    if not rows:
        return rc.note("Evidence coverage was not written for this isolate (stage 6 writes it when the sample has no reference).")
    overall = rows[0].get("overall", "")
    why = [[r.get("dimension", "").replace("_", " "), shown(r.get("value", ""), r.get("state", "")), chip(r.get("state", "")), r.get("reason", "")] for r in rows]
    meaning = {"within": "Every dimension is inside what the benchmark scored.", "partial": "Some dimension is not covered or could not be judged.",
               "outside": "Nothing the benchmark scored shares this isolate's platform or Gram group."}.get(overall, "")
    return rc.Raw(f"<p><strong>Evidence coverage:</strong> {chip(overall)} {rc.esc(meaning)} It says whether the benchmark scored isolates like this one; "
                  f"it does not say a reconstruction is correct.</p><details><summary>Why, dimension by dimension</summary>"
                  + rc.panel(["Dimension", "This isolate", "State", "Reason"], why, sortable=False) + "</details>")


def agreement_block(rows):
    pairs = {(r["tool"]): r for r in rows if r.get("metric") == "mean_pairwise_dissimilarity"}
    eligible = {r["tool"]: r for r in rows if r.get("metric") == "eligible_tools"}
    if not pairs:
        return rc.note("No tool output could be compared: agreement needs tools that group the isolate's own contigs.")
    table = []
    for tool, r in sorted(pairs.items()):
        value = number(r.get("value"))
        table.append([display_tool_name(tool), bar(value, f"{value:.3f}") if value is not None else rc.missing(r.get("status", "not measured")),
                      eligible.get(tool, {}).get("value", "") or "—", r.get("status", "")])
    return rc.Raw("<p>How far each tool's bins are from the other tools' bins over the isolate's own contigs (0 = identical, 1 = nothing shared). <strong>Tools that agree can be "
                  "wrong together:</strong> every tool bins the same assembly, so agreement is not independent evidence. A tool that writes other sequences "
                  "(a reassembler) cannot be compared and says so.</p>" + rc.panel(["Tool", "Mean dissimilarity to the others", "Tools compared", "Status"], table, sortable=True))


def consensus_block(rows):
    """How many of the tools that bin the isolate's own contigs placed each contig; the contigs only one tool placed that carry an AMR gene or an insertion sequence."""
    if not rows:
        return ""
    classes = defaultdict(int)
    for r in rows:
        classes[r.get("agreement_class", "")] += 1
    counts = ", ".join(f"{name.replace('_', ' ')} {classes[name]}" for name in ("all", "majority", "minority", "single_tool", "not_assessed") if classes.get(name))
    flagged = [[r["contig"], shown(r.get("length", ""), ""), r.get("tools_assigning", ""), r.get("amr_loci", "") or "—", r.get("is_loci", "") or "—"]
               for r in rows if r.get("flag") == "uncertain"]
    note = ("<p>Contigs that at least one tool put in a plasmid bin, by how many of the tools that bin this isolate's own contigs agree: " + rc.esc(counts) + ". "
            "<strong>Agreement is not independent evidence</strong>: every tool bins the same assembly, and short reads cannot say which molecule owns a repeat.</p>")
    table = (rc.panel(["Contig", "Length", "Placed only by", "AMR loci", "Insertion sequence loci"], flagged, sortable=True) if flagged else
             "<p class='muted'>No contig placed by a single tool carries an AMR gene or an insertion sequence (or no caller ran to say).</p>")
    return rc.Raw("<h4>Consensus between tools</h4>" + note + "<p>Marked uncertain: placed by one tool only, and carrying an AMR gene or an insertion sequence.</p>" + str(table))


def switch_block(rows):
    """Switches whose pairings the data alone cannot settle, from the posterior-graph track's reference sampler (RUN_POSTERIOR_GRAPH=1)."""
    rows = [r for r in rows if r.get("producer") == "plasbench-flow-reference"]
    if not rows:
        return ""
    open_ones = [r for r in rows if r.get("abstain") == "yes"]
    unreliable = any(r.get("quality") == "unreliable" for r in rows)
    note = (f"<p>The assembly graph has {len(rows)} switch(es), segments with more than one way in or out; {len(open_ones)} abstain. A switch abstains when the depth and link evidence "
            "fit more than one way of pairing its flanks, so <strong>no tool can say which flanks belong together there</strong>. This is a property of the graph and the reads, not of a tool, "
            "and it is not a score. Experimental.</p>"
            + ("<p class='muted'>The sampler did not settle (candidate walks cut short or chains disagreeing), so every switch abstains.</p>" if unreliable else ""))
    table = (rc.panel(["Segment", "Entropy from the data", "Entropy with the parsimony prior", "Pairings seen"],
                      [[r["unitig_id"], r.get("switch_entropy", ""), r.get("posterior_entropy", "") or "—", r.get("configurations_seen", "")] for r in open_ones], sortable=True)
             if open_ones else "<p class='muted'>No switch abstains.</p>")
    return rc.Raw("<h4>Switches the graph leaves open</h4>" + note + str(table))


BIN_COLUMNS = [("replicon_status", "Replicon"), ("mobility_status", "Mobility"), ("maintenance_status", "Maintenance"), ("contamination_status", "Chromosomal markers"),
               ("depth_status", "Copy number"), ("structure_status", "Structure")]


def bin_block(rows):
    """The per-bin biological check (bin_scorecard.py): one row per predicted bin, a status per category and the reason of anything that is not ok. Not a score, not calibrated."""
    if not rows:
        return ""
    marks = {"ok": "ok", "flag": "flag", "fail": "FAIL", "not_measured": "not measured"}
    table = []
    for r in sorted(rows, key=lambda r: (r["tool"], r["bin_id"])):
        cells = [marks.get(r.get(column, ""), r.get(column, "")) for column, _ in BIN_COLUMNS]
        table.append([r["tool"], r["bin_id"], f"{int(r['length_bp'] or 0):,} bp", r.get("rep_names", "") or "—"] + cells + [r["summary"].replace("_", " ")])
    lead = ("<p>For every bin a tool predicted, does its content make sense for a self-replicating plasmid and do its contigs belong together? Each cell is <strong>ok</strong>, a "
            "<strong>flag</strong> (look at it: no replicon found, a large bin with no mobility genes, one chromosomal marker), a <strong>FAIL</strong> (a chimera or contamination "
            "candidate: two alleles of one replicon, several chromosomal markers, two groups of copy number) or <strong>not measured</strong> (a caller or the reads were not available; "
            "never read as ok). These are checks with uncalibrated thresholds, not a score, and nothing ranks by them. Copy number is relative to an estimate of the chromosome from "
            "long contigs in no bin. The reasons are in the <code>bin_checks</code> table.</p>")
    return rc.Raw("<h4>Does each predicted bin make biological sense?</h4>" + lead
                  + str(rc.panel(["Tool", "Bin", "Length", "Replicons"] + [label for _, label in BIN_COLUMNS] + ["Summary"], table, sortable=True)))


OUTCOME_WORDS = {"clean": "clean", "merged": "two plasmids in one bin", "contaminated": "chromosome in the bin"}
SUMMARY_ORDER = ("no_flags", "review", "suspect", "not_assessed")


def bin_truth_block(outcomes, bins, validation):
    """The per-bin check set against the truth, for isolates that have a reference (bin_scorecard_validation.py): how many bins of each truth outcome got each summary, and how each rule
    behaved. Descriptive and uncalibrated; the reference is read after the check and nothing here changes a score."""
    if not outcomes:
        return ""
    summary = {(r["sample"], r["tool"], r["bin_id"]): r.get("summary", "") for r in bins}
    counts = defaultdict(int)
    for r in outcomes:
        counts[(r["outcome"], summary.get((r["sample"], r["tool"], r["bin_id"]), "not_assessed") or "not_assessed")] += 1
    table = [[OUTCOME_WORDS.get(o, o)] + [str(counts[(o, s)]) for s in SUMMARY_ORDER] + [str(sum(counts[(o, s)] for s in SUMMARY_ORDER))] for o in OUTCOME_WORDS if any(counts[(o, s)] for s in SUMMARY_ORDER)]
    rules = [r for r in validation if r.get("size_band") in ("all", "") and r.get("bins")]
    rule_table = [[r["rule"].replace("_", " "), r["predicts"].replace("_", " "), r["isolates"], r["bins"], r.get("sensitivity") or "too few", r.get("specificity") or "too few",
                   r.get("ppv") or "too few"] for r in rules]
    lead = ("<p>For isolates with a reference: each predicted bin was compared with the truth after the check was made. A useful check would put the merged and chromosome-containing bins in "
            "<strong>review</strong> or <strong>suspect</strong> and the clean ones in <strong>no flags</strong>. With few isolates the counts say little, and a blank is not a zero. "
            "The thresholds are uncalibrated, and bins whose truth was itself marker-labelled are left out of the replicon and mobility rules, which would otherwise be circular.</p>")
    return rc.Raw("<h4>Does the per-bin check agree with the truth?</h4>" + lead
                  + str(rc.panel(["Truth outcome of the bin", "no flags", "review", "suspect", "not assessed", "All"], table, sortable=False))
                  + (str(rc.panel(["Rule", "Predicts", "Isolates", "Bins", "Sensitivity", "Specificity", "Positive predictive value"], rule_table, sortable=True)) if rule_table else ""))


CLAIM_LABELS = [("sequence_supported", "Bases in the reads"), ("plasmid_derived", "Plasmid, not chromosome"), ("molecule_membership", "One molecule"), ("structure_order", "Order of the pieces"),
                ("circular_closure", "Ends join"), ("cargo_context", "AMR / IS placement")]


def audit_block(claims, identifiability, steps, alternatives=()):
    """What the evidence supports, contradicts or leaves open, claim by claim (pefr_audit.py). A state, never a number, and not a score."""
    if not claims:
        return ""
    tools = sorted({r["tool"] for r in claims})
    cell = {(r["tool"], r["claim"]): r for r in claims}
    mark = lambda r: r["state"].replace("_", " ") + (" *" if r.get("threshold_stable") == "no" else "")
    rows = [[t] + [mark(cell[(t, c)]) if (t, c) in cell else "" for c, _ in CLAIM_LABELS] for t in tools]
    order = ("not_identifiable", "supported_not_unique", "resolved")      # the most cautious of the readings (the sampler's and the graph model's) is the isolate's
    ident = sorted(identifiability, key=lambda r: order.index(r["state"]) if r.get("state") in order else len(order))
    state = ident[0] if ident else None
    lead = ("<p>Each column is a separate claim and each cell what the evidence says about it: <strong>supported</strong> (the reads or the graph support it), <strong>contradicted</strong>, "
            "<strong>prior only</strong> or <strong>shared only</strong> (only annotation, or only agreement between tools that bin the same assembly, point that way), neutral or not measured. "
            "These are states, not probabilities, from thresholds that are not calibrated; they are not a score and nothing ranks by them. A <strong>*</strong> marks a state that changes when a threshold is moved by 10 %. "
            "The reads are the data the assembly was built from, so checking against them is internal consistency, not independent validation.</p>")
    if state:
        lead += (f"<p>Can short reads settle the structure of this isolate? <strong>{rc.esc(state['state'].replace('_', ' '))}</strong>: {rc.esc(state.get('reason', ''))}.</p>")
    todo = sorted({(r["step"], r["because"]) for r in steps if r["step"] != "none_needed_for_the_claims_assessed"})
    alts = ("<h5>Explanations the evidence leaves open</h5><ul>" + "".join(f"<li><strong>{rc.esc(r['tool'])}</strong>: {rc.esc(r['alternative'].replace('_', ' '))} ({rc.esc(r['because'])})</li>" for r in alternatives) + "</ul>") if alternatives else ""
    more = ("<h5>What would settle what is left open</h5><ul>" + "".join(f"<li><strong>{rc.esc(s.replace('_', ' '))}</strong>: {rc.esc(b)}</li>" for s, b in todo) + "</ul>") if todo else ""
    return rc.Raw("<h4>What the evidence supports, claim by claim</h4>" + lead + str(rc.panel(["Prediction"] + [label for _, label in CLAIM_LABELS], rows, sortable=True)) + alts + more)


def posterior_block(rows, depth, junctions):
    """Five explanations of each prediction scored against each other (pefr_posterior.py), and the junctions the reads support (pefr_evidence.py). Expert values, not calibrated."""
    if not rows:
        return ""
    table = [[display_tool_name(r["tool"]), r["top_hypothesis"].replace("_", " ") or "-", f"{float(r['top_probability']):.2f}" if r["top_probability"] else "-",
              r["second_hypothesis"].replace("_", " ") or "-", r["resolved"].replace("_", " ")] for r in rows]
    facts = (f" {len(depth)} contig(s) have a GC-corrected copy ratio and {len(junctions)} junction(s) between record ends have a likelihood (download the tables)." if depth or junctions else "")
    return rc.Raw("<h4>Five explanations scored against each other</h4><p>The audit's evidence families put in one model: plasmid, chromosomal segment, chimeric join, collapsed or duplicated "
                  "repeat, unsupported sequence. The numbers start from the maintainer's own values and have not been calibrated, so they are <strong>not</strong> accuracy and nothing ranks by them; "
                  "<strong>unresolved</strong> means the evidence does not separate the two leading explanations." + facts + "</p>"
                  + rc.panel(["Prediction", "Leading explanation", "Probability", "Next", "Resolved?"], table, sortable=True))


def evidence_block(rows):
    rest = [r for r in rows if r.get("category") != "agreement"]
    if not rest:
        return ""
    table = [[CATEGORY_TITLES.get(r["category"], r["category"]), display_tool_name(r["tool"]) if r.get("tool") else "(the isolate)", r.get("metric", "").replace("_", " "),
              shown(r.get("value", ""), r.get("status", "")), r.get("status", ""), CIRCULAR.get(r.get("tool_uses_same_evidence", ""), r.get("tool_uses_same_evidence", ""))]
             for r in rest]
    return rc.Raw("<details><summary>All other reference-free evidence for this isolate</summary><p>\"Tool uses this evidence\" says whether the tool's own method takes it as "
                  "input (config/tool_evidence_use.tsv, each claim with its source). If it does, finding it on that tool's bins is circular. Unknown is never read as independent. "
                  "A blank value was not measured; it is not zero.</p>"
                  + rc.panel(["Evidence", "Tool", "Metric", "Value", "Status", "Tool uses this evidence"], table) + "</details>")


COHORT_STATUS = {"no_scores": "there are no scored isolates, so nothing was tested", "too_few_clusters": "too few independent clusters of isolates for either half of the test",
                 "no_evidence": "no reference-free evidence was available to test", "evaluated": "enough independent clusters: each metric has its own status in the table"}


def validation_block(prefix, esc, link):
    """The hidden-reference validation (HIDDEN_REFERENCE_VALIDATION=on), or "" when it was not run: whether any reference-free evidence tracks accuracy."""
    path = f"{prefix}.hidden_reference_validation.provenance.json"
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError):
        return str(rc.note("The hidden-reference validation was run but its record could not be read; re-run stage 6.", "caution"))
    status = str(record.get("cohort_status", ""))
    counts = {k: v for k, v in (record.get("status_counts") or {}).items() if v}
    validated = record.get("metrics_validated") or []
    downloads = "".join(f" <a href='{esc(link(f'{prefix}.hidden_reference_validation.{ext}'))}' download>{label}</a>" for ext, label in (("tsv", "table"), ("provenance.json", "record"))
                        if os.path.isfile(f"{prefix}.hidden_reference_validation.{ext}"))
    lead = (f"<p>Does any of this evidence track real accuracy? The reference of each scored isolate was hidden and each metric was compared with the outcome across tools within an isolate, "
            f"with the isolates in independent clusters and a discovery / held-out split fixed beforehand. <strong>Cohort status: {esc(status)}</strong>: {esc(COHORT_STATUS.get(status, 'see the record'))}. "
            f"{esc(record.get('scored_isolates', '?'))} scored isolate(s) in {esc(record.get('independence_clusters', '?'))} cluster(s). "
            + (f"Metric statuses: {esc(', '.join(f'{k} {v}' for k, v in counts.items()))}. " if counts else "No metric could be tested. ")
            + (f"{len(validated)} metric(s) validated for all tools and for the tools that do not use that evidence." if validated else
               "No metric is validated, so every metric above stays a description and none may be read as a measure of accuracy.")
            + " Descriptive: it changes no score." + (f" Download:{downloads}." if downloads else "") + "</p>")
    return "<h3>Hidden-reference validation</h3>" + lead


def audit_charts(prefix):
    """Charts of the fusion audit and the posterior-graph scoring, drawn from their tables when the run wrote them. Counts and listed values only."""
    out = []
    ablation = rc.read_tsv(f"{prefix}.pefr_ablation.tsv") or []
    if ablation:
        total = Counter(r.get("dropped_family") or "?" for r in ablation)
        changed = Counter(r.get("dropped_family") or "?" for r in ablation if (r.get("changed") or "").lower() in ("yes", "true", "1"))
        out.append(ch.bar_chart("How many claims change when one evidence family is removed",
                                [{"label": f.replace("_", " "), "value": float(changed[f]), "note": f"of {total[f]}"} for f in sorted(total)], "claims that change state"))
    sensitivity = rc.read_tsv(f"{prefix}.pefr_sensitivity.tsv") or []
    if sensitivity:
        out.append(ch.bar_chart("How many claims change when a rule's thresholds move",
                                [{"label": f"{r.get('rule_id', '')}: {(r.get('claim') or '').replace('_', ' ')} ×{r.get('factor', '')}", "value": ch.number(r.get("predictions_changed")),
                                  "note": f"of {r.get('predictions_assessed', '')}"} for r in sensitivity[:40]], "predictions that change state"))
    graph = rc.read_tsv(f"{prefix}.posterior_graph.tsv") or []
    if graph:
        out.append(ch.bar_chart("Calibration error of the graph posterior, per tool and stratum",
                                [{"label": f"{r.get('sample', '')} {r.get('tool', '')}: {r.get('stratum', '')}", "tool": r.get("tool", ""), "value": ch.number(r.get("ece")),
                                  "note": ""} for r in graph[:40]], "expected calibration error (0 is best)", hi=1.0))
    return "<h3>Audit of the evidence fusion</h3>" + "".join(f"<div class='ev-figure'>{c}</div>" for c in out) if out else ""


def render(prefix, esc, link):
    """(nav_html, sections_html): always one section, so a reader of any report learns whether the run had isolates without a reference."""
    coverage = rc.read_tsv(f"{prefix}.evidence_coverage.tsv") or []
    evidence = rc.read_tsv(f"{prefix}.reference_free_evidence.tsv") or []
    by_cover, by_evidence, by_consensus = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in rc.read_tsv(f"{prefix}.reference_free_consensus.tsv") or []:
        by_consensus[r["sample"]].append(r)
    by_switch = defaultdict(list)
    for r in rc.read_tsv(f"{prefix}.posterior_switches.tsv") or []:
        by_switch[r["sample"]].append(r)
    by_claim, by_ident, by_step, by_alt, by_post = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    by_depth, by_junction, by_bin = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in rc.read_tsv(f"{prefix}.bin_scorecard.tsv") or []:
        by_bin[r["sample"]].append(r)
    for name, target in (("pefr_claims", by_claim), ("pefr_identifiability", by_ident), ("pefr_next_steps", by_step), ("pefr_alternatives", by_alt), ("pefr_posterior_summary", by_post),
                         ("pefr_depth", by_depth), ("pefr_junctions", by_junction)):
        for r in rc.read_tsv(f"{prefix}.{name}.tsv") or []:
            target[r["sample"]].append(r)
    for r in coverage:
        by_cover[r["sample"]].append(r)
    for r in evidence:
        by_evidence[r["sample"]].append(r)
    samples = sorted(set(by_cover) | set(by_evidence))
    downloads = "".join(f" <a href='{esc(link(f'{prefix}.{name}.tsv'))}' download>{esc(name.replace('_', ' '))} table</a>"
                        for name in ("evidence_coverage", "reference_free_evidence", "reference_free_consensus", "posterior_switches", "pefr_claims", "pefr_alternatives", "pefr_ablation", "pefr_sensitivity", "pefr_posterior_summary", "pefr_posterior", "pefr_depth", "pefr_junctions", "pefr_masks", "pefr_cross_isolate", "pefr_calibration", "bin_scorecard", "bin_checks") if os.path.isfile(f"{prefix}.{name}.tsv"))
    lead = ("Isolates with no reference sequence are reconstructed but cannot be scored. " + esc(NOT_SCORE) + (" Download:" + downloads + "." if downloads else ""))
    if not samples:
        body = rc.note("No isolate without a reference was found in this run, or its tables were not written (REFERENCE_FREE_EVIDENCE_SCOPE=off). Every isolate here was scored.", "good")
    else:
        parts = []
        for sample in samples:
            rows = by_evidence.get(sample, [])
            descriptors = {r["metric"]: r for r in rows if r.get("category") == "isolate"}
            facts = ", ".join(f"{m.replace('input_', '').replace('_', ' ')} {descriptors[m]['value']}" for m in
                              ("input_assembly_size_bp", "input_contig_count", "input_n50", "input_gc_percent", "read_depth_x") if descriptors.get(m, {}).get("value"))
            parts.append(f"<div class='rpt-isolate'><h3>{esc(sample)}</h3>" + (f"<p class='muted'>{esc(facts)}</p>" if facts else "")
                         + str(coverage_block(by_cover.get(sample, []))) + "<h4>Agreement between tools</h4>" + str(agreement_block(rows)) + str(consensus_block(by_consensus.get(sample, []))) + str(switch_block(by_switch.get(sample, []))) + str(audit_block(by_claim.get(sample, []), by_ident.get(sample, []), by_step.get(sample, []), by_alt.get(sample, []))) + str(posterior_block(by_post.get(sample, []), by_depth.get(sample, []), by_junction.get(sample, []))) + str(bin_block(by_bin.get(sample, []))) + str(evidence_block(rows)) + "</div>")
        body = "".join(parts)
    sections = str(rc.section(SECTION, "Isolates without a reference", lead, body + audit_charts(prefix) + validation_block(prefix, esc, link)))
    truth = str(bin_truth_block(rc.read_tsv(f"{prefix}.bin_truth_outcomes.tsv") or [], rc.read_tsv(f"{prefix}.bin_scorecard.tsv") or [],
                                rc.read_tsv(f"{prefix}.bin_scorecard_validation.tsv") or []))
    sections = str(rc.section(SECTION, "Isolates without a reference", lead, body + validation_block(prefix, esc, link) + (("<h3>Per-bin check against the truth (isolates with a reference)</h3>" + truth) if truth else "")))
    return f"<a href='#{SECTION}'>Isolates without a reference</a>", sections
