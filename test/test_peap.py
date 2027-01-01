#!/usr/bin/env python3
"""Tests for `plasbench peap pack` and `plasbench peap draw` (plasbench/peap.py).

Pack: everything in results/ and logs/ is included, text only, redacted; path columns are dropped and named; secrets, addresses and the user's name never reach
the zip; binary, hidden and oversized files and links are left out and named; a return file with another participant's ID stops the pack; the zip is complete
and its manifest matches its contents. Draw: deterministic, nested in N, disjoint across participants, exclusions honoured by sample, assembly, BioSample and
BioProject, bounds checked.
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from plasbench import peap  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILED.append(name)


def raises(fn, text):
    try:
        fn()
    except peap.PackError as exc:
        return text in str(exc)
    except Exception:  # noqa: BLE001
        return False
    return False


HOME, USER = "/home/bobuser", "bobuser"
SECRET = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    study = td / "pilot"
    res, logs = study / "results", study / "logs"
    (res / "sub").mkdir(parents=True)
    logs.mkdir()
    (res / "tool_status.tsv").write_text(
        "sample\ttool\tstatus\truntime_seconds\tpeak_rss_kb\tlog_path\treason\n"
        f"s1\tmob_suite\tok\t12\t4000\t{HOME}/PlasBench/logs/s1.log\tfine\n"
        f"s2\tplaton\tfailed\t3\t900\t{HOME}/PlasBench/logs/s2.log\tcrashed for {USER} at 10.1.2.3\n", encoding="utf-8")
    (res / "benchmark.scores.core.tsv").write_text("sample\ttool\tf1\tdb_sha256\ns1\tmob_suite\t0.91\t" + "ab12" * 16 + "\n", encoding="utf-8")
    (res / "disk_usage.tsv").write_text("sample\tkb\ns1\t1234\n", encoding="utf-8")
    (res / "run_manifest.json").write_text(json.dumps({"platform": {"hardware": {"cpus": 8, "memory_mb": 16000, "scheduler": "none"}}, "cwd": f"{HOME}/x"}), encoding="utf-8")
    (res / "benchmark.evidence_status.md").write_text("# Evidence\nno claim is supported\n", encoding="utf-8")
    (res / "sub" / "deep.txt").write_text("nested file\n", encoding="utf-8")
    (res / "paths_only.tsv").write_text(f"name\tvalue\na\t{HOME}/data/a\nb\t{HOME}/data/b\n", encoding="utf-8")
    (res / "reads.fastq.gz").write_bytes(b"\x1f\x8b" + b"\x00" * 100)
    (res / "assembly.fasta").write_text(">c1\nACGT\n", encoding="utf-8")
    (res / ".hidden").write_text("secret=1\n", encoding="utf-8")
    (res / "big.log").write_bytes(b"x" * 2048)
    (logs / "run_1.log").write_text(
        f"start in {HOME}/PlasBench by {USER}\nmail me at who@example.org\nTOKEN={SECRET}\nconnect 192.168.4.5 ok\n" + "line\n" * 200, encoding="utf-8")
    (logs / "s2.platon.log").write_text("Traceback (most recent call last):\nValueError: boom\n", encoding="utf-8")
    (study / "study.json").write_text(json.dumps({"cohort": "public-v1", "runs": [{"command": f"plasbench run --token {SECRET}"}]}), encoding="utf-8")
    (study / "data").mkdir()
    (study / "data" / "reads.txt").write_text("not collected\n", encoding="utf-8")
    ret = td / "ret"
    ret.mkdir()
    (ret / "peap_return.tsv").write_text("participant_id\ttask\tstatus\tnote\nP03\tT1\tpass\tmail bob@home.org\nP03\tT3\tfail\tx\n", encoding="utf-8")
    (ret / "peap_survey.tsv").write_text("key\tvalue\nparticipant_id\tP03\ntotal_hours\t5\n", encoding="utf-8")
    link_ok = True
    try:
        os.symlink(str(td), str(res / "link_out"))
    except (OSError, NotImplementedError):
        link_ok = False

    packer, notes = peap.build("P03", study, ret, environment=f"# Environment\nPlasBench 0.6.3 on {HOME}\n", home=HOME, user=USER, host="mybox", per_file_max=1500)
    names = {a for a, *_ in packer.files}
    body = {a: d.decode("utf-8") for a, d, _t, _s in packer.files}
    allpacked = "\n".join(body.values())
    left = {s: why for s, why in packer.skipped}

    check("every text file of results/ is in", {"results/tool_status.tsv", "results/benchmark.scores.core.tsv", "results/disk_usage.tsv", "results/run_manifest.json",
                                                "results/benchmark.evidence_status.md", "results/sub/deep.txt"} <= names, str(sorted(names)))
    check("every log of logs/ is in, in full", "logs/run_1.log" in names and body["logs/run_1.log"].splitlines().count("line") == 200 and "logs/s2.platon.log" in names)
    check("study.json is in", "study.json" in names)
    check("the data folder is never collected", not any("data/" in n or "reads.txt" in n for n in names))
    check("a binary file is left out and named", "results/reads.fastq.gz" in left and "results/reads.fastq.gz" not in names, str(left))
    check("a sequence file is left out", "results/assembly.fasta" in left)
    check("a hidden file is left out and named", "results/.hidden" in left and not any(".hidden" in n for n in names))
    check("a file over the size limit is left out and named with its size", "results/big.log" in left and "larger than" in left["results/big.log"], str(left.get("results/big.log")))
    if link_ok:
        check("a link is never followed", not any("link_out" in n for n in names))
    ts = body["results/tool_status.tsv"]
    check("the path column is dropped from a table and its name is recorded", "log_path" not in ts and "mob_suite" in ts and "runtime_seconds" in ts and "reason" in ts, ts)
    check("a column whose cells are all absolute paths is dropped even without a path name", "/data/" not in body["results/paths_only.tsv"] and "value" not in body["results/paths_only.tsv"].split("\n")[0], body["results/paths_only.tsv"])
    manifest_text = peap.manifest_text(packer, "P03")
    check("the manifest names the dropped columns", "path columns dropped: log_path" in manifest_text, manifest_text[:400])
    check("checksums and numbers in tables are kept", "ab12" * 16 in body["results/benchmark.scores.core.tsv"] and "0.91" in body["results/benchmark.scores.core.tsv"])
    for what, hit in (("the user name", USER), ("the home folder", HOME), ("an e-mail address", "who@example.org"), ("a token", SECRET), ("an IP address", "192.168.4.5"),
                      ("a second e-mail address", "bob@home.org")):
        check(f"{what} never reaches the zip", hit not in allpacked, hit)
    check("the user name in a table cell is redacted too", "crashed for" in ts and USER not in ts and "10.1.2.3" in ts)
    check("an address in a log is removed", "192.168.4.5" not in body["logs/run_1.log"])
    check("a token in study.json is removed", SECRET not in body["study.json"])
    check("the environment report is included", "peap_environment.md" in names and USER not in body["peap_environment.md"])
    check("the short run tables of the specification are made", {"peap_tool_status.tsv", "peap_disk_usage.tsv", "peap_scores_core.tsv", "peap_hardware.tsv"} <= names, str(sorted(names)))
    check("peap_tool_status.tsv has the five columns and no path", body["peap_tool_status.tsv"].split("\n")[0] == "sample\ttool\tstatus\truntime_seconds\tpeak_rss_kb")
    check("peap_hardware.tsv has the recorded numbers", "cpus\t8" in body["peap_hardware.tsv"] and "memory_mb\t16000" in body["peap_hardware.tsv"])
    check("the participant's own return files are added", {"peap_return.tsv", "peap_survey.tsv"} <= names)
    check("an e-mail in the participant's notes is redacted", "bob@home.org" not in body["peap_return.tsv"])
    check("a missing return file is reported, not fatal", any("rebuild" in n for n in notes) is False and not any("peap_return.tsv was not found" in n for n in notes))

    # a wrong ID in the participant's file stops the pack
    bad = td / "bad"
    bad.mkdir()
    (bad / "peap_return.tsv").write_text("participant_id\ttask\tstatus\nP07\tT1\tpass\n", encoding="utf-8")
    check("a return file carrying another participant ID stops the pack", raises(lambda: peap.build("P03", study, bad, environment="e", home=HOME, user=USER, host="h"), "P07"))
    none_dir = td / "none"
    none_dir.mkdir()
    p2, n2 = peap.build("P03", study, none_dir, environment="e", home=HOME, user=USER, host="h")
    check("with no return files the pack goes ahead and says which are missing", any("peap_return.tsv was not found" in n for n in n2) and any("peap_survey.tsv was not found" in n for n in n2), str(n2))
    check("a bad participant ID is refused", raises(lambda: peap.build("bob", study, none_dir, environment="e"), "P and two digits") and raises(lambda: peap.build("P3", study, none_dir, environment="e"), "P and two digits"))
    check("a study with neither results nor logs is refused", raises(lambda: peap.build("P03", td / "none", none_dir, environment="e"), "nothing to pack") or raises(lambda: peap.build("P03", none_dir, none_dir, environment="e"), "nothing to pack"))
    check("a missing study folder is refused", raises(lambda: peap.build("P03", td / "nope", none_dir, environment="e"), "does not exist"))
    p3, _ = peap.build("P03", study, ret, environment="e", home=HOME, user=USER, host="h", include_logs=False)
    check("--no-logs leaves the logs out", not any(a.startswith("logs/") for a, *_ in p3.files) and any(a.startswith("results/") for a, *_ in p3.files))
    p4, _ = peap.build("P03", study, ret, environment="e", home=HOME, user=USER, host="h", include_results=False)
    check("--no-results leaves the results out", not any(a.startswith("results/") for a, *_ in p4.files) and any(a.startswith("logs/") for a, *_ in p4.files))

    # the zip itself
    out = td / "peap_return_P03.zip"
    info = peap.write_zip(packer, "P03", out)
    with zipfile.ZipFile(out) as zf:
        zn = zf.namelist()
        check("the zip has no unsafe member names", all(not n.startswith("/") and ".." not in n.split("/") and "\\" not in n for n in zn), str(zn))
        check("the zip holds the manifest and README", "PACK_MANIFEST.tsv" in zn and "README_PACK.txt" in zn)
        man = zf.read("PACK_MANIFEST.tsv").decode("utf-8").splitlines()[1:]
        listed = {r.split("\t")[0]: r.split("\t") for r in man}
        okm = all(hashlib.sha256(zf.read(n)).hexdigest() == listed[n][2] and int(listed[n][1]) == len(zf.read(n)) for n in listed if n in zn)
        check("every manifest checksum and size matches the file in the zip", okm)
        check("everything in the zip but the manifest is listed in it", set(zn) - {"PACK_MANIFEST.tsv"} <= set(listed), str(set(zn) - set(listed)))
        check("the left-out files are listed as left out", any("left out" in "\t".join(r) for r in listed.values()))
        check("the README tells the participant to read the zip first", "read it before you send it" in zf.read("README_PACK.txt").decode())
    check("the reported checksum is the zip's", info["sha256"] == hashlib.sha256(out.read_bytes()).hexdigest() and info["bytes"] == out.stat().st_size)
    check("no temporary file is left next to the zip", not [p for p in td.iterdir() if p.name.endswith(".part")])

    # command line
    r = subprocess.run([sys.executable, "-m", "plasbench", "peap", "pack", "--participant", "P03", "--study-dir", str(study), "--return-dir", str(ret), "--dry-run"],
                       cwd=str(ROOT), capture_output=True, text=True, timeout=240)
    check("command line --dry-run lists the files and writes nothing", r.returncode == 0 and "Dry run: nothing was written" in r.stdout and not (Path(ROOT) / "peap_return_P03.zip").exists(), r.stdout[-300:] + r.stderr[-300:])
    r = subprocess.run([sys.executable, "-m", "plasbench", "peap", "pack", "--participant", "bob", "--study-dir", str(study), "--dry-run"], cwd=str(ROOT), capture_output=True, text=True, timeout=240)
    check("command line: a bad ID exits 2 with the reason", r.returncode == 2 and "P and two digits" in r.stderr, r.stderr[-200:])
    r = subprocess.run([sys.executable, "-m", "plasbench", "peap", "pack", "--participant", "P03", "--study-dir", str(study), "--out", str(out)], cwd=str(ROOT), capture_output=True, text=True, timeout=240)
    check("command line: an existing zip is not replaced without --force", r.returncode == 2 and "already exists" in r.stderr, r.stderr[-200:])

# ----------------------------------------------------------------------------------------------------------------------------------------- forms
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    study = td / "pilot"
    (study / "results").mkdir(parents=True)
    (study / "logs").mkdir()
    (study / "results" / "tool_status.tsv").write_text("sample\ttool\tstatus\ns1\tmob\tok\ns1\tplaton\tok\n", encoding="utf-8")
    (study / "results" / "benchmark.scores.core.tsv").write_text("sample\ttool\tf1\ns1\tmob\t0.9\n", encoding="utf-8")
    (study / "study.json").write_text(json.dumps({"runs": [{"command": "plasbench run --cohort public-v1 --study pilot --threads 6"}]}), encoding="utf-8")
    fake = td / "install"
    (fake / "results_demo").mkdir(parents=True)
    (fake / "results_demo" / "benchmark.report.html").write_text("<html></html>", encoding="utf-8")
    rd = td / "ret"
    rd.mkdir()
    (rd / "rebuild_report.txt").write_text("rebuild finished: reproduced=32, different=0, manifest anchored\n", encoding="utf-8")
    auto = peap.detect_tasks(study, fake, rd)
    check("T1 is found from the demo report", auto.get("T1", ("",))[0] == "pass")
    check("T3 is found from the run tables: all tool runs ok gives pass", auto.get("T3", ("",))[0] == "pass", str(auto.get("T3")))
    check("T6 is found from the rebuild report", auto.get("T6", ("",))[0] == "pass" and "reproduced=32" in auto["T6"][1])
    check("T2, T4 and T5 are never guessed", not ({"T2", "T4", "T5"} & set(auto)))
    check("the threads setting is read from the study's command", peap.detect_threads(study) == "6" and peap.detect_threads(td / "none") == "default")
    (rd / "rebuild_report.txt").write_text("reproduced=30, different=2\n", encoding="utf-8")
    check("a rebuild with differences is a fail", peap.detect_tasks(study, fake, rd)["T6"][0] == "fail")
    (rd / "rebuild_report.txt").unlink()
    (study / "results" / "tool_status.tsv").write_text("sample\ttool\tstatus\ns1\tmob\tok\ns1\tplaton\tfailed\n", encoding="utf-8")
    t3 = peap.detect_tasks(study, fake, rd)["T3"]
    check("a failed tool run makes T3 partial and says how many", t3[0] == "partial" and "1 failed" in t3[1], str(t3))
    (study / "results" / "tool_status.tsv").write_text("sample\ttool\tstatus\ns1\tmob\tok\n", encoding="utf-8")

    asked = []

    def fake_ask(text, default=""):
        asked.append(text)
        return {"T2": "yes", "T4": "no", "T5": ""}.get(text[:2], "") if text[:3] in ("T2:", "T4:", "T5:") else (
            "T3" if text.startswith("Did you go outside") else "412" if text.startswith("The GitHub") else "slow install" if text.startswith("Where did you get stuck") else
            "9" if "hours" in text else "Maybe" if "again" in text else "the guide" if "clearest" in text else "WSL setup" if "confusing" in text else
            "local_ssd" if "study folder" in text else "40" if "megabits" in text else "yes" if "statement of support" in text else default)

    made = peap.make_forms("P03", study, fake, rd, ask=fake_ask)
    check("both forms are made when missing", made == ["peap_return.tsv", "peap_survey.tsv"] and (rd / "peap_return.tsv").is_file() and (rd / "peap_survey.tsv").is_file(), str(made))
    rows = list(__import__("csv").DictReader((rd / "peap_return.tsv").read_text(encoding="utf-8").splitlines(), delimiter="\t"))
    by = {r["task"]: r for r in rows}
    check("the return file has the specification's header and one row per task", list(rows[0].keys()) == list(peap.RETURN_HEADER) and [r["task"] for r in rows] == ["T1", "T2", "T3", "T4", "T5", "T6", "W1"], str([r["task"] for r in rows]))
    check("every row carries the participant ID", {r["participant_id"] for r in rows} == {"P03"})
    check("found tasks are filled in and the answers are used", by["T1"]["status"] == "pass" and by["T3"]["status"] == "pass" and by["T2"]["status"] == "pass" and by["T4"]["status"] == "fail", str(by))
    check("a task not tried stays not_attempted with no needed_help", by["T5"]["status"] == "not_attempted" and by["T5"]["needed_help"] == "" and by["T6"]["status"] == "not_attempted")
    check("help is recorded for the named task with its issue and where stuck", by["T3"]["needed_help"] == "yes" and by["T3"]["issue"] == "412" and by["T3"]["stuck_at"] == "slow install" and by["T1"]["needed_help"] == "no")
    allowed = {"pass", "partial", "fail", "blocked", "not_attempted"}
    check("every status is one the specification allows", {r["status"] for r in rows} <= allowed)
    sv = dict(l.split("\t", 1) for l in (rd / "peap_survey.tsv").read_text(encoding="utf-8").splitlines()[1:])
    check("the survey has the nine keys of the specification", set(sv) == {"participant_id", "total_hours", "would_use_again", "clearest", "most_confusing", "storage_type", "internet_mbps", "threads_setting", "may_be_asked_for_support"}, str(sorted(sv)))
    check("survey answers and detected values are filled in", sv["participant_id"] == "P03" and sv["total_hours"] == "9" and sv["would_use_again"] == "maybe" and sv["threads_setting"] == "6" and
          sv["storage_type"] in ("local_ssd", "local_hdd", "network_or_shared", "not_sure") and sv["internet_mbps"] == "not_sure" and sv["may_be_asked_for_support"] == "yes", str(sv))
    check("the participant is not asked what the computer can tell (storage, internet, threads)", not any(("study folder" in a or "megabits" in a or "threads" in a.lower()) for a in asked), str(asked))
    check("the questions were asked once each", len(asked) == len(set(asked)) and len(asked) >= 9, str(len(asked)))
    before = (rd / "peap_return.tsv").read_bytes()
    check("existing forms are never touched and nothing is asked again", peap.make_forms("P03", study, fake, rd, ask=lambda *a: 1 / 0) == [] and (rd / "peap_return.tsv").read_bytes() == before)
    rd2 = td / "ret2"
    rd2.mkdir()
    peap.make_forms("P03", study, fake, rd2, ask=None)
    sv2 = dict(l.split("\t", 1) for l in (rd2 / "peap_survey.tsv").read_text(encoding="utf-8").splitlines()[1:])
    check("without questions the survey is filled as far as the study shows and the rest is blank, not invented", sv2["threads_setting"] == "6" and sv2["storage_type"] in ("local_ssd", "local_hdd", "network_or_shared", "not_sure") and sv2["total_hours"] == "" and sv2["would_use_again"] == "")
    (rd2 / "peap_t7_P03.draw.json").write_text("{}", encoding="utf-8")
    rd3 = td / "ret3"
    rd3.mkdir()
    (rd3 / "peap_t7_P03.draw.json").write_text("{}", encoding="utf-8")
    peap.make_forms("P03", study, fake, rd3, ask=None)
    check("a T7 draw in the folder adds a T7 row as partial", "\tT7\tpartial\t" in (rd3 / "peap_return.tsv").read_text(encoding="utf-8"))
    # injection: a cell is one line and one cell
    rd4 = td / "ret4"
    rd4.mkdir()
    peap.make_forms("P03", study, fake, rd4, ask=lambda t, d="": "a\tb\nc" if t.startswith("Where did you get stuck") or t.startswith("Did you go outside") else d)
    check("a tab or line break in an answer cannot break the table", all(len(l.split("\t")) == 8 for l in (rd4 / "peap_return.tsv").read_text(encoding="utf-8").splitlines()))

    # resources are measured
    keys = dict(peap.resources_record(study))
    check("the resource record has the computer, the run's hardware, threads, storage and free disk", {"os", "python", "wsl", "cores_seen", "threads_setting", "storage_type", "study_disk_free_gb"} <= set(keys), str(sorted(keys)))
    check("the threads setting in the resource record is the study's", keys["threads_setting"] == "6")
    (study / "results" / "run_manifest.json").write_text(json.dumps({"platform": {"hardware": {"cpus": 8, "memory_mb": 16000}}}), encoding="utf-8")
    keys = dict(peap.resources_record(study))
    check("the hardware the run recorded is copied in", keys.get("run_cpus") == "8" and keys.get("run_memory_mb") == "16000", str(keys))
    real_mount, real_rot = peap._mount_type, peap._rotational
    try:
        peap._mount_type, peap._rotational = (lambda p: "nfs4"), (lambda p: False)
        net = peap.detect_storage(study)
        peap._mount_type, peap._rotational = (lambda p: "ext4"), (lambda p: True)
        hdd = peap.detect_storage(study)
        peap._mount_type, peap._rotational = (lambda p: "ext4"), (lambda p: False)
        ssd = peap.detect_storage(study)
        peap._mount_type, peap._rotational = (lambda p: "ext4"), (lambda p: None)
        unk = peap.detect_storage(study)
        peap._mount_type, peap._rotational = (lambda p: "lustre"), (lambda p: True)
        lus = peap.detect_storage(study)
    finally:
        peap._mount_type, peap._rotational = real_mount, real_rot
    check("storage type: a network file system, a spinning disk, a flash disk and an unknown are told apart", (net, hdd, ssd, unk, lus) == ("network_or_shared", "local_hdd", "local_ssd", "not_sure", "network_or_shared"), str((net, hdd, ssd, unk, lus)))

    # one command, end to end
    out_dir = td / "out"
    out_dir.mkdir()
    shutil_rd = td / "ret5"
    shutil_rd.mkdir()
    r = subprocess.run([sys.executable, "-m", "plasbench", "peap", "pack", "--participant", "P03", "--study-dir", str(study), "--return-dir", str(shutil_rd), "--out", str(out_dir / "peap_return_P03.zip"), "--yes"],
                       cwd=str(ROOT), capture_output=True, text=True, timeout=280, stdin=subprocess.DEVNULL)
    zpath = out_dir / "peap_return_P03.zip"
    check("one command makes the zip and the forms with no questions", r.returncode == 0 and zpath.is_file() and (shutil_rd / "peap_return.tsv").is_file(), r.stdout[-300:] + r.stderr[-300:])
    check("it says where the file is and how to send it", "Your PEAP return file is ready" in r.stdout and "peap_return_P03.zip" in r.stdout and "To send:" in r.stdout, r.stdout[-400:])
    with zipfile.ZipFile(zpath) as zf:
        check("the forms made on the way are inside the zip", "peap_return.tsv" in zf.namelist() and "peap_survey.tsv" in zf.namelist())
        check("the measured resources are inside the zip", "peap_resources.tsv" in zf.namelist() and b"threads_setting" in zf.read("peap_resources.tsv"))

# ----------------------------------------------------------------------------------------------------------------------------------------- draw
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    header = "sample_id\tassembly_accession\tbiosample\tbioproject\tsra_run"
    pool_rows = [f"iso{i:03d}\tGCF_{i:05d}.1\tSAMN{i:05d}\tPRJNA{i // 4:04d}\tSRR{i:06d}" for i in range(400)]
    pool = td / "pool.tsv"
    pool.write_text(header + "\n" + "\n".join(pool_rows) + "\n", encoding="utf-8")
    h, rows, prov = peap.draw(pool, "P01", 10)
    check("a draw has the sample-sheet header and 10 rows by default", h == header.split("\t") and len(rows) == 10, str(len(rows)))
    check("the same draw twice gives the same rows", [r["sample_id"] for r in peap.draw(pool, "P01", 10)[1]] == [r["sample_id"] for r in rows])
    check("a smaller N is the start of the larger draw", [r["sample_id"] for r in peap.draw(pool, "P01", 3)[1]] == [r["sample_id"] for r in rows][:3] and
          [r["sample_id"] for r in peap.draw(pool, "P01", 7)[1]] == [r["sample_id"] for r in rows][:7])
    alls = []
    for k in range(1, 31):
        alls += [r["sample_id"] for r in peap.draw(pool, f"P{k:02d}", 10)[1]]
    check("30 participants get 300 different isolates (none shared)", len(alls) == 300 and len(set(alls)) == 300)
    check("different participants get different lists", [r["sample_id"] for r in peap.draw(pool, "P02", 10)[1]] != [r["sample_id"] for r in rows])
    check("a different seed changes the draw", [r["sample_id"] for r in peap.draw(pool, "P01", 10, seed="other")[1]] != [r["sample_id"] for r in rows])
    check("the provenance records the pool checksum, seed, block and isolates", prov["pool_sha256"] == hashlib.sha256(pool.read_bytes()).hexdigest() and prov["seed"] == peap.DEFAULT_SEED and
          prov["block"] == 1 and prov["isolates"] == [r["sample_id"] for r in rows])
    check("N below 3 or above 10 is refused", raises(lambda: peap.draw(pool, "P01", 2), "3 to 10") and raises(lambda: peap.draw(pool, "P01", 11), "3 to 10"))
    check("a bad participant ID is refused", raises(lambda: peap.draw(pool, "x", 5), "P and two digits") and raises(lambda: peap.draw(pool, "P00", 5), "start at P01"))
    check("a pool too small for the participant's block is refused", raises(lambda: peap.draw(pool, "P41", 10), "too few"))

    banned_rows = [r["sample_id"] for r in rows][:4]
    ex_sample = td / "ex_sample.tsv"
    ex_sample.write_text("sample_id\n" + "\n".join(banned_rows[:2]) + "\n", encoding="utf-8")
    ex_assembly = td / "ex_assembly.tsv"
    ex_assembly.write_text("assembly_accession\n" + next(r for r in pool_rows if r.startswith(banned_rows[2])).split("\t")[1] + "\n", encoding="utf-8")
    proj = next(r for r in pool_rows if r.startswith(banned_rows[3])).split("\t")[3]
    ex_proj = td / "ex_proj.tsv"
    ex_proj.write_text("bioproject\n" + proj + "\n", encoding="utf-8")
    after = [r["sample_id"] for r in peap.draw(pool, "P01", 10, [ex_sample, ex_assembly, ex_proj])[1]]
    gone_proj = {r.split("\t")[0] for r in pool_rows if r.split("\t")[3] == proj}
    check("excluded samples, assemblies and BioProjects are never drawn", not (set(after) & (set(banned_rows) | gone_proj)), str(set(after) & set(banned_rows)))
    check("a missing exclusion file is refused", raises(lambda: peap.draw(pool, "P01", 10, [pool.with_name("noexist.tsv")]), "cannot read"))
    (td / "wrong.tsv").write_text("name\nx\n", encoding="utf-8")
    check("an exclusion file with none of the key columns is refused (columns)", raises(lambda: peap.draw(pool, "P01", 10, [td / "wrong.tsv"]), "none of the columns"))
    (td / "dup.tsv").write_text(header + "\niso001\ta\tb\tc\td\niso001\ta\tb\tc\td\n", encoding="utf-8")
    check("a pool with a repeated sample_id is refused", raises(lambda: peap.draw(td / "dup.tsv", "P01", 3), "repeated"))
    (td / "nosample.tsv").write_text("name\nx\n", encoding="utf-8")
    check("a pool without sample_id is refused", raises(lambda: peap.draw(td / "nosample.tsv", "P01", 3), "sample_id"))


    # public-v1 is left out by default, kept with --keep-public-v1
    import argparse
    fake_root = td / "root"
    (fake_root / "cohorts").mkdir(parents=True)
    first = rows[0]["sample_id"]
    (fake_root / "cohorts" / "public-v1.tsv").write_text("sample_id\n" + first + "\n", encoding="utf-8")

    def ns(**kw):
        base = dict(participant="P01", pool=str(pool), n=10, exclude=None, seed=peap.DEFAULT_SEED, out=str(td / "pv.tsv"), force=True, keep_public_v1=False)
        base.update(kw)
        return argparse.Namespace(**base)
    rc = peap.draw_command(ns(), fake_root, "")
    drawn = (td / "pv.tsv").read_text(encoding="utf-8")
    check("public-v1 isolates are left out of a T7 draw by default", rc == 0 and first not in drawn.split("\n", 1)[1], drawn[:200])
    rc = peap.draw_command(ns(keep_public_v1=True), fake_root, "")
    check("--keep-public-v1 keeps them", rc == 0 and first in (td / "pv.tsv").read_text(encoding="utf-8"))

    r = subprocess.run([sys.executable, "-m", "plasbench", "peap", "draw", "--participant", "P02", "--pool", str(pool), "--n", "5", "--out", str(td / "t7.tsv")],
                       cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    sheet = (td / "t7.tsv").read_text(encoding="utf-8").splitlines() if (td / "t7.tsv").exists() else []
    check("command line draw writes a 5-row sheet and the provenance file", r.returncode == 0 and len(sheet) == 6 and (td / "t7.draw.json").is_file(), r.stdout[-200:] + r.stderr[-200:])
    check("the command prints how to run it", "plasbench run --cohort" in r.stdout)
    r = subprocess.run([sys.executable, "-m", "plasbench", "peap", "draw", "--participant", "P02", "--pool", str(pool), "--n", "5", "--out", str(td / "t7.tsv")],
                       cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    check("command line draw does not overwrite without --force", r.returncode == 2 and "already exists" in r.stderr)
    r = subprocess.run([sys.executable, "-m", "plasbench", "peap", "draw", "--participant", "P02", "--n", "5"], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    check("command line draw without a pool says so", r.returncode == 2 and "--pool" in r.stderr)

print("\nFAILED: " + ", ".join(FAILED) if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
