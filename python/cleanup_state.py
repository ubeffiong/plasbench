#!/usr/bin/env python3
"""What `plasbench clean` left behind, readable from the pipeline's bash scripts (standard library only; Python 3.9 compatible).

`plasbench clean` (plasbench/cleanup.py) writes one small record per isolate, `DATA_DIR/<sample>/.plasbench_cleaned.json` (the "tombstone"): which categories of files were
removed on purpose, how many bytes, when. The pipeline must read that record so that a deliberately removed read file is not mistaken for a failed download:

  python3 -I python/cleanup_state.py status DATA_DIR/SAMPLE                       print the tombstone (exit 0), or "not cleaned" (exit 1)
  python3 -I python/cleanup_state.py needs-reads DATA_DIR/SAMPLE RESULTS_DIR [--tools a,b] [--force]
        exit 0  the reads were removed on purpose AND this isolate's downstream results are complete (and every tool in --tools has finished for it): stage 1 must NOT download
                them again, stage 3 must reuse the finished assembly, stage 4 must reuse finished tools
        exit 1  anything else: the normal pipeline decides (download, assemble, run) exactly as before
  python3 -I python/cleanup_state.py reads-removed DATA_DIR/SAMPLE                exit 0 when the tombstone says read files (raw or trimmed) were removed
  python3 -I python/cleanup_state.py clear DATA_DIR/SAMPLE [--what reads|all]     the reads are on disk again (re-fetched): forget the read categories (or the whole record)

`isolate_complete` is also what `plasbench clean` uses to decide whether an isolate may be cleaned, so the two can never disagree.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time

TOMBSTONE = ".plasbench_cleaned.json"
SCHEMA = 1
READ_CATEGORIES = ("raw_reads", "trimmed_reads", "long_reads")
# Statuses a tool row can end in. Anything else (running, started, pending, queued, ...) means the isolate is not finished.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plasbench_common import TOOL_DONE_STATES  # noqa: E402

FINAL_TOOL_STATUS = {"completed", "reused", "failed", "skipped", "infrastructure_failure", "timeout", "timed_out", "oom", "error", "rejected", "not_applicable", "unavailable"}


def _rows(path):
    """Rows of a TSV as dicts; [] when the file is missing or unreadable. A quoted-field-free format, read with the csv module for safety."""
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as handle:
            reader = csv.reader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)
            header = None
            for row in reader:
                if not row or row[0].startswith("#"):
                    continue
                if header is None:
                    header = [h.strip() for h in row]
                    continue
                yield dict(zip(header, row))
    except OSError:
        return


def load_tables(results_dir):
    """{'scored': {sample: {tool}}, 'status': {sample: {tool: status}}, 'assembly': {sample: status}, 'download': {sample: status}, 'known': {sample}} from the stage tables."""
    results_dir = str(results_dir)
    scored, status, assembly, download = {}, {}, {}, {}
    for row in _rows(os.path.join(results_dir, "scores.tsv")):
        s, t = (row.get("sample") or "").strip(), (row.get("tool") or "").strip()
        if s and t:
            scored.setdefault(s, set()).add(t)
    for row in _rows(os.path.join(results_dir, "tool_status.tsv")):
        s, t = (row.get("sample") or "").strip(), (row.get("tool") or "").strip()
        if s and t:
            status.setdefault(s, {})[t] = (row.get("status") or "").strip().lower()
    for name, target in (("assembly_status.tsv", assembly), ("download_status.tsv", download)):
        # These two have no header row in the shards a stage concatenates, so read them as sample<TAB>status.
        try:
            with open(os.path.join(results_dir, name), "r", encoding="utf-8-sig", errors="replace") as handle:
                for line in handle:
                    parts = line.rstrip("\r\n").split("\t")
                    if len(parts) >= 2 and parts[0] and parts[0] not in ("sample", "sample_id"):
                        target[parts[0]] = parts[1].strip().lower()
        except OSError:
            pass
    sheet = os.path.join(results_dir, "samples.tsv")
    known = set(scored) | set(status) | set(assembly) | set(download)
    for row in _rows(sheet):
        s = (row.get("sample_id") or row.get("sample") or "").strip()
        if s:
            known.add(s)
    return {"scored": scored, "status": status, "assembly": assembly, "download": download, "known": known}


def isolate_complete(sample, tables, results_dir=None, data_dir=None, tools=None):
    """(True, "") when the isolate's results are final, else (False, reason).

    Final means: the isolate has tool rows (or score rows); no tool row is still running/pending; every tool that COMPLETED has a score row (or, for an isolate with no truth table,
    its prediction file); and, when `tools` is given, each of those tools has a final row for this isolate. An isolate whose every tool failed or was skipped has nothing scored and
    is NOT complete: its reads may be needed to try again."""
    status = tables["status"].get(sample, {})
    scored = tables["scored"].get(sample, set())
    if not status and not scored:
        return False, "no results recorded for this isolate yet"
    for tool, state in status.items():
        if state not in FINAL_TOOL_STATUS:
            return False, f"{tool} is not finished (status '{state or 'empty'}')"
    has_truth = bool(data_dir and os.path.isfile(os.path.join(str(data_dir), sample, "truth.tsv")))
    completed = [t for t, st in status.items() if st in TOOL_DONE_STATES]
    for tool in completed:
        if tool in scored:
            continue
        pred = os.path.join(str(results_dir or ""), sample, f"pred_{tool}.plasmid.fasta")
        if not has_truth and results_dir and os.path.isfile(pred):
            continue
        return False, f"{tool} completed but has no score row"
    if not completed and not scored:
        return False, "no tool completed for this isolate"
    for tool in tools or ():
        if tool in scored or status.get(tool) in TOOL_DONE_STATES:
            continue
        if tool not in status:
            return False, f"{tool} has not been run for this isolate"
        return False, f"{tool} did not finish for this isolate; it may need the reads again"
    return True, ""


def tombstone_path(sample_dir):
    return os.path.join(str(sample_dir), TOMBSTONE)


def read_tombstone(sample_dir):
    """The tombstone dict, or None when there is none or it cannot be read."""
    try:
        with open(tombstone_path(sample_dir), "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_tombstone(sample_dir, record):
    """Atomically (temp file in the same folder, then rename)."""
    path = tombstone_path(sample_dir)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        try:
            os.fsync(handle.fileno())
        except OSError:
            pass
    os.replace(tmp, path)


def reads_removed(sample_dir):
    record = read_tombstone(sample_dir)
    if not record:
        return False
    cats = record.get("categories") or {}
    return any(c in cats for c in READ_CATEGORIES)


def needs_reads(sample_dir, results_dir, tools=None, force=False):
    """(reads_needed, why). reads_needed False means: leave the missing reads alone."""
    if force or os.environ.get("FORCE_RERUN_TOOLS") == "1" or os.environ.get("CLEANUP_REFETCH_READS") == "1":
        return True, "a re-run was asked for (FORCE_RERUN_TOOLS / --force)"
    if not reads_removed(sample_dir):
        return True, "reads were not removed by plasbench clean"
    sample = os.path.basename(os.path.normpath(str(sample_dir)))
    data_dir = os.path.dirname(os.path.normpath(str(sample_dir)))
    tables = load_tables(results_dir)
    new = [t for t in tools or () if t not in tables["status"].get(sample, {}) and t not in tables["scored"].get(sample, set())]
    if new:
        return True, f"{', '.join(new)} has not been run for this isolate"
    ok, why = isolate_complete(sample, tables, results_dir, data_dir)
    if not ok:
        return True, why
    return False, "reads were removed on purpose and the results are complete"


def clear(sample_dir, what="all"):
    """Forget the tombstone (what='all') or only its read categories. Returns True when something changed."""
    record = read_tombstone(sample_dir)
    if not record:
        return False
    if what == "all":
        try:
            os.remove(tombstone_path(sample_dir))
        except OSError:
            return False
        return True
    cats = record.get("categories") or {}
    changed = False
    for name in READ_CATEGORIES:
        if name in cats:
            del cats[name]
            changed = True
    record["categories"] = cats
    record["removed"] = [r for r in record.get("removed", []) if r.get("category") not in READ_CATEGORIES]
    record["reads_refetched"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    if not cats:
        try:
            os.remove(tombstone_path(sample_dir))
        except OSError:
            return False
        return True
    write_tombstone(sample_dir, record)
    return changed


def _status_text(sample_dir):
    record = read_tombstone(sample_dir)
    if not record:
        return None
    lines = [f"{record.get('sample', os.path.basename(os.path.normpath(sample_dir)))}: cleaned by plasbench {record.get('version', '?')} on {record.get('last_cleaned', '?')} "
             f"({record.get('status', 'done')}, {record.get('runs', 1)} run(s))"]
    for name, info in sorted((record.get("categories") or {}).items()):
        lines.append(f"  {name}: {info.get('files', 0)} file(s), {info.get('bytes', 0)} bytes removed")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("status")
    st.add_argument("sample_dir")
    nr = sub.add_parser("needs-reads")
    nr.add_argument("sample_dir")
    nr.add_argument("results_dir")
    nr.add_argument("--tools", default="", help="comma-separated tools this run enables; one that has not finished for the isolate means the reads are needed")
    nr.add_argument("--force", action="store_true")
    nr.add_argument("--quiet", action="store_true")
    rr = sub.add_parser("reads-removed")
    rr.add_argument("sample_dir")
    cl = sub.add_parser("clear")
    cl.add_argument("sample_dir")
    cl.add_argument("--what", choices=("reads", "all"), default="all")
    args = ap.parse_args(argv)
    if args.cmd == "status":
        text = _status_text(args.sample_dir)
        print(text if text else "not cleaned")
        return 0 if text else 1
    if args.cmd == "needs-reads":
        tools = [t.strip() for t in args.tools.split(",") if t.strip()]
        needed, why = needs_reads(args.sample_dir, args.results_dir, tools, args.force)
        if not args.quiet:
            print(("reads needed: " if needed else "reads not needed: ") + why)
        return 1 if needed else 0
    if args.cmd == "reads-removed":
        return 0 if reads_removed(args.sample_dir) else 1
    if args.cmd == "clear":
        clear(args.sample_dir, args.what)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
