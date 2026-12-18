#!/usr/bin/env python3
"""Simulated isolates do not reach a provisional or fallback headline beside real ones, and an undefined F1 is not a training value of 0 (PB-023, PB-039)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import fit_recommendation_model as fit  # noqa: E402
import headline_design as hd  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


design = hd.Design()
design.simulated = {"sim"}
rows = [{"sample": "real"}, {"sample": "sim"}]
for allow in (False, True):
    got = [r["sample"] for r in design.headline_selection(rows, allow_fallback=allow).rows]
    check(f"fallback allowed={allow}: the simulated isolate is left out", got == ["real"], got)
only = [r["sample"] for r in design.headline_selection([{"sample": "sim"}]).rows]
check("a wholly simulated cohort is still shown", only == ["sim"], only)
check("an undefined F1 is no training value", fit.target_value({"f1": "", "plasmid_recall": ""}, "f1") is None
      and fit.target_value({"f1": "", "plasmid_recall": ""}, "plasmid_recall") is None)
check("a real zero is one", fit.target_value({"f1": "0.0000"}, "f1") == 0.0)
if FAILED:
    sys.exit("FAILED: " + ", ".join(FAILED))
