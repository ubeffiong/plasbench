#!/usr/bin/env python3
"""Every column of the per-bin tables and every key of their provenance file has a place in the Bins view (config/bin_report_wiring.tsv).

  * each column of each contract in config/table_contracts.tsv for the bin tables, and each key the scorecard writes into its provenance file, has a row in the register;
  * a row of the register names a column or key that exists (no stale row), and its element is a token that really appears in the rendered view (page or embedded detail);
  * a column that is deliberately not drawn says why (element 'not_drawn' and a note);
  * the report's surface list no longer calls these tables 'partly' drawn.
A column added to a table later fails this test until the view shows it and the register says where.
Standard library only.
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_scorecard as bsc  # noqa: E402
import bin_view_fixture as fx  # noqa: E402
import report_bins_view as bv  # noqa: E402
import table_contracts as tc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:400]}")
    ok &= bool(good)


TABLES = ["bin_scorecard", "bin_checks", "bin_scorecard_contigs", "bin_features", "bin_scorecard_validation", "bin_scorecard_whatif", "bin_scorecard_calibration", "bin_scorecard_calibration_proposal", "bin_truth_outcomes"]
register = [r for r in bv.read_config_tsv("bin_report_wiring.tsv")]
by = {(r["source"], r["column"]): r for r in register}
contracts = tc.load()

with tempfile.TemporaryDirectory() as tmp:
    res = os.path.join(tmp, "res")
    fx.make(res)
    page = bv.inject("<html><head><style></style></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", res)
    prefix = os.path.join(tmp, "p")
    bsc.write_outputs(prefix, [], [], [], extra={"components": ["depth"], "tool_versions": bsc.observed_versions(), "schema_version": 1})
    keys = sorted(json.load(open(prefix + ".bin_scorecard.provenance.json", encoding="utf-8")))

print("the register is complete")
missing = []
for t in TABLES:
    for col in contracts["benchmark.%s.tsv" % t][1]:
        if (t, col) not in by:
            missing.append("%s.%s" % (t, col))
check("every contract column of the %d bin tables has a row" % len(TABLES), not missing, missing[:8])
missing_keys = [k for k in keys if ("provenance.json", k) not in by]
check("every key the scorecard writes into its provenance file has a row", not missing_keys, missing_keys)
stale = [k for k in by if (k[0] != "provenance.json" and k[1] not in contracts.get("benchmark.%s.tsv" % k[0], (0, []))[1]) or (k[0] == "provenance.json" and k[1] not in keys)]
check("no row names a column or key that does not exist", not stale, stale[:8])

print("the register is true")
absent = [(k, r["element"]) for k, r in by.items() if r["element"] != "not_drawn" and r["element"] not in page]
check("every element named is in the rendered view", not absent, absent[:6])
undrawn = [k for k, r in by.items() if r["element"] == "not_drawn" and not r.get("note", "").strip()]
check("a column that is not drawn says why", not undrawn, undrawn)
check("every row of the register has a note or an element", all(r["element"] for r in register))
check("the register has no duplicate row", len(by) == len(register), (len(by), len(register)))

print("the report's surface list")
text = open(os.path.join(ROOT, "python", "report_surfaces.py"), encoding="utf-8").read()
for t in ("bin_scorecard.tsv", "bin_checks.tsv", "bin_scorecard_contigs.tsv", "bin_features.tsv", "bin_scorecard_validation.tsv", "bin_scorecard_whatif.tsv", "bin_scorecard_calibration.tsv", "bin_scorecard_calibration_proposal.tsv",
          "bin_truth_outcomes.tsv", "bin_scorecard.provenance.json"):
    i = text.index('S("benchmark.%s"' % t)
    seg = text[i:text.index("expected=False)", i) if "expected=False)" in text[i:i + 1500] else i + 900]
    check("%s is shown in the Bins view, not just listed in the explorer" % t, '"shown"' in seg and "partly" not in seg, seg[-160:])

print("the tool versions the provenance records")
bsc.TOOL_VERSIONS.clear()
bsc.remember_versions({"callers": {"mob_typer": {"status": "ok", "version": "3.1.9", "database": "mob-suite 2023", "features": 4}, "abricate": {"status": "failed", "reason": "x"}, "blank": {"status": "", "version": " "}, "junk": "text"}})
check("a caller's status, version and database are kept; nothing else and nothing blank", bsc.TOOL_VERSIONS.get("mob_typer") == {"status": "ok", "version": "3.1.9", "database": "mob-suite 2023"} and bsc.TOOL_VERSIONS.get("abricate") == {"status": "failed"} and "blank" not in bsc.TOOL_VERSIONS and "junk" not in bsc.TOOL_VERSIONS, bsc.TOOL_VERSIONS)
bsc.remember_versions({"callers": {"abricate": {"status": "ok", "version": "1.0.1"}, "mob_typer": {"status": "ok", "version": "9.9.9"}}})
check("the first record with a version wins and a later record adds a missing version", bsc.TOOL_VERSIONS["mob_typer"]["version"] == "3.1.9" and bsc.TOOL_VERSIONS["abricate"].get("version") == "1.0.1", bsc.TOOL_VERSIONS)
seen = bsc.observed_versions(extra_tools=("definitely_not_a_program_xyz",))
check("a program that is not installed is recorded as not installed, never given a version", seen["definitely_not_a_program_xyz"] == {"version": "not installed"} and "mob_typer" in seen)
import subprocess as _sp, shutil as _sh
class _Done:
    def __init__(self, out="", err=""): self.stdout, self.stderr = out, err
_asked = []
def _fake_run(cmd, **kw):
    _asked.append(cmd)
    name, flag = cmd[0], cmd[1]
    if name == "prodigal":      # rejects --version, answers -v on stderr
        return _Done("", "Unknown option.\n") if flag == "--version" else _Done("", "\nProdigal V2.6.3: February, 2016\n")
    if name == "hmmsearch":     # no --version option; -h prints a banner
        return _Done("", 'Failed to parse command line: No such option "--version".\n') if flag == "--version" else _Done("# hmmsearch :: search profile(s) against a sequence database\n# HMMER 3.4 (Aug 2023); http://hmmer.org/\n")
    return _Done("", "Usage: whatever [options]\n")
_real_run, _real_which = _sp.run, _sh.which
_sp.run, _sh.which = _fake_run, (lambda n: "/x/" + n if n in ("prodigal", "hmmsearch", "oddball") else None)
try:
    got = {n: bsc.program_version(n) for n in ("prodigal", "hmmsearch", "oddball", "absent")}
finally:
    _sp.run, _sh.which = _real_run, _real_which
check("prodigal and hmmsearch give their own version, not an error message", got["prodigal"].startswith("Prodigal V2.6.3") and got["hmmsearch"].startswith("HMMER 3.4"), got)
check("a program with no readable version is 'unreported' and an absent one 'not installed'", got["oddball"] == "unreported" and got["absent"] == "not installed", got)

bsc.TOOL_VERSIONS.clear()

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
