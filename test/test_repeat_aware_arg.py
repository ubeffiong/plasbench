#!/usr/bin/env python3
"""python/repeat_aware.py arg: resistance gene recovery by sequence, and gene-to-element linkage with a shared bin never counted as physical linkage."""
import csv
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


# ---- the pure rules ----
check("a single colinear chain is physical linkage", ra.link_class("fully_recovered", "fully_recovered", True, True, ("b1", "b1")) == "physical_linkage_preserved")
check("the same bin on different records is not linkage", ra.link_class("fully_recovered", "fully_recovered", False, False, ("b1", "b1")) == "same_bin_not_linked")
check("different bins", ra.link_class("fully_recovered", "fully_recovered", False, False, ("b1", "b2")) == "different_bins")
check("no bin file: separate records, no claim about bins", ra.link_class("fully_recovered", "fully_recovered", False, False, None) == "separate_records")
check("both on one record but not one chain: disrupted", ra.link_class("fully_recovered", "fully_recovered", False, True, ("b1", "b1")) == "linkage_disrupted")
check("gene recovered, element missed", ra.link_class("fully_recovered", "missed", False, False, None) == "arg_recovered_mge_missing")
check("element recovered, gene missed", ra.link_class("missed", "fully_recovered", False, False, None) == "mge_recovered_arg_missing")
check("neither", ra.link_class("missed", "partially_recovered", False, False, None) == "both_missing")
check("an unplaced one is unplaced, not missing", ra.link_class("unplaced", "fully_recovered", False, False, None) == "unplaced")
check("no all-placements alignment: not evaluable", ra.link_class("not_evaluable", "fully_recovered", False, False, None) == "not_evaluable")
check("tiers are the smallest holding the distance", (ra.tier_of(0), ra.tier_of(1000), ra.tier_of(1001), ra.tier_of(6000), ra.tier_of(10000), ra.tier_of(10001)) == ("1kb", "1kb", "5kb", "10kb", "10kb", ""))
check("relative orientation is only said when both strands are known", (ra.orientation("+", "+"), ra.orientation("+", "-"), ra.orientation("+", "")) == ("same", "opposite", ""))

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    data, results = root / "data" / "s1", root / "results" / "s1"
    data.mkdir(parents=True)
    results.mkdir(parents=True)
    table(data / "truth.tsv", ["sequence_id", "molecule_type", "length"], [["p1", "PLASMID", 20000], ["p2", "PLASMID", 20000]])
    (data / "reference.fna").write_text(">p1\n%s\n>p2\n%s\n" % ("ACGTTGCA" * 2500, "TTGACCAT" * 2500), encoding="utf-8")
    header = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls", "gene", "strand"]
    f = lambda sq, a, b: [sq, a, b, "insertion_sequence", "IS26", "isescan+isfinder", "1", "IS6", 2, "", "+"]
    amr = lambda sq, a, b, g: [sq, a, b, "amr", g, "amrfinder", "1", "", "", g, "+"]
    # p1: IS 2000-3000 with blaA 3100-3900 (100 bp away) and IS 9000-9500 with blaB 12000-12900 (2500 bp away); p2: IS 2000-3000 and blaC 3100-3900
    table(data / "truth_features.tsv", header, [f("p1", 2000, 3000), amr("p1", 3100, 3900, "blaA"), f("p1", 9000, 9500), amr("p1", 12000, 12900, "blaB"),
                                                 f("p2", 2000, 3000), amr("p2", 3100, 3900, "blaC")])
    table(data / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name", "parent", "source"],
          [["p1", 1900, 4000, "composite_transposon", "Tn1", "", "curated by a person, 2026"]])

    def tool(name, rows, all_rows=(), bins=None, matches=None):
        paf(results / ("%s.pred_vs_ref.paf" % name), rows)
        paf(results / ("%s.pred_vs_ref.all.paf" % name), list(all_rows))
        if bins:
            table(results / ("pred_%s.bins.tsv" % name), ["bin_id", "sequence_id"], bins)
            table(results / ("%s.bin_matches.tsv" % name), ["bin_id", "true_plasmid", "match_status"], matches or [])

    big = ("r", 6000, 0, 6000, "p1", 1000, 7000)
    far = ("q", 5000, 0, 5000, "p1", 8500, 13500)
    tool("whole", [big, far, ("t", 6000, 0, 6000, "p2", 1000, 7000)], bins=[["b1", "r"], ["b1", "q"], ["b2", "t"]],
         matches=[["b1", "p1", "matched"], ["b2", "p2", "matched"]])
    tool("samebin", [("a", 1500, 0, 1500, "p1", 1500, 3000), ("b", 3000, 0, 3000, "p1", 3000, 6000), far], bins=[["b1", "a"], ["b1", "b"], ["b1", "q"]], matches=[["b1", "p1", "matched"]])
    tool("diffbin", [("a", 1500, 0, 1500, "p1", 1500, 3000), ("b", 3000, 0, 3000, "p1", 3000, 6000), far], bins=[["b1", "a"], ["b2", "b"], ["b2", "q"]],
         matches=[["b1", "p1", "matched"], ["b2", "p1", "matched"]])
    tool("nobin", [("a", 1500, 0, 1500, "p1", 1500, 3000), ("b", 3000, 0, 3000, "p1", 3000, 6000)])
    tool("argonly", [("b", 1000, 0, 1000, "p1", 3000, 4000)], all_rows=[])
    tool("isonly", [("a", 1500, 0, 1500, "p1", 1500, 3200)], all_rows=[])
    tool("none", [], all_rows=[])
    tool("rearranged", [("r", 1500, 0, 1500, "p1", 1500, 3000), ("r", 1500, 2500, 4000, "p1", 3000, 4500)], bins=[["b1", "r"]], matches=[["b1", "p1", "matched"]])
    tool("wrongplasmid", [big], bins=[["b1", "r"]], matches=[["b1", "p2", "matched"]])
    tools = ["whole", "samebin", "diffbin", "nobin", "argonly", "isonly", "none", "rearranged", "wrongplasmid"]
    table(root / "scores.tsv", ["sample", "tool", "analysis_track"], [["s1", t, "short_read"] for t in tools])
    table(root / "sheet.tsv", ["sample_id", "cluster_key"], [["s1", "study1"]])
    n = ra.run(str(root / "results"), str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), "", str(root / "out"), "arg")
    links = read(root / "out.arg_mge_linkage.tsv")
    arg = read(root / "out.arg_recovery.tsv")

    def link(tool_id, gene, kind="insertion_sequence"):
        return next((r for r in links if r["tool_id"] == tool_id and r["gene"] == gene and r["mge_type"] == kind), None)

    check("every plasmid resistance gene of every tool has a recovery row", len(arg) == 3 * len(tools), len(arg))
    check("1. gene and IS on one record: physical linkage preserved", link("whole", "blaA")["linkage_class"] == "physical_linkage_preserved", link("whole", "blaA"))
    check("2. same bin, different records: same_bin_not_linked, and the evidence says shared bin is not linkage",
          link("samebin", "blaA")["linkage_class"] == "same_bin_not_linked" and "not physical" in link("samebin", "blaA")["evidence"], link("samebin", "blaA"))
    check("3. different bins", link("diffbin", "blaA")["linkage_class"] == "different_bins", link("diffbin", "blaA"))
    check("without a bin file: separate records, nothing said about bins", link("nobin", "blaA")["linkage_class"] == "separate_records", link("nobin", "blaA"))
    check("4. gene recovered, IS missing", link("argonly", "blaA")["linkage_class"] == "arg_recovered_mge_missing", link("argonly", "blaA"))
    check("5. IS recovered, gene missing", link("isonly", "blaA")["linkage_class"] == "mge_recovered_arg_missing", link("isonly", "blaA"))
    check("6. both missing", link("none", "blaA")["linkage_class"] == "both_missing", link("none", "blaA"))
    check("7. both on one record but not one chain: disrupted", link("rearranged", "blaA")["linkage_class"] == "linkage_disrupted", link("rearranged", "blaA"))
    check("8. a record put in another plasmid's bin: correct_replicon is no", link("wrongplasmid", "blaA")["correct_replicon"] == "no" and link("whole", "blaA")["correct_replicon"] == "yes", (link("wrongplasmid", "blaA"), link("whole", "blaA")))
    check("9. a gene near an IS that is not in a curated structure says no (and one that is, yes)", link("whole", "blaC")["in_curated_structure"] == "no" and link("whole", "blaA")["in_curated_structure"] == "yes", (link("whole", "blaC"), link("whole", "blaA")))
    check("10. several gene-element pairs on one plasmid are all listed, each with its tier and distance",
          {(r["gene"], r["proximity_tier"], r["distance_bp"]) for r in links if r["tool_id"] == "whole" and r["mge_type"] == "insertion_sequence"} >= {("blaA", "1kb", "100"), ("blaB", "5kb", "2500")}, [(r["gene"], r["proximity_tier"], r["distance_bp"]) for r in links if r["tool_id"] == "whole"])
    check("the gene inside the curated transposon also has a structure row", link("whole", "blaA", "composite_transposon") is not None and link("whole", "blaA", "composite_transposon")["linkage_class"] == "physical_linkage_preserved")
    rec = {(r["tool_id"], r["gene"]): r["recovery_class"] for r in arg}
    check("recovery is by sequence: a record over the gene recovers it, one that overlaps its start is partial, no record is missed", (rec[("whole", "blaA")], rec[("argonly", "blaA")], rec[("isonly", "blaA")], rec[("none", "blaA")]) == ("fully_recovered", "fully_recovered", "partially_recovered", "missed"), rec)
    summary = read(root / "out.arg_mge_summary.tsv")
    cell = lambda t, m, g: next((r for r in summary if r["tool_id"] == t and r["measure"] == m and r["group"] == g), None)
    check("the summary has numerator, denominator and plasmid counts", cell("whole", "arg_recovery", "all")["denominator"] == "3" and cell("whole", "linkage_preserved", "1kb")["n_plasmids"] == "2", cell("whole", "linkage_preserved", "1kb"))
    check("tiers are cumulative: within 5 kb holds the 1 kb pair as well", int(cell("whole", "linkage_preserved", "5kb")["denominator"]) > int(cell("whole", "linkage_preserved", "1kb")["denominator"]))
    check("a small cohort is underpowered", cell("whole", "arg_recovery", "all")["underpowered"] == "true")
    check("other tables are not written by the arg stage", not (root / "out.is_copy_recovery.tsv").exists())
    check("no existing table name is written", not any((root / ("out.%s.tsv" % x)).exists() for x in ir.SUFFIXES))

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL REPEAT-AWARE ARG TESTS PASSED")
