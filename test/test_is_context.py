#!/usr/bin/env python3
"""Phase 5 of the insertion sequence plan: mobile element context (python/is_context.py), on constructed cases."""
import csv
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import is_context as ic  # noqa: E402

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


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    data, results = root / "data" / "s1", root / "results" / "s1"
    data.mkdir(parents=True)
    results.mkdir(parents=True)
    random.seed(3)
    element = "".join(random.choice("ACGT") for _ in range(800))
    plasmid = "".join(random.choice("ACGT") for _ in range(20000))
    plasmid = plasmid[:2000] + element + plasmid[2800:]
    chromosome = "".join(random.choice("ACGT") for _ in range(5000))
    chromosome = chromosome[:1000] + ic.reverse_complement(element) + chromosome[1800:]
    (data / "reference.fna").write_text(f">p1\n{plasmid}\n>chr\n{chromosome}\n", encoding="utf-8")
    table(data / "truth.tsv", ["sequence_id", "molecule_type", "length"], [["p1", "PLASMID", 20000], ["chr", "CHROMOSOME", 5000]])
    header = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls"]
    table(data / "truth_features.tsv", header, [["p1", 2000, 2800, "insertion_sequence", "IS26", "isescan+isfinder", "1", "IS6", 2],
                                                 ["chr", 1000, 1800, "insertion_sequence", "IS26", "isfinder", "1", "", 1],
                                                 ["p1", 1000, 1900, "amr", "blaKPC", "amrfinder", "1", "", ""],
                                                 ["p1", 3000, 3900, "amr", "sul1", "amrfinder", "1", "", ""],
                                                 ["p1", 100, 400, "replicon", "IncF", "abricate", "1", "", ""]])
    table(data / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name", "parent"],
          [["p1", 1000, 3900, "composite_transposon", "Tn1", ""], ["p1", 6000, 9000, "integron", "In1", ""],
           ["p1", 6100, 6900, "gene_cassette", "a", "In1"], ["p1", 7000, 7900, "gene_cassette", "b", "In1"],
           ["p1", 12000, 13000, "unit_transposon", "Tn2", ""]])
    # One record from 500 to 3000 (IS and its left gene whole, the right gene not), one holding the integron, nothing at Tn2.
    rows = [("r1", 2500, 500, 3000), ("r2", 3500, 5800, 9300)]
    (results / "tool.pred_vs_ref.paf").write_text("".join(
        f"{n}\t{length}\t0\t{length}\t+\tp1\t20000\t{a}\t{b}\t{length}\t{length}\t60\n" for n, length, a, b in rows), encoding="utf-8")
    (results / "tool.pred_vs_ref.all.paf").write_text("", encoding="utf-8")
    table(root / "scores.tsv", ["sample", "tool", "analysis_track"], [["s1", "tool", "short_read"]])
    table(root / "sheet.tsv", ["sample_id", "cluster_key", "organism"], [["s1", "study1", "Escherichia coli"]])
    args = (str(root / "results"), str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), "", str(root / "out"))
    ic.run(*args)
    elements = {r["name"]: r for r in read(root / "out.mge_structural_preservation.tsv")}
    check("a composite transposon cut by the record end is broken", elements["Tn1"]["outcome"] == "broken", elements["Tn1"])
    check("an integron inside one record is kept, with its cassette order", (elements["In1"]["outcome"], elements["In1"]["cassettes"],
          elements["In1"]["cassette_order_kept"]) == ("preserved", "2", "yes"), elements["In1"])
    check("an element nothing covers is missing", elements["Tn2"]["outcome"] == "missing", elements["Tn2"])
    neighbours = {r["side"]: r for r in read(root / "out.is_neighbours.tsv")}
    check("the genes beside the IS are the nearest on each side", (neighbours["left"]["gene"], neighbours["right"]["gene"]) == ("blaKPC", "sul1"),
          neighbours)
    check("one stays with it and one does not", (neighbours["left"]["kept"], neighbours["right"]["kept"]) == ("yes", "no"), neighbours)
    plasmids = read(root / "out.is_plasmids.tsv")
    check("replicons sit beside the IS families", (plasmids[0]["replicons"], plasmids[0]["is_families"], plasmids[0]["is_copies"]) ==
          ("IncF", "IS6", "1"), plasmids)
    shared = read(root / "out.is_shared.tsv")
    check("an IS on plasmid and chromosome is reported as shared, identical on either strand",
          [(r["element"], r["plasmid_copies"], r["chromosome_copies"], r["similarity_max"]) for r in shared] == [("IS26", "1", "1", "1.0000")], shared)
    summary = {(r["measure"], r["group"]): r for r in read(root / "out.is_context_summary.tsv")}
    check("the summary counts by element type and marks small numbers", summary[("element", "integron")]["preserved"] == "1"
          and summary[("element", "integron")]["underpowered"] == "true", summary)

    table(data / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name"], [["p1", 1, 99999, "integron", "x"]])
    try:
        ic.run(*args)
        check("a curated interval outside the sequence is refused", False)
    except ValueError as exc:
        check("a curated interval outside the sequence is refused", "not inside" in str(exc), exc)

sys.exit(1 if failures else 0)
