#!/usr/bin/env python3
"""May a release be published? Each release-supported tool (decision release_supported_tools) needs:

  * a committed real-run record that passed, is recent enough (real_record_max_age_days) and names its tool version, fixture and environment;
  * pinned SHA-256 identities for the databases it downloads (config/download_checksums.tsv).

A missing item blocks the release unless config/release_waivers.tsv holds an unexpired waiver for that tool and check, naming who approved it.
Waivers are shown, never silent. Adapter fixture tests are not evidence here. The gate reads committed files only; it downloads nothing.
"""
import argparse
import csv
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_policy  # noqa: E402
import require_pinned_real_tool_inputs as pins  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "test" / "real_tools" / "records"
WAIVERS = ROOT / "config" / "release_waivers.tsv"
WAIVER_COLUMNS = ["tool", "check", "reason", "approved_by", "expires"]
CHECKS = ("real_run", "database_pin")
MAX_WAIVER_DAYS = 90
SHA = re.compile(r"^[0-9a-f]{64}$")


def load_waivers(path, today):
    """({(tool, check): row} in force, [problems of the waiver file])."""
    path = Path(path)
    if not path.is_file():
        return {}, []
    lines = [x for x in path.read_text(encoding="utf-8-sig").splitlines() if x.strip() and not x.startswith("#")]
    reader = csv.DictReader(lines, delimiter="\t")
    if reader.fieldnames != WAIVER_COLUMNS:
        return {}, [f"{path.name}: columns must be {', '.join(WAIVER_COLUMNS)}"]
    active, problems = {}, []
    for row in reader:
        label = f"waiver {row.get('tool')}/{row.get('check')}"
        if None in row.values() or not all(str(v).strip() for v in row.values()) or row["check"] not in CHECKS:
            problems.append(f"{label}: every column is required and check is one of {', '.join(CHECKS)}")
            continue
        try:
            expires = date.fromisoformat(row["expires"])
        except ValueError:
            problems.append(f"{label}: expires must be YYYY-MM-DD")
            continue
        if (expires - today).days > MAX_WAIVER_DAYS:
            problems.append(f"{label}: a waiver lasts at most {MAX_WAIVER_DAYS} days")
        elif expires >= today:
            active[(row["tool"], row["check"])] = row
    return active, problems


def record_problems(record):
    """What makes a committed record unusable as evidence."""
    found = []
    if record.get("schema_version") != "1.0" or record.get("evidence_type") != "real_tool_run":
        found.append("not a real_tool_run record of schema 1.0")
    if record.get("validation_tier") != "real_tool_run_passed" or record.get("status") != "pass" or record.get("tool_exit") != 0 or record.get("adapter_exit") != 0:
        found.append("the run did not pass")
    if str(record.get("tool_version") or "unreported") == "unreported":
        found.append("no tool version")
    if not SHA.fullmatch(str((record.get("fixture") or {}).get("assembly_sha256") or "")):
        found.append("no fixture digest")
    runtime = record.get("runtime") or {}
    if not (runtime.get("explicit_environment_lock_sha256") or runtime.get("container_digest")):
        found.append("no environment lock or container digest")
    if not record.get("adapter_outputs"):
        found.append("no adapter output digest")
    return found


def newest_records(folder):
    """({tool: [(observed time, file name, record)] newest first}, [unreadable files])."""
    by_tool, bad = {}, []
    for path in sorted(Path(folder).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            observed = datetime.fromisoformat(record["observed_at"].replace("Z", "+00:00"))
            if observed.tzinfo is None:
                raise ValueError("observed_at has no timezone")
            by_tool.setdefault(record["tool_id"], []).append((observed, path.name, record))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            bad.append(f"{path.name}: unreadable record: {exc}")
    for entries in by_tool.values():
        entries.sort(key=lambda e: e[0], reverse=True)
    return by_tool, bad


def evaluate(records=None, waivers=None, checksums=None, policy=None, now=None):
    now = now or datetime.now(timezone.utc)
    rows = benchmark_policy.load(policy)
    tools = [t.strip() for t in rows["release_supported_tools"]["value"].split(",")]
    max_age = int(rows["real_record_max_age_days"]["value"])
    by_tool, blockers = newest_records(records or RECORDS)
    active, waiver_problems = load_waivers(waivers or WAIVERS, now.date())
    blockers += waiver_problems
    results, waived = [], []
    for tool in tools:
        entry = {"tool": tool, "real_run": "", "database_pin": ""}
        found = by_tool.get(tool)
        problem = None
        if not found:
            problem = "no committed real-run record"
        else:
            observed, name, record = found[0]          # the newest run decides: an older pass does not cover a newer failure
            issues = record_problems(record)
            age = (now - observed).days
            if issues:
                problem = f"newest record {name}: " + "; ".join(issues)
            elif age > max_age:
                problem = f"newest record {name} is {age} days old (limit {max_age})"
            elif observed > now and (observed - now).days > 1:
                problem = f"record {name} is dated in the future"
            else:
                entry["real_run"] = f"passed: {record['tool_version']} on {observed.date()} ({name})"
        pin_problems = pins.problems([tool], checksums)
        for check, issue in (("real_run", problem), ("database_pin", "; ".join(pin_problems) or None)):
            if not issue:
                entry[check] = entry[check] or "pinned or not needed"
            elif (tool, check) in active:
                w = active[(tool, check)]
                entry[check] = f"WAIVED until {w['expires']} by {w['approved_by']}: {w['reason']} ({issue})"
                waived.append(f"{tool}/{check}")
            else:
                entry[check] = f"BLOCKED: {issue}"
                blockers.append(f"{tool}: {issue}")
        results.append(entry)
    return {"passed": not blockers, "evaluated_at": now.isoformat(timespec="seconds"), "tools": results, "blockers": blockers, "waived": waived}


def render(result):
    lines = ["Release gate: " + ("PASS" if result["passed"] else "BLOCKED")]
    for entry in result["tools"]:
        lines += [f"  {entry['tool']}", f"    real run     : {entry['real_run']}", f"    database pin : {entry['database_pin']}"]
    if result["waived"]:
        lines.append(f"Waived (visible in the release notes): {', '.join(result['waived'])}")
    if result["blockers"]:
        lines += ["Blockers:"] + [f"  - {item}" for item in result["blockers"]]
        lines += ["To clear them: run the 'Real tools' workflow, review its records and commit them under test/real_tools/records/;",
                  "pin each database SHA-256 in config/download_checksums.tsv from a download you verified."]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--records", type=Path)
    parser.add_argument("--waivers", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = evaluate(args.records, args.waivers)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: the release gate cannot be evaluated, so it is blocked: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if args.json else render(result))
    return 0 if result["passed"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
