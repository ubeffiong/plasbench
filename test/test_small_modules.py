#!/usr/bin/env python3
"""Unit tests for six small python/ modules that no other test referenced.

  report_post.run                      steps run in order; a missing step is skipped by name, a broken one is not hidden
  long_read_support                    mean depth per truth replicon from a PAF (hand-computed), with the MAPQ cut-off
  review_candidate_cohort              enriched table, per-BioProject / per-organism balance limits, study-dependence counts
  validate_structural_evidence         closure needs a closed/circular value, positive supporting_reads and an accepted source
  write_operational_override_report    an explicit --tool override is never presented as an evidence-gated choice
  discover_design_cohort               slug / read_rows / complete_genomes paging and ordering; main() accepts one isolate with
                                       NCBI replaced by fakes and rejects reused BioProjects and ledger BioSamples
"""
import csv
import json
import os
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(HERE, "..", "python")
sys.path.insert(0, PY)

FAILED = []


def check(name, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + name + ("" if ok else "  " + str(detail)))
    if not ok:
        FAILED.append(name)


def script(name, *args):
    return subprocess.run([sys.executable, os.path.join(PY, name), *args], capture_output=True, text=True, encoding="utf-8")


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def table(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def test_report_post(tmp):
    import report_post
    order = []
    for name in ("fake_step_a", "fake_step_b"):
        module = types.ModuleType(name)
        module.transform = (lambda tag: lambda page: (order.append(tag), page + tag)[1])(name[-1])
        sys.modules[name] = module
    collapse_only = types.ModuleType("fake_step_c")
    collapse_only.collapse = lambda page: page + "c"
    sys.modules["fake_step_c"] = collapse_only
    saved = report_post.STEPS
    try:
        report_post.STEPS = ["fake_step_a", "no_such_step_module", "fake_step_c", "fake_step_b"]
        result = report_post.run("p")
        check("steps run in listed order, a missing step is skipped, collapse() is the fallback", result == "pacb" and order == ["a", "b"], (result, order))
        broken = types.ModuleType("fake_step_broken")
        broken.transform = lambda page: 1 / 0
        sys.modules["fake_step_broken"] = broken
        report_post.STEPS = ["fake_step_broken"]
        try:
            report_post.run("p")
            check("a step that raises fails the run", False)
        except ZeroDivisionError:
            check("a step that raises fails the run", True)
        # A step that is installed but itself imports a missing module is an error, not a skip.
        write(os.path.join(tmp, "fake_step_badimport.py"), "import module_that_does_not_exist_anywhere\n")
        sys.path.insert(0, tmp)
        report_post.STEPS = ["fake_step_badimport"]
        try:
            report_post.run("p")
            check("a missing dependency inside a step is not swallowed", False)
        except ModuleNotFoundError as exc:
            check("a missing dependency inside a step is not swallowed", exc.name == "module_that_does_not_exist_anywhere", exc.name)
    finally:
        report_post.STEPS = saved
    check("the shipped steps are condense then collapse", saved == ["report_condense", "report_collapse"], saved)
    check("the shipped steps run on a bare page", isinstance(report_post.run("<html></html>"), str))


def test_long_read_support(tmp):
    truth = os.path.join(tmp, "truth.tsv")
    write(truth, "sequence_id\tlength\npA\t1000\npB\t500\npC\t200\n")
    paf = os.path.join(tmp, "reads.paf")
    row = "{q}\t9000\t0\t9000\t+\t{t}\t{tl}\t{ts}\t{te}\t100\t100\t{mq}\n"
    write(paf, row.format(q="r1", t="pA", tl=1000, ts=0, te=800, mq=60)
          + row.format(q="r2", t="pA", tl=1000, ts=500, te=1000, mq=30)
          + row.format(q="r2", t="pA", tl=1000, ts=0, te=100, mq=30)       # same read again: depth counts, the read counts once
          + row.format(q="r3", t="pB", tl=500, ts=0, te=500, mq=19)        # below --min-mapq 20: ignored
          + row.format(q="r4", t="not_in_truth", tl=900, ts=0, te=900, mq=60))
    out = os.path.join(tmp, "support.tsv")
    run = script("long_read_support.py", "--paf", paf, "--truth", truth, "--out", out)
    rows = {r["sequence_id"]: r for r in table(out)} if run.returncode == 0 else {}
    check("long_read_support exits 0", run.returncode == 0, run.stderr)
    # pA: (800 + 500 + 100) bp over 1000 bp = 1.40 from 2 distinct reads; pB's only read is below the MAPQ cut-off; pC has no reads
    check("pA mean depth is 1.40 from 2 reads", rows.get("pA", {}).get("mean_depth") == "1.40" and rows["pA"]["reads"] == "2", rows.get("pA"))
    check("a read below --min-mapq adds nothing", rows.get("pB", {}).get("mean_depth") == "0.00" and rows["pB"]["reads"] == "0", rows.get("pB"))
    check("a replicon with no reads is reported with depth 0.00", rows.get("pC", {}).get("mean_depth") == "0.00", rows.get("pC"))
    check("a target absent from the truth table is not reported", "not_in_truth" not in rows and len(rows) == 3, list(rows))
    low = os.path.join(tmp, "support_low.tsv")
    script("long_read_support.py", "--paf", paf, "--truth", truth, "--min-mapq", "0", "--out", low)
    check("--min-mapq 0 admits the low-MAPQ read", {r["sequence_id"]: r["mean_depth"] for r in table(low)}["pB"] == "1.00")


def test_review_candidate_cohort(tmp):
    cands = os.path.join(tmp, "cands.tsv")
    write(cands, "sample_id\torganism\tbioproject\n"
                 "s1\tEscherichia coli\tPRJ1\ns2\tEscherichia coli\tPRJ1\ns3\tEscherichia coli\tPRJ1\n"
                 "s4\tEscherichia coli\tPRJ2\ns5\tKlebsiella pneumoniae\tPRJ3\n")
    out = os.path.join(tmp, "review")
    run = script("review_candidate_cohort.py", "--candidates", cands, "--out-dir", out, "--max-per-bioproject", "2", "--max-per-organism", "3")
    check("review_candidate_cohort exits 0", run.returncode == 0, run.stderr)
    enriched = table(os.path.join(out, "candidates.enriched.tsv"))
    short = table(os.path.join(out, "balanced_shortlist.pending_review.tsv"))
    dependence = {r["bioproject"]: r["candidate_count"] for r in table(os.path.join(out, "study_dependence.tsv"))}
    check("every candidate is kept, none is approved automatically",
          len(enriched) == 5 and {r["candidate_status"] for r in enriched} == {"metadata_qualified"}
          and {r["origin_review"] for r in enriched} == {"needs_curator_review"}, enriched)
    check("every row carries both unverified flags", all(r["review_flags"] == "origin_unverified;publication_unverified" for r in enriched))
    # Sorted by organism, bioproject, sample: E. coli s1,s2 (PRJ1 cap 2), s3 dropped, s4 (PRJ2) is the 3rd E. coli; then K. pneumoniae s5
    check("the shortlist honours the per-BioProject cap", [r["sample_id"] for r in short] == ["s1", "s2", "s4", "s5"], [r["sample_id"] for r in short])
    check("shortlist rows are marked pending manual review", {r["candidate_status"] for r in short} == {"balanced_shortlist_pending_manual_review"})
    check("study dependence counts every candidate per BioProject", dependence == {"PRJ1": "3", "PRJ2": "1", "PRJ3": "1"}, dependence)
    capped = os.path.join(tmp, "review2")
    script("review_candidate_cohort.py", "--candidates", cands, "--out-dir", capped, "--max-per-bioproject", "9", "--max-per-organism", "2")
    check("the per-organism cap limits one organism", [r["sample_id"] for r in table(os.path.join(capped, "balanced_shortlist.pending_review.tsv"))] == ["s1", "s2", "s5"])
    bad = script("review_candidate_cohort.py", "--candidates", cands, "--out-dir", capped, "--max-per-bioproject", "0")
    check("a non-positive balance limit is refused", bad.returncode != 0 and "positive balance limits" in bad.stderr, bad.stderr)


def test_validate_structural_evidence(tmp):
    fasta = os.path.join(tmp, "pred.fasta")
    write(fasta, ">c1 description\nACGT\n>c2\nACGT\n")
    header = "record_id\tevidence_type\tevidence_value\tevidence_source\tevidence_version\tsupporting_reads\n"

    def run(body, name):
        evidence = os.path.join(tmp, name + ".tsv")
        out = os.path.join(tmp, name + ".json")
        write(evidence, header + body)
        done = script("validate_structural_evidence.py", "--evidence", evidence, "--pred-fasta", fasta, "--out", out)
        return done, (load(out) if os.path.exists(out) else None)

    done, report = run("c1\tclosure\tcircular\tlong_read\tv1\t5\nc2\treplicon\tIncF\tmob_typer\t3.1\t\n", "good")
    check("source-backed closure and a replicon row validate", done.returncode == 0 and report["status"] == "validated" and not report["errors"], (done.stderr, report))
    check("only the closure row is listed as validated closure",
          [i["record_id"] for i in report["validated_closure_items"]] == ["c1"] and [i["closure_validated"] for i in report["items"]] == [True, False], report)
    check("the report says it is provenance, not confirmation", "not independent biological confirmation" in report["meaning"])
    cases = [
        ("closure without supporting reads", "c1\tclosure\tclosed\tlong_read\tv1\t0\n", "closure needs"),
        ("closure from an unaccepted source", "c1\tclosure\tclosed\tshort_read\tv1\t4\n", "closure needs"),
        ("closure with a non-closed value", "c1\tclosure\topen\tlong_read\tv1\t4\n", "closure needs"),
        ("a record absent from the prediction FASTA", "zzz\treplicon\tIncF\tmob\t1\t\n", "absent from prediction FASTA"),
        ("an unsupported evidence type", "c1\tmagic\tyes\tmob\t1\t\n", "unsupported evidence_type"),
        ("a missing source version", "c1\treplicon\tIncF\tmob\t\t\n", "evidence_source and evidence_version"),
    ]
    for index, (label, row, needle) in enumerate(cases):
        done, report = run(row, "bad%d" % index)
        check("rejected: " + label, done.returncode != 0 and report["status"] == "invalid" and any(needle in e for e in report["errors"]), (done.stderr, report))
    evidence = os.path.join(tmp, "nocols.tsv")
    write(evidence, "record_id\tevidence_type\nc1\tclosure\n")
    done = script("validate_structural_evidence.py", "--evidence", evidence, "--pred-fasta", fasta, "--out", os.path.join(tmp, "nocols.json"))
    check("missing required columns are named", done.returncode != 0 and "missing required columns" in done.stderr and "evidence_source" in done.stderr, done.stderr)


def test_write_operational_override_report(tmp):
    out = os.path.join(tmp, "nested", "selection.json")
    run = script("write_operational_override_report.py", "--sample-id", "iso1", "--tool", "unicycler_x", "--analysis-track", "hybrid",
                 "--organism", "Escherichia coli", "--gram-group", "negative", "--out", out)
    report = load(out) if run.returncode == 0 else {}
    check("the override report is written (parents created)", run.returncode == 0 and bool(report), run.stderr)
    check("it records the named tool, sample, track and organism",
          (report.get("selected_tool"), report.get("sample"), report.get("analysis_track"), report.get("organism"), report.get("gram_group"))
          == ("unicycler_x", "iso1", "hybrid", "Escherichia coli", "negative"), report)
    check("it never claims an evidence-gated choice or available truth",
          report.get("selection_type") == "explicit_tool_override" and report.get("truth_available") is False
          and report.get("confidence_tier") == "confirmation_required" and report.get("long_read_confirmation_required") is True, report)
    check("it states the limitations", any("explicitly requested" in text for text in report.get("limitations", [])) and "generated_at" in report)
    check("no plasmid_novelty without a candidate FASTA", "plasmid_novelty" not in report)
    bad = script("write_operational_override_report.py", "--sample-id", "x", "--tool", "t", "--analysis-track", "nanopore", "--out", out)
    check("an unknown analysis track is refused", bad.returncode != 0)


def test_discover_design_cohort(tmp):
    import discover_design_cohort as ddc
    check("slug lowercases and collapses punctuation", ddc.slug("Escherichia coli K-12 / SAMN01") == "escherichia_coli_k_12_samn01" and ddc.slug("--A  b--") == "a_b")
    ledger = os.path.join(tmp, "ledger.tsv")
    write(ledger, "# comment line\n\nbiosample\tnote\nSAMN9\told\n")
    check("read_rows skips comments and blank lines; a missing file is empty",
          ddc.read_rows(ledger) == [{"biosample": "SAMN9", "note": "old"}] and ddc.read_rows(os.path.join(tmp, "absent")) == [] and ddc.read_rows(None) == [])

    pages = [{"reports": [{"accession": "GCA_1", "assembly_info": {"release_date": "2020-01-01"}},
                          {"accession": "GCA_2", "assembly_info": {"release_date": "2024-05-05"}}], "next_page_token": "t2"},
             {"reports": [{"accession": "GCA_3", "assembly_info": {"release_date": "2022-02-02"}}]}]
    calls = []

    class FakeClient:
        def get(self, url, params=None, label=""):
            calls.append(url + " " + " ".join(f"{k}={v}" for k, v in sorted((params or {}).items())))
            return pages[len(calls) - 1]

    real_clients, real_sleep = dict(ddc._CLIENTS), ddc.time.sleep
    ddc._CLIENTS.clear()
    ddc._CLIENTS[None] = FakeClient()
    ddc.time.sleep = lambda s: None
    try:
        got = ddc.complete_genomes("Escherichia coli", None, 10)
        check("complete_genomes follows the page token and returns newest first",
              [r["accession"] for r in got] == ["GCA_2", "GCA_3", "GCA_1"] and len(calls) == 2, ([r["accession"] for r in got], calls))
        check("the request asks for complete genomes of the quoted taxon", "Escherichia%20coli" in calls[0] and "complete_genome" in calls[0], calls[0])
        calls.clear()
        check("paging stops once max_reports are in hand (the second page is never requested)",
              [r["accession"] for r in ddc.complete_genomes("Escherichia coli", None, 2)] == ["GCA_2", "GCA_1"] and len(calls) == 1, calls)
    finally:
        ddc._CLIENTS.clear()
        ddc._CLIENTS.update(real_clients)
        ddc.time.sleep = real_sleep

    def report(acc, sample, project, method="Flye v2.9; Medaka", tech="Oxford Nanopore; Illumina"):
        return {"accession": acc, "organism": {"organism_name": "Escherichia coli X"},
                "assembly_info": {"biosample": {"accession": sample}, "bioproject_lineage": [{"bioprojects": [{"accession": project}]}],
                                  "assembly_method": method, "sequencing_tech": tech, "release_date": "2024-01-01"}}

    reports = [report("GCA_A", "SAMN_NEW", "PRJ_NEW"), report("GCA_B", "SAMN_NEW2", "PRJ_USED"), report("GCA_C", "SAMN9", "PRJ_OTHER"),
               report("GCA_D", "SAMN_NEW3", "PRJ_D", method="SPAdes", tech="Illumina")]
    existing = os.path.join(tmp, "existing.tsv")
    write(existing, "sample_id\tbiosample\tbioproject\torganism\ttruth_assembly_strategy\ne1\tSAMN_E\tPRJ_USED\tEscherichia coli K\tlong_read_only\n")
    out, evidence = os.path.join(tmp, "design.tsv"), os.path.join(tmp, "design.evidence.tsv")
    saved = (ddc.net_require, ddc.complete_genomes, ddc.runinfo_for_biosample, ddc.verify_row, ddc.time.sleep, sys.argv)
    verified = []
    ddc.net_require = lambda *a, **k: None
    ddc.complete_genomes = lambda taxon, key, limit: reports
    ddc.runinfo_for_biosample = lambda biosample, _t, key: [{"Run": "SRR_" + biosample, "Platform": "ILLUMINA", "LibraryLayout": "PAIRED"}]
    ddc.verify_row = lambda row, _t, key: (verified.append(row["biosample"]), {"errors": []})[1]
    ddc.time.sleep = lambda s: None
    sys.argv = ["discover_design_cohort.py", "--species", "Escherichia coli", "--target-clusters", "3", "--existing", existing,
                "--ledger", ledger, "--out", out, "--evidence-out", evidence, "--api-key", "k"]
    try:
        ddc.main()
    finally:
        ddc.net_require, ddc.complete_genomes, ddc.runinfo_for_biosample, ddc.verify_row, ddc.time.sleep, sys.argv = saved
    rows, ev = table(out), table(evidence)
    # Needs 3 - 1 existing cluster = 2; PRJ_USED and the ledger's SAMN9 are refused, the short-read-first assembly is not accepted
    check("only the unused long-read-first isolate is accepted", [r["biosample"] for r in rows] == ["SAMN_NEW"], rows)
    check("the accepted row records the benchmark reads as the polishing reads",
          rows[0]["truth_polish_reads"] == "same_as_benchmark" and rows[0]["truth_quality_tier"] == "B" and rows[0]["sra_run"] == "SRR_SAMN_NEW"
          and rows[0]["sample_id"] == "escherichia_coli_samn_new" and rows[0]["truth_assembly_strategy"] == "long_read_first_hybrid", rows[0])
    check("the used BioProject and the ledgered BioSample were never verified online", verified == ["SAMN_NEW"], verified)
    check("an evidence row is written for the accepted isolate",
          len(ev) == 1 and ev[0]["bioproject"] == "PRJ_NEW" and "exactly 1 paired Illumina run" in ev[0]["evidence"], ev)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        for fn in (test_report_post, test_long_read_support, test_review_candidate_cohort, test_validate_structural_evidence,
                   test_write_operational_override_report, test_discover_design_cohort):
            sub = os.path.join(tmp, fn.__name__)
            os.mkdir(sub)
            fn(sub)
    if FAILED:
        print("FAILED: " + ", ".join(FAILED))
        sys.exit(1)
    print("ALL SMALL-MODULE TESTS PASSED")


if __name__ == "__main__":
    main()
