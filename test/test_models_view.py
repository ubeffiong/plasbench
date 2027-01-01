#!/usr/bin/env python3
"""The Reliability and models view: what it draws, what it refuses to draw, and that it never changes a page that has nothing to show.

  * no model table, card or batch state: the page comes back byte for byte (nothing is added, no empty view);
  * a card below its gate is WITHHELD with its reason, a missing count is 'not measured' and never an empty bar read as zero, a model with no card says how to run it;
  * the gate bar says 'N of M' and is marked met only when N reaches M;
  * the cohort batches are counted from batches/state.json when the run was split;
  * the words pass, correct and confirmed are never used as a status; the page is deterministic and injects once.
Standard library only.
"""
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import calibration_tools as ct  # noqa: E402
import report_models_view as mv  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:400]}")
    ok &= bool(good)


PAGE = "<html><head><style></style></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>"


def card(tmp, name, status, clusters, gates=None, notes=""):
    ct.write_model_card(os.path.join(tmp, "benchmark.%s.card.json" % name), "algo-" + name, "1", params={"a": 1}, seeds=["s"], iterations=2, converged=True, work={"w": 1},
                        strata={"clusters": clusters}, gates=gates or {"min_clusters": 20}, inputs={"self": __file__}, contract_version="1", status=status, notes=notes)


with tempfile.TemporaryDirectory() as tmp:
    print("nothing to show")
    check("a results folder with no model output leaves the page unchanged", mv.inject(PAGE, tmp) == PAGE)
    check("and there are no sections", mv.sections(tmp) == [])

    print("cards and gates")
    card(tmp, "tier_calibration", "too_few_clusters", 12, notes="only 12 clusters")
    card(tmp, "latent_class", "ok", 25)
    page = mv.inject(PAGE, tmp)
    check("the view is added once before Recommendations", page.count("id='rel-overview'") == 1 and page.index("rel-overview") < page.index("id='recommendations'"))
    check("injecting twice changes nothing", mv.inject(page, tmp) == page)
    check("the page is deterministic", mv.inject(PAGE, tmp) == page)
    check("a card below its gate is withheld with its reason", "withheld: too few clusters" in page and "only 12 clusters" in page)
    check("the gate bar says how far the run is", "12 of 20 clusters" in page)
    check("a bar is marked met only at the gate", page.count("rel-met") >= 1 and "rel-short" in page)
    check("a model with no card says how to run it", "plasbench analysis conformal-confidence" in page and "not run" in page)
    check("a count the card does not hold is not measured, never an empty bar", "not measured" in page)
    m = re.search(r"data-model='tier_calibration'.*?<td><span class='rel-chip[^>]*>([^<]*)<", page, re.S)
    check("the state chip of the withheld card", m and m.group(1).startswith("withheld"), m and m.group(1))
    check("no status is called pass, correct or confirmed", not re.search(r"\b(PASS|passed|correct|confirmed)\b", re.sub(r"<[^>]+>", " ", page.split("<section id='recommendations'>")[0])))
    check("each input hash has a copy button", "class='rel-copy'" in page and "data-copy=" in page)

    print("the conformal gate counts held-out units, not clusters")
    card(tmp, "conformal", "withheld", 0, gates={"conformal_min_units": 200})
    with open(os.path.join(tmp, "benchmark.conformal_coverage.tsv"), "w", encoding="utf-8", newline="") as h:
        h.write("stratum\theldout_units\theldout_clusters\tnominal\tobserved_coverage\tse\tz\tclaim_allowed\tstatus\treason\nall\t150\t9\t0.95\t\t\t\tno\twithheld\tunder the gate\n")
    page2 = mv.inject(PAGE, tmp)
    check("150 of 200 held-out units", "150 of 200 held-out units" in page2, re.findall(r"\d+ of \d+ [a-z-]+ ?[a-z]*", page2)[:6])

    print("the cohort run")
    os.makedirs(os.path.join(tmp, "batches"))
    with open(os.path.join(tmp, "batches", "state.json"), "w", encoding="utf-8") as h:
        json.dump({"schema": 1, "batches": {"b0001": {"state": "done"}, "b0002": {"state": "running"}, "b0003": {"state": "pending"}}}, h)
    page3 = mv.inject(PAGE, tmp)
    check("batches are counted from the state file", "1 of 3 batches done" in page3 and "running: 1" in page3, re.findall(r"\d+ of \d+ batches done", page3))

    print("a damaged input")
    with open(os.path.join(tmp, "benchmark.latent_class.card.json"), "w") as h:
        h.write("{not json")
    try:
        page4 = mv.inject(PAGE, tmp)
        check("a card that is not JSON is treated as not written, never a crash", "id='rel-overview'" in page4)
    except Exception as exc:  # noqa: BLE001
        check("a card that is not JSON is treated as not written, never a crash", False, exc)

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
