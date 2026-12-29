#!/usr/bin/env python3
"""The templates of docs/MANUAL_ANALYSES.md and docs/OUTBREAK_LINKAGE.md are accepted by the commands they are for."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
T = lambda n: os.path.join(ROOT, "docs", "templates", n)
doc = open(os.path.join(ROOT, "docs", "MANUAL_ANALYSES.md"), encoding="utf-8").read()

# Every template the page links exists, and every template file is linked from some page.
import re
linked = set(re.findall(r"templates/([a-z_]+\.tsv)", doc + open(os.path.join(ROOT, "docs", "OUTBREAK_LINKAGE.md"), encoding="utf-8").read()))
present = set(os.listdir(os.path.join(ROOT, "docs", "templates")))
assert linked == present, (linked ^ present)

with tempfile.TemporaryDirectory() as d:
    gfa = os.path.join(d, "g.gfa")
    open(gfa, "w").write("S\t1\tACGTACGTACGT\nS\t2\tAAAACCCCGGGG\nS\t3\tTTTTGGGGCCCC\nS\t4\tACACACACAC\nL\t2\t+\t3\t+\t0M\n")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "python", "graph_eval.py"), "--gfa", gfa, "--truth-nodes", T("graph_truth_nodes.tsv"), "--truth-lengths", T("graph_truth_lengths.tsv"),
                        "--pred", f"t={T('graph_pred_bins.tsv')}", "--out", os.path.join(d, "o.tsv"), "--paths-out", os.path.join(d, "p.tsv")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    paths = open(os.path.join(d, "p.tsv")).read()
    assert "plasmid_A" in paths and "plasmid_B" in paths, paths
import outbreak_linkage
ob = outbreak_linkage.read_outbreaks(T("outbreak_truth.tsv"))
assert ob["sample_a/plasmid_1"][0] == "OUTBREAK_1" and ob["sample_c/plasmid_1"][0] is None, ob
for name, need in (("adaptive_features.tsv", {"sample_id"}), ("adaptive_candidates.tsv", {"sample_id", "cluster"})):
    head = open(T(name)).readline().rstrip("\n").split("\t")
    assert need <= set(head) and len(head) > len(need), (name, head)
    assert all(h in head for h in ("genome_mb", "plasmid_count", "gc_percent")), (name, head)
print("ALL MANUAL ANALYSES DOCS TESTS PASSED")
