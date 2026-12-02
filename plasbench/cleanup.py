"""Free disk space safely: `plasbench disk-usage` (read-only) and `plasbench clean` (dry run unless --apply).

A PlasBench run keeps, for every isolate, files that are only needed to RE-RUN something: the downloaded reads, the trimmed reads, the assembler's working folder, each tool's
output folder, download leftovers and old logs. A 7000-isolate study would otherwise need terabytes. This module lists those files from a catalogue
(config/storage_catalogue.tsv: category, where, pattern, what it is, what needs it again, protected yes/no, which policies include it), shows the sizes, and deletes the chosen
categories for isolates whose results are complete.

What it will never do, whatever you ask:
  * delete a protected file: predictions (pred_*), scores and tables, truth, the reference, contigs, run records, markers, downloads.sha256, sample sheets, the tombstone itself;
  * delete anything it does not recognise (it is reported as "unclassified (kept)");
  * follow, count or delete a symbolic link or junction (a folder that contains one is kept whole), cross onto another drive from the isolate folder, or touch a path outside the
    data / results / logs folders it was given. Roots that look wrong (a drive root, your home folder, a PlasBench checkout) are refused;
  * clean an isolate whose results are incomplete (unless --even-if-incomplete), or delete reads you staged yourself (they are not in the download manifest, so PlasBench cannot
    fetch them again) or any file a path trick (`..`, a drive letter, a UNC path) points outside an isolate folder.

Deleting is crash-safe and per isolate: each chosen file or folder is first RENAMED into `<isolate>/.plasbench_deleting/` (one atomic step, so nothing is ever half-listed), a
tombstone `.plasbench_cleaned.json` is written (python/cleanup_state.py reads it so the pipeline does not download removed reads again), then the renamed files are removed. A run
that dies in between leaves only `.plasbench_deleting/`, which the next `plasbench clean` finishes. A file that cannot be removed (open in another program on Windows) is retried,
then reported; the other files go on, and the exit code is non-zero. Every action is appended to `cleanup_log.tsv` in the study.

`run(root, data_dir, results_dir, policy, apply=True, samples=None)` is the function batches call after a batch finishes.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import re
import shutil
import stat as statmod
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__

POLICIES = ("minimal", "reads", "aggressive")
STAGING = ".plasbench_deleting"
LOCK = ".plasbench_clean.lock"
LOG_NAME = "cleanup_log.tsv"
CATALOGUE = Path("config") / "storage_catalogue.tsv"
RETRIES = 5
RETRY_SLEEP = 0.25            # seconds, doubled each try; tests set it to 0
DEFAULT_LOG_DAYS = 14
STALE_SECONDS = 24 * 3600
LOCK_STALE_SECONDS = 6 * 3600
REPARSE = 0x400
# DirEntry.stat() on Windows does not fill st_dev (it is 0), so the cheap device comparison is POSIX only; on Windows a mount point or junction is a reparse point and is already refused.
DEVCHECK = os.name != "nt"
SAMPLE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
# Defence in depth: whatever the catalogue says, an entry with one of these names is never removed (checked again immediately before every rename).
HARD_PROTECTED = re.compile(
    r"^(pred_.*|truth(?!_reads\.bam).*|scores.*|benchmark\..*|run_manifest.*|samples.*\.tsv|downloads\.sha256|downloads\.stat|reference.*|contigs\.fasta|assembly_graph\.gfa|study\.json|"
    r"cleanup_log\.tsv|\.plasbench_cleaned\.json|\.plasbench_clean\.lock|.*\.complete|.*_status\.tsv|tool_status\.tsv|.*\.ena_provenance\.json|sequence_report\.jsonl)$", re.I)


class CleanupError(Exception):
    """A refusal: the request is unsafe or malformed. The message says why in plain words."""


def human(n) -> str:
    n = float(n or 0)
    for unit, size in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6), ("kB", 1e3)):
        if n >= size:
            return f"{n / size:.1f} {unit}"
    return f"{int(n)} B"


def _state_module(root=None):
    """python/cleanup_state.py (standard library only: the pipeline's bash scripts call it too), loaded from the project's python folder or this checkout's."""
    candidates = []
    if root:
        candidates.append(Path(root) / "python" / "cleanup_state.py")
    candidates.append(Path(__file__).resolve().parent.parent / "python" / "cleanup_state.py")
    for path in candidates:
        if path.is_file():
            name = "plasbench_cleanup_state"
            if name in sys.modules and getattr(sys.modules[name], "__file__", None) == str(path):
                return sys.modules[name]
            spec = importlib.util.spec_from_file_location(name, path)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)
            return mod
    raise CleanupError("python/cleanup_state.py is missing from the PlasBench folder")


# ------------------------------------------------------------------ catalogue
def _glob_regex(pattern: str) -> str:
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            if pattern[i:i + 2] == "**":
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        elif c == "[":
            j = pattern.find("]", i + 1)
            if j < 0:
                out.append(re.escape(c))
            else:
                out.append("[" + pattern[i + 1:j].replace("\\", "\\\\") + "]")
                i = j
        elif c == "\x00":
            out.append("\x00")
        else:
            out.append(re.escape(c))
        i += 1
    return "".join(out)


@dataclass
class Row:
    category: str
    root: str
    patterns: list            # [(compiled regex or None, raw pattern, dir_only)]
    condition: str
    protected: bool
    policies: frozenset
    description: str
    needed: str


@dataclass
class Catalogue:
    rows: list
    categories: dict = field(default_factory=dict)   # name -> {protected, policies, description, needed_again_for}

    def deletable(self):
        return [c for c, v in self.categories.items() if not v["protected"]]


def load_catalogue(root=None, path=None) -> Catalogue:
    path = Path(path) if path else (Path(root) if root else Path(__file__).resolve().parent.parent) / CATALOGUE
    if not path.is_file():
        raise CleanupError(f"the storage catalogue is missing: {path}")
    rows, cats = [], {}
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        lines = [ln for ln in handle if ln.strip() and not ln.startswith("#")]
    reader = csv.DictReader(lines, delimiter="\t", quoting=csv.QUOTE_NONE)
    for rec in reader:
        pats = []
        for raw in (rec["pattern"] or "").split("|"):
            raw = raw.strip()
            if not raw:
                continue
            dir_only = raw.endswith("/")
            raw_nodir = raw[:-1] if dir_only else raw
            shaped = raw_nodir.replace("<tooldir>", "*").replace("<sample>", "\x00")
            pats.append((_glob_regex(shaped.lower()), raw_nodir.lower(), dir_only))
        protected = (rec["protected"] or "").strip().lower() == "yes"
        policies = frozenset(p.strip() for p in (rec["policies"] or "").split(",") if p.strip() and p.strip() != "-")
        row = Row(rec["category"].strip(), rec["root"].strip(), pats, (rec["condition"] or "").strip(), protected, policies,
                  rec["description"].strip(), rec["needed_again_for"].strip())
        rows.append(row)
        info = cats.setdefault(row.category, {"protected": protected, "policies": set(), "description": row.description, "needed_again_for": row.needed})
        if protected != info["protected"]:
            info["protected"] = info["protected"] and protected       # a category is deletable only if EVERY row of it is
        info["policies"] |= policies
    for info in cats.values():
        info["policies"] = tuple(p for p in POLICIES if p in info["policies"])
    return Catalogue(rows, cats)


def policy_categories(cat: Catalogue, policy) -> list:
    """Category names for a policy name, or for an explicit list/comma string of category names (or 'all' = every deletable category)."""
    if isinstance(policy, str) and policy.strip().lower() in POLICIES:
        name = policy.strip().lower()
        return [c for c, v in cat.categories.items() if not v["protected"] and name in v["policies"]]
    names = [p.strip() for p in (policy.split(",") if isinstance(policy, str) else list(policy or [])) if str(p).strip()]
    if "all" in names:
        return cat.deletable()
    bad = [n for n in names if n not in cat.categories]
    if bad:
        raise CleanupError(f"unknown category: {', '.join(bad)}. Categories: {', '.join(cat.categories)}; policies: {', '.join(POLICIES)}")
    locked = [n for n in names if cat.categories[n]["protected"]]
    if locked:
        raise CleanupError(f"{', '.join(locked)} can never be deleted (protected: it is what the benchmark scores, or what a re-run needs). Deletable: {', '.join(cat.deletable())}")
    return names


# ------------------------------------------------------------------ file system helpers
def _is_link(entry) -> bool:
    """True for a symbolic link or a Windows reparse point (junction, mount point, cloud placeholder). Anything that cannot be examined counts as a link: it is left alone."""
    try:
        if entry.is_symlink():
            return True
        st = entry.stat(follow_symlinks=False)
    except OSError:
        return True
    return bool(getattr(st, "st_file_attributes", 0) & REPARSE)


def _lp(path):
    """Long-path safe spelling on Windows (the \\\\?\\ prefix), unchanged elsewhere."""
    p = str(path)
    if os.name == "nt" and len(p) > 240 and not p.startswith("\\\\?\\"):
        p = os.path.abspath(p)
        return "\\\\?\\UNC\\" + p[2:] if p.startswith("\\\\") else "\\\\?\\" + p
    return p


def _norm(path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def _inside(path, base) -> bool:
    a, b = _norm(path), _norm(base)
    try:
        return os.path.commonpath([a, b]) == b and a != b
    except ValueError:                    # different drives
        return False


def _tree_stats(path, dev):
    """(files, bytes, has_link, crosses_device) of a folder, never following links. Hard-linked files (another name elsewhere) count 0 bytes: removing this name frees nothing."""
    files = size = 0
    has_link = crosses = False
    stack = [path]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(_lp(cur)) as it:
                for entry in it:
                    if _is_link(entry):
                        has_link = True
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if DEVCHECK and dev is not None and entry.stat(follow_symlinks=False).st_dev != dev:
                                crosses = True
                                continue
                            stack.append(entry.path)
                        else:
                            st = entry.stat(follow_symlinks=False)
                            files += 1
                            size += st.st_size if st.st_nlink <= 1 else 0
                    except OSError:
                        has_link = True
        except OSError:
            has_link = True
    return files, size, has_link, crosses


def check_root(path, label, forbid=()) -> Path:
    """The resolved folder, or CleanupError when it does not look like a data/results folder."""
    if not path:
        raise CleanupError(f"the {label} folder is not set")
    p = Path(str(path)).expanduser()
    if not p.is_dir():
        raise CleanupError(f"the {label} folder {p} does not exist")
    real = Path(os.path.realpath(str(p)))
    if real == Path(real.anchor) or len(real.parts) < 2:
        raise CleanupError(f"refusing to clean {real}: it is the top of a drive, not a {label} folder")
    home = Path(os.path.expanduser("~"))
    try:
        home_real = Path(os.path.realpath(str(home)))
    except OSError:
        home_real = home
    if _norm(real) == _norm(home_real) or (_inside(home_real, real)):
        raise CleanupError(f"refusing to clean {real}: it is your home folder (or contains it), not a {label} folder")
    if (real / ".git").exists() or (real / "pyproject.toml").is_file() or (real / "scripts" / "run_all.sh").is_file():
        raise CleanupError(f"refusing to clean {real}: it looks like the PlasBench program folder, not a {label} folder")
    for bad in ("windows", "program files", "program files (x86)", "system32", "usr", "etc", "bin", "var", "lib", "opt"):
        if len(real.parts) <= 3 and real.name.lower() == bad:
            raise CleanupError(f"refusing to clean {real}: a system folder")
    for other in forbid:
        if other and _norm(other) == _norm(real):
            raise CleanupError(f"the {label} folder {real} must not be the same as another root given")
    return real


# ------------------------------------------------------------------ scanning
@dataclass
class Unit:
    sample: str
    kind: str                 # data | results | logs | study
    base: str                 # absolute folder the rel path is relative to
    rel: str
    category: str
    files: int
    bytes: int
    is_dir: bool
    reason: str = ""          # non-empty = kept, and why

    @property
    def path(self):
        return os.path.join(self.base, *self.rel.split("/"))


@dataclass
class SampleScan:
    sample: str
    bases: dict
    complete: bool = True
    why: str = ""
    tombstoned: bool = False
    units: list = field(default_factory=list)        # deletable candidates (any category) and refused ones (reason set)
    totals: dict = field(default_factory=dict)        # category -> [files, bytes] for EVERYTHING classified
    unclassified: list = field(default_factory=list)  # [(rel, bytes)] kept because nothing in the catalogue names them
    unclassified_bytes: int = 0
    unclassified_files: int = 0
    links: list = field(default_factory=list)
    detail: list = None


def _manifest_names(sample_dir):
    names = set()
    try:
        with open(os.path.join(sample_dir, "downloads.sha256"), "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                parts = line.strip().split(None, 1)
                if len(parts) == 2:
                    names.add(parts[1].lstrip("*").strip().replace("\\", "/").split("/")[-1].lower())
    except OSError:
        pass
    return names


class _Ctx:
    def __init__(self, sample, data_base, results_base, long_fetched, now, log_days):
        self.sample = sample
        self.manifest = _manifest_names(data_base) if data_base else set()
        self.has_prov = False
        if data_base:
            try:
                self.has_prov = any(n.lower().endswith(".ena_provenance.json") for n in os.listdir(data_base))
            except OSError:
                pass
        self.long_fetched = long_fetched
        self.now = now
        self.log_days = log_days
        self.tools = set()
        if results_base:
            try:
                names = os.listdir(results_base)
            except OSError:
                names = []
            for n in names:
                m = re.match(r"^pred_(.+?)\.(?:plasmid\.fasta|bins\.tsv|candidates\.fasta|scores\.tsv)$", n) or re.match(r"^\.(.+?)\.complete$", n)
                if m:
                    self.tools.add(m.group(1).lower())

    def tooldir(self, name):
        n = name.lower()
        return any(n == t or n.startswith(t + "_") or t.startswith(n + "_") for t in self.tools)

    def condition(self, cond, name, rel, mtime):
        if not cond:
            return True
        if cond == "downloaded":
            return name.lower() in self.manifest or self.has_prov
        if cond == "long_fetched":
            return bool(self.long_fetched) and (self.has_prov or bool(self.manifest))     # staged by you (no download record): never deleted
        if cond == "tooldir":
            return self.tooldir(name)
        if cond == "older_logs":
            return mtime is not None and (self.now - mtime) > self.log_days * 86400
        if cond == "stale":
            return mtime is not None and (self.now - mtime) > STALE_SECONDS
        return False


def _match(cat: Catalogue, kinds, rel, is_dir, name, ctx, mtime=None):
    """The first catalogue row that names this entry. A pattern with no '/' names a top-level entry of the isolate folder; one with a '/' or '**' matches the whole relative path."""
    low = rel.lower()
    for row in cat.rows:
        if row.root not in kinds:
            continue
        for rx, raw, dir_only in row.patterns:
            if dir_only and not is_dir:
                continue
            rx2 = rx.replace("\x00", re.escape(ctx.sample.lower())) if "\x00" in rx else rx
            nested = "/" in raw or "**" in raw
            if not nested and "/" in low:
                continue
            if not re.fullmatch(rx2, low):
                continue
            if ctx.condition(row.condition, name, rel, mtime):
                return row
    return None


def scan_folder(cat: Catalogue, scan: SampleScan, kind_group, base, ctx, detail=None):
    """Classify everything under `base` (never following links). kind_group is the tuple of catalogue roots that apply (('data',), ('results',) or both for one shared folder)."""
    try:
        dev = os.stat(_lp(base)).st_dev
    except OSError:
        return

    def walk(directory, prefix):
        try:
            entries = sorted(os.scandir(_lp(directory)), key=lambda e: e.name)
        except OSError:
            return
        for entry in entries:
            name = entry.name
            rel = prefix + name
            if not prefix and name == STAGING:
                files, size, _link, _cross = _tree_stats(entry.path, dev) if not _is_link(entry) else (0, 0, True, False)
                scan.units.append(Unit(scan.sample, kind_group[0], str(base), rel, "download_leftovers", files, size, True, "" if not _is_link(entry) else "link"))
                scan.totals.setdefault("download_leftovers", [0, 0])
                scan.totals["download_leftovers"][0] += files
                scan.totals["download_leftovers"][1] += size
                continue
            if _is_link(entry):
                scan.links.append(rel)
                continue
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            row = _match(cat, kind_group, rel, is_dir, name, ctx, st.st_mtime)
            if row is None:
                if is_dir:
                    if DEVCHECK and st.st_dev != dev:
                        scan.links.append(rel + "  (another drive)")
                        continue
                    walk(entry.path, rel + "/")
                else:
                    scan.unclassified.append((rel, st.st_size))
                    scan.unclassified_files += 1
                    scan.unclassified_bytes += st.st_size
                    if detail is not None:
                        detail.append((rel, None, False))
                continue
            if is_dir:
                files, size, has_link, crosses = _tree_stats(entry.path, dev)
                if DEVCHECK and st.st_dev != dev:
                    crosses = True
            else:
                files, size, has_link, crosses = 1, (st.st_size if st.st_nlink <= 1 else 0), False, False
            tot = scan.totals.setdefault(row.category, [0, 0])
            tot[0] += files
            tot[1] += size
            if detail is not None:
                detail.append((rel, row.category, not row.protected))
            if not row.protected:
                reason = ""
                if has_link:
                    reason = "contains a link or junction"
                elif crosses:
                    reason = "reaches another drive"
                scan.units.append(Unit(scan.sample, kind_group[0], str(base), rel, row.category, files, size, is_dir, reason))

    walk(base, "")


def _sample_ids(results_dir, tables, samples):
    known = tables["known"]
    if samples is None:
        return sorted(known), []
    wanted, unknown = [], []
    for s in samples:
        s = str(s).strip()
        if not s:
            continue
        (wanted if s in known else unknown).append(s)
    return sorted(set(wanted)), unknown


def read_sample_list(source) -> list:
    """Sample ids from a sheet (sample_id or sample column) or from a plain list (one per line). A list/tuple is returned as it is."""
    if source is None:
        return None
    if isinstance(source, (list, tuple, set)):
        return [str(s) for s in source]
    path = Path(str(source))
    if not path.is_file():
        raise CleanupError(f"the sample list {path} does not exist")
    ids = []
    with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
        lines = [ln.rstrip("\r\n") for ln in handle if ln.strip() and not ln.startswith("#")]
    if not lines:
        return []
    header = lines[0].split("\t")
    col = next((i for i, h in enumerate(header) if h.strip() in ("sample_id", "sample")), None)
    if col is None:
        return [ln.split("\t")[0].strip() for ln in lines]
    for ln in lines[1:]:
        parts = ln.split("\t")
        if col < len(parts) and parts[col].strip():
            ids.append(parts[col].strip())
    return ids


def find_study_dir(results_dir) -> Path | None:
    cur = Path(results_dir).resolve()
    for _ in range(4):
        cur = cur.parent
        if (cur / "study.json").is_file():
            return cur
    return None


def _sheet_long_ids(path):
    ids = set()
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
            lines = [ln.rstrip("\r\n") for ln in handle if ln.strip() and not ln.startswith("#")]
        header = lines[0].split("\t")
        sid = next(i for i, h in enumerate(header) if h.strip() in ("sample_id", "sample"))
        lr = header.index("long_read_sra_run")
        for ln in lines[1:]:
            parts = ln.split("\t")
            if len(parts) > max(sid, lr) and parts[lr].strip() not in ("", "NA"):
                ids.add(parts[sid].strip())
    except (OSError, StopIteration, ValueError, IndexError):
        pass
    return ids


def scan_all(root, data_dir, results_dir, samples=None, log_dir=None, log_days=DEFAULT_LOG_DAYS, sheet=None, detail=False, catalogue=None, now=None):
    """Examine every isolate. Returns {'scans': [SampleScan], 'roots': {...}, 'catalogue': Catalogue, 'unknown': [ids not in the results tables], 'study': Path|None}."""
    cat = catalogue or load_catalogue(root)
    now = now or time.time()
    data_root = check_root(data_dir, "data")
    results_root = check_root(results_dir, "results")
    same = _norm(data_root) == _norm(results_root)
    state = _state_module(root)
    tables = state.load_tables(results_root)
    ids, unknown = _sample_ids(results_root, tables, read_sample_list(samples))
    study = find_study_dir(results_root)
    if log_dir is None:
        for cand in (results_root.parent / "logs", (study / "logs") if study else None):
            if cand and cand.is_dir():
                log_dir = cand
                break
    log_root = Path(log_dir).resolve() if log_dir and Path(log_dir).is_dir() else None
    long_ids = set()
    for cand in (sheet, results_root / "samples.tsv"):
        if cand and Path(cand).is_file():
            long_ids |= _sheet_long_ids(cand)
    logs_by_sample = {}
    if log_root:
        idset = set(ids)
        try:
            for entry in os.scandir(log_root):
                if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                    continue
                n = entry.name
                for i in range(len(n) - 1, 0, -1):
                    if n[i] == "." and n[:i] in idset:
                        logs_by_sample.setdefault(n[:i], []).append(entry)
                        break
        except OSError:
            pass
    scans = []
    for sid in ids:
        if not SAMPLE_ID.match(sid):
            unknown.append(sid)
            continue
        bases = {}
        d, r = data_root / sid, results_root / sid
        if d.is_dir() and not _is_link(_Entry(d)):
            bases["data"] = d
        if not same and r.is_dir() and not _is_link(_Entry(r)):
            bases["results"] = r
        if not bases and not logs_by_sample.get(sid):
            continue
        scan = SampleScan(sid, {k: str(v) for k, v in bases.items()})
        ok, why = state.isolate_complete(sid, tables, results_root, data_root)
        scan.complete, scan.why = ok, why
        scan.tombstoned = bool(bases.get("data") and state.read_tombstone(bases["data"]))
        ctx = _Ctx(sid, bases.get("data"), bases.get("results") if not same else bases.get("data"), sid in long_ids, now, log_days)
        det = [] if detail else None
        if same and "data" in bases:
            scan_folder(cat, scan, ("data", "results"), bases["data"], ctx, det)
        else:
            if "data" in bases:
                scan_folder(cat, scan, ("data",), bases["data"], ctx, det)
            if "results" in bases:
                scan_folder(cat, scan, ("results",), bases["results"], ctx, det)
        for entry in logs_by_sample.get(sid, []):
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            row = _match(cat, ("logs",), entry.name, False, entry.name, ctx, st.st_mtime)
            if row is None or row.protected:
                continue
            tot = scan.totals.setdefault(row.category, [0, 0])
            tot[0] += 1
            tot[1] += st.st_size
            scan.units.append(Unit(sid, "logs", str(log_root), entry.name, row.category, 1, st.st_size if st.st_nlink <= 1 else 0, False))
            if detail:
                det.append(("logs/" + entry.name, row.category, True))
        if detail:
            scan.detail = det
        scans.append(scan)
    # the study's own leftovers (temporary folders of ended runs)
    if study and (study / "tmp").is_dir():
        scan = SampleScan("(study)", {"study": str(study)})
        ctx = _Ctx("(study)", None, None, False, now, log_days)
        for sub in ("tmp", "logs"):
            try:
                entries = list(os.scandir(study / sub))
            except OSError:
                continue
            for entry in entries:
                if _is_link(entry):
                    continue
                rel = f"{sub}/{entry.name}"
                is_dir = entry.is_dir(follow_symlinks=False)
                try:
                    mtime = entry.stat(follow_symlinks=False).st_mtime
                except OSError:
                    continue
                row = _match(cat, ("study",), rel, is_dir, entry.name, ctx, mtime)
                if row is None or row.protected:
                    continue
                if is_dir:
                    files, size, has_link, crosses = _tree_stats(entry.path, None)
                else:
                    files, size, has_link, crosses = 1, entry.stat(follow_symlinks=False).st_size, False, False
                tot = scan.totals.setdefault(row.category, [0, 0])
                tot[0] += files
                tot[1] += size
                scan.units.append(Unit("(study)", "study", str(study), rel, row.category, files, size, is_dir, "contains a link or junction" if has_link else ""))
        if scan.units:
            scans.append(scan)
    return {"scans": scans, "roots": {"data": str(data_root), "results": str(results_root), "logs": str(log_root) if log_root else "", "study": str(study) if study else ""},
            "catalogue": cat, "unknown": unknown, "study": study, "tables": tables, "state": state}


class _Entry:
    """os.DirEntry look-alike for a path, so _is_link serves folders found by name."""

    def __init__(self, path):
        self.path = str(path)

    def is_symlink(self):
        return os.path.islink(self.path)

    def stat(self, follow_symlinks=True):
        return os.stat(self.path) if follow_symlinks else os.lstat(self.path)


# ------------------------------------------------------------------ planning
def make_plan(scanned, categories, even_if_incomplete=False, policy_label="") -> dict:
    """The JSON-able plan: what each category holds, what the chosen ones would free, which isolates are skipped and why."""
    cat = scanned["catalogue"]
    selected = set(categories)
    cat_rows = {name: {"name": name, "protected": v["protected"], "policies": list(v["policies"]), "description": v["description"], "needed_again_for": v["needed_again_for"],
                       "selected": name in selected, "files": 0, "bytes": 0, "reclaimable": 0, "free_files": 0, "free_bytes": 0, "blocked_bytes": 0, "samples": 0} for name, v in cat.categories.items()}
    skipped, cleanable, per_sample = [], 0, []
    policy_free = {p: 0 for p in POLICIES}
    unclassified_files = unclassified_bytes = 0
    unclassified_examples = []
    chosen = []                      # (scan, [units]) to act on
    examined = 0
    for scan in scanned["scans"]:
        if scan.sample != "(study)":
            examined += 1
        for name, (files, size) in scan.totals.items():
            row = cat_rows.setdefault(name, {"name": name, "protected": True, "policies": [], "description": "", "needed_again_for": "", "selected": False,
                                             "files": 0, "bytes": 0, "reclaimable": 0, "free_files": 0, "free_bytes": 0, "blocked_bytes": 0, "samples": 0})
            row["files"] += files
            row["bytes"] += size
        unclassified_files += scan.unclassified_files
        unclassified_bytes += scan.unclassified_bytes
        for rel, size in scan.unclassified[:5]:
            if len(unclassified_examples) < 25:
                unclassified_examples.append(f"{scan.sample}/{rel}")
        eligible = scan.complete or even_if_incomplete or scan.sample == "(study)"
        refused = [u for u in scan.units if u.reason]
        usable = [u for u in scan.units if not u.reason]
        for u in usable:
            if eligible:
                if u.category in cat_rows:
                    cat_rows[u.category]["reclaimable"] += u.bytes
                for p in POLICIES:
                    if p in cat.categories.get(u.category, {}).get("policies", ()):
                        policy_free[p] += u.bytes
        mine = [u for u in usable if u.category in selected]
        if mine:
            if eligible:
                chosen.append((scan, mine))
                cleanable += 1 if scan.sample != "(study)" else 0
                sample_bytes = 0
                touched = set()
                for u in mine:
                    r = cat_rows[u.category]
                    r["free_files"] += u.files
                    r["free_bytes"] += u.bytes
                    sample_bytes += u.bytes
                    touched.add(u.category)
                for c in touched:
                    cat_rows[c]["samples"] += 1
                per_sample.append({"sample": scan.sample, "bytes": sample_bytes, "complete": scan.complete,
                                   "categories": {c: sum(u.bytes for u in mine if u.category == c) for c in sorted(touched)}})
            else:
                skipped.append({"sample": scan.sample, "reason": scan.why or "results incomplete", "bytes": sum(u.bytes for u in mine)})
                for u in mine:
                    cat_rows[u.category]["blocked_bytes"] += u.bytes
        for u in refused:
            skipped.append({"sample": scan.sample, "reason": f"{u.rel}: {u.reason} (kept)", "bytes": u.bytes})
        if scan.links:
            skipped.append({"sample": scan.sample, "reason": f"{len(scan.links)} link(s) or junction(s) left alone, e.g. {scan.links[0]}", "bytes": 0})
    per_sample.sort(key=lambda r: -r["bytes"])
    total_files = sum(r["free_files"] for r in cat_rows.values() if r["selected"])
    total_bytes = sum(r["free_bytes"] for r in cat_rows.values() if r["selected"])
    protected_bytes = sum(r["bytes"] for r in cat_rows.values() if r["protected"])
    rows = sorted(cat_rows.values(), key=lambda r: (r["protected"], -r["bytes"]))
    return {"roots": scanned["roots"], "policy": policy_label, "selected": sorted(selected), "even_if_incomplete": bool(even_if_incomplete),
            "categories": rows, "isolates": {"examined": examined, "cleanable": cleanable, "skipped": skipped, "unknown": list(scanned["unknown"])},
            "top": per_sample[:10], "policies_free": policy_free, "total_files": total_files, "total_bytes": total_bytes, "protected_bytes": protected_bytes,
            "unclassified": {"files": unclassified_files, "bytes": unclassified_bytes, "examples": unclassified_examples},
            "_chosen": chosen}


def public_plan(plan) -> dict:
    return {k: v for k, v in plan.items() if not k.startswith("_")}


def format_plan(plan, apply=False) -> str:
    out = []
    out.append("Storage plan (" + ("APPLYING: files below are deleted" if apply else "DRY RUN: nothing is deleted") + ")")
    r = plan["roots"]
    out.append(f"  data folder:    {r['data']}")
    out.append(f"  results folder: {r['results']}")
    iso = plan["isolates"]
    out.append(f"  isolates examined: {iso['examined']}; with something to remove: {iso['cleanable']}; kept untouched: {len(iso['skipped'])}")
    if plan["policy"]:
        out.append(f"  chosen: {plan['policy']} -> {', '.join(plan['selected']) or 'nothing'}")
    out.append("")
    out.append(f"  {'category':<24}{'files':>8}{'size':>11}{'would free':>12}  policies / what it is")
    for c in plan["categories"]:
        if c["files"] == 0 and c["protected"]:
            continue
        mark = "KEPT (protected)" if c["protected"] else ("+".join(c["policies"]) or "only with --what")
        free = human(c["free_bytes"]) if c["selected"] else "-"
        out.append(f"  {c['name']:<24}{c['files']:>8}{human(c['bytes']):>11}{free:>12}  {mark}: {c['description']}")
    u = plan["unclassified"]
    if u["files"]:
        out.append(f"  {'unclassified':<24}{u['files']:>8}{human(u['bytes']):>11}{'-':>12}  KEPT: files the catalogue does not name (e.g. {', '.join(u['examples'][:3])})")
    out.append("")
    out.append(f"  would free: {human(plan['total_bytes'])} in {plan['total_files']} file(s) from {iso['cleanable']} isolate(s)")
    if plan["top"]:
        out.append("  largest isolates: " + "; ".join(f"{t['sample']} {human(t['bytes'])}" for t in plan["top"][:5]))
    if iso["skipped"]:
        out.append("  kept untouched:")
        for s in iso["skipped"][:12]:
            out.append(f"    {s['sample']}: {s['reason']}" + (f" ({human(s['bytes'])} not freed)" if s["bytes"] else ""))
        if len(iso["skipped"]) > 12:
            out.append(f"    ... and {len(iso['skipped']) - 12} more")
    return "\n".join(out)


# ------------------------------------------------------------------ deletion
def _sleep(n):
    time.sleep(RETRY_SLEEP * (2 ** n)) if RETRY_SLEEP else None


def _retry(action, what):
    """Run action(); on a file-lock or permission error retry with a pause. Returns None on success, the error text when it never worked."""
    last = ""
    for attempt in range(RETRIES):
        try:
            action()
            return None
        except FileNotFoundError:
            return None
        except OSError as exc:
            last = f"{what}: {exc.strerror or exc}"
            if attempt < RETRIES - 1:
                _sleep(attempt)
    return last


def _make_writable(path):
    try:
        os.chmod(_lp(path), statmod.S_IWRITE | statmod.S_IREAD | (0o700 if os.path.isdir(path) else 0))
    except OSError:
        pass


def remove_tree(path) -> list:
    """Remove a file or folder (bottom up, links unlinked not followed, read-only files made writable, locks retried). Returns the list of errors; empty on success."""
    errors = []
    path = str(path)
    try:
        info = os.lstat(_lp(path))
    except FileNotFoundError:
        return errors
    except OSError as exc:
        return [f"{path}: {exc.strerror or exc}"]
    is_link = statmod.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & REPARSE)
    if not statmod.S_ISDIR(info.st_mode) or is_link:
        def unlink():
            try:
                (os.rmdir if (is_link and statmod.S_ISDIR(info.st_mode)) else os.unlink)(_lp(path))
            except PermissionError:
                _make_writable(path)
                (os.rmdir if (is_link and statmod.S_ISDIR(info.st_mode)) else os.unlink)(_lp(path))
        err = _retry(unlink, path)
        return [err] if err else []
    for current, dirs, files in os.walk(_lp(path), topdown=False, followlinks=False):
        for name in files:
            p = os.path.join(current, name)

            def rm(p=p):
                try:
                    os.unlink(p)
                except PermissionError:
                    _make_writable(p)
                    os.unlink(p)
            err = _retry(rm, p)
            if err:
                errors.append(err)
        for name in dirs:
            p = os.path.join(current, name)

            def rd(p=p):
                if os.path.islink(p):
                    os.unlink(p)
                    return
                try:
                    os.rmdir(p)
                except PermissionError:
                    _make_writable(p)
                    os.rmdir(p)
            err = _retry(rd, p)
            if err:
                errors.append(err)

    def top():
        try:
            os.rmdir(_lp(path))
        except PermissionError:
            _make_writable(path)
            os.rmdir(_lp(path))
    err = _retry(top, path)
    if err:
        errors.append(err)
    return errors


def _hard_protected(rel) -> bool:
    return any(HARD_PROTECTED.match(part) for part in rel.split("/") if part)


def _verify_unit(u: Unit) -> str:
    """'' when the unit may still be removed, else why not. Done immediately before the rename, so a change since the scan (a link swapped in, a path trick) is caught."""
    rel = u.rel
    if not rel or rel.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", rel) or ".." in rel.replace("\\", "/").split("/") or "\\" in rel:
        return "unsafe path"
    if u.kind not in ("logs", "study") and _hard_protected(rel.split("/")[-1]):
        return "protected name"
    path = u.path
    if not _inside(path, u.base):
        return "outside its folder"
    try:
        info = os.lstat(_lp(path))
    except FileNotFoundError:
        return "already gone"
    except OSError as exc:
        return f"cannot be examined ({exc.strerror or exc})"
    if statmod.S_ISLNK(info.st_mode) or (getattr(info, "st_file_attributes", 0) & REPARSE):
        return "is a link or junction"
    try:
        if info.st_dev != os.stat(_lp(u.base)).st_dev:
            return "is on another drive"
    except OSError:
        return "cannot be examined"
    # every ancestor between the folder and the unit must be a plain folder too
    cur = os.path.dirname(path)
    while _norm(cur) != _norm(u.base) and _inside(cur, u.base):
        try:
            ci = os.lstat(_lp(cur))
        except OSError:
            return "cannot be examined"
        if statmod.S_ISLNK(ci.st_mode) or (getattr(ci, "st_file_attributes", 0) & REPARSE):
            return "sits below a link or junction"
        cur = os.path.dirname(cur)
    if statmod.S_ISDIR(info.st_mode):
        _f, _s, has_link, crosses = _tree_stats(path, info.st_dev)
        if has_link or crosses:
            return "contains a link, junction or another drive"
    return ""


def _log_append(log_path, rows):
    header = ["time", "sample", "category", "files", "bytes", "result", "policy", "version", "detail"]
    new = not os.path.isfile(log_path)
    try:
        with open(log_path, "a", encoding="utf-8", newline="") as handle:
            if new:
                handle.write("\t".join(header) + "\n")
            for r in rows:
                handle.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in r) + "\n")
    except OSError:
        pass


def _clean_sample(scan: SampleScan, units, state, policy_label, log_rows):
    """Remove the chosen units of one isolate; returns {'freed','files','errors','per_category'}."""
    out = {"freed": 0, "files": 0, "errors": [], "per_category": {}}
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    # 1. finish any removal an earlier run left half done
    for kind, base in scan.bases.items():
        stage = os.path.join(base, STAGING)
        if os.path.isdir(stage):
            before = _tree_stats(stage, None)
            errs = remove_tree(stage)
            out["errors"] += errs
            if not errs:
                rec = state.read_tombstone(scan.bases.get("data") or base)
                if rec and rec.get("status") == "pending":
                    rec["status"] = "done"
                    try:
                        state.write_tombstone(scan.bases.get("data") or base, rec)
                    except OSError:
                        pass
                out["freed"] += before[1]
                out["files"] += before[0]
                out["per_category"]["download_leftovers"] = out["per_category"].get("download_leftovers", 0) + before[1]
                log_rows.append([now, scan.sample, "download_leftovers", before[0], before[1], "ok", policy_label, __version__, "finished an interrupted removal"])
            else:
                log_rows.append([now, scan.sample, "download_leftovers", before[0], 0, "error", policy_label, __version__, "; ".join(errs[:2])])
    todo = [u for u in units if u.rel != STAGING]
    if not todo:
        return out
    tomb_base = scan.bases.get("data") or scan.bases.get("results")
    # 2. verify and rename into the staging folder
    staged = []
    for n, u in enumerate(todo):
        why = _verify_unit(u)
        if why == "already gone":
            continue
        if why:
            out["errors"].append(f"{scan.sample}: {u.rel} kept: {why}")
            log_rows.append([now, scan.sample, u.category, u.files, 0, "refused", policy_label, __version__, f"{u.rel}: {why}"])
            continue
        if u.kind in ("logs", "study"):
            errs = remove_tree(u.path)
            if errs:
                out["errors"].append(f"{scan.sample}: {u.rel}: {errs[0]}")
                log_rows.append([now, scan.sample, u.category, u.files, 0, "error", policy_label, __version__, errs[0]])
            else:
                out["freed"] += u.bytes
                out["files"] += u.files
                out["per_category"][u.category] = out["per_category"].get(u.category, 0) + u.bytes
                log_rows.append([now, scan.sample, u.category, u.files, u.bytes, "ok", policy_label, __version__, u.rel])
            continue
        stage = os.path.join(u.base, STAGING)
        try:
            os.makedirs(_lp(stage), exist_ok=True)
        except OSError as exc:
            out["errors"].append(f"{scan.sample}: cannot prepare {stage}: {exc.strerror or exc}")
            continue
        target = os.path.join(stage, f"{n:04d}-{re.sub(r'[^A-Za-z0-9._-]', '_', u.rel)}")
        err = _retry(lambda p=u.path, t=target: os.replace(_lp(p), _lp(t)), u.rel)
        if err:
            out["errors"].append(f"{scan.sample}: {u.rel} could not be removed (in use?): {err}")
            log_rows.append([now, scan.sample, u.category, u.files, 0, "error", policy_label, __version__, err])
            continue
        staged.append((u, target, stage))
    if not staged:
        return out
    # 3. the tombstone (before the bytes are gone: a crash now still says the reads were removed on purpose)
    if tomb_base and any(u.kind in ("data", "results") for u, _t, _s in staged):
        rec = state.read_tombstone(tomb_base) or {"schema": state.SCHEMA, "sample": scan.sample, "first_cleaned": now, "categories": {}, "removed": [], "runs": 0}
        rec.update({"version": __version__, "last_cleaned": now, "policy": policy_label, "status": "pending", "runs": int(rec.get("runs", 0)) + 1})
        for u, _t, _s in staged:
            if u.kind in ("data", "results"):
                c = rec["categories"].setdefault(u.category, {"files": 0, "bytes": 0})
                c["files"] += u.files
                c["bytes"] += u.bytes
                if len(rec["removed"]) < 500:
                    rec["removed"].append({"root": u.kind, "path": u.rel, "category": u.category, "bytes": u.bytes})
                else:
                    rec["removed_truncated"] = True
        try:
            state.write_tombstone(tomb_base, rec)
        except OSError as exc:
            out["errors"].append(f"{scan.sample}: cannot write the tombstone: {exc.strerror or exc}")
    # 4. remove the renamed files
    for u, target, stage in staged:
        errs = remove_tree(target)
        if not errs:
            out["freed"] += u.bytes
            out["files"] += u.files
            out["per_category"][u.category] = out["per_category"].get(u.category, 0) + u.bytes
            log_rows.append([now, scan.sample, u.category, u.files, u.bytes, "ok", policy_label, __version__, u.rel])
        else:
            left = _tree_stats(target, None)[1] if os.path.isdir(target) else (os.path.getsize(target) if os.path.exists(target) else 0)
            freed = max(0, u.bytes - left)
            out["freed"] += freed
            out["per_category"][u.category] = out["per_category"].get(u.category, 0) + freed
            out["errors"].append(f"{scan.sample}: {u.rel}: {errs[0]} (the rest stays in {STAGING}; the next clean finishes it)")
            log_rows.append([now, scan.sample, u.category, u.files, freed, "error", policy_label, __version__, errs[0]])
    for stage in {s for _u, _t, s in staged}:
        try:
            os.rmdir(_lp(stage))
        except OSError:
            pass
    if tomb_base and os.path.isfile(state.tombstone_path(tomb_base)):
        rec = state.read_tombstone(tomb_base)
        if rec and not [e for e in out["errors"] if e.startswith(scan.sample + ":")]:
            rec["status"] = "done"
            try:
                state.write_tombstone(tomb_base, rec)
            except OSError:
                pass
    return out


def _acquire_lock(results_root):
    path = os.path.join(str(results_root), LOCK)
    try:
        age = time.time() - os.path.getmtime(path)
        if age < LOCK_STALE_SECONDS:
            raise CleanupError(f"another `plasbench clean` seems to be running (lock {path}); if it is not, delete that file")
        os.unlink(path)
    except FileNotFoundError:
        pass
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise CleanupError(f"another `plasbench clean` seems to be running (lock {path})")
    with os.fdopen(fd, "w") as handle:
        handle.write(f"{os.getpid()} {time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
    return path


def _run_active(study) -> bool:
    """True when a pipeline run seems to be going on in this study (a `.run.*` scratch folder whose owner process is alive, or, where that cannot be told, touched in the last hour)."""
    if not study:
        return False
    tmp = Path(study) / "tmp"
    try:
        entries = [e for e in os.scandir(tmp) if e.name.startswith(".run.") and e.is_dir(follow_symlinks=False)]
    except OSError:
        return False
    for e in entries:
        pid = None
        try:
            pid = int(Path(e.path, "owner").read_text().split()[0])
        except (OSError, ValueError, IndexError):
            pass
        if pid and os.name == "posix":
            try:
                os.kill(pid, 0)
                return True
            except ProcessLookupError:
                continue
            except OSError:
                return True
        try:
            if time.time() - e.stat().st_mtime < 3600:
                return True
        except OSError:
            continue
    return False


def execute(scanned, plan, apply=True, policy_label="", check_running=True, progress=None) -> dict:
    """Carry the plan out (or, with apply=False, return what it would do). Never raises for a file problem; errors are collected."""
    result = {"freed_bytes": 0, "freed_files": 0, "errors": [], "per_category": {}, "samples_cleaned": 0, "applied": bool(apply), "planned_bytes": plan["total_bytes"],
              "skipped": plan["isolates"]["skipped"], "log": ""}
    if not apply:
        return result
    results_root = scanned["roots"]["results"]
    study = scanned["study"]
    if check_running and _run_active(study):
        raise CleanupError("a PlasBench run seems to be active in this study; wait for it to finish (or stop it), then clean")
    lock = _acquire_lock(results_root)
    log_path = str((study or Path(results_root)) / LOG_NAME)
    result["log"] = log_path
    state = scanned["state"]
    try:
        from . import data_use
        for scan, units in plan["_chosen"]:
            holder = data_use.busy_samples(scanned["roots"]["data"]).get(scan.sample)
            if holder:      # another run reads this isolate from the shared data folder
                result["errors"].append(f"{scan.sample}: left alone, another run is using it ({holder})")
                continue
            rows = []
            res = _clean_sample(scan, units, state, policy_label, rows)
            _log_append(log_path, rows)
            result["freed_bytes"] += res["freed"]
            result["freed_files"] += res["files"]
            result["errors"] += res["errors"]
            for k, v in res["per_category"].items():
                result["per_category"][k] = result["per_category"].get(k, 0) + v
            if res["freed"] or res["files"]:
                result["samples_cleaned"] += 1
            if progress:
                progress(scan.sample, res)
        # an interrupted removal nobody selected a category for is still finished
        chosen_samples = {s.sample for s, _u in plan["_chosen"]}
        for scan in scanned["scans"]:
            if scan.sample in chosen_samples or scan.sample == "(study)":
                continue
            pending = [u for u in scan.units if u.rel == STAGING and not u.reason]
            if pending:
                rows = []
                res = _clean_sample(scan, pending, state, policy_label, rows)
                _log_append(log_path, rows)
                result["freed_bytes"] += res["freed"]
                result["errors"] += res["errors"]
                for k, v in res["per_category"].items():
                    result["per_category"][k] = result["per_category"].get(k, 0) + v
    finally:
        try:
            os.unlink(lock)
        except OSError:
            pass
    return result


def run(root, data_dir, results_dir, policy, apply=True, samples=None, **options) -> dict:
    """Clean `results_dir`'s isolates (their reads and intermediates live in `data_dir`): the function batches call. `policy` is minimal | reads | aggressive, a list or comma
    string of category names, or 'all'. `samples` is a list of ids, a sheet path, or None for every isolate in the results tables. Only isolates with complete results are
    touched unless even_if_incomplete=True. Returns {'freed_bytes', 'errors', 'per_category', ...}; a refusal (a root that looks wrong, a run in progress) comes back as an error
    entry, never as an exception, so a long batch loop is not stopped by it. Options: log_dir, log_days, sheet, even_if_incomplete, check_running, progress."""
    try:
        cat = load_catalogue(root)
        categories = policy_categories(cat, policy)
        scanned = scan_all(root, data_dir, results_dir, samples, options.get("log_dir"), options.get("log_days", DEFAULT_LOG_DAYS), options.get("sheet"), catalogue=cat)
        label = policy if isinstance(policy, str) else ",".join(policy)
        plan = make_plan(scanned, categories, options.get("even_if_incomplete", False), label)
        return execute(scanned, plan, apply, label, options.get("check_running", True), options.get("progress"))
    except CleanupError as exc:
        return {"freed_bytes": 0, "freed_files": 0, "errors": [str(exc)], "per_category": {}, "samples_cleaned": 0, "applied": False, "refused": True, "skipped": []}


# ------------------------------------------------------------------ folders for a study
def resolve_dirs(root, study=None, results_dir=None, data_dir=None, batch=None):
    """(data_dir, results_dir, log_dir or None, sample ids or None) for --study NAME / --results-dir D --data-dir D (and --batch K of a batched study)."""
    ids = None
    if study:
        from . import studies
        try:
            folder = studies.study_path(root, study)
        except ValueError as exc:
            raise CleanupError(str(exc))
        if not (folder / "study.json").is_file():
            raise CleanupError(f"there is no study named {study} (looked for {folder})")
        results = folder / "results"
        logs = folder / "logs"
        if batch is not None:
            bdir = folder / "batches" / f"b{int(batch):04d}"
            if not bdir.is_dir():
                raise CleanupError(f"study {study} has no batch {batch} (looked for {bdir}); see `plasbench batches status --study {study}`")
            results, logs = bdir / "results", bdir / "logs"
            if (bdir / "samples.tsv").is_file():
                ids = read_sample_list(bdir / "samples.tsv")
        if data_dir:
            data = Path(data_dir)
        else:
            rec = studies.data_record(folder)
            if rec.get("data_location") in ("study", "custom") and rec.get("data_dir"):
                data = Path(rec["data_dir"])
            else:
                from . import cli
                data = cli.configured_data_dir(Path(root))
        return data, results, logs, ids
    if not results_dir or not data_dir:
        raise CleanupError("give --study NAME, or both --results-dir and --data-dir")
    return Path(data_dir), Path(results_dir), None, ids


# ------------------------------------------------------------------ command line
def add_parsers(sub):
    du = sub.add_parser("disk-usage", help="Show what a study's folders hold and how much `plasbench clean` could free (read-only).")
    _folder_args(du)
    du.add_argument("--json", action="store_true", help="Print the result as JSON.")
    du.add_argument("--log-days", type=int, default=DEFAULT_LOG_DAYS, metavar="N", help="Logs older than N days count as removable (default %(default)s).")
    cl = sub.add_parser("clean", help="Delete files you will not need again (reads, intermediates, leftovers, old logs) for finished isolates. Dry run unless --apply.")
    _folder_args(cl)
    choice = cl.add_mutually_exclusive_group()
    choice.add_argument("--what", metavar="CATEGORIES", help="Comma-separated categories to delete (see `plasbench disk-usage`), or 'all' for every deletable one.")
    choice.add_argument("--policy", choices=POLICIES, help="minimal = download leftovers and tool output folders; reads = minimal + downloaded and trimmed reads; aggressive = reads + assembler work folders + old logs.")
    cl.add_argument("--samples", dest="clean_samples", type=Path, metavar="FILE", help="Only these isolates (a sample sheet or one id per line).")
    cl.add_argument("--batch", type=int, metavar="K", help="Only the isolates of batch K of a batched study.")
    cl.add_argument("--apply", action="store_true", help="Really delete. Without it nothing is changed: the plan is shown.")
    cl.add_argument("--yes", action="store_true", help="Do not ask for confirmation (needed when there is no terminal).")
    cl.add_argument("--even-if-incomplete", action="store_true", help="Also clean isolates whose results are not complete (their reads may be needed to finish them).")
    cl.add_argument("--even-if-running", action="store_true", help="Do not stop when a run seems to be active in the study.")
    cl.add_argument("--log-days", type=int, default=DEFAULT_LOG_DAYS, metavar="N", help="Logs older than N days are removable (default %(default)s).")
    cl.add_argument("--json", action="store_true", help="Print the plan/result as JSON.")


def _folder_args(p):
    p.add_argument("--study", metavar="NAME", help="The study to examine (its results, logs and data folder).")
    p.add_argument("--results-dir", type=Path, help="A results folder (instead of --study).")
    p.add_argument("--data-dir", type=Path, help="The data folder holding the reads (instead of the study's).")


def _print_json(obj):
    print(json.dumps(obj, indent=2, default=str))


def disk_usage_command(args, root) -> int:
    try:
        data, results, logs, ids = resolve_dirs(root, args.study, args.results_dir, args.data_dir)
        cat = load_catalogue(root)
        scanned = scan_all(root, data, results, ids, logs, args.log_days, catalogue=cat)
        plan = make_plan(scanned, [], False, "")
    except CleanupError as exc:
        print(f"plasbench disk-usage: {exc}", file=sys.stderr)
        return 2
    pub = public_plan(plan)
    if args.json:
        _print_json(pub)
        return 0
    print(format_plan(plan).replace("DRY RUN: nothing is deleted", "READ ONLY: nothing is changed"))
    print("")
    print("  Reclaimable now (isolates with complete results), by policy:")
    for p in POLICIES:
        print(f"    {p:<11}{human(plan['policies_free'][p]):>10}   plasbench clean {('--study ' + args.study) if args.study else '--results-dir ... --data-dir ...'} --policy {p}")
    print(f"  Protected (never deleted): {human(plan['protected_bytes'])}")
    return 0


def _ask(prompt):
    try:
        return input(prompt)
    except EOFError:
        return ""


def clean_command(args, root) -> int:
    try:
        data, results, logs, ids = resolve_dirs(root, args.study, args.results_dir, args.data_dir, args.batch)
        if args.clean_samples:
            listed = read_sample_list(args.clean_samples)
            ids = listed if ids is None else [i for i in ids if i in set(listed)]
        cat = load_catalogue(root)
        if args.apply and not (args.what or args.policy):
            raise CleanupError("choose what to delete: --policy minimal|reads|aggressive or --what CATEGORIES (a dry run without --apply shows the effect first)")
        label = args.policy or args.what or "minimal"
        categories = policy_categories(cat, args.policy or args.what or "minimal")
        scanned = scan_all(root, data, results, ids, logs, args.log_days, catalogue=cat)
        plan = make_plan(scanned, categories, args.even_if_incomplete, label)
    except CleanupError as exc:
        print(f"plasbench clean: {exc}", file=sys.stderr)
        return 2
    if args.json and not args.apply:
        _print_json(public_plan(plan))
        return 0
    if not args.json:
        print(format_plan(plan, args.apply))
    if not args.apply:
        if not args.json:
            print("\nNothing was deleted. To delete exactly this, run the same command with --apply.")
        return 0
    if plan["total_bytes"] == 0 and not any(u.rel == STAGING for s in scanned["scans"] for u in s.units):
        print("\nNothing to delete.")
        return 0
    if not args.yes:
        if not sys.stdin or not sys.stdin.isatty():
            print("plasbench clean: this is not an interactive session, so deleting needs --yes (after reading the plan above).", file=sys.stderr)
            return 2
        answer = _ask(f"\nDelete {plan['total_files']} file(s), {human(plan['total_bytes'])} ({plan['total_bytes']} bytes), from {plan['isolates']['cleanable']} isolate(s)? This cannot be undone. Type yes to continue: ")
        if answer.strip().lower() != "yes":
            print("Cancelled: nothing was deleted.")
            return 1
    try:
        res = execute(scanned, plan, True, label, not args.even_if_running)
    except CleanupError as exc:
        print(f"plasbench clean: {exc}", file=sys.stderr)
        return 2
    if args.json:
        _print_json(res)
    else:
        print(f"\nFreed {human(res['freed_bytes'])} ({res['freed_files']} file(s)) from {res['samples_cleaned']} isolate(s). Log: {res['log']}")
        for k, v in sorted(res["per_category"].items()):
            print(f"  {k}: {human(v)}")
        if res["errors"]:
            print(f"\n{len(res['errors'])} problem(s); everything else went on:", file=sys.stderr)
            for e in res["errors"][:30]:
                print(f"  {e}", file=sys.stderr)
    return 1 if res["errors"] else 0


def after_run(root, args, data_dir, results_dir, log_dir, policy, samples=None) -> int:
    """`run --cleanup POLICY`: applied after a SUCCESSFUL run, for the isolates whose results are complete. Returns the exit code to add (0 ok, 1 problems)."""
    print(f"[plasbench] --cleanup {policy}: removing files that finished isolates will not need again ...")
    res = run(root, data_dir, results_dir, policy, True, samples, log_dir=log_dir, check_running=False)
    if res.get("refused"):
        print(f"[plasbench] cleanup skipped: {res['errors'][0]}", file=sys.stderr)
        return 1
    print(f"[plasbench] cleanup freed {human(res['freed_bytes'])} from {res['samples_cleaned']} isolate(s)" + (f"; log: {res['log']}" if res.get("log") else ""))
    for e in res["errors"][:20]:
        print(f"[plasbench]   {e}", file=sys.stderr)
    return 1 if res["errors"] else 0


# ------------------------------------------------------------------ the window (plasbench/webui.py)
def web_plan(root, study, policy=None, what=None, even_if_incomplete=False, batch=None):
    """(scanned, plan, label) for a NAMED study only: the window never takes a folder path, so it cannot be pointed outside the study and its data folder."""
    if not isinstance(study, str) or not study.strip():
        raise CleanupError("choose a study")
    cat = load_catalogue(root)
    data, results, logs, ids = resolve_dirs(root, study.strip(), None, None, batch)
    if what:
        label = what if isinstance(what, str) else ",".join(what)
        categories = policy_categories(cat, label)
    else:
        label = policy or "minimal"
        if label not in POLICIES:
            raise CleanupError(f"unknown policy {label}")
        categories = policy_categories(cat, label)
    scanned = scan_all(root, data, results, ids, logs, DEFAULT_LOG_DAYS, catalogue=cat)
    return scanned, make_plan(scanned, categories, bool(even_if_incomplete), label), label


def web_usage(root, study, policy=None, what=None, even_if_incomplete=False) -> dict:
    return public_plan(web_plan(root, study, policy, what, even_if_incomplete)[1])


def web_clean(root, body) -> dict:
    """Dry run unless body['apply'] is true; applying needs body['confirm_bytes'] to be exactly the byte total the plan shows now (the typed confirmation)."""
    scanned, plan, label = web_plan(root, body.get("study"), body.get("policy"), body.get("what"), body.get("even_if_incomplete"))
    if not body.get("apply"):
        return {"applied": False, "plan": public_plan(plan)}
    try:
        typed = int(str(body.get("confirm_bytes", "")).strip())
    except ValueError:
        raise CleanupError("type the number of bytes shown to confirm")
    if typed != plan["total_bytes"]:
        raise CleanupError(f"the confirmation does not match: this would free {plan['total_bytes']} bytes (you typed {typed}); look at the plan again")
    res = execute(scanned, plan, True, label, True)
    return {"applied": True, "result": res, "plan": public_plan(plan)}
