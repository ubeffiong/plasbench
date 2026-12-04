#!/usr/bin/env python3
"""
opbi_leaderboard.py -- re-score accepted submissions on one footing and compute the leaderboard tables of each OPBI panel.

Run it on a computer that holds the panels' truth (stages 1 and 2 of the panel's cohort):

    python python/opbi_leaderboard.py --submissions <checkout of the submissions repository> --data-dir <data folder>

What it does, with PlasBench's own scorer and statistics and no new metric:
  * re-scores each accepted submission's files with stage 5, against the same truth (`plasbench submission score`);
  * counts EVERY isolate of the panel for every tool: one a submission did not deliver, or that could not be scored from its files, is a failure
    (stage 6 scores failures zero), never silently left out;
  * runs stage 6's aggregation: the paired test and strict agreement decide whether a leader may be named.
It writes docs/leaderboard/<panel>/leaderboard.tsv and meta.json. It publishes nothing: the website shows a board only when every gate is met
(.github/pages/board.py). One submission per tool is used (the latest accepted); the others are listed as not used.
Standard library only.
"""
import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import opbi_consent  # noqa: E402
import score_plasmids  # noqa: E402
import sync_submissions  # noqa: E402
from benchmark_panels import ROOT, read_tsv  # noqa: E402

PREFIX = "opbi-"
SCORE = "python/score_plasmids.py"


class LeaderboardError(Exception):
    pass


def write_table(path, columns, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", lineterminator="\n", extrasaction="ignore", restval="")
        writer.writeheader()
        writer.writerows(rows)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def panels(root=ROOT):
    """{panel_id: (manifest path, panel, sample ids)} of the newest release of each OPBI panel."""
    found = {}
    for manifest in sorted((Path(root) / "cohorts" / "panels").glob(PREFIX + "*/*/panel.json")):
        panel = json.loads(manifest.read_text(encoding="utf-8"))
        release = tuple(int(x) for x in panel["release"].split("."))
        if release >= found.get(panel["panel_id"], ((),))[0]:
            rows, _columns = read_tsv(Path(root) / panel["cohort_sheet"])
            found[panel["panel_id"]] = (release, manifest, panel, [r["sample_id"] for r in rows])
    return {key: value[1:] for key, value in found.items()}


def choose(rows, panel_id, release):
    """(one accepted submission per tool, the ones not used)."""
    mine = sorted((r for r in rows if r["panel_id"] == panel_id and r["panel_release"] == release), key=lambda r: (r["tool_id"], r["added"], r["submission_id"]))
    latest = {r["tool_id"]: r for r in mine}
    used = sorted(latest.values(), key=lambda r: r["tool_id"])
    return used, [r for r in mine if r not in used]


def score_with_plasbench(manifest, panel_manifest, data_dir, out):
    done = subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), "submission", "score", str(manifest), "--panel", str(panel_manifest),
                           "--data-dir", str(data_dir), "--out", str(out)], cwd=str(ROOT))
    if not (Path(out) / "results" / "scores.tsv").is_file():
        raise LeaderboardError(f"stage 5 wrote no scores for {manifest} (exit {done.returncode})")
    return Path(out) / "results"


def merge(panel_samples, scored):
    """One scores table and one status table in which every tool has a row for every panel isolate.

    scored: {tool: results folder of its submission}."""
    scores, columns, status = [], [], []
    for tool, results in sorted(scored.items()):
        rows, names = read_tsv(Path(results) / "scores.tsv")
        columns += [n for n in names if n not in columns]
        have = {r["sample"] for r in rows if r["tool"] == tool}
        scores += [r for r in rows if r["tool"] == tool and r["sample"] in panel_samples]
        told = {}
        if (Path(results) / "tool_status.tsv").is_file():
            told = {r["sample"]: r for r in read_tsv(Path(results) / "tool_status.tsv")[0] if r["tool"] == tool}
        for sample in panel_samples:
            if sample in have:
                status.append({"sample": sample, "tool": tool, "status": "completed", "prediction_fasta": "", "reason": ""})
            else:
                row = told.get(sample, {})
                why = f"{row.get('status') or 'absent from the submission'}: {row.get('reason', '')}".strip(": ")
                status.append({"sample": sample, "tool": tool, "status": "failed", "prediction_fasta": "", "reason": "counted as a failure on the leaderboard (" + why + ")"})
    return columns, scores, status


FILTERS = {"min_length": 200, "min_identity": 0.90, "min_mapq": 20, "min_query_coverage": 0.20}      # config/prereg.tsv


def coverage(results, tool, data_dir, samples):
    """The reference positions of each truth plasmid that the tool recovered, from the alignment stage 5 scored. A sample without one has no positions."""
    rows = []
    for sample in samples:
        truth_file = Path(data_dir) / sample / "truth.tsv"
        paf = Path(results) / sample / f"{tool}.pred_vs_ref.paf"
        prediction = Path(results) / sample / f"pred_{tool}.plasmid.fasta"
        if not truth_file.is_file():
            continue
        truth = {r["sequence_id"]: (r["molecule_type"], int(r["length"])) for r in read_tsv(truth_file)[0]}
        covered = {}
        if paf.is_file() and prediction.is_file():
            covered = score_plasmids.parse_paf_intervals(str(paf), truth, score_plasmids.read_fasta_lengths(str(prediction)), **FILTERS)[0]
        for name, (kind, length) in sorted(truth.items()):
            if kind.upper() != "PLASMID":
                continue
            merged = score_plasmids.merge_intervals(covered.get(name, []))[0]
            rows.append({"sample": sample, "tool": tool, "plasmid": name, "length": length, "intervals": ";".join(f"{a}-{b}" for a, b in merged)})
    return rows


def aggregate(work, sheet, extra):
    command = [sys.executable, str(ROOT / "python" / "aggregate_results.py"), "--scores", str(work / "scores.tsv"), "--tool-status", str(work / "tool_status.tsv"),
               "--sample-sheet", str(sheet), "--out-prefix", str(work / "benchmark")] + extra
    done = subprocess.run(command, capture_output=True, text=True)
    table = work / "benchmark.leaderboard.tsv"
    if done.returncode or not table.is_file():
        raise LeaderboardError("the aggregation failed: " + (done.stderr or done.stdout)[-800:])
    return table


def build(submissions, data_dir, out_dir, scorer=score_with_plasbench, root=ROOT, provenance=None, allowed=None, repository="ubeffiong/plasbench-submissions"):
    """Write one leaderboard folder per panel that has accepted submissions; returns {panel_id: meta}."""
    rows, _skipped = sync_submissions.collect(submissions)
    if allowed is None:
        allowed = opbi_consent.resolve(root, rows, submissions, opbi_consent.fetch_issues(repository),
                                       lambda folder: opbi_consent.submitter(submissions, repository, folder))["display"]
    rows = [r for r in rows if r["submission_id"] in allowed]      # published is not consented: docs/leaderboard/consents.tsv
    done = {}
    for panel_id, (manifest, panel, samples) in sorted(panels(root).items()):
        used, unused = choose(rows, panel_id, panel["release"])
        if not used:
            continue
        sheet = Path(root) / panel["cohort_sheet"]
        if provenance is None:
            missing = [s for s in samples if not ((Path(data_dir) / s / "truth.tsv").is_file() and (Path(data_dir) / s / "reference.fna").is_file())]
            if missing:
                raise LeaderboardError(f"{panel_id}: the data folder has no truth for {len(missing)} of {len(samples)} isolates (first: {missing[0]}). "
                                       "A leaderboard is never computed on part of a panel.")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            scored, registries = {}, []
            for row in used:
                results = scorer(Path(submissions) / row["folder"] / "submission.json", manifest, data_dir, work / f"score-{row['tool_id']}")
                scored[row["tool_id"]] = results
                registries.append(Path(results) / "capabilities.tsv")
            columns, scores, status = merge(samples, scored)
            write_table(work / "scores.tsv", columns, scores)
            write_table(work / "tool_status.tsv", ["sample", "tool", "status", "prediction_fasta", "reason"], status)
            registry = next((r for r in registries if r.is_file()), Path(root) / "config" / "tool_capabilities.tsv")
            extra = ["--capabilities", str(registry)]
            source = provenance
            if source is None:
                source = work / "benchmark.truth_provenance.tsv"
                subprocess.run([sys.executable, str(ROOT / "python" / "truth_provenance.py"), "--sample-sheet", str(sheet), "--data-dir", str(data_dir),
                                "--out", str(source)], check=True)
            extra += ["--truth-provenance", str(source)]
            table = aggregate(work, sheet, extra)
            target = Path(out_dir) / panel_id
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(table, target / "leaderboard.tsv")
            keep = [c for c in ("sample", "tool", "precision", "recall", "f1", "lw_bin_f1", "sample_cprr", "plasmid_recall", "chromosome_fp_bp") if c in columns]
            write_table(target / "per_isolate.tsv", keep, scores)
            positions = []
            for tool, results in sorted(scored.items()):
                positions += coverage(results, tool, data_dir, samples)
            write_table(target / "coverage.tsv", ["sample", "tool", "plasmid", "length", "intervals"], positions)
            commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            meta = {"panel_id": panel_id, "release": panel["release"], "task": panel["evaluation_task"], "title": panel["title"], "panel_samples": len(samples),
                    "computed": date.today().isoformat(), "plasbench_commit": commit, "leaderboard_sha256": digest(target / "leaderboard.tsv"), "per_isolate_sha256": digest(target / "per_isolate.tsv"), "coverage_sha256": digest(target / "coverage.tsv"),
                    "submissions": [{"id": r["submission_id"], "tool": r["tool_id"], "version": r["tool_version"], "digest": r["digest"]} for r in used],
                    "not_used": [r["submission_id"] for r in unused],
                    "failures_counted": {tool: sum(1 for s in status if s["tool"] == tool and s["status"] == "failed") for tool in sorted(scored)}}
            (target / "meta.json").write_bytes((json.dumps(meta, indent=2) + "\n").encode("utf-8"))
            done[panel_id] = meta
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--submissions", type=Path, required=True, help="Checkout (with history) of the submissions repository.")
    parser.add_argument("--data-dir", type=Path, required=True, help="Data folder holding each panel isolate's reference.fna and truth.tsv.")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "leaderboard")
    args = parser.parse_args(argv)
    try:
        done = build(args.submissions, args.data_dir.resolve(), args.out)
    except (LeaderboardError, opbi_consent.ConsentError, OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if not done:
        print("No accepted submission with consent to display on an OPBI panel: nothing to compute (docs/leaderboard/consents.tsv).")
    for panel_id, meta in done.items():
        print(f"{panel_id}: {len(meta['submissions'])} tool(s) re-scored on {meta['panel_samples']} isolates; sha256 {meta['leaderboard_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
