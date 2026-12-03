#!/usr/bin/env python3
"""Resource planning: stage 4 runs isolates side by side only when the tools' memory fits; an explicit number of parallel isolates divides the memory; `hpc script` takes the
node size from the scheduler. No tool, scheduler or network is used."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))

import parallel_plan as pp  # noqa: E402
from plasbench import cmd_hpc  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


DEFAULT = {"RUN_MOB_RECON": "1", "RUN_PLATON": "1", "RUN_PLASMIDSPADES": "1"}
GB = 1024

print("stage 4 plan")
p = pp.plan_tools(6, 5 * GB, 100, DEFAULT)
check("a laptop (6 CPUs, 5 GB free) stays at one isolate", p["slots"] == 1 and p["threads"] == 6, p)
p = pp.plan_tools(64, 244 * GB, 200, DEFAULT)
check("64 CPUs and 244 GB: 16 isolates of 4 threads, plasmidSPAdes gets its share", p["slots"] == 16 and p["threads"] == 4 and p["memory_gb"] == 10, p)
p = pp.plan_tools(64, 100 * GB, 200, DEFAULT)
check("memory limits it before CPUs do", p["slots"] == int(100 * 0.85 // 10), p)
p = pp.plan_tools(64, 244 * GB, 3, DEFAULT)
check("never more slots than isolates", p["slots"] == 3, p)
p = pp.plan_tools(64, 244 * GB, 200, dict(DEFAULT, RUN_PLASMER="1"))
check("Plasmer's 32 GB floor drives the plan", p["slots"] == int(244 * 0.85 // 38) and "plasmer" in p["reason"], p)
p = pp.plan_tools(64, 244 * GB, 200, dict(DEFAULT, MAX_PARALLEL_TOOLS="3"))
check("tools run together add their memory and share the threads", p["slots"] * p["threads"] * 3 <= 64 and p["slots"] <= int(244 * 0.85 // 22), p)
p = pp.plan_tools(64, 244 * GB, 200, dict(DEFAULT, RUN_PLASMIDEC="1"))
check("a tool that builds its environment on first use keeps the stage at one isolate", p["slots"] == 1 and "plasmidec" in p["reason"], p)
p = pp.plan_tools(64, 244 * GB, 200, {"ONLY_TOOL": "mob_recon"})
check("ONLY_TOOL plans for that tool alone", p["slots"] == 16 and "mob_recon" in p["reason"], p)
check("a tool you added is assumed to need 8 GB", pp.tool_needs({"USER_TOOLS": "mine"})[0] == [("mine", 8.0, "assumed")], pp.tool_needs({"USER_TOOLS": "mine"}))
check("every built-in tool with a RUN_ switch has a memory row", not [r for r in __import__("plasbench_common").read_tsv_rows(ROOT / "config" / "tool_installers.tsv")
      if r["tool"] not in pp.tool_table() and r["tool"] not in ("flye_mob_recon", "plassembler", "hybracter_long", "hybracter_hybrid", "trycycler_mob_recon")])
r = subprocess.run([sys.executable, "-I", str(ROOT / "python" / "parallel_plan.py"), "plan", "--stage", "4", "--cpus", "32", "--available-mb", str(128 * GB), "--isolates", "50"],
                   capture_output=True, text=True, env=dict(os.environ, **DEFAULT))
check("the command line the shell calls works in isolated mode", r.returncode == 0 and r.stdout.split("\t")[0] == "8", r.stdout + r.stderr)

print("shell")
bash = shutil.which("bash")


def shell(script, **env):
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("MAX_PARALLEL", "PLASBENCH_", "THREADS", "MEMORY_GB", "PLASMIDSPADES", "ASSEMBLY_", "RUN_", "AUTO_"))}
    clean.update(PLASBENCH_TEST_AVAILABLE_MB=str(100 * GB), PLASBENCH_TEST_CPUS="32", PLASBENCH_LOCAL_SETTINGS="/nonexistent", PROJECT_ROOT=ROOT.as_posix(), **env)
    return subprocess.run([bash, "-c", script], capture_output=True, text=True, env=clean, cwd=str(ROOT), timeout=300)


show = 'source config/config.sh >/dev/null 2>&1; echo "MEM=$MEMORY_GB ASM=$ASSEMBLY_MEMORY_GB SPADES=$PLASMIDSPADES_MEMORY_GB"'
one = shell(show).stdout.split()
check("one isolate at a time: the whole budget (capped at 64 GB)", one[0] == "MEM=64", one)
four = shell(show, MAX_PARALLEL_SAMPLES="4").stdout.split()
check("four parallel isolates you asked for: the free memory is divided", four == ["MEM=20", "ASM=20", "SPADES=20"], four)
mine = shell(show, MAX_PARALLEL_SAMPLES="4", MEMORY_GB="50").stdout.split()
check("a MEMORY_GB you set is not divided", mine[0] == "MEM=50", mine)
with tempfile.TemporaryDirectory() as tmp:
    sheet = Path(tmp) / "sheet.tsv"
    sheet.write_bytes(("sample_id\tassembly_accession\tsra_run\n" + "".join(f"s{i}\tNA\tSRR\n" for i in range(12))).encode("utf-8"))   # bytes: the shell needs LF, and Python 3.9 has no write_text(newline=)
    apply = ('source config/config.sh >/dev/null 2>&1; HERE="$PROJECT_ROOT/scripts"; source scripts/lib.sh; export SAMPLE_SHEET="%s" RESULTS_DIR="%s" REQUIRE_CURATED_METADATA=0; '
             'auto_parallel_apply 4 >/dev/null 2>&1; echo "$MAX_PARALLEL_SAMPLES $THREADS $MOB_RECON_THREADS $PLASMIDSPADES_MEMORY_GB"') % (sheet.as_posix(), Path(tmp).as_posix())
    got = shell(apply)
    check("stage 4 applies the plan: 8 isolates, 4 threads each (per-tool threads follow), 10 GB for each plasmidSPAdes", got.stdout.split() == ["8", "4", "4", "10"], got.stdout + got.stderr[-400:])
    got = shell(apply, MAX_PARALLEL_SAMPLES="2")
    check("your own number of parallel isolates is not replaced", got.stdout.split()[0] == "2", got.stdout)
stage4 = (ROOT / "scripts" / "04_run_tools.sh").read_text(encoding="utf-8")
check("stage 4 asks for the plan unless AUTO_PARALLEL_STAGE4=0", 'if [[ "${AUTO_PARALLEL_STAGE4:-1}" == "1" ]]; then' in stage4 and "auto_parallel_apply 4" in stage4)

print("hpc script: node size from the scheduler")


class Done:
    def __init__(self, out, code=0):
        self.stdout, self.returncode = out, code


have = lambda name: "/usr/bin/" + name  # noqa: E731
n = cmd_hpc.node_size("slurm", "long", runner=lambda a: Done("64 256000\n128 1024000+\n"), which=have)
check("slurm: the smallest node of the partition", n and n[:2] == (64, 250) and "partition long" in n[2], n)
n = cmd_hpc.node_size("pbs", runner=lambda a: Done("n1\n     resources_available.ncpus = 32\n     resources_available.mem = 131072000kb\n\nn2\n     resources_available.ncpus = 48\n     resources_available.mem = 256gb\n"), which=have)
check("pbs: parsed from pbsnodes", n and n[:2] == (32, 125), n)
n = cmd_hpc.node_size("sge", runner=lambda a: Done("HOSTNAME ARCH NCPU NSOC NCOR NTHR LOAD MEMTOT MEMUSE SWAPTO SWAPUS\n---\nglobal - - - - - - - - - -\nc1 lx 40 2 20 40 0.1 188.8G 3G 0 0\n"), which=have)
check("sge: parsed from qhost", n and n[:2] == (40, 188), n)
check("no scheduler command, or a failing one: unknown", cmd_hpc.node_size("slurm", which=lambda n: None) is None and cmd_hpc.node_size("slurm", runner=lambda a: Done("", 1), which=have) is None)
cpus, mem, _secs, why, _per = cmd_hpc.derive_resources(ROOT, 200, environ={}, node=(64, 250, "test"))
check("a 64-CPU, 250 GB node: all 64 CPUs and the memory 16 assembly slots need", cpus == 64 and mem == 189 and any("--parallel-samples 16" in w for w in why), (cpus, mem, why))
cpus, mem, _s, why, _per = cmd_hpc.derive_resources(ROOT, 200, environ={}, node=(64, 100, "test"))
check("a node with less memory: the request stays inside it and fewer isolates run", mem <= 95 and any("--parallel-samples 8" in w for w in why), (cpus, mem, why))
cpus, mem, _s, _w, _per = cmd_hpc.derive_resources(ROOT, 3, environ={}, node=(128, 900, "test"))
check("a task of 3 isolates does not ask for the whole of a 128-CPU node", cpus == 12, cpus)
cpus, mem, _s, why, _per = cmd_hpc.derive_resources(ROOT, 200, environ={})
check("unknown node: the old 8 CPUs and 24 GB, said plainly", (cpus, mem) == (8, 24) and "could not be asked" in why[0], (cpus, mem, why[0]))
cpus, mem, _s, _w, _per = cmd_hpc.derive_resources(ROOT, 200, cpus=32, mem_gb=128, environ={}, node=(64, 250, "test"))
check("what you give wins over the node", (cpus, mem) == (32, 128), (cpus, mem))

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("RESOURCE PLANNING TESTS PASSED")
