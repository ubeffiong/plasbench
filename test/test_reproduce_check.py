#!/usr/bin/env python3
"""reproduce_check.py: identical, tolerance, ignored columns, differences and missing files."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "reproduce_check.py")


def put(folder, name, text):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "w", newline="") as fh:
        fh.write(text)


def run(ref, new, *extra):
    return subprocess.run([sys.executable, SCRIPT, "--reference", ref, "--rebuilt", new, *extra], capture_output=True, text=True)


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    scores = "sample\ttool\tf1\truntime_s\ns1\tx\t0.9000\t10\ns2\tx\t0.8000\t12\n"
    with tempfile.TemporaryDirectory() as tmp:
        ref, new = os.path.join(tmp, "ref"), os.path.join(tmp, "new")
        put(ref, "scores.tsv", scores)
        put(new, "scores.tsv", scores)
        done = run(ref, new)
        check("byte-identical tables reproduce", done.returncode == 0 and "REPRODUCED" in done.stdout and "identical" in done.stdout)

        put(new, "scores.tsv", scores.replace("\t10\n", "\t99\n").replace("\t12\n", "\t3\n"))
        done = run(ref, new)
        check("a different run time is ignored by default", done.returncode == 0 and "equal_within_tolerance" in done.stdout)
        done = run(ref, new, "--ignore-columns", "")
        check("naming no ignored columns makes it a difference, with row and column", done.returncode == 1 and "row 2, column runtime_s" in done.stdout)

        put(new, "scores.tsv", scores.replace("0.9000", "0.9000000000001"))
        check("a difference inside the tolerance passes", run(ref, new).returncode == 0)
        put(new, "scores.tsv", scores.replace("0.9000", "0.9001"))
        done = run(ref, new)
        check("a difference beyond the tolerance is named", done.returncode == 1 and "row 2, column f1: '0.9000' against '0.9001'" in done.stdout)
        check("--tolerance widens it", run(ref, new, "--tolerance", "0.001").returncode == 0)

        put(new, "scores.tsv", scores + "s3\tx\t0.5\t1\n")
        done = run(ref, new)
        check("a different row count is a difference", done.returncode == 1 and "2 rows in the reference, 3 rebuilt" in done.stdout)
        put(new, "scores.tsv", scores.replace("f1", "F1"))
        check("a different header is a difference", "header differs" in run(ref, new).stdout)

        put(new, "scores.tsv", scores)
        put(ref, "benchmark.power.tsv", "a\tb\n1\t2\n")
        done = run(ref, new)
        check("a table missing from the rebuild is reported and fails", done.returncode == 1 and "only_in_reference" in done.stdout and "NOT REPRODUCED" in done.stdout)
        put(new, "benchmark.power.tsv", "a\tb\n1\t2\n")
        put(new, "benchmark.extra.tsv", "a\n1\n")
        done = run(ref, new)
        check("a table only in the rebuild is reported and fails", done.returncode == 1 and "only_in_rebuilt" in done.stdout)
        check("--pattern narrows the files compared", run(ref, new, "--pattern", "scores.tsv").returncode == 0)

        out = os.path.join(tmp, "result.tsv")
        run(ref, new, "--pattern", "scores.tsv", "--out", out)
        check("--out writes the result table", open(out).read().splitlines()[0] == "file\tstatus\tdetail")
        check("a folder that is not there is exit 2", run(ref, os.path.join(tmp, "nope")).returncode == 2)
        empty = os.path.join(tmp, "empty")
        os.makedirs(empty)
        check("no files matched is exit 2", run(empty, empty).returncode == 2)

    print("ALL REPRODUCE CHECK CHECKS PASSED" if ok else "REPRODUCE CHECK CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
