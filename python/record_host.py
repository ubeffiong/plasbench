#!/usr/bin/env python3
"""
record_host.py -- which machine did this run use? One row per distinct host in results/run_hosts.tsv.

Runtimes and memory only mean something on a stated machine, and a cohort run in batches on a cluster can use several. This appends the CPU model, logical cores,
memory, operating system and kernel of the machine it runs on. The host name is never written: it only feeds a short hash (`host_id`), so two batches on the same
machine share an id and the file can be shared. A row is added once per host and stage. Nothing here changes a result.

  record_host.py --out results/run_hosts.tsv --stage 4
"""
import argparse
import csv
import hashlib
import os
import platform
import sys
from datetime import datetime, timezone

FIELDS = ["host_id", "recorded_at", "stage", "cpu_model", "logical_cores", "memory_gb", "os", "kernel"]


def cpu_model():
    try:
        with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or ""


def memory_gb():
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / 1_048_576, 1)
    except (OSError, ValueError, IndexError):
        pass
    return ""


def cores():
    try:
        return len(os.sched_getaffinity(0))      # what a scheduler or container lets this process use
    except (AttributeError, OSError):
        return os.cpu_count() or ""


def describe(stage):
    model, count, mem = cpu_model(), cores(), memory_gb()
    ident = hashlib.sha256("|".join(str(x) for x in (platform.node(), model, count, mem)).encode("utf-8")).hexdigest()[:12]
    return {"host_id": ident, "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "stage": stage, "cpu_model": model,
            "logical_cores": count, "memory_gb": mem, "os": platform.system() + " " + platform.release() if platform.system() else "", "kernel": platform.version()[:80]}


def record(out, stage, row=None):
    row = row or describe(stage)
    seen = set()
    if os.path.isfile(out):
        with open(out, newline="", encoding="utf-8") as handle:
            seen = {(r.get("host_id"), r.get("stage")) for r in csv.DictReader(handle, delimiter="\t")}
    if (row["host_id"], str(row["stage"])) in seen:
        return False
    new = not os.path.isfile(out) or os.path.getsize(out) == 0
    with open(out, "a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in FIELDS})
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    parser.add_argument("--stage", default="4")
    args = parser.parse_args(argv)
    added = record(args.out, args.stage)
    print(f"[record_host] {'recorded' if added else 'already recorded'} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
