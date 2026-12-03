#!/usr/bin/env python3
"""Validate, score, and report graph-aware metagenomic plasmid predictions.

This track is deliberately separate from the isolate FASTA scorer: a metagenome holds several organisms, strains and often viruses, and treating it as a
large isolate would turn distinct mistakes into misleading false positives. Tools exchange explicit contig/bin membership or classification tables, which
are scored only when a community truth table is declared.

Layout: meta_common.py (schemas, standards), meta_score.py (metrics), meta_stats.py (across communities), meta_report.py (dashboard),
meta_truth.py (building truth and simulating communities), meta_formats.py (sheet creation, Bioboxes, comparing result folders), meta_adapters.py (native tool output to bins tables).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_insight  # noqa: E402
import meta_stats  # noqa: E402
from meta_common import (ROOT, atomic_text, fasta_lengths, file_identity, read_tsv, resolve, stale_standards, standards, thresholds, to_json,  # noqa: E402,F401
                         validate_classification, validate_manifest, validate_prediction, validate_truth, write_tsv)
from meta_report import build_report  # noqa: E402,F401
from meta_score import (classification_scores, hungarian_max, pr_points, score_classification, score_prediction)  # noqa: E402,F401

SUFFIXES = {".bins.tsv": "reconstruction", ".classification.tsv": "classification", ".failed": "failed"}
ID_FIELDS = ["community_id", "tool", "information_regime", "truth_status", "comparability_group", "evaluation_type", "status", "reason"]
SUMMARY_FIELDS = ID_FIELDS + [
    "predicted_bins", "truth_plasmid_bins", "matched_bins", "bin_precision", "bin_recall", "bin_f1", "length_basis", "bp_precision", "bp_recall", "bp_f1",
    "amber_purity_bp", "amber_completeness_bp", "ari_bp", "nc_plasmids", "mq_plasmids", "split_truth_bins", "merge_predicted_bins",
    "unmatched_predicted_bins", "false_positive_contig_rate", "false_positive_bp_rate", "chromosome_contamination_fraction",
    "virus_contamination_fraction", "ambiguous_contigs", "abstained_contigs", "unmatched_contig_ids", "nmi_bp", "split_cost", "merge_cost",
    "plaseval_dissimilarity", "circular_claims", "circular_claims_judged", "circular_claims_confirmed", "evidence_tier"]
BIN_FIELDS = ["community_id", "tool", "predicted_bin_id", "matched_truth_bin_id", "contigs", "bin_length", "true_plasmid_contigs", "chromosome_contigs",
              "virus_contigs", "unknown_contigs", "bin_precision", "bin_recall", "bin_f1", "chromosome_contamination_fraction",
              "virus_contamination_fraction", "ambiguous_contigs", "abstained_contigs", "mean_path_confidence", "declared_graph_paths"]
CLASSIFICATION_FIELDS = ID_FIELDS + [
    "supported_classes", "assessed_classes", "classified_contigs", "unlabelled_calls", "uncertain_calls", "uncertain_call_fraction", "macro_f1",
    "plasmid_precision", "plasmid_recall", "plasmid_f1", "plasmid_truth_contigs", "chromosome_precision", "chromosome_recall", "chromosome_f1",
    "chromosome_truth_contigs", "virus_precision", "virus_recall", "virus_f1", "virus_truth_contigs", "plasmid_mcc", "plasmid_auprc",
    "false_positive_contig_rate", "unmatched_contig_ids", "evidence_tier"]
PLASMID_FIELDS = ["community_id", "tool", "truth_plasmid_id", "truth_contigs", "length", "matched_bin_id", "precision", "recall", "quality_tier",
                  "quality_basis", "abundance", "copy_number", "truth_circular", "novelty"]


def warn(message: str) -> None:
    print(f"[metagenomics] WARNING: {message}", file=sys.stderr)


def code_identity() -> dict[str, str]:
    from write_manifest import tool_version
    identity = {"plasbench_version": tool_version(), "git_commit": "", "git_dirty": ""}
    try:
        commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        if commit.returncode == 0:
            identity["git_commit"] = commit.stdout.strip()
            status = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "python", "config"], capture_output=True, text=True, timeout=30)
            identity["git_dirty"] = "yes" if status.stdout.strip() else "no"
    except (OSError, subprocess.TimeoutExpired) as exc:
        identity["git_commit"] = f"unavailable ({type(exc).__name__})"
    return identity


def discover_predictions(predictions_dir: Path, communities: set[str]):
    """{(tool, community, kind): path}, the (tool, kind) pairs each tool produces, and files that look like predictions but will not be scored."""
    found: dict[tuple[str, str, str], Path] = {}
    produces: set[tuple[str, str]] = set()
    ignored: list[str] = []
    failed_only: set[str] = set()
    for folder in sorted(p for p in predictions_dir.glob("*") if p.is_dir()):
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.name.startswith("."):
                continue
            match = next(((suffix, kind) for suffix, kind in SUFFIXES.items() if path.name.endswith(suffix)), None)
            if match is None:
                if path.suffix.lower() in (".tsv", ".csv", ".txt"):
                    ignored.append(f"{folder.name}/{path.name}: not a <community>.bins.tsv or <community>.classification.tsv")
                continue
            suffix, kind = match
            community = path.name[: -len(suffix)]
            if community not in communities:
                ignored.append(f"{folder.name}/{path.name}: community '{community}' is not a truth-backed community of the sheet")
                continue
            found[folder.name, community, kind] = path
            if kind == "failed":
                failed_only.add(folder.name)
            else:
                produces.add((folder.name, kind))
    for tool in failed_only - {tool for tool, _ in produces}:
        produces.add((tool, "reconstruction"))
    return found, produces, ignored


def community_inputs(manifest: Path, community_rows: list[dict[str, str]], community: str):
    truth: dict[str, dict[str, str]] = {}
    assembly: dict[str, int] = {}
    for row in community_rows:
        truth_path = resolve(manifest, row.get("truth_contigs_tsv", ""))
        if truth_path:
            for contig, value in validate_truth(truth_path).items():
                if contig in truth and truth[contig] != value:
                    raise ValueError(f"{community}: conflicting truth labels for contig {contig} across community tables")
                truth[contig] = value
        fasta = resolve(manifest, row.get("assembly_fasta", ""))
        if fasta:
            for contig, length in fasta_lengths(fasta).items():
                if assembly.get(contig, length) != length:
                    raise ValueError(f"{community}: contig {contig} has two different lengths in the community's assemblies; "
                                     "predictions must refer to one (co-)assembly")
                assembly[contig] = length
    if assembly and truth and not set(truth) & set(assembly):
        raise ValueError(f"{community}: no truth contig_id is in the assembly; check that both use the first word of the FASTA header")
    return truth, assembly


def run_score(manifest: Path, predictions_dir: Path, out_dir: Path) -> int:
    rows, errors = validate_manifest(manifest, require_truth=True)
    if errors:
        print("METAGENOMIC MANIFEST INVALID:", file=sys.stderr)
        print("\n".join(f"  - {error}" for error in errors), file=sys.stderr)
        return 2
    limits = thresholds()
    by_community: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_community.setdefault(row["community_id"], []).append(row)
    scorable: dict[str, dict] = {}
    context: dict[str, dict] = {}
    for community, community_rows in sorted(by_community.items()):
        statuses = {row["truth_status"] for row in community_rows}
        if statuses == {"unavailable"}:
            print(f"[metagenomics] {community}: truth unavailable; preserved but not ranked")
            continue
        if not any(row.get("truth_contigs_tsv") for row in community_rows):
            warn(f"{community}: marked {','.join(sorted(statuses))} but has no truth_contigs_tsv; preserved but not ranked")
            continue
        first = community_rows[0]
        context[community] = {"information_regime": first["information_regime"], "truth_status": ",".join(sorted(statuses)),
                              "comparability_group": first.get("comparability_group", ""), "cluster": first.get("reference_cluster_id") or community,
                              **{k: first.get(k, "") for k in ("community_complexity", "phage_burden", "contamination_level", "source_environment", "read_depth_x")}}
        scorable[community] = {"rows": community_rows}

    found, produces, ignored = discover_predictions(predictions_dir, set(scorable))
    for message in ignored:
        warn(f"ignored {message}")
    if scorable and not any(kind != "failed" for _, _, kind in found):
        print("METAGENOMIC SCORING FAILED: no normalized prediction tables were found for any truth-backed community.", file=sys.stderr)
        print("Expected <predictions-dir>/<tool>/<community>.bins.tsv or .classification.tsv; use normalize-meta-classifier for supported "
              "classifier output.", file=sys.stderr)
        return 2

    summaries, bin_rows, classifications, plasmid_rows, curves, inputs = [], [], [], [], [], {}
    for community, info in scorable.items():
        truth, assembly = community_inputs(manifest, info["rows"], community)
        known = set(truth) | set(assembly)
        meta = context[community]
        for tool, kind in sorted(produces):
            base = {"community_id": community, "tool": tool, "evaluation_type": kind, "status": "scored", "reason": "",
                    "evidence_tier": meta_insight.tier(meta["truth_status"]),
                    **{k: meta[k] for k in ("information_regime", "truth_status", "comparability_group")}}
            target = classifications if kind == "classification" else summaries
            path = found.get((tool, community, kind))
            if path is None:
                marker = found.get((tool, community, "failed"))
                reason = (marker.read_text(encoding="utf-8", errors="replace").strip().splitlines() or ["tool failed"])[0] if marker else \
                    "no prediction table for this community"
                target.append({**base, "status": "failed" if marker else "missing", "reason": reason})
                warn(f"{community}/{tool}: {kind} result {'failed' if marker else 'missing'}")
                continue
            inputs[str(path.resolve())] = file_identity(path)
            prediction = validate_classification(path) if kind == "classification" else validate_prediction(path)
            called = {row["contig_id"] for row in prediction}
            unmatched = len(called - known)
            if called and unmatched == len(called):
                target.append({**base, "status": "failed", "reason": "no contig_id matches the truth or assembly", "unmatched_contig_ids": unmatched})
                warn(f"{community}/{tool}: none of the {len(called)} contig IDs is in the truth or assembly; not scored. "
                     f"Example prediction ID: {sorted(called)[0]!r}; example truth ID: {sorted(known)[0]!r}")
                continue
            if unmatched:
                warn(f"{community}/{tool}: {unmatched} of {len(called)} contig IDs are not in the truth or assembly")
            if kind == "classification":
                result = score_classification(prediction, truth, community, tool)
                classifications.append({**base, **result, "unmatched_contig_ids": unmatched})
                points = pr_points(classification_scores(prediction, truth))
                if points:
                    curves.append({"community_id": community, "tool": tool, "information_regime": meta["information_regime"],
                                   "truth_status": meta["truth_status"], "comparability_group": meta["comparability_group"], "points": points})
                print(f"[metagenomics] scored {community}/{tool}: classifier macro F1={result['macro_f1']}")
            else:
                details, summary, plasmids = score_prediction(prediction, truth, community, tool, assembly, limits)
                summaries.append({**base, **summary, "unmatched_contig_ids": unmatched})
                bin_rows.extend(details)
                plasmid_rows.extend(plasmids)
                print(f"[metagenomics] scored {community}/{tool}: bin F1={summary['bin_f1']}")

    every = summaries + classifications
    if every and not any(row["status"] == "scored" for row in every):
        print("METAGENOMIC SCORING FAILED: no result could be scored (see the warnings above).", file=sys.stderr)
        return 2
    if not scorable:
        warn("no community has truth, so nothing is scored or ranked")

    write_tsv(out_dir / "metagenomics.summary.tsv", summaries, SUMMARY_FIELDS)
    write_tsv(out_dir / "metagenomics.bin_metrics.tsv", bin_rows, BIN_FIELDS)
    write_tsv(out_dir / "metagenomics.classification_metrics.tsv", classifications, CLASSIFICATION_FIELDS)
    write_tsv(out_dir / "metagenomics.plasmid_metrics.tsv", plasmid_rows, PLASMID_FIELDS)
    write_tsv(out_dir / "metagenomics.method_summary.tsv", meta_stats.method_summaries(every, context, limits), meta_stats.METHOD_FIELDS)
    write_tsv(out_dir / "metagenomics.paired_comparisons.tsv", meta_stats.paired_comparisons(every, context, limits), meta_stats.PAIR_FIELDS)
    write_tsv(out_dir / "metagenomics.strata.tsv", meta_stats.strata(plasmid_rows, context, limits), meta_stats.STRATUM_FIELDS)
    failed = meta_insight.failures(summaries, classifications)
    write_tsv(out_dir / "metagenomics.failures.tsv", failed, meta_insight.FAILURE_FIELDS)
    write_tsv(out_dir / "metagenomics.tool_profiles.tsv", meta_insight.profiles(summaries, classifications, context, out_dir), meta_insight.PROFILE_FIELDS)
    atomic_text(out_dir / "metagenomics.pr_curves.json", json.dumps(curves, separators=(",", ":")) + "\n")

    for path in [manifest] + [resolve(manifest, row.get(field, "")) for row in rows
                              for field in ("truth_contigs_tsv", "truth_bins_tsv", "assembly_fasta", "assembly_graph_gfa", "reads_1", "reads_2",
                                            "long_reads", "coverage_tsv", "replicons_tsv", "mobilome_gff", "mobilome_report")]:
        if path and path.is_file() and str(path.resolve()) not in inputs:
            inputs[str(path.resolve())] = file_identity(path)
    versions = out_dir / "meta_tool_versions.tsv"
    if versions.is_file():
        inputs[str(versions.resolve())] = file_identity(versions)
    from write_manifest import hardware_record
    used = standards()
    record = {"schema_version": 3, "mode": "metagenomics", "created_at": datetime.now(timezone.utc).isoformat(), **code_identity(),
              "input_manifest": str(manifest.resolve()), "input_identities": list(inputs.values()), "prediction_directory": str(predictions_dir.resolve()),
              "communities": sorted(by_community), "community_metadata": rows,
              "scored_reconstruction_results": sum(r["status"] == "scored" for r in summaries),
              "scored_classification_results": sum(r["status"] == "scored" for r in classifications),
              "missing_or_failed_results": sum(r["status"] != "scored" for r in every), "ignored_prediction_files": ignored,
              "thresholds": {key: {"value": value, "version": used[key]["version"], "last_reviewed": used[key]["last_reviewed"]}
                             for key, value in limits.items()},
              "hardware": hardware_record(),
              "safeguards": ["No isolate score reuse", "Rank only within information regime and evaluation type", "No host-linkage inference",
                             "Mobilome evidence is not truth", "No recommendation from unvalidated/mock-only evidence"]}
    atomic_text(out_dir / "metagenomics.run_manifest.json", to_json(record))
    report = build_report(out_dir, rows)
    print(f"[metagenomics] report ready: {report.resolve()}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    import meta_adapters
    import meta_experiments
    import meta_external
    import meta_formats
    import meta_references
    import meta_truth
    parser = argparse.ArgumentParser(description="Graph-aware metagenomic plasmid benchmark.")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="Validate a community manifest and declared files.")
    validate.add_argument("--manifest", type=Path, required=True)
    validate.add_argument("--release-ready", action="store_true", help="Require provenance fields needed before a public, truth-backed release.")
    score = sub.add_parser("score", help="Score normalized tool tables against declared community truth.")
    score.add_argument("--manifest", type=Path, required=True)
    score.add_argument("--predictions-dir", type=Path, required=True)
    score.add_argument("--out-dir", type=Path, required=True)
    report = sub.add_parser("report", help="Rebuild the dedicated metagenomics HTML report.")
    report.add_argument("--manifest", type=Path, required=True)
    report.add_argument("--results-dir", type=Path, required=True)
    meta_truth.add_commands(sub)
    meta_formats.add_commands(sub)
    meta_adapters.add_commands(sub)
    meta_references.add_commands(sub)
    meta_external.add_commands(sub)
    meta_experiments.add_commands(sub, run_score)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "validate":
            _, errors = validate_manifest(args.manifest, release_ready=args.release_ready)
            if errors:
                print("METAGENOMIC MANIFEST INVALID:", file=sys.stderr)
                print("\n".join(f"  - {error}" for error in errors), file=sys.stderr)
                return 2
            print("METAGENOMIC MANIFEST VALID")
            if args.release_ready:
                old = stale_standards()
                if old:
                    warn(f"these standards were last reviewed over 12 months ago: {', '.join(old)} (docs/METAGENOMIC_STANDARDS.md)")
            return 0
        if args.command == "score":
            return run_score(args.manifest, args.predictions_dir, args.out_dir)
        if args.command == "report":
            rows, errors = validate_manifest(args.manifest)
            if errors:
                print("METAGENOMIC MANIFEST INVALID:", file=sys.stderr)
                print("\n".join(f"  - {error}" for error in errors), file=sys.stderr)
                return 2
            print(build_report(args.results_dir, rows))
            return 0
        return args.handler(args)
    except (OSError, ValueError) as exc:
        label = "SCORING" if args.command == "score" else args.command.upper()
        print(f"METAGENOMIC {label} FAILED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
