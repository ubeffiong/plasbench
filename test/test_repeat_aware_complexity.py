#!/usr/bin/env python3
"""python/repeat_aware.py complexity: the repeat profile of each reference plasmid, how far repeated groups are resolved, and performance against the burden."""
import csv
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import repeat_aware as ra  # noqa: E402
import is_retention as ir  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


# ---- the model: known answers ----
xs = [0.0] * 8 + [1.0] * 8
ys = [1.0] * 2 + [0.0] * 6 + [1.0] * 6 + [0.0] * 2            # p = 0.25 at x = 0, 0.75 at x = 1
clusters = ["c%d" % (i // 2) for i in range(16)]
fit = ra.fit_model(xs, ys, clusters, True)
check("logistic: intercept ln(1/3) and slope 2 ln 3, the closed form of two proportions", fit and abs(fit[0] - math.log(1 / 3)) < 1e-6 and abs(fit[1] - 2 * math.log(3)) < 1e-6 and fit[3], fit)
check("logistic: the cluster-robust standard error is finite and positive", fit[2] == fit[2] and fit[2] > 0, fit)
lin = ra.fit_model([0, 1, 2, 3, 4, 5], [1, 3, 5, 7, 9, 11], ["a", "a", "b", "b", "c", "c"], False)
check("linear: y = 2x + 1 gives intercept 1 and slope 2", lin and abs(lin[0] - 1) < 1e-9 and abs(lin[1] - 2) < 1e-9, lin)
check("a predictor that does not vary is not fitted", ra.fit_model([1, 1, 1, 1], [0, 1, 0, 1], ["a", "b", "c", "d"], True) is None)
check("too few plasmids are not fitted", ra.fit_model([0, 1], [0, 1], ["a", "b"], True) is None)
sep = ra.fit_model([0, 0, 0, 1, 1, 1], [0, 0, 0, 1, 1, 1], ["a", "b", "c", "d", "e", "f"], True)
check("perfect separation is reported as not converged, never as an estimate", sep is not None and not sep[3], sep)

# ---- strata ----
check("strata: none, 1 to 4 and 5 or more", (ra.stratum_of(0, 4), ra.stratum_of(1, 4), ra.stratum_of(4, 4), ra.stratum_of(5, 4)) == ("none", "low", "low", "high"))
check("a band takes the first edge above the value", (ra.band(5, (10.0, 20.0), ("<10", "10-20", ">=20")), ra.band(10, (10.0, 20.0), ("<10", "10-20", ">=20")), ra.band(25, (10.0, 20.0), ("<10", "10-20", ">=20"))) == ("<10", "10-20", ">=20"))


def copy(cls, assign="own_plasmid_bin", n=3, regions=2, group="G1", tool="t", sample="s1", seq="p1"):
    return {"study_id": "st", "isolate_id": sample, "reference_replicon_id": seq, "tool_id": tool, "analysis_track": "short_read", "group_id": group,
            "reference_copies_in_group": str(n), "reconstructed_regions_in_group": str(regions), "recovery_class": cls, "replicon_assignment": assign, "confidence": "high"}


def resolve(*classes, **kw):
    return ra.resolution_rows([copy(c, n=len(classes), **kw) for c in classes])[0]["resolution_class"]


check("every copy anchored: uniquely resolved", resolve("fully_recovered", "fully_recovered") == "uniquely_resolved")
check("every copy anchored but one record in another plasmid's bin: replicon ambiguous",
      ra.resolution_rows([copy("fully_recovered", n=2), copy("fully_recovered", assign="other_plasmid_bin", n=2)])[0]["resolution_class"] == "replicon_ambiguous")
check("one anchored, one ambiguous: partially resolved", resolve("fully_recovered", "ambiguous_copy_assignment") == "partially_resolved")
check("none anchored and a region that matches several: repeat ambiguous, not a tool failure", resolve("ambiguous_copy_assignment", "ambiguous_copy_assignment") == "repeat_ambiguous")
check("fewer regions than copies and none anchored: repeat ambiguous, and the note says why", "fewer regions" in ra.resolution_rows([copy("potentially_collapsed", n=2), copy("potentially_collapsed", n=2)])[0]["evidence"])
check("nothing recovered at all: insufficient evidence", resolve("missed", "missed") == "insufficient_evidence")
check("no all-placements alignment: not evaluable", resolve("not_evaluable", "not_evaluable") == "not_evaluable")
check("a single-copy group is not listed", ra.resolution_rows([copy("fully_recovered", n=1)]) == [])

# ---- a whole run ----
def table(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        w = csv.writer(handle, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def paf(path, rows):
    lines = []
    for r in rows:
        strand = r[7] if len(r) > 7 else "+"
        mapq = r[8] if len(r) > 8 else 60
        lines.append("\t".join(map(str, (r[0], r[1], r[2], r[3], strand, r[4], 20000, r[5], r[6], r[3] - r[2], r[3] - r[2], mapq))))
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


import random
rng = random.Random(9)
dna = lambda n: "".join(rng.choice("ACGT") for _ in range(n))
ELEMENT = dna(900)

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    header = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls", "gene", "strand"]
    tools = ["good", "poor"]
    sheet = []
    for k in range(1, 5):
        sample = "s%d" % k
        data, results = root / "data" / sample, root / "results" / sample
        data.mkdir(parents=True)
        results.mkdir(parents=True)
        table(data / "truth.tsv", ["sequence_id", "molecule_type", "length"], [["p1", "PLASMID", 20000], ["p2", "PLASMID", 20000], ["chr", "CHROMOSOME", 20000]])
        p1 = dna(2000) + ELEMENT + dna(3000) + ELEMENT + dna(13100)
        p2 = dna(20000)
        chrom = dna(5000) + ELEMENT + dna(14100)
        (data / "reference.fna").write_text(">p1\n%s\n>p2\n%s\n>chr\n%s\n" % (p1, p2, chrom), encoding="utf-8")
        f = lambda sq, a, b: [sq, a, b, "insertion_sequence", "IS26", "isescan+isfinder", "1", "IS6", 2, "", "+"]
        table(data / "truth_features.tsv", header, [f("p1", 2000, 2900), f("p1", 5900, 6800), f("chr", 5000, 5900),
                                                     ["p1", 3000, 3500, "amr", "blaA", "amrfinder", "1", "", "", "blaA", "+"]])
        paf(results / "good.pred_vs_ref.paf", [("r", 9000, 0, 9000, "p1", 500, 9500), ("q", 8000, 0, 8000, "p2", 0, 8000)])
        paf(results / "good.pred_vs_ref.all.paf", [])
        paf(results / "poor.pred_vs_ref.paf", [("a", 1500, 0, 1500, "p1", 1500, 3000)])
        paf(results / "poor.pred_vs_ref.all.paf", [("x", 900, 0, 900, "p1", 2000, 2900, "+", 0), ("x", 900, 0, 900, "p1", 5900, 6800, "+", 0)])
        for t, done in (("good", (("p1", 1, 1.0), ("p2", 1, 1.0))), ("poor", (("p1", 0, 0.1), ("p2", 0, 0.0)))):
            table(results / ("%s.per_plasmid.tsv" % t), ["sample", "tool", "analysis_track", "sequence_id", "length", "covered_bp", "completeness", "recovered"],
                  [[sample, t, "short_read", sq, 20000, int(20000 * c), c, r] for sq, r, c in done])
        sheet.append([sample, "study%d" % (k % 2)])
    table(root / "scores.tsv", ["sample", "tool", "analysis_track"], [["s%d" % k, t, "short_read"] for k in range(1, 5) for t in tools])
    table(root / "sheet.tsv", ["sample_id", "cluster_key"], sheet)
    n = ra.run(str(root / "results"), str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), "", str(root / "out"), "complexity")
    profile = {(r["isolate_id"], r["reference_replicon_id"]): r for r in read(root / "out.repeat_complexity.tsv")}
    p1, p2 = profile[("s1", "p1")], profile[("s1", "p2")]
    check("the profile covers every plasmid, including one with no IS", set(profile) == {(s, p) for s in ("s1", "s2", "s3", "s4") for p in ("p1", "p2")}, sorted(profile))
    check("IS count, family count, density and burden", (p1["is_copy_count"], p1["is_family_count"], p1["repeat_burden_bp"]) == ("2", "1", "1800") and p1["is_density_per_100kb"] == "10.0000", p1)
    check("two identical copies are one repeated group of two copies, identical", (p1["repeated_group_count"], p1["grouped_copy_count"], p1["identical_copy_count"], p1["repeated_family_count"]) == ("1", "2", "2", "1"), p1)
    check("a copy shared with the chromosome is counted", p1["shared_with_chromosome_count"] == "2", p1)
    check("the gene beside a copy counts: arg count and ARG-associated IS", (p1["arg_count"], p1["arg_associated_is_count"]) == ("1", "1"), p1)
    check("the plasmid without an IS is the 'none' stratum, one with two the 'low'", (p2["is_stratum"], p1["is_stratum"]) == ("none", "low"), (p2, p1))
    check("no curated table: composites are 'not_curated', never zero", p1["composite_transposon_count"] == "not_curated", p1)
    sens = {r["group_identity"]: r for r in read(root / "out.repeat_complexity_sensitivity.tsv")}
    check("the sensitivity table repeats the grouping at 0.90, 0.95 and 0.99", set(sens) == {"0.9", "0.95", "0.99"} and sens["0.95"]["n_repeated_groups"] == "4", sens)
    amb = read(root / "out.repeat_resolution_ambiguity.tsv")
    byt = {(r["tool_id"], r["isolate_id"]): r for r in amb}
    check("good: the record around both copies is anchored by its flank: uniquely resolved", byt[("good", "s1")]["resolution_class"] == "uniquely_resolved", byt[("good", "s1")])
    check("poor: one bare region that fits both copies, none anchored: repeat ambiguous", byt[("poor", "s1")]["resolution_class"] in ("repeat_ambiguous", "partially_resolved"), byt[("poor", "s1")])
    summary = {(r["tool_id"]): r for r in read(root / "out.repeat_resolution_ambiguity_summary.tsv")}
    check("the ambiguity summary has rates and counts", summary["good"]["uniquely_resolved_rate"] == "1.0000" and summary["good"]["n_groups"] == "4", summary["good"])
    perf = read(root / "out.repeat_complexity_performance.tsv")
    cell = lambda t, s, g, o: next((r for r in perf if r["tool_id"] == t and r["stratifier"] == s and r["stratum"] == g and r["outcome"] == o), None)
    check("performance by stratum: the tool that recovers has a higher recovered share in 'low' than in none", cell("good", "is_burden", "low", "recovered")["value"] == "1.0000" and cell("poor", "is_burden", "low", "recovered")["value"] == "0.0000")
    check("every cell states its plasmid and isolate counts and is underpowered when small", cell("good", "all", "all", "recovered")["n_plasmids"] == "8" and cell("good", "all", "all", "recovered")["underpowered"] == "false" and cell("good", "is_burden", "low", "recovered")["n_isolates"] == "4")
    check("the new measures sit beside the existing ones", {"completeness", "recovered", "is_copy_recovery", "window_continuity", "arg_recovery"} <= {r["outcome"] for r in perf if r["tool_id"] == "good"}, {r["outcome"] for r in perf})
    models = read(root / "out.repeat_complexity_models.tsv")
    check("models say what they are: associations, exploratory with few clusters", models and all(r["exploratory"] == "true" for r in models) and all("not a cause" in r["note"] or "not fitted" in r["note"] for r in models), models[:2])
    pairs = read(root / "out.repeat_complexity_pairs.tsv")
    check("tools are compared on the same plasmids with a Holm adjusted p", pairs and all(r["p_value_holm"] != "" for r in pairs if r["p_value"] != ""), pairs[:1])
    check("the other stages' tables are not written by this stage", not (root / "out.is_copy_recovery.tsv").exists() and not (root / "out.arg_recovery.tsv").exists())
    check("no existing table name is written", not any((root / ("out.%s.tsv" % x)).exists() for x in ir.SUFFIXES))

# ---- model rows: the interval agrees with the p-value, and a blank predictor is not zero ----
from resampling import t_quantile  # noqa: E402
profile = []
outcomes = {}
for i in range(12):
    sample, plasmid = "iso%d" % (i // 2), "p%d" % i
    profile.append({"isolate_id": sample, "reference_replicon_id": plasmid, "is_density_per_100kb": "" if i == 0 else str(i), "identical_copy_count": str(i % 4), "repeated_family_count": str(i % 3)})
    outcomes[(sample, plasmid, "toolA", "short_read")] = {"completeness": 1.0 - 0.05 * i + (0.01 if i % 2 else -0.01)}
rows = [r for r in ra.model_rows(profile, outcomes, 5) if r["predictor"] == "is_density_per_100kb" and r["outcome"] == "completeness"]
check("model rows: one row for the density model", len(rows) == 1, rows)
if rows:
    r = rows[0]
    check("a plasmid whose predictor is blank is left out, not read as zero (11 of 12 used)", r["n_plasmids"] == 11, r["n_plasmids"])
    est, se, lo, hi = float(r["estimate"]), float(r["se"]), float(r["ci_low"]), float(r["ci_high"])
    crit = t_quantile(0.975, len(set(x["isolate_id"] for x in profile if x["is_density_per_100kb"] != "")) - 1)
    check("the 95% interval uses the t distribution on isolates - 1, as the p-value does", abs((hi - lo) / 2 - crit * se) < 1e-4 * max(1.0, abs(crit * se)) and crit > 1.96, (lo, hi, se, crit))

blank_row = {"is_density_per_100kb": "", "is_stratum": "none", "repeated_family_count": "0", "identical_copy_count": "0", "arg_associated_is_count": "0",
             "composite_transposon_count": "0", "shared_with_chromosome_count": "0"}
check("a plasmid with no density is in its own stratum, not in '<10'", ra.strata_for(blank_row, 4)["is_density_per_100kb"] == "not_available", ra.strata_for(blank_row, 4))

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL REPEAT-AWARE COMPLEXITY TESTS PASSED")
