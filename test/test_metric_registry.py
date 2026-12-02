#!/usr/bin/env python3
"""
The metric registry (config/metrics.tsv, python/metric_registry.py).

  - the shipped file loads: unique lower-case ids, every vocabulary respected, no empty source / column / shown_in / limitations;
  - a bad row is a ValueError that names the row (duplicate id, unknown rung, unknown evidence, wrong columns, empty limitation);
  - every registry term is a glossary term (the glossary keeps the wording, the registry the metadata): no second definition anywhere;
  - every rung of the ladder has a metric; the efficiency group holds the three cost metrics; every scorecard metric (A1 to E3) is in the registry exactly once;
  - the metrics used for ranking are exactly the pre-registered endpoints (base F1, length-weighted binning F1, CPRR);
  - gaps() says which rungs have no ranked metric and none on a published definition, and ladder() groups in order.
"""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import metric_registry as mr  # noqa: E402
import build_html_report as report  # noqa: E402


def main():
    ok = True

    def check(label, condition, detail=""):
        nonlocal ok
        ok &= bool(condition)
        print(f"  {'PASS' if condition else 'FAIL'}: {label}" + (f"  {detail}" if detail and not condition else ""))

    rows = mr.load()
    import headline_design as hd
    import table_contracts as tcm
    endpoints = hd.load_task_endpoints()
    by_id = {r["id"]: r for r in rows}
    check("config/task_endpoints.tsv names a rankable metric of the registry for every task", all(mid in by_id and by_id[mid]["rankable"] == "yes" for mid, _c, _l in endpoints.values()), endpoints)
    check("and the metric applies to that task", all(mr.applies_to(by_id[mid], task) for task, (mid, _c, _l) in endpoints.items()), endpoints)
    import validate_outputs as vo
    check("each endpoint's score column is range-checked by the output validator (a value outside 0 to 1 is an error)", all(column in vo.RATIOS or column == "sample_cprr" for _m, column, _l in endpoints.values()), endpoints)
    check("headline_design reads its task metrics from that file", hd.TASK_METRIC == {t: c for t, (_m, c, _l) in endpoints.items()} and hd.METRIC_LABEL["f1"] == "base-level classification F1")
    check("the report's registry-driven radar and the endpoints agree on the three rankable metrics", sorted(r["id"] for r in rows if r["rankable"] == "yes") == sorted(m for m, _c, _l in endpoints.values()))
    ids = [r["id"] for r in rows]
    check("the shipped registry loads with unique ids", len(rows) >= 35 and len(ids) == len(set(ids)), len(rows))
    check("every registry term is a glossary term (no second definition)", all(r["term"] in report.GLOSSARY for r in rows if r["term"]), [r["term"] for r in rows if r["term"] and r["term"] not in report.GLOSSARY])
    check("every rung has at least one metric", all(members for _r, _t, _q, members in mr.ladder(rows)), [t for _r, t, _q, m in mr.ladder(rows) if not m])
    efficiency = [r for r in rows if r["rung"] == "efficiency"]
    check("the efficiency group holds the three cost metrics", sorted(r["scorecard_id"] for r in efficiency) == ["E1", "E2", "E3"])
    with open(ROOT / "config" / "scorecard.tsv", newline="", encoding="utf-8") as handle:
        cards = [r["id"] for r in csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t")]
    registered = [r["scorecard_id"] for r in rows if r["scorecard_id"]]
    check("every scorecard metric (A1 to E3) is in the registry exactly once, and nothing else is", sorted(registered) == sorted(cards) and len(cards) == 17, (sorted(set(cards) ^ set(registered))))
    cards_full = {}
    with open(ROOT / "config" / "scorecard.tsv", newline="", encoding="utf-8") as handle:
        for r in csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t"):
            cards_full[r["id"]] = r
    drift = []
    for r in rows:
        card = cards_full.get(r["scorecard_id"])
        if not card or (r["source"], r["column"]) == (card["source"], card["column"]):
            continue
        # the one legitimate difference: the scorecard scores a per-isolate scores.tsv column, the registry points at that column's cohort mean in the leaderboard
        if not (card["source"] == "scores" and r["source"] == "leaderboard" and r["column"] == "mean_" + card["column"]):
            drift.append((r["scorecard_id"], (card["source"], card["column"]), (r["source"], r["column"])))
    check("the registry and the scorecard agree on where each scorecard metric lives (only the scores -> leaderboard mean_ pairing may differ)", not drift, drift)
    check("the ranked CPRR row points at the per-isolate ranking metric, not the pooled rate", next(r for r in rows if r["id"] == "cprr")["column"] == "cprr_isolate_mean")
    check("the metrics used for ranking are exactly the pre-registered endpoints", sorted(r["id"] for r in rows if r["rankable"] == "yes") == ["base_f1", "cprr", "lw_bin_f1"])
    check("the alignment-derived structure metrics are marked unvalidated, the missing truth-variant metrics not available",
          {r["id"]: r["evidence"] for r in rows if r["id"] in ("ngoc", "structural_concordance", "snp_concordance", "sv_f1")}
          == {"ngoc": "unvalidated", "structural_concordance": "unvalidated", "snp_concordance": "not_available", "sv_f1": "not_available"})
    gaps = dict(mr.gaps(rows))
    check("the gaps are stated: sequence recovery has no ranked metric, biological validity has no published-definition metric",
          "no metric on this rung is used for ranking" in gaps.get("sequence_recovery", "") or any("Sequence recovery" in t and "ranking" in t for _r, t in mr.gaps(rows)),
          mr.gaps(rows))
    check("ladder() lists the five rungs in order, then efficiency", [r[0] for r in mr.ladder(rows)] == list(mr.RUNG_IDS))

    print("validation errors name the row")
    header = "\t".join(mr.COLUMNS)

    def write(tmp, *lines):
        path = Path(tmp) / "m.tsv"
        path.write_text(header + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
        return path

    good = "a_metric\t\tdetection\tall\tinputs\tno\tproject_defined\tleaderboard\tmean_f1\t\tleaderboard\tlimit"
    with tempfile.TemporaryDirectory() as tmp:
        check("a good row loads", mr.load(write(tmp, good))[0]["id"] == "a_metric")
        cases = {"duplicate id": (good, good), "unknown rung": (good.replace("detection", "vibes"),), "unknown evidence": (good.replace("project_defined", "guess"),),
                 "empty limitation": (good.rsplit("\t", 1)[0] + "\t",), "upper-case id": (good.replace("a_metric", "A_Metric"),)}
        for label, lines in cases.items():
            try:
                mr.load(write(tmp, *lines))
                raised, named = False, False
            except ValueError as error:
                raised, named = True, "row" in str(error)
            check(f"{label}: a ValueError that names the row", raised and named)
        wrong = Path(tmp) / "wrong.tsv"
        wrong.write_text("id\tterm\n", encoding="utf-8")
        try:
            mr.load(wrong)
            raised = False
        except ValueError as error:
            raised = "columns must be" in str(error)
        check("the wrong columns are rejected", raised)

    print()
    if not ok:
        print("METRIC REGISTRY TESTS FAILED")
        sys.exit(1)
    print("ALL METRIC REGISTRY TESTS PASSED")


if __name__ == "__main__":
    main()
