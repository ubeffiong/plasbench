#!/usr/bin/env python3
"""
table_contracts.py -- the column contracts of the tables other people read (config/table_contracts.tsv).

A contract is the ordered list of columns a table has had since a stated schema version. From schema 1 on the rule is APPEND ONLY: a later release may add
columns at the end; it may not rename, remove or reorder one, because outside readers, archives and earlier results rely on them. Two checks use it:

  check_header(table, header)   what the CODE writes today (test/test_table_contracts.py): strict. Returns (status, message):
    ok        the header starts with the contract's columns
    older     the header is a leading part of the contract
    changed   a contract column was renamed, removed or reordered
    unknown   no contract for this table
  check_run(table, header, current)   a FINISHED RUN (python/validate_outputs.py): by column name, because readers use names, and because results made before the
    contract (software 0.2.3 and earlier) put columns in other places, and because a table may be a contributed or hand-built one with only the columns it needs.
    An absent contract column and a column found in another place are both WARNINGS: what must not change, the columns the code writes, is checked by
    test/test_table_contracts.py on the code itself, and the columns every score row needs are errors in validate_outputs.check_scores.

To change a contract on purpose (an appended column): run `UPDATE_TABLE_CONTRACTS=1 python test/test_table_contracts.py`, review the diff, and note it in
CHANGELOG.md. A rename or removal needs a new table name, not a new contract.

Standard library only.
"""

import csv
import os

CONTRACTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "table_contracts.tsv")
FIELDS = ["table", "schema_version", "columns"]


def load(path=CONTRACTS):
    """{table: (schema_version, [columns])}; {} when the file is absent."""
    if not os.path.isfile(path):
        return {}
    with open(path, newline="", encoding="utf-8") as handle:
        lines = (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
        return {row["table"]: (row["schema_version"], row["columns"].split(",")) for row in csv.DictReader(lines, delimiter="\t")}


def check_header(table, header, contracts=None):
    contracts = load() if contracts is None else contracts
    if table not in contracts:
        return "unknown", f"no column contract for {table}"
    version, columns = contracts[table]
    common = min(len(columns), len(header))
    for position in range(common):
        if columns[position] != header[position]:
            return "changed", (f"column {position + 1} is {header[position]!r}, but the contract (schema {version}) has {columns[position]!r}: "
                               "columns are only ever appended")
    if len(header) < len(columns):
        return "older", f"written before schema {version}: {len(columns) - len(header)} later column(s) absent, the first is {columns[len(header)]!r}"
    return "ok", ""


def check_run(table, header, current, contracts=None):
    """[(severity, message)] for a finished run's header; `current` is True when the run was made with this scoring version."""
    contracts = load() if contracts is None else contracts
    if table not in contracts:
        return []
    version, columns = contracts[table]
    missing = [c for c in columns if c not in header]
    found = []
    if missing:
        found.append(("warning", f"{len(missing)} contract column(s) absent (schema {version}), the first is {missing[0]!r}"
                                 + ("; the run is older than the contract" if not current else "; the table was not written by the current scorers, or a column was removed")))
    present = [c for c in columns if c in header]
    if [c for c in header if c in set(present)] != present:
        found.append(("warning", "contract columns are in a different order from the contract"))
    return found


def write(path, tables):
    """Write the contract file from {table: (schema_version, header)}."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        handle.write("# Column contracts (python/table_contracts.py): append only. Regenerate with UPDATE_TABLE_CONTRACTS=1 python test/test_table_contracts.py and note it in CHANGELOG.md.\n")
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(FIELDS)
        for table in sorted(tables):
            version, header = tables[table]
            writer.writerow([table, version, ",".join(header)])
