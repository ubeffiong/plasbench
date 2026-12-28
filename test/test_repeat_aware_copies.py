#!/usr/bin/env python3
"""python/repeat_aware.py copies: copy groups, copy-aware recovery, collapse versus ambiguity (docs/REPEAT_AWARE_DESIGN.md), on constructed cases."""
import csv
import random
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


rng = random.Random(3)
dna = lambda n: "".join(rng.choice("ACGT") for _ in range(n))
IS_A, IS_B = dna(1000), dna(1000)


def member(outcome, record="", split=False):
    return {"outcome": outcome, "record": record, "split": split}


def region(record, *candidates):
    return {"record": record, "candidates": set(candidates)}


def classes(members, regions, checked=True):
    out, count = ra.classify_group(members, regions, checked)
    return {i: v[0] for i, v in out.items()}, count


# ---- the ten recovery cases ----
c, n = classes({0: member("joined", "r1")}, [region("r1", 0)])
check("1. one copy, one region: fully recovered", c == {0: "fully_recovered"} and n == 1, c)
c, n = classes({0: member("joined", "r1"), 1: member("joined", "r2"), 2: member("one_side_joined", "r3")}, [region("r1", 0, 1, 2), region("r2", 0, 1, 2), region("r3", 0, 1, 2)])
check("2. identical copies each anchored by their own flank: all recovered independently", set(c.values()) == {"fully_recovered"} and n == 3, c)
c, n = classes({i: member("unplaceable") for i in range(4)}, [region("x", 0, 1, 2, 3)])
check("3a. four identical copies, one unanchored region: potentially collapsed (fewer regions than copies)", set(c.values()) == {"potentially_collapsed"}, c)
c, n = classes({0: member("unplaceable"), 1: member("unplaceable")}, [region("x", 0, 1), region("y", 0, 1)])
check("3b. two copies, two unanchored regions: ambiguous, no copy need be missing", set(c.values()) == {"ambiguous_copy_assignment"}, c)
c, n = classes({0: member("joined", "r1"), 1: member("missed")}, [region("r1", 0)])
check("4. a copy no region covers is missed", c == {0: "fully_recovered", 1: "missed"}, c)
c, n = classes({0: member("truncated", "r1")}, [])
check("5. half a copy is partially recovered", c == {0: "partially_recovered"}, c)
c, n = classes({0: member("truncated", "r1", split=True)}, [])
check("6. a copy covered only by several records is split across contigs", c == {0: "split_across_contigs"}, c)
c, n = classes({0: member("joined", "r1"), 1: member("missed")}, [region("r1", 0, 1)])
check("an anchored region shared with a sister leaves the sister collapsed (two copies, one region)", c == {0: "fully_recovered", 1: "potentially_collapsed"}, c)
c, n = classes({0: member("joined", "r1"), 1: member("missed")}, [region("r1", 0, 1), region("z", 0, 1)])
check("a spare unanchored region for the sister makes it ambiguous, not collapsed", c[1] == "ambiguous_copy_assignment", c)
c, n = classes({0: member("")}, [], checked=False)
check("no all-placements alignment: not evaluable, never missed", c == {0: "not_evaluable"}, c)
c, n = classes({0: member("unplaceable")}, [region("x", 0)])
check("a single copy whose record cannot be placed is unplaced", c == {0: "unplaced"}, c)
c, n = classes({0: member("unjoined", "r1"), 1: member("unjoined", "r2")}, [region("r1", 0, 1), region("r2", 0, 1)])
check("two copies each only a bare element: ambiguous, because nothing anchors a record to a copy", set(c.values()) == {"ambiguous_copy_assignment"}, c)
c, n = classes({0: member("unjoined", "r1")}, [region("r1", 0)])
check("a lone copy on a bare element is still recovered (nothing competes), at lower confidence",
      ra.classify_group({0: member("unjoined", "r1")}, [region("r1", 0)], True)[0][0][2] == "medium" and c == {0: "fully_recovered"}, c)

# ---- grouping by sequence, not by family label ----
check("a copy with no similar sister has a blank identity, not 1.0", ra.group_identity(1, 1.0, 1.0) == ("", ""), ra.group_identity(1, 1.0, 1.0))
check("a group of two reports its identities", ra.group_identity(2, 0.9527, 1.0) == (ir.number(0.9527), ir.number(1.0)), ra.group_identity(2, 0.9527, 1.0))

def locus(start, end, seq="p1", name="IS", family=""):
    return {"sequence_id": seq, "start": start, "end": end, "label": name, "family": family}


reference = {"p1": "".join([dna(500), IS_A, dna(500), IS_A, dna(500), ra.revcomp(IS_A), dna(500), IS_B, dna(500)]), "ring": dna(300) + IS_A + dna(300)}
reference["p1"] = reference["p1"]
loci = [locus(500, 1500, family="IS1"), locus(2000, 3000, family="IS3"), locus(3500, 4500), locus(5000, 6000), ]
grouped = ra.copy_groups(loci, reference, set(), 0.95, 0.90)
check("7. identical copies of different family labels are one group; the label is not the test", grouped[0][0] == grouped[1][0] and grouped[0][1] == 3, grouped)
check("9. a reverse-complemented copy joins its group", grouped[2][0] == grouped[0][0])
check("a different sequence is its own group", grouped[3][0] != grouped[0][0] and grouped[3][1] == 1)
check("8. adjacent and nested copies are grouped by sequence too", ra.pair_similarity(IS_A[:900], IS_A)[0] >= 0.99 and ra.pair_similarity(IS_A[:900], IS_A)[1] == 0.9)
diverged = list(IS_A)
for pos in range(0, 1000, 25):
    diverged[pos] = "A" if diverged[pos] != "A" else "C"
check("a copy 4% diverged stays under the identity threshold of 0.95 only when it is more different", ra.pair_similarity(IS_A, "".join(diverged))[0] >= 0.95)
many = list(IS_A)
for pos in range(0, 1000, 8):
    many[pos] = "A" if many[pos] != "A" else "C"
check("a copy 12% diverged is not grouped", ra.pair_similarity(IS_A, "".join(many))[0] < 0.95)
ring = reference["ring"]
across = {"sequence_id": "ring", "start": -150, "end": 150}
check("10. a copy across the origin is read as its tail plus its head", ra.locus_sequence({"ring": ring}, across, {"ring"}) == ring[-150:] + ring[:150])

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
        lines.append("\t".join(map(str, (r[0], r[1], r[2], r[3], strand, r[4], 10000, r[5], r[6], r[3] - r[2], r[3] - r[2], mapq))))
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    data, results = root / "data" / "s1", root / "results" / "s1"
    data.mkdir(parents=True)
    results.mkdir(parents=True)
    table(data / "truth.tsv", ["sequence_id", "molecule_type", "length"], [["p1", "PLASMID", 10000]])
    seq = dna(2000) + IS_A + dna(3000) + IS_A + dna(3000)
    (data / "reference.fna").write_text(">p1\n%s\n" % seq, encoding="utf-8")
    header = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls"]
    f = lambda a, b: ["p1", a, b, "insertion_sequence", "IS26", "isescan+isfinder", "1", "IS6", 2]
    table(data / "truth_features.tsv", header, [f(2000, 3000), f(6000, 7000)])
    # the first copy is joined inside a long record; the second is only a bare MAPQ 0 element that matches both copies
    paf(results / "tool.pred_vs_ref.paf", [("left", 4000, 0, 4000, "p1", 1000, 5000)])
    paf(results / "tool.pred_vs_ref.all.paf", [("is", 1000, 0, 1000, "p1", 6000, 7000, "+", 0), ("is", 1000, 0, 1000, "p1", 2000, 3000, "+", 0)])
    paf(results / "one.pred_vs_ref.paf", [])
    paf(results / "one.pred_vs_ref.all.paf", [("x", 1000, 0, 1000, "p1", 2000, 3000, "+", 0), ("x", 1000, 0, 1000, "p1", 6000, 7000, "+", 0)])
    paf(results / "hole.pred_vs_ref.paf", [("left", 4000, 0, 4000, "p1", 1000, 5000)])
    paf(results / "hole.pred_vs_ref.all.paf", [])
    paf(results / "unchecked.pred_vs_ref.paf", [("left", 4000, 0, 4000, "p1", 1000, 5000)])
    table(root / "scores.tsv", ["sample", "tool", "analysis_track"], [["s1", "tool", "short_read"], ["s1", "hole", "short_read"], ["s1", "unchecked", "short_read"], ["s1", "one", "short_read"]])
    table(root / "status.tsv", ["sample", "tool", "status", "reason"], [["s1", "broken", "failed", "exit 1"]])
    table(root / "sheet.tsv", ["sample_id", "cluster_key"], [["s1", "study1"]])
    count = ra.run(str(root / "results"), str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), str(root / "status.tsv"), str(root / "out"), "copies")
    rows = {(r["tool_id"], r["start"]): r for r in read(root / "out.is_copy_recovery.tsv")}
    check("the run assessed every copy of every tool, including the failed run", count == 10, count)
    check("the two identical copies form one reference group of two", {r["reference_copies_in_group"] for r in rows.values()} == {"2"})
    check("a copy anchored by its flank is recovered", rows[("tool", "2000")]["recovery_class"] == "fully_recovered" and rows[("tool", "2000")]["flank_state"] == "joined", rows[("tool", "2000")])
    check("the sister matched only by a bare element is ambiguous, not collapsed and not missed", rows[("tool", "6000")]["recovery_class"] == "ambiguous_copy_assignment", rows[("tool", "6000")])
    check("two regions for two copies: group count shown", rows[("tool", "6000")]["reconstructed_regions_in_group"] == "2", rows[("tool", "6000")])
    check("with the all-placements alignment present but empty the sister is missed", rows[("hole", "6000")]["recovery_class"] == "missed", rows[("hole", "6000")])
    check("one unanchored region for two copies: both are potentially collapsed (an argument from counts)",
          rows[("one", "2000")]["recovery_class"] == rows[("one", "6000")]["recovery_class"] == "potentially_collapsed"
          and rows[("one", "2000")]["collapse_event_id"] == rows[("one", "6000")]["collapse_event_id"] != "", (rows[("one", "2000")], rows[("one", "6000")]))
    check("a failed run recovered nothing", rows[("broken", "2000")]["recovery_class"] == "missed" and rows[("broken", "6000")]["recovery_class"] == "missed")
    check("without the all-placements file the unjoined sister is not evaluable, never missed", rows[("unchecked", "6000")]["recovery_class"] == "not_evaluable", rows[("unchecked", "6000")])
    summary = {(r["tool_id"], r["scope"]): r for r in read(root / "out.is_copy_recovery_summary.tsv")}
    check("summary rows per tool for all copies and for repeated groups", {("tool", "all"), ("tool", "repeated_groups")} <= set(summary), sorted(summary))
    check("a small cohort is marked underpowered", summary[("tool", "all")]["underpowered"] == "true")
    check("recovery rate is the recovered share of the assessed copies", summary[("tool", "all")]["copy_recovery_rate"] == "0.5000", summary[("tool", "all")])
    check("the group table lists both copies with the same group id", len({r["group_id"] for r in read(root / "out.reference_repeat_groups.tsv")}) == 1)
    # existing tables are never read back or written by this module
    check("no existing table name is written", not any((root / ("out.%s.tsv" % n)).exists() for n in ir.SUFFIXES))

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL REPEAT-AWARE COPY TESTS PASSED")
