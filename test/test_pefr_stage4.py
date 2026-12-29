#!/usr/bin/env python3
"""PEFR stage 4 (docs/PEFR.md, README "Phase four"): k-mer completeness of the mapped reads, GC consistency as soft evidence, the Bayes factor, the target-decoy table, the perturbation arm, the
equivalence-class and Bandage exports and the one-command chain. Hand-built inputs whose right answer is known; the panel arm runs when minimap2 is installed.
"""
import csv
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import pefr_audit  # noqa: E402
import pefr_composition as comp  # noqa: E402
import pefr_export as ex  # noqa: E402
import pefr_inference as inf  # noqa: E402
import pefr_panel as panel  # noqa: E402
import pefr_posterior as post  # noqa: E402

FAILURES = []
TMP = tempfile.mkdtemp(prefix="pefr4_")


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def seq(rng, n, gc=0.5):
    return "".join(rng.choices("ACGT", weights=[(1 - gc) / 2, gc / 2, gc / 2, (1 - gc) / 2])[0] for _ in range(n))


def kmer_tests():
    print("k-mer completeness of the mapped reads")
    rng = random.Random(1)
    target = seq(rng, 4000)
    counts = Counter()
    for _ in range(40):
        i = rng.randrange(0, 3900)
        comp.add_read(counts, target[i:i + 100])
    value, status = comp.completeness(counts, [target])
    check("reads drawn from the prediction: completeness 1", status == "ok" and value > 0.999, (value, status))
    value, status = comp.completeness(counts, [target[:2000]])
    check("half the sequence missing from the prediction: completeness near the share held", status == "ok" and 0.35 < value < 0.65, (value, status))
    check("a k-mer seen once is an error, not evidence: single reads give no solid k-mers", comp.completeness(Counter({"A" * 21: 1}), [target])[1] == "too_few_solid_kmers")
    # the cutoff follows the depth: at high depth errors repeat by chance, so a fixed "seen twice" would call them solid (a panel plasmid at ~160x read 0.23 against its own true sequence)
    deep = Counter({"G%020d" % i: 150 + i % 7 for i in range(1000)})
    deep.update({"E%020d" % i: 1 for i in range(6000)})
    deep.update({"F%020d" % i: 2 for i in range(2500)})
    deep.update({"H%020d" % i: 3 for i in range(300)})
    check("high depth: the cutoff rises above the repeating error k-mers", comp.solid_threshold(deep) >= 30, comp.solid_threshold(deep))
    held_real = ["x"]
    comp_real = comp.completeness(deep, held_real)
    check("high depth: error k-mers seen twice do not count as solid, so they cannot dilute completeness", comp_real[1] == "ok" and sum(1 for k, c in deep.items() if c >= comp.solid_threshold(deep)) == 1000, comp_real)
    shallow = Counter({"S%020d" % i: 3 for i in range(900)})
    shallow.update({"E%020d" % i: 1 for i in range(900)})
    check("low depth, no valley to find: the plain cutoff of 2 applies", comp.solid_threshold(shallow) == comp.SOLID, comp.solid_threshold(shallow))
    check("an empty spectrum has the plain cutoff", comp.solid_threshold(Counter()) == comp.SOLID)
    rc = target[:100][::-1].translate(str.maketrans("ACGT", "TGCA"))
    a, b = Counter(), Counter()
    comp.add_read(a, target[:100])
    comp.add_read(b, rc)
    check("k-mers are canonical: a read and its reverse complement count the same", a == b)
    check("windows with N are skipped", list(comp.canonical_kmers("A" * 10 + "N" + "C" * 30)) != [] and all("N" not in k for k in comp.canonical_kmers("ACGT" * 6 + "N" + "ACGT" * 6)))


def scan_tests():
    print("k-mers taken from the SAM lines")
    import pefr_junctions as junc
    rng = random.Random(4)
    ref = seq(rng, 600)
    lines = []
    for i in range(90):
        st = rng.randrange(0, 500)
        lines.append("\t".join([f"r{i}", "0", "p", str(st + 1), "60", "100M", "*", "0", "0", ref[st:st + 100], "I" * 100, "NM:i:0"]))
    lines.append("\t".join(["clipped", "0", "p", "1", "60", "30S70M", "*", "0", "0", "A" * 100, "I" * 100]))
    counts = Counter()
    junc.scan(lines, {"p": 600}, kmers=counts)
    check("only the sequence field is read: no base quality or tag ends up in a k-mer", all(set(k) <= set("ACGT") for k in counts), [k for k in counts if not set(k) <= set("ACGT")][:2])
    check("a read aligned along under 90 % of its length is left out (its clipped part is another molecule's sequence)", "A" * 21 not in counts)
    old = comp.MIN_SOLID
    comp.MIN_SOLID = 50
    try:
        value, status = comp.completeness(counts, [ref])
        check("reads drawn from the prediction: completeness 1 through the scan", status == "ok" and value > 0.999, (value, status))
        value, status = comp.completeness(counts, [ref[:300]])
        check("the prediction missing the second half: completeness falls", status == "ok" and value < 0.7, (value, status))
    finally:
        comp.MIN_SOLID = old


def gc_tests():
    print("GC consistency (soft evidence)")
    rng = random.Random(2)
    contigs = {f"bg{i}": {"length": 6000, "gc": 0.50 + rng.uniform(-0.02, 0.02)} for i in range(6)}
    contigs.update({"p1": {"length": 3000, "gc": 0.52}, "p2": {"length": 3000, "gc": 0.53}, "mix1": {"length": 3000, "gc": 0.52}, "mix2": {"length": 3000, "gc": 0.68}})
    table = {n: {"ratio": 1.0 if n.startswith("bg") else 4.0} for n in contigs}
    good = comp.gc_metrics({"b": ["p1", "p2"]}, contigs, table)
    mixed = comp.gc_metrics({"b": ["mix1", "mix2"]}, contigs, table)
    check("a bin of like-GC contigs has a small spread, a bin mixing GC 0.52 with 0.68 a large one", good["bin_gc_spread_z"][0] < 1 and mixed["bin_gc_spread_z"][0] > 2.5, (good, mixed))
    check("the offset from the chromosome-like median is reported", mixed["gc_offset_z"][1] == "ok")
    few = comp.gc_metrics({"b": ["p1", "p2"]}, {k: v for k, v in contigs.items() if not k.startswith("bg") or k == "bg0"}, table)
    check("fewer than 3 chromosome-like contigs: blank, with the reason, never zero", few["bin_gc_spread_z"] == ("", "too_few_chromosome_like_contigs"), few)
    check("a single-contig bin has no spread to read", comp.gc_metrics({"b": ["p1"]}, contigs, table)["bin_gc_spread_z"][1] == "no_bin_of_two_contigs")
    rules = pefr_audit.load_rules()
    ev = [{"sample": "s", "tool": "t", "analysis_track": "short_read", "category": "composition", "metric": "bin_gc_spread_z", "value": "0.2", "evidence_source": "x",
           "tool_uses_same_evidence": "no", "status": "ok"}]
    claims = pefr_audit.run(ev, [], [], [], rules)[0]
    state = {r["claim"]: r["state"] for r in claims}
    check("a small GC spread never makes molecule membership supported (it is a guard row, not a signature)", state.get("molecule_membership") != "supported", state)
    ev[0]["value"] = "4.0"
    state = {r["claim"]: r["state"] for r in pefr_audit.run(ev, [], [], [], rules)[0]}
    check("a large spread contradicts, and nothing else", state.get("molecule_membership") == "contradicted", state)
    ev = [{"sample": "s", "tool": "t", "analysis_track": "short_read", "category": "content", "metric": "replicon_loci", "value": "0", "evidence_source": "x", "tool_uses_same_evidence": "no", "status": "ok"}]
    state = {r["claim"]: r["state"] for r in pefr_audit.run(ev, [], [], [], rules)[0]}
    check("no replicon is neutral, not a contradiction (a plasmid need not carry a known rep gene)", state.get("plasmid_derived") not in ("contradicted",), state)
    ev = [{"sample": "s", "tool": "t", "analysis_track": "short_read", "category": "kmer_support", "metric": "kmer_read_completeness", "value": "0.80", "evidence_source": "x",
           "tool_uses_same_evidence": "yes", "status": "ok"}]
    state = {r["claim"]: r["state"] for r in pefr_audit.run(ev, [], [], [], rules)[0]}
    check("k-mer completeness of 0.80 contradicts sequence_supported", state.get("sequence_supported") == "contradicted", state)


def posterior_tests():
    print("Bayes factor and the target-decoy table")
    check("log10 Bayes factor: 0 at the prior, positive above it, negative below, symmetric in odds", abs(post.log10_bayes_factor(0.3, 0.3)) < 1e-9 and post.log10_bayes_factor(0.9, 0.3) > 0
          and post.log10_bayes_factor(0.1, 0.3) < 0 and abs(post.log10_bayes_factor(0.75, 0.5) - 0.4771) < 1e-3)
    check("it is finite at probability 0 and 1", all(abs(post.log10_bayes_factor(p, 0.3)) < 20 for p in (0.0, 1.0)))
    summary = [{"sample": f"s{i}", "tool": "t", "p_plasmid_single": p} for i, p in enumerate((0.95, 0.9, 0.85, 0.7, 0.55, 0.2, 0.6, 0.3))]
    labels = {("s0", "t"): "plasmid_single", ("s1", "t"): "plasmid_single", ("s2", "t"): "plasmid_single", ("s3", "t"): "plasmid_single",
              ("s4", "t"): "chimeric_join", ("s5", "t"): "chromosomal_segment", ("s6", "t"): "unsupported_sequence", ("s7", "t"): "chimeric_join"}
    rows = {float(r["threshold"]): r for r in post.decoy_fdr(summary, labels)}
    check("at 0.5: 4 targets and 2 decoys pass, observed FDR 2/6, false-positive rate 2/4", rows[0.5]["targets_passing"] == 4 and rows[0.5]["decoys_passing"] == 2
          and abs(float(rows[0.5]["observed_fdr"]) - 2 / 6) < 1e-3 and abs(float(rows[0.5]["false_positive_rate"]) - 0.5) < 1e-9, rows[0.5])
    check("at 0.8 no decoy passes: FDR 0 with 3 targets passing", rows[0.8]["decoys_passing"] == 0 and rows[0.8]["observed_fdr"] == "0.0000" and rows[0.8]["targets_passing"] == 3, rows[0.8])
    check("no labels: a note says so and nothing is invented", post.decoy_fdr(summary, {})[0]["note"] == "needs labelled targets and decoys")
    summ = [{"sample": "s", "tool": "t", "p_plasmid_single": "", "top_hypothesis": ""}]
    check("a prediction without a posterior is not counted", post.decoy_fdr(summ, {("s", "t"): "plasmid_single"})[0]["targets"] == 0)


def graph_for_export():
    rng = random.Random(3)
    s = lambda n: "".join(rng.choice("ACGT") for _ in range(n))
    segs = {"c1": s(6000), "c2": s(6000), "IS": s(1200), "A": s(3000), "B": s(2000)}
    depth = {"c1": 30, "c2": 30, "IS": 400, "A": 120, "B": 300}
    lines = [f"S\t{n}\t{q}\tDP:f:{depth[n]}" for n, q in segs.items()]
    for a, b in (("c1", "IS"), ("IS", "c2"), ("c2", "IS"), ("IS", "c1"), ("A", "IS"), ("IS", "A"), ("B", "IS"), ("IS", "B")):
        lines.append(f"L\t{a}\t+\t{b}\t+\t0M")
    return "\n".join(lines) + "\n"


def export_tests():
    print("equivalence classes and the Bandage view")
    data, results = os.path.join(TMP, "data"), os.path.join(TMP, "results")
    os.makedirs(os.path.join(data, "s1"))
    open(os.path.join(data, "s1", "assembly_graph.gfa"), "w").write(graph_for_export())
    os.makedirs(os.path.join(data, "s2"))
    prefix = os.path.join(TMP, "benchmark")
    from evidence_coverage import write_tsv
    write_tsv(prefix + ".pefr_walks.tsv", ["sample", "walk", "segments", "length", "copy_ratio", "state", "reason", "alternatives"],
              [{"sample": "s1", "walk": "w1", "segments": "A;IS", "length": 4200, "copy_ratio": "4.0", "state": "locked", "reason": "", "alternatives": ""},
               {"sample": "s1", "walk": "w2", "segments": "B;IS", "length": 3200, "copy_ratio": "10.0", "state": "abstained", "reason": "unbridged", "alternatives": "w1"}])
    write_tsv(prefix + ".pefr_switches.tsv", ["sample", "segment", "length", "predecessors", "successors", "pairings", "bridged", "state"],
              [{"sample": "s1", "segment": "IS", "length": 1200, "predecessors": 4, "successors": 4, "pairings": 16, "bridged": 2, "state": "partly_resolved"}])
    write_tsv(prefix + ".pefr_graph_identifiability.tsv", pefr_audit.IDENTIFIABILITY_FIELDS,
              [{"sample": "s1", "producer": pefr_audit.GRAPH_PRODUCER, "state": "supported_not_unique", "switches": 1, "abstained": 1, "reason": "one switch open", "status": "written"},
               {"sample": "s2", "producer": pefr_audit.GRAPH_PRODUCER, "state": "not_identifiable", "switches": 1, "abstained": 1, "reason": "x", "status": "written"}])
    rows = ex.run(results, data, prefix)
    by = {(r["sample"], r["kind"]): r for r in rows}
    check("an isolate with a graph gets the JSON and the CSV, one without gets a row saying why", by[("s1", "equivalence_classes")]["status"] == "written"
          and by[("s1", "bandage_nodes")]["status"] == "written" and by[("s2", "equivalence_classes")]["status"] == "no_assembly_graph", rows)
    doc = json.load(open(by[("s1", "equivalence_classes")]["file"]))
    check("the locked core holds the locked walk only", [w["segments"] for w in doc["locked_core"]] == [["A", "IS"]], doc["locked_core"])
    check("the open switch is an equivalence class listing the walks through it", doc["equivalence_classes"] and doc["equivalence_classes"][0]["switch"] == "IS"
          and doc["equivalence_classes"][0]["alternatives"][0]["walk"] == "w2", doc["equivalence_classes"])
    check("identifiability is the isolate's, with the reason", doc["identifiability"]["state"] == "supported_not_unique" and doc["identifiability"]["reason"] == "one switch open")
    check("the graph's SHA-256 is recorded and matches the file", doc["graph_sha256"] == ex.sha256_of(os.path.join(data, "s1", "assembly_graph.gfa")))
    lines = open(by[("s1", "bandage_nodes")]["file"]).read().splitlines()
    colours = {l.split(",")[0]: l.split(",")[1] for l in lines[1:]}
    check("Bandage colours: locked green, abstained-only orange, chromosome grey", colours["A"] == ex.COLOURS["locked"] and colours["IS"] == ex.COLOURS["locked"] and colours["B"] == ex.COLOURS["abstained"]
          and colours["c1"] == ex.COLOURS["chromosome"], colours)
    check("the file hashes in the table match the files", all(r["sha256"] == ex.sha256_of(r["file"]) for r in rows if r["status"] == "written"))
    again = ex.run(results, data, prefix)
    check("a second run gives the same bytes (deterministic)", [r["sha256"] for r in again] == [r["sha256"] for r in rows])


def perturb_tests():
    print("downsampling")
    path = os.path.join(TMP, "r.fastq")
    open(path, "w").write("".join(f"@r{i}\nACGT\n+\nIIII\n" for i in range(100)))
    out = os.path.join(TMP, "r_half.fastq")
    panel.downsample_fastq(path, out, 0.25)
    names = [l for l in open(out).read().splitlines()[::4]]
    check("the first quarter of the reads is kept, in order, so mates stay paired", names == [f"@r{i}" for i in range(25)], names[:3])
    panel.downsample_fastq(path, out, 0.0001)
    check("at least one read is always kept", len(open(out).read().splitlines()) == 4)


def chain_tests():
    print("the one-command chain and the panel arms")
    empty = os.path.join(TMP, "empty")
    os.makedirs(empty)
    err = subprocess.run([sys.executable, os.path.join(ROOT, "python", "pefr_inference.py"), "--results-dir", empty, "--data-dir", empty], capture_output=True, text=True)
    check("with no evidence table the chain names the steps that did not finish and does not crash", err.returncode == 1 and "steps with a problem" in err.stderr and "Traceback" not in err.stderr, err.stderr[-500:])
    missing = subprocess.run([sys.executable, os.path.join(ROOT, "python", "pefr_inference.py"), "--results-dir", os.path.join(TMP, "nothing", "here")], capture_output=True, text=True)
    check("a results folder that does not exist is refused (exit 2)", missing.returncode == 2, missing.stderr[-300:])
    if not shutil.which("minimap2"):
        print("  SKIP minimap2 is not installed")
        return
    work = tempfile.mkdtemp(prefix="pefr4_panel_")
    run = subprocess.run([sys.executable, os.path.join(ROOT, "python", "pefr_panel.py"), "--out", work, "--isolates", "2", "--seed", "5", "--perturb", "1"], capture_output=True, text=True)
    check("the panel runs with the perturbation arm", run.returncode == 0 and "Traceback" not in run.stderr, run.stderr[-600:])
    rows = pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_panel_perturbation.tsv"))
    check("one row per read fraction, the full data first", [r["read_fraction"] for r in rows] == ["1.00", "0.50", "0.20", "0.10"], rows)
    check("the perturbation table says whether confidence fell", "confidence in the true plasmids" in rows[-1]["note"], rows[-1])
    decoy = pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_decoy_fdr.tsv"))
    check("the target-decoy table has a row per threshold with targets and decoys counted", len(decoy) == len(post.DECOY_THRESHOLDS) and int(decoy[0]["targets"]) > 0 and int(decoy[0]["decoys"]) > 0, decoy[:1])
    summary = pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_posterior_summary.tsv"))
    check("every scored prediction carries a Bayes factor", all(r["log10_bayes_factor_plasmid"] for r in summary if r["p_plasmid_single"]), summary[:1])
    evidence = pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_extra_evidence.tsv"))
    check("k-mer completeness and GC rows are in the evidence", any(r["metric"] == "kmer_read_completeness" for r in evidence) and any(r["metric"] == "bin_gc_spread_z" for r in evidence))
    full = [float(r["value"]) for r in evidence if r["metric"] == "kmer_read_completeness" and r["tool"] == "true_A" and r["value"]]
    check("a true plasmid's reads are all in it: completeness near 1", full and min(full) > 0.97, full)
    # the whole chain on the panel's own folder (the long-read and Hi-C steps are off: the panel folder holds them but the arm above already tested them)
    done = subprocess.run([sys.executable, os.path.join(ROOT, "python", "pefr_inference.py"), "--results-dir", os.path.join(work, "results"), "--data-dir", os.path.join(work, "data"),
                           "--out-prefix", os.path.join(work, "benchmark"), "--no-long-reads", "--no-hic"], capture_output=True, text=True)
    check("pefr-inference runs every step on a finished folder", done.returncode == 0 and "all steps finished" in done.stderr, done.stderr[-600:])
    exports = pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_exports.tsv"))
    check("and writes the equivalence classes for each isolate", sum(1 for r in exports if r["kind"] == "equivalence_classes" and r["status"] == "written") == 2, exports)
    shutil.rmtree(work, ignore_errors=True)


def main():
    kmer_tests()
    scan_tests()
    gc_tests()
    posterior_tests()
    export_tests()
    perturb_tests()
    chain_tests()
    print()
    if FAILURES:
        print("PEFR STAGE 4 TESTS FAILED: " + "; ".join(FAILURES))
        return 1
    print("ALL PEFR STAGE 4 TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
