#!/usr/bin/env python3
"""A broad `except Exception: pass` hides a failure. The 40 that existed were each read (a review of 1 December 2026): every one is in the window, a diagnostic helper, a
display figure or an optional companion, where the alternative is a crash for a convenience. This test keeps it that way:

  * none in a module that decides a score, a ranking, a table other people read, or the manifest;
  * every one carries a reason on its own line (`# noqa: BLE001 - <why it is safe to ignore>`);
  * the number does not grow without someone raising MAX_SILENT here, in a reviewed change.
"""

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_SILENT = 40
DECIDING = ("python/score_plasmids.py", "python/score_bins.py", "python/aggregate_results.py", "python/headline_design.py", "python/resampling.py", "python/matching.py",
            "python/repeat_resolution.py", "python/decision_summary.py", "python/evidence_status.py", "python/safeguard_ablation.py", "python/validate_outputs.py",
            "python/truth_provenance.py", "python/rank_sensitivity.py", "python/archive_run.py", "python/write_manifest.py", "python/plasbench_common.py",
            "python/table_contracts.py", "python/contig_clustering.py", "python/run_inputs.py", "python/make_sbom.py", "python/registration_bundle.py")
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def silent(path):
    source = (ROOT / path).read_text(encoding="utf-8")
    lines = source.split("\n")
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ExceptHandler) and isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException") and all(isinstance(b, ast.Pass) for b in node.body):
            found.append((node.lineno, lines[node.lineno - 1], lines[node.body[0].lineno - 1]))
    return found


tracked = subprocess.run(["git", "ls-files", "python", "plasbench"], cwd=ROOT, capture_output=True, text=True).stdout.split()
modules = [p for p in tracked if p.endswith(".py")] or sorted(str(p.relative_to(ROOT)).replace("\\", "/") for d in ("python", "plasbench") for p in (ROOT / d).glob("*.py"))
every = {p: silent(p) for p in modules}
total = sum(len(v) for v in every.values())
check("no silent broad handler in a module that decides a score, a ranking, a table or the manifest",
      not [(p, [i[0] for i in every[p]]) for p in DECIDING if every.get(p)], [(p, every[p]) for p in DECIDING if every.get(p)])
unexplained = [(p, ln) for p, items in every.items() for ln, head, body in items if "#" not in head and "#" not in body]
check("every one carries a reason on its own line", not unexplained, unexplained)
check(f"there are no more than {MAX_SILENT} (now {total}); a new one needs a reviewed raise of MAX_SILENT", total <= MAX_SILENT, total)
check("a bare `except:` is never used", not [p for p in modules if any(isinstance(n, ast.ExceptHandler) and n.type is None for n in ast.walk(ast.parse((ROOT / p).read_text(encoding="utf-8"))))])

if FAILURES:
    print("SILENT HANDLER TESTS FAILED")
    sys.exit(1)
print("ALL SILENT HANDLER TESTS PASSED")
