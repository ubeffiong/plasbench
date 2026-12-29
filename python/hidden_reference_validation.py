#!/usr/bin/env python3
"""
hidden_reference_validation.py -- does any reference-free evidence track accuracy? (the gate before it may sit beside a tool)

The reference-free evidence table (reference_free_evidence.py) describes predictions for isolates that have no reference. It says nothing about
correctness until it is shown to track it. This is that test, offline, on isolates that DO have a reference and were scored:

  1. The evidence is computed for each scored isolate from the assembly, bins, graph and predicted sequences only. No truth file is read, and the
     scores are joined afterwards (the reference is hidden until the evidence exists).
  2. For each isolate and each metric, the Spearman rank correlation across the tools between the metric and the outcome (default `bin_f1`). It is
     WITHIN the isolate, so how hard an isolate is cannot create a correlation: a pooled correlation mostly measures isolate difficulty.
  3. Isolates are resampled by independence cluster (bioproject, else source_study, else the isolate itself), the unit the benchmark's own intervals use.
  4. The clusters are split once, by a fixed rule written down before any result is looked at (sha256 of the cluster label; odd = held out).
     A metric is `validated` only when the discovery interval excludes zero, the held-out interval excludes zero, the signs agree, and the held-out
     isolates cover at least --min-species organisms. Any other outcome keeps it a description (`not_validated`, `not_replicated`,
     `too_few_clusters`, `too_few_species`, `no_data`).
  5. The evidence-fusion audit's claims (pefr_audit.py: sequence_supported, plasmid_derived, ...) join as metrics of category `pefr`, the state as an ordered score
     (contradicted < neutral < shared_only < prior_only < supported), so they meet this same test and no other. A claim that is not measured for a tool is left out.
  6. Reported three ways: every tool; only tools that do not use that evidence (config/tool_evidence_use.tsv says `no`); and per organism.

The status of a row is the answer. With the cohorts so far the expected answer is `too_few_clusters`; it is reported, not hidden. Nothing here is read by
a scorer, a ranking or a recommendation, and a metric is shown beside a tool only when its row is `validated` for `all_tools` AND `independent_tools_only`.

  hidden_reference_validation.py --scores scores.tsv --sample-sheet samples.tsv --results-dir results --data-dir data --out-prefix results/benchmark
"""
import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare_published  # noqa: E402
import pefr_audit  # noqa: E402
import pefr_posterior  # noqa: E402
import reference_free_evidence as rfe  # noqa: E402
import resampling  # noqa: E402
from aggregate_results import sample_clusters  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import number, read_tsv_rows  # noqa: E402

FIELDS = ["variant", "category", "metric", "analysis_track", "outcome", "isolates", "clusters", "organisms", "mean_rho",
          "discovery_clusters", "discovery_low", "discovery_high", "heldout_clusters", "heldout_organisms", "heldout_mean_rho", "heldout_low", "heldout_high", "status"]
MIN_TOOLS = 3                  # a rank correlation across fewer tools than this says nothing
DEFAULT_OUTCOME = "bin_f1"
DEFAULT_MIN_SPECIES = 3
DEFAULT_MIN_CLUSTERS = 10      # per half. The benchmark's own minimum for an interval is 5; a replication on 5 or 6 clusters is too thin to gate on
NOT_A_PROPERTY = {("agreement", "eligible_tools")}     # a count of tools compared, not a property of a tool's output
STATUSES = ("validated", "not_validated", "not_replicated", "too_few_clusters", "too_few_species", "no_data")


def held_out(cluster):
    """The registered split: a cluster is held out when the first byte of sha256(label) is odd. Fixed before any result was looked at."""
    return hashlib.sha256(cluster.encode("utf-8")).digest()[0] % 2 == 1


def spearman(x, y):
    """Spearman rank correlation across tools (the one in compare_published), or None when it is undefined: fewer than MIN_TOOLS pairs or a constant side."""
    return compare_published.spearman(x, y) if len(x) >= MIN_TOOLS and len(x) == len(y) else None


def read_outcomes(scores, outcome):
    """{(sample, tool): (track, value)} from scores.tsv. A blank outcome is not a score, so it is left out."""
    out = {}
    for row in read_tsv_rows(scores, comments=False, missing=list):
        value = number(row.get(outcome))
        if value is not None and row.get("sample") and row.get("tool"):
            out[(row["sample"], row["tool"])] = (row.get("analysis_track") or "short_read", value)
    return out


def evidence_values(rows):
    """{(category, metric): {tool: (value, uses_same_evidence)}} for one isolate. Isolate-level and blank rows carry no per-tool value."""
    out = defaultdict(dict)
    for r in rows:
        value = number(r.get("value"))
        key = (r.get("category"), r.get("metric"))
        if r.get("tool") and value is not None and key not in NOT_A_PROPERTY:
            out[key][r["tool"]] = (value, r.get("tool_uses_same_evidence") or "unknown")
    return out


def compute_evidence(scored, outcomes, meta, results_dir, data_dir, annotate):
    """Evidence for every scored isolate, from files that never include the truth. Returns {sample: evidence_values}."""
    tools = defaultdict(set)
    for (sample, tool) in outcomes:
        tools[sample].add(tool)
    evidence = {}
    for sample in sorted(scored):
        track = next((outcomes[(sample, t)][0] for t in sorted(tools[sample])), "short_read")
        rows = rfe.one_isolate(sample, track, sorted(tools[sample]), meta.get(sample, {}), results_dir, data_dir, annotate, rfe.checks_enabled())
        evidence[sample] = evidence_values(rows)
        # The evidence-fusion audit's claims join as metrics of their own (category pefr; the state as an ordered score), so they meet the same registered test.
        for claim, by_tool in pefr_audit.validation_values(rows).items():
            evidence[sample][("pefr", claim)] = by_tool
        by_p = {t: (p, "unknown") for t, p in pefr_posterior.p_plasmid_values(rows).items()}      # p(plasmid_single): a value to rank within an isolate, nothing more
        if by_p:
            evidence[sample][("pefr", "p_plasmid_single")] = by_p
    return evidence


def isolate_rhos(evidence, outcomes, variant_filter):
    """[(sample, track, key, rho)] for every isolate and metric where the correlation is defined."""
    found = []
    for sample, metrics in evidence.items():
        for key, by_tool in metrics.items():
            pairs = [(v, outcomes[(sample, t)][1], outcomes[(sample, t)][0]) for t, (v, same) in sorted(by_tool.items())
                     if (sample, t) in outcomes and variant_filter(same)]
            rho = spearman([p[0] for p in pairs], [p[1] for p in pairs])
            if rho is not None:
                found.append((sample, pairs[0][2], key, rho))
    return found


def summarise(variant, outcome, key, track, items, clusters, organism_of, min_species, min_clusters):
    """One output row from [(sample, rho)] of one (variant, metric, track)."""
    row = {"variant": variant, "category": key[0], "metric": key[1], "analysis_track": track, "outcome": outcome, "isolates": len(items)}
    if not items:
        row["status"] = "no_data"
        return row
    label = {s: clusters.get(s, f"sample:{s}") for s, _ in items}
    organisms = {organism_of.get(s, "") for s, _ in items} - {""}
    row.update({"clusters": len(set(label.values())), "organisms": len(organisms), "mean_rho": f"{sum(r for _, r in items) / len(items):.4f}"})
    halves = {False: [(s, r) for s, r in items if not held_out(label[s])], True: [(s, r) for s, r in items if held_out(label[s])]}
    interval = {}
    for side, part in halves.items():
        interval[side] = resampling.bootstrap_ci([r for _, r in part], groups=[label[s] for s, _ in part]) if part else (None, None)
    disc, held = halves[False], halves[True]
    row.update({"discovery_clusters": len({label[s] for s, _ in disc}), "heldout_clusters": len({label[s] for s, _ in held}),
                "heldout_organisms": len({organism_of.get(s, "") for s, _ in held} - {""})})
    if held:
        row["heldout_mean_rho"] = f"{sum(r for _, r in held) / len(held):.4f}"
    for side, prefix in ((False, "discovery"), (True, "heldout")):
        low, high = interval[side]
        if low is not None:
            row[f"{prefix}_low"], row[f"{prefix}_high"] = f"{low:.4f}", f"{high:.4f}"
    (dl, dh), (hl, hh) = interval[False], interval[True]
    if dl is None or hl is None or row["discovery_clusters"] < min_clusters or row["heldout_clusters"] < min_clusters:
        row["status"] = "too_few_clusters"
    elif row["heldout_organisms"] < min_species:
        row["status"] = "too_few_species"
    elif dl > 0 or dh < 0:
        same_sign = (dl > 0 and hl > 0) or (dh < 0 and hh < 0)
        row["status"] = "validated" if same_sign else "not_replicated"
    else:
        row["status"] = "not_validated"
    return row


def validate(evidence, outcomes, clusters, organism_of, outcome, min_species, min_clusters=DEFAULT_MIN_CLUSTERS):
    """The table: every metric, for all tools, for tools that do not use that evidence, and per organism."""
    rows = []
    variants = [("all_tools", lambda same: True), ("independent_tools_only", lambda same: same == "no")]
    for variant, keep in variants:
        found = isolate_rhos(evidence, outcomes, keep)
        groups = defaultdict(list)
        for sample, track, key, rho in found:
            groups[(track, key)].append((sample, rho))
        for (track, key), items in sorted(groups.items()):
            rows.append(summarise(variant, outcome, key, track, items, clusters, organism_of, min_species, min_clusters))
    found = isolate_rhos(evidence, outcomes, lambda same: True)
    groups = defaultdict(list)
    for sample, track, key, rho in found:
        if organism_of.get(sample):
            groups[(organism_of[sample], track, key)].append((sample, rho))
    for (organism, track, key), items in sorted(groups.items()):
        rows.append(summarise(f"organism:{organism}", outcome, key, track, items, clusters, {s: organism for s, _ in items}, 1, min_clusters))
    return rows


def validated_metrics(rows):
    """Metrics that may appear beside a tool: validated for every tool AND for the tools that do not use that evidence."""
    status = {(r["variant"], r["category"], r["metric"], r["analysis_track"]): r["status"] for r in rows}
    return sorted({(c, m, t) for (v, c, m, t), s in status.items()
                   if v == "all_tools" and s == "validated" and status.get(("independent_tools_only", c, m, t)) == "validated"})


def cohort_status(isolates, clusters, rows, min_clusters):
    """The answer for the cohort as a whole, so an empty table is never mistaken for a pass: `no_scores`, `too_few_clusters` (each half needs min_clusters), `no_evidence` or `evaluated`."""
    if not isolates:
        return "no_scores"
    if clusters < 2 * min_clusters:
        return "too_few_clusters"
    return "evaluated" if rows else "no_evidence"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("scores", "sample-sheet", "results-dir", "data-dir", "out-prefix"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--outcome", default=DEFAULT_OUTCOME, help="the scores.tsv column the evidence is compared with")
    parser.add_argument("--min-species", type=int, default=DEFAULT_MIN_SPECIES, help="organisms the held-out isolates must cover")
    parser.add_argument("--min-clusters", type=int, default=DEFAULT_MIN_CLUSTERS, help="independence clusters each half (discovery, held-out) must have")
    parser.add_argument("--annotate", action="store_true", help="also run the annotation callers for the content category (slow)")
    args = parser.parse_args(argv)
    sheet = read_tsv_rows(args.sample_sheet, missing=list)
    meta = {r.get("sample_id"): r for r in sheet}
    outcomes = read_outcomes(args.scores, args.outcome)
    scored = {s for s, _ in outcomes}
    clusters, cluster_column = sample_clusters(args.sample_sheet)
    organism_of = {s: (meta.get(s, {}).get("organism") or "").strip() for s in scored}
    evidence = compute_evidence(scored, outcomes, meta, args.results_dir, args.data_dir, args.annotate)
    rows = validate(evidence, outcomes, clusters, organism_of, args.outcome, args.min_species, args.min_clusters)
    write_tsv(args.out_prefix + ".hidden_reference_validation.tsv", FIELDS, rows)
    ok = validated_metrics(rows)
    all_clusters = len({clusters.get(s, f"sample:{s}") for s in scored})
    cohort = cohort_status(len(scored), all_clusters, len(rows), args.min_clusters)
    record = {"generated_at": datetime.now(timezone.utc).isoformat(), "outcome": args.outcome, "scored_isolates": len(scored), "independence_clusters": all_clusters, "cohort_status": cohort,
              "cluster_column": cluster_column or "none (every isolate is its own cluster)",
              "registered_before_looking": {"statistic": "within-isolate Spearman correlation across tools between the metric and the outcome",
                                           "resampling_unit": "independence cluster", "split": "sha256(cluster label) first byte odd = held out",
                                           "min_tools_per_isolate": MIN_TOOLS, "min_clusters_per_half": args.min_clusters, "min_heldout_organisms": args.min_species,
                                           "validated_when": "discovery and held-out intervals both exclude zero with the same sign, each half has enough clusters, and the held-out isolates cover enough organisms"},
              "truth_files_read": False, "metrics_validated": [list(m) for m in ok], "status_counts": {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES},
              "meaning": "Whether reference-free evidence tracks the outcome across tools within an isolate. A metric that is not `validated` stays a description."}
    Path(args.out_prefix + ".hidden_reference_validation.provenance.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"[hidden_reference_validation] {len(scored)} scored isolate(s) in {all_clusters} cluster(s); {len(rows)} row(s); validated: {len(ok)}; cohort: {cohort} "
          f"({', '.join(f'{k}={v}' for k, v in record['status_counts'].items() if v) or 'none'}) -> {args.out_prefix}.hidden_reference_validation.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
