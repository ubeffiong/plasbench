#!/usr/bin/env python3
"""Shared-helper fixes from the independent review (December 2026): readers, the percentile and dropped feature rows.

  R-05  every tab-separated reader named read_tsv reads a file saved by a spreadsheet program (UTF-8 with a byte-order mark, CRLF
        line ends, a blank line) to the same rows as a plain file; before, 14 of 15 returned the first column name with the mark in it
  R-07  one percentile, the same in every module that needs one, and None (not IndexError) when there are no values
  R-06  a truth feature row without integer coordinates is counted and named on stderr, not dropped without a word
"""
import ast
import contextlib
import importlib
import io
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


folder = Path(tempfile.mkdtemp())
plain, marked = folder / "plain.tsv", folder / "marked.tsv"
plain.write_bytes(b"sample\ttool\ns1\tA\ns2\t\ns3\tC\n")
marked.write_bytes(b"\xef\xbb\xbfsample\ttool\r\ns1\tA\r\ns2\t\r\n\r\ns3\tC\r\n")


def rows(module, path):
    for argument in (str(path), Path(path)):          # a few readers take a Path, most a string
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                found = module.read_tsv(argument)
            found = found[0] if isinstance(found, tuple) else found
            return [{k: v for k, v in dict(r).items() if k is not None} for r in found if any(dict(r).values())]
        except (TypeError, AttributeError):
            continue
        except (ValueError, KeyError):
            return "schema"           # a reader that wants particular columns: not a generic one, left out
    return None


names = subprocess.run(["git", "ls-files", "python/*.py"], capture_output=True, text=True, cwd=ROOT).stdout.split()
tested, wrong = 0, []
for name in names:
    tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
    if not any(isinstance(n, ast.FunctionDef) and n.name == "read_tsv" and len(n.args.args) == 1 for n in tree.body):
        continue
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        module = importlib.import_module(Path(name).stem)
    a, b = rows(module, plain), rows(module, marked)
    if a == "schema" or b == "schema":
        continue
    if a is None or b is None:
        wrong.append(name + " (could not call)")
        continue
    tested += 1
    if a != b or not a or "sample" not in a[0]:
        wrong.append(name)
check("there are readers to test", tested >= 15, tested)
check("every read_tsv reads a byte-order-marked, CRLF file as the plain file", not wrong, wrong)

import evaluate_recommender, performance_drivers, performance_summary, plasbench_common  # noqa: E402
for module in (evaluate_recommender, performance_drivers, performance_summary):
    check(f"{module.__name__}.percentile is the shared one", module.percentile is plasbench_common.percentile)
    check(f"{module.__name__}.percentile of nothing is None", module.percentile([], 0.5) is None)
p = plasbench_common.percentile
check("percentile: linear interpolation", (p([1, 2, 3, 4], 0.5), p([1, 2, 3, 4], 0.9), p([1, 2, 3, 4], 0.0), p([1, 2, 3, 4], 1.0), p([5], 0.5)) == (2.5, 3.7, 1, 4, 5))
check("percentile sorts its input", p([4, 1, 3, 2], 0.5) == 2.5)

import stratify_recovery  # noqa: E402
features = folder / "truth_features.tsv"
features.write_text("sequence_id\tstart\tend\tfeature_type\np\t1\t5\tx\np\tq\t9\tx\np\t3\t\tx\n", encoding="utf-8")
buffer = io.StringIO()
with contextlib.redirect_stderr(buffer):
    kept = stratify_recovery.read_feature_rows(str(features))
check("rows with integer coordinates are kept", len(kept) == 1 and kept[0]["start"] == 1)
check("the rows left out are counted and named", "2 feature row(s)" in buffer.getvalue() and "truth_features.tsv" in buffer.getvalue(), buffer.getvalue())
good = folder / "good.tsv"
good.write_text("sequence_id\tstart\tend\tfeature_type\np\t1\t5\tx\n", encoding="utf-8")
buffer = io.StringIO()
with contextlib.redirect_stderr(buffer):
    stratify_recovery.read_feature_rows(str(good))
check("a clean file prints nothing", buffer.getvalue() == "")

if failures:
    sys.exit(1)
print("ALL READER TOLERANCE TESTS PASSED")
