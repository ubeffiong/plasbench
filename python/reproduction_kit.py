#!/usr/bin/env python3
"""Reproduction kit for the evaluation-side models: rebuild the new analyses from a clean clone and compare them with recorded hashes.

The release gate for these analyses (docs/MODEL_VALIDATION.md) asks for at least two groups outside the project to reproduce them from
the repository alone. This is the one command such a group runs; it prints a pass/fail sheet they can send back. It reads only files in
the checkout, needs only Python 3.9 or later and the standard library, runs no benchmarked tool and writes only into --out.

  python3 python/reproduction_kit.py run --out repro_out            # every step (about 10 minutes)
  python3 python/reproduction_kit.py run --out repro_out --quick    # skips the two slowest unit tests
  python3 python/reproduction_kit.py record                         # maintainers: rewrite docs/reproduction_hashes.tsv after a deliberate change

What it checks:
  tests      each model's unit test exits 0 (planted truths, determinism, neutrality)
  artifacts  the SHA-256 (line endings normalised) of files that must be identical on every machine: the gates, the calibration
             simulation, the validation report, and the exact-dissimilarity table for the first isolates of the PlasEval cohort
  report     docs/MODEL_VALIDATION.md is what the generator writes from the gates and cohort sheets (`model_validation_report --check`)
Output: <out>/reproduction_sheet.md (for people), <out>/reproduction_sheet.json (for machines). Exit code 0 only if every step passed.
"""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HASHES = os.path.join(ROOT, "docs", "reproduction_hashes.tsv")
SLOW = {"test_latent_class_tools.py", "test_feature_model_comparison.py"}
TESTS = ["test_calibration_tools.py", "test_consensus_calibration.py", "test_latent_class_tools.py", "test_repeat_depth_decomposition.py",
         "test_conformal_confidence.py", "test_feature_model_comparison.py", "test_model_ablation.py", "test_model_validation_report.py",
         "test_dissim_exact.py", "test_reference_arm.py", "test_models_adversarial.py", "test_models_neutrality.py"]
STATIC = ["config/model_gates.tsv", "docs/calibration_gate_simulation.tsv", "docs/MODEL_VALIDATION.md"]
SCAN_LIMIT = 6


def digest(path):
    """SHA-256 of a text file with CRLF read as LF, so Windows and Linux checkouts agree."""
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read().replace(b"\r\n", b"\n")).hexdigest()


def read_hashes():
    out = {}
    if os.path.isfile(HASHES):
        with open(HASHES, encoding="utf-8") as handle:
            for line in handle.read().splitlines()[1:]:
                name, _, value = line.partition("\t")
                if name:
                    out[name] = value
    return out


def run_scan(out_dir):
    prefix = os.path.join(out_dir, "dissim_exact_first%d" % SCAN_LIMIT)
    done = subprocess.run([sys.executable, os.path.join(HERE, "dissim_exact.py"), "scan", "--limit", str(SCAN_LIMIT), "--out-prefix", prefix],
                          capture_output=True, text=True, cwd=ROOT)
    return done.returncode, prefix + ".dissim_exact.tsv", (done.stdout + done.stderr)[-300:]


def collect(out_dir, quick):
    """(steps, artifacts): steps are (name, ok, note); artifacts are {name: sha256}."""
    steps, artifacts = [], {}
    for test in TESTS:
        if quick and test in SLOW:
            steps.append(("test " + test, None, "skipped (--quick)"))
            continue
        done = subprocess.run([sys.executable, os.path.join(ROOT, "test", test)], capture_output=True, text=True, cwd=os.path.join(ROOT, "test"))
        steps.append(("test " + test, done.returncode == 0, "" if done.returncode == 0 else (done.stdout + done.stderr)[-300:].replace("\n", " ")))
    done = subprocess.run([sys.executable, os.path.join(HERE, "model_validation_report.py"), "--check"], capture_output=True, text=True, cwd=ROOT)
    steps.append(("report model_validation_report --check", done.returncode == 0, "" if done.returncode == 0 else (done.stdout + done.stderr)[-200:].replace("\n", " ")))
    for rel in STATIC:
        artifacts[rel] = digest(os.path.join(ROOT, rel))
    code, table, note = run_scan(out_dir)
    steps.append(("scan dissim_exact first %d isolates" % SCAN_LIMIT, code == 0, "" if code == 0 else note.replace("\n", " ")))
    if code == 0:
        artifacts["dissim_exact_first%d.dissim_exact.tsv" % SCAN_LIMIT] = digest(table)
    return steps, artifacts


def compare(artifacts, recorded):
    rows = []
    for name in sorted(set(artifacts) | set(recorded)):
        have, want = artifacts.get(name), recorded.get(name)
        status = "match" if have and have == want else ("not recorded" if want is None else ("missing" if have is None else "DIFFERENT"))
        rows.append((name, status, have or "", want or ""))
    return rows


def write_sheet(out_dir, steps, rows):
    skipped = sum(1 for s in steps if s[1] is None)
    ok = all(s[1] is not False for s in steps) and all(r[1] == "match" for r in rows) and skipped == 0       # a run that skipped a step has not reproduced it
    commit = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    meta = {"commit": commit, "python": platform.python_version(), "platform": platform.platform(), "all_passed": ok, "steps_skipped": skipped}
    lines = ["# Reproduction sheet", "", f"- commit: `{commit or 'unknown'}`", f"- Python: {meta['python']}", f"- platform: {meta['platform']}",
             f"- result: **{'ALL PASSED' if ok else ('PASSED, BUT %d STEP(S) WERE SKIPPED (--quick): THIS DOES NOT COUNT AS A REPRODUCTION' % skipped if skipped and all(s[1] is not False for s in steps) and all(r[1] == 'match' for r in rows) else 'SOMETHING FAILED')}**", "", "## Steps", "", "| step | result | note |", "|---|---|---|"]
    for name, result, note in steps:
        lines.append(f"| {name} | {'skipped' if result is None else ('pass' if result else 'FAIL')} | {note} |")
    lines += ["", "## Artifacts (SHA-256, line endings normalised)", "", "| artifact | result | this run | recorded |", "|---|---|---|---|"]
    for name, status, have, want in rows:
        lines.append(f"| {name} | {status} | `{have[:16]}` | `{want[:16]}` |")
    lines += ["", "Send this file and `reproduction_sheet.json` back to the maintainers; a DIFFERENT row is a finding, not a failure to hide."]
    with open(os.path.join(out_dir, "reproduction_sheet.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "reproduction_sheet.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"meta": meta, "steps": [{"step": n, "result": r, "note": t} for n, r, t in steps],
                   "artifacts": [{"artifact": n, "result": s, "sha256": h, "recorded": w} for n, s, h, w in rows]}, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return ok


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="rebuild and compare")
    run.add_argument("--out", required=True)
    run.add_argument("--quick", action="store_true")
    sub.add_parser("record", help="maintainers: rewrite docs/reproduction_hashes.tsv from this checkout")
    args = parser.parse_args(argv)
    if args.cmd == "record":
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            code, table, note = run_scan(tmp)
            if code:
                print("scan failed:", note)
                return 1
            artifacts = {rel: digest(os.path.join(ROOT, rel)) for rel in STATIC}
            artifacts["dissim_exact_first%d.dissim_exact.tsv" % SCAN_LIMIT] = digest(table)
        with open(HASHES, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("artifact\tsha256\n" + "".join(f"{k}\t{v}\n" for k, v in sorted(artifacts.items())))
        print(f"[reproduction_kit] wrote {len(artifacts)} hash(es) -> {HASHES}")
        return 0
    os.makedirs(args.out, exist_ok=True)
    steps, artifacts = collect(args.out, args.quick)
    ok = write_sheet(args.out, steps, compare(artifacts, read_hashes()))
    print(f"[reproduction_kit] {'ALL PASSED' if ok else 'NOT A FULL REPRODUCTION (see the sheet)'} -> {os.path.join(args.out, 'reproduction_sheet.md')}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
