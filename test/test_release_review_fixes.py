#!/usr/bin/env python3
"""Regressions from the release review: batches, consolidation, cleanup of a shared data folder, one-off settings in written scripts."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))
from plasbench import batching, data_use, settings_core  # noqa: E402
import cleanup_state  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


tmp = Path(tempfile.mkdtemp())
try:
    print("batches")
    check("submission options never reach a batch run", {"submit_profile", "submit_yes"} <= batching.CHILD_DROP)
    check("finished: done, or partial only for unscored isolates",
          batching.finished({"state": "done"}) and batching.finished({"state": "partial", "exit_code": 0}) and not batching.finished({"state": "partial", "exit_code": 0, "interrupted": True})
          and not batching.finished({"state": "partial", "exit_code": 1}) and not batching.finished({"state": "failed"}))
    source = (ROOT / "plasbench" / "batching.py").read_text(encoding="utf-8")
    check("the consolidating report is not given --cleanup", '{"stages", "cleanup"}' in source)

    print("consolidation never overwrites results it did not make")
    existing = tmp / "results"
    existing.mkdir()
    (existing / "scores.tsv").write_text("sample\ttool\nZ\tx\n", encoding="utf-8")
    other = tmp / "other"
    other.mkdir()
    (other / "scores.tsv").write_text("sample\ttool\nA\tx\n", encoding="utf-8")
    (other / "samples.tsv").write_text("sample_id\nA\n", encoding="utf-8")
    done = subprocess.run([sys.executable, str(ROOT / "python" / "consolidate_results.py"), "--out", str(existing), "--from", str(other), "--no-aggregate"], capture_output=True, text=True, timeout=120)
    check("refused", done.returncode != 0 and "overwritten" in done.stdout + done.stderr, done.stdout + done.stderr)
    check("the earlier scores are untouched", (existing / "scores.tsv").read_text(encoding="utf-8").endswith("Z\tx\n"))

    print("a shared data folder")
    data = tmp / "data"
    sheet = tmp / "sheet.tsv"
    sheet.write_text("# c\nsample_id\torganism\ns1\te\ns2\te\n", encoding="utf-8")
    with data_use.using(data, sheet):
        check("this process does not block itself", data_use.busy_samples(data) == {})
        records = list((data / data_use.FOLDER).glob("*.json"))
        check("a record is written while the run lasts", len(records) == 1)
        (data / data_use.FOLDER / "other-1.json").write_text(json.dumps({"host": "another-computer", "pid": 1, "samples": ["s9"]}), encoding="utf-8")
        check("another computer's fresh record blocks its isolates", list(data_use.busy_samples(data)) == ["s9"])
        os.utime(data / data_use.FOLDER / "other-1.json", (1, 1))
        check("a stale record is dropped", data_use.busy_samples(data) == {})
        (data / data_use.FOLDER / "dead.json").write_text(json.dumps({"host": socket.gethostname(), "pid": 99999999, "samples": ["s1"]}), encoding="utf-8")
        check("a dead process here does not block", data_use.busy_samples(data) == {})
    check("the record is removed afterwards", not list((data / data_use.FOLDER).glob("*.json")))

    print("a new tool makes removed reads needed again")
    sdir = data / "s1"
    sdir.mkdir(parents=True)
    cleanup_state.write_tombstone(str(sdir), {"categories": {"raw_reads": {}}})
    res = tmp / "res"
    res.mkdir()
    (res / "tool_status.tsv").write_text("sample\ttool\tstatus\ns1\tmob_recon\tcompleted\n", encoding="utf-8")
    (res / "scores.tsv").write_text("sample\ttool\ns1\tmob_recon\n", encoding="utf-8")
    check("not needed for the tools already run", cleanup_state.needs_reads(str(sdir), str(res), ["mob_recon"])[0] is False)
    check("needed when a tool never ran", cleanup_state.needs_reads(str(sdir), str(res), ["mob_recon", "plasmidspades"])[0] is True)

    print("--set with --write-script")
    env = dict(os.environ)
    local = tmp / "local.env"
    local.write_text("export THREADS=4\n", encoding="utf-8")
    os.environ["PLASBENCH_LOCAL_SETTINGS"] = str(local)
    try:
        values, kept = settings_core.one_off(ROOT, ["THREADS=2"], keep_as=tmp / "run.sh.settings.env")
        check("the settings file stays beside the script", kept and Path(kept).is_file() and "THREADS=2" in Path(kept).read_text(encoding="utf-8"), (values, kept))
    finally:
        os.environ.clear()
        os.environ.update(env)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("RELEASE REVIEW FIX TESTS PASSED")
