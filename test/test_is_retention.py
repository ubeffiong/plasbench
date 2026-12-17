#!/usr/bin/env python3
"""Phase 3 of the insertion sequence plan: what a tool keeps of each IS copy (python/is_retention.py), on constructed cases."""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import is_retention as ir  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


def table(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def paf(path, rows):
    """(record, record length, q start, q end, target, t start, t end[, strand[, mapq]])"""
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
    table(data / "truth.tsv", ["sequence_id", "molecule_type", "length"],
          [["p1", "PLASMID", 10000], ["ring", "PLASMID", 10000], ["chr", "CHROMOSOME", 10000]])
    table(data / "truth_circular.tsv", ["sequence_id"], [["ring"]])
    header = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls"]
    feature = lambda s, a, b, name="IS26", fam="IS6": [s, a, b, "insertion_sequence", name, "isescan+isfinder", "1", fam, 2]
    table(data / "truth_features.tsv", header, [feature("p1", 2000, 3000), feature("p1", 6000, 7000), feature("ring", 9500, 9999),
                                                 feature("chr", 100, 900),
                                                 ["p1", 3100, 3900, "amr", "blaKPC", "amrfinder", "1", "", ""]])

    def outcome(rows, all_rows=None, sequence="p1", start=2000, end=3000, circular=("ring",)):
        paf(root / "a.paf", rows)
        if all_rows is not None:
            paf(root / "all.paf", all_rows)
        prediction = ir.Prediction(str(root / "a.paf"), str(root / "all.paf") if all_rows is not None else None,
                                   {"p1": 10000, "ring": 10000}, set(circular), ir.alignment_filters({}), ir.settings())
        return prediction.copy_outcome(sequence, start, end)[0]

    check("a record holding both flanks is joined", outcome([("r", 2000, 0, 2000, "p1", 1500, 3500)], []) == "joined")
    check("a break at the left end leaves one side", outcome([("r", 1500, 0, 1500, "p1", 2000, 3500)], []) == "one_side_joined")
    check("a break at the right end leaves one side", outcome([("r", 1500, 0, 1500, "p1", 1500, 3000)], []) == "one_side_joined")
    check("a record that is only the element is unjoined", outcome([("r", 1000, 0, 1000, "p1", 2000, 3000)], []) == "unjoined")
    check("half the element is truncated", outcome([("r", 1000, 0, 1000, "p1", 1500, 2500)], []) == "truncated")
    check("a few bases of overlap (4 %) are missed, not truncated", outcome([("r", 540, 0, 540, "p1", 1500, 2040)], []) == "missed")
    check("a tenth of the copy is still truncated", outcome([("r", 600, 0, 600, "p1", 1500, 2100)], []) == "truncated")
    check("the share below which a copy is missed is a setting", ir.settings()["lost_below"] == 0.05)
    check("nothing is missed", outcome([], []) == "missed")
    check("without the all-placements alignment nothing is claimed", outcome([]) == "")
    check("a repeat contig with MAPQ 0 is unplaceable", outcome([], [("is", 1000, 0, 1000, "p1", 2000, 3000, "+", 0)]) == "unplaceable")
    check("a reverse-complemented record is joined", outcome([("r", 2000, 0, 2000, "p1", 1500, 3500, "-")], []) == "joined")
    ring = [("r", 1500, 0, 1000, "ring", 9000, 10000), ("r", 1500, 1000, 1500, "ring", 0, 500)]
    check("an element next to the origin of a circular plasmid is joined across it", outcome(ring, [], "ring", 9500, 9999) == "joined",
          outcome(ring, [], "ring", 9500, 9999))
    check("without the piece past the origin it has one side only", outcome(ring[:1], [], "ring", 9500, 9999) == "one_side_joined",
          outcome(ring[:1], [], "ring", 9500, 9999))

    # Grouping a table that is already grouped must not lose what it recorded (the census and the content table group it again).
    grouped = [{"sequence_id": "p1", "start": 1, "end": 900, "feature_type": "insertion_sequence", "label": "IS26", "source": "isescan+isfinder",
                "family": "IS6", "n_calls": "2", "version": "1"}]
    again = ir.is_loci.resolve(grouped)[0][0]
    check("regrouping keeps the family and the call count", (again["family"], again["n_calls"], again["source"]) == ("IS6", 2, "isescan+isfinder"), again)

    # A whole run: one collapsed repeat (one record, two copies), a resistance gene, bins.
    paf(results / "tool.pred_vs_ref.paf", [("left", 4000, 0, 4000, "p1", 1000, 5000), ("is", 1000, 0, 1000, "p1", 6000, 7000, "+", 0),
                                           ("c", 800, 0, 800, "chr", 100, 900)])
    paf(results / "tool.pred_vs_ref.all.paf", [("is", 1000, 0, 1000, "p1", 6000, 7000, "+", 0),
                                               ("is", 1000, 0, 1000, "p1", 2000, 3000, "+", 0)])
    table(results / "pred_tool.bins.tsv", ["bin_id", "sequence_id"], [["b1", "left"], ["b1", "is"], ["b2", "c"]])
    table(results / "tool.bin_matches.tsv", ["bin_id", "true_plasmid", "match_status"], [["b1", "p1", "matched"], ["b2", "", "unmatched_bin"]])
    table(root / "scores.tsv", ["sample", "tool", "analysis_track"], [["s1", "tool", "short_read"]])
    table(root / "status.tsv", ["sample", "tool", "status", "reason"], [["s1", "broken", "failed", "exit 1"]])
    table(root / "sheet.tsv", ["sample_id", "cluster_key"], [["s1", "study1"]])
    n = ir.run(str(root / "results"), str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), str(root / "status.tsv"),
               str(root / "out"))
    copies = {(r["tool"], r["sequence_id"], r["start"]): r for r in read(root / "out.mge_recovery.tsv")}
    first, second = copies[("tool", "p1", "2000")], copies[("tool", "p1", "6000")]
    check("the copy inside the long record is joined, in its own plasmid's bin", (first["outcome"], first["placement"]) ==
          ("joined", "own_plasmid_bin"), first)
    check("the other copy of a collapsed repeat is unplaceable, not recovered twice", second["outcome"] == "unplaceable", second)
    check("its boundaries are not claimed", second["missing_5"] == "" and second["ends_within_tolerance"] == "", second)
    check("a chromosomal copy reported as plasmid is counted apart", copies[("tool", "chr", "100")]["placement"] == "reported_as_plasmid")
    check("a failed run recovered nothing", copies[("broken", "p1", "2000")]["outcome"] == "missed", copies.get(("broken", "p1", "2000")))
    links = [r for r in read(root / "out.is_linkage.tsv") if r["tool"] == "tool"]
    check("the gene 100 bp from its element stays linked", [r["linkage"] for r in links] == ["linked"], links)
    summary = {(r["tool"], r["family"]): r for r in read(root / "out.is_retention_summary.tsv")}
    check("families and IS26 have their own rows", {("tool", "all"), ("tool", "IS6"), ("tool", "IS26")} <= set(summary), sorted(summary))
    check("a small cohort is marked underpowered", summary[("tool", "all")]["underpowered"] == "true")
    check("tools are compared on the same plasmids", any(r["tool_a"] == "broken" and r["tool_b"] == "tool"
                                                        for r in read(root / "out.is_retention_pairs.tsv")))
    check("the sensitivity grid covers nine settings per tool", sum(r["tool"] == "tool" for r in read(root / "out.is_retention_sensitivity.tsv")) == 9)

    table(data / "truth_features.tsv", header, [])
    ir.run(str(root / "results"), str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), "", str(root / "out"))
    check("without IS calls nothing is written and old tables go", not (root / "out.mge_recovery.tsv").exists())

sys.exit(1 if failures else 0)
