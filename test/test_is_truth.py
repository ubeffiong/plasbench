#!/usr/bin/env python3
"""Reference truth catalogue (python/is_truth.py) and the mobile element summaries, on constructed cases."""
import csv
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import annotate_reference as ar  # noqa: E402
import is_context as ic  # noqa: E402
import is_retention as ir  # noqa: E402
import is_truth as it  # noqa: E402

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


def paf(path, rows):
    path.write_text("".join(f"{n}\t{b - a}\t0\t{b - a}\t+\t{t}\t20000\t{a}\t{b}\t{b - a}\t{b - a}\t{q}\n"
                            for n, t, a, b, q in rows), encoding="utf-8")


# Strand and completeness come from the callers.
isescan = ar.parse_tabular("seqID\tisBegin\tisEnd\tfamily\tstrand\ttype\np\t1\t900\tIS6\t-\tp\n",
                           {"sequence": "seqID", "start": "isBegin", "end": "isEnd", "label": "family", "strand": "strand",
                            "completeness": "type"}, "insertion_sequence", "isescan", "1")[0]
check("ISEScan's strand and partial flag are kept", (isescan["strand"], isescan["completeness"]) == ("-", "partial"), isescan)
blast = ar.parse_isfinder_blast("p\tIS26\t99\t800\t1\t800\t800\t1\t800\n", {}, "1")[0]
check("a reverse BLAST hit of the whole element is minus strand and complete", (blast["strand"], blast["completeness"]) == ("-", "complete"), blast)
check("new columns are written", ar.OUT_FIELDS[-2:] == ("strand", "completeness"))

check("both callers: high; one: moderate; partial or at a linear end: uncertain",
      [ir.is_loci.confidence("isescan+isfinder", "complete", 10, 20, 100, False), ir.is_loci.confidence("isescan", "", 10, 20, 100, False),
       ir.is_loci.confidence("isescan+isfinder", "partial", 10, 20, 100, False), ir.is_loci.confidence("isescan", "", 0, 20, 100, False),
       ir.is_loci.confidence("isescan", "", 0, 20, 100, True)] == ["high", "moderate", "uncertain", "uncertain", "moderate"])
check("distance crosses the origin of a circular sequence only", (it.distance(9900, 10000, 100, 200, 10000, True),
      it.distance(9900, 10000, 100, 200, 10000, False)) == (100, 9700))
check("feature ids are stable and specific", it.feature_id("s", "p", "insertion_sequence", "IS26", 1, 2) ==
      it.feature_id("s", "p", "insertion_sequence", "IS26", 1, 2) != it.feature_id("s", "p", "insertion_sequence", "IS26", 1, 3))

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    data, results = root / "data" / "s1", root / "results" / "s1"
    data.mkdir(parents=True)
    results.mkdir(parents=True)
    table(data / "truth.tsv", ["sequence_id", "molecule_type", "length"], [["p1", "PLASMID", 20000], ["chr", "CHROMOSOME", 20000]])
    header = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls", "strand", "completeness"]
    table(data / "truth_features.tsv", header, [
        ["p1", 2000, 2800, "insertion_sequence", "IS26", "isescan+isfinder", "1", "IS6", 2, "+", "complete"],
        ["p1", 6000, 6800, "insertion_sequence", "IS26", "isescan", "1", "IS6", 1, "-", "complete"],
        ["chr", 100, 900, "insertion_sequence", "IS26", "isescan", "1", "IS6", 1, "+", "complete"],
        ["p1", 3000, 3900, "amr", "blaKPC", "amrfinder", "1", "", "", "", ""]])
    (data / "annotation_provenance.json").write_text(json.dumps({"callers": {
        "isescan": {"status": "ok", "version": "1.7", "chromosome_searched": True}, "amrfinder": {"status": "ok"}}}), encoding="utf-8")
    table(data / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name", "parent"],
          [["p1", 2000, 6800, "composite_transposon", "Tn1", ""]])
    table(root / "scores.tsv", ["sample", "tool", "analysis_track"], [["s1", "whole", "short_read"], ["s1", "part", "short_read"]])
    table(root / "sheet.tsv", ["sample_id", "cluster_key"], [["s1", "study1"]])

    n = it.run(str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), str(root / "out"))
    features = read(root / "out.truth_mge_features.tsv")
    first = [f for f in features if f["start"] == "2000" and f["feature_type"] == "insertion_sequence"][0]
    check("the catalogue holds plasmid copies and the curated element", n == 3 and len(features) == 3, features)
    check("context: gene downstream, within 1 kb, inside the composite, on the chromosome too",
          (first["downstream_gene"], first["arg_distance"], first["arg_within_1kb"], first["composite_element"], first["on_chromosome"],
           first["copies_on_plasmid"], first["confidence"], first["validation_status"]) ==
          ("blaKPC", "200", "yes", "Tn1", "yes", "2", "high", "automated"), first)
    links = read(root / "out.arg_mge_links.tsv")
    check("only the IS within 1 kb of the gene is linked to it", [(r["gene"], r["distance"], r["gene_position"]) for r in links] ==
          [("blaKPC", "200", "downstream")], links)
    context = read(root / "out.mge_context.tsv")
    check("density and composite count per plasmid", (context[0]["is_per_10kb"], context[0]["composite_transposons"],
          context[0]["shannon_families"]) == ("1.000", "1", ""), context)
    provenance = read(root / "out.mge_provenance.tsv")
    check("provenance names each caller, run or not", [(r["caller"], r["caller_status"]) for r in provenance] ==
          [("isescan", "ok"), ("isfinder", "")], provenance)

    # "whole" keeps the transposon; "part" keeps the cargo and one IS in one record, and the other IS in a second one.
    paf(results / "whole.pred_vs_ref.paf", [("w", "p1", 1000, 8000, 60)])
    paf(results / "part.pred_vs_ref.paf", [("a", "p1", 1000, 6000, 60), ("b", "p1", 6000, 6800, 60)])
    for tool in ("whole", "part"):
        (results / f"{tool}.pred_vs_ref.all.paf").write_text("", encoding="utf-8")
    table(results / "pred_part.bins.tsv", ["bin_id", "sequence_id"], [["b1", "a"], ["b2", "b"]])
    table(results / "part.bin_matches.tsv", ["bin_id", "true_plasmid", "match_status"], [["b1", "p1", "matched"]])
    args = (str(root / "results"), str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), "", str(root / "out"))
    ic.run(*args)
    elements = {r["tool"]: r for r in read(root / "out.mge_structural_preservation.tsv")}
    check("a transposon in one record is preserved", elements["whole"]["outcome"] == "preserved", elements["whole"])
    check("a composite missing one IS from the record is partially preserved",
          (elements["part"]["outcome"], elements["part"]["is_components"], elements["part"]["is_components_recovered"]) ==
          ("partially_preserved", "2", "2"), elements["part"])
    ir.run(*args)
    preserved = {(r["tool"], r["family"]): r for r in read(root / "out.arg_mge_preservation.tsv")}
    check("linkage is summarised with its preserved share and power flag",
          (preserved[("whole", "all")]["preserved_fraction"], preserved[("whole", "IS6")]["underpowered"]) == ("1.0000", "true"), preserved)
    placement = {r["tool"]: r for r in read(root / "out.mge_placement.tsv")}
    check("placement counts the copy put in another bin", (placement["part"]["own_plasmid_bin"], placement["part"]["unmatched_bin"],
          placement["part"]["chromosomal_copies_reported_as_plasmid"]) == ("1", "1", "0"), placement["part"])
    strata = {(r["tool"], r["stratifier"], r["stratum"]): r for r in read(root / "out.mge_stratification.tsv")}
    check("results are split by density, composite presence and resistance, as exploratory",
          {("whole", "composite_transposon", "yes"), ("whole", "is_density_per_10kb", "1-2"), ("whole", "arg_near_is", "yes")} <= set(strata)
          and strata[("whole", "arg_near_is", "yes")]["status"] == "exploratory", sorted(strata))
    paf(results / "whole.pred_vs_ref.paf", [])
    paf(results / "whole.pred_vs_ref.all.paf", [("x", "p1", 2000, 2800, 0), ("x", "p1", 6000, 6800, 0)])
    ir.run(*args)
    why = {r["reason"] for r in read(root / "out.mge_recovery.tsv") if r["tool"] == "whole" and r["outcome"] == "unplaceable"}
    check("an unplaceable copy says why", why == {"several_reference_locations"}, why)

    table(data / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name", "parent", "review_status"],
          [["p1", 2000, 6800, "composite_transposon", "Tn1", "", "pending_human_review"]])
    it.run(str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), str(root / "out"))
    curated = [f for f in read(root / "out.truth_mge_features.tsv") if f["feature_type"] == "composite_transposon"][0]
    check("a curated element nobody has reviewed yet is moderate confidence and says so",
          (curated["confidence"], curated["validation_status"], curated["review_status"]) == ("moderate", "curated", "pending_human_review"), curated)
    table(data / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name", "parent", "source"],
          [["p1", 2000, 6800, "composite_transposon", "Tn1", "", "mefinder 1.1.2, predicted (a caller's prediction, not curated)"]])
    it.run(str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), str(root / "out"))
    predicted = [f for f in read(root / "out.truth_mge_features.tsv") if f["feature_type"] == "composite_transposon"][0]
    check("an element caller's output is automated, moderate at most, and never curated truth",
          (predicted["confidence"], predicted["validation_status"], predicted["review_status"]) == ("moderate", "automated", "caller_prediction")
          and predicted["caller"].startswith("mefinder"), predicted)
    table(data / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name", "parent", "review_status"],
          [["p1", 2000, 6800, "composite_transposon", "Tn1", "", "reviewed"]])
    it.run(str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), str(root / "out"))
    check("a reviewed one is high", [f["confidence"] for f in read(root / "out.truth_mge_features.tsv") if f["feature_type"] == "composite_transposon"] == ["high"])
    for status, element, expected in (("reviewed_changed", "resistance_island", "moderate"), ("reviewed_ambiguous", "composite_transposon", "uncertain")):
        table(data / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name", "parent", "review_status"],
              [["p1", 2000, 6800, element, "Tn1", "", status]])
        it.run(str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), str(root / "out"))
        got = [f["confidence"] for f in read(root / "out.truth_mge_features.tsv") if f["feature_type"] == element]
        check("a person's review '%s' gives %s confidence" % (status, expected), got == [expected], got)

    (data / "annotation_provenance.json").write_text(json.dumps({"callers": {}}), encoding="utf-8")
    (data / "truth_mobile_elements.tsv").unlink()
    it.run(str(root / "data"), str(root / "sheet.tsv"), str(root / "scores.tsv"), str(root / "out"))
    check("with no finished caller the catalogue is removed, not left or zeroed", not (root / "out.truth_mge_features.tsv").exists())

halves = [{"sequence_id": "p", "start": 0, "end": 300, "feature_type": "insertion_sequence", "name": "IS26", "family": "IS6"},
          {"sequence_id": "p", "start": 4500, "end": 5000, "feature_type": "insertion_sequence", "name": "IS26", "family": "IS6"}]
pieces = [dict(h, label="IS26", source="isescan") for h in halves]
one = ir.is_loci.join_at_origin(pieces, {"p": 5000}, {"p"})
check("the two pieces are assessed as one locus across the origin", [(f["start"], f["end"]) for f in one] == [(-500, 300)], one)
with tempfile.TemporaryDirectory() as folder:
    a = Path(folder) / "a.paf"
    every = Path(folder) / "all.paf"
    paf(a, [("r", "p", 0, 1000, 60), ("r", "p", 4000, 5000, 60)])
    every.write_text("", encoding="utf-8")
    a.write_text("r\t2000\t0\t1000\t+\tp\t5000\t4000\t5000\t1000\t1000\t60\nr\t2000\t1000\t2000\t+\tp\t5000\t0\t1000\t1000\t1000\t60\n",
                 encoding="utf-8")
    ring = ir.Prediction(str(a), str(every), {"p": 5000}, {"p"}, ir.alignment_filters({}), ir.settings())
    check("a record crossing the origin keeps it joined", ring.copy_outcome("p", -500, 300)[0] == "joined", ring.copy_outcome("p", -500, 300))

# The remaining constructed cases of the specification: truncation at either end, a gene and its IS in separate records, a wrong plasmid.
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)

    def predict(rows):
        paf(root / "a.paf", rows)
        (root / "all.paf").write_text("", encoding="utf-8")
        return ir.Prediction(str(root / "a.paf"), str(root / "all.paf"), {"p1": 20000}, set(), ir.alignment_filters({}), ir.settings())

    check("an IS cut at its left end is truncated", predict([("r", "p1", 2400, 5000, 60)]).copy_outcome("p1", 2000, 2800)[0] == "truncated")
    check("an IS cut at its right end is truncated", predict([("r", "p1", 500, 2400, 60)]).copy_outcome("p1", 2000, 2800)[0] == "truncated")
    apart = predict([("g", "p1", 500, 1950, 60), ("i", "p1", 1950, 5000, 60)])
    gene, element = (1000, 1900), (2000, 2800)
    check("gene and IS in separate records without bins", ir.linkage(apart, "p1", gene, element, None) == "separate_records")
    check("same bin is not linkage", ir.linkage(apart, "p1", gene, element, {"g": "b1", "i": "b1"}) == "same_bin_not_joined")
    check("different bins", ir.linkage(apart, "p1", gene, element, {"g": "b1", "i": "b2"}) == "different_bins")
    check("an IS binned with another plasmid is placed wrongly",
          ir.placement("joined", "i", "p1", {"i": "b2"}, {"b2": "p2"}) == "other_plasmid_bin")

sys.exit(1 if failures else 0)
