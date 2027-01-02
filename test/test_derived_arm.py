#!/usr/bin/env python3
"""derived_arm.py: the fused methods are taken out of scores.tsv, and shown beside their parents without a rank or a test.

The guarantee tested here is the one the design rests on: with a derived arm in the run, scores.tsv holds exactly the rows (and bytes) it would hold without it."""
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import derived_arm as da  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


HEADER = "sample\ttool\tanalysis_track\tf1\tlw_bin_f1\n"


def scores_text(rows):
    return HEADER + "".join(f"{s}\t{t}\tshort_read\t{f}\t{b}\n" for s, t, f, b in rows)


REAL = [("S1", "mob_recon", "0.80", "0.70"), ("S1", "platon", "0.60", ""), ("S1", "baseline_coverage", "0.30", ""), ("S2", "mob_recon", "0.50", "0.40"),
        ("S2", "platon", "0.70", ""), ("S2", "baseline_coverage", "0.20", "")]
DERIVED = [("S1", "consensus_k", "0.90", "0.85"), ("S2", "consensus_k", "0.65", "0.30")]


def main():
    print("the registry names the derived arms")
    check("every consensus_* method is a derived arm, and nothing else is", da.derived_tools() == {"consensus_k", "consensus_k_rules", "consensus_mob_gplas2"}, da.derived_tools())

    print("split")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        without = root / "without" / "scores.tsv"
        without.parent.mkdir()
        with open(without, "w", encoding="utf-8", newline="\n") as _fh:
            _fh.write(scores_text(REAL))
        withd = root / "with" / "scores.tsv"
        withd.parent.mkdir()
        mixed = REAL[:3] + DERIVED[:1] + REAL[3:] + DERIVED[1:]
        with open(withd, "w", encoding="utf-8", newline="\n") as _fh:
            _fh.write(scores_text(mixed))
        kept, taken = da.split(str(withd), str(withd.parent / "scores.derived.tsv"))
        check("scores.tsv is byte-identical to the run without the derived arm", withd.read_bytes() == without.read_bytes(), (kept, taken))
        check("the derived rows are in scores.derived.tsv with the same header", (withd.parent / "scores.derived.tsv").read_text(encoding="utf-8").startswith(HEADER) and taken == 2)
        kept, taken = da.split(str(withd), str(withd.parent / "scores.derived.tsv"))
        check("a second split changes nothing and removes the stale derived file (a run that scored none leaves none)", taken == 0 and not (withd.parent / "scores.derived.tsv").exists() and withd.read_bytes() == without.read_bytes())

    print("summarise")
    with tempfile.TemporaryDirectory() as tmp:
        results = Path(tmp)
        with open((results / "scores.tsv"), "w", encoding="utf-8", newline="\n") as _fh:
            _fh.write(scores_text(REAL))
        with open((results / "scores.derived.tsv"), "w", encoding="utf-8", newline="\n") as _fh:
            _fh.write(scores_text(DERIVED))
        for sample in ("S1", "S2"):
            (results / sample).mkdir()
            (results / sample / "pred_consensus_k.consensus_info.json").write_text(json.dumps({"tools_read": ["mob_recon", "platon", "baseline_coverage"]}), encoding="utf-8")
        rows = da.summarise(str(results), str(results / "benchmark"))
        by = {(r["metric"], r["comparison"], r["comparator"]): r for r in rows}
        check("a row per metric and comparison", ("f1", "parent", "mob_recon") in by and ("f1", "best_parent_per_isolate_oracle", "") in by and ("f1", "best_baseline", "") in by, list(by)[:6])
        r = by[("f1", "parent", "mob_recon")]
        check("against a parent: mean difference over the paired isolates, with wins and losses", str(r["n_paired"]) == "2" and abs(float(r["mean_difference"]) - 0.125) < 1e-9 and str(r["wins"]) == "2" and str(r["losses"]) == "0", r)
        r = by[("f1", "parent", "platon")]
        check("one win and one loss against the other parent are counted as such", str(r["wins"]) == "1" and str(r["losses"]) == "1", r)
        r = by[("f1", "best_parent_per_isolate_oracle", "")]
        check("the oracle is labelled as one", "oracle" in r["note"] and str(r["n_paired"]) == "2", r)
        check("a baseline is not a parent", ("f1", "parent", "baseline_coverage") not in by)
        r = by[("lw_bin_f1", "parent", "platon")]
        check("a metric a parent has no value for has no pair, and says so", str(r["n_paired"]) == "0" and r["mean_difference"] == "" and "no isolate was scored for both" in r["note"], r)
        check("two isolates are marked exploratory", all(x["exploratory"] == "yes" for x in rows))
        check("there is no rank or test column", not {"rank", "p_value", "significant"} & set(da.FIELDS))
        with open(results / "benchmark.derived_arm.tsv", newline="", encoding="utf-8") as handle:
            check("the table is written with its contract header", next(csv.reader(handle, delimiter="\t")) == da.FIELDS)
        (results / "scores.derived.tsv").unlink()
        check("no derived scores: an empty table with a header, not a stale one", da.summarise(str(results), str(results / "benchmark")) == [] and (results / "benchmark.derived_arm.tsv").read_text(encoding="utf-8").startswith("derived_tool"))

    print("the command line")
    with tempfile.TemporaryDirectory() as tmp:
        scores = Path(tmp) / "scores.tsv"
        with open(scores, "w", encoding="utf-8", newline="\n") as _fh:
            _fh.write(scores_text(REAL + DERIVED))
        rc = subprocess.run([sys.executable, str(ROOT / "python" / "derived_arm.py"), "split", "--scores", str(scores), "--derived-out", str(Path(tmp) / "scores.derived.tsv")], capture_output=True, text=True)
        check("split runs and reports what it moved", rc.returncode == 0 and "moved" in rc.stdout and "consensus_k" not in scores.read_text(encoding="utf-8"), rc.stdout + rc.stderr)

    print("the wiring")
    stage5 = (ROOT / "scripts" / "05_score.sh").read_text(encoding="utf-8")
    check("stage 5 splits after every per-tool merge, so the derived rows carry their details", stage5.index("derived_arm.py\" split") > stage5.index("bin_agreement.py\" merge"))
    check("stage 5 scores a derived arm listed as completed in its own status file", "tool_status.derived.tsv" in stage5)
    stage6 = (ROOT / "scripts" / "06_aggregate.sh").read_text(encoding="utf-8")
    check("stage 6 summarises it only when derived scores exist", "job_derived_arm" in stage6 and "scores.derived.tsv" in stage6)
    lib = (ROOT / "scripts" / "lib.sh").read_text(encoding="utf-8")
    tools_line = next(l for l in lib.splitlines() if l.startswith("PLASBENCH_TOOLS=("))
    check("the derived arms are not in PLASBENCH_TOOLS, so tool_status.tsv never lists them", "consensus_" not in tools_line and "PLASBENCH_DERIVED_TOOLS=(consensus_k consensus_k_rules consensus_mob_gplas2)" in lib)

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED")
        for f in FAILURES:
            print(" -", f)
        sys.exit(1)
    print("ALL DERIVED ARM TESTS PASSED")


if __name__ == "__main__":
    main()
