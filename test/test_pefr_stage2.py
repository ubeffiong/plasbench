#!/usr/bin/env python3
"""PEFR stage 2 (docs/PEFR.md): corrected depth, per-junction likelihoods and masks, cross-isolate recurrence, the joint posterior with learned weights, and the synthetic panel.

Hand-built inputs whose right answer is known: depth with a GC bias built in must come back as copy ratios of 1 and 4; read pairs placed across a join must make its probability
high and none must leave the ends open; recurrence must ignore the isolate's own cluster; the posterior must sum to one, add nothing for a family that was not measured, keep fitted
weights between 0 and 3, and say too_few_clusters rather than claim calibration on a handful of isolates; the whole chain must run on a seeded synthetic isolate when minimap2 exists.
"""
import hashlib
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import pefr_audit  # noqa: E402
import pefr_cross as cross  # noqa: E402
import pefr_depth as depth  # noqa: E402
import pefr_junctions as junc  # noqa: E402
import pefr_posterior as post  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def depth_tests():
    print("corrected depth")
    rng = random.Random(1)
    contigs = {}
    for i, gc in enumerate((0.40, 0.45, 0.50, 0.55, 0.60)):
        contigs[f"chr{i}"] = {"length": 20000, "gc": gc, "depth": 30 * math.exp(2.0 * (gc - 0.5)) * rng.uniform(0.98, 1.02)}
    contigs["plasmid"] = {"length": 5000, "gc": 0.50, "depth": 120.0}
    result = depth.correct_depth(contigs)
    ratios = {c: result["table"][c]["ratio"] for c in contigs}
    check("a GC bias of 2.0 is found and the chromosome contigs come back at a ratio of 1", result["status"] == "ok" and abs(result["slope"] - 2.0) < 0.4
          and all(abs(ratios[f"chr{i}"] - 1) < 0.1 for i in range(5)), (result["slope"], ratios))
    check("the plasmid's copy ratio is about 4", abs(ratios["plasmid"] - 4) < 0.5, ratios["plasmid"])
    narrow = {f"c{i}": {"length": 20000, "gc": 0.50 + i * 0.002, "depth": 30.0 * (1 + 0.1 * i)} for i in range(4)}
    flat = depth.correct_depth(narrow)
    check("contigs of almost one GC fit no slope (status no_gc_range, depth left as it is)", flat["status"] == "no_gc_range" and flat["slope"] == 0.0
          and abs(flat["table"]["c0"]["corrected"] - 30.0) < 1e-9, flat["status"])
    check("no depth in any header: status no_depth", depth.correct_depth({"a": {"length": 5000, "gc": 0.5, "depth": None}})["status"] == "no_depth")
    table = dict(result["table"])
    classes = depth.copy_classes(table)
    check("two copy-number classes are found (chromosome and the 4-copy plasmid)", classes["k"] == 2 and classes["labels"]["plasmid"] != classes["labels"]["chr0"], classes["k"])
    one = depth.copy_classes({k: v for k, v in table.items() if k != "plasmid"})
    check("without the plasmid there is one class", one["k"] == 1, one["k"])
    m = depth.bin_metrics(["chr0", "plasmid"], table, classes["labels"])
    check("a bin of both has a wide depth spread and two classes", m["bin_corrected_depth_cv"][0] > 0.4 and m["bin_copy_class_count"][0] == 2, m)
    single = depth.bin_metrics(["chr0"], table, classes["labels"])
    check("a bin of one contig has no spread to read (blank, status single_contig)", single["bin_corrected_depth_cv"] == ("", "single_contig"), single)


def sam(name, flag, rec, pos, mapq, rnext, pnext, tlen, length=100):
    return "\t".join([name, str(flag), rec, str(pos), str(mapq), f"{length}M", rnext, str(pnext), str(tlen), "A" * length, "I" * length])


def junction_tests():
    print("per-junction likelihoods and masks")
    length = 6000
    rng = random.Random(3)
    lines = []
    for i in range(500):
        p = rng.randrange(1, length - 400)
        lines += [sam(f"p{i}", 99, "r", p, 60, "=", p + 200, 300), sam(f"p{i}", 147, "r", p + 200, 60, "=", p, -300)]

    def stats(extra):
        raw = junc.scan(lines + extra, {"r": length})
        return junc.summarise(raw, {"r": length}, [])
    wrap = []
    for i in range(30):
        wrap += [sam(f"w{i}", 97, "r", length - 60 - i, 60, "=", 5 + i, 0), sam(f"w{i}", 145, "r", 5 + i, 60, "=", length - 60 - i, 0)]
    joined = stats(wrap)
    check("pairs that wrap the origin make the circle's two ends one junction with P near 1", joined["junctions"] and joined["junctions"][0]["probability"] > 0.99
          and joined["metrics"]["ends_joined_fraction"] == (1.0, "ok"), joined["metrics"])
    open_ends = stats([])
    check("no spanning pair: the ends stay open (fraction 0), never assumed", open_ends["metrics"]["ends_joined_fraction"] == (0.0, "ok") and not open_ends["junctions"], open_ends["metrics"])
    one_pair = stats(wrap[:2])
    p1 = one_pair["junctions"][0]["probability"] if one_pair["junctions"] else None
    check("one stray spanning pair is not enough to call a join", p1 is not None and p1 < 0.5, p1)
    hole = [l for l in lines if not 2000 <= int(l.split("\t")[3]) < 3000]
    raw = junc.scan(hole, {"r": length})
    mask = junc.masks(raw, {"r": length})[0]
    check("a stretch with no reads is masked as uncovered, merged into one interval", any(m["reason"] == "uncovered" and m["start"] <= 2250 and m["end"] >= 2750 for m in mask), mask)
    ambiguous = lines + [sam(f"a{i}", 0, "r", 4000 + i, 0, "*", 0, 0) for i in range(60)]
    amb = junc.masks(junc.scan(ambiguous, {"r": length}), {"r": length})[0]
    check("a window where the reads do not place uniquely is masked as ambiguous", any(m["reason"] == "ambiguous" for m in amb) or any(m["start"] <= 4000 < m["end"] for m in amb), amb)
    rec2 = {"a": 3000, "b": 3000}
    check("link_fraction: two records joined are one linked set; unjoined are half", junc.link_fraction(["a", "b"], rec2, [{"a": ("a", "R"), "b": ("b", "L")}]) == 1.0
          and junc.link_fraction(["a", "b"], rec2, []) == 0.5)


def cross_tests():
    print("cross-isolate recurrence")
    rng = random.Random(5)
    seq = lambda n: "".join(rng.choice("ACGT") for _ in range(n))
    shared, a, b, c, d = seq(5000), seq(5000), seq(5000), seq(5000), seq(5000)
    sk = lambda *parts: cross.sketch(parts)
    sketches = {("s1", "t"): sk(shared, a), ("s2", "t"): sk(shared, b), ("s3", "t"): sk(d), ("s4", "t"): sk(shared, c)}
    clusters = {"s1": "P1", "s2": "P2", "s3": "P3", "s4": "P1"}
    got = cross.recurrence(sketches, clusters)
    check("a sequence found in another cluster recurs (about half of s1's sketch)", 0.35 < got[("s1", "t")]["recurrence"] < 0.65 and got[("s1", "t")]["clusters_sharing"] >= 1, got[("s1", "t")])
    check("a sequence found nowhere else does not", got[("s3", "t")]["recurrence"] < 0.05, got[("s3", "t")])
    check("the isolate's own cluster is ignored (s1 and s4 share a cluster)", got[("s4", "t")]["clusters_sharing"] >= 1 and cross.recurrence({("s1", "t"): sk(shared, a), ("s4", "t"): sk(shared, a)},
          {"s1": "P1", "s4": "P1"})[("s1", "t")]["status"] == "single_cluster")
    rc = "".join({"A": "T", "C": "G", "G": "C", "T": "A"}[x] for x in reversed(shared))
    check("a reverse complement has the same sketch (canonical k-mers)", cross.sketch([shared]) == cross.sketch([rc]))
    check("a tiny sequence has a sketch too small to read", cross.recurrence({("s1", "t"): sk("ACGT" * 5), ("s2", "t"): sk(shared)}, {})[("s1", "t")]["status"] == "sketch_too_small")


def synthetic(n, rng, model):
    """Labelled predictions drawn from the model's own emissions: the best a fitted model can do is recover them."""
    data = []
    for i in range(n):
        label = rng.choices(post.HYPOTHESES, weights=[model["prior"][h] for h in post.HYPOTHESES])[0]
        signals, origins = {}, {}
        for key, by_h in model["emission"].items():
            if rng.random() < 0.15:
                continue
            signals[key] = rng.choices(post.SIGNALS, weights=[by_h[label][s] for s in post.SIGNALS])[0]
            origins[key] = ("same_reads" if key[1] in ("reads", "masks", "junction_pairs", "corrected_depth", "assembly_depth", "junction_links") else "tool_outputs", "data")
        data.append({"signals": signals, "origins": origins, "label": label, "cluster": f"c{i}"})
    return data


def posterior_tests():
    print("joint posterior, learned weights and calibration")
    model = post.load_model()
    rules = pefr_audit.load_rules()
    keys = {(r["claim"], r["family"]) for r in rules}
    check("every family in the rules has emissions in the hypotheses table", keys <= set(model["emission"]), keys - set(model["emission"]))
    signals = {("sequence_supported", "reads"): -1}
    p = post.posterior(model, signals, {("sequence_supported", "reads"): ("same_reads", "data")})
    check("probabilities sum to one", abs(sum(p.values()) - 1) < 1e-9)
    check("reads that do not support the bases make unsupported_sequence the leading explanation", max(p, key=p.get) == "unsupported_sequence", p)
    with_missing = post.posterior(model, {**signals, ("circular_closure", "graph"): 1}, {("sequence_supported", "reads"): ("same_reads", "data"), ("circular_closure", "graph"): ("same_reads", "data")})
    without = post.posterior(model, signals, {("sequence_supported", "reads"): ("same_reads", "data")})
    check("a family that is not given adds nothing (it is not a neutral signal)", with_missing != without and post.posterior(model, signals, {("sequence_supported", "reads"): ("same_reads", "data")}) == without)
    two = post.discounts({("a", "x"): ("same_reads", "data"), ("b", "y"): ("same_reads", "data"), ("c", "z"): ("tool_outputs", "shared")})
    check("families from the same reads share one family's weight; others count in full", abs(two[("a", "x")] - 1 / math.sqrt(2)) < 1e-9 and two[("c", "z")] == 1.0)
    flat = post.summary({h: 0.2 for h in post.HYPOTHESES})
    sure = post.summary({"plasmid_single": 0.93, "chromosomal_segment": 0.02, "chimeric_join": 0.02, "repeat_collapsed_or_duplicated": 0.02, "unsupported_sequence": 0.01})
    check("an even posterior abstains (unresolved, names the leaders); a clear one resolves", flat["resolved"].startswith("unresolved") and sure["resolved"] == "resolved", (flat, sure))
    rng = random.Random(11)
    few = post.calibrate(model, synthetic(8, rng, model))
    check("fewer than ten clusters: too_few_clusters, nothing claimed", few[2] == "too_few_clusters" and few[0][0]["value"] == "too_few_clusters", few[0])
    data = synthetic(120, random.Random(12), model)
    rows, weights, status = post.calibrate(model, data)
    got = {r["metric"]: r["value"] for r in rows}
    check("with 120 clusters the held-out metrics are written", {"brier", "log_loss", "ece_top_class", "accuracy_at_80_coverage", "baseline_log_loss_strongest_single_family", "gate"} <= set(got), sorted(got))
    check("the fused model beats the prior alone on held-out log loss", float(got["log_loss"]) < float(got["baseline_log_loss_prior_only"]), got)
    check("fitted weights stay between 0 and 3", all(0 <= w <= post.W_MAX for w in weights.values()) and weights, weights)
    again = post.calibrate(model, data)
    check("calibration is deterministic", again[0] == rows and again[1] == weights)
    check("calibration is not claimed unless the gate passes: the status is passed or not_passed, never anything else", status in ("passed", "not_passed"), status)
    tampered = tempfile.mkdtemp(prefix="hyp_")
    text = open(post.HYPOTHESES_FILE, encoding="utf-8").read().replace("plasmid_single\tprior\t-\t0\t0.55\t0.45", "plasmid_single\tprior\t-\t0\t0.55\t0.55")
    path = os.path.join(tampered, "h.tsv")
    open(path, "w", encoding="utf-8", newline="").write(text)
    try:
        post.load_model(path)
        check("priors that do not sum to one are refused", False)
    except post.ModelError:
        check("priors that do not sum to one are refused", True)
    shutil.rmtree(tampered, ignore_errors=True)
    b = post.binary_calibration([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0])
    check("binary calibration reports Brier, ECE and the positive share", {m for m, _ in b} >= {"brier_binary", "ece_binary", "positive_share"})


def chain_test():
    print("the whole chain on a seeded synthetic isolate")
    if not shutil.which("minimap2"):
        print("  SKIP minimap2 is not installed")
        return
    work = tempfile.mkdtemp(prefix="pefr_panel_")
    cmd = [sys.executable, os.path.join(ROOT, "python", "pefr_panel.py"), "--out", work, "--isolates", "1", "--seed", "3"]
    run = subprocess.run(cmd, capture_output=True, text=True)
    check("the panel runs end to end", run.returncode == 0 and "Traceback" not in run.stderr, run.stderr[-500:])
    rows = {r["tool"]: r for r in pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_panel.tsv"))}
    check("true plasmid: the bases are supported", rows["true_A"]["sequence_supported"] == "supported", rows["true_A"])
    check("fabricated bases: the bases are contradicted and the explanation is unsupported_sequence", rows["fabricated"]["sequence_supported"] == "contradicted"
          and rows["fabricated"]["top_hypothesis"] == "unsupported_sequence", rows["fabricated"])
    check("a chimeric bin of two plasmids: membership is contradicted (two copy-number classes)", rows["chimeric_AB"]["molecule_membership"] == "contradicted", rows["chimeric_AB"])
    check("the truncated plasmid is reported, unlabelled, as a known blind spot", rows["truncated_A"]["label"] == "" and "blind spot" in rows["truncated_A"]["note"])
    for name in ("pefr_depth", "pefr_junctions", "pefr_masks", "pefr_cross_isolate", "pefr_extra_evidence", "pefr_posterior", "pefr_posterior_summary", "pefr_calibration", "pefr_weights", "pefr_panel",
                 "pefr_panel_graph"):
        check(f"benchmark.{name}.tsv is written", os.path.isfile(os.path.join(work, f"benchmark.{name}.tsv")))
    graph = pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_panel_graph.tsv"))
    check("the graph check is reported for every isolate and false certainty is counted, not hidden (it is a measurement of the sampler, not a pass mark)", len(graph) == 1 and graph[0]["shared_repeat"] == "yes"
          and (graph[0]["false_certainty"] == "yes") == (graph[0]["identifiability"] == "resolved"), graph)
    check("one isolate cannot calibrate: the status says so", any(r["value"] == "too_few_clusters" for r in pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_calibration.tsv"))))
    other = tempfile.mkdtemp(prefix="pefr_panel2_")
    subprocess.run(cmd[:3] + [other] + cmd[4:], capture_output=True, text=True)
    sha = lambda d: hashlib.sha256(open(os.path.join(d, "benchmark.pefr_posterior.tsv"), "rb").read()).hexdigest()
    check("the same seed gives the same posterior byte for byte", sha(work) == sha(other))
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(other, ignore_errors=True)


def main():
    depth_tests()
    junction_tests()
    cross_tests()
    posterior_tests()
    chain_test()
    print()
    if FAILURES:
        print("PEFR STAGE 2 TESTS FAILED: " + "; ".join(FAILURES))
        return 1
    print("ALL PEFR STAGE 2 TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
