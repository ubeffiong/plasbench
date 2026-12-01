#!/usr/bin/env python3
"""
strict_agreement.py -- does the leader still lead when unscored sequence is charged?

The registered ranking endpoints ignore predicted sequence that fails the alignment filters, which lets repeats and foreign
sequence pass without cost (test/test_simulated_truth.py). This adds, to each leaderboard group, the same ranking under the
strictest scoring the run holds, and says whether the leader is confirmed:

  binning        lw_bin_f1_resolved_strict, else lw_bin_f1_strict
  classification f1_resolved_strict, else F1 with precision charged for unaligned sequence
  reassembly     no strict form of isolate CPRR exists: not_assessed

Leaderboard columns added: strict_metric, strict_score, strict_rank, leader_confirmed_strict (on the leader's row:
yes, no or not_assessed). No registered score, rank or interval changes. A leader that is not confirmed must not be named
as best; evidence_status.py enforces that for the claim `leader_separated`.

Standard library only.
"""

import csv
import os

import headline_design as hd
from rank_sensitivity import strict_f1

COLUMNS = ["strict_metric", "strict_score", "strict_rank", "leader_confirmed_strict"]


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
    """(name of the strict metric, rows carrying it under `metric`), or (None, None) when the run has no strict form."""
    if metric == "lw_bin_f1":
        sources = (("lw_bin_f1_resolved_strict", lambda r: _number(r.get("lw_bin_f1_resolved_strict"))),
                   ("lw_bin_f1_strict", lambda r: _number(r.get("lw_bin_f1_strict"))))
    elif metric == "f1":
        sources = (("f1_resolved_strict", lambda r: _number(r.get("f1_resolved_strict"))), ("strict_f1", strict_f1))
    else:
        return None, None
    for name, value_of in sources:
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
            return name, copies
    return None, None


def annotate(per_track, scores_path, failed, design, plasmid_samples):
    """Add COLUMNS to every summary row of aggregate_results.ranked_tracks output; return notes for unconfirmed leaders."""
    raw = _raw_rows(scores_path) if scores_path and os.path.isfile(scores_path) else {}
    notes = []
    for track, task, rows, summary, _ in per_track:
        metric = hd.ranking_metric(track, task)
        name, strict = strict_values(rows, raw, metric)
        contenders = [r for r in summary if not design.is_baseline(r["tool"])]
        leader = min(contenders, key=lambda r: int(r.get("rank") or 10 ** 6)) if contenders else None
        for row in summary:
            row.update(strict_metric=name, strict_score=None, strict_rank=None, leader_confirmed_strict=None)
        if leader is not None:
            leader["leader_confirmed_strict"] = "not_assessed"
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
            continue
        confirmed = strict_contenders[0]["tool"] == leader["tool"]
        leader["leader_confirmed_strict"] = "yes" if confirmed else "no"
        if not confirmed:
            notes.append(f"{track} / {task}: the leader on the registered endpoint ({leader['tool']}) is NOT the leader under strict scoring "
                         f"({name}: {strict_contenders[0]['tool']}). Do not name a best tool for this group.")
    return notes


def hd_fields(tool, by_tool, shared, design, metric):
    fields = hd.ranking_fields(tool, by_tool, shared, design, metric)
    return {"strict_score": fields["ranking_score"]}
