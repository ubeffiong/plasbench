#!/usr/bin/env python3
"""tool_complementarity.py: every number worked out by hand on one small run."""
import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import tool_complementarity as tc  # noqa: E402

FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


def write(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


# Two isolates, three real tools (mob_recon, platon, plasmidspades) and a baseline. Plasmids:
#   s1: p1 (5 kb) recovered by mob_recon and platon;  p2 (30 kb) by platon only;  p3 (80 kb) by nobody
#   s2: p4 (6 kb) by plasmidspades only;               p5 (40 kb) by mob_recon and plasmidspades
RECOVERY = {("s1", "p1", 5000): {"mob_recon": 1, "platon": 1, "plasmidspades": 0}, ("s1", "p2", 30000): {"mob_recon": 0, "platon": 1, "plasmidspades": 0},
            ("s1", "p3", 80000): {"mob_recon": 0, "platon": 0, "plasmidspades": 0},
            ("s2", "p4", 6000): {"mob_recon": 0, "platon": 0, "plasmidspades": 1}, ("s2", "p5", 40000): {"mob_recon": 1, "platon": 0, "plasmidspades": 1}}
with tempfile.TemporaryDirectory() as tmp:
    results = Path(tmp)
    for sample in ("s1", "s2"):
        for tool in ("mob_recon", "platon", "plasmidspades", "baseline_coverage"):
            rows = [{"sample": s, "tool": tool, "analysis_track": "short_read", "sequence_id": p, "length": str(n), "completeness": "1", "recovered": str(v.get(tool, 1))}
                    for (s, p, n), v in RECOVERY.items() if s == sample]
            write(results / sample / f"{tool}.per_plasmid.tsv", ["sample", "tool", "analysis_track", "sequence_id", "length", "completeness", "recovered"], rows)
    write(results / "tool_status.tsv", ["sample", "tool", "status"], [{"sample": "s3", "tool": "platon", "status": "failed"}, {"sample": "s3", "tool": "mob_recon", "status": "completed"}])
    check("baselines and stand-ins are not real tools", tc.real_tools() >= {"mob_recon", "platon", "plasmidspades"} and "baseline_coverage" not in tc.real_tools())
    found = tc.read_plasmids(str(results), tc.real_tools())
    check("five plasmids are read, the baseline is left out", len(found) == 5 and all("baseline_coverage" not in e["tools"] for e in found.values()))
    rows = {r["plasmid"]: r for r in tc.plasmid_rows(found)}
    check("who recovered each plasmid", rows["p1"]["recovered_by"] == "mob_recon;platon" and rows["p3"]["recovered_by"] == "" and rows["p3"]["missed_by"] == "mob_recon;plasmidspades;platon", rows["p3"])
    check("a plasmid only one tool recovered names it", rows["p2"]["unique_to"] == "platon" and rows["p4"]["unique_to"] == "plasmidspades" and rows["p1"]["unique_to"] == "")
    check("size classes", rows["p1"]["size_band"] == "<10kb" and rows["p2"]["size_band"] == "10-50kb" and rows["p3"]["size_band"] == ">50kb")
    count, best, union, per_isolate = tc.bounds(found, "short_read")
    check("five plasmids; every tool recovers 2, so the best single tool is 2 of 5", count == 5 and abs(best - 0.4) < 1e-9, (count, best))
    check("the union is 4 of 5 (only p3 is missed by every tool)", abs(union - 0.8) < 1e-9, union)
    check("the best tool per isolate averages the best shares: s1 platon 2/3, s2 plasmidspades 2/2", abs(per_isolate - (2 / 3 + 1) / 2) < 1e-9, per_isolate)
    summary = tc.summary_rows(found, tc.failed_runs(str(results), tc.real_tools()))
    tool = {r["name"]: r for r in summary if r["scope"] == "tool"}
    check("platon recovered 2 of 5, one alone (p2)", tool["platon"]["recovered"] == 2 and tool["platon"]["recovered_alone"] == 1, tool["platon"])
    check("the others recover 2 of the 3 plasmids platon misses (p4 and p5 yes, p3 no)", tool["platon"]["misses_fixed_by_others"] == "2 of 3", tool["platon"]["misses_fixed_by_others"])
    check("a failed run is counted and takes no part", tool["platon"]["failed_runs_excluded"] == 1 and tool["mob_recon"]["failed_runs_excluded"] == 0)
    pair = {(r["name"], r["other"]): r for r in summary if r["scope"] == "pair"}
    check("mob_recon and platon overlap on p1 only: Jaccard 1 of 3", pair[("mob_recon", "platon")]["jaccard"] == "0.3333", pair[("mob_recon", "platon")])
    check("platon recovers 1 of the 3 plasmids mob_recon misses (p2)", pair[("mob_recon", "platon")]["recovers_what_other_misses"] == "1 of 3", pair[("mob_recon", "platon")])
    bound = next(r for r in summary if r["scope"] == "bounds")
    check("with five plasmids the verdict says too few, whatever the gap", bound["verdict"] == "too few plasmids to say" and bound["gap_union_vs_best"] == "0.4000", bound)
    done = subprocess.run([sys.executable, str(ROOT / "python" / "tool_complementarity.py"), "--results-dir", str(results)], capture_output=True, text=True)
    check("the command writes both tables", done.returncode == 0 and (results / "benchmark.tool_complementarity.tsv").is_file() and (results / "benchmark.complementarity_summary.tsv").is_file(), done.stderr[-200:])
    check("a run with no per-plasmid results writes nothing and succeeds", subprocess.run([sys.executable, str(ROOT / "python" / "tool_complementarity.py"), "--results-dir", str(results / "nope")], capture_output=True).returncode == 0)

print("the verdict rule")
many = {("short_read", f"s{i}", f"p{i}"): {"length": 1000, "tools": {"a": int(i % 2 == 0), "b": int(i % 2 == 1)}} for i in range(12)}
count, best, union, _ = tc.bounds(many, "short_read")
check("two tools that recover opposite halves: best 0.5, union 1.0", count == 12 and best == 0.5 and union == 1.0)
check("that is worth studying", next(r for r in tc.summary_rows(many, {}) if r["scope"] == "bounds")["verdict"].startswith("worth studying"))
same = {("short_read", f"s{i}", f"p{i}"): {"length": 1000, "tools": {"a": 1, "b": 1}} for i in range(12)}
check("two tools that recover the same plasmids leave little to gain", next(r for r in tc.summary_rows(same, {}) if r["scope"] == "bounds")["verdict"].startswith("little to gain"))

if FAILURES:
    print("TOOL COMPLEMENTARITY TESTS FAILED")
    sys.exit(1)
print("ALL TOOL COMPLEMENTARITY TESTS PASSED")
