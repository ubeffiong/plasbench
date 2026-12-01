#!/usr/bin/env python3
"""python/hpc_env.py and python/run_lock_host.py against fake /proc and /sys trees: cgroup v2 and v1 (hierarchy minimum), scheduler variables, the answer is the
smallest candidate, scheduler and scratch detection, file system classes, and the lock decision matrix (same host, other host, heartbeat, pid reuse)."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(HERE, "..", "python")
sys.path.insert(0, PY)
import hpc_env as he  # noqa: E402
import run_lock_host as rl  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + name + ("" if ok else "  " + str(detail)))
    if not ok:
        FAILED.append(name)


def put(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as h:
        h.write(text)


MEMINFO = "MemTotal:       65536000 kB\nMemFree:        1000 kB\nMemAvailable:   32768000 kB\n"
GB = 1024 ** 3

with tempfile.TemporaryDirectory() as tmp:
    # ---- cgroup v2: job cgroup limits 4 CPUs, its parent slice 2 GB of memory, the job itself 8 GB -> the parent's 2 GB wins
    proc, sys_ = os.path.join(tmp, "p2", "proc"), os.path.join(tmp, "p2", "sys")
    put(proc, "self/cgroup", "0::/system.slice/job_1\n")
    put(proc, "meminfo", MEMINFO)
    put(sys_, "fs/cgroup/system.slice/job_1/cpu.max", "400000 100000\n")
    put(sys_, "fs/cgroup/system.slice/job_1/memory.max", str(8 * GB) + "\n")
    put(sys_, "fs/cgroup/system.slice/job_1/memory.current", str(1 * GB) + "\n")
    put(sys_, "fs/cgroup/system.slice/memory.max", str(2 * GB) + "\n")
    put(sys_, "fs/cgroup/memory.max", "max\n")
    cg = he.cgroup_limits(proc, sys_)
    check("v2: version", cg["version"] == 2, cg)
    check("v2: cpu quota 400000/100000 = 4", cg["cpus"] == 4.0, cg)
    check("v2: memory is the minimum over ancestors (parent 2 GB)", cg["memory_bytes"] == 2 * GB and cg["memory_at"] == "/system.slice", cg)
    a = he.allocation({}, proc, sys_, affinity=16, cpu_count=64)
    check("v2: cpus = min(64 cores, affinity 16, quota 4) = 4", a["cpus"] == 4 and "cgroup v2" in a["cpus_source"], a["cpus_source"])
    check("v2: mem_mb 2048 from the cgroup", a["mem_mb"] == 2048 and "cgroup v2" in a["mem_source"], (a["mem_mb"], a["mem_source"]))
    check("v2: available memory is limit - current = 1024 MB", a["mem_available_mb"] == 1024, a["mem_available_mb"])

    # ---- v2 'max' means unlimited
    proc3, sys3 = os.path.join(tmp, "p3", "proc"), os.path.join(tmp, "p3", "sys")
    put(proc3, "self/cgroup", "0::/\n")
    put(proc3, "meminfo", MEMINFO)
    put(sys3, "fs/cgroup/cpu.max", "max 100000\n")
    put(sys3, "fs/cgroup/memory.max", "max\n")
    cg = he.cgroup_limits(proc3, sys3)
    check("v2: max = unlimited", cg["cpus"] is None and cg["memory_bytes"] is None, cg)
    a = he.allocation({}, proc3, sys3, affinity=8, cpu_count=8)
    check("unlimited: host memory total is the answer", a["mem_mb"] == 64000 and a["mem_source"] == "host memory", a["mem_source"])

    # ---- cgroup path invisible under the mount (container): the mount root is read
    proc4, sys4 = os.path.join(tmp, "p4", "proc"), os.path.join(tmp, "p4", "sys")
    put(proc4, "self/cgroup", "0::/kubepods/pod/ctr\n")
    put(sys4, "fs/cgroup/memory.max", str(3 * GB) + "\n")
    cg = he.cgroup_limits(proc4, sys4)
    check("v2: namespace root fallback", cg["memory_bytes"] == 3 * GB and cg["notes"], cg)

    # ---- cgroup v1
    proc1, sys1 = os.path.join(tmp, "p1", "proc"), os.path.join(tmp, "p1", "sys")
    put(proc1, "self/cgroup", "4:cpu,cpuacct:/slurm/uid_1/job_9\n3:memory:/slurm/uid_1/job_9\n1:name=systemd:/x\n")
    put(proc1, "meminfo", MEMINFO)
    put(sys1, "fs/cgroup/cpu,cpuacct/slurm/uid_1/job_9/cpu.cfs_quota_us", "200000\n")
    put(sys1, "fs/cgroup/cpu,cpuacct/slurm/uid_1/job_9/cpu.cfs_period_us", "100000\n")
    put(sys1, "fs/cgroup/cpu,cpuacct/slurm/cpu.cfs_quota_us", "-1\n")
    put(sys1, "fs/cgroup/cpu,cpuacct/slurm/cpu.cfs_period_us", "100000\n")
    put(sys1, "fs/cgroup/memory/slurm/uid_1/job_9/memory.limit_in_bytes", "9223372036854771712\n")
    put(sys1, "fs/cgroup/memory/slurm/uid_1/memory.limit_in_bytes", str(4 * GB) + "\n")
    put(sys1, "fs/cgroup/memory/slurm/uid_1/job_9/memory.usage_in_bytes", str(GB) + "\n")
    cg = he.cgroup_limits(proc1, sys1)
    check("v1: version and cpu quota 2", cg["version"] == 1 and cg["cpus"] == 2.0, cg)
    check("v1: huge limit ignored, parent 4 GB used", cg["memory_bytes"] == 4 * GB and cg["memory_at"] == "/slurm/uid_1", cg)
    check("v1: memory usage read", cg["memory_current"] == GB, cg)

    # ---- no cgroup files at all
    cg = he.cgroup_limits(os.path.join(tmp, "nothing"), os.path.join(tmp, "nothing"))
    check("missing proc: nothing raises, nothing limited", cg["version"] is None and cg["cpus"] is None)

    # ---- scheduler variables: the smallest wins, with a source
    empty_p, empty_s = os.path.join(tmp, "e", "proc"), os.path.join(tmp, "e", "sys")
    put(empty_p, "meminfo", MEMINFO)
    cases = [
        ("SLURM_CPUS_PER_TASK", {"SLURM_CPUS_PER_TASK": "6", "SLURM_CPUS_ON_NODE": "12"}, 6),
        ("SLURM_CPUS_ON_NODE with suffix", {"SLURM_CPUS_ON_NODE": "5(x2)"}, 5),
        ("PBS_NCPUS", {"PBS_NCPUS": "3"}, 3),
        ("PBS_NUM_PPN", {"PBS_NUM_PPN": "7"}, 7),
        ("NCPUS", {"NCPUS": "9"}, 9),
        ("NSLOTS (SGE)", {"NSLOTS": "2"}, 2),
        ("LSB_DJOB_NUMPROC", {"LSB_DJOB_NUMPROC": "10"}, 10),
        ("OMP_NUM_THREADS", {"OMP_NUM_THREADS": "1"}, 1),
        ("affinity beats a bigger scheduler value", {"SLURM_CPUS_ON_NODE": "32"}, 16),
        ("garbage ignored", {"SLURM_CPUS_PER_TASK": "many"}, 16),
    ]
    for label, env, want in cases:
        a = he.allocation(env, empty_p, empty_s, affinity=16, cpu_count=64)
        check("cpus: " + label, a["cpus"] == want, (a["cpus"], a["cpus_source"]))
    check("source names the variable", "SLURM_CPUS_PER_TASK" in he.allocation({"SLURM_CPUS_PER_TASK": "6"}, empty_p, empty_s, affinity=16, cpu_count=64)["source"])
    mem_cases = [
        ("SLURM_MEM_PER_NODE MB", {"SLURM_MEM_PER_NODE": "16000"}, 16000),
        ("SLURM_MEM_PER_NODE G suffix", {"SLURM_MEM_PER_NODE": "8G"}, 8192),
        ("SLURM_MEM_PER_CPU x CPUS_PER_TASK", {"SLURM_MEM_PER_CPU": "2000", "SLURM_CPUS_PER_TASK": "4"}, 8000),
        ("SLURM_MEM_PER_CPU x CPUS_ON_NODE", {"SLURM_MEM_PER_CPU": "1000", "SLURM_CPUS_ON_NODE": "8"}, 8000),
        ("bigger than host: host wins", {"SLURM_MEM_PER_NODE": "999999999"}, 64000),
    ]
    for label, env, want in mem_cases:
        a = he.allocation(env, empty_p, empty_s, affinity=16, cpu_count=64)
        check("mem: " + label, a["mem_mb"] == want, (a["mem_mb"], a["mem_source"]))

    # ---- scheduler detection
    nowhere = lambda _c: None  # noqa: E731
    check("slurm job", he.scheduler({"SLURM_JOB_ID": "5", "SLURM_ARRAY_TASK_ID": "3"}, nowhere) == {"name": "slurm", "in_job": True, "job_id": "5", "array_task": "3", "commands": []})
    check("pbs job", he.scheduler({"PBS_JOBID": "12.srv"}, nowhere)["name"] == "pbs")
    check("sge job", he.scheduler({"SGE_ROOT": "/sge", "JOB_ID": "7", "SGE_TASK_ID": "undefined"}, nowhere)["array_task"] == "")
    check("lsf job", he.scheduler({"LSB_JOBID": "9"}, nowhere)["name"] == "lsf")
    login = he.scheduler({}, lambda c: "/usr/bin/sbatch" if c == "sbatch" else None)
    check("login node with sbatch: slurm, not in a job", login["name"] == "slurm" and not login["in_job"], login)
    check("no scheduler", he.scheduler({}, nowhere)["name"] == "none")
    check("job identity", he.job_identity({"SLURM_JOB_ID": "5", "SLURM_ARRAY_TASK_ID": "3"}) == "slurm:5_3")

    # ---- file systems
    mounts = [("/", "ext4"), ("/home", "nfs4"), ("/scratch", "lustre"), ("/gpfs/p", "gpfs"), ("/dev/shm", "tmpfs"), ("/beegfs", "beegfs"), ("/panfs", "panfs"), ("/weka", "wekafs"),
              ("/s", "fuse.sshfs")]
    for path, kind, klass in [("/home/u/x", "nfs4", "network"), ("/scratch/a/b", "lustre", "parallel"), ("/gpfs/p/q", "gpfs", "parallel"), ("/dev/shm/z", "tmpfs", "memory"),
                              ("/beegfs/a", "beegfs", "parallel"), ("/panfs/a", "panfs", "parallel"), ("/weka/a", "wekafs", "parallel"), ("/var/tmp", "ext4", "local"),
                              ("/s/a", "fuse.sshfs", "network")]:
        got = he.fs_type(path, mounts, resolve=False)
        check(f"fs {path} -> {kind}/{klass}", got == kind and he.fs_class(got) == klass, (got, he.fs_class(got)))
    put(tmp, "mounts/self/mounts", "rootfs / ext4 rw 0 0\nsrv:/h /home nfs4 rw 0 0\nl /my\\040scratch lustre rw 0 0\n")
    check("mount table parsed, octal escapes decoded", ("/my scratch", "lustre") in he.mount_table(os.path.join(tmp, "mounts")))

    # ---- scratch
    good = os.path.join(tmp, "node_local")
    os.makedirs(good)
    sc = he.scratch({"SLURM_TMPDIR": good, "TMPDIR": "/nonexistent-xyz"})
    check("scratch prefers SLURM_TMPDIR when writable", sc["path"] == good and sc["source"] == "SLURM_TMPDIR", sc)
    sc = he.scratch({"SLURM_TMPDIR": os.path.join(tmp, "missing"), "TMPDIR": good})
    check("scratch skips a missing SLURM_TMPDIR", sc["path"] == good and sc["source"] == "TMPDIR", sc)
    check("scratch candidates carry free space", all("free_bytes" in c for c in sc["candidates"]))
    check("quota hints never fail", he.quota_hints(which=lambda c: "/x/" + c, run=lambda argv: (_ for _ in ()).throw(OSError("boom"))) == [])

    # ---- the command line
    for what in ("cores", "mem-mb", "scheduler", "scratch", "json"):
        r = subprocess.run([sys.executable, "-I", os.path.join(PY, "hpc_env.py"), what], capture_output=True, text=True)
        check(f"cli {what} exits 0 and prints", r.returncode == 0 and (r.stdout.strip() != "" or what == "mem-mb"), (r.returncode, r.stderr))
    r = subprocess.run([sys.executable, "-I", os.path.join(PY, "hpc_env.py"), "json"], capture_output=True, text=True)
    doc = json.loads(r.stdout)
    check("json has allocation, scheduler and scratch", all(k in doc for k in ("allocation", "scheduler", "scratch", "cgroup")))
    r = subprocess.run([sys.executable, "-I", os.path.join(PY, "hpc_env.py"), "bogus"], capture_output=True, text=True)
    check("cli unknown word is exit 2", r.returncode == 2)

# ---- python/work_dir.py knows cluster file systems and prefers the scheduler's node-local folder
import work_dir  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    for kind in ("lustre", "gpfs", "beegfs", "panfs"):
        check(f"work_dir: {kind} is slow", work_dir.is_slow(kind))
    old = {k: os.environ.pop(k, None) for k in ("SLURM_TMPDIR", "PBS_TMPDIR", "PLASBENCH_FORCE_FS_TYPE")}
    try:
        os.environ["SLURM_TMPDIR"] = tmp
        got = work_dir.resolve("auto", "/proj/data", "s1", home="/home/u", mounts=[("/", "ext4"), ("/proj", "lustre")])
        check("work_dir auto on lustre uses SLURM_TMPDIR", got["scratch"] and got["dir"].startswith(tmp), got)
    finally:
        os.environ.pop("SLURM_TMPDIR", None)
        os.environ.update({k: v for k, v in old.items() if v is not None})

# ---- the lock decision matrix
alive = lambda pid: pid == "100"  # noqa: E731
me = "node1"
L = lambda **kw: dict({"pid": "100", "host": "node1", "job": "slurm:1"}, **kw)  # noqa: E731
matrix = [
    ("same host, pid alive, fresh heartbeat -> live", L(), 5, "live"),
    ("same host, pid alive, no heartbeat file -> live", L(), None, "live"),
    ("same host, pid alive, old heartbeat -> stale (pid reuse)", L(), 5000, "stale"),
    ("same host, pid dead -> stale", L(pid="200"), 1, "stale"),
    ("no host recorded, pid dead -> stale (older runs)", {"pid": "200"}, 1, "stale"),
    ("no host recorded, pid alive -> live", {"pid": "100"}, 1, "live"),
    ("other host, pid unknown here, fresh heartbeat -> live", L(host="node2", pid="200"), 30, "live"),
    ("other host, old heartbeat -> stale", L(host="node2", pid="100"), 601, "stale"),
    ("other host, no heartbeat -> unknown (never guess)", L(host="node2"), None, "unknown"),
    ("other host, exactly at the limit -> live", L(host="node2"), 600, "live"),
    ("no pid in lock -> stale", L(pid=""), 1, "stale"),
]
for label, lock, age, want in matrix:
    v = rl.decide(lock, age, me, alive=alive, stale_after=600)
    check("lock: " + label, v["state"] == want, v)
check("other-host verdict says so", rl.decide(L(host="node2"), 1, me, alive=alive)["same_host"] is False)
check("stale seconds default 600", rl.stale_seconds({}) == 600 and rl.stale_seconds({"PLASBENCH_LOCK_STALE_SECONDS": "90"}) == 90 and rl.stale_seconds({"PLASBENCH_LOCK_STALE_SECONDS": "x"}) == 600)
with tempfile.TemporaryDirectory() as tmp:
    check("no lock file", rl.read(tmp) == (None, None))
    put(tmp, ".run.lock", "pid=%d\nhost=elsewhere\njob=slurm:9\n" % os.getpid())
    put(tmp, ".run.lock.heartbeat", "")
    lock, age = rl.read(tmp)
    check("lock file and heartbeat age read", lock["host"] == "elsewhere" and age is not None and age < 60, (lock, age))
    r = subprocess.run([sys.executable, "-I", os.path.join(PY, "run_lock_host.py"), tmp], capture_output=True, text=True)
    check("cli: other host with fresh heartbeat is live (exit 0)", r.returncode == 0 and r.stdout.startswith("live"), (r.returncode, r.stdout))

if FAILED:
    print("FAILED: " + ", ".join(FAILED))
    sys.exit(1)
print("OK: test_hpc_env")
