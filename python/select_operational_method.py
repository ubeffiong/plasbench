#!/usr/bin/env python3
"""Create conservative method recommendations and reusable per-isolate candidates.

This module deliberately separates two claims:
* truth_set_best_candidate: selected with complete-reference metrics and valid
  only for a benchmark isolate; and
* operational_method_recommendation: a coverage-gated method recommendation
  that may be applied to an unknown isolate, but never claims its output is
  biologically confirmed.

It copies an already-produced tool FASTA into ``selected_candidates/<sample>``. No tool
is rerun and no synthetic consensus sequence is fabricated.
"""

import argparse
import csv
import json
import math
import os
import statistics
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from tool_capabilities import read_capabilities
from recommendation_model import (DEFAULT_DECISION_PROFILE, DECISION_PROFILES, attach_assembly_stats,
                                  decision_score, load_assembly_stats, load_model)
from plasbench_common import merge_intervals as _merge_intervals, interval_overlap_bp as interval_overlap  # noqa: E402
from plasbench_common import reference_free_samples, simulated_to_exclude  # noqa: E402
import strict_agreement


NUMERIC = ("precision", "recall", "f1", "plasmid_recall", "bin_f1", "unmapped_pred_bp",
           "true_plasmid_bp", "split_events", "merge_events", "contaminated_bins",
           "contamination_fraction", "ambiguously_mapped_pred_bp", "repeat_ambiguity_bp",
           "predicted_record_count", "true_plasmid_count", "fragmentation_excess_records")


def read_tsv(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def number(row, key, default=None):
    value = str(row.get(key) or "").strip()
    try:
        return float(value) if value else default
    except ValueError:
        return default


def sample_metadata(path):
    # Curated sample sheets may retain explanatory comment rows below the
    # header. csv.DictReader alone would treat those as sample identifiers.
    with open(path, newline="", encoding="utf-8") as handle:
        rows = csv.DictReader((line for line in handle if line.strip() and not line.lstrip().startswith("#")), delimiter="\t")
        return {row["sample_id"]: row for row in rows
                if row.get("sample_id") and not row["sample_id"].lstrip().startswith("#")}


def status_profiles(path):
    profiles = defaultdict(lambda: {"counts": Counter(), "runtime_seconds": [], "peak_rss_kb": []})
    if not path or not Path(path).is_file():
        return profiles
    for row in read_tsv(path):
        if row.get("tool") and row.get("status"):
            profile = profiles[row["tool"]]
            profile["counts"][row["status"]] += 1
            for field in ("runtime_seconds", "peak_rss_kb"):
                value = number(row, field)
                if value is not None and value >= 0:
                    profile[field].append(value)
    return profiles


def band(value, limits, labels):
    if value is None:
        return "not_recorded"
    for limit, label in zip(limits, labels):
        if value < limit:
            return label
    return labels[-1]


def annotate(row, metadata):
    result = dict(row)
    sample = metadata.get(row["sample"], {})
    result["organism"] = sample.get("organism") or "not_recorded"
    result["truth_technology"] = sample.get("truth_technology") or "not_recorded"
    result["sample_origin"] = sample.get("sample_origin") or "not_recorded"
    result["collection_country"] = sample.get("collection_country") or sample.get("country") or "not_recorded"
    result["gram_group"] = sample.get("gram_group") or "not_recorded"
    result["plasmid_size_band"] = band(number(row, "true_plasmid_bp"), (10_000, 100_000), ("small", "medium", "large"))
    result["plasmid_count_band"] = band(number(row, "true_plasmid_count"), (2, 5), ("single", "few", "many"))
    result["read_depth_x"] = number(sample, "read_depth_x")
    result["read_depth_band"] = band(result["read_depth_x"], (30, 80), ("low", "moderate", "high"))
    result["amr_status"] = "AMR annotated" if number(row, "true_amr_gene_count", 0) > 0 else "AMR not annotated"
    result["fragmentation_excess_records"] = max(0.0, number(row, "predicted_record_count", 0.0) - number(row, "recovered_plasmid_count", 0.0))
    # score_plasmids.py always writes analysis_track (short_read/long_read/
    # hybrid); dict(row) above already copies it forward, but make it
    # explicit (with the same fallback the scoring CLI itself defaults to)
    # so it's a documented, guaranteed-present stratification field rather
    # than an incidental pass-through.
    result["analysis_track"] = row.get("analysis_track") or "short_read"
    # read_quality_band is attached separately, by attach_read_quality_bands()
    # (needs data_dir, which this function does not have) -- defaulted here
    # so every row has the key even before that step runs, or when it's
    # never called at all (e.g. an older invocation with no --data-dir).
    result.setdefault("read_quality_band", "not_recorded")
    return result


def attach_read_quality_bands(rows, data_dir):
    """Read each sample's data/<sample>/observed_read_quality.tsv (stage 2,
    measure_read_quality.py; long-read/hybrid samples only) and set
    read_quality_band on every row for that sample, in place.

    Mirrors recommendation_model.py's load_assembly_stats/attach_assembly_stats
    shape. A sample with no such file (short-read-only, or predates this
    feature) keeps annotate()'s "not_recorded" default -- never an error.
    """
    if not data_dir:
        return rows
    quality_by_sample = {}
    for path in sorted(Path(data_dir).glob("*/observed_read_quality.tsv")):
        try:
            with open(path, newline="", encoding="utf-8") as handle:
                row = next(csv.DictReader(handle, delimiter="\t"), None)
        except (OSError, csv.Error):
            continue
        if row and row.get("mean_phred_quality"):
            quality_by_sample[path.parent.name] = number(row, "mean_phred_quality")
    for row in rows:
        quality = quality_by_sample.get(row.get("sample"))
        if quality is not None:
            row["read_quality_band"] = band(quality, (10, 20), ("low", "moderate", "high"))
    return rows


def failed_run_rows(rows, status_path):
    """One row for each failed run on a plasmid-bearing isolate that has no score, so a recommendation counts it as the leaderboard does.

    The row is what a completed run that predicted nothing would give: F1, recall and plasmid recall 0, precision blank. Bin F1 and AMR-gene recall are 0 where the
    isolate has them for any tool. Infrastructure failures are never scored (aggregate_results.read_failed_samples). Truth columns come from the isolate's scored rows.
    """
    from aggregate_results import read_failed_samples
    truth_columns = ("sample", "analysis_track", "true_plasmid_bp", "true_plasmid_count", "true_amr_gene_count")
    donors, have_bins, have_amr, tracks, scored = {}, set(), set(), {}, set()
    for row in rows:
        sample = row.get("sample")
        scored.add((row.get("tool"), sample))
        if number(row, "f1") is not None:
            donors.setdefault(sample, row)
        if number(row, "bin_f1") is not None:
            have_bins.add(sample)
        if number(row, "amr_gene_recall") is not None:
            have_amr.add(sample)
        tracks.setdefault(row.get("tool"), row.get("analysis_track"))
    added = []
    for tool, samples in sorted(read_failed_samples(status_path).items()):
        for sample in sorted(samples):
            if sample not in donors or (tool, sample) in scored:
                continue
            row = {key: donors[sample].get(key, "") for key in truth_columns}
            if tracks.get(tool):
                row["analysis_track"] = tracks[tool]
            row.update({"tool": tool, "f1": "0", "recall": "0", "plasmid_recall": "0", "precision": "", "run_failed": "yes",
                        "bin_f1": "0" if sample in have_bins else "", "amr_gene_recall": "0" if sample in have_amr else ""})
            added.append(row)
    return added


def tool_quality(rows, statuses, total_samples, model=None, decision_profile=DEFAULT_DECISION_PROFILE):
    """Multi-objective descriptive score, only used after eligibility checks.

    model (optional): a ready RecommendationModel (recommendation_model.py).
    When given, f1/plasmid_recall become the model's own prediction for each
    row's own features, averaged over the stratum's rows -- interpolation
    from continuous isolate features, instead of a raw observed-value mean.
    Every other component (precision, recall, bin_score, failure_rate,
    penalties) is unchanged; the model was only asked to predict those two.

    decision_profile: a named weight set from recommendation_model.py's
    DECISION_PROFILES. The default reproduces today's original single
    formula exactly; a different profile only changes ranking, never which
    isolates/tools are eligible in the first place.
    """
    by_tool, failed_by_tool = defaultdict(list), defaultdict(list)
    for row in rows:
        (failed_by_tool if row.get("run_failed") else by_tool)[row["tool"]].append(row)
    output = {}
    # A failed run lowers the accuracy means (failed_run_rows); eligibility, coverage and the penalties describe the runs that produced a score.
    for tool, values in by_tool.items():
        with_failed = values + failed_by_tool.get(tool, [])
        mean = lambda key, fallback=0.0: sum(number(row, key, fallback) or fallback for row in values) / len(values)

        def mean_defined(key, fallback=0.0):
            # F1, precision and recall are blank (undefined) on an isolate with no
            # true plasmid. Averaging that blank as 0.0 over every row would pull a
            # tool's score down for an isolate on which nothing could be recalled,
            # contradicting the "undefined is never zero" rule the scorer and the
            # leaderboard follow. Average only the rows where the value exists; the
            # fallback applies only when none do.
            defined = [value for value in (number(row, key) for row in with_failed) if value is not None]
            return sum(defined) / len(defined) if defined else fallback

        if model is not None:
            f1 = sum(model.predict("f1", row) for row in values) / len(with_failed)
            plasmid = sum(model.predict("plasmid_recall", row) for row in values) / len(with_failed)
        else:
            f1 = mean_defined("f1")
            plasmid = mean_defined("plasmid_recall", f1)
        precision, recall = mean_defined("precision"), mean_defined("recall")
        bin_values = [number(row, "bin_f1") for row in values if number(row, "bin_f1") is not None]
        if bin_values:
            bin_values += [0.0 for row in failed_by_tool.get(tool, []) if number(row, "bin_f1") is not None]
        bin_score = sum(bin_values) / len(bin_values) if bin_values else None
        amr_values = [number(row, "amr_gene_recall") for row in values if number(row, "amr_gene_recall") is not None]
        if amr_values:
            amr_values += [0.0 for row in failed_by_tool.get(tool, []) if number(row, "amr_gene_recall") is not None]
        amr_gene_recall = sum(amr_values) / len(amr_values) if amr_values else None
        profile = statuses[tool]
        completed = profile["counts"]["completed"] + profile["counts"]["reused"]
        # Only runs that were attempted and failed count against a tool. A skipped
        # run (command not installed, database missing, no assembly graph) is a
        # deployment gap, not the tool getting something wrong; it already lowers
        # `coverage`, which is what gates eligibility, so counting it here as well
        # would penalise the same absence twice.
        failed = profile["counts"]["failed"]
        attempted = completed + failed
        failure_rate = failed / attempted if attempted else 0.0
        runtime = statistics.median(profile["runtime_seconds"]) if profile["runtime_seconds"] else None
        memory = statistics.median(profile["peak_rss_kb"]) if profile["peak_rss_kb"] else None
        structural_penalty = min(1.0, mean("split_events") + mean("merge_events")) * .03
        structural_penalty += min(1.0, mean("contamination_fraction")) * .05
        structural_penalty += min(1.0, mean("ambiguously_mapped_pred_bp") / max(1.0, mean("true_plasmid_bp"))) * .02
        structural_penalty += min(1.0, mean("fragmentation_excess_records") / max(1.0, mean("true_plasmid_count"))) * .02
        resource_penalty = 0.0
        if runtime is not None: resource_penalty += .02 * min(1.0, math.log1p(runtime) / math.log1p(3600))
        if memory is not None: resource_penalty += .01 * min(1.0, memory / (16 * 1024 * 1024))
        effective_profile = decision_profile
        # A missing AMR truth table is not evidence of failed AMR recovery.
        # Never convert unavailable into zero merely to make an AMR-focused
        # profile executable; downgrade visibly to its non-gene counterpart.
        if decision_profile == "amr_context" and amr_gene_recall is None:
            effective_profile = "amr_surveillance"
        quality = decision_score(f1, precision, recall, plasmid, bin_score, failure_rate,
                                 structural_penalty, resource_penalty, profile=effective_profile,
                                 amr_gene_recall=amr_gene_recall)
        output[tool] = {
            "tool": tool, "n_scored": len(values), "coverage": len({row["sample"] for row in values}) / total_samples if total_samples else 0.0,
            "mean_f1": f1, "mean_precision": precision, "mean_recall": recall,
            "mean_plasmid_recall": plasmid, "mean_bin_f1": bin_score,
            "mean_amr_gene_recall": amr_gene_recall, "decision_profile_effective": effective_profile,
            "failure_rate": failure_rate, "median_runtime_seconds": runtime,
            "median_peak_rss_kb": memory, "decision_score": quality, "model_used": model is not None,
        }
    return output


def eligible(summary, min_samples, min_coverage):
    return summary["n_scored"] >= min_samples and summary["coverage"] >= min_coverage


def applicability_tier(summary, min_samples, min_coverage):
    """Graded eligibility, beyond eligible()'s existing binary pass/fail:
    unsupported/low/moderate/high, based on how far n_scored/coverage clear
    the configured minimums. Purely descriptive: eligible()'s own binary
    gate is still what decides "primary" candidacy; this only adds
    visibility into how comfortably a tool cleared it, letting a reader
    treat a just-barely-eligible recommendation with more caution than one
    resting on several times the minimum evidence.
    """
    if not eligible(summary, min_samples, min_coverage):
        return "unsupported"
    sample_ratio = summary["n_scored"] / min_samples if min_samples else float("inf")
    coverage_margin = summary["coverage"] - min_coverage
    if sample_ratio >= 2.0 and coverage_margin >= 0.15:
        return "high"
    if sample_ratio >= 1.4 or coverage_margin >= 0.08:
        return "moderate"
    return "low"


def tools_of_task(registry_path, tools, task):
    """The tools among `tools` whose evaluation_task in the capability registry is `task`; None when the registry cannot be read or no scored tool has that task
    (the caller then keeps every tool and says so). Tasks are never compared with each other, so a recommendation is made for one task."""
    try:
        registry = read_capabilities(Path(registry_path))
    except (OSError, ValueError, KeyError):
        return None
    allowed = {tool for tool in tools if (registry.get(tool) or {}).get("evaluation_task") == task}
    return allowed or None


def reconstruction_tools(registry_path, tools):
    """The tools among `tools` that the capability registry gives the BINNING-RECONSTRUCTION task (they group existing contigs into plasmid bins). Kept for callers that
    predate tools_of_task(); a reassembler is a different task and is not in this set.

    (Older text, still true of the idea:)

    Everything else (classifiers, re-assemblers whose contigs are not bins) is ranked on the CLASSIFICATION task. The two tasks are never compared with each
    other anywhere else in the benchmark, so a recommendation must not compare them either: an overall winner chosen across tasks can be a tool that does not
    reconstruct plasmids at all. Returns None when the registry cannot be read or no scored tool is binning-capable (the caller then keeps every tool and says so).
    """
    try:
        registry = read_capabilities(Path(registry_path))
    except (OSError, ValueError, KeyError):
        return None
    allowed = {tool for tool in tools if (registry.get(tool) or {}).get("evaluation_task") == "binning_reconstruction"}
    return allowed or None


UNCONFIRMED_STATES = ("no", "weak_strict", "unconfirmed (tie)")


def leader_confirmations(leaderboard_path):
    """{tool: leader_confirmed_strict} for every tool that leads a (track, task) group of benchmark.leaderboard.tsv; None when there is no leaderboard.

    The decision score is a different ranking from the registered endpoint. Strict confirmation (strict_agreement.py) is computed for the registered leader only,
    so a primary tool that is not a group's leader has no strict confirmation at all and is reported as unconfirmed, never as confirmed."""
    if not leaderboard_path or not Path(leaderboard_path).is_file():
        return None
    states = {}
    for row in read_tsv(leaderboard_path):
        state = (row.get("leader_confirmed_strict") or "").strip()
        if state == strict_agreement.CONFIRMED:
            state = strict_agreement.effective_state(row)
        if state:
            previous = states.get(row.get("tool"))
            if previous is None or previous == "yes":
                states[row.get("tool")] = state
    return states


def strict_confirmation_of(tool, states):
    if states is None:
        return "not assessed (no leaderboard)"
    state = states.get(tool)
    if state is None:
        return "unconfirmed (not the registered leader of its group; the decision score has no strict check)"
    return {"yes": "yes", "not_assessed": "not assessed"}.get(state, "unconfirmed (" + state + ")" if not state.startswith("unconfirmed") else state)


def write_recommendations(rows, statuses, total_samples, out_path, min_samples, min_coverage, validation_ready=True,
                          model=None, decision_profile=DEFAULT_DECISION_PROFILE, min_expected_score=0.0, task="", leader_states=None):
    """Write benchmark.recommendations.tsv: one primary tool per scope, or none.

    min_expected_score (decision D11, RECOMMENDATION_MIN_EXPECTED_SCORE): when the
    best eligible tool's expected F1 (its mean F1 in the scope) is below it, no tool
    is recommended; the row says "no tool expected to reconstruct plasmids
    reliably" instead of naming a winner that would mislead a user.
    """
    scopes = [("overall", "all", rows)]
    for field in ("organism", "gram_group", "truth_technology", "sample_origin", "collection_country",
                  "plasmid_size_band", "plasmid_count_band", "read_depth_band", "amr_status",
                  "analysis_track", "read_quality_band"):
        groups = defaultdict(list)
        for row in rows:
            groups[row[field]].append(row)
        scopes.extend((field, value, group) for value, group in sorted(groups.items()))
    columns = ["scope", "group", "tool", "eligible", "applicability", "recommendation", "reason", "n_scored", "coverage",
               "mean_f1", "mean_precision", "mean_recall", "mean_plasmid_recall", "mean_bin_f1", "mean_amr_gene_recall", "decision_profile_effective", "failure_rate",
               "median_runtime_seconds", "median_peak_rss_kb", "decision_score", "strict_confirmation", "task"]
    recommendations, written = {}, []
    for scope, group, group_rows in scopes:
        summaries = tool_quality(group_rows, statuses, total_samples if scope == "overall" else len({row["sample"] for row in group_rows}),
                                 model=model, decision_profile=decision_profile)
        candidates = [item for item in summaries.values() if eligible(item, min_samples, min_coverage)] if validation_ready else []
        winner = max(candidates, key=lambda item: (item["decision_score"], item["mean_f1"], item["tool"])) if candidates else None
        below_floor = winner if winner and winner["mean_f1"] < min_expected_score else None
        if below_floor:
            winner = None
        recommendations[(scope, group)] = winner["tool"] if winner else None
        for item in sorted(summaries.values(), key=lambda value: (-value["decision_score"], value["tool"])):
            item = dict(item)
            reason = ("coverage-gated multi-objective recommendation" if winner and item["tool"] == winner["tool"]
                      else (f"no tool expected to reconstruct plasmids reliably: best expected F1 "
                            f"{below_floor['mean_f1']:.2f} < {min_expected_score:.2f}")
                      if below_floor and item["tool"] == below_floor["tool"]
                      else "independent-study validation unavailable" if not validation_ready
                      else "insufficient coverage or not the highest eligible decision score")
            if item.get("model_used"):
                reason += " (model-fitted)"
            item.update({"task": task, "scope": scope, "group": group, "eligible": str(eligible(item, min_samples, min_coverage)).lower(),
                         "applicability": applicability_tier(item, min_samples, min_coverage) if validation_ready else "unsupported",
                         "recommendation": "primary" if winner and item["tool"] == winner["tool"] else "none",
                         "reason": reason, "strict_confirmation": ""})
            if item["recommendation"] == "primary":
                item["strict_confirmation"] = strict_confirmation_of(item["tool"], leader_states)
                if item["strict_confirmation"] not in ("yes",):
                    item["reason"] += "; not confirmed under strict scoring: " + item["strict_confirmation"]
            written.append(item)
    with open(out_path, "w", newline="", encoding="utf-8") as handle:
        # extrasaction='ignore': tool_quality()'s summary dict also carries an
        # internal-only 'model_used' flag (consumed above for the reason
        # text), which must never become a new column -- output schema stays
        # identical whether or not the recommendation model is in use.
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        for row in written:
            row["mean_bin_f1"] = "" if row["mean_bin_f1"] is None else f"{row['mean_bin_f1']:.4f}"
            for key in ("coverage", "mean_f1", "mean_precision", "mean_recall", "mean_plasmid_recall", "failure_rate", "decision_score"):
                row[key] = f"{row[key]:.4f}"
            for key in ("median_runtime_seconds", "median_peak_rss_kb"):
                row[key] = "" if row[key] is None else f"{row[key]:.2f}"
            writer.writerow(row)
    return recommendations, written


def candidate_quality(row):
    f1 = number(row, "f1", 0.0)
    plasmid = number(row, "plasmid_recall", f1)
    bin_score = number(row, "bin_f1", f1)
    unmapped = number(row, "unmapped_pred_bp", 0.0)
    truth_bp = max(1.0, number(row, "true_plasmid_bp", 1.0))
    split = number(row, "split_events", 0.0)
    merge = number(row, "merge_events", 0.0)
    contamination = number(row, "contamination_fraction", 0.0)
    ambiguous = number(row, "ambiguously_mapped_pred_bp", 0.0)
    fragmentation = number(row, "fragmentation_excess_records", 0.0)
    return .45 * f1 + .20 * plasmid + .15 * bin_score + .10 * number(row, "precision", 0.0) + .10 * number(row, "recall", 0.0) - .10 * min(1.0, unmapped / truth_bp) - .05 * min(1.0, ambiguous / truth_bp) - .03 * (split + merge + fragmentation) - .10 * contamination


def confirmation_requirement(row):
    reasons = []
    if number(row, "f1", 0.0) < 0.90: reasons.append("base-level F1 below 0.90")
    if number(row, "plasmid_recall", 0.0) < 0.90: reasons.append("plasmid-level recovery below 0.90")
    if number(row, "split_events", 0.0) or number(row, "merge_events", 0.0): reasons.append("split or merge diagnostic")
    if number(row, "contamination_fraction", 0.0) > 0.02: reasons.append("chromosome contamination above 2%")
    if number(row, "unmapped_pred_bp", 0.0) > max(1000, number(row, "true_plasmid_bp", 0.0) * 0.05): reasons.append("substantial unmapped predicted sequence")
    if number(row, "ambiguously_mapped_pred_bp", 0.0) > max(1000, number(row, "true_plasmid_bp", 0.0) * 0.05): reasons.append("substantial plasmid/chromosome mapping ambiguity")
    if number(row, "fragmentation_excess_records", 0.0) > 2: reasons.append("fragmented predicted reconstruction")
    return reasons


def reference_footprint(path):
    """Reference-coordinate coverage for a prediction, used for tool agreement."""
    covered = defaultdict(list)
    if not path.is_file():
        return covered
    for raw in path.read_text(encoding="utf-8").splitlines():
        fields = raw.split("\t")
        if len(fields) < 9: continue
        try: start, stop = sorted((int(fields[7]), int(fields[8])))
        except ValueError: continue
        covered[fields[5]].append((start, stop))
    return {target: merge_intervals(intervals)[0] for target, intervals in covered.items()}


def merge_intervals(intervals):
    merged = _merge_intervals(intervals)
    return merged, sum(end - start for start, end in merged)


def cross_tool_agreement(results_dir, sample, selected_tool, candidates):
    """Jaccard agreement of mapped reference footprints among completed tools."""
    if not selected_tool:
        return {"status": "not_assessed", "reason": "no selected method"}
    source_dir = Path(results_dir) / sample
    selected = reference_footprint(source_dir / f"{selected_tool}.pred_vs_ref.paf")
    if not selected:
        return {"status": "not_assessed", "reason": "reference-coordinate maps unavailable"}
    compared, values = [], []
    for row in candidates:
        tool = row["tool"]
        if tool == selected_tool: continue
        other = reference_footprint(source_dir / f"{tool}.pred_vs_ref.paf")
        if not other: continue
        intersection = union = 0
        for target in set(selected) | set(other):
            _, left = merge_intervals(selected.get(target, [])); _, right = merge_intervals(other.get(target, []))
            intersection += interval_overlap(selected.get(target, []), other.get(target, []))
            union += left + right - interval_overlap(selected.get(target, []), other.get(target, []))
        if union:
            value = intersection / union
            values.append(value); compared.append({"tool": tool, "reference_footprint_jaccard": round(value, 4)})
    if not values:
        return {"status": "not_assessed", "reason": "no comparable completed tool maps"}
    mean = sum(values) / len(values)
    return {"status": "high" if mean >= .8 else "moderate" if mean >= .5 else "low",
            "mean_reference_footprint_jaccard": round(mean, 4), "compared_tools": compared,
            "meaning": "Agreement is reference-footprint overlap, not proof of structural identity."}


def structural_evidence(results_dir, sample, tool):
    """Read only evidence that passed the strict provenance validator."""
    path = Path(results_dir) / sample / f"pred_{tool}.evidence.tsv"
    validation = Path(results_dir) / sample / f"{tool}.structural_evidence.validation.json"
    if not tool or not path.is_file():
        return {"status": "not_supplied", "items": []}
    try:
        payload = json.loads(validation.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "not_validated", "items": []}
    if payload.get("status") != "validated":
        return {"status": "invalid", "items": [], "errors": payload.get("errors", [])}
    return {"status": "validated_source_evidence", "items": payload.get("items", []), "validated_closure_items": payload.get("validated_closure_items", []), "meaning": payload.get("meaning", "")}


def candidate_dir(results_dir, sample):
    """Collect every sample's selected candidate under one directory.

    Gathering the chosen reconstructions is a routine step -- handing them to a
    collaborator, loading them into a viewer -- and each file previously carried
    the same name, so collecting them silently overwrote all but one.
    """
    return Path(results_dir) / "selected_candidates" / sample


def copy_candidate(results_dir, sample, tool, destination):
    source_dir = Path(results_dir) / sample
    destination.mkdir(parents=True, exist_ok=True)
    for old in destination.glob(f"{sample}.candidate.*"):     # an earlier selection (maybe another tool) must not stay beside this one
        old.unlink()
    copied = []
    # Every copied file carries the sample id, so the files stay identifiable
    # once they are moved out of the directory that named them.
    mapping = {
        f"pred_{tool}.plasmid.fasta": f"{sample}.candidate.plasmid.fasta",
        f"pred_{tool}.bins.tsv": f"{sample}.candidate.bins.tsv",
        f"{tool}.pred_vs_ref.paf": f"{sample}.candidate.pred_vs_ref.paf",
        f"{tool}.pred_vs_ref.all.paf": f"{sample}.candidate.pred_vs_ref.all.paf",
        f"{tool}.bin_summary.tsv": f"{sample}.candidate.bin_summary.tsv",
        f"{tool}.bin_matches.tsv": f"{sample}.candidate.bin_matches.tsv",
        f"pred_{tool}.evidence.tsv": f"{sample}.candidate.evidence.tsv",
        f"{tool}.structural_evidence.validation.json": f"{sample}.candidate.structural_evidence.validation.json",
    }
    for name, output_name in mapping.items():
        path = source_dir / name
        if path.is_file():
            shutil.copy2(path, destination / output_name)
            copied.append(output_name)
    return copied


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scores", required=True)
    parser.add_argument("--sample-sheet", required=True)
    parser.add_argument("--data-dir", help="Cohort data directory; per-sample assembly_stats.tsv is joined "
                                           "onto score rows so the recommendation model sees the same "
                                           "features it was fitted with. Only consulted when "
                                           "--recommendation-model is in use.")
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--tool-status")
    parser.add_argument("--recommendation-validation", help="Optional leave-one-study-out validation TSV; gates public operational recommendations.")
    parser.add_argument("--recommendation-model", help="Optional fitted recommendation-model JSON (fit_recommendation_model.py). Used only when model_ready is true; otherwise behaves exactly as if omitted.")
    parser.add_argument("--leaderboard", help="benchmark.leaderboard.tsv, read for leader_confirmed_strict; default <out-prefix>.leaderboard.tsv when it exists")
    parser.add_argument("--min-samples", type=int, default=5)
    parser.add_argument("--min-coverage", type=float, default=0.80)
    parser.add_argument("--min-expected-score", type=float,
                        default=float(os.environ.get("RECOMMENDATION_MIN_EXPECTED_SCORE", 0.40)),
                        help="Decision D11: below this expected F1 no tool is recommended (default 0.40).")
    parser.add_argument("--analysis-track", choices=("short_read", "long_read", "hybrid"), default="short_read")
    parser.add_argument("--capabilities", default=str(Path(__file__).resolve().parent.parent / "config" / "tool_capabilities.tsv"),
                        help="config/tool_capabilities.tsv; evaluation_task says which task each tool belongs to.")
    parser.add_argument("--task", choices=("binning_reconstruction", "sequence_reassembly", "classification", "reconstruction", "all"), default="binning_reconstruction",
                        help="Which task's tools are recommended (default: binning_reconstruction, like the headline result). 'reconstruction' is the old name of "
                             "binning_reconstruction. 'all' restores the old behaviour of choosing one winner across tasks, which compares tools that are never ranked against each other.")
    parser.add_argument("--decision-profile", choices=tuple(DECISION_PROFILES), default=DEFAULT_DECISION_PROFILE,
                        help="Named decision_score weight set (recommendation_model.py). The default reproduces "
                             "today's original single formula exactly; a different profile only changes ranking, "
                             "never which isolates/tools are eligible in the first place.")
    parser.add_argument("--allow-experimental-ensemble", action="store_true", help="Record an experimental request; no consensus FASTA is fabricated.")
    args = parser.parse_args()
    if args.min_samples < 1 or not 0 < args.min_coverage <= 1:
        raise SystemExit("ERROR: --min-samples must be positive and --min-coverage must be in (0, 1].")
    metadata = sample_metadata(args.sample_sheet)
    raw_scores = read_tsv(args.scores)
    # A legacy or externally supplied score table may contain samples absent
    # from the active sheet. Retain their already-produced candidates rather
    # than silently dropping them; their strata remain explicitly unrecorded.
    for row in raw_scores:
        if row.get("sample") and row["sample"] not in metadata:
            metadata[row["sample"]] = {"sample_id": row["sample"]}
    # A method is not recommended from simulated reads when the cohort holds real isolates.
    simulated = simulated_to_exclude(metadata.values())
    raw_scores = [row for row in raw_scores if row.get("sample") not in simulated]
    metadata = {sample: values for sample, values in metadata.items() if sample not in simulated}
    rows = [annotate(row, metadata) for row in raw_scores]
    failed = [annotate(row, metadata) for row in failed_run_rows(raw_scores, args.tool_status)]
    # Coverage is measured over the isolates that could have been scored: reads-only rows are not part of the benchmark.
    reference_free = reference_free_samples(metadata.values(), {row.get("sample") for row in raw_scores})
    attach_assembly_stats(rows + failed, load_assembly_stats(args.data_dir))
    attach_read_quality_bands(rows + failed, args.data_dir)
    statuses = status_profiles(args.tool_status)
    task_label = "all"
    chosen_task = "binning_reconstruction" if args.task == "reconstruction" else args.task
    if chosen_task != "all":
        allowed = tools_of_task(args.capabilities, {row["tool"] for row in rows}, chosen_task)
        if allowed:
            rows = [row for row in rows if row["tool"] in allowed]
            failed = [row for row in failed if row["tool"] in allowed]
            task_label = chosen_task
        else:
            print(f"WARNING: no scored tool has the task {chosen_task} in the capability registry, so recommendations cover every tool "
                  "(the task is recorded as 'all').", file=__import__("sys").stderr)
    validation_rows = read_tsv(args.recommendation_validation) if args.recommendation_validation and Path(args.recommendation_validation).is_file() else []
    # validate_recommendations.py also writes a per-stratum LOSO diagnostic
    # row alongside each fold's "overall" row -- a stratum lacking enough
    # training samples in one fold is a normal, expected not_assessed
    # outcome for THAT stratum, never a reason to withhold every operational
    # recommendation across the whole cohort. Only "overall" rows (or a row
    # from a validation file written before the scope/group columns existed)
    # gate readiness here.
    # The validation is made per task: only the rows of the recommended task gate it (a file without the column predates that).
    overall_validation_rows = [row for row in validation_rows if row.get("scope", "overall") == "overall"
                               and (task_label == "all" or row.get("task", task_label) == task_label)]
    validation_ready = not args.recommendation_validation or bool(overall_validation_rows) and all(row.get("status") == "assessed" for row in overall_validation_rows)
    model = None
    if args.recommendation_model:
        model, model_ready, _ = load_model(args.recommendation_model)
        model = model if model_ready else None
    out_prefix = Path(args.out_prefix)
    recommendations_path = out_prefix.with_name(out_prefix.name + ".recommendations.tsv")
    leader_states = leader_confirmations(args.leaderboard or out_prefix.with_name(out_prefix.name + ".leaderboard.tsv"))
    recommendations, recommendation_rows = write_recommendations(
        rows + failed, statuses, len(metadata) - len(reference_free), recommendations_path, args.min_samples, args.min_coverage, validation_ready,
        model=model, decision_profile=args.decision_profile, min_expected_score=args.min_expected_score, task=task_label, leader_states=leader_states)
    stratified_path = out_prefix.with_name(out_prefix.name + ".stratified.tsv")
    with open(stratified_path, "w", newline="", encoding="utf-8") as handle:
        columns = ["scope", "group", "tool", "eligible", "applicability", "recommendation", "reason", "n_scored", "coverage",
                   "mean_f1", "mean_precision", "mean_recall", "mean_plasmid_recall", "mean_bin_f1", "failure_rate",
                   "median_runtime_seconds", "median_peak_rss_kb", "decision_score", "task"]
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t")
        writer.writeheader()
        for row in recommendation_rows:
            if row["scope"] != "overall":
                writer.writerow({key: row.get(key, "") for key in columns})
    by_sample = defaultdict(list)
    for row in rows:
        by_sample[row["sample"]].append(row)
    for sample in sorted(metadata):
        candidates = by_sample.get(sample, [])
        operational_tool = recommendations.get(("organism", metadata[sample].get("organism") or "not_recorded")) or recommendations.get(("overall", "all"))
        selected = max(candidates, key=candidate_quality) if candidates else None
        purpose = "truth_set_best_candidate" if selected else "operational_method_recommendation_only"
        selected_tool = selected["tool"] if selected else operational_tool
        agreement = cross_tool_agreement(args.results_dir, sample, selected_tool, candidates)
        reasons = confirmation_requirement(selected) if selected else ["no complete-reference truth score for this isolate"]
        if agreement.get("status") == "low": reasons.append("low agreement between completed tool reference footprints")
        report = {
            "schema_version": "1.0", "sample_id": sample, "analysis_track": args.analysis_track,
            "selection_type": purpose, "selected_tool": selected_tool,
            "operational_recommendation": operational_tool,
            "operational_recommendation_strict_confirmation": strict_confirmation_of(operational_tool, leader_states) if operational_tool else "",
            "operational_recommendation_validation": "assessed" if validation_ready else "candidate_only: independent-study validation unavailable",
            "ensemble": {"requested": args.allow_experimental_ensemble, "generated": False,
                         "reason": "PlasBench does not fabricate a consensus reconstruction without validated structural rules."},
            "truth_available": bool(selected), "candidate_metrics": selected or {},
            "selection_criteria": "multi-objective score: F1, plasmid/bin recovery, precision/recall, and penalties for unmapped sequence, split/merge, and contamination",
            "circularity_reconstruction": "not assessed; circular truth recovery is not evidence that the prediction is closed",
            "structural_evidence": structural_evidence(args.results_dir, sample, selected_tool),
            "cross_tool_agreement": agreement,
            "long_read_confirmation_reasons": reasons,
            "confidence_tier": "high" if selected and not reasons else "requires_confirmation",
            "rejected_candidates": [{"tool": row["tool"], "reason": "lower truth-set candidate quality"} for row in candidates if not selected or row["tool"] != selected["tool"]],
        }
        destination = candidate_dir(args.results_dir, sample)
        report["copied_files"] = copy_candidate(args.results_dir, sample, selected_tool, destination) if selected_tool else []
        destination.mkdir(parents=True, exist_ok=True)
        (destination / f"{sample}.selection_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {recommendations_path}, {stratified_path}, and selection reports for {len(metadata)} sample(s).")


if __name__ == "__main__":
    main()
