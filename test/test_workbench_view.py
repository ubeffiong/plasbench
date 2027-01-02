#!/usr/bin/env python3
"""The Evidence workbench view (python/report_workbench.py): it is one section of the one report, it adds nothing when there is nothing to show, it is deterministic,
it says what was written and what was not, and it is registered in the layout and the help.

  * a results folder with no workbench table, model table or model card leaves the page byte for byte;
  * the view is added once, before Recommendations, and injecting twice changes nothing; no file is written beside the report;
  * the same results give the same bytes twice, whatever the order the tables were written in;
  * a table with rows is counted, a table with none is "not run" (never zero rows drawn as a value), a model table is "drawn elsewhere";
  * the isolates and predictions come from the claims table; a blank is "not measured";
  * a table name is escaped in every attribute; every board row can be selected and names its source;
  * the view is in report_layout.VIEWS, has a short label and a help entry, and its section is in report_figures.FIGURE_SECTIONS.
Standard library only.
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_figures as rf  # noqa: E402
import report_help_text as ht  # noqa: E402
import report_layout as lay  # noqa: E402
import report_workbench as wb  # noqa: E402
import table_contracts as tc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:400]}")
    ok &= bool(good)


PAGE = "<html><head><style></style></head><body><nav><a href='#recommendations'>Recommendations</a></nav><section id='recommendations'>R</section></body></html>"
contracts = tc.load()


def write(folder, table, rows):
    cols = contracts["benchmark.%s.tsv" % table][1]
    with open(os.path.join(folder, "benchmark.%s.tsv" % table), "w", encoding="utf-8", newline="") as h:
        h.write("\t".join(cols) + "\n")
        for r in rows:
            h.write("\t".join(str(r.get(c, "1")) for c in cols) + "\n")


print("nothing to show")
with tempfile.TemporaryDirectory() as empty:
    check("no table, no card: the page comes back byte for byte", wb.inject(PAGE, empty) == PAGE)
    check("no results folder: the page comes back byte for byte", wb.inject(PAGE, "") == PAGE)
    check("no section without data", wb.sections(empty) == [])

print("one section of the one report")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "pefr_claims", [{"sample": "S1", "tool": "a"}, {"sample": "S1", "tool": "b"}, {"sample": "S2", "tool": "a"}])
    write(tmp, "pefr_posterior", [{"sample": "S1", "tool": "a"}])
    write(tmp, "conformal_risk", [{"unit": "u1"}])
    before = sorted(os.listdir(tmp))
    page = wb.inject(PAGE, tmp)
    check("no file is written beside the report", sorted(os.listdir(tmp)) == before, os.listdir(tmp))
    check("the view is added once, before Recommendations", page.count("id='wb-overview'") == 1 and page.index("wb-overview") < page.index("id='recommendations'"))
    check("it has a link in the navigation", "<a href='#wb-overview'>Evidence workbench</a>" in page)
    check("injecting twice changes nothing", wb.inject(page, tmp) == page)
    check("the kit is added once", page.count("window.pbWorkbench=true") == 1)
    check("the same results give the same bytes", wb.inject(PAGE, tmp) == page)
    check("the page has no network address", "http://" not in page.split("<section id='wb-overview'")[1] and "https://" not in page.split("<section id='wb-overview'")[1])

    print("what was written and what was not")
    check("a table with rows is planned (its package is not built yet) and counted", "data-table='pefr_claims' data-state='planned W1'" in page)
    check("a table with no rows is not run", "data-table='pefr_walks' data-state='not run'" in page)
    check("a model table with rows is drawn elsewhere", "data-table='conformal_risk' data-state='drawn elsewhere'" in page)
    check("a blank is not measured, never zero", "not run" in page and "<td class='wb-num'>0</td>" not in page)
    check("isolates and predictions come from the claims table", "<b>2</b>" in page and "<b>3</b>" in page, page[page.index("gs-kpis"):page.index("gs-kpis") + 900])
    check("every board row can be selected and names its source", page.count("data-wb-select") >= len(wb.Data(tmp).tables) and "data-source='pefr_claims'" in page)
    check("the drawer and the bar are there", "id='wb-drawer'" in page and "id='wb-bar'" in page and "id='wb-sample'" in page and "<option value='S2'>S2</option>" in page)

    print("order does not matter")
    with tempfile.TemporaryDirectory() as tmp2:
        for t, rows in (("conformal_risk", [{"unit": "u1"}]), ("pefr_posterior", [{"sample": "S1", "tool": "a"}]),
                        ("pefr_claims", [{"sample": "S2", "tool": "a"}, {"sample": "S1", "tool": "b"}, {"sample": "S1", "tool": "a"}])):
            write(tmp2, t, rows)
        check("tables written in another order, rows in another order: the same page", wb.inject(PAGE, tmp2) == page)

print("escaping")
check("a table name with a quote cannot break an attribute", "'" not in wb.esc("a'b").replace("&#x27;", "").replace("&#39;", ""))

print("the layout and the help")
view = [v for v in lay.VIEWS if v[0] == "workbench"]
check("the view is in report_layout.VIEWS with its section", len(view) == 1 and "wb-overview" in view[0][6].split(), view)
check("it has a short label", lay.SHORT_LABELS.get("wb-overview") == "Evidence workbench")
check("it has a help entry with every field", set(ht.HELP.get("wb-overview", {})) == {"plain", "data", "how", "read", "why", "careful"})
check("the section is in report_figures.FIGURE_SECTIONS and the module in FIGURE_MODULES", "wb-overview" in rf.FIGURE_SECTIONS and "report_workbench" in rf.FIGURE_MODULES)

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
