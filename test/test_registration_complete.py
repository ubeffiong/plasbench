#!/usr/bin/env python3
"""Nothing is written, tested or registered by accident.

Three static checks that need no run and no demo results (test_script_wiring.py and test_report_surfaces.py check the same families against a run):

  1. every test file under test/ is run by test/run_tests.sh and has a line in test/shard_weights.tsv, unless another registered test drives it (DRIVEN below);
  2. every `benchmark.<name>.<ext>` file that a script under python/ or scripts/ writes or reads by that literal name is classified by python/report_surfaces.py,
     so a new output cannot reach a results folder without a decision about where the report shows it;
  3. every python/ module is reached by something other than its own tests and the documents generated from the module list (a stage script, the CLI, an adapter,
     a workflow or another module), unless it is a documented maintainer script.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
FAILURES = []

# Test files that a registered test runs itself (the second column says which).
DRIVEN = {
    "test_add_tool_e2e.py": "test_add_tool_e2e.sh runs it first",
    "test_readqc_panel_js.mjs": "test_readqc_panel_js.py runs it with node",
}
# Maintainer scripts that no stage calls; each is covered by the test named (test_script_wiring.py lists the same set with the reasons).
MAINTAINER_SCRIPTS = {
    "build_guide_toc", "build_implementation_catalogue", "build_support_tools_doc", "make_workflow_crate", "refresh_sample_report",
    "relabel_cohort_provenance", "sync_publishing_versions",
}
GENERATORS = {"python/build_implementation_catalogue.py", "python/build_ai_kb.py", "python/build_reference_docs.py", "python/report_inputs.py"}


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


def tracked():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    return [p for p in out if p] or [os.path.relpath(os.path.join(d, n), ROOT).replace("\\", "/") for d, _, names in os.walk(ROOT) for n in names]


def read(relative):
    try:
        with open(os.path.join(ROOT, relative), encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


files = tracked()

# 1 -- tests ---------------------------------------------------------------------------------------------------------------------------------
runner = read("test/run_tests.sh")
weights = {line.split("\t")[0] for line in read("test/shard_weights.tsv").splitlines() if line and not line.startswith("#")}
tests = sorted(n for n in os.listdir(os.path.join(ROOT, "test")) if re.match(r"test_[^/]+\.(py|sh|mjs)$", n))
unregistered = [t for t in tests if t not in DRIVEN and not re.search(r"(?<![A-Za-z0-9_])" + re.escape(t) + r"(?![A-Za-z0-9_])", runner)]
unweighted = [t for t in tests if t not in DRIVEN and t not in weights]
check(f"every test file ({len(tests)}) is run by test/run_tests.sh", not unregistered, unregistered)
check("every test file has a line in test/shard_weights.tsv", not unweighted, unweighted)
check("a driven test names a driver that is registered", all(read("test/" + driver.split()[0]) and driver.split()[0] in runner for driver in DRIVEN.values()))
check("no weight line names a test that does not exist", not [w for w in weights if w not in tests], [w for w in weights if w not in tests])

# 2 -- outputs -------------------------------------------------------------------------------------------------------------------------------
import report_surfaces  # noqa: E402

literal = re.compile(r"[\"'/ ](benchmark\.[a-z0-9_]+(?:\.[a-z0-9_]+)*\.(?:tsv|json|md|html|txt))\b")
named = {}
for relative in files:
    if (relative.startswith("python/") or relative.startswith("scripts/")) and relative.endswith((".py", ".sh")):
        for name in literal.findall(read(relative)):
            named.setdefault(name, set()).add(os.path.basename(relative))
unclassified = sorted(name for name in named if report_surfaces.classify_file(name) is None)
check(f"every benchmark.* file a script names ({len(named)}) is classified by report_surfaces", not unclassified, [(n, sorted(named[n])[:2]) for n in unclassified])

# 3 -- modules -------------------------------------------------------------------------------------------------------------------------------
production = {}
for relative in files:
    if relative.endswith(".gz") or relative.startswith(("test/", "docs/", "results", "cohorts/", "audit")) or relative in GENERATORS:
        continue
    if relative.startswith("python/") and not relative.endswith(".py"):
        continue
    text = read(relative)
    if text and len(text) < 3_000_000:
        production[relative] = text
unreached = []
for relative in sorted(p for p in production if re.match(r"python/[^/]+\.py$", p)):
    name = os.path.basename(relative)[:-3]
    if name in MAINTAINER_SCRIPTS:
        continue
    pattern = re.compile(r"(import\s+" + name + r"\b|from\s+" + name + r"\s+import|" + name + r"\.py|-m\s+(plasbench\.)?" + name + r"\b|plasbench\." + name + r"\b|[\"']" + name + r"[\"'])")
    if not any(other != relative and pattern.search(text) for other, text in production.items()):
        unreached.append(name)
check("every python/ module is imported, run by name, or registered by something other than a test or a generated document", not unreached, unreached)

if FAILURES:
    print("REGISTRATION TESTS FAILED")
    sys.exit(1)
print("ALL REGISTRATION TESTS PASSED")
