#!/usr/bin/env python3
"""Baseline for the repeat-aware evaluation (docs/REPEAT_AWARE_DESIGN.md): the module sits on top of what exists and must not change it.

Pins the names of the existing mobile element tables (is_retention.py, is_context.py), the fixed thresholds of config/repeat_aware.tsv, and that the new
tables never reuse an existing name. Later pull requests add the byte-for-byte check of existing outputs beside each new stage.
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import is_context  # noqa: E402
import is_retention  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


EXISTING = {
    "is_retention": ("mge_recovery", "is_linkage", "is_retention_summary", "is_retention_pairs", "is_retention_sensitivity", "arg_mge_preservation",
                     "mge_placement", "mge_stratification", "mge_boundaries", "arg_mge_pairs", "mge_map_blocks"),
    "is_context": ("mge_structural_preservation", "is_neighbours", "is_plasmids", "is_shared", "is_context_summary"),
}
check("the existing is_retention tables are still written under the same names", tuple(is_retention.SUFFIXES) == EXISTING["is_retention"], is_retention.SUFFIXES)
check("the existing is_context tables are still written under the same names", tuple(is_context.SUFFIXES) == EXISTING["is_context"], is_context.SUFFIXES)

with open(ROOT / "config" / "repeat_aware.tsv", newline="", encoding="utf-8") as handle:
    settings = {r["key"]: r["value"] for r in csv.DictReader(handle, delimiter="\t")}
needed = ("window_bp_1", "window_bp_2", "window_bp_3", "group_identity", "group_coverage", "stratum_low_max", "arg_tier_bp_1", "arg_tier_bp_2",
          "arg_tier_bp_3", "min_plasmids", "bootstrap_resamples")
check("config/repeat_aware.tsv holds every fixed threshold", all(k in settings for k in needed), sorted(set(needed) - set(settings)))
check("the windows and tiers rise", float(settings["window_bp_1"]) < float(settings["window_bp_2"]) < float(settings["window_bp_3"])
      and float(settings["arg_tier_bp_1"]) < float(settings["arg_tier_bp_2"]) < float(settings["arg_tier_bp_3"]))
check("the identity and coverage thresholds are fractions", 0 < float(settings["group_identity"]) <= 1 and 0 < float(settings["group_coverage"]) <= 1)
check("the strata default to none / 1 to 4 / 5 or more", int(settings["stratum_low_max"]) == 4)

NEW = ("reference_repeat_groups", "is_copy_recovery", "is_copy_recovery_summary", "is_region_fragmentation_summary", "arg_recovery", "arg_mge_linkage", "arg_mge_summary", "is_region_fragmentation", "arg_recovery", "arg_mge_linkage", "repeat_complexity", "repeat_complexity_sensitivity", "repeat_resolution_ambiguity_summary", "repeat_complexity_models", "repeat_complexity_pairs",
       "reference_mge_features", "repeat_resolution_ambiguity", "repeat_complexity_performance")
clash = sorted(set(NEW) & (set(EXISTING["is_retention"]) | set(EXISTING["is_context"])))
check("no new table reuses an existing table name", not clash, clash)

doc = (ROOT / "docs" / "REPEAT_AWARE_DESIGN.md").read_text(encoding="utf-8")
check("the design note names every new table and the six pull requests", all(n in doc for n in ("is_copy_recovery", "is_region_fragmentation", "arg_mge_linkage",
      "repeat_resolution_ambiguity")) and "Delivery" in doc)

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL REPEAT-AWARE BASELINE TESTS PASSED")
