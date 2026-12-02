#!/usr/bin/env python3
"""The reviewer brief (docs/METRIC_REVIEW_BRIEF.md): current, honest that nothing is reviewed, and every test it names exists and covers what it says."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import metric_audit as ma  # noqa: E402

FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


rows = ma.load()
page = (ROOT / "docs" / "METRIC_REVIEW_BRIEF.md").read_text(encoding="utf-8").replace("\r\n", "\n")
check("the brief is the current output (python python/metric_audit.py brief > docs/METRIC_REVIEW_BRIEF.md)", page == ma.brief(rows), "regenerate it")
check("every binning metric has a section", all(f"## {r['id']}\n" in page for r in rows))
check("it says nobody independent has reviewed them and that the tests are a self-check", "nobody independent of the project has reviewed" in page and "self-check" in page)
check("no row claims a review: every status is still review_pending", {r["audit_status"] for r in rows} == {"review_pending"}, {r["audit_status"] for r in rows})
for r in rows:
    named = re.findall(r"test_[A-Za-z0-9_]+\.(?:py|sh)", r.get("repository_evidence") or "")
    check(f"{r['id']}: it names at least one test and every one exists", bool(named) and all((ROOT / "test" / n).is_file() for n in named), named)
    check(f"{r['id']}: it says what is not covered, or covers every item", "Not covered" in r["repository_evidence"] or r["id"] == "lw_bin_f1")
properties = (ROOT / "test" / "test_scorer_properties.py").read_text(encoding="utf-8")
check("the invariants claimed for the length-weighted score are the ones the property test runs", all(word in properties for word in ("rename", "order", "split", "strand", "monotone")))

if FAILURES:
    print("METRIC REVIEW BRIEF TESTS FAILED")
    sys.exit(1)
print("ALL METRIC REVIEW BRIEF TESTS PASSED")
