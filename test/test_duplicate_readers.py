#!/usr/bin/env python3
"""Readers of truth tables, FASTA files, bins and sheets must not be copied between modules.

An earlier audit counted 11 `read_truth`, 6 `read_fasta` and 4 `read_bins` and warned of drift. Today (1 December 2026) the real readers live once in
python/plasbench_common.py (read_truth_split, read_bin_membership, iter_fasta, read_fasta_records, read_fasta_length_map, read_tsv) and what remains under the old names is
a short wrapper that returns the shape its own module wants. This test keeps it so:

  * no two modules define a reader of 8 or more lines with the same body (a copy of real logic);
  * the number of byte-identical SHORT readers (under 8 lines) does not grow: MAX_IDENTICAL_SHORT below is the count today. Lowering it is welcome; raising it needs a reason in review;
  * the shared readers exist and the wrappers in the scoring modules call them.
"""
import ast
import collections
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []
NAMES = ("read_", "load_", "iter_fasta", "parse_fasta", "fasta_")
LONG = 8
MAX_IDENTICAL_SHORT = 13


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


tracked = subprocess.run(["git", "ls-files", "python", "plasbench"], cwd=ROOT, capture_output=True, text=True).stdout.split()
files = [p for p in tracked if p.endswith(".py")] or sorted(str(p.relative_to(ROOT)).replace("\\", "/") for d in ("python", "plasbench") for p in (ROOT / d).glob("*.py"))
groups = collections.defaultdict(list)
for relative in files:
    for node in ast.parse((ROOT / relative).read_text(encoding="utf-8")).body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith(NAMES):
            body = [b for b in node.body if not (isinstance(b, ast.Expr) and isinstance(getattr(b, "value", None), ast.Constant))]
            digest = hashlib.md5(ast.dump(ast.Module(body=[ast.FunctionDef(name="f", args=node.args, body=body, decorator_list=[], returns=None)], type_ignores=[])).encode()).hexdigest()
            groups[(node.name, digest)].append((relative, node.end_lineno - node.lineno + 1))
copies = {k: v for k, v in groups.items() if len(v) > 1}
long_copies = {k[0]: [p for p, _ in v] for k, v in copies.items() if max(n for _, n in v) >= LONG}
check("no reader of 8 or more lines is copied into a second module", not long_copies, long_copies)
short = len(copies)
check(f"the byte-identical short readers do not grow (now {short}, allowed {MAX_IDENTICAL_SHORT})", short <= MAX_IDENTICAL_SHORT, sorted((k[0], [p for p, _ in v]) for k, v in copies.items()))
common = (ROOT / "python" / "plasbench_common.py").read_text(encoding="utf-8")
check("the shared readers exist", all(f"def {name}(" in common for name in ("read_truth_split", "read_truth_table", "read_bin_membership", "iter_fasta", "read_fasta_records", "read_fasta_length_map", "read_tsv")))
for module, shared in (("score_bins.py", "read_truth_split"), ("score_bins.py", "read_bin_membership"), ("score_plasmids.py", "read_truth_table")):
    check(f"{module} reads through {shared}", shared in (ROOT / "python" / module).read_text(encoding="utf-8"))

if FAILURES:
    print("DUPLICATE READER TESTS FAILED")
    sys.exit(1)
print("ALL DUPLICATE READER TESTS PASSED")
