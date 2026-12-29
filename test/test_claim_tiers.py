#!/usr/bin/env python3
"""claim_tiers.py: structure_supported on k-mer or alignment evidence is refused; every analysis the plan lists as done has a tier; the page matches the table."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import claim_tiers as ct  # noqa: E402

row = lambda c, t, e: {"command": c, "tier": t, "evidence": e, "note": ""}  # noqa: E731
assert ct.problems([row("a", "structure_supported", "graph")], set(), {"a"}) == []
assert ct.problems([row("a", "structure_supported", "read")], set(), {"a"}) == []
assert "needs read or graph evidence" in ct.problems([row("a", "structure_supported", "kmer")], set(), {"a"})[0]
assert "needs read or graph evidence" in ct.problems([row("a", "structure_supported", "alignment")], set(), {"a"})[0]
assert ct.problems([row("a", "molecule_assigned", "kmer")], set(), {"a"}) == []                      # a lower tier on weak evidence is fine
assert any("not one of" in p for p in ct.problems([row("a", "proven", "kmer")], set(), {"a"}))
assert any("evidence" in p for p in ct.problems([row("a", "not_a_claim", "vibes")], set(), {"a"}))
assert any("listed twice" in p for p in ct.problems([row("a", "not_a_claim", "none")] * 2, set(), {"a"}))
assert any("has no claim tier" in p for p in ct.problems([], {"b"}, {"b"}))
assert any("not a plasbench analysis" in p for p in ct.problems([row("zzz", "not_a_claim", "none")], set(), {"a"}))
r = subprocess.run([sys.executable, os.path.join(ROOT, "python", "claim_tiers.py"), "--check"], capture_output=True, text=True)
assert r.returncode == 0, r.stdout + r.stderr          # the shipped table and page
print("test_claim_tiers: ok")
