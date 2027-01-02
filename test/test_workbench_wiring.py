#!/usr/bin/env python3
"""Every column of the PEFR and posterior-graph tables has a place in the Evidence workbench view (config/workbench_wiring.tsv).

  * each column of each contract in config/table_contracts.tsv whose table name holds pefr or posterior has a row in the register, and no table of that kind is missing;
  * a row names a column that exists (no stale row), and its element is a token that really appears in the rendered view;
  * a column that is not drawn yet says which work package draws it, and a package already built (report_workbench.BUILT) has none left;
  * every table of the model views is drawn by the Reliability and models view (config/model_report_wiring.tsv) and the workbench lists it.
A column added to a table later fails this test until the workbench shows it and the register says where.
Standard library only.
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report_models_view as mv  # noqa: E402
import report_workbench as wb  # noqa: E402
import table_contracts as tc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:400]}")
    ok &= bool(good)


contracts = tc.load()
kind = sorted(k[len("benchmark."):-4] for k in contracts if k.startswith("benchmark.") and ("pefr" in k or "posterior" in k))
register = wb.read_wiring()
by = {(r["source"], r["column"]): r for r in register}

with tempfile.TemporaryDirectory() as tmp:
    for t in kind:
        cols = contracts["benchmark.%s.tsv" % t][1]
        with open(os.path.join(tmp, "benchmark.%s.tsv" % t), "w", encoding="utf-8", newline="") as h:
            h.write("\t".join(cols) + "\n" + "\t".join("1" for _ in cols) + "\n")
    page = wb.inject("<html><head><style></style></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", tmp)

print("the register is complete")
missing = ["%s.%s" % (t, col) for t in kind for col in contracts["benchmark.%s.tsv" % t][1] if (t, col) not in by]
check("every contract column of the %d PEFR and posterior tables has a row" % len(kind), not missing, missing[:8])
tables = {r["source"] for r in register}
check("every table of that kind is in the register", not [t for t in kind if t not in tables], [t for t in kind if t not in tables])
stale = [k for k in by if k[1] not in contracts.get("benchmark.%s.tsv" % k[0], (0, []))[1]]
check("no row names a column that does not exist", not stale, stale[:8])
check("the register has no duplicate row", len(by) == len(register), (len(by), len(register)))
check("every row names a known package and tab", all(r["package"] in wb.PACKAGE_TITLE and r["tab"] in wb.TAB_TITLE for r in register),
      [r for r in register if r["package"] not in wb.PACKAGE_TITLE or r["tab"] not in wb.TAB_TITLE][:3])

print("the register is true")
absent = [(k, r["element"]) for k, r in by.items() if r["element"] != "not_drawn" and r["element"] not in page]
check("every element named is in the rendered view", not absent, absent[:6])
undrawn = [k for k, r in by.items() if r["element"] == "not_drawn" and not r.get("note", "").strip()]
check("a column that is not drawn says why", not undrawn, undrawn[:6])
late = [k for k, r in by.items() if r["element"] == "not_drawn" and wb.package_number(r["package"]) <= wb.BUILT]
check("no column of a built package (BUILT = %d) is still not drawn" % wb.BUILT, not late, late[:6])
wrong = [k for k, r in by.items() if r["element"] == "not_drawn" and not r["note"].startswith("planned " + r["package"])]
check("a planned column names its package in the note", not wrong, wrong[:6])

print("the model tables")
model_register = {(r["source"]) for r in __import__("report_bins_view").read_config_tsv("model_report_wiring.tsv")}
model_tables = [t for m in mv.MODELS for t in m["tables"]]
check("every model table is drawn by the Reliability and models view", not [t for t in model_tables if t not in model_register], [t for t in model_tables if t not in model_register])
with tempfile.TemporaryDirectory() as tmp:
    for t in model_tables:
        cols = contracts["benchmark.%s.tsv" % t][1]
        with open(os.path.join(tmp, "benchmark.%s.tsv" % t), "w", encoding="utf-8", newline="") as h:
            h.write("\t".join(cols) + "\n" + "\t".join("1" for _ in cols) + "\n")
    page2 = wb.inject("<html><head><style></style></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", tmp)
check("the workbench lists every model table", all("wb-cov-%s" % t in page2 for t in model_tables), [t for t in model_tables if "wb-cov-%s" % t not in page2][:4])

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
