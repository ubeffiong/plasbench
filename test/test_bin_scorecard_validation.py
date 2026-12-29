#!/usr/bin/env python3
"""bin_scorecard_validation.py: the truth side of the per-bin check. Synthetic isolates whose bins are known to be clean, merged (two plasmids) or contaminated (chromosome).

Checks the per-bin truth outcome from the alignments, the 2x2 counts and the rates, that a bin whose rule was not measured makes no prediction, the circularity guard (replicon and
mobility rules are validated only on isolates whose truth was not labelled by markers), the isolate-resampled interval (and "too few isolates" below the minimum), and that the
validation changes no threshold and writes only its own two tables.
"""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import bin_scorecard as bs  # noqa: E402
import bin_scorecard_validation as bv  # noqa: E402

FAILURES = []
RULES = bs.load_rules()


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def tsv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows)


def paf(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join("\t".join(map(str, r)) + "\n" for r in rows), encoding="utf-8")


def isolate(root, sample, marker_labelled=False):
    """Three bins: clean (P1), merged (P1 + P2), contaminated (P1 + chromosome). Returns the scorecard rows."""
    data, results = root / "data" / sample, root / "results" / sample
    tsv(data / "truth.tsv", ["sequence_id", "molecule_type", "length"], [{"sequence_id": "P1", "molecule_type": "PLASMID", "length": 100000},
                                                                        {"sequence_id": "P2", "molecule_type": "PLASMID", "length": 60000},
                                                                        {"sequence_id": "CHR", "molecule_type": "CHROMOSOME", "length": 4000000}])
    if marker_labelled:
        tsv(data / "truth_labels.tsv", ["sequence_id", "evidence_status"], [{"sequence_id": "P1", "evidence_status": "evaluated"}])
    tsv(results / "pred_t1.bins.tsv", ["bin_id", "sequence_id"], [{"bin_id": b, "sequence_id": c} for b, c in
                                                                 (("clean", "c1"), ("merged", "c2"), ("merged", "c3"), ("dirty", "c4"), ("dirty", "c5"))])
    # (qname, qlen, qstart, qend, strand, tname, tlen, tstart, tend, matches, block, mapq)
    row = lambda q, l, t, tl, s=0: (q, l, 0, l, "+", t, tl, s, s + l, l, l, 60)
    paf(results / "t1.pred_vs_ref.paf", [row("c1", 50000, "P1", 100000), row("c2", 40000, "P1", 100000), row("c3", 40000, "P2", 60000),
                                         row("c4", 40000, "P1", 100000), row("c5", 40000, "CHR", 4000000, 1000)])
    base = {"sample": sample, "tool": "t1", "n_contigs": "1", "length_bp": "80000"}
    return [{**base, "bin_id": "clean", "replicon_status": "ok", "contamination_status": "ok", "depth_status": "ok", "structure_status": "ok", "mobility_status": "ok", "summary": "no_flags"},
            {**base, "bin_id": "merged", "replicon_status": "fail", "contamination_status": "ok", "depth_status": "fail", "structure_status": "ok", "mobility_status": "ok", "summary": "suspect"},
            {**base, "bin_id": "dirty", "replicon_status": "ok", "contamination_status": "fail", "depth_status": "not_measured", "structure_status": "ok", "mobility_status": "ok",
             "summary": "suspect"}]


def outcomes():
    print("truth outcome per bin")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        rows = isolate(root, "s1")
        out, joined, bases = bv.collect(rows, root / "results", root / "data", RULES)
        by = {o["bin_id"]: o["outcome"] for o in out}
        check("a bin on one plasmid is clean, two plasmids merged, plasmid plus chromosome contaminated", by == {"clean": "clean", "merged": "merged", "dirty": "contaminated"}, by)
        check("every bin is joined to its scorecard row", {j["bin_id"] for j in joined} == {"clean", "merged", "dirty"})
        none = bv.collect([{**rows[0], "sample": "nosuch"}], root / "results", root / "data", RULES)
        check("an isolate without truth or alignments is left out, not scored as clean", none == ([], [], {}), none)
    check("a bin that aligns to nothing has no outcome", bv.truth_outcomes({"P": 10}, {"C": 10}, {}, ["b"], 0.1, 0.2)["b"][3] is None)
    got = bv.truth_outcomes({"P1": 10, "P2": 10}, {"C": 10}, {("b", "P1"): 60, ("b", "P2"): 20, ("b", "C"): 20}, ["b"], 0.1, 0.2)
    check("both contaminated and merged is 'both'", got["b"][3] == "both", got)


def whatif():
    print("what if the flagged bins were left out")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        rows = isolate(root, "s1")
        _, _, bases = bv.collect(rows, root / "results", root / "data", RULES)
        table = bv.whatif(bases)
        suspect = next(r for r in table if r["sample"] == "s1" and r["filter"] == "suspect")
        # clean bin: 50000 bp on P1. merged: 40000 on P1 and 40000 on P2. dirty: 40000 on P1 and 40000 on the chromosome. Plasmids hold 160000 bp.
        check("before: precision is correct bases over aligned bases (130000 of 210000)", suspect["precision_before"] == f"{130000 / 210000:.4f}", suspect)
        check("before: recall is the best bin's bases on each plasmid over the plasmids (50000 + 40000 of 160000)", suspect["recall_before"] == f"{90000 / 160000:.4f}", suspect)
        check("without the two suspect bins only the clean bin is left: precision 1, recall 50000 of 160000", suspect["precision_after"] == "1.0000" and suspect["recall_after"] == f"{50000 / 160000:.4f}"
              and suspect["bins_removed"] == 2, suspect)
        check("the aligned bases that were dropped are counted", suspect["aligned_bp_removed"] == 160000, suspect)
        check("approximate, and says it is not the scorer's figure", "not the scorer" in suspect["note"])
        both = next(r for r in table if r["sample"] == "s1" and r["filter"] == "review_or_suspect")
        check("no bin is 'review' here, so both filters agree", both["bins_removed"] == 2)
        pooled = [r for r in table if r["sample"] == "ALL"]
        check("a pooled row per tool and filter", {r["filter"] for r in pooled} == {"suspect", "review_or_suspect"} and all("pooled over 1 isolates" in r["note"] for r in pooled), pooled)
    check("nothing to compare: no rows", bv.whatif({}) == [])


def rates():
    print("counts and rates")
    mk = lambda outcome, status, sample="s": {"sample": sample, "outcome": outcome, "band": "50-100kb", "marker": False, "row": {"depth_status": status}}
    items = [mk("merged", "fail"), mk("merged", "fail"), mk("merged", "ok"), mk("clean", "ok"), mk("clean", "ok"), mk("clean", "fail"), mk("clean", "not_measured")]
    check("2x2 counts, and a rule that was not measured makes no prediction", bv.counts(items, "depth_status", ("fail",), "merged") == (2, 1, 1, 2), bv.counts(items, "depth_status", ("fail",), "merged"))
    check("'both' counts as positive for either outcome", bv.counts([mk("both", "fail")], "depth_status", ("fail",), "contaminated") == (1, 0, 0, 0))
    check("'any' predicts either outcome", bv.counts([mk("contaminated", "fail"), mk("clean", "fail")], "depth_status", ("fail",), "any") == (1, 1, 0, 0))
    check("a rate with an empty denominator is None, not zero", bv.ratio(0, 0) is None and bv.ratio(1, 2) == 0.5)


def whole():
    print("end to end")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        rows = []
        for i in range(6):
            rows += isolate(root, f"s{i}", marker_labelled=(i == 5))
        scorecard = root / "benchmark.bin_scorecard.tsv"
        tsv(scorecard, sorted({k for r in rows for k in r}), rows)
        before = Path(bs.RULES_PATH).read_text(encoding="utf-8")
        code = bv.main(["--scorecard", str(scorecard), "--results-dir", str(root / "results"), "--data-dir", str(root / "data"), "--out-prefix", str(root / "benchmark")])
        check("runs", code == 0)
        table = list(csv.DictReader(open(root / "benchmark.bin_scorecard_validation.tsv", encoding="utf-8"), delimiter="\t"))
        get = lambda rule, band="all": next(r for r in table if r["rule"] == rule and r["size_band"] == band)
        depth = get("depth:fail")
        check("depth:fail catches the merged bin in every isolate: sensitivity 1, specificity 1", (depth["tp"], depth["fp"], depth["fn"], depth["tn"]) == ("6", "0", "0", "6")
              and depth["sensitivity"] == "1.0000" and depth["specificity"] == "1.0000", depth)
        check("six isolates: an interval is given", depth["sensitivity_low"] != "" and depth["sensitivity_high"] != "", depth)
        contamination = get("contamination:fail")
        check("contamination:fail catches the contaminated bin", contamination["sensitivity"] == "1.0000" and contamination["tp"] == "6", contamination)
        replicon = get("replicon:fail")
        check("the replicon rule leaves out the isolate whose truth was labelled by markers (5 of 6)", replicon["tp"] == "5" and replicon["truth"] == "marker_independent", replicon)
        check("and says so", "not labelled by replicon or MOB-typing evidence" in replicon["note"], replicon["note"])
        check("the depth rule keeps all six", depth["truth"] == "any" and depth["tp"] == "6")
        outcomes_table = list(csv.DictReader(open(root / "benchmark.bin_truth_outcomes.tsv", encoding="utf-8"), delimiter="\t"))
        check("per-bin outcomes are written with the marker-labelled flag", len(outcomes_table) == 18 and {o["marker_labelled_truth"] for o in outcomes_table} == {"yes", "no"})
        wi = list(csv.DictReader(open(root / "benchmark.bin_scorecard_whatif.tsv", encoding="utf-8"), delimiter="\t"))
        check("the what-if table is written, per isolate and pooled", len(wi) == 6 * 2 + 2 and any(r["sample"] == "ALL" for r in wi), len(wi))
        check("the rules table was not changed", Path(bs.RULES_PATH).read_text(encoding="utf-8") == before)
        small = root / "small"
        for i in range(3):
            isolate(small, f"s{i}")
        few = [r for i in range(3) for r in isolate(small, f"s{i}")]
        tsv(small / "sc.tsv", sorted({k for r in few for k in r}), few)
        bv.main(["--scorecard", str(small / "sc.tsv"), "--results-dir", str(small / "results"), "--data-dir", str(small / "data"), "--out-prefix", str(small / "b")])
        few_table = list(csv.DictReader(open(small / "b.bin_scorecard_validation.tsv", encoding="utf-8"), delimiter="\t"))
        d = next(r for r in few_table if r["rule"] == "depth:fail" and r["size_band"] == "all")
        check("three isolates: the rate is given but no interval, and the table says too_few", d["sensitivity"] == "1.0000" and d["sensitivity_low"] == "" and "too_few" in d["note"], d)


for step in (outcomes, whatif, rates, whole):
    step()

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILED: {FAILURES}")
    sys.exit(1)
print("ALL PASS")
