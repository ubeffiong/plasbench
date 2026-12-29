#!/usr/bin/env python3
"""
report_evidence_panels.py -- the ranking and truth panels of the evidence view (python/report_evidence.py).

Each panel is one question: its chart, then the same rows as a table. One card is drawn per analysis track (and task and metric), so tracks are never mixed.
A panel whose table is missing, failed or invalid says so and draws nothing. In a row whose status says the evidence is too thin, ranks, intervals and verdicts
are withheld from both the chart and the table; the linked source table still holds them.

Standard library only.
"""
import report_common as rc
import report_evidence as ev
import report_evidence_charts as ch

MAX_ROWS = 400                                       # a table longer than this is cut, said so, and linked in full
GROUP_KEYS = ("analysis_track", "task", "metric")
RANKING_ID, TRUTH_ID = "ev-ranking", "ev-truth"


def num(row, key):
    return ch.number(row.get(key))


def thin(row):
    status = (row.get("status") or "").strip()
    return status.replace("_", " ") if status in ev.THIN_STATUSES else ""


def groups(rows):
    """{(track, task, metric): rows}, in order; one unnamed group for a table with no track."""
    out = {}
    for r in rows:
        out.setdefault(tuple(r.get(k) or "" for k in GROUP_KEYS), []).append(r)
    return dict(sorted(out.items()))


def panel(ctx, figure_id, title, name, analysis, columns, figure=None, note="", hidden_when_thin=()):
    """The cards of one question. `columns` = [(header, field)]; `figure(group_rows, key)` returns an SVG string."""
    results_dir, status, tiers = ctx
    state, rows, reason = ev.panel_state(results_dir, name, status, analysis)
    badge = ev.tier_badge(analysis, tiers)
    if state not in ev.DRAWS_VALUES:
        return str(rc.Raw(f"<div class='ev-card' id='{figure_id}'><div class='ev-card-head'><h3>{rc.esc(title)}</h3></div>"
                          f"<p>{ev.state_chip(state)} {badge}</p><p class='ev-note'>{rc.esc(reason)}</p></div>"))
    cards = []
    for k, (key, part) in enumerate(groups(rows).items()):
        track, task, metric = key
        label = " · ".join(x for x in (track.replace("_", " "), task.replace("_", " "), metric) if x)
        cells, attrs = [], []
        for r in part[:MAX_ROWS]:
            withheld = thin(r)
            cells.append([rc.missing("withheld: " + withheld) if withheld and field in hidden_when_thin else (r.get(field) or "").replace("_", " ") if field == "status"
                          else r.get(field) or rc.missing("not available in this table") for _header, field in columns])
            tool = r.get("tool") or ""
            attrs.append({"source": f"benchmark.{name}.tsv", **({"track": track} if track else {}), **({"tool": tool} if tool else {})})
        part_state = "underpowered" if part and all(thin(r) for r in part) else state
        cut = f" The table shows the first {MAX_ROWS} of {len(part)} rows." if len(part) > MAX_ROWS else ""
        lead = (f"<p>{ev.state_chip(part_state)} {badge} <a href='benchmark.{name}.tsv' download>benchmark.{name}.tsv</a></p>")
        cards.append(str(ev.card(figure_id if k == 0 else f"{figure_id}-{k + 1}", title + (f" — {label}" if label else ""), [h for h, _f in columns], cells, attrs,
                                 sources=(f"benchmark.{name}.tsv",), note=(note + cut).strip(), tier=tiers.get(analysis, ("",))[0],
                                 figure=figure(part, key) if figure else "", lead=lead, track=track)))
    return "".join(cards)


# ------------------------------------------------------------------------------------------------ ranking
def ranking_section(ctx):



    def blob(part, key):
        probability = {(r["tool"], int(r["rank"])): ch.number(r["probability"]) for r in part}
        tools = sorted({r["tool"] for r in part}, key=lambda t: (-(probability.get((t, 1)) or 0), t))
        return ch.blob_chart("How likely is each tool to take each rank", tools, probability, {r["tool"]: thin(r) for r in part if thin(r)})

    def pairs(part, key):
        cells, weak = {}, {}
        for r in part:
            a, b, p = r["tool_a"], r["tool_b"], num(r, "p_a_above_b")
            if thin(r):
                weak[(a, b)] = weak[(b, a)] = thin(r)
            else:
                cells[(a, b)], cells[(b, a)] = p, None if p is None else 1 - p
        return ch.matrix_chart("Probability that the row tool ranks above the column tool", cells, weak,
                               "Cell: share of posterior draws in which the row tool is above the column tool.")

    def forest(part, key):
        rows = [{"label": f"{r['tool_a']} − {r['tool_b']}", "tool": r["tool_a"], "value": num(r, "mean_difference_clusters"), "low": num(r, "ci_lo"),
                 "high": num(r, "ci_hi"), "thin": thin(r)} for r in part]
        margins = {num(r, "margin") for r in part} - {None}
        band = (-margins.copy().pop(), margins.pop()) if len(margins) == 1 else None
        return ch.interval_chart("Paired difference with its interval and the equivalence margin", rows, "difference, mean over study clusters", band=band, zero=0.0)

    def scatter(part, key):
        points = [{"label": r["sample"], "x": num(r, "difficulty_mean"), "y": num(r, "informativeness")} for r in part]
        return ch.scatter_chart("Isolate difficulty against informativeness", points, "difficulty (higher is harder)", "informativeness")

    body = [filters(ctx, ("irt_rank", "rank_equivalence")),
            panel(ctx, "ev-rank-probability", "How likely is each tool to take each rank?", "irt_rank_distribution", "irt-rank",
                  [("Tool", "tool"), ("Rank", "rank"), ("Share of draws", "probability"), ("Status", "status")], blob,
                  "A dot's area is the share of posterior draws. Isolate difficulty and shared studies are modelled; this is not a registered comparison.",
                  hidden_when_thin=("probability",)),
            panel(ctx, "ev-rank-summary", "What rank can each tool be said to hold?", "irt_rank", "irt-rank",
                  [("Tool", "tool"), ("Isolates", "isolates"), ("Study clusters", "clusters"), ("Expected rank", "expected_rank"), ("Rank from", "rank_lo"),
                   ("Rank to", "rank_hi"), ("Probability of being best", "p_best"), ("Status", "status")],
                  note="Rank from and to are a 90% credible interval.", hidden_when_thin=("expected_rank", "rank_lo", "rank_hi", "p_best")),
            panel(ctx, "ev-rank-pairs", "How probable is it that one tool is above another?", "irt_pairs", "irt-rank",
                  [("Tool A", "tool_a"), ("Tool B", "tool_b"), ("P(A above B)", "p_a_above_b"), ("Status", "status")], pairs, hidden_when_thin=("p_a_above_b",)),
            panel(ctx, "ev-rank-equivalence", "How large is each paired difference, and is it within the margin?", "rank_equivalence", "rank-equivalence",
                  [("Tool A", "tool_a"), ("Tool B", "tool_b"), ("Paired isolates", "paired_samples"), ("Study clusters", "clusters"),
                   ("Difference", "mean_difference_clusters"), ("From", "ci_lo"), ("To", "ci_hi"), ("Margin", "margin"), ("Verdict", "verdict"), ("Status", "status")],
                  forest, "The shaded band is the equivalence margin. A difference that is neither shown nor ruled out is inconclusive, not equal performance.",
                  hidden_when_thin=("ci_lo", "ci_hi", "verdict", "declared_tie")),
            panel(ctx, "ev-rank-isolates", "Which isolates are hard, and which separate the tools?", "irt_isolates", "irt-rank",
                  [("Isolate", "sample"), ("Study cluster", "cluster"), ("Difficulty", "difficulty_mean"), ("Informativeness", "informativeness"),
                   ("Gap on uncertain pairs", "gap_on_uncertain_pairs")], scatter, "An isolate every tool scores alike cannot separate them.")]
    lead = ("How sure can this run be about the order of the tools? Ranks carry uncertainty, a tie stays a tie, and a group with too few independent study "
            "clusters shows no rank at all. None of this changes the leaderboard.")
    return rc.section(RANKING_ID, "Ranking: how sure is the order?", lead, "".join(body))


# ------------------------------------------------------------------------------------------------ truth
def truth_section(ctx):
    def tiers_chart(part, key):
        counts = {}
        for r in part:
            tier = (r.get("tier") or "not recorded").replace("_", " ")
            counts[tier] = counts.get(tier, 0) + 1
        return ch.bar_chart("Truth replicons by ledger tier", [{"label": t, "value": float(n), "note": f"of {len(part)}"} for t, n in sorted(counts.items())], "replicons")

    def sensitivity(part, key):
        rows = [{"label": r["tool"], "tool": r["tool"], "value": num(r, "point"), "low": num(r, "low"), "high": num(r, "high"), "thin": thin(r)} for r in part]
        return ch.interval_chart("Score across the plausible truths", rows, "mean plasmid completeness", lo=0.0, hi=1.0)

    def shares(part, key):
        cells, weak = {}, {}
        for r in part:
            a, b = r["tool_a"], r["tool_b"]
            if thin(r):
                weak[(a, b)] = weak[(b, a)] = thin(r)
                continue
            cells[(a, b)] = num(r, "share_a_above" if "share_a_above" in r else "share_a_above_b")
            other, total = num(r, "b_above"), num(r, "readings")
            cells[(b, a)] = num(r, "share_b_above_a") if "share_b_above_a" in r else None if other is None or not total else other / total
        return ch.matrix_chart("Share of truth readings with the row tool above the column tool", cells, weak,
                               "A share of truth readings is not a probability that one tool is better.")

    def region(part, key):
        rows = [{"label": r["tool"], "tool": r["tool"], "value": num(r, "baseline_value"), "low": num(r, "min_value"), "high": num(r, "max_value"), "thin": thin(r)}
                for r in part]
        return ch.interval_chart("Range of each tool's mean across truth variants", rows, "mean value: baseline point, lowest to highest")

    def agreement(part, key):
        several = len({(r["reviewer_a"], r["reviewer_b"]) for r in part}) > 1
        bars = [{"label": r["question"].replace("_", " ") + (f" ({r['reviewer_a']}/{r['reviewer_b']})" if several else ""), "value": num(r, "agreement"),
                 "note": f"κ {r.get('kappa') or '—'}, n={r.get('replicons')}"} for r in part]
        return ch.bar_chart("Agreement between reviewers", bars, "share of replicons answered the same", hi=1.0)

    def boundary(part, key):
        bars = [{"label": f"{r['tool']}: {r['boundary_class'].replace('_', ' ')}", "tool": r["tool"], "value": None if thin(r) else num(r, "share_recovered"),
                 "note": f"{r.get('recovered')} of {r.get('scored')}"} for r in part]
        return ch.bar_chart("Recovery by boundary class", bars, "share of scored replicons recovered", hi=1.0)

    region_columns = [("Tool", "tool"), ("Variants", "variants"), ("Baseline", "baseline_value"), ("Lowest", "min_value"), ("Highest", "max_value"),
                      ("Width", "interval_width"), ("Baseline rank", "baseline_rank"), ("Best rank", "best_rank"), ("Worst rank", "worst_rank")]
    sensitivity_note = "A range over truth readings is a sensitivity range, not a confidence interval."
    body = [filters(ctx, ("truth_region", "truth_uncertainty")),
            panel(ctx, "ev-truth-tiers", "How well supported is each truth replicon?", "truth_ledger", "truth-ledger",
                  [("Isolate", "sample_id"), ("Replicon", "replicon_id"), ("Reviewers", "reviewers"), ("Present", "sequence_present"),
                   ("Plasmid", "plasmid_status"), ("Topology", "topology"), ("Tier", "tier")], tiers_chart),
            panel(ctx, "ev-truth-agreement", "How often do the reviewers agree?", "truth_ledger_agreement", "truth-ledger",
                  [("Question", "question"), ("Reviewer A", "reviewer_a"), ("Reviewer B", "reviewer_b"), ("Replicons", "replicons"), ("Agreement", "agreement"),
                   ("Kappa", "kappa")], agreement),
            panel(ctx, "ev-truth-uncertainty", "How far does each score depend on the doubtful truth?", "truth_uncertainty", "truth-uncertainty",
                  [("Tool", "tool"), ("Replicons", "replicons"), ("Confident", "confident"), ("Uncertain", "uncertain"), ("Point", "point"), ("From", "low"),
                   ("To", "high"), ("Readings", "readings"), ("Status", "status")], sensitivity, sensitivity_note, hidden_when_thin=("low", "high")),
            panel(ctx, "ev-truth-pairs", "Does the order of two tools survive the plausible truths?", "truth_uncertainty_pairs", "truth-uncertainty",
                  [("Tool A", "tool_a"), ("Tool B", "tool_b"), ("Readings", "readings"), ("A above", "a_above"), ("B above", "b_above"), ("Tied", "tied"),
                   ("Status", "status")], shares, hidden_when_thin=("a_above", "b_above", "tied")),
            panel(ctx, "ev-truth-region", "How far does each score move across the robustness variants?", "truth_region", "truth-region", region_columns, region,
                  sensitivity_note),
            panel(ctx, "ev-truth-stability", "Which pairs keep their order across those variants?", "rank_stability_truth", "truth-region",
                  [("Tool A", "tool_a"), ("Tool B", "tool_b"), ("Variants", "variants"), ("A above B", "a_above_b"), ("B above A", "b_above_a"),
                   ("Level", "level"), ("Verdict", "verdict")], shares),
            panel(ctx, "ev-truth-ledger-region", "How far does each score move across the ledger's readings?", "truth_region_ledger", "ledger-readings",
                  region_columns, region, sensitivity_note),
            panel(ctx, "ev-truth-boundary", "Are the boundary cases recovered?", "boundary_stratum", "boundary-stratum",
                  [("Tool", "tool"), ("Boundary class", "boundary_class"), ("Replicons", "replicons"), ("Scored", "scored"), ("Recovered", "recovered"),
                   ("Share", "share_recovered"), ("Status", "status")], boundary, hidden_when_thin=("share_recovered",))]
    lead = ("How much of each result rests on truth that is in doubt? Reviewer decisions, contested replicons and alternative scoring variants are shown beside "
            "the registered scores, which they never change.")
    return rc.section(TRUTH_ID, "Truth: how much depends on the reference?", lead, "".join(body))


def filters(ctx, names):
    """Track and tool filters offering only what these tables hold."""
    rows = [r for name in names for r in (rc.read_tsv(ev.table_path(ctx[0], name)) or [])]
    tracks = sorted({r.get("analysis_track") for r in rows if r.get("analysis_track")})
    tools = sorted({r.get(k) for r in rows for k in ("tool", "tool_a", "tool_b") if r.get(k)})
    if not tools:
        return ""
    return ("<div class='ev-filters' data-needs-js hidden>"
            + ev.filter_select("track", "Track", [(t, t.replace("_", " ")) for t in tracks])
            + ev.filter_select("tool", "Highlight tool", [(t, t) for t in tools]) + "</div>")


def sections(results_dir, status, tiers):
    ctx = (results_dir, status, tiers)
    return [(RANKING_ID, "Ranking", str(ranking_section(ctx))), (TRUTH_ID, "Truth", str(truth_section(ctx)))]
