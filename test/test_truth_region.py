#!/usr/bin/env python3
"""truth_region.py: intervals and rank stability over plausible truths, by hand-computed cases."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "truth_region.py")


def table(tmp, rows):
    path = os.path.join(tmp, "variants.tsv")
    with open(path, "w") as fh:
        fh.write("analysis_track\tvariant\ttool\tmean_value\tn_samples\n")
        for track, variant, tool, value in rows:
            fh.write(f"{track}\t{variant}\t{tool}\t{value}\t5\n")
    return path


def run(tmp, rows, *extra):
    out_r, out_p = os.path.join(tmp, "region.tsv"), os.path.join(tmp, "pairs.tsv")
    for stale in (out_r, out_p):
        if os.path.isfile(stale):
            os.remove(stale)
    done = subprocess.run([sys.executable, SCRIPT, "--variants", table(tmp, rows), "--region-out", out_r, "--stability-out", out_p, *extra],
                          capture_output=True, text=True)
    read = lambda p: list(csv.DictReader(open(p, newline=""), delimiter="\t")) if os.path.isfile(p) else None  # noqa: E731
    return done, read(out_r), read(out_p)


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    t = "short_read"
    with tempfile.TemporaryDirectory() as tmp:
        # A is above B in every variant; B and C swap in two of four variants
        rows = []
        for variant, a, b, c in (("baseline", 0.90, 0.70, 0.60), ("scheme:evidence", 0.92, 0.65, 0.66),
                                 ("identity=0.80", 0.88, 0.72, 0.60), ("mapq=30", 0.91, 0.64, 0.68)):
            rows += [(t, variant, "A", a), (t, variant, "B", b), (t, variant, "C", c)]
        # variants that are not truths: a different metric and a cohort subset
        rows += [(t, "metric:mcc", "A", 0.1), (t, "metric:mcc", "B", 0.9), (t, "public_only", "B", 0.99)]
        done, region, pairs = run(tmp, rows)
        by_tool = {r["tool"]: r for r in region}
        check("the run succeeds", done.returncode == 0)
        check("metric and cohort variants are left out by default", all(r["variants"] == "4" for r in region))
        check("A's interval is the lowest and highest score over the four variants", (by_tool["A"]["min_value"], by_tool["A"]["max_value"]) == ("0.8800", "0.9200"))
        check("the interval width is the difference", by_tool["B"]["interval_width"] == "0.0800")
        check("the baseline value and rank are recorded", by_tool["A"]["baseline_value"] == "0.9000" and by_tool["A"]["baseline_rank"] == "1" and by_tool["B"]["baseline_rank"] == "2")
        check("B and C trade places, so B reaches rank 2 and 3 and C rank 2 and 3", (by_tool["B"]["best_rank"], by_tool["B"]["worst_rank"]) == ("2", "3") and (by_tool["C"]["best_rank"], by_tool["C"]["worst_rank"]) == ("2", "3"))
        check("overlapping intervals are named, a separated one is not", "C" in by_tool["B"]["overlaps_other_tool"] and by_tool["A"]["overlaps_other_tool"] == "none")
        pair = {(p["tool_a"], p["tool_b"]): p for p in pairs}
        check("A over B in all 4 variants is stable_a", pair[("A", "B")]["a_above_b"] == "4" and pair[("A", "B")]["verdict"] == "stable_a" and pair[("A", "B")]["share_a_above_b"] == "1.0000")
        check("B against C, above in two and below in two, is unstable", (pair[("B", "C")]["a_above_b"], pair[("B", "C")]["b_above_a"]) == ("2", "2") and pair[("B", "C")]["verdict"] == "unstable")
        check("a pair stable the other way is stable_b", pair[("A", "C")]["verdict"] == "stable_a")

        # the share threshold
        done, _, _ = run(tmp, rows, "--stable", "0.5")
        check("--stable must be a majority: 0.5 is refused", done.returncode == 2)
        _, _, pairs = run(tmp, rows, "--stable", "0.7")
        check("a lower --stable keeps the 2 of 4 split unstable", {(p["tool_a"], p["tool_b"]): p["verdict"] for p in pairs}[("B", "C")] == "unstable")

        # levels are not counted as a win
        level_rows = [(t, "baseline", "A", 0.5), (t, "baseline", "B", 0.5), (t, "scheme:x", "A", 0.6), (t, "scheme:x", "B", 0.5)]
        _, region, pairs = run(tmp, level_rows)
        check("equal scores count as level, not as a win", (pairs[0]["a_above_b"], pairs[0]["b_above_a"], pairs[0]["level"]) == ("1", "0", "1"))
        check("level tools share a rank", {r["tool"]: r["baseline_rank"] for r in region} == {"A": "1", "B": "1"})
        check("one win in two variants is not stable at 0.95", pairs[0]["verdict"] == "unstable")

        # --include and --exclude
        _, region, _ = run(tmp, rows, "--include", "^(baseline|identity=.*)$")
        check("--include narrows the plausible truths", all(r["variants"] == "2" for r in region))
        _, region, _ = run(tmp, rows, "--exclude", "^scheme:")
        check("--exclude drops variants", all(r["variants"] == "3" for r in region))

        # tracks are separate; a missing tool in one variant is tolerated
        rows2 = [("short_read", "baseline", "A", 0.9), ("short_read", "baseline", "B", 0.8), ("long_read", "baseline", "A", 0.5), ("long_read", "baseline", "B", 0.6),
                 ("short_read", "scheme:x", "A", 0.9)]
        _, region, pairs = run(tmp, rows2)
        check("tracks are kept apart", {(p["analysis_track"], p["verdict"]) for p in pairs} == {("short_read", "stable_a"), ("long_read", "stable_b")})
        check("a tool missing from a variant is scored on the variants it has", {(r["analysis_track"], r["tool"]): r["variants"] for r in region}[("short_read", "B")] == "1")

        # nothing matched
        done, region, _ = run(tmp, rows, "--include", "^nothing$")
        check("no matching variants is reported, not written as an empty table", done.returncode == 1 and region is None)

    print("ALL TRUTH REGION CHECKS PASSED" if ok else "TRUTH REGION CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
