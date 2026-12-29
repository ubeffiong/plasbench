#!/usr/bin/env python3
"""failure_causes.py: a plasmid under the tool's own length filter is tagged as such; an unexplained miss says so; every cause is inferred."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "failure_causes.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import failure_causes as fc  # noqa: E402


def row(**kw):
    base = {"sample": "s", "tool": "t", "plasmid": "p", "plasmid_length": "5000", "outcome": "whole", "best_candidate_coverage": "1.0",
            "combined_coverage": "1.0", "n_fragments": "0", "n_redundant": "0", "n_chimeric_touching": "0"}
    base.update({k: str(v) for k, v in kw.items()})
    return base


assert fc.causes_of(row(), 0)[0] == []                                                    # a whole plasmid has no cause
assert fc.causes_of(row(plasmid_length=900, combined_coverage=0.0, best_candidate_coverage=0.0), 1000)[0] == ["length_filter_dropout"]
assert fc.causes_of(row(plasmid_length=900, combined_coverage=0.0, best_candidate_coverage=0.0), 0)[0] == ["no_cause_inferred"]
assert fc.causes_of(row(n_chimeric_touching=2, best_candidate_coverage=0.95), 0)[0] == ["chimeric_join"]
assert fc.causes_of(row(n_chimeric_touching=1, best_candidate_coverage=0.95), 0)[0] == ["chimeric_join"]          # one is enough
assert fc.causes_of(row(plasmid_length=1000, combined_coverage=0.0, best_candidate_coverage=0.0), 1000)[0] == ["no_cause_inferred"]  # at the minimum: kept
assert fc.causes_of(row(n_fragments=2, best_candidate_coverage=0.4, combined_coverage=0.9), 0)[0] == ["fragmentation"]
assert fc.causes_of(row(n_redundant=1), 0)[0] == ["duplicate_calls"]
assert fc.causes_of(row(best_candidate_coverage=0.5, combined_coverage=0.5), 0)[0] == ["low_coverage_recovery"]
assert fc.causes_of(row(combined_coverage=""), 0)[0] == []                                # unknown coverage: not tagged

with tempfile.TemporaryDirectory() as tmp:
    src = os.path.join(tmp, "m.tsv")
    cols = list(row())
    with open(src, "w") as f:
        f.write("\t".join(cols) + "\n")
        for r in (row(tool="a", plasmid="small", plasmid_length=900, combined_coverage=0, best_candidate_coverage=0),
                  row(tool="a", plasmid="ok"), row(tool="b", plasmid="small", plasmid_length=900, combined_coverage=0, best_candidate_coverage=0)):
            f.write("\t".join(r[c] for c in cols) + "\n")
    out, summ = os.path.join(tmp, "o.tsv"), os.path.join(tmp, "s.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--multiplicity", src, "--min-length", "a=1000", "--out", out, "--summary", summ], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    detail = list(csv.DictReader(open(out), delimiter="\t"))
    by = {(d["tool"], d["plasmid"]): d for d in detail}
    assert set(by) == {("a", "small"), ("b", "small")} and by[("a", "small")]["causes"] == "length_filter_dropout" and by[("b", "small")]["causes"] == "no_cause_inferred"
    assert all(d["evidence"].endswith("(inferred)") for d in detail)
    assert subprocess.run([sys.executable, SCRIPT, "--multiplicity", src, "--min-length", "bad", "--out", out, "--summary", summ], capture_output=True).returncode == 2
print("test_failure_causes: ok")
