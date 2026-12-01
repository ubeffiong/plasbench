"""Who is using which isolates of a shared data folder, so `plasbench clean` of one study never removes files another run is reading.

`plasbench run` writes DATA_DIR/.plasbench_in_use/<computer>-<pid>.json with the isolates of its sheet and refreshes it while it runs; the file is removed when
the run ends. Cleanup leaves those isolates alone. A record from this computer counts while its process is alive; one from another computer counts while it was
refreshed in the last STALE_SECONDS. Runs started directly with the shell scripts write no record. Standard library only; failures never stop a run.
"""
from __future__ import annotations

import contextlib
import csv
import json
import os
import socket
import threading
import time
from pathlib import Path

FOLDER = ".plasbench_in_use"
REFRESH_SECONDS = 60
STALE_SECONDS = 900


def sheet_samples(sheet) -> list:
    try:
        lines = [line for line in Path(sheet).read_text(encoding="utf-8-sig", errors="replace").splitlines() if line.strip() and not line.startswith("#")]
        return [(row.get("sample_id") or "").strip() for row in csv.DictReader(lines, delimiter="\t") if (row.get("sample_id") or "").strip()]
    except OSError:
        return []


@contextlib.contextmanager
def using(data_dir, sheet):
    """Hold a record for the isolates of `sheet` in `data_dir` for the length of the block."""
    path, stop = None, threading.Event()
    try:
        samples = sheet_samples(sheet)
        if samples and data_dir:
            folder = Path(data_dir) / FOLDER
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{socket.gethostname()}-{os.getpid()}.json"
            path.write_text(json.dumps({"host": socket.gethostname(), "pid": os.getpid(), "samples": samples}), encoding="utf-8")

            def refresh():
                while not stop.wait(REFRESH_SECONDS):
                    with contextlib.suppress(OSError):
                        os.utime(path)

            threading.Thread(target=refresh, daemon=True).start()
    except OSError:
        path = None
    try:
        yield
    finally:
        stop.set()
        if path is not None:
            with contextlib.suppress(OSError):
                path.unlink()


def busy_samples(data_dir) -> dict:
    """{sample: "pid N on HOST"} for the isolates other live runs are using. Dead records are removed."""
    from .jobrunner import pid_alive
    busy = {}
    folder = Path(data_dir) / FOLDER
    try:
        records = list(folder.glob("*.json"))
    except OSError:
        return busy
    for path in records:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            pid, host = int(record["pid"]), str(record["host"])
            age = time.time() - path.stat().st_mtime
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if host == socket.gethostname():
            if pid == os.getpid():
                continue
            live = pid_alive(pid)
        else:
            live = age < STALE_SECONDS
        if not live:
            with contextlib.suppress(OSError):
                path.unlink()
            continue
        for sample in record.get("samples") or []:
            busy[str(sample)] = f"pid {pid} on {host}"
    return busy
