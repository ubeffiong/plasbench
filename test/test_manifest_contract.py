#!/usr/bin/env python3
"""config/manifest_contract.tsv is append-only and enforced (python/manifest_contract.py)."""
import subprocess
import sys
import tempfile
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import manifest_contract as mc  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


contract = mc.load()
paths = [p for p, _ in contract]
check("the contract lists the run record keys", {"run_id", "scoring_version", "platform.hardware", "tool_version"} <= set(paths), paths)
check("no path is listed twice", len(paths) == len(set(paths)))
full = {"schema_version": 1, "tool": "plasbench", "tool_version": "1", "scoring_version": "2.0", "run_id": "x", "generated_at": "t", "platform": {"hardware": {}},
        "settings": {}, "input_checksums": {}, "data_version": {}, "score_tables": {}, "samples": [], "databases": {}, "outputs": {}, "warnings": []}
check("a complete manifest passes", mc.check(full, True) == [], mc.check(full, True))
gone = dict(full)
del gone["settings"]
check("a missing key is an error in a current run", [s for s, _ in mc.check(gone, True)] == ["error"])
check("and only a warning in an older run", [s for s, _ in mc.check(gone, False)] == ["warning"])
check("a missing nested key is found", any("platform.hardware" in m for _s, m in mc.check({**full, "platform": {}}, True)))
check("an empty run_id is an error", any("run_id" in m for _s, m in mc.check({**full, "run_id": ""}, True)))
with tempfile.TemporaryDirectory() as tmp:
    (Path(tmp) / "run_manifest.json").write_text(json.dumps(gone), encoding="utf-8")
    import validate_outputs
    found = validate_outputs.check_manifest(tmp, True)
    check("validate_outputs reports it", found and found[0]["severity"] == "error" and found[0]["check"] == "manifest_contract", found)
    check("a results folder without a manifest is not judged", validate_outputs.check_manifest(tempfile.mkdtemp(), True) == [])
sys.exit(1 if FAILURES else 0)
