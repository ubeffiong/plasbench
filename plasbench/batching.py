"""Batched runs: `plasbench run --batch-size N` splits a big cohort into batches, runs them one after another, and consolidates the results.

Why: a cohort of thousands of isolates (public-v4 has about 7,200) is too much for one run: the disk fills with reads, a crash loses the evening,
and one results folder is rewritten by every run. A batch run keeps each slice of N isolates in its own results folder, remembers which slices are
finished, and builds ONE union (python/consolidate_results.py) for the leaderboard and the report.

Layout (all inside the study; explicit --results-dir R uses R/batches and consolidates into R):

    <study>/batches/plan.json           how the sheet was cut (source sheet hash, batch size, order, one entry per batch)
    <study>/batches/state.json          pending | running | done | failed | partial per batch, counts, timestamps (atomic writes)
    <study>/batches/b0001/samples.tsv   this batch's rows: the sheet's own lines, byte for byte, behind a comment
    <study>/batches/b0001/results/      what the normal pipeline wrote for it;  .../logs/  its logs;  .lock  while a process runs it
    <study>/batches/superseded/<stamp>/ whatever an explicit --replan moved aside (never deleted)
    <study>/results/                    the consolidated union

A batch is run by re-invoking `python -m plasbench run` with the batch's sheet and results folder and every other option forwarded unchanged, so
the pipeline, its resume logic (finished isolates are reused) and its options behave exactly as in an ordinary run. Downloads stay in the shared data folder.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import os
import shlex
import socket
import subprocess
import sys
import time
from pathlib import Path

PY_DIR = Path(__file__).resolve().parent.parent / "python"
STATES = ("pending", "running", "done", "failed", "partial")
USABLE = ("done", "partial")
BATCH_DESTS = {"batch_size", "batch", "batches", "all_batches", "keep_going", "no_consolidate", "replan", "rerun_done", "plan_only"}
# Options that decide WHICH isolates run, or where the results go: the batch re-run gets its own sheet and folders instead.
CHILD_DROP = {"samples", "cohort", "max_isolates", "independent_truth_only", "isolate_order", "study", "study_location", "results_dir", "log_dir",
              "write_script", "open_report", "no_report_prompt", "keep_data_in_study", "data_dir", "cleanup_after_batch", "help", "submit_profile", "submit_yes",
              "organism", "date_field", "date_from", "date_to", "region", "country", "source_category", "source_study", "technology", "where", "include_missing"}
LOCK_WAIT_SECONDS = 30.0


class PlanMismatch(Exception):
    """The existing plan was made for a different sheet, batch size or order."""


class BatchBusy(Exception):
    """Another live process is running this batch."""


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def batch_id(index: int) -> str:
    return f"b{index:04d}"


# ----------------------------------------------------------------------------- files: atomic writes, locks
def atomic_write(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp{os.getpid()}")
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        handle.flush()
        try:
            os.fsync(handle.fileno())
        except OSError:
            pass
    os.replace(tmp, path)


def read_json(path: Path) -> dict:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def pid_alive(pid: int) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel.OpenProcess(0x1000, False, pid)       # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5               # access denied: it exists
        try:
            code = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class _FileLock:
    """An O_EXCL lock file naming its owner. A lock whose owner (same computer) is dead is taken over."""

    def __init__(self, path: Path, wait: float = 0.0, stale_after: float | None = None):
        self.path, self.wait, self.stale_after = Path(path), wait, stale_after
        self.held = False

    def _owner(self) -> dict:
        return read_json(self.path)

    def _stale(self) -> bool:
        owner = self._owner()
        if owner.get("host") == socket.gethostname() and isinstance(owner.get("pid"), int):
            return not pid_alive(owner["pid"])
        if self.stale_after is not None:
            try:
                return time.time() - self.path.stat().st_mtime > self.stale_after
            except OSError:
                return True
        return not owner            # unreadable / empty lock file: a writer died mid-write

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._stale():
                    victim = self.path.with_name(f"{self.path.name}.stale{os.getpid()}")
                    try:
                        os.replace(self.path, victim)
                        os.unlink(victim)
                    except OSError:
                        pass
                    continue
                if time.time() >= deadline:
                    raise BatchBusy(str(self.path))
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "host": socket.gethostname(), "started": now()}, handle)
            self.held = True
            return

    def release(self) -> None:
        if self.held:
            try:
                os.unlink(self.path)
            except OSError:
                pass
            self.held = False

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


def lock_owner(path: Path) -> dict | None:
    """The live owner of a batch lock ({'pid','host','started'}), or None when there is no lock or its owner is gone."""
    owner = read_json(path)
    if not owner:
        return None
    if owner.get("host") == socket.gethostname() and not pid_alive(owner.get("pid")):
        return None
    return owner


# ----------------------------------------------------------------------------- the sheet and the plan
def sheet_lines(raw: bytes):
    """(header, rows, sample-id column): comment/blank lines dropped, everything else as written."""
    header, rows = None, []
    for line in raw.split(b"\n"):
        if not line.strip() or line.lstrip().startswith(b"#"):
            continue
        if header is None:
            header = line
        else:
            rows.append(line)
    if header is None:
        raise ValueError("the sample sheet has no header row")
    columns = header.rstrip(b"\r").split(b"\t")
    return header, rows, columns.index(b"sample_id") if b"sample_id" in columns else 0


def content_sha(header: bytes, rows) -> str:
    digest = hashlib.sha256()
    for line in (header, *rows):
        digest.update(line.rstrip(b"\r") + b"\n")
    return digest.hexdigest()


def _ordered(header: bytes, rows, order: str):
    """The rows in the order they are cut: sheet order, or the balanced order computed ONCE over the whole sheet (never per batch)."""
    columns = header.rstrip(b"\r").decode("utf-8", "replace").split("\t")
    if order != "balanced" or "organism" not in columns:
        return list(rows)
    sys.path.insert(0, str(PY_DIR))
    from plasbench_common import balanced_order
    parsed = [dict(zip(columns, r.rstrip(b"\r").decode("utf-8", "replace").split("\t"))) for r in rows]
    return [rows[i] for i in balanced_order(parsed)]


def plan_identity(plan: dict) -> tuple:
    return (plan.get("source", {}).get("rows_sha256"), plan.get("batch_size"), plan.get("order"))


def _batch_bytes(i: int, n: int, size: int, total: int, count: int, name: str, header: bytes, chunk) -> bytes:
    """One batch's sheet: a comment, then the sheet's own header and row lines exactly as written (only a missing final newline is added)."""
    note = f"# PlasBench batch {i} of {n}: isolates {(i - 1) * size + 1}-{(i - 1) * size + count} of {total} of {name}\n".encode("utf-8")
    return note + b"".join(line + b"\n" for line in (header, *chunk))


def _write_batch_sheets(batches_dir: Path, header: bytes, ordered, plan: dict, source_name: str) -> None:
    n, size, total = len(plan["batches"]), plan["batch_size"], len(ordered)
    for entry in plan["batches"]:
        i = entry["index"]
        chunk = ordered[(i - 1) * size: i * size]
        data = _batch_bytes(i, n, size, total, len(chunk), source_name, header, chunk)
        path = batches_dir / entry["id"] / "samples.tsv"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sheet_sha256"]:
            tmp = path.with_name(f"{path.name}.tmp{os.getpid()}")
            tmp.write_bytes(data)
            os.replace(tmp, path)


def build_plan(sheet: Path, batch_size: int, order: str, filters_note: str, consolidated_rel: str) -> tuple:
    """(plan dict, header, ordered rows) for the sheet. Pure: writes nothing."""
    if batch_size < 1:
        raise ValueError("--batch-size must be a positive number")
    raw = Path(sheet).read_bytes()
    header, rows, idx = sheet_lines(raw)
    if not rows:
        raise ValueError(f"{sheet} has no isolates to run")
    ordered = _ordered(header, rows, order)
    ids = [r.rstrip(b"\r").split(b"\t")[idx].decode("utf-8", "replace").strip() for r in ordered]
    repeated = sorted(i for i, n in collections.Counter(ids).items() if n > 1)
    if repeated:
        raise ValueError(f"{Path(sheet).name} lists {len(repeated)} sample_id(s) more than once ({', '.join(repeated[:8])}{' ...' if len(repeated) > 8 else ''}): "
                         "the batches are cut by row, so such an isolate would be run in more than one batch. Remove the repeats (or give each row its own sample_id) and plan again")
    blank = sum(1 for i in ids if not i)
    if blank:
        raise ValueError(f"{Path(sheet).name} has {blank} row(s) with an empty sample_id: every isolate needs its own id before the sheet can be split into batches")
    entries = []
    n = -(-len(ordered) // batch_size)
    for i in range(1, n + 1):
        chunk = ordered[(i - 1) * batch_size: i * batch_size]
        ids_chunk = ids[(i - 1) * batch_size: i * batch_size]
        entry = {"id": batch_id(i), "index": i, "rows": len(chunk), "first": ids_chunk[0], "last": ids_chunk[-1], "sheet": f"{batch_id(i)}/samples.tsv"}
        sheet_data = _batch_bytes(i, n, batch_size, len(ordered), len(chunk), Path(sheet).name, header, chunk)
        entry["sheet_sha256"] = hashlib.sha256(sheet_data).hexdigest()
        entries.append(entry)
    plan = {
        "schema": 1,
        "created": now(),
        "source": {"name": Path(sheet).name, "path": str(Path(sheet).resolve()), "file_sha256": hashlib.sha256(raw).hexdigest(),
                   "rows_sha256": content_sha(header, rows), "rows": len(rows)},
        "order": order,
        "batch_size": batch_size,
        "filters": filters_note,
        "n_batches": n,
        "consolidated_dir": consolidated_rel,
        "batches": entries,
    }
    return plan, header, ordered


def ensure_plan(batches_dir: Path, sheet: Path, batch_size: int | None, order: str, filters_note: str = "", consolidated_rel: str = "../results",
                replan: bool = False, log=print) -> dict:
    """The plan for this sheet: the existing one when sheet, size and order are unchanged; a new one when there is none; otherwise PlanMismatch
    (never a silent re-split) unless replan=True, which moves the old plan, state and batch folders under superseded/<stamp>/ first."""
    batches_dir = Path(batches_dir)
    existing = read_json(batches_dir / "plan.json")
    if existing and batch_size is None:
        batch_size = existing["batch_size"]
    if batch_size is None:
        raise ValueError("give --batch-size N: there is no batch plan in this study yet")
    plan, header, ordered = build_plan(sheet, batch_size, order, filters_note, consolidated_rel)
    if existing:
        if plan_identity(existing) == plan_identity(plan):
            plan = {**existing, "filters": existing.get("filters", filters_note)}
            _write_batch_sheets(batches_dir, header, ordered, plan, Path(sheet).name)
            return plan
        if not replan:
            old = existing.get("source", {})
            raise PlanMismatch(
                f"this study already has a batch plan ({existing.get('n_batches')} batches of {existing.get('batch_size')}, order {existing.get('order')}, "
                f"sheet {old.get('name')} with {old.get('rows')} isolates, fingerprint {str(old.get('rows_sha256'))[:12]}) and the sheet, batch size or order "
                f"you gave now makes a different one ({plan['n_batches']} batches of {batch_size}, order {order}, {plan['source']['rows']} isolates, "
                f"fingerprint {plan['source']['rows_sha256'][:12]}). PlasBench never re-splits silently: finished batches are tied to the old split. "
                "Give the original options again, or add --replan to start a new plan (the old plan, state and batch folders are kept under "
                f"{batches_dir / 'superseded'}; `plasbench batches consolidate --from <that folder>/bNNNN/results` can still merge their results).")
        supersede(batches_dir, log)
    batches_dir.mkdir(parents=True, exist_ok=True)
    _write_batch_sheets(batches_dir, header, ordered, plan, Path(sheet).name)
    atomic_write(batches_dir / "plan.json", json.dumps(plan, indent=2) + "\n")
    atomic_write(batches_dir / "state.json", json.dumps({"schema": 1, "plan_sha": plan["source"]["rows_sha256"], "batches": {}}, indent=2) + "\n")
    return plan


def supersede(batches_dir: Path, log=print) -> Path:
    """Move the plan, the state and every batch folder aside (nothing is deleted). Refused while a batch is running."""
    for lock in sorted(batches_dir.glob("b*/.lock")):
        if lock_owner(lock):
            raise PlanMismatch(f"{lock.parent.name} is running right now (pid {read_json(lock).get('pid')}): stop it before --replan")
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    target = batches_dir / "superseded" / stamp
    n = 1
    while target.exists():
        n += 1
        target = batches_dir / "superseded" / f"{stamp}-{n}"
    target.mkdir(parents=True)
    moved = []
    for item in sorted(batches_dir.iterdir()):
        if item.name == "superseded":
            continue
        if item.name in ("plan.json", "state.json") or (item.is_dir() and item.name.startswith("b")):
            os.replace(item, target / item.name)
            moved.append(item.name)
    log(f"[plasbench] --replan: the old plan, state and batch folders ({len([m for m in moved if m.startswith('b')])} batches) were moved to {target}")
    return target


# ----------------------------------------------------------------------------- state
class State:
    """<batches>/state.json. Every change is a locked read-modify-write and an atomic replace, so two processes working on different batches
    never lose each other's update and a crash never leaves a half-written file."""

    def __init__(self, batches_dir: Path):
        self.dir = Path(batches_dir)
        self.path = self.dir / "state.json"

    def _lock(self):
        return _FileLock(self.dir / "state.lock", wait=LOCK_WAIT_SECONDS, stale_after=60.0)

    def load(self) -> dict:
        data = read_json(self.path)
        data.setdefault("batches", {})
        return data

    def get(self, bid: str) -> dict:
        return dict(self.load()["batches"].get(bid) or {"state": "pending"})

    def update(self, bid: str, **fields) -> dict:
        with self._lock():
            data = self.load()
            data.setdefault("schema", 1)
            entry = data["batches"].setdefault(bid, {"state": "pending"})
            entry.update(fields)
            atomic_write(self.path, json.dumps(data, indent=2, sort_keys=True) + "\n")
            return dict(entry)

    def reconcile(self, log=print) -> list:
        """A batch left 'running' by a process that no longer exists is marked partial (interrupted): it can be run again."""
        fixed = []
        for bid, entry in list(self.load()["batches"].items()):
            if entry.get("state") == "running" and not lock_owner(self.dir / bid / ".lock"):
                self.update(bid, state="partial", interrupted=True, finished=now(), note="the process running it ended without finishing (crash, kill or power loss)")
                fixed.append(bid)
                log(f"[plasbench] {bid} was left 'running' by a process that is gone; it is marked partial and will be run again (finished isolates are reused).")
        return fixed


def reads_only_done(results: Path, sheet: Path) -> set:
    """Reads-only isolates of the batch sheet on which a tool completed: they were never going to be scored, so they are finished, not failed."""
    wanted = set()
    try:
        with open(sheet, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="\t"):
                accession = (row.get("assembly_accession") or "").strip()
                if accession in ("", "NA") and (row.get("truth_source") or "").strip() != "self_assembled_hybrid":
                    wanted.add((row.get("sample_id") or "").strip())
        with open(Path(results) / "tool_status.tsv", encoding="utf-8", newline="") as handle:
            done = {r.get("sample") for r in csv.DictReader(handle, delimiter="\t") if r.get("status") in ("completed", "reused")}
    except OSError:
        return set()
    return wanted & done


def count_results(results: Path, expected_ids, sheet=None) -> tuple:
    """(isolates that got through, isolates that did not) for a batch's results folder: scored, or reads-only (from `sheet`) with a completed tool."""
    ok = set()
    path = Path(results) / "scores.tsv"
    try:
        with open(path, "rb") as handle:
            head = handle.readline().rstrip(b"\r\n").split(b"\t")
            col = head.index(b"sample") if b"sample" in head else 0
            for line in handle:
                parts = line.split(b"\t", col + 1)
                if len(parts) > col:
                    ok.add(parts[col].decode("utf-8", "replace"))
    except OSError:
        pass
    if sheet is not None:
        ok |= reads_only_done(results, sheet)
    expected = set(expected_ids)
    n_ok = len(ok & expected) if expected else len(ok)
    return n_ok, len(expected) - n_ok


def batch_ids_from_sheet(path: Path) -> list:
    header, rows, idx = sheet_lines(Path(path).read_bytes())
    return [r.rstrip(b"\r").split(b"\t")[idx].decode("utf-8", "replace").strip() for r in rows]


# ----------------------------------------------------------------------------- selection
def parse_batches(text: str, n: int) -> list:
    """'2-4,7' -> [2, 3, 4, 7]; every number must be 1..n."""
    out = []
    for part in str(text).replace(" ", "").split(","):
        if not part:
            continue
        try:
            if "-" in part:
                a, b = part.split("-", 1)
                lo, hi = int(a), int(b)
                if lo > hi:
                    raise ValueError
                out.extend(range(lo, hi + 1))
            else:
                out.append(int(part))
        except ValueError:
            raise ValueError(f"--batches {text!r}: use numbers and ranges such as 2-4,7") from None
    if not out:
        raise ValueError("--batches needs at least one batch number, for example 2-4,7")
    bad = [k for k in out if not 1 <= k <= n]
    if bad:
        raise ValueError(f"there is no batch {bad[0]}: this plan has batches 1 to {n}")
    return sorted(set(out))


def finished(entry) -> bool:
    """A batch that ran to its end: done, or partial only because some isolates produced no scores (not interrupted, exit 0)."""
    entry = entry or {}
    return entry.get("state") == "done" or (entry.get("state") == "partial" and not entry.get("interrupted") and entry.get("exit_code") == 0)


def select_batches(plan: dict, state: State, batch=None, batches=None, all_batches=False, rerun_done=False) -> list:
    n = len(plan["batches"])
    if batch is not None:
        picked = parse_batches(str(batch), n)
        if len(picked) != 1:
            raise ValueError("--batch takes one number; use --batches 2-4,7 for several")
    elif batches:
        picked = parse_batches(batches, n)
    elif all_batches:
        picked = list(range(1, n + 1))
    else:
        # --batch-size alone: the next batch that is not finished (batch 1 on a fresh plan)
        data = state.load()["batches"]
        nxt = next((e["index"] for e in plan["batches"] if not finished(data.get(e["id"]))), None)
        picked = [nxt] if nxt else []
    return picked


# ----------------------------------------------------------------------------- forwarding the options to the batch run
def _subparser(parser, name):
    import argparse
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return action.choices.get(name)
    return None


def forward_argv(args, parser, command: str, drop=(), extra=()) -> list:
    """The command line (after the program name) that repeats `args` for `command` (run or report): every option whose value differs from its default,
    minus `drop`, then `extra`. Built from the real parser's actions, so options added later are forwarded without changing this function."""
    import argparse
    sub = _subparser(parser, command)
    out = [command]
    stages = list(getattr(args, "stages", None) or [])
    out += stages
    drop = set(drop)
    for action in sub._actions:
        dest = action.dest
        if dest in drop or isinstance(action, (argparse._HelpAction, argparse._VersionAction)) or not action.option_strings:
            continue
        if not hasattr(args, dest):
            continue
        value = getattr(args, dest)
        if value is None or value == action.default:
            continue
        flag = next((o for o in action.option_strings if o.startswith("--")), action.option_strings[0])
        if isinstance(action, argparse._StoreTrueAction):
            if value:
                out.append(flag)
        elif isinstance(action, argparse._StoreFalseAction):
            if not value:
                out.append(flag)
        elif isinstance(action, argparse._AppendAction):
            for v in value:
                out += [flag, str(v)]
        elif action.nargs in ("*", "+") or isinstance(value, (list, tuple)):
            out += [flag, *[str(v) for v in value]]
        else:
            out += [flag, str(value)]
    out += [str(x) for x in extra]
    return out


def filter_dests() -> set:
    """The sheet-filter options (plasbench/sheet_filter.py), when that module exists: they select isolates, so a batch re-run must not repeat them."""
    try:
        from . import sheet_filter
        return set(getattr(sheet_filter, "FILTER_DESTS", ()) or ())
    except Exception:
        return set()


def child_argv(args, parser, root: Path, batch_sheet: Path, results: Path, logs: Path, data_dir) -> list:
    drop = CHILD_DROP | BATCH_DESTS | filter_dests()
    extra = ["--samples", str(batch_sheet), "--results-dir", str(results), "--log-dir", str(logs), "--no-report-prompt"]
    if data_dir:
        extra += ["--data-dir", str(data_dir)]
    rest = forward_argv(args, parser, "run", drop, extra)
    return [sys.executable, "-m", "plasbench", "--project-root", str(root), *rest]


def child_env(tmp_dir=None) -> dict:
    env = os.environ.copy()
    parent = str(Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = parent + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    if tmp_dir:
        env["TMP_DIR"] = str(tmp_dir)
    return env


# ----------------------------------------------------------------------------- cleanup hook (plasbench/cleanup.py, written separately)
def apply_cleanup(policy, root, data_dir, results_dir, samples) -> dict:
    """The one place that calls plasbench.cleanup. Degrades to a message when the module is not there."""
    try:
        from . import cleanup
    except ImportError:
        return {"applied": False, "message": "the cleanup module (plasbench/cleanup.py) is not installed in this PlasBench; nothing was removed"}
    try:
        result = cleanup.run(root, data_dir, results_dir, policy, apply=True, samples=samples)
    except Exception as exc:        # a failed cleanup never fails the batch
        return {"applied": False, "message": f"cleanup failed: {exc}"}
    result = result or {}
    return {"applied": True, "policy": policy, "freed_bytes": int(result.get("freed_bytes") or 0), "errors": len(result.get("errors") or [])}


def human_bytes(n) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


# ----------------------------------------------------------------------------- running
class Run:
    """Everything one `plasbench run ... --batch-size` needs; built by the command line (cli.py) and by the tests."""

    def __init__(self, args, parser, root, batches_dir, plan, results_dir, data_dir=None, tmp_dir=None, argv=None, log=print):
        self.args, self.parser, self.root = args, parser, Path(root)
        self.dir, self.plan = Path(batches_dir), plan
        self.results_dir, self.data_dir, self.tmp_dir = Path(results_dir), data_dir, tmp_dir
        self.argv = list(argv or [])
        self.log = log
        self.state = State(self.dir)

    def entry(self, k: int) -> dict:
        return self.plan["batches"][k - 1]

    def command_for(self, k: int, write_script=None) -> list:
        e = self.entry(k)
        cmd = child_argv(self.args, self.parser, self.root, self.dir / e["sheet"], self.dir / e["id"] / "results", self.dir / e["id"] / "logs", self.data_dir)
        if write_script:
            cmd += ["--write-script", str(write_script)]
        return cmd

    def run_batch(self, k: int) -> str:
        """Runs one batch; returns its final state. 'interrupted' is raised as KeyboardInterrupt after the state is saved."""
        e = self.entry(k)
        bid = e["id"]
        folder = self.dir / bid
        sheet_ids = batch_ids_from_sheet(folder / "samples.tsv")
        lock = _FileLock(folder / ".lock")
        try:
            lock.acquire()
        except BatchBusy:
            owner = read_json(folder / ".lock")
            self.log(f"[plasbench] {bid} is being run by another process (pid {owner.get('pid')} on {owner.get('host')}, since {owner.get('started')}); not starting it twice. "
                     f"If that process is gone for good, delete {folder / '.lock'}.")
            return "busy"
        interrupted = False
        code = None
        try:
            (folder / "results").mkdir(parents=True, exist_ok=True)
            (folder / "logs").mkdir(parents=True, exist_ok=True)
            self.state.update(bid, state="running", started=now(), finished=None, pid=os.getpid(), host=socket.gethostname(), exit_code=None,
                              interrupted=False, rows=e["rows"], note="")
            cmd = self.command_for(k)
            self.log(f"[plasbench] === {bid} ({k} of {len(self.plan['batches'])}): {e['rows']} isolates, {e['first']} .. {e['last']}  ->  {folder / 'results'}")
            proc = subprocess.Popen(cmd, cwd=self.root, env=child_env(self.tmp_dir))
            try:
                code = proc.wait()
            except KeyboardInterrupt:
                interrupted = True
                try:
                    proc.terminate()
                    proc.wait(timeout=60)
                except Exception:
                    proc.kill()
                code = proc.poll() if proc.poll() is not None else 130
        except BaseException as exc:
            # anything unexpected: leave a consistent state, then let it propagate
            n_ok, n_bad = count_results(folder / "results", sheet_ids, folder / "samples.tsv")
            self.state.update(bid, state="partial" if n_ok else "failed", finished=now(), interrupted=True, n_ok=n_ok, n_failed=n_bad, note=f"stopped: {type(exc).__name__}")
            lock.release()
            raise
        n_ok, n_bad = count_results(folder / "results", sheet_ids, folder / "samples.tsv")
        if interrupted:
            final = "partial" if n_ok else "failed"
        elif code != 0:
            final = "partial" if n_ok else "failed"     # scored isolates are kept and consolidated; the exit code still reports the problem
        elif n_bad:
            final = "partial"
        else:
            final = "done"
        fields = dict(state=final, finished=now(), exit_code=code, n_ok=n_ok, n_failed=n_bad, interrupted=interrupted,
                      note=("interrupted by Ctrl-C" if interrupted else (f"exit code {code}" if code else (f"{n_bad} isolate(s) produced no scores" if n_bad else ""))))
        self.state.update(bid, **fields)
        cleanup_policy = getattr(self.args, "cleanup_after_batch", None)
        if final == "done" and cleanup_policy:
            samples = sheet_ids
            result = apply_cleanup(cleanup_policy, self.root, self.data_dir, folder / "results", samples)
            self.state.update(bid, cleanup=result)
            if result.get("applied"):
                self.log(f"[plasbench] {bid}: cleanup '{cleanup_policy}' freed {human_bytes(result['freed_bytes'])}" + (f" ({result['errors']} error(s))" if result["errors"] else ""))
            else:
                self.log(f"[plasbench] {bid}: cleanup '{cleanup_policy}' was not applied: {result.get('message')}")
        lock.release()
        self.log(f"[plasbench] {bid}: {final} ({n_ok} isolates scored, {n_bad} without scores" + (f", exit code {code}" if code else "") + ")")
        if interrupted:
            raise KeyboardInterrupt
        return final


def run_selected(run: Run, picked: list, keep_going=False, rerun_done=False) -> dict:
    """Run the picked batches in order. Returns {'results': {k: state}, 'exit': code}. Stops at the first failed batch unless keep_going."""
    run.state.reconcile(run.log)
    results, exit_code = {}, 0
    for k in picked:
        bid = run.entry(k)["id"]
        if run.state.get(bid).get("state") == "done" and not rerun_done:
            run.log(f"[plasbench] {bid} is already done; skipped (--rerun-done runs it again).")
            results[k] = "done"
            continue
        try:
            final = run.run_batch(k)
        except KeyboardInterrupt:
            run.log("[plasbench] Interrupted. State is saved: run the same command again to continue; finished isolates are reused.")
            results[k] = "partial"
            return {"results": results, "exit": 130}
        results[k] = final
        if final in ("failed", "busy") or (final == "partial" and (run.state.get(bid).get("exit_code") or 0) != 0):
            exit_code = 1
            if not keep_going:
                run.log(f"[plasbench] {bid} {'failed' if final == 'failed' else 'could not start'}: stopping (add --keep-going to continue with the next batch).")
                break
    return {"results": results, "exit": exit_code}


# ----------------------------------------------------------------------------- status and the next command
def coverage(batches_dir: Path, plan: dict) -> dict:
    """What the batch sheets on disk really hold: every isolate of the plan exactly once. Read-only. ok is False when a sheet is missing or was edited, an isolate
    is in two batches, an isolate is in none, or the number of isolates differs from the plan."""
    batches_dir = Path(batches_dir)
    counts, problems, found = collections.Counter(), [], 0
    for entry in plan.get("batches", []):
        path = batches_dir / entry["sheet"]
        try:
            raw = path.read_bytes()
        except OSError:
            problems.append(f"{entry['id']}: the batch sheet is missing")
            continue
        if entry.get("sheet_sha256") and hashlib.sha256(raw).hexdigest() != entry["sheet_sha256"]:
            problems.append(f"{entry['id']}: the batch sheet was changed after the plan was made")
        _header, rows, idx = sheet_lines(raw)
        ids = [r.rstrip(b"\r").split(b"\t")[idx].decode("utf-8", "replace").strip() for r in rows]
        found += len(ids)
        counts.update(ids)
        if len(ids) != entry.get("rows"):
            problems.append(f"{entry['id']}: {len(ids)} isolates, the plan says {entry.get('rows')}")
    twice = sorted(i for i, n in counts.items() if n > 1)
    planned = int((plan.get("source") or {}).get("rows") or 0)
    if twice:
        problems.append(f"{len(twice)} isolate(s) are in more than one batch ({', '.join(twice[:5])}{' ...' if len(twice) > 5 else ''})")
    if planned and found != planned:
        problems.append(f"the batches hold {found} isolates, the sheet had {planned}")
    return {"ok": not problems, "isolates": found, "distinct": len(counts), "in_more_than_one_batch": len(twice), "planned": planned, "problems": problems}


def status(batches_dir: Path) -> dict:
    """The plan and the state side by side, without changing anything. 'running' only when its process is alive; else 'interrupted'."""
    batches_dir = Path(batches_dir)
    plan = read_json(batches_dir / "plan.json")
    if not plan:
        return {"plan": None, "batches": [], "dir": str(batches_dir)}
    data = State(batches_dir).load()["batches"]
    rows, totals = [], {s: 0 for s in STATES}
    for e in plan["batches"]:
        s = dict(data.get(e["id"]) or {"state": "pending"})
        shown = s.get("state", "pending")
        if shown == "running":
            owner = lock_owner(batches_dir / e["id"] / ".lock")
            if not owner:
                shown = "interrupted"
        totals[s.get("state", "pending")] = totals.get(s.get("state", "pending"), 0) + 1
        rows.append({"id": e["id"], "index": e["index"], "rows": e["rows"], "first": e["first"], "last": e["last"], "state": shown,
                     "n_ok": s.get("n_ok"), "n_failed": s.get("n_failed"), "started": s.get("started"), "finished": s.get("finished"),
                     "note": s.get("note") or "", "cleanup": s.get("cleanup")})
    cons = read_json(batches_dir / plan.get("consolidated_dir", "../results") / "consolidation.json")
    return {"dir": str(batches_dir), "plan": {k: plan[k] for k in ("batch_size", "order", "n_batches", "filters", "created", "source") if k in plan},
            "batches": rows, "totals": totals, "coverage": coverage(batches_dir, plan),
            "consolidated": ({"label": cons.get("label"), "partial": cons.get("partial"), "n_samples": cons.get("n_samples"),
                              "batches_included": cons.get("batches_included")} if cons else None)}


def format_status(info: dict) -> str:
    if not info.get("plan"):
        return f"No batch plan in {info['dir']}. Start one with: plasbench run --cohort NAME --batch-size N"
    lines = []
    src = info["plan"]["source"]
    total = sum(b["rows"] for b in info["batches"])
    lines.append(f"Batches in {info['dir']}")
    lines.append(f"  {info['plan']['n_batches']} batches of up to {info['plan']['batch_size']} isolates ({total} isolates of {src.get('name')}, order {info['plan']['order']})")
    lines.append("")
    lines.append(f"  {'batch':<7}{'isolates':>9}  {'state':<12}{'scored':>7}{'missing':>8}  {'finished':<21} note")
    for b in info["batches"]:
        freed = ""
        if b.get("cleanup") and b["cleanup"].get("applied"):
            freed = f"cleanup freed {human_bytes(b['cleanup'].get('freed_bytes'))}"
        note = "; ".join(x for x in (b["note"], freed) if x)
        lines.append(f"  {b['id']:<7}{b['rows']:>9}  {b['state']:<12}{'' if b['n_ok'] is None else b['n_ok']:>7}{'' if b['n_failed'] is None else b['n_failed']:>8}  {(b['finished'] or ''):<21} {note}")
    t = info["totals"]
    lines.append("")
    lines.append("  " + ", ".join(f"{t.get(s, 0)} {s}" for s in STATES if t.get(s)) + ("" if sum(t.values()) == info["plan"]["n_batches"] else f", {info['plan']['n_batches'] - sum(t.values())} pending"))
    cov = info.get("coverage") or {}
    if cov.get("ok"):
        lines.append(f"  Coverage: checked from the batch sheets: all {cov['distinct']} isolates are in exactly one batch")
    elif cov:
        lines.append("  Coverage: PROBLEM, " + "; ".join(cov.get("problems") or ["unknown"]))
    cons = info.get("consolidated")
    lines.append("  Consolidated results: " + (f"{cons['label'] or 'complete'} ({cons['n_samples']} isolates)" if cons else "not built yet (plasbench batches consolidate)"))
    return "\n".join(lines)


def strip_selectors(argv) -> list:
    """The user's own command line without --batch K / --batches X / --all-batches / --replan, for 'the exact command to continue'."""
    out, skip = [], False
    for tok in argv:
        if skip:
            skip = False
            continue
        if tok in ("--batch", "--batches"):
            skip = True
            continue
        if tok.startswith(("--batch=", "--batches=")) or tok in ("--all-batches", "--replan", "--plan-only"):
            continue
        out.append(tok)
    return out


def next_command(argv, program="plasbench") -> str:
    return shlex.join([program, *strip_selectors(argv), "--all-batches"])


# ----------------------------------------------------------------------------- consolidation (calls python/consolidate_results.py, then the normal report)
def consolidate(root, batches_dir, out_dir, parser=None, args=None, data_dir=None, tmp_dir=None, from_dirs=(), sheets=(), prefer=None,
                no_aggregate=False, copy=False, log=print) -> int:
    """Merge the batches (and any --from folders) into out_dir, then rebuild stage 6 and the report over the union with the normal `plasbench report`."""
    script = PY_DIR / "consolidate_results.py"
    cmd = [sys.executable, str(script), "--out", str(out_dir), "--no-aggregate"]
    if batches_dir and (Path(batches_dir) / "plan.json").is_file():
        cmd += ["--batches-dir", str(batches_dir)]
    for d in from_dirs:
        cmd += ["--from", str(d)]
    for s in sheets:
        cmd += ["--sheet", str(s)]
    if prefer:
        cmd += ["--prefer", prefer]
    if copy:
        cmd.append("--copy")
    code = subprocess.run(cmd, cwd=root, env=child_env(tmp_dir)).returncode
    if code != 0 or no_aggregate:
        return code
    drop = CHILD_DROP | BATCH_DESTS | filter_dests() | {"stages", "cleanup"}   # `report` has no --cleanup: each batch already cleaned after its own run
    extra = ["--results-dir", str(out_dir), "--samples", str(Path(out_dir) / "samples.tsv"), "--no-report-prompt"]
    if data_dir:
        extra += ["--data-dir", str(data_dir)]
    if args is not None and parser is not None:
        rest = forward_argv(args, parser, "report", drop, extra)
    else:
        rest = ["report", *extra]
    log("[plasbench] Building the leaderboard and report over the consolidated results ...")
    code = subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(root), *rest], cwd=root, env=child_env(tmp_dir)).returncode
    if code == 0:
        subprocess.run([sys.executable, str(script), "--out", str(out_dir), "--banner-only"], cwd=root, env=child_env(tmp_dir))
    return code


# ----------------------------------------------------------------------------- the `run` side, called from cli.py
def add_batch_options(command_parser) -> None:
    group = command_parser.add_argument_group("batches (a big cohort in slices, then one consolidated report; docs/BATCHES.md)")
    group.add_argument("--batch-size", type=int, metavar="N",
                       help="Split the isolates (after any filters and --max-isolates) into batches of N and run the next unfinished one (batch 1 on a fresh study). "
                            "The plan, each batch's sheet and results folder, and what is finished are kept in <study>/batches. The rest is printed with the exact command to continue.")
    group.add_argument("--batch", type=int, metavar="K", help="Run batch number K of the plan.")
    group.add_argument("--batches", metavar="LIST", help="Run these batches in order, for example 2-4,7.")
    group.add_argument("--all-batches", action="store_true",
                       help="Run every batch that is not finished, one after the other, then consolidate. Stops at the first failed batch unless --keep-going.")
    group.add_argument("--keep-going", action="store_true", help="With several batches: carry on with the next batch when one fails (the exit status is still non-zero).")
    group.add_argument("--no-consolidate", action="store_true", help="Do not build the consolidated results and report when all batches are done (run `plasbench batches consolidate` yourself).")
    group.add_argument("--replan", action="store_true",
                       help="Accept a new batch plan when the sheet, filters, batch size or order changed. The old plan, state and batch folders are moved to batches/superseded/, never deleted.")
    group.add_argument("--rerun-done", action="store_true", help="Run a selected batch again even though it is done (finished isolates are reused by the pipeline).")
    group.add_argument("--plan-only", action="store_true", help="Write the batch plan and print it; run nothing (what `plasbench batches plan` does).")


def wants_batches(args) -> bool:
    return bool(getattr(args, "batch_size", None) or getattr(args, "batch", None) or getattr(args, "batches", None) or getattr(args, "all_batches", False)
                or getattr(args, "plan_only", False))


def filters_note(args) -> str:
    parts = []
    for name in ("cohort", "samples", "max_isolates", "independent_truth_only", "isolate_order"):
        value = getattr(args, name, None)
        if value not in (None, False, ""):
            parts.append(f"--{name.replace('_', '-')} {value}" if value is not True else f"--{name.replace('_', '-')}")
    for name in sorted(filter_dests()):
        value = getattr(args, name, None)
        if value not in (None, False, "", []):
            parts.append(f"--{name.replace('_', '-')} {value}")
    return " ".join(parts)


def command_run(args, parser, root, argv, study_folder, source_sheet, results_dir, data_dir, tmp_dir) -> int:
    """`plasbench run ... --batch-size N [--batch K | --batches L | --all-batches]`. cli.py has already resolved the study, the filtered sheet and the results folder."""
    root = Path(root)
    if getattr(args, "mode", "isolate") not in ("isolate", None):
        parser.error("batches are for the isolate benchmark")
    sheet = Path(source_sheet)
    if not sheet.is_file():
        parser.error(f"cannot batch {sheet}: no such sample sheet")
    results_dir = Path(results_dir)
    batches_dir = (Path(study_folder) / "batches") if study_folder else results_dir / "batches"
    rel = os.path.relpath(results_dir, batches_dir).replace("\\", "/")
    # --max-isolates already ordered the rows (balanced or file order): cut them as they are
    order = "file" if getattr(args, "max_isolates", None) is not None else getattr(args, "isolate_order", "balanced")
    try:
        plan = ensure_plan(batches_dir, sheet, getattr(args, "batch_size", None), order, filters_note(args), rel, bool(getattr(args, "replan", False)))
    except PlanMismatch as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        parser.error(str(exc))
    n = plan["n_batches"]
    print(f"[plasbench] Batch plan: {plan['source']['rows']} isolates of {plan['source']['name']} in {n} batch(es) of up to {plan['batch_size']} "
          f"(order {plan['order']}); folder {batches_dir}")
    run = Run(args, parser, root, batches_dir, plan, results_dir, data_dir, tmp_dir, argv)
    if getattr(args, "plan_only", False):
        print(format_status(status(batches_dir)))
        return 0
    if getattr(args, "submit_profile", None):
        parser.error("--submit-profile cannot be combined with batches (it would submit each batch on its own): consolidate first, then use `plasbench submission create` on the consolidated results")
    try:
        picked = select_batches(plan, run.state, args.batch, args.batches, args.all_batches, args.rerun_done)
    except ValueError as exc:
        parser.error(str(exc))
    explicit = bool(args.batch or args.batches or args.all_batches)
    if not picked:
        print("[plasbench] Every batch is done." + ("" if getattr(args, "no_consolidate", False) else " Consolidating."))
    if args.write_script:
        return _write_scripts(run, picked, Path(args.write_script))
    out = run_selected(run, picked, bool(args.keep_going), bool(args.rerun_done))
    info = status(batches_dir)
    t = info["totals"]
    data = run.state.load()["batches"]
    all_done = sum(1 for e in run.plan["batches"] if finished(data.get(e["id"]))) == n
    print(format_status(info))
    if out["exit"] == 130:
        return 130
    if all_done and not args.no_consolidate:
        code = consolidate(root, batches_dir, results_dir, parser, args, data_dir, tmp_dir)
        if code == 0 and not args.no_report_prompt:
            from . import cli
            cli.announce_report(results_dir / "benchmark.report.html", args.open_report, True)
        if code == 0 and t.get("done", 0) != n:
            print("[plasbench] The consolidated report is PARTIAL: some isolates produced no scores (see tool_status.tsv and `plasbench batches status`).")
            return out["exit"] or code or 1
        return out["exit"] or code
    left = [b for b in info["batches"] if not finished(data.get(b["id"]))]
    if left and out["exit"] == 0:
        print(f"[plasbench] {len(left)} of {n} batches still to run ({', '.join(b['id'] for b in left[:6])}{' ...' if len(left) > 6 else ''}). To run them all, then consolidate:\n"
              f"  {next_command(argv or sys.argv[1:])}")
    elif left:
        print("[plasbench] Fix the failed batch (see its logs in <batches>/bNNNN/logs) and run the same command again: finished batches are skipped, finished isolates reused. "
              "`plasbench batches consolidate` builds a PARTIAL report from what is done.")
    return out["exit"]


def _write_scripts(run: Run, picked: list, target: Path) -> int:
    """--write-script with batches: one script per selected batch (the normal --write-script of the batch's run) and a driver at `target` that runs them in order."""
    scripts = []
    for k in picked:
        e = run.entry(k)
        script = run.dir / e["id"] / f"run_{e['id']}.sh"
        cmd = run.command_for(k, write_script=script)
        code = subprocess.run(cmd, cwd=run.root, env=child_env(run.tmp_dir)).returncode
        if code != 0:
            return code
        scripts.append(script)
    lines = ["#!/usr/bin/env bash", f"# Generated by 'plasbench ... --batch-size {run.plan['batch_size']} --write-script {target.name}': runs batches "
             f"{', '.join(run.entry(k)['id'] for k in picked)} one after another (each is the ordinary run script of that batch).",
             "set -euo pipefail", ""]
    lines += [f"bash {shlex.quote(s.as_posix())}" for s in scripts]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[plasbench] Wrote {target} (and {len(scripts)} per-batch script(s) in {run.dir}). Consolidate afterwards with: plasbench batches consolidate")
    return 0


# ----------------------------------------------------------------------------- `plasbench batches ...` and `plasbench consolidate`
def rewrite_plan_argv(raw):
    """`plasbench [--project-root X] batches plan <run options>` is `plasbench [--project-root X] run <run options> --plan-only`. Done on the raw
    arguments because argparse cannot hand a subcommand's leading --options to a catch-all positional."""
    raw = list(raw)
    i = 2 if raw[:1] == ["--project-root"] else (1 if raw[:1] and raw[0].startswith("--project-root=") else 0)
    if raw[i:i + 2] == ["batches", "plan"]:
        return raw[:i] + ["run"] + raw[i + 2:] + ["--plan-only"]
    return None


def add_batches_parser(sub, add_common=None):
    parser = sub.add_parser("batches", help="Batched runs: plan, status and consolidate (docs/BATCHES.md).")
    inner = parser.add_subparsers(dest="batches_command", required=True)
    plan_p = inner.add_parser("plan", help="Write the batch plan for a cohort or sheet without running anything (same options as `run`).")
    plan_p.add_argument("run_options", nargs=argparse.REMAINDER, help="what you would give `plasbench run`, for example --cohort public-v4 --batch-size 1000")
    for name, text in (("status", "Show every batch: isolates, state, scored, finished, and whether the consolidated results are built."),
                       ("consolidate", "Merge the finished batches (and results of other computers given with --from) into one results folder, then build the leaderboard and report.")):
        p = inner.add_parser(name, help=text)
        p.add_argument("--study", metavar="NAME", help="the study that holds the batches")
        p.add_argument("--batches-dir", type=Path, metavar="DIR", help="a batches folder (instead of --study)")
        if name == "status":
            p.add_argument("--json", action="store_true", help="machine-readable output")
        else:
            p.add_argument("--from", dest="from_dirs", action="append", type=Path, metavar="DIR", default=[],
                           help="also merge this results folder, batch folder or batches folder, for example one copied from another computer (repeatable)")
            p.add_argument("--sheet", action="append", type=Path, default=[], metavar="FILE", help="cohort sheet that holds the rows of --from results that carry no samples.tsv")
            p.add_argument("--out", type=Path, metavar="DIR", help="where the union goes (default: the study's results folder)")
            p.add_argument("--prefer", choices=("latest", "first"), help="which copy wins when a sample is in more than one source; required when their scores differ")
            p.add_argument("--no-aggregate", action="store_true", help="only merge the tables; skip the leaderboard and report")
            p.add_argument("--copy", action="store_true", help="copy files instead of hard-linking them")
            p.add_argument("--data-dir", type=Path, help="the shared data folder (default: the study's)")
            p.add_argument("--runtime", choices=("conda", "docker", "apptainer", "singularity"), help="where the tools run (as for `run`)")
            p.add_argument("--no-report-prompt", action="store_true", help="never ask to open the report")
            p.add_argument("--open-report", action="store_true", help="open the report when done")
    return parser


def _resolve_dirs(args, root):
    """(batches_dir, results_dir, study_folder) for --study / --batches-dir."""
    from . import studies
    if getattr(args, "batches_dir", None):
        b = Path(args.batches_dir)
        return b, None, None
    if not getattr(args, "study", None):
        raise ValueError("give --study NAME (or --batches-dir DIR)")
    folder = studies.study_path(root, args.study)
    if not folder.is_dir():
        raise ValueError(f"no study named {args.study} (looked in {folder})")
    return folder / "batches", folder / "results", folder


def batches_command(args, root, program_parser=None) -> int:
    root = Path(root)
    try:
        batches_dir, results_dir, folder = _resolve_dirs(args, root)
    except ValueError as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    if args.batches_command == "status":
        info = status(batches_dir)
        print(json.dumps(info, indent=2) if args.json else format_status(info))
        return 0 if info.get("plan") else 1
    # consolidate
    plan = read_json(batches_dir / "plan.json")
    out = args.out or results_dir
    if out is None and plan:
        out = (batches_dir / plan.get("consolidated_dir", "../results")).resolve()
    if out is None:
        print("[plasbench] ERROR: give --out DIR (there is no batch plan to say where the results go)", file=sys.stderr)
        return 2
    if not plan and not args.from_dirs:
        print(f"[plasbench] ERROR: no batch plan in {batches_dir} and no --from folder: nothing to consolidate", file=sys.stderr)
        return 2
    data_dir = args.data_dir
    tmp_dir = None
    if folder is not None:
        from . import studies, cli
        tmp_dir = (folder / "tmp").resolve().as_posix()
        if data_dir is None:
            try:
                data_dir, _ = studies.resolve_data(root, folder, False, None, cli.configured_data_dir(root))
            except Exception:
                data_dir = None
    if data_dir is None:
        data_dir = os.environ.get("DATA_DIR") or None
    code = consolidate(root, batches_dir if plan else None, out, program_parser, args, data_dir, tmp_dir, args.from_dirs, args.sheet, args.prefer,
                       args.no_aggregate, args.copy)
    if code == 0 and not args.no_aggregate and not args.no_report_prompt:
        from . import cli
        cli.announce_report(Path(out) / "benchmark.report.html", args.open_report, True)
    return code
