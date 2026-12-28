#!/usr/bin/env python3
"""Release aggregate scores from a hidden-truth run, enforcing the rules of a blind round.

The steward scores a submitted tool against the hidden truth with the normal pipeline, giving a
`scores.tsv`. Before anything leaves, this checks and then releases only aggregates:

  1. the access log's hash chain is intact (holdout_governance log-verify)
  2. the tool's version matches the one frozen for the round (--freeze: tool, version)
  3. the tool has not used up its submissions in this round (--max-submissions, counted from
     the log's `submit` entries for this round and tool; a refused request is not counted)
  4. at least --min-isolates isolates were scored, so one isolate's truth cannot be read off
  5. the released table carries no sample names or per-sample rows, and passes the canary
     leak check (--canary)

Only then is `release.tsv` written (per metric: isolates, mean, rounded to 3 places) and a
`submit` entry added to the log. Any failed check writes nothing, logs a `refused` entry with the
reason and exits 1. This enforces the rules a tool can: one frozen version, a submission cap,
aggregate-only feedback. It does not stop someone tuning on repeated rounds by other means, and
the private re-test on a fresh slice remains the steward's procedure (docs/HOLDOUT_OPERATION.md).
Standard library only.
"""
import argparse
import csv
import os
import sys
import tempfile

import holdout_governance as hg

ID_COLUMNS = ("sample", "tool", "analysis_track")


def number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def aggregate(rows, tool):
    mine = [r for r in rows if r.get("tool") == tool]
    metrics = []
    for r in mine:
        for c, v in r.items():
            if c not in ID_COLUMNS and c not in metrics and number(v) is not None:
                metrics.append(c)
    out = []
    for m in metrics:
        values = [number(r.get(m)) for r in mine if number(r.get(m)) is not None]
        out.append({"tool": tool, "metric": m, "isolates": len(values), "mean": f"{sum(values) / len(values):.3f}"})
    return mine, out


def used(entries, round_id, tool):
    tag = f"{round_id}:{tool}"
    return sum(1 for e in entries if e.get("action") == "submit" and e.get("purpose") == tag)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", required=True, help="scores.tsv from the hidden-truth run (steward only)")
    ap.add_argument("--log", required=True, help="the access log (holdout_governance)")
    ap.add_argument("--round", required=True, dest="round_id")
    ap.add_argument("--holdout", required=True)
    ap.add_argument("--tool", required=True)
    ap.add_argument("--tool-version", required=True)
    ap.add_argument("--submitter", required=True)
    ap.add_argument("--freeze", required=True, help="TSV: tool, version frozen for this round")
    ap.add_argument("--max-submissions", type=int, default=3)
    ap.add_argument("--min-isolates", type=int, default=5)
    ap.add_argument("--canary", help="canary names or sequences that must not appear in the release")
    ap.add_argument("--out", required=True, help="release.tsv")
    args = ap.parse_args(argv)

    def refuse(reason):
        hg.log_add(args.log, args.submitter, "refused", args.holdout, f"{args.round_id}:{args.tool}: {reason}")
        print(f"REFUSED: {reason}", file=sys.stderr)
        return 1

    ok, message = hg.log_verify(args.log)
    if not ok:
        print(f"REFUSED: access log is broken ({message}); nothing logged", file=sys.stderr)
        return 1
    with open(args.freeze, newline="", encoding="utf-8") as handle:
        frozen = {r["tool"]: r["version"] for r in csv.DictReader(handle, delimiter="\t")}
    if frozen.get(args.tool) != args.tool_version:
        return refuse(f"version {args.tool_version!r} is not the frozen version {frozen.get(args.tool)!r}")
    if used(hg.read_log(args.log), args.round_id, args.tool) >= args.max_submissions:
        return refuse(f"submission cap of {args.max_submissions} reached for this round")
    with open(args.scores, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    mine, table = aggregate(rows, args.tool)
    isolates = len({r.get("sample") for r in mine})
    if isolates < args.min_isolates:
        return refuse(f"only {isolates} isolates scored; at least {args.min_isolates} are needed before a mean can be released")
    with tempfile.TemporaryDirectory() as tmp:
        staging = os.path.join(tmp, "release.tsv")
        with open(staging, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=("tool", "metric", "isolates", "mean"), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
        if args.canary:
            with open(args.canary, encoding="utf-8") as handle:
                hits = hg.leak_check(handle.read(), [staging])
            if hits:
                return refuse(f"the release contains a canary token ({hits[0][1]})")
        with open(staging, encoding="utf-8") as src, open(args.out, "w", encoding="utf-8", newline="\n") as dst:
            dst.write(src.read())
    hg.log_add(args.log, args.submitter, "submit", args.holdout, f"{args.round_id}:{args.tool}")
    print(f"released {len(table)} aggregate metrics for {args.tool} over {isolates} isolates")
    return 0


if __name__ == "__main__":
    sys.exit(main())
