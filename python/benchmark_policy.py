#!/usr/bin/env python3
"""Read and check config/external_benchmark_policy.tsv: the decisions of docs/EXTERNAL_BENCHMARK_PROTOCOL.md that code depends on.

A "proposed" value is a default in use; it is not a decision. `--require-ratified` fails while any is still proposed (used before a blind claim
or a protocol review is reported as complete).
"""
import argparse
import csv
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "config" / "external_benchmark_policy.tsv"
COLUMNS = ["key", "value", "status", "decided_by", "decided_on", "applies_to", "rationale"]
# key -> check of its value
CHECKS = {
    "first_submission_slice": lambda v: all(len(p.split(":")) == 2 for p in v.split(",")),
    "release_supported_tools": lambda v: all(p.strip() for p in v.split(",")),
    "real_record_max_age_days": lambda v: v.isdigit() and int(v) > 0,
    "min_stratum_size": lambda v: v.isdigit() and int(v) > 0,
    "max_submission_file_mib": lambda v: v.isdigit() and 0 < int(v) <= 100,
    "submission_license_required": lambda v: v in ("yes", "no"),
    "accepted_submission_licenses": lambda v: all(p.strip() and p == p.strip() for p in v.split(",")),
    "holdout_operational": lambda v: v in ("yes", "no"),
    "challenged_metrics_primary": lambda v: v in ("unchanged", "supplemental"),
    "data_rights_review": lambda v: v in ("required", "not_required"),
    "intake_hosting": lambda v: v in ("local", "curator", "hosted"),
}


def load(path=None):
    """{key: row}. Raises ValueError on an unreadable or invalid policy: nothing falls back to a silent default."""
    path = Path(path or PATH)
    try:
        lines = [line for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip() and not line.startswith("#")]
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"cannot read the benchmark policy {path}: {exc}") from exc
    reader = csv.DictReader(lines, delimiter="\t")
    if reader.fieldnames != COLUMNS:
        raise ValueError(f"{path}: columns must be {', '.join(COLUMNS)}")
    rows = {}
    for row in reader:
        key = row["key"]
        if key in rows:
            raise ValueError(f"{path}: {key} appears twice")
        if key not in CHECKS:
            raise ValueError(f"{path}: unknown decision '{key}'")
        if None in row.values() or not CHECKS[key](row["value"]):
            raise ValueError(f"{path}: {key} has an invalid value '{row['value']}'")
        if row["status"] not in ("proposed", "ratified"):
            raise ValueError(f"{path}: {key}: status must be proposed or ratified")
        if row["status"] == "ratified":
            try:
                date.fromisoformat(row["decided_on"])
            except ValueError:
                raise ValueError(f"{path}: {key} is ratified, so decided_on must be a date (YYYY-MM-DD)")
            if not row["decided_by"].strip():
                raise ValueError(f"{path}: {key} is ratified, so decided_by must name who decided")
        rows[key] = row
    missing = sorted(set(CHECKS) - set(rows))
    if missing:
        raise ValueError(f"{path}: missing decision(s): {', '.join(missing)}")
    return rows


def value(key, path=None):
    return load(path)[key]["value"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--require-ratified", action="store_true", help="Fail while any decision is only proposed.")
    args = parser.parse_args(argv)
    try:
        rows = load(args.policy)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print("decision\tvalue\tstatus\tdecided by")
    for key, row in rows.items():
        print(f"{key}\t{row['value']}\t{row['status']}\t{row['decided_by'] or '-'}")
    pending = [k for k, r in rows.items() if r["status"] != "ratified"]
    if pending:
        print(f"{len(pending)} of {len(rows)} decision(s) are proposed defaults, not yet ratified by a person.")
    return 1 if pending and args.require_ratified else 0


if __name__ == "__main__":
    raise SystemExit(main())
