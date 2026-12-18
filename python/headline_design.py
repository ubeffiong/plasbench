#!/usr/bin/env python3
"""
headline_design.py -- the benchmark's pre-specified headline design.

Used by aggregate_results.py. docs/METHODS.md ("Endpoints", "Reference
standard", "Species balance") explains the rules; in short:

* Evaluation tasks. Three different scientific questions, each ranked on its
  own and never against another (config/tool_capabilities.tsv `evaluation_task`,
  which decides the task; binning_capable does not):
    classification          labels sequence as plasmid-derived or not  -> base-level F1
    binning_reconstruction  groups existing contigs into plasmids       -> length-weighted binning F1 (lw_bin_f1)
    sequence_reassembly     produces plasmid sequences (new records)    -> isolate-level CPRR (sample_cprr)
  A tool is never scored zero on a task it does not attempt. Before this split every
  binning-capable tool, reassemblers included, shared one reconstruction track, and a
  reassembler without bins was ranked as a classifier (ranking_metric(); config/prereg.tsv).
* Reference standard, two separate questions (truth_provenance.py): reference QUALITY
  (validated / partially validated / provisional = tier 1 / 2 / 3) and evaluation
  INDEPENDENCE (independent / partially independent / dependent / unknown). The primary
  analysis takes references that are BOTH within HEADLINE_MAX_REFERENCE_TIER (default 2)
  AND independent (HEADLINE_INDEPENDENCE, default "independent"), from at least
  HEADLINE_MIN_CLUSTERS independent clusters (default 5). Sensitivity 1 adds partially
  independent references; sensitivity 2 is every reference. Dependent and unknown
  references never enter the primary analysis. If the primary analysis is unavailable the
  numbers are shown as provisional (no silent fallback).
* Species balance. The ranking score is the mean of per-species means over
  species with >= MIN_SPECIES_CLUSTERS independent clusters, so one
  over-represented species cannot dominate. Smaller species are described
  only. With no qualifying species the pooled mean is used, and says so.
* Independence. A cluster joins isolates sharing a BioProject/study OR a
  clonal group (union-find). Bootstrap CIs resample clusters within each
  species; permutation tests flip whole clusters. With no species/cluster
  information all of this reduces exactly to plain per-sample statistics.

Standard library only.
"""

import statistics
from collections import defaultdict, namedtuple
from pathlib import Path

from plasbench_common import UnionFind, CPRR_SWEEP_THRESHOLDS, cprr_sweep_auc  # noqa: E402
from tool_capabilities import evaluation_task as registry_task  # noqa: E402
from truth_provenance import independence as derive_independence, reference_group, INDEPENDENCE  # noqa: E402
# Resampling primitives live in resampling.py (shared with aggregate_results.py,
# which used to be imported back from here, a circular dependency). Re-exported so
# existing `headline_design.exact_mean` / `hd.stratified_bootstrap` callers keep working.
from resampling import (  # noqa: E402,F401
    exact_mean, macro_mean, resampling_units, stratified_bootstrap, stratified_permutation, ratio_bootstrap,
)
from resampling import interval as resampling_interval, interval_method_used, dominant_share, INTERVAL_METHOD, MIN_SPECIES_CLUSTERS  # noqa: E402,F401

TASK_CLASSIFICATION = "classification"
TASK_BINNING = "binning_reconstruction"
TASK_REASSEMBLY = "sequence_reassembly"
TASKS = (TASK_BINNING, TASK_REASSEMBLY, TASK_CLASSIFICATION)   # the order the report lists them in
# The pre-registered primary endpoint of each task (config/prereg.tsv: primary_endpoint, primary_endpoint_reassembly). It depends on the task alone: a reassembler
# is judged on whether it produced the plasmid on every input track, a binner on whether it grouped the contigs.
def load_task_endpoints(path=None):
    """{task: (registry metric id, scores.tsv column, label)} from config/task_endpoints.tsv, the one list of the endpoints (checked against config/metrics.tsv by test_metric_registry)."""
    import csv as _csv
    path = path or Path(__file__).resolve().parent.parent / "config" / "task_endpoints.tsv"
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(_csv.DictReader((line for line in handle if line.strip() and not line.lstrip().startswith("#")), delimiter="\t"))
    found = {r["task"]: (r["metric_id"], r["score_column"], r["label"]) for r in rows}
    missing = [t for t in (TASK_BINNING, TASK_REASSEMBLY, TASK_CLASSIFICATION) if t not in found]
    if missing:
        raise ValueError(f"{path} has no endpoint for: {', '.join(missing)}")
    return found


TASK_ENDPOINTS = load_task_endpoints()
TASK_METRIC = {task: column for task, (_id, column, _label) in TASK_ENDPOINTS.items()}
TRACK_TASK_METRIC: dict = {}   # no track-specific exception any more (it used to send long-read and hybrid reconstruction to CPRR)
METRIC_LABEL = {column: label for _id, column, label in TASK_ENDPOINTS.values()}
# A reassembler's base-level F1 measures recovered plasmid sequence, not contig labels.
TASK_METRIC_LABEL = {(TASK_REASSEMBLY, "f1"): "base-level sequence-recovery F1"}


def metric_label(task, metric):
    """Human label of a ranking metric within its task."""
    return TASK_METRIC_LABEL.get((task, metric)) or METRIC_LABEL.get(metric, metric)


def ranking_metric(track, task):
    """The pre-registered ranking metric for one (analysis track, task)."""
    return TRACK_TASK_METRIC.get((track, task), TASK_METRIC.get(task, "f1"))


def read_rows(path):
    """Rows of a sheet or registry (comments skipped; [] when absent), with a user tool's registry rows merged in."""
    if not path or not Path(path).is_file():
        return []
    from plasbench_common import read_tsv_rows, with_user_tools
    return with_user_tools(path, read_tsv_rows(path))


from plasbench_common import species_name  # noqa: E402


def normalise_species(organism):
    """'Salmonella enterica subsp. enterica serovar X' -> 'Salmonella enterica'."""
    return species_name(organism)


# names the second-review branch used for the same concepts: the three tasks are tool_capabilities.EVALUATION_TASKS (binning_reconstruction, sequence_reassembly, classification)
TASK_RECONSTRUCTION = TASK_BINNING
EVALUATION_TASKS = tuple(TASKS)
evaluation_task = registry_task
PRIMARY_INDEPENDENCE = ("independent",)
SENSITIVITY_INDEPENDENCE = ("independent", "partially_independent")


def independence_setting(headline_independence=None, reference_independence=None):
    """The one reading of HEADLINE_INDEPENDENCE and the older HEADLINE_REFERENCE_INDEPENDENCE as the comma list Design accepts.

    'any' in the older two-valued setting accepts every independence class; otherwise the list (default: the primary class only) stands, and 'independent' there leaves it in force.
    The leaderboard, the post-hoc analyses (run_inputs) and the reference evidence audit all read the setting through this, so they cannot disagree about which references count.
    """
    if (reference_independence or "").strip() == "any":
        return ",".join(INDEPENDENCE)
    return (headline_independence or "").strip() or ",".join(PRIMARY_INDEPENDENCE)

PRIMARY_AVAILABLE = "available"
PRIMARY_UNAVAILABLE = "unavailable"
PRIMARY_FALLBACK = "fallback_allowed"
Selection = namedtuple("Selection", "rows basis status reason population")


class Design:
    """Everything the headline needs to know about samples and tools."""

    def __init__(self, sample_sheet=None, capabilities=None, provenance=None, clonal_groups=None,
                 max_tier=2, min_species_clusters=MIN_SPECIES_CLUSTERS, min_primary_clusters=1, independence=PRIMARY_INDEPENDENCE, reference_independence=None):
        self.max_tier = int(max_tier)
        if reference_independence is not None:   # the older two-valued form: 'any' accepts every class, 'independent' the primary class
            if reference_independence not in ("independent", "any"):
                raise ValueError(f"reference_independence must be 'independent' or 'any', got {reference_independence!r}")
            independence = INDEPENDENCE if reference_independence == "any" else PRIMARY_INDEPENDENCE
        # the evaluation-independence classes the PRIMARY analysis accepts (a string "independent,partially_independent" or a tuple); dependent and unknown are not accepted by default
        self.required_independence = self.parse_independence(independence)
        # independent clusters (BioProjects / clonal groups) the qualifying references must come from before the primary analysis counts as available; below it a headline would
        # carry no interval and no test. The pipeline passes HEADLINE_MIN_CLUSTERS (default 5, the interval minimum); the library default of 1 keeps old callers unchanged.
        self.min_primary_clusters = int(min_primary_clusters)
        self.min_species_clusters = int(min_species_clusters)
        sheet = read_rows(sample_sheet)
        self.species = {r["sample_id"]: normalise_species(r.get("organism")) for r in sheet if r.get("sample_id")}
        self.species = {k: v for k, v in self.species.items() if v}
        # Reads generated by a simulator (truth_source=simulated, which includes every stress-test isolate) are never evidence for the primary headline: the numbers say how a
        # tool does on synthetic reads, not on a real sequencing run, however good the reference is. They stay scored and badged; they are just never in the primary population.
        self.simulated = {r["sample_id"] for r in sheet if r.get("sample_id") and (r.get("truth_source") or "").strip() == "simulated"}
        self.task_of = {}
        self.method_class = {}
        for row in read_rows(capabilities):
            if row.get("tool"):
                self.method_class[row["tool"]] = (row.get("method_class") or "").strip()
                self.task_of[row["tool"]] = registry_task(row)
        self.provenance = {r["sample"]: r for r in read_rows(provenance) if r.get("sample")}
        clonal = {r["sample"]: r.get("clonal_group", "") for r in read_rows(clonal_groups) if r.get("sample")}
        self.clusters = self._join_clusters(sheet, clonal)

    @property
    def reference_independence(self):
        """The independence requirement as recorded in benchmark.headline_design.tsv: 'independent' (the default), 'any' (every class) or the list."""
        return "any" if set(self.required_independence) == set(INDEPENDENCE) else ",".join(self.required_independence)

    @staticmethod
    def parse_independence(value):
        items = [v.strip() for v in (value.split(",") if isinstance(value, str) else value) if v and v.strip()]
        bad = [v for v in items if v not in INDEPENDENCE]
        if bad or not items:
            raise ValueError(f"HEADLINE_INDEPENDENCE must list one or more of {INDEPENDENCE}, got {value!r}")
        return tuple(items)

    @staticmethod
    def _join_clusters(sheet, clonal):
        """Union-find over shared BioProject/study and shared clonal group."""
        clusters = UnionFind()
        find, union = clusters.find, clusters.union

        samples = [r["sample_id"] for r in sheet if r.get("sample_id")]
        for row in sheet:
            sample = row.get("sample_id")
            if not sample:
                continue
            find(f"s:{sample}")
            for column in ("bioproject", "source_study"):
                value = (row.get(column) or "").strip()
                if value:
                    union(f"s:{sample}", f"{column}:{value}")
                    break
            group = (clonal.get(sample) or "").strip()
            if group and not group.startswith("isolate:"):
                union(f"s:{sample}", f"clonal:{group}")
        return {sample: find(f"s:{sample}") for sample in samples}

    def is_baseline(self, tool):
        """Built-in trivial baselines (python/baseline_predictors.py)."""
        return self.method_class.get(tool) == "baseline" or tool.startswith("baseline_")

    # -- tasks -----------------------------------------------------------------
    def task(self, tool, rows):
        if tool in self.task_of:
            return self.task_of[tool]
        has_bins = any(r.get("lw_bin_f1") is not None for r in rows if r["tool"] == tool)
        return TASK_BINNING if has_bins else TASK_CLASSIFICATION   # a tool outside the registry: the old guess (bins mean binning); every registered tool states its task

    # -- reference standard ----------------------------------------------------
    def tier(self, sample):
        return (self.provenance.get(sample) or {}).get("reference_tier", "")

    def independence(self, sample):
        """The evaluation-independence class of a sample's reference. A provenance table written before the column existed is read through the same rule from its strategy and polishing
        columns; a sample with no record is 'unknown' (never assumed independent)."""
        record = self.provenance.get(sample)
        if not record:
            return "unknown"
        value = (record.get("evaluation_independence") or "").strip()
        if value in INDEPENDENCE:
            return value
        strategy, polish = (record.get("truth_assembly_strategy") or "").strip(), (record.get("truth_polish_reads") or "").strip()
        if not strategy and not polish and record.get("reference_tier") == "1":
            return "independent"   # tier 1 requires long-read-first truth with independent polishing (truth_provenance.tier), so a table that records only the tier is independent there
        if not strategy and record.get("reference_tier") in ("1", "2"):
            # a table that records the polishing reads but not the strategy: a tier 1-2 reference is long-read-first by construction (truth_provenance.tier), so the polishing decides
            if polish in ("none", "independent") or (not polish and (record.get("base_level_metrics_valid") or "").strip() == "yes"):
                return "independent"
            if polish == "same_as_benchmark":
                return "partially_independent"
            return "unknown"
        return derive_independence(strategy, polish)[0]

    def reference_group(self, sample):
        """tier1_independent | tier2_independent | tier2_partially_independent | tier2_unknown | tier3 | unrecorded: tier and independence together (the interpretation group)."""
        tier = self.tier(sample)
        return "unrecorded" if not tier else reference_group(tier, self.independence(sample))

    def composition(self, rows):
        """'tier1_independent 4; tier2_partially_independent 2' over the distinct samples of rows."""
        counts = defaultdict(int)
        for sample in {r["sample"] for r in rows}:
            counts[self.reference_group(sample)] += 1
        return "; ".join(f"{group} {n}" for group, n in sorted(counts.items()))

    def eligible(self, sample, allowed=None):
        """Does this reference qualify: quality tier within the maximum AND evaluation independence among `allowed` (default: the primary requirement)? Never for an isolate whose reads were simulated."""
        if sample in self.simulated:
            return False
        tier = self.tier(sample)
        return bool(tier) and int(tier) <= self.max_tier and self.independence(sample) in (allowed or self.required_independence)

    def requirement_label(self, allowed=None):
        allowed = allowed or self.required_independence
        return f"reference tiers 1-{self.max_tier}, {' or '.join(a.replace('_', ' ') for a in allowed)}"

    def populations(self, rows):
        """The three pre-specified populations as [(key, label, rows)]: the primary analysis (independent references), sensitivity 1 (plus partially independent), sensitivity 2
        (every reference, including dependent and unknown; exploratory only)."""
        return [("primary", "primary: " + self.requirement_label(self.required_independence), [r for r in rows if self.eligible(r["sample"])]),
                ("sensitivity_1", "sensitivity 1: " + self.requirement_label(SENSITIVITY_INDEPENDENCE),
                 [r for r in rows if self.eligible(r["sample"], SENSITIVITY_INDEPENDENCE)]),
                ("sensitivity_2", "sensitivity 2: all references (including dependent and unknown independence)", list(rows))]

    def headline_selection(self, rows, allow_fallback=False):
        """The headline population and whether the PRIMARY analysis is available: a Selection(rows, basis, status, reason, population).

        The primary analysis needs references the pre-specified criteria accept: quality tiers 1 to `max_tier` AND an accepted evaluation independence (by default `independent`
        only), from at least `min_primary_clusters` independent clusters. When none exists the primary analysis is UNAVAILABLE:
        the same numbers are still computed on all samples, but they are labelled provisional everywhere (`primary_status`, `population`, the report banner) and are never
        the headline. This replaces a silent fallback to all samples. `allow_fallback` (ALLOW_PRIMARY_FALLBACK=1) keeps the numbers as the headline, with status
        'fallback_allowed' and the warning kept in every label."""
        if not self.provenance:
            reason = "no truth-provenance table, so no sample can be shown to meet the reference requirement"
        else:
            kept = [r for r in rows if self.eligible(r["sample"])]
            clusters = len({self.cluster(r["sample"]) for r in kept})
            need = self.requirement_label()
            if kept and clusters >= self.min_primary_clusters:
                return Selection(kept, need, PRIMARY_AVAILABLE, "", f"primary: {need}")
            reason = (f"no sample has a reference meeting the primary requirement ({need})" if not kept else
                      f"only {clusters} independent cluster(s) have a reference meeting the primary requirement ({need}); at least {self.min_primary_clusters} are needed for the headline to carry an interval")
        # Simulated isolates never stand beside real ones, not even in a provisional or fallback headline; a wholly simulated cohort is shown as it is.
        real = [r for r in rows if r["sample"] not in self.simulated]
        rows = real or rows
        if allow_fallback:
            return Selection(rows, f"all samples (FALLBACK ALLOWED: {reason})", PRIMARY_FALLBACK, reason,
                             f"fallback allowed: all samples ({reason})")
        return Selection(rows, f"provisional: all samples (primary analysis unavailable: {reason})", PRIMARY_UNAVAILABLE, reason,
                         f"provisional: all samples ({reason})")

    def headline_rows(self, rows):
        """(rows in the headline reference standard, basis label); see headline_selection for the primary-analysis state."""
        selection = self.headline_selection(rows)
        return selection.rows, selection.basis

    def identity_valid(self, sample):
        record = self.provenance.get(sample)
        # No provenance record means the polish is unknown, and unknown is never assumed independent: identity criteria are not applied (audit AU-029)
        return record is not None and record.get("base_level_metrics_valid") == "yes"

    def ambiguous_plasmids(self, sample):
        record = self.provenance.get(sample) or {}
        try:
            return int(record.get("ambiguous_plasmids") or 0)
        except ValueError:
            return 0

    # -- species / clusters ------------------------------------------------------
    def cluster(self, sample):
        return self.clusters.get(sample, f"sample:{sample}")

    def qualifying_species(self, samples):
        """Species with >= min_species_clusters independent clusters among samples."""
        clusters = defaultdict(set)
        for sample in samples:
            species = self.species.get(sample)
            if species:
                clusters[species].add(self.cluster(sample))
        return sorted(s for s, c in clusters.items() if len(c) >= self.min_species_clusters)

    def strata_for(self, samples):
        """sample -> species for qualifying species only, or None (pooled)."""
        qualifying = set(self.qualifying_species(samples))
        if not qualifying:
            return None
        return {s: self.species[s] for s in samples if self.species.get(s) in qualifying}


# -- statistics -------------------------------------------------------------------


PARALLEL_MIN_PAIRED_SAMPLES = 2000


def pair_statistics(diffs, groups, strata):
    """(ci_low, ci_high, permutation_p) for one tool pair.

    Module-level and argument-pure so compute_comparisons can fan pairs out to
    worker processes; every resampling call seeds its own RNG, so the result
    does not depend on which process runs it or in what order.
    """
    low, high = resampling_interval(diffs, groups, strata, bounds=(-1.0, 1.0))   # a difference of two [0, 1] scores; INTERVAL_METHOD (PLASBENCH_CI_METHOD), or the percentile bootstrap when one study dominates
    return low, high, stratified_permutation(diffs, groups, strata), interval_method_used(diffs, groups, strata)


def map_pair_statistics(jobs, workers=None):
    """pair_statistics over jobs [(diffs, groups, strata)], order preserved.

    Runs serially unless there is enough work to repay process start-up:
    at least 4 jobs and 2000 paired samples in total. PLASBENCH_STATS_WORKERS
    overrides the worker count (1 forces serial).
    """
    import os
    if workers is None:
        workers = int(os.environ.get("PLASBENCH_STATS_WORKERS", "0") or 0) or (os.cpu_count() or 1)
    work = sum(len(job[0]) for job in jobs)
    if workers <= 1 or len(jobs) < 4 or work < PARALLEL_MIN_PAIRED_SAMPLES:
        return [pair_statistics(*job) for job in jobs]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as pool:
        return list(pool.map(pair_statistics, *zip(*jobs), chunksize=1))


def shared_values(rows, key, failed_samples=None, known_tools=None, eligible_samples=None):
    """tool -> {sample: value} with failure-as-zero, the shared sample set, zero counts.

    known_tools: tools to count even though they have no score rows. A tool that
    failed on every sample has none, and would otherwise be dropped here, which
    would let total failure rank above partial failure. The caller must pass only
    failures belonging to this group's tools.
    eligible_samples: plasmid-bearing samples to treat as eligible for a
    failure-as-zero entry in addition to those this group's rows define; needed
    when no row in the group defines the metric at all.
    """
    by_tool = defaultdict(dict)
    eligible = set(eligible_samples or ())
    for r in rows:
        if r.get(key) is not None:
            by_tool[r["tool"]][r["sample"]] = r[key]
            eligible.add(r["sample"])
    tools = {r["tool"] for r in rows} | set(known_tools or ())
    zeros = defaultdict(int)
    for tool, samples in (failed_samples or {}).items():
        if tool not in tools:
            continue
        for sample in samples:
            if sample in eligible and sample not in by_tool[tool]:
                by_tool[tool][sample] = 0.0
                zeros[tool] += 1
    ranked = [t for t, v in by_tool.items() if v]
    shared = set.intersection(*(set(by_tool[t]) for t in ranked)) if ranked else set()
    return by_tool, shared, zeros


# The shared-sample rule is a cliff: with one absent tool the shared set can fall to a handful of samples, or to nothing, and the ranking then silently rests on that
# or (empty) on each tool's own samples. These limits decide when that is flagged; both can be set (SHARED_MIN_FRACTION, SHARED_MIN_SAMPLES).
SHARED_MIN_FRACTION = 0.5
SHARED_MIN_SAMPLES = 5


def shared_set_assessment(by_tool, shared, min_fraction=None, min_samples=None):
    """{'n_shared', 'n_largest', 'warning', 'shrunk_by'} for the ranking set of one (track, task).

    A warning is raised (never a refusal, the numbers stay available) when two or more tools are ranked and the set every ranked tool shares is
      * empty (each tool is then ranked on its own samples: the ranks are not comparable), or
      * smaller than min_fraction of the largest tool's own sample count, or
      * smaller than min_samples while some tool has more samples than that.
    shrunk_by lists the tools whose removal would enlarge the shared set (all ranked tools when the set is empty and no single tool is to blame).
    """
    min_fraction = SHARED_MIN_FRACTION if min_fraction is None else min_fraction
    min_samples = SHARED_MIN_SAMPLES if min_samples is None else min_samples
    ranked = {tool: set(values) for tool, values in by_tool.items() if values}
    n_largest = max((len(v) for v in ranked.values()), default=0)
    result = {"n_shared": len(shared), "n_largest": n_largest, "warning": "", "shrunk_by": ""}
    if len(ranked) < 2:
        return result
    small = len(shared) < min_fraction * n_largest or (len(shared) < min_samples and len(shared) < n_largest)
    if shared and not small:
        return result
    shrinkers = []
    for tool in sorted(ranked):
        others = [v for t, v in ranked.items() if t != tool]
        if len(set.intersection(*others)) > len(shared):
            shrinkers.append(f"{tool} ({len(ranked[tool])} sample(s))")
    if not shrinkers:
        shrinkers = [f"{tool} ({len(ranked[tool])} sample(s))" for tool in sorted(ranked)]
    if not shared:
        result["warning"] = (f"no sample is shared by all {len(ranked)} ranked tools, so each tool is ranked on its own samples and the ranks are NOT comparable")
    else:
        result["warning"] = (f"only {len(shared)} sample(s) are shared by all {len(ranked)} ranked tools (the largest tool has {n_largest}), so the ranks rest on {len(shared)} sample(s); "
                             f"this is below {min_fraction:.0%} of the largest tool's samples or below {min_samples}")
    result["shrunk_by"] = "; ".join(shrinkers)
    return result


def ranking_fields(tool, by_tool, shared, design, metric):
    """ranking_score, its CI and basis for one tool."""
    values_by_sample = by_tool.get(tool, {})
    samples = sorted(shared) if shared else sorted(values_by_sample)
    samples = [s for s in samples if s in values_by_sample]
    empty = {"ranking_metric": metric, "ranking_score": None, "ranking_ci_low": None, "ranking_ci_high": None,
             "ranking_species_basis": "", "n_headline_species": 0, "n_ranking_clusters": 0}
    if not samples:
        return empty
    strata_map = design.strata_for(samples) if design else None
    if strata_map is not None:
        samples = [s for s in samples if s in strata_map]
        strata = [strata_map[s] for s in samples]
        basis = f"species macro-average ({len(set(strata))} species)"
    else:
        strata = None
        basis = "pooled (no species with enough independent clusters)" if design and design.species else "pooled"
    values = [values_by_sample[s] for s in samples]
    groups = [design.cluster(s) if design else f"sample:{s}" for s in samples]
    low, high = resampling_interval(values, groups, strata, bounds=(0.0, 1.0))   # the ranking metrics are proportions
    return {"ranking_metric": metric, "ranking_score": macro_mean(values, strata),
            "ranking_ci_low": low, "ranking_ci_high": high, "ranking_species_basis": basis,
            "ci_method": interval_method_used(values, groups, strata), "max_cluster_share": dominant_share(values, groups),
            "n_headline_species": len(set(strata)) if strata else 0, "n_ranking_clusters": len(set(groups))}


def cprr_counts(row, design):
    """(correct, total) for one score row under the identity rule; None when not bin-scored.

    Where identity is not valid for the sample (truth polished with the benchmark's
    own reads) the identity criterion is dropped, as for the pooled CPRR.
    """
    if row.get("cprr_plasmids") in (None, 0):
        return None
    valid = design.identity_valid(row["sample"]) if design else True
    correct = row.get("cprr_correct") if valid else row.get("cprr_correct_without_identity")
    return None if correct is None else (correct, row["cprr_plasmids"])


def cprr_sweep_counts(row, design):
    """Per-threshold correct counts for one row under the identity rule, or None."""
    if row.get("cprr_plasmids") in (None, 0):
        return None
    valid = design.identity_valid(row["sample"]) if design else True
    return row.get("cprr_sweep_correct") if valid else row.get("cprr_sweep_correct_without_identity")


def attach_sample_cprr(rows, design):
    """Set row['sample_cprr'] = correct / truth plasmids for that isolate (None if undefined).

    This is the isolate-weighted CPRR unit: every isolate counts once, however many
    plasmids it carries. It is also the ranking metric on the long-read and hybrid
    reconstruction tracks, so it reuses the per-isolate bootstrap and paired tests.
    """
    for row in rows:
        counts = cprr_counts(row, design)
        row["sample_cprr"] = counts[0] / counts[1] if counts else None
    return rows


def cprr_fields(tool, rows, design):
    """Pooled and isolate-weighted CPRR, cluster bootstrap CI, and threshold-sweep AUC."""
    pairs, samples, sweeps = [], [], []
    for r in rows:
        if r["tool"] != tool:
            continue
        counts = cprr_counts(r, design)
        if counts is None:
            continue
        pairs.append(counts)
        samples.append(r["sample"])
        sweeps.append((cprr_sweep_counts(r, design), counts[1]))
    total = sum(t for _, t in pairs)
    if not total:
        return {"cprr": None, "cprr_ci_low": None, "cprr_ci_high": None, "cprr_plasmids": 0, "cprr_correct": 0,
                "cprr_isolate_mean": None, "cprr_isolates": 0, "cprr_auc": None}
    groups = [design.cluster(s) if design else f"sample:{s}" for s in samples]
    low, high = ratio_bootstrap(pairs, groups)
    correct = sum(c for c, _ in pairs)
    return {"cprr": correct / total, "cprr_ci_low": low, "cprr_ci_high": high,
            "cprr_plasmids": total, "cprr_correct": correct,
            "cprr_isolate_mean": statistics.mean(c / t for c, t in pairs), "cprr_isolates": len(pairs),
            "cprr_auc": cprr_sweep_auc(pooled_sweep(sweeps)["pooled"])}


def pooled_sweep(sweeps):
    """[(per-threshold counts or None, truth plasmids)] -> pooled and isolate-mean rates per threshold.

    Rows without sweep counts (older score tables) are left out of both curves; a
    curve with no rows at all is a list of None, so its AUC is None, never 0.
    """
    usable = [(counts, total) for counts, total in sweeps if counts is not None and total]
    n = len(CPRR_SWEEP_THRESHOLDS)
    if not usable:
        return {"pooled": [None] * n, "isolate_mean": [None] * n, "n_isolates": 0, "n_plasmids": 0}
    plasmids = sum(t for _, t in usable)
    return {"pooled": [sum(c[i] for c, _ in usable) / plasmids for i in range(n)],
            "isolate_mean": [statistics.mean(c[i] / t for c, t in usable) for i in range(n)],
            "n_isolates": len(usable), "n_plasmids": plasmids}


def cprr_sweep_table(track, task, rows, design):
    """Per tool x sweep threshold: pooled and isolate-weighted CPRR (benchmark.cprr_threshold_sweep.tsv)."""
    by_tool = defaultdict(list)
    for r in rows:
        counts = cprr_counts(r, design)
        if counts is not None:
            by_tool[r["tool"]].append((cprr_sweep_counts(r, design), counts[1]))
    out = []
    for tool, sweeps in sorted(by_tool.items()):
        curve = pooled_sweep(sweeps)
        if not curve["n_isolates"]:
            continue
        for i, threshold in enumerate(CPRR_SWEEP_THRESHOLDS):
            out.append({"analysis_track": track, "task": task, "tool": tool, "threshold": f"{threshold:.2f}",
                        "cprr": curve["pooled"][i], "cprr_isolate_mean": curve["isolate_mean"][i],
                        "n_isolates": curve["n_isolates"], "n_plasmids": curve["n_plasmids"]})
    return out


def species_table(track, task, rows, metric, design, failed_samples, known_tools=None, eligible_samples=None):
    """Per tool x species: n, clusters, mean ranking metric, headline membership.

    known_tools and eligible_samples are passed to shared_values: without them a tool
    that failed on every sample (no score rows) is missing from this table although the
    ranking scores it 0 on every plasmid-bearing sample. The caller passes only the
    tools of this (track, task), so failures of other groups' tools are not counted.
    """
    by_tool, shared, _ = shared_values(rows, metric, failed_samples, known_tools, eligible_samples)
    samples = sorted(shared) if shared else sorted({s for v in by_tool.values() for s in v})
    qualifying = set(design.qualifying_species(samples)) if design else set()
    out = []
    for tool in sorted(by_tool):
        by_species = defaultdict(list)
        for sample in samples:
            if sample in by_tool[tool]:
                by_species[design.species.get(sample, "unrecorded") if design else "unrecorded"].append(sample)
        for species, members in sorted(by_species.items()):
            out.append({"analysis_track": track, "task": task, "tool": tool, "species": species,
                        "n_samples": len(members),
                        "n_clusters": len({design.cluster(s) for s in members}) if design else len(members),
                        "mean_metric": statistics.mean(by_tool[tool][s] for s in members),
                        "metric": metric, "in_headline": "yes" if species in qualifying else "no"})
    return out


def tier_table(track, task, rows, metric, design):
    """Per tool x reference tier: n, mean ranking metric and pooled CPRR (sensitivity)."""
    by, cprr = defaultdict(list), defaultdict(list)
    for r in rows:
        key = (r["tool"], design.tier(r["sample"]) or "unrecorded")
        if r.get(metric) is not None:
            by[key].append(r[metric])
        counts = cprr_counts(r, design)
        if counts is not None:
            cprr[key].append(counts)

    def pooled(pairs):
        total = sum(t for _, t in pairs)
        return sum(c for c, _ in pairs) / total if total else None
    return [{"analysis_track": track, "task": task, "tool": tool, "reference_tier": tier, "n_samples": len(v),
             "mean_metric": statistics.mean(v), "metric": metric,
             "cprr": pooled(cprr.get((tool, tier), [])),
             "cprr_plasmids": sum(t for _, t in cprr.get((tool, tier), []))}
            for (tool, tier), v in sorted(by.items())]


def independence_table(track, task, rows, metric, design):
    """Reference-independence sensitivity, per tool x evaluation-independence class (independent, partially_independent, dependent, unknown).

    For each class: samples, independent clusters, mean ranking metric, the tool's rank within the class, and the difference in mean and in rank from the independent class.
    It answers how much a tool's apparent performance depends on how its references were built. Descriptive: means are over each tool's own scored samples in the class,
    it never changes the leaderboard, and a class with few clusters says little."""
    values = defaultdict(lambda: defaultdict(dict))   # class -> tool -> sample -> value
    for r in rows:
        if r.get(metric) is not None:
            values[design.independence(r["sample"])][r["tool"]][r["sample"]] = r[metric]
    means, ranks = {}, {}
    for cls, by_tool in values.items():
        means[cls] = {tool: statistics.mean(v.values()) for tool, v in by_tool.items()}
        order = sorted(means[cls], key=lambda tool: (-means[cls][tool], tool))
        ranks[cls] = {tool: i + 1 for i, tool in enumerate(order)}
    out = []
    for cls in INDEPENDENCE:
        for tool in sorted(values.get(cls, {})):
            samples = values[cls][tool]
            ref_mean, ref_rank = means.get("independent", {}).get(tool), ranks.get("independent", {}).get(tool)
            out.append({"analysis_track": track, "task": task, "tool": tool, "evaluation_independence": cls, "n_samples": len(samples),
                        "n_clusters": len({design.cluster(s) for s in samples}), "metric": metric, "mean_metric": means[cls][tool], "rank_in_group": ranks[cls][tool],
                        "difference_vs_independent": None if ref_mean is None or cls == "independent" else means[cls][tool] - ref_mean,
                        "rank_change_vs_independent": None if ref_rank is None or cls == "independent" else ranks[cls][tool] - ref_rank})
    return out
