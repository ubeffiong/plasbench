#!/usr/bin/env python3
"""consensus_evidence.py: the evidence families, the shared-assembly identity check, bin overlap and the tool-diversity table.

Constructed contigs, bins and labels with known answers, so no tool is run. The point of every check: support is counted in independent families, a mismatching
assembly is refused rather than guessed at, and the diversity numbers say what they should when two tools are right and wrong together or apart.
"""
import csv
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import consensus_evidence as ce  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def write(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(Path(path), "w", encoding="utf-8", newline="\n") as _fh:
        _fh.write(text)


def seq(n, seed):
    import random
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(n))


def fasta(records):
    return "".join(f">{name}\n{sequence}\n" for name, sequence in records.items())


def bins_file(bins):
    return "bin_id\tsequence_id\n" + "".join(f"{b}\t{c}\n" for b, cs in bins.items() for c in cs)


def main():
    families = ce.read_families()
    rules = ce.read_rules()

    print("the family table")
    with open(ROOT / "config" / "tool_capabilities.tsv", newline="", encoding="utf-8") as handle:
        registered = {row["tool"] for row in csv.DictReader((l for l in handle if not l.startswith("#")), delimiter="\t")}
    check("every tool of the registry has a family row, and no row names an unknown tool", registered == set(families), (sorted(registered - set(families)), sorted(set(families) - registered)))
    check("gplas2_mob repeats MOB-recon's evidence and PlasmidEC repeats three tools: neither is an independent vote",
          families["gplas2_mob"]["vote"] == "dependent" and families["gplas2_mob"]["depends_on"] == ["mob_recon"]
          and families["plasmidec"]["vote"] == "dependent" and set(families["plasmidec"]["depends_on"]) == {"rfplasmid", "plascope", "platon"})
    check("a tool that writes sequences, or works on another assembly, cannot vote on the shared contigs",
          all(not ce.can_vote_on_contigs(t, families) for t in ("plasmidspades", "plassembler", "hybracter_long", "flye_mob_recon", "trycycler_mob_recon", "plsmd", "spades_like")))
    check("the demo stand-ins sit in the family of the tool they imitate, and gplas_like repeats mob_like",
          families["mob_like"]["family"] == "mob_database" and families["gplas_like"]["vote"] == "dependent" and families["gplas_like"]["depends_on"] == ["mob_like"]
          and ce.independent_families({"mob_like", "gplas_like"}, families) == {"mob_database"})
    check("contig classifiers and binners can", all(ce.can_vote_on_contigs(t, families) for t in ("mob_recon", "platon", "genomad", "rfplasmid", "gplas2_mob", "plasmidec")))
    check("MOB-recon plus the gplas2 it seeds is ONE family of support", ce.independent_families({"mob_recon", "gplas2_mob"}, families) == {"mob_database"})
    check("PlasmidEC with RFPlasmid, PlaScope and Platon adds nothing beyond those three's families",
          ce.independent_families({"plasmidec", "rfplasmid", "plascope", "platon"}, families) == {"kmer_ml", "database_homology"})
    check("PlaScope and Platon are one family (database homology): two tools, one vote", ce.independent_families({"platon", "plascope"}, families) == {"database_homology"})
    check("a baseline is shown but never a vote", ce.independent_families({"baseline_coverage", "baseline_reference"}, families) == set())
    check("three genuinely different families count three", len(ce.independent_families({"mob_recon", "genomad", "rfplasmid"}, families)) == 3)
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "f.tsv"
        write(bad, "tool\tevidence_family\toutput_level\tvote\tdepends_on\tnote\nx\tf\tcontig_class\tmaybe\t\t\n")
        try:
            ce.read_families(bad)
            refused = False
        except ValueError:
            refused = True
        check("a misspelt vote is an error, not a silent change of who counts", refused)
        write(bad, "tool\tevidence_family\toutput_level\tvote\tdepends_on\tnote\nx\tf\tcontig_class\tdependent\ty\t\n")
        try:
            ce.read_families(bad)
            refused = False
        except ValueError:
            refused = True
        check("a dependency on a tool with no row is an error", refused)
    check("the thresholds are the committed ones", rules == {"min_contig_length": 1000, "bootstrap_iterations": 1000, "min_diversity_isolates": 5, "graph_index_kmer": 32, "graph_identity_min_mapped": 0.9, "graph_identity_partial_mapped": 0.1, "graph_call_min_fraction": 0.5, "short_repeat_max_length": 3000, "repeat_depth_ratio": 1.5, "chromosomal_depth_low": 0.75, "chromosomal_depth_high": 1.35, "bin_incompatible_jaccard": 0.3, "fragment_min_share": 0.2, "split_depth_ratio": 2.0}, rules)

    print("right-and-wrong agreement statistics")
    check("tools right and wrong together: Q = 1 and kappa = 1", ce.yule_q(10, 0, 0, 10) == 1 and ce.kappa(10, 0, 0, 10) == 1)
    check("tools unrelated: Q = 0 and kappa = 0", ce.yule_q(25, 25, 25, 25) == 0 and abs(ce.kappa(25, 25, 25, 25)) < 1e-12)
    check("each right where the other is wrong: Q = -1", ce.yule_q(0, 10, 10, 0) == -1)
    check("undefined cases are blank, not zero", ce.yule_q(0, 0, 0, 0) is None and ce.kappa(0, 0, 0, 0) is None and ce.yule_q(5, 0, 0, 0) is None)

    print("the shared assembly: identity by hash")
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        a, b, c = seq(1500, 1), seq(1200, 2), seq(400, 3)
        write(data / "s1" / "contigs.fasta", fasta({"NODE_1_length_1500_cov_30.0": a, "NODE_2_length_1200_cov_5.0": b, "NODE_3_length_400_cov_9.0": c}))
        gfa = "H\tVN:Z:1.0\n" + "".join(f"S\t{n}\t{s}\tDP:f:1.0\n" for n, s in (("NODE_1_length_1500_cov_30.0", a), ("NODE_2_length_1200_cov_5.0", ce._revcomp(b)), ("NODE_3_length_400_cov_9.0", c)))
        write(data / "s1" / "assembly_graph.gfa", gfa)
        rows, summary = ce.build_manifest("s1", data / "s1", 1000)
        check("same sequences (one on the other strand) are identical", summary["assembly_identity"] == "identity_ok" and summary["contigs_matching_graph"] == 3, summary)
        check("a contig under the length floor is marked filtered_out, not dropped", {r["contig"]: r["filtered_out"] for r in rows}["NODE_3_length_400_cov_9.0"] == 1 and len(rows) == 3)
        check("depth comes from the SPAdes header and the sequence hash is recorded", rows[0]["depth"] == "30.0000" and len(rows[0]["sequence_sha256"]) == 64)
        check("both file hashes are recorded", len(summary["contigs_fasta_sha256"]) == 64 and len(summary["assembly_graph_sha256"]) == 64)
        write(data / "s2" / "contigs.fasta", fasta({"n1": a, "n2": b}))
        write(data / "s2" / "assembly_graph.gfa", f"S\tn1\t{a}\nS\tn2\t{seq(1200, 99)}\n")
        _, summary = ce.build_manifest("s2", data / "s2", 1000)
        check("the same NAME with a different SEQUENCE is a mismatch (names are not trusted)", summary["assembly_identity"] == "identity_mismatch" and summary["contigs_differing_from_graph"] == 1, summary)
        write(data / "s3" / "contigs.fasta", fasta({"n1": a}))
        check("no graph file is stated, not guessed", ce.build_manifest("s3", data / "s3", 1000)[1]["assembly_identity"] == "no_graph")
        write(data / "s4" / "contigs.fasta", fasta({"n1": a}))
        write(data / "s4" / "assembly_graph.gfa", "S\tn1\t*\n")
        check("a graph without sequences cannot confirm identity", ce.build_manifest("s4", data / "s4", 1000)[1]["assembly_identity"] == "graph_without_sequence")
        write(data / "s5" / "contigs.fasta", fasta({"n1": a}))
        write(data / "s5" / "assembly_graph.gfa", f"S\tother\t{a}\n")
        check("a graph with other names but the same sequence is this assembly's graph, found by sequence", ce.build_manifest("s5", data / "s5", 1000)[1]["assembly_identity"] == "identity_ok_by_segments")
        write(data / "s7" / "contigs.fasta", fasta({"n1": a}))
        write(data / "s7" / "assembly_graph.gfa", f"S\tother\t{seq(1500, 55)}\n")
        check("a graph with other names and other sequences is not this assembly's graph", ce.build_manifest("s7", data / "s7", 1000)[1]["assembly_identity"] == "graph_not_this_assembly")
        check("no contigs file: no assembly", ce.build_manifest("s6", data / "s6", 1000)[1]["assembly_identity"] == "no_assembly")

    print("what each tool said")
    with tempfile.TemporaryDirectory() as tmp:
        results = Path(tmp) / "results"
        contigs = {"c1": {"length": 5000, "depth": 3.0}, "c2": {"length": 3000, "depth": 3.0}, "c3": {"length": 800, "depth": 3.0}, "c4": {"length": 9000, "depth": 1.0}}
        index = ce.copy_number.build_lookup_index(contigs)
        write(results / "s" / "pred_mob_recon.bins.tsv", bins_file({"AA1": ["c1", "c2"]}))
        calls, bins, reason, _ = ce.tool_calls(results, "s", "mob_recon", contigs, index, rules)
        check("a bins file gives the tool's calls and its bins", calls == {"c1": "plasmid", "c2": "plasmid", "c3": "filtered_out", "c4": "not_plasmid"} and bins == {"AA1": ["c1", "c2"]}, (calls, bins))
        write(results / "s" / "pred_platon.plasmid.fasta", ">c1\nACGT\n>c4 some text\nACGT\n")
        calls, bins, _, _ = ce.tool_calls(results, "s", "platon", contigs, index, rules)
        check("a plasmid FASTA of contigs gives calls and no bins", calls["c1"] == "plasmid" and calls["c4"] == "plasmid" and calls["c2"] == "not_plasmid" and bins is None)
        write(results / "s" / "pred_genomad.plasmid.fasta", "")
        calls, _, _, _ = ce.tool_calls(results, "s", "genomad", contigs, index, rules)
        check("a finished run with an empty prediction called nothing plasmid (it is not unassessed)", calls is not None and "plasmid" not in calls.values())
        write(results / "s" / "pred_plsmd.plasmid.fasta", ">new_plasmid_1\nACGT\n>new_plasmid_2\nACGT\n")
        calls, _, reason, _ = ce.tool_calls(results, "s", "plsmd", contigs, index, rules)
        check("a prediction of new sequences is not a vote on the contigs", calls is None and reason == "not_assembly_contigs", reason)
        write(results / "s" / "pred_rfplasmid.bins.tsv", "sample\tbin\tcontig\n")
        write(results / "s" / "pred_rfplasmid.plasmid.fasta", ">c2\nACGT\n")
        calls, bins, _, _ = ce.tool_calls(results, "s", "rfplasmid", contigs, index, rules)
        check("a bins file with a header and no rows does not hide the FASTA (a classifier writes both)", calls is not None and calls["c2"] == "plasmid" and calls["c1"] == "not_plasmid" and bins is None, calls)
        write(results / "s" / "pred_rfempty.bins.tsv", "sample\tbin\tcontig\n")
        calls, _, _, _ = ce.tool_calls(results, "s", "rfempty", contigs, index, rules)
        check("a header-only bins file and no FASTA called nothing plasmid", calls is not None and "plasmid" not in calls.values(), calls)
        calls, _, reason, _ = ce.tool_calls(results, "s", "plascope", contigs, index, rules)
        check("no prediction file is stated", calls is None and reason == "no_prediction")

    print("the graph in another namespace (SPAdes names segments 5, 7, 19 and contigs NODE_1_length_...)")
    with tempfile.TemporaryDirectory() as tmp:
        data, results = Path(tmp) / "data", Path(tmp) / "results"
        k = rules["graph_index_kmer"]
        s1, s2, s3, s4 = seq(1500, 21), seq(1200, 22), seq(1300, 23), seq(1100, 24)
        # contig A = s1 then s2 then s3 (overlaps of 20 are ignored: the segments sit whole inside); contig B = reverse complement of s3 then s4; so s3 is in BOTH contigs (a repeat)
        contig_a, contig_b = s1 + s2 + s3, ce._revcomp(s3) + s4
        write(data / "g" / "contigs.fasta", fasta({"NODE_1_length_4000_cov_9.0": contig_a, "NODE_2_length_2400_cov_30.0": contig_b}))
        write(data / "g" / "assembly_graph.gfa", "".join(f"S\t{n}\t{x}\tKC:i:100\n" for n, x in (("5", s1), ("7", s2), ("19", s3), ("23", s4))) + "L\t5\t+\t7\t+\t0M\n")
        rows, summary, assembly = ce.load_assembly("g", data / "g", rules)
        assembly["identity"] = summary["assembly_identity"]
        check("a graph whose segments all sit inside the contigs is the graph of this assembly, found by sequence", summary["assembly_identity"] == "identity_ok_by_segments" and summary["segment_bases_found_in_contigs"] == 1.0, summary)
        check("a segment of a repeat is placed in both contigs, on either strand",
              {(c, st) for c, _, st in assembly["placed"]["19"]} == {("NODE_1_length_4000_cov_9.0", "+"), ("NODE_2_length_2400_cov_30.0", "-")}, assembly["placed"]["19"])
        check("the manifest says how many segments sit inside each contig", {r["contig"]: r["segments_inside"] for r in rows} == {"NODE_1_length_4000_cov_9.0": 3, "NODE_2_length_2400_cov_30.0": 2})
        contigs_g = ce.copy_number.read_contigs(str(data / "g" / "contigs.fasta"))
        index_g = ce.copy_number.build_lookup_index(contigs_g)
        write(results / "g" / "pred_gplas2_external.bins.tsv", bins_file({"Bin_1": ["S5_KC:i:100_", "S7_KC:i:100_"], "Bin_2": ["S23_KC:i:100_"]}))
        calls, bins, reason, detail = ce.tool_calls(results, "g", "gplas2_external", contigs_g, index_g, rules, assembly)
        fractions = detail["fractions"]
        check("gplas2's S<segment>_KC:i:.. names are projected onto contigs by where the segments sit: A is 2700 of 4000 bases in plasmid segments (0.675), B is 1100 of 2400 (0.458)",
              abs(fractions["NODE_1_length_4000_cov_9.0"] - 2700 / 4000) < 1e-9 and abs(fractions["NODE_2_length_2400_cov_30.0"] - 1100 / 2400) < 1e-9 and detail["namespace"] == "graph_segment", fractions)
        check("a contig is plasmid when at least half of its bases are in plasmid segments: A yes, B no",
              calls == {"NODE_1_length_4000_cov_9.0": "plasmid", "NODE_2_length_2400_cov_30.0": "not_plasmid"}, calls)
        check("a bin of segments becomes a bin of the contigs that are mostly inside it", bins == {"Bin_1": ["NODE_1_length_4000_cov_9.0"]}, bins)
        write(results / "g" / "pred_genomad.plasmid.fasta", ">19\nACGT\n")
        calls, _, _, detail = ce.tool_calls(results, "g", "genomad", contigs_g, index_g, rules, assembly)
        check("a bare segment name (19) is read too: the repeat segment lights both contigs, A at 1300/4000 stays below half, B at 1300/2400 is plasmid",
              calls == {"NODE_1_length_4000_cov_9.0": "not_plasmid", "NODE_2_length_2400_cov_30.0": "plasmid"}, (calls, detail["fractions"]))
        write(results / "g" / "pred_platon.plasmid.fasta", ">999\nACGT\n>998\nACGT\n")
        check("ids that are neither contigs nor segments are not a vote", ce.tool_calls(results, "g", "platon", contigs_g, index_g, rules, assembly)[2] == "not_assembly_contigs")
        write(data / "h" / "contigs.fasta", fasta({"NODE_1_length_4000_cov_9.0": contig_a}))
        write(data / "h" / "assembly_graph.gfa", f"S\t5\t{seq(300, 91)}\nS\t7\t{seq(200, 92)}\n")
        _, summary_h, assembly_h = ce.load_assembly("h", data / "h", rules)
        check("the graph of another assembly is stated, and finds no segment inside the contigs", summary_h["assembly_identity"] == "graph_not_this_assembly" and summary_h["segment_bases_found_in_contigs"] == 0.0, summary_h)
        assembly_h["identity"] = summary_h["assembly_identity"]
        write(results / "h" / "pred_gplas2_external.bins.tsv", bins_file({"Bin_1": ["S5_KC:i:100_"]}))
        contigs_h = ce.copy_number.read_contigs(str(data / "h" / "contigs.fasta"))
        check("a tool that names segments of a graph that is not this assembly's is left out, not guessed at",
              ce.tool_calls(results, "h", "gplas2_external", contigs_h, ce.copy_number.build_lookup_index(contigs_h), rules, assembly_h)[2] == "graph_not_usable_graph_not_this_assembly")
        write(data / "p" / "contigs.fasta", fasta({"NODE_1_length_4000_cov_9.0": contig_a}))
        write(data / "p" / "assembly_graph.gfa", f"S\t5\t{s1}\nS\t7\t{seq(200, 93)}\nS\t8\t{seq(250, 94)}\n")
        check("a graph with some segments inside the contigs and some not is partly mapped", ce.load_assembly("p", data / "p", rules)[1]["assembly_identity"] == "graph_partly_mapped")
        write(data / "t" / "contigs.fasta", fasta({"c1": contig_a}))
        write(data / "t" / "assembly_graph.gfa", f"S\t1\t{s1[:20]}\n")
        check("a segment shorter than the index k-mer cannot be placed and is not counted against the graph", ce.place_segments({"c1": contig_a}, {"1": s1[:k - 1]}, k) == {} and k > 20)

    print("bin overlap: matched by content, never by name")
    lengths = {"c1": 5000, "c2": 3000, "c3": 2000, "c4": 9000, "c5": 4000}
    rows = ce.overlap_rows("s", {"mob_recon": {"AA474": ["c1", "c2"], "AB1": ["c4"]}, "gplas2_external": {"Bin_1": ["c1", "c2", "c3"], "Bin_2": ["c5"]}}, lengths)
    edges = {(r["bin_b"], r["bin_a"]): r for r in rows if r["status"] == "ok"}   # the tools sort as gplas2_external, mob_recon
    check("AA474 matches Bin_1 although the names share nothing: Jaccard 8000/10000", abs(float(edges[("AA474", "Bin_1")]["jaccard_bp"]) - 0.8) < 1e-9 and edges[("AA474", "Bin_1")]["best_match"] == "mutual")
    check("bins that share no contig produce no edge but are listed as unmatched", {(r["bin_b"], r["bin_a"]) for r in rows if r["status"] == "no_overlapping_bin"} == {("AB1", ""), ("", "Bin_2")})
    split = ce.overlap_rows("s", {"a": {"X": ["c1", "c2", "c4"]}, "b": {"P": ["c1", "c2"], "Q": ["c4"]}}, lengths)
    check("one bin of A over two bins of B: both edges listed; the larger overlap (Q, 9000 bp) is the mutual best match, P chose X but X did not choose P",
          {(r["bin_b"], r["best_match"]) for r in split} == {("P", "b_best"), ("Q", "mutual")}, [(r["bin_b"], r["best_match"]) for r in split])

    print("diversity: do two tools make different mistakes?")
    labels = {f"c{i}": {"length": 1000 * (i + 1), "label": "PLASMID" if i < 4 else "CHROMOSOME", "plasmids": ["p1"] if i < 4 else []} for i in range(10)}
    labels["short"] = {"length": 500, "label": "SHORT", "plasmids": []}
    labels["amb"] = {"length": 2000, "label": "AMBIGUOUS", "plasmids": []}

    def calls_of(plasmid_contigs):
        out = {c: ("plasmid" if c in plasmid_contigs else "not_plasmid") for c in labels}
        return out

    same = [{"sample": f"s{i}", "calls": {"mob_recon": calls_of({"c0", "c1", "c9"}), "genomad": calls_of({"c0", "c1", "c9"})}, "labels": labels} for i in range(6)]
    pairs = ce.diversity_rows(same, families, 200, 5)
    check("two tools with the same calls: Q = 1, nothing found by only one, a full interval from six isolates",
          len(pairs) == 1 and pairs[0]["yule_q"] == "1.000000" and pairs[0]["share_found_by_only_one"] == "0.000000" and pairs[0]["yule_q_ci_low"] != "" and pairs[0]["status"] == "ok", pairs)
    check("excluded and short and ambiguous contigs are not counted", pairs[0]["n_contigs"] == 6 * 10)
    opposite = [{"sample": f"s{i}", "calls": {"mob_recon": calls_of({"c0", "c1"}), "genomad": calls_of({"c2", "c3"})}, "labels": labels} for i in range(6)]
    pair = ce.diversity_rows(opposite, families, 200, 5)[0]
    check("tools that find different plasmid contigs: all truth plasmid bases are found by exactly one tool, the union finds everything, the intersection nothing",
          pair["share_found_by_only_one"] == "1.000000" and pair["union_recall_bp"] == "1.000000" and pair["intersection_precision_bp"] == "", pair)
    check("their errors are NOT the same ones: Q is below 1", float(pair["yule_q"]) < 1, pair["yule_q"])
    few = ce.diversity_rows(same[:3], families, 200, 5)[0]
    check("fewer than five isolates: the number is given, the interval is not, and it is labelled descriptive", few["yule_q"] == "1.000000" and few["yule_q_ci_low"] == "" and few["status"] == "descriptive_few_isolates", few)
    check("the pair is flagged when one tool depends on the other", ce.diversity_rows([{"sample": "s", "calls": {"mob_recon": calls_of({"c0"}), "gplas2_mob": calls_of({"c0"})}, "labels": labels}], families, 50, 5)[0]["same_family"] == 1)
    check("a pair never run together on an isolate with truth is stated, not scored",
          ce.diversity_rows([{"sample": "s", "calls": {"mob_recon": calls_of({"c0"}), "genomad": None}, "labels": labels}], families, 50, 5) == [] or
          all(r["status"] != "ok" for r in ce.diversity_rows([{"sample": "s", "calls": {"mob_recon": calls_of({"c0"}), "genomad": None}, "labels": labels}], families, 50, 5)))
    check("the same inputs give the same interval (deterministic)", ce.diversity_rows(same, families, 200, 5) == ce.diversity_rows(same, families, 200, 5))

    print("one run, end to end")
    with tempfile.TemporaryDirectory() as tmp:
        data, results = Path(tmp) / "data", Path(tmp) / "results"
        a, b = seq(5000, 11), seq(3000, 12)
        for sample in ("good", "bad"):
            write(data / sample / "contigs.fasta", fasta({"c1": a, "c2": b}))
            write(data / sample / "assembly_graph.gfa", f"S\tc1\t{a}\nS\tc2\t{b if sample == 'good' else seq(3000, 77)}\n")
            write(data / sample / "contig_labels.tsv", "contig\tlength\tlabel\tplasmid_fraction\tchromosome_fraction\tbest_plasmid\treason\tplasmids\n"
                  "c1\t5000\tPLASMID\t1\t0\tp1\t\tp1\nc2\t3000\tCHROMOSOME\t0\t1\t\t\t\n")
            write(results / sample / "pred_mob_recon.bins.tsv", bins_file({"AA1": ["c1"]}))
            write(results / sample / "pred_gplas2_external.bins.tsv", bins_file({"Bin_1": ["c1"]}))
            write(results / sample / "pred_plasmidspades.plasmid.fasta", ">new1\nACGT\n")
        status = Path(tmp) / "tool_status.tsv"
        write(status, "sample\ttool\tstatus\n" + "".join(f"{s}\t{t}\t{st}\n" for s in ("good", "bad") for t, st in (("mob_recon", "completed"), ("gplas2_external", "reused"), ("plasmidspades", "completed"), ("platon", "failed"))))
        out = str(Path(tmp) / "out" / "benchmark")
        (Path(tmp) / "out").mkdir()
        counts = ce.build(str(status), str(results), str(data), out)
        summary = json.loads(Path(out + ".conflict_summary.json").read_text(encoding="utf-8"))
        by_sample = {s["sample"]: s for s in summary["isolates"]}
        check("both isolates are read and the manifest has a row per contig", counts["isolates"] == 2 and counts["manifest_rows"] == 4, counts)
        check("the isolate whose graph holds other sequences is refused with that reason; its tools are left out",
              summary["isolates_excluded_for_identity"] == ["bad"] and summary["tools_left_out"]["bad"]["mob_recon"] == "assembly_identity_mismatch" and by_sample["bad"]["tools_used"] == [], summary["tools_left_out"])
        check("the good isolate used the two tools that can vote; the assembler is left out with its reason; a failed tool is not read",
              by_sample["good"]["tools_used"] == ["gplas2_external", "mob_recon"] and summary["tools_left_out"]["good"] == {"plasmidspades": "sequence_cannot_vote_on_shared_contigs"}, summary["tools_left_out"])
        check("bin overlap is written for the good isolate only", Path(out + ".bin_overlap_edges.tsv").read_text(encoding="utf-8").count("\ngood\t") == 1 and "\nbad\t" not in Path(out + ".bin_overlap_edges.tsv").read_text(encoding="utf-8"))
        check("a gplas2_external that repeats an unknown seed is not counted as a second family",
              by_sample["good"]["families_voting"] == ["mob_database"], by_sample["good"]["families_voting"])
        check("the summary records the rules and the families file's hash", summary["rules"]["min_contig_length"] == 1000 and len(summary["families_sha256"]) == 64)
        first = Path(out + ".tool_diversity.tsv").read_bytes()
        ce.build(str(status), str(results), str(data), out)
        check("running again writes the same bytes", first == Path(out + ".tool_diversity.tsv").read_bytes())

    print()
    if FAILURES:
        print("CONSENSUS EVIDENCE TESTS FAILED")
        for failure in FAILURES:
            print(" -", failure)
        sys.exit(1)
    print("ALL CONSENSUS EVIDENCE TESTS PASSED")


if __name__ == "__main__":
    main()
