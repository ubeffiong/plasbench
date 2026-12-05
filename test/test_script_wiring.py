#!/usr/bin/env python3
"""Every python/*.py script is reachable, and the new commands really run.

A script nobody calls is a feature that does not exist for users. This test fails when a
script under python/ is not referenced by a stage script, the CLI, an adapter/installer or
another module, unless it is one of the documented one-off scripts below. It also drives
the `derive-amr-truth` and `audit-truth-labels` commands through the real CLI, and checks
the stage-2 and stage-6 hooks.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Documented one-off / hand-run scripts (each states this in its own docstring or docs).
ONE_OFF = {
    "verify_platforms",      # run by .github/workflows/verify-platforms.yml after each release and daily; test_verify_platforms.py checks it
    "opbi_leaderboard",      # run by the OPBI curator on the computer holding the panels' truth (docs/leaderboard/README.md)
    "compare_scoring_methods",     # BLASTN-vs-minimap2 cross-check, "never wired into any stage script"
    "audit_three_class_scoring",   # imported by compare_scoring_methods; METHODS.md documents it
    "parse_teixeira2025_supplement",  # one-time cohort migration, docs/FINDING_DATA.md
    "build_support_tools_doc",     # regenerates docs/SUPPORT_TOOLS.md and the README table; test_support_tools.py checks them
    "build_guide_toc",             # regenerates the table of contents of docs/SCIENTIFIC_GUIDE.md; test_guide_docs.py runs it
    "build_publication_cohort_candidates",  # rebuilds the publication candidate cohorts from their supplements; test_publication_cohort_candidates.py runs it
    "build_implementation_catalogue",  # regenerates docs/IMPLEMENTATION_CATALOGUE.md; test_implementation_catalogue.py runs it
    "qc_pilot",                    # a maintainer tool that measures a short real-read pilot to freeze the QC thresholds; test_threshold_freeze.py runs it with the ENA stubbed
    "relabel_cohort_provenance",   # a maintainer tool that recomputes a cohort sheet's strategy and polish labels after classify_method changes; test_truth_provenance_tokens.py checks the shipped sheets against the same function
    "tool_install_proof",          # run by .github/workflows/tool-install-proof.yml (outside the scanned folders); test_tool_install_proof.py covers it
    "require_pinned_real_tool_inputs",  # run by .github/workflows/real-tools.yml on a tag (outside the scanned folders); test_benchmark_contracts.py covers it
    "check_submission_pr",         # run by the workflow of docs/submissions-repo-template (a separate repository); test_benchmark_program.py covers it
    "make_submissions_repo",       # a curator's one-time step (plasbench benchmark submissions-repo); test_benchmark_program.py covers it
    "sync_submissions",            # run by .github/workflows/sync-submissions.yml (outside the scanned folders); test_benchmark_program.py covers it
    "refresh_sample_report",       # called at the end of test/run_demo.sh (the demo is not a pipeline stage); test_refresh_sample_report.py covers it
    "make_workflow_crate",         # builds the WorkflowHub package (dist/plasbench-score.crate.zip) on a maintainer's request; test_publishing.py runs it with --check
    "sync_publishing_versions",    # run in the version-bump commit of a release (docs/RELEASING.md); test_publishing.py checks what it rewrites
    "publish_biotools",              # run by .github/workflows/publish-platforms.yml (outside the scanned folders); test_publishing.py covers it
    "adoption_snapshot",             # run weekly by .github/workflows/adoption-snapshot.yml (outside the scanned folders); test_adoption_snapshot.py covers it
}


def text_files(*parts):
    for part in parts:
        base = ROOT / part
        if base.is_file():
            yield base
        elif base.is_dir():
            for path in base.rglob("*"):
                if path.is_file() and path.suffix in {".sh", ".py", ".toml", ".yml", ".cfg"} \
                        and "__pycache__" not in path.parts:
                    yield path


def main():
    corpus = {p: p.read_text(encoding="utf-8", errors="replace")
              for p in text_files("scripts", "adapters", "env", "plasbench", "python", "config",
                                  "install.sh", "update.sh", "pyproject.toml")}
    unwired = []
    for script in sorted((ROOT / "python").glob("*.py")):
        name = script.stem
        if name in ONE_OFF:
            continue
        if not any(name in body for path, body in corpus.items() if path != script):
            unwired.append(name)
    assert not unwired, f"python scripts referenced nowhere: {unwired}"
    print("every python script is wired or a documented one-off -> PASS")

    stage2 = (ROOT / "scripts" / "02_truth.sh").read_text(encoding="utf-8")
    assert "derive_amr_truth.py" in stage2 and "DERIVE_AMR_TRUTH_DRAFT" in stage2
    assert "truth_amr.draft.tsv" in stage2 and '/truth_amr.tsv"' not in stage2.split("derive_amr_truth.py")[1].split("fi\n")[0]
    stage6 = (ROOT / "scripts" / "06_aggregate.sh").read_text(encoding="utf-8")
    for needle in ("audit_truth_labels.py", "--truth-label-audit", "--rank-robustness"):
        assert needle in stage6, needle
    print("stage 2 and stage 6 hooks present, and the draft never targets truth_amr.tsv -> PASS")

    # Parity: every optional input the report accepts is passed by stage 6, except the ones
    # that are genuinely produced elsewhere or per run (listed with the reason).
    report = (ROOT / "python" / "build_html_report.py").read_text(encoding="utf-8")
    accepted = set(re.findall(r'ap\.add_argument\("--([a-z-]+)"', report))
    not_from_stage6 = {"out", "project-root", "data-dir", "scores", "tool-status", "sample-sheet",
                       "leaderboard", "manifest", "comparisons", "score-failures", "recommendations",
                       "recommendation-validation", "cohort-qc-flags"}   # core inputs, asserted by stage 6 itself
    missing = sorted(a for a in accepted if f"--{a}" not in stage6)
    assert not missing, f"report inputs stage 6 never passes: {missing}"
    print("every report input is passed by stage 6 -> PASS")

    # Every standalone analysis is reachable through one CLI entry point and its script exists.
    import importlib
    sys.path.insert(0, str(ROOT))
    cli_module = importlib.import_module("plasbench.cli")
    for name, (script, _summary) in cli_module.ANALYSES.items():
        assert (ROOT / "python" / script).is_file(), (name, script)
    listing = subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), "analysis", "--list"],
                             cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True)
    assert listing.returncode == 0 and "stratify-recovery" in listing.stdout, listing.stderr
    helped = subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), "analysis",
                             "stratify-recovery", "--help"], cwd=ROOT,
                            env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True)
    assert helped.returncode == 0 and "--results-dir" in helped.stdout, helped.stderr
    print("plasbench analysis lists and runs the standalone scripts -> PASS")

    env = {**os.environ, "PYTHONPATH": str(ROOT)}

    def cli(*args):
        return subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), *args],
                              cwd=ROOT, env=env, capture_output=True, text=True)

    with tempfile.TemporaryDirectory() as d:
        sample = Path(d) / "data" / "s1"
        sample.mkdir(parents=True)
        (sample / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\np1\tPLASMID\t1000\nchr\tCHROMOSOME\t5000\n")
        (sample / "truth_features.tsv").write_text(
            "sequence_id\tstart\tend\tfeature_type\tlabel\tsource\tversion\n"
            "p1\t10\t200\tamr\tblaCTX-M-15\tamrfinderplus\t4.0.3\n")
        draft = sample / "truth_amr.draft.tsv"
        result = cli("derive-amr-truth", "--features", str(sample / "truth_features.tsv"),
                     "--truth", str(sample / "truth.tsv"), "--out", str(draft))
        assert result.returncode == 0, result.stderr
        assert draft.is_file() and "auto_derived" in draft.read_text()
        refused = cli("derive-amr-truth", "--features", str(sample / "truth_features.tsv"),
                      "--truth", str(sample / "truth.tsv"), "--out", str(sample / "truth_amr.tsv"))
        assert refused.returncode != 0 and not (sample / "truth_amr.tsv").exists()
        print("plasbench derive-amr-truth writes a draft and refuses truth_amr.tsv -> PASS")

        audit = Path(d) / "audit.tsv"
        result = cli("audit-truth-labels", "--data-dir", str(Path(d) / "data"), "--out", str(audit))
        assert result.returncode == 0, result.stderr
        assert "not_evaluated" in audit.read_text(), "no provenance file: nothing may be called consistent"
        print("plasbench audit-truth-labels runs and does not over-claim -> PASS")
    print("ALL SCRIPT WIRING TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
