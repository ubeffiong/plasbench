#!/usr/bin/env python3
"""tool_cards.py: registries are joined by tool; a missing value stays empty; the real registries build a card for every capability row."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "tool_cards.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import tool_cards as tc  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    cfg = os.path.join(tmp, "config"); os.makedirs(cfg)
    open(os.path.join(cfg, "tool_capabilities.tsv"), "w").write(
        "tool\tmethod_class\tbinning_capable\tprimary_input\tanalysis_track\tevaluation_task\tvalidation_status\nA\tbinning\tyes\tassembly\tshort_read\tt\treal\nB\tclassifier\tno\tassembly\tshort_read\tt\treal\n")
    open(os.path.join(cfg, "tool_installers.tsv"), "w").write("tool\tprofile\tinstall_mode\truntime\tverify_command\nA\tp\tconda\tenv\ta --version\n")
    open(os.path.join(cfg, "tool_database_releases.tsv"), "w").write(
        "# comment\ntool\tuses_reference_database\tdatabase\tdatabase_release_date\tdatabase_version\nA\tyes\tDB1\t2023-01-01\tv1\n")
    rows = {r["tool"]: r for r in tc.build(cfg)}
    assert rows["A"]["database"] == "DB1" and rows["A"]["install_mode"] == "conda" and rows["A"]["uses_reference_database"] == "yes"
    assert rows["B"]["install_mode"] == "" and rows["B"]["uses_reference_database"] == "not_recorded" and rows["B"]["database"] == ""
    out, md = os.path.join(tmp, "c.tsv"), os.path.join(tmp, "c.md")
    r = subprocess.run([sys.executable, SCRIPT, "--config", cfg, "--out", out, "--markdown", md], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "## B" in open(md).read() and "not recorded" in open(md).read()
    assert subprocess.run([sys.executable, SCRIPT, "--config", os.path.join(tmp, "none"), "--out", out], capture_output=True).returncode == 1
# the shipped registries: every tool in the capability table gets a card
real = {r["tool"] for r in tc.build(os.path.join(ROOT, "config"))}
caps = set(tc.read(os.path.join(ROOT, "config", "tool_capabilities.tsv")))
assert caps and caps <= real
print("test_tool_cards: ok")
