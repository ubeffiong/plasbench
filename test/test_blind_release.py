#!/usr/bin/env python3
"""blind_release.py: only aggregates leave; a wrong version, a spent cap, too few isolates, a broken log or a canary all stop the release and are logged."""
import csv
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "blind_release.py")
PY = os.path.join(ROOT, "python")
sys.path.insert(0, PY)
import holdout_governance as hg  # noqa: E402


def release(tmp, version="1.0", cap="2", min_iso="5", canary=None, scores="scores.tsv"):
    cmd = [sys.executable, SCRIPT, "--scores", os.path.join(tmp, scores), "--log", os.path.join(tmp, "log.jsonl"), "--round", "R1", "--holdout", "h",
           "--tool", "t", "--tool-version", version, "--submitter", "alice", "--freeze", os.path.join(tmp, "freeze.tsv"),
           "--max-submissions", cap, "--min-isolates", min_iso, "--out", os.path.join(tmp, "release.tsv")]
    if canary:
        cmd += ["--canary", canary]
    return subprocess.run(cmd, capture_output=True, text=True, cwd=PY)


with tempfile.TemporaryDirectory() as tmp:
    with open(os.path.join(tmp, "scores.tsv"), "w") as f:
        f.write("sample\ttool\tanalysis_track\tf1\n")
        for i in range(6):
            f.write(f"hidden_{i}\tt\tshort_read\t0.{i + 4}\n")
        f.write("hidden_9\tother\tshort_read\t0.9\n")
    open(os.path.join(tmp, "freeze.tsv"), "w").write("tool\tversion\nt\t1.0\n")
    r = release(tmp)
    assert r.returncode == 0, r.stderr
    text = open(os.path.join(tmp, "release.tsv")).read()
    assert "hidden_" not in text and "other" not in text and "f1\t6\t0.650" in text, text           # aggregate only, only this tool
    assert hg.log_verify(os.path.join(tmp, "log.jsonl"))[0]
    assert release(tmp, version="1.1").returncode == 1                                              # not the frozen version
    assert release(tmp).returncode == 0                                                             # second submission
    assert release(tmp).returncode == 1 and "cap" in release(tmp).stderr                            # third is over the cap of 2
    refused = [e for e in hg.read_log(os.path.join(tmp, "log.jsonl")) if e["action"] == "refused"]
    assert len(refused) >= 2 and sum(e["action"] == "submit" for e in hg.read_log(os.path.join(tmp, "log.jsonl"))) == 2
    assert release(tmp, min_iso="9", cap="9").returncode == 1                                       # too few isolates
    canary = os.path.join(tmp, "canary.txt"); open(canary, "w").write("0.650\n")
    assert release(tmp, cap="9", canary=canary).returncode == 1                                     # a canary in the release
    # a tampered log stops everything and is not appended to
    lines = open(os.path.join(tmp, "log.jsonl")).read().splitlines()
    first = json.loads(lines[0]); first["actor"] = "mallory"
    lines[0] = json.dumps(first, sort_keys=True)
    open(os.path.join(tmp, "log.jsonl"), "w").write("\n".join(lines) + "\n")
    before = open(os.path.join(tmp, "log.jsonl")).read()
    r = release(tmp, cap="9")
    assert r.returncode == 1 and "broken" in r.stderr and open(os.path.join(tmp, "log.jsonl")).read() == before
print("test_blind_release: ok")
