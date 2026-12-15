#!/usr/bin/env python3
"""Reads-only isolates (no reference) never change what the benchmark concludes.

The demo cohort is aggregated twice with the scripts stage 6 runs: as it is, and with reads-only rows added whose runs fail, run out of memory and take very
long. Leaderboard, comparisons, recommendations and cost figures must be identical. The same rows fed in unfiltered must change them (the defect this guards).
Also: batch accounting, isolate accounting, and a run made only of reads-only isolates. Skips the demo part when results_demo has not been built.
"""
import csv
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))
import isolate_accounting as ia  # noqa: E402
import scored_tool_status  # noqa: E402
from plasbench import batching, cli  # noqa: E402
from plasbench_common import reference_free_samples  # noqa: E402

FAILURES = []
EXTRA = ["ro1", "ro2", "ro3"]


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="\t"))


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", extrasaction="ignore", restval="")
        writer.writeheader()
        writer.writerows(rows)


def run(script, *args, env=None):
    done = subprocess.run([sys.executable, str(ROOT / "python" / script), *map(str, args)], capture_output=True, text=True, env=dict(os.environ, **(env or {})))
    if done.returncode:
        raise RuntimeError(f"{script} failed: {done.stderr[-600:]}")


def the_wall():
    demo = ROOT / "results_demo"
    if not (demo / "scores.tsv").is_file():
        print("  SKIP the wall: results_demo is not built (bash test/run_demo.sh)")
        return
    sheet, status = read(demo / "samples.tsv"), read(demo / "tool_status.tsv")
    tools = sorted({r["tool"] for r in status})
    ro_rows = [dict.fromkeys(status[0], "") | {"sample": s, "tool": t, "status": "completed" if s == "ro3" else "failed",
                                              "reason": "" if s == "ro3" else "exit code 137", "runtime_seconds": "999999", "peak_rss_kb": "99999999"}
               for s in EXTRA for t in tools]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        def aggregate(name, sheet_rows, status_rows, filtered=True, env=None):
            out = tmp / name
            shutil.copytree(demo, out)
            for old in out.glob("benchmark.leaderboard*"):
                old.unlink()
            write(out / "samples.tsv", list(sheet[0]), sheet_rows)
            write(out / "tool_status.tsv", list(status[0]), status_rows)
            view = out / "tool_status.tsv"
            if filtered:
                view = out / ".tool_status.scored.tsv"
                scored_tool_status.write_view(str(out / "tool_status.tsv"), str(out / "samples.tsv"), str(out / "scores.tsv"), str(view))
            run("aggregate_results.py", "--scores", out / "scores.tsv", "--tool-status", view, "--sample-sheet", out / "samples.tsv",
                "--truth-provenance", out / "benchmark.truth_provenance.tsv", "--out-prefix", out / "benchmark", env=env)
            run("performance_summary.py", "--tool-status", view, "--all-tool-status", out / "tool_status.tsv", "--scores", out / "scores.tsv",
                "--data-dir", out, "--out", out / "performance.tsv")
            run("select_operational_method.py", "--scores", out / "scores.tsv", "--sample-sheet", out / "samples.tsv", "--results-dir", out,
                "--tool-status", view, "--out-prefix", out / "benchmark", "--min-samples", "3")
            # these two read the full tool_status.tsv and leave the reads-only runs out themselves
            run("decision_summary.py", "--results-dir", out, "--sample-sheet", out / "samples.tsv", "--out-prefix", out / "benchmark")
            run("tool_complementarity.py", "--results-dir", out, "--sample-sheet", out / "samples.tsv", "--out-prefix", out / "benchmark")
            return out

        def tables(out):
            keep = lambda name, drop=(): [{k: v for k, v in r.items() if k not in drop} for r in read(out / name)]
            return {"leaderboard": keep("benchmark.leaderboard.tsv", ("configuration_id",)),
                    "recommendations": keep("benchmark.recommendations.tsv"),
                    "performance": keep("performance.tsv", ("n_reference_free_runs", "reference_free_median_runtime_seconds")),
                    "decision summary": keep("benchmark.decision.tsv", ("configuration_id",)),
                    "complementarity": keep("benchmark.complementarity_summary.tsv") if (out / "benchmark.complementarity_summary.tsv").is_file() else []}

        sheet_plus = sheet + [{"sample_id": s, "assembly_accession": "", "sra_run": "SRR1"} for s in EXTRA]
        base = tables(aggregate("base", sheet, status))
        walled = tables(aggregate("walled", sheet_plus, status + ro_rows))
        for name in base:
            check(f"{name} is identical with reads-only isolates in the sheet", base[name] == walled[name],
                  next(((a, b) for a, b in zip(base[name], walled[name]) if a != b), (len(base[name]), len(walled[name]))))
        perf = read(tmp / "walled" / "performance.tsv")
        check("their runs are reported in their own columns", all(r["n_reference_free_runs"] == "1" and r["reference_free_median_runtime_seconds"] for r in perf), perf[:1])
        try:
            aggregate("stopped", sheet_plus, status + ro_rows, filtered=False)
            stopped = ""
        except RuntimeError as error:
            stopped = str(error)
        check("without the filter a completed reads-only run stops aggregation", "completed_without_score" in stopped, stopped)
        leaky = tables(aggregate("leaky", sheet_plus, status + ro_rows, filtered=False, env={"ALLOW_INCONSISTENT_RUNS": "1"}))
        check("and with that check overridden the same rows change the results", leaky["performance"] != base["performance"] and leaky["leaderboard"] != base["leaderboard"])


def accounting():
    rows = [{"sample_id": "a", "assembly_accession": "GCF_1"}, {"sample_id": "r", "assembly_accession": "NA"}, {"sample_id": "e", "assembly_accession": ""},
            {"sample_id": "h", "assembly_accession": "", "truth_source": "self_assembled_hybrid"}]
    check("reads-only rows are those with no accession and no self-built truth", reference_free_samples(rows) == {"r", "e"}, reference_free_samples(rows))
    check("a reads-only row that was scored (reference placed by hand) stays in", reference_free_samples(rows, {"r"}) == {"e"})
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        write(t / "samples.tsv", ["sample_id", "assembly_accession"], rows[:3])
        results = t / "results"
        results.mkdir()
        write(results / "scores.tsv", ["sample", "tool"], [{"sample": "a", "tool": "x"}])
        write(results / "tool_status.tsv", ["sample", "tool", "status"], [{"sample": "a", "tool": "x", "status": "completed"}, {"sample": "r", "tool": "x", "status": "completed"},
                                                                         {"sample": "e", "tool": "x", "status": "failed"}])
        got = batching.count_results(results, ["a", "r", "e"], t / "samples.tsv")
        check("a batch counts a completed reads-only isolate as done, a failed one as not", got == (2, 1), got)
        data = t / "data"
        data.mkdir()
        account = {r["sample"]: r["reference_status"] for r in ia.account(str(t / "samples.tsv"), str(results), ["4", "5"], str(data))}
        check("isolate accounting names the reference state", account == {"a": "available", "r": "not_provided", "e": "not_provided"}, account)


def only_reads_only():
    bash = cli.bash_command() if os.name == "nt" else shutil.which("bash")
    if not bash:
        print("  n/a   no bash here")
        return
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        write(t / "samples.tsv", ["sample_id", "assembly_accession", "sra_run"], [{"sample_id": "r", "assembly_accession": "", "sra_run": "SRR1"}])
        (t / "results").mkdir()
        (t / "results" / "scores.tsv").write_text("", encoding="utf-8")
        write(t / "results" / "tool_status.tsv", ["sample", "tool", "status"], [{"sample": "r", "tool": "x", "status": "completed"}])
        env = dict(os.environ, SAMPLE_SHEET=(t / "samples.tsv").as_posix(), RESULTS_DIR=(t / "results").as_posix(), DATA_DIR=(t / "data").as_posix(),
                   LOG_DIR=(t / "logs").as_posix(), TMP_DIR=t.as_posix(), PLASBENCH_SKIP_DISK_CHECK="1")
        done = subprocess.run([bash, (ROOT / "scripts" / "06_aggregate.sh").as_posix()], capture_output=True, text=True, env=env, timeout=600)
        said = done.stdout + done.stderr
        check("a run of only reads-only isolates ends successfully and says why", done.returncode == 0 and "Every isolate in the sheet is reads-only" in said, (done.returncode, said[-400:]))
        table = t / "results" / "benchmark.reference_free_evidence.tsv"
        check("and still writes the reference-free evidence, with no value for what was not measured", table.is_file()
              and {r["category"] for r in read(table)} >= {"isolate", "agreement", "content"} and not [r for r in read(table) if r["status"] != "ok" and r["value"]], said[-300:])


the_wall()
accounting()
only_reads_only()
never = ("aggregate_results.py", "select_operational_method.py", "recommendation_model.py")
words = ("reference_free_evidence", "evidence_coverage", "evidence_domain")
check("no scorer or recommender reads a reference-free evidence file",
      not any(word in (ROOT / "python" / n).read_text(encoding="utf-8") for n in never for word in words))
if FAILURES:
    print("READS-ONLY WALL TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL READS-ONLY WALL TESTS PASSED")
