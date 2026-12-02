#!/usr/bin/env python3
"""`plasbench disk-usage` and `plasbench clean`: exit codes, dry run by default, the confirmation prompt, --yes, the run option, the window's schema."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_cleanup as T  # noqa: E402
from plasbench import cleanup, cli, ui_schema  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


def pb(*args, stdin=""):
    return subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), *args], capture_output=True, text=True, input=stdin, cwd=ROOT)


def main():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = T.make_study(t)
        folders = ["--results-dir", str(results), "--data-dir", str(data)]
        before = (T.tree(data), T.tree(results))
        r = pb("disk-usage", *folders)
        check("disk-usage exits 0 and shows categories and policies", r.returncode == 0 and "raw_reads" in r.stdout and "aggressive" in r.stdout and "READ ONLY" in r.stdout, r.stdout + r.stderr)
        r = pb("disk-usage", *folders, "--json")
        info = json.loads(r.stdout)
        check("disk-usage --json is parseable", r.returncode == 0 and info["isolates"]["examined"] == 3 and info["protected_bytes"] > 0)
        r = pb("clean", *folders, "--policy", "reads")
        check("clean is a dry run by default: exit 0, nothing changed", r.returncode == 0 and "DRY RUN" in r.stdout and (T.tree(data), T.tree(results)) == before, r.stdout + r.stderr)
        r = pb("clean", *folders)
        check("clean with no choice is a dry run of the minimal policy", r.returncode == 0 and "minimal" in r.stdout)
        r = pb("clean", *folders, "--apply")
        check("--apply without a choice of what to delete: exit 2", r.returncode == 2 and "choose what" in r.stderr, r.stderr)
        r = pb("clean", *folders, "--policy", "reads", "--apply")
        check("--apply without a terminal needs --yes: exit 2, nothing deleted", r.returncode == 2 and "--yes" in r.stderr and (T.tree(data), T.tree(results)) == before, r.stderr)
        r = pb("clean", *folders, "--what", "predictions", "--apply", "--yes")
        check("a protected category is refused: exit 2", r.returncode == 2 and "never be deleted" in r.stderr, r.stderr)
        r = pb("clean", "--study", "no-such-study-xyz", "--policy", "reads")
        check("an unknown study: exit 2", r.returncode == 2)
        r = pb("clean", "--results-dir", str(results))
        check("--results-dir without --data-dir: exit 2", r.returncode == 2)
        r = pb("clean", *folders, "--policy", "reads", "--apply", "--yes")
        check("--apply --yes deletes and exits 0", r.returncode == 0 and "Freed" in r.stdout and not list((data / "S1").glob("*_[12].fastq.gz")), r.stdout + r.stderr)
        check("protected files still there", (results / "S1" / "pred_mob_recon.plasmid.fasta").is_file() and (data / "S1" / "truth.tsv").is_file())
        r = pb("clean", *folders, "--policy", "reads", "--apply", "--yes")
        check("running again: exit 0, nothing to delete", r.returncode == 0 and "Nothing to delete" in r.stdout, r.stdout)
        r = pb("clean", *folders, "--policy", "reads", "--samples", str(t / "missing.tsv"))
        check("a missing --samples file: exit 2", r.returncode == 2)

    print("prompt and error exit code (in process)")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = T.make_study(t)
        args = cli.build_parser().parse_args(["clean", "--results-dir", str(results), "--data-dir", str(data), "--policy", "reads", "--apply"])
        args.study = None
        cleanup.RETRY_SLEEP = 0
        real_stdin, real_ask = sys.stdin, cleanup._ask

        class Tty:
            def isatty(self):
                return True
        sys.stdin = Tty()
        try:
            cleanup._ask = lambda prompt: "no"
            args.even_if_running = True
            check("answering anything but yes cancels: exit 1, nothing deleted", cleanup.clean_command(args, ROOT) == 1 and list((data / "S1").glob("*_[12].fastq.gz")))
            seen = []
            cleanup._ask = lambda prompt: seen.append(prompt) or "yes"
            real_remove = cleanup.remove_tree

            def failing(path):
                return [f"{path}: Access is denied"] if "S3" in str(path) and "fastq" in str(path) else real_remove(path)
            cleanup.remove_tree = failing
            code = cleanup.clean_command(args, ROOT)
            check("the prompt states the byte total", seen and str(" bytes") in seen[0] and "Type yes" in seen[0], seen)
            check("a file that cannot be removed: exit 1, the others went on", code == 1 and not list((data / "S1").glob("*_[12].fastq.gz")))
        finally:
            sys.stdin, cleanup._ask = real_stdin, real_ask
            cleanup.remove_tree = real_remove

    print("run option and window schema")
    p = cli.build_parser()
    ns = p.parse_args(["run", "--cleanup", "reads"])
    check("run --cleanup POLICY parses", ns.cleanup == "reads")
    try:
        p.parse_args(["run", "--cleanup", "everything"])
        check("run --cleanup rejects an unknown policy", False)
    except SystemExit:
        check("run --cleanup rejects an unknown policy", True)
    check("the window's validator accepts the new flags", ui_schema.validate_argv(["run", "--cleanup", "minimal"])[0]
          and ui_schema.validate_argv(["clean", "--study", "x", "--policy", "reads", "--apply", "--yes"])[0]
          and ui_schema.validate_argv(["disk-usage", "--study", "x", "--json"])[0])
    check("the window rejects a bad policy", not ui_schema.validate_argv(["clean", "--policy", "nuke"])[0])
    print("ALL CLEANUP CLI TESTS " + ("PASSED" if not FAILED else "FAILED: " + ", ".join(FAILED)))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
