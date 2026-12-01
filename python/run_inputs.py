#!/usr/bin/env python3
"""
run_inputs.py -- read a finished run the way the leaderboard reads it, for post-hoc analyses.

safeguard_ablation.py, evidence_status.py and contig_clustering.py all start from the files a run already holds
(scores.tsv, tool_status.tsv, the sample sheet and the stage-6 provenance tables). They load them here, through the same
readers and the same headline_design.Design as aggregate_results.py, so an analysis can never disagree with the
leaderboard about which samples, clusters, tasks or failures exist. Nothing here writes a file or changes a score.

Standard library only.
"""

import csv
import os
import sys
from collections import namedtuple
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import aggregate_results as agg  # noqa: E402
import headline_design as hd  # noqa: E402

REGISTRY = os.path.join(HERE, "..", "config", "tool_capabilities.tsv")

Run = namedtuple("Run", "rows raw failed design selection sheet_rows results_dir")


def read_table(path):
    """Rows of a TSV as dicts; [] when the file is absent. Comment and blank lines are skipped."""
    if not path or not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        lines = (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
        return list(csv.DictReader(lines, delimiter="\t"))


def write_table(path, fields, rows):
    """Write dict rows beside the target and rename over it, so an interrupted write leaves the earlier file."""
    temporary = str(path) + ".tmp"
    with open(temporary, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: ("" if row.get(key) is None else row.get(key)) for key in fields})
    os.replace(temporary, path)


def number(value):
    """A finite float, or None for blank and non-numeric values (blank never means zero)."""
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if result == result and abs(result) != float("inf") else None


def add_arguments(parser):
    """The options every post-hoc analysis shares. Only --results-dir is needed for a finished run."""
    parser.add_argument("--results-dir", required=True, help="results folder of a finished run (holds scores.tsv)")
    parser.add_argument("--scores", help="default: <results-dir>/scores.tsv")
    parser.add_argument("--tool-status", help="default: <results-dir>/tool_status.tsv")
    parser.add_argument("--sample-sheet", help="sample sheet of the run; default: <results-dir>/samples.tsv when present")
    parser.add_argument("--truth-provenance", help="default: <results-dir>/benchmark.truth_provenance.tsv")
    parser.add_argument("--clonal-groups", help="default: <results-dir>/benchmark.clonal_groups.tsv")
    parser.add_argument("--capabilities", default=REGISTRY)
    parser.add_argument("--headline-max-tier", type=int, default=int(os.environ.get("HEADLINE_MAX_REFERENCE_TIER", "2") or 2))
    parser.add_argument("--headline-independence", default=os.environ.get("HEADLINE_INDEPENDENCE", "independent"))
    parser.add_argument("--headline-min-clusters", type=int, default=int(os.environ.get("HEADLINE_MIN_CLUSTERS", "5") or 5))
    parser.add_argument("--min-species-clusters", type=int, default=int(os.environ.get("MIN_SPECIES_CLUSTERS", "20") or 20))
    parser.add_argument("--resource-failures", choices=("score-zero", "exclude"),
                        default=os.environ.get("RESOURCE_FAILURES", "score-zero") or "score-zero")


def load(args):
    results = Path(args.results_dir)

    def pick(value, name):
        if value:
            return value
        candidate = results / name
        return str(candidate) if candidate.is_file() else None

    scores = pick(args.scores, "scores.tsv")
    if not scores or not os.path.isfile(scores):
        raise SystemExit(f"ERROR: no scores table found (looked for {args.scores or results / 'scores.tsv'})")
    status = pick(args.tool_status, "tool_status.tsv")
    sheet = pick(args.sample_sheet, "samples.tsv")
    provenance = pick(args.truth_provenance, "benchmark.truth_provenance.tsv")
    clonal = pick(args.clonal_groups, "benchmark.clonal_groups.tsv")
    rows = agg.read_scores(scores)
    if not rows:
        raise SystemExit(f"ERROR: no score rows in {scores}")
    design = hd.Design(sheet, args.capabilities, provenance, clonal, args.headline_max_tier, args.min_species_clusters,
                       args.headline_min_clusters, args.headline_independence)
    selection = design.headline_selection(rows)
    failed = agg.read_failed_samples(status, args.resource_failures)
    hd.attach_sample_cprr(rows, design)
    raw = {(r.get("sample"), r.get("tool"), r.get("analysis_track") or "short_read"): r for r in read_table(scores)}
    return Run(rows, raw, failed, design, selection, read_table(sheet), results)


def groups(run, rows=None):
    """[(track, task, rows, failed, plasmid_samples)] the way aggregate_results.ranked_tracks forms them.

    `rows` restricts the population (for example the primary analysis); tasks are always decided on every row.
    """
    rows = run.rows if rows is None else rows
    kept = {r["sample"] for r in rows}
    plasmid_samples = {r["sample"] for r in rows if r["f1"] is not None}
    tool_group = {}
    for row in run.rows:
        key = (row["analysis_track"], run.design.task(row["tool"], run.rows))
        tool_group.setdefault(row["tool"], set()).add(key)
    # A tool that failed on every sample has no rows; place it by the registry so total failure stays visible.
    tracks = {r.get("tool"): r.get("analysis_track") for r in read_table(REGISTRY)}
    for tool, samples in run.failed.items():
        if tool not in tool_group and samples & plasmid_samples:
            tool_group[tool] = {(tracks.get(tool) or "short_read", run.design.task(tool, run.rows))}
    keys = sorted({key for values in tool_group.values() for key in values})
    result = []
    for track, task in keys:
        group_rows = [r for r in rows if r["analysis_track"] == track and run.design.task(r["tool"], run.rows) == task]
        group_failed = {tool: samples & kept for tool, samples in run.failed.items() if (track, task) in tool_group.get(tool, ())}
        if group_rows or any(group_failed.values()):
            result.append((track, task, group_rows, group_failed, plasmid_samples))
    return result
