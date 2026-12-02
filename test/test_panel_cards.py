#!/usr/bin/env python3
"""Panel dataset cards (python/panel_cards.py): current, counted from the sheet, honest about what a panel can support, and the locked releases untouched."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import benchmark_panels as bp  # noqa: E402
import panel_cards as pc  # noqa: E402

FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


panels = bp.discover()
check("there are released panels to describe", len(panels) >= 6, len(panels))
check("every released panel has a current card (python/panel_cards.py)", subprocess.run([sys.executable, str(ROOT / "python" / "panel_cards.py"), "--check"], capture_output=True, text=True).returncode == 0)
for path in panels:
    panel = json.loads(path.read_text(encoding="utf-8"))
    card = pc.card_path(path).read_text(encoding="utf-8")
    rows = pc.read_sheet(ROOT / panel["cohort_sheet"])
    check(f"{panel['panel_id']} {panel['release']}: the isolate count is the sheet's", f"| Isolates in the sheet | {len(rows)} |" in card)
    check("  it names the lock and every declared limitation", "| Lock |" in card and all(text in card for text in panel["limitations"]))
    check("  a public regression panel is not described as blind", ("Replication and regression claims only" in card) == (panel["status"] == "public_regression") and "blind comparison" not in card.lower().replace("cannot show blind performance", ""))
species, studies = pc.counts(pc.read_sheet(ROOT / "cohorts" / "plaseval-ecoli53.tsv"), "organism", pc.species_of), None
check("species are counted from the sheet", species and species[0][0].startswith("Escherichia coli") and species[0][1] == 53, species)
check("the locked release folders are still valid after the cards were written", all(bp.validate(p)["valid"] for p in panels))
check("a candidate panel is described as supporting no claim", "No claim" in pc.SUPPORTS["candidate"] and "blind" in pc.SUPPORTS["private_holdout"].lower())
check("a blank column is reported, a missing column is reported apart", "is blank for" in pc.card_path(panels[-1]).read_text(encoding="utf-8") or "has no column" in pc.card_path(panels[-1]).read_text(encoding="utf-8"))

if FAILURES:
    print("PANEL CARD TESTS FAILED")
    sys.exit(1)
print("ALL PANEL CARD TESTS PASSED")
