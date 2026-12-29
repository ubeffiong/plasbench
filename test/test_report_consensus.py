#!/usr/bin/env python3
"""report_consensus.py: the Tool agreement and contig tiers section, from constructed tables. Nothing is scored; the checks are that a count keeps its denominator, a blank is not
zero, hostile text is escaped, the limits are stated, and a run with nothing to draw says so."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import consensus_tiers  # noqa: E402
import report_consensus as rc  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def contig(**kw):
    row = {k: "" for k in consensus_tiers.CONTIG_FIELDS}
    row.update({"sample": "S1", "contig": "NODE_1", "length": "50000", "tier": "1", "rule_id": "R1_agreement", "reason": "2 of 3 independent families call it plasmid",
                "final_assignment": "plasmid", "status": "ok", "truth_label": ""})
    row.update(kw)
    return row


def bins_row(**kw):
    row = {k: "" for k in consensus_tiers.BIN_FIELDS}
    row.update({"sample": "S1", "tool": "mob_recon", "bin": "AA1", "contigs": "2", "bp": "110000", "status": "ok"})
    row.update(kw)
    return row


print("the empty cases")
check("no table and no isolate: no section", rc.section({}, "", {}) == "")
check("a missing section says why and how to get it", "Not run" in rc.missing() and "RUN_CONSENSUS_EVIDENCE" in rc.missing())
page = rc.section({}, "", {"isolates": [{"sample": "S1", "assembly_identity": "identity_ok", "tools_used": ["a"], "families_voting": ["f"], "tier_counts": None}],
                           "isolates_without_tiers": {"S1": "1 independent evidence family could assess it; tiers need two"}})
check("an isolate read but not tiered is listed with the reason, and nothing is drawn as zero tiers", "not tiered" in page and "tiers need two" in page and "No contig was tiered" in page, page[-500:])

print("tiers")
rows = [contig(), contig(contig="NODE_2", tier="2", rule_id="R2_single_family", truth_label="PLASMID"), contig(contig="NODE_3", tier="3", rule_id="R3_likely_chromosomal", truth_label="CHROMOSOME"),
        contig(contig="NODE_4", tier="", rule_id="R0_no_family_majority", truth_label="")]
page = rc.section({"consensus_contigs": rows}, "<a>dl</a>", {"isolates": [{"sample": "S1", "assembly_identity": "identity_ok_by_segments", "tools_used": ["a", "b"], "families_voting": ["x", "y"],
                                                                         "tier_counts": {"1": 1, "2": 1, "3": 1}, "mob_report": False, "chromosome_depth_source": "no_tool_called_plasmid"}]})
check("the section has its id and says it changes no score", "<section id='consensus'>" in page and "changes no score or rank" in page)
check("the overview names each tier with its count and the total", "4 plasmid-called contig(s) in 1 isolate(s)" in page and "Tier 1: independent families agree 1" in page, page[:900])
check("the contig table lists the rule that decided each tier", "R1_agreement" in page and "R3_likely_chromosomal" in page)
check("a contig with no tier is counted but not given a tier row", "R0_no_family_majority" not in page.split("B. Contig by contig")[1].split("Tier against")[0])
check("tier against the reference label is shown with its counts, and says it is not a test", "Tier against the reference label" in page and "not a test" in page)
check("a missing MOB-recon report is stated as not assessed, never absent", "not assessed" in page and "MOB-recon report" in page)
check("the limits are stated: a tier is not a measurement", "not a measurement" in page and "No cohort has yet shown" in page)
check("hostile text is escaped", "<script>" not in rc.section({"consensus_contigs": [contig(contig="<script>x</script>")]}, "", {}) and "&lt;script&gt;" in rc.section({"consensus_contigs": [contig(contig="<script>x</script>")]}, "", {}))
many = [contig(contig=f"NODE_{i}", length=str(1000 + i)) for i in range(rc.MAX_CONTIG_ROWS + 25)]
page = rc.section({"consensus_contigs": many}, "", {})
check("a long table is cut with the full count and a pointer to the download", f"first {rc.MAX_CONTIG_ROWS} of {rc.MAX_CONTIG_ROWS + 25}" in page, page[page.find("B. Contig"):][:400])

print("diversity")
div = [{"tool_a": "mob_recon", "tool_b": "platon", "family_a": "m", "family_b": "d", "same_family": "no", "n_isolates": "8", "n_contigs": "900", "yule_q": "0.12", "yule_q_ci_low": "-0.1",
        "yule_q_ci_high": "0.3", "kappa": "0.1", "share_found_by_only_one": "0.2", "union_recall_bp": "0.9", "intersection_precision_bp": "0.95", "status": "ok"},
       {"tool_a": "plasmidhunter", "tool_b": "rfplasmid", "family_a": "k", "family_b": "k", "same_family": "yes", "n_isolates": "8", "n_contigs": "900", "yule_q": "0.9", "status": "descriptive_few_isolates"}]
page = rc.section({"tool_diversity": div}, "", {})
check("the diversity table is drawn and says the interval needs five isolates", "Yule" in page and "five or more isolates" in page)
check("pairs in one family are listed after the independent pairs", page.index("mob_recon") < page.index("plasmidhunter"))
check("no label, no diversity: it says what is needed", "needs contigs with a truth label" in rc.section({"consensus_bins": [bins_row()]}, "", {}))

print("bins")
flag = bins_row(diagnostic="database_over_merge", diagnostic_with="gplas2_mob:B1;gplas2_mob:B2", size_family="IncF", size_range_bp="45000-200000", size_check="in_range",
                suggested_resolution="split_per_graph_bin")
page = rc.section({"consensus_bins": [flag, bins_row(bin="AA2")]}, "", {})
check("only the flagged bin is listed, with the count read", "2 bin(s) read, 1 flagged" in page and "database_over_merge" in page and "AA2" not in page.split("D. Bins")[1].split("<h3")[0])
check("the size check and the suggestion are shown, and nothing is said to be applied", "in_range" in page and "nothing is split or merged" in page)

print("what was left out")
page = rc.section({"consensus_contigs": [contig()]}, "", {"isolates": [{"sample": "S1", "assembly_identity": "identity_ok", "tools_used": ["a"], "families_voting": ["f"], "mob_report": True,
                                                                        "chromosome_depth_source": "mob_chromosome"}], "tools_left_out": {"S1": {"plsmd": "not_assembly_contigs"}}})
check("a tool left out is listed with its reason", "not_assembly_contigs" in page and "plsmd" in page)
check("the summary reader returns {} for a missing or broken file", rc.read_summary(str(ROOT / "nope.json")) == {})

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    for f in FAILURES:
        print(" -", f)
    sys.exit(1)
print("ALL CONSENSUS REPORT TESTS PASSED")
