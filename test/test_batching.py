#!/usr/bin/env python3
"""plasbench/batching.py: planning, stability, replan, state machine, crash recovery, locks, forwarding of the run options, --write-script, CLI."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plasbench import batching, cli  # noqa: E402

failures = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'}: {label}{'' if condition else ' -- ' + str(detail)}")
    if not condition:
        failures.append(label)


HEADER = "sample_id\tassembly_accession\torganism\tx"


def sheet_text(n, comment=True, crlf=False):
    nl = "\r\n" if crlf else "\n"
    rows = [f"i{k:05d}\tGCF_{k}.1\tOrg {k % 3}\t{k}" for k in range(n)]
    return (("# a comment" + nl) if comment else "") + HEADER + nl + nl.join(rows) + nl


def write(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return Path(path)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    quiet = lambda *a, **k: None

    print("planning math: 7228 rows by 1000")
    sheet = write(tmp / "big.tsv", sheet_text(7228))
    plan, header, ordered = batching.build_plan(sheet, 1000, "file", "", "../results")
    sizes = [b["rows"] for b in plan["batches"]]
    check("8 batches, the last with 228", plan["n_batches"] == 8 and sizes == [1000] * 7 + [228], sizes)
    check("contiguous slices in sheet order", plan["batches"][0]["first"] == "i00000" and plan["batches"][0]["last"] == "i00999" and plan["batches"][7]["first"] == "i07000" and plan["batches"][7]["last"] == "i07227")
    check("ids are b0001...", [b["id"] for b in plan["batches"]][:2] == ["b0001", "b0002"])
    p2, _, _ = batching.build_plan(sheet, 1000, "file", "", "../results")
    check("the plan is deterministic", [b["sheet_sha256"] for b in plan["batches"]] == [b["sheet_sha256"] for b in p2["batches"]])
    check("exact multiple: 2000 by 1000 is 2 batches", batching.build_plan(write(tmp / "s2000.tsv", sheet_text(2000)), 1000, "file", "", "x")[0]["n_batches"] == 2)
    check("batch size larger than the sheet is one batch", batching.build_plan(write(tmp / "s5.tsv", sheet_text(5)), 1000, "file", "", "x")[0]["n_batches"] == 1)
    try:
        batching.build_plan(sheet, 0, "file", "", "x")
        check("batch size 0 is refused", False)
    except ValueError:
        check("batch size 0 is refused", True)

    print("balanced order is computed once on the whole sheet")
    bal = write(tmp / "bal.tsv", sheet_text(60))
    plan_b, h, ord_b = batching.build_plan(bal, 20, "balanced", "", "x")
    plan_f, _, ord_f = batching.build_plan(bal, 20, "file", "", "x")
    ids = lambda rows: [r.split(b"\t")[0].decode() for r in rows]
    check("balanced order is a permutation of the sheet", sorted(ids(ord_b)) == sorted(ids(ord_f)))
    check("balanced alternates species where file order does not", [r.split(b"\t")[2] for r in ord_b[:3]] != [r.split(b"\t")[2] for r in ord_f[:3]] or ids(ord_b) != ids(ord_f))
    check("the three batches are slices of that single order", [b["first"] for b in plan_b["batches"]] == [ids(ord_b)[0], ids(ord_b)[20], ids(ord_b)[40]])

    print("plan files, byte-exact batch sheets")
    crlf = write(tmp / "crlf.tsv", sheet_text(25, crlf=True))
    bdir = tmp / "study" / "batches"
    plan = batching.ensure_plan(bdir, crlf, 10, "file", "--samples crlf.tsv", "../results", log=quiet)
    b1 = (bdir / "b0001" / "samples.tsv").read_bytes()
    lines = b1.split(b"\n")
    check("a comment, then the header and rows exactly as in the sheet (CRLF kept)", lines[0].startswith(b"# PlasBench batch 1 of 3") and lines[1] == HEADER.encode() + b"\r" and lines[2].endswith(b"\r"), lines[:3])
    src_rows = crlf.read_bytes().split(b"\n")[2:12]
    check("the rows are the source's own lines", lines[2:12] == src_rows)
    saved = json.loads((bdir / "plan.json").read_text(encoding="utf-8"))
    check("plan.json: source hash, batch size, filters note, per-batch rows/first/last/sheet", saved["batch_size"] == 10 and len(saved["source"]["rows_sha256"]) == 64 and saved["filters"] == "--samples crlf.tsv"
          and saved["batches"][2]["rows"] == 5 and saved["batches"][2]["first"] == "i00020" and saved["batches"][2]["sheet"] == "b0003/samples.tsv")

    print("stability, refusal and --replan")
    again = batching.ensure_plan(bdir, crlf, 10, "file", "other note", "../results", log=quiet)
    check("the same sheet, size and order reuse the plan", again["created"] == saved["created"])
    check("no size given reuses the plan's size", batching.ensure_plan(bdir, crlf, None, "file", "", "../results", log=quiet)["batch_size"] == 10)
    for label, kwargs in (("another batch size", dict(batch_size=20, sheet=crlf, order="file")), ("another order", dict(batch_size=10, sheet=crlf, order="balanced")),
                          ("another sheet", dict(batch_size=10, sheet=write(tmp / "other.tsv", sheet_text(26)), order="file"))):
        try:
            batching.ensure_plan(bdir, kwargs["sheet"], kwargs["batch_size"], kwargs["order"], "", "../results", log=quiet)
            check(f"{label} is refused", False)
        except batching.PlanMismatch as exc:
            check(f"{label} is refused, naming --replan", "--replan" in str(exc) and "never re-splits silently" in str(exc))
    state = batching.State(bdir)
    state.update("b0001", state="done", n_ok=10)
    (bdir / "b0001" / "results").mkdir(parents=True, exist_ok=True)
    (bdir / "b0001" / "results" / "scores.tsv").write_text("sample\ttool\n", encoding="utf-8")
    other = tmp / "other.tsv"
    new = batching.ensure_plan(bdir, other, 10, "file", "", "../results", replan=True, log=quiet)
    sup = list((bdir / "superseded").iterdir())
    check("--replan makes a new plan", new["source"]["rows"] == 26 and new["n_batches"] == 3)
    check("the finished batch folder moved under superseded/, not deleted", len(sup) == 1 and (sup[0] / "b0001" / "results" / "scores.tsv").is_file() and (sup[0] / "plan.json").is_file() and (sup[0] / "state.json").is_file())
    check("the new state starts empty", batching.State(bdir).load()["batches"] == {})
    lock = batching._FileLock(bdir / "b0002" / ".lock")
    lock.acquire()
    try:
        batching.ensure_plan(bdir, crlf, 10, "file", "", "../results", replan=True, log=quiet)
        check("--replan is refused while a batch runs", False)
    except batching.PlanMismatch as exc:
        check("--replan is refused while a batch runs", "running" in str(exc))
    lock.release()

    print("selection")
    check("2-4,7", batching.parse_batches("2-4,7", 8) == [2, 3, 4, 7])
    check("duplicates and order are normalised", batching.parse_batches("7,2-3,3", 8) == [2, 3, 7])
    for bad in ("0", "9", "4-2", "a", ""):
        try:
            batching.parse_batches(bad, 8)
            check(f"{bad!r} is refused", False)
        except ValueError:
            check(f"{bad!r} is refused", True)
    plan = batching.ensure_plan(tmp / "sel" / "batches", sheet, 1000, "file", "", "../results", log=quiet)
    st = batching.State(tmp / "sel" / "batches")
    check("--batch-size alone: batch 1 on a fresh plan", batching.select_batches(plan, st) == [1])
    st.update("b0001", state="done")
    st.update("b0002", state="failed")
    check("then the first batch that is not done", batching.select_batches(plan, st) == [2])
    check("--all-batches is every batch (done ones are skipped when run)", batching.select_batches(plan, st, all_batches=True) == list(range(1, 9)))
    check("--batch 5", batching.select_batches(plan, st, batch=5) == [5])

    print("forwarding the run options to a batch")
    parser = cli.build_parser()
    argv = ["run", "3", "4", "--samples", str(sheet), "--threads", "6", "--platon", "off", "--assembler", "unicycler", "--batch-size", "1000", "--max-isolates", "50",
            "--tool", "mine", "--force-rerun-tools", "--open-report", "--study", "zz", "--read-depth-cap", "100"]
    args = parser.parse_args(argv)
    cmd = batching.child_argv(args, parser, ROOT, Path("/b/samples.tsv"), Path("/b/results"), Path("/b/logs"), Path("/data"))
    rest = cmd[cmd.index("run"):]
    check("it re-invokes the run command with the project root", cmd[1:3] == ["-m", "plasbench"] and cmd[3] == "--project-root" and rest[0] == "run")
    check("stages are kept", rest[1:3] == ["3", "4"])
    for flag, value in (("--threads", "6"), ("--platon", "off"), ("--assembler", "unicycler"), ("--read-depth-cap", "100")):
        check(f"{flag} {value} is forwarded", flag in rest and rest[rest.index(flag) + 1] == value, rest)
    check("flags and repeated options are forwarded", "--force-rerun-tools" in rest and rest[rest.index("--tool") + 1] == "mine")
    for flag in ("--batch-size", "--max-isolates", "--study", "--open-report", "--cohort"):
        check(f"{flag} is not forwarded", flag not in rest, rest)
    check("the batch's sheet, results, logs and the shared data folder replace them", rest[rest.index("--samples") + 1] == str(Path("/b/samples.tsv")) and rest[rest.index("--results-dir") + 1] == str(Path("/b/results"))
          and rest[rest.index("--log-dir") + 1] == str(Path("/b/logs")) and rest[rest.index("--data-dir") + 1] == str(Path("/data")) and "--no-report-prompt" in rest)
    check("the forwarded command parses with the real parser", parser.parse_args(rest).threads == 6)
    check("next command: the user's own line plus --all-batches, without --batch/--replan", batching.next_command(["run", "--cohort", "x", "--batch-size", "5", "--batch", "2", "--replan"]) == "plasbench run --cohort x --batch-size 5 --all-batches")

    print("the state machine, with a stub in place of the pipeline")
    work = tmp / "sm"
    sm_sheet = write(work / "c.tsv", sheet_text(25))
    plan = batching.ensure_plan(work / "study" / "batches", sm_sheet, 10, "file", "", "../results", log=quiet)
    stub = work / "stub.py"
    stub.write_text("import os, sys\n"
                    "a = sys.argv\n"
                    "sheet = a[a.index('--samples') + 1]; res = a[a.index('--results-dir') + 1]\n"
                    "os.makedirs(res, exist_ok=True)\n"
                    "ids = [l.split('\\t')[0] for l in open(sheet) if l.strip() and not l.startswith('#')][1:]\n"
                    "bad = os.environ.get('STUB_FAIL_ID')\n"
                    "mode = os.environ.get('STUB_MODE', 'ok')\n"
                    "if mode == 'fail':\n    sys.exit(7)\n"
                    "with open(res + '/scores.tsv', 'w') as f:\n"
                    "    f.write('sample\\ttool\\n')\n"
                    "    for i in ids:\n        if i != bad: f.write(i + '\\ttool\\n')\n"
                    "sys.exit(0)\n", encoding="utf-8")

    def make_run(args_extra=None):
        ns = argparse.Namespace(**{"cleanup_after_batch": None, **(args_extra or {})})
        run = batching.Run(ns, parser, ROOT, work / "study" / "batches", plan, work / "study" / "results", None, None, [], quiet)
        run.command_for = lambda k, write_script=None: [sys.executable, str(stub), "--samples", str(run.dir / run.entry(k)["sheet"]), "--results-dir", str(run.dir / run.entry(k)["id"] / "results")]
        return run

    run = make_run()
    out = batching.run_selected(run, [1])
    s1 = run.state.get("b0001")
    check("a successful batch is done, with counts and timestamps", out["exit"] == 0 and s1["state"] == "done" and s1["n_ok"] == 10 and s1["n_failed"] == 0 and s1["started"] and s1["finished"], s1)
    check("its lock is released", not (run.dir / "b0001" / ".lock").exists())
    out = batching.run_selected(run, [1, 2])
    check("a done batch is skipped, the next one runs", run.state.get("b0002")["state"] == "done" and out["exit"] == 0)
    os.environ["STUB_FAIL_ID"] = "i00020"
    batching.run_selected(run, [3])
    s3 = run.state.get("b0003")
    check("exit 0 but an isolate without scores: partial", s3["state"] == "partial" and s3["n_failed"] == 1 and s3["n_ok"] == 4, s3)
    del os.environ["STUB_FAIL_ID"]
    os.environ["STUB_MODE"] = "fail"
    run2 = make_run()
    out = batching.run_selected(run2, [3, 1], keep_going=False, rerun_done=True)
    check("a failing batch (with scores kept from earlier: partial) stops the loop, exit non-zero", run2.state.get("b0003")["state"] == "partial" and run2.state.get("b0003")["exit_code"] == 7 and out["exit"] == 1 and 1 not in out["results"], out)
    out = batching.run_selected(run2, [3, 1], keep_going=True, rerun_done=True)
    check("--keep-going carries on (and the exit is still non-zero)", 1 in out["results"] and out["exit"] == 1)
    os.environ["STUB_MODE"] = "ok"
    out = batching.run_selected(make_run(), [3])
    check("a failed batch can be run again and then is done", batching.State(run.dir).get("b0003")["state"] == "done" and out["exit"] == 0)

    print("crash recovery and locks")
    st = batching.State(run.dir)
    st.update("b0002", state="running", pid=2147483000)
    (run.dir / "b0002" / ".lock").write_text(json.dumps({"pid": 2147483000, "host": __import__("socket").gethostname(), "started": "x"}), encoding="utf-8")
    info = batching.status(run.dir)
    check("status shows a running batch whose process is gone as interrupted", [b["state"] for b in info["batches"] if b["id"] == "b0002"] == ["interrupted"])
    fixed = st.reconcile(quiet)
    check("reconcile marks it partial and interrupted", fixed == ["b0002"] and st.get("b0002")["state"] == "partial" and st.get("b0002")["interrupted"])
    (run.dir / "b0002" / ".lock").write_text(json.dumps({"pid": 2147483000, "host": __import__("socket").gethostname(), "started": "x"}), encoding="utf-8")
    out = batching.run_selected(make_run(), [2], rerun_done=True)
    check("a dead process's lock is taken over and the batch re-runs to done", out["exit"] == 0 and st.get("b0002")["state"] == "done")
    live = batching._FileLock(run.dir / "b0002" / ".lock")
    live.acquire()
    st.update("b0002", state="partial")
    out = batching.run_selected(make_run(), [2])
    check("a live lock stops a second process from running the same batch", out["results"][2] == "busy" and out["exit"] == 1 and st.get("b0002")["state"] == "partial")
    live.release()
    check("pid_alive knows this process and not a bogus one", batching.pid_alive(os.getpid()) and not batching.pid_alive(2147483000))
    st.update("b0001", note="x")
    check("state.json is always valid JSON and has no stray temp files", json.loads((run.dir / "state.json").read_text(encoding="utf-8"))["batches"]["b0001"]["note"] == "x"
          and not list(run.dir.glob("state.json.tmp*")))

    print("Ctrl-C leaves a consistent state")
    class Interrupting:
        def __init__(self, *a, **k):
            pass

        def wait(self, timeout=None):
            raise KeyboardInterrupt

        def terminate(self):
            pass

        def poll(self):
            return -15

        def kill(self):
            pass
    real_popen = batching.subprocess.Popen
    batching.subprocess.Popen = Interrupting
    try:
        run3 = make_run()
        out = batching.run_selected(run3, [2], rerun_done=True)
    finally:
        batching.subprocess.Popen = real_popen
    s2 = batching.State(run.dir).get("b0002")
    check("interrupted: exit 130, state partial/failed with interrupted, lock released", out["exit"] == 130 and s2["state"] in ("partial", "failed") and s2["interrupted"] and not (run.dir / "b0002" / ".lock").exists(), s2)

    print("cleanup after a batch")
    calls = []
    fake = types.ModuleType("plasbench.cleanup")
    fake.run = lambda root, data_dir, results_dir, policy, apply=True, samples=None: calls.append((policy, apply, len(samples))) or {"freed_bytes": 2048, "errors": []}
    sys.modules["plasbench.cleanup"] = fake
    import plasbench
    plasbench.cleanup = fake
    run4 = make_run({"cleanup_after_batch": "reads"})
    batching.run_selected(run4, [1], rerun_done=True)
    check("the policy is applied once, after the batch, to its isolates only", calls == [("reads", True, 10)] and batching.State(run.dir).get("b0001")["cleanup"]["freed_bytes"] == 2048, calls)
    os.environ["STUB_MODE"] = "fail"
    batching.run_selected(run4, [1], rerun_done=True)
    check("no cleanup after a failed batch", len(calls) == 1)
    os.environ["STUB_MODE"] = "ok"
    sys.modules["plasbench.cleanup"] = None      # the module is "not installed": importing it raises ImportError, even though the real file now exists
    if hasattr(plasbench, "cleanup"):
        del plasbench.cleanup
    msgs = []
    run5 = make_run({"cleanup_after_batch": "reads"})
    run5.log = msgs.append
    batching.run_selected(run5, [1], rerun_done=True)
    check("without the cleanup module the batch still succeeds and says so", batching.State(run.dir).get("b0001")["state"] == "done" and any("not applied" in m for m in msgs), msgs)

    sys.modules.pop("plasbench.cleanup", None)   # back to the real module for the rest of the file

    print("no isolate is run twice: duplicates are refused, and the batch sheets are checked")
    dup = write(tmp / "dup.tsv", sheet_text(30) + "i00007\tGCF_x.1\tOrg 1\t7\n")
    try:
        batching.build_plan(dup, 10, "file", "", "x")
        check("a sample_id listed twice is refused", False)
    except ValueError as exc:
        check("a sample_id listed twice is refused, and named", "i00007" in str(exc) and "more than once" in str(exc), exc)
    blank = write(tmp / "blank.tsv", sheet_text(5) + "\tGCF_y.1\tOrg 1\t9\n")
    try:
        batching.build_plan(blank, 10, "file", "", "x")
        check("an empty sample_id is refused", False)
    except ValueError as exc:
        check("an empty sample_id is refused", "empty sample_id" in str(exc), exc)
    cdir = tmp / "cov" / "batches"
    cplan = batching.ensure_plan(cdir, write(tmp / "cov.tsv", sheet_text(25)), 10, "balanced", "", "../results", log=quiet)
    cov = batching.coverage(cdir, cplan)
    check("the batch sheets on disk hold every isolate exactly once", cov["ok"] and cov["distinct"] == 25 and cov["isolates"] == 25 and cov["in_more_than_one_batch"] == 0, cov)
    check("status says so", "all 25 isolates are in exactly one batch" in batching.format_status(batching.status(cdir)))
    second = cdir / "b0002" / "samples.tsv"
    original = second.read_bytes()
    first_ids = [l.split(b"\t")[0] for l in (cdir / "b0001" / "samples.tsv").read_bytes().split(b"\n") if l.startswith(b"i")]
    second.write_bytes(original + first_ids[0] + b"\tGCF_z.1\tOrg 0\t0\n")
    cov = batching.coverage(cdir, cplan)
    check("an isolate copied into a second batch is caught", not cov["ok"] and cov["in_more_than_one_batch"] == 1 and any("more than one batch" in x for x in cov["problems"]), cov)
    check("an edited batch sheet is named", any("b0002" in x and "changed" in x for x in cov["problems"]), cov["problems"])
    check("status shows the problem", "Coverage: PROBLEM" in batching.format_status(batching.status(cdir)))
    second.write_bytes(original)
    (cdir / "b0003" / "samples.tsv").unlink()
    check("a missing batch sheet is caught", not batching.coverage(cdir, cplan)["ok"])

    print("status text")
    text = batching.format_status(batching.status(run.dir))
    check("the table lists every batch and the consolidation state", "b0001" in text and "b0003" in text and "Consolidated results: not built yet" in text, text)

    print("the command line")
    env = {**os.environ, "PLASBENCH_WORKSPACE": str(tmp / "ws"), "PLASBENCH_ASSUME_ONLINE": "1"}
    cs = write(tmp / "cli_cohort.tsv", sheet_text(23, comment=False))
    base = [sys.executable, "-m", "plasbench", "--project-root", str(ROOT)]
    done = subprocess.run([*base, "batches", "plan", "--samples", str(cs), "--batch-size", "10", "--study", "bs", "--isolate-order", "file"], cwd=ROOT, capture_output=True, text=True, env=env)
    check("batches plan writes the plan and prints the table", done.returncode == 0 and "3 batch(es) of up to 10" in done.stdout and "b0003" in done.stdout, done.stdout + done.stderr)
    done = subprocess.run([*base, "batches", "status", "--study", "bs", "--json"], cwd=ROOT, capture_output=True, text=True, env=env)
    info = json.loads(done.stdout)
    check("batches status --json", done.returncode == 0 and [b["rows"] for b in info["batches"]] == [10, 10, 3] and info["totals"]["pending"] == 3, done.stdout + done.stderr)
    done = subprocess.run([*base, "run", "--samples", str(cs), "--batch-size", "7", "--study", "bs", "--isolate-order", "file", "--write-script", str(tmp / "o.sh")], cwd=ROOT, capture_output=True, text=True, env=env)
    check("a different batch size is refused with exit 2 and the --replan hint", done.returncode == 2 and "--replan" in done.stderr, done.stdout + done.stderr)
    done = subprocess.run([*base, "run", "--samples", str(cs), "--batch-size", "10", "--study", "bs", "--isolate-order", "file", "--batches", "2-3", "--threads", "3",
                           "--write-script", str(tmp / "o.sh")], cwd=ROOT, capture_output=True, text=True, env=env)
    driver = (tmp / "o.sh").read_text(encoding="utf-8") if (tmp / "o.sh").is_file() else ""
    one = tmp / "ws" / "bs" / "batches" / "b0002" / "run_b0002.sh"
    body = one.read_text(encoding="utf-8") if one.is_file() else ""
    check("--write-script: a driver that runs the selected batches, each script with its own sheet and results", done.returncode == 0 and "run_b0002.sh" in driver and "run_b0003.sh" in driver and "run_b0001.sh" not in driver
          and "b0002/samples.tsv" in body and "b0002/results" in body and "export THREADS=3" in body and "LOG_DIR" in body, (done.stderr, driver, body))
    done = subprocess.run([*base, "run", "--samples", str(cs), "--batch-size", "10", "--study", "bs", "--isolate-order", "file", "--batch", "9", "--write-script", str(tmp / "o2.sh")], cwd=ROOT, capture_output=True, text=True, env=env)
    check("a batch number outside the plan is a usage error", done.returncode == 2 and "no batch 9" in done.stderr, done.stderr)
    done = subprocess.run([*base, "batches", "consolidate", "--study", "bs", "--no-aggregate"], cwd=ROOT, capture_output=True, text=True, env=env)
    check("consolidate with nothing finished says so", done.returncode == 2 and "nothing to consolidate" in done.stderr, done.stderr)

    print("the window")
    html = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
    from plasbench import ui_schema
    run_cmd = next(c for c in ui_schema.schema()["commands"] if c["name"] == "run")
    check("the generated command form knows --batch-size and --all-batches", {"batch_size", "all_batches"} <= {a["dest"] for a in run_cmd["args"]})
    check("the wizard has a batch size field and a Batches panel", 'data-dest="batch_size"' in html and "batchesPanel" in html)

print("ALL BATCHING TESTS PASSED" if not failures else "BATCHING TESTS FAILED: " + "; ".join(failures))
sys.exit(1 if failures else 0)
