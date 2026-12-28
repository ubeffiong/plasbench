#!/usr/bin/env python3
"""export_definition.py: datasets, methods, metrics and results are listed from scores.tsv; the data id comes from the manifest; no metric is invented."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "export_definition.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import write_manifest as wm  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    open(os.path.join(tmp, "scores.tsv"), "w").write("sample\ttool\tanalysis_track\tf1\tprecision\tnote\ns1\ta\tshort_read\t0.5\t0.6\tx\ns2\ta\tshort_read\t0.7\t\ty\n")
    json.dump({"tool_version": "9.9", "scoring_version": "3", "data_version": {"data_id": "abc"}}, open(os.path.join(tmp, "run_manifest.json"), "w"))
    out = os.path.join(tmp, "d.json")
    r = subprocess.run([sys.executable, SCRIPT, "--results-dir", tmp, "--out", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    d = json.load(open(out))
    assert d["schema"] == "plasbench.benchmark_definition.v1" and d["data_id"] == "abc" and d["plasbench_version"] == "9.9"
    assert d["datasets"] == ["s1", "s2"] and d["methods"] == [{"tool": "a", "analysis_track": "short_read"}]
    assert d["metrics"] == ["f1", "precision"] and d["validated_against_external_schema"] is False
    assert d["results"][1]["metrics"] == {"f1": 0.7}                       # the blank precision is absent, not 0
    assert subprocess.run([sys.executable, SCRIPT, "--results-dir", os.path.join(tmp, "none"), "--out", out], capture_output=True).returncode == 2

# data_version: same cohort -> same id; one changed truth table -> a different id; an unreadable checksum -> no id, named
a = wm.data_version_record({"sha256": "S"}, {"s1": {"sha256": "1"}, "s2": {"sha256": "2"}}, {"panel_id": "p"})
b = wm.data_version_record({"sha256": "S"}, {"s2": {"sha256": "2"}, "s1": {"sha256": "1"}}, {"panel_id": "p"})
c = wm.data_version_record({"sha256": "S"}, {"s1": {"sha256": "1"}, "s2": {"sha256": "X"}}, {"panel_id": "p"})
assert a["data_id"] == b["data_id"] and a["data_id"] != c["data_id"] and a["truth_tables"] == 2 and a["panel_id"] == "p"
u = wm.data_version_record({"sha256": "S"}, {"s1": {"sha256": None}}, None)
assert u["data_id"] is None and u["unavailable"] == ["s1"]
print("test_export_definition: ok")
