#!/usr/bin/env python3
"""A measured size and speed budget for what the model and bin views add to the report.

Builds the views from in-test tables (a model run with thousands of rows and the bin fixture), then measures and prints:
  * bytes of each new section (each must stay under report_gs.SECTION_BUDGET) and of the whole addition (under 3 MB);
  * seconds to build the models view and the bins view (each under 20 s on this machine-independent, generous limit: a regression, not a benchmark);
  * that a larger table does not grow a section past its budget (charts draw at most MAX_POINTS points; the table behind holds the rest and the CSV is capped).
The numbers are printed so a reader can see the margin. Standard library only.
"""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_view_fixture as fx  # noqa: E402
import report_bins_view as bv  # noqa: E402
import report_gs as gs  # noqa: E402
import report_model_charts as mc  # noqa: E402
import report_models_view as mv  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


PAGE = "<html><head><style></style></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>"
with tempfile.TemporaryDirectory() as tmp:
    res = os.path.join(tmp, "res")
    os.makedirs(res)
    n = 4000
    with open(os.path.join(res, "benchmark.dissim_exact.tsv"), "w", encoding="utf-8", newline="") as h:
        h.write("sample\ttool\tstatus\tregistered_dissimilarity\tregistered_search\texact_dissimilarity\texact_search\tdifference\trepeat_families\tcomponents\tlargest_component_families\tcalls\n")
        for i in range(n):
            h.write("s%d\tt%d\tok\t%.3f\tcapped\t%.3f\texact\t0.01\t2\t1\t2\t9\n" % (i % 50, i % 7, (i % 100) / 100.0, (i % 90) / 100.0))
    with open(os.path.join(res, "benchmark.feature_model_units.tsv"), "w", encoding="utf-8", newline="") as h:
        h.write("unit\tgroup\toutcome\tridge\tnaive_bayes\tboosted_stumps\n")
        for i in range(n):
            h.write("u%d\tg%d\t%d\t%.3f\t%.3f\t%.3f\n" % (i, i % 30, i % 2, (i % 97) / 97.0, (i % 89) / 89.0, (i % 83) / 83.0))
    t0 = time.time()
    secs = mc.sections(res)
    t_models = time.time() - t0
    sizes = {s.__str__().split("id='")[1].split("'")[0]: len(str(s).encode("utf-8")) for s in secs}
    print("  models view: built in %.2f s; section bytes %s" % (t_models, sizes))
    check("every model section is under the per-section budget", all(v <= gs.SECTION_BUDGET for v in sizes.values()), sizes)
    check("the models view builds in well under the limit", t_models < 20, t_models)
    check("a 4000-row table is thinned in the chart and capped in the CSV, not grown without limit", max(sizes.values()) < gs.SECTION_BUDGET, max(sizes.values()))
    big = os.path.join(tmp, "big")
    os.makedirs(big)
    with open(os.path.join(big, "benchmark.dissim_exact.tsv"), "w", encoding="utf-8", newline="") as h:
        h.write("sample\ttool\tstatus\tregistered_dissimilarity\tregistered_search\texact_dissimilarity\texact_search\tdifference\trepeat_families\tcomponents\tlargest_component_families\tcalls\n")
        for i in range(30000):
            h.write("s%d\tt%d\tok\t%.3f\tcapped\t%.3f\texact\t0.01\t2\t1\t2\t9\n" % (i % 50, i % 7, (i % 100) / 100.0, (i % 90) / 100.0))
    big_size = len(str(mc.sections(big)[0]).encode("utf-8"))
    check("30000 rows give a section of about the same size as 4000 (the table and CSV are capped)", big_size < sizes["rel-exact"] * 1.1 and big_size <= gs.SECTION_BUDGET, (big_size, sizes["rel-exact"]))
    page = mv.inject(PAGE, res)
    add_models = len(page.encode("utf-8")) - len(PAGE.encode("utf-8"))

    bres = os.path.join(tmp, "bins")
    fx.make(bres)
    t0 = time.time()
    page2 = bv.inject(PAGE, bres)
    t_bins = time.time() - t0
    add_bins = len(page2.encode("utf-8")) - len(PAGE.encode("utf-8"))
    print("  bins view: built in %.2f s; adds %d bytes; models view adds %d bytes" % (t_bins, add_bins, add_models))
    check("the bins view builds in well under the limit", t_bins < 20, t_bins)
    check("the two views together add under 3 MB", add_models + add_bins < 3 * 1024 * 1024, add_models + add_bins)
    check("the browser kits are small (under 60 KB together)", sum(os.path.getsize(os.path.join(ROOT, "assets", "report", f)) for f in ("bins_explore.html", "figure_pack.html", "models_kit.html")) < 60 * 1024)

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
