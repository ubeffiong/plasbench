#!/usr/bin/env python3
"""Outbreak linkage: a distance rule on truth plasmids is the ceiling; splits and losses cost links; sporadic isolates never link."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "python", "outbreak_linkage.py")
sys.path.insert(0, os.path.join(ROOT, "python"))

import random

rng = random.Random(7)
def dna(n):
    return "".join(rng.choice("ACGT") for _ in range(n))

def mutate(s, rate):
    return "".join(rng.choice("ACGT") if rng.random() < rate else c for c in s)

def fasta(path, records):
    with open(path, "w") as h:
        for name, seq in records.items():
            h.write(f">{name}\n{seq}\n")

def run(args):
    return subprocess.run([sys.executable, TOOL] + args, capture_output=True, text=True)

def rows(path):
    lines = [l.rstrip("\n").split("\t") for l in open(path)]
    return {r[0]: dict(zip(lines[0], r)) for r in lines[1:]}

with tempfile.TemporaryDirectory() as d:
    p = lambda n: os.path.join(d, n)
    a = dna(3000)
    other = dna(3000)
    truth = {"s1/p": a, "s2/p": mutate(a, 0.001), "s3/p": mutate(a, 0.001), "s4/p": other, "s5/p": dna(3000), "s1/c": dna(1500)}
    fasta(p("truth.fa"), truth)
    with open(p("outbreaks.tsv"), "w") as h:
        h.write("sample_id\treplicon_id\toutbreak_id\tcollection_date\n")
        for key, ob, date in [("s1/p", "O1", "2026-01-01"), ("s2/p", "O1", "2026-01-20"), ("s3/p", "O1", "2026-03-05"), ("s4/p", "none", ""), ("s5/p", "", ""), ("s1/c", "", "")]:
            s, r = key.split("/")
            h.write(f"{s}\t{r}\t{ob}\t{date}\n")
    fasta(p("perfect.fa"), {k.replace("/", "/rec_"): v for k, v in truth.items()})
    # Lost: the third outbreak plasmid is missing from the tool's output altogether.
    fasta(p("lost.fa"), {k.replace("/", "/rec_"): v for k, v in truth.items() if k != "s3/p"})
    # Diverged: the tool's copy of one outbreak plasmid is a different sequence, so it no longer links.
    div = {k.replace("/", "/rec_"): v for k, v in truth.items()}
    div["s2/rec_p"] = dna(3000)
    fasta(p("diverged.fa"), div)
    # Spurious: a sporadic isolate's reconstruction is replaced by a copy of the outbreak plasmid.
    spur = {k.replace("/", "/rec_"): v for k, v in truth.items()}
    spur["s4/rec_p"] = mutate(a, 0.001)
    fasta(p("spurious.fa"), spur)
    out = p("out.tsv")
    r = run(["--truth", p("truth.fa"), "--outbreaks", p("outbreaks.tsv"), "--pred", f"perfect={p('perfect.fa')}", "--pred", f"lost={p('lost.fa')}",
             "--pred", f"diverged={p('diverged.fa')}", "--pred", f"spurious={p('spurious.fa')}", "--min-pairs", "1", "--out", out])
    assert r.returncode == 0, r.stderr
    t = rows(out)
    assert t["oracle"]["truth_linked_pairs"] == "3" and t["oracle"]["tp"] == "3" and t["oracle"]["fp"] == "0" and t["oracle"]["f1"] == "1.0000", t["oracle"]
    assert t["oracle"]["max_linked_span_days"] == str(63), t["oracle"]
    assert t["perfect"]["f1"] == "1.0000", t["perfect"]
    assert t["lost"]["unmatched"] == "1" and t["lost"]["tp"] == "1" and t["lost"]["fn"] == "2", t["lost"]
    assert t["diverged"]["tp"] == "1" and t["diverged"]["fn"] == "2" and t["diverged"]["fp"] == "0", t["diverged"]
    # A record of the wrong sequence does not stand for the sporadic plasmid, so it is a missed truth plasmid and never a false link.
    assert t["spurious"]["unmatched"] == "1" and t["spurious"]["fp"] == "0" and t["spurious"]["f1"] == "1.0000", t["spurious"]
    # The rule's own cost: a sporadic isolate carrying the same lineage looks linked to the outbreak, for the oracle as much as for a tool.
    lin = dict(truth)
    lin["s4/p"] = mutate(a, 0.001)
    fasta(p("truth2.fa"), lin)
    fasta(p("perfect2.fa"), {k.replace("/", "/rec_"): v for k, v in lin.items()})
    r = run(["--truth", p("truth2.fa"), "--outbreaks", p("outbreaks.tsv"), "--pred", f"perfect={p('perfect2.fa')}", "--min-pairs", "1", "--out", out])
    t2 = rows(out)
    assert t2["oracle"]["fp"] == "3" and float(t2["oracle"]["precision"]) == 0.5 and t2["perfect"]["fp"] == "3", t2["oracle"]
    # Plasmids of one isolate are never paired; the threshold decides the call.
    r = run(["--truth", p("truth.fa"), "--outbreaks", p("outbreaks.tsv"), "--pred", f"perfect={p('perfect.fa')}", "--threshold", "0.0", "--min-pairs", "1", "--out", out])
    assert r.returncode == 0 and int(rows(out)["perfect"]["tp"]) < 3, rows(out)["perfect"]
    # Too few truth-linked pairs is stated, not scored as a result.
    r = run(["--truth", p("truth.fa"), "--outbreaks", p("outbreaks.tsv"), "--pred", f"perfect={p('perfect.fa')}", "--out", out])
    assert rows(out)["perfect"]["status"] == "too_few_pairs", rows(out)["perfect"]
    bad = run(["--truth", p("truth.fa"), "--outbreaks", p("outbreaks.tsv"), "--pred", "nofile", "--out", out])
    assert bad.returncode == 2
import outbreak_linkage as ol
pair = {"s1/p": ("O1", None), "s2/p": ("O1", None)}
assert ol.score(list(pair), pair, lambda a, b: 0.01, 0.01)["tp"] == 1, "a distance equal to the threshold is a link"
low = ol.score(list(pair), pair, lambda a, b: 0.01, 0.0099)
assert low["tp"] == 0 and low["fn"] == 1, low
assert ol.score(list(pair), pair, lambda a, b: None, 1.0)["called"] == 0, "no record, no call"
half_truth, half_pred = {"s1/p": set(range(10))}, {"s1/r": set(range(5))}
assert ol.best_matches(half_truth, half_pred, 0.5) == {"s1/p": "s1/r"}, "containment equal to the minimum matches"
assert ol.best_matches(half_truth, half_pred, 0.51) == {}, "containment below the minimum does not"
print("ALL OUTBREAK LINKAGE TESTS PASSED")
