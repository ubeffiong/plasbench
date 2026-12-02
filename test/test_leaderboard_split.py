#!/usr/bin/env python3
"""The split leaderboard: every column in exactly one table, the rows identical, nothing dropped, and the core table short."""
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "test"))
import leaderboard_split as ls  # noqa: E402
import table_contracts as tc  # noqa: E402

FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        return list(reader.fieldnames), list(reader)


groups = ls.load_groups()
contract = tc.load()["benchmark.leaderboard.tsv"][1]
check("every column of the leaderboard contract is in a group", [c for c in contract if c not in groups] == [], [c for c in contract if c not in groups])
check("no group lists a column the leaderboard does not have", [c for c in groups if c not in contract] == [], [c for c in groups if c not in contract])
parts = ls.split(contract, groups)
check("the core group comes first and holds the rank and the endpoint", list(parts)[0] == "core" and {"rank", "tool", "ranking_score", "ranking_ci_low", "strict_score", "n_failed"} <= set(parts["core"]))
check("the core table is short enough to read (at most 40 columns, under a third of the leaderboard)", len(parts["core"]) <= 40 and len(parts["core"]) * 3 < len(contract), len(parts["core"]))
check("every column lands in exactly one group", sorted(c for cols in parts.values() for c in cols) == sorted(contract))
check("a column no group lists goes to 'other', never dropped", ls.split(["rank", "brand_new_column"], {"rank": "core"}) == {"core": ["rank"], "other": ["brand_new_column"]})

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    rows = [{c: f"{c}-{i}" for c in contract} for i in range(3)]
    path = tmp / "benchmark.leaderboard.tsv"
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=contract, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    written = ls.write(str(path), str(tmp / "benchmark"))
    check("one file per group", set(written) == set(parts) and all(Path(p).is_file() for p in written.values()))
    check("file names follow the group", Path(written["core"]).name == "benchmark.leaderboard.core.tsv" and Path(written["outcomes"]).name == "benchmark.leaderboard.detail.outcomes.tsv", written)
    rebuilt = [dict() for _ in rows]
    for group, file in written.items():
        header, body = read(file)
        check(f"{group}: the rows are the leaderboard's rows, in order", len(body) == 3 and [b["tool"] for b in body] == [r["tool"] for r in rows])
        for target, row in zip(rebuilt, body):
            target.update(row)
    check("the pieces rebuild every cell of the leaderboard", rebuilt == rows)
    check("a detail table starts with the key columns", read(written["outcomes"])[0][:4] == list(ls.KEY))
    check("an absent leaderboard writes nothing", ls.write(str(tmp / "missing.tsv"), str(tmp / "x")) == {})
    done = subprocess.run([sys.executable, str(ROOT / "python" / "leaderboard_split.py"), "--leaderboard", str(path), "--out-prefix", str(tmp / "cli")], capture_output=True, text=True)
    check("the command writes the tables", done.returncode == 0 and (tmp / "cli.leaderboard.core.tsv").is_file(), done.stderr[-200:])

print("scores.tsv in pieces")
sgroups = ls.load_groups(ls.TABLES["scores"][0])
header = open(ROOT / "results_real_cohort1" / "scores.tsv", encoding="utf-8").readline().rstrip("\n").split("\t")
check("every column of a real scores.tsv (132 columns) is in a group", [c for c in header if c not in sgroups] == [], [c for c in header if c not in sgroups])
check("the core group is short and holds the counts and the endpoints", len(ls.split(header, sgroups)["core"]) <= 30 and {"sample", "tool", "f1", "lw_bin_f1"} <= set(ls.split(header, sgroups)["core"]))
check("no 'other' group is needed for the real columns", "other" not in ls.split(header, sgroups))
with tempfile.TemporaryDirectory() as tmp:
    out = ls.write(str(ROOT / "results_real_cohort1" / "scores.tsv"), str(Path(tmp) / "benchmark"), table="scores")
    rows_of = {g: read(p) for g, p in out.items()}
    original = read(ROOT / "results_real_cohort1" / "scores.tsv")[1]
    check("the pieces rebuild every cell of scores.tsv", all({**{k: v for g in rows_of for k, v in rows_of[g][1][i].items()}} == original[i] for i in range(len(original))))
    check("file names follow the table", Path(out["core"]).name == "benchmark.scores.core.tsv" and all(Path(p).name.startswith("benchmark.scores.") for p in out.values()), out)
    check("a detail table starts with the key columns", read(out["binning"])[0][:3] == ["sample", "tool", "analysis_track"])
import test_prior_work_analyses as fixture  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    results, _ = fixture.make_run(Path(tmp))
    fixture.run("aggregate_results.py", "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv", "--sample-sheet", results / "samples.tsv",
                "--truth-provenance", results / "benchmark.truth_provenance.tsv", "--out-prefix", results / "benchmark")
    header, rows = read(results / "benchmark.leaderboard.tsv")
    core_header, core_rows = read(results / "benchmark.leaderboard.core.tsv")
    check("aggregate_results.py writes the core table from a real run, with the same rows", [r["tool"] for r in core_rows] == [r["tool"] for r in rows] and "ranking_score" in core_header, core_header[:6])
    check("the full leaderboard is untouched (every contract column, in order)", header[:len(contract)] == contract)
    check("no column of a real leaderboard is missing from the pieces", sorted(c for f in Path(results).glob("benchmark.leaderboard.*.tsv") for c in read(f)[0] if c not in ls.KEY) .__len__() >= len(header) - 4)

if FAILURES:
    print("LEADERBOARD SPLIT TESTS FAILED")
    sys.exit(1)
print("ALL LEADERBOARD SPLIT TESTS PASSED")
