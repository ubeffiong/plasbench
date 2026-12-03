#!/usr/bin/env python3
"""plasbench/cmd_hpc.py and plasbench/apptainer_runtime.py: doctor with a fake cluster environment, script generation for slurm / pbs / sge (array arithmetic,
real run and batches flags), prestage dry run and record, results show, logs, status --exit-code (plain and batched), headless open-report, and the apptainer
wrapper with a fake binary. Nothing here needs a scheduler, a network or a container."""
import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = Path(HERE).parent
sys.path.insert(0, str(ROOT))
from plasbench import apptainer_runtime as ar, batching, cli, cmd_hpc  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + name + ("" if ok else "  " + str(detail)))
    if not ok:
        FAILED.append(name)


def capture(fn, *a, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            code = fn(*a, **kw)
        except SystemExit as exc:
            code = exc.code
    return code, buf.getvalue()


PARSER = cli.build_parser()


def parse(*argv):
    return PARSER.parse_args(list(argv))


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((text).encode("utf-8"))


def sheet(path, n):
    write(path, "sample_id\tassembly_accession\tsra_run\n" + "".join(f"s{i}\tGCF_{i}\tSRR{i}\n" for i in range(1, n + 1)))


def bash_ok(path):
    bash = shutil.which("bash")
    if not bash or os.name == "nt" and "system32" in bash.lower():
        return True
    return subprocess.run([bash, "-n", Path(path).as_posix()], capture_output=True).returncode == 0


tmp = Path(tempfile.mkdtemp())
saved_env = dict(os.environ)
try:
    ws = tmp / "ws"
    for var in ("DATA_DIR", "PLASBENCH_DATA_DIR", "PLASBENCH_WORKSPACE", "PLASBENCH_DB_DIR", "DISPLAY", "WAYLAND_DISPLAY", "PLASBENCH_RUNTIME", "SLURM_JOB_ID"):
        os.environ.pop(var, None)
    os.environ["PLASBENCH_LOCAL_SETTINGS"] = str(tmp / "local.env")
    os.environ["PLASBENCH_WORKSPACE"] = str(ws)

    # ------------------------------------------------------------ script generation
    s7228 = tmp / "big.tsv"
    sheet(s7228, 7228)
    out = tmp / "job.sbatch"
    code, text = capture(cmd_hpc.script_command, parse("hpc", "script", "--scheduler", "slurm", "--samples", str(s7228), "--batch-size", "1000", "--study", "big",
                                                       "--account", "acc", "--partition", "bio", "--modules", "apptainer samtools", "--requeue", "--out", str(out)), ROOT,
                         runner=lambda t: check("nothing is submitted without --submit", False))
    main = out.read_text(encoding="utf-8")
    cons = (tmp / "job.consolidate.sbatch").read_text(encoding="utf-8")
    check("slurm: 7228 rows / 1000 = 8 tasks", code == 0 and "#SBATCH --array=1-8\n" in main, text)
    for want in ("#SBATCH --account=acc", "#SBATCH --partition=bio", "#SBATCH --signal=B:TERM@120", "#SBATCH --requeue", "#SBATCH --cpus-per-task=8", "#SBATCH --mem=24G",
                 'source "$(conda info --base)/etc/profile.d/conda.sh"', "conda activate plasbench", "module load samtools", "export PLASBENCH_OFFLINE=1 KEEP_AWAKE=0 PLASBENCH_COLOR=never NO_COLOR=1",
                 'export WORK_DIR="${SLURM_TMPDIR:-${TMPDIR:-/tmp}}"', "K=${SLURM_ARRAY_TASK_ID}", 'run --local-inputs --samples', '--batch-size 1000 --batch "$K" --no-consolidate',
                 "scontrol requeue", "--threads 4 --parallel-samples 2 --memory-gb 10", "trap on_term TERM", 'rm -f "$BATCH_LOCK"', "SLURM_RESTART_COUNT"):
        check("slurm script has " + want, want in main)
    check("consolidate script runs the real command", "batches consolidate --study big --no-report-prompt" in cons and "--array" not in cons, cons)
    check("submit commands: plan, sbatch, dependency afterok", "batches plan --samples" in text and 'sbatch --dependency=afterok:"$jid"' in text and "Nothing was submitted" in text, text)
    check("no secrets in scripts", "NCBI_API_KEY=" not in main + cons)
    check("slurm scripts pass bash -n", bash_ok(out) and bash_ok(tmp / "job.consolidate.sbatch"))
    # every generated plasbench command parses with the real parser
    line = next(ln for ln in main.splitlines() if ln.startswith("plasbench --project-root"))
    import shlex
    argv = shlex.split(line.replace('"$K"', "3").replace('"$STUDY"', "big").rstrip(" &"))[3:]
    got = parse(*argv)
    check("generated run command parses", got.command == "run" and got.batch == 3 and got.batch_size == 1000 and got.local_inputs, argv)
    cline = next(ln for ln in cons.splitlines() if ln.startswith("plasbench --project-root"))
    check("generated consolidate command parses", parse(*shlex.split(cline)[3:]).batches_command == "consolidate")

    for sched, array_line, dep in (("pbs", "#PBS -J 1-3", 'qsub -W depend=afterok:"$jid"'), ("sge", "#$ -t 1-3", 'qsub -hold_jid "$jid"')):
        s25 = tmp / "mid.tsv"
        sheet(s25, 25)
        f = tmp / f"j.{sched}"
        code, text = capture(cmd_hpc.script_command, parse("hpc", "script", "--scheduler", sched, "--samples", str(s25), "--batch-size", "10", "--time", "05:00:00", "--cpus", "4",
                                                           "--mem-gb", "16", "--scratch", "/local/x", "--out", str(f)), ROOT)
        body = f.read_text(encoding="utf-8")
        check(f"{sched}: array 25/10 = 3 and dependency", code == 0 and array_line in body and dep in text, (text, body[:300]))
        check(f"{sched}: resources and scratch", ("05:00:00" in body) and 'WORK_DIR="/local/x"' in body, body[:400])
        check(f"{sched}: passes bash -n", bash_ok(f))
    f = tmp / "single.sbatch"
    code, text = capture(cmd_hpc.script_command, parse("hpc", "script", "--scheduler", "slurm", "--samples", str(s7228), "--single", "--time", "2-00:00:00", "--out", str(f)), ROOT)
    body = f.read_text(encoding="utf-8")
    check("single job: no array, no consolidate, no batch flags", code == 0 and "--array" not in body and "--batch " not in body and not (tmp / "single.consolidate.sbatch").exists() and "#SBATCH --time=2-00:00:00" in body, body)
    submitted = []
    code, text = capture(cmd_hpc.script_command, parse("hpc", "script", "--scheduler", "slurm", "--samples", str(s7228), "--batch-size", "4000", "--study", "sub", "--out", str(tmp / "s.sbatch"), "--submit"), ROOT,
                         runner=lambda t: submitted.append(t) or 0)
    check("--submit runs plan, submit and dependency in order", code == 0 and submitted and submitted[0].index("batches plan") < submitted[0].index("sbatch --parsable") < submitted[0].index("afterok"), submitted)
    code, text = capture(cmd_hpc.script_command, parse("hpc", "script", "--scheduler", "slurm", "--samples", str(s7228), "--batch-size", "9", "--modules", "a;rm", "--out", str(tmp / "bad")), ROOT)
    check("unsafe module name refused", code == 2 and not (tmp / "bad").exists(), text)

    # an existing plan decides the count; a different batch size is refused
    batching.ensure_plan(ws / "planned" / "batches", s7228, 2000, "file", log=lambda *_: None)
    f = tmp / "p.sbatch"
    code, text = capture(cmd_hpc.script_command, parse("hpc", "script", "--scheduler", "slurm", "--samples", str(s7228), "--batch-size", "2000", "--study", "planned", "--out", str(f)), ROOT)
    check("existing plan gives the task count", code == 0 and "#SBATCH --array=1-4" in f.read_text() and "batches plan" not in text, text)
    code, text = capture(cmd_hpc.script_command, parse("hpc", "script", "--scheduler", "slurm", "--samples", str(s7228), "--batch-size", "100", "--study", "planned", "--out", str(f)), ROOT)
    check("batch size differing from the plan is refused", code == 2, text)
    planned = []

    def fake_plan(argv, env):
        planned.append(argv)
        batching.ensure_plan(Path(env["PLASBENCH_WORKSPACE"]) / "filtered" / "batches", tmp / "mid.tsv", 10, "file", log=lambda *_: None)
        return 0
    code, text = capture(cmd_hpc.script_command, parse("hpc", "script", "--scheduler", "slurm", "--samples", str(s7228), "--batch-size", "10", "--study", "filtered", "--plan", "--out", str(f),
                                                       "--", "--organism", "E. coli"), ROOT, planner=fake_plan)
    check("--plan counts from the filtered plan and forwards the filter", code == 0 and "#SBATCH --array=1-3" in f.read_text() and "--organism" in planned[0] and "--organism 'E. coli'" in f.read_text(), (text, planned))
    check("time parsing", cmd_hpc.parse_time("90") == 5400 and cmd_hpc.parse_time("1-02:00:00") == 93600 and cmd_hpc.fmt_time(93600, "slurm") == "1-02:00:00" and cmd_hpc.fmt_time(93600, "pbs") == "26:00:00")

    # ------------------------------------------------------------ doctor
    data = tmp / "data"
    s2 = tmp / "two.tsv"
    sheet(s2, 2)
    env = {"SLURM_JOB_ID": "77", "SLURM_CPUS_PER_TASK": "4", "DATA_DIR": str(data), "PLASBENCH_DB_DIR": str(tmp / "dbs"), "PLASBENCH_WORKSPACE": str(ws), "PLASBENCH_OFFLINE": "1",
           "KEEP_AWAKE": "0", "TMPDIR": str(tmp), "PLASBENCH_LOCAL_SETTINGS": str(tmp / "local.env")}
    offline = {"online": False, "state": "offline"}
    args = parse("hpc", "doctor", "--compute", "--samples", str(s2), "--json")
    code, text = capture(cmd_hpc.doctor_command, args, ROOT, environ=env, net=offline, which=lambda c: None)
    doc = json.loads(text)
    by = {c["id"]: c for c in doc["checks"]}
    check("doctor --compute: missing inputs fail (exit 3) with a fix", code == 3 and by["inputs"]["status"] == "fail" and "prestage" in by["inputs"]["fix"] and doc["fixes"], by.get("inputs"))
    check("doctor --compute: no internet is not a failure", by["network"]["status"] == "info", by["network"])
    check("doctor: scheduler and allocation reported", "slurm job 77" in by["scheduler"]["detail"] and "CPU" in by["allocation"]["detail"])
    for i in (1, 2):
        for name in ("reference.fna", "sequence_report.jsonl", f"SRR{i}_1.fastq.gz", f"SRR{i}_2.fastq.gz"):
            write(data / f"s{i}" / name, "x")
    for rel in ("platon/db", "genomad", "plasme"):
        write(tmp / "dbs" / rel / "f", "x")
    code, text = capture(cmd_hpc.doctor_command, parse("hpc", "doctor", "--compute", "--samples", str(s2)), ROOT, environ=env, net=offline, which=lambda c: None)
    check("doctor --compute: staged inputs and databases pass (exit 0)", code == 0 and "Result: ready" in text, text)
    code, text = capture(cmd_hpc.doctor_command, parse("hpc", "doctor"), ROOT, environ=dict(env, SLURM_JOB_ID="", PLASBENCH_OFFLINE="0"), net=offline, which=lambda c: None)
    check("doctor on the login node: no network fails with a numbered list", code == 3 and "Fix these first:" in text and "  1. " in text, text)
    write(ws / "locked" / "results" / ".run.lock", "pid=1\nhost=othernode\njob=slurm:9\n")
    write(ws / "locked" / "results" / ".run.lock.heartbeat", "")
    write(ws / "locked" / "batches" / "b0001" / ".lock", json.dumps({"pid": 5, "host": "othernode"}))
    checks = cmd_hpc.doctor_checks(ROOT, compute=True, environ=env, net=offline, which=lambda c: None)
    locks = next(c for c in checks if c["id"] == "locks")
    check("doctor reports other-host run and batch locks", locks["status"] == "warn" and "othernode" in locks["detail"] and "batch lock" in locks["detail"], locks)
    shutil.rmtree(ws / "locked")

    # ------------------------------------------------------------ prestage
    args = parse("hpc", "prestage", "--samples", str(s2), "--data-dir", str(data), "--tools", "core", "--dbs", "--dry-run", "--", "--max-isolates", "1")
    code, text = capture(cmd_hpc.prestage_command, args, ROOT, runner=lambda a: check("dry run runs nothing", False))
    check("prestage dry run lists check, install-tools and run 0 1", code == 0 and "check --yes" in text and "install-tools core --yes" in text and "run 0 1" in text
          and "--local-inputs" in text and "--max-isolates 1" in text and not (data / cmd_hpc.PRESTAGED).exists(), text)
    for step in cmd_hpc.prestage_plan(args, ROOT):
        check("prestage step parses: " + step[5], parse(*step[5:]).command == step[5])
    ran = []
    # --batch-size covers EVERY batch (a bare run flag would stage only batch 1), the download step does not consolidate, the compute command does
    for form in (("--batch-size", "200"),):
        args = parse("hpc", "prestage", "--samples", str(s2), "--data-dir", str(data), *form, "--dry-run")
        plan = [" ".join(step) for step in cmd_hpc.prestage_plan(args, ROOT)]
        check("prestage --batch-size: the download step runs all batches and does not consolidate", "--batch-size 200 --all-batches --no-consolidate" in plan[-1], plan[-1])
        check("prestage --batch-size: the compute command runs all batches (and so consolidates)", "--batch-size 200 --all-batches" in cmd_hpc.compute_command(args, data) and "--no-consolidate" not in cmd_hpc.compute_command(args, data))
    args = parse("hpc", "prestage", "--samples", str(s2), "--data-dir", str(data), "--dry-run", "--", "--batch-size", "50")
    check("prestage -- --batch-size N is treated the same way", "--all-batches" in " ".join(cmd_hpc.prestage_plan(args, ROOT)[-1]) and "--all-batches" in cmd_hpc.compute_command(args, data))
    args = parse("hpc", "prestage", "--samples", str(s2), "--data-dir", str(data), "--dry-run", "--", "--batch-size", "50", "--batch", "2")
    check("an explicit --batch is not turned into --all-batches", "--all-batches" not in cmd_hpc.compute_command(args, data), cmd_hpc.compute_command(args, data))
    args = parse("hpc", "prestage", "--samples", str(s2), "--data-dir", str(data), "--enable", "genomad", "plasme", "--dry-run")
    plan = [" ".join(step) for step in cmd_hpc.prestage_plan(args, ROOT)]
    check("prestage --enable installs each tool's own profile", any("install-tools genomad --yes" in x for x in plan) and any("install-tools plasme --yes" in x for x in plan), plan)
    command = cmd_hpc.compute_command(args, data)
    check("prestage --enable switches the tools on in the compute command", "--set RUN_GENOMAD=1" in command and "--set RUN_PLASME=1" in command, command)
    check("prestage --enable twice does not repeat a profile", len([x for x in plan if "install-tools genomad" in x]) == 1)
    code, text = capture(cmd_hpc.prestage_command, parse("hpc", "prestage", "--samples", str(s2), "--data-dir", str(data), "--enable", "nosuchtool", "--dry-run"), ROOT)
    check("prestage --enable refuses an unknown tool and names the known ones", code == 2 and "unknown tool" in text and "genomad" in text, text)
    for step in cmd_hpc.prestage_plan(parse("hpc", "prestage", "--samples", str(s2), "--data-dir", str(data), "--enable", "genomad", "--batch-size", "10"), ROOT):
        check("prestage step with --enable and --batch-size parses: " + " ".join(step[5:7]), parse(*step[5:]).command == step[5])
    args = parse("hpc", "prestage", "--samples", str(s2), "--data-dir", str(data))
    code, text = capture(cmd_hpc.prestage_command, args, ROOT, runner=lambda a: ran.append(a) or 0, environ=env)
    rec = json.loads((data / cmd_hpc.PRESTAGED).read_text())
    check("prestage writes .prestaged.json (accessions, bytes, dbs, host)", code == 0 and len(rec["accessions"]) == 2 and rec["bytes"] == 8 and rec["host"] == socket.gethostname() and rec["databases"], rec)
    (data / cmd_hpc.PRESTAGED).unlink()
    code, text = capture(cmd_hpc.prestage_command, args, ROOT, runner=lambda a: 7, environ=env)
    check("a failing step stops prestage with its exit code and no record", code == 7 and not (data / cmd_hpc.PRESTAGED).exists(), text)
    code, text = capture(cmd_hpc.prestage_command, parse("hpc", "prestage"), ROOT)
    check("prestage without a selection is refused", code == 2)

    # ------------------------------------------------------------ results show, logs
    rd = ws / "done" / "results"
    write(rd / "benchmark.leaderboard.tsv", "rank\tanalysis_track\ttask\ttool\tmean_f1\n1\tshort_read\tclassification\tplaton\t0.86\n2\tshort_read\tclassification\tgenomad\t0.5\n")
    write(rd / "tool_status.tsv", "sample\ttool\tstatus\treason\ns1\tplaton\tcompleted\t\ns1\tgenomad\tfailed\tboom\n")
    write(rd / "benchmark.warnings.tsv", "sample\twarning\tfired\ns1\tlow_depth\tyes\ns1\tother\tno\n")
    code, text = capture(cmd_hpc.results_show, ROOT, parse("results", "show", "--results-dir", str(rd), "--top", "1", "--tool-status"))
    check("results show: leaderboard top N, failures, warnings", code == 0 and "platon" in text and "FAILED genomad on s1" in text and "low_depth" in text and "other" not in text, text)
    code, text = capture(cmd_hpc.results_show, ROOT, parse("results", "show", "--results-dir", str(rd), "--tsv"))
    check("results show --tsv is tab separated", text.splitlines()[0].startswith("rank\tanalysis_track") and "platon" in text, text)
    code, text = capture(cmd_hpc.results_show, ROOT, parse("results", "show", "--results-dir", str(tmp / "nothing")))
    check("results show without a leaderboard is exit 1", code == 1, text)
    write(ws / "done" / "logs" / "run.latest.log", "one\ntwo\nthree\n")
    code, text = capture(cmd_hpc.logs_command, ROOT, parse("logs", "--study", "done", "-n", "2"))
    check("logs prints the last N lines", code == 0 and text.split() == ["two", "three"], text)
    seen = []

    def grow(_s):
        with open(ws / "done" / "logs" / "run.latest.log", "a") as h:
            h.write("four\n")
    code = cmd_hpc.logs_command(ROOT, parse("tail", "--study", "done", "-n", "1", "--follow"), out=seen.append, sleep=grow, max_polls=1)
    check("tail --follow prints new lines", seen == ["three", "four"], seen)
    write(rd / "run_events.jsonl", '{"event":"run_start","epoch":1}\n{"event":"run_end","epoch":2}\n')
    code, text = capture(cmd_hpc.logs_command, ROOT, parse("logs", "--study", "done", "--events"))
    check("logs --events formats the event stream", code == 0 and "run_end" in text, text)

    # ------------------------------------------------------------ status --exit-code
    def status_code(folder):
        return capture(cmd_hpc.status_command, parse("status", "--results-dir", str(folder), "--exit-code"), ROOT)

    st = ws / "st" / "results"
    ok_events = '{"event":"run_start","epoch":1}\n{"event":"stage_end","epoch":2,"exit":"0"}\n{"event":"run_end","epoch":3}\n'
    write(st / "run_events.jsonl", ok_events)
    check("finished clean = 0", status_code(st)[0] == 0, status_code(st))
    write(st / "tool_status.tsv", "sample\ttool\tstatus\ns1\tx\tfailed\n")
    check("finished with a failed tool = 1", status_code(st)[0] == 1)
    (st / "tool_status.tsv").unlink()
    write(st / "run_events.jsonl", '{"event":"run_start","epoch":1}\n{"event":"warning","epoch":2}\n{"event":"run_end","epoch":3}\n')
    check("finished with warnings = 1", status_code(st)[0] == 1)
    write(st / "run_events.jsonl", '{"event":"run_start","epoch":%d}\n' % time.time())
    write(st / ".run.lock", "pid=999999\n")
    write(st / ".run.lock.heartbeat", "")
    check("fresh heartbeat = running = 2", status_code(st)[0] == 2, status_code(st))
    os.utime(st / ".run.lock.heartbeat", (1, 1))
    check("stale = 3", status_code(st)[0] == 3, status_code(st))
    check("no run = 3", status_code(tmp / "nothing")[0] == 3)
    code, text = capture(cmd_hpc.status_command, parse("status", "--all"), ROOT)
    check("status --all lists studies, worst code wins", "done" in text and "planned" in text and code in (1, 3), (code, text))
    bd = ws / "planned" / "batches"
    state = batching.State(bd)
    for i in range(1, 5):
        state.update(f"b{i:04d}", state="done")
    check("batched: all done but not consolidated = 3", status_code(ws / "planned" / "results")[0] == 3, status_code(ws / "planned" / "results"))
    write(ws / "planned" / "results" / "consolidation.json", json.dumps({"partial": False}))
    check("batched: consolidated = 0", status_code(ws / "planned" / "results")[0] == 0, status_code(ws / "planned" / "results"))
    state.update("b0002", state="failed")
    check("batched: a failed batch = 1", status_code(ws / "planned" / "results")[0] == 1)
    write(bd / "b0002" / "logs" / "run.latest.log", "batch two log\n")
    code, text = capture(cmd_hpc.logs_command, ROOT, parse("logs", "--study", "planned"))
    check("logs of a batched study picks the newest batch log", code == 0 and "batch two log" in text and "b0002" in text, text)

    # ------------------------------------------------------------ headless open-report
    report = tmp / "benchmark.report.html"
    write(report, "<html></html>")
    os.environ["PLASBENCH_NO_BROWSER"] = "1"
    code, text = capture(cli.main, ["--project-root", str(ROOT), "open-report", "--report", str(report)])
    check("open-report headless: exit 2 and the path", code == 2 and str(report.resolve()) in text and "Opening report" not in text, (code, text))
    os.environ.pop("PLASBENCH_NO_BROWSER")
    check("linux without DISPLAY is headless", cmd_hpc.no_browser_reason({}, "linux") != "" and cmd_hpc.no_browser_reason({"DISPLAY": ":0"}, "linux") == "" and cmd_hpc.no_browser_reason({}, "win32") == "")

    # ------------------------------------------------------------ apptainer
    fake = tmp / "bin" / "apptainer"
    write(fake, "#!/bin/sh\necho apptainer version 1.3.0\n")
    os.chmod(fake, 0o755)
    which = lambda c: str(fake) if c == "apptainer" else None  # noqa: E731
    run = lambda a: subprocess.CompletedProcess(a, 0, "apptainer version 1.3.0\n", "")  # noqa: E731
    found = ar.detect(which, run)
    check("apptainer detected with version", found["exe"] == str(fake) and found["version"] == "1.3.0", found)
    check("singularity is the fallback and the alias", ar.detect(lambda c: "/x/singularity" if c == "singularity" else None, run)["name"] == "singularity" and ar.canonical("Singularity") == "apptainer" and ar.canonical("docker") is None)
    aenv = {"PLASBENCH_SIF_DIR": str(tmp / "sif"), "PLASBENCH_LOCAL_SETTINGS": str(tmp / "local.env")}
    calls = []
    code = ar.pull(ROOT, out=lambda t: None, environ=aenv, which=which, runner=lambda a, e: calls.append((a, e)) or 0)
    argv, penv = calls[0]
    check("pull: SIF in the configured folder from ghcr, cache beside it", code == 0 and argv[1] == "pull" and argv[-1].startswith("docker://ghcr.io/ubeffiong/plasbench:v") and argv[-2].startswith(str(tmp / "sif"))
          and penv["APPTAINER_CACHEDIR"].startswith(str(tmp / "sif")), argv)
    check("execute without the image is exit 2", ar.execute(ROOT, ["true"], environ=aenv, which=which, out=lambda t: None) == 2)
    check("doctor lists the missing image", [r["ok"] for r in ar.doctor(ROOT, aenv, which, run)] == [True, True, False])
    posix = {"DATA_DIR": "/proj/data", "RESULTS_DIR": "/proj/res", "LOG_DIR": "/proj/logs", "TMP_DIR": "/scratch/tmp", "PLASBENCH_DB_DIR": "/proj/db", "PLASBENCH_WORKSPACE": "/proj/ws",
             "NCBI_API_KEY": "SECRET123", "SAMPLE_SHEET": "/proj/s.tsv"}
    argv, renv, plan = ar.exec_argv(ROOT, ["bash", "scripts/run_all.sh", "0"], posix, sif="/img/p.sif", environ={"PLASBENCH_LOCAL_SETTINGS": "/none"}, cpus=4,
                                    exists=lambda p: True, isdir=lambda p: not str(p).endswith(".tsv"), makedirs=lambda *a, **k: None)
    joined = " ".join(argv)
    check("exec: unprivileged exec with binds for data, db, workspace, tmp", argv[1] == "exec" and "--containall" in argv and all(f"{p}:{p}" in joined for p in ("/proj/data", "/proj/db", "/proj/ws", "/scratch/tmp")) and "/proj/s.tsv:/proj/s.tsv:ro" in joined, joined)
    check("exec: command and image at the end", argv[-3:] == ["bash", "scripts/run_all.sh", "0"] and "/img/p.sif" in argv and "THREADS=4" in argv)
    check("exec: secret only in the environment", "SECRET123" not in joined and renv["APPTAINERENV_NCBI_API_KEY"] == "SECRET123")
    code, text = capture(cli.main, ["--project-root", str(ROOT), "runtime", "use", "singularity"])
    check("runtime use singularity saves apptainer", code == 0 and "PLASBENCH_RUNTIME=apptainer" in (tmp / "local.env").read_text(), (code, text))
    check("run chooses apptainer from the setting", cli.chosen_runtime(parse("run"), ROOT) == "apptainer")
    code, text = capture(cli.main, ["--project-root", str(ROOT), "runtime", "status"])
    check("runtime status for apptainer", code == 0 and "Runtime: apptainer" in text, text)
    check("--runtime conda overrides the setting", cli.chosen_runtime(parse("run", "--runtime", "conda"), ROOT) == "conda")
finally:
    os.environ.clear()
    os.environ.update(saved_env)
    shutil.rmtree(tmp, ignore_errors=True)

if FAILED:
    print("FAILED: " + ", ".join(FAILED))
    sys.exit(1)
print("OK: test_hpc_cmd")
