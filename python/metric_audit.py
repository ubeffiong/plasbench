#!/usr/bin/env python3
"""Validate and summarize the independent review status of binning metrics."""
import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "config" / "metric_audit.tsv"
COLUMNS = ("id", "audit_status", "current_use", "critique_scope", "review_checklist")
AUDIT_STATUSES = {"review_pending", "reviewed_supplemental", "reviewed_primary", "deprecated"}
CURRENT_USE = {"primary_provisional", "primary", "supplemental", "not_used"}


def load(path=None):
    path = Path(path or DEFAULT)
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{path}: columns must be {', '.join(COLUMNS)}")
        rows = list(reader)
    seen = set()
    for number, row in enumerate(rows, 2):
        metric_id = row["id"].strip()
        if not metric_id or metric_id in seen:
            raise ValueError(f"{path} row {number}: metric id is blank or duplicated: {metric_id!r}")
        seen.add(metric_id)
        if row["audit_status"] not in AUDIT_STATUSES:
            raise ValueError(f"{path} row {number} ({metric_id}): invalid audit_status")
        if row["current_use"] not in CURRENT_USE:
            raise ValueError(f"{path} row {number} ({metric_id}): invalid current_use")
        for field in ("critique_scope", "review_checklist"):
            if not row[field].strip():
                raise ValueError(f"{path} row {number} ({metric_id}): {field} is empty")
    sys.path.insert(0, str(ROOT / "python"))
    import metric_registry
    metrics = {row["id"]: row for row in metric_registry.load()}
    unknown = seen - set(metrics)
    if unknown:
        raise ValueError(f"{path}: unknown metric ids: {', '.join(sorted(unknown))}")
    binning = {row["id"] for row in metrics.values() if row["rung"] == "binning"}
    missing = binning - seen
    if missing:
        raise ValueError(f"{path}: binning metrics missing audit rows: {', '.join(sorted(missing))}")
    for row in rows:
        metric = metrics[row["id"]]
        if row["current_use"] in {"primary", "primary_provisional"} and metric["rankable"] != "yes":
            raise ValueError(f"{path}: {row['id']} is marked primary but config/metrics.tsv does not mark it rankable")
        if row["audit_status"] == "reviewed_primary" and row["current_use"] != "primary":
            raise ValueError(f"{path}: {row['id']} is reviewed_primary but current_use is not primary")
        if row["audit_status"] == "reviewed_supplemental" and row["current_use"] != "supplemental":
            raise ValueError(f"{path}: {row['id']} is reviewed_supplemental but current_use is not supplemental")
        if row["audit_status"] == "deprecated" and row["current_use"] != "not_used":
            raise ValueError(f"{path}: {row['id']} is deprecated but current_use is not not_used")
        if row["audit_status"] == "review_pending" and row["current_use"] not in {"primary_provisional", "supplemental"}:
            raise ValueError(f"{path}: {row['id']} has an invalid current_use while review is pending")
    return rows


def summary(path=None):
    rows = load(path)
    pending = [row for row in rows if row["audit_status"] == "review_pending"]
    provisional = [row["id"] for row in pending if row["current_use"] == "primary_provisional"]
    return {"metrics": rows, "pending_count": len(pending), "provisional_primary": provisional,
            "note": "Independent metric review is pending; status is not evidence of failure or approval."}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Show the review state and scope of PlasBench binning metrics.")
    parser.add_argument("action", choices=("list", "validate"), nargs="?", default="list")
    parser.add_argument("--registry", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    try:
        rows = load(args.registry)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if args.action == "validate":
        print(f"Metric audit registry valid: {len(rows)} binning metric(s); independent review status shown per row.")
        return 0
    print("metric_id\tstatus\tcurrent_use\tscope")
    for row in rows:
        print("\t".join(row[key] for key in ("id", "audit_status", "current_use", "critique_scope")))
    print("Note: review_pending means the independent audit is not yet complete; it does not imply a metric has failed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
