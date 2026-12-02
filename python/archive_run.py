#!/usr/bin/env python3
"""
archive_run.py -- keep everything a finished run's scores rest on, and let someone else rebuild them.

  create   copy the score tables, the sample sheet, the manifest, and for every scored isolate its truth table and each
           tool's prediction, bins and alignments into one folder with a SHA-256 manifest. Records, inside that manifest, the
           alignment filters the scores were made with, the environment lock hash, the tool and database identities the run
           manifest recorded and the container digest when known. Prints the SHA-256 of the manifest itself and writes it to
           <archive>.manifest.sha256 beside the folder: that digest, kept somewhere the archive's editor cannot reach, is what
           makes the check mean anything.
  verify   check every file of such a folder against its manifest; fail on a file the manifest does not list, a listed file that
           is missing or edited, and a manifest that does not match --manifest-sha256. Says "anchored" only when that digest was
           given and matched; otherwise "self-consistent only".
  rebuild  verify, then re-score every isolate and tool from the archived alignments, compare EVERY column the scorers produce
           with the archived scores.tsv, and re-run the aggregation to compare the leaderboard and the statistics tables the
           archive carries. Needs only Python: no tool, aligner, database or download.

What a successful rebuild shows: the published scores follow from the archived predictions, alignments and truth under
this version of the scorers. It does NOT show that the predictions or alignments can be regenerated from reads, that the
truth is correct, or that the person rebuilding is independent. Columns written by other scorers (contig classification, best-match,
dissimilarity, scorable-truth ceilings) are not recomputed; the rebuild lists them. Without --manifest-sha256 an editor who rewrites
the files AND the manifest passes verify: that is what "self-consistent only" means. Record who rebuilt, where and when separately.

Usage:
  python python/archive_run.py create  --results-dir results --data-dir data --sample-sheet samples.tsv --out run-archive
  python python/archive_run.py verify  run-archive --manifest-sha256 <digest printed by create>
  python python/archive_run.py rebuild run-archive --manifest-sha256 <digest> --report rebuild_report.tsv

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
SAMPLE_TRUTH = ("truth.tsv", "truth.scored.tsv", "truth_amr.tsv", "truth_circular.tsv", "contig_labels.tsv", "plasmid_assembly_coverage.tsv",
                "downloads.sha256")
TOOL_FILES = ("pred_{tool}.plasmid.fasta", "pred_{tool}.bins.tsv", "{tool}.pred_vs_ref.paf", "{tool}.pred_vs_ref.all.paf")
FILTER_KEYS = (("--min-alignment-length", "MIN_ALIGNMENT_LENGTH"), ("--min-alignment-identity", "MIN_ALIGNMENT_IDENTITY"),
               ("--min-alignment-mapq", "MIN_ALIGNMENT_MAPQ"), ("--min-alignment-query-coverage", "MIN_ALIGNMENT_QUERY_COVERAGE"))
REGISTERED_FILTERS = {"MIN_ALIGNMENT_LENGTH": "200", "MIN_ALIGNMENT_IDENTITY": "0.90", "MIN_ALIGNMENT_MAPQ": "20", "MIN_ALIGNMENT_QUERY_COVERAGE": "0.20"}
NO_FILTERS = {"MIN_ALIGNMENT_LENGTH": "1", "MIN_ALIGNMENT_IDENTITY": "0.0", "MIN_ALIGNMENT_MAPQ": "0", "MIN_ALIGNMENT_QUERY_COVERAGE": "0.0"}
STATISTICS = ("benchmark.leaderboard.tsv", "benchmark.paired_comparisons.tsv", "benchmark.species.tsv")
REPORT_FIELDS = ["sample", "tool", "outcome", "detail"]
SKIP_COLUMNS = ("sample", "tool")
INFER_PAIRS = 6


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


def sidecar(folder):
    folder = Path(folder)
    return folder.parent / (folder.name + ".manifest.sha256")


def manifest_digest(folder):
    return digest(Path(folder) / MANIFEST)


def same(old, new):
    """Equal as text, or as numbers (a column rewritten as 1 instead of 1.0000 is the same value)."""
    if old == new:
        return True
    try:
        a, b = float(old), float(new)
    except (TypeError, ValueError):
        return False
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def differences(old, new, columns=None):
    """Every column present in both rows whose values differ."""
    names = columns if columns is not None else [c for c in old if c in new and c not in SKIP_COLUMNS]
    # A column the archived row leaves blank was not carried into scores.tsv by the run (for example the strict bin columns); it cannot be compared.
    return [f"{c}: archived {old.get(c, '')!r}, rebuilt {new.get(c, '')!r}" for c in names if c in old and c in new and old[c] != "" and not same(old[c], new[c])]


def filter_args(filters):
    out = []
    for option, key in FILTER_KEYS:
        out += [option, str(filters[key])]
    return out


def score_pair(folder, row, filters, work, index, evidence):
    """Re-score one archived (sample, tool). Returns (rebuilt row or None, problem text)."""
    sample, tool = safe_name(row["sample"]), safe_name(row["tool"])
    base = folder / "samples" / sample
    truth = base / ("truth.scored.tsv" if evidence and (base / "truth.scored.tsv").is_file() else "truth.tsv")
    pred, paf = base / f"pred_{tool}.plasmid.fasta", base / f"{tool}.pred_vs_ref.paf"
    if not (truth.is_file() and pred.is_file() and paf.is_file()):
        return None, "truth, prediction or alignment not archived"
    common = ["--truth", str(truth), "--paf", str(paf), "--pred-fasta", str(pred), *filter_args(filters)]
    extra = []
    if (base / "truth_amr.tsv").is_file():
        extra += ["--amr-genes", str(base / "truth_amr.tsv")]
    if (base / "truth_circular.tsv").is_file():
        extra += ["--circular-plasmids", str(base / "truth_circular.tsv")]
    if (base / f"{tool}.pred_vs_ref.all.paf").is_file():
        extra += ["--ambiguity-paf", str(base / f"{tool}.pred_vs_ref.all.paf")]
    output = work / f"{index}.scores.tsv"
    done = subprocess.run([sys.executable, str(HERE / "score_plasmids.py"), *common, *extra, "--sample", sample, "--tool", tool,
                           "--analysis-track", row.get("analysis_track") or "short_read", "--out", str(output)], capture_output=True, text=True)
    if done.returncode:
        return None, "error: " + done.stderr.strip()[-300:]
    rebuilt = dict(rows_of(output)[-1])
    bins = base / f"pred_{tool}.bins.tsv"
    if bins.is_file() and (row.get("lw_bin_f1") or row.get("bin_f1")):
        summary = work / f"{index}.bins.tsv"
        done = subprocess.run([sys.executable, str(HERE / "score_bins.py"), *common, "--bins", str(bins),
                               "--out", str(work / f"{index}.matches.tsv"), "--summary", str(summary)], capture_output=True, text=True)
        if done.returncode:
            return None, "error: " + done.stderr.strip()[-300:]
        for key, value in rows_of(summary)[-1].items():
            rebuilt.setdefault(key, value)
    return rebuilt, ""


def infer_filters(folder, settings, rows, evidence):
    """The alignment filters the scores were made with: the run manifest's, else the candidate set that reproduces the archived scores."""
    recorded = {key: str(settings[key]) for _, key in FILTER_KEYS if settings.get(key) not in (None, "")}
    if len(recorded) == len(FILTER_KEYS):
        return recorded, "run_manifest"
    with tempfile.TemporaryDirectory() as work:
        for name, candidate in (("scorer defaults (no filtering)", NO_FILTERS), ("pre-registered defaults", REGISTERED_FILTERS)):
            matched = tried = 0
            for index, row in enumerate(rows[:INFER_PAIRS]):
                rebuilt, problem = score_pair(folder, row, candidate, Path(work), index, evidence)
                if rebuilt is None:
                    continue
                tried += 1
                matched += not differences(row, rebuilt)
            if tried and matched == tried:
                return dict(candidate), f"inferred: {name} reproduce the archived scores (the run manifest did not record them)"
    return dict(REGISTERED_FILTERS), "unresolved: the run manifest did not record them and neither the no-filter nor the pre-registered set reproduces the scores"


def environment_record(results, settings):
    """Environment lock hash, and the tool, database and container identities exactly as the run manifest recorded them."""
    record = {"environment_lock_sha256": None, "tools": {}, "databases": {}, "container_digest": None, "source": "results/run_manifest.json"}
    lock = HERE.parent / "env" / "environment.lock.yml"
    if lock.is_file():
        record["environment_lock_sha256"] = digest(lock)
    try:
        run = json.loads((results / "run_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        run = {}
    record["tools"] = {k: {f: v.get(f) for f in ("version", "sha256", "checksum") if isinstance(v, dict) and v.get(f)} for k, v in (run.get("tools") or {}).items()
                       if isinstance(v, dict)}
    record["databases"] = {k: {f: v.get(f) for f in ("identity_sha256", "sha256", "version", "file_count") if isinstance(v, dict) and v.get(f) is not None}
                           for k, v in (run.get("databases") or {}).items() if isinstance(v, dict)}
    container = run.get("container") or {}
    record["container_digest"] = container.get("image_digest") or None
    record["container_image"] = container.get("image") or None
    return record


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
    score_rows = rows_of(scores)
    pairs = sorted({(safe_name(r["sample"]), safe_name(r["tool"])) for r in score_rows})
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
    settings = run_settings(out)
    evidence = (settings.get("TRUTH_LABEL_SCHEME") or "ncbi") == "evidence"
    filters, source = infer_filters(out, settings, score_rows, evidence)
    manifest = {"format": 2, "created_utc": datetime.now(timezone.utc).isoformat(), "scored_pairs": len(pairs), "score_rows": len(score_rows),
                "pairs": [list(p) for p in pairs], "alignment_filters": filters, "alignment_filters_source": source,
                "environment": environment_record(results, settings), "missing": missing, "files": files}
    (out / MANIFEST).write_bytes((json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    anchor = manifest_digest(out)
    try:
        sidecar(out).write_text(f"{anchor}  {MANIFEST}\n", encoding="utf-8")
    except OSError as exc:
        print(f"[archive_run] could not write {sidecar(out)}: {exc}")
    print(f"[archive_run] {len(files)} file(s), {sum(f['bytes'] for f in files.values())} bytes -> {out}")
    print(f"[archive_run] alignment filters: {filters} ({source})")
    print(f"[archive_run] manifest SHA-256: {anchor}")
    print(f"[archive_run] keep that digest where whoever edits the archive cannot reach it (it is also in {sidecar(out)}), and give it to verify and rebuild as --manifest-sha256")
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
    listed = set(manifest["files"]) | {MANIFEST}
    for current, _, names in os.walk(folder):
        for name in names:
            relative = Path(current, name).relative_to(folder).as_posix()
            if relative not in listed:
                problems.append(f"{relative}: in the archive but not listed in the manifest")
    return problems


def check_anchor(folder, expected):
    """(problems, state). state is 'anchored' only when the digest came from outside the folder and matched."""
    actual = manifest_digest(folder)
    problems, state = [], "self-consistent only"
    if expected:
        if actual != expected.strip().lower():
            problems.append(f"{MANIFEST}: its SHA-256 {actual} differs from the one given with --manifest-sha256")
        else:
            state = "anchored"
    side = sidecar(folder)
    if side.is_file():
        try:
            recorded = side.read_text(encoding="utf-8").split()[0].lower()
        except (OSError, IndexError):
            recorded = ""
        if recorded != actual:
            problems.append(f"{MANIFEST}: its SHA-256 differs from {side.name} written when the archive was made")
    return problems, state


def consistency(folder, manifest):
    """The manifest, the score table and the archived predictions must describe the same runs."""
    problems = []
    try:
        rows = rows_of(folder / "results" / "scores.tsv")
    except OSError:
        return ["results/scores.tsv: unreadable"]
    pairs = {(r.get("sample", ""), r.get("tool", "")) for r in rows}
    recorded = {tuple(p) for p in manifest.get("pairs", [])}
    if "pairs" in manifest and pairs != recorded:
        problems.append(f"scores.tsv holds {len(pairs)} (sample, tool) run(s) but the archive was made from {len(recorded)}")
    if "score_rows" in manifest and manifest["score_rows"] != len(rows):
        problems.append(f"scores.tsv has {len(rows)} row(s); the archive was made from {manifest['score_rows']}")
    archived = set()
    for relative in manifest["files"]:
        parts = relative.split("/")
        if len(parts) == 3 and parts[0] == "samples" and parts[2].startswith("pred_") and parts[2].endswith(".plasmid.fasta"):
            archived.add((parts[1], parts[2][len("pred_"):-len(".plasmid.fasta")]))
    for sample, tool in sorted(archived - pairs):
        problems.append(f"{sample}/{tool}: predictions are archived but scores.tsv has no row for them")
    return problems


def verify(args):
    folder = Path(args.archive)
    manifest = read_manifest(folder)
    anchor_problems, state = check_anchor(folder, getattr(args, "manifest_sha256", None))
    problems = (anchor_problems + check_files(folder, manifest) + consistency(folder, manifest)
                + [f"never archived: {item}" for item in manifest.get("missing", [])])
    for problem in problems[:50]:
        print("  " + problem)
    print(f"[archive_run] {'FAILED' if problems else 'OK'}: {len(manifest['files'])} file(s) listed, {len(problems)} problem(s); manifest {state}"
          + ("" if state == "anchored" else " (give --manifest-sha256 from a place the archive's editor cannot write to)"))
    return 3 if problems else 0


def run_settings(folder):
    try:
        return json.loads((folder / "results" / "run_manifest.json").read_text(encoding="utf-8")).get("settings") or {}
    except (OSError, ValueError):
        return {}


def rebuild_statistics(folder, work):
    """Re-run the aggregation on the archived scores and compare the tables the archive carries. Returns report rows."""
    carried = [n for n in STATISTICS if (folder / "results" / n).is_file()]
    if not carried:
        print("[archive_run] no leaderboard or statistics table is archived, so none was compared")
        return []
    res = folder / "results"
    command = [sys.executable, str(HERE / "aggregate_results.py"), "--scores", str(res / "scores.tsv"), "--out-prefix", str(work / "agg" / "benchmark")]
    (work / "agg").mkdir()
    for option, name in (("--tool-status", "tool_status.tsv"), ("--sample-sheet", "samples.tsv"), ("--truth-provenance", "benchmark.truth_provenance.tsv")):
        if (res / name).is_file():
            command += [option, str(res / name)]
    if (folder / "config" / "tool_capabilities.tsv").is_file():
        command += ["--capabilities", str(folder / "config" / "tool_capabilities.tsv")]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        return [{"sample": "-", "tool": n, "outcome": "error", "detail": "aggregation failed: " + done.stderr.strip()[-200:]} for n in carried]
    report = []
    for name in carried:
        new = work / "agg" / name
        if not new.is_file():
            report.append({"sample": "-", "tool": name, "outcome": "different", "detail": "the aggregation did not write this table"})
            continue
        old_rows, new_rows = rows_of(res / name), rows_of(new)
        found = []
        if len(old_rows) != len(new_rows):
            found.append(f"{len(old_rows)} archived row(s), {len(new_rows)} rebuilt")
        for number, (a, b) in enumerate(zip(old_rows, new_rows), 1):
            found += [f"row {number} {d}" for d in differences(a, b, [c for c in a if c in b])][:3]
        report.append({"sample": "-", "tool": name, "outcome": "different" if found else "reproduced", "detail": "; ".join(found[:6])})
    return report


def rebuild(args):
    folder = Path(args.archive)
    manifest = read_manifest(folder)
    anchor_problems, state = check_anchor(folder, getattr(args, "manifest_sha256", None))
    broken = anchor_problems + check_files(folder, manifest) + consistency(folder, manifest)
    if broken:
        print(f"[archive_run] not rebuilt: {len(broken)} problem(s) with the archive, for example {broken[0]}")
        return 3
    settings = run_settings(folder)
    filters = manifest.get("alignment_filters")
    if not filters:
        filters = {k: str(settings.get(k) or REGISTERED_FILTERS[k]) for _, k in FILTER_KEYS}
        print("[archive_run] this archive does not record its alignment filters (made by an older version); the run manifest's, else the pre-registered defaults, are used")
    else:
        print(f"[archive_run] alignment filters from the archive manifest: {filters} ({manifest.get('alignment_filters_source', '')})")
    evidence = (settings.get("TRUTH_LABEL_SCHEME") or "ncbi") == "evidence"
    report, compared, not_rebuilt = [], set(), set()
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        score_rows = rows_of(folder / "results" / "scores.tsv")
        for index, row in enumerate(score_rows):
            sample, tool = safe_name(row["sample"]), safe_name(row["tool"])
            rebuilt, problem = score_pair(folder, row, filters, work, index, evidence)
            if rebuilt is None:
                outcome = "error" if problem.startswith("error") else "not_rebuildable"
                report.append({"sample": sample, "tool": tool, "outcome": outcome, "detail": problem})
                continue
            found = differences(row, rebuilt)
            compared |= {c for c in row if c in rebuilt and c not in SKIP_COLUMNS}
            not_rebuilt |= {c for c in row if c not in rebuilt and c not in SKIP_COLUMNS and row[c] != ""}
            report.append({"sample": sample, "tool": tool, "outcome": "different" if found else "reproduced", "detail": "; ".join(found)})
        if not args.no_statistics:
            report += rebuild_statistics(folder, work)
    if args.report:
        with open(args.report, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=REPORT_FIELDS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(report)
    counts = {name: sum(r["outcome"] == name for r in report) for name in ("reproduced", "different", "not_rebuildable", "error")}
    print("[archive_run] " + ", ".join(f"{k}={v}" for k, v in counts.items()) + f"; {len(compared)} score column(s) compared; manifest {state}")
    if not_rebuilt:
        print(f"[archive_run] {len(not_rebuilt)} archived column(s) are written by other scorers and were NOT recomputed: " + ", ".join(sorted(not_rebuilt)[:8]) + (" ..." if len(not_rebuilt) > 8 else ""))
    for r in report:
        if r["outcome"] != "reproduced":
            print(f"  {r['outcome']}: {r['sample']} {r['tool']} {r['detail'][:200]}")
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
    checker.add_argument("--manifest-sha256", help="the manifest digest create printed, kept outside the archive")
    checker.set_defaults(handler=verify)
    again = sub.add_parser("rebuild", help="re-score an archive and compare")
    again.add_argument("archive")
    again.add_argument("--report")
    again.add_argument("--manifest-sha256", help="the manifest digest create printed, kept outside the archive")
    again.add_argument("--no-statistics", action="store_true", help="skip re-running the aggregation (leaderboard and statistics tables)")
    again.set_defaults(handler=rebuild)
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
