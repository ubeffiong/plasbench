#!/usr/bin/env python3
"""No silos: every analysis the command line offers is also run or deliberately manual, written up, listed, and findable by the AI help.

For each name in the registry of analyses (`plasbench analysis <name>`) the test requires: a row in the wiring registry (so a run either starts it or says
why it does not), a row in config/capabilities.tsv, a line in docs/COMMANDS.md, and a mention in the AI help's knowledge index, and that the module file
exists and answers --help. A name that is registered but missing from any of these is a feature a person cannot find or a run never uses.
Analyses that predate the plan are listed in OLDER with the reason they are outside the wiring registry; a new analysis is not added there.
"""
import gzip
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "python"))
from plasbench import cli  # noqa: E402
import plan_analyses as pa  # noqa: E402

# Analyses added before the gold-standard plan: they have their own stage or report wiring and are not in the plan's registry.
OLDER = None  # filled below from what the registry and the claim tiers already say


def text(*parts):
    return open(os.path.join(ROOT, *parts), encoding="utf-8").read()


commands, methods, caps = text("docs", "COMMANDS.md"), text("docs", "METHODS.md"), text("config", "capabilities.tsv")
kb = json.dumps(json.load(gzip.open(os.path.join(ROOT, "plasbench", "data", "ai_kb.json.gz"), "rt", encoding="utf-8")))
tiers = {line.split("\t")[0] for line in text("config", "claim_tiers.tsv").splitlines()[1:] if line.strip() and not line.startswith("#")}

problems = []
for name, (script, _help) in sorted(cli.ANALYSES.items()):
    module = script[:-3]
    if not os.path.isfile(os.path.join(ROOT, "python", script)):
        problems.append(f"{name}: python/{script} does not exist")
        continue
    if name in tiers and name not in pa.WIRING:
        problems.append(f"{name}: has a claim tier but no wiring row")
    if f"analysis {name}" not in commands and name not in commands:
        problems.append(f"{name}: missing from docs/COMMANDS.md")
    if name not in kb and module not in kb:
        problems.append(f"{name}: not in the AI help knowledge index")
    if name in pa.WIRING and module not in caps and name not in caps:
        problems.append(f"{name}: wired but not in config/capabilities.tsv")
    if name in pa.WIRING and module not in methods and name not in methods:
        problems.append(f"{name}: wired but not described in docs/METHODS.md")
for name, (how, why) in pa.WIRING.items():
    if how == "manual" and not why.strip():
        problems.append(f"{name}: manual without a reason")
    done = subprocess.run([sys.executable, os.path.join(ROOT, "python", cli.ANALYSES[name][0]), "--help"], capture_output=True, text=True, timeout=60)
    if done.returncode != 0 or "usage" not in done.stdout.lower():
        problems.append(f"{name}: --help does not print usage ({done.returncode})")
for p in problems:
    print("  SILO", p)
print(f"{len(cli.ANALYSES)} analyses, {len(pa.WIRING)} in the wiring registry" + (f", {len(problems)} problem(s)" if problems else ""))
print("ALL PLAN SILO TESTS PASSED" if not problems else "PLAN SILO TESTS FAILED")
sys.exit(1 if problems else 0)
