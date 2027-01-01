#!/usr/bin/env python3
"""Every column of the model tables and every key of their model cards has a place in the Reliability and models view (config/model_report_wiring.tsv).

  * each column of each contract in config/table_contracts.tsv for the model tables, and each key a model card carries, has a row in the register;
  * a row names a column or key that exists (no stale row), and its element is a token that really appears in the rendered view;
  * a column that is deliberately not drawn says why (element 'not_drawn' and a note);
  * the report's surface list calls every model card 'shown'.
A column added to a table later fails this test until the view shows it and the register says where.
Standard library only.
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibration_tools as ct  # noqa: E402
import report_bins_view as bv  # noqa: E402
import report_models_view as mv  # noqa: E402
import table_contracts as tc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:400]}")
    ok &= bool(good)


TABLES = [t for m in mv.MODELS for t in m["tables"]]
CARD_KEYS = ["algorithm", "version", "contract_version", "params", "seeds", "iterations", "converged", "work", "strata", "gates", "inputs", "status", "notes", "python", "platform"]
register = bv.read_config_tsv("model_report_wiring.tsv")
by = {(r["source"], r["column"]): r for r in register}
contracts = tc.load()

with tempfile.TemporaryDirectory() as tmp:
    for m in mv.MODELS:                  # one card per model, carrying every key, so the rendered view holds every element
        ct.write_model_card(os.path.join(tmp, "benchmark.%s.card.json" % m["card"]), m["script"], "1", params={"p": 1}, seeds=["s"], iterations=3, converged=True, work={"w": 1},
                            strata={"clusters": 3}, gates={"min_clusters": 20}, inputs={"x": __file__}, contract_version="1", status="too_few_clusters", notes="a note")
    for t in TABLES:                     # one row of every model table, so every chart card is rendered and its table holds every column
        cols = contracts["benchmark.%s.tsv" % t][1]
        with open(os.path.join(tmp, "benchmark.%s.tsv" % t), "w", encoding="utf-8", newline="") as h:
            h.write("\t".join(cols) + "\n" + "\t".join("1" for _ in cols) + "\n")
    page = mv.inject("<html><head><style></style></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", tmp)

print("the register is complete")
missing = ["%s.%s" % (t, col) for t in TABLES for col in contracts["benchmark.%s.tsv" % t][1] if (t, col) not in by]
check("every contract column of the %d model tables has a row" % len(TABLES), not missing, missing[:8])
missing_keys = [k for k in CARD_KEYS if ("card.json", k) not in by]
check("every key of a model card has a row", not missing_keys, missing_keys)
stale = [k for k in by if (k[0] != "card.json" and k[1] not in contracts.get("benchmark.%s.tsv" % k[0], (0, []))[1]) or (k[0] == "card.json" and k[1] not in CARD_KEYS)]
check("no row names a column or key that does not exist", not stale, stale[:8])

print("the register is true")
absent = [(k, r["element"]) for k, r in by.items() if r["element"] != "not_drawn" and r["element"] not in page]
check("every element named is in the rendered view", not absent, absent[:6])
undrawn = [k for k, r in by.items() if r["element"] == "not_drawn" and not r.get("note", "").strip()]
check("a column that is not drawn says why", not undrawn, undrawn)
check("the register has no duplicate row", len(by) == len(register), (len(by), len(register)))

print("the report's surface list")
text = open(os.path.join(ROOT, "python", "report_surfaces.py"), encoding="utf-8").read()
for m in mv.MODELS:
    name = "benchmark.%s.card.json" % m["card"]
    i = text.index('S("%s"' % name)
    seg = text[i:i + 600]
    check("%s is shown in the Model cards section" % name, '"shown"' in seg and "rel-cards" in seg, seg[:200])

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
