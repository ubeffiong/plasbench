#!/usr/bin/env python3
"""Gap tests: repeat-diagnostics MAPQ, strict confirmation (fallback, ties, reassembly), report wording, run_id, mixed scoring versions.

Set PLASBENCH_TEST_PYTHON_DIR to run the MAPQ tests against another copy of python/ (used to show they fail with the filter restored)."""

import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = Path(HERE).parent
PYTHON_DIR = os.environ.get("PLASBENCH_TEST_PYTHON_DIR") or os.path.join(HERE, "..", "python")
sys.path.insert(0, PYTHON_DIR)
sys.path.insert(1, HERE)

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def test_mapq():
    print("repeat diagnostics do not apply the MAPQ filter")
    import score_plasmids
    import score_bins
    with tempfile.TemporaryDirectory() as tmp:
        paf = Path(tmp) / "all.paf"
        rows = [["q1", "1000", "0", "1000", "+", "plas", "5000", "0", "1000", "1000", "1000", "0"],
                ["q1", "1000", "0", "1000", "+", "chrom", "9000", "0", "1000", "1000", "1000", "0"]]
        paf.write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf-8")
        truth = {"plas": ("PLASMID",), "chrom": ("CHROMOSOME",)}
        value = score_plasmids.ambiguous_query_bp(str(paf), truth, {"q1": 1000}, 100, 0.9, 20, 0.5)
        check("a MAPQ-0 placement on plasmid and chromosome counts as ambiguous (score_plasmids)", value == 1000, value)
        found = score_bins.bin_ambiguity(str(paf), {"q1": "bin1"}, {"plas"}, {"chrom"}, 100, 0.9, 20, 0.5)
        check("the same for a bin (score_bins)", found.get("bin1") == 1000, dict(found))


def pri():
    import test_prior_work_analyses as pw
    return pw


def aggregate(pw, results):
    pw.run("aggregate_results.py", "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv", "--sample-sheet",
           results / "samples.tsv", "--truth-provenance", results / "benchmark.truth_provenance.tsv", "--out-prefix", results / "benchmark")
    board = {r["tool"]: r for r in pw.read(results / "benchmark.leaderboard.tsv")}
    leader = min(board.values(), key=lambda r: int(r["rank"]))
    return board, leader


def test_strict_states():
    print("strict confirmation: no silent fallback, ties, strict significance")
    pw = pri()
    # (label, {tool: (weak, resolved)}, expected state, expected strict metric); the registered leader of make_run() is mob_recon
    cases = (("weak form only", {"mob_recon": ("0.9", ""), "plasbin_flow": ("0.1", "")}, "weak_strict", "lw_bin_f1_strict"),
             ("resolved form missing for one tool: no silent fallback to a confirmed state", {"mob_recon": ("0.9", "0.9"), "plasbin_flow": ("0.1", "")}, "weak_strict", "lw_bin_f1_strict"),
             ("resolved form agrees", {"mob_recon": ("0.1", "0.9"), "plasbin_flow": ("0.9", "0.1")}, "yes", "lw_bin_f1_resolved_strict"),
             ("resolved form disagrees", {"mob_recon": ("0.9", "0.1"), "plasbin_flow": ("0.1", "0.9")}, "no", "lw_bin_f1_resolved_strict"),
             ("tied at the top", {"mob_recon": ("0.5", "0.5"), "plasbin_flow": ("0.6", "0.6")}, "unconfirmed (tie)", "lw_bin_f1_resolved_strict"))
    for label, values, expected, metric in cases:
        with tempfile.TemporaryDirectory() as tmp:
            results, _ = pw.make_run(Path(tmp))
            rows = pw.read(results / "scores.tsv")
            for row in rows:
                row["lw_bin_f1_strict"], row["lw_bin_f1_resolved_strict"] = values[row["tool"]]
            pw.table(results / "scores.tsv", pw.SCORE_FIELDS, rows)
            board, leader = aggregate(pw, results)
            check(f"{label}: {expected}", leader["tool"] == "mob_recon" and leader["leader_confirmed_strict"] == expected and leader["strict_metric"] == metric,
                  (leader["tool"], leader["leader_confirmed_strict"], leader["strict_metric"]))
            note = "Do not name a best tool" in (results / "benchmark.leaderboard.md").read_text(encoding="utf-8")
            claimable = expected == "yes" and leader.get("strict_significant_vs_runner_up") == "True"
            check(f"{label}: the leaderboard note is {'absent' if claimable else 'present'}", note == (not claimable))
            check(f"{label}: the strict columns exist", "strict_significant_vs_runner_up" in leader and "strict_note" in leader)
            if expected in ("yes", "no"):
                top = next(r for r in board.values() if r["strict_rank"] == "1")
                check(f"{label}: the paired test is run on the strict endpoint", top["strict_significant_vs_runner_up"] in ("True", "False"), top["strict_significant_vs_runner_up"])


def test_reassembly_label():
    print("reassembly has no strict form: stated, not implied")
    import strict_agreement as sa

    class Design:
        def is_baseline(self, tool):
            return False
    summary = [{"tool": "a", "rank": 1}, {"tool": "b", "rank": 2}]
    notes = sa.annotate([("short_read", "sequence_reassembly", [], summary, [])], None, {}, Design(), set())
    check("the leader is not_assessed with the reason", summary[0]["leader_confirmed_strict"] == "not_assessed" and "not assessable" in summary[0]["strict_note"], summary[0])
    check("it is never confirmed", not sa.is_confirmed(summary[0]) and notes == [])


def test_report_wording():
    print("the report does not call an unconfirmed leader best")
    import build_html_report as report
    import select_operational_method as som
    base = {"tool": "A", "ranking_score": "0.9", "significant_vs_runner_up": "True", "primary_status": "available", "ranking_metric": "lw_bin_f1",
            "mean_precision": "0.9", "mean_recall": "0.9", "mean_f1": "0.9", "strict_significant_vs_runner_up": "True"}
    runner = {"tool": "B", "ranking_score": "0.5", "mean_precision": "0.5", "mean_recall": "0.5", "mean_f1": "0.5", "ranking_metric": "lw_bin_f1"}
    counts = {"failed": 0, "skipped": 0}
    for state, confirmed in (("yes", True), ("no", False), ("weak_strict", False), ("unconfirmed (tie)", False), ("", False)):
        leader = dict(base, leader_confirmed_strict=state)
        notes, tone = report.interpretation([leader, runner], counts)
        text = " ".join(notes)
        check(f"interpretation, state '{state or 'blank'}'", ("not confirmed as the best tool" not in text) == confirmed and (tone == "positive") == confirmed, text)
    import strict_agreement as sa
    for value, state in (("False", "not separated"), ("not_assessed", "strict test not run"), ("", "strict test not run")):
        leader = dict(base, leader_confirmed_strict="yes", strict_significant_vs_runner_up=value)
        notes, tone = report.interpretation([leader, runner], counts)
        check(f"first under strict scoring but test '{value or 'blank'}': not named best", not sa.is_confirmed(leader) and sa.effective_state(leader) == state
              and "not confirmed as the best tool" in " ".join(notes) and tone == "caution", (sa.effective_state(leader), notes))
    leader = dict(base, leader_confirmed_strict="no")
    findings = report.guided_findings([leader, runner], [], [], counts)
    top = [f for f in findings if f["label"].startswith("Highest") or "Highest" in f["label"]]
    check("the green tone is withheld and the finding is labelled", top and top[0]["tone"] == "caution" and "unconfirmed" in top[0]["label"], top)
    check("a stage-6 style warning finding appears", any(f["label"] == "Leader not confirmed under strict scoring" for f in findings))
    check("the recommendation note says the leader is unconfirmed",
          "not confirmed" in report.recommendation_note([{"scope": "overall", "recommendation": "primary", "tool": "B", "decision_score": "0.8", "mean_f1": "0.5"},
                                                         {"scope": "overall", "recommendation": "none", "tool": "A", "decision_score": "0.7", "mean_f1": "0.9"}], leader))
    check("a primary tool that is not the registered leader is unconfirmed", som.strict_confirmation_of("B", {"A": "yes"}).startswith("unconfirmed"))
    check("no leaderboard is 'not assessed'", som.strict_confirmation_of("A", None).startswith("not assessed"))
    check("a confirmed leader is yes", som.strict_confirmation_of("A", {"A": "yes"}) == "yes")


def test_run_id():
    print("run_id is content-derived and stable")
    import write_manifest as wm
    manifest = {"tool_version": "1", "scoring_version": "2.0", "score_tables": {"scores.tsv": {"sha256": "aa"}},
                "input_checksums": {"sample_sheet": {"sha256": "bb"}, "truth_tables": {"s1": {"sha256": "cc"}}},
                "tools": {"mob_recon": {"available": True, "version": "3.1", "path": "/one/bin/mob_recon"}},
                "database_registry": {"x": 1}, "preregistration": {"sha256": "dd"},
                "settings": {"THREADS": "4", "MEMORY_GB": "16", "MIN_ALIGNMENT_MAPQ": "20"}, "outputs": {"benchmark.report.html": {"sha256": "e1"}},
                "generated_at": "t1", "project_root": "/a"}
    first = wm.run_identifier(manifest)
    other = json.loads(json.dumps(manifest))
    other["settings"].update(THREADS="32", MEMORY_GB="512")
    other["outputs"] = {"benchmark.report.html": {"sha256": "different"}, "benchmark.new.tsv": {"sha256": "x"}}
    other.update(generated_at="t2", project_root="/b")
    other["tools"]["mob_recon"]["path"] = "/two/bin/mob_recon"
    check("different THREADS, outputs on disk, paths and times: same id", wm.run_identifier(other) == first)
    changed = json.loads(json.dumps(manifest))
    changed["score_tables"]["scores.tsv"]["sha256"] = "zz"
    check("a changed score table: another id", wm.run_identifier(changed) != first)
    setting = json.loads(json.dumps(manifest))
    setting["settings"]["MIN_ALIGNMENT_MAPQ"] = "30"
    check("a changed scoring setting: another id", wm.run_identifier(setting) != first)
    check("THREADS and MEMORY_GB are not in the scoring allow-list", "THREADS" not in wm.SCORING_SETTINGS and "MEMORY_GB" not in wm.SCORING_SETTINGS)


def test_mixed_scoring():
    print("consolidation refuses mixed scoring versions and computes its own run id")
    script = ROOT / "python" / "consolidate_results.py"

    def source(base, sample, version, run_id, score):
        folder = base / "results"
        (folder / sample).mkdir(parents=True)
        (folder / sample / "f.txt").write_text(sample, encoding="utf-8")
        (folder / "scores.tsv").write_text("sample\ttool\tf1\n%s\tmob_recon\t%s\n" % (sample, score), encoding="utf-8")
        manifest = {"tool_version": "0.5.8", "run_id": run_id, "tools": {}}
        if version:
            manifest["scoring_version"] = version
        (folder / "run_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (base / "samples.tsv").write_text("sample_id\n%s\n" % sample, encoding="utf-8")
        return folder

    def consolidate(out, *sources, extra=()):
        command = [sys.executable, str(script), "--no-aggregate", "--out", str(out)]
        for src in sources:
            command += ["--from", str(src)]
        return subprocess.run(command + list(extra), capture_output=True, text=True, cwd=str(ROOT))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        old = source(tmp / "old", "s1", None, "pb-old", "0.5")
        new = source(tmp / "new", "s2", "2.0", "pb-new", "0.6")
        done = consolidate(tmp / "mixed", old, new)
        check("a 1.x source with a 2.0 source is refused", done.returncode == 2 and "scoring version" in done.stderr and not (tmp / "mixed" / "run_manifest.json").exists(), done.stderr)
        done = consolidate(tmp / "allowed", old, new, extra=["--allow-mixed-scoring-versions"])
        manifest = json.loads((tmp / "allowed" / "run_manifest.json").read_text(encoding="utf-8")) if done.returncode == 0 else {}
        summary = json.loads((tmp / "allowed" / "consolidation.json").read_text(encoding="utf-8")) if done.returncode == 0 else {}
        check("--allow-mixed-scoring-versions merges, labelled PARTIAL: mixed", done.returncode == 0 and summary.get("partial") and "mixed scoring versions" in (summary.get("label") or ""), done.stderr)
        check("the merged manifest says mixed and has its own run id", manifest.get("scoring_version") == "mixed" and manifest.get("run_id") not in ("pb-old", "pb-new", None)
              and manifest.get("parent_run_ids") == ["pb-old", "pb-new"], manifest.get("run_id"))
        again = source(tmp / "new2", "s2", "2.0", "pb-new", "0.6")
        same = source(tmp / "new3", "s3", "2.0", "pb-other", "0.7")
        done = consolidate(tmp / "ok", again, same)
        ok = json.loads((tmp / "ok" / "run_manifest.json").read_text(encoding="utf-8")) if done.returncode == 0 else {}
        check("two 2.0 sources merge, scoring_version 2.0, merged run id is not a source id", ok.get("scoring_version") == "2.0" and ok.get("run_id") not in ("pb-new", "pb-other"), done.stderr)
        done = consolidate(tmp / "ok2", again, same)
        check("the merged id is stable", done.returncode == 0 and json.loads((tmp / "ok2" / "run_manifest.json").read_text(encoding="utf-8")).get("run_id") == ok.get("run_id"))
        other = source(tmp / "new4", "s3", "2.0", "pb-other", "0.9")
        consolidate(tmp / "ok3", again, other)
        check("a changed score gives another merged id", json.loads((tmp / "ok3" / "run_manifest.json").read_text(encoding="utf-8")).get("run_id") != ok.get("run_id"))


def main():
    test_mapq()
    if os.environ.get("PLASBENCH_TEST_ONLY_MAPQ"):
        return finish()
    test_strict_states()
    test_reassembly_label()
    test_report_wording()
    test_run_id()
    test_mixed_scoring()
    return finish()


def finish():
    if FAILURES:
        print(f"STRICT GAP TESTS FAILED: {len(FAILURES)}")
        return 1
    print("ALL STRICT GAP TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
