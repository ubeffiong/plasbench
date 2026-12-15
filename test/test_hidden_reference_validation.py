#!/usr/bin/env python3
"""The hidden-reference gate (python/hidden_reference_validation.py): a real association validates, noise and small cohorts do not, and no truth file is read."""
import builtins
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import hidden_reference_validation as hrv  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


TOOLS = ("t1", "t2", "t3", "t4")
KEY = ("depth_consistency", "max_depth_cv")


def cohort(n, link, same="no", seed=1):
    """n isolates, each its own cluster, four organisms; the metric tracks F1 when `link`, else is noise."""
    rng = random.Random(seed)
    evidence, outcomes, organism = {}, {}, {}
    for i in range(n):
        sample = f"s{i}"
        organism[sample] = ("Ecoli", "Kpneu", "Sent", "Paer")[i % 4]
        f1s = rng.sample(range(1, 100), len(TOOLS))
        evidence[sample] = {KEY: {t: ((f / 100.0 if link else rng.random()), same) for t, f in zip(TOOLS, f1s)}}
        for t, f in zip(TOOLS, f1s):
            outcomes[(sample, t)] = ("short_read", f / 100.0)
    return evidence, outcomes, organism


def status_of(rows, variant="all_tools"):
    return next((r["status"] for r in rows if r["variant"] == variant and (r["category"], r["metric"]) == KEY), None)


def main():
    check("spearman is 1 for a monotone pair, -1 for a reversed one", abs(hrv.spearman([1, 2, 3, 4], [10, 20, 30, 40]) - 1.0) < 1e-9 and abs(hrv.spearman([1, 2, 3, 4], [4, 3, 2, 1]) + 1.0) < 1e-9)
    check("spearman is undefined for fewer than three tools or a constant side", hrv.spearman([1, 2], [1, 2]) is None and hrv.spearman([1, 1, 1], [1, 2, 3]) is None)
    check("the split is fixed by the cluster label alone", hrv.held_out("bioproject:PRJ1") == hrv.held_out("bioproject:PRJ1") and {hrv.held_out(f"c{i}") for i in range(40)} == {True, False})

    evidence, outcomes, organism = cohort(80, link=True)
    rows = hrv.validate(evidence, outcomes, {}, organism, "bin_f1", 3)
    check("a real association is validated", status_of(rows) == "validated", [r for r in rows if r["variant"] == "all_tools"])
    check("and also among the tools that do not use that evidence", status_of(rows, "independent_tools_only") == "validated")
    check("it may then sit beside a tool", hrv.validated_metrics(rows) == [(KEY[0], KEY[1], "short_read")])
    check("per-organism rows are reported", any(r["variant"].startswith("organism:") for r in rows))

    evidence, outcomes, organism = cohort(80, link=True, same="yes")
    rows = hrv.validate(evidence, outcomes, {}, organism, "bin_f1", 3)
    check("a circular metric validates for all tools but has no independent-tool row, so it never sits beside a tool", status_of(rows) == "validated" and status_of(rows, "independent_tools_only") is None
          and hrv.validated_metrics(rows) == [])

    evidence, outcomes, organism = cohort(80, link=False, seed=7)
    rows = hrv.validate(evidence, outcomes, {}, organism, "bin_f1", 3)
    check("noise is not validated", status_of(rows) in ("not_validated", "not_replicated") and hrv.validated_metrics(rows) == [], status_of(rows))

    evidence, outcomes, organism = cohort(12, link=True)
    rows = hrv.validate(evidence, outcomes, {}, organism, "bin_f1", 3)
    check("a small cohort says too few clusters, however strong the association", status_of(rows) == "too_few_clusters", status_of(rows))

    evidence, outcomes, organism = cohort(80, link=True)
    rows = hrv.validate(evidence, outcomes, {}, {s: "Ecoli" for s in organism}, "bin_f1", 3)
    check("one organism says too few species", status_of(rows) == "too_few_species", status_of(rows))

    evidence, outcomes, organism = cohort(80, link=True)
    one_study = {s: "bioproject:PRJ1" for s in organism}
    rows = hrv.validate(evidence, outcomes, one_study, organism, "bin_f1", 3)
    check("isolates of one study are one cluster, however many", status_of(rows) == "too_few_clusters", status_of(rows))

    check("the cohort verdict is never an empty pass", hrv.cohort_status(0, 0, 0, 10) == "no_scores" and hrv.cohort_status(10, 4, 0, 10) == "too_few_clusters"
          and hrv.cohort_status(40, 30, 0, 10) == "no_evidence" and hrv.cohort_status(40, 30, 5, 10) == "evaluated")
    check("no scored isolate gives no rows", hrv.validate({}, {}, {}, {}, "bin_f1", 3) == [])

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "scores.tsv").write_text("sample\ttool\tanalysis_track\tbin_f1\ns1\tt1\tshort_read\t0.5\ns1\tt2\tshort_read\t0.7\n", encoding="utf-8")
        (tmp / "sheet.tsv").write_text("sample_id\torganism\nPLACEHOLDER\n".replace("PLACEHOLDER", "s1\tEcoli"), encoding="utf-8")
        for d in ("results/s1", "data/s1"):
            (tmp / d).mkdir(parents=True)
        (tmp / "results/s1/truth.fasta").write_text(">t\nACGT\n", encoding="utf-8")
        (tmp / "results/s1/truth_contig_labels.tsv").write_text("contig\tlabel\n", encoding="utf-8")
        opened = []
        real_open = builtins.open
        builtins.open = lambda f, *a, **k: (opened.append(str(f)), real_open(f, *a, **k))[1]
        try:
            code = hrv.main(["--scores", str(tmp / "scores.tsv"), "--sample-sheet", str(tmp / "sheet.tsv"), "--results-dir", str(tmp / "results"),
                             "--data-dir", str(tmp / "data"), "--out-prefix", str(tmp / "out")])
        finally:
            builtins.open = real_open
        check("the provenance records the cohort verdict", '"cohort_status": "too_few_clusters"' in (tmp / "out.hidden_reference_validation.provenance.json").read_text(encoding="utf-8"))
        check("the command runs and writes the table and provenance", code == 0 and (tmp / "out.hidden_reference_validation.tsv").is_file()
              and (tmp / "out.hidden_reference_validation.provenance.json").is_file())
        check("no truth file is opened while the evidence is built", not any("truth" in p.lower() for p in opened), [p for p in opened if "truth" in p.lower()])


main()
if FAILURES:
    print("HIDDEN REFERENCE VALIDATION TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL HIDDEN REFERENCE VALIDATION TESTS PASSED")
