#!/usr/bin/env python3
"""
evidence_status.py -- which conclusions does THIS run support, and what is missing for the rest?

A finished pipeline is not a benchmark result. This script reads a results folder and states, claim by claim, whether the
evidence in it supports the claim, with the numbers behind the answer and what would be needed otherwise. It never
upgrades a claim: anything it cannot check is `not_assessable`, and synthetic data supports no claim about real tools.

Claims, from weakest to strongest:
  pipeline_ran                real tools completed on real isolates
  descriptive_comparison      two or more real tools share enough isolates to be described side by side
  ranking_with_uncertainty    (per track and task) the primary analysis is available with an interval
  leader_separated            (per track and task) the leader is separated from the runner-up by the paired test
  species_statement           (per species) enough independent clusters in the primary population
  reference_group_statement   (per reference group, tier and independence) the same rule: enough independent clusters to report a result for the group
  false_positive_behaviour    enough plasmid-free isolates
  amr_placement               curated AMR truth was scored
  database_leakage_assessed   every ranked tool's database overlap was screened
  protocol_frozen             the pre-registered parameters were locked and unchanged for the run
  current_version             the run was made by this version of PlasBench
  independently_rebuildable   predictions, alignments and truth tables are kept for the scored isolates

Outputs <prefix>.evidence_status.tsv and <prefix>.evidence_status.md. Advisory; changes nothing else.

Usage:
  python python/evidence_status.py --results-dir results --sample-sheet samples.tsv [--data-dir data]

Standard library only.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import data_nature  # noqa: E402
import headline_design as hd
import strict_agreement  # noqa: E402
import run_inputs  # noqa: E402
from resampling import MIN_CLUSTERS_TEST  # noqa: E402

# Project defaults for the two thresholds no other part of PlasBench defines; both are stated beside the claim.
MIN_DESCRIPTIVE_ISOLATES = 5
MIN_NEGATIVE_CONTROLS = 5
FIELDS = ["claim", "scope", "supported", "evidence", "needed"]
SUPPORTED, UNSUPPORTED, UNKNOWN = "yes", "no", "not_assessable"


def claim(name, supported, evidence, needed="", scope="run"):
    return {"claim": name, "scope": scope, "supported": supported, "evidence": evidence,
            "needed": "" if supported == SUPPORTED else needed}


def current_version():
    path = Path(HERE).parent / "plasbench" / "__init__.py"
    if not path.is_file():
        return ""
    match = re.search(r'__version__\s*=\s*"([^"]+)"', path.read_text(encoding="utf-8"))
    return match.group(1) if match else ""


def read_manifest(results):
    path = results / "run_manifest.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def assess(run, data_dir=None):
    design, results = run.design, run.results_dir
    rows = run.rows
    samples = sorted({r["sample"] for r in rows})
    tools = sorted({r["tool"] for r in rows if not design.is_baseline(r["tool"])})
    sheet_rows = {r["sample_id"]: r for r in run.sheet_rows if r.get("sample_id")}
    synthetic = data_nature.all_synthetic(set(samples), sheet_rows)
    claims = []

    claims.append(claim("pipeline_ran", UNSUPPORTED if synthetic or not tools else SUPPORTED,
                        "all isolates are synthetic demonstration data" if synthetic else
                        f"{len(tools)} real tool(s) scored on {len(samples)} isolate(s)",
                        "a run of real tools on real isolates"))
    if synthetic:
        for name in ("descriptive_comparison", "ranking_with_uncertainty", "leader_separated"):
            claims.append(claim(name, UNSUPPORTED, "synthetic data says nothing about real tools", "real isolates"))
        return claims

    shared_best = 0
    for _, _, group_rows, failed, plasmid in run_inputs.groups(run):
        metric = hd.ranking_metric(group_rows[0]["analysis_track"], design.task(group_rows[0]["tool"], rows)) if group_rows else "f1"
        by_tool, shared, _ = hd.shared_values(group_rows, metric, failed, known_tools=set(failed), eligible_samples=plasmid & set(samples))
        real = [t for t, v in by_tool.items() if v and not design.is_baseline(t)]
        if len(real) >= 2:
            shared_best = max(shared_best, len(shared))
    claims.append(claim("descriptive_comparison", SUPPORTED if shared_best >= MIN_DESCRIPTIVE_ISOLATES else UNSUPPORTED,
                        f"largest isolate set shared by two or more real tools of one task: {shared_best}",
                        f"at least {MIN_DESCRIPTIVE_ISOLATES} isolates shared by two or more real tools (project default)"))

    leaderboard = run_inputs.read_table(results / "benchmark.leaderboard.tsv")
    available = run.selection.status == hd.PRIMARY_AVAILABLE
    if not leaderboard:
        claims.append(claim("ranking_with_uncertainty", UNKNOWN, "no benchmark.leaderboard.tsv", "run stage 6"))
    group_keys = []
    for row in leaderboard:
        key = (row.get("analysis_track", ""), row.get("task", ""))
        if key not in group_keys:
            group_keys.append(key)
    for key in group_keys:
        group = [r for r in leaderboard if (r.get("analysis_track", ""), r.get("task", "")) == key]
        real = [r for r in group if not design.is_baseline(r.get("tool", ""))]
        if not real:
            continue
        scope = f"{key[0]}/{key[1]}"
        leader = min(real, key=lambda r: int(r.get("rank") or 10 ** 6))
        clusters = int(run_inputs.number(leader.get("n_ranking_clusters") or leader.get("n_independent_clusters")) or 0)
        primary = available and (leader.get("primary_status") or "") == hd.PRIMARY_AVAILABLE
        has_interval = bool(leader.get("ranking_ci_low") or leader.get("f1_ci_low"))
        warning = leader.get("ranking_warning", "")
        ranked_ok = primary and has_interval and len(real) >= 2 and not warning
        claims.append(claim("ranking_with_uncertainty", SUPPORTED if ranked_ok else UNSUPPORTED,
                            f"primary analysis {leader.get('primary_status') or run.selection.status}; {len(real)} real tool(s); "
                            f"{clusters} independent cluster(s); interval {'present' if has_interval else 'absent'}"
                            + (f"; warning: {warning}" if warning else ""),
                            f"independent headline-tier references from at least {design.min_primary_clusters} clusters, two or more "
                            "tools on a shared isolate set", scope))
        separated = (leader.get("significant_vs_runner_up") or "").strip().lower()
        # Leading on the registered endpoint is not enough: the leader must also lead when ignored sequence is charged.
        confirmed = (leader.get("leader_confirmed_strict") or "").strip().lower()
        strict_separated = strict_agreement.strict_separation(leader)
        if ranked_ok and separated in ("yes", "true") and confirmed == "yes" and strict_separated == "yes":
            state = SUPPORTED
        elif separated in ("", "not_assessed") or confirmed in ("", "not_assessed") or (separated in ("yes", "true") and confirmed == "yes" and strict_separated == "not_assessed"):
            state = UNKNOWN
        else:
            state = UNSUPPORTED
        claims.append(claim("leader_separated", state,
                            f"leader {leader.get('tool')}; significant_vs_runner_up: {separated or 'blank'}; confirmed under strict scoring: {confirmed or 'not recorded'}; "
                            f"separated under strict scoring: {strict_separated}",
                            f"a supported ranking and a paired test over at least {MIN_CLUSTERS_TEST} independent clusters that "
                            "separates the leader, and the same leader under strict scoring, separated there by the same test", scope))

    primary_samples = sorted({r["sample"] for r in run.selection.rows}) if available else []
    species = {}
    for sample in primary_samples:
        if design.species.get(sample):
            species.setdefault(design.species[sample], set()).add(design.cluster(sample))
    if not species:
        claims.append(claim("species_statement", UNSUPPORTED, "no species has isolates in an available primary analysis",
                            f"{design.min_species_clusters} independent clusters for a species in the primary analysis", "all species"))
    for name, clusters in sorted(species.items(), key=lambda item: (-len(item[1]), item[0])):
        claims.append(claim("species_statement", SUPPORTED if len(clusters) >= design.min_species_clusters else UNSUPPORTED,
                            f"{len(clusters)} independent cluster(s) in the primary analysis",
                            f"{design.min_species_clusters} independent clusters", name))

    # The same rule for every other stratum a result is reported by: a statement about a reference group needs as many independent clusters as a species statement does.
    by_group = {}
    for sample in sorted({r["sample"] for r in rows}):
        by_group.setdefault(design.reference_group(sample), set()).add(design.cluster(sample))
    for name, clusters in sorted(by_group.items(), key=lambda item: (-len(item[1]), item[0])):
        claims.append(claim("reference_group_statement", SUPPORTED if len(clusters) >= design.min_species_clusters else UNSUPPORTED,
                            f"{len(clusters)} independent cluster(s) with references of this group",
                            f"{design.min_species_clusters} independent clusters (a result reported for this reference group)", name))

    negatives = sorted({r["sample"] for r in run.raw.values() if run_inputs.number(r.get("true_plasmid_count")) == 0
                        and not design.ambiguous_plasmids(r["sample"])})
    claims.append(claim("false_positive_behaviour", SUPPORTED if len(negatives) >= MIN_NEGATIVE_CONTROLS else UNSUPPORTED,
                        f"{len(negatives)} plasmid-free isolate(s) scored",
                        f"at least {MIN_NEGATIVE_CONTROLS} plasmid-free isolates (project default; cohorts/negative-controls-v1.tsv)"))

    amr = [r for r in run_inputs.read_table(results / "benchmark.amr_placement.tsv")]
    claims.append(claim("amr_placement", SUPPORTED if amr else UNSUPPORTED,
                        f"{len(amr)} AMR placement row(s)", "curated truth_amr.tsv tables (plasbench promote-amr-truth)"))

    overlap = run_inputs.read_table(results / "benchmark.database_overlap.tsv")
    if not overlap:
        claims.append(claim("database_leakage_assessed", UNKNOWN, "no benchmark.database_overlap.tsv", "run stage 6 with database release dates"))
    else:
        column = next((c for c in ("overlap_status", "status", "overlap") if c in overlap[0]), None)
        if column is None:
            claims.append(claim("database_leakage_assessed", UNKNOWN, "overlap table has no status column", "a current overlap table"))
        else:
            ranked = [r for r in overlap if r.get("tool") in tools]
            open_tools = sorted({r["tool"] for r in ranked if r.get(column) in ("", "not_assessed", "unknown")}
                                | (set(tools) - {r.get("tool") for r in ranked}))
            claims.append(claim("database_leakage_assessed", SUPPORTED if not open_tools else UNSUPPORTED,
                                "every ranked tool screened" if not open_tools else "not assessed for: " + ", ".join(open_tools),
                                "database release dates or sequences for those tools (config/tool_database_releases.tsv)"))

    manifest = read_manifest(results)
    prereg = manifest.get("preregistration") or {}
    if not prereg:
        claims.append(claim("protocol_frozen", UNKNOWN, "no pre-registration record in run_manifest.json", "a run manifest"))
    else:
        frozen = bool(prereg.get("locked") and prereg.get("matches") and not prereg.get("to_fix") and not prereg.get("env_mismatches"))
        claims.append(claim("protocol_frozen", SUPPORTED if frozen else UNSUPPORTED,
                            f"locked {prereg.get('locked')}; matches {prereg.get('matches')}; unfixed {len(prereg.get('to_fix') or [])}; "
                            f"departures {len(prereg.get('env_mismatches') or [])}",
                            "a frozen, matching lock with no departures (plasbench analysis freeze-prereg --verify)"))
    made, now = str(manifest.get("tool_version") or ""), current_version()
    if not made or not now:
        claims.append(claim("current_version", UNKNOWN, "version not recorded", "a run manifest"))
    else:
        claims.append(claim("current_version", SUPPORTED if made == now else UNSUPPORTED,
                            f"run made with {made}; this is {now}", "re-run or re-score with the current version"))

    complete, checked = 0, 0
    scored_pairs = {(r["sample"], r["tool"]) for r in rows}
    for sample, tool in sorted(scored_pairs):
        folder = results / sample
        truth = (folder / "truth.tsv").is_file() or bool(data_dir and (Path(data_dir) / sample / "truth.tsv").is_file())
        checked += 1
        complete += truth and (folder / f"pred_{tool}.plasmid.fasta").is_file() and (folder / f"{tool}.pred_vs_ref.paf").is_file()
    claims.append(claim("independently_rebuildable", SUPPORTED if checked and complete == checked else UNSUPPORTED,
                        f"{complete} of {checked} scored isolate-tool pairs keep their prediction, alignment and truth table",
                        "archive predictions, alignments and truth tables with the results"))
    return claims


def markdown(claims, run):
    supported = [c for c in claims if c["supported"] == SUPPORTED]
    lines = ["# What this run's evidence supports", "",
             f"Primary analysis: **{run.selection.status}**" + (f" ({run.selection.reason})" if run.selection.reason else "") + ".", "",
             f"{len(supported)} of {len(claims)} claim checks are supported. A claim marked `no` or `not_assessable` must not be "
             "made from this run.", "", "| Claim | Scope | Supported | Evidence | Needed otherwise |", "|---|---|---|---|---|"]
    for item in claims:
        cells = [str(item[field]).replace("|", "\\|").replace("\n", " ") for field in FIELDS]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "Supported claims describe this benchmark only. None of them is evidence of resistance transmission, "
                  "outbreak linkage, clinical validity or performance on isolates unlike these."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    run_inputs.add_arguments(parser)
    parser.add_argument("--data-dir", help="data folder of the run, used to find truth tables")
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark")
    args = parser.parse_args(argv)
    run = run_inputs.load(args)
    prefix = args.out_prefix or os.path.join(args.results_dir, "benchmark")
    claims = assess(run, args.data_dir)
    run_inputs.write_table(prefix + ".evidence_status.tsv", FIELDS, claims)
    with open(prefix + ".evidence_status.md", "w", encoding="utf-8", newline="\n") as handle:
        handle.write(markdown(claims, run))
    yes = sum(c["supported"] == SUPPORTED for c in claims)
    print(f"[evidence_status] {yes} of {len(claims)} claim check(s) supported -> {prefix}.evidence_status.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
