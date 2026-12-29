#!/usr/bin/env python3
"""Export a run as a plain benchmark definition another framework can read.

Writes one JSON file with what a continuous-benchmarking framework needs to list this run:
the datasets (samples), the methods (tool and track), the metrics (the numeric columns of
`scores.tsv`) and every result, with the PlasBench version, the scoring version and the
`data_version` id from the run manifest. The schema is PlasBench's own (`plasbench.benchmark_definition.v1`).

It is NOT validated against Omnibenchmark's or OpenEBench's own schemas, which this project has not
checked; it is a documented interchange file from which such a mapping can be written. Nothing is
invented: a metric a row lacks is simply absent from that result. Standard library only.
"""
import argparse
import csv
import json
import os
import sys

SCHEMA = "plasbench.benchmark_definition.v1"
ID_COLUMNS = ("sample", "tool", "analysis_track")


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build(scores_rows, manifest):
    metrics = []
    for row in scores_rows:
        for column, value in row.items():
            if column not in ID_COLUMNS and column not in metrics and number(value) is not None:
                metrics.append(column)
    results = []
    for row in scores_rows:
        results.append({"sample": row.get("sample", ""), "tool": row.get("tool", ""), "analysis_track": row.get("analysis_track") or "short_read",
                        "metrics": {m: number(row.get(m)) for m in metrics if number(row.get(m)) is not None}})
    data_version = (manifest or {}).get("data_version") or {}
    return {"schema": SCHEMA, "plasbench_version": (manifest or {}).get("tool_version"), "scoring_version": (manifest or {}).get("scoring_version"),
            "data_id": data_version.get("data_id"), "validated_against_external_schema": False,
            "datasets": sorted({r["sample"] for r in results}),
            "methods": sorted({(r["tool"], r["analysis_track"]) for r in results}),
            "metrics": metrics, "results": results}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    scores = os.path.join(args.results_dir, "scores.tsv")
    if not os.path.isfile(scores):
        print(f"no scores.tsv in {args.results_dir}", file=sys.stderr)
        return 2
    with open(scores, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    manifest = {}
    path = os.path.join(args.results_dir, "run_manifest.json")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            manifest = json.load(handle)
    doc = build(rows, manifest)
    doc["methods"] = [{"tool": t, "analysis_track": k} for t, k in doc["methods"]]
    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(doc, handle, indent=1, sort_keys=True)
        handle.write("\n")
    print(f"wrote {args.out}: {len(doc['datasets'])} datasets, {len(doc['methods'])} methods, {len(doc['metrics'])} metrics, {len(doc['results'])} results")
    return 0


if __name__ == "__main__":
    sys.exit(main())
