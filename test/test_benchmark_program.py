#!/usr/bin/env python3
"""The external benchmark program beyond the contracts: protocol decisions, panel release lifecycle, baselines, holdout exposure audit, submission
states and intake checks, the submissions-repository check, the panel report and the release gate. Offline; standard library only.
"""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import benchmark_panels as panels  # noqa: E402
import benchmark_policy as policy  # noqa: E402
import benchmark_submission as contract  # noqa: E402
import build_html_report  # noqa: E402
import check_submission_pr  # noqa: E402
import make_submissions_repo  # noqa: E402
import submission_add  # noqa: E402
import sync_submissions  # noqa: E402
import panel_baseline  # noqa: E402
import panel_exposure_audit as exposure  # noqa: E402
import panel_report  # noqa: E402
import panel_summary  # noqa: E402
import release_gate  # noqa: E402
import release_rehearsal  # noqa: E402
import submission_bundle as bundle  # noqa: E402
import submission_intake as intake  # noqa: E402
import submission_states as states  # noqa: E402

DETECTION = release_rehearsal.DETECTION
ok = True


def check(label, condition, detail=""):
    global ok
    ok &= bool(condition)
    print(f"  {'PASS' if condition else 'FAIL'}: {label}" + (f"  {detail}" if detail and not condition else ""))


def raises(call, words, kind=Exception):
    try:
        call()
    except kind as exc:
        return words in str(exc)
    return False


with tempfile.TemporaryDirectory() as temporary:
    t = Path(temporary).resolve()

    print("protocol decisions")
    rows = policy.load()
    check("every decision has a valid value", len(rows) == len(policy.CHECKS))
    text = policy.PATH.read_text(encoding="utf-8")
    for name, change, words in (("a ratified row without a name", text.replace("local\tproposed", "local\tratified"), "decided_on"),
                                ("a bad value", text.replace("min_stratum_size\t5", "min_stratum_size\tfive"), "invalid value"),
                                ("a removed decision", "\n".join(x for x in text.splitlines() if not x.startswith("intake_hosting")), "missing decision")):
        (t / "policy.tsv").write_text(change, encoding="utf-8")
        check(f"{name} is refused", raises(lambda: policy.load(t / "policy.tsv"), words, ValueError))
    done = subprocess.run([sys.executable, str(ROOT / "python" / "benchmark_policy.py"), "--require-ratified"], capture_output=True, text=True)
    check("undecided rows are reported, not assumed decided", done.returncode == 1 and "proposed" in done.stdout)

    print("panel release lifecycle")
    tree = t / "tree"
    for folder in ("cohorts", "python", "config"):
        shutil.copytree(ROOT / folder, tree / folder, ignore=shutil.ignore_patterns("__pycache__", "local.env"))
    real_root, panels.ROOT = panels.ROOT, tree
    try:
        directory = tree / "cohorts" / "panels" / "teixeira2025-detection"
        source = directory / "1.0.1" / "panel.json"
        (directory / "1.0.1" / "panel.lock.json").unlink()
        report = panels.validate(source)
        check("a released lock that was deleted is an error", any("removed or replaced" in e for e in report["errors"]), report["errors"])
        check("and the release cannot be relocked", raises(lambda: panels.write_lock(source), "do not relock", ValueError))
        drafted = panels.draft(directory / "1.0.0" / "panel.json", "1.1.0")
        manifest = json.loads(drafted.read_text(encoding="utf-8"))
        selection = json.loads((drafted.parent / "selection.json").read_text(encoding="utf-8"))
        check("a draft is a candidate with counted strata", manifest["status"] == "candidate" and selection["selected"] == 5 and selection["strata_counts"], selection)
        manifest["status"] = "public_regression"
        drafted.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        check("a new release with TODOs cannot be locked", raises(lambda: panels.write_lock(drafted), "cannot be locked yet", ValueError))
        for name in ("selection.json", "limitations.md"):
            file = drafted.parent / name
            file.write_text(file.read_text(encoding="utf-8").replace("TODO", "stated"), encoding="utf-8")
        manifest.update(curator="Test curator", rights="Public records; reuse under the source terms.")
        drafted.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        (drafted.parent / "limitations.md").write_text("see /home/someone/notes\n", encoding="utf-8")
        check("a local path blocks the lock", raises(lambda: panels.write_lock(drafted), "local file path", ValueError))
        (drafted.parent / "limitations.md").write_text("Five isolates.\n", encoding="utf-8")
        panels.write_lock(drafted)
        check("a complete release locks and enters the ledger", panels.validate(drafted)["valid"] and ("teixeira2025-detection", "1.1.0") in panels.read_ledger(),
              panels.validate(drafted)["errors"])
        (drafted.parent / "limitations.md").write_text("changed\n", encoding="utf-8")
        check("a changed locked report fails", not panels.validate(drafted)["valid"])
    finally:
        panels.ROOT = real_root

    class Answer:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    import urllib.error
    check("online checks report reachable sources", {r["state"] for r in panels.online_checks(DETECTION, opener=lambda r: Answer())} == {"reachable"})

    def refuse(request):
        raise urllib.error.HTTPError(request.full_url, 403, "no", {}, None)

    check("a publisher refusing a robot is not called missing", {r["state"] for r in panels.online_checks(DETECTION, opener=refuse)} == {"refused"})

    print("summaries and baselines")
    results = t / "run"
    ids = release_rehearsal.synthetic_run(results, DETECTION)
    cohort, _c = panels.read_tsv(ROOT / "cohorts" / "pub-teixeira2025.tsv")
    summary = panel_summary.summarise(results, cohort, "classification", ["organism"], 5)
    overall = summary["tools"][0]["overall"]
    check("the overall mean covers every sample", overall["scored"] == 5 and overall["mean"] is not None, overall)
    check("a small stratum keeps its denominator and withholds its mean", all(c["mean"] is None and c["state"] == "withheld_small_group" and c["expected"] >= 1
                                                                             for c in summary["tools"][0]["strata"]["organism"]))
    lines = (results / "scores.tsv").read_text(encoding="utf-8").splitlines()
    (results / "scores.tsv").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    missing = panel_summary.summarise(results, cohort, "classification", [], 1)["tools"][0]["overall"]
    check("an unscored sample is counted, not scored as zero", missing["scored"] == 4 and missing["unscored"] == 1 and missing["mean"] > 0.4, missing)
    check("a synthetic run is not a baseline", raises(lambda: panel_baseline.snapshot(DETECTION, results), "synthetic", panel_baseline.BaselineError))
    target = panel_baseline.write(DETECTION, results, "first", allow_synthetic=True, out_dir=t / "baselines")
    stored = target.read_text(encoding="utf-8")
    check("a baseline records identities and no local path", '"lock_sha256"' in stored and str(t).replace("\\", "\\\\") not in stored)
    check("a recorded baseline is not overwritten", raises(lambda: panel_baseline.write(DETECTION, results, "first", True, t / "baselines"), "not overwritten", panel_baseline.BaselineError))
    newer = json.loads(stored)
    newer["tool"]["rehearsal_tool"] = "2.0"
    newer["results"]["rehearsal_tool"]["per_sample"][ids[0]] = 0.1
    compared = panel_baseline.compare(json.loads(stored), newer)
    check("drift is classified and explains a change", "tool" in compared["differences"] and compared["results_changed"] and compared["explained"], compared)

    print("panel report")
    (results / "scores.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    written = panel_report.write(results)
    check("the run card, tool evidence and metric inventory are written", written["state"] == "shown" and written["run_card"]["release"] == "1.0.1"
          and "no PlasBench validation" in written["tools"][0]["validation_evidence"] and written["metric_inventory"]["metrics"])
    check("paper evidence is linked with its population and digest", any(e["kind"] == "paper_outcomes" and e["population"] == "250" and e["sha256"] for e in written["source_evidence"]))
    check("adapter checks are never called real validation", "no committed real-tool run record" in panel_report.tool_evidence(["mob_recon"], t / "none")["mob_recon"])
    html = build_html_report.panel_results_html(results)
    check("the report shows denominators and withheld strata", "of 5 isolates scored" in html and "withheld (small group)" in html)
    manifest = json.loads((results / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["benchmark_panel"]["visibility"] = "private_holdout"
    (results / "run_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    private = panel_report.write(results)
    published = (results / panel_report.BUNDLE).read_text(encoding="utf-8")
    check("a non-public panel publishes no sample or stratum result", private["state"] == "withheld" and not (results / panel_report.SUMMARY).exists()
          and not private["downloads"] and not any(sample in published for sample in ids))
    check("the report says withheld, not missing", "withheld" in build_html_report.panel_results_html(results))
    manifest["benchmark_panel"] = {"status": "not_declared"}
    (results / "run_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    check("a rerun without a panel removes the old panel files", panel_report.write(results) is None and not (results / panel_report.BUNDLE).exists())

    print("holdout exposure audit")
    holdout, key, log = t / "holdout.tsv", t / "key", t / "access.jsonl"
    key.write_text("k" * 32, encoding="utf-8")
    header = "sample_id\tassembly_accession\tbiosample\tbioproject\n"
    holdout.write_text(header + "secret_one\tGCA_900000001.1\tSAMN90000001\tPRJNA900001\n", encoding="utf-8")
    database = t / "db.txt"
    database.write_text("GCA_000000000.1\n", encoding="utf-8")
    public = t / "public.tsv"
    public.write_text(header + "p\tGCA_000000009.1\tSAMN00000009\tPRJNA000009\n", encoding="utf-8")
    audit = lambda **kw: exposure.audit(holdout, key, **dict({"public_sheets": [public], "databases": {"db": database}}, **kw))
    check("no overlap with every list supplied reads independent", audit()["verdict"] == "independent", audit())
    check("a missing database list reads unknown, never independent", audit(databases=None)["verdict"] == "unknown")
    public.write_text(header + "p\tGCF_900000001.2\tSAMN00000009\tPRJNA000009\n", encoding="utf-8")
    found = audit()
    check("the same assembly under another prefix or version is an overlap", found["verdict"] == "overlap_detected", found)
    check("the report carries no sample identity", "secret_one" not in json.dumps(found) and found["overlaps"][0]["disposition"] == "pending")
    public.write_text(header + "p\tGCA_000000009.1\tSAMN00000009\tPRJNA900001\n", encoding="utf-8")
    check("a shared study only is partial", audit()["verdict"] == "partially_independent")
    check("a holdout inside the repository is refused", raises(lambda: exposure.audit(ROOT / "cohorts" / "pub-teixeira2025.tsv", key), "outside", exposure.ExposureError))
    exposure.append_log(log, "h@1.0.0", "steward", "access", "annual review")
    exposure.append_log(log, "h@1.0.0", "steward", "retire", "published by accident")
    check("the access log chain verifies and records retirement", not exposure.verify_log(log) and exposure.retired(log, "h@1.0.0"))
    log.write_text(log.read_text(encoding="utf-8").replace("annual review", "nothing"), encoding="utf-8")
    check("an edited log entry is detected and nothing more is appended", exposure.verify_log(log) and raises(lambda: exposure.append_log(log, "h", "a", "access", "x"), "damaged", exposure.ExposureError))

    print("submission checks and states")
    run = t / "sub-run"
    release_rehearsal.synthetic_run(run, DETECTION)
    profile = {"tool": "rehearsal_tool", "tool_source": "release:v1.0", "output_unit": "contig_calls", "license": "CC0-1.0", "contact": "x"}
    made = bundle.create(DETECTION, run, t / "bundle", profile)
    check("a created bundle is linked from the run folder and its manifest", json.loads((run / "run_manifest.json").read_text(encoding="utf-8"))["submissions"][0]["submission_sha256"] == contract.sha256(made["manifest"]))
    plasmid_bins = t / "bins"
    plasmid_bins.mkdir()
    fasta = plasmid_bins / "p.fasta"
    fasta.write_text(">c1\nACGT\n", encoding="utf-8")
    table = plasmid_bins / "b.tsv"
    table.write_text("bin_id\tsequence_id\nb1\tc1\n", encoding="utf-8")
    check("a sound bins table passes its contract", contract.contract_problems("plasmid_bins", table, [fasta]) == [])
    table.write_text("bin\tcontig\nb1\tc1\n", encoding="utf-8")
    check("missing columns are named", "lacks column" in contract.contract_problems("plasmid_bins", table, [fasta])[0])
    table.write_text("bin_id\tsequence_id\nb1\tzzz\n", encoding="utf-8")
    check("an identifier absent from the FASTA is named", "zzz" in contract.contract_problems("plasmid_bins", table, [fasta])[0])
    check("the wrong format for a unit is refused", contract.contract_problems("plasmid_records", table, []))
    labels = plasmid_bins / "l.tsv"
    labels.write_text("sequence_id\tlabel\nc1\tplasmid\nc2\tchromosome\n", encoding="utf-8")
    contigs = plasmid_bins / "contigs.fasta"
    contigs.write_text(">c1\nAAAA\n>c2\nCCCC\n", encoding="utf-8")
    outputs = [{"role": "contig_labels", "path": "l.tsv"}, {"role": "assembly_contigs", "path": "contigs.fasta"}]
    derived = intake.derived_fasta(plasmid_bins, outputs, plasmid_bins / "derived.fasta")
    check("a label table with its contigs gives the predicted FASTA", derived.read_text(encoding="utf-8") == ">c1\nAAAA\n", derived.read_text(encoding="utf-8"))
    check("without the contigs nothing is invented", intake.derived_fasta(plasmid_bins, outputs[:1], plasmid_bins / "x.fasta") is None)
    archive = t / "archive"
    taken = intake.ingest(made["manifest"], DETECTION, archive)
    sid, folder = taken["submission_id"], Path(taken["folder"])
    check("intake records received then schema_valid", [e["to"] for e in states.history(folder)] == ["received", "schema_valid"])
    check("normalized results name their source hashes", "main_output_sha256" in (folder / "normalized.tsv").read_text(encoding="utf-8"))
    check("publishing cannot skip scoring", raises(lambda: intake.set_state(archive, sid, "published", "curator", "x"), "cannot go from", states.StateError))
    check("a change needs an actor and a reason", raises(lambda: intake.set_state(archive, sid, "scored_private", "", ""), "who made it", states.StateError))
    check("only published submissions are listed", "No submission has been published" in states.render_listing(intake.listing(archive)))
    intake.set_state(archive, sid, "scored_private", "curator", "scored")
    intake.set_state(archive, sid, "published", "curator", "approved")
    check("a published one appears in the listing", sid in states.render_listing(intake.listing(archive)))
    exported = intake.export(archive, sid, t / "export.zip")
    intake.ingest(exported, DETECTION, t / "other", trust_history=True)
    check("the state survives export and import of your own archive", intake.listing(t / "other")[0]["state"] == "published")
    intake.ingest(exported, DETECTION, t / "untrusted")
    check("a sender's history is ignored by default", intake.listing(t / "untrusted")[0]["state"] == "schema_valid")
    history = folder / "history.jsonl"
    history.write_text(history.read_text(encoding="utf-8").replace("approved", "forged"), encoding="utf-8")
    check("an edited history is reported as damaged", intake.listing(archive)[0]["state"] == "history_damaged")
    with zipfile.ZipFile(t / "broken.zip", "w") as handle:
        handle.writestr("submission.json", "{}")
    check("a refused intake leaves an auditable record and no content", raises(lambda: intake.ingest(t / "broken.zip", DETECTION, archive), "not accepted", bundle.BundleError)
          and len(list((archive / "rejected").glob("*/record.json"))) == 1)
    bare = bundle.create(DETECTION, run, t / "bare", {k: v for k, v in profile.items() if k != "contact"})
    check("missing provenance is a state of its own", intake.ingest(bare["manifest"], DETECTION, t / "third")["state"] == "ingested"
          and intake.listing(t / "third")[0]["state"] == "provenance_incomplete")

    print("submissions repository check")
    repo = t / "repo"
    sid_folder = json.loads(Path(made["manifest"]).read_text(encoding="utf-8"))["submission_id"]
    base = f"submissions/teixeira2025-detection/1.0.1/{sid_folder}"
    shutil.copytree(t / "bundle", repo / base)
    added = [("A", p.relative_to(repo).as_posix()) for p in (repo / base).rglob("*") if p.is_file()]
    check("a new accepted folder passes", check_submission_pr.check(repo, added) == [], check_submission_pr.check(repo, added))
    check("changing an earlier file fails", any("only new files" in p for p in check_submission_pr.check(repo, [("M", added[0][1])])))
    check("a file outside submissions/ fails", any("belong in" in p for p in check_submission_pr.check(repo, [("A", ".github/workflows/x.yml")])))
    twice = added + [("A", f"submissions/teixeira2025-detection/1.0.1/another/submission.json")]
    (repo / "submissions/teixeira2025-detection/1.0.1/another").mkdir()
    (repo / "submissions/teixeira2025-detection/1.0.1/another/submission.json").write_text("{}", encoding="utf-8")
    check("two submissions in one pull request fail", any("one submission per pull request" in p for p in check_submission_pr.check(repo, twice)))
    shutil.rmtree(repo / "submissions/teixeira2025-detection/1.0.1/another")
    check("the curator's own change outside submissions/ passes", check_submission_pr.check(repo, [("M", "RULES.md")], maintenance=True) == [])
    check("a contributor cannot use that, and it never covers submissions", check_submission_pr.check(repo, [("M", "RULES.md")])
          and check_submission_pr.check(repo, [("M", added[0][1])], maintenance=True))
    original = (repo / base / "submission.json").read_bytes()
    for label, change, words in (("an unaccepted license", {"license": "All rights reserved"}, "license must be one of"),
                                 ("no attribution", {"contact": None}, "contact or a citation")):
        data = json.loads(original)
        data.update(change)
        data = {k: v for k, v in data.items() if v is not None}
        (repo / base / "submission.json").write_text(json.dumps(data), encoding="utf-8")
        check(f"{label} fails", any(words in p for p in check_submission_pr.check(repo, added)))
    (repo / base / "submission.json").write_bytes(original)

    print("the repository and its listing")
    ref = "0" * 40
    made_repo = make_submissions_repo.make(t / "new-repo", ref, "curator-name", "owner/subs")
    workflow = (made_repo / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
    texts = "".join(p.read_text(encoding="utf-8") for p in made_repo.rglob("*") if p.is_file())
    check("the generated repository is pinned, owned and free of placeholders", ref in workflow and "PLASBENCH_REF " not in workflow and "CURATOR/REPOSITORY" not in texts
          and (made_repo / ".github" / "CODEOWNERS").read_text(encoding="utf-8") == "* @curator-name\n" and (made_repo / "RULES.md").is_file()
          and (made_repo / "WITHDRAWN.tsv").is_file() and (made_repo / ".gitattributes").is_file())
    for label, arguments, words in (("a branch name", ("main", "c", "o/r"), "40-character"), ("a bad curator", (ref, "@x y", "o/r"), "user name"),
                                    ("a URL as repository", (ref, "c", "https://github.com/o/r"), "owner/name")):
        check(f"{label} is refused", raises(lambda: make_submissions_repo.make(t / "other-repo", *arguments), words, ValueError) and not (t / "other-repo").exists())
    check("an existing folder is not overwritten", raises(lambda: make_submissions_repo.make(made_repo, ref, "c", "o/r"), "not an empty folder", ValueError))
    listing_doc = t / "EXTERNAL_SUBMISSIONS.md"
    empty = sync_submissions.sync(made_repo, "owner/subs", listing_doc)
    check("an empty repository lists nothing", empty["listed"] == 0 and "No submission has been accepted yet" in listing_doc.read_text(encoding="utf-8"))
    shutil.copytree(repo / "submissions" / "teixeira2025-detection", made_repo / "submissions" / "teixeira2025-detection", dirs_exist_ok=True)
    (made_repo / base / "extra.txt").unlink(missing_ok=True)
    git = lambda *a: subprocess.run(["git", "-C", str(made_repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *a],
                                    capture_output=True, text=True, check=True)
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "accept")
    head = git("rev-parse", "HEAD").stdout.strip()
    done = sync_submissions.sync(made_repo, "owner/subs", listing_doc)
    page = listing_doc.read_text(encoding="utf-8")
    check("an accepted folder is listed with its samples, date and a link at the commit", done["listed"] == 1 and done["changed"] and f"/tree/{head}/{base}" in page
          and "5 of 5" in page and "nothing here is a ranking" in page, (done, page))
    git("commit", "-q", "--allow-empty", "-m", "unrelated")
    check("an unrelated commit proposes no change", not sync_submissions.sync(made_repo, "owner/subs", listing_doc)["changed"])
    (made_repo / base / "extra.txt").write_text("x", encoding="utf-8")
    broken = sync_submissions.sync(made_repo, "owner/subs", listing_doc)
    check("a folder that no longer validates is left out and named, whatever its check said", broken["listed"] == 0 and "SUB_FILE_UNLISTED" in broken["skipped"][0], broken)
    (made_repo / base / "extra.txt").unlink()
    with open(made_repo / "WITHDRAWN.tsv", "a", encoding="utf-8") as handle:
        handle.write(f"{sid_folder}\t2026-12-01\tasked\n")
    gone = sync_submissions.sync(made_repo, "owner/subs", listing_doc)
    check("a withdrawn submission leaves the listing", gone["listed"] == 0 and "withdrawn" in gone["skipped"][0], gone)
    (made_repo / "WITHDRAWN.tsv").write_text("garbage\n", encoding="utf-8")
    check("a damaged withdrawal list stops the update", raises(lambda: sync_submissions.sync(made_repo, "owner/subs", listing_doc), "header", ValueError))
    print("curator adds a zip or a Zenodo record")
    (made_repo / "WITHDRAWN.tsv").write_text("submission_id\twithdrawn_on\treason\n", encoding="utf-8")
    shutil.rmtree(made_repo / "submissions" / "teixeira2025-detection")
    git("add", "-A")
    git("commit", "-q", "-m", "empty again")
    sent = Path(bundle.package(made["manifest"], DETECTION, t / "sent.zip")["archive"])
    add = lambda source=None, **kw: submission_add.prepare(source or sent, made_repo, kw.pop("submitter", "A. Contributor"), archive=t / "curator-archive", **kw)
    check("the submitter is a public name, never an e-mail address", raises(lambda: add(submitter="a@example.org"), "no e-mail", bundle.BundleError))
    check("only Zenodo is downloaded from", raises(lambda: add("https://example.org/x.zip"), "only Zenodo", bundle.BundleError))
    plan = add(via="email")
    record = json.loads((made_repo / plan["origin"]).read_text(encoding="utf-8"))
    check("a received zip is written with its origin and passes the repository check", record["received_via"] == "email" and "doi" not in record
          and (made_repo / plan["folder"] / "submission.json").is_file(), plan)
    check("the same one cannot be added twice", raises(lambda: add(via="email"), "already in the repository", bundle.BundleError))
    adds = [("A", name) for name in plan["files"]]
    check("a contributor cannot write an origin record", any("belong in" in p for p in check_submission_pr.check(made_repo, adds)))
    check("an origin record without its submission fails", check_submission_pr.check(made_repo, [("A", plan["origin"])], maintenance=True))
    calls = []

    def stand_in(argv, cwd=None):
        calls.append(argv)
        return 0, "main" if "--abbrev-ref" in argv else ("https://github.com/o/r/pull/2" if "pr" in argv else ""), ""

    url = submission_add.open_pull_request(plan, made_repo, run=stand_in, gh="gh", git="git")
    added_paths = next(c for c in calls if "add" in c)
    check("the pull request holds only this submission and returns to the starting branch", url.endswith("/pull/2") and added_paths[-2:] == [plan["folder"], plan["origin"]]
          and calls[-1] == ["git", "checkout", "main"] and not any("--force" in c and "push" in c for c in calls), calls)
    shutil.rmtree(made_repo / "submissions" / "teixeira2025-detection")
    (made_repo / plan["origin"]).unlink()

    import hashlib
    payload = sent.read_bytes()

    def zenodo(record_change=None, body=payload):
        entry = {"key": "bundle.zip", "size": len(payload), "checksum": "md5:" + hashlib.md5(payload).hexdigest(),
                 "links": {"self": "https://zenodo.org/api/records/7/files/bundle.zip/content"}}
        info = {"id": 7, "doi": "10.5281/zenodo.7", "files": [entry], "metadata": {"license": {"id": "cc-by-4.0"}}}
        if record_change:
            record_change(info)
        return lambda url: io.BytesIO(body if url.endswith("/content") else json.dumps(info).encode("utf-8"))

    for source in ("10.5281/zenodo.7", "https://doi.org/10.5281/zenodo.7", "https://zenodo.org/records/7"):
        check(f"{source} names record 7", submission_add.zenodo_record_id(source) == "7")
    check("a look-alike address is not Zenodo", submission_add.zenodo_record_id("https://zenodo.org.example.com/records/7") is None)
    for label, opener, words in (
            ("another record than asked", zenodo(lambda i: i.update(id=8)), "exact version"),
            ("two zips", zenodo(lambda i: i["files"].append(dict(i["files"][0], key="b.zip"))), "exactly one .zip"),
            ("a file hosted elsewhere", zenodo(lambda i: i["files"][0].update(links={"self": "https://evil.example/x"})), "somewhere else"),
            ("changed bytes", zenodo(body=payload[:-1] + b"x"), "does not match"),
            ("a longer download", zenodo(body=payload + b"x"), "larger than"),
            ("no checksum", zenodo(lambda i: i["files"][0].update(checksum="")), "no checksum")):
        check(f"a Zenodo record with {label} is refused", raises(lambda: add("10.5281/zenodo.7", opener=opener), words, bundle.BundleError))
        check(f"{label}: nothing is left in the repository", not (made_repo / "origins" / (plan["origin"].split('/')[-1])).exists() and not (made_repo / plan["folder"]).exists())
    from_zenodo = add("10.5281/zenodo.7", opener=zenodo())
    check("a Zenodo record is added with its DOI and a license difference is warned", from_zenodo["record"]["doi"] == "10.5281/zenodo.7"
          and any("license" in w for w in from_zenodo["warnings"]), from_zenodo)
    git("add", "-A")
    git("commit", "-q", "-m", "added from zenodo")
    result = sync_submissions.sync(made_repo, "owner/subs", listing_doc)
    check("the listing shows the DOI as its source", result["listed"] == 1 and "https://doi.org/10.5281/zenodo.7" in listing_doc.read_text(encoding="utf-8"), result)
    (made_repo / from_zenodo["origin"]).write_text('{"received_via": "zenodo", "doi": "javascript:x"}', encoding="utf-8")
    result = sync_submissions.sync(made_repo, "owner/subs", listing_doc)
    check("a bad origin record never reaches the page", result["listed"] == 1 and "javascript" not in listing_doc.read_text(encoding="utf-8")
          and "source is not shown" in result["skipped"][0], result)
    done = subprocess.run([sys.executable, str(ROOT / "python" / "submission_add.py"), str(sent), "--checkout", str(made_repo), "--submitter", "x"], capture_output=True, text=True)
    check("nothing is added without the permission statement", done.returncode == 1 and "permission" in done.stderr)
    addressed = make_submissions_repo.make(t / "addressed", ref, "c", "o/r", submissions_address="submit@example.org")
    check("the submissions address is published only when given", "submit@example.org" in (addressed / "README.md").read_text(encoding="utf-8")
          and "not announced yet" in (t / "new-repo" / "README.md").read_text(encoding="utf-8"))

    sync_workflow = (ROOT / ".github" / "workflows" / "sync-submissions.yml").read_text(encoding="utf-8")
    check("the sync proposes a pull request, never merges, and waits to be configured", "gh pr create" in sync_workflow and "pr merge" not in sync_workflow
          and "vars.PLASBENCH_SUBMISSION_REPO != ''" in sync_workflow and "persist-credentials: false" in sync_workflow)
    check("the committed listing says nothing is accepted yet", "No submission has been accepted yet" in sync_submissions.DOC.read_text(encoding="utf-8"))

    (repo / base / "extra.txt").write_text("x", encoding="utf-8")
    check("an unlisted file fails", any("SUB_FILE_UNLISTED" in p for p in check_submission_pr.check(repo, added)))
    template = (ROOT / "docs" / "submissions-repo-template" / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
    check("the intake workflow is read-only and never pull_request_target", "contents: read" in template and "\n  pull_request_target" not in template and "secrets." not in template)

    print("release gate")
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    records = t / "records"
    records.mkdir()

    def record(tool, age=1, **change):
        data = {"schema_version": "1.0", "evidence_type": "real_tool_run", "validation_tier": "real_tool_run_passed", "status": "pass", "tool_exit": 0, "adapter_exit": 0,
                "tool_id": tool, "tool_version": "1.0", "observed_at": (now - timedelta(days=age)).isoformat(), "fixture": {"assembly_sha256": "a" * 64},
                "runtime": {"explicit_environment_lock_sha256": "b" * 64}, "adapter_outputs": {"x": {}}, "plasbench_revision": "e" * 40,
                "database": {"source_archive_evidence": {"verified": True}},
                "measured": {"plasmid_share": 1.0, "expected_min_share": 0.9, "plasmid_recovered": 0.95, "expected_min_recovered": 0.9, "standard": "accuracy"}}
        data.update(change)
        (records / f"{tool}-{age}.json").write_text(json.dumps(data), encoding="utf-8")

    sums = t / "sums.tsv"
    sums.write_text("label\turl\tsha256\tbytes\tstatus\nMOB-suite database\thttps://x\t" + "c" * 64 + "\t10\tpinned\nPlaton database\thttps://y\t" + "d" * 64 + "\t10\tpinned\n", encoding="utf-8")
    ancestry = [True, ""]
    gate = lambda **kw: release_gate.evaluate(records=records, checksums=sums, now=now, waivers=kw.get("waivers", t / "nowaivers.tsv"), ancestry=lambda rev: tuple(ancestry))
    check("no records blocks every release-supported tool", not gate()["passed"] and len(gate()["blockers"]) == 3)
    for tool in ("mob_recon", "platon", "plasmidspades"):
        record(tool)
    check("current passing records and pins pass", gate()["passed"], gate()["blockers"])
    for label, change in (("an unverified database archive", {"database": {"source_archive_evidence": {"verified": False}}}),
                          ("a missing revision", {"plasbench_revision": ""}), ("a measured value under its floor", {"measured": {"plasmid_share": 1.0, "expected_min_share": 0.9, "plasmid_recovered": 0.1, "expected_min_recovered": 0.9}}),
                          ("no measured values", {"measured": {}})):
        record("platon", age=0, **change)
        check(f"a record with {label} blocks", not gate()["passed"] and any("platon" in b for b in gate()["blockers"]), gate()["blockers"])
        (records / "platon-0.json").unlink()
    ancestry[:] = [False, "revision eeeeeeeeeeee is not the released commit or one of its ancestors"]
    check("a revision that is not the release or an ancestor blocks", any("ancestors" in b for b in gate()["blockers"]))
    ancestry[:] = [True, ""]
    record("plasmidspades", age=0, measured={"plasmid_share": 1.0, "expected_min_share": 1.0, "plasmid_recovered": 0.099, "expected_min_recovered": 0.05, "standard": "smoke_only"})
    check("a smoke-only tool is labelled so in the gate output", "SMOKE ONLY" in release_gate.render(gate()))
    (records / "plasmidspades-0.json").unlink()
    check("git_ancestry accepts HEAD and refuses an unknown revision", release_gate.git_ancestry(release_gate.subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())[0]
          and not release_gate.git_ancestry("f" * 40)[0])
    record("platon", age=0, status="fail", validation_tier="real_tool_run_failed", tool_exit=1)
    check("a newer failure is not covered by an older pass", not gate()["passed"])
    (records / "platon-0.json").unlink()
    (records / "platon-1.json").unlink()
    record("platon", age=60)
    check("a stale record blocks", any("days old" in b for b in gate()["blockers"]))
    waivers = t / "waivers.tsv"
    head = "tool\tcheck\treason\tapproved_by\texpires\n"
    waivers.write_text(head + "platon\treal_run\trunner outage\tMaintainer\t2026-12-20\n", encoding="utf-8")
    passed = gate(waivers=waivers)
    check("an unexpired waiver passes and is shown", passed["passed"] and passed["waived"] == ["platon/real_run"] and "WAIVED" in release_gate.render(passed))
    notes = release_gate.release_notes(passed)
    check("a waiver in force is written into the release notes", "platon" in notes and "runner outage" in notes and "Maintainer" in notes, notes)
    for line, words in (("platon\treal_run\told\tMaintainer\t2026-11-01\n", "expired"), ("platon\treal_run\tx\tMaintainer\t2027-12-01\n", "too long"),
                        ("platon\treal_run\tx\t\t2026-12-20\n", "unapproved")):
        waivers.write_text(head + line, encoding="utf-8")
        check(f"an {words} waiver does not pass", not gate(waivers=waivers)["passed"])
    release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    check("publishing needs the gate job, which runs the gate and the rehearsal", "needs: [gate, tests]" in release and "python/release_gate.py" in release and "python/release_rehearsal.py" in release)
    check("pre-release tags are published as pre-releases and never as :latest", "prerelease:" in release and "-alpha" in release and "-rc" in release and "steps.channel" in release)
    check("the release body comes from the gate output", "--release-notes" in release and "make_sbom.py" in release)
    zenodo = (ROOT / ".github" / "workflows" / "zenodo-upload.yml").read_text(encoding="utf-8")
    check("the Zenodo upload re-runs the gate", "python/release_gate.py" in zenodo)
    check("the Zenodo upload job needs the gate", "needs: [gate]" in zenodo)
    import make_sbom
    sbom = make_sbom.build(ROOT / "env" / "environment.lock.yml", ROOT / ".github" / "workflows", "9.9.9")
    check("the SBOM is CycloneDX with conda, python and workflow components", sbom["bomFormat"] == "CycloneDX" and any(c["purl"].startswith("pkg:conda") for c in sbom["components"])
          and any(c["purl"].startswith("pkg:pypi") for c in sbom["components"]) and any(c["purl"].startswith("pkg:github") for c in sbom["components"]))
    check("publishing also needs the whole CI suite on the tagged commit", "uses: ./.github/workflows/ci.yml" in release)

    print("rehearsal")
    quick = release_rehearsal.rehearse([s for s in release_rehearsal.STEPS if s[0] != "metric oracle"])
    check("every rehearsal step passes", quick["passed"], [s for s in quick["steps"] if s["state"] != "pass"])
    check("what it cannot show is listed", len(quick["not_covered"]) >= 4)
    broken = release_rehearsal.rehearse([("broken", lambda work: release_rehearsal.need(False, "no"))])
    check("a failing step fails the rehearsal", not broken["passed"] and broken["steps"][0]["state"] == "fail")
    for item in t.rglob("*"):
        if item.is_file():
            item.chmod(0o644)

print("supported Python versions")
import ast as _ast
offenders = []
for folder in ("python", "plasbench", "test"):
    for path in (ROOT / folder).rglob("*.py"):
        for node in _ast.walk(_ast.parse(path.read_text(encoding="utf-8", errors="replace"))):
            if isinstance(node, _ast.Call):
                name, keywords = getattr(node.func, "attr", getattr(node.func, "id", "")), {k.arg for k in node.keywords}
                if (name == "write_text" and "newline" in keywords) or "ignore_cleanup_errors" in keywords:
                    offenders.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno}")
check("no code uses arguments Python 3.9 lacks (write_text newline=, ignore_cleanup_errors)", not offenders, offenders)
runner = (ROOT / "test" / "run_tests.sh").read_text(encoding="utf-8")
python_list = next(line for line in runner.splitlines() if line.startswith("for test in "))
check("no shell test is in the list that python runs", ".sh" not in python_list.split(";")[0])

print()
if not ok:
    print("BENCHMARK PROGRAM TESTS FAILED")
    sys.exit(1)
print("ALL BENCHMARK PROGRAM TESTS PASSED")
