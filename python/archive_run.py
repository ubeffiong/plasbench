#!/usr/bin/env python3
"""
archive_run.py -- keep everything a finished run's scores rest on, and let someone else rebuild them.

  create   copy the score tables, the sample sheet, the manifest, and for every scored isolate its truth table and each
           tool's prediction, bins and alignments into one folder with a SHA-256 manifest
  verify   check every file of such a folder against its manifest
  rebuild  verify, then re-score every isolate and tool from the archived alignments and compare with the archived
           scores.tsv. Needs only Python: no tool, aligner, database or download.

What a successful rebuild shows: the published scores follow from the archived predictions, alignments and truth under
this version of the scorers. It does NOT show that the predictions or alignments can be regenerated from reads, that the
truth is correct, or that the person rebuilding is independent. Record who rebuilt, where and when separately.

Usage:
  python python/archive_run.py create  --results-dir results --data-dir data --sample-sheet samples.tsv --out run-archive
  python python/archive_run.py verify  run-archive
  python python/archive_run.py rebuild run-archive --report rebuild_report.tsv

Exit codes: 0 everything present and matching; 2 wrong use or unreadable archive; 3 something missing or different.
Standard library only.
"""

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = "ARCHIVE_MANIFEST.json"
RUN_FILES = ("scores.tsv", "tool_status.tsv", "tool_outcomes.tsv", "score_failures.tsv", "run_manifest.json", "assembly_status.tsv",
             "download_status.tsv", "resource_profile.tsv")
SAMPLE_TRUTH = ("truth.tsv", "truth.scored.tsv", "contig_labels.tsv", "plasmid_assembly_coverage.tsv", "downloads.sha256")
TOOL_FILES = ("pred_{tool}.plasmid.fasta", "pred_{tool}.bins.tsv", "{tool}.pred_vs_ref.paf", "{tool}.pred_vs_ref.all.paf")
FILTERS = (("--min-alignment-length", "MIN_ALIGNMENT_LENGTH", "200"), ("--min-alignment-identity", "MIN_ALIGNMENT_IDENTITY", "0.90"),
           ("--min-alignment-mapq", "MIN_ALIGNMENT_MAPQ", "20"), ("--min-alignment-query-coverage", "MIN_ALIGNMENT_QUERY_COVERAGE", "0.20"))
BASE_COLUMNS = ("true_plasmid_bp", "TP_bp", "FP_bp", "FN_bp", "precision", "recall", "f1")
BIN_COLUMNS = ("bin_f1", "lw_bin_precision", "lw_bin_recall", "lw_bin_f1", "cprr_plasmids", "cprr_correct_without_identity")
REPORT_FIELDS = ["sample", "tool", "outcome", "detail"]


def digest(path):
    value = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            value.update(block)
    return value.hexdigest()


def rows_of(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="\t"))


def safe_name(name):
    """A sample or tool id that cannot leave the folder it is joined to."""
    if not name or name in (".", "..") or "/" in name or "\\" in name or "\0" in name:
        raise SystemExit(f"ERROR: unsafe sample or tool name in the score table: {name!r}")
    return name


def create(args):
    results, data, out = Path(args.results_dir), Path(args.data_dir), Path(args.out)
    scores = results / "scores.tsv"
    if not scores.is_file():
        raise SystemExit(f"ERROR: {scores} not found")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"ERROR: {out} exists and is not empty; nothing was changed")
    out.mkdir(parents=True, exist_ok=True)
    files, missing = {}, []

    def keep(source, relative):
        target = out / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        files[relative] = {"bytes": target.stat().st_size, "sha256": digest(target)}

    for name in RUN_FILES:
        if (results / name).is_file():
            keep(results / name, f"results/{name}")
    for path in sorted(results.glob("benchmark.*")):
        if path.is_file() and path.suffix in (".tsv", ".json", ".md"):
            keep(path, f"results/{path.name}")
    if args.sample_sheet:
        keep(Path(args.sample_sheet), "results/samples.tsv")
    for name in ("prereg.tsv", "prereg.lock.json", "prereg_decisions.tsv", "tool_capabilities.tsv", "tool_database_releases.tsv",
                 "research_hypotheses.tsv", "tool_config_provenance.tsv"):
        if (HERE.parent / "config" / name).is_file():
            keep(HERE.parent / "config" / name, f"config/{name}")
    pairs = sorted({(safe_name(r["sample"]), safe_name(r["tool"])) for r in rows_of(scores)})
    for sample in sorted({s for s, _ in pairs}):
        for name in SAMPLE_TRUTH:
            source = next((p for p in (data / sample / name, results / sample / name) if p.is_file()), None)
            if source:
                keep(source, f"samples/{sample}/{name}")
        if f"samples/{sample}/truth.tsv" not in files:
            missing.append(f"{sample}: truth.tsv")
    for sample, tool in pairs:
        for pattern in TOOL_FILES:
            name = pattern.format(tool=tool)
            if (results / sample / name).is_file():
                keep(results / sample / name, f"samples/{sample}/{name}")
            elif not name.endswith((".bins.tsv", ".all.paf")):
                missing.append(f"{sample}: {name}")
    manifest = {"format": 1, "created_utc": datetime.now(timezone.utc).isoformat(), "scored_pairs": len(pairs),
                "missing": missing, "files": files}
    (out / MANIFEST).write_bytes((json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    print(f"[archive_run] {len(files)} file(s), {sum(f['bytes'] for f in files.values())} bytes -> {out}")
    if missing:
        print(f"[archive_run] INCOMPLETE: {len(missing)} file(s) needed for a rebuild are missing, for example: " + "; ".join(missing[:5]))
        return 3
    return 0


def read_manifest(folder):
    try:
        manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        assert isinstance(manifest["files"], dict)
    except (OSError, ValueError, KeyError, AssertionError) as exc:
        raise SystemExit(f"ERROR: {folder} is not a readable run archive ({exc})")
    return manifest


def check_files(folder, manifest):
    problems, root = [], folder.resolve()
    for relative, record in sorted(manifest["files"].items()):
        path = (folder / relative).resolve()
        if root not in path.parents:
            problems.append(f"{relative}: path leaves the archive")
        elif not path.is_file():
            problems.append(f"{relative}: missing")
        elif path.stat().st_size != record.get("bytes") or digest(path) != record.get("sha256"):
            problems.append(f"{relative}: differs from the manifest")
    return problems


def verify(args):
    folder = Path(args.archive)
    manifest = read_manifest(folder)
    problems = check_files(folder, manifest) + [f"never archived: {item}" for item in manifest.get("missing", [])]
    for problem in problems[:50]:
        print("  " + problem)
    print(f"[archive_run] {'FAILED' if problems else 'OK'}: {len(manifest['files'])} file(s) listed, {len(problems)} problem(s)")
    return 3 if problems else 0


def run_settings(folder):
    try:
        return json.loads((folder / "results" / "run_manifest.json").read_text(encoding="utf-8")).get("settings") or {}
    except (OSError, ValueError):
        return {}


def differences(old, new, columns):
    return [f"{c}: archived {old[c]!r}, rebuilt {new.get(c)!r}" for c in columns if c in old and old[c] != "" and old[c] != new.get(c)]


def rebuild(args):
    folder = Path(args.archive)
    manifest = read_manifest(folder)
    broken = check_files(folder, manifest)
    if broken:
        print(f"[archive_run] not rebuilt: {len(broken)} file(s) fail verification, for example {broken[0]}")
        return 3
    settings = run_settings(folder)
    filters, assumed = [], []
    for option, key, default in FILTERS:
        if not settings.get(key):
            assumed.append(key)
        filters += [option, str(settings.get(key) or default)]
    if assumed:
        print("[archive_run] the run manifest does not record " + ", ".join(assumed) + "; the pre-registered defaults are used")
    evidence = (settings.get("TRUTH_LABEL_SCHEME") or "ncbi") == "evidence"
    report = []
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        for index, row in enumerate(rows_of(folder / "results" / "scores.tsv")):
            sample, tool = safe_name(row["sample"]), safe_name(row["tool"])
            base = folder / "samples" / sample
            truth = base / ("truth.scored.tsv" if evidence and (base / "truth.scored.tsv").is_file() else "truth.tsv")
            pred, paf = base / f"pred_{tool}.plasmid.fasta", base / f"{tool}.pred_vs_ref.paf"
            if not (truth.is_file() and pred.is_file() and paf.is_file()):
                report.append({"sample": sample, "tool": tool, "outcome": "not_rebuildable", "detail": "truth, prediction or alignment not archived"})
                continue
            common = ["--truth", str(truth), "--paf", str(paf), "--pred-fasta", str(pred), *filters]
            output = work / f"{index}.scores.tsv"
            done = subprocess.run([sys.executable, str(HERE / "score_plasmids.py"), *common, "--sample", sample, "--tool", tool,
                                   "--analysis-track", row.get("analysis_track") or "short_read", "--out", str(output)],
                                  capture_output=True, text=True)
            if done.returncode:
                report.append({"sample": sample, "tool": tool, "outcome": "error", "detail": done.stderr.strip()[-300:]})
                continue
            found = differences(row, rows_of(output)[-1], BASE_COLUMNS)
            bins = base / f"pred_{tool}.bins.tsv"
            if row.get("lw_bin_f1") and bins.is_file():
                summary = work / f"{index}.bins.tsv"
                done = subprocess.run([sys.executable, str(HERE / "score_bins.py"), *common, "--bins", str(bins),
                                       "--out", str(work / f"{index}.matches.tsv"), "--summary", str(summary)], capture_output=True, text=True)
                if done.returncode:
                    report.append({"sample": sample, "tool": tool, "outcome": "error", "detail": done.stderr.strip()[-300:]})
                    continue
                found += differences(row, rows_of(summary)[-1], BIN_COLUMNS)
            report.append({"sample": sample, "tool": tool, "outcome": "different" if found else "reproduced", "detail": "; ".join(found)})
    if args.report:
        with open(args.report, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=REPORT_FIELDS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(report)
    counts = {name: sum(r["outcome"] == name for r in report) for name in ("reproduced", "different", "not_rebuildable", "error")}
    print("[archive_run] " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    return 0 if report and counts["reproduced"] == len(report) else 3


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    maker = sub.add_parser("create", help="archive a finished run")
    maker.add_argument("--results-dir", required=True)
    maker.add_argument("--data-dir", required=True)
    maker.add_argument("--sample-sheet")
    maker.add_argument("--out", required=True)
    maker.set_defaults(handler=create)
    checker = sub.add_parser("verify", help="check an archive against its manifest")
    checker.add_argument("archive")
    checker.set_defaults(handler=verify)
    again = sub.add_parser("rebuild", help="re-score an archive and compare")
    again.add_argument("archive")
    again.add_argument("--report")
    again.set_defaults(handler=rebuild)
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
