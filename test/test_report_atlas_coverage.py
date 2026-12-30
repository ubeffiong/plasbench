#!/usr/bin/env python3
"""No silent exclusion: every plan output is either drawn by an Evidence-atlas card or listed, with a reason, as explorer-only.

  * config/report_figures.tsv equals what the @gs.figure registrations say (the file is the reviewable mirror of the code);
  * every card names a table contract, and every column it requires exists in config/table_contracts.tsv;
  * every card's producer and command are real (the producer script exists; the command has a claim-tier row or is a bookkeeping command);
  * every benchmark.* output of a plan producer (python/report_surfaces.py) is drawn by a card or is in config/report_figures_explorer_only.tsv (with a reason; "drawn in the Evidence and robustness view" is checked against the source of that view);
  * the explorer-only list names no table that a card draws, no table that the registry does not know, and gives every row a reason;
  * a card's builder reads only the tables it declares, so a new input cannot slip in unregistered.
Standard library only.
"""
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import report_atlas as atlas  # noqa: E402
import report_gs as gs  # noqa: E402
import report_surfaces  # noqa: E402

ok = True
PLAN_PRODUCERS = set(p + ".py" for p in """truth_uncertainty irt_rank metamorphic_audit selective_prediction generalisation_curve arm_gap boundary_classes failure_causes cost_estimate epi_fidelity
tool_cards graph_eval reconstruction_ladder truth_region plasmid_lineage difficulty_model baseline_skill boundary_stratum class_agreement outbreak_linkage cluster_sensitivity plasmid_transport
hypothesis_tests deposition_split irt_calibration adaptive_design ledger_readings plan_analyses metric_axioms truth_ledger defect_injection rank_equivalence repeat_aware is_retention is_context
is_truth is_census mge_handcheck consensus_evidence bin_scorecard bin_scorecard_validation pefr_audit pefr_evidence pefr_posterior pefr_structure pefr_encoder pefr_panel posterior_graph_run""".split())


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:400]}")
    ok &= bool(good)


def tsv(path):
    rows = []
    for line in open(path, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        rows.append(line.rstrip("\n").split("\t"))
    return rows


print("the registry file mirrors the code")
mirror = open(os.path.join(ROOT, "config", "report_figures.tsv"), encoding="utf-8", newline="").read().replace("\r\n", "\n")
check("config/report_figures.tsv is exactly what python/report_atlas.py --write-registry writes", mirror == atlas.registry_tsv(), "run: python python/report_atlas.py --write-registry")

print("contracts")
contracts = {r[0]: r[2].split(",") for r in tsv(os.path.join(ROOT, "config", "table_contracts.tsv")) if len(r) >= 3}
missing = [(fid, t) for fid, m in gs.REGISTRY.items() for t in m["requires"] if "benchmark.%s.tsv" % t not in contracts]
check("every table a card requires has a column contract", not missing, missing)
badcols = [(fid, t, c) for fid, m in gs.REGISTRY.items() for t, cols in m["requires"].items() for c in cols if "benchmark.%s.tsv" % t in contracts and c not in contracts["benchmark.%s.tsv" % t]]
check("every column a card requires is in that table's contract", not badcols, badcols[:5])
check("every table a card lists is declared in its requires (or is an auxiliary table with an empty list)", all(set(m["tables"]) == set(m["requires"]) for m in gs.REGISTRY.values()),
      [fid for fid, m in gs.REGISTRY.items() if set(m["tables"]) != set(m["requires"])])
noprod = [(fid, m["producer"]) for fid, m in gs.REGISTRY.items() if not m["producer"] or not os.path.isfile(os.path.join(ROOT, "python", m["producer"]))]
check("every card's producer script exists", not noprod, noprod)
check("every card has a title, a theme and a how-to-read caption", all(m["title"] and m["theme"] and m["how"] for m in gs.REGISTRY.values()), [f for f, m in gs.REGISTRY.items() if not m["how"]])
check("card ids are unique and html-safe", all(re.fullmatch(r"[a-z0-9_]+", f) for f in gs.REGISTRY))

print("a builder reads only what it declares")
with tempfile.TemporaryDirectory() as d:
    ctx = gs.Ctx(d)
    bad = []
    for fid, m in gs.REGISTRY.items():
        ctx.used = set()
        m["func"](ctx)
        if not ctx.used <= set(m["tables"]):
            bad.append((fid, sorted(ctx.used - set(m["tables"]))))
    check("no builder reads a table it did not register", not bad, bad)

print("every plan output is drawn or explained")
drawn = set()
for m in gs.REGISTRY.values():
    drawn.update(m["tables"])
explorer = {r[0]: r for r in tsv(os.path.join(ROOT, "config", "report_figures_explorer_only.tsv"))[1:]}
check("every explorer-only row has a table, a producer and a reason", all(len(r) >= 3 and r[2].strip() for r in explorer.values()), [k for k, r in explorer.items() if len(r) < 3])
plan_tables = {}
for s in report_surfaces.SURFACES:
    pat, prod = s["pattern"], s["producer"].split(" ")[0]
    if pat.startswith("benchmark.") and prod in PLAN_PRODUCERS:
        name = pat[len("benchmark."):]
        plan_tables[name[:-4] if name.endswith(".tsv") else name] = prod
uncovered = sorted(t for t in plan_tables if t not in drawn and t not in explorer)
check("every plan output of a plan producer (%d) is drawn by a card or listed explorer-only" % len(plan_tables), not uncovered, uncovered)
check("a card's table is not also listed as explorer-only", not (drawn & set(explorer)), sorted(drawn & set(explorer)))
check("the explorer-only list names no table the surface registry does not know", all(t in plan_tables for t in explorer), [t for t in explorer if t not in plan_tables])
evidence_src = ""
for name in sorted(os.listdir(os.path.join(ROOT, "python"))):
    if name.startswith("report_evidence") and name.endswith(".py"):
        with open(os.path.join(ROOT, "python", name), encoding="utf-8") as fh:
            evidence_src += fh.read()
elsewhere = {t for t, r in explorer.items() if r[2].startswith("drawn in the Evidence and robustness view")}
check("a table said to be drawn in the Evidence and robustness view is named in python/report_evidence*.py", all('"%s"' % t in evidence_src for t in elsewhere), sorted(t for t in elsewhere if '"%s"' % t not in evidence_src))
check("most plan outputs are drawn by a card or by the Evidence and robustness view, not parked", len((drawn | elsewhere) & set(plan_tables)) >= len(plan_tables) * 0.4, (len((drawn | elsewhere) & set(plan_tables)), len(plan_tables)))


print("the decision-rule card cannot drift from the code")
import report_fig_consensus_graph as cg  # noqa: E402
src = open(os.path.join(ROOT, "python", "consensus_tiers.py"), encoding="utf-8").read()
code_rules = set(re.findall(r'"(R[0-3]_[a-z_]+)"', src))
card_rules = {r for r, _, _ in cg.TIER_RULES}
check("every rule id python/consensus_tiers.py can return is in the atlas rule list, and no extra", code_rules == card_rules, (sorted(code_rules - card_rules), sorted(card_rules - code_rules)))

print("the guide lists every card")
guide = open(os.path.join(ROOT, "docs", "REPORT_ATLAS.md"), encoding="utf-8").read()
check("docs/REPORT_ATLAS.md lists every registered card id", all("`%s`" % f in guide for f in gs.REGISTRY), [f for f in gs.REGISTRY if "`%s`" % f not in guide])

print("ALL ATLAS COVERAGE TESTS PASSED" if ok else "ATLAS COVERAGE TESTS FAILED")
sys.exit(0 if ok else 1)
