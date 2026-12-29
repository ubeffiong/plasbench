#!/usr/bin/env python3
"""cite.py: the block names the release, cohort and run; a missing fact is 'not recorded'; a run from another version, or on another sheet, is flagged."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "cite.py")
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def run(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)


with tempfile.TemporaryDirectory() as tmp:
    cff = os.path.join(tmp, "CITATION.cff")
    open(cff, "w").write('cff-version: 1.2.0\ntitle: "PlasBench: A Test"\nauthors:\n  - family-names: "Doe"\n    given-names: "Jane"\n'
                         'repository-code: "https://example.org/plasbench"\n# a comment\ndoi: "10.5281/zenodo.1"   # concept\nversion: "0.6.3"\ndate-released: "2026-12-06"\n')
    manifest = os.path.join(tmp, "run_manifest.json")
    json.dump({"tool_version": "0.6.3", "scoring_version": "3.0", "data_version": {"data_id": "abc123", "panel_id": "p1", "sample_sheet_sha256": "S1"},
               "tools": {"geNomad": {"available": True, "version": "1.8"}, "gone": {"available": False, "version": "9"}}}, open(manifest, "w"))
    lock = os.path.join(tmp, "public-v4.lock.json")
    json.dump({"sample_sheet": "public-v4.tsv", "sample_sheet_sha256": "S1"}, open(lock, "w"))

    r = run("--citation", cff, "--manifest", manifest, "--cohort-lock", lock)
    check("it runs", r.returncode == 0, r.stderr)
    check("the block names the release, DOI, date and author, reading past a comment and quotes",
          "version 0.6.3 (2026-12-06)" in r.stdout and "doi:10.5281/zenodo.1." in r.stdout and "Doe, Jane" in r.stdout, r.stdout)
    check("it names the cohort lock and its checksum, and the run's scoring version, data id and panel",
          "public-v4.lock.json" in r.stdout and "sha256 S1" in r.stdout and "scoring version 3.0" in r.stdout and "data id abc123" in r.stdout and "panel p1" in r.stdout, r.stdout)
    check("only available tools are listed, with their versions", "geNomad 1.8" in r.stdout and "gone" not in r.stdout, r.stdout)
    check("a matching run and cohort carry no note, and the neutrality statement is there", "NOTE:" not in r.stdout and "protocol is published before any results" in r.stdout, r.stdout)

    r = run("--citation", cff)
    check("without a manifest or lock every run fact is 'not recorded' and two notes say so", r.stdout.count("not recorded") >= 6 and r.stdout.count("NOTE:") == 2, r.stdout)

    json.dump({"tool_version": "0.6.2", "data_version": {"sample_sheet_sha256": "OTHER"}}, open(manifest, "w"))
    r = run("--citation", cff, "--manifest", manifest, "--cohort-lock", lock)
    check("a run from another PlasBench version is flagged", "made with PlasBench 0.6.2" in r.stdout and "cite the release that produced the run" in r.stdout, r.stdout)
    check("a run on a different sample sheet from the lock is flagged", "does not match the cohort lock" in r.stdout, r.stdout)

    r = run("--citation", cff, "--format", "bibtex")
    check("bibtex gives a @software entry for the release", r.stdout.startswith("@software{plasbench2026,") and "doi = {10.5281/zenodo.1}" in r.stdout and "author = {Doe, Jane}" in r.stdout, r.stdout)
    r = run("--citation", cff, "--format", "json")
    check("json carries the same facts", json.loads(r.stdout)["version"] == "0.6.3" and json.loads(r.stdout)["run"]["from_manifest"] is False, r.stdout)
    check("a missing CITATION.cff is an error", run("--citation", os.path.join(tmp, "nope.cff")).returncode == 2)
    check("the shipped CITATION.cff reads", run().returncode == 0 and "zenodo" in run().stdout.lower())

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL CITE TESTS PASSED")
