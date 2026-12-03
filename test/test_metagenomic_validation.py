#!/usr/bin/env python3
"""Scientific validation of the metagenomic scorer: known-answer ground-truth cases, an independent brute-force oracle for the metrics, the
false-positive rate of the paired test, and the experiment tools (stress designs, consensus, replay, combine, scaling)."""
import csv
import json
import math
import random
import sys
import tempfile
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import meta_experiments  # noqa: E402
import meta_insight  # noqa: E402
import metagenomics  # noqa: E402
from meta_common import validate_prediction, write_tsv  # noqa: E402
from meta_score import score_classification, score_prediction  # noqa: E402


def truth_of(spec):
    """{contig: (plasmid names or genome, class, length)}"""
    return {c: {"contig_id": c, "truth_bin_id": b, "biological_class": k, "length": str(n)} for c, (b, k, n) in spec.items()}


def bins(*pairs):
    return [{"predicted_bin_id": b, "contig_id": c, "graph_path": "", "orientation": "?", "path_confidence": "1", "ambiguity_status": "resolved"}
            for b, c in pairs]


BASE = truth_of({"a1": ("pA", "plasmid", 6000), "a2": ("pA", "plasmid", 4000), "b1": ("pB", "plasmid", 3000), "chr": ("g", "chromosome", 50000)})


def known_cases():
    def run(*pairs, truth=BASE):
        return score_prediction(bins(*pairs), truth, "s", "t")

    _, s, p = run(("x", "a1"), ("x", "a2"), ("y", "b1"))                                            # complete recovery
    assert (s["bin_f1"], s["bp_f1"], s["nc_plasmids"], s["plaseval_dissimilarity"]) == (1.0, 1.0, 2, 0), s
    _, s, p = run(("x", "a1"))                                                                        # partial
    assert s["bp_recall"] == round(6000 / 13000, 6) and {r["truth_plasmid_id"]: r["quality_tier"] for r in p} == {"pA": "medium_quality", "pB": "missed"}
    _, s, _ = run(("x", "a1"), ("z", "a2"), ("y", "b1"))                                              # fragmented
    # PlasEval's costs name the repair: fragments must be merged (merge_cost), a mixed bin must be split (split_cost)
    assert s["split_truth_bins"] == 1 and s["merge_predicted_bins"] == 0 and s["merge_cost"] > 0 and s["split_cost"] == 0, s
    _, s, _ = run(("x", "a1"), ("x", "a2"), ("x", "b1"))                                              # two plasmids merged
    assert s["merge_predicted_bins"] == 1 and s["split_truth_bins"] == 0 and s["matched_bins"] == 1 and s["split_cost"] > 0 and s["merge_cost"] == 0
    _, s, _ = run(("x", "chr"))                                                                       # chromosome called plasmid
    assert s["bin_precision"] == 0 and s["chromosome_contamination_fraction"] == 1 and s["false_positive_contig_rate"] == 1
    _, s, p = run(("x", "b1"), ("x", "a2"))                                                           # wrong assignment: bin matched to the larger share
    assert {r["truth_plasmid_id"]: r["matched_bin_id"] for r in p} == {"pA": "x", "pB": "unmatched"} and s["bp_precision"] == round(4000 / 7000, 6)
    _, s, _ = run(("x", "novel_contig"), ("x", "a1"))                                                  # sequence outside the truth counts against precision
    assert s["bin_precision"] == 0.5 and s["length_basis"] == "unavailable" and s["bp_f1"] == ""
    ambiguous = dict(BASE, u={"contig_id": "u", "truth_bin_id": "", "biological_class": "unknown", "length": "1000"})
    _, s, _ = run(("x", "u"), truth=ambiguous)                                                        # ambiguous: not chromosome contamination
    assert s["chromosome_contamination_fraction"] == 0 and s["false_positive_contig_rate"] == 0


def oracle():
    """ARI by counting every pair, NMI, MCC and average precision from their textbook definitions, on random fixtures."""
    for seed in range(25):
        rng = random.Random(seed)
        n = rng.randrange(8, 30)
        truth = truth_of({f"c{i}": (f"p{rng.randrange(4)}", "plasmid", 1) for i in range(n)})          # length 1: bp weighting = counting
        assigned = {f"c{i}": f"b{rng.randrange(5)}" for i in range(n) if rng.random() < 0.85}
        _, s, _ = score_prediction(bins(*[(b, c) for c, b in assigned.items()]), truth, "s", "t")
        if len(assigned) >= 2:
            both = a_only = b_only = neither = 0
            for x, y in combinations(sorted(assigned), 2):
                same_bin, same_truth = assigned[x] == assigned[y], truth[x]["truth_bin_id"] == truth[y]["truth_bin_id"]
                both += same_bin and same_truth
                a_only += same_bin and not same_truth
                b_only += same_truth and not same_bin
                neither += not same_bin and not same_truth
            total = both + a_only + b_only + neither
            expected = (both + a_only) * (both + b_only) / total
            maximum = ((both + a_only) + (both + b_only)) / 2
            ari = (both - expected) / (maximum - expected) if maximum != expected else 1.0
            assert math.isclose(s["ari_bp"], ari, abs_tol=2e-6), (seed, s["ari_bp"], ari)
            m = len(assigned)
            joint = {}
            for c, b in assigned.items():
                joint[b, truth[c]["truth_bin_id"]] = joint.get((b, truth[c]["truth_bin_id"]), 0) + 1
            bx = {b: sum(v for (k, _), v in joint.items() if k == b) for b, _ in joint}
            gy = {g: sum(v for (_, k), v in joint.items() if k == g) for _, g in joint}
            hb = -sum(v / m * math.log(v / m) for v in bx.values())
            hg = -sum(v / m * math.log(v / m) for v in gy.values())
            mi = sum(v / m * math.log(v / m / (bx[b] / m * gy[g] / m)) for (b, g), v in joint.items())
            nmi = mi / ((hb + hg) / 2) if hb + hg else 1.0
            assert math.isclose(s["nmi_bp"], nmi, abs_tol=2e-6), (seed, s["nmi_bp"], nmi)

        classes = {f"c{i}": rng.choice(["plasmid", "chromosome"]) for i in range(n)}
        classes["c0"], classes["c1"] = "plasmid", "chromosome"
        ctruth = truth_of({c: ("p" if k == "plasmid" else "g", k, 100) for c, k in classes.items()})
        calls = [{"contig_id": c, "predicted_class": rng.choice(["plasmid", "chromosome"]), "uncertainty_status": "resolved",
                  "plasmid_probability": str(rng.choice([0.1, 0.4, 0.4, 0.8, 0.9])), "supported_classes": "plasmid|chromosome"} for c in classes]
        r = score_classification(calls, ctruth, "s", "t")
        tp = sum(x["predicted_class"] == "plasmid" and classes[x["contig_id"]] == "plasmid" for x in calls)
        fp = sum(x["predicted_class"] == "plasmid" and classes[x["contig_id"]] != "plasmid" for x in calls)
        fn = sum(k == "plasmid" for k in classes.values()) - tp
        tn = n - tp - fp - fn
        denominator = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
        if denominator:
            assert math.isclose(r["plasmid_mcc"], (tp * tn - fp * fn) / denominator, abs_tol=2e-6)
        if tp + fp:
            assert math.isclose(r["plasmid_precision"], tp / (tp + fp), abs_tol=2e-6)
        positives = tp + fn
        area, previous = 0.0, 0.0
        for threshold in sorted({float(x["plasmid_probability"]) for x in calls}, reverse=True):
            above = [x for x in calls if float(x["plasmid_probability"]) >= threshold]
            hit = sum(classes[x["contig_id"]] == "plasmid" for x in above)
            area += (hit / positives - previous) * hit / len(above)
            previous = hit / positives
        assert math.isclose(r["plasmid_auprc"], area, abs_tol=2e-6), (seed, r["plasmid_auprc"], area)


def statistics_behaviour():
    """The paired test must not call noise significant more often than its level, with communities as the unit; effect sizes are hand-checked."""
    import resampling
    rng = random.Random(5)
    trials = 300
    hits = sum(resampling.paired_permutation_pvalue([rng.gauss(0, 0.1) for _ in range(8)], groups=list(range(8))) < 0.05 for _ in range(trials))
    assert hits / trials < 0.09, hits / trials
    # the same eight communities repeated from one reference cluster are one unit: no test at all
    assert resampling.paired_permutation_pvalue([0.2] * 8, groups=["same"] * 8) is None
    got = meta_insight.effect_sizes([0.2, 0.4, -0.1, 0.0])
    assert (got["wins_a"], got["wins_b"], got["ties"], got["median_difference"]) == (2, 1, 1, 0.1), got
    assert got["rank_biserial"] == round((2 + 3 - 1) / 6, 6) and got["leave_one_out_low"] == round(0.1 / 3, 6), got
    assert meta_insight.evidence_strength(1, "synthetic").startswith("anecdotal") and "simulated only" in meta_insight.evidence_strength(9, "synthetic")
    assert meta_insight.tier("mock") == "mock_community" and meta_insight.tier("long_read_validated") == "long_read_validated"
    assert abs(meta_experiments.spearman([1, 2, 3], [10, 20, 30]) - 1.0) < 1e-12 and meta_experiments.spearman([1, 2], [1, 2]) is None


def experiments(tmp):
    # stress designs change one factor only
    (tmp / "g.fasta").write_text(">c\n" + "ACGT" * 3000 + "\n", encoding="utf-8")
    (tmp / "p.fasta").write_text(">p\n" + "TTGCA" * 500 + "\n", encoding="utf-8")
    (tmp / "base.tsv").write_text("replicon_id\tfasta\tbiological_class\tgenome_id\tcopy_number\nc\tg.fasta\tchromosome\tg1\t1\np\tp.fasta\tplasmid\tg1\t3\n",
                                  encoding="utf-8")
    made = meta_experiments.stress_design(tmp / "base.tsv", "depth", tmp / "design", seeds=2)
    assert len(made) == 8
    tables = {(f / "replicons.tsv").read_text(encoding="utf-8") for f in made}
    assert len(tables) == 1, "a depth experiment must not change the replicons"
    assert "--depth 60" in (tmp / "design" / "depth-60" / "seed1" / "run.sh").read_text(encoding="utf-8")
    negative = meta_experiments.stress_design(tmp / "base.tsv", "negative_control", tmp / "neg")
    assert "plasmid\t" not in (negative[0] / "replicons.tsv").read_text(encoding="utf-8")
    for name, row in meta_experiments.scenarios().items():
        assert row["question"].endswith("?") or row["question"].endswith("."), name

    # consensus: two of three agree
    header = ["predicted_bin_id", "contig_id", "graph_path", "orientation", "path_confidence", "plasmid_score", "ambiguity_status", "source_tool"]
    for tool, pairs in (("a", [("x", "1"), ("x", "2")]), ("b", [("y", "1"), ("y", "2"), ("y", "3")]), ("c", [("z", "3"), ("w", "9")])):
        write_tsv(tmp / "pred" / tool / "s.bins.tsv", [dict(zip(header, [b, c, "", "?", 1, 1, "resolved", tool])) for b, c in pairs], header)
    assert meta_experiments.consensus(tmp / "pred", ["a", "b", "c"], "s", "agree", 2) == 2
    rows = validate_prediction(tmp / "pred" / "agree" / "s.bins.tsv")
    groups = {}
    for row in rows:
        groups.setdefault(row["predicted_bin_id"], set()).add(row["contig_id"])
    assert sorted(map(sorted, groups.values())) == [["1", "2"], ["3"]], groups
    try:
        meta_experiments.consensus(tmp / "pred", ["a", "missing"], "s", "n", 1)
    except ValueError as exc:
        assert "hide its failure" in str(exc)
    else:
        raise AssertionError("a consensus must not skip a tool that did not report")

    # replay reproduces, then notices a changed input
    (tmp / "truth.tsv").write_text("contig_id\ttruth_bin_id\tbiological_class\n1\tp\tplasmid\n2\tp\tplasmid\n3\tg\tchromosome\n9\tg\tchromosome\n", encoding="utf-8")
    (tmp / "sheet.tsv").write_text("community_id\tsample_id\tinformation_regime\ttruth_status\ttruth_contigs_tsv\ns\ts\tsingle_sample\tsynthetic\ttruth.tsv\n",
                                   encoding="utf-8")
    assert metagenomics.run_score(tmp / "sheet.tsv", tmp / "pred", tmp / "run") == 0
    report = meta_experiments.replay(tmp / "run", tmp / "again", metagenomics.run_score)
    assert report["status"] == "reproduced" and report["results_different"] == 0, report
    with (tmp / "truth.tsv").open("a", encoding="utf-8") as handle:
        handle.write("10\tg\tchromosome\n")
    report = meta_experiments.replay(tmp / "run", tmp / "later", metagenomics.run_score)
    assert not report["exact_inputs"] and report["status"] != "reproduced" and report["inputs_changed"], report

    done = meta_experiments.combine([tmp / "run", tmp / "again"], tmp / "combined")
    with (tmp / "combined" / "rank_consistency.tsv").open(encoding="utf-8") as handle:
        consistency = list(csv.DictReader(handle, delimiter="\t"))
    assert done["datasets"] == 2 and consistency[0]["shared_tools"] == "4", consistency
    with (tmp / "run" / "metagenomics.tool_profiles.tsv").open(encoding="utf-8") as handle:
        profile = list(csv.DictReader(handle, delimiter="\t"))
    assert {"detection", "reliability"} <= {r["dimension"] for r in profile} and all(r["evidence"] for r in profile)
    assert "reconstruction" not in {r["dimension"] for r in profile}, "no contig lengths here, so no bp dimension"
    assert not any("score" == r["dimension"] for r in profile), "no combined score"
    rows = meta_experiments.scaling([200, 2000], tmp / "scaling.tsv")
    assert len(rows) == 4 and all(r["seconds"] >= 0 and r["peak_python_mb"] > 0 for r in rows)


def registries():
    """Every dataset says what its evidence and licence are; every workflow tool exists."""
    from meta_common import read_tsv
    for row in read_tsv(ROOT / "config" / "metagenomic_datasets.tsv"):
        assert row["evidence_tier"] in meta_insight.EVIDENCE_TIERS and row["licence"] and row["provenance"] and row["status"], row
    sys.path.insert(0, str(ROOT))
    from plasbench import cli_meta
    for row in read_tsv(ROOT / "config" / "metagenomic_workflows.tsv"):
        assert row["implemented_as"] in cli_meta.TOOLS or row["implemented_as"] == "meta consensus", row
    cards = (ROOT / "docs" / "METAGENOMIC_VALIDATION.md").read_text(encoding="utf-8")
    from meta_common import standards
    for name, entry in standards().items():
        if entry["kind"] == "metric":
            assert f"| `{name}` |" in cards, f"{name} has no metric card in docs/METAGENOMIC_VALIDATION.md"


def main():
    known_cases()
    oracle()
    statistics_behaviour()
    with tempfile.TemporaryDirectory() as temporary:
        experiments(Path(temporary))
    registries()
    print("METAGENOMIC VALIDATION TEST PASSED")


if __name__ == "__main__":
    main()
