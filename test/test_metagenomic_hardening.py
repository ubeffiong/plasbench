#!/usr/bin/env python3
"""Each defect found in the 2026-12-03 review of the metagenomic track, and the new metrics, with exact values."""
import csv
import gzip
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))
from meta_common import standards, validate_classification, validate_prediction, validate_truth  # noqa: E402
from meta_report import build_report  # noqa: E402
from meta_score import average_precision, score_classification, score_prediction  # noqa: E402

META = ROOT / "python" / "metagenomics.py"
BIN = ["predicted_bin_id", "contig_id", "graph_path", "orientation", "path_confidence", "plasmid_score", "ambiguity_status", "source_tool"]
MANIFEST = ["community_id", "sample_id", "information_regime", "truth_status", "truth_contigs_tsv"]


def write(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, delimiter="\t", fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def table(path):
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def bins(*pairs):
    return [{"predicted_bin_id": b, "contig_id": c, "graph_path": "", "orientation": "?", "path_confidence": "1", "plasmid_score": "1",
             "ambiguity_status": "resolved", "source_tool": "t"} for b, c in pairs]


def truth_rows(*items):
    return {c: {"contig_id": c, "truth_bin_id": b, "biological_class": k, "length": str(n)} for c, b, k, n in items}


def score(*args):
    return subprocess.run([sys.executable, str(META), "score", *args], capture_output=True, text=True)


def metrics():
    truth = truth_rows(("p1a", "p1", "plasmid", 9000), ("p1b", "p1", "plasmid", 1000), ("p2", "p2", "plasmid", 5000),
                       ("c1", "g", "chromosome", 20000), ("c2", "g", "chromosome", 20000))
    _, summary, plasmids = score_prediction(bins(("b1", "p1a"), ("b2", "p2"), ("b2", "c1")), truth, "x", "t")
    assert summary["bin_precision"] == round(2 / 3, 6) and summary["bin_recall"] == round(2 / 3, 6), summary
    assert summary["bp_precision"] == round(14000 / 34000, 6) and summary["bp_recall"] == round(14000 / 15000, 6), summary
    tiers = {row["truth_plasmid_id"]: row["quality_tier"] for row in plasmids}
    assert tiers == {"p1": "near_complete", "p2": "partial"}, tiers       # p1: 90% of its bp in a pure bin; p2's bin is mostly chromosome
    assert summary["nc_plasmids"] == 1 and summary["false_positive_contig_rate"] == 0.5 and summary["false_positive_bp_rate"] == 0.5
    assert summary["amber_completeness_bp"] == round((0.9 + 1.0) / 2, 6) and summary["amber_purity_bp"] == round((1.0 + 0.8) / 2, 6), summary
    # nothing predicted: recall and F1 are 0, precision undefined
    _, empty, _ = score_prediction([], truth, "x", "t")
    assert empty["bin_precision"] == "" and empty["bin_recall"] == 0 and empty["bin_f1"] == 0, empty
    # a negative control: undefined recall, and a false-positive rate that separates tools
    negative = truth_rows(("c1", "g", "chromosome", 100), ("c2", "g", "chromosome", 100))
    _, quiet, _ = score_prediction([], negative, "x", "t")
    _, noisy, _ = score_prediction(bins(("b", "c1")), negative, "x", "t")
    assert quiet["bin_f1"] == "" and quiet["false_positive_contig_rate"] == 0 and noisy["false_positive_contig_rate"] == 0.5
    # a repeat shared by two plasmids is neither a split nor a merge
    shared = truth_rows(("a", "p1", "plasmid", 1000), ("r", "p1|p2", "plasmid", 500), ("b", "p2", "plasmid", 1000))
    _, both, _ = score_prediction(bins(("x", "a"), ("x", "r"), ("y", "b"), ("y", "r")), shared, "x", "t")
    assert both["split_truth_bins"] == 0 and both["merge_predicted_bins"] == 0 and both["bin_f1"] == 1.0, both
    assert average_precision([(0.9, True), (0.8, False), (0.7, True)]) == (1 + 2 / 3) / 2
    # linear time: the old classification recall was quadratic (8,000 contigs took 5 s)
    many = truth_rows(*[(f"c{i}", "g", "chromosome", 1000) for i in range(60000)])
    calls = [{"contig_id": c, "predicted_class": "chromosome", "uncertainty_status": "resolved", "plasmid_probability": "0",
              "supported_classes": ""} for c in many]
    started = time.time()
    score_classification(calls, many, "x", "t")
    score_prediction(bins(*[(f"b{i // 3}", f"c{i}") for i in range(9000)]), many, "x", "t")
    assert time.time() - started < 20, "scoring is no longer linear"


def inputs(tmp):
    bad = tmp / "truth.tsv"
    write(bad, ["contig_id", "truth_bin_id", "biological_class"], [{"contig_id": "a", "truth_bin_id": "", "biological_class": "plasmid"}])
    try:
        validate_truth(bad)
    except ValueError as exc:
        assert "empty truth_bin_id" in str(exc)
    else:
        raise AssertionError("a plasmid contig without a plasmid name used to score F1 1.0")
    header = tmp / "none.bins.tsv"
    header.write_text("\t".join(BIN) + "\n", encoding="utf-8")
    assert validate_prediction(header) == []
    classes = tmp / "none.classification.tsv"
    classes.write_text("contig_id\tpredicted_class\tplasmid_probability\tchromosome_probability\tphage_probability\tuncertainty_status\tsource_tool\n",
                       encoding="utf-8")
    assert validate_classification(classes) == []


def end_to_end(tmp):
    work = tmp / "e2e"
    write(work / "truth.tsv", ["contig_id", "truth_bin_id", "biological_class"], [{"contig_id": "p", "truth_bin_id": "p1", "biological_class": "plasmid"}])
    rows = [{"community_id": f"com{i}", "sample_id": "s", "information_regime": "single_sample", "truth_status": "synthetic",
             "truth_contigs_tsv": "truth.tsv"} for i in range(7)]
    write(work / "sheet.tsv", MANIFEST, rows)
    for i in range(7):
        write(work / "pred" / "good" / f"com{i}.bins.tsv", BIN, bins(("b", "p")))
        write(work / "pred" / "silent" / f"com{i}.bins.tsv", BIN, [])
    write(work / "pred" / "partial" / "com0.bins.tsv", BIN, bins(("b", "p")))
    write(work / "pred" / "partial" / "com1.bins.tsv", BIN, bins(("b", "NODE_wrong")))
    (work / "pred" / "partial" / "com2.failed").write_text("ran out of memory\n", encoding="utf-8")
    write(work / "pred" / "good" / "typo_community.bins.tsv", BIN, [])
    out = work / "out"
    result = score("--manifest", str(work / "sheet.tsv"), "--predictions-dir", str(work / "pred"), "--out-dir", str(out))
    assert result.returncode == 0, result.stderr
    assert "typo_community" in result.stderr and "none of the 1 contig IDs" in result.stderr, result.stderr
    summary = {(r["community_id"], r["tool"]): r for r in table(out / "metagenomics.summary.tsv")}
    assert summary["com1", "partial"]["status"] == "failed" and summary["com2", "partial"]["reason"] == "ran out of memory"
    assert summary["com3", "partial"]["status"] == "missing" and summary["com3", "partial"]["bin_f1"] == ""
    assert summary["com0", "silent"]["status"] == "scored" and float(summary["com0", "silent"]["bin_f1"]) == 0
    methods = {(r["tool"], r["metric"]): r for r in table(out / "metagenomics.method_summary.tsv")}
    partial = methods["partial", "bin_f1"]
    assert (partial["scored"], partial["missing"], partial["failed"]) == ("1", "4", "2"), partial
    assert float(partial["mean"]) == 1.0 and float(partial["mean_missing_as_zero"]) == round(1 / 7, 6)
    assert "no interval" in partial["note"] and methods["good", "bin_f1"]["ci_low"] != ""
    pairs = {(r["tool_a"], r["tool_b"]): r for r in table(out / "metagenomics.paired_comparisons.tsv")}
    assert pairs["good", "silent"]["p_value_holm"] != "" and pairs["good", "partial"]["p_value"] == "" and "no test" in pairs["good", "partial"]["note"]
    record = json.loads((out / "metagenomics.run_manifest.json").read_text(encoding="utf-8"))
    hashed = {Path(i["path"]).name for i in record["input_identities"]}
    assert {"sheet.tsv", "truth.tsv", "com0.bins.tsv"} <= hashed, hashed
    assert record["plasbench_version"] and "nc_min_precision" in record["thresholds"]
    assert not list(out.glob("*.part"))
    # the bundled review sheets have mock rows without truth: kept, unranked, not an error
    for name in ("metagenomics-real-v1.tsv", "metagenomics-physical-mock-v1.tsv"):
        result = score("--manifest", str(ROOT / "cohorts" / name), "--predictions-dir", str(work / "pred"), "--out-dir", str(work / name))
        assert result.returncode == 0, (name, result.stderr)
    return out


def report_script(out):
    document = (out / "metagenomics.report.html").read_text(encoding="utf-8")
    script = document.split("<script>")[1].split("</script>")[0]
    node = shutil.which("node")
    if not node:
        print("SKIP: node is not installed; the report script is not parsed")
        return
    # run it against a minimal page object: a syntax error or a missing name fails here
    harness = ("const store={};const el=id=>store[id]??={innerHTML:'',textContent:'',value:'',onchange:null,onclick:null};"
               "globalThis.document={getElementById:el,querySelectorAll:()=>[],createElement:()=>({click(){}})};\n" + script +
               "\nif(!el('method-table').innerHTML.includes('<table'))throw new Error('no table rendered');"
               "if(!el('heatmap-reconstruction').innerHTML.includes('missing'))throw new Error('missing results are not shown');")
    result = subprocess.run([node, "-"], input=harness, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert result.returncode == 0, result.stderr[-2000:]


def helpers(tmp):
    gff = tmp / "m.gff"
    gff.write_text("##gff-version 3\nc\tx\tdevice_protein\t1\t9\t.\t+\t.\tproduct=dimethyladenosine transferase\n"
                   "c\tx\tICE\t1\t9\t.\t+\t.\tproduct=element\nbroken line\n", encoding="utf-8")
    out = tmp / "evidence.tsv"
    command = [sys.executable, str(ROOT / "python" / "import_mobilome_evidence.py"), "--gff", str(gff), "--community", "c", "--sample", "s",
               "--out", str(out)]
    for _ in range(2):
        result = subprocess.run(command, capture_output=True, text=True)
        assert result.returncode == 0 and "skipped 1 line" in result.stderr, result.stderr
    rows = table(out)
    assert [r["evidence_role"] for r in rows] == ["functional_context", "mobile_element_context"], rows
    raw = tmp / "ppr.csv"
    raw.write_text("Header,phage_score,chromosome_score,plasmid_score,Possible_source\n,0,0,1,plasmid\n", encoding="utf-8")
    result = subprocess.run([sys.executable, str(ROOT / "python" / "normalize_metagenomic_classifier.py"), "--tool", "ppr_meta", "--input", str(raw),
                             "--out", str(tmp / "x.tsv")], capture_output=True, text=True)
    assert result.returncode == 2 and "empty contig identifier" in result.stderr and "Traceback" not in result.stderr, result.stderr
    from materialize_bmock12_truth import decompress
    archive, target = tmp / "a.gz", tmp / "a.fasta"
    with gzip.open(archive, "wb") as handle:
        handle.write(b">c\nACGTACGT\n")
    target.write_bytes(b">c\nAC")           # cut short by an interrupted run
    decompress(archive, target)
    assert target.read_bytes() == b">c\nACGTACGT\n"


def command_line(tmp):
    from plasbench import cli, cli_meta, cohort_about, netgate
    parser = cli.build_parser()
    parser.parse_args(["metagenomics", "score", "-s", "a", "-p", "b", "--out-dir", "c"])
    for name in ("metagenomics-real-v1", "real-v1", "metagenomics-physical-mock-v1"):
        assert cli_meta.cohort_sheet(ROOT, name).is_file()
    try:
        cli_meta.cohort_sheet(ROOT, "metagenomics-real-v1.accessions")
    except ValueError:
        pass
    else:
        raise AssertionError("the accession ledger is not a community sheet")
    for command in cohort_about.next_steps("metagenomics-real-v1", "metagenomic"):
        args = parser.parse_args(command.split()[1:])
        if args.command == "run":
            assert args.predictions_dir
    assert netgate.run_needs_download(["run", "-m", "meta", "--cohort", "bmock12", "-p", "x"])
    assert not netgate.run_needs_download(["run", "-m", "meta", "-s", "x", "-p", "y"])
    call = [sys.executable, "-c", "from plasbench.cli import main; main()", "--project-root", str(ROOT), "run", "-m", "meta", "-s", "x", "-p", "y"]
    for extra in (["--max-isolates", "2"], ["--submit-profile", "p.json"], ["--platon", "on"]):
        result = subprocess.run(call + extra, cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 2 and "isolate runs" in result.stderr, (extra, result.stderr)
    result = subprocess.run([sys.executable, "-c", "from plasbench.cli import main; main()", "--project-root", str(ROOT), "run", "--meta-tools",
                             "genomad"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 2 and "need --mode meta" in result.stderr, result.stderr


def registry():
    entries = standards()
    from meta_stats import EXTRA, PRIMARY
    for kind, primary in PRIMARY.items():
        for metric in (primary,) + EXTRA[kind]:
            assert metric in entries, f"metric {metric} has no entry in config/metagenomic_standards.tsv"
    for entry in entries.values():
        assert entry["definition"] and entry["source"] and re.fullmatch(r"\d{4}-\d\d-\d\d", entry["last_reviewed"]), entry
    used = set(re.findall(r'limits\["(\w+)"\]', "".join((ROOT / "python" / n).read_text(encoding="utf-8")
                                                        for n in ("meta_score.py", "meta_stats.py", "meta_truth.py", "meta_adapters.py"))))
    assert used <= {k for k, v in entries.items() if v["kind"] == "threshold"}, used


def assistant(tmp):
    """The shipped help index answers metagenomic questions from the guides, and a community sheet is not reported as a broken isolate sheet."""
    from plasbench import ai_actions, ai_folder, ai_kb
    kb = ai_kb.load()
    for question in ("How do I score a metagenomic community?", "What does near-complete plasmid mean in the metagenomic report?",
                     "metagenomic predictions have no contig ID in the assembly", "Which metagenomic adapters have been run on real data?"):
        hits = kb.search(question, k=5)
        assert any("METAGENOMIC" in json.dumps(hit).upper() for hit in hits), (question, [str(h)[:120] for h in hits])
    header = ["community_id", "sample_id", "information_regime", "truth_status"]
    assert ai_folder.validate_sheet([header, ["c", "s", "single_sample", "mock"]]) == []
    problems = ai_folder.validate_sheet([header, ["c", "s", "pooled", "mock"]])
    assert problems and problems[0]["rule"] == "community_value", problems
    assert ai_actions.classify(["meta", "validate", "-s", "x"])["risk"] == "safe"
    assert ai_actions.classify(["meta", "score", "-s", "x"])["risk"] == "changes_files"


def containers(tmp):
    """Docker: the sheet's files are mounted, an image not built from this checkout is refused, and the call carries the mounts. No engine is used."""
    from plasbench import cli_meta, docker_runtime
    base = tmp / "dock"
    (base / "refs").mkdir(parents=True)
    (base / "reads").mkdir()
    (base / "reads" / "r1.fq").write_text("x", encoding="utf-8")
    nl, tab = chr(10), chr(9)

    def lines(*rows):
        return "".join(tab.join(row) + nl for row in rows)

    (base / "refs" / "a.fasta").write_text(">a" + nl + "ACGT" + nl, encoding="utf-8")
    (base / "replicons.tsv").write_text(lines(("replicon_id", "fasta", "biological_class"), ("a", "refs/a.fasta", "plasmid")), encoding="utf-8")
    (base / "sheet.tsv").write_text(lines(("community_id", "sample_id", "reads_1", "replicons_tsv"), ("c", "s", "reads/r1.fq", "replicons.tsv")),
                                    encoding="utf-8")
    mounted = {Path(host).name for host, rw in cli_meta.docker_mounts(base / "sheet.tsv", None) if not rw}
    assert {"dock", "reads", "refs"} <= mounted, mounted
    calls = []
    saved = docker_runtime.docker_exe, docker_runtime.configured_image, docker_runtime.execute
    try:
        docker_runtime.docker_exe = lambda: "docker"
        docker_runtime.configured_image = lambda root, exe=None, run=None: ("ghcr.io/ubeffiong/plasbench:v0.6.0", "pulled")
        docker_runtime.execute = lambda *a, **k: calls.append((a, k)) or 0
        assert cli_meta.run_in_docker(ROOT, base / "sheet.tsv", None, base / "res", {"META_SHEET": "x"}, True, {}) == 2 and not calls
        docker_runtime.configured_image = lambda root, exe=None, run=None: (docker_runtime.local_tag(), "built")
        assert cli_meta.run_in_docker(ROOT, base / "sheet.tsv", None, base / "res", {"META_SHEET": "x"}, True, {}) == 0
    finally:
        docker_runtime.docker_exe, docker_runtime.configured_image, docker_runtime.execute = saved
    (_, command, env), options = calls[0][0], calls[0][1]
    assert command == ["bash", "scripts/meta/meta_run.sh"] and env == {"META_SHEET": "x"}
    assert any(rw for _, rw in options["extra_mounts"])
    argv, _, plan = docker_runtime.build_run_argv(ROOT, ["true"], {}, image="i", name="n", extra_mounts=options["extra_mounts"], environ={})
    assert any(m["host"].endswith("refs") for m in plan["mounts"]), plan["mounts"]


def main():
    with tempfile.TemporaryDirectory() as temporary:
        tmp = Path(temporary)
        metrics()
        inputs(tmp)
        out = end_to_end(tmp)
        build_report(out, [{"community_id": f"com{i}", "information_regime": "single_sample", "truth_status": "synthetic"} for i in range(7)])
        report_script(out)
        helpers(tmp)
        command_line(tmp)
        registry()
        assistant(tmp)
        containers(tmp)
    print("METAGENOMIC HARDENING TEST PASSED")


if __name__ == "__main__":
    main()
