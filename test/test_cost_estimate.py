#!/usr/bin/env python3
"""cost_estimate.py: price = thread-hours x stated rate; a tool over the laptop's memory is flagged; every row says its rates are assumptions."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "cost_estimate.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import cost_estimate as ce  # noqa: E402

shipped = ce.read_profiles(ce.DEFAULT_ASSUMPTIONS)
assert {"cloud_general", "hpc_academic"} <= set(shipped)
with tempfile.TemporaryDirectory() as tmp:
    src, prof, out = (os.path.join(tmp, n) for n in ("c.tsv", "p.tsv", "o.tsv"))
    open(src, "w").write("analysis_track\ttask\ttool\tthread_hours_per_isolate\tpeak_memory_gb\n"
                         "short_read\tt\tbig\t2.0\t64\nshort_read\tt\tsmall\t0.5\t3\nshort_read\tt\tnomem\t1.0\t\n")
    open(prof, "w").write("# c\nprofile\tusd_per_thread_hour\tkg_co2e_per_thread_hour\tlaptop_memory_gb\tlaptop_threads\tnote\nx\t0.10\t0.02\t16\t4\tn\n")
    r = subprocess.run([sys.executable, SCRIPT, "--cost-accuracy", src, "--assumptions", prof, "--profile", "x", "--out", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = {x["tool"]: x for x in csv.DictReader(open(out), delimiter="\t")}
    assert rows["big"]["usd_per_isolate"] == "0.2000" and rows["big"]["kg_co2e_per_isolate"] == "0.0400"
    assert rows["big"]["fits_laptop"] == "no" and rows["small"]["fits_laptop"] == "yes" and rows["nomem"]["fits_laptop"] == "unknown"
    assert all(x["assumption"] == "yes" for x in rows.values())
    assert subprocess.run([sys.executable, SCRIPT, "--cost-accuracy", src, "--assumptions", prof, "--profile", "nope", "--out", out], capture_output=True).returncode == 2
print("test_cost_estimate: ok")
