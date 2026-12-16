#!/usr/bin/env python3
"""A resumed run records status "reused" for finished tool results. That is a result: the isolate is not dropped (PB-005) and cleanup can treat it as finished (PB-054)."""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import cleanup_state  # noqa: E402
import isolate_accounting as ia  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


def write(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    write(t / "sheet.tsv", ["sample_id", "assembly_accession"], [["a", "GCF_1"]])
    write(t / "tool_status.tsv", ["sample", "tool", "status", "reason"], [["a", "x", "reused", "completed result reused"]])
    write(t / "scores.tsv", ["sample", "tool"], [["a", "x"]])
    got = ia.account(str(t / "sheet.tsv"), str(t), ["4", "5"])[0]
    check("a reused result is through, not dropped", got["outcome"] == "through", got)
    (t / "scores.tsv").write_text("sample\ttool\nother\tx\n", encoding="utf-8")
    check("stage 5 repair sees a reused result that was never scored", ia.unreached(str(t / "sheet.tsv"), str(t), "5") == ["a"])
    tables = {"status": {"a": {"x": "reused"}}, "scored": {"a": {"x"}}}
    check("an isolate with reused, scored results is complete", cleanup_state.isolate_complete("a", tables, str(t), str(t), tools=["x"]) == (True, ""),
          cleanup_state.isolate_complete("a", tables, str(t), str(t), tools=["x"]))
    tables = {"status": {"a": {"x": "reused"}}, "scored": {}}
    ok, reason = cleanup_state.isolate_complete("a", tables, str(t), str(t))
    check("a reused result with no score row is not complete (its reads are kept)", not ok and "no score row" in reason, reason)
if FAILED:
    sys.exit("FAILED: " + ", ".join(FAILED))
