#!/usr/bin/env python3
"""
manifest_contract.py -- the contract of run_manifest.json (config/manifest_contract.tsv): which keys a run's manifest must have. Append only.

  check(manifest, current)   [(severity, message)]: a contract key that is absent is an ERROR in a run made by the current scoring version and a WARNING in an older
                             run (as python/table_contracts.py does for tables); a key that is present but empty ("" or null) for a key that must carry a value
                             (run_id, scoring_version, tool_version) is an error in a current run.
  load()                     [(path, schema_version)] from the contract file.

Standard library only.
"""
import csv
import os

CONTRACT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "manifest_contract.tsv")
MUST_CARRY_A_VALUE = ("run_id", "scoring_version", "tool_version")


def load(path=CONTRACT):
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        lines = (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
        return [(row["path"], row["schema_version"]) for row in csv.DictReader(lines, delimiter="\t")]


def lookup(manifest, path):
    node = manifest
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return False, None
        node = node[part]
    return True, node


def check(manifest, current=True, contract=None):
    contract = load() if contract is None else contract
    severity = "error" if current else "warning"
    findings = []
    if not isinstance(manifest, dict):
        return [(severity, "run_manifest.json is not a JSON object")]
    for path, _since in contract:
        present, value = lookup(manifest, path)
        if not present:
            findings.append((severity, f"run_manifest.json lacks the contract key '{path}'"))
        elif path in MUST_CARRY_A_VALUE and value in ("", None):
            findings.append((severity, f"run_manifest.json has an empty '{path}'"))
    return findings
