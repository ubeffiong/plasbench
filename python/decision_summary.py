#!/usr/bin/env python3
"""
decision_summary.py -- the first page of a finished run: what can be chosen, and how sure that is.

For every analysis track and evaluation task it puts side by side what a reader otherwise has to collect from many tables:
the pre-registered endpoint with its interval, how often the tool failed and why, how its values spread over isolates,
the strict-scoring value, whether a leader is established (and, if not, which tools tie with it), which tools are not
beaten on endpoint, failures and runtime together, how consistently each tool stays near the best, recovery by plasmid
size, which configuration produced the numbers, and how trustworthy the references are.

It decides nothing new. Ranks, intervals and tests come from the leaderboard and evidence_status.py; values per isolate come
from the same readers as the leaderboard (run_inputs.py, headline_design.shared_values: a failed run counts as zero).
A leader is named only when evidence_status.py supports `leader_separated`; otherwise the page says that none is.

Outputs
  <prefix>.decision.md               the page
  <prefix>.decision.tsv              one row per track, task and tool
  <prefix>.performance_profile.tsv   share of shared isolates on which a tool is within a margin of the best tool

Pareto: a tool is "not beaten" when no other non-baseline tool of the task is at least as good on endpoint, failure rate
and median runtime and strictly better on one. Without a runtime or an endpoint it is "not_assessed". Runtimes compare
only within one machine and one set of resource settings; the page says so.

Usage:
  python python/decision_summary.py --results-dir results --sample-sheet samples.tsv [--out-prefix results/benchmark]

Advisory; changes no score and no rank. Standard library only.
"""

import argparse
import hashlib
import os
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import data_nature  # noqa: E402
import headline_design as hd  # noqa: E402
import run_inputs  # noqa: E402
from tool_configuration import configuration_id  # noqa: E402,F401

MARGINS = (0.0, 0.01, 0.05, 0.10, 0.20)
# The fingerprint lines that describe an isolate's inputs rather than the tool's configuration (scripts/04_run_tools.sh tool_fingerprint).
INPUT_LINES = ("contigs=", "outfile=", "reads=", "classifier=", "upstream_pred=", "upstream_dir=")
SIZE_ORDER = ("<10kb", "10-50kb", ">50kb")
FIELDS = ["analysis_track", "evaluation_task", "tool", "is_baseline", "rank", "endpoint", "score", "ci_low", "ci_high", "clusters",
          "strict_score", "completed", "failed", "failure_rate", "failure_causes", "isolates_valued", "median", "q1", "q3",
          "lowest_decile", "median_runtime_s", "median_peak_rss_mb", "pareto", "leader_status", "configuration_id",
          "recovered_lt10kb", "recovered_10_50kb", "recovered_gt50kb", "developer_relationship", "author_review", "retained_kb_per_isolate"]
PROFILE_FIELDS = ["analysis_track", "evaluation_task", "endpoint", "tool", "margin_below_best", "share_of_isolates", "isolates"]


from plasbench_common import reference_free_samples, linear_quantile as quantile  # noqa: E402


def retained_kb(sample_dir, tool):
    """Allocated kilobytes the folder of one isolate keeps for `tool`: files named <tool>.*, pred_<tool>.*, .<tool>.* and the folder <tool>/ (what stays on disk after the run).

    It is what is RETAINED, not the peak the tool used while running. A tool that cleans up its scratch space looks smaller than it was."""
    import disk_usage_record
    total = 0
    try:
        entries = list(os.scandir(sample_dir))
    except OSError:
        return 0
    for entry in entries:
        name = entry.name
        if not (name == tool or name.startswith((f"{tool}.", f"pred_{tool}.", f".{tool}."))):
            continue
        try:
            if entry.is_dir(follow_symlinks=False):
                total += disk_usage_record.tree_kb(entry.path)
            elif not entry.is_symlink():
                info = entry.stat(follow_symlinks=False)
                allocated = info.st_blocks * 512 if hasattr(info, "st_blocks") else info.st_size
                total += (allocated + 1023) // 1024
        except OSError:
            continue
    return total


def pareto(entries):
    """{tool: yes | no | not_assessed} for [(tool, score, failure_rate, runtime)]; higher score, lower failure rate and runtime are better."""
    complete = [e for e in entries if None not in e[1:]]
    result = {e[0]: "not_assessed" for e in entries}
    for tool, score, failures, runtime in complete:
        beaten = any(other != tool and s >= score and f <= failures and t <= runtime and (s > score or f < failures or t < runtime)
                     for other, s, f, t in complete)
        result[tool] = "no" if beaten else "yes"
    return result


def profile(by_tool, shared, margins=MARGINS):
    """{tool: [(margin, share, n)]}: on how many of the shared isolates each tool is within `margin` of the best tool's value."""
    if not shared:
        return {}
    tools = sorted(t for t, values in by_tool.items() if values)
    best = {s: max(by_tool[t][s] for t in tools) for s in shared}
    return {t: [(m, sum(best[s] - by_tool[t][s] <= m + 1e-12 for s in shared) / len(shared), len(shared)) for m in margins] for t in tools}


def tie_group(leader, tools, comparisons, track, task):
    """The leader and every tool the paired test does not separate from it (Holm-adjusted p >= 0.05, or no p-value)."""
    separated = set()
    for row in comparisons:
        if (row.get("analysis_track"), "binning_reconstruction" if row.get("task") == "reconstruction" else row.get("task")) != (track, task):
            continue
        pair = {row.get("tool_a"), row.get("tool_b")}
        value = run_inputs.number(row.get("permutation_p_value_holm"))
        if leader in pair and value is not None and value < 0.05:
            separated |= pair - {leader}
    return [leader] + sorted(t for t in tools if t != leader and t not in separated)


PROVENANCE = os.path.join(HERE, "..", "config", "tool_config_provenance.tsv")


def declarations(path=PROVENANCE):
    """{tool: (developer_relationship, author_review)} from config/tool_config_provenance.tsv: who chose the tool's configuration and whether its authors reviewed it."""
    return {r.get("tool"): (r.get("developer_relationship") or "not_declared", r.get("author_review") or "no") for r in run_inputs.read_table(path)}


def hardware_note(results):
    """One sentence on the computer the run used (run_manifest.json platform.hardware), or ''."""
    import json
    try:
        with open(Path(results) / "run_manifest.json", encoding="utf-8") as handle:
            hardware = (json.load(handle).get("platform") or {}).get("hardware") or {}
    except (OSError, ValueError):
        return ""
    if not hardware.get("cpus"):
        return ""
    memory = f", {hardware['memory_mb'] / 1024:.0f} GB memory" if hardware.get("memory_mb") else ""
    return f"Run on {hardware['cpus']} CPU(s){memory} ({hardware.get('cpus_source', 'source not recorded')}); runtimes and memory compare only with runs on comparable hardware."


def build(run):
    """(rows, profile rows, notes) for a loaded run."""
    results, design = run.results_dir, run.design
    leaderboard = run_inputs.read_table(results / "benchmark.leaderboard.tsv")
    comparisons = run_inputs.read_table(results / "benchmark.paired_comparisons.tsv")
    claims = run_inputs.read_table(results / "benchmark.evidence_status.tsv")
    outcomes = run_inputs.read_table(results / "tool_outcomes.tsv")
    status = run_inputs.read_table(results / "tool_status.tsv")
    reads_only = reference_free_samples(run.sheet_rows, {r["sample"] for r in run.rows})   # their runs say nothing about the tools
    status = [r for r in status if r.get("sample") not in reads_only]
    outcomes = [r for r in outcomes if r.get("sample") not in reads_only]
    strata = [r for r in run_inputs.read_table(results / "benchmark.recovery_by_replicon.tsv") if r.get("feature_type") == "size_band"]
    primary = run.selection.status == hd.PRIMARY_AVAILABLE
    population = run.selection.rows if primary else run.rows
    notes = ["Values per isolate come from the primary analysis (independent, headline-tier references)." if primary else
             "No primary analysis is available, so spreads and profiles use EVERY isolate; they are provisional."]
    note = hardware_note(results)
    if note:
        notes.append(note)
    declared = declarations()
    latest = {}
    for row in status:                                      # the last record of a sample and tool wins, as in the leaderboard
        latest[(row.get("sample"), row.get("tool"))] = row
    rows, profiles = [], []
    for track, task, group_rows, failed, plasmid_samples in run_inputs.groups(run, population):
        metric = hd.ranking_metric(track, task)
        eligible = plasmid_samples & {r["sample"] for r in population}
        by_tool, shared, _ = hd.shared_values(group_rows, metric, failed, known_tools=set(failed), eligible_samples=eligible)
        # Results written before the three-task split name the binning task "reconstruction" (results_real_cohort1/README.md).
        board = {r.get("tool"): r for r in leaderboard if r.get("analysis_track") == track and (r.get("task") == task or (task == "binning_reconstruction" and r.get("task") == "reconstruction"))}
        names = sorted(set(by_tool) | set(board), key=lambda t: (int(board.get(t, {}).get("rank") or 10 ** 6), t))
        contenders = {t: v for t, v in by_tool.items() if v and not design.is_baseline(t)}
        common = set.intersection(*(set(v) for v in contenders.values())) if contenders else set()
        for tool, entries in profile(contenders, common).items():
            profiles += [{"analysis_track": track, "evaluation_task": task, "endpoint": metric, "tool": tool,
                          "margin_below_best": f"{m:.2f}", "share_of_isolates": f"{share:.4f}", "isolates": n} for m, share, n in entries]
        group = []
        for tool in names:
            entry = board.get(tool, {})
            records = [r for (s, t), r in latest.items() if t == tool]
            completed = [r for r in records if r.get("status") in ("completed", "reused")]
            failures = [r for r in records if r.get("status") == "failed"]
            causes = Counter(r.get("failure_class") or "not classified" for r in outcomes if r.get("tool") == tool and r.get("status") == "failed")
            runtimes = [v for v in (run_inputs.number(r.get("runtime_seconds")) for r in completed) if v is not None]
            memory = [v / 1024 for v in (run_inputs.number(r.get("peak_rss_kb")) for r in completed) if v]
            values = list(by_tool.get(tool, {}).values())
            row = {"analysis_track": track, "evaluation_task": task, "tool": tool, "is_baseline": "yes" if design.is_baseline(tool) else "no",
                   "rank": entry.get("rank", ""), "endpoint": metric, "score": entry.get("ranking_score", ""),
                   "ci_low": entry.get("ranking_ci_low", ""), "ci_high": entry.get("ranking_ci_high", ""),
                   "clusters": entry.get("n_ranking_clusters", ""), "strict_score": entry.get("strict_score", ""),
                   "completed": len(completed), "failed": len(failures),
                   "failure_rate": f"{len(failures) / (len(completed) + len(failures)):.4f}" if completed or failures else "",
                   "failure_causes": "; ".join(f"{k}: {v}" for k, v in sorted(causes.items())),
                   "isolates_valued": len(values),
                   "median": f"{statistics.median(values):.4f}" if values else "",
                   "q1": f"{quantile(values, 0.25):.4f}" if values else "", "q3": f"{quantile(values, 0.75):.4f}" if values else "",
                   "lowest_decile": f"{quantile(values, 0.10):.4f}" if values else "",
                   "median_runtime_s": f"{statistics.median(runtimes):.1f}" if runtimes else "",
                   "median_peak_rss_mb": f"{statistics.median(memory):.0f}" if memory else "",
                   "configuration_id": configuration_id(results, tool, sorted({s for s, t in latest if t == tool})),
                   "developer_relationship": "" if design.is_baseline(tool) else declared.get(tool, ("not_declared", "no"))[0],
                   "author_review": "" if design.is_baseline(tool) else declared.get(tool, ("not_declared", "no"))[1]}
            kept = [retained_kb(results / s, tool) for s in sorted({s for s, t in latest if t == tool})]
            row["retained_kb_per_isolate"] = f"{statistics.median(kept):.0f}" if kept and any(kept) else ""
            for band, column in zip(SIZE_ORDER, ("recovered_lt10kb", "recovered_10_50kb", "recovered_gt50kb")):
                found = next((r for r in strata if r.get("analysis_track") == track and r.get("tool") == tool and r.get("label") == band), None)
                row[column] = "" if not found else (f"{found.get('recovered_fraction')} of {found.get('n_plasmids')}"
                                                    + (" (few)" if found.get("underpowered") == "true" else ""))
            group.append(row)
        real = [r for r in group if r["is_baseline"] == "no"]
        front = pareto([(r["tool"], run_inputs.number(r["score"]), run_inputs.number(r["failure_rate"]), run_inputs.number(r["median_runtime_s"]))
                        for r in real])
        ranked = [r for r in real if str(r["rank"]).isdigit()]
        leader = min(ranked, key=lambda r: int(r["rank"]))["tool"] if ranked else None
        supported = any(c.get("claim") == "leader_separated" and c.get("scope") in (f"{track}/{task}", f"{track}/reconstruction" if task == "binning_reconstruction" else "") and c.get("supported") == "yes" for c in claims)
        tied = tie_group(leader, [r["tool"] for r in ranked], comparisons, track, task) if leader else []
        for row in group:
            row["pareto"] = front.get(row["tool"], "")
            if row["is_baseline"] == "yes" or not leader:
                row["leader_status"] = ""
            elif supported:
                row["leader_status"] = "established leader" if row["tool"] == leader else "behind the leader"
            else:
                row["leader_status"] = "not established: tie group" if row["tool"] in tied else "not established"
        rows += group
    return rows, profiles, notes


def cell(value):
    return str(value if value not in (None, "") else "—").replace("|", "\\|").replace("\n", " ")


def table(header, body):
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + ["| " + " | ".join(cell(v) for v in line) + " |" for line in body]


def markdown(run, rows, profiles, notes):
    sheet = {r["sample_id"]: r for r in run.sheet_rows if r.get("sample_id")}
    samples = {r["sample"] for r in run.rows}
    lines = ["# Decision summary", ""]
    if data_nature.all_synthetic(samples, sheet):
        lines += ["**Synthetic demonstration data. Nothing on this page says anything about real tools.**", ""]
    lines += notes + [""]
    for key in sorted({(r["analysis_track"], r["evaluation_task"]) for r in rows}):
        group = [r for r in rows if (r["analysis_track"], r["evaluation_task"]) == key]
        established = [r["tool"] for r in group if r["leader_status"] == "established leader"]
        tied = [r["tool"] for r in group if r["leader_status"] == "not established: tie group"]
        verdict = (f"**Leader established: {established[0]}.**" if established else
                   "**No leader is established.** " + (f"Not separated from the first-ranked tool: {', '.join(tied)}." if tied else "No ranking is available."))
        lines += [f"## {key[0]} / {key[1]}", "", verdict, "", f"Endpoint: {hd.metric_label(key[1], group[0]['endpoint'])} (`{group[0]['endpoint']}`). A failed run counts as zero.", ""]
        lines += table(["Tool", "Rank", "Score (95% interval)", "Clusters", "Strict", "Failed", "Median (lowest 10%)", "Runtime s", "Memory MB",
                        "Not beaten", "Configuration", "Developer link / author review", "Kept on disk (KB per isolate)"],
                       [[r["tool"] + (" (baseline)" if r["is_baseline"] == "yes" else ""), r["rank"],
                         f"{r['score']} ({r['ci_low']} to {r['ci_high']})" if r["ci_low"] else r["score"], r["clusters"], r["strict_score"],
                         f"{r['failed']} of {r['completed'] + r['failed']}" + (f" ({r['failure_causes']})" if r["failure_causes"] else ""),
                         f"{r['median']} ({r['lowest_decile']})" if r["median"] else "", r["median_runtime_s"], r["median_peak_rss_mb"],
                         r["pareto"], r["configuration_id"], f"{r['developer_relationship']} / {r['author_review']}" if r["developer_relationship"] else "", r["retained_kb_per_isolate"]] for r in group])
        if any(r[c] for r in group for c in ("recovered_lt10kb", "recovered_10_50kb", "recovered_gt50kb")):
            lines += ["", "### Plasmids recovered, by size (share of the plasmids in each class)", ""]
            lines += table(["Tool", "Under 10 kb", "10 to 50 kb", "Over 50 kb"],
                           [[r["tool"], r["recovered_lt10kb"], r["recovered_10_50kb"], r["recovered_gt50kb"]] for r in group])
        mine = [p for p in profiles if (p["analysis_track"], p["evaluation_task"]) == key]
        if mine:
            margins = sorted({p["margin_below_best"] for p in mine})
            lines += ["", f"### Consistency: share of {mine[0]['isolates']} shared isolate(s) within a margin of the best tool", ""]
            lines += table(["Tool"] + [f"within {m}" for m in margins],
                           [[tool] + [next(p["share_of_isolates"] for p in mine if p["tool"] == tool and p["margin_below_best"] == m) for m in margins]
                            for tool in sorted({p["tool"] for p in mine})])
        lines.append("")
    groups = Counter((run.design.reference_group(s) or "not recorded") for s in samples)
    lines += ["## How far the references can be trusted", ""] + table(["Reference group", "Isolates"], sorted(groups.items()))
    undeclared = sorted({r["tool"] for r in rows if r["is_baseline"] == "no" and r["developer_relationship"] == "not_declared"})
    if undeclared:
        lines += ["", f"**Not yet declared:** whether a PlasBench maintainer has a relationship to the authors of {', '.join(undeclared)} "
                      "(`config/tool_config_provenance.tsv`). A comparison that does not say so can favour a tool without anyone intending it."]
    lines += ["", "Runtimes and memory compare only within one machine and one set of resource settings. "
                  "Which claims this run supports: `benchmark.evidence_status.md`.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    run_inputs.add_arguments(parser)
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark")
    args = parser.parse_args(argv)
    run = run_inputs.load(args)
    prefix = args.out_prefix or os.path.join(args.results_dir, "benchmark")
    if not (run.results_dir / "benchmark.leaderboard.tsv").is_file():
        raise SystemExit(f"ERROR: no benchmark.leaderboard.tsv in {run.results_dir}; run stage 6 (06_aggregate.sh) first")
    rows, profiles, notes = build(run)
    run_inputs.write_table(prefix + ".decision.tsv", FIELDS, rows)
    run_inputs.write_table(prefix + ".performance_profile.tsv", PROFILE_FIELDS, profiles)
    temporary = prefix + ".decision.md.tmp"
    with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(markdown(run, rows, profiles, notes))
    os.replace(temporary, prefix + ".decision.md")
    print(f"[decision_summary] {len(rows)} tool row(s) -> {prefix}.decision.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
