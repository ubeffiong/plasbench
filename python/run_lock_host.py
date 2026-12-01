#!/usr/bin/env python3
"""Is a run lock live or stale when the results folder may be shared between machines?

scripts/lib.sh decides a lock is live by `kill -0 <pid>`. That is only meaningful on the machine that wrote the lock: on a cluster two compute nodes see the same
results folder (NFS, Lustre, GPFS), and a pid that does not exist HERE says nothing about a run on ANOTHER node. This module is the decision, in one tested place:

  * the lock records `host=` (and `job=`); a lock without a host is treated as written by this machine (older runs);
  * same host: the pid decides (dead = stale); an alive pid whose heartbeat is older than the limit is a reused pid (stale);
  * another host: the pid is meaningless, only the heartbeat decides: fresh = live, old = stale, no heartbeat = unknown (refuse, never guess).

The limit is PLASBENCH_LOCK_STALE_SECONDS (default 600 here: a shared file system caches metadata for a while and a node can stall).
  python3 -I python/run_lock_host.py RESULTS_DIR      prints  live|stale|unknown <TAB> reason <TAB> host <TAB> job ; exit 0 live, 1 stale, 2 unknown, 3 no lock
Standard library only; Python 3.9 compatible.
"""
from __future__ import annotations

import os
import socket
import sys
import time

DEFAULT_STALE_SECONDS = 600


def stale_seconds(environ=None):
    value = (os.environ if environ is None else environ).get("PLASBENCH_LOCK_STALE_SECONDS", "")
    return int(value) if value.isdigit() else DEFAULT_STALE_SECONDS


def parse_lock(text):
    out = {}
    for line in (text or "").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip()
    return out


def pid_alive(pid):
    try:
        os.kill(int(pid), 0)
    except PermissionError:
        return True
    except (OSError, ValueError, OverflowError):
        return False
    return True


def decide(lock, heartbeat_age, hostname=None, alive=pid_alive, stale_after=None):
    """{'state': 'live'|'stale'|'unknown', 'reason': str, 'same_host': bool, 'host': str, 'job': str}.

    `lock` is the parsed .run.lock (pid, host, job ...), `heartbeat_age` seconds since the heartbeat file was touched (None = no heartbeat file)."""
    me = hostname or socket.gethostname()
    stale_after = DEFAULT_STALE_SECONDS if stale_after is None else stale_after
    host = (lock or {}).get("host", "")
    job = (lock or {}).get("job", "")
    pid = (lock or {}).get("pid", "")
    same = (not host) or host == me
    base = {"same_host": same, "host": host or me, "job": job}
    fresh = heartbeat_age is not None and heartbeat_age <= stale_after
    if same:
        if not pid:
            return dict(base, state="stale", reason="the lock names no pid")
        if not alive(pid):
            return dict(base, state="stale", reason=f"pid {pid} is not running on this machine ({me})")
        if heartbeat_age is not None and not fresh:
            return dict(base, state="stale", reason=f"pid {pid} exists but its heartbeat is {int(heartbeat_age)} s old (limit {stale_after} s): the pid was reused or the run was stopped")
        return dict(base, state="live", reason=f"pid {pid} is running on this machine")
    if heartbeat_age is None:
        return dict(base, state="unknown", reason=f"the lock was written on {host} (job {job or 'unknown'}) and has no heartbeat file: cannot tell from here; "
                                                   f"if that job is gone, remove the lock file yourself")
    if fresh:
        return dict(base, state="live", reason=f"the lock holder is on {host} (job {job or 'unknown'}); its heartbeat is {int(heartbeat_age)} s old")
    return dict(base, state="stale", reason=f"the lock holder was on {host} (job {job or 'unknown'}); its heartbeat is {int(heartbeat_age)} s old (limit {stale_after} s)")


def read(results_dir, now=None):
    """(lock dict or None, heartbeat age or None) for RESULTS_DIR/.run.lock."""
    now = time.time() if now is None else now
    path = os.path.join(results_dir, ".run.lock")
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lock = parse_lock(handle.read())
    except OSError:
        return None, None
    try:
        age = max(0.0, now - os.path.getmtime(path + ".heartbeat"))
    except OSError:
        age = None
    return lock, age


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: run_lock_host.py RESULTS_DIR", file=sys.stderr)
        return 64
    lock, age = read(args[0])
    if lock is None:
        print("none\tno lock\t\t")
        return 3
    verdict = decide(lock, age, stale_after=stale_seconds())
    print("\t".join((verdict["state"], verdict["reason"], verdict["host"], verdict["job"])))
    return {"live": 0, "stale": 1}.get(verdict["state"], 2)


if __name__ == "__main__":
    sys.exit(main())
