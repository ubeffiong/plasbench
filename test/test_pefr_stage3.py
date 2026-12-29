#!/usr/bin/env python3
"""PEFR stage 3 (docs/PEFR.md): the graph-level cycle model, long-read bridges, Hi-C cohesion, the fitted insert model, temperature recalibration, real-isolate calibration, the trained encoder and
the conditional reconstruction. Hand-built inputs whose right answer is known, and the synthetic panel's orthogonal arm when minimap2 is installed.
"""
import json
import os
import random
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import pefr_audit  # noqa: E402
import pefr_encoder as enc  # noqa: E402
import pefr_graph as pg  # noqa: E402
import pefr_junctions as junc  # noqa: E402
import pefr_orthogonal as orth  # noqa: E402
import pefr_posterior as post  # noqa: E402

FAILURES = []
TMP = tempfile.mkdtemp(prefix="pefr3_")


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def gfa(repeat_len=1200):
    rng = random.Random(2)
    seq = lambda n: "".join(rng.choice("ACGT") for _ in range(n))
    segs = {"c1": seq(6000), "c2": seq(6000), "IS": seq(repeat_len), "A": seq(3000), "B": seq(2000)}
    depth = {"c1": 30, "c2": 30, "IS": 400, "A": 120, "B": 300}
    lines = [f"S\t{n}\t{s}\tDP:f:{depth[n]}" for n, s in segs.items()]
    for a, b in (("c1", "IS"), ("IS", "c2"), ("c2", "IS"), ("IS", "c1"), ("A", "IS"), ("IS", "A"), ("B", "IS"), ("IS", "B")):
        lines.append(f"L\t{a}\t+\t{b}\t+\t0M")
    path = os.path.join(TMP, f"g{repeat_len}.gfa")
    open(path, "w").write("\n".join(lines) + "\n")
    return pg.read_gfa(path), segs


def graph_tests():
    print("graph-level cycle model")
    g, segs = gfa()
    sw = pg.switches(g, 600, {})
    check("the shared repeat is one switch with several entrances and exits and no bridge: ambiguous", len(sw) == 1 and sw[0]["state"] == "ambiguous" and sw[0]["pairings"] >= 24, sw)
    state, reason = pg.identifiability(sw)
    check("the isolate is not identifiable without a bridge, whatever a sampler says", state == "not_identifiable", reason)
    short, _ = gfa(300)
    s2 = pg.switches(short, 600, {})
    check("a repeat shorter than the read-pair reach is short_bridgeable, never called settled", s2[0]["state"] == "short_bridgeable")
    ratios = {"c1": 1.0, "c2": 1.0, "IS": 13.0, "A": 4.0, "B": 10.0}
    walks, cut = pg.walks(g, sw, {}, ratios)
    check("without bridges every plasmid cycle is abstained and names the other pairings", walks and all(w["state"] == "abstained" and w["alternatives"] for w in walks) and not cut, walks)
    check("the chromosome's cycle is not offered as a plasmid", all("c1" not in w["segments"] for w in walks))
    bridges = pg.read_bridges([{"prev": "A+", "node": "IS+", "next": "A+", "support": 5}, {"prev": "B+", "node": "IS+", "next": "B+", "support": 4},
                               {"prev": "c1+", "node": "IS+", "next": "c2+", "support": 3}, {"prev": "c2+", "node": "IS+", "next": "c1+", "support": 3}])
    sw2 = pg.switches(g, 600, bridges)
    check("with the pairings bridged the switch is resolved", sw2[0]["state"] == "resolved" and pg.identifiability(sw2)[0] == "resolved", sw2[0]["state"])
    locked = {tuple(sorted(w["segments"])): w for w in pg.walks(g, sw2, bridges, ratios)[0]}
    check("the two plasmids are locked, nothing else", {k for k, w in locked.items() if w["state"] == "locked"} == {("A", "IS"), ("B", "IS")}, [(k, w["state"]) for k, w in locked.items()])
    weak = pg.read_bridges([{"prev": "A+", "node": "IS+", "next": "A+", "support": 1}])
    check("a single read is not a bridge (MIN_SUPPORT)", pg.switches(g, 600, weak)[0]["state"] == "ambiguous")
    one = pg.read_bridges([{"prev": "A+", "node": "IS+", "next": "A+", "support": 5}])
    check("some pairings bridged and others not: partly resolved, supported but not unique", pg.switches(g, 600, one)[0]["state"] == "partly_resolved"
          and pg.identifiability(pg.switches(g, 600, one))[0] == "supported_not_unique")
    w = locked[("A", "IS")]
    seq = pg.sequence_of(g, w["cycle"])
    check("the reconstructed sequence is the segments joined in the walk's order", len(seq) == 4200 and (segs["A"] + segs["IS"] in seq + seq))
    check("locked_share is 1 for one plasmid's pieces and under 1 for pieces of two", pg.locked_share({"A", "IS"}, list(locked.values()), g) == 1.0
          and pg.locked_share({"A", "B", "IS"}, list(locked.values()), g) < 0.8)
    check("an unlabelled graph gives no switch", pg.switches({"segments": {}, "succ": {}, "pred": {}}, 600, {}) == [] and pg.identifiability([])[0] == "resolved")
    rows = [{"sample": "s", "producer": pefr_audit.REFERENCE_PRODUCER, "state": "resolved", "switches": 1, "abstained": 0, "reason": "none open", "status": "written"}]
    graph_rows = [{"sample": "s", "producer": pefr_audit.GRAPH_PRODUCER, "state": "not_identifiable", "switches": 1, "abstained": 1, "reason": "unbridged", "status": "written"}]
    ev = [{"sample": "s", "tool": "t", "analysis_track": "short_read", "category": "read_mapping", "metric": "uncovered_fraction", "value": "0", "evidence_source": "x", "tool_uses_same_evidence": "no", "status": "ok"}]
    out = pefr_audit.run(ev, [], rows, [], pefr_audit.load_rules(), graph_ident_rows=graph_rows)
    steps = " ".join(r["step"] for r in out[3])
    check("the audit takes the more cautious of the sampler's and the graph model's reading", any(r["producer"] == pefr_audit.GRAPH_PRODUCER for r in out[1]) and "long" in steps.lower(), steps)


def paf(read, qs, qe, strand, target, ts, te, tlen, mapq=60):
    return "\t".join(map(str, [read, 9000, qs, qe, strand, target, tlen, ts, te, qe - qs, qe - qs, mapq]))


def orthogonal_tests():
    print("long-read bridges and Hi-C")
    lines = [paf("r1", 0, 3000, "+", "A", 0, 3000, 3000), paf("r1", 3000, 4200, "+", "IS", 0, 1200, 1200), paf("r1", 4200, 7000, "+", "A", 200, 3000, 3000)]
    got = orth.bridges(orth.parse_paf(lines))
    check("a read that runs A, then all of IS, then A is a bridge A+ IS+ A+", got == {("A+", "IS+", "A+"): 1}, got)
    partial = [paf("r2", 0, 3000, "+", "A", 0, 3000, 3000), paf("r2", 3000, 3500, "+", "IS", 0, 500, 1200)]
    check("a read that covers only part of the repeat bridges nothing", orth.bridges(orth.parse_paf(partial)) == {})
    thin = [paf("r3", 0, 100, "+", "A", 2900, 3000, 3000), paf("r3", 100, 1300, "+", "IS", 0, 1200, 1200), paf("r3", 1300, 4000, "+", "B", 0, 2700, 2000 + 700)]
    check("a flank of only 100 aligned bases is not a bridge", orth.bridges(orth.parse_paf(thin)) == {})
    rev = [paf("r4", 0, 3000, "-", "A", 0, 3000, 3000), paf("r4", 3000, 4200, "-", "IS", 0, 1200, 1200), paf("r4", 4200, 7000, "-", "A", 0, 2800, 3000)]
    check("strand is kept: a reverse read gives the minus-strand triple", ("A-", "IS-", "A-") in orth.bridges(orth.parse_paf(rev)))
    dup = [paf("r5", 0, 3000, "+", "A", 0, 3000, 3000), paf("r5", 100, 900, "+", "B", 0, 800, 2000), paf("r5", 3000, 4200, "+", "IS", 0, 1200, 1200), paf("r5", 4200, 7000, "+", "A", 200, 3000, 3000)]
    check("an alignment lying inside a longer one in the read is dropped, not used as a flank", ("A+", "IS+", "A+") in orth.bridges(orth.parse_paf(dup)))
    lengths = {"A": 5000, "B": 5000, "IS": 1000, "C": 60000}
    together = {("A", "IS"): 400, ("B", "IS"): 400, ("A", "B"): 380, ("A", "C"): 20, ("B", "C"): 20, ("C", "IS"): 20}
    apart = dict(together)
    apart[("A", "B")] = 0
    e1 = orth.min_pair_enrichment(["A", "B", "IS"], lengths, together)
    e2 = orth.min_pair_enrichment(["A", "B", "IS"], lengths, apart)
    check("a bin whose every pair is in contact is enriched; a bin with one pair in no contact is not", e1 and e2 and e1[0] > 5 and e2[0] < 1, (e1, e2))
    check("no contacts or one contig: nothing to read", orth.min_pair_enrichment(["A"], lengths, together) is None and orth.min_pair_enrichment(["A", "B"], lengths, {}) is None)
    d = tempfile.mkdtemp(prefix="orth_")
    open(os.path.join(d, "long_reads.fastq"), "w").write("@r\nACGT\n+\nIIII\n")
    open(os.path.join(d, "hic_R1.fastq"), "w").write("@r\nACGT\n+\nIIII\n")
    open(os.path.join(d, "hic_R2.fastq"), "w").write("@r\nACGT\n+\nIIII\n")
    check("long reads and Hi-C are found by name (hic_1 is left to the short-read finder)", orth.find_long_reads(d) and orth.find_hic(d), os.listdir(d))
    shutil.rmtree(d, ignore_errors=True)


def junction_tests():
    print("fitted insert model")
    rng = random.Random(1)
    raw = {"inserts": [int(rng.gauss(400, 30)) for _ in range(300)], "same_pairs": 1000, "improper_pairs": 50}
    m = junc.insert_model(raw)
    check("median, spread and reach come from the library (median about 400, reach about 520)", m["source"] == "fitted" and 390 < m["median"] < 410 and 20 < m["sd"] < 40 and 480 < m["reach"] < 580, m)
    check("the null rate is the library's own share of improper pairs (0.05)", abs(m["null_fraction"] - 0.05) < 1e-9, m)
    few = junc.insert_model({"inserts": [300] * 5})
    check("too few pairs: the defaults are used and said so", few["source"] == "default" and few["reach"] == 600, few)
    wide = junc.insert_model({"inserts": [int(rng.gauss(900, 400)) for _ in range(300)], "same_pairs": 300, "improper_pairs": 0})
    check("reach is kept inside 300 to 2000 and the null rate has a floor", 300 <= wide["reach"] <= 2000 and wide["null_fraction"] >= junc.NULL_MIN, wide)


def posterior_tests():
    print("temperature step and real-isolate calibration")
    under = {"plasmid_single": 0.55, "chromosomal_segment": 0.1125, "chimeric_join": 0.1125, "repeat_collapsed_or_duplicated": 0.1125, "unsupported_sequence": 0.1125}
    check("a temperature under 1 sharpens and over 1 flattens, and 1 changes nothing", post.temper(under, 0.5)["plasmid_single"] > 0.55 > post.temper(under, 2.0)["plasmid_single"]
          and post.temper(under, 1.0) == under and abs(sum(post.temper(under, 0.5).values()) - 1) < 1e-9)
    preds, labels = [under] * 20, ["plasmid_single"] * 19 + ["chimeric_join"]
    check("under-confident predictions get a temperature under 1", post.fit_temperature(preds, labels) < 1.0)
    over = {"plasmid_single": 0.97, "chromosomal_segment": 0.0075, "chimeric_join": 0.0075, "repeat_collapsed_or_duplicated": 0.0075, "unsupported_sequence": 0.0075}
    check("over-confident ones get a temperature over 1", post.fit_temperature([over] * 20, ["plasmid_single"] * 12 + ["chimeric_join"] * 8) > 1.0)
    model = post.load_model()
    rng = random.Random(3)
    data = []
    for i in range(60):
        label = rng.choice(post.HYPOTHESES)
        signals = {k: rng.choices(post.SIGNALS, weights=[by_h[label][s] for s in post.SIGNALS])[0] for k, by_h in model["emission"].items()}
        data.append({"signals": signals, "origins": {k: ("same_reads", "data") for k in signals}, "label": label, "cluster": f"c{i}"})
    rows, weights, status = post.calibrate(model, data)
    got = {r["metric"]: r["value"] for r in rows}
    check("calibrate reports the temperature and the error before it", {"temperature_median", "ece_top_class_before_temperature", "log_loss_before_temperature"} <= set(got), sorted(got))
    check("the final weights carry the temperature", post.TEMPERATURE_KEY in weights and 0.3 <= weights[post.TEMPERATURE_KEY] <= 3.0)
    check("auroc: 1 for a perfect ranking, 0.5 for ties, None for one class", post.auroc([.9, .8, .1], [1, 1, 0]) == 1.0 and post.auroc([.5, .5], [1, 0]) == 0.5 and post.auroc([.5], [1]) is None)
    units = {(f"s{i}", "t"): {"signals": {("sequence_supported", "reads"): 1 if i % 2 else -1}, "origins": {("sequence_supported", "reads"): ("same_reads", "data")}} for i in range(6)}
    scores = [{"sample": f"s{i}", "tool": "t", "precision": "0.99" if i % 2 else "0.2"} for i in range(6)]
    real = post.calibrate_real(units, scores, [], 0.9, model, pefr_audit.load_rules())
    check("real isolates: fewer than ten clusters say too_few_clusters, with the figures marked descriptive", real[0]["value"] == "too_few_clusters" and any(r["metric"] == "auroc" and r["value"] == "1.0000" for r in real), real[:3])
    check("no scored prediction: no_scored_predictions, nothing invented", post.calibrate_real(units, [], [], 0.9, model, pefr_audit.load_rules())[0]["value"] == "no_scored_predictions")


def encoder_tests():
    print("trained sequence encoder")
    rng = random.Random(4)

    def seq(n, gc, bias):
        out = []
        for _ in range(n):
            out.append(rng.choices("ACGT", weights=[(1 - gc) / 2, gc / 2, gc / 2, (1 - gc) / 2])[0])
            if bias and rng.random() < 0.2 and len(out) > 1:
                out[-1] = out[-2]                    # a composition quirk: runs of one base
        return "".join(out)
    rows = []
    for i in range(12):
        iso = f"iso{i}"
        for cls, gc, bias in (("plasmid", 0.42, True), ("chromosome", 0.52, False)):
            path = os.path.join(TMP, f"{iso}_{cls}.fasta")
            open(path, "w").write(f">{cls}\n{seq(9000, gc, bias)}\n")
            rows.append({"isolate": iso, "class": cls, "fasta": path})
    model, cv = enc.train(rows)
    got = {r["metric"]: r["value"] for r in cv}
    check("a composition difference is learned and held out by isolate (validated)", model and model["validated"] and float(got["auroc"]) > 0.9, got)
    few, cv2 = enc.train(rows[:6])
    check("three isolates: a model is fitted but is not validated, and the table says how many were needed", few is not None and not few["validated"]
          and any(r["metric"] == "isolates" and r["value"] == "3" and "10 are needed" in r["note"] for r in cv2), cv2)
    one, cv3 = enc.train(rows[:2])
    check("one isolate: no model is fitted", one is None and cv3[0]["value"] == "too_few_isolates", cv3)
    noise = []
    for i in range(12):
        for cls in ("plasmid", "chromosome"):
            path = os.path.join(TMP, f"n{i}_{cls}.fasta")
            open(path, "w").write(f">{cls}\n{seq(9000, 0.5, False)}\n")
            noise.append({"isolate": f"n{i}", "class": cls, "fasta": path})
    m2, _ = enc.train(noise)
    check("with no difference between the classes the model does not validate, and is then not used", m2 is not None and not m2["validated"])
    ev = [{"sample": "s", "tool": "t", "analysis_track": "short_read"}]
    check("no model: blank value, status no_model; unvalidated model: status model_not_validated",
          enc.evidence_rows(ev, TMP, None)[0]["status"] == "no_model" and enc.evidence_rows(ev, TMP, m2)[0]["status"] == "model_not_validated")
    check("a plasmid-like sequence scores higher than a chromosome-like one", enc.score_records(model, {"x": seq(6000, 0.42, True)})[0] > enc.score_records(model, {"x": seq(6000, 0.52, False)})[0])
    check("the model round-trips through JSON", json.loads(json.dumps(model))["validated"] is True)


def chain_tests():
    print("the panel's orthogonal arm")
    import shutil as sh
    if not sh.which("minimap2"):
        print("  SKIP minimap2 is not installed")
        return
    import subprocess
    work = tempfile.mkdtemp(prefix="pefr3_panel_")
    run = subprocess.run([sys.executable, os.path.join(ROOT, "python", "pefr_panel.py"), "--out", work, "--isolates", "2", "--seed", "5"], capture_output=True, text=True)
    check("the panel runs with long reads and Hi-C", run.returncode == 0 and "Traceback" not in run.stderr, run.stderr[-600:])
    rows = pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_panel_orthogonal.tsv"))
    check("without long reads the shared repeat is not identifiable; with them it is resolved", rows and all(r["identifiability_short_only"] == "not_identifiable" and r["identifiability_with_long_reads"] == "resolved" for r in rows), rows)
    check("the conditional reconstruction writes both true plasmids and nothing wrong", all(r["truth_plasmids_recovered"] == "2" and r["written_not_in_truth"] == "0" for r in rows), rows)
    graph = pefr_audit.read_tsv_rows(os.path.join(work, "benchmark.pefr_panel_graph.tsv"))
    check("the audit no longer calls a shared repeat resolved when no read spans it", all(r["false_certainty"] == "no" for r in graph) and all(r["graph_model_state"] == "not_identifiable" for r in graph), graph)
    rec = pefr_audit.read_tsv_rows(os.path.join(work, "orthogonal", "benchmark.pefr_reconstruction.tsv"))
    check("the reconstruction table says what was written and what was not", any(r["status"] == "written" for r in rec))
    check("the FASTA of locked walks exists beside the results", os.path.isfile(os.path.join(work, "orthogonal", "results", os.listdir(os.path.join(work, "orthogonal", "results"))[0], "pefr_reconstruct", "pefr_reconstruct.plasmid.fasta")))
    shutil.rmtree(work, ignore_errors=True)


def main():
    graph_tests()
    orthogonal_tests()
    junction_tests()
    posterior_tests()
    encoder_tests()
    chain_tests()
    print()
    if FAILURES:
        print("PEFR STAGE 3 TESTS FAILED: " + "; ".join(FAILURES))
        return 1
    print("ALL PEFR STAGE 3 TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
