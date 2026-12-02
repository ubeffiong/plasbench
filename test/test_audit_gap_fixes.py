#!/usr/bin/env python3
"""Gaps the audit of 17 November 2026 (audit/ISSUE_REGISTER.tsv) listed as open, closed in code, each with a case that fails on the earlier code.

  MA-016  the 'High F1, missed plasmids' finding fired for a recall of 0.9 or less but never for exactly 0 (`value or 1` read 0.0 as 1.0)
  MA-025  the reference evidence audit read HEADLINE_REFERENCE_INDEPENDENCE alone, split on commas, so 'any' matched nothing; the leaderboard and the post-hoc
          analyses (run_inputs) read the setting differently from each other. One reading now (headline_design.independence_setting)
  MA-048  the command line read only PLASBENCH_DATA_DIR from config/local.env while the stage scripts and the Settings page use DATA_DIR; the window had a third order
  MA-049  a commit in a runs (study) repository added the program safety block to its .gitignore (the default kind)
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))
FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


# ---- MA-016 --------------------------------------------------------------------------------------------------------------------------------
import build_html_report as report  # noqa: E402


def finding_labels(recall, f1="0.95"):
    rows = [{"tool": "t1", "mean_f1": f1, "mean_plasmid_recall": recall, "ranking_metric_value": f1}]
    return [f["label"] for f in report.guided_findings(rows, [], [], {})]


check("MA-016: a recall of exactly 0 with a high F1 raises the missed-plasmids finding", "High F1, missed plasmids" in finding_labels("0"), finding_labels("0"))
check("MA-016: a recall of 0.5 still does", "High F1, missed plasmids" in finding_labels("0.5"))
check("MA-016: a recall of 0.95 does not, and a missing recall is not treated as zero",
      "High F1, missed plasmids" not in finding_labels("0.95") and "High F1, missed plasmids" not in finding_labels(""))

# ---- MA-025 --------------------------------------------------------------------------------------------------------------------------------
import aggregate_results  # noqa: E402
import headline_design as hd  # noqa: E402
import reference_evidence_audit as audit  # noqa: E402
import run_inputs  # noqa: E402

check("MA-025: 'any' in the older setting accepts every class, whatever the list says", hd.independence_setting("independent", "any") == ",".join(hd.INDEPENDENCE))
check("MA-025: otherwise the list stands, 'independent' leaves it in force, and nothing set gives the primary class",
      hd.independence_setting("independent,partially_independent", "independent") == "independent,partially_independent" and hd.independence_setting(None, None) == "independent")
provenance = [{"sample": "s1", "reference_tier": "2", "reference_quality": "x", "evaluation_independence": "dependent"},
              {"sample": "s2", "reference_tier": "1", "reference_quality": "x", "evaluation_independence": "independent"}]
strict = {r["sample"]: r["headline_eligible"] for r in audit.audit(provenance, [], [], 2, hd.Design.parse_independence(hd.independence_setting("independent", "")))}
loose = {r["sample"]: r["headline_eligible"] for r in audit.audit(provenance, [], [], 2, hd.Design.parse_independence(hd.independence_setting("independent", "any")))}
check("MA-025: the audit's eligibility follows the same reading (a dependent reference counts only under 'any')", strict == {"s1": "no", "s2": "yes"} and loose == {"s1": "yes", "s2": "yes"}, (strict, loose))
with tempfile.TemporaryDirectory() as tmp:
    results = Path(tmp)
    (results / "benchmark.truth_provenance.tsv").write_text("sample\treference_tier\treference_quality\tevaluation_independence\ns1\t2\tx\tdependent\n", encoding="utf-8")
    out = results / "audit.tsv"
    code = audit.main(["--results-dir", str(results), "--reference-independence", "any", "--out", str(out)])
    rows = out.read_text(encoding="utf-8").splitlines()
    header = rows[0].split("\t")
    eligible = rows[1].split("\t")[header.index("headline_eligible")]
    check("MA-025: python reference_evidence_audit.py --reference-independence any no longer matches nothing", code in (0, None) and eligible == "yes", (code, eligible))
parser_defaults = []
for flag in ("--headline-reference-independence",):
    import argparse
    p = argparse.ArgumentParser()
    run_inputs.add_arguments(p)
    parser_defaults.append(flag in p.format_help())
check("MA-025: the post-hoc analyses (run_inputs) accept the older setting the leaderboard accepts", all(parser_defaults))
check("MA-025: aggregate_results reads the setting through the shared function",
      "hd.independence_setting(args.headline_independence, args.headline_reference_independence)" in (ROOT / "python" / "aggregate_results.py").read_text(encoding="utf-8"))
stage = (ROOT / "scripts" / "06_aggregate.sh").read_text(encoding="utf-8")
check("MA-025: stage 6 gives the audit both settings", '--independence "${HEADLINE_INDEPENDENCE:-independent}" --reference-independence "${HEADLINE_REFERENCE_INDEPENDENCE:-}"' in stage)

# ---- MA-048 --------------------------------------------------------------------------------------------------------------------------------
from plasbench import cli, roots  # noqa: E402

saved = {k: os.environ.pop(k, None) for k in ("DATA_DIR", "PLASBENCH_DATA_DIR")}
try:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp.replace(chr(92), "/"))
        (root / "config").mkdir()
        env_file = root / "config" / "local.env"
        env_file.write_text("# written by the Settings page\nexport DATA_DIR=" + (root / "from_data_dir").as_posix() + "\n", encoding="utf-8")
        check("MA-048: the command line honours DATA_DIR in config/local.env", cli.configured_data_dir(root) == root / "from_data_dir", cli.configured_data_dir(root))
        env_file.write_text("export PLASBENCH_DATA_DIR=" + (root / "installer").as_posix() + "\n", encoding="utf-8")
        check("MA-048: and still PLASBENCH_DATA_DIR, which install.sh writes", cli.configured_data_dir(root) == root / "installer")
        env_file.write_text("export PLASBENCH_DATA_DIR=" + (root / "installer").as_posix() + "\nDATA_DIR=" + (root / "chosen").as_posix() + "\n", encoding="utf-8")
        check("MA-048: DATA_DIR wins over PLASBENCH_DATA_DIR, as in config/config.sh", cli.configured_data_dir(root) == root / "chosen")
        os.environ["PLASBENCH_DATA_DIR"] = str(root / "env_plasbench")
        os.environ["DATA_DIR"] = str(root / "env_data")
        check("MA-048: the environment comes before the file", cli.configured_data_dir(root) == root / "env_data")
        check("MA-048: the window and the command line share one order (roots.data_dir_value)",
              roots.data_dir_value({"PLASBENCH_DATA_DIR": "a"}, {"DATA_DIR": "b"}) == "a" and roots.data_dir_value({}, {"PLASBENCH_DATA_DIR": "a", "DATA_DIR": "b"}) == "b"
              and roots.data_dir_value({}, {}) == "")
    webui_source = (ROOT / "plasbench" / "webui.py").read_text(encoding="utf-8")
    check("MA-048: the window's data folder comes from the same function", "_roots.data_dir_value(os.environ, self.local_env())" in webui_source)
finally:
    for k, v in saved.items():
        os.environ.pop(k, None)
        if v is not None:
            os.environ[k] = v

# ---- MA-049 --------------------------------------------------------------------------------------------------------------------------------
from plasbench import gitops  # noqa: E402

if subprocess.run(["git", "--version"], capture_output=True).returncode == 0:
    with tempfile.TemporaryDirectory() as tmp:
        study = Path(tmp) / "study"
        study.mkdir()
        gitops.init(study, "main", False, kind="runs")
        gitops.run(study, "config", "user.name", "T")
        gitops.run(study, "config", "user.email", "t@example.org")
        before = (study / ".gitignore").read_text(encoding="utf-8")
        (study / "results.tsv").write_text("a\tb\n", encoding="utf-8")
        gitops.stage(study, None)
        gitops.commit(study, "first run")
        after = (study / ".gitignore").read_text(encoding="utf-8")
        check("MA-049: a runs repository keeps its runs block through a commit", gitops.RUNS_MARKER in after, after)
        check("MA-049: and does not gain the program safety block", gitops.SAFE_MARKER not in after, after)
        check("MA-049: its .gitignore is unchanged by the commit", before == after)
        check("MA-049: repo_kind still says runs", gitops.repo_kind(study) == "runs")
else:
    print("  n/a   git is not installed here")

if FAILURES:
    print("AUDIT GAP FIX TESTS FAILED")
    sys.exit(1)
print("ALL AUDIT GAP FIX TESTS PASSED")
