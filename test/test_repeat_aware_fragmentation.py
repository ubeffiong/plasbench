#!/usr/bin/env python3
"""python/repeat_aware.py fragmentation: the reference window around an IS copy, the break beside it and the matched control windows."""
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


def paf(path, rows):
    lines = []
    for r in rows:
        strand = r[7] if len(r) > 7 else "+"
        mapq = r[8] if len(r) > 8 else 60
        lines.append("\t".join(map(str, (r[0], r[1], r[2], r[3], strand, r[4], 20000, r[5], r[6], r[3] - r[2], r[3] - r[2], mapq))))
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")


def table(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        w = csv.writer(handle, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    LENGTHS, RING = {"p1": 20000, "ring": 20000}, {"ring"}

    def state(rows, membership=None, sequence="p1", start=8000, end=9000, w=1000, all_rows=()):
        paf(root / "a.paf", rows)
        paf(root / "all.paf", list(all_rows))
        prediction = ir.Prediction(str(root / "a.paf"), str(root / "all.paf"), LENGTHS, RING, ir.alignment_filters({}), ir.settings())
        return ra.window_state(prediction, membership, sequence, start, end, w, 0.95)

    one = {"r": "b1", "a": "b1", "b": "b1"}
    two = {"a": "b1", "b": "b2"}
    s = state([("r", 7000, 0, 7000, "p1", 5000, 12000)], one)
    check("1. a record across the IS and both flanks: continuous, no break", s["class"] == "continuous" and not s["break_in_window"], s)
    s = state([("a", 3500, 0, 3500, "p1", 5000, 8500), ("b", 3500, 0, 3500, "p1", 8500, 12000)], {"a": "b1", "b": "b1"})
    check("2. a break inside the IS: fragmented in one bin, the break is in the IS", s["class"] == "fragmented_same_bin" and s["break_in_is"] and s["distance"] == 0, s)
    s = state([("a", 4500, 0, 4500, "p1", 7500, 12000), ("b", 2500, 0, 2500, "p1", 5000, 7500)], {"a": "b1", "b": "b1"})
    check("3. a break in the upstream flank: fragmented, break in the window but not in the IS, 500 bp away",
          s["class"] == "fragmented_same_bin" and s["break_in_window"] and not s["break_in_is"] and s["distance"] == 500, s)
    s = state([("a", 4500, 0, 4500, "p1", 5000, 9500), ("b", 2500, 0, 2500, "p1", 9500, 12000)], {"a": "b1", "b": "b1"})
    check("4. a break in the downstream flank: the same, 500 bp away", s["class"] == "fragmented_same_bin" and not s["break_in_is"] and s["distance"] == 500, s)
    s = state([("a", 3500, 0, 3500, "p1", 5000, 8500), ("b", 3500, 0, 3500, "p1", 8500, 12000)], two)
    check("5/6. the two sides on records of different bins: fragmented_different_bins", s["class"] == "fragmented_different_bins", s)
    s = state([("a", 3500, 0, 3500, "p1", 5000, 8500), ("b", 3500, 0, 3500, "p1", 8500, 12000)], None)
    check("without bins nothing is said about the bin", s["class"] == "fragmented_bin_unknown", s)
    s = state([("r", 4000, 0, 4000, "p1", 8000, 12000)], one)
    check("7. no upstream flank: one flank missing", s["class"] == "one_flank_missing", s)
    s = state([("r", 4000, 0, 4000, "p1", 5000, 9000)], one)
    check("no downstream flank: one flank missing", s["class"] == "one_flank_missing", s)
    s = state([("r", 1000, 0, 1000, "p1", 8000, 9000)], one)
    check("only the element: both flanks missing", s["class"] == "both_flanks_missing", s)
    s = state([], one)
    check("nothing at all: both flanks missing", s["class"] == "both_flanks_missing")
    s = state([], one, all_rows=[("x", 1000, 0, 1000, "p1", 8000, 9000, "+", 0)])
    check("a record that matches only in the all-placements alignment: unplaced", s["class"] == "unplaced", s)
    s = state([("r", 3500, 0, 3500, "p1", 5000, 8500), ("r", 3500, 3500, 7000, "p1", 8500, 12000)], one)
    check("8. two alignments of one record that continue each other are one chain: continuous", s["class"] == "continuous" and s["blocks"] == 1, s)
    s = state([("r", 3500, 0, 3500, "p1", 5000, 8500), ("r", 4500, 4500, 8000, "p1", 8500, 12000)], one)
    check("a record that jumps (the record skips bases the reference has) is two blocks, not one chain: fragmented, no unaligned reference", s["class"] == "fragmented_same_bin" and s["blocks"] == 2 and not s["gap"], s)
    s = state([("r", 3200, 0, 3200, "p1", 5000, 8200), ("r", 3600, 3200, 6800, "p1", 8400, 12000)], one)
    check("an unaligned stretch of the reference inside the window is flagged", s["class"] == "fragmented_same_bin" and s["gap"], s)
    ring = [("r", 2900, 0, 1900, "ring", 18500, 20000), ("r", 2900, 1900, 2900, "ring", 0, 1000)]
    s = state(ring, {"r": "b1"}, sequence="ring", start=19500, end=19900, w=1000)
    check("9. an IS next to the origin of a circular plasmid: one chain across the origin", s["class"] == "continuous", s)
    s = state([("r", 7000, 0, 7000, "p1", 14000, 21000)], one)
    check("10. a break far from the IS is not in its window", not s["break_in_window"] and s["class"] == "both_flanks_missing", s)
    s = state([("r", 3000, 0, 3000, "p1", 0, 3000)], one, start=500, end=800, w=1000)
    check("the end of a linear plasmid is not a break", not s["break_in_window"], s)
    check("a window longer than a circular plasmid cannot be assessed", state([], one, sequence="ring", start=0, end=15000, w=3000) is None)

    # control windows: fixed by the names, the size of the copies, away from every copy
    loci = [{"start": 8000, "end": 9000}, {"start": 14000, "end": 14800}]
    a = ra.control_windows("s1", "p1", 20000, False, loci, 1000)
    b = ra.control_windows("s1", "p1", 20000, False, loci, 1000)
    check("control windows are the same each time and one per copy", a == b and len(a) == 2, a)
    check("each control window has its copy's size", sorted(y - x for x, y in a) == [800, 1000], a)
    clean = all(min(y + 1000, e + 1000) - max(x - 1000, s0 - 1000) <= 0 for x, y in a for s0, e in [(8000, 9000), (14000, 14800)])
    check("control windows keep a flank's distance from every copy", clean, a)

    # a whole run
    data, results = root / "data" / "s1", root / "results" / "s1"
    data.mkdir(parents=True)
    results.mkdir(parents=True)
    table(data / "truth.tsv", ["sequence_id", "molecule_type", "length"], [["p1", "PLASMID", 20000]])
    (data / "reference.fna").write_text(">p1\n" + "ACGTTGCA" * 2500 + "\n", encoding="utf-8")
    header = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls"]
    table(data / "truth_features.tsv", header, [["p1", 8000, 9000, "insertion_sequence", "IS26", "isescan+isfinder", "1", "IS6", 2]])
    paf(results / "tool.pred_vs_ref.paf", [("a", 8500, 0, 8500, "p1", 0, 8500), ("b", 11500, 0, 11500, "p1", 8500, 20000)])
    paf(results / "tool.pred_vs_ref.all.paf", [])
    table(results / "pred_tool.bins.tsv", ["bin_id", "sequence_id"], [["b1", "a"], ["b1", "b"]])
    table(root / "scores.tsv", ["sample", "tool", "analysis_track"], [["s1", "tool", "short_read"]])
    table(root / "sheet.tsv", ["sample_id", "cluster_key"], [["s1", "study1"]])
    n = ra.run(str(root / "results"), str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), "", str(root / "out"), "fragmentation")
    rows = read(root / "out.is_region_fragmentation.tsv")
    mine = [r for r in rows if r["window_type"] == "is" and r["window_bp"] == "1000"]
    check("the run writes an IS window per size and control windows beside them", n > 0 and {r["window_type"] for r in rows} == {"is", "control"} and {r["window_bp"] for r in rows} == {"1000", "5000", "10000"}, n)
    check("the break inside the IS is fragmented in one bin and says so", mine[0]["fragmentation_class"] == "fragmented_same_bin" and mine[0]["break_in_is"] == "yes", mine[0])
    check("the evidence column warns that a break beside an IS is not caused by it", "control" in mine[0]["evidence"])
    summary = {(r["tool_id"], r["window_bp"], r["window_type"]): r for r in read(root / "out.is_region_fragmentation_summary.tsv")}
    check("the summary has IS and control rows per window size", ("tool", "1000", "is") in summary and ("tool", "1000", "control") in summary, sorted(summary))
    check("the IS row carries the difference from the control", "continuous_difference_vs_control" in summary[("tool", "1000", "is")])
    check("a small cohort is underpowered", summary[("tool", "1000", "is")]["underpowered"] == "true")
    check("the copy tables are not written by the fragmentation stage", not (root / "out.is_copy_recovery.tsv").exists())
    check("no existing table name is written", not any((root / ("out.%s.tsv" % x)).exists() for x in ir.SUFFIXES))

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL REPEAT-AWARE FRAGMENTATION TESTS PASSED")
