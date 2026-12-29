#!/usr/bin/env python3
"""Who reviewed each real-run record, and may a tool be called `real_binary_checked`?

A tool may carry the level `real_binary_checked` in config/tool_capabilities.tsv only when all of this holds (docs/TOOL_COVERAGE.md):

  1. a record of a real run is committed under test/real_tools/records/ (a JSON file whose tool_id is the tool),
  2. the NEWEST such record passed (an older pass does not cover a newer failure),
  3. test/real_tools/records/REVIEWS.tsv has a row for the tool that names who reviewed it and who approved it, with a date,
  4. that row is about the newest record (its record_observed is the date of that record), so a new run needs a new review.

  python python/real_record_review.py status
  python python/real_record_review.py record --tool genomad --reviewer "Name" --approver "Name" [--note "..."] [--workflow-run "local run"]

`record` is for a person who has read the record: it appends the row for the newest passing record and refuses when the newest record did not pass, when the
row already exists, or when a name is empty. It does not change the level: that stays a reviewed edit of config/tool_capabilities.tsv, which test_tool_validation_tiers
checks against this module. Standard library only.
"""
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "test" / "real_tools" / "records"
REVIEWS = RECORDS / "REVIEWS.tsv"
FIELDS = ["tool", "record_observed", "workflow_run", "reviewed_by", "approved_by", "approval_date", "note"]
NOT_RECORDED = "not yet recorded"


def read_reviews(path=REVIEWS):
    """[row dict] of REVIEWS.tsv; comment lines (#) and blank lines are skipped."""
    path = Path(path)
    if not path.is_file():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if line.strip() and not line.startswith("#")]
    return list(csv.DictReader(lines, delimiter="\t"))


def newest_record(tool, folder=RECORDS):
    """(observed date 'YYYY-MM-DD', file name, record) of the newest JSON record of `tool`, or None. Unreadable files are skipped here (release_gate reports them)."""
    found = []
    for path in sorted(Path(folder).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("tool_id") == tool:
                found.append((str(record["observed_at"]), path.name, record))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    if not found:
        return None
    found.sort(key=lambda item: item[0], reverse=True)
    observed, name, record = found[0]
    return observed[:10], name, record


def problems(tool, folder=RECORDS, reviews=None):
    """Why `tool` may not be called real_binary_checked; an empty list when it may."""
    reviews = read_reviews() if reviews is None else reviews
    newest = newest_record(tool, folder)
    if newest is None:
        return [f"{tool}: no committed real-run record (a JSON file with tool_id {tool}) under test/real_tools/records/"]
    observed, name, record = newest
    found = []
    if record.get("status") != "pass":
        found.append(f"{tool}: the newest record {name} is '{record.get('status')}', not 'pass'")
    rows = [r for r in reviews if r.get("tool") == tool]
    if not rows:
        found.append(f"{tool}: no row in REVIEWS.tsv (a person has to review {name})")
        return found
    about = [r for r in rows if (r.get("record_observed") or "").strip() == observed]
    if not about:
        found.append(f"{tool}: REVIEWS.tsv reviews a record of {', '.join(sorted((r.get('record_observed') or '?').strip() for r in rows))}, not the newest ({name}, {observed})")
        return found
    row = about[-1]
    for column in ("reviewed_by", "approved_by", "approval_date"):
        value = (row.get(column) or "").strip()
        if not value:
            found.append(f"{tool}: REVIEWS.tsv has no {column} for the record of {observed}")
    if (row.get("approved_by") or "").strip().lower().startswith(NOT_RECORDED):
        found.append(f"{tool}: REVIEWS.tsv has no named approver for the record of {observed}")
    return found


def status(folder=RECORDS, reviews=None):
    """[(tool, newest record file, observed, record status, review state)] for every tool that has a record."""
    reviews = read_reviews() if reviews is None else reviews
    tools = set()
    for path in Path(folder).glob("*.json"):
        try:
            tools.add(json.loads(path.read_text(encoding="utf-8"))["tool_id"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    rows = []
    for tool in sorted(tools):
        observed, name, record = newest_record(tool, folder)
        issues = problems(tool, folder, reviews)
        rows.append((tool, name, observed, record.get("status"), "reviewed" if not issues else issues[0].split(": ", 1)[1]))
    return rows


def add_review(tool, reviewer, approver, note="", workflow_run="local run", when=None, folder=RECORDS, path=REVIEWS):
    """Append the REVIEWS.tsv row for the newest passing record of `tool`; returns the row. Raises ValueError with the reason when it must not."""
    if not reviewer.strip() or not approver.strip():
        raise ValueError("a review needs the name of the reviewer and of the approver")
    newest = newest_record(tool, folder)
    if newest is None:
        raise ValueError(f"no committed record for {tool}")
    observed, name, record = newest
    if record.get("status") != "pass":
        raise ValueError(f"the newest record {name} is '{record.get('status')}': a failed run is not approved")
    if any((r.get("tool") == tool and (r.get("record_observed") or "").strip() == observed) for r in read_reviews(path)):
        raise ValueError(f"REVIEWS.tsv already has a row for {tool} and the record of {observed}")
    row = {"tool": tool, "record_observed": observed, "workflow_run": workflow_run, "reviewed_by": reviewer.strip(), "approved_by": approver.strip(),
           "approval_date": when or date.today().isoformat(), "note": note.strip()}
    text = Path(path).read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    if text and not text.endswith(newline):
        text += newline
    text += "\t".join(row[f] for f in FIELDS) + newline
    Path(path).write_bytes(text.encode("utf-8"))
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="every tool with a record: its newest record and whether a review covers it")
    rec = sub.add_parser("record", help="append the review row for a tool's newest passing record (a person has read it)")
    rec.add_argument("--tool", required=True)
    rec.add_argument("--reviewer", required=True)
    rec.add_argument("--approver", required=True)
    rec.add_argument("--note", default="")
    rec.add_argument("--workflow-run", default="local run")
    rec.add_argument("--date", help="approval date, YYYY-MM-DD (default: today)")
    args = parser.parse_args(argv)
    if args.command == "status":
        print("%-16s %-34s %-10s %-6s %s" % ("tool", "newest record", "observed", "run", "review"))
        for tool, name, observed, run, state in status():
            print("%-16s %-34s %-10s %-6s %s" % (tool, name, observed, run, state))
        return 0
    try:
        row = add_review(args.tool, args.reviewer, args.approver, args.note, args.workflow_run, args.date)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print("recorded: " + "\t".join(row[f] for f in FIELDS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
