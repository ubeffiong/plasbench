#!/usr/bin/env python3
"""What this job or login session may actually use: CPUs, memory, scratch space, scheduler, file systems.

On a cluster `nproc` and /proc/meminfo describe the whole node, not the slice the scheduler gave this job. This module works out the allocation the way a
careful person would: it reads the control-group limits of THIS process (cgroup v2 and v1, resolved through /proc/self/cgroup and honouring every parent
folder, the smallest limit wins), the scheduler's own variables (SLURM, PBS/Torque, SGE, LSF), the CPU affinity mask and OMP_NUM_THREADS, and answers with the
smallest of them and a sentence saying where that number came from.

  python3 -I python/hpc_env.py cores        usable CPU count (one integer)
  python3 -I python/hpc_env.py mem-mb       usable memory in MB (one integer; the host total when nothing limits it)
  python3 -I python/hpc_env.py scheduler    slurm | pbs | sge | lsf | none
  python3 -I python/hpc_env.py scratch      the node-local scratch folder to use (SLURM_TMPDIR, TMPDIR, PBS_TMPDIR, LOCAL_SCRATCH, /tmp)
  python3 -I python/hpc_env.py json         everything above as JSON, with sources, free space and file system types

Every function takes the roots it reads (`proc_root`, `sys_root`) and the environment as parameters so tests can point them at fake trees. Nothing here
raises on an unreadable file or a missing command: the answer is then simply "unknown" (None). Standard library only; Python 3.9 compatible.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

UNLIMITED = 1 << 60            # cgroup v1 reports "no limit" as a number near 2**63; anything this large means unlimited
LOCAL_FS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "f2fs", "jfs", "reiserfs", "overlay", "overlayfs", "apfs", "ntfs", "tmpfs", "ramfs"}
PARALLEL_FS = {"lustre", "gpfs", "beegfs", "panfs", "wekafs", "ceph", "cephfs", "glusterfs", "orangefs", "pvfs2", "ime", "daos"}
NETWORK_FS = {"nfs", "nfs3", "nfs4", "cifs", "smb3", "smbfs", "afs", "9p", "v9fs", "davfs", "sshfs"}
MEMORY_FS = {"tmpfs", "ramfs"}


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except (OSError, ValueError):
        return None


def _int(text):
    """The leading integer of a string such as '4', '4(x2)' or '4,2' ; None when there is none."""
    m = re.match(r"\s*(\d+)", str(text) if text is not None else "")
    return int(m.group(1)) if m else None


def _mem_mb(text):
    """SLURM memory text ('4000', '4G', '2048M', '1T') to MB; None when it is not a number."""
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*([kKmMgGtT]?)", str(text) if text is not None else "")
    if not m:
        return None
    unit = {"": 1.0, "k": 1 / 1024, "m": 1.0, "g": 1024.0, "t": 1024.0 * 1024}[m.group(2).lower()]
    return int(float(m.group(1)) * unit)


# ---------------------------------------------------------------- cgroups

def cgroup_membership(proc_root="/proc", pid="self"):
    """[(hierarchy_id, [controllers], path)] from <proc_root>/<pid>/cgroup. A v2 line is '0::/path' (no controllers)."""
    text = _read(os.path.join(proc_root, str(pid), "cgroup"))
    rows = []
    for line in (text or "").splitlines():
        parts = line.split(":", 2)
        if len(parts) == 3:
            rows.append((parts[0], [c for c in parts[1].split(",") if c], parts[2].strip() or "/"))
    return rows


def _ancestors(path):
    """'/a/b/c' -> ['/a/b/c', '/a/b', '/a', '/']: the folder itself then every parent, because a parent's limit binds its children."""
    parts = [p for p in path.split("/") if p]
    return ["/" + "/".join(parts[:i]) if i else "/" for i in range(len(parts), -1, -1)]


def _limits_over_chain(base, path, reader):
    """The values `reader(folder)` returns for the cgroup folder and every parent below `base`; None entries dropped."""
    found = []
    seen = set()
    for rel in _ancestors(path):
        folder = os.path.join(base, rel.lstrip("/"))
        if folder in seen:
            continue
        seen.add(folder)
        value = reader(folder)
        if value is not None:
            found.append((rel, value))
    return found


def _v2_cpu(folder):
    text = _read(os.path.join(folder, "cpu.max"))
    if not text:
        return None
    parts = text.split()
    if len(parts) >= 2 and parts[0] != "max":
        try:
            quota, period = float(parts[0]), float(parts[1])
        except ValueError:
            return None
        return quota / period if period > 0 else None
    return None


def _v2_mem(folder):
    text = _read(os.path.join(folder, "memory.max"))
    if text is None or text.strip() == "max":
        return None
    n = _int(text)
    return n if (n is not None and n < UNLIMITED) else None


def _v1_cpu_reader(folder):
    quota = _int(_read(os.path.join(folder, "cpu.cfs_quota_us")))
    period = _int(_read(os.path.join(folder, "cpu.cfs_period_us")))
    if quota is None or period is None or quota <= 0 or period <= 0:      # -1 means unlimited
        return None
    return quota / period


def _v1_mem(folder):
    n = _int(_read(os.path.join(folder, "memory.limit_in_bytes")))
    return n if (n is not None and 0 < n < UNLIMITED) else None


def _existing_base(sys_root, *names):
    for name in names:
        candidate = os.path.join(sys_root, "fs", "cgroup", name) if name else os.path.join(sys_root, "fs", "cgroup")
        if os.path.isdir(candidate):
            return candidate
    return None


def cgroup_limits(proc_root="/proc", sys_root="/sys"):
    """The control-group limits that bind this process.

    {'version': 2|1|None, 'cpus': float|None, 'cpus_at': path, 'memory_bytes': int|None, 'memory_at': path, 'memory_current': int|None, 'notes': [..]}
    Every folder from the process's own cgroup up to the root is read and the smallest limit is kept (a job's cgroup is usually a child of a slice that also has
    limits). When the path in /proc/self/cgroup does not exist under the mount (a cgroup namespace, a container) the mount root is read instead.
    """
    out = {"version": None, "cpus": None, "cpus_at": "", "memory_bytes": None, "memory_at": "", "memory_current": None, "notes": []}
    rows = cgroup_membership(proc_root)
    if not rows:
        return out
    v2 = next((r for r in rows if r[0] == "0" and not r[1]), None)
    if v2 is not None:
        base = _existing_base(sys_root, "")
        if base is None:
            return out
        out["version"] = 2
        path = v2[2]
        if not os.path.isdir(os.path.join(base, path.lstrip("/"))):
            out["notes"].append(f"cgroup {path} is not visible under {base}; reading the mount root (a container or cgroup namespace)")
            path = "/"
        cpus = _limits_over_chain(base, path, _v2_cpu)
        mem = _limits_over_chain(base, path, _v2_mem)
        if cpus:
            where, val = min(cpus, key=lambda kv: kv[1])
            out["cpus"], out["cpus_at"] = val, where
        if mem:
            where, val = min(mem, key=lambda kv: kv[1])
            out["memory_bytes"], out["memory_at"] = val, where
        out["memory_current"] = _int(_read(os.path.join(base, path.lstrip("/"), "memory.current")))
        return out
    # cgroup v1: one hierarchy per controller group
    for _hid, controllers, path in rows:
        names = set(controllers)
        if "cpu" in names:
            base = _existing_base(sys_root, "cpu,cpuacct", "cpu", "cpuacct,cpu")
            if base is not None:
                p = path if os.path.isdir(os.path.join(base, path.lstrip("/"))) else "/"
                found = _limits_over_chain(base, p, _v1_cpu_reader)
                if found:
                    where, val = min(found, key=lambda kv: kv[1])
                    out["cpus"], out["cpus_at"] = val, where
                    out["version"] = 1
        if "memory" in names:
            base = _existing_base(sys_root, "memory")
            if base is not None:
                p = path if os.path.isdir(os.path.join(base, path.lstrip("/"))) else "/"
                found = _limits_over_chain(base, p, _v1_mem)
                out["version"] = 1
                if found:
                    where, val = min(found, key=lambda kv: kv[1])
                    out["memory_bytes"], out["memory_at"] = val, where
                out["memory_current"] = _int(_read(os.path.join(base, p.lstrip("/"), "memory.usage_in_bytes")))
    return out


# ---------------------------------------------------------------- scheduler

def _condor_job(ad_path):
    """'cluster.proc' from the job ad HTCondor leaves in _CONDOR_JOB_AD, or '' when it cannot be read."""
    try:
        text = Path(ad_path).read_text(errors="replace") if ad_path else ""
    except OSError:
        return ""
    cluster = re.search(r"^ClusterId\s*=\s*(\d+)", text, re.M)
    proc = re.search(r"^ProcId\s*=\s*(\d+)", text, re.M)
    return f"{cluster.group(1)}.{proc.group(1) if proc else 0}" if cluster else ""


def scheduler(environ=None, which=shutil.which):
    """{'name': slurm|pbs|sge|lsf|condor|none, 'in_job': bool, 'job_id': str, 'array_task': str, 'commands': [available submit commands]}."""
    env = os.environ if environ is None else environ
    name, job, task = "none", "", ""
    if env.get("SLURM_JOB_ID") or env.get("SLURM_JOBID"):
        name, job, task = "slurm", env.get("SLURM_JOB_ID") or env.get("SLURM_JOBID", ""), env.get("SLURM_ARRAY_TASK_ID", "")
    elif env.get("PBS_JOBID"):
        name, job, task = "pbs", env["PBS_JOBID"], env.get("PBS_ARRAY_INDEX") or env.get("PBS_ARRAYID", "")
    elif env.get("SGE_ROOT") and env.get("JOB_ID"):
        name, job = "sge", env["JOB_ID"]
        task = env.get("SGE_TASK_ID", "") if env.get("SGE_TASK_ID", "undefined") != "undefined" else ""
    elif env.get("LSB_JOBID"):
        name, job, task = "lsf", env["LSB_JOBID"], env.get("LSB_JOBINDEX", "")
    elif env.get("_CONDOR_JOB_AD") or env.get("_CONDOR_SCRATCH_DIR"):
        name, job, task = "condor", _condor_job(env.get("_CONDOR_JOB_AD", "")), ""
    in_job = name != "none"
    commands = [c for c in ("sbatch", "qsub", "bsub", "condor_submit") if which(c)]
    if not in_job:
        if "sbatch" in commands:
            name = "slurm"
        elif "bsub" in commands:
            name = "lsf"
        elif "qsub" in commands:
            name = "sge" if env.get("SGE_ROOT") else "pbs"
        elif "condor_submit" in commands:
            name = "condor"
    return {"name": name, "in_job": in_job, "job_id": job, "array_task": task, "commands": commands}


def job_identity(environ=None):
    """A short string naming this job for a lock file: 'slurm:123_4', 'pbs:55.server', or ''."""
    s = scheduler(environ, which=lambda _c: None)
    if not s["in_job"]:
        return ""
    return f"{s['name']}:{s['job_id']}" + (f"_{s['array_task']}" if s["array_task"] else "")


# ---------------------------------------------------------------- the allocation

def host_memory(proc_root="/proc"):
    """{'total_mb', 'available_mb'} from <proc_root>/meminfo; None values when unreadable (macOS, Windows)."""
    text = _read(os.path.join(proc_root, "meminfo")) or ""
    got = {}
    for line in text.splitlines():
        m = re.match(r"(MemTotal|MemAvailable|MemFree):\s+(\d+)\s*kB", line)
        if m:
            got[m.group(1)] = int(m.group(2)) // 1024
    total = got.get("MemTotal")
    avail = got.get("MemAvailable", got.get("MemFree"))
    return {"total_mb": total, "available_mb": avail}


def _affinity():
    try:
        return len(os.sched_getaffinity(0))        # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return None


def allocation(environ=None, proc_root="/proc", sys_root="/sys", affinity=None, cpu_count=None):
    """The CPUs and memory this process may use.

    {'cpus': int, 'cpus_source': str, 'cpu_candidates': [(name, value)], 'mem_mb': int|None, 'mem_source': str, 'mem_candidates': [(name, value)],
     'mem_available_mb': int|None, 'source': str, 'scheduler': {...}, 'cgroup': {...}, 'host': {...}}
    The answer is the smallest candidate; a candidate that is absent or not a positive number is ignored. `affinity` and `cpu_count` replace the real calls (tests).
    """
    env = os.environ if environ is None else environ
    cg = cgroup_limits(proc_root, sys_root)
    cpus_c = []
    count = cpu_count if cpu_count is not None else (os.cpu_count() or 1)
    cpus_c.append(("os.cpu_count", int(count)))
    aff = affinity if affinity is not None else _affinity()
    if aff:
        cpus_c.append(("CPU affinity mask", int(aff)))
    if cg["cpus"] is not None:
        cpus_c.append((f"cgroup v{cg['version']} cpu quota ({cg['cpus_at']})", max(1, int(cg["cpus"]))))
    per_task = _int(env.get("SLURM_CPUS_PER_TASK"))
    on_node = _int(env.get("SLURM_CPUS_ON_NODE"))
    if per_task:
        cpus_c.append(("SLURM_CPUS_PER_TASK", per_task))
    if on_node:
        cpus_c.append(("SLURM_CPUS_ON_NODE", on_node))
    for var in ("PBS_NCPUS", "PBS_NUM_PPN", "NCPUS", "NSLOTS", "LSB_DJOB_NUMPROC"):
        n = _int(env.get(var))
        if n:
            cpus_c.append((var, n))
    omp = _int(env.get("OMP_NUM_THREADS"))
    if omp:
        cpus_c.append(("OMP_NUM_THREADS", omp))
    cpus_c = [(n, v) for n, v in cpus_c if v and v > 0]
    cpus_name, cpus = min(cpus_c, key=lambda kv: kv[1])

    host = host_memory(proc_root)
    mem_c = []
    if host["total_mb"]:
        mem_c.append(("host memory", host["total_mb"]))
    if cg["memory_bytes"] is not None:
        mem_c.append((f"cgroup v{cg['version']} memory limit ({cg['memory_at']})", cg["memory_bytes"] // (1024 * 1024)))
    node = _mem_mb(env.get("SLURM_MEM_PER_NODE"))
    if node:
        mem_c.append(("SLURM_MEM_PER_NODE", node))
    per_cpu = _mem_mb(env.get("SLURM_MEM_PER_CPU"))
    if per_cpu:
        n = per_task or on_node or cpus
        if on_node and per_task:
            n = max(per_task, 1) * max(_int(env.get("SLURM_NTASKS")) or 1, 1)
        mem_c.append((f"SLURM_MEM_PER_CPU x {n}", per_cpu * n))
    mem_c = [(n, v) for n, v in mem_c if v and v > 0]
    mem_mb, mem_name = (None, "unknown")
    if mem_c:
        mem_name, mem_mb = min(mem_c, key=lambda kv: kv[1])
    avail = host["available_mb"]
    if cg["memory_bytes"] is not None and cg["memory_current"] is not None:
        room = max(0, (cg["memory_bytes"] - cg["memory_current"]) // (1024 * 1024))
        avail = room if avail is None else min(avail, room)
    if mem_mb is not None and avail is not None:
        avail = min(avail, mem_mb)
    elif mem_mb is not None:
        avail = mem_mb
    return {"cpus": int(cpus), "cpus_source": cpus_name, "cpu_candidates": cpus_c,
            "mem_mb": mem_mb, "mem_source": mem_name, "mem_candidates": mem_c, "mem_available_mb": avail,
            "source": f"{cpus} CPU(s) from {cpus_name}; " + (f"{mem_mb} MB from {mem_name}" if mem_mb else "memory unknown"),
            "scheduler": scheduler(env), "cgroup": cg, "host": host}


# ---------------------------------------------------------------- file systems and scratch

def mount_table(proc_root="/proc"):
    """[(mountpoint, fstype)] from <proc_root>/self/mounts (octal escapes decoded)."""
    text = _read(os.path.join(proc_root, "self", "mounts")) or _read(os.path.join(proc_root, "mounts")) or ""
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            rows.append((re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), parts[1]), parts[2]))
    return rows


def fs_type(path, mounts=None, proc_root="/proc", resolve=True):
    """The file system type holding `path` (longest mount point that is a prefix), '' when unknown. PLASBENCH_FORCE_FS_TYPE overrides it (tests)."""
    forced = os.environ.get("PLASBENCH_FORCE_FS_TYPE")
    if forced:
        return forced
    rows = mount_table(proc_root) if mounts is None else mounts
    real = os.path.realpath(str(path)) if resolve else str(path)
    real = real.replace("\\", "/")
    best = ("", "")
    for point, kind in rows:
        pfx = point.rstrip("/") + "/"
        if (real == point or real.startswith(pfx) or point == "/") and len(point) >= len(best[0]):
            best = (point, kind)
    return best[1]


def fs_class(kind):
    """'parallel' (Lustre, GPFS, BeeGFS, ...), 'network' (NFS, SMB, FUSE), 'memory' (tmpfs), 'local' or 'unknown'."""
    k = (kind or "").lower()
    if not k:
        return "unknown"
    if k in PARALLEL_FS or k.startswith("fuse.") and k.split(".", 1)[1] in PARALLEL_FS:
        return "parallel"
    if k in NETWORK_FS or k.startswith("fuse.") or k == "fuse":
        return "network"
    if k in MEMORY_FS:
        return "memory"
    return "local"


def free_bytes(path, usage=shutil.disk_usage):
    probe = str(path)
    while probe and not os.path.exists(probe) and probe != os.path.dirname(probe):
        probe = os.path.dirname(probe)
    try:
        return usage(probe).free
    except (OSError, ValueError):
        return None


def writable(path):
    """True when `path` (or, for a folder that does not exist yet, its nearest existing parent) can be written."""
    probe = str(path)
    while probe and not os.path.exists(probe) and probe != os.path.dirname(probe):
        probe = os.path.dirname(probe)
    return bool(probe) and os.access(probe, os.W_OK | os.X_OK)


def describe_path(path, proc_root="/proc"):
    kind = fs_type(path, proc_root=proc_root)
    return {"path": str(path), "exists": os.path.exists(str(path)), "writable": writable(path), "fstype": kind, "class": fs_class(kind), "free_bytes": free_bytes(path)}


def scratch_candidates(environ=None):
    env = os.environ if environ is None else environ
    rows = []
    for var in ("SLURM_TMPDIR", "TMPDIR", "PBS_TMPDIR", "_CONDOR_SCRATCH_DIR", "LOCAL_SCRATCH"):
        if env.get(var):
            rows.append((var, env[var]))
    rows.append(("/tmp", "/tmp"))
    return rows


def scratch(environ=None, proc_root="/proc", min_free_gb=0.0):
    """The best node-local scratch folder: the first of SLURM_TMPDIR, TMPDIR, PBS_TMPDIR, LOCAL_SCRATCH, /tmp that exists and is writable.
    {'path', 'source', 'candidates': [described paths], 'note'}. A tmpfs scratch is RAM: it is flagged because it counts against the job's memory."""
    cands = []
    for source, path in scratch_candidates(environ):
        d = describe_path(path, proc_root)
        d["source"] = source
        cands.append(d)
    chosen = next((c for c in cands if c["exists"] and c["writable"] and (c["free_bytes"] or 0) >= min_free_gb * 2 ** 30), None) \
        or next((c for c in cands if c["exists"] and c["writable"]), None)
    note = ""
    if chosen and chosen["class"] == "memory":
        note = f"{chosen['path']} is a RAM file system (counts against the job's memory)"
    elif chosen and chosen["class"] in ("parallel", "network"):
        note = f"{chosen['path']} is on a shared {chosen['fstype']} file system, not node-local disk"
    return {"path": chosen["path"] if chosen else "", "source": chosen["source"] if chosen else "", "candidates": cands, "note": note}


def quota_hints(home=None, run=None, which=shutil.which, timeout=5):
    """Plain-text quota lines from `quota -s` and, when present, `lfs quota`. Never raises; [] when nothing is available."""
    home = home or os.path.expanduser("~")
    runner = run or (lambda argv: subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False))
    lines = []
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or ""
    attempts = []
    if which("quota"):
        attempts.append(["quota", "-s"])
    if which("lfs") and user:
        attempts.append(["lfs", "quota", "-h", "-u", user, home])
    for argv in attempts:
        try:
            res = runner(argv)
            text = (res.stdout or "").strip()
            if text:
                lines.append("$ " + " ".join(argv))
                lines += text.splitlines()[:8]
        except Exception:      # noqa: BLE001 - a missing or hanging quota tool must never fail the check
            continue
    return lines


def report(environ=None, proc_root="/proc", sys_root="/sys"):
    """Everything as one dict (what `json` prints)."""
    alloc = allocation(environ, proc_root, sys_root)
    sc = scratch(environ, proc_root)
    return {"scheduler": alloc["scheduler"], "allocation": {k: alloc[k] for k in ("cpus", "cpus_source", "cpu_candidates", "mem_mb", "mem_source", "mem_candidates", "mem_available_mb", "source")},
            "cgroup": alloc["cgroup"], "host": alloc["host"], "scratch": sc, "home": describe_path(os.path.expanduser("~"), proc_root)}


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    what = args[0] if args else "json"
    try:
        if what == "cores":
            print(allocation()["cpus"])
        elif what == "mem-mb":
            m = allocation()["mem_mb"]
            print(m if m is not None else "")
        elif what == "scheduler":
            print(scheduler()["name"])
        elif what == "scratch":
            print(scratch()["path"])
        elif what == "json":
            print(json.dumps(report(), indent=2, default=str))
        else:
            print("usage: hpc_env.py cores|mem-mb|scheduler|scratch|json", file=sys.stderr)
            return 2
    except Exception as exc:    # noqa: BLE001 - shell callers must get an answer, not a traceback
        print(f"hpc_env: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
