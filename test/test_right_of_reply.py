#!/usr/bin/env python3
"""Right of reply: a chained log, a deadline, replies that block or clear publication, and a results file that cannot change underneath."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "python", "right_of_reply.py")

def run(*args):
    return subprocess.run([sys.executable, TOOL] + list(args), capture_output=True, text=True)

with tempfile.TemporaryDirectory() as d:
    p = lambda n: os.path.join(d, n)
    open(p("results.tsv"), "w").write("tool\tf1\ngplas2\t0.71\nmob_recon\t0.64\nplasmidfinder\t0.30\n")
    base = ["--round", "r1", "--log", p("log.jsonl")]
    r = run("open", "--results", p("results.tsv"), "--tools", "gplas2,mob_recon,plasmidfinder", "--opened", "2027-02-01", "--days", "14", "--packet-dir", p("packets"), *base)
    assert r.returncode == 0 and "reply by 2027-02-15" in r.stdout, r.stdout + r.stderr
    packet = open(p("packets/gplas2.packet.md")).read()
    assert "0.71" in packet and "0.64" not in packet and "2027-02-15" in packet, packet  # a tool sees only its own rows
    # Inside the window nothing can be published.
    c = run("check", "--results", p("results.tsv"), "--today", "2027-02-05", *base)
    assert c.returncode == 1 and "still inside its reply window" in c.stdout
    run("record", "--tool", "gplas2", "--reply", "accepted", "--by", "dev1", *base)
    run("record", "--tool", "mob_recon", "--reply", "disputed", "--by", "dev2", "--note", "wrong version", *base)
    s = run("status", "--today", "2027-02-20", *base)
    assert "mob_recon" in s.stdout and "blocked" in s.stdout and "plasmidfinder" in s.stdout and "overdue" in s.stdout and "chain intact" in s.stdout, s.stdout
    # An unresolved dispute blocks; a silent tool after the deadline does not.
    c = run("check", "--results", p("results.tsv"), "--today", "2027-02-20", *base)
    assert c.returncode == 1 and "mob_recon: disputed and not resolved" in c.stdout and "plasmidfinder" not in c.stdout, c.stdout
    run("record", "--tool", "mob_recon", "--reply", "resolved", "--by", "steward", *base)
    c = run("check", "--results", p("results.tsv"), "--today", "2027-02-20", *base)
    assert c.returncode == 0 and "publication allowed" in c.stdout, c.stdout
    # The results file may not change after the round opened.
    open(p("results.tsv"), "a").write("extra\t0.9\n")
    c = run("check", "--results", p("results.tsv"), "--today", "2027-02-20", *base)
    assert c.returncode == 1 and "results file changed" in c.stdout
    # A reply for a tool the round never opened is refused.
    assert run("record", "--tool", "unknown", "--reply", "accepted", "--by", "x", *base).returncode == 2
    # Editing an earlier line breaks the chain and blocks publication.
    lines = open(p("log.jsonl")).read().splitlines()
    first = json.loads(lines[0])
    first["actor"] = "someone else"
    lines[0] = json.dumps(first, sort_keys=True)
    open(p("log.jsonl"), "w").write("\n".join(lines) + "\n")
    c = run("check", "--today", "2027-02-20", *base)
    assert c.returncode == 1 and "content changed after it was written" in c.stdout, c.stdout
print("ALL RIGHT OF REPLY TESTS PASSED")
