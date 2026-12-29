#!/usr/bin/env python3
"""Lineage clusters inside the resampling: opt-in only, same method, and a lineage that spans studies widens the interval."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(ROOT, "python")
sys.path.insert(0, PY)
import aggregate_results as ar

def write(path, text):
    open(path, "w", newline="").write(text)

with tempfile.TemporaryDirectory() as d:
    p = lambda n: os.path.join(d, n)
    samples = [f"s{i}" for i in range(12)]
    # Twelve isolates from twelve studies, but they fall into six plasmid lineages of two.
    write(p("sheet.tsv"), "sample_id\tsource_study\n" + "".join(f"{s}\tstudy{i}\n" for i, s in enumerate(samples)))
    write(p("lineage.tsv"), "sample_id\tsource_study\n" + "".join(f"{s}\tlineage:{i // 2}\n" for i, s in enumerate(samples)))
    vals = [0.9, 0.88, 0.91, 0.89, 0.5, 0.52, 0.48, 0.51, 0.2, 0.22, 0.19, 0.21]
    with open(p("scores.tsv"), "w") as h:
        h.write("sample\ttool\tanalysis_track\tf1\n")
        for s, v in zip(samples, vals):
            h.write(f"{s}\ttoolA\tshort_read\t{v}\n")
    # The default is untouched: the study clusters, and a file only replaces them when asked for.
    default, used = ar.sample_clusters(p("sheet.tsv"))
    assert used == "source_study" and len(set(default.values())) == 12, (used, default)
    over, used2 = ar.sample_clusters(p("sheet.tsv"), p("lineage.tsv"))
    assert used2 == "cluster_file" and len(set(over.values())) == 6, over
    # A sample the file does not name keeps its study cluster.
    write(p("part.tsv"), "sample_id\tsource_study\ns0\tlineage:x\ns1\tlineage:x\n")
    part, _ = ar.sample_clusters(p("sheet.tsv"), p("part.tsv"))
    assert part["s0"] == part["s1"] == "lineage:x" and part["s2"] == "source_study:study2", part
    write(p("bad.tsv"), "id\tgroup\ns0\tx\n")
    try:
        ar.read_cluster_override(p("bad.tsv"))
        raise AssertionError("a file without the expected columns was accepted")
    except SystemExit as exc:
        assert "sample_id" in str(exc)
    out = p("out.tsv")
    r = subprocess.run([sys.executable, os.path.join(PY, "cluster_sensitivity.py"), "--scores", p("scores.tsv"), "--sample-sheet", p("sheet.tsv"),
                        "--cluster-file", p("lineage.tsv"), "--out", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    lines = [l.rstrip("\n").split("\t") for l in open(out)]
    row = dict(zip(lines[0], lines[1]))
    assert row["study_clusters"] == "12" and row["lineage_clusters"] == "6" and row["status"] == "exploratory", row
    assert float(row["width_ratio"]) > 1.0, row  # the lineages carry the variation, so counting them as independent studies was optimistic
    write(p("three.tsv"), "sample_id\tsource_study\n" + "".join(f"{s}\tlineage:{i // 4}\n" for i, s in enumerate(samples)))
    r = subprocess.run([sys.executable, os.path.join(PY, "cluster_sensitivity.py"), "--scores", p("scores.tsv"), "--sample-sheet", p("sheet.tsv"),
                        "--cluster-file", p("three.tsv"), "--out", out], capture_output=True, text=True)
    lines = [l.rstrip("\n").split("\t") for l in open(out)]
    row = dict(zip(lines[0], lines[1]))
    assert row["status"] == "too_few_clusters" and row["lineage_low"] == "", row
    # The edge of the rule: the default minimum is 5 clusters, so exactly 5 gets an interval and exactly 4 does not.
    for clusters, expected in ((5, "exploratory"), (4, "too_few_clusters")):
        write(p("edge.tsv"), "sample_id\tsource_study\n" + "".join(f"{s}\tlineage:{i % clusters}\n" for i, s in enumerate(samples)))
        r = subprocess.run([sys.executable, os.path.join(PY, "cluster_sensitivity.py"), "--scores", p("scores.tsv"), "--sample-sheet", p("sheet.tsv"),
                            "--cluster-file", p("edge.tsv"), "--out", out], capture_output=True, text=True)
        lines = [l.rstrip("\n").split("\t") for l in open(out)]
        row = dict(zip(lines[0], lines[1]))
        assert row["lineage_clusters"] == str(clusters) and row["status"] == expected, (clusters, row)
print("ALL CLUSTER SENSITIVITY TESTS PASSED")
