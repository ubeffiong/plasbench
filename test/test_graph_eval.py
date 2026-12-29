#!/usr/bin/env python3
"""graph_eval.py: node and path scoring on a small graph; a plasmid split into unlinked pieces is assembly-limited whatever the tool does."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "graph_eval.py")

# P1: nodes 1-2-3 linked (one piece). P2: nodes 4 and 5 NOT linked (two pieces). chromosome: 6, 7.
GFA = """H\tVN:Z:1.0
S\t1\t*\tLN:i:1000
S\t2\t*\tLN:i:1000
S\t3\t*\tLN:i:1000
S\t4\t*\tLN:i:500
S\t5\t*\tLN:i:500
S\t6\t*\tLN:i:5000
S\t7\t*\tLN:i:5000
L\t1\t+\t2\t+\t0M
L\t2\t+\t3\t+\t0M
L\t6\t+\t7\t+\t0M
L\t3\t+\t6\t+\t0M
"""


def table(path, header, rows):
    with open(path, "w") as f:
        f.write("\t".join(header) + "\n")
        for r in rows:
            f.write("\t".join(r) + "\n")


with tempfile.TemporaryDirectory() as tmp:
    gfa = os.path.join(tmp, "g.gfa"); open(gfa, "w").write(GFA)
    truth = os.path.join(tmp, "t.tsv")
    table(truth, ("node", "truth"), [("1", "P1"), ("2", "P1"), ("3", "P1"), ("4", "P2"), ("5", "P2"), ("6", "chromosome"), ("7", "chromosome")])
    lens = os.path.join(tmp, "l.tsv"); table(lens, ("plasmid", "length_bp"), [("P1", "3000"), ("P2", "1500")])
    good = os.path.join(tmp, "good.tsv")
    table(good, ("node", "bin"), [("1", "a"), ("2", "a"), ("3", "a"), ("4", "b"), ("5", "b"), ("6", ""), ("7", "")])
    merged = os.path.join(tmp, "merged.tsv")
    table(merged, ("node", "bin"), [("1", "x"), ("2", "x"), ("3", "x"), ("4", "x"), ("5", "x"), ("6", "x"), ("7", "")])
    frag = os.path.join(tmp, "frag.tsv")
    table(frag, ("node", "bin"), [("1", "a"), ("2", "a"), ("3", "c"), ("4", ""), ("5", ""), ("6", ""), ("7", "")])
    out, paths = os.path.join(tmp, "n.tsv"), os.path.join(tmp, "p.tsv")
    r = subprocess.run([sys.executable, SCRIPT, "--gfa", gfa, "--truth-nodes", truth, "--truth-lengths", lens, "--pred", f"good={good}", "--pred", f"merged={merged}", "--pred", f"frag={frag}", "--out", out, "--paths-out", paths], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    nodes = {x["tool"]: x for x in csv.DictReader(open(out), delimiter="\t")}
    rows = {(x["tool"], x["plasmid"]): x for x in csv.DictReader(open(paths), delimiter="\t")}
    assert nodes["good"]["f1"] == "1.0000" and nodes["good"]["whole"] == "2" and nodes["good"]["merged"] == "0"
    assert float(nodes["merged"]["precision"]) < 1.0 and nodes["merged"]["merged"] == "2"
    assert rows[("frag", "P1")]["status"] == "fragmented" and rows[("frag", "P2")]["status"] == "missed"
    assert rows[("good", "P1")]["connected_in_bin"] == "yes" and rows[("good", "P2")]["connected_in_bin"] == "no"
    # the ceiling does not depend on the tool: P2 is two unlinked pieces, so no tool can return it as one
    assert all(rows[(t, "P2")]["assembly_limited"] == "yes" and rows[(t, "P2")]["components"] == "2" for t in nodes)
    assert rows[("good", "P2")]["single_molecule_ceiling"] == "0.3333" and rows[("good", "P1")]["single_molecule_ceiling"] == "1.0000"
    assert rows[("good", "P1")]["assembly_limited"] == "no"
    bad = os.path.join(tmp, "bad.gfa"); open(bad, "w").write("S\t1\n")
    assert subprocess.run([sys.executable, SCRIPT, "--gfa", bad, "--truth-nodes", truth, "--pred", f"x={good}", "--out", out, "--paths-out", paths], capture_output=True).returncode == 2
print("test_graph_eval: ok")
