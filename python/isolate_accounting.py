#!/usr/bin/env python3
"""
isolate_accounting.py -- did every isolate of the sample sheet get through the run?

For each isolate of the sheet and each per-isolate stage that ran (1 download, 3 assembly, 4 tools, 5 scoring) it reads that stage's status table and records
where the isolate stopped, and why. An isolate a stage did not record at all is a drop too: a loop that ends early leaves no row, and "complete" would hide it.

  python3 python/isolate_accounting.py --sheet samples.tsv --results-dir results --stages "0 1 2 3 4 5 6"

Writes <results>/isolate_accounting.tsv (sample, outcome, stage, reason) and prints the number of isolates that did not get through. A table a stage never
wrote is not judged. Reads files only; standard library only.
"""
import argparse
import csv
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plasbench_common import TOOL_DONE_STATES, read_tsv_rows, reference_expected  # noqa: E402

FIELDS = ["sample", "outcome", "stage", "reason", "reference_status"]


def table(path):
    return read_tsv_rows(path, comments=False) if os.path.isfile(path) else None


def sheet_rows(path):
    return [row for row in read_tsv_rows(path) if (row.get("sample_id") or "").strip()]


def by_sample(rows):
    found = {}
    for row in rows or []:
        found.setdefault((row.get("sample") or "").strip(), []).append(row)
    return found


def judge(row, stages, tables):
    """(outcome, stage, reason) of one sheet row: 'through', or 'dropped' at the first stage that lost it."""
    sample = row["sample_id"].strip()
    for stage, name, good in (("1", "download", ("ok",)), ("3", "assembly", TOOL_DONE_STATES)):
        if stage in stages and tables[name] is not None:
            found = tables[name].get(sample)
            if not found:
                return "dropped", name, f"no {name} status was recorded for it"
            if found[-1].get("status") not in good:
                return "dropped", name, f"{found[-1].get('status')}: {found[-1].get('reason') or 'no reason recorded'}"
    completed = set()
    if "4" in stages and tables["tools"] is not None:
        found = tables["tools"].get(sample)
        if not found:
            return "dropped", "tools", "no tool status was recorded for it"
        completed = {r.get("tool") for r in found if r.get("status") in TOOL_DONE_STATES}
        if not completed:
            return "dropped", "tools", "no tool completed on it: " + "; ".join(sorted({r.get("reason") or r.get("status") or "" for r in found}))[:300]
    has_truth = reference_expected(row)
    if "5" in stages and has_truth and completed and tables["scores"] is not None:
        if sample not in tables["scores"] and sample not in (tables["failures"] or {}):
            return "dropped", "scoring", "a tool completed but there is neither a score nor a recorded scoring failure"
        if sample not in tables["scores"]:
            return "dropped", "scoring", "scoring failed: " + "; ".join(sorted({r.get("reason") or "" for r in tables["failures"][sample]}))[:300]
    return "through", "", ""


UNREACHED = ("recorded no outcome", "did not reach this isolate")        # written by stages 1 and 3 for an isolate they never handled


def unreached(sheet, results_dir, stage):
    """The sheet isolates stage `stage` left without an outcome: no row, or a row saying it was never handled. A real failure (network, memory, a tool) is
    an outcome and is not listed: running the stage again would only repeat it. A table with no rows at all is not judged."""
    ids = [row["sample_id"].strip() for row in sheet_rows(sheet)]
    name = {"1": "download_status.tsv", "3": "assembly_status.tsv", "4": "tool_status.tsv", "5": "scores.tsv"}.get(stage)
    rows = table(os.path.join(results_dir, name)) if name else None
    if not rows:
        return []
    found = by_sample(rows)
    if stage in ("1", "3"):
        return [i for i in ids if i not in found or any(mark in (found[i][-1].get("reason") or "") for mark in UNREACHED)]
    if stage == "4":
        return [i for i in ids if i not in found]
    completed = {r.get("sample") for r in table(os.path.join(results_dir, "tool_status.tsv")) or [] if r.get("status") in TOOL_DONE_STATES}
    failures = by_sample(table(os.path.join(results_dir, "score_failures.tsv")))
    with_truth = {r["sample_id"].strip() for r in sheet_rows(sheet) if reference_expected(r)}
    return [i for i in ids if i in completed and i in with_truth and i not in found and i not in failures]


def reference_status(row, scored, data_dir=""):
    """not_provided = reads-only by design; missing = expected but neither a score nor reference.fna/truth.tsv in the data folder; available otherwise."""
    sample = row["sample_id"].strip()
    if sample in scored:
        return "available"
    folder = os.path.join(data_dir, sample) if data_dir else ""
    supplied = bool(folder) and any(os.path.isfile(os.path.join(folder, name)) for name in ("reference.fna", "truth.tsv"))
    if not reference_expected(row):
        return "available" if supplied else "not_provided"
    return "missing" if folder and not supplied else "available"


def account(sheet, results_dir, stages, data_dir=""):
    names = {"download": "download_status.tsv", "assembly": "assembly_status.tsv", "tools": "tool_status.tsv", "scores": "scores.tsv", "failures": "score_failures.tsv"}
    tables = {}
    for key, name in names.items():
        rows = table(os.path.join(results_dir, name))
        tables[key] = None if rows is None else by_sample(rows)
    scored = set(tables["scores"] or {})
    return [dict(zip(FIELDS, (row["sample_id"].strip(),) + judge(row, set(stages), tables) + (reference_status(row, scored, data_dir),))) for row in sheet_rows(sheet)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sheet", required=True)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--stages", default="1 3 4 5", help="the stages this run ran, space separated")
    parser.add_argument("--unreached", metavar="STAGE", help="print only the number of isolates this stage left without an outcome")
    parser.add_argument("--data-dir", default="", help="data folder, to tell a missing reference from one that was never expected")
    args = parser.parse_args(argv)
    if args.unreached:
        missing = unreached(args.sheet, args.results_dir, args.unreached)
        if missing:
            print(f"  without an outcome after stage {args.unreached}: {', '.join(missing[:10])}{' ...' if len(missing) > 10 else ''}", file=sys.stderr)
        print(len(missing))
        return 0
    if not {"1", "3", "4", "5"} & set(args.stages.split()):
        print(0)
        return 0
    rows = account(args.sheet, args.results_dir, args.stages.split(), args.data_dir)
    path = os.path.join(args.results_dir, "isolate_accounting.tsv")
    with open(path + ".tmp", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(path + ".tmp", path)
    dropped = [r for r in rows if r["outcome"] == "dropped"]
    for r in dropped[:10]:
        print(f"  {r['sample']}: stopped at {r['stage']}: {r['reason']}", file=sys.stderr)
    if len(dropped) > 10:
        print(f"  ... and {len(dropped) - 10} more (see {path})", file=sys.stderr)
    print(len(dropped))
    return 0


if __name__ == "__main__":
    sys.exit(main())
