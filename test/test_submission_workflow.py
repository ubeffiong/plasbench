#!/usr/bin/env python3
"""From a finished run to a shared submission (python/submission_bundle.py, submission_intake.py, plasbench/submission_api.py): create, fix messages, package,
intake, scoring preparation, preview and publish. test_submission_score.sh runs the scoring and the panel-to-report path through the real scripts.

No network and no GitHub: publication runs against a recording stand-in for git and gh. Plain script; standard library only.
"""
import contextlib
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))
import benchmark_panels as panels  # noqa: E402
import benchmark_submission as contract  # noqa: E402
import submission_bundle as bundle  # noqa: E402
import submission_help  # noqa: E402
import submission_intake as intake  # noqa: E402
from plasbench import ai_ui, cli, exitcodes, netcheck, submission_api  # noqa: E402

DETECTION = ROOT / "cohorts" / "panels" / "teixeira2025-detection" / "1.0.1" / "panel.json"
ok = True


def check(label, condition, detail=""):
    global ok
    ok &= bool(condition)
    print(f"  {'PASS' if condition else 'FAIL'}: {label}" + (f"  {detail}" if detail and not condition else ""))


def refused(call, words):
    try:
        call()
    except bundle.BundleError as exc:
        return words in str(exc)
    return False


def fake_run(folder, samples):
    """A results folder as stage 4 leaves it: the first sample completed, the second predicted nothing, the third failed, the rest absent."""
    rows = ["sample\ttool\tstatus\tprediction_fasta\treason"]
    for sample, state, text in ((samples[0], "completed", ">contig_1\nACGTACGT\n"), (samples[1], "reused", ""), (samples[2], "failed", None)):
        reason = "see /home/someone/private/logs/x.log" if state == "failed" else ""
        rows.append(f"{sample}\tmy_tool\t{state}\t\t{reason}")
        if text is not None:
            (folder / sample).mkdir(parents=True)
            (folder / sample / "pred_my_tool.plasmid.fasta").write_bytes((text).encode("utf-8"))
    (folder / "tool_status.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (folder / "run_manifest.json").write_text(json.dumps({"tools": {}, "method_versions": {"my_tool": "2.1.0"},
                                                          "platform": {"system": "Linux-test", "python": "3.12.1 (main)"}}), encoding="utf-8")


print("every code has a fix, and the guide is the catalogue")
source = (ROOT / "python" / "benchmark_submission.py").read_text(encoding="utf-8")
used = set(re.findall(r'"(SUB_[A-Z_]+)"', source))
check("the validator's codes are exactly the catalogue's", used == set(submission_help.HELP), used ^ set(submission_help.HELP))
check("docs/SUBMISSION_TROUBLESHOOTING.md is current (python python/submission_help.py --write-doc)",
      submission_help.DOC.read_text(encoding="utf-8").replace("\r\n", "\n") == submission_help.render_doc())
bad = contract.validate(ROOT / "docs" / "benchmark-submission" / "fixtures" / "invalid-SUB_CHECKSUM" / "submission.json", panel_path=DETECTION)
text = contract.render_text(bad)
check("a rejection reads as problem, then fix", text.startswith("REJECTED: 1 problem") and "[SUB_CHECKSUM]" in text and "Fix: " + submission_help.fix_for("SUB_CHECKSUM") in text, text)
with tempfile.TemporaryDirectory() as t:
    missing = contract.validate(Path(t) / "submission.json", panel_path=DETECTION)
    check("a missing manifest is a missing file, not bad JSON", [i["code"] for i in missing["issues"]] == ["SUB_FILE_MISSING"], missing["errors"])
    gone = contract.validate(ROOT / "docs" / "benchmark-submission" / "fixtures" / "valid" / "submission.json", panel_path=Path(t) / "panel.json")
    check("a missing panel file is named plainly", any("there is no panel file" in e for e in gone["errors"]) and not any("Errno" in e or "WinError" in e for e in gone["errors"]), gone["errors"])
check("a rejection has its own meaning in the window and the AI's diagnosis", "rejected" in exitcodes.explain(contract.REJECTED_EXIT, "submission") and "rejected" not in exitcodes.explain(3, "run"))

_p, panel, ids = bundle.panel_release(DETECTION)
with tempfile.TemporaryDirectory() as t:
    t = Path(t).resolve()
    results, out = t / "results", t / "bundle"
    results.mkdir()
    fake_run(results, ids)
    profile = {"tool": "my_tool", "tool_source": "release:v2.1.0", "output_unit": "contig_calls", "license": "CC-BY-4.0"}
    print("create")
    check("a moving tool source is refused before anything is written", refused(lambda: bundle.create(DETECTION, results, out, dict(profile, tool_source="latest")), "unchangeable") and not out.exists())
    check("a tool the run does not hold is refused, naming those it has", refused(lambda: bundle.create(DETECTION, results, out, dict(profile, tool="other")), "my_tool"))
    check("a folder that is not a run is refused", refused(lambda: bundle.create(DETECTION, t, out, profile), "tool_status.tsv"))
    done = bundle.create(DETECTION, results, out, profile)
    payload = json.loads((out / "submission.json").read_text(encoding="utf-8"))
    by_id = {r["sample_id"]: r for r in payload["results"]}
    check("the created bundle is accepted", done["report"]["valid"], done["report"]["errors"])
    check("every panel sample has a result", sorted(by_id) == sorted(ids) and payload["evaluation"]["sample_ids"] == ids)
    check("completed, empty, failed and absent samples keep their meaning",
          by_id[ids[0]]["status"] == "completed" and by_id[ids[1]]["outputs"][0]["empty_prediction"] is True
          and by_id[ids[2]]["status"] == "failed" and by_id[ids[3]]["status"] == "skipped", by_id)
    check("local paths do not travel in reasons", "someone" not in json.dumps(payload) and "<local path>" in by_id[ids[2]]["reason"], by_id[ids[2]])
    check("version and environment come from the run", payload["tool"]["version"] == "2.1.0" and payload["runtime_environment"]["os"] == "Linux-test")
    check("an undeclared panel is pointed out", any("not declared against this panel" in n for n in done["notes"]), done["notes"])
    check("a used bundle folder is not overwritten", refused(lambda: bundle.create(DETECTION, results, out, profile), "already exists"))
    check("no half-written folder is left behind", not list(t.glob(".bundle-*")))

    print("package")
    first = bundle.package(out / "submission.json", DETECTION, t / "a.zip")
    second = bundle.package(out / "submission.json", DETECTION, t / "b.zip")
    names = zipfile.ZipFile(t / "a.zip").namelist()
    check("the archive holds the listed files, the manifest and the verdict", "submission.json" in names and "validation.json" in names and len(names) == 6 and sum(n.endswith("/run_metrics.tsv") for n in names) == 2, names)
    check("the same bundle gives the same archive", first["sha256"] == second["sha256"])
    check("an existing archive is not overwritten", refused(lambda: bundle.package(out / "submission.json", DETECTION, t / "a.zip"), "already exists"))
    check("the archive may not go inside the bundle", refused(lambda: bundle.package(out / "submission.json", DETECTION, out / "c.zip"), "outside"))

    print("intake")
    archive = t / "archive"
    taken = intake.ingest(t / "a.zip", DETECTION, archive)
    stored = Path(taken["folder"])
    check("a zip is verified and stored by its content digest", taken["state"] == "ingested" and stored.name == taken["digest"] and (stored / "intake.json").is_file(), taken)
    check("the stored copy is read-only", all(not (f.stat().st_mode & 0o222) for f in stored.rglob("*") if f.is_file() and f.name != "history.jsonl"))
    again = contract.validate(stored / "submission.json", panel_path=DETECTION)
    check("a stored intake copy can be validated again (its intake files are not unlisted)", again["valid"], again["errors"])
    out_of = lambda *roles: [{"path": f"{i}.fasta", "role": r} for i, r in enumerate(roles)]
    check("the predicted FASTA is chosen by its role, never the first file", intake.predicted_fasta(out_of("chromosome_sequences", "plasmid_records"), "plasmid_bins")["path"] == "1.fasta"
          and intake.predicted_fasta(out_of("chromosome_sequences"), "plasmid_bins") is None and intake.predicted_fasta(out_of("a", "b"), "plasmid_bins") is None)
    # An intake that was killed leaves its lock and its staging folder; the next one takes over and clears them.
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    (archive / ".lock").write_text(json.dumps({"pid": gone.pid, "host": socket.gethostname()}), encoding="utf-8")
    (archive / ".incoming-old").mkdir()
    intake.ingest(out / "submission.json", DETECTION, archive)
    check("a killed intake's lock and staging folder are cleared", not (archive / ".lock").exists() and not (archive / ".incoming-old").exists())
    (archive / ".lock").write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname()}), encoding="utf-8")
    check("a running intake's lock is respected", refused(lambda: intake.ingest(out / "submission.json", DETECTION, archive), "another intake"))
    (archive / ".lock").unlink()
    check("the same content is not stored twice", intake.ingest(out / "submission.json", DETECTION, archive)["state"] == "already ingested" and len(intake.read_index(archive)) == 1)
    for name, change, words in (("same ID, other content", lambda p: p.update(license="CC0-1.0"), "different content"),
                                ("same files, other ID", lambda p: p.update(submission_id="another"), "already ingested as")):
        shutil.rmtree(t / "copy", ignore_errors=True)
        shutil.copytree(out, t / "copy")
        changed = json.loads((t / "copy" / "submission.json").read_text(encoding="utf-8"))
        change(changed)
        (t / "copy" / "submission.json").write_text(json.dumps(changed), encoding="utf-8")
        check(f"{name} is refused", refused(lambda: intake.ingest(t / "copy" / "submission.json", DETECTION, archive), words))
    for bad_name in ("../escape.txt", "/abs.txt", "C:/drive.txt", "a/../../b.txt"):
        with zipfile.ZipFile(t / "bad.zip", "w") as handle:
            handle.writestr(bad_name, "x")
        check(f"a zip holding {bad_name} is refused", refused(lambda: intake.ingest(t / "bad.zip", DETECTION, archive), "unsafe file name"))
    link = zipfile.ZipInfo("link")
    link.external_attr = 0o120777 << 16
    with zipfile.ZipFile(t / "bad.zip", "w") as handle:
        handle.writestr(link, "/etc/passwd")
    check("a zip holding a symbolic link is refused", refused(lambda: intake.ingest(t / "bad.zip", DETECTION, archive), "symbolic link"))
    (t / "bad.zip").write_bytes(b"not a zip")
    check("a broken zip is refused plainly", refused(lambda: intake.ingest(t / "bad.zip", DETECTION, archive), "cannot unpack"))
    check("no rejected intake leaves anything behind", sorted(p.name for p in archive.iterdir()) == ["index.tsv", "teixeira2025-detection"], list(archive.iterdir()))

    print("scoring preparation")
    env = intake.prepare(out / "submission.json", DETECTION, t / "scoring")
    prepared = t / "scoring" / "results"
    check("predictions are laid out as stage 4 leaves them", (prepared / ids[0] / "pred_my_tool.plasmid.fasta").is_file() and (prepared / ids[0] / ".my_tool.complete").is_file())
    check("contig-level metrics, which need the submitter's assembly, are switched off", env["RUN_CONTIG_CLASSIFICATION"] == "0" and env["RUN_COPY_NUMBER"] == "0")
    check("a tool the registry does not know is declared from the panel", "\nmy_tool\t" in (prepared / "capabilities.tsv").read_text(encoding="utf-8"))
    check("only samples with a prediction are scored", len((prepared / "sheet.tsv").read_text(encoding="utf-8").strip().splitlines()) == 3)
    for item in stored.rglob("*"):
        if item.is_file():
            item.chmod(0o644)          # so the temporary folder can be removed on Windows

    print("publication")
    calls, copied = [], []

    def stand_in(argv, cwd=None):
        calls.append(argv)
        if argv[1:3] == ["repo", "clone"]:
            Path(argv[4]).mkdir(parents=True)
        if "add" in argv and "--force" in argv:
            copied.extend(sorted(p.relative_to(cwd).as_posix() for p in Path(cwd).rglob("*") if p.is_file()))
        if argv[1:3] == ["api", "user"]:
            return 0, "contributor", ""
        if argv[1:3] == ["pr", "create"]:
            return 0, "https://github.com/owner/subs/pull/1", ""
        return 0, "", ""

    def submit(**kw):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = bundle.submit(out / "submission.json", DETECTION, "owner/subs", run=stand_in, gh="gh", git="git", **kw)
        return code, output.getvalue()

    code, shown = submit(dry_run=True)
    check("a dry run shows what would be public and sends nothing", code == 0 and not calls and "public" in shown and "outputs/" in shown, shown)
    code, shown = submit(ask=lambda question: "no")
    check("without the word of confirmation nothing is sent (exit 21)", code == 21 and not calls, (code, calls))
    sys_stdin, sys.stdin = sys.stdin, io.StringIO("")
    code, shown = submit()
    sys.stdin = sys_stdin
    check("an unattended run without --yes sends nothing", code == 21 and not calls)
    url = bundle.publish(bundle.plan_submission(out / "submission.json", DETECTION, "owner/subs"), run=stand_in, gh="gh", git="git")
    verbs = [" ".join(c[1:3]) for c in calls]
    check("a contributor's submission goes through a fork to a pull request", url.endswith("/pull/1") and "repo fork" in verbs and verbs[-1] == "pr create", verbs)
    check("the pushed files are the bundle's, in the submission's folder", len(copied) == 5 and all(c.startswith("submissions/teixeira2025-detection/1.0.1/") for c in copied), copied)
    check("nothing is force-pushed and no global git setting is changed", not any("--force" in c and "push" in c for c in calls) and not any("config" in c or "setup-git" in c for c in calls), calls)
    check("a failing step is reported", refused(lambda: bundle.publish(bundle.plan_submission(out / "submission.json", DETECTION, "owner/subs"),
                                                                        run=lambda argv, cwd=None: (1, "", "not signed in"), gh="gh", git="git"), "not signed in"))
    local, os.environ[bundle.REPO_SETTING] = os.environ.pop(bundle.REPO_SETTING, None), ""
    if not bundle.local_setting(bundle.REPO_SETTING):
        check("no repository set is explained", refused(bundle.submissions_repo, "no submissions repository"))
    del os.environ[bundle.REPO_SETTING]
    if local is not None:
        os.environ[bundle.REPO_SETTING] = local
    check("a repository must be owner/name", refused(lambda: bundle.submissions_repo("https://github.com/o/r"), "owner/name"))

    def edited(change):
        copy = json.loads((out / "submission.json").read_text(encoding="utf-8"))
        change(copy)
        (out / "submission.json").write_text(json.dumps(copy), encoding="utf-8")

    original = (out / "submission.json").read_bytes()
    edited(lambda p: p.pop("license"))
    check("publishing needs a license", refused(lambda: bundle.plan_submission(out / "submission.json", DETECTION, "owner/subs"), "license"))
    (out / "submission.json").write_bytes(original)
    edited(lambda p: p.update(parameters={"database": "/home/someone/db"}))
    check("a local path in the bundle blocks publication", refused(lambda: bundle.plan_submission(out / "submission.json", DETECTION, "owner/subs"), "local file path"))
    (out / "submission.json").write_bytes(original)
    edited(lambda p: p.update(citation="ask someone@example.org"))
    check("an undeclared e-mail address blocks publication", refused(lambda: bundle.plan_submission(out / "submission.json", DETECTION, "owner/subs"), "e-mail"))
    edited(lambda p: p.update(contact="someone@example.org"))
    check("the declared contact is accepted", bundle.plan_submission(out / "submission.json", DETECTION, "owner/subs")["contact"] == "someone@example.org")
    (out / "submission.json").write_bytes(original)

    print("setup window")
    options = submission_api.get(ROOT, "submission/options", {})
    check("the page lists the panel releases, each with its state", len(options["panels"]) >= 3 and all({"path", "valid", "samples"} <= set(p) for p in options["panels"]))
    tools = submission_api.get(ROOT, "submission/run", {"results": str(results)})["tools"]
    check("the page lists a run's tools with their completion", tools[0]["tool"] == "my_tool" and tools[0]["completed"] == 2 and tools[0]["samples"] == 3, tools)
    made = submission_api.post(ROOT, "submission/create", {"panel": str(DETECTION), "results": str(results), "tool": "my_tool", "tool_source": "release:v2.1.0",
                                                           "output_unit": "contig_calls", "license": "CC0-1.0", "out": str(t / "ui-bundle"), "databases": "db=1=" + "a" * 64})
    check("the page creates an accepted bundle", made["report"]["valid"] and "ACCEPTED" in made["text"], made["report"]["errors"])
    preview = submission_api.post(ROOT, "submission/preview", {"panel": str(DETECTION), "manifest": made["manifest"], "repo": "owner/subs"})
    check("preview gives the exact confirmed command", preview["argv"][:2] == ["submission", "submit"] and preview["argv"][-1] == "--yes" and "owner/subs" in preview["argv"], preview["argv"])
    parsed = cli.build_parser().parse_args(preview["argv"])
    check("that command parses", parsed.submission_action == "submit" and parsed.yes)
    check("the AI help may open the page", "submit" in ai_ui.VIEWS and "submit" in ai_ui.VIEW_NAMES)

    print("command line")
    command = cli.submission_command(cli.build_parser().parse_args(["submission", "create", "--panel", str(DETECTION), "--results-dir", str(results), "--tool", "my_tool",
                                                                      "--tool-source", "release:v2.1.0", "--output-unit", "contig_calls", "--out", str(t / "cli-bundle")]))
    run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    check("`plasbench submission create` builds an accepted bundle", run.returncode == 0 and "ACCEPTED" in run.stdout, run.stdout + run.stderr)
    run = subprocess.run([sys.executable, "-m", "plasbench", "run", "--submit-profile", str(t / "none.json")], cwd=ROOT, capture_output=True, text=True)
    check("--submit-profile without a panel stops before any run", run.returncode == 2 and "--panel-manifest" in run.stderr, run.stderr[-300:])

    print("submit after a run")
    sheet = t / "sheet.tsv"
    sheet.write_text("sample_id\n" + ids[0] + "\n", encoding="utf-8")
    saved = t / "profile.json"
    saved.write_text(json.dumps(profile), encoding="utf-8")
    steps = []
    real = cli.run, cli.run_in_runtime, cli.chosen_runtime
    cli.run_in_runtime = lambda *a, **k: 0                       # the benchmark itself
    cli.run = lambda command, root, env=None: steps.append(command) or 21
    cli.chosen_runtime = lambda *a, **k: "conda"
    try:
        for extra in ([], ["--submit-yes"]):
            output = io.StringIO()
            try:
                with contextlib.redirect_stdout(output):
                    cli.main(["--project-root", str(ROOT), "run", "6", "--samples", str(sheet), "--results-dir", str(results), "--panel-manifest", str(DETECTION),
                              "--submit-profile", str(saved), "--no-report-prompt", *extra])
            except SystemExit as exc:
                code = exc.code
            sent = steps[-1] if steps else []
            check(f"after a successful run the submission step starts {'confirmed' if extra else 'unconfirmed'}",
                  sent[1:3] == ["python/submission_bundle.py", "submit"] and ("--yes" in sent) == bool(extra) and str(results) in sent, sent)
            check("an unconfirmed submission says the results are complete", code == 21 and "results are complete" in output.getvalue(), (code, output.getvalue()[-300:]))
    finally:
        cli.run, cli.run_in_runtime, cli.chosen_runtime = real

table = netcheck.command_table(ROOT / "config" / netcheck.CATALOGUE_NAME)
check("publishing is network-gated only when confirmed", table.get(("submission", "submit"), {}).get("flag") == "--yes", table.get(("submission", "submit")))
check("submissions/ is not committed by accident", "/submissions/" in (ROOT / ".gitignore").read_text(encoding="utf-8"))

print()
if not ok:
    print("SUBMISSION WORKFLOW TESTS FAILED")
    sys.exit(1)
print("ALL SUBMISSION WORKFLOW TESTS PASSED")
