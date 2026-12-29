#!/usr/bin/env python3
"""python/real_record_review.py: a tool is `real_binary_checked` only with a passing newest record AND a review row about that record."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import real_record_review as rr  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


HEADER = "# who reviewed\ntool\trecord_observed\tworkflow_run\treviewed_by\tapproved_by\tapproval_date\tnote\n"


def record(folder, name, tool, status, observed):
    (folder / name).write_text(json.dumps({"tool_id": tool, "status": status, "observed_at": observed + "T10:00:00+00:00"}), encoding="utf-8")


with tempfile.TemporaryDirectory() as t:
    folder = Path(t)
    reviews = folder / "REVIEWS.tsv"
    reviews.write_text(HEADER, encoding="utf-8")
    check("a tool with no record has a reason", "no committed real-run record" in rr.problems("x", folder, rr.read_reviews(reviews))[0])
    record(folder, "x.json", "x", "pass", "2026-12-29")
    check("a passing record without a review is refused", "no row in REVIEWS.tsv" in rr.problems("x", folder, rr.read_reviews(reviews))[0])
    row = rr.add_review("x", "Reviewer One", "Approver Two", "local run", "local run", "2026-12-30", folder, reviews)
    check("a review is recorded for the newest passing record", row["record_observed"] == "2026-12-29" and rr.problems("x", folder, rr.read_reviews(reviews)) == [])
    check("the comment line of REVIEWS.tsv is kept", reviews.read_text(encoding="utf-8").startswith("# who reviewed"))
    try:
        rr.add_review("x", "A", "B", "", "run", None, folder, reviews)
        again = False
    except ValueError:
        again = True
    check("the same record cannot be reviewed twice", again)
    record(folder, "x_newer.json", "x", "pass", "2026-12-31")
    check("a newer record needs a new review (the old review is about an older run)", "not the newest" in (rr.problems("x", folder, rr.read_reviews(reviews)) or [""])[0])
    record(folder, "x_newest_fail.json", "x", "fail", "2027-01-02")
    found = rr.problems("x", folder, rr.read_reviews(reviews))
    check("a newer failure is not covered by an older pass", any("not 'pass'" in p for p in found), found)
    try:
        rr.add_review("x", "A", "B", "", "run", None, folder, reviews)
        refused = False
    except ValueError as exc:
        refused = "failed run is not approved" in str(exc)
    check("a failed record is never approved", refused)
    try:
        rr.add_review("y", " ", "B", "", "run", None, folder, reviews)
        blank = False
    except ValueError:
        blank = True
    check("an empty reviewer name is refused", blank)
    reviews.write_text(HEADER + "z\t2026-12-29\trun\t\tApprover\t2026-12-30\t\n", encoding="utf-8")
    record(folder, "z.json", "z", "pass", "2026-12-29")
    check("a row without a reviewer is refused", any("no reviewed_by" in p for p in rr.problems("z", folder, rr.read_reviews(reviews))))
    reviews.write_text(HEADER + "z\t2026-12-29\trun\tReviewer\tnot yet recorded for this run\t2026-12-30\t\n", encoding="utf-8")
    check("'not yet recorded' is not an approver", any("no named approver" in p for p in rr.problems("z", folder, rr.read_reviews(reviews))))
    crlf = folder / "CR.tsv"
    crlf.write_bytes((HEADER.replace("\n", "\r\n")).encode())
    record(folder, "w.json", "w", "pass", "2026-12-29")
    rr.add_review("w", "R", "A", "", "run", "2026-12-30", folder, crlf)
    check("the line endings of REVIEWS.tsv are kept", crlf.read_bytes().count(b"\r\n") == 3 and b"\n" not in crlf.read_bytes().replace(b"\r\n", b""))
    table = rr.status(folder, rr.read_reviews(reviews))
    check("status lists every tool that has a record", {r[0] for r in table} >= {"x", "z", "w"})

# the committed records and reviews: every tool the registry calls real_binary_checked is covered
ROOT = Path(__file__).resolve().parents[1]
import csv  # noqa: E402
with open(ROOT / "config" / "tool_capabilities.tsv", newline="", encoding="utf-8") as handle:
    claimed = [r["tool"] for r in csv.DictReader((l for l in handle if l.strip() and not l.startswith("#")), delimiter="\t") if r["validation_status"] == "real_binary_checked"]
bad = {tool: rr.problems(tool) for tool in claimed if rr.problems(tool)}
check("every tool labelled real_binary_checked has a passing newest record and a review of it", not bad, bad)
check("the registry labels at least the three original tools", {"mob_recon", "platon", "plasmidspades"} <= set(claimed), claimed)
sys.exit(1 if failures else 0)
