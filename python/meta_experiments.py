"""Experiments around the scorer: stress designs that change one factor, consensus of several tools, replay of a recorded run, comparison across
datasets, and a scaling profile of the scorer itself."""
from __future__ import annotations

import json
import random
import shlex
import time
import tracemalloc
from collections import defaultdict
from pathlib import Path

from compare_published import spearman
from meta_common import (PREDICTION_COLUMNS, ROOT, atomic_text, file_identity, read_tsv, to_json, validate_prediction, write_tsv)

SCENARIOS = ROOT / "config" / "metagenomic_scenarios.tsv"
REPLICON_FIELDS = ["replicon_id", "fasta", "biological_class", "genome_id", "record", "circular", "copy_number", "abundance", "region", "novelty"]


# -- controlled stress designs -----------------------------------------------------

def scenarios(path: Path | None = None) -> dict[str, dict[str, str]]:
    return {row["scenario"]: row for row in read_tsv(path or SCENARIOS)}


def _apply(factor: str, value: str, replicons: list[dict], sizes: dict[str, int]):
    """(replicon rows, simulate options) with exactly one factor set to `value`."""
    rows = [dict(r) for r in replicons]
    options = {"depth": "25"}
    if factor == "depth":
        options["depth"] = value
    elif factor == "plasmid_abundance":
        # relative to the genome: only the plasmids' copy number is scaled, the chromosomes keep theirs
        for row in rows:
            if row["biological_class"] == "plasmid":
                row["copy_number"] = value
    elif factor == "genomes":
        keep = sorted({r["genome_id"] for r in rows})[:int(value)]
        rows = [r for r in rows if r["genome_id"] in keep]
    elif factor == "plasmids":
        if value == "none":
            rows = [r for r in rows if r["biological_class"] != "plasmid"]
        else:
            low, high = {"small": (0, 10000), "medium": (10000, 50000), "large": (50000, 10 ** 12)}[value]
            rows = [r for r in rows if r["biological_class"] != "plasmid" or low <= sizes[r["replicon_id"]] < high]
    elif factor == "error_rate":
        options["error_rate"] = value
    elif factor == "read_length":
        options["read_length"] = value
    elif factor == "technology":
        if value == "long":
            options["long_reads"] = "yes"
    else:
        raise ValueError(f"unknown factor {factor!r}")
    return rows, options


def stress_design(replicons_path: Path, scenario: str, out_dir: Path, seeds: int = 1, tools: list[str] | None = None,
                  catalogue: Path | None = None) -> list[Path]:
    """One folder per value (and seed): a replicon table and a script that simulates and runs it. Only the named factor changes between folders."""
    from meta_truth import read_replicons
    known = scenarios(catalogue)
    if scenario not in known:
        raise ValueError(f"unknown scenario {scenario!r}; known: {', '.join(sorted(known))}")
    row = known[scenario]
    loaded = read_replicons(replicons_path)
    sizes = {r["replicon_id"]: len(r["sequence"]) for r in loaded}
    source = read_tsv(replicons_path)
    for entry in source:
        entry["fasta"] = str((replicons_path.parent / entry["fasta"]).resolve())
        entry["genome_id"] = entry.get("genome_id") or entry["replicon_id"]
    if seeds < 1:
        raise ValueError("--seeds must be at least 1")
    made, design = [], []
    for value in row["values"].split(","):
        rows, options = _apply(row["factor"], value, source, sizes)
        if not rows:
            print(f"[metagenomics] {scenario}={value}: no replicon of the base table fits; left out")
            continue
        for seed in range(1, seeds + 1):
            folder = out_dir / f"{scenario}-{value}" / f"seed{seed}"
            folder.mkdir(parents=True, exist_ok=True)
            write_tsv(folder / "replicons.tsv", rows, REPLICON_FIELDS)
            community = f"{scenario}-{value}-s{seed}".replace(".", "_")
            simulate = ["plasbench", "meta", "simulate", "--replicons", "replicons.tsv", "--out-dir", "sim", "--community", community,
                        "--seed", str(seed), "--depth", options["depth"]]
            for key in ("error_rate", "read_length"):
                if key in options:
                    simulate += ["--" + key.replace("_", "-"), options[key]]
            if options.get("long_reads"):
                simulate.append("--long-reads")
            run = ["plasbench", "run", "--mode", "meta", "-s", "sim/metagenomics.simulated.tsv", "-o", "results", "--no-report-prompt",
                   "--meta-tools", *(tools or ["genomad"])]
            script = ["#!/usr/bin/env bash", "set -euo pipefail", 'cd "$(dirname "${BASH_SOURCE[0]}")"',
                      " ".join(shlex.quote(a) for a in simulate), " ".join(shlex.quote(a) for a in run)]
            (folder / "run.sh").write_bytes(("\n".join(script) + "\n").encode("utf-8"))
            design.append({"scenario": scenario, "factor": row["factor"], "value": value, "seed": seed,
                           "folder": folder.relative_to(out_dir).as_posix()})
            made.append(folder)
    if not made:
        raise ValueError(f"{scenario}: the base replicon table supports none of its values")
    write_tsv(out_dir / f"{scenario}.design.tsv", design, ["scenario", "factor", "value", "seed", "folder"])
    return made


# -- consensus ----------------------------------------------------------------------

def consensus(predictions_dir: Path, tools: list[str], community: str, name: str, min_support: int) -> int:
    """Contigs put in a plasmid bin by at least `min_support` of the tools; two such contigs share a bin when at least `min_support` tools bin them
    together (connected components, so chains can join). Written as a new tool; the originals are untouched."""
    if len(tools) < 2 or not 1 <= min_support <= len(tools):
        raise ValueError("give at least two tools and a --min-support between 1 and their number")
    if name in tools:
        raise ValueError("the consensus needs its own tool name")
    support: dict[str, set] = defaultdict(set)
    pairs: dict[tuple[str, str], set] = defaultdict(set)
    for tool in tools:
        path = predictions_dir / tool / f"{community}.bins.tsv"
        if not path.is_file():
            raise ValueError(f"missing {path}: a consensus of a tool that did not report this community would hide its failure")
        members: dict[str, list[str]] = defaultdict(list)
        for row in validate_prediction(path):
            members[row["predicted_bin_id"]].append(row["contig_id"])
            support[row["contig_id"]].add(tool)
        for contigs in members.values():
            ordered = sorted(set(contigs))
            # a chain through the sorted members links them all without a quadratic number of pairs
            for i, first in enumerate(ordered[:-1]):
                pairs[first, ordered[i + 1]].add(tool)
    kept = {c for c, who in support.items() if len(who) >= min_support}
    parent = {c: c for c in kept}

    def find(c):
        while parent[c] != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c

    for (a, b), who in pairs.items():
        if a in kept and b in kept and len(who) >= min_support:
            parent[find(b)] = find(a)
    rows = [{"predicted_bin_id": f"consensus_{find(c)}", "contig_id": c, "graph_path": "", "orientation": "?", "path_confidence": 0,
             "plasmid_score": round(len(support[c]) / len(tools), 6), "ambiguity_status": "resolved", "source_tool": name} for c in sorted(kept)]
    write_tsv(predictions_dir / name / f"{community}.bins.tsv", rows, PREDICTION_COLUMNS)
    atomic_text(predictions_dir / name / f"{community}.consensus.json",
                to_json({"tools": tools, "min_support": min_support, "inputs": [file_identity(predictions_dir / t / f"{community}.bins.tsv") for t in tools],
                         "rule": "support-counted contigs; connected components over consecutive co-binned contigs"}))
    return len({r["predicted_bin_id"] for r in rows})


# -- replay -----------------------------------------------------------------------

def replay(results_dir: Path, out_dir: Path, score) -> dict:
    """Verify every recorded input, score again with the code present now, and report every difference. `score` is metagenomics.run_score."""
    record_path = results_dir / "metagenomics.run_manifest.json"
    if not record_path.is_file():
        raise ValueError(f"{results_dir}: no metagenomics.run_manifest.json")
    if out_dir.resolve() == results_dir.resolve():
        raise ValueError("replay into another folder, so the original stays as it was")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    changed, missing = [], []
    for identity in record.get("input_identities", []):
        path = Path(identity["path"])
        if not path.is_file():
            missing.append(str(path))
        elif file_identity(path)["sha256"] != identity["sha256"]:
            changed.append(str(path))
    report = {"original": str(results_dir), "inputs_checked": len(record.get("input_identities", [])), "inputs_changed": changed,
              "inputs_missing": missing, "exact_inputs": not changed and not missing,
              "recorded_version": record.get("plasbench_version"), "recorded_commit": record.get("git_commit"),
              "recorded_thresholds": record.get("thresholds")}
    out_dir.mkdir(parents=True, exist_ok=True)
    if missing:
        report["status"] = "not reproducible: inputs are missing"
    else:
        code = score(Path(record["input_manifest"]), Path(record["prediction_directory"]), out_dir)
        if code:
            report["status"] = "not reproducible: scoring failed"
        else:
            from meta_formats import compare_results
            rows = compare_results(results_dir, out_dir, out_dir / "replay_differences.tsv")
            new = json.loads((out_dir / "metagenomics.run_manifest.json").read_text(encoding="utf-8"))
            report.update({"replayed_version": new.get("plasbench_version"), "replayed_commit": new.get("git_commit"),
                           "thresholds_changed": new.get("thresholds") != record.get("thresholds"),
                           "results_compared": len(rows),
                           "results_different": sum(r["first_status"] != r["second_status"] or r["first_value"] != r["second_value"] for r in rows)})
            report["status"] = ("reproduced" if report["exact_inputs"] and not report["results_different"] else
                                "same inputs, different results: the code or thresholds changed" if report["exact_inputs"] else
                                "inputs changed: this is a new analysis, not a reproduction")
    atomic_text(out_dir / "replay_report.json", to_json(report))
    return report


# -- across datasets -----------------------------------------------------------------

def combine(folders: list[Path], out_dir: Path) -> dict:
    """The same tool on several datasets, side by side and never averaged into one number; with three or more shared tools, how well the order of
    tools on one dataset predicts the order on another."""
    rows, means = [], defaultdict(dict)
    for folder in folders:
        path = folder / "metagenomics.method_summary.tsv"
        if not path.is_file():
            raise ValueError(f"{folder}: no metagenomics.method_summary.tsv")
        label = folder.parent.name if folder.name == "results" else folder.name
        for row in read_tsv(path):
            rows.append({"dataset": label, **row})
            primary = {"reconstruction": "bin_f1", "classification": "macro_f1"}[row["evaluation_type"]]
            if row["metric"] == primary and row["mean"]:
                key = (label, row["comparability_group"], row["information_regime"])
                means[row["evaluation_type"], key][row["tool"]] = float(row["mean"])
    consistency = []
    by_kind: dict[str, list] = defaultdict(list)
    for (kind, key), tools in means.items():
        by_kind[kind].append((key, tools))
    for kind, entries in sorted(by_kind.items()):
        for i, (first, a) in enumerate(entries):
            for second, b in entries[i + 1:]:
                shared = sorted(set(a) & set(b))
                value = spearman([a[t] for t in shared], [b[t] for t in shared])
                consistency.append({"evaluation_type": kind, "dataset_a": "/".join(first), "dataset_b": "/".join(second), "shared_tools": len(shared),
                                    "spearman": "" if value is None else round(value, 4),
                                    "note": "" if value is not None else "fewer than 3 shared tools, or no spread"})
    out_dir.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError("nothing to combine")
    write_tsv(out_dir / "combined_method_summary.tsv", rows, list(rows[0]))
    write_tsv(out_dir / "rank_consistency.tsv", consistency, ["evaluation_type", "dataset_a", "dataset_b", "shared_tools", "spearman", "note"])
    return {"datasets": len(folders), "rows": len(rows), "comparisons": len(consistency)}


# -- scaling of the scorer itself -----------------------------------------------------

def scaling(sizes: list[int], out: Path, seed: int = 1) -> list[dict]:
    """Time and Python memory of scoring N contigs: PlasBench's own overhead, not the external tools'."""
    from meta_score import score_classification, score_prediction
    rows = []
    for n in sizes:
        if n < 10:
            raise ValueError("sizes must be at least 10 contigs")
        rng = random.Random(seed)
        truth = {}
        for i in range(n):
            plasmid = i % 10 == 0
            truth[f"c{i}"] = {"contig_id": f"c{i}", "truth_bin_id": f"p{i % max(1, n // 200)}" if plasmid else "g", "length": str(rng.randrange(300, 20000)),
                              "biological_class": "plasmid" if plasmid else "chromosome"}
        bins = [{"predicted_bin_id": f"b{i % max(1, n // 200)}", "contig_id": f"c{i}", "graph_path": "", "orientation": "?", "path_confidence": "1",
                 "ambiguity_status": "resolved"} for i in range(0, n, 9)]
        calls = [{"contig_id": f"c{i}", "predicted_class": "plasmid" if i % 9 == 0 else "chromosome", "uncertainty_status": "resolved",
                  "plasmid_probability": str(rng.random()), "supported_classes": ""} for i in range(n)]
        for step, work in (("score_bins", lambda: score_prediction(bins, truth, "s", "t")), ("score_classification", lambda: score_classification(calls, truth, "s", "t"))):
            tracemalloc.start()
            started = time.perf_counter()
            work()
            seconds = time.perf_counter() - started
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            rows.append({"contigs": n, "step": step, "seconds": round(seconds, 4), "peak_python_mb": round(peak / 1e6, 2)})
    write_tsv(out, rows, ["contigs", "step", "seconds", "peak_python_mb"])
    return rows


# -- command line ------------------------------------------------------------------

def add_commands(sub, run_score) -> None:
    def _scenarios(args):
        for name, row in scenarios().items():
            print(f"{name:<20} factor {row['factor']:<18} values {row['values']:<28} {row['question']}")
        return 0

    def _stress(args):
        made = stress_design(args.replicons, args.scenario, args.out_dir, args.seeds, args.meta_tools)
        print(f"[metagenomics] {len(made)} run folder(s) in {args.out_dir.resolve()}; run each run.sh, then `plasbench meta combine`")
        return 0

    def _consensus(args):
        count = consensus(args.predictions_dir, args.tools, args.community, args.name, args.min_support)
        print(f"[metagenomics] {count} consensus bin(s) written as tool '{args.name}'")
        return 0

    def _replay(args):
        report = replay(args.results_dir, args.out_dir, run_score)
        print(f"[metagenomics] replay: {report['status']} (see {args.out_dir / 'replay_report.json'})")
        return 0 if report["status"] == "reproduced" else 1

    def _combine(args):
        done = combine(args.results, args.out_dir)
        print(f"[metagenomics] combined {done['datasets']} dataset(s) into {args.out_dir.resolve()}")
        return 0

    def _scaling(args):
        for row in scaling(args.sizes, args.out):
            print(f"{row['contigs']:>9} contigs  {row['step']:<22} {row['seconds']:>8} s  {row['peak_python_mb']:>8} MB")
        return 0

    sub.add_parser("scenarios").set_defaults(handler=_scenarios)
    p = sub.add_parser("stress-design")
    p.add_argument("--replicons", type=Path, required=True)
    p.add_argument("--scenario", required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--seeds", type=int, default=1)
    p.add_argument("--meta-tools", nargs="+")
    p.set_defaults(handler=_stress)
    p = sub.add_parser("consensus")
    p.add_argument("--predictions-dir", type=Path, required=True)
    p.add_argument("--tools", nargs="+", required=True)
    p.add_argument("--community", required=True)
    p.add_argument("--name", default="consensus")
    p.add_argument("--min-support", type=int, default=2)
    p.set_defaults(handler=_consensus)
    p = sub.add_parser("replay")
    p.add_argument("--results-dir", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    p.set_defaults(handler=_replay)
    p = sub.add_parser("combine")
    p.add_argument("--results", type=Path, nargs="+", required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    p.set_defaults(handler=_combine)
    p = sub.add_parser("scaling")
    p.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000, 100000])
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(handler=_scaling)
