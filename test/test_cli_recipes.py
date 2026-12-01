#!/usr/bin/env python3
"""The shell recipes of docs/CLI_RECIPES.md really run on result tables, and its plasbench commands are accepted by the command line."""
import contextlib
import io
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plasbench import batching, cli  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


doc = (ROOT / "docs" / "CLI_RECIPES.md").read_text(encoding="utf-8").replace("\r\n", "\n")

parser = cli.build_parser()
bad = []
for block in re.findall(r"```bash\n(.*?)```", doc, re.S):
    for line in block.replace("\\\n", " ").split("\n"):
        m = re.match(r"\s*(?:until )?plasbench (.*)", line)
        if not m:
            continue
        argv = shlex.split(re.split(r"[|;>]", m.group(1))[0])
        err = io.StringIO()
        try:
            with contextlib.redirect_stdout(err), contextlib.redirect_stderr(err):
                parser.parse_args(batching.rewrite_plan_argv(argv) or argv)
        except SystemExit:
            bad.append((line, err.getvalue().strip().split("\n")[-1]))
check("every plasbench command in the recipes is accepted by the command line", not bad, bad)

bash = cli.bash_command() if os.name == "nt" else shutil.which("bash")   # on Windows never the WSL launcher
if not bash:
    print("SKIP: no bash to run the recipes")
else:
    tmp = Path(tempfile.mkdtemp())

    def table(name, rows):
        (tmp / name).write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf-8", newline="\n")

    table("tool_status.tsv", [["sample", "tool", "status", "prediction_fasta", "reason", "runtime_seconds", "peak_rss_kb"],
                              ["s1", "mob_like", "completed", "p", "", "52", "1048576"], ["s2", "mob_like", "failed", "", "boom", "9", "2097152"]])
    table("samples.tsv", [["sample_id", "organism"], ["s1", "E. coli"], ["s2", "K. pneumoniae"]])
    table("scores.tsv", [["sample", "tool", "plasmid_recall"], ["s1", "mob_like", "0.5"]])
    table("benchmark.leaderboard.tsv", [["rank", "analysis_track", "tool", "n_completed", "n_failed", "mean_precision", "mean_recall"], ["1", "short_read", "mob_like", "1", "1", "0.9", "0.5"]])
    (tmp / "second").mkdir()
    table("second/scores.tsv", [["sample", "tool", "plasmid_recall"], ["s1", "mob_like", "0.75"]])

    def run(marker):
        m = re.search(r"<!-- recipe:%s -->\n```bash\n(.*?)```" % marker, doc, re.S)
        script = "set -euo pipefail\nR=.\nR2=second\n" + m.group(1)
        return subprocess.run([bash, "-c", script], cwd=tmp, capture_output=True, text=True, timeout=60)

    expected = {"failed": "s2\tmob_like\tfailed\tboom", "count": "mob_like\tfailed\t1", "worst": "s1\t0.5", "leaderboard": "short_read\t1\tmob_like\t0.9\t0.5\t1\t1",
                "resources": "mob_like\tmax_seconds=52\tmax_gb=2.0", "compare": "s1\tmob_like\t0.5 -> 0.75"}
    for marker, want in expected.items():
        done = run(marker)
        check(f"recipe '{marker}' gives the expected line", done.returncode == 0 and want in done.stdout.replace("\r", ""), (done.returncode, done.stdout, done.stderr))
    done = run("retry")
    out = (tmp / "retry.tsv").read_text(encoding="utf-8") if (tmp / "retry.tsv").is_file() else ""
    check("recipe 'retry' writes the header and only the failed isolate", done.returncode == 0 and "sample_id" in out and "s2\t" in out and "s1\t" not in out, (out, done.stderr))
    shutil.rmtree(tmp, ignore_errors=True)

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("CLI RECIPE TESTS PASSED")
