#!/usr/bin/env python3
"""smoke_check.py: steps run in order, the first failure stops the run with its output, a slow step fails, and nothing to do is an error."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import smoke_check as sc  # noqa: E402

lines = []
py = sys.executable
ok = [("first", [py, "-c", "pass"]), ("second", [py, "-c", "print('hi')"])]
assert sc.run_steps(ok, 30, out=lines.append) == 0 and [l.split()[0] for l in lines] == ["PASS", "PASS"]
lines.clear()
bad = [("first", [py, "-c", "pass"]), ("breaks", [py, "-c", "import sys; print('why'); sys.exit(3)"]), ("never", [py, "-c", "pass"])]
assert sc.run_steps(bad, 30, out=lines.append) == 1
assert any("FAIL  breaks" in l for l in lines) and any("why" in l for l in lines) and not any("never" in l for l in lines)
lines.clear()
assert sc.run_steps([("slow", [py, "-c", "import time; time.sleep(5)"])], 0.5, out=lines.append) == 1 and "budget" in " ".join(lines)
lines.clear()
assert sc.run_steps([("missing", ["definitely-not-a-program-xyz"])], 5, out=lines.append) == 1
assert sc.run_steps([], 5, out=lambda *_: None) == 2
assert [n for n, _ in sc.steps_for("my_tool", False)] == ["validate my_tool", "demo"] and [n for n, _ in sc.steps_for(None, True)] == []
print("test_smoke_check: ok")
