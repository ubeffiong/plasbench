#!/usr/bin/env python3
"""Every isolate of the sheet is followed to the stage that lost it; nothing missing is read as success."""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import isolate_accounting as ia  # noqa: E402


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}: {label}" + ("" if ok else f"  {detail}"))
    assert ok, label


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    ids = ["good", "nodownload", "unrecorded", "noassembly", "notool", "noscore", "scorefail", "reads_only"]
    write(t / "sheet.tsv", ["sample_id", "assembly_accession"], [[i, "NA" if i == "reads_only" else "GCF_1"] for i in ids])
    write(t / "download_status.tsv", ["sample", "status", "reason"], [[i, "failed" if i == "nodownload" else "ok", "network" if i == "nodownload" else ""] for i in ids if i != "unrecorded"])
    reached = [i for i in ids if i not in ("nodownload", "unrecorded")]
    write(t / "assembly_status.tsv", ["sample", "status", "reason"], [[i, "failed" if i == "noassembly" else "completed", "out of memory" if i == "noassembly" else ""] for i in reached])
    tooled = [i for i in reached if i != "noassembly"]
    write(t / "tool_status.tsv", ["sample", "tool", "status", "reason"], [[i, "mob_recon", "skipped" if i == "notool" else "completed", "no contigs" if i == "notool" else ""] for i in tooled])
    write(t / "scores.tsv", ["sample", "tool"], [["good", "mob_recon"]])
    write(t / "score_failures.tsv", ["sample", "tool", "stage", "reason"], [["scorefail", "mob_recon", "align", "bad FASTA"]])
    found = {r["sample"]: r for r in ia.account(str(t / "sheet.tsv"), str(t), ["1", "3", "4", "5"])}
    check("every sheet isolate has one row", sorted(found) == sorted(ids))
    expected = {"good": "", "nodownload": "download", "unrecorded": "download", "noassembly": "assembly", "notool": "tools", "noscore": "scoring", "scorefail": "scoring", "reads_only": ""}
    check("each is stopped at the stage that lost it", {k: v["stage"] for k, v in found.items()} == expected, {k: v["stage"] for k, v in found.items()})
    check("an unrecorded isolate says so", "no download status was recorded" in found["unrecorded"]["reason"])
    only = {r["sample"]: r["outcome"] for r in ia.account(str(t / "sheet.tsv"), str(t), ["1"])}
    check("only the stages that ran are judged", only["noassembly"] == "through" and only["nodownload"] == "dropped")
    (t / "scores.tsv").unlink()
    later = {r["sample"]: r["outcome"] for r in ia.account(str(t / "sheet.tsv"), str(t), ["5"])}
    check("a table a stage never wrote is not judged", later["noscore"] == "through")
    check("the command writes the table and prints the count", ia.main(["--sheet", str(t / "sheet.tsv"), "--results-dir", str(t), "--stages", "1 3 4"]) == 0 and (t / "isolate_accounting.tsv").is_file())

with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    sheet = t / "sheet.tsv"
    write(sheet, ["sample_id", "assembly_accession"], [[i, "GCF_1"] for i in ("a", "b", "c")])
    for stage in ("1", "3", "4", "5"):
        check(f"stage {stage}: no table, nothing to repair", ia.unreached(str(sheet), str(t), stage) == [])
    write(t / "download_status.tsv", ["sample", "status", "reason"], [["a", "ok", ""], ["b", "failed", "network"], ["c", "failed", "not attempted: stage 1 recorded no outcome for it"]])
    check("stage 1: a real failure is not retried, an unhandled isolate is", ia.unreached(str(sheet), str(t), "1") == ["c"])
    write(t / "assembly_status.tsv", ["sample", "status", "reason"], [["a", "completed", ""], ["b", "skipped", "not attempted (stopped early: disk_full)"]])
    check("stage 3: a stop for a computer cause is not retried; a missing row is", ia.unreached(str(sheet), str(t), "3") == ["c"])
    write(t / "tool_status.tsv", ["sample", "tool", "status", "reason"], [["a", "x", "completed", ""], ["b", "x", "failed", "crash"], ["c", "x", "completed", ""]])
    check("stage 4: every isolate has a row, even a failed one", ia.unreached(str(sheet), str(t), "4") == [])
    write(t / "scores.tsv", ["sample", "tool"], [["a", "x"]])
    check("stage 5: a completed tool with no score and no recorded failure is unhandled", ia.unreached(str(sheet), str(t), "5") == ["c"])
    write(t / "score_failures.tsv", ["sample", "tool", "stage", "reason"], [["c", "x", "align", "bad"]])
    check("stage 5: a recorded scoring failure is an outcome", ia.unreached(str(sheet), str(t), "5") == [])
    outcomes = {r["sample"]: r["outcome"] for r in ia.account(str(sheet), str(t), ["1", "3", "4", "5"])}
    check("the final account of that run", outcomes == {"a": "through", "b": "dropped", "c": "dropped"}, outcomes)
    write(t / "tool_status.tsv", ["sample", "tool", "status", "reason"], [])
    check("a tool table with no rows (every tool switched off) is not repaired", ia.unreached(str(sheet), str(t), "4") == [])
print("ISOLATE ACCOUNTING TESTS PASSED")
