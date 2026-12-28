#!/usr/bin/env python3
"""metric_axioms.py: the harness finds a violation when a metric has one, and PlasBench's metrics keep the documented findings."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import metric_axioms as ax  # noqa: E402


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    def verdicts(rows):
        return {(r["axiom"], r["metric"]): r["result"] for r in rows}

    # --- the building blocks
    chunks = [("P1", "a"), ("P1", "a"), ("P2", "b"), ("CHROMOSOME", "b"), ("P2", None)]
    overlaps, plasmids, chromosome, bins = ax.build(chunks)
    check("a configuration becomes the contingency the scorer reads",
          overlaps == {("a", "P1"): 20, ("b", "P2"): 10} and plasmids == {"P1": 20, "P2": 20} and chromosome == {"b": 10} and bins == {"a", "b"})
    check("a perfect answer scores 1 / 0 / 1 on the three metrics", ax.nmi(ax.perfect_of(chunks)) == 1.0 and ax.neg_vi(ax.perfect_of(chunks)) == 0.0 and ax.ari(ax.perfect_of(chunks)) == 1.0)
    check("pure bins are found", ax.pure_bins([("P1", "a"), ("P1", "a"), ("P2", "b"), ("P3", "b")]) == {"a": "P1"})

    # --- the harness catches a metric that breaks a property
    assigned = lambda c: sum(b is not None for t, b in c if t != "CHROMOSOME") / max(1, sum(t != "CHROMOSOME" for t, _ in c))  # noqa: E731
    bin_count = lambda c: -len({b for _, b in c if b is not None})  # noqa: E731
    by_name = lambda c: sum(b is not None and b.startswith("B") for _, b in c) / len(c)  # noqa: E731
    constant = lambda c: 0.5  # noqa: E731
    dummies = {"assigned_share": assigned, "bin_count": bin_count, "by_name": by_name, "constant": constant}
    result = verdicts(ax.evaluate(trials=300, seed=2, metrics=dummies))
    check("a metric that ignores grouping does not lower the score when two clean bins of different plasmids merge", result[("homogeneity", "assigned_share")] == "violated")
    check("a metric that only counts bins is caught by homogeneity too", result[("homogeneity", "bin_count")] == "violated")
    check("fewer bins is rewarded by completeness, so the bin-count metric keeps that property", result[("completeness", "bin_count")] == "satisfied")
    check("a metric that reads bin names is caught by label invariance", result[("label_invariance", "by_name")] == "violated")
    check("a constant metric is caught: the perfect answer does not attain the maximum", result[("perfect_is_best", "constant")] == "violated")
    check("a metric that ignores unassigned bases is caught", result[("unassigned_costs", "bin_count")] in ("violated", "satisfied") and result[("unassigned_costs", "constant")] == "violated")

    # --- the counterexample is reported and reproducible
    first = ax.evaluate(trials=100, seed=5, metrics={"assigned_share": assigned})
    again = ax.evaluate(trials=100, seed=5, metrics={"assigned_share": assigned})
    bad = [r for r in first if r["result"] == "violated"]
    check("a violated property carries a counterexample", bad and all(r["counterexample"] for r in bad))
    check("the same seed gives the same table", first == again)

    # --- the documented findings for PlasBench's own metrics (docs/METRIC_AXIOMS.md)
    real = verdicts(ax.evaluate(trials=1500, seed=1))
    names = [m for m in ax.METRICS]
    expected = {"rag_bag": "violated"}
    for axiom, _description, _trial in ax.AXIOMS:
        for metric in names:
            want = expected.get(axiom, "satisfied")
            check(f"{axiom} / {metric} is {want}", real[(axiom, metric)] == want)

    print("ALL METRIC AXIOM CHECKS PASSED" if ok else "METRIC AXIOM CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
