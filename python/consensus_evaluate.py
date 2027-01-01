#!/usr/bin/env python3
"""
consensus_evaluate.py -- the evaluation of the fused (consensus) methods on a run that has already finished.

Does a fused method (consensus_k, consensus_k_rules, consensus_mob_gplas2) do better than the tools it is built from? This answers it from a finished results folder without running
any tool again. It works on a COPY, so the run it reads is never changed:

  1. copy the finished results folder to --out-dir;
  2. make each fused prediction for each isolate from the recorded outputs of the tools whose status is completed or reused (python/consensus_fuse.py), and record the run of each in
     tool_status.derived.tsv, a method that cannot apply as skipped with its reason;
  3. score them with the real stage 5 (scripts/05_score.sh), which keeps them out of scores.tsv (python/derived_arm.py split);
  4. check that the other tools' rows of scores.tsv are unchanged from the source run (the derived arm must change nothing else);
  5. write benchmark.derived_arm.tsv (the fused methods beside their parents, descriptive) and the tier tables (python/consensus_evidence.py).

Nothing here ranks or tests. How much a result may be read as a finding is set by docs/decisions/2026-12-28-inferential-claims.md; the table says "exploratory" below five isolates.

  python python/consensus_evaluate.py --source-results RESULTS --data-dir DATA --sample-sheet SHEET --out-dir OUT [--methods consensus_k,...] [--no-score]
"""
import argparse
import contextlib
import csv
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import consensus_evidence as ce      # noqa: E402
import consensus_fuse as fuse         # noqa: E402
import derived_arm as da              # noqa: E402

STATUS_FIELDS = ["sample", "tool", "status", "prediction_fasta", "reason", "runtime_seconds", "peak_rss_kb"]


def read_tsv(path):
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def samples_of(tool_status):
    seen = []
    for row in read_tsv(tool_status):
        if row["sample"] not in seen:
            seen.append(row["sample"])
    return seen


def fuse_all(out_dir, data_dir, samples, methods, min_families):
    """Make every fused prediction; return the status rows (completed, or skipped with the reason). A failure is a failed row, never a zero score."""
    rows = []
    tool_status = os.path.join(out_dir, "tool_status.tsv")
    for sample in samples:
        os.makedirs(os.path.join(out_dir, sample), exist_ok=True)
        for method in methods:
            prefix = os.path.join(out_dir, sample, f"pred_{method}")
            marker = os.path.join(out_dir, sample, f".{method}.complete")          # stage 5 scores a prediction only when stage 4 marked it complete
            for stale in (prefix + ".plasmid.fasta", prefix + ".bins.tsv", marker):
                if os.path.exists(stale):
                    os.remove(stale)
            argv = ["--tool", method, "--sample", sample, "--results-dir", out_dir, "--data-dir", data_dir, "--tool-status", tool_status, "--out-prefix", prefix,
                    "--min-families", str(min_families)]
            captured = io.StringIO()
            try:
                with contextlib.redirect_stdout(captured):
                    code = fuse.main(argv)
            except SystemExit as stop:      # argparse refusing a sample name or a path
                code = stop.code if isinstance(stop.code, int) and stop.code else 2
            except Exception as error:     # a broken input is a failed run of the method, not a missing row
                captured.write(f"{error}\n")
                code = 1
            lines = [x for x in captured.getvalue().splitlines() if x.strip()]
            said = (lines[-1] if lines else "").replace("[consensus_fuse] ", "")[:300]
            print(said)
            if code == 0:
                Path(marker).write_text("written by consensus_evaluate.py from the recorded outputs of the tools that completed\n", encoding="utf-8")
                rows.append({"sample": sample, "tool": method, "status": "completed", "prediction_fasta": prefix + ".plasmid.fasta", "reason": "derived arm from the other tools' outputs"})
            elif code == fuse.NOT_APPLICABLE:
                rows.append({"sample": sample, "tool": method, "status": "skipped", "prediction_fasta": "", "reason": f"not applicable: {said}"})
            else:
                rows.append({"sample": sample, "tool": method, "status": "failed", "prediction_fasta": "", "reason": f"failed: {said}"})
    return rows


def write_status(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=STATUS_FIELDS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in STATUS_FIELDS})


def score(out_dir, data_dir, sample_sheet):
    env = dict(os.environ, RESULTS_DIR=out_dir, DATA_DIR=data_dir, SAMPLE_SHEET=sample_sheet, PLASBENCH_KEEP_OTHER_ROWS="0")
    return subprocess.call(["bash", str(ROOT / "scripts" / "05_score.sh")], env=env, cwd=str(ROOT))


def unchanged(source, out_dir):
    """The rows of the tools that are not derived must be the same in the copy's scores.tsv as in the source run's, for the same keys."""
    key = lambda r: (r["sample"], r["tool"], r.get("analysis_track", ""))   # noqa: E731
    before = {key(r): r for r in read_tsv(os.path.join(source, "scores.tsv"))}
    after = {key(r): r for r in read_tsv(os.path.join(out_dir, "scores.tsv"))}
    differ = sorted(k for k in before if k in after and before[k] != after[k])
    missing = sorted(k for k in before if k not in after)
    extra = sorted(k for k in after if k not in before)
    return differ, missing, extra


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source-results", required=True, help="a finished results folder (read, never changed)")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--sample-sheet", required=True)
    parser.add_argument("--out-dir", required=True, help="where the copy and the evaluation are written; must not exist or be empty")
    parser.add_argument("--methods", default=",".join(sorted(fuse.VARIANTS)), help="comma-separated; default all three")
    parser.add_argument("--min-families", type=int, default=2)
    parser.add_argument("--no-score", action="store_true", help="make the fused predictions and the tier tables, but do not run stage 5")
    args = parser.parse_args(argv)
    source, out_dir = os.path.abspath(args.source_results), os.path.abspath(args.out_dir)
    if not os.path.isfile(os.path.join(source, "tool_status.tsv")):
        parser.error(f"{source} has no tool_status.tsv: it is not a finished run")
    if out_dir == source or out_dir.startswith(source + os.sep) or source.startswith(out_dir + os.sep):
        parser.error("--out-dir must be a different folder, outside the source results (a copy cannot be made inside itself)")
    if os.path.exists(out_dir) and os.listdir(out_dir):
        parser.error(f"{out_dir} is not empty; the evaluation never overwrites")
    methods = [m for m in args.methods.split(",") if m]
    unknown = sorted(set(methods) - set(fuse.VARIANTS))
    if unknown:
        parser.error(f"unknown method(s): {', '.join(unknown)}")
    shutil.copytree(source, out_dir, dirs_exist_ok=True)
    for leftover in ("scores.derived.tsv", "tool_status.derived.tsv", "benchmark.derived_arm.tsv"):
        if os.path.exists(os.path.join(out_dir, leftover)):
            os.remove(os.path.join(out_dir, leftover))
    samples = samples_of(os.path.join(out_dir, "tool_status.tsv"))
    rows = fuse_all(out_dir, args.data_dir, samples, methods, args.min_families)
    write_status(os.path.join(out_dir, "tool_status.derived.tsv"), rows)
    done = sum(r["status"] == "completed" for r in rows)
    print(f"[consensus_evaluate] {len(samples)} isolate(s), {len(methods)} method(s): {done} fused prediction(s), {sum(r['status'] == 'skipped' for r in rows)} skipped, "
          f"{sum(r['status'] == 'failed' for r in rows)} failed")
    ce.main(["--tool-status", os.path.join(out_dir, "tool_status.tsv"), "--results-dir", out_dir, "--data-dir", args.data_dir, "--out-prefix", os.path.join(out_dir, "benchmark")])
    if args.no_score:
        return 0
    if score(out_dir, args.data_dir, os.path.abspath(args.sample_sheet)) != 0:
        print("[consensus_evaluate] stage 5 failed; see its output above", file=sys.stderr)
        return 1
    differ, missing, extra = unchanged(source, out_dir)
    if differ or missing or extra:
        print(f"[consensus_evaluate] WARNING: scores.tsv differs from the source run: {len(differ)} changed, {len(missing)} missing, {len(extra)} new row(s). The cause may be a rescoring "
              "with a newer version of the code, not the derived arm; compare before reading anything into it.", file=sys.stderr)
    else:
        print("[consensus_evaluate] scores.tsv is identical to the source run's: the derived arm changed nothing else")
    da.summarise(out_dir, os.path.join(out_dir, "benchmark"))
    print(f"[consensus_evaluate] wrote {os.path.join(out_dir, 'benchmark.derived_arm.tsv')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
