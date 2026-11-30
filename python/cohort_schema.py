#!/usr/bin/env python3
"""
cohort_schema.py -- the one definition of a PlasBench cohort sheet's columns, and the shared TSV writer and run-list parser.

Five tools used to carry their own column list (curate_cohort.OUT_COLUMNS, import_contributed_cohort.COLUMNS, discover_design_cohort.COLUMNS,
discover_plasmid_free.COLUMNS, validate_cohort.REQUIRED) and wrote with DictWriter(extrasaction="ignore"), so a field one tool computed and
another's list lacked vanished without a word (curate_cohort lost truth_assembly_strategy, truth_polish_reads, assembly_method, genome_size).

  * REQUIRED / CORE / TRUTH / DISCOVERY / COHORT_COLUMNS: the columns, in sheet order. config/accessions.tsv, which has only a subset, stays valid:
    readers never needed every column, and nothing here makes an optional one required.
  * write_tsv(): refuses (on_drop="raise") or warns loudly ("warn") when a row holds a NON-EMPTY value for a column the header lacks.
  * parse_runs() / format_runs(): alternate_paired_runs is written with ';' everywhere and read with either ';' or ',' (and spaces), so an older
    sheet written with ',' still works.

Standard library only.
"""

import csv
import re
import sys

REQUIRED = ("sample_id", "assembly_accession", "sra_run", "organism", "truth_technology", "truth_quality_tier", "biosample", "bioproject")
CORE = ("sample_id", "assembly_accession", "sra_run", "organism", "truth_technology", "truth_quality_tier", "biosample", "bioproject",
        "sample_origin", "read_depth_x", "assembly_plasmid_count", "source_study")
TRUTH = ("truth_assembly_strategy", "truth_polish_reads")
DISCOVERY = ("alternate_paired_runs", "assembly_method", "assembly_sequencing_technology", "genome_size", "truth_release_date")
COHORT_COLUMNS = CORE + TRUTH + DISCOVERY
CURATE_EXTRA = ("candidate_extra_long_read_runs",)
CONTROL_COLUMNS = ("control_type", "plasmid_free_evidence")
SELECTION_EXTRA = ("first_read_year", "cluster_key", "region", "africa_subregion", "isolation_source_category", "plasmid_accessions", "selection_arm", "plasmid_names")

_RUN_SEPARATORS = re.compile(r"[;,\s]+")


class SchemaDrift(ValueError):
    """A writer was about to drop a field that holds data."""


def parse_runs(text):
    """The run accessions in an alternate_paired_runs value, separated by ';', ',' or whitespace (empty values dropped, order kept, duplicates removed)."""
    seen, out = set(), []
    for run in _RUN_SEPARATORS.split(text or ""):
        if run and run not in seen:
            seen.add(run)
            out.append(run)
    return out


def format_runs(runs):
    """The canonical alternate_paired_runs text: ';'-separated."""
    if isinstance(runs, str):
        runs = parse_runs(runs)
    return ";".join(r for r in runs if r)


def dropped_fields(rows, fields):
    """{column: number of rows} for every column that some row fills with a non-empty value and `fields` does not list."""
    known, dropped = set(fields), {}
    for row in rows:
        for key, value in row.items():
            if key not in known and key is not None and str(value).strip():
                dropped[key] = dropped.get(key, 0) + 1
    return dropped


def union_fields(*groups):
    """Column names from several lists / dict keys, first-seen order, no duplicates."""
    return list(dict.fromkeys(k for group in groups for k in group))


def write_tsv(path, rows, fields, on_drop="raise", label="", delimiter=chr(9), comment_lines=(), restval=""):
    """Write rows to `path` as TSV with LF line endings. A non-empty value for a column not in `fields` raises SchemaDrift (on_drop="raise"), is reported on stderr
    ("warn"), or is ignored ("ignore": for a table that is deliberately a projection of its rows)."""
    rows = list(rows)
    dropped = dropped_fields(rows, fields) if on_drop != "ignore" else {}
    if dropped:
        text = ", ".join(f"{k} ({n} row{'s' if n != 1 else ''})" for k, n in sorted(dropped.items()))
        message = f"{label or path}: columns missing from the header would drop data: {text}"
        if on_drop == "raise":
            raise SchemaDrift(message + " (add them to the header, or to python/cohort_schema.py)")
        sys.stderr.write("WARNING: " + message + chr(10))
    with open(path, "w", newline="", encoding="utf-8") as handle:
        for line in comment_lines:
            handle.write("# " + line + chr(10))
        writer = csv.DictWriter(handle, fieldnames=list(fields), delimiter=delimiter, lineterminator="\n", extrasaction="ignore", restval=restval)
        writer.writeheader()
        writer.writerows(rows)
