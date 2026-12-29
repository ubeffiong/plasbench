#!/usr/bin/env python3
"""pefr_audit.py: the evidence-fusion audit (docs/PEFR.md). Hand-built evidence tables whose right answer is known.

Checks: the rules file is valid and bad rules are named; each observation kind reads as intended; a claim is a state and never a number; a family counts once (mapping and
k-mer support are one family); priors and shared evidence cannot make a claim `supported` but contradicting evidence always counts; a tool that uses the evidence is
flagged; the graph is never assumed (no graph -> closure not measured, with the reason); identifiability follows the posterior-graph track's own tables (and an unreliable
sampler is "not assessed", never "not identifiable"); next steps follow the states; ablation names what each family changes; the output is deterministic, carries the SHA-256 of
the rules, and is read by no scorer, ranking or recommender.
"""
import csv
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import pefr_audit as pa  # noqa: E402

FAILURES = []
TMP = tempfile.mkdtemp(prefix="pefr_")


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def put(name, text):
    path = os.path.join(TMP, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(text)
    return path


def write_rows(name, fields, rows):
    return put(name, "\t".join(fields) + "\n" + "".join("\t".join(str(r.get(k, "")) for k in fields) + "\n" for r in rows))


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def ev(sample, tool, category, metric, value, status="ok", same="unknown"):
    return {"sample": sample, "tool": tool, "analysis_track": "reads_only", "category": category, "metric": metric, "value": value, "evidence_source": "test",
            "tool_uses_same_evidence": same, "status": status}


def isolate(sample, capped="1"):
    return [ev(sample, "", "isolate", "map_pairs_capped", capped), ev(sample, "", "isolate", "kmer_pairs_capped", capped), ev(sample, "", "isolate", "map_pairs_used", "500000")]


def good(sample, tool, over=None):
    rows = {("read_mapping", "uncovered_fraction"): "0.000", ("read_mapping", "discordant_pair_fraction"): "0.002", ("read_mapping", "low_depth_window_fraction"): "0.000",
            ("read_mapping", "window_depth_cv"): "0.20", ("kmer_support", "kmer_unsupported_fraction"): "0.004", ("kmer_support", "kmer_collapsed_fraction"): "0.05",
            ("kmer_support", "kmer_excess_fraction"): "0.01", ("graph_closure", "bins_assessed"): "2", ("graph_closure", "bins_closed"): "2",
            ("content", "replicon_loci"): "1", ("content", "rrna_loci"): "0", ("core_genes", "core_gene_hits"): "0"}
    rows.update(over or {})
    return [ev(sample, tool, c, m, v, "ok" if v != "" else "no_graph") for (c, m), v in rows.items()]


def states(claims, sample, tool):
    return {r["claim"]: r["state"] for r in claims if r["sample"] == sample and r["tool"] == tool}


def main():
    rules = pa.load_rules()
    check("the shipped rules file loads, one id each, every claim covered", len(rules) >= 15 and {r["claim"] for r in rules} == set(pa.CLAIMS))
    G = "molecule_membership"
    for label, text in (("unknown claim", "x\tnope\tf\tdata\tsame_reads\tc\tm\tlow\t1\t\t\n"), ("unknown role", f"x\t{G}\tf\tboss\tsame_reads\tc\tm\tlow\t1\t\t\n"),
                        ("unknown origin", f"x\t{G}\tf\tdata\tmagic\tc\tm\tlow\t1\t\t\n"),
                        ("unknown kind", f"x\t{G}\tf\tdata\tsame_reads\tc\tm\tsquare\t1\t\t\n"), ("no threshold", f"x\t{G}\tf\tdata\tsame_reads\tc\tm\tlow\t\t\t\n"),
                        ("text threshold", f"x\t{G}\tf\tdata\tsame_reads\tc\tm\tlow\tabc\t\t\n"),
                        ("repeated id", f"x\t{G}\tf\tdata\tsame_reads\tc\tm\tlow\t1\t\t\nx\t{G}\tf\tdata\tsame_reads\tc\tn\tlow\t1\t\t\n"),
                        ("one family, two roles", f"x\t{G}\tf\tdata\tsame_reads\tc\tm\tlow\t1\t\t\ny\t{G}\tf\tprior\tsame_reads\tc\tn\tlow\t1\t\t\n"),
                        ("one family, two origins", f"x\t{G}\tf\tdata\tsame_reads\tc\tm\tlow\t1\t\t\ny\t{G}\tf\tdata\tseparate_data\tc\tn\tlow\t1\t\t\n")):
        head = "rule_id\tclaim\tfamily\trole\torigin\tcategory\tmetric\tkind\tsupport\tcontradict\tnote\n"
        try:
            pa.load_rules(put("bad_rules.tsv", head + text))
            check(f"rules: {label} is refused", False)
        except pa.RuleError as error:
            check(f"rules: {label} is refused, naming the rule", "rule" in str(error) or "family" in str(error))

    L = {"kind": "low", "support_at": 0.01, "contradict_at": 0.1}
    H = {"kind": "high", "support_at": 0.9, "contradict_at": 0.1}
    PS = {"kind": "presence_support", "support_at": None, "contradict_at": None}
    PC = {"kind": "presence_contradict", "support_at": None, "contradict_at": None}
    check("low: at or below support supports, at or above contradict contradicts, between is neutral",
          [pa.signal(L, v) for v in (0.0, 0.01, 0.05, 0.1, 0.5)] == [1, 1, 0, -1, -1])
    check("high is the mirror image", [pa.signal(H, v) for v in (1.0, 0.9, 0.5, 0.1, 0.0)] == [1, 1, 0, -1, -1])
    check("a missing value is None, never zero", pa.signal(L, None) is None)
    check("presence: absence of a marker is neutral, never a verdict",
          pa.signal(PS, 0) == 0 and pa.signal(PC, 0) == 0 and pa.signal(PS, 2) == 1 and pa.signal(PC, 2) == -1)

    S = "s1"
    evidence = (isolate(S) + good(S, "clean") + good(S, "chimera", {("read_mapping", "discordant_pair_fraction"): "0.12"})
                + good(S, "chromosomal", {("core_genes", "core_gene_hits"): "3"})
                + good(S, "nograph", {("graph_closure", "bins_assessed"): "", ("graph_closure", "bins_closed"): ""})
                + good(S, "open", {("graph_closure", "bins_closed"): "0"})
                + [ev(S, "empty", c, m, "", "no_prediction") for c, m in (("read_mapping", "uncovered_fraction"), ("kmer_support", "kmer_unsupported_fraction"))]
                + [ev(S, "agree", "agreement", "mean_pairwise_dissimilarity", "0.05", same="yes")]
                + good(S, "circular", {}) + [ev(S, "orth", "structural", "validated_closure_items", "1")] + good(S, "orth") + good(S, "nomarker", {("content", "replicon_loci"): "0"}))
    evidence = [r for r in evidence if not (r["tool"] == "circular")]
    for row in evidence:
        if row["tool"] == "orth" and row["category"] == "structural":
            pass
    consensus = [{"sample": S, "contig": c, "tools_assigning": t, "n_assigning": len(t.split(";")), "n_eligible": 3, "agreement_class": k, "amr_loci": a, "is_loci": i, "flag": f}
                 for c, t, k, a, i, f in (("c1", "clean;chimera;chromosomal", "all", "1", "0", ""), ("c2", "chimera", "single_tool", "1", "0", "uncertain"),
                                          ("c3", "clean;chimera", "majority", "0", "0", ""))]
    claims, ident, alts, steps, ablation, sensitivity, samples = pa.run(evidence, consensus, [], [], rules)
    clean_s, chimera_s, chrom_s = states(claims, S, "clean"), states(claims, S, "chimera"), states(claims, S, "chromosomal")

    check("every claim is a state from the fixed list, never a number", all(r["state"] in pa.STATES for r in claims))
    check("clean: sequence supported by the reads, structure supported, closure supported", (clean_s["sequence_supported"], clean_s["structure_order"], clean_s["circular_closure"]) == ("supported",) * 3, clean_s)
    check("clean: membership rests on a replicon marker alone -> prior_only (annotation is never proof)", clean_s["plasmid_derived"] == "prior_only", clean_s)
    check("chimera: discordant pairs contradict the order; the other claims are untouched", chimera_s["structure_order"] == "contradicted" and chimera_s["sequence_supported"] == "supported", chimera_s)
    check("chromosomal: a universal marker contradicts membership even though a replicon marker is there (contradiction beats a prior)", chrom_s["plasmid_derived"] == "contradicted", chrom_s)
    check("no graph: closure is not measured, with the reason, and a caveat on the structure claims",
          states(claims, S, "nograph")["circular_closure"] == "not_measured"
          and next(r for r in claims if r["tool"] == "nograph" and r["claim"] == "circular_closure")["status"] == "no_graph"
          and "no_graph" in next(r for r in claims if r["tool"] == "nograph" and r["claim"] == "structure_order")["caveats"])
    check("open ends: every bin open contradicts closure", states(claims, S, "open")["circular_closure"] == "contradicted")
    check("no prediction: nothing is measured, nothing is called supported", set(states(claims, S, "empty").values()) == {"not_measured"})
    check("agreement alone gives shared_only: it is never independent", states(claims, S, "agree")["molecule_membership"] == "shared_only")
    check("closure is supported on the graph but not validated by a spanning technology",
          next(r for r in claims if r["tool"] == "clean" and r["claim"] == "circular_closure")["orthogonal_validation"] == "not_supplied")
    check("with a validated closure item the orthogonal family is recorded",
          next(r for r in claims if r["tool"] == "orth" and r["claim"] == "circular_closure")["orthogonal_validation"] == "yes")
    check("the read cap is a caveat only when a check stopped at its cap",
          "reads_capped(map=500000,kmer=200000)" in next(r for r in claims if r["tool"] == "clean" and r["claim"] == "sequence_supported")["caveats"])
    uncapped = pa.run(isolate("u", "0") + good("u", "t"), [], [], [], rules)[0]
    capless = pa.run(good("v", "t"), [], [], [], rules)[0]
    check("no cap caveat when every read was used", "reads_cap" not in next(r for r in uncapped if r["claim"] == "sequence_supported")["caveats"])
    check("an older table that does not say is reads_cap_unknown, never silently complete", "reads_cap_unknown" in next(r for r in capless if r["claim"] == "sequence_supported")["caveats"])

    shared = pa.run(good(S, "t") and [dict(r, tool_uses_same_evidence="yes") for r in good(S, "t")], [], [], [], rules)[0]
    row = next(r for r in shared if r["claim"] == "sequence_supported")
    check("a tool that uses the same evidence: supported, but independent_support = no, and the caveat says why",
          row["state"] == "supported" and row["independent_support"] == "no" and row["tool_uses_evidence"] == "yes" and "tool_uses_this_evidence" in row["caveats"], row)
    clean_row = next(r for r in claims if r["tool"] == "clean" and r["claim"] == "sequence_supported")
    check("the reads that built the assembly are internal consistency, never independent, even when the tool does not use them",
          clean_row["independent_support"] == "no" and "internal_consistency" in clean_row["caveats"], clean_row)
    nouse = pa.run([dict(r, tool_uses_same_evidence="no") for r in good("w", "t")], [], [], [], rules)[0]
    owned = next(r for r in nouse if r["claim"] == "sequence_supported")
    check("tool_uses_evidence = no is read as such, and still not independent of the assembly", owned["tool_uses_evidence"] == "no" and owned["independent_support"] == "no")
    separate = pa.run([dict(r, tool_uses_same_evidence="no") for r in good("w", "t")], [], [], [], rules, independent_reads=True)[0]
    sep = next(r for r in separate if r["claim"] == "sequence_supported")
    check("with reads declared independent of the assembly and a tool that does not use them: independent_support = yes, no internal_consistency caveat",
          sep["independent_support"] == "yes" and "internal_consistency" not in sep["caveats"], sep)
    unknown = pa.run(good("w", "t"), [], [], [], rules, independent_reads=True)[0]
    check("unknown use is never read as independent", next(r for r in unknown if r["claim"] == "sequence_supported")["independent_support"] == "unknown")

    cargo = {t: states(claims, S, t)["cargo_context"] for t in ("clean", "chimera", "chromosomal")}
    check("cargo: a contig with an AMR gene that only the chimera tool placed contradicts that tool's cargo claim only", cargo["chimera"] == "contradicted" and cargo["clean"] != "contradicted", cargo)
    check("cargo: a tool with no cargo contig is not measured, not 'clean'", states(claims, S, "agree")["cargo_context"] == "not_measured")

    one = [r for r in ablation if r["tool"] == "chimera" and r["claim"] == "structure_order"]
    check("ablation: structure of the chimera rests on the reads; without them it is not measured", any(r["dropped_family"] == "reads" and r["state_without"] == "not_measured" and r["changed"] == "yes" for r in one), one)
    mem = [r for r in ablation if r["tool"] == "chromosomal" and r["claim"] == "plasmid_derived"]
    check("ablation: without the annotation family the chromosomal tool's membership is no longer contradicted", any(r["dropped_family"] == "annotation" and r["state_without"] != "contradicted" for r in mem), mem)
    check("ablation: one row per claim and family present", len(ablation) == len({(r["sample"], r["tool"], r["claim"], r["dropped_family"]) for r in ablation}) > 20)

    step_names = {(r["tool"], r["step"]) for r in steps}
    check("next steps: the chimera is sent to its junctions and long reads", ("chimera", "inspect_the_junctions_then_span_them_with_long_reads") in step_names)
    check("next steps: chromosomal content is to be checked", ("chromosomal", "check_for_chromosomal_sequence_in_the_prediction") in step_names)
    check("next steps: a supported closure still needs independent spanning evidence", ("clean", "independent_spanning_evidence_before_calling_the_circle_closed") in step_names)
    check("next steps: no step for a prediction nothing was measured on", not any(t == "empty" for t, _ in step_names))
    check("next steps: plasmid-ness resting on priors asks for read-level evidence", ("clean", "add_read_level_evidence_of_membership") in step_names)

    # alternatives, sensitivity, validation values
    alt = {(r["tool"], r["alternative"]) for r in alts}
    check("alternatives: a chromosomal marker leaves 'chromosomal segment' open, with the observation behind it", ("chromosomal", "chromosomal_segment") in alt
          and any("mem_core=3" in r["because"] for r in alts if r["tool"] == "chromosomal"))
    check("alternatives: discordant pairs leave a fusion or chimeric join open", ("chimera", "fusion_of_replicons_or_chimeric_join") in alt)
    check("alternatives: a replicon marker beside a chromosomal marker is an integrated element, a marker alone is not", ("chromosomal", "integrated_element") in alt and ("clean", "integrated_element") not in alt)
    check("alternatives: reads support but no marker places it -> novel or unplaced", ("nomarker", "novel_or_unplaced_sequence") in alt and ("clean", "novel_or_unplaced_sequence") not in alt)
    check("alternatives: a prediction nothing was measured on has none", not any(t == "empty" for t, _ in alt))
    sens_rows = [r for r in sensitivity if r["rule_id"] == "seq_kmer_unsupported"]
    check("sensitivity: both directions are reported for a rule, with what moved", {r["factor"] for r in sens_rows} == {"0.90", "1.10"} and all(r["predictions_assessed"] for r in sens_rows))
    edge = pa.run(good("e", "edge", {("kmer_support", "kmer_unsupported_fraction"): "0.099"}), [], [], [], rules)
    check("a value just under a threshold flips when the threshold moves 10 %: threshold_stable = no, and the sensitivity table names it",
          next(r for r in edge[0] if r["claim"] == "sequence_supported")["threshold_stable"] == "no"
          and any(r["rule_id"] == "seq_kmer_unsupported" and r["predictions_changed"] == 1 for r in edge[5]))
    mid = pa.run(good("m", "mid"), [], [], [], rules)
    check("a value far from every threshold is stable", next(r for r in mid[0] if r["claim"] == "sequence_supported")["threshold_stable"] == "yes")
    check("a whole-number threshold (a count or share boundary) is not moved: no row for it", not any(r["rule_id"] in ("car_single_tool", "clo_graph") for r in sensitivity))
    off = pa.run(good("e", "edge"), [], [], [], rules, delta=0)
    check("perturb 0 turns the sensitivity off", off[5] == [] and all(r["threshold_stable"] == "" for r in off[0]))
    values = pa.validation_values(good("v", "t") + good("v", "u", {("kmer_support", "kmer_unsupported_fraction"): "0.5"}))
    check("validation values: the state is an ordered score, contradicted below supported; a claim not measured is left out",
          values["sequence_supported"]["u"][0] < values["sequence_supported"]["t"][0] and "cargo_context" not in values)
    import hidden_reference_validation as hrv
    import reference_free_checks as rfc
    import reference_free_evidence as rfe
    check("hidden_reference_validation reads the claims as metrics of category pefr", hasattr(hrv, "pefr_audit") and "pefr" in (hrv.__doc__ or ""))
    # the claims, as the validation harness sees them: twelve isolates, four tools each, the better-supported tool is the more accurate one
    evid, outcomes, clusters = {}, {}, {}
    for i in range(12):
        sample = f"iso{i}"
        rows = []
        for j, (tool, unsupported) in enumerate((("a", "0.001"), ("b", "0.05"), ("c", "0.2"), ("d", "0.4"))):
            rows += good(sample, tool, {("kmer_support", "kmer_unsupported_fraction"): unsupported})
            outcomes[(sample, tool)] = ("short_read", 1.0 - 0.2 * j)
        evid[sample] = hrv.evidence_values(rows)
        for claim, by_tool in pa.validation_values(rows).items():
            evid[sample][("pefr", claim)] = by_tool
        clusters[sample] = f"c{i}"
    table = hrv.validate(evid, outcomes, clusters, {f"iso{i}": f"org{i % 4}" for i in range(12)}, "bin_f1", 3, 2)
    seq = [r for r in table if r["category"] == "pefr" and r["metric"] == "sequence_supported" and r["variant"] == "all_tools"]
    check("the claims meet the hidden-reference test: a pefr row, a positive mean rho, and a status from the registered list",
          len(seq) == 1 and float(seq[0]["mean_rho"]) > 0.5 and seq[0]["status"] in hrv.STATUSES, seq)
    check("claims never measured for any tool give no pefr row (not scored as zero)", not any(r["category"] == "pefr" and r["metric"] == "cargo_context" for r in table))
    # the evidence step records whether a read cap was reached
    saved = rfc.observe
    try:
        for pairs, expect in ((500000, ("500000", "1", "1")), (1000, ("1000", "0", "0"))):
            rfc.observe = lambda fastas, sample_dir, run, track, threads=4, info=None, **kw: (info.update(pairs=pairs, map_pairs=500000, kmer_pairs=200000) if info is not None else None) or {}
            rows = rfe.one_isolate("c1", "short_read", [], {}, os.path.join(TMP, "nores"), os.path.join(TMP, "nodata"), False, run_checks=True)
            got = {r["metric"]: r["value"] for r in rows if r["category"] == "isolate" and r["metric"].endswith(("used", "capped"))}
            check(f"the evidence table records the cap: {pairs} pairs used -> {got.get('map_pairs_used')} mapped, capped {got.get('map_pairs_capped')}",
                  got.get("map_pairs_used") == expect[0] and got.get("map_pairs_capped") == expect[1] and got.get("kmer_pairs_capped") == expect[2], got)
    finally:
        rfc.observe = saved

    # identifiability from the posterior-graph track's own tables
    status = [{"sample": "a", "producer": pa.REFERENCE_PRODUCER, "status": "written", "quality": "ok"}, {"sample": "b", "producer": pa.REFERENCE_PRODUCER, "status": "written", "quality": "ok"},
              {"sample": "c", "producer": pa.REFERENCE_PRODUCER, "status": "written", "quality": "ok"}, {"sample": "d", "producer": pa.REFERENCE_PRODUCER, "status": "written", "quality": "unreliable"},
              {"sample": "e", "producer": pa.REFERENCE_PRODUCER, "status": "no_graph", "quality": ""}, {"sample": "f", "producer": pa.REFERENCE_PRODUCER, "status": "written", "quality": "ok"}]
    sw = lambda s, flags, q="ok": [{"sample": s, "producer": pa.REFERENCE_PRODUCER, "unitig_id": f"u{i}", "abstain": a, "quality": q} for i, a in enumerate(flags)]
    switches = sw("a", ["no", "no", "no"]) + sw("b", ["yes", "yes", "yes"]) + sw("c", ["yes", "no", "no"]) + sw("d", ["yes", "yes"], "unreliable")
    out = {r["sample"]: r for r in pa.identifiability(status, switches, ["a", "b", "c", "d", "e", "f", "g"])}
    check("identifiability: no switch left open -> resolved", out["a"]["state"] == "resolved")
    check("identifiability: every switch open -> not_identifiable", out["b"]["state"] == "not_identifiable")
    check("identifiability: some open -> supported_not_unique", out["c"]["state"] == "supported_not_unique" and out["c"]["abstained"] == 1, out["c"])
    check("identifiability: an unreliable sampler is not_assessed, never not_identifiable", out["d"]["state"] == "not_assessed" and "unreliable" in out["d"]["reason"], out["d"])
    check("identifiability: no graph is not_assessed with the reason", out["e"]["state"] == "not_assessed" and out["e"]["reason"] == "no_graph")
    check("identifiability: a graph with no switch at all is resolved, and says so", out["f"]["state"] == "resolved" and "no switch" in out["f"]["reason"])
    check("identifiability: a sample the track did not run for is not_assessed, naming the setting", out["g"]["state"] == "not_assessed" and "RUN_POSTERIOR_GRAPH" in out["g"]["reason"])
    steps_ident = pa.next_steps({k: "supported" for k in pa.CLAIMS}, "not_identifiable", 3)
    check("next steps: a repeat the short reads cannot bridge asks for long reads, Hi-C or junction PCR", any(s.startswith("long_reads_or_hi_c") for s, _ in steps_ident))
    check("next steps: no step is asked for what was not assessed", not any(s.startswith("long_reads_or_hi_c") for s, _ in pa.next_steps({k: "supported" for k in pa.CLAIMS}, "not_assessed", "")))

    # end to end: the command, on the oracle graph's own posterior-graph tables
    data, results = os.path.join(TMP, "data"), os.path.join(TMP, "results")
    os.makedirs(os.path.join(data, "oracle"))
    os.makedirs(results)
    with open(os.path.join(ROOT, "demo", "posterior_graph", "oracle.gfa"), newline="") as src, open(os.path.join(data, "oracle", "assembly_graph.gfa"), "w", newline="") as dst:
        dst.write(src.read())
    sheet = put("sheet.tsv", "sample_id\tassembly_accession\noracle\tX\n")
    prefix = os.path.join(results, "benchmark")
    env = dict(os.environ, POSTERIOR_GRAPH_STEPS="9000", POSTERIOR_GRAPH_CHAINS="3")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "python", "posterior_graph_run.py"), "--sample-sheet", sheet, "--data-dir", data, "--results-dir", results, "--out-prefix", prefix],
                       capture_output=True, text=True, env=env)
    check("the posterior-graph job ran on the oracle graph", r.returncode == 0, r.stderr[-300:])
    write_rows("results/benchmark.reference_free_evidence.tsv", ["sample", "tool", "analysis_track", "category", "metric", "value", "evidence_source", "tool_uses_same_evidence", "status"],
               good("oracle", "toolA") + good("oracle", "toolB", {("read_mapping", "discordant_pair_fraction"): "0.2"}))
    cmd = [sys.executable, os.path.join(ROOT, "python", "pefr_audit.py"), "--results-dir", results]
    done = subprocess.run(cmd, capture_output=True, text=True)
    check("pefr_audit runs", done.returncode == 0, done.stderr[-400:])
    tables = {n: read(f"{prefix}.pefr_{n}.tsv") for n in ("claims", "identifiability", "alternatives", "next_steps", "ablation", "sensitivity")}
    check("six tables and a provenance file are written", all(tables[n] for n in ("claims", "identifiability", "next_steps", "ablation", "sensitivity")) and os.path.isfile(prefix + ".pefr.provenance.json"))
    check("the oracle graph's repeats are switches the data cannot settle -> supported_not_unique, from the real track's tables",
          any(r["sample"] == "oracle" and r["state"] == "supported_not_unique" for r in tables["identifiability"]), tables["identifiability"])
    check("and the next step names long reads, Hi-C or junction PCR", any(r["step"].startswith("long_reads_or_hi_c") for r in tables["next_steps"]))
    prov = json.load(open(prefix + ".pefr.provenance.json"))
    import hashlib
    check("the provenance names the rules by SHA-256 and says nothing is calibrated",
          prov["rules_sha256"] == hashlib.sha256(open(pa.RULES_FILE, "rb").read()).hexdigest() and prov["calibration"].startswith("none") and prov["inputs"]["posterior_status"])
    again = subprocess.run(cmd + ["--out-prefix", os.path.join(TMP, "twice", "benchmark")], capture_output=True, text=True)
    same = all(read(f"{prefix}.pefr_{n}.tsv") == read(os.path.join(TMP, "twice", f"benchmark.pefr_{n}.tsv")) for n in tables)
    check("the same input gives the same tables (a fixed decision rule)", again.returncode == 0 and same)
    nothing = subprocess.run([sys.executable, os.path.join(ROOT, "python", "pefr_audit.py"), "--results-dir", os.path.join(TMP, "nothing")], capture_output=True, text=True)
    check("no evidence table: a clear message and exit 2, nothing written", nothing.returncode == 2 and "reference-free evidence" in nothing.stderr and "Traceback" not in nothing.stderr)
    bad = subprocess.run(cmd + ["--rules", put("bad.tsv", "rule_id\tclaim\nx\ty\n")], capture_output=True, text=True)
    check("a broken rules file: exit 2 and a message, not a traceback", bad.returncode == 2 and "Traceback" not in bad.stderr, bad.stderr[-300:])
    # scorers, rankings and recommenders never read it
    offenders = []
    for folder in ("python", "plasbench"):
        for name in os.listdir(os.path.join(ROOT, folder)):
            if name.endswith(".py") and name != "pefr_audit.py":
                text = open(os.path.join(ROOT, folder, name), encoding="utf-8", errors="replace").read()
                if ("pefr_claims" in text or "import pefr_audit" in text) and name not in ("cli.py", "report_surfaces.py", "report_reads_only.py", "hidden_reference_validation.py", "pefr_posterior.py", "pefr_panel.py", "pefr_structure.py", "pefr_encoder.py", "pefr_export.py", "pefr_inference.py"):
                    offenders.append(name)
    check("no scorer, ranking or recommender reads the audit (only the hidden-reference test that checks it)", not offenders, offenders)
    print()
    if FAILURES:
        print("PEFR AUDIT TESTS FAILED")
        return 1
    print("ALL PEFR AUDIT TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
