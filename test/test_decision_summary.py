#!/usr/bin/env python3
"""decision_summary.py: the first page of a run. Values are worked out by hand from the fixture of test_prior_work_analyses.py.

Fixture: 24 independent isolates (mob_recon 0.70, plasbin_flow 0.80) and 24 dependent ones; plasbin_flow fails on 4 independent isolates.
"""

import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "python"))

import decision_summary as ds  # noqa: E402
import test_prior_work_analyses as fixture  # noqa: E402

FAILURES = []
read, run, table = fixture.read, fixture.run, fixture.table


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def test_functions():
    print("the pieces")
    check("quantiles interpolate", ds.quantile([0, 10], 0.25) == 2.5 and ds.quantile([4], 0.9) == 4 and ds.quantile([1, 2, 3, 4, 5], 0.5) == 3)
    front = ds.pareto([("a", 0.9, 0.0, 100.0), ("b", 0.8, 0.0, 50.0), ("c", 0.7, 0.1, 200.0), ("d", 0.9, 0.0, 100.0), ("e", None, 0.0, 10.0)])
    check("a tool beaten on every measure is marked; trade-offs and exact ties are not", front == {"a": "yes", "b": "yes", "c": "no", "d": "yes", "e": "not_assessed"}, front)
    shared = {"s1", "s2", "s3", "s4"}
    by_tool = {"a": {"s1": 1.0, "s2": 1.0, "s3": 0.5, "s4": 0.0}, "b": {"s1": 0.95, "s2": 0.7, "s3": 0.5, "s4": 0.0}}
    rows = {tool: dict((m, share) for m, share, _ in entries) for tool, entries in ds.profile(by_tool, shared).items()}
    check("the profile counts isolates within each margin of the best value", rows["a"][0.0] == 1.0 and rows["b"][0.0] == 0.5 and rows["b"][0.05] == 0.75 and rows["b"][0.20] == 0.75
          and rows["b"][0.10] == 0.75, rows)
    check("an empty shared set gives no profile", ds.profile(by_tool, set()) == {})
    comparisons = [{"tool_a": "a", "tool_b": "b", "analysis_track": "t", "task": "x", "permutation_p_value_holm": "0.01"},
                   {"tool_a": "a", "tool_b": "c", "analysis_track": "t", "task": "x", "permutation_p_value_holm": "0.40"},
                   {"tool_a": "a", "tool_b": "d", "analysis_track": "t", "task": "x", "permutation_p_value_holm": ""}]
    check("the tie group holds the leader and every tool the test does not separate from it", ds.tie_group("a", ["a", "b", "c", "d"], comparisons, "t", "x") == ["a", "c", "d"])
    with tempfile.TemporaryDirectory() as tmp:
        for sample, line in (("s1", "tool=x\nparams=k=1;\ncontigs=aaa\nreads=1;"), ("s2", "tool=x\nparams=k=1;\ncontigs=bbb\nreads=2;"), ("s3", "tool=x\nparams=k=2;\ncontigs=aaa")):
            folder = Path(tmp) / sample
            folder.mkdir()
            (folder / ".x.complete").write_text(line, encoding="utf-8")
        check("the configuration id ignores isolate inputs", ds.configuration_id(tmp, "x", ["s1", "s2"]) == ds.configuration_id(tmp, "x", ["s2", "s1"]) != "not recorded")
        check("a different parameter makes a mixed configuration", ds.configuration_id(tmp, "x", ["s1", "s3"]) == "mixed (2)")
        check("no fingerprint is said to be not recorded", ds.configuration_id(tmp, "y", ["s1"]) == "not recorded")


def test_notes():
    print("hardware and declarations")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "run_manifest.json").write_text('{"platform": {"hardware": {"cpus": 6, "memory_mb": 7168, "cpus_source": "os.cpu_count"}}}', encoding="utf-8")
        note = ds.hardware_note(tmp)
        check("the manifest's hardware is written as a sentence", "6 CPU(s), 7 GB memory" in note and "comparable hardware" in note, note)
        check("a manifest without hardware gives no sentence", ds.hardware_note(Path(tmp) / "none") == "")
        table(Path(tmp) / "p.tsv", ["tool", "developer_relationship", "author_review"], [{"tool": "a", "developer_relationship": "none", "author_review": "yes: x"}, {"tool": "b", "developer_relationship": "", "author_review": ""}])
        got = ds.declarations(str(Path(tmp) / "p.tsv"))
        sample = Path(tmp) / "s1"
        (sample / "mob_recon").mkdir(parents=True)
        (sample / "mob_recon" / "x.bin").write_bytes(b"x" * 200_000)
        (sample / "pred_mob_recon.plasmid.fasta").write_bytes(b"y" * 100_000)
        (sample / ".mob_recon.complete").write_text("tool=mob_recon", encoding="utf-8")
        (sample / "platon.out").write_bytes(b"z" * 500_000)
        (sample / "mob_reconX.txt").write_bytes(b"w" * 900_000)
        kept = ds.retained_kb(sample, "mob_recon")
        check("the disk a tool keeps counts its folder, its prediction and its marker, not another tool's files or a similar name", 290 <= kept <= 340, kept)
        check("an isolate with nothing of the tool keeps zero, and a missing folder does not stop the run", ds.retained_kb(sample, "gplas2") == 0 and ds.retained_kb(Path(tmp) / "none", "mob_recon") == 0)
        check("declarations are read, and a blank one is not_declared", got["a"] == ("none", "yes: x") and got["b"] == ("not_declared", "no"), got)


def test_run():
    print("a finished run")
    with tempfile.TemporaryDirectory() as tmp:
        results, data = fixture.make_run(Path(tmp))
        run("aggregate_results.py", "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv", "--sample-sheet", results / "samples.tsv",
            "--truth-provenance", results / "benchmark.truth_provenance.tsv", "--out-prefix", results / "benchmark")
        run("evidence_status.py", "--results-dir", results, "--data-dir", data)
        table(results / "tool_outcomes.tsv", ["sample", "tool", "status", "exit_code", "failure_class", "attempts"],
              [{"sample": f"s{i:03d}", "tool": "plasbin_flow", "status": "failed", "exit_code": "1", "failure_class": "tool_error", "attempts": "1"} for i in range(4)])
        out = run("decision_summary.py", "--results-dir", results)
        rows = {(r["evaluation_task"], r["tool"]): r for r in read(results / "benchmark.decision.tsv")}
        mob, plas = rows[("binning_reconstruction", "mob_recon")], rows[("binning_reconstruction", "plasbin_flow")]
        check("one row per task and tool, with its rank and score from the leaderboard", mob["rank"] == "1" and plas["rank"] == "2" and abs(float(mob["score"]) - 0.7) < 1e-3, (mob, plas))
        check("failures are counted with their cause", plas["failed"] == "4" and plas["completed"] == "44" and plas["failure_causes"] == "tool_error: 4" and mob["failed"] == "0", plas)
        check("the failure rate is failed over attempted", abs(float(plas["failure_rate"]) - 4 / 48) < 1e-3 and mob["failure_rate"] == "0.0000", plas["failure_rate"])
        check("failed runs count as zero in the spread, so the lowest decile shows them", float(plas["lowest_decile"]) == 0.0 and float(mob["lowest_decile"]) == 0.7 and plas["isolates_valued"] == "24", (plas, mob))
        check("no fingerprint was kept for this fixture", mob["configuration_id"] == "not recorded")
        check("the tool's declaration comes from the provenance table and is shown on the page", mob["developer_relationship"] == ds.declarations()["mob_recon"][0]
              and "Developer link / author review" in (results / "benchmark.decision.md").read_text(encoding="utf-8"), mob)
        check("a leader is not named without a separating test", mob["leader_status"].startswith("not established") and plas["leader_status"].startswith("not established"), (mob, plas))
        profile = [r for r in read(results / "benchmark.performance_profile.tsv") if r["evaluation_task"] == "binning_reconstruction"]
        share = {(r["tool"], r["margin_below_best"]): float(r["share_of_isolates"]) for r in profile}
        check("the profile covers the 24 isolates of the primary analysis (failed runs count as zero)", {r["isolates"] for r in profile} == {"24"}, profile[:2])
        check("plasbin_flow is best on the 20 isolates it finished, mob_recon on the 4 it did not; a 0.1 margin brings mob_recon to the 20 it trails by 0.1",
              abs(share[("plasbin_flow", "0.00")] - 20 / 24) < 1e-3 and abs(share[("mob_recon", "0.00")] - 4 / 24) < 1e-3 and abs(share[("mob_recon", "0.10")] - 1.0) < 1e-3, share)
        page = (results / "benchmark.decision.md").read_text(encoding="utf-8")
        check("the page says no leader is established and shows the endpoint and the failures", "No leader is established" in page and "`lw_bin_f1`" in page and "4 of 48" in page)
        check("the page says the primary analysis is the population", "primary analysis" in page.lower())
        check("the command reports what it wrote", "decision_summary" in out)
        # With a supported separation the leader is named.
        claims = read(results / "benchmark.evidence_status.tsv")
        for claim in claims:
            if claim["claim"] == "leader_separated" and claim["scope"] == "short_read/binning_reconstruction":
                claim["supported"] = "yes"
        table(results / "benchmark.evidence_status.tsv", fixture.FIELDS if hasattr(fixture, "FIELDS") else list(claims[0]), claims)
        run("decision_summary.py", "--results-dir", results)
        rows = {(r["evaluation_task"], r["tool"]): r for r in read(results / "benchmark.decision.tsv")}
        check("a supported separation names the leader and puts the other behind it", rows[("binning_reconstruction", "mob_recon")]["leader_status"] == "established leader"
              and rows[("binning_reconstruction", "plasbin_flow")]["leader_status"] == "behind the leader", rows[("binning_reconstruction", "mob_recon")])
        os.remove(results / "benchmark.leaderboard.tsv")
        done = fixture.subprocess.run([sys.executable, str(Path(HERE).parent / "python" / "decision_summary.py"), "--results-dir", str(results)], capture_output=True, text=True)
        check("without a leaderboard it stops and names stage 6", done.returncode != 0 and "stage 6" in (done.stderr + done.stdout), done.stderr[-200:])


if __name__ == "__main__":
    test_functions()
    test_notes()
    test_run()
    if FAILURES:
        print(f"DECISION SUMMARY TESTS FAILED: {len(FAILURES)}")
        sys.exit(1)
    print("ALL DECISION SUMMARY TESTS PASSED")
