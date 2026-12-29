#!/usr/bin/env python3
"""trivial_baseline.py: each rule selects what it says, and writes the normal tool output file."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "trivial_baseline.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import trivial_baseline as tb  # noqa: E402

recs = [("chr", "GC" * 3000 + "AT" * 3000),      # 6000 bp, GC .5, long-ish
        ("p1", "AT" * 400),                      # 800 bp, GC 0
        ("p2", "ATAC" * 250)]                    # 1000 bp, GC .25
assert [n for n, _ in tb.select(recs, "none")] == []
assert [n for n, _ in tb.select(recs, "all")] == ["chr", "p1", "p2"]
assert [n for n, _ in tb.select(recs, "short", length_cutoff=2000)] == ["p1", "p2"]
assert [n for n, _ in tb.select(recs, "gc", gc_delta=0.1)] == ["p1", "p2"]
try:
    tb.select(recs, "bogus")
    raise AssertionError("unknown rule accepted")
except ValueError:
    pass
with tempfile.TemporaryDirectory() as tmp:
    asm = os.path.join(tmp, "a.fa")
    open(asm, "w").write("".join(f">{n}\n{s}\n" for n, s in recs))
    out = os.path.join(tmp, "o")
    r = subprocess.run([sys.executable, SCRIPT, "--assembly", asm, "--out-dir", out, "--length-cutoff", "2000"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert sorted(os.listdir(out)) == [f"pred_baseline_{x}.plasmid.fasta" for x in ("all", "gc", "none", "short")]
    assert tb.read_fasta(os.path.join(out, "pred_baseline_short.plasmid.fasta"))[0][0] == "p1"
    assert os.path.getsize(os.path.join(out, "pred_baseline_none.plasmid.fasta")) == 0
    open(asm, "w").write("")
    assert subprocess.run([sys.executable, SCRIPT, "--assembly", asm, "--out-dir", out], capture_output=True).returncode == 2
print("test_trivial_baseline: ok")
