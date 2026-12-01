#!/usr/bin/env python3
"""Fail a release real-tool check when a required database lacks a SHA-256 pin."""
import argparse
import csv
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_BY_TOOL = {"mob_recon": "MOB-suite database", "platon": "Platon database"}
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def read_registry(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader((line for line in handle if line.strip() and not line.lstrip().startswith("#")), delimiter="\t")
        required = {"label", "url", "sha256", "bytes", "status"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError(f"{path}: missing columns: {', '.join(sorted(required - set(reader.fieldnames or [])))}")
        return {row["label"]: row for row in reader}


def problems(tools, path=None):
    registry_path = Path(path or ROOT / "config" / "download_checksums.tsv")
    rows = read_registry(registry_path)
    found = []
    for tool in tools:
        label = DB_BY_TOOL.get(tool)
        if not label:
            continue
        row = rows.get(label)
        if row is None:
            found.append(f"{tool}: required database '{label}' has no download_checksums.tsv row")
            continue
        if row.get("status") != "pinned":
            found.append(f"{tool}: {label} is status={row.get('status') or 'blank'}, not pinned")
        if not row.get("url", "").strip():
            found.append(f"{tool}: {label} has no registered source URL")
        if not SHA256.fullmatch(row.get("sha256", "")):
            found.append(f"{tool}: {label} has no valid lowercase SHA-256 digest")
        try:
            if int(row.get("bytes", "")) <= 0:
                raise ValueError
        except ValueError:
            found.append(f"{tool}: {label} has no positive expected byte count")
    return found


def verify_downloads(specifications, registry_path=None):
    """Verify LABEL=FILE against its registered pinned SHA-256 and byte count."""
    registry_path = Path(registry_path or ROOT / "config" / "download_checksums.tsv")
    rows = read_registry(registry_path)
    found = []
    for spec in specifications:
        if "=" not in spec:
            found.append(f"invalid --verify-file '{spec}'; expected LABEL=FILE")
            continue
        label, filename = spec.split("=", 1)
        row = rows.get(label)
        if not row or row.get("status") != "pinned" or not SHA256.fullmatch(row.get("sha256", "")):
            found.append(f"{label}: cannot verify downloaded bytes because no valid pinned SHA-256 is registered")
            continue
        file_path = Path(filename)
        if not file_path.is_file():
            found.append(f"{label}: downloaded file does not exist: {file_path}")
            continue
        try:
            expected_bytes = int(row.get("bytes", ""))
        except ValueError:
            expected_bytes = 0
        if expected_bytes and file_path.stat().st_size != expected_bytes:
            found.append(f"{label}: byte count {file_path.stat().st_size} does not match registry ({expected_bytes})")
        digest = hashlib.sha256()
        with open(file_path, "rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        actual = digest.hexdigest()
        if actual != row["sha256"]:
            found.append(f"{label}: SHA-256 {actual} does not match registry")
        else:
            print(f"{label}: pinned SHA-256 and byte count verified")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", action="append", required=True, choices=tuple(sorted(set(DB_BY_TOOL) | {"plasmidspades"})), help="Real-tool matrix member; repeat for each required binary.")
    parser.add_argument("--registry", type=Path, help="Checksum registry (default: config/download_checksums.tsv).")
    parser.add_argument("--verify-file", action="append", default=[], metavar="LABEL=FILE", help="Check downloaded archive bytes against the registered pinned digest.")
    args = parser.parse_args(argv)
    try:
        errors = problems(args.tool, args.registry)
        errors.extend(verify_downloads(args.verify_file, args.registry))
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: cannot validate release database pins: {exc}", file=sys.stderr)
        return 2
    if errors:
        print("Release real-tool gate blocked:", file=sys.stderr)
        for issue in errors:
            print(f"  - {issue}", file=sys.stderr)
        print("Pin and verify the database before creating a release tag. Do not copy a publisher-provided MD5 into the SHA-256 field.", file=sys.stderr)
        return 2
    print("Required real-tool database sources and SHA-256 digests are pinned.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
