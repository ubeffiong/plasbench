#!/usr/bin/env python3
"""cost_accuracy.py (accuracy per thread-hour, dominance) and record_host.py (which machine ran the tools)."""
import csv
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import cost_accuracy as ca  # noqa: E402
import record_host as rh  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", restval="")
        w.writeheader()
        w.writerows(rows)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        samples = [f"s{i}" for i in range(12)]
        scores, status, resources, sheet = [], [], [], []
        for i, s in enumerate(samples):
            sheet.append({"sample_id": s, "bioproject": f"PRJ{i}"})
            # fast: accurate and cheap; slow: equally accurate, 10x the compute; weak: cheap but poor; flaky: fails on the first isolate
            for tool, f1, secs, rss in (("fast", 0.9, 360, 1_048_576), ("slow", 0.9, 3600, 2_097_152), ("weak", 0.4, 360, 1_048_576), ("flaky", 0.9, 360, 1_048_576)):
                failed = tool == "flaky" and i == 0
                status.append({"sample": s, "tool": tool, "status": "failed" if failed else "completed", "runtime_seconds": secs, "peak_rss_kb": rss})
                if not failed:
                    scores.append({"sample": s, "tool": tool, "analysis_track": "short_read", "f1": f1})
                resources.append({"sample": s, "tool": tool, "threads": 4 if tool == "slow" else 1})
        write(tmp / "scores.tsv", ["sample", "tool", "analysis_track", "f1"], scores)
        write(tmp / "tool_status.tsv", ["sample", "tool", "status", "runtime_seconds", "peak_rss_kb"], status)
        write(tmp / "tool_run_resources.tsv", ["sample", "tool", "threads"], resources)
        write(tmp / "sheet.tsv", ["sample_id", "bioproject"], sheet)
        write(tmp / "lb.tsv", ["analysis_track", "task", "tool", "ranking_metric"], [{"analysis_track": "short_read", "task": "classification", "tool": t, "ranking_metric": "f1"} for t in ("fast", "slow", "weak", "flaky")])
        code = ca.main(["--scores", str(tmp / "scores.tsv"), "--leaderboard", str(tmp / "lb.tsv"), "--tool-status", str(tmp / "tool_status.tsv"),
                        "--sample-sheet", str(tmp / "sheet.tsv"), "--out-prefix", str(tmp / "out")])
        rows = {r["tool"]: r for r in csv.DictReader(open(tmp / "out.cost_accuracy.tsv", encoding="utf-8"), delimiter="\t")}
        check("every run had a recorded thread count, so none is assumed", all(r["threads_assumed_runs"] == "0" for r in rows.values()), {k: v["threads_assumed_runs"] for k, v in rows.items()})
        check("the command writes one row per tool", code == 0 and set(rows) == {"fast", "slow", "weak", "flaky"})
        check("thread-hours use the recorded thread count (slow: 3600 s x 4 = 4 h)", abs(float(rows["slow"]["thread_hours_per_isolate"]) - 4.0) < 1e-6, rows["slow"])
        check("accuracy per thread-hour is the sum of the endpoint over the sum of the compute", abs(float(rows["fast"]["endpoint_per_thread_hour"]) - 9.0) < 1e-6, rows["fast"])
        check("a study-clustered interval is given with 12 independent studies", rows["fast"]["ci_low"] != "" and rows["fast"]["status"] == "ok", rows["fast"])
        check("a failed run scores zero and its compute still counts", abs(float(rows["flaky"]["mean_endpoint"]) - 0.9 * 11 / 12) < 1e-3 and rows["flaky"]["isolates"] == "12", rows["flaky"])
        check("the slow tool is dominated by the fast one (same accuracy, 4x the compute, 2x the memory)", "fast" in rows["slow"]["dominated_by"].split(","), rows["slow"]["dominated_by"])
        check("a cheap but inaccurate tool is dominated too, and the fast tool is not", "fast" in rows["weak"]["dominated_by"].split(",") and rows["fast"]["dominated_by"] == "", rows["fast"]["dominated_by"])
        check("a tool with a failure is not dominated by an equal tool that never failed, only by being better", "fast" in rows["flaky"]["dominated_by"].split(","))
        (tmp / "tool_run_resources.tsv").unlink()
        code = ca.main(["--scores", str(tmp / "scores.tsv"), "--leaderboard", str(tmp / "lb.tsv"), "--tool-status", str(tmp / "tool_status.tsv"),
                        "--sample-sheet", str(tmp / "sheet.tsv"), "--out-prefix", str(tmp / "out2")])
        again = {r["tool"]: r for r in csv.DictReader(open(tmp / "out2.cost_accuracy.tsv", encoding="utf-8"), delimiter="\t")}
        check("without recorded threads the output says every run's thread count was assumed", code == 0 and again["slow"]["threads_assumed_runs"] == "12", again["slow"])

        # real cohort 1: the trivial baseline reads 0 or 1 s per isolate; a ratio on that was 14,620 per thread-hour
        quick = [dict(r, tool="instant", runtime_seconds=(0 if i % 2 else 1)) for i, r in enumerate(x for x in status if x["tool"] == "fast")]
        quick_scores = [dict(r, tool="instant") for r in scores if r["tool"] == "fast"]
        write(tmp / "scores_q.tsv", list(scores[0].keys()), scores + quick_scores)
        write(tmp / "tool_status_q.tsv", ["sample", "tool", "status", "runtime_seconds", "peak_rss_kb"], status + quick)
        built = {r["tool"]: r for r in ca.build(str(tmp / "scores_q.tsv"), str(tmp / "lb.tsv"), status + quick, resources, str(tmp / "sheet.tsv"), 1.0)}
        check("a run that costs a second or two gets no ratio and says why", built["instant"]["status"] == "cost_below_resolution" and not built["instant"].get("endpoint_per_thread_hour")
              and not built["instant"].get("ci_low"), built["instant"])
        check("its accuracy and cost are still reported", built["instant"]["mean_endpoint"] != "" and built["instant"]["thread_hours_per_isolate"] != "")
        check("an ordinary tool keeps its ratio", built["fast"]["endpoint_per_thread_hour"] != "" and built["fast"]["status"] == "ok")
        check("fewer than 5 studies gives no interval", ca.build(str(tmp / "scores.tsv"), str(tmp / "lb.tsv"), status[:8], resources, str(tmp / "sheet.tsv"), 1.0)[0]["status"] == "too_few_clusters")

        args = (str(tmp / "scores.tsv"), str(tmp / "lb.tsv"))
        cut = {r["tool"]: r for r in ca.build(*args, status, resources, str(tmp / "sheet.tsv"), 1.0, excluded=frozenset((s, "fast") for s in samples[:3]))}
        check("a result the ranking excludes for database overlap is not in the cost row", cut["fast"]["isolates"] == 9 and cut["fast"]["excluded_database_overlap"] == 3, cut["fast"])
        check("tools measured on different isolates are not compared", "fast" not in cut["slow"]["dominated_by"].split(","), cut["slow"])
        gone = {r["tool"]: r for r in ca.build(*args, status, resources, str(tmp / "sheet.tsv"), 1.0, excluded=frozenset((s, "fast") for s in samples))}
        check("a tool excluded everywhere says so", gone["fast"]["status"] == "excluded_database_overlap" and not gone["fast"].get("mean_endpoint"), gone["fast"])
        reused = [dict(r, status="reused", runtime_seconds="") if r["tool"] == "fast" and r["sample"] == "s1" else r for r in status]
        part = {r["tool"]: r for r in ca.build(*args, reused, resources, str(tmp / "sheet.tsv"), 1.0)}
        check("a reused result with no runtime is counted as missing, not dropped silently", part["fast"]["runtime_missing"] == 1 and part["fast"]["isolates"] == 11, part["fast"])

        out = tmp / "run_hosts.tsv"
        check("a host is recorded once", rh.record(str(out), "4") is True and rh.record(str(out), "4") is False)
        text = out.read_text(encoding="utf-8")
        import platform
        check("the host name is never written", platform.node() not in text or not platform.node(), text[:200])
        check("the host record has the columns", text.splitlines()[0].split("\t") == rh.FIELDS)

    scorers = ("aggregate_results.py", "select_operational_method.py", "recommendation_model.py", "decision_summary.py", "performance_summary.py")
    check("no scorer, ranking or recommender reads the cost table", not any("cost_accuracy" in (ROOT / "python" / f).read_text(encoding="utf-8") for f in scorers))


main()
if FAILURES:
    print("COST ACCURACY TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL COST ACCURACY TESTS PASSED")
