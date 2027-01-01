#!/usr/bin/env python3
"""Fixture builders shared by the Evidence-atlas tests: a table for every card, built from its own column contract.

  contracts()                          table name -> required columns, from config/table_contracts.tsv
  write_table(dir, name, cols, rows)   benchmark.<name>.tsv
  synth_rows(cols, n, blank, seed)     n rows of plausible values (blank=True: every value empty)
  build_run(dir, blank, n)             every table every registered card requires, n rows each
Standard library only.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import report_common as rc  # noqa: E402
import report_gs as gs  # noqa: E402


def contracts():
    out = {}
    for r in rc.read_tsv(os.path.join(ROOT, "config", "table_contracts.tsv")) or []:
        pass
    path = os.path.join(ROOT, "config", "table_contracts.tsv")
    for line in open(path, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        parts = line.rstrip("\n").split("\t")
        if len(parts) >= 3:
            out[parts[0]] = parts[2].split(",")
    return out


def write_table(directory, name, columns, rows):
    with open(os.path.join(directory, "benchmark.%s.tsv" % name), "w", encoding="utf-8", newline="\n") as h:
        h.write("\t".join(columns) + "\n")
        for r in rows:
            h.write("\t".join(str(r.get(c, "")) for c in columns) + "\n")


def synth_rows(cols, n=4, blank=False, seed=0):
    rows = []
    for i in range(n):
        row = {}
        for c in cols:
            if blank:
                row[c] = ""
            elif c in ("tool", "tool_a", "tool_b", "tool_id", "derived_tool", "comparator"):
                row[c] = ("toolA", "toolB", "toolC")[(i + (1 if c in ("tool_b", "comparator") else 0)) % 3]
            elif c in ("sample", "sample_id", "isolate_id", "study_id"):
                row[c] = "S%d" % (i % 2)
            elif c in ("bin_a", "bin_b", "bin", "bin_id", "plasmid", "replicon_id", "contig", "walk", "candidate", "gene", "reference_replicon_id", "feature_id"):
                row[c] = "%s%d" % (c[:3], i)
            elif c in ("tier",):
                row[c] = str(1 + i % 3)
            elif c in ("band", "period", "transform", "defect", "stratum", "feature", "family", "group", "measure", "scope", "kind", "category", "check", "axiom", "metric", "question", "analysis_track", "task", "cluster", "lineage", "outcome", "label_a", "label_b", "reviewer_a", "reviewer_b", "boundary_class", "rule", "size_band", "status", "tier_name"):
                row[c] = ("a", "b", "c")[i % 3] if c not in ("status", "outcome") else ("ok", "changed", "damaged")[i % 3]
            elif c in ("families_plasmid", "families_not_plasmid", "causes"):
                row[c] = "famA,famB" if c == "families_plasmid" else "famC"
            elif c in ("flank_bp", "clusters", "read_fraction", "threshold", "band_mid"):
                row[c] = str(i + 1) if c != "read_fraction" and c != "threshold" else str(round(0.2 * (i + 1), 2))
            elif c in ("underpowered", "no_headroom", "assembly_limited", "reaches_min_clusters", "in_headline", "fits_laptop", "rep_conflict", "contamination_flag", "size_mobility_mismatch", "same_family", "exploratory"):
                row[c] = ("yes", "no")[i % 2]
            elif c in ("statement", "criterion", "registration_status", "method_class", "primary_input", "validation_status", "uses_reference_database", "database", "reasons", "flags", "plasmid_status", "reason", "detail", "evidence", "note", "calibration", "top_hypothesis"):
                row[c] = "text <b>x</b> %d" % i
            else:
                row[c] = str(round(0.15 + 0.2 * ((i + seed) % 4), 3))
        rows.append(row)
    return rows


def build_run(directory, blank=False, n=4):
    c = contracts()
    for fid, meta in gs.REGISTRY.items():
        for table, cols in meta["requires"].items():
            full = c.get("benchmark.%s.tsv" % table, cols)
            path = os.path.join(directory, "benchmark.%s.tsv" % table)
            if not os.path.exists(path):
                write_table(directory, table, full, synth_rows(full, n=n, blank=blank))
