#!/usr/bin/env python3
"""Report section `consensus`: do the tools repeat each other, and how well supported is each plasmid contig? Drawn only from the tables consensus_evidence.py wrote.

Nothing here scores or ranks a tool. Every count carries its denominator, a blank is "not available" and never zero, a tier is a rule's output and not a measurement, and
a diversity number without truth labels or with few isolates is marked as such.

  section(tables, links)   the section's HTML, or "" when no table has a row
  missing()                the section saying why nothing was drawn

Standard library only.
"""
import html
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_repeat_aware as rra  # noqa: E402  (the shared table, number and bar helpers)

TIER_CLASSES = (("1", "#1b7837"), ("2", "#d9d98c"), ("3", "#b2182b"), ("", "#999999"))
TIER_NAMES = {"1": "Tier 1: independent families agree", "2": "Tier 2: uncertain", "3": "Tier 3: conflict or likely chromosomal", "": "No tier: no family majority"}
MAX_CONTIG_ROWS = 300
HOW = ("<details><summary>How to read this section</summary><p>The tools are grouped into <em>evidence families</em>: a tool that repeats another's evidence (gplas2 seeded by "
       "MOB-recon, PlasmidEC, which votes over RFPlasmid, PlaScope and Platon) adds no second vote. A contig is <strong>tier 1</strong> when a strict majority of the independent "
       "families that could assess it call it plasmid, at least two of them, and the contigs they agree on hold a replicon or relaxase hit from MOB-recon; <strong>tier 2</strong> "
       "when one family called it and it carries an insertion sequence or resistance gene, or is short and repeat-like, or the agreed group has no replicon; "
       "<strong>tier 3</strong> when families conflict, or one family called it at chromosomal depth with no replicon. Every row names the rule that decided it.</p>"
       "<p>The diversity table asks the question that decides whether combining tools can help at all: do two tools make <em>different</em> mistakes? Yule's Q near 1 says they are "
       "right and wrong together, so a consensus cannot add much; near 0 or below says they err on different contigs. The share found by only one tool is the room a union has. "
       "It needs contigs with truth labels, and an interval needs at least five isolates.</p><p><strong>A tier is the output of a rule with fixed thresholds, not a measurement "
       "of whether the contig is a plasmid.</strong> No cohort has yet shown tier 1 contigs to be right more often than tier 2 or 3. Bin diagnostics are suggestions: nothing is "
       "split or merged. The typical-size check uses wide, approximate ranges from reviews and flags a size outside them, never a verdict. This section changes no score or rank.</p></details>")


def esc(text):
    return html.escape(str(text), quote=True)


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def _counts(rows, key):
    out = {}
    for r in rows:
        out[r.get(key, "")] = out.get(r.get(key, ""), 0) + 1
    return out


def overview(contigs, summary):
    """Tier counts over every tiered contig, then per isolate, with the isolates that could not be tiered and why."""
    out = ["<h3 id='cs-a'>A. How well supported are the plasmid contigs?</h3>"]
    isolates = summary.get("isolates", [])
    tiered = [i for i in isolates if i.get("tier_counts")]
    skipped = summary.get("isolates_without_tiers", {})
    if not contigs:
        out.append("<div class='panel'><p>No contig was tiered: %d isolate(s) were read, %d had two or more independent evidence families, and a tier needs both a plasmid call and two "
                   "families that could assess the contig.</p></div>" % (len(isolates), len(tiered)))
    else:
        counts = _counts(contigs, "tier")
        total = len(contigs)
        out.append("<p class='lead'>%d plasmid-called contig(s) in %d isolate(s): %s. Tier shares are of these contigs only; a contig no tool called plasmid has no row.</p>"
                   % (total, len({r['sample'] for r in contigs}),
                      "; ".join("%s %d" % (TIER_NAMES[t], counts.get(t, 0)) for t in ("1", "2", "3", "") if counts.get(t))))
        per = {}
        for r in contigs:
            per.setdefault(r["sample"], {"sample": r["sample"], "1": 0, "2": 0, "3": 0, "": 0})[r.get("tier", "")] += 1
        rows = [dict(v, **{"n": str(sum(v[k] for k in ("1", "2", "3", "")))}) for _, v in sorted(per.items())]
        out.append(rra.bars([{"label": r["sample"], "1": r["1"], "2": r["2"], "3": r["3"], "": r[""]} for r in rows][:60], TIER_CLASSES, lambda r: r["label"]))
        out.append(rra.legend([(TIER_NAMES[k], c) for k, c in TIER_CLASSES]))
    if skipped:
        out.append("<details><summary>%d isolate(s) not tiered, and why</summary>%s</details>" % (
            len(skipped), rra.table([{"sample": k, "reason": v} for k, v in sorted(skipped.items())], (("sample", "Isolate"), ("reason", "Why")))))
    return "".join(out)


def contig_table(contigs, link=""):
    out = ["<h3 id='cs-b'>B. Contig by contig</h3>"]
    shown = [r for r in contigs if r.get("tier") in ("1", "2", "3")]
    shown.sort(key=lambda r: ({"1": 0, "3": 1, "2": 2}.get(r.get("tier"), 3), r.get("sample", ""), -int(_number(r.get("length")) or 0)))
    if not shown:
        out.append("<div class='panel'><p>Not available: no contig has a tier.</p></div>")
        return "".join(out)
    more = len(shown) - MAX_CONTIG_ROWS
    out.append("<p class='lead'>Which families called each contig, what MOB-recon found on it and the rule that decided its tier. The first %d of %d%s.</p>" % (
        min(len(shown), MAX_CONTIG_ROWS), len(shown), " (the rest are in the downloadable table)" if more > 0 else ""))
    out.append(rra.table(shown[:MAX_CONTIG_ROWS], (
        ("sample", "Isolate"), ("contig", "Contig"), ("length", "bp", "number"), ("depth_ratio_to_chromosome", "Depth vs chromosome", "number"), ("tier", "Tier"),
        ("rule_id", "Rule"), ("families_plasmid", "Families: plasmid"), ("families_not_plasmid", "Families: not plasmid"), ("dependent_tools_plasmid", "Repeating tools"),
        ("mob_assignment", "MOB cluster"), ("mob_rep_type", "Replicon"), ("mob_relaxase_type", "Relaxase"), ("amr_loci", "AMR loci", "number"), ("is_loci", "IS loci", "number"),
        ("truth_label", "Truth"), ("reason", "Reason"))))
    labelled = [r for r in contigs if r.get("truth_label") in ("PLASMID", "CHROMOSOME") and r.get("tier") in ("1", "2", "3")]
    if labelled:
        grid = {}
        for r in labelled:
            grid.setdefault(r["tier"], {"PLASMID": 0, "CHROMOSOME": 0})[r["truth_label"]] += 1
        rows = [{"tier": TIER_NAMES[t], "plasmid": str(v["PLASMID"]), "chromosome": str(v["CHROMOSOME"]), "n": str(v["PLASMID"] + v["CHROMOSOME"]),
                 "share": "%.3f" % (v["PLASMID"] / (v["PLASMID"] + v["CHROMOSOME"]))} for t, v in sorted(grid.items())]
        out.append("<h4>Tier against the reference label (descriptive; contigs the reference calls plasmid or chromosome only)</h4>" + rra.table(rows, (
            ("tier", "Tier"), ("plasmid", "Reference plasmid", "number"), ("chromosome", "Reference chromosome", "number"), ("n", "Contigs", "number"), ("share", "Share plasmid", "number")),
            "A first look at whether a higher tier is more often a plasmid. It is not a test and not a calibration; the evaluation record says whether it holds."))
    return "".join(out)


def diversity_panel(diversity):
    out = ["<h3 id='cs-c'>C. Do the tools make different mistakes?</h3>"]
    rows = [r for r in diversity if r.get("status") not in ("", None)]
    if not rows:
        out.append("<div class='panel'><p>Not available: the diversity table needs contigs with a truth label (PLASMID or CHROMOSOME) and two tools that assessed the same isolate.</p></div>")
        return "".join(out)
    rows = sorted(rows, key=lambda r: (r.get("same_family") == "yes", _number(r.get("yule_q")) if _number(r.get("yule_q")) is not None else 2.0))
    out.append("<p class='lead'>For each pair of tools, over contigs with a truth label, pooled over isolates; intervals resampled over isolates (five or more isolates). "
               "Pairs in one evidence family are listed last: they repeat each other by construction.</p>")
    out.append(rra.table(rows, (
        ("tool_a", "Tool A"), ("tool_b", "Tool B"), ("same_family", "Same family"), ("n_isolates", "Isolates", "number"), ("n_contigs", "Contigs", "number"),
        ("yule_q", "Yule's Q", "number"), ("yule_q_ci_low", "95% low", "number"), ("yule_q_ci_high", "95% high", "number"), ("kappa", "Kappa", "number"),
        ("share_found_by_only_one", "Plasmid bases found by only one", "number"), ("union_recall_bp", "Union recall", "number"),
        ("intersection_precision_bp", "Intersection precision", "number"), ("status", "Status"))))
    return "".join(out)


def bin_panel(bins):
    out = ["<h3 id='cs-d'>D. Bins that look merged or fragmented</h3>"]
    flagged = [r for r in bins if r.get("diagnostic")]
    if not bins:
        out.append("<div class='panel'><p>Not available: no tool wrote bins on the shared contigs for an isolate with two evidence families.</p></div>")
        return "".join(out)
    out.append("<p class='lead'>%d bin(s) read, %d flagged. A flag is a suggestion from depth, replicon and size: nothing is split or merged here and no score changes.</p>" % (len(bins), len(flagged)))
    if flagged:
        out.append(rra.table(flagged, (
            ("sample", "Isolate"), ("tool", "Tool"), ("bin", "Bin"), ("bp", "bp", "number"), ("mean_depth", "Mean depth", "number"), ("mob_rep_types", "Replicons"),
            ("diagnostic", "Diagnostic"), ("diagnostic_with", "Spans"), ("size_family", "Size family"), ("size_range_bp", "Typical bp"), ("size_check", "Size check"),
            ("suggested_resolution", "Suggestion"))))
    return "".join(out)


def left_out_panel(summary):
    out = ["<h3 id='cs-e'>E. What was read, and what was left out</h3>"]
    isolates = summary.get("isolates", [])
    if not isolates:
        return ""
    rows = [{"sample": i.get("sample", ""), "identity": i.get("assembly_identity", ""), "tools": ", ".join(i.get("tools_used", [])),
             "families": ", ".join(i.get("families_voting", [])), "depth": i.get("chromosome_depth_source", ""), "mob": "yes" if i.get("mob_report") else "no"} for i in isolates]
    out.append("<p class='lead'>Per isolate: whether the graph is this assembly's graph (by sequence), the tools and families that voted, where the chromosome depth came from, and whether "
               "MOB-recon's report was found (without it replicon evidence is <em>not assessed</em>, never absent).</p>")
    out.append(rra.table(rows, (("sample", "Isolate"), ("identity", "Assembly identity"), ("tools", "Tools read"), ("families", "Families voting"),
                                ("depth", "Chromosome depth from"), ("mob", "MOB-recon report"))))
    left = summary.get("tools_left_out", {})
    if left:
        flat = [{"sample": s, "tool": t, "reason": r} for s, d in sorted(left.items()) for t, r in sorted(d.items())]
        out.append("<details><summary>%d tool result(s) left out, with the reason</summary>%s</details>" % (
            len(flat), rra.table(flat, (("sample", "Isolate"), ("tool", "Tool"), ("reason", "Why")))))
    return "".join(out)


def derived_panel(rows):
    out = ["<h3 id='cs-f'>F. Fused methods beside the tools they are built from</h3>"]
    if not rows:
        out.append("<div class='panel'><p>Not run: no fused method was scored (switch one on with <code>RUN_CONSENSUS_K=1</code>, <code>RUN_CONSENSUS_K_RULES=1</code> or "
                   "<code>RUN_CONSENSUS_MOB_GPLAS2=1</code>; each needs the tools it reads to have run). A derived arm is in no ranking: it is built from tools that are already ranked.</p></div>")
        return "".join(out)
    tools = sorted({r["derived_tool"] for r in rows})
    out.append("<p class='lead'>%d fused method(s). Each is built from the other tools' recorded outputs, scored like any prediction, and <strong>left out of every ranking</strong> and of every "
               "comparison among independent tools, so it moves no other tool's rank. Below, its mean over the isolates it ran on, against the same isolates for each parent, for the "
               "best parent of each isolate (an oracle: it picks the best after seeing the score) and for the best trivial baseline. Wins, ties and losses are counts of isolates. "
               "No test and no rank: whether a fused method beats its parents is decided by the evaluation record under its conditions, not by this table.</p>" % len(tools))
    out.append(rra.table(rows, (
        ("derived_tool", "Fused method"), ("analysis_track", "Track"), ("metric_label", "Measure"), ("n_isolates", "Isolates", "number"), ("mean_value", "Mean", "number"),
        ("comparison", "Compared with"), ("comparator", "Tool"), ("comparator_mean", "Its mean", "number"), ("n_paired", "Paired isolates", "number"),
        ("mean_difference", "Mean difference", "number"), ("wins", "Wins", "number"), ("ties", "Ties", "number"), ("losses", "Losses", "number"), ("exploratory", "Exploratory"),
        ("note", "Note"))))
    return "".join(out)


def read_summary(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def section(tables, links="", summary=None):
    """The report section's HTML, or "" when the contig, bin and diversity tables have no row and no isolate was read."""
    summary = summary or {}
    contigs, bins, diversity = tables.get("consensus_contigs", []), tables.get("consensus_bins", []), tables.get("tool_diversity", [])
    derived = tables.get("derived_arm", [])
    if not (contigs or bins or diversity or derived or summary.get("isolates")):
        return ""
    return ("<section id='consensus'><h2>Tool agreement and contig tiers</h2><p class='lead'>Do the tools repeat each other, and how well supported is each plasmid contig by "
            "<em>independent</em> evidence? <strong>Descriptive: it changes no score or rank.</strong> %s</p>%s%s%s%s%s%s%s</section>"
            % (links, HOW, overview(contigs, summary), contig_table(contigs), diversity_panel(diversity), bin_panel(bins), left_out_panel(summary), derived_panel(derived)))


def missing():
    return ("<section id='consensus'><h2>Tool agreement and contig tiers</h2><div class='panel'><p>Not run: no tool-agreement table was available (stage 6 writes them with "
            "python/consensus_evidence.py, <code>RUN_CONSENSUS_EVIDENCE=1</code>, when at least one isolate has tool outputs).</p></div></section>")
