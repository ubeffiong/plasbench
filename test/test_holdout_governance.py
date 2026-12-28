#!/usr/bin/env python3
"""holdout_governance.py: a tampered log is caught at the first bad line, a canary is found in either strand, the audit packet is blind."""
import csv
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "holdout_governance.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import holdout_governance as hg  # noqa: E402


def run(*a):
    return subprocess.run([sys.executable, SCRIPT, *a], capture_output=True, text=True)


with tempfile.TemporaryDirectory() as tmp:
    log = os.path.join(tmp, "access.jsonl")
    for who in ("steward", "alice", "bob"):
        assert run("log-add", "--log", log, "--actor", who, "--action", "read", "--holdout", "h1", "--purpose", "score").returncode == 0
    assert run("log-verify", "--log", log).returncode == 0
    lines = open(log).read().splitlines()
    tampered = json.loads(lines[1]); tampered["actor"] = "mallory"
    open(log, "w").write("\n".join([lines[0], json.dumps(tampered, sort_keys=True), lines[2]]) + "\n")
    r = run("log-verify", "--log", log)
    assert r.returncode == 1 and "line 2" in r.stdout and "content changed" in r.stdout, r.stdout
    open(log, "w").write("\n".join([lines[0], lines[2]]) + "\n")      # a deleted entry
    r = run("log-verify", "--log", log)
    assert r.returncode == 1 and "line 2" in r.stdout, r.stdout
    assert hg.log_verify(os.path.join(tmp, "absent.jsonl"))[0] is True

    seq = "ACGTTGCAAGCTTAGGCTAACGTTAGCCTAGGATCCAATTGGCCAATTGGAACCTT"
    canary = os.path.join(tmp, "canary.txt")
    open(canary, "w").write(f"# canaries\nsecret_isolate_7\n{seq}\n")
    clean, dirty, rc = (os.path.join(tmp, n) for n in ("clean.tsv", "dirty.tsv", "rc.tsv"))
    open(clean, "w").write("sample\tf1\nother\t0.5\n")
    open(dirty, "w").write("sample\tf1\nsecret_isolate_7\t0.5\n")
    open(rc, "w").write(f">x\n{hg.revcomp(seq)}\n")
    assert run("leak-check", "--canary", canary, "--files", clean).returncode == 0
    assert "secret_isolate_7" in run("leak-check", "--canary", canary, "--files", clean, dirty).stdout
    assert run("leak-check", "--canary", canary, "--files", rc).returncode == 1       # reverse strand

    reps = os.path.join(tmp, "r.tsv")
    with open(reps, "w") as f:
        f.write("sample_id\treplicon_id\tstratum\tevidence\n")
        for i in range(12):
            f.write(f"s{i}\tp{i}\t{'hard' if i < 4 else 'easy'}\tE{i}\n")
    pk, ky = os.path.join(tmp, "p.tsv"), os.path.join(tmp, "k.tsv")
    assert run("audit-packet", "--replicons", reps, "--stratum-column", "stratum", "--per-stratum", "3", "--seed", "7", "--packet-out", pk, "--key-out", ky).returncode == 0
    packet = list(csv.DictReader(open(pk), delimiter="\t")); key = list(csv.DictReader(open(ky), delimiter="\t"))
    assert len(packet) == 6 and len(key) == 6
    assert all("sample_id" not in p and "replicon_id" not in p and "stratum" not in p for p in packet), packet[0]
    assert {k["stratum"] for k in key} == {"hard", "easy"} and sum(k["stratum"] == "hard" for k in key) == 3
    pk2 = os.path.join(tmp, "p2.tsv")
    run("audit-packet", "--replicons", reps, "--stratum-column", "stratum", "--per-stratum", "3", "--seed", "7", "--packet-out", pk2, "--key-out", os.path.join(tmp, "k2.tsv"))
    assert open(pk).read() == open(pk2).read()                       # seeded
print("test_holdout_governance: ok")
