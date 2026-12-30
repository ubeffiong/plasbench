#!/usr/bin/env python3
"""reference_free_evidence.py: descriptive evidence about predictions for an isolate with no reference.

A synthetic isolate with three contigs of known depth, two binning tools (and one that does not bin), a graph and a fake annotation. Checks the numbers, that
anything not measured is blank with a reason (never zero), that the circularity of each metric is declared, and that reference-free evidence reaches no scorer.
"""
import csv
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import os  # noqa: E402
os.environ["REFERENCE_FREE_CHECKS"] = "off"   # the checks that need reads and programs have their own test (test_reference_free_checks.py)
import reference_free_evidence as rfe  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def write(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def build_run(t):
    data, results = t / "data", t / "results"
    names = {1: ("NODE_1_length_1000_cov_50.0", 1000), 2: ("NODE_2_length_1000_cov_150.0", 1000), 3: ("NODE_3_length_1000_cov_100.0", 1000)}
    (data / "new").mkdir(parents=True)
    (data / "new" / "contigs.fasta").write_text("".join(f">{n}\n{'ACGT' * (l // 4)}\n" for n, l in names.values()), encoding="utf-8")
    # NODE_1 and NODE_2 form a cycle; NODE_3 has no links
    (data / "new" / "assembly_graph.gfa").write_text("".join(f"S\t{n}\t*\n" for n, _ in names.values())
                                                      + f"L\t{names[1][0]}\t+\t{names[2][0]}\t+\t0M\nL\t{names[2][0]}\t+\t{names[1][0]}\t+\t0M\n", encoding="utf-8")
    write(results / "new" / "pred_mlplasmids.bins.tsv", ["bin_id", "sequence_id"], [{"bin_id": "b1", "sequence_id": names[1][0]}, {"bin_id": "b1", "sequence_id": names[2][0]},
                                                                                   {"bin_id": "b2", "sequence_id": names[3][0]}])
    write(results / "new" / "pred_gplas2_mob.bins.tsv", ["bin_id", "sequence_id"], [{"bin_id": "g1", "sequence_id": names[i][0]} for i in (1, 2, 3)])
    for tool in ("mlplasmids", "gplas2_mob", "platon"):
        (results / "new" / f"pred_{tool}.plasmid.fasta").write_text(">p\nACGTACGT\n", encoding="utf-8")
    write(t / "samples.tsv", ["sample_id", "assembly_accession", "sra_run", "organism", "gram_group"],
          [{"sample_id": "s0", "assembly_accession": "GCF_1", "sra_run": "R0"}, {"sample_id": "new", "assembly_accession": "NA", "sra_run": "R1"}])
    write(t / "scores.tsv", ["sample", "tool", "analysis_track"], [{"sample": "s0", "tool": "mlplasmids", "analysis_track": "short_read"}])
    write(t / "tool_status.tsv", ["sample", "tool", "status"], [{"sample": s, "tool": tool, "status": "completed"} for s in ("s0", "new") for tool in ("mlplasmids", "gplas2_mob", "platon")])
    return data, results


def fake_annotation(fasta, workdir):
    features = [{"sequence_id": "p", "feature_type": "replicon", "label": "IncFII"}, {"sequence_id": "p", "feature_type": "replicon", "label": "IncFIB"},
                {"sequence_id": "p", "feature_type": "mob", "label": "MOBF"}, {"sequence_id": "p", "feature_type": "amr", "label": "blaTEM"}]
    provenance = {"mob_typer": {"status": "ok"}, "abricate_replicon": {"status": "ok"}, "abricate_amr": {"status": "ok"},
                  "amrfinder": {"status": "not_evaluated", "reason": "switched off"}, "barrnap": {"status": "not_evaluated", "reason": "switched off"}}
    return features, provenance


def real_shape():
    """annotate_reference.py nests its callers under "callers"; the content metrics must read them there (they came out blank on every real run before)."""
    print("provenance as the real annotation writes it")
    features, flat = fake_annotation("x", "y")
    nested = {"amr_calls": [], "callers": flat, "feature_classes_not_evaluated": [], "features_written": 4, "insertion_sequence_loci": {}, "meaning": "m", "reference": "r", "schema_version": 1}
    saved = rfe.annotate
    try:
        rfe.annotate = lambda fasta, work: (features, nested)
        with tempfile.TemporaryDirectory() as tmp:
            fasta = Path(tmp) / "p.fasta"
            fasta.write_text(">p\nACGT\n", encoding="utf-8")
            rows = {r["metric"]: r for r in rfe.content_rows("s", "t", "short_read", fasta)}
    finally:
        rfe.annotate = saved
    check("replicon loci are counted from the nested provenance (2)", rows["replicon_loci"]["value"] == "2" and rows["replicon_loci"]["status"] == "ok", rows["replicon_loci"])
    check("relaxase and AMR loci too", rows["relaxase_loci"]["value"] == "1" and rows["amr_loci"]["value"] == "1", rows)
    check("a caller that did not run stays blank with its reason", rows["rrna_loci"]["value"] == "" and rows["rrna_loci"]["status"] == "not_evaluated", rows["rrna_loci"])
    check("a flat dict of callers is still accepted", rfe.callers_of(flat) is flat and rfe.callers_of(nested) is flat)


def main():
    real_shape()
    rfe.annotate = fake_annotation
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        data, results = build_run(t)
        rows, samples = rfe.build(str(t / "scores.tsv"), str(t / "tool_status.tsv"), str(t / "samples.tsv"), str(results), str(data), "reads_only")
        get = lambda sample, tool, category, metric: next((r for r in rows if (r["sample"], r["tool"], r["category"], r["metric"]) == (sample, tool, category, metric)), None)
        check("only the reads-only isolate is described by default", samples == ["new"] and {r["sample"] for r in rows} == {"new"}, samples)
        check("every row has the registered columns", all(set(r) == set(rfe.FIELDS) for r in rows))

        a, b = get("new", "mlplasmids", "agreement", "mean_pairwise_dissimilarity"), get("new", "gplas2_mob", "agreement", "mean_pairwise_dissimilarity")
        check("two tools that bin the assembly are compared, symmetrically", a["status"] == "ok" and a["value"] == b["value"] and float(a["value"]) > 0, (a, b))
        check("agreement says it is not independent evidence", a["tool_uses_same_evidence"] == "yes")
        check("a tool without bins is not_applicable, with no number", get("new", "platon", "agreement", "mean_pairwise_dissimilarity")["status"] == rfe.NOT_APPLICABLE
              and get("new", "platon", "agreement", "mean_pairwise_dissimilarity")["value"] == "")
        check("the number of tools compared is given", get("new", "mlplasmids", "agreement", "eligible_tools")["value"] == "2")

        # b1 = depths 50 and 150 over equal lengths: mean 100, sd 50, CV 0.5 (b2 is one contig and is left out); gplas b = 50,150,100: sd 40.82
        check("depth consistency of a bin is the length-weighted CV of its contigs", get("new", "mlplasmids", "depth_consistency", "weighted_mean_depth_cv")["value"] == "0.5000"
              and get("new", "mlplasmids", "depth_consistency", "bins_assessed")["value"] == "1", get("new", "mlplasmids", "depth_consistency", "weighted_mean_depth_cv"))
        check("and the single-bin tool gets its own value", get("new", "gplas2_mob", "depth_consistency", "max_depth_cv")["value"] == "0.4082")
        check("a tool that uses depth says so, one that does not says no", get("new", "gplas2_mob", "depth_consistency", "max_depth_cv")["tool_uses_same_evidence"] == "yes"
              and get("new", "mlplasmids", "depth_consistency", "max_depth_cv")["tool_uses_same_evidence"] == "no")
        check("a tool whose source does not say is unknown, never independent", get("new", "platon", "depth_consistency", "max_depth_cv")["tool_uses_same_evidence"] == "unknown"
              and get("new", "platon", "depth_consistency", "max_depth_cv")["status"] == rfe.NOT_APPLICABLE)

        check("a cycle in the graph is a closed bin; a contig with no links has open ends",
              get("new", "mlplasmids", "graph_closure", "bins_assessed")["value"] == "2" and get("new", "mlplasmids", "graph_closure", "bins_closed")["value"] == "1"
              and get("new", "mlplasmids", "graph_closure", "open_ends")["value"] == "2", [r for r in rows if r["category"] == "graph_closure" and r["tool"] == "mlplasmids"])
        check("the bin that holds the unlinked contig is open", get("new", "gplas2_mob", "graph_closure", "bins_closed")["value"] == "0" and get("new", "gplas2_mob", "graph_closure", "open_ends")["value"] == "2")

        check("loci are counted where a caller ran", get("new", "mlplasmids", "content", "replicon_loci")["value"] == "2" and get("new", "mlplasmids", "content", "relaxase_loci")["value"] == "1"
              and get("new", "mlplasmids", "content", "amr_loci")["value"] == "1")
        rrna = get("new", "mlplasmids", "content", "rrna_loci")
        check("a caller that did not run leaves the value blank with its status, never zero", rrna["value"] == "" and rrna["status"] == "not_evaluated", rrna)
        check("replicon evidence is circular for a tool that uses replicon markers, and not for one that is documented not to",
              get("new", "platon", "content", "replicon_loci")["tool_uses_same_evidence"] == "yes" and get("new", "mlplasmids", "content", "replicon_loci")["tool_uses_same_evidence"] == "no"
              and get("new", "platon", "content", "amr_loci")["tool_uses_same_evidence"] == "unknown", get("new", "platon", "content", "replicon_loci"))
        check("the isolate's own descriptors are listed without a tool", get("new", "", "isolate", "input_contig_count")["value"] == "3"
              and get("new", "", "isolate", "input_assembly_size_bp")["value"] == "3000" and get("new", "", "isolate", "read_depth_x")["status"] == "not_measured")
        check("no unmeasured value is zero", not [r for r in rows if r["status"] not in ("ok",) and r["value"] not in ("",)], [r for r in rows if r["status"] != "ok" and r["value"] != ""][:2])

        everything, _ = rfe.build(str(t / "scores.tsv"), str(t / "tool_status.tsv"), str(t / "samples.tsv"), str(results), str(data), "all")
        check("scope all adds the isolates that have a reference", {r["sample"] for r in everything} == {"s0", "new"})
        none, _ = rfe.build(str(t / "scores.tsv"), str(t / "tool_status.tsv"), str(t / "samples.tsv"), str(results), str(data), "off")
        check("scope off writes nothing", none == [])

        validation = results / "new" / "pred_mlplasmids.structural_evidence.validation.json"
        validation.write_text(json.dumps({"status": "validated", "validated_closure_items": [{"evidence_source": "long_read"}]}), encoding="utf-8")
        rows2, _ = rfe.build(str(t / "scores.tsv"), str(t / "tool_status.tsv"), str(t / "samples.tsv"), str(results), str(data), "reads_only")
        item = next(r for r in rows2 if r["category"] == "structural")
        check("a validated structural evidence file is reported with its source", item["value"] == "1" and item["evidence_source"] == "long_read", item)

        rfe.main(["--scores", str(t / "scores.tsv"), "--tool-status", str(t / "tool_status.tsv"), "--sample-sheet", str(t / "samples.tsv"), "--results-dir", str(results),
                  "--data-dir", str(data), "--out-prefix", str(t / "benchmark"), "--no-annotation"])
        written = read(t / "benchmark.reference_free_evidence.tsv")
        provenance = json.loads((t / "benchmark.reference_free_evidence.provenance.json").read_text(encoding="utf-8"))
        check("the table and its provenance are written", written and provenance["samples"] == ["new"] and "not a score" in provenance["meaning"].lower())
        check("--no-annotation leaves content not_evaluated", all(r["status"] == "not_evaluated" and r["value"] == "" for r in written if r["category"] == "content"))


main()
if FAILURES:
    print("REFERENCE-FREE EVIDENCE TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL REFERENCE-FREE EVIDENCE TESTS PASSED")
