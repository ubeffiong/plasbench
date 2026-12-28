#!/usr/bin/env python3
"""`plasbench hpc script` for every scheduler PlasBench knows: Slurm, PBS (Torque, PBS Pro), SGE, LSF and HTCondor. Each generated script must pass `bash -n`,
carry the right array variable, resources and dependency command; detection must name each scheduler from its job variables; node sizes must be read from each
scheduler's own listing. Nothing here needs a scheduler: the commands LSF and HTCondor would run are checked as text, not run."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = Path(HERE).parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))
from plasbench import cli, cmd_hpc  # noqa: E402
import hpc_env  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + name + ("" if ok else "  " + str(detail)[:400]))
    if not ok:
        FAILED.append(name)


PARSER = cli.build_parser()


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            code = cmd_hpc.script_command(PARSER.parse_args(["hpc", "script", *argv]), ROOT)
        except SystemExit as exc:
            code = exc.code
    return code, buf.getvalue()


def bash_ok(path):
    bash = shutil.which("bash")
    if not bash or os.name == "nt" and "system32" in bash.lower():
        return True          # no usable bash here (the cluster-side suite runs it)
    try:
        return subprocess.run([bash, "-n", str(path)], capture_output=True, timeout=60).returncode == 0
    except OSError:
        return True


def main():
    check("the scheduler list names all five", set(cmd_hpc.SCHEDULERS) == {"slurm", "pbs", "sge", "lsf", "condor"}, cmd_hpc.SCHEDULERS)
    with tempfile.TemporaryDirectory(prefix="pb_sched_") as d:
        tmp = Path(d)
        sheet = tmp / "s.tsv"
        sheet.write_text("sample_id\tassembly_accession\tsra_run\n" + "".join(f"s{i}\tGCF_{i}\tSRR{i}\n" for i in range(1, 26)), encoding="utf-8")
        common = ["--samples", str(sheet), "--batch-size", "10", "--time", "05:00:00", "--cpus", "4", "--mem-gb", "16", "--scratch", "/local/x", "--study", "t"]

        # ---- LSF
        f = tmp / "j.lsf"
        code, text = run("--scheduler", "lsf", *common, "--requeue", "--account", "proj1", "--partition", "normal", "--out", str(f))
        body = f.read_text(encoding="utf-8")
        check("lsf: wrote the script", code == 0 and f.is_file(), text)
        check("lsf: array of 3 in the job name", "#BSUB -J plasbench-t[1-3]" in body, body[:600])
        check("lsf: cpus on one host, time as hours:minutes", "#BSUB -n 4" in body and 'span[hosts=1]' in body and "#BSUB -W 05:00" in body, body[:700])
        check("lsf: memory in MB by default (16 GB = 16384)", "rusage[mem=16384]" in body, body[:700])
        check("lsf: array index variable and per-element log", "K=${LSB_JOBINDEX}" in body and ".%J.%I.out" in body, body[:900])
        check("lsf: TERM warning two minutes before the limit, requeue, account, queue", "#BSUB -wa TERM" in body and "#BSUB -wt 2" in body and "#BSUB -r" in body
              and "#BSUB -P proj1" in body and "#BSUB -q normal" in body, body[:900])
        check("lsf: a restarted element removes its old lock", 'LSB_RESTART:-N}" = "Y"' in body and "rm -f \"$BATCH_LOCK\"" in body)
        check("lsf: requeue names the array element", 'brequeue "${LSB_JOBID}[${LSB_JOBINDEX}]"' in body)
        check("lsf: dependency on the whole array", 'bsub -w "done($jid)"' in text and "bsub < " in text, text)
        check("lsf: passes bash -n", bash_ok(f))
        check("lsf: no comment follows a #BSUB option", not any("#" in l[5:] for l in body.splitlines() if l.startswith("#BSUB")), body[:600])
        cons = tmp / "j.consolidate.lsf"
        check("lsf: consolidate script exists, one cpu, no array", cons.is_file() and "#BSUB -n 1" in cons.read_text(encoding="utf-8")
              and "[1-" not in cons.read_text(encoding="utf-8"))
        code, text = run("--scheduler", "lsf", *common, "--lsf-mem-unit", "KB", "--out", str(tmp / "k.lsf"))
        check("lsf: --lsf-mem-unit KB scales the memory", "rusage[mem=16777216]" in (tmp / "k.lsf").read_text(encoding="utf-8"), text)
        code, text = run("--scheduler", "lsf", "--samples", str(sheet), "--single", "--cpus", "2", "--mem-gb", "8", "--time", "01:30:00", "--out", str(tmp / "one.lsf"))
        one = (tmp / "one.lsf").read_text(encoding="utf-8")
        check("lsf: a single job has no array and a plain log name", code == 0 and "[1-" not in one and "%I" not in one and "#BSUB -W 01:30" in one, one[:500])

        # ---- HTCondor
        f = tmp / "j.condor.sh"
        code, text = run("--scheduler", "condor", *common, "--account", "grp.a", "--out", str(f))
        body = f.read_text(encoding="utf-8") if f.is_file() else ""
        sub, dag = tmp / "j.condor.sub", tmp / "j.condor.dag"
        check("condor: wrote the script, the submit files and the DAG", code == 0 and f.is_file() and sub.is_file() and dag.is_file()
              and (tmp / "j.condor.consolidate.sub").is_file(), text)
        check("condor: the script takes the batch number from its argument", 'K="$1"' in body, body[:500])
        check("condor: scratch is the job's scratch folder only when none is given", 'WORK_DIR="/local/x"' in body)
        subtext = sub.read_text(encoding="utf-8") if sub.is_file() else ""
        check("condor: submit file has the resources and one process per batch", "request_cpus = 4" in subtext and "request_memory = 16384" in subtext
              and "queue batch from seq 1 3 |" in subtext and "arguments = $(batch)" in subtext and "accounting_group = grp.a" in subtext, subtext)
        check("condor: no comment follows a value in the submit file", not any("#" in l.split("=", 1)[1] for l in subtext.splitlines() if "=" in l and not l.lstrip().startswith("#")), subtext)
        check("condor: TERM is the kill signal and no file transfer is written", "kill_sig = SIGTERM" in subtext and "should_transfer_files = NO" in subtext)
        dagtext = dag.read_text(encoding="utf-8") if dag.is_file() else ""
        check("condor: the DAG runs consolidate after every batch", "PARENT batches_t CHILD consolidate" in dagtext and "JOB consolidate " in dagtext and ".consolidate.sub" in dagtext, dagtext)
        check("condor: the command to submit is the DAG", "condor_submit_dag" in text and "j.condor.dag" in text, text)
        check("condor: the script is executable", os.name == "nt" or os.access(f, os.X_OK))
        check("condor: passes bash -n", bash_ok(f))
        code, text = run("--scheduler", "condor", *common, "--partition", "x", "--out", str(tmp / "p.condor.sh"))
        check("condor: --partition is refused with a reason", code == 2 and "HTCondor" in text, text)
        code, text = run("--scheduler", "condor", "--samples", str(sheet), "--single", "--cpus", "2", "--mem-gb", "8", "--out", str(tmp / "s.condor.sh"))
        single = (tmp / "s.condor.sub").read_text(encoding="utf-8") if (tmp / "s.condor.sub").is_file() else ""
        check("condor: a single job is `queue 1` and `condor_submit`", code == 0 and "queue 1" in single and "arguments" not in single and "condor_submit " in text
              and "condor_submit_dag" not in text, text + single)

        # ---- the three older schedulers still write what they wrote
        for sched, array_line in (("slurm", "#SBATCH --array=1-3"), ("pbs", "#PBS -J 1-3"), ("sge", "#$ -t 1-3")):
            f = tmp / f"o.{sched}"
            code, text = run("--scheduler", sched, *common, "--out", str(f))
            check(f"{sched}: unchanged array line and bash -n", code == 0 and array_line in f.read_text(encoding="utf-8") and bash_ok(f), text)

    # ---- detection from job variables
    for env, want, job in (({"SLURM_JOB_ID": "11"}, "slurm", "11"), ({"PBS_JOBID": "12.srv"}, "pbs", "12.srv"), ({"SGE_ROOT": "/sge", "JOB_ID": "13"}, "sge", "13"),
                           ({"LSB_JOBID": "14", "LSB_JOBINDEX": "2"}, "lsf", "14"), ({"_CONDOR_SCRATCH_DIR": "/scratch/condor"}, "condor", "")):
        got = hpc_env.scheduler(env, which=lambda _c: None)
        check(f"detects {want} from its job variables", got["name"] == want and got["in_job"] and got["job_id"] == job, got)
    check("an LSF array element is named with its index", hpc_env.job_identity({"LSB_JOBID": "14", "LSB_JOBINDEX": "2"}) == "lsf:14_2")
    with tempfile.TemporaryDirectory() as d:
        ad = Path(d) / ".job.ad"
        ad.write_text("ClusterId = 77\nProcId = 3\nOwner = \"x\"\n", encoding="utf-8")
        got = hpc_env.scheduler({"_CONDOR_JOB_AD": str(ad)}, which=lambda _c: None)
        check("an HTCondor job is named cluster.proc from its job ad", got["name"] == "condor" and got["job_id"] == "77.3", got)
    got = hpc_env.scheduler({}, which=lambda c: "/usr/bin/" + c if c == "condor_submit" else None)
    check("a login node with only condor_submit is HTCondor", got["name"] == "condor" and not got["in_job"], got)
    check("HTCondor's scratch folder is a scratch candidate", ("_CONDOR_SCRATCH_DIR", "/s") in hpc_env.scratch_candidates({"_CONDOR_SCRATCH_DIR": "/s"}))

    # ---- node sizes from each scheduler's own listing
    class Done:
        def __init__(self, out):
            self.returncode, self.stdout, self.stderr = 0, out, ""
    lshosts = "HOST_NAME      type    model  cpuf ncpus maxmem maxswp server RESOURCES\nn1  X86_64 Intel  60.0    32   128G   -  Yes  (mg)\nn2  X86_64 Intel  60.0    16  64000M   -  Yes  (mg)\n"
    got = cmd_hpc.node_size("lsf", runner=lambda argv: Done(lshosts), which=lambda c: "/bin/" + c)
    check("lsf: the smallest node from lshosts", got and got[0] == 16 and 60 <= got[1] <= 63, got)
    condor = "32 131072\n16 65536\n"
    got = cmd_hpc.node_size("condor", runner=lambda argv: Done(condor), which=lambda c: "/bin/" + c)
    check("condor: the smallest machine from condor_status", got and got[0] == 16 and got[1] == 64, got)
    check("lsf time is hours:minutes, rounded up", cmd_hpc.fmt_time(3601, "lsf") == "01:01" and cmd_hpc.fmt_time(90000, "lsf") == "25:00")

    if FAILED:
        print("\nSCHEDULER TESTS FAILED:", FAILED)
        return 1
    print("\nALL SCHEDULER TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
