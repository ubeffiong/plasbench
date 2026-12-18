#!/usr/bin/env python3
"""PB-007 and PB-049: a failed run counts as zero in the recommendation and its validation, and each task is judged on its own tools."""
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

PY = Path(__file__).resolve().parents[1] / "python"
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


def write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    return str(path)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def run(script, *args):
    done = subprocess.run([sys.executable, str(PY / script), *args], capture_output=True, text=True)
    if done.returncode:
        print(done.stdout, done.stderr)
    return done.returncode


SAMPLES = [f"s{i}" for i in range(1, 9)]
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    sheet = write(folder / "samples.tsv", ["sample_id", "organism", "source_study"],
                  [[s, "E. coli", "study_a" if i < 4 else "study_b"] for i, s in enumerate(SAMPLES)])
    # The real registry's columns, with the three tools of this test in them.
    real = (PY.parent / "config" / "tool_capabilities.tsv").read_text(encoding="utf-8").splitlines()
    header = next(line for line in real if line.startswith("tool\t")).split("\t")
    template = next(line for line in real if line.startswith("mob_recon\t")).split("\t")

    def entry(name, task):
        row = dict(zip(header, template))
        row.update({"tool": name, "evaluation_task": task, "binning_capable": "no" if task == "classification" else "yes"})
        return [row[c] for c in header]

    registry = write(folder / "capabilities.tsv", header, [entry("fragile", "binning_reconstruction"), entry("steady", "binning_reconstruction"),
                                                          entry("caller", "classification")])
    columns = ["sample", "tool", "precision", "recall", "f1", "plasmid_recall", "true_plasmid_bp", "true_plasmid_count", "analysis_track"]
    scores = []
    for i, s in enumerate(SAMPLES):
        if i % 2 == 0:      # fragile completes half of the isolates, very well
            scores.append([s, "fragile", "0.95", "0.95", "0.95", "1", "50000", "2", "short_read"])
        scores.append([s, "steady", "0.70", "0.70", "0.70", "1", "50000", "2", "short_read"])
        scores.append([s, "caller", "0.99", "0.99", "0.99", "1", "50000", "2", "short_read"])
    scores_path = write(folder / "scores.tsv", columns, scores)
    status = [[s, "fragile", "completed" if i % 2 == 0 else "failed", "exit code 1"] for i, s in enumerate(SAMPLES)]
    status += [[s, t, "completed", ""] for s in SAMPLES for t in ("steady", "caller")]
    status_path = write(folder / "tool_status.tsv", ["sample", "tool", "status", "reason"], status)

    validation = folder / "validation.tsv"
    check("validation runs", run("validate_recommendations.py", "--scores", scores_path, "--samples", sheet, "--tool-status", status_path,
                                 "--capabilities", registry, "--out", str(validation), "--min-train-samples", "2") == 0)
    overall = [r for r in read(validation) if r["scope"] == "overall"]
    chosen = {(r.get("task"), r["held_out_study"]): r for r in overall}
    check("validation chooses within each task", sorted({k[0] for k in chosen}) == ["binning_reconstruction", "classification"], sorted(chosen))
    binning = [r for (task, _), r in chosen.items() if task == "binning_reconstruction"]
    check("a failing tool does not win the training folds", [r["selected_method_from_training"] for r in binning] == ["steady", "steady"],
          [r["selected_method_from_training"] for r in binning])

    out = folder / "benchmark"
    check("recommendation runs", run("select_operational_method.py", "--scores", scores_path, "--sample-sheet", sheet, "--results-dir", str(folder),
                                     "--tool-status", status_path, "--capabilities", registry, "--out-prefix", str(out),
                                     "--recommendation-validation", str(validation), "--min-samples", "2", "--min-coverage", "0.5") == 0)
    table = {r["tool"]: r for r in read(f"{out}.recommendations.tsv") if r["scope"] == "overall"}
    check("a failed run counts as F1 0", table["fragile"]["mean_f1"] == "0.4750", table["fragile"]["mean_f1"])
    check("and as recall and plasmid recall 0", (table["fragile"]["mean_recall"], table["fragile"]["mean_plasmid_recall"]) == ("0.4750", "0.5000"),
          (table["fragile"]["mean_recall"], table["fragile"]["mean_plasmid_recall"]))
    check("precision is not invented for a run that predicted nothing", table["fragile"]["mean_precision"] == "0.9500", table["fragile"]["mean_precision"])
    check("what counts towards eligibility is unchanged", (table["fragile"]["n_scored"], table["fragile"]["coverage"]) == ("4", "0.5000"),
          (table["fragile"]["n_scored"], table["fragile"]["coverage"]))
    check("the steady tool is recommended", table["steady"]["recommendation"] == "primary", table["steady"])
    report = json.loads((folder / "selected_candidates" / "s2" / "s2.selection_report.json").read_text(encoding="utf-8"))
    check("a failed run is never offered as a candidate", "fragile" != report["selected_tool"]
          and all(r["tool"] != "fragile" for r in report["rejected_candidates"]), report["rejected_candidates"])

    check("recommender evaluation runs", run("evaluate_recommender.py", "--scores", scores_path, "--samples", sheet, "--tool-status", status_path,
                                             "--capabilities", registry, "--out-prefix", str(out), "--min-train-samples", "2") == 0)
    verdict = json.loads(Path(f"{out}.recommender_verdict.json").read_text(encoding="utf-8"))
    regret = read(f"{out}.recommender_regret.tsv")
    check("the recommender is evaluated on the recommended task", verdict.get("task") == "binning_reconstruction", verdict.get("task"))
    check("so a classifier is never its best tool", not any("caller" in r.values() for r in regret), regret[:1])

sys.exit(1 if failures else 0)
