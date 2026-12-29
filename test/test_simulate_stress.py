#!/usr/bin/env python3
"""simulate_stress.py builds exactly the condition it says (and measures it), and stress_thresholds.py finds where a tool fails. Reads are not simulated here (no InSilicoSeq needed)."""
import csv
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))
import simulate_stress as ss  # noqa: E402
from plasbench import sheetcheck  # noqa: E402
import stress_thresholds as st  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def genome(seed=3):
    rng = random.Random(seed)
    seq = lambda n: "".join(rng.choice("ACGT") for _ in range(n))
    return [("chr1", "chromosome", seq(20000)), ("pBig", "plasmid", seq(6000)), ("pSmall", "plasmid", seq(2000))]


def main():
    records = genome()
    base = ss.build(records, "baseline", 0, 1)
    check("baseline changes nothing", base["records"] == records and base["measured"] == 1.0 and base["chromosomes"] == ["chr1"] and base["plasmids"] == ["pBig", "pSmall"])
    check("the same seed gives the same condition, another seed another", ss.build(records, "similarity", 0.05, 1)["records"] == ss.build(records, "similarity", 0.05, 1)["records"]
          and ss.build(records, "similarity", 0.05, 1)["records"] != ss.build(records, "similarity", 0.05, 2)["records"])

    c = ss.build(records, "copy_number", 4, 1)
    check("copy_number changes only the depth table, by the factor asked", c["records"] == records and c["multipliers"] == {"pBig": 4.0, "pSmall": 4.0} and c["measured"] == 4.0)

    c = ss.build(records, "similarity", 0.05, 1)
    names = [r[0] for r in c["records"]]
    copy = dict((r[0], r[2]) for r in c["records"])["pBig_copy"]
    differ = sum(1 for a, b in zip(copy, dict((r[0], r[2]) for r in records)["pBig"]) if a != b)
    check("similarity adds a second copy of the LARGEST plasmid and truth lists it as a plasmid", "pBig_copy" in names and "pBig_copy" in c["plasmids"] and len(copy) == 6000)
    check("the realised divergence is measured, and is what was counted", abs(c["measured"] - differ / 6000) < 1e-12 and 0.03 < c["measured"] < 0.07, c["measured"])

    c = ss.build(records, "inserted_repeats", 3, 1)
    element_total = sum(len(r[2]) for r in c["records"]) - sum(len(r[2]) for r in records)
    check("inserted_repeats puts 3 copies in each of the 3 replicons", element_total == 3 * 3 * ss.ELEMENT_BP and c["measured"] == 9.0, (element_total, c["measured"]))

    c = ss.build(records, "contamination", 1500, 1)
    big = dict((r[0], r[2]) for r in c["records"])["pBig"]
    check("contamination copies a chromosome stretch into the largest plasmid", len(big) == 7500 and c["measured"] == 1500.0)
    chrom = dict((r[0], r[2]) for r in c["records"])["chr1"]
    check("the stretch really is chromosome sequence", any(big[i:i + 1500] in chrom for i in range(0, 6001, 1)) or any(chrom[j:j + 1500] in big for j in range(0, 18501, 500)))
    check("and the chromosome is unchanged", chrom == records[0][2])

    # mixed_strain: a second strain with its own chromosome, diverged copies of the shared plasmids, and plasmids that stay in one strain
    c = ss.build(records, "mixed_strain", 0.02, 1)
    got = dict((r[0], r[2]) for r in c["records"])
    orig = dict((r[0], r[2]) for r in records)
    check("mixed_strain adds a second chromosome and diverged copies of the largest plasmid only (rank 0, 2, ...)",
          "chr1_strainB" in got and "pBig_strainB" in got and "pSmall_strainB" not in got and c["chromosomes"] == ["chr1", "chr1_strainB"], [r[0] for r in c["records"]])
    differ = sum(1 for a, b in zip(got["chr1_strainB"], orig["chr1"]) if a != b)
    check("the realised chromosome divergence is measured and is what was counted", abs(c["measured"] - differ / len(orig["chr1"])) < 1e-12 and 0.01 < c["measured"] < 0.03, c["measured"])
    check("the first strain is untouched and the note counts shared, first-only and second-only plasmids",
          got["chr1"] == orig["chr1"] and got["pBig"] == orig["pBig"] and "shared (diverged copies) 1" in c["note"] and "first strain only 1" in c["note"] and "second strain only 0" in c["note"], c["note"])
    c = ss.build(records, "mixed_strain", 0.02, 1, donors=[("dX", "", "ACGT" * 500)])
    check("a donor plasmid belongs to the second strain only", any(r[0] == "donor1_dX_strainB" for r in c["records"]) and "donor1_dX_strainB" in c["plasmids"] and "second strain only 1" in c["note"])
    for bad in (0, 0.7, -1):
        try:
            ss.build(records, "mixed_strain", bad, 1)
            check(f"mixed_strain {bad} is refused", False)
        except ValueError:
            check(f"mixed_strain {bad} is refused", True)
    check("the same seed gives the same second strain", ss.build(records, "mixed_strain", 0.02, 1)["records"] == ss.build(records, "mixed_strain", 0.02, 1)["records"])
    check("mixed_strain is harder as the strains get closer", "mixed_strain" in st.LOWER_IS_HARDER)

    # copy_number above 100x, and the depth plan that keeps the read simulator within a cap
    c = ss.build(records, "copy_number", 250, 1)
    check("copy_number above 100 is accepted and exact", c["multipliers"] == {"pBig": 250.0, "pSmall": 250.0} and c["measured"] == 250.0 and c["records"] == records)
    for bad in (0, -3, float("inf"), float("nan")):
        try:
            ss.build(records, "copy_number", bad, 1)
            check(f"copy_number {bad} is refused", False)
        except ValueError:
            check(f"copy_number {bad} is refused", True)
    plan, used, lowered = ss.depth_plan(60.0, {"pBig": 250.0, "pSmall": 250.0}, ["chr1", "pBig", "pSmall"], cap=3000)
    check("a depth over the cap is scaled down by one factor, so the ratio asked for is kept", lowered and max(plan.values()) == 3000.0 and abs(plan["pBig"] / plan["chr1"] - 250.0) < 1e-9 and abs(used - 12.0) < 1e-9, (plan, used))
    plan, used, lowered = ss.depth_plan(60.0, {"pBig": 4.0}, ["chr1", "pBig"], cap=3000)
    check("a depth under the cap is left alone", not lowered and plan == {"chr1": 60.0, "pBig": 240.0} and used == 60.0, plan)

    c = ss.build(records, "plasmid_count", 1, 1)
    check("fewer plasmids keeps the largest", [r[0] for r in c["records"]] == ["chr1", "pBig"] and c["measured"] == 1.0)
    donors = [("dX", "", "ACGT" * 500), ("dY", "", "TTGA" * 300)]
    c = ss.build(records, "plasmid_count", 4, 1, donors=donors)
    check("more plasmids come from the donors, named so", c["measured"] == 4.0 and any(r[0].startswith("donor1_") for r in c["records"]))
    try:
        ss.build(records, "plasmid_count", 6, 1, donors=donors)
        check("too few donors is an error", False)
    except ValueError:
        check("too few donors is an error", True)
    try:
        ss.build(records, "nonsense", 1, 1)
        check("an unknown knob is an error", False)
    except ValueError:
        check("an unknown knob is an error", True)

    check("truth rows follow the records", ss.truth_rows(ss.build(records, "similarity", 0.01, 1))[0] == ("chr1", "CHROMOSOME", 20000))
    check("a truth table overrides the longest-record rule", ss.classify(records, {"chr1": "PLASMID", "pBig": "CHROMOSOME", "pSmall": "PLASMID"}) == (["pBig"], ["chr1", "pSmall"]), ss.classify(records, {"chr1": "PLASMID", "pBig": "CHROMOSOME", "pSmall": "PLASMID"}))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ss.write_fasta(tmp / "ref.fna", records)
        for knob, values in (("similarity", "0.01,0.1"),):
            code = ss.main(["--reference", str(tmp / "ref.fna"), "--base", "g1", "--organism", "Escherichia coli", "--out-dir", str(tmp / "out"), "--knob", knob, "--values", values,
                            "--replicates", "2", "--seed", "1", "--no-reads"])
        manifest = list(csv.DictReader(open(tmp / "out" / "stress_manifest.tsv", encoding="utf-8"), delimiter="\t"))
        sheet = list(csv.DictReader(open(tmp / "out" / "stress_samples.tsv", encoding="utf-8"), delimiter="\t"))
        check("baseline plus two values, two replicates each, make 6 isolates", code == 0 and len(manifest) == 6 and len(sheet) == 6, len(manifest))
        check("every isolate is a simulated, local isolate of one study per genome", all(r["truth_source"] == "simulated" and r["assembly_accession"] == "LOCAL" and r["source_study"] == "stress:g1" for r in sheet))
        # the pipeline runs these with --local-inputs: that path skips the curated-cohort checks only for a sheet with none of the curated columns (other than organism),
        # and needs each sample's reference and truth.tsv staged; its reads are named <sra_run>_1/2.fastq.gz, so sra_run must be the sample id
        check("the sheet is one the --local-inputs path accepts", not (set(sheet[0]) & set(sheetcheck.CURATED_COLUMNS) - {"organism"}) and list(sheet[0])[:3] == ["sample_id", "assembly_accession", "sra_run"]
              and all(r["sra_run"] == r["sample_id"] for r in sheet), list(sheet[0]))
        check("each has a reference, a truth table and a record of what was done", all((tmp / "out" / r["sample_id"] / f).is_file() for r in sheet for f in ("reference.fna", "truth.tsv", "stress.json")))
        check("the manifest says what was asked and what was measured", {m["requested"] for m in manifest} == {"", "0.01", "0.1"} and all(m["measured"] for m in manifest))
        ss.main(["--reference", str(tmp / "ref.fna"), "--base", "g1", "--out-dir", str(tmp / "out"), "--knob", "similarity", "--values", "0.01,0.1", "--replicates", "2", "--seed", "1", "--no-reads"])
        check("running again does not duplicate rows", len(list(csv.DictReader(open(tmp / "out" / "stress_manifest.tsv", encoding="utf-8"), delimiter="\t"))) == 6)

    manifest, scores = [], {}
    for g in range(6):
        for knob, value, f1 in (("baseline", "", 0.9), ("similarity", "0.1", 0.88), ("similarity", "0.05", 0.60), ("similarity", "0.01", 0.45), ("copy_number", "4", 0.9), ("copy_number", "1", 0.85), ("copy_number", "0.25", 0.3)):
            sample = f"s{g}_{knob}_{value}"
            manifest.append({"sample": sample, "base": f"g{g}", "knob": knob, "requested": value})
            scores[sample] = f1
    rows = st.build({("short_read", "tool"): scores}, manifest, 0.8)
    thresholds = {r["knob"]: r for r in rows if r["row_type"] == "threshold"}
    check("similarity is scanned from the most diverged copy down: 0.05 is the first below 80 percent of the baseline", thresholds["similarity"]["threshold"] == "0.05" and thresholds["similarity"]["status"] == "threshold", thresholds["similarity"])
    check("copy_number is scanned from high to low: 0.25 is the first below the level", thresholds["copy_number"]["threshold"] == "0.25", thresholds["copy_number"])
    points = [r for r in rows if r["row_type"] == "point" and r["knob"] == "similarity"]
    check("a point has an interval with 6 genomes", all(p["ci_low"] != "" for p in points) and points[0]["genomes"] == 6)
    check("no value below the level is `not_reached`", st.build({("t", "x"): {s: 0.9 for s in scores}}, manifest, 0.8)[-1]["status"] in ("not_reached",))
    check("no baseline is said, not guessed", {r["status"] for r in st.build({("t", "x"): {"s0_similarity_0.1": 0.5}}, manifest, 0.8) if r["row_type"] == "threshold"} == {"no_baseline"})
    zero = st.build({("t", "x"): {s: 0.0 for s in scores}}, manifest, 0.8)
    check("a baseline that scored exactly 0 is `baseline_zero` on points and thresholds alike, not `no_baseline`",
          {r["status"] for r in zero if r["row_type"] == "threshold"} == {"baseline_zero"} and "no_baseline" not in {r["status"] for r in zero}, {r["status"] for r in zero})

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "scores.tsv").write_text("sample\ttool\tanalysis_track\tf1\tlw_bin_f1\nb\tbinner\tshort_read\t0.1\t0.9\n", encoding="utf-8")
        (tmp / "benchmark.leaderboard.tsv").write_text("analysis_track\ttool\ttask\tranking_metric\nshort_read\tbinner\tbinning_reconstruction\tlw_bin_f1\n", encoding="utf-8")
        (tmp / "tool_status.tsv").write_text("sample\ttool\tstatus\nb\tbinner\tcompleted\ns\tbinner\tfailed\n", encoding="utf-8")
        (tmp / "manifest.tsv").write_text("sample\tbase\tknob\trequested\nb\tg\tbaseline\t\ns\tg\tsimilarity\t0.01\n", encoding="utf-8")
        st.main(["--scores", str(tmp / "scores.tsv"), "--manifest", str(tmp / "manifest.tsv"), "--out-prefix", str(tmp / "benchmark")])
        out = list(csv.DictReader(open(tmp / "benchmark.stress_thresholds.tsv", encoding="utf-8"), delimiter="\t"))
        check("the documented command reads each tool on its ranking metric and scores a failed run 0",
              [(r["row_type"], r["metric"], r["baseline_mean"], r["threshold"]) for r in out] == [("point", "lw_bin_f1", "0.9000", ""), ("threshold", "lw_bin_f1", "0.9000", "0.01")], out)

    sheet_py = (ROOT / "python" / "headline_design.py").read_text(encoding="utf-8")
    check("the headline design refuses simulated isolates", 'sample in self.simulated' in sheet_py)


main()
if FAILURES:
    print("STRESS SIMULATION TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL STRESS SIMULATION TESTS PASSED")
