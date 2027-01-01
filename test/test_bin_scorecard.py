#!/usr/bin/env python3
"""bin_scorecard.py: the per-bin biological check. Hand-built bins whose right answer is known; no program is run (annotation, core genes and minimap2 are replaced).

Each category: a healthy bin, the case your checklist calls a red flag, and "not measured" when the evidence is absent (never an ok, never zero). Also: the repeat
exemption of the depth check, bimodal depth, the size-conditional mobility and maintenance flags, the extended MOB-typer columns, the outputs and their provenance, and
that no scorer, ranking or recommender reads any of it.
"""
import csv
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import annotate_proteins as ap  # noqa: E402
import annotate_reference as ar  # noqa: E402
import bin_scorecard as bs  # noqa: E402

FAILURES = []
RULES = bs.load_rules()
COMPAT = bs.load_compatibility()


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def feat(sequence, kind, label, source="mob_typer"):
    return {"sequence_id": sequence, "start": "0", "end": "1", "feature_type": kind, "label": label, "source": source, "version": "t"}


def seq(n, gc=0.5):
    return ("GC" * int(n * gc) + "AT" * int(n * (1 - gc)))[:n]


def evidence(sequences, features=None, callers=None, core=None, proteins=None, depth=None, chrom=None, source="reads", graph=None):
    ok = {"mob_typer": "ok", "abricate_replicon": "ok", "barrnap": "ok"} if callers is None else callers
    by = {}
    for f in features or []:
        by.setdefault(f["sequence_id"], []).append(f)
    return bs.Evidence(sequences, by if features is not None or callers is None else None, ok, core, proteins, depth, None, source, chrom, 0.5, graph, COMPAT, declarations={})


def unit(*members, tool="t1", bin_id="b1"):
    return {"sample": "s", "tool": tool, "bin_id": bin_id, "members": list(members)}


def stat(wide, key):
    return wide[key]


def depth_info(d, low=0.0, pairs=100, discordant=0, windows=40, low_windows=0):
    return {"depth": d, "low_mapq_share": low, "pairs": pairs, "discordant": discordant, "windows": windows, "low_windows": low_windows}


def replicon():
    print("replicon")
    r, names, conflict = bs.check_replicon({"mob_typer": ["IncFII"]}, True, COMPAT)
    check("one replicon is ok", r["status"] == "ok" and names == ["IncFII"], r)
    r, _, _ = bs.check_replicon({"mob_typer": []}, True, COMPAT)
    check("no replicon is a flag, never a fail", r["status"] == "flag" and r["reason"] == "no_replicon", r)
    r, _, conflict = bs.check_replicon({"abricate_replicon": ["IncFII(pCoo)_1_pCoo", "IncFII(Yp)_1_Yersinia"]}, True, COMPAT)
    check("two alleles of one type are a chimera candidate", r["status"] == "fail" and r["reason"] == "incompatible_replicons" and conflict.startswith("IncFII:"), (r, conflict))
    r, _, _ = bs.check_replicon({"mob_typer": ["IncFIB(AP001918)", "IncFII"]}, True, COMPAT)
    check("IncFIB with IncFII is a listed multireplicon, ok", r["status"] == "ok", r)
    r, _, conflict = bs.check_replicon({"mob_typer": ["IncHI1B", "ColRNAI"]}, True, COMPAT)
    check("two types not in the table are flagged unreviewed, not failed", r["status"] == "flag" and r["reason"] == "multiple_replicon_types_unreviewed" and "ColRNAI" in conflict, (r, conflict))
    r, _, _ = bs.check_replicon({"mob_typer": ["IncFII"], "abricate_replicon": ["IncFII(pCoo)_1_pCoo"]}, True, COMPAT)
    check("the same type named by two callers is not a conflict", r["status"] == "ok", r)
    r, _, _ = bs.check_replicon({}, False, COMPAT)
    check("no replicon caller ran: not_measured, not no_replicon", r["status"] == "not_measured", r)


def mobility():
    print("mobility")
    big, small = 60000, 12000
    f = [feat("c", "mob", "MOBF"), feat("c", "mpf", "MPF_F"), feat("c", "mobility", "conjugative"), feat("c", "orit", "MOBF")]
    r, klass, relaxase, mpf, orit, mismatch = bs.check_mobility(f, True, big, True, [], RULES)
    check("a large conjugative bin is ok and keeps the columns", r["status"] == "ok" and klass == "conjugative" and relaxase == "MOBF" and mpf == "MPF_F" and orit == "MOBF", r)
    r, *_, mismatch = bs.check_mobility([], True, big, True, [], RULES)
    check("a large bin with a replicon but no mobility is flagged", r["status"] == "flag" and mismatch == "large_without_mobility", r)
    r, *_, mismatch = bs.check_mobility([], True, big, False, [], RULES)
    check("a large bin with nothing at all is large_without_machinery", mismatch == "large_without_machinery", mismatch)
    r, *_, mismatch = bs.check_mobility([], True, big, False, ["para"], RULES)
    check("a maintenance gene keeps it at large_without_mobility", mismatch == "large_without_mobility", mismatch)
    r, *_ = bs.check_mobility([], True, small, False, [], RULES)
    check("a small bin is never flagged for lacking mobility genes", r["status"] == "ok", r)
    r, *_ = bs.check_mobility([], False, big, True, [], RULES)
    check("mob_typer not run: not_measured", r["status"] == "not_measured", r)


def maintenance():
    print("maintenance")
    r, found = bs.check_maintenance(None, 80000, RULES)
    check("no annotation: not_measured", r["status"] == "not_measured", r)
    r, found = bs.check_maintenance({"para", "chpa"}, 80000, RULES)
    check("parA is found by exact name", r["status"] == "ok" and found == ["para"], (r, found))
    r, found = bs.check_maintenance({"pare", "parc", "paraquat"}, 80000, RULES)
    check("parE, parC and a product that merely contains 'para' are not maintenance genes; a large bin without any is flagged", r["status"] == "flag" and not found, (r, found))
    r, found = bs.check_maintenance(set(), 10000, RULES)
    check("a small bin without them is ok", r["status"] == "ok", r)
    check("allele numbers are removed from gene symbols", bs.gene_symbol("parA_2") == "para" and bs.gene_symbol("ccdB") == "ccdb")


def contamination():
    print("contamination")
    r, n_r, n_m = bs.check_contamination([], set(), True, True, 90000, RULES)
    check("nothing found with both measured: ok, zero", r["status"] == "ok" and n_r == 0 and n_m == 0, r)
    r, *_ = bs.check_contamination(["16S_rRNA"], set(), True, True, 90000, RULES)
    check("one rRNA gene is a flag", r["status"] == "flag", r)
    r, *_ = bs.check_contamination(["16S_rRNA", "23S_rRNA"], set(), True, True, 90000, RULES)
    check("a 16S and a 23S gene are a fail", r["status"] == "fail", r)
    r, *_ = bs.check_contamination([], {"TIGR00001", "TIGR00002"}, True, True, 90000, RULES)
    check("several universal markers are a fail", r["status"] == "fail", r)
    r, _, n_m = bs.check_contamination([], {"TIGR00001", "TIGR00002"}, True, True, 8000, RULES)
    check("a short bin: the marker check is not measured, never a fail on noise", r["status"] == "not_measured" and n_m == "", r)
    r, *_ = bs.check_contamination([], set(), False, True, 90000, RULES)
    check("markers unavailable and nothing found: not_measured, not ok", r["status"] == "not_measured" and "markers_not_measured" in r["reason"], r)
    r, *_ = bs.check_contamination([], set(), True, False, 90000, RULES)
    check("barrnap unavailable and nothing found: not_measured", r["status"] == "not_measured" and "rrna_not_measured" in r["reason"], r)
    check("5S rRNA and tRNA are not counted", bs.CHROMOSOMAL_RRNA == ("16s", "23s"))


def depth():
    print("depth")
    c = lambda i, l, d, **k: {"id": i, "length": l, "depth": d, **k}
    r, median, mad, masked = bs.check_depth([c("a", 20000, 30.0), c("b", 15000, 31.0), c("d", 9000, 29.0)], 10.0, "reads", RULES)
    check("contigs at 3x with a small spread: ok, median about 3", r["status"] == "ok" and abs(median - 3.0) < 0.2 and mad < 0.2, (r, median, mad))
    r, *_ = bs.check_depth([c("a", 30000, 12.0), c("b", 30000, 85.0)], 10.0, "reads", RULES)
    check("1.2x with 8.5x is bimodal: fail", r["status"] == "fail" and r["reason"] == "bimodal_depth", r)
    r, median, _, masked = bs.check_depth([c("a", 30000, 30.0), c("b", 28000, 30.0), c("is", 1200, 90.0, is_loci=1)], 10.0, "reads", RULES)
    check("a short contig carrying an insertion sequence at 3x the depth is masked and does not fail the bin", r["status"] == "ok" and masked == ["is"], (r, masked))
    r, _, _, masked = bs.check_depth([c("a", 30000, 30.0), c("b", 28000, 30.0), c("rep", 1500, 90.0, low_mapq_share=0.8)], 10.0, "reads", RULES)
    check("a short multi-mapped contig is masked too", r["status"] == "ok" and masked == ["rep"], (r, masked))
    r, *_ = bs.check_depth([c("a", 30000, 30.0), c("long", 25000, 90.0)], 10.0, "reads", RULES)
    check("a LONG contig at 3x the depth is not masked: fail", r["status"] == "fail", r)
    r, *_ = bs.check_depth([c("a", 30000, 30.0), c("tiny", 1500, 95.0)], 10.0, "reads", RULES)
    check("one short contig cannot make the bin bimodal (the group is too small)", r["status"] == "ok", r)
    r, *_ = bs.check_depth([c("a", 30000, 30.0)], 10.0, "reads", RULES)
    check("a single contig: ok and says so", r["status"] == "ok" and r["reason"] == "single_contig", r)
    r, *_ = bs.check_depth([c("a", 30000, 30.0)], None, "reads", RULES)
    check("no chromosome estimate: not_measured", r["status"] == "not_measured" and r["reason"] == "no_chromosome_estimate", r)
    r, *_ = bs.check_depth([], 10.0, "", RULES)
    check("no depth at all: not_measured", r["status"] == "not_measured", r)
    r, *_ = bs.check_depth([{"id": "x", "length": 30000, "depth": None, "low_mapq_share": None, "is_loci": 0}], 10.0, "reads mapped with minimap2", RULES)
    check("reads were mapped but the bin's contigs have no depth: the reason is the cause, not the method", r["status"] == "not_measured" and r["reason"] == "contigs_not_in_mapped_assembly", r)
    r, *_ = bs.check_depth([], 10.0, "", RULES)
    check("no mapping at all: the reason says no depth", r["reason"] == "no_depth", r)
    check("the chromosome estimate ignores binned and short contigs", bs.chromosome_estimate({"chr": 10.0, "p": 40.0, "s": 99.0}, {"chr": 3000000, "p": 50000, "s": 5000}, {"p"}, 10000) == 10.0)


def structure():
    print("structure")
    ok = [depth_info(30.0)]
    r, d, low = bs.check_structure(ok, True, RULES)
    check("concordant pairs and no drops: ok", r["status"] == "ok" and d == 0 and low == 0, r)
    r, d, _ = bs.check_structure([depth_info(30.0, discordant=10)], True, RULES)
    check("10 percent discordant pairs: flag", r["status"] == "flag" and "discordant_pairs" in r["reason"], r)
    r, _, low = bs.check_structure([depth_info(30.0, low_windows=8)], True, RULES)
    check("20 percent low-depth windows: flag", r["status"] == "flag" and "low_depth_windows" in r["reason"], r)
    r, *_ = bs.check_structure([], None, RULES)
    check("no reads and no graph: not_measured", r["status"] == "not_measured", r)
    r, *_ = bs.check_structure([], False, RULES)
    check("a graph that says the ends are open is noted, not a flag", r["status"] == "ok" and r["reason"] == "open_graph_ends", r)


def reads():
    print("read depth")
    lines = ["@SQ\tSN:c1\tLN:2000", "@SQ\tSN:c2\tLN:2000"]
    # c1: pairs mapped proper at MAPQ 60, tiling the whole contig; c2: 20 reads, all MAPQ 0 (a repeat)
    for rep in range(3):
        for i in range(20):
            lines.append(f"r{rep}_{i}a\t99\tc1\t{1 + i * 95}\t60\t100M\t=\t300\t400\tA\tA")
            lines.append(f"r{rep}_{i}b\t147\tc1\t{1 + i * 95}\t60\t100M\t=\t1\t-400\tA\tA")
    for i in range(20):
        lines.append(f"m{i}\t0\tc2\t{1 + i * 50}\t0\t100M\t*\t0\t0\tA\tA")
    lines.append("x\t99\tc1\t1\t60\t100M\t=\t900\t900\tA\tA")           # a discordant mate (no proper-pair flag 2 would be set; flag 99 has it, so use 97)
    lines.append("y\t97\tc1\t1\t60\t100M\t=\t900\t900\tA\tA")
    out = bs.sam_contig_stats(lines, {"c1": 2000, "c2": 2000})
    check("a covered contig has a positive median depth", out["c1"]["depth"] > 0, out)
    check("a contig whose reads are all multi-mapped has no depth and share 1.0", out["c2"]["low_mapq_share"] == 1.0 and out["c2"]["depth"] == 0, out["c2"])
    check("a pair without the proper-pair flag counts as discordant", out["c1"]["discordant"] == 1 and out["c1"]["pairs"] >= 41, out["c1"])
    check("a contig with no reads is absent (not zero depth)", "c3" not in bs.sam_contig_stats(lines, {"c1": 2000, "c3": 500}))


def one_bin():
    print("one bin end to end")
    a, b = seq(40000), seq(30000)
    feats = [feat("a", "replicon", "IncFII"), feat("a", "mob", "MOBF"), feat("a", "mobility", "conjugative"), feat("b", "insertion_sequence", "IS26")]
    ev = evidence({"a": a, "b": b}, feats, core={"a": set(), "b": set()}, proteins={"a": {"parA"}},
                  depth={"a": depth_info(30.0), "b": depth_info(31.0)}, chrom=10.0, source="reads mapped with minimap2")
    wide, longs, contigs = bs.score_bin(unit("a", "b"), ev, RULES, COMPAT)
    check("a healthy bin: no flags, six checks", wide["summary"] == "no_flags" and wide["checks_measured"] == 6 - (wide["structure_status"] == "not_measured"), wide)
    check("columns carry the evidence", wide["rep_names"] == "IncFII" and wide["mobility_class"] == "conjugative" and wide["maintenance_genes"] == "para" and wide["length_bp"] == 70000, wide)
    check("long table: one row per category with the evidence source", {r["category"] for r in longs} == set(bs.CATEGORIES) and all(r["evidence_source"] for r in longs), longs)
    check("per-contig table: one row per contig, copy number written", len(contigs) == 2 and contigs[0]["copy_number"] != "", contigs)
    ev = evidence({"a": a, "b": b}, [feat("a", "replicon", "IncFII"), feat("a", "replicon", "IncFII(Yp)_1", "abricate"), feat("a", "replicon", "IncFII(pCoo)_1", "abricate")],
                  core={"a": {"m1", "m2"}, "b": set()}, depth={"a": depth_info(30.0), "b": depth_info(100.0)}, chrom=10.0)
    wide, *_ = bs.score_bin(unit("a", "b"), ev, RULES, COMPAT)
    check("a bin that is both chimeric and contaminated keeps both flags and is suspect", wide["summary"] == "suspect" and wide["replicon_status"] == "fail" and wide["contamination_status"] == "fail"
          and wide["depth_status"] == "fail", wide)
    ev = evidence({"a": a}, [feat("a", "replicon", "IncFII")], proteins={"zz": {"parA"}})
    wide, *_ = bs.score_bin(unit("a"), ev, RULES, COMPAT)
    check("a bin the protein table never mentions was not annotated: maintenance not_measured, not 'no genes'", wide["maintenance_status"] == "not_measured", wide)
    ev = evidence({"a": a}, [feat("a", "replicon", "IncFII")], proteins={"a": set()})
    wide, *_ = bs.score_bin(unit("a"), ev, RULES, COMPAT)
    check("a bin the table names with no gene symbols was annotated: ok, no genes", wide["maintenance_status"] == "ok" and wide["maintenance_genes"] == "", wide)
    ev = evidence({"a": a}, features=None, callers={}, core=None, depth=None, chrom=None)
    wide, *_ = bs.score_bin(unit("a"), ev, RULES, COMPAT)
    check("nothing measured: not_assessed, never no_flags", wide["summary"] == "not_assessed" and wide["checks_measured"] == 0, wide)
    check("summary words", set(bs.SUMMARY) == {"no_flags", "review", "suspect", "not_assessed"})
    check("tool_uses_evidence is carried per evidence kind", "replicon=" in wide["tool_uses_evidence"] and "depth=" in wide["tool_uses_evidence"], wide["tool_uses_evidence"])


def extended_mob_typer():
    print("extended MOB-typer columns")
    with tempfile.TemporaryDirectory() as tmp:
        ref = Path(tmp) / "x.fasta"
        ref.write_text(">p1\nACGT\n", encoding="utf-8")
        report = ref.with_suffix(".mobtyper.txt")

        def fake_run(command, timeout, cwd=None):
            report.write_text("sample_id\trep_type(s)\trelaxase_type(s)\tmpf_type\torit_type(s)\tpredicted_mobility\np1 desc\tIncFII\tMOBF\tMPF_F\tMOBF\tconjugative\n", encoding="utf-8")
            return "", None
        saved = (ar.shutil.which, ar.run, ar.tool_version)
        ar.shutil.which, ar.run, ar.tool_version = (lambda n: "/x/mob_typer"), fake_run, (lambda e: "t")
        try:
            plain, _ = ar.call_mob_typer(str(ref), 10, {"p1": 4})
            full, record = ar.call_mob_typer(str(ref), 10, {"p1": 4}, extended=True)
        finally:
            ar.shutil.which, ar.run, ar.tool_version = saved
    check("the default keeps only replicon and relaxase (the reference tables do not change)", {f["feature_type"] for f in plain} == {"replicon", "mob"}, plain)
    check("extended adds mpf, orit and mobility", {f["feature_type"] for f in full} == {"replicon", "mob", "mpf", "orit", "mobility"} and record["status"] == "ok", full)
    check("the mobility label is MOB-typer's own call", [f["label"] for f in full if f["feature_type"] == "mobility"] == ["conjugative"], full)


def protein_categories():
    print("protein categories (the maintenance test no longer matches letters inside other words)")
    check("a partition protein is maintenance", ap.category("parA", "plasmid partition protein ParA") == "maintenance")
    check("a toxin-antitoxin gene is maintenance by symbol", ap.category("ccdB", "") == "maintenance" and ap.category("stbD_2", "") == "maintenance")
    check("a product that merely contains 'para' is not (it was before)", ap.category("", "paraquat tolerance protein") != "maintenance")
    check("parE, the topoisomerase IV subunit, is not", ap.category("parE", "DNA topoisomerase IV subunit B") != "maintenance")
    check("the other categories are unchanged", ap.category("", "hypothetical protein") == "hypothetical" and ap.category("repA", "replication initiator") == "replication")


def outputs():
    print("outputs and the standalone command")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "bins").mkdir()
        (tmp / "bins" / "plasmid1.fasta").write_text(f">p1a\n{seq(5000)}\n>p1b\n{seq(4000)}\n", encoding="utf-8")
        (tmp / "bins" / "plasmid2.fasta").write_text(f">p2\n{seq(3000)}\n", encoding="utf-8")
        prefix = tmp / "out" / "mine"
        code = bs.main(["--plasmids", str(tmp / "bins"), "--out-prefix", str(prefix), "--components", "none", "--json-dir", str(tmp / "json")])
        check("runs on a folder of FASTA files with nothing installed", code == 0)
        wide = list(csv.DictReader(open(f"{prefix}.bin_scorecard.tsv", encoding="utf-8"), delimiter="\t"))
        check("one row per file, the two records of the first file in one bin", [(w["bin_id"], w["n_contigs"]) for w in wide] == [("plasmid1", "2"), ("plasmid2", "1")], wide)
        check("with nothing measured every summary is not_assessed", {w["summary"] for w in wide} == {"not_assessed"}, wide)
        longs = list(csv.DictReader(open(f"{prefix}.bin_checks.tsv", encoding="utf-8"), delimiter="\t"))
        check("long table: six checks per bin, all not_measured with a reason", len(longs) == 12 and all(r["status"] == "not_measured" and r["reason"] for r in longs), longs[:2])
        record = json.loads(Path(f"{prefix}.bin_scorecard.provenance.json").read_text(encoding="utf-8"))
        check("provenance names the rules by SHA-256 and says it is not a score", len(record["rules_sha256"]) == 64 and "Not a score" in record["meaning"], record)
        reports = sorted(p.name for p in (tmp / "json").iterdir())
        check("one JSON per bin with its checks", reports == ["plasmid1.json", "plasmid2.json"] and len(json.loads((tmp / "json" / reports[0]).read_text())["checks"]) == 6, reports)
        again = tmp / "out" / "again"
        bs.main(["--plasmids", str(tmp / "bins"), "--out-prefix", str(again), "--components", "none"])
        same = all(Path(f"{prefix}.{n}.tsv").read_text() == Path(f"{again}.{n}.tsv").read_text() for n in ("bin_scorecard", "bin_checks", "bin_scorecard_contigs"))
        check("a rerun is identical", same)
    check("every rule parameter the code uses is in the table", all(k in RULES for k in ("small_bin_bp", "large_bin_bp", "min_marker_bin_bp", "fail_distinct_hits", "short_contig_bp", "repeat_lowmapq_share",
                                                                                         "chromosome_min_bp", "bimodal_ratio", "bimodal_min_group_bp", "discordant_flag", "low_window_flag")))


def the_wall():
    print("the wall: nothing scores, ranks or recommends from these tables")
    forbidden = ("bin_scorecard", "bin_checks", "bin_scorecard_contigs")
    readers = []
    for path in list((ROOT / "python").glob("*.py")) + list((ROOT / "scripts").glob("*.sh")):
        if path.name in ("bin_scorecard.py", "bin_scorecard_validation.py"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if any(word in text for word in forbidden):
            readers.append(path.name)
    allowed = {"06_aggregate.sh", "report_reads_only.py", "report_surfaces.py", "build_html_report.py", "table_contracts.py", "validate_outputs.py", "build_capabilities.py",
               "build_implementation_catalogue.py", "build_reference_docs.py", "build_report_inputs.py", "annotate_reference.py",
               "maintenance_hmm.py", "replicon_cooccurrence.py", "bin_scorecard_calibrate.py",
               "report_atlas.py", "report_fig_consensus_graph.py", "report_bin_charts.py", "report_bins_view.py"}      # report builders: they draw the tables and score nothing      # these only name the script in their docstrings; none reads the tables
    check("only the stage 6 runner and the report/doc builders mention the tables", not (set(readers) - allowed), sorted(set(readers) - allowed))
    for scorer in ("score_plasmids.py", "score_bins.py", "aggregate_scores.py", "recommend.py", "report_recommend_evidence.py"):
        path = ROOT / "python" / scorer
        if path.is_file():
            check(f"{scorer} does not read them", not any(w in path.read_text(encoding="utf-8", errors="replace") for w in forbidden))


for step in (replicon, mobility, maintenance, contamination, depth, structure, reads, one_bin, extended_mob_typer, protein_categories, outputs, the_wall):
    step()

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILED: {FAILURES}")
    sys.exit(1)
print("ALL PASS")
