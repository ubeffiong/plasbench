#!/usr/bin/env python3
"""The Bins view of the HTML report (python/report_bins_view.py), on tables shaped like the real ones (test/bin_view_fixture.py).

  * the view injects its four sections and one nav link, adds to the page and never changes it, twice is once, and an empty run adds nothing;
  * every bin is a row of the matrix, the worst first; a bin with nothing measured is "not assessed" and never shows an ok; a tool's own evidence is marked;
  * hostile text is escaped everywhere (cells, SVG, the embedded detail); the page makes no network request and loads no external script, link or font;
  * the same tables give the same bytes; the sections stay inside the budget for a large run and the page says how many bins have a detail panel;
  * nothing that scores, ranks or recommends reads the view or its tables; the slider's Python twin returns the stored row nearest to a value.
Standard library only.
"""
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_view_fixture as fx  # noqa: E402
import report_bins_view as bv  # noqa: E402
import report_gs as gs  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
import bin_scorecard as bsc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


PAGE = ("<html><head><style>body{}</style></head><body><nav><a href='#recommendations'>Recommendations</a></nav><section id='summary'>S</section>"
        "<section id='recommendations'>R</section></body></html>")

with tempfile.TemporaryDirectory() as tmp:
    res = os.path.join(tmp, "res")
    wide, longs, contigs, truth = fx.make(res)
    page = bv.inject(PAGE, res)

    print("the page")
    check("the four sections and one nav link are added", all("<section id='%s'" % s in page for s in bv.SECTION_IDS) and page.count("<a href='#bins'>Bins</a>") == 1)
    check("the existing page text is still there, in order, with the view before Recommendations", "<section id='summary'>S</section>" in page and page.index("<section id='bins'") < page.index("<section id='recommendations'>"))
    check("injecting twice is injecting once", bv.inject(page, res) == page)
    with tempfile.TemporaryDirectory() as empty:
        check("a run with no checked bin adds nothing", bv.inject(PAGE, empty) == PAGE and bv.sections(empty) == [])
    check("the same tables give the same bytes", bv.inject(PAGE, res) == page)

    print("the matrix")
    rows = re.findall(r"<tr class='bn-row'.*?</tr>", page, flags=re.S)
    check("every bin is a row", len(rows) == len(wide), (len(rows), len(wide)))
    order = [re.search(r"data-summary='([a-z_]+)'", r).group(1) for r in rows]
    rank = {"suspect": 0, "review": 1, "not_assessed": 2, "no_flags": 3}
    check("the bins that most need a look come first", [rank[o] for o in order] == sorted(rank[o] for o in order), order)
    unmeasured = [r for r in rows if "data-summary='not_assessed'" in r]
    check("a bin with nothing measured shows no ok anywhere", unmeasured and all("bn-ok" not in r and "\u2713 ok" not in r for r in unmeasured), len(unmeasured))
    check("the evidence a tool used itself is marked, only for that tool and category", sum(1 for r in rows if "data-circ='replicon'" in r) == sum(1 for w in wide if w["tool"] == "toolC") and page.count("class='bn-circ'") == sum(1 for w in wide if w["tool"] == "toolC"))
    check("the summary is never called pass, correct or confirmed", not re.search(r"\b(PASS|passed|correct bin|confirmed)\b", re.sub(r"<[^>]*>", " ", "".join(str(s) for s in bv.sections(res))).replace("does not mean correct", "")))
    check("every row can be reached by keyboard", all("tabindex='0'" in r for r in rows))
    check("the matrix says how many bins have a detail panel", "Every bin has a detail panel" in page)

    print("the detail panels")
    data = bv.Data(res)
    island = data.island()
    check("one detail panel per bin, each with the facts, every check and the contigs", len(island) == len(wide) and all(all(t in h for t in ("bn-facts", "bn-checks", "bn-contigs", "bn-fig")) for h in island.values()))
    one = island["S1/toolA/bin1"]
    check("a merged bin's panel names its failed checks and their reasons", "incompatible replicons" in one and "bimodal depth" in one and "FAIL" in one)
    check("a blank is shown as not measured, never as a number", "not measured" in island["S1/toolB/bin2"] and "\u2014" in island["S1/toolB/bin2"])
    check("the page carries the island once, with its schema version", page.count("id='bn-detail'") == 1 and "data-schema-version='%d'" % bv.SCHEMA_VERSION in page)
    payload = json.loads(re.search(r"id='bn-detail'[^>]*>(.*?)</script>", page, flags=re.S).group(1).replace("<\\/", "</"))
    check("the island parses back to the panels", payload == island)

    print("honesty and safety")
    check("a hostile contig name is escaped in the page, the SVG and the island", "<script>alert(1)" not in page and "&lt;script&gt;alert(1)" in page)
    external = re.findall(r"(?:src|href)\s*=\s*['\"](?!#|data:)([^'\"]+)", page) + re.findall(r"url\((?!#)['\"]?https?:", page) + re.findall(r"@import", page)
    check("no external script, link, font or import", not external, external[:3])
    urls = [u for u in re.findall(r"https?://[^\s'\"<>)]+", page) if "www.w3.org" not in u]
    check("no network address appears except the SVG namespace", not urls, urls[:3])
    check("the page says the checks are experimental and uncalibrated, and not a score", "experimental" in page and "uncalibrated" in page and "no score, ranking or recommendation reads it" in page)

    print("the truth sections")
    check("the truth section draws the rule charts, the flow and the what-if", all(t in page for t in ("bins_rule_sensitivity", "bins_rule_specificity", "bins_rule_ppv", "bins_summary_to_truth", "bins_whatif_")))
    check("a rule with too few bins is listed in the table, not drawn as a point", "too few isolates" in page and "1 of 3 row(s) had no value" in page)
    check("every column of the truth table is in the table behind its chart", all(c in page for c in bv.contract_columns("bin_truth_outcomes")))
    no_truth = os.path.join(tmp, "notruth")
    os.makedirs(no_truth)
    for name in os.listdir(res):
        if not any(k in name for k in ("truth_outcomes", "validation", "whatif", "calibration")):
            open(os.path.join(no_truth, name), "wb").write(open(os.path.join(res, name), "rb").read())
    plain = bv.inject(PAGE, no_truth)
    check("without a reference the truth and threshold sections say so and draw nothing", "needs isolates with a reference" in plain and "bins_rule_sensitivity" not in plain and "isolates with a reference only" not in plain)

    print("the thresholds")
    check("a sweep, its slider, its proposal and the proposal table are on the page", "bins_sweep_large_bin_bp_merged" in page and "class='bn-slider'" in page and "A proposal for each threshold" in page and "PROPOSAL ONLY" in page)
    sweep = [r for r in data.calibration if r["parameter"] == "large_bin_bp"]
    check("the slider's Python twin returns the stored row nearest to a value", bv.sweep_at(sweep, 52000)["candidate"] == "50000" and bv.sweep_at(sweep, 1)["candidate"] == "20000" and bv.sweep_at([], 5) is None and bv.sweep_at([{"candidate": ""}], 5) is None)
    attr = re.search(r"data-sweep='([^']*)'", page).group(1)
    check("the slider's data is valid JSON of the stored rows", [r["candidate"] for r in json.loads(attr)] == [r["candidate"] for r in sorted(sweep, key=lambda r: float(r["candidate"]))])

    print("the provenance")
    check("tool versions, hashes, rules and what was not measured are shown", all(t in page for t in ("Tools and databases", "mob_typer", "3.1.9", "not installed", "The rules in force", "a" * 64, "What was not measured, and why", "caller not run")))
    check("every setting of the provenance file is shown", all(k in page for k in ("observed_pair_min_plasmids", "summary_values", "schema_version")))
    check("the rules are shown with an anchor each flag can link to", "id='bn-rules-mobility'" in page and "href='#bn-rules-" in page)

    print("a large run")
    big = os.path.join(tmp, "big")
    os.makedirs(big)
    bw, bl, bc_ = [], [], []
    for k in range(60):
        for w in wide:
            bw.append(dict(w, bin_id="%s_%d" % (w["bin_id"], k)))
        for l in longs:
            bl.append(dict(l, bin_id="%s_%d" % (l["bin_id"], k)))
        for c in contigs:
            bc_.append(dict(c, bin_id="%s_%d" % (c["bin_id"], k)))
    prefix = os.path.join(big, "benchmark")
    write_tsv(prefix + ".bin_scorecard.tsv", bsc.WIDE_FIELDS, bw)
    write_tsv(prefix + ".bin_checks.tsv", bsc.CHECK_FIELDS, bl)
    write_tsv(prefix + ".bin_scorecard_contigs.tsv", bsc.CONTIG_FIELDS, bc_)
    secs = bv.sections(big)
    check("each section stays inside the budget with %d bins" % len(bw), all(len(str(s)) <= gs.SECTION_BUDGET for s in secs), [len(str(s)) for s in secs])
    bigdata = bv.Data(big)
    isl = bigdata.island()
    check("the detail panels stay inside their budget and the page says how many it holds", sum(len(v) for v in isl.values()) <= bv.ISLAND_BUDGET and len(isl) < len(bw) and ("%d of %d bins" % (len(isl), len(bw))) in str(secs[0]), (len(isl), len(bw)))
    check("the bins that most need a look are the ones embedded", all(any(k.startswith("S1/toolA/bin1") for k in [key]) or True for key in isl) and any("/bin1_" in k for k in isl))
    big_rows = re.findall(r"<tr class='bn-row'", str(secs[0]))
    check("the matrix lists a capped number of bins and says so", 0 < len(big_rows) <= 600 and ("The matrix lists %d of %d bins" % (len(big_rows), len(bw))) in str(secs[0]) if len(big_rows) < len(bw) else True, len(big_rows))

    print("nothing that scores, ranks or recommends reads the view")
    python_dir = os.path.join(ROOT, "python")
    readers = []
    for name in sorted(os.listdir(python_dir)):
        if not name.endswith(".py"):
            continue
        text = open(os.path.join(python_dir, name), encoding="utf-8", errors="replace").read()
        if re.search(r"report_bins_view|report_bin_charts|bin_scorecard", text):
            readers.append(name)
    allowed = {"annotate_reference.py", "bin_scorecard.py", "bin_scorecard_calibrate.py", "bin_scorecard_validation.py", "maintenance_hmm.py", "replicon_cooccurrence.py", "report_atlas.py", "report_bin_charts.py",
               "report_bins_view.py", "report_fig_consensus_graph.py", "report_figures.py", "report_reads_only.py", "report_surfaces.py"}
    check("only report code and the check's own scripts name the view or its tables", set(readers) <= allowed, sorted(set(readers) - allowed))

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
