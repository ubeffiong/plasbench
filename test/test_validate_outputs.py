#!/usr/bin/env python3
"""validate_outputs.py accepts a possible result table, refuses impossible numbers, and the shipped results pass it."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import validate_outputs as vo  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


GOOD = {"sample": "s1", "tool": "t", "analysis_track": "short_read", "true_plasmid_bp": "1000", "TP_bp": "800", "FP_bp": "200", "FN_bp": "200",
        "precision": "0.8000", "recall": "0.8000", "f1": "0.8000", "mapped_pred_bp": "1000", "true_plasmid_count": "2",
        "recovered_plasmid_count": "1", "f1_resolved_lower": "0.7", "f1_resolved_upper": "0.9", "f1_resolved_strict": "0.6"}


def errors(rows, **kwargs):
    return [f for f in vo.check_scores(rows, **kwargs) if f["severity"] == "error"]


check("a consistent row passes", errors([GOOD]) == [], errors([GOOD]))
for label, change in (("a ratio above 1", {"precision": "1.2"}), ("a negative count", {"FP_bp": "-1"}), ("TP + FN not the truth", {"FN_bp": "10"}),
                      ("F1 outside precision and recall", {"f1": "0.99"}), ("precision not TP/(TP+FP)", {"precision": "0.5", "f1": "0.6"}),
                      ("more plasmids recovered than exist", {"recovered_plasmid_count": "3"}), ("bounds out of order", {"f1_resolved_lower": "0.95"}),
                      ("strict above the lower bound", {"f1_resolved_strict": "0.75"})):
    check(f"refused: {label}", errors([dict(GOOD, **change)]))
check("refused: duplicated run", errors([GOOD, GOOD]))
check("refused: missing columns", errors([{"sample": "s1"}]))
check("blank values are not errors", errors([dict(GOOD, f1_resolved_lower="", precision="", f1="")]) == [])
warn = vo.check_scores([GOOD], genome_bp={"s1": 500})
check("a prediction larger than the genome is a warning, not an error", [f["severity"] for f in warn] == ["warning"], warn)
status = [{"sample": "s1", "tool": "t", "status": "failed"}]
check("a score for a failed run is refused", vo.check_status(status, [GOOD]))
check("an unknown status is refused", vo.check_status([{"sample": "s1", "tool": "t", "status": "ok?"}], []))
board = [{"rank": "1", "analysis_track": "a", "task": "b", "tool": "x"}, {"rank": "1", "analysis_track": "a", "task": "b", "tool": "y"}]
check("duplicate ranks are refused", vo.check_leaderboard(board))
for label, change in (("recall not TP/(TP+FN)", {"recall": "0.5", "f1": "0.6154"}), ("F1 not the harmonic mean", {"precision": "0.9", "recall": "0.8", "TP_bp": "800", "FP_bp": "88.889", "f1": "0.86"}),
                      ("a fraction column above 1", {"contamination_fraction": "1.4"}), ("an unlisted *_share column above 1", {"plasmid_share": "2"}),
                      ("an unlisted *_recall column below 0", {"cluster_recall": "-0.2"}), ("MCC above 1", {"mcc": "1.3"}),
                      ("a blank required count", {"FP_bp": ""}), ("a fractional count", {"TP_bp": "800.5"})):
    check(f"refused: {label}", errors([dict(GOOD, **change)]))
check("MCC of -1 is allowed", errors([dict(GOOD, mcc="-0.5")]) == [])

import tempfile  # noqa: E402
import report_surfaces  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    check("no banner without a validation file", report_surfaces.invalid_output_banner(tmp) == "")
    vo.run_inputs.write_table(str(Path(tmp) / "benchmark.output_validation.tsv"), vo.FIELDS,
                              [{"severity": "warning", "table": "w.tsv", "check": "x", "detail": "d"},
                               {"severity": "error", "table": "scores.tsv", "sample": "s1", "tool": "t", "check": "range", "detail": "<b>f1</b> bad"}])
    banner = report_surfaces.invalid_output_banner(tmp)
    check("the banner names the invalid file and escapes details", "scores.tsv" in banner and "w.tsv" not in banner and "<b>" not in banner, banner)
    page = report_surfaces.inject("<html><body><h1>x</h1></body></html>", tmp)
    check("inject puts the banner first in the body", page.index("invalid-output-banner") < page.index("<h1>"), page)
    vo.run_inputs.write_table(str(Path(tmp) / "benchmark.output_validation.tsv"), vo.FIELDS, [])
    check("no banner when there are no errors", report_surfaces.invalid_output_banner(tmp) == "")
config = (ROOT / "config" / "config.sh").read_text(encoding="utf-8")
check("stage 6 fails on invalid output by default", 'PLASBENCH_FAIL_ON_INVALID_OUTPUT:-1}"' in config)
agg = (ROOT / "scripts" / "06_aggregate.sh").read_text(encoding="utf-8")
check("06_aggregate.sh defaults to stopping and honours the 0 override", '${PLASBENCH_FAIL_ON_INVALID_OUTPUT:-1}" != "0"' in agg)

for folder in ("results_real_cohort1", "results_audit"):
    if (ROOT / folder / "scores.tsv").is_file():
        found = [f for f in vo.check_scores(vo.run_inputs.read_table(str(ROOT / folder / "scores.tsv"))) if f["severity"] == "error"]
        check(f"the shipped {folder} scores are internally possible", not found, found[:3])

# the suite runs with the stage-6 stop switched off (many tests use small synthetic tables), so the default is exercised here on real pipeline output:
# the offline demo (built by test/run_demo.sh, which the shards run before a test that names results_demo) must pass the strict validation.
demo = ROOT / "results_demo"
if (demo / "scores.tsv").is_file():
    import subprocess
    done = subprocess.run([sys.executable, str(ROOT / "python" / "validate_outputs.py"), "--results-dir", str(demo), "--out-prefix", str(Path(tempfile.mkdtemp()) / "benchmark")], capture_output=True, text=True)
    check("the offline demo results pass the strict output validation", done.returncode == 0, (done.stdout + done.stderr)[-400:])
else:
    print("  n/a   results_demo is not built here")

if FAILURES:
    print("OUTPUT VALIDATION TESTS FAILED")
    sys.exit(1)
print("ALL OUTPUT VALIDATION TESTS PASSED")
