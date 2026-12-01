#!/usr/bin/env python3
"""A repeatable, offline rehearsal of the external benchmark program, written as a record: pass, fail or not covered, never assumed.

It exercises the panel releases and their ledger, the submission contract (fixtures and a synthetic round trip through intake), the metric oracle,
the panel report and its download digests, baseline comparison, the generated documents and the state of the release gate. What only real tools,
real data or a native platform can show is listed as not covered. Exit 0 only when nothing failed.
"""
import argparse
import json
import platform
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_panels as panels  # noqa: E402
import benchmark_policy  # noqa: E402
import benchmark_submission as contract  # noqa: E402
import metric_cards  # noqa: E402
import panel_baseline  # noqa: E402
import panel_report  # noqa: E402
import release_gate  # noqa: E402
import submission_bundle as bundle  # noqa: E402
import submission_help  # noqa: E402
import submission_intake as intake  # noqa: E402

ROOT = panels.ROOT
NOT_COVERED = [
    "real tool binaries and their databases (the 'Real tools' workflow and the release gate cover the release-supported set)",
    "a complete real run of any public panel (no baseline of real data is recorded here)",
    "clean installation, interrupted and resumed runs on native platforms (CI and the test suite cover parts on Linux)",
    "a blind holdout: storage, access control and a steward do not exist",
    "independent metric review: the oracle agrees or not, a person signs",
]


class Failed(Exception):
    pass


def need(condition, message):
    if not condition:
        raise Failed(message)


def step_policy(_work):
    rows = benchmark_policy.load()
    return f"{sum(r['status'] == 'ratified' for r in rows.values())} of {len(rows)} decisions ratified"


def step_panels(_work):
    found = panels.discover()
    need(found, "no panel release found")
    for path in found:
        report = panels.validate(path)
        need(report["valid"], f"{path.parent.name}: {report['errors']}")
        need(panels._ledger_for(path), f"{path.parent.parent.name} {path.parent.name} is not in releases.tsv")
    return f"{len(found)} releases valid and in the ledger"


def step_fixtures(_work):
    base = ROOT / "docs" / "benchmark-submission" / "fixtures"
    panel = ROOT / "cohorts" / "panels" / "teixeira2025-detection" / "1.0.1" / "panel.json"
    folders = sorted(p for p in base.iterdir() if p.is_dir())
    for folder in folders:
        report = contract.validate(folder / "submission.json", panel_path=panel)
        expected = set() if folder.name == "valid" else {folder.name.split("-", 1)[1]}
        need({i["code"] for i in report["issues"]} == expected, f"{folder.name}: {report['errors']}")
    return f"{len(folders)} fixtures give their expected codes; contract {contract.SCHEMA_VERSION} is the first supported version, so no migration applies"


def synthetic_run(folder, panel_path):
    """A results folder with made-up predictions for every sample of a panel, declared against it. Synthetic, and marked so."""
    _p, panel = panels.load_manifest(panel_path)
    rows, _c = panels.read_tsv(ROOT / panel["cohort_sheet"])
    ids = [r["sample_id"] for r in rows]
    folder.mkdir(parents=True)
    scores, status = ["sample\ttool\tf1"], ["sample\ttool\tstatus\tprediction_fasta\treason"]
    for number, sample in enumerate(ids):
        (folder / sample).mkdir()
        (folder / sample / "pred_rehearsal_tool.plasmid.fasta").write_text(">c1\nACGTACGT\n", encoding="utf-8", newline="\n")
        scores.append(f"{sample}\trehearsal_tool\t{0.5 + number / (10 * len(ids)):.4f}")
        status.append(f"{sample}\trehearsal_tool\tcompleted\t\t")
    (folder / "scores.tsv").write_text("\n".join(scores) + "\n", encoding="utf-8", newline="\n")
    (folder / "tool_status.tsv").write_text("\n".join(status) + "\n", encoding="utf-8", newline="\n")
    lock = Path(panel_path).parent / panels.LOCK_NAME
    declared = {"status": "declared", "valid": True, "manifest_path": Path(panel_path).resolve().relative_to(ROOT.resolve()).as_posix(),
                "panel_id": panel["panel_id"], "release": panel["release"], "visibility": panel["status"], "evaluation_task": panel["evaluation_task"],
                "analysis_track": panel["analysis_track"], "lock_sha256": panels.sha256(lock), "run_sample_ids": ids, "run_sample_count": len(ids),
                "cohort_sheet_sha256": panels.sha256(ROOT / panel["cohort_sheet"]), "claim_scope": "synthetic rehearsal", "selection_rule": "all"}
    (folder / "run_manifest.json").write_text(json.dumps({"synthetic": True, "tool_version": "rehearsal", "benchmark_panel": declared,
                                                          "method_versions": {"rehearsal_tool": "1.0"}, "platform": {"system": "rehearsal", "python": "3"}}),
                                              encoding="utf-8")
    return ids


DETECTION = ROOT / "cohorts" / "panels" / "teixeira2025-detection" / "1.0.1" / "panel.json"


def step_round_trip(work):
    results = work / "run"
    synthetic_run(results, DETECTION)
    made = bundle.create(DETECTION, results, work / "bundle", {"tool": "rehearsal_tool", "tool_source": "release:v1.0", "output_unit": "contig_calls",
                                                              "license": "CC0-1.0", "contact": "rehearsal"})
    need(made["report"]["valid"], made["report"]["errors"])
    packed = bundle.package(made["manifest"], DETECTION, work / "bundle.zip")
    first = intake.ingest(packed["archive"], DETECTION, work / "archive-a")
    need(first["state"] == "ingested", first)
    need(intake.ingest(packed["archive"], DETECTION, work / "archive-a")["state"] == "already ingested", "a duplicate was stored twice")
    sid = first["submission_id"]
    exported = intake.export(work / "archive-a", sid, work / "export.zip")
    intake.ingest(exported, DETECTION, work / "archive-b", trust_history=True)
    need([r["state"] for r in intake.listing(work / "archive-b")] == [r["state"] for r in intake.listing(work / "archive-a")], "state lost in export/import")
    return "create, package, intake, duplicate detection and export/import keep content and state"


def step_report(work):
    results = work / "report-run"
    synthetic_run(results, DETECTION)
    panel_report.write(results)
    need(not panel_report.verify(results), panel_report.verify(results))
    before = (results / panel_report.SUMMARY).read_bytes()
    panel_report.write(results)
    need((results / panel_report.SUMMARY).read_bytes() == before, "regenerating the panel summary changed it")
    (results / "scores.tsv").write_text("sample\ttool\tf1\n", encoding="utf-8")
    need(panel_report.verify(results), "a changed download was not detected")
    return "panel summary regenerates identically and changed downloads are detected"


def step_baseline(work):
    results = work / "baseline-run"
    synthetic_run(results, DETECTION)
    one = panel_baseline.snapshot(DETECTION, results, allow_synthetic=True)
    two = panel_baseline.snapshot(DETECTION, results, allow_synthetic=True)
    same = panel_baseline.compare(one, two)
    need(not same["results_changed"] and not same["differences"], same)
    (results / "scores.tsv").write_text((results / "scores.tsv").read_text(encoding="utf-8").replace("0.5000", "0.9000"), encoding="utf-8")
    changed = panel_baseline.compare(one, panel_baseline.snapshot(DETECTION, results, allow_synthetic=True))
    need(changed["results_changed"] and not changed["explained"], "a result change without a recorded cause was not flagged")
    return "identical runs compare equal; an unexplained change is flagged"


def step_oracle(_work):
    done = subprocess.run([sys.executable, str(ROOT / "test" / "test_metric_oracle.py")], capture_output=True, text=True, timeout=900)
    need(done.returncode == 0, done.stdout[-1500:] + done.stderr[-500:])
    return "binning scorer agrees with the independent oracle on the edge and random cases (not a review sign-off)"


def step_documents(_work):
    for path, text in ((submission_help.DOC, submission_help.render_doc()), (metric_cards.DOC, metric_cards.render())):
        need(path.is_file() and path.read_text(encoding="utf-8").replace("\r\n", "\n") == text, f"{path.name} is out of date")
    return "generated documents are current"


STEPS = [("policy", step_policy), ("panel releases", step_panels), ("submission fixtures", step_fixtures), ("submission round trip", step_round_trip),
         ("panel report", step_report), ("baseline comparison", step_baseline), ("metric oracle", step_oracle), ("generated documents", step_documents)]


def rehearse(steps=None):
    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        for name, call in steps or STEPS:
            work = Path(temporary) / name.replace(" ", "-")
            work.mkdir()
            try:
                results.append({"step": name, "state": "pass", "detail": call(work)})
            except Exception as exc:  # noqa: BLE001 - every failure belongs in the record
                results.append({"step": name, "state": "fail", "detail": f"{type(exc).__name__}: {exc}"[:2000]})
        for item in Path(temporary).rglob("*"):
            if item.is_file():
                item.chmod(0o644)       # the archive's read-only copies must not stop the clean-up on Windows
    try:
        gate = release_gate.evaluate()
        gate_state = {"passed": gate["passed"], "blockers": gate["blockers"], "waived": gate["waived"]}
    except (OSError, ValueError, KeyError) as exc:
        gate_state = {"passed": False, "blockers": [str(exc)], "waived": []}
    revision = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True)
    return {"rehearsed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "revision": revision.stdout.strip() or None,
            "platform": platform.platform(), "python": platform.python_version(), "passed": all(r["state"] == "pass" for r in results),
            "steps": results, "release_gate": gate_state, "not_covered": NOT_COVERED}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, help="Write the rehearsal record (JSON).")
    args = parser.parse_args(argv)
    record = rehearse()
    for step in record["steps"]:
        print(f"{step['state'].upper():4}  {step['step']}: {step['detail']}")
    print(f"release gate: {'pass' if record['release_gate']['passed'] else 'BLOCKED (' + str(len(record['release_gate']['blockers'])) + ' blocker(s))'}")
    print("not covered:\n" + "\n".join(f"  - {item}" for item in record["not_covered"]))
    if args.out:
        args.out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {args.out}")
    print("REHEARSAL PASSED" if record["passed"] else "REHEARSAL FAILED")
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
