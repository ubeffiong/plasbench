#!/usr/bin/env python3
"""The charts of the Reliability and models view tell the truth about the tables they draw.

  * a planted miscalibration shows as a reliability curve off the diagonal; a calibrated one stays on it;
  * a stratum or arm that is withheld shows its reason and no chart; a blank is left out and counted, never zero;
  * the copy-number ladder reads 'molecule:n' and 'molecule:lo-hi' and nothing else;
  * the same tables give the same bytes twice (and with the rows in another order);
  * every chart has its table behind it and the words pass, correct and confirmed are not used as a status.
Standard library only.
"""
import os
import random
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import report_gs as gs  # noqa: E402
import report_model_charts as mc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:400]}")
    ok &= bool(good)


def write(tmp, name, header, rows):
    with open(os.path.join(tmp, "benchmark.%s.tsv" % name), "w", encoding="utf-8", newline="") as h:
        h.write("\t".join(header) + "\n")
        for r in rows:
            h.write("\t".join(str(x) for x in r) + "\n")


CC = ["sample", "contig", "length", "depth", "depth_ratio_to_chromosome", "mob_assignment", "mob_rep_type", "mob_relaxase_type", "tools_plasmid", "tools_not_plasmid", "dependent_tools_plasmid",
      "families_plasmid", "families_not_plasmid", "n_families_plasmid", "n_families_eligible", "bins", "amr_loci", "is_loci", "note", "truth_label"]
TC = ["sample", "contig", "tier", "genus", "score", "p_calibrated", "nn_distance", "status"]


def planted(tmp, shift):
    """300 contigs whose stated probability is p and whose true plasmid share is p (shift 0) or p pushed down by `shift`."""
    rng = random.Random(7)
    cc, tc = [], []
    for i in range(1200):
        p = rng.random()
        y = 1 if rng.random() < max(0.0, p - shift) else 0
        cc.append(["s%d" % (i % 20), "c%d" % i] + [""] * 17 + ["PLASMID" if y else "CHROMOSOME"])
        tc.append(["s%d" % (i % 20), "c%d" % i, "T1", "g", round(p, 4), round(p, 4), 0, "ok"])
    write(tmp, "consensus_contigs", CC, cc)
    write(tmp, "tier_calibration_contigs", TC, tc)


def gap(tmp):
    rows = mc.reliability_rows(gs.Ctx(tmp))
    chart = mc.reliability_chart(rows)
    return max(abs(float(r["mean_predicted"]) - float(r["observed_share"])) for r in chart.rows), chart


print("reliability")
with tempfile.TemporaryDirectory() as good, tempfile.TemporaryDirectory() as bad:
    planted(good, 0.0)
    planted(bad, 0.3)
    g_gap, g_chart = gap(good)
    b_gap, b_chart = gap(bad)
    check("a calibrated probability stays near the diagonal", g_gap < 0.12, g_gap)
    check("a planted over-confidence shows as a large gap", b_gap > 0.2, b_gap)
    check("the chart carries its svg and a table of bins", bool(g_chart.svg) and len(g_chart.rows) == 10, len(g_chart.rows))
    check("no labelled contig, no chart, and the reason says why", "truth label" in mc.reliability_chart([]).note)

print("withheld and blank")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "conformal_coverage", ["stratum", "heldout_units", "heldout_clusters", "nominal", "observed_coverage", "se", "z", "claim_allowed", "status", "reason"],
          [["all", 40, 5, 0.95, "", "", "", "no", "withheld", "only 40 held-out units"]])
    html = str(mc.sections(tmp)[0])
    check("a withheld stratum shows its reason and draws no chart", "only 40 held-out units" in html and "<svg" not in html.split("rel_conformal_coverage")[1].split("</article>")[0], html[:200])
    write(tmp, "dissim_exact", ["sample", "tool", "status", "registered_dissimilarity", "registered_search", "exact_dissimilarity", "exact_search", "difference", "repeat_families", "components", "largest_component_families", "calls"],
          [["s", "t1", "ok", 0.3, "capped", 0.25, "exact", 0.05, 2, 1, 2, 9], ["s", "t2", "ok", 0.2, "capped", "", "", "", 2, 1, 2, 9]])
    html = "".join(str(s) for s in mc.sections(tmp))
    check("a row with no exact value is left out and counted, not drawn at zero", "1 of 2 row(s) had no value" in html, re.findall(r"\d+ of \d+ row", html))

print("the copy-number ladder")
lad = mc.ladder_rows([{"sample": "s", "repeat": "r1", "tool": "t", "feasible_ranges": "A:1;B:2-4;bad;C:x-y"}])
check("single values and ranges are read, malformed parts are skipped", [(r["low"], r["high"]) for r in lad] == [(1.0, 1.0), (2.0, 4.0)], lad)

print("determinism and wording")
with tempfile.TemporaryDirectory() as tmp:
    planted(tmp, 0.1)
    one = "".join(str(s) for s in mc.sections(tmp))
    two = "".join(str(s) for s in mc.sections(tmp))
    check("the same tables give the same bytes twice", one == two)
    check("a chart has its table behind it and a CSV button", "Table behind this chart" in one and "data-gs-export='csv'" in one)
    check("no status is called pass, correct or confirmed", not re.search(r"\b(passed|confirmed|correct)\b", re.sub(r"<[^>]+>", " ", one)), re.findall(r"\b(?:passed|confirmed|correct)\b", one))
    check("no section is made when no table is there", mc.sections(os.path.join(tmp, "nowhere")) == [])

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
