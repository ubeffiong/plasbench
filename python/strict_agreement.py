#!/usr/bin/env python3
"""
strict_agreement.py -- does the leader still lead when unscored sequence is charged?

The registered ranking endpoints ignore predicted sequence that fails the alignment filters, which lets repeats and foreign
sequence pass without cost (test/test_simulated_truth.py). This adds, to each leaderboard group, the same ranking under the
strictest scoring the run holds, and says whether the leader is confirmed:

  binning        lw_bin_f1_resolved_strict (required)
  classification f1_resolved_strict (required)
  reassembly     no strict form of isolate CPRR exists: not_assessed, with the reason in strict_note

The resolved strict metric is required. When a run holds only the weaker strict form (lw_bin_f1_strict, or F1 with precision
charged for unaligned sequence) it is still shown as the strict rank, but the leader is reported as `weak_strict`, never as
confirmed: the weak form does not resolve repeats and so can disagree with the resolved one. A leader that shares the top
strict score with another tool is `unconfirmed (tie)`, because the alphabetical tie-break is not evidence.

Leading under strict scoring is not enough either (decision of 4 December 2026, docs/decisions/2026-12-04-repeat-scoring.md): the leader must also be separated from
the runner-up by the registered paired test on the strict endpoint. Until then it is described, never named as best.

Leaderboard columns added: strict_metric, strict_score, strict_rank, leader_confirmed_strict (on the leader's row:
yes, no, weak_strict, unconfirmed (tie) or not_assessed), strict_significant_vs_runner_up (the registered paired test, run on the
strict endpoint, for the strict leader) and strict_note. No registered score, rank or interval changes. A leader that is not confirmed must not be named
as best; evidence_status.py enforces that for the claim `leader_separated`.

Standard library only.
"""

import csv
import os

import headline_design as hd
from rank_sensitivity import strict_f1

COLUMNS = ["strict_metric", "strict_score", "strict_rank", "leader_confirmed_strict", "strict_significant_vs_runner_up", "strict_note"]
CONFIRMED, NOT_CONFIRMED, WEAK, TIE, NOT_ASSESSED = "yes", "no", "weak_strict", "unconfirmed (tie)", "not_assessed"
NOT_SEPARATED, NOT_TESTED = "not separated", "strict test not run"     # first under strict scoring, but the strict paired test does not (or cannot) separate it
TIE_TOLERANCE = 1e-9
NO_STRICT_NOTE = {"sample_cprr": "not assessable: isolate-level CPRR counts a plasmid as recovered by a rule on aligned bases and has no "
                                  "strict form that charges unaligned sequence"}


def confirmation_state(row):
    """What a leaderboard row's leader_confirmed_strict says: yes, no, weak_strict, unconfirmed (tie), not_assessed (blank counts as not_assessed)."""
    return (row.get("leader_confirmed_strict") or "").strip().lower() or NOT_ASSESSED


def strict_separation(row):
    """yes, no or not_assessed: the registered paired test on the strict endpoint, for the strict leader's row."""
    value = str(row.get("strict_significant_vs_runner_up") if row.get("strict_significant_vs_runner_up") is not None else "").strip().lower()
    return "yes" if value in ("true", "yes", "1") else "no" if value in ("false", "no", "0") else NOT_ASSESSED


def effective_state(row):
    """What may be claimed: CONFIRMED only when the leader is also separated from the runner-up under strict scoring."""
    state = confirmation_state(row)
    if state != CONFIRMED:
        return state
    return {"yes": CONFIRMED, "no": NOT_SEPARATED}.get(strict_separation(row), NOT_TESTED)


def is_confirmed(row):
    return effective_state(row) == CONFIRMED


def confirmation_text(row):
    """One clause saying why a leader must not be called best, or '' when it is confirmed."""
    state = effective_state(row)
    return {CONFIRMED: "",
            NOT_SEPARATED: "it leads under strict scoring but is not separated from the runner-up there by the paired test",
            NOT_TESTED: "the paired test could not be run under strict scoring",
            NOT_CONFIRMED: "it does not lead under strict scoring (sequence the endpoint ignores is charged)",
            WEAK: "only the weak strict form was available (repeats unresolved), so strict confirmation is incomplete",
            TIE: "it ties another tool under strict scoring",
            }.get(state, "strict confirmation was not assessed")


def _raw_rows(scores_path):
    with open(scores_path, newline="", encoding="utf-8-sig") as handle:
        return {(r.get("sample"), r.get("tool"), r.get("analysis_track") or "short_read"): r
                for r in csv.DictReader(handle, delimiter="\t")}


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def strict_values(rows, raw, metric):
    """(name, rows carrying it under `metric`, is_resolved), or (None, None, False) when the run has no strict form.

    The resolved strict metric is preferred and, when the run holds it for every scored isolate, the only one used. The weaker
    form is returned with is_resolved False so the caller can label the leader `weak_strict` instead of confirmed."""
    if metric == "lw_bin_f1":
        sources = (("lw_bin_f1_resolved_strict", lambda r: _number(r.get("lw_bin_f1_resolved_strict")), True),
                   ("lw_bin_f1_strict", lambda r: _number(r.get("lw_bin_f1_strict")), False))
    elif metric == "f1":
        sources = (("f1_resolved_strict", lambda r: _number(r.get("f1_resolved_strict")), True), ("strict_f1", strict_f1, False))
    else:
        return None, None, False
    for name, value_of, resolved in sources:
        copies, complete = [], True
        for row in rows:
            value = value_of(raw.get((row["sample"], row["tool"], row["analysis_track"]), {}))
            if row.get(metric) is not None and value is None:
                complete = False       # every isolate the endpoint scores needs the strict value, or the two rankings differ in their isolates
                break
            copy = dict(row)
            copy[metric] = value if row.get(metric) is not None else None
            copies.append(copy)
        if complete and any(c.get(metric) is not None for c in copies):
            return name, copies, resolved
    return None, None, False


def annotate(per_track, scores_path, failed, design, plasmid_samples, compare=None, clusters=None):
    """Add COLUMNS to every summary row of aggregate_results.ranked_tracks output; return notes for unconfirmed leaders.

    `compare(rows, failed, clusters, metric, design, plasmid_samples=...)` is aggregate_results.compute_comparisons; when given, the
    paired test behind significant_vs_runner_up is repeated on the strict scores (strict_significant_vs_runner_up)."""
    raw = _raw_rows(scores_path) if scores_path and os.path.isfile(scores_path) else {}
    notes = []
    for track, task, rows, summary, _ in per_track:
        metric = hd.ranking_metric(track, task)
        name, strict, resolved = strict_values(rows, raw, metric)
        contenders = [r for r in summary if not design.is_baseline(r["tool"])]
        leader = min(contenders, key=lambda r: int(r.get("rank") or 10 ** 6)) if contenders else None
        for row in summary:
            row.update(strict_metric=name, strict_score=None, strict_rank=None, leader_confirmed_strict=None,
                       strict_significant_vs_runner_up=None, strict_note=None)
        if leader is not None:
            leader["leader_confirmed_strict"] = NOT_ASSESSED
            leader["strict_note"] = NO_STRICT_NOTE.get(metric) or ("not assessed: this run holds no strict score for "
                                                                   f"{metric} on every scored isolate")
        if strict is None:
            continue
        group_tools = {r["tool"] for r in summary}
        group_failed = {t: s for t, s in (failed or {}).items() if t in group_tools}
        by_tool, shared, _ = hd.shared_values(strict, metric, group_failed, known_tools=set(group_failed), eligible_samples=plasmid_samples)
        for row in summary:
            row.update(hd_fields(row["tool"], by_tool, shared, design, metric))
        ranked = sorted((r for r in summary if r["strict_score"] is not None), key=lambda r: (-r["strict_score"], r["tool"]))
        for position, row in enumerate(ranked, 1):
            row["strict_rank"] = position
        strict_contenders = [r for r in ranked if not design.is_baseline(r["tool"])]
        if leader is None or len(contenders) < 2 or not strict_contenders:
            if leader is not None:
                leader["strict_note"] = "not assessed: fewer than two tools carry a strict score"
            continue
        top = strict_contenders[0]["strict_score"]
        tied = [r["tool"] for r in strict_contenders if abs(r["strict_score"] - top) <= TIE_TOLERANCE]
        if leader["tool"] not in tied:
            state = NOT_CONFIRMED
        elif len(tied) > 1:
            state = TIE
        elif not resolved:
            state = WEAK
        else:
            state = CONFIRMED
        leader["leader_confirmed_strict"] = state
        leader["strict_note"] = "" if state == CONFIRMED else {
            NOT_CONFIRMED: f"strict leader is {strict_contenders[0]['tool']}",
            TIE: "tied at the top under strict scoring: " + ", ".join(sorted(tied)),
            WEAK: f"only the weak strict form ({name}) is available; the resolved strict metric is missing"}[state]
        if compare is not None and strict_contenders:
            comparisons = compare(strict, group_failed, clusters, metric, design, plasmid_samples=plasmid_samples)
            first = strict_contenders[0]      # the strict leader among real tools: a baseline is not a contender
            first["strict_significant_vs_runner_up"] = NOT_ASSESSED
            if len(strict_contenders) > 1:
                pair = next((c for c in comparisons if {c["tool_a"], c["tool_b"]} == {first["tool"], strict_contenders[1]["tool"]}), None)
                if pair is not None and pair.get("permutation_p_value_holm") is not None:
                    first["strict_significant_vs_runner_up"] = pair["permutation_p_value_holm"] < 0.05
        if state == CONFIRMED and not is_confirmed(leader):
            notes.append(f"{track} / {task}: the leader ({leader['tool']}) also leads under strict scoring, but {confirmation_text(leader)}. "
                         "Do not name a best tool for this group.")
        elif state == NOT_CONFIRMED:
            notes.append(f"{track} / {task}: the leader on the registered endpoint ({leader['tool']}) is NOT the leader under strict scoring "
                         f"({name}: {strict_contenders[0]['tool']}). Do not name a best tool for this group.")
        elif state == TIE:
            notes.append(f"{track} / {task}: the leader on the registered endpoint ({leader['tool']}) is tied under strict scoring "
                         f"({name}: {', '.join(sorted(tied))}). The leader is unconfirmed (tie). Do not name a best tool for this group.")
        elif state == WEAK:
            notes.append(f"{track} / {task}: the leader ({leader['tool']}) is not confirmed: only the weak strict form ({name}) is available, "
                         "not the resolved strict metric. Do not name a best tool for this group.")
    return notes


def hd_fields(tool, by_tool, shared, design, metric):
    fields = hd.ranking_fields(tool, by_tool, shared, design, metric)
    return {"strict_score": fields["ranking_score"]}
