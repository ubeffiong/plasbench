#!/usr/bin/env python3
"""Per-tool and per-stratum results of one panel run, on the panel task's headline measure, with every denominator.

Used by the report (python/build_html_report.py) and the baseline snapshots (python/panel_baseline.py), so both state the same numbers.
Nothing here defines a metric: values are read from the run's scores.tsv. A sample without a value is counted, never filled in.
"""
import csv
from pathlib import Path

# task -> (label, how the per-isolate value is read from a scores.tsv row)
HEADLINES = {
    "classification": ("F1 (base level)", ("f1",)),
    "binning_reconstruction": ("Length-weighted binning F1", ("lw_bin_f1",)),
    "sequence_reassembly": ("Correct plasmid reconstructions / true plasmids", ("cprr_correct", "cprr_plasmids")),
}
FAILURE_STATES = ("failed", "skipped", "not_applicable")


def read_rows(path):
    path = Path(path)
    if not path.is_file() or not path.stat().st_size:
        return []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="\t"))


def value_of(row, task):
    columns = HEADLINES[task][1]
    try:
        if len(columns) == 1:
            return float(row[columns[0]]) if row.get(columns[0], "") != "" else None
        numerator, denominator = (float(row[c]) for c in columns)
        return numerator / denominator if denominator else None
    except (KeyError, TypeError, ValueError):
        return None


def _cell(values, expected, minimum):
    scored = [v for v in values if v is not None]
    withheld = 0 < len(scored) < minimum
    return {"expected": expected, "scored": len(scored), "unscored": expected - len(scored),
            "mean": None if withheld or not scored else sum(scored) / len(scored),
            "state": "withheld_small_group" if withheld else "no_value" if not scored else "shown"}


def summarise(results_dir, sample_rows, task, strata, minimum):
    """{"headline", "tools": [{"tool", "overall", "outcomes", "strata": {field: [{"value", ...cell}]}}]}.

    `sample_rows` are the run's cohort rows (the denominator: every sample of the run, whether or not a tool scored it).
    """
    if task not in HEADLINES:
        raise ValueError(f"no headline measure for task '{task}'")
    results_dir = Path(results_dir)
    samples = {row["sample_id"]: row for row in sample_rows if row.get("sample_id")}
    scores, status = {}, {}
    for row in read_rows(results_dir / "scores.tsv"):
        if row.get("sample") in samples:
            scores[(row["sample"], row.get("tool"))] = row
    for row in read_rows(results_dir / "tool_status.tsv"):
        if row.get("sample") in samples:
            status[(row["sample"], row.get("tool"))] = row.get("status", "")
    tools = sorted({tool for _s, tool in list(scores) + list(status) if tool})
    output = []
    for tool in tools:
        values = {s: value_of(scores[(s, tool)], task) if (s, tool) in scores else None for s in samples}
        outcomes = {}
        for sample in samples:
            state = status.get((sample, tool), "no_record")
            outcomes[state] = outcomes.get(state, 0) + 1
        groups = {}
        for field in strata:
            members = {}
            for sample, row in samples.items():
                members.setdefault((row.get(field) or "").strip() or "unknown", []).append(sample)
            groups[field] = [dict(value=level, **_cell([values[s] for s in ids], len(ids), minimum)) for level, ids in sorted(members.items())]
        output.append({"tool": tool, "overall": _cell(list(values.values()), len(samples), minimum), "outcomes": outcomes, "strata": groups,
                       "per_sample": values})
    return {"task": task, "headline": HEADLINES[task][0], "minimum_group": minimum, "sample_count": len(samples), "tools": output}
