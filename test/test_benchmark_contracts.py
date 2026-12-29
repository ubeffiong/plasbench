#!/usr/bin/env python3
"""Versioned benchmark panels, the submission bundle contract, the metric audit ledger and the release database pins.

Offline. Panel fixtures are written under cohorts/panels/ in a throwaway copy of the files the validator reads, never into the checkout.
"""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import benchmark_panels as panels  # noqa: E402
import benchmark_submission as submission  # noqa: E402
import submission_help  # noqa: E402
import metric_audit  # noqa: E402
import require_pinned_real_tool_inputs as pins  # noqa: E402
import write_manifest  # noqa: E402

DETECTION = ROOT / "cohorts" / "panels" / "teixeira2025-detection" / "1.0.1" / "panel.json"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cli(*args):
    return subprocess.run([sys.executable, "-m", "plasbench", *map(str, args)], cwd=ROOT, capture_output=True, text=True, timeout=300)


def main():
    ok = True

    def check(label, condition, detail=""):
        nonlocal ok
        ok &= bool(condition)
        print(f"  {'PASS' if condition else 'FAIL'}: {label}" + (f"  {detail}" if detail and not condition else ""))

    print("shipped panel releases")
    found = panels.discover()
    check("panel releases are discovered", len(found) >= 6, found)
    for path in found:
        report = panels.validate(path)
        check(f"{report.get('panel_id')} {report.get('release')} is valid against its lock", report["valid"], report["errors"])
    for path in (p for p in found if p.parent.name == "1.0.1"):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        lock = json.loads((path.parent / panels.LOCK_NAME).read_text(encoding="utf-8"))
        check(f"{manifest['panel_id']}: evidence files are listed as relative paths and all locked",
              manifest["source_files"] and all(f in lock["files"] and not Path(f).is_absolute() and ":" not in f for f in manifest["source_files"]))
    schema = json.loads((ROOT / "docs" / "benchmark-submission" / "panel.schema.json").read_text(encoding="utf-8"))
    check("the published panel schema allows every field the validator accepts", set(schema["properties"]) == panels.MANIFEST_FIELDS,
          set(schema["properties"]) ^ panels.MANIFEST_FIELDS)

    print("panel locks and malformed manifests (copied tree)")
    with tempfile.TemporaryDirectory() as tmp:
        copy_root = Path(tmp).resolve()
        base = json.loads(DETECTION.read_text(encoding="utf-8"))
        for name in [base["cohort_sheet"], *base["source_files"]]:
            (copy_root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, copy_root / name)
        release = copy_root / "cohorts" / "panels" / base["panel_id"] / base["release"]
        release.mkdir(parents=True)
        manifest = release / "panel.json"
        shutil.copyfile(DETECTION, manifest)
        shutil.copyfile(DETECTION.parent / panels.LOCK_NAME, release / panels.LOCK_NAME)
        real_root, panels.ROOT = panels.ROOT, copy_root
        try:
            check("an unchanged copy is valid", panels.validate(manifest)["valid"], panels.validate(manifest)["errors"])
            evidence = copy_root / base["source_files"][0]
            original = evidence.read_bytes()
            evidence.write_bytes(original + b" ")
            check("a changed evidence file fails the lock", any("lock mismatch" in e for e in panels.validate(manifest)["errors"]))
            evidence.write_bytes(original)
            for label, change in (("a text population", {"source_population": "250"}),
                                  ("unhashable strata", {"strata": [{}]}),
                                  ("numeric strata", {"strata": 3}),
                                  ("a private holdout", {"status": "private_holdout"}),
                                  ("an escaping evidence path", {"source_files": ["../outside.tsv"]}),
                                  ("an absolute evidence path", {"source_files": [str(evidence)]}),
                                  ("an unknown field", {"surprise": 1}),
                                  ("a non-finite number", {"source_population": float("inf")})):
                broken = copy.deepcopy(base)
                broken.update(change)
                manifest.write_text(json.dumps(broken), encoding="utf-8")
                try:
                    report = panels.validate(manifest, require_lock=False)
                except ValueError as exc:
                    report = {"valid": False, "errors": [str(exc)]}
                check(f"{label} is rejected without a crash", not report["valid"] and report["errors"], report)
            manifest.write_text(json.dumps(dict(base, title="changed")), encoding="utf-8")
            before = (release / panels.LOCK_NAME).read_bytes()
            try:
                panels.write_lock(manifest)
                refused = False
            except ValueError:
                refused = True
            check("a differing lock is never overwritten", refused and (release / panels.LOCK_NAME).read_bytes() == before)
        finally:
            panels.ROOT = real_root

    print("submission bundles")
    cohort_rows, _ = panels.read_tsv(ROOT / base["cohort_sheet"])
    sample, *others = [row["sample_id"] for row in cohort_rows]
    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp)
        output = bundle / "outputs" / "one.tsv"
        output.parent.mkdir()
        output.write_text("contig\tcall\nc1\tplasmid\n", encoding="utf-8")
        good = {"schema_version": "1.0", "submission_id": "s-1", "panel_id": base["panel_id"], "panel_release": base["release"],
                "task": base["evaluation_task"], "analysis_track": base["analysis_track"],
                "evaluation": {"selection_rule": "first row run, the rest skipped", "sample_ids": [sample, *others]},
                "tool": {"tool_id": "my_tool", "version": "1", "source": "commit:0123abc", "output_unit": "contig_calls"},
                "parameters": {}, "databases": [], "runtime_environment": {"os": "linux", "python": "3.11", "container_image": "host"},
                "submitted_at": "2026-11-30T00:00:00Z",
                "results": [{"sample_id": sample, "status": "completed", "outputs": [
                    {"path": "outputs/one.tsv", "role": "contig_calls", "media_type": "text/tab-separated-values", "producer": "my_tool 1",
                     "sha256": digest(output), "size_bytes": output.stat().st_size}]}]
                + [{"sample_id": s, "status": "skipped", "reason": "not run", "outputs": []} for s in others]}
        target = bundle / "submission.json"

        def run(change=None):
            payload = copy.deepcopy(good)
            if change:
                change(payload)
            target.write_text(json.dumps(payload), encoding="utf-8")
            return submission.validate(target, panel_path=DETECTION)

        report = run()
        check("a sound bundle is schema_valid and not ranking eligible", report["valid"] and report["status"] == "schema_valid" and report["ranking_eligible"] is False, report["errors"])

        def output_of(payload):
            return payload["results"][0]["outputs"][0]

        for label, change, expected in (
                ("a wrong digest", lambda p: output_of(p).update(sha256="0" * 64), "SHA-256 mismatch"),
                ("a numeric digest", lambda p: output_of(p).update(sha256=7), "sha256"),
                ("a numeric tool source", lambda p: p["tool"].update(source=7), "tool.source"),
                ("a numeric database digest", lambda p: p.update(databases=[{"database_id": "d", "version": "1", "sha256": 7}]), "sha256"),
                ("a path outside the bundle", lambda p: output_of(p).update(path="../one.tsv"), "relative"),
                ("a sample outside the panel", lambda p: (p["evaluation"]["sample_ids"].append("nope"), p["results"].append(
                    {"sample_id": "nope", "status": "skipped", "reason": "x", "outputs": []})), "not present in panel"),
                ("a missing result", lambda p: p["results"].pop(), "no result record"),
                ("a panel sample left out", lambda p: (p["evaluation"]["sample_ids"].pop(), p["results"].pop()), "missing from evaluation.sample_ids"),
                ("a moving tool source", lambda p: p["tool"].update(source="release:latest"), "tool.source must be immutable"),
                ("a URL tool source", lambda p: p["tool"].update(source="url:https://example.org/tool"), "tool.source must be immutable"),
                ("a missing byte count", lambda p: output_of(p).pop("size_bytes"), "size_bytes is required"),
                ("a missing producer", lambda p: output_of(p).pop("producer"), "producer"),
                ("a non-finite parameter", lambda p: p.update(parameters={"x": float("nan")}), "non-finite"),
                ("an overflowing parameter", lambda p: p.update(parameters={"x": float("inf")}), "non-finite"),
                ("a failure without a reason", lambda p: p["results"][0].update(status="failed", outputs=[]), "require a reason"),
                ("another task", lambda p: p.update(task="sequence_reassembly"), "does not match the panel"),
                ("an unsupported version", lambda p: p.update(schema_version="2.0"), "unsupported schema_version")):
            report = run(change)
            check(f"{label} is rejected", not report["valid"] and any(expected in e for e in report["errors"]), report["errors"])
            check(f"{label}: every error has a code", [i["message"] for i in report["issues"]] == report["errors"]
                  and all(i["code"].startswith("SUB_") for i in report["issues"]), report["issues"])

        def codes(report):
            return {i["code"] for i in report["issues"]}

        original = output.read_bytes()

        def with_content(content, **extra):
            output.write_bytes(content)
            result = run(lambda p: output_of(p).update(sha256=digest(output), size_bytes=len(content), **extra))
            output.write_bytes(original)
            return result

        check("an empty output is rejected", codes(with_content(b"")) == {"SUB_FILE_EMPTY"})
        check("a declared empty prediction is accepted", with_content(b"", empty_prediction=True)["valid"])
        check("a non-empty file declared empty is rejected", not with_content(original, empty_prediction=True)["valid"])
        check("a header-only table is accepted", with_content(b"contig\tcall\n")["valid"])
        for label, content in (("a short row", b"contig\tcall\nc1\n"), ("a non-finite value", b"contig\tscore\nc1\tNaN\n"),
                               ("a duplicated column", b"a\ta\n1\t2\n"), ("bytes that are not UTF-8", b"contig\tcall\n\xff\tx\n")):
            check(f"an output with {label} is rejected", codes(with_content(content)) == {"SUB_FILE_CONTENT"})
        for name, content, valid in (("a.fasta", b">c1\nACGTN\n", True), ("a.fasta", b">c1\n>c2\nACGT\n", False), ("a.fasta", b">c1\nACGT\n>c1\nACGT\n", False),
                                     ("a.fasta", b"ACGT\n", False), ("a.json", b'{"a": 1}', True), ("a.json", b'{"a": NaN}', False)):
            extra_file = bundle / "outputs" / name
            extra_file.write_bytes(content)
            check(f"{name} content {content!r} is {'accepted' if valid else 'rejected'}", (submission.content_check(extra_file, "") == []) is valid)
            extra_file.unlink()
        # a posterior_graph output (docs/POSTERIOR_GRAPH.md) is read against its contract and its sample; any other role is only parsed
        post = bundle / "outputs" / "post.json"

        def posterior_doc(sample_id, **change):
            doc = {"contract": "plasbench.posterior_graph/1", "sample_id": sample_id, "graph_digest": "sha256:" + "0" * 64,
                   "posterior_samples": 10, "replicons": [], "junctions": []}
            doc.update(change)
            return doc

        def with_posterior(content, role="posterior_graph"):
            post.write_text(json.dumps(content), encoding="utf-8")

            def add(payload):
                payload["results"][0]["outputs"].append({"path": "outputs/post.json", "role": role, "media_type": "application/json",
                                                         "producer": "my_tool 1", "sha256": digest(post), "size_bytes": post.stat().st_size})
            report = run(add)
            post.unlink()
            return report

        check("a sound posterior_graph output is accepted", with_posterior(posterior_doc(sample))["valid"])
        check("a posterior_graph output for another sample is rejected", codes(with_posterior(posterior_doc(others[0]))) == {"SUB_POSTERIOR_GRAPH"})
        check("a posterior_graph output that breaks the contract is rejected", codes(with_posterior(posterior_doc(sample, posterior_samples=0))) == {"SUB_POSTERIOR_GRAPH"})
        check("the same file under another role is only parsed", with_posterior(posterior_doc(sample, posterior_samples=0), role="notes")["valid"])
        check("the new code has a fix", submission_help.fix_for("SUB_POSTERIOR_GRAPH").startswith("Write it as plasbench.posterior_graph/1"))
        (bundle / "notes.txt").write_text("x", encoding="utf-8")
        check("an unlisted file is rejected", codes(run()) == {"SUB_FILE_UNLISTED"})
        (bundle / "notes.txt").unlink()
        run()
        target.write_text(target.read_text(encoding="utf-8").replace('"parameters": {}', '"parameters": {}, "parameters": {}'), encoding="utf-8")
        check("a duplicate JSON key is rejected", codes(submission.validate(target, panel_path=DETECTION)) == {"SUB_JSON"})
        run()
        check("a bundle cannot be accepted without its panel", codes(submission.validate(target)) == {"SUB_PANEL_REQUIRED"})
        done = cli("submission", "validate", target, "--panel", DETECTION, "--out", bundle / "validation.json")
        check("`plasbench submission validate` accepts the sound bundle", done.returncode == 0, done.stdout + done.stderr)
        check("it writes validation.json", (bundle / "validation.json").is_file() and json.loads((bundle / "validation.json").read_text(encoding="utf-8"))["valid"])
        again = cli("submission", "validate", target, "--panel", DETECTION, "--out", bundle / "validation.json")
        check("validating again accepts its own validation.json", again.returncode == 0, again.stdout + again.stderr)

    print("published submission fixtures")
    folders = sorted(p for p in (ROOT / "docs" / "benchmark-submission" / "fixtures").iterdir() if p.is_dir())
    check("there are valid and invalid fixtures", len(folders) >= 7 and any(f.name == "valid" for f in folders), folders)
    for folder in folders:
        report = submission.validate(folder / "submission.json", panel_path=DETECTION)
        found_codes = {i["code"] for i in report["issues"]}
        expected = set() if folder.name == "valid" else {folder.name.split("-", 1)[1]}
        check(f"fixture {folder.name} gives {sorted(expected) or 'no errors'}", found_codes == expected, report["errors"])
    schema = json.loads((ROOT / "docs" / "benchmark-submission" / "submission.schema.json").read_text(encoding="utf-8"))
    check("the submission schema and validator allow the same fields",
          set(schema["properties"]) == submission.MANIFEST_FIELDS | submission.OPTIONAL_FIELDS
          and set(schema["$defs"]["output"]["properties"]) == submission.OUTPUT_FIELDS)

    done = cli("panels", "validate", DETECTION)
    check("`plasbench panels validate` passes a shipped release", done.returncode == 0, done.stdout + done.stderr)

    print("the panel in the run manifest")
    saved = {k: os.environ.pop(k, None) for k in ("PLASBENCH_PANEL_MANIFEST", "PLASBENCH_PANEL_SELECTION_RULE")}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp)
            sheet = ROOT / base["cohort_sheet"]
            rows = write_manifest.sample_rows(sheet)
            check("a run with no panel says so", write_manifest.benchmark_panel_record(sheet, rows, [], results) == {"status": "not_declared"})
            os.environ["PLASBENCH_PANEL_MANIFEST"] = DETECTION.relative_to(ROOT).as_posix()
            os.environ["PLASBENCH_PANEL_SELECTION_RULE"] = "all rows"
            cwd = os.getcwd()
            os.chdir(results)
            try:
                record = write_manifest.benchmark_panel_record(sheet, rows, [], results)
            finally:
                os.chdir(cwd)
            check("a repository-relative panel path resolves from any working directory", record.get("valid") and record["panel_id"] == base["panel_id"], record)
            check("the run subset and strata are recorded", record["run_sample_count"] == len(rows) and set(record["strata_counts"]) == set(base["strata"]))
            (results / "run_manifest.json").write_text(json.dumps({"benchmark_panel": record}), encoding="utf-8")
            del os.environ["PLASBENCH_PANEL_MANIFEST"], os.environ["PLASBENCH_PANEL_SELECTION_RULE"]
            again = write_manifest.benchmark_panel_record(sheet, rows, [], results)
            check("re-writing the manifest keeps the declaration and selection rule", again.get("carried_forward") and again["selection_rule"] == "all rows", again)
            other = results / "other.tsv"
            other.write_text("sample_id\nsomething_else\n", encoding="utf-8")
            check("a different sample sheet does not inherit it", write_manifest.benchmark_panel_record(other, write_manifest.sample_rows(other), [], results) == {"status": "not_declared"})
    finally:
        for key, value in saved.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value

    print("metric audit ledger")
    summary = metric_audit.summary()
    check("every binning metric has a row and the provisional primary is named", summary["provisional_primary"] == ["lw_bin_f1"], summary["provisional_primary"])
    with tempfile.TemporaryDirectory() as tmp:
        ledger = Path(tmp) / "audit.tsv"
        text = metric_audit.DEFAULT.read_text(encoding="utf-8")
        for label, broken in (("a missing metric", "\n".join(text.splitlines()[:-1]) + "\n"),
                              ("approval without primary use", text.replace("review_pending\tprimary_provisional", "reviewed_primary\tprimary_provisional"))):
            ledger.write_text(broken, encoding="utf-8")
            try:
                metric_audit.load(ledger)
                check(f"{label} is rejected", False)
            except ValueError:
                check(f"{label} is rejected", True)

    print("release database pins")
    with tempfile.TemporaryDirectory() as tmp:
        registry = Path(tmp) / "pins.tsv"
        archive = Path(tmp) / "db.tar.gz"
        archive.write_bytes(b"database")
        header = "label\turl\tsha256\tbytes\tstatus\n"
        registry.write_text(header + "Platon database\thttps://example.org/db\t\t8\tunpinned\n", encoding="utf-8")
        check("an unpinned database blocks the tool that needs it", pins.problems(["platon"], registry))
        check("a tool without a database is not blocked", pins.problems(["plasmidspades"], registry) == [])
        registry.write_text(header + f"Platon database\thttps://example.org/db\t{digest(archive)}\t8\tpinned\n", encoding="utf-8")
        check("a pinned database with matching bytes passes", pins.problems(["platon"], registry) == [] and pins.verify_downloads([f"Platon database={archive}"], registry) == [])
        archive.write_bytes(b"tampered")
        check("changed bytes are caught", pins.verify_downloads([f"Platon database={archive}"], registry))
    workflow = (ROOT / ".github" / "workflows" / "real-tools.yml").read_text(encoding="utf-8")
    check("the weekly MOB-suite download is not refused for lacking a pin (tags only)",
          'if [ "${GITHUB_REF_TYPE}" = "tag" ]; then export PLASBENCH_REQUIRE_CHECKSUMS=1; fi' in workflow)

    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
