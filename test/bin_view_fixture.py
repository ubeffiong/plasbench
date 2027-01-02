#!/usr/bin/env python3
"""
bin_view_fixture.py -- realistic tables of the per-bin biological check, for the tests of the Bins view (python/report_bins_view.py).

  python test/bin_view_fixture.py OUT_DIR     writes benchmark.bin_*.tsv and benchmark.bin_scorecard.provenance.json under OUT_DIR

The tables use the repo's own field lists (python/bin_scorecard.py, bin_scorecard_validation.py, bin_scorecard_calibrate.py), so a column that changes there fails here. The values are
made up but shaped like real ones: blanks mean not measured, statuses are ok/flag/fail/not_measured, the summary is no_flags/review/suspect/not_assessed. Three isolates, three tools: S1 and
S2 have a reference (truth rows), S3 does not. A "<script>" in a contig name is on purpose (escaping).
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python"))
import bin_scorecard as bsc  # noqa: E402
import bin_scorecard_calibrate as cal  # noqa: E402
import bin_scorecard_validation as val  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402

CATEGORY_COLUMNS = {"replicon": "replicon_status", "mobility": "mobility_status", "maintenance": "maintenance_status", "contamination": "contamination_status", "depth": "depth_status", "structure": "structure_status"}


def make(out_dir, seed=7):
    rnd = random.Random(seed)
    os.makedirs(out_dir, exist_ok=True)
    wide, longs, contigs, truth = [], [], [], []
    plan = [("S1", "toolA", ["clean", "merged", "contaminated", "clean"]), ("S1", "toolB", ["clean", "clean", "unmeasured"]), ("S2", "toolA", ["clean", "merged"]), ("S2", "toolC", ["contaminated", "clean", "clean"]),
            ("S3", "toolA", ["clean", "unmeasured"]), ("S3", "toolB", ["clean", "merged", "clean"])]
    for sample, tool, kinds in plan:
        for i, kind in enumerate(kinds):
            bin_id = "bin%d" % i
            n = rnd.randint(2, 5)
            lengths = sorted((rnd.randint(1500, 90000) for _ in range(n)), reverse=True)
            statuses = {c: "ok" for c in CATEGORY_COLUMNS}
            reasons = {c: "" for c in CATEGORY_COLUMNS}
            if kind == "merged":
                statuses.update(replicon="fail", depth="fail")
                reasons.update(replicon="incompatible_replicons", depth="bimodal_depth")
            elif kind == "contaminated":
                statuses.update(contamination="fail", depth="flag")
                reasons.update(contamination="several_distinct_markers", depth="copy_number_far_from_chromosome")
            elif kind == "unmeasured":
                statuses = {c: "not_measured" for c in CATEGORY_COLUMNS}
                reasons = {c: "caller_not_run" for c in CATEGORY_COLUMNS}
            elif rnd.random() < 0.4:
                statuses.update(maintenance="flag")
                reasons.update(maintenance="large_without_maintenance_gene")
            measured = [s for s in statuses.values() if s != "not_measured"]
            summary = "not_assessed" if not measured else "suspect" if "fail" in measured else "review" if "flag" in measured else "no_flags"
            circ = "|".join("%s=%s" % (c, "yes" if (tool == "toolC" and c == "replicon") else "no") for c in CATEGORY_COLUMNS)
            row = {f: "" for f in bsc.WIDE_FIELDS}
            row.update(sample=sample, tool=tool, bin_id=bin_id, n_contigs=str(n), length_bp=str(sum(lengths)), summary=summary, tool_uses_evidence=circ, checks_measured=str(len(measured)))
            for c, col in CATEGORY_COLUMNS.items():
                row[col] = statuses[c]
            if kind != "unmeasured":
                row.update(rep_count="1" if kind != "merged" else "2", rep_names="IncFIB" if kind != "merged" else "IncFIB;IncX3", rep_conflict="yes" if kind == "merged" else "no", mobility_class=rnd.choice(["conjugative", "mobilizable", "non-mobilizable"]),
                           relaxase="MOBF", mpf="MPF_F", orit="yes", size_mobility_mismatch="no", maintenance_genes="parA;ccdB", rrna_hits="1" if kind == "contaminated" else "0", core_marker_hits="3" if kind == "contaminated" else "0",
                           contamination_flag="yes" if kind == "contaminated" else "no", median_cn="%.2f" % rnd.uniform(0.8, 6.0), cn_mad="%.2f" % rnd.uniform(0.05, 0.9), depth_source="reads mapped with minimap2",
                           graph_closed=rnd.choice(["yes", "no"]), discordant_share="%.3f" % rnd.uniform(0, 0.08), low_window_share="%.3f" % rnd.uniform(0, 0.12), gc_difference="%.3f" % rnd.uniform(-0.08, 0.04))
            wide.append(row)
            for c in CATEGORY_COLUMNS:
                longs.append({"sample": sample, "tool": tool, "bin_id": bin_id, "category": c, "check": c if c != "contamination" else "chromosomal_markers", "status": statuses[c], "value": "" if statuses[c] == "not_measured" else "1",
                              "reason": reasons[c], "evidence_source": "mob_typer and abricate", "tool_uses_evidence": "yes" if (tool == "toolC" and c == "replicon") else "no"})
            for j, length in enumerate(lengths):
                name = "%s::NODE_%d_len_%d" % (tool, j + 1, length)
                if sample == "S1" and tool == "toolA" and i == 0 and j == 0:
                    name = "toolA::<script>alert(1)</script>"
                cn = "" if kind == "unmeasured" else "%.2f" % (rnd.uniform(0.9, 1.2) * (4.0 if (kind == "merged" and j % 2) else 1.5))
                contigs.append({"sample": sample, "tool": tool, "bin_id": bin_id, "contig": name, "length_bp": str(length), "depth": "" if not cn else "%.1f" % (float(cn) * 30), "copy_number": cn,
                                "depth_source": "reads mapped with minimap2" if cn else "", "low_mapq_share": "" if not cn else "%.2f" % rnd.uniform(0, 0.6), "is_loci": str(rnd.randint(0, 2)),
                                "rrna_hits": "1" if (kind == "contaminated" and j == 0) else "0", "core_marker_hits": "2" if (kind == "contaminated" and j == 0) else "", "repeat_masked": "yes" if length < 2000 else ""})
            if sample in ("S1", "S2") and kind != "unmeasured":
                truth.append({"sample": sample, "tool": tool, "bin_id": bin_id, "length_bp": str(sum(lengths)), "size_band": "15-50kb" if sum(lengths) < 50000 else "50kb+", "aligned_bp": str(int(sum(lengths) * 0.95)),
                              "chromosome_share": "0.4" if kind == "contaminated" else "0.0", "second_plasmid_share": "0.45" if kind == "merged" else "0.0", "outcome": kind, "marker_labelled_truth": "no"})
    prefix = os.path.join(out_dir, "benchmark")
    features = []
    by_bin = {}
    for c in contigs:
        by_bin.setdefault((c["sample"], c["tool"], c["bin_id"]), []).append(c)
    for (sample, tool, bin_id), cs in sorted(by_bin.items()):
        if sample == "S3":                      # an isolate whose annotation did not run: no feature rows at all (not 'no features')
            continue
        at = 0
        for c in sorted(cs, key=lambda c: (-int(c["length_bp"]), c["contig"])):
            n = int(c["length_bp"])
            for kind, label, source, a, b in (("replicon", "IncFIB", "abricate_replicon", 10, 400), ("insertion_sequence", "IS26", "isescan", 50, 90), ("amr", "blaCTX-M-15", "amrfinderplus", 120, 300)):
                if b < n:
                    features.append({"sample": sample, "tool": tool, "bin_id": bin_id, "contig": c["contig"], "contig_length": n, "contig_offset": at, "feature_type": kind, "label": label,
                                     "source": source, "start": a, "end": b, "strand": "+"})
            at += n
    write_tsv(prefix + ".bin_features.tsv", bsc.FEATURE_FIELDS, features)
    write_tsv(prefix + ".bin_scorecard.tsv", bsc.WIDE_FIELDS, wide)
    write_tsv(prefix + ".bin_checks.tsv", bsc.CHECK_FIELDS, longs)
    write_tsv(prefix + ".bin_scorecard_contigs.tsv", bsc.CONTIG_FIELDS, contigs)
    write_tsv(prefix + ".bin_truth_outcomes.tsv", val.OUTCOME_FIELDS, truth)
    validation = [{"rule": rule, "predicts": pred, "size_band": band, "isolates": "2", "bins": "9", "tp": "3", "fp": "1", "fn": "1", "tn": "4", "sensitivity": sens, "sensitivity_low": lo, "sensitivity_high": hi,
                   "specificity": "0.80", "specificity_low": "0.4", "specificity_high": "0.95", "ppv": "0.75", "ppv_low": "0.3", "ppv_high": "0.95", "truth": "reference alignments", "note": "" if sens else "too few isolates"}
                  for rule, pred, band, sens, lo, hi in (("incompatible_replicons", "merged", "all", "0.75", "0.3", "0.95"), ("contamination", "contaminated", "all", "0.66", "0.2", "0.93"), ("bimodal_depth", "merged", "all", "", "", ""))]
    write_tsv(prefix + ".bin_scorecard_validation.tsv", val.FIELDS, validation)
    whatif = [{"sample": "ALL", "tool": t, "filter": f, "bins": "9", "bins_removed": "3", "aligned_bp_removed": "120000", "precision_before": "0.70", "recall_before": "0.90", "f1_before": "0.79",
               "precision_after": "0.82", "recall_after": "0.84", "f1_after": "0.83", "note": "approximate; pooled over 2 isolates"} for t in ("toolA", "toolB") for f in ("review_and_suspect", "suspect")]
    write_tsv(prefix + ".bin_scorecard_whatif.tsv", val.WHATIF_FIELDS, whatif)
    sweep = [{"parameter": "large_bin_bp", "column": "length_bp", "predicts": "merged", "candidate": str(c), "is_current": "1" if c == 50000 else "0", "isolates": "2", "bins": "9", "tp": "2", "fp": "1", "fn": "1", "tn": "5",
              "sensitivity": "%.2f" % s, "sensitivity_low": "0.1", "sensitivity_high": "0.9", "specificity": "%.2f" % (1 - s / 2.0), "specificity_low": "0.1", "specificity_high": "0.9", "youden_j": "%.2f" % (s / 2.0)}
             for c, s in ((20000, 0.9), (30000, 0.8), (50000, 0.7), (70000, 0.4), (90000, 0.2))]
    write_tsv(prefix + ".bin_scorecard_calibration.tsv", cal.CURVE_FIELDS, sweep)
    proposal = [{"parameter": "large_bin_bp", "column": "length_bp", "predicts": "merged", "current": "50000", "current_j": "0.35", "suggested": "30000", "suggested_j": "0.40", "isolates": "2", "problem_bins": "3", "clean_bins": "6",
                 "status": "proposal_only", "note": "PROPOSAL ONLY: the rules table is not changed."}]
    write_tsv(prefix + ".bin_scorecard_calibration_proposal.tsv", cal.PROPOSAL_FIELDS, proposal)
    with open(prefix + ".bin_scorecard.provenance.json", "w", encoding="utf-8") as handle:
        json.dump({"generated_at": "2026-12-30T00:00:00+00:00", "bins": len(wide), "rules_sha256": "a" * 64, "replicon_compatibility_sha256": "b" * 64, "replicon_cooccurrence_sha256": "c" * 64,
                   "meaning": "Descriptive checks of whether each predicted bin makes biological sense. Not a score.", "components": ["markers", "depth"], "schema_version": 1, "observed_pair_min_plasmids": 20, "observed_pair_min_share": 0.1, "categories": ["replicon", "mobility", "maintenance", "contamination", "depth", "structure"], "summary_values": ["no_flags", "review", "suspect", "not_assessed"],
                   "tool_versions": {"mob_typer": {"status": "ok", "version": "3.1.9", "database": "mob-suite 2023"}, "minimap2": {"version": "2.28"}, "prodigal": {"version": "not installed"}}}, handle, indent=2)
    return wide, longs, contigs, truth


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    w, l, c, t = make(sys.argv[1])
    print("wrote %d bins, %d checks, %d contigs, %d truth rows to %s" % (len(w), len(l), len(c), len(t), sys.argv[1]))
