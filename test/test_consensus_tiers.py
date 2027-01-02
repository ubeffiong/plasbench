#!/usr/bin/env python3
"""consensus_tiers.py: per-contig tiers and the bin diagnostics, on constructed tables with known answers (no tool is run).

The four-row example of the workflow this implements: contigs 4 and 9 are called by two independent families and share a MOB-recon replicon (tier 1); contig 15 is a short
repeat-like contig one family called (tier 2); contig 22 is called plasmid by one family and chromosome by another at chromosomal depth (tier 3).
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import consensus_evidence as ce  # noqa: E402
import consensus_tiers as ct  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


RULES = ce.read_rules(ROOT / "config" / "consensus_rules.tsv")
FAMILIES = ce.read_families(ROOT / "config" / "tool_families.tsv")


def facts(**kw):
    base = {"fams_plasmid": set(), "fams_eligible": {"a", "b", "c"}, "length": 50000, "depth_ratio": 1.0, "rep_state": "absent", "cargo": 0, "incompatible_bins": False}
    base.update(kw)
    return base


def tier_of(**kw):
    return ct.assign_tier(facts(**kw), RULES)


def rule_tests():
    print("the rules, one at a time")
    t = tier_of()
    check("no family's majority called it plasmid: no tier, and the rule says why", t[0] == "" and t[1] == "R0_no_family_majority", t)
    t = tier_of(fams_plasmid={"a", "b"})
    check("two of three independent families agree: tier 1 by agreement", t[:2] == ("1", "R1_agreement"), t)
    t = tier_of(fams_plasmid={"a", "b"}, incompatible_bins=True)
    check("two families agree but their bins barely overlap: tier 2", t[:2] == ("2", "R1_incompatible_bins"), t)
    t = tier_of(fams_plasmid={"a", "b"}, fams_eligible={"a", "b", "c", "d"})
    check("two plasmid, two not: a conflict, tier 3", t[:2] == ("3", "R3_conflict"), t)
    t = tier_of(fams_plasmid={"a"}, cargo=2)
    check("one family, carries an AMR or IS locus: tier 2", t[:2] == ("2", "R2_single_family_cargo"), t)
    t = tier_of(fams_plasmid={"a"}, length=2000, depth_ratio=4.0)
    check("one family, short and deeper than the chromosome: tier 2 repeat-like", t[:2] == ("2", "R2_short_repeat_like"), t)
    t = tier_of(fams_plasmid={"a"}, depth_ratio=1.0, rep_state="absent")
    check("one family, chromosomal depth, no replicon: tier 3 likely chromosomal", t[:2] == ("3", "R3_likely_chromosomal"), t)
    t = tier_of(fams_plasmid={"a"}, depth_ratio=1.0, rep_state="present")
    check("one family, chromosomal depth, but a replicon is there: tier 2", t[:2] == ("2", "R2_single_family") and "replicon" in t[2], t)
    t = tier_of(fams_plasmid={"a"}, depth_ratio=3.0, rep_state="absent")
    check("one family, depth above the chromosome: tier 2, not discarded", t[0] == "2", t)
    t = tier_of(fams_plasmid={"a"}, depth_ratio=None, rep_state="absent")
    check("depth not assessed: tier 2 and the reason says so, never discarded on a guess", t[:2] == ("2", "R2_single_family") and "depth not assessed" in t[2], t)
    t = tier_of(fams_plasmid={"a"}, depth_ratio=1.0, rep_state="not_assessed")
    check("no MOB-recon report: a chromosomal-depth singleton is not discarded", t[0] == "2" and "not assessed" in t[2], t)
    check("a pure function: the same facts give the same answer", tier_of(fams_plasmid={"a"}, cargo=1) == tier_of(fams_plasmid={"a"}, cargo=1))


def family_tests():
    print("families, not tools, are counted")
    plasmid = {"mob_recon": {"c1": "plasmid"}, "gplas2_mob": {"c1": "plasmid"}, "platon": {"c1": "plasmid"}}
    by_family, dependent = ct.family_calls("c1", plasmid, FAMILIES)
    check("gplas2_mob repeats MOB-recon: it adds no family", set(by_family) == {FAMILIES["mob_recon"]["family"], FAMILIES["platon"]["family"]} and dependent == {"gplas2_mob"}, (by_family, dependent))
    both = {"platon": {"c1": "plasmid"}, "plascope": {"c1": "plasmid"}}
    by_family, _ = ct.family_calls("c1", both, FAMILIES)
    check("Platon and PlaScope are one family: one vote", len(by_family) == 1, by_family)
    split = {"platon": {"c1": "plasmid"}, "plascope": {"c1": "not_plasmid"}, "mob_recon": {"c1": "not_plasmid"}}
    by_family, _ = ct.family_calls("c1", split, FAMILIES)
    check("a tie inside a family is read as not plasmid", by_family[FAMILIES["platon"]["family"]] == "not_plasmid", by_family)
    ec = {"plasmidec": {"c1": "plasmid"}, "platon": {"c1": "plasmid"}}
    by_family, dependent = ct.family_calls("c1", ec, FAMILIES)
    check("PlasmidEC is a vote of three tools: with one of them present it adds no family", "plasmidec" in dependent and len(by_family) == 1, (by_family, dependent))
    alone = {"plasmidec": {"c1": "plasmid"}, "mob_recon": {"c1": "plasmid"}}
    by_family, dependent = ct.family_calls("c1", alone, FAMILIES)
    check("PlasmidEC with none of its parents run counts as a family of its own", "plasmidec" not in dependent and len(by_family) == 2, (by_family, dependent))
    ext = {"gplas2_external": {"c1": "plasmid"}, "mob_recon": {"c1": "plasmid"}}
    by_family, dependent = ct.family_calls("c1", ext, FAMILIES)
    check("gplas2_external, seed not recorded, never counts as a vote", "gplas2_external" not in by_family and len(by_family) == 1, (by_family, dependent))
    skipped = {"mob_recon": {"c1": "filtered_out"}, "platon": {"c1": "plasmid"}}
    by_family, _ = ct.family_calls("c1", skipped, FAMILIES)
    check("a tool that filtered the contig out is not a vote either way", len(by_family) == 1, by_family)
    base = {"baseline_coverage": {"c1": "plasmid"}, "platon": {"c1": "not_plasmid"}}
    by_family, _ = ct.family_calls("c1", base, FAMILIES)
    check("a baseline (reference arm) is not a vote", len(by_family) == 1, by_family)


def example():
    print("the four-row example")
    contigs = {"contig_4": {"length": 40000, "depth": 21.0}, "contig_9": {"length": 30000, "depth": 20.0}, "contig_15": {"length": 1500, "depth": 90.0},
               "contig_22": {"length": 60000, "depth": 10.0}, "contig_1": {"length": 4000000, "depth": 10.0}}
    calls = {"mob_recon": {"contig_4": "plasmid", "contig_9": "plasmid", "contig_15": "not_plasmid", "contig_22": "not_plasmid", "contig_1": "not_plasmid"},
             "platon": {"contig_4": "plasmid", "contig_9": "plasmid", "contig_15": "plasmid", "contig_22": "plasmid", "contig_1": "not_plasmid"},
             "rfplasmid": {"contig_4": "plasmid", "contig_9": "plasmid", "contig_15": "not_plasmid", "contig_22": "not_plasmid", "contig_1": "not_plasmid"}}
    bins = {"mob_recon": {"AA474": ["contig_4", "contig_9"]}, "gplas2_mob": {"Bin_1": ["contig_4", "contig_9"]}}
    mob = {"contig_4": {"molecule": "plasmid", "cluster": "AA474", "rep": "IncFII", "relaxase": ""}, "contig_9": {"molecule": "plasmid", "cluster": "AA474", "rep": "", "relaxase": "MOBF"},
           "contig_15": {"molecule": "chromosome", "cluster": "", "rep": "", "relaxase": ""}, "contig_22": {"molecule": "chromosome", "cluster": "", "rep": "", "relaxase": ""},
           "contig_1": {"molecule": "chromosome", "cluster": "", "rep": "", "relaxase": ""}}
    loci = {"contig_15": (0, 1)}
    rows, tiers, info = ct.contig_rows("S1", contigs, calls, bins, FAMILIES, RULES, mob, loci, {}, [])
    by = {r["contig"]: r for r in rows}
    check("contigs 4 and 9: two families agree and the core holds a replicon: tier 1", by["contig_4"]["tier"] == "1" and by["contig_9"]["tier"] == "1", (by["contig_4"], by["contig_9"]))
    check("contig 15: short, repeat-like and an IS on it, one family: tier 2", by["contig_15"]["tier"] == "2", by["contig_15"])
    check("contig 22: one family, chromosomal depth, MOB-recon calls it chromosome and no replicon: tier 3", by["contig_22"]["tier"] == "3" and by["contig_22"]["final_assignment"] == "chromosome_likely", by["contig_22"])
    check("a contig nobody called plasmid has no row", "contig_1" not in by)
    check("the chromosome depth was read from MOB-recon's chromosome contigs", info["chromosome_depth_source"] == "mob_chromosome" and abs(info["chromosome_depth"] - 10.0) < 1e-6, info)
    check("the row names the rule and the reason", by["contig_22"]["rule_id"] == "R3_likely_chromosomal" and by["contig_22"]["reason"], by["contig_22"])
    # the same core without a replicon drops to tier 2
    bare = {k: dict(v) for k, v in mob.items()}
    bare["contig_9"]["relaxase"] = ""
    bare["contig_4"]["rep"] = ""
    rows, _, _ = ct.contig_rows("S1", contigs, calls, bins, FAMILIES, RULES, bare, loci, {}, [])
    by = {r["contig"]: r for r in rows}
    check("an agreed core with no replicon or relaxase hit drops to tier 2", by["contig_4"]["rule_id"] == "R1_no_rep_in_core" and by["contig_9"]["tier"] == "2", by["contig_4"])
    rows, _, _ = ct.contig_rows("S1", contigs, calls, bins, FAMILIES, RULES, None, loci, {}, [])
    by = {r["contig"]: r for r in rows}
    check("no MOB-recon report: tier 1 stays, and the reason says replicon evidence was not assessed", by["contig_4"]["tier"] == "1" and "not assessed" in by["contig_4"]["reason"], by["contig_4"])
    check("no MOB-recon report: the chromosome depth falls back to the contigs nobody called plasmid", ct.chromosome_depth(contigs, None, calls, FAMILIES)[1] in ("no_tool_called_plasmid", "not_assessed"))
    again, _, _ = ct.contig_rows("S1", contigs, calls, bins, FAMILIES, RULES, None, loci, {}, [])
    check("the rows are the same on a second run", again == rows)


def overlap_row(a, ba, b, bb, shared, jaccard):
    return {"tool_a": a, "bin_a": ba, "tool_b": b, "bin_b": bb, "shared_bp": str(shared), "jaccard_bp": str(jaccard)}


def bin_tests():
    print("bins: over-merge and fragmentation are diagnosed, never applied")
    contigs = {"c1": {"length": 50000, "depth": 40.0}, "c2": {"length": 50000, "depth": 10.0}, "c3": {"length": 30000, "depth": 30.0}, "c4": {"length": 30000, "depth": 31.0}}
    bins = {"mob_recon": {"M1": ["c1", "c2"]}, "gplas2_mob": {"B1": ["c1"], "B2": ["c2"]}}
    overlap = [overlap_row("mob_recon", "M1", "gplas2_mob", "B1", 50000, 0.5), overlap_row("mob_recon", "M1", "gplas2_mob", "B2", 50000, 0.5)]
    rows = {(r["tool"], r["bin"]): r for r in ct.bin_rows("S", contigs, bins, FAMILIES, RULES, {}, {}, overlap)}
    row = rows[("mob_recon", "M1")]
    check("one database bin over two graph bins of 4x different depth: database_over_merge", row["diagnostic"] == "database_over_merge" and row["suggested_resolution"] == "split_per_graph_bin", row)
    check("the diagnostic names the graph bins", row["diagnostic_with"] == "gplas2_mob:B1;gplas2_mob:B2", row)
    check("a graph bin that is not a database bin gets no diagnostic", rows[("gplas2_mob", "B1")]["diagnostic"] == "")
    check("every bin names its best partner", rows[("gplas2_mob", "B1")]["best_partner"] == "mob_recon:M1", rows[("gplas2_mob", "B1")])
    bins = {"mob_recon": {"M1": ["c3", "c4"]}, "gplas2_mob": {"B1": ["c3"], "B2": ["c4"]}}
    overlap = [overlap_row("mob_recon", "M1", "gplas2_mob", "B1", 30000, 0.5), overlap_row("mob_recon", "M1", "gplas2_mob", "B2", 30000, 0.5)]
    mob = {"c3": {"molecule": "plasmid", "cluster": "AA1", "rep": "IncFII", "relaxase": ""}, "c4": {"molecule": "plasmid", "cluster": "AA1", "rep": "IncFII", "relaxase": ""}}
    rows = {(r["tool"], r["bin"]): r for r in ct.bin_rows("S", contigs, bins, FAMILIES, RULES, mob, {}, overlap)}
    row = rows[("mob_recon", "M1")]
    check("one database bin over two graph bins of the same depth and one replicon: graph_fragmentation", row["diagnostic"] == "graph_fragmentation" and row["suggested_resolution"] == "merge_graph_bins", row)
    check("the replicon types are listed", row["mob_rep_types"] == "IncFII", row)
    mob["c4"]["rep"] = "IncX1"
    row = {(r["tool"], r["bin"]): r for r in ct.bin_rows("S", contigs, bins, FAMILIES, RULES, mob, {}, overlap)}[("mob_recon", "M1")]
    check("two replicon types: no merge is suggested", row["diagnostic"] == "spans_several_graph_bins" and row["suggested_resolution"].startswith("none"), row)
    tiny = [overlap_row("mob_recon", "M1", "gplas2_mob", "B1", 30000, 0.5), overlap_row("mob_recon", "M1", "gplas2_mob", "B2", 100, 0.001)]
    row = {(r["tool"], r["bin"]): r for r in ct.bin_rows("S", contigs, bins, FAMILIES, RULES, mob, {}, tiny)}[("mob_recon", "M1")]
    check("a partner that shares almost nothing is not counted as spanned", row["diagnostic"] == "", row)


def size_tests():
    print("typical plasmid size per replicon")
    sizes = ct.read_sizes()
    check("the table has a range and a source for every family", len(sizes) >= 10 and all(low < high and src for _, _, low, high, src in sizes))
    hit, _ = ct.size_family(["IncFIB(AP001918)", "IncFII"], sizes)
    check("IncFIB(AP001918) and IncFII are one family, IncF", hit is not None and hit[0] == "IncF" and hit[1] == 45000, hit)
    hit, _ = ct.size_family(["IncHI1A"], sizes)
    check("the longest prefix wins: IncHI1A is IncHI, not a shorter match", hit is not None and hit[0] == "IncHI" and hit[1] == 150000, hit)
    check("two families are not checked", ct.size_family(["IncFII", "IncN"], sizes) == (None, "several_replicon_families"))
    check("an unknown replicon is not checked", ct.size_family(["rep_cluster_1234"], sizes) == (None, "replicon_not_in_table"))
    check("no replicon is not checked", ct.size_family([], sizes) == (None, "no_replicon"))
    check("no table is not checked", ct.size_family(["IncFII"], None) == (None, "no_size_table"))
    check("inside the range", ct.size_check(100000, ["IncFII"], sizes)[2] == "in_range")
    check("below the range", ct.size_check(5000, ["IncFII"], sizes)[2] == "below_range")
    check("above the range", ct.size_check(900000, ["IncFII"], sizes)[2] == "above_range")
    check("the edges are inside", ct.size_check(45000, ["IncFII"], sizes)[2] == "in_range" and ct.size_check(200000, ["IncFII"], sizes)[2] == "in_range")
    contigs = {"c1": {"length": 60000, "depth": 30.0}, "c2": {"length": 50000, "depth": 31.0}}
    bins = {"mob_recon": {"M1": ["c1", "c2"]}, "gplas2_mob": {"B1": ["c1"], "B2": ["c2"]}}
    overlap = [overlap_row("mob_recon", "M1", "gplas2_mob", "B1", 60000, 0.55), overlap_row("mob_recon", "M1", "gplas2_mob", "B2", 50000, 0.45)]
    mob = {"c1": {"molecule": "plasmid", "cluster": "AA1", "rep": "IncFII", "relaxase": ""}, "c2": {"molecule": "plasmid", "cluster": "AA1", "rep": "IncFII", "relaxase": ""}}
    row = {(r["tool"], r["bin"]): r for r in ct.bin_rows("S", contigs, bins, FAMILIES, RULES, mob, {}, overlap, sizes)}[("mob_recon", "M1")]
    check("a fragmented bin whose merged size fits the replicon: the merge is suggested and says why", row["diagnostic"] == "graph_fragmentation" and row["size_check"] == "in_range" and "inside" in row["suggested_resolution"], row)
    small = {"c1": {"length": 6000, "depth": 30.0}, "c2": {"length": 5000, "depth": 31.0}}
    overlap2 = [overlap_row("mob_recon", "M1", "gplas2_mob", "B1", 6000, 0.55), overlap_row("mob_recon", "M1", "gplas2_mob", "B2", 5000, 0.45)]
    row = {(r["tool"], r["bin"]): r for r in ct.bin_rows("S", small, bins, FAMILIES, RULES, mob, {}, overlap2, sizes)}[("mob_recon", "M1")]
    check("a merged size far below the replicon's range withholds the merge", row["size_check"] == "below_range" and row["suggested_resolution"].startswith("none"), row)
    row = {(r["tool"], r["bin"]): r for r in ct.bin_rows("S", contigs, bins, FAMILIES, RULES, mob, {}, overlap)}[("mob_recon", "M1")]
    check("without the table the check says not assessed and the diagnostic stands", row["size_check"] == "not_assessed:no_size_table" and row["diagnostic"] == "graph_fragmentation", row)
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "sizes.tsv"
        bad.write_text("replicon_family\tprefixes\tmin_bp\tmax_bp\tsource\tnote\nIncZ\tIncZ\t900\t100\tx\t\n", encoding="utf-8")
        try:
            ct.read_sizes(bad)
            refused = False
        except ValueError:
            refused = True
        check("an empty range is an error", refused)
        bad.write_text("replicon_family\tprefixes\tmin_bp\tmax_bp\tsource\tnote\nIncZ\tIncZ\t100\t900\t\t\n", encoding="utf-8")
        try:
            ct.read_sizes(bad)
            refused = False
        except ValueError:
            refused = True
        check("a range with no source is an error", refused)


def mob_report_tests():
    print("MOB-recon's own report")
    header = "sample_id\tmolecule_type\tprimary_cluster_id\tsecondary_cluster_id\tcontig_id\tsize\tgc\tmd5\tcircularity_status\trep_type(s)\trep_type_accession(s)\trelaxase_type(s)\n"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "contig_report.txt"
        body = (header + "S\tplasmid\tAA474\t-\tNODE_46_length_7231_cov_41.66\t7231\t0.5\tx\tcircular\tIncFII\tA\t-\n" + "S\tchromosome\t-\t-\tNODE_1_length_4000000_cov_10.0\t4000000\t0.5\tx\tincomplete\t-\t-\t-\n"
                        + "S\tplasmid\tAA1\t-\tNOT_A_CONTIG\t100\t0.5\tx\t-\t-\t-\t-\n")
        with open(path, "w", encoding="utf-8", newline="\n") as _fh:
            _fh.write(body)
        contigs = {"NODE_46_length_7231_cov_41.66": {"length": 7231, "depth": 41.66}, "NODE_1_length_4000000_cov_10.0": {"length": 4000000, "depth": 10.0}}
        mob = ct.read_mob_report(str(path), contigs, ce.copy_number.build_lookup_index(contigs))
        check("the report is read: cluster, replicon, relaxase, with '-' as none", mob is not None and mob["NODE_46_length_7231_cov_41.66"] == {"molecule": "plasmid", "cluster": "AA474", "rep": "IncFII", "relaxase": ""}, mob)
        check("a chromosome row has no cluster", mob["NODE_1_length_4000000_cov_10.0"]["cluster"] == "" and mob["NODE_1_length_4000000_cov_10.0"]["molecule"] == "chromosome")
        check("a contig the assembly does not have is skipped", len(mob) == 2)
        check("no report: None, not an empty table", ct.read_mob_report(str(Path(tmp) / "absent.txt"), contigs, None) is None)


def main():
    rule_tests()
    family_tests()
    example()
    bin_tests()
    size_tests()
    mob_report_tests()
    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED")
        for failure in FAILURES:
            print(" -", failure)
        sys.exit(1)
    print("ALL CONSENSUS TIER TESTS PASSED")


if __name__ == "__main__":
    main()
