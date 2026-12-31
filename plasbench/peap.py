"""`plasbench peap pack` and `plasbench peap draw`: the two helpers of the PlasBench Early Access Pilot (PEAP).

pack  Collects one study's FULL results folder and FULL logs into one zip, `peap_return_<ID>.zip`, so that a participant has one file to send and the
      developer has what is needed to study the faults. What it does, so a participant can trust it:
        - every file under the study's `results/` and `logs/` folders, plus `study.json`; nothing else (no reads, assemblies, databases, `config/local.env`,
          dot files, links, or files over the size limit, which are named in the manifest);
        - text is redacted: secrets, e-mail, home folders, the user's name, and (logs only) addresses; tables keep checksums, accessions and versions;
        - columns of tables that hold file paths are dropped (by name, or because the values are absolute paths) and named in the manifest;
        - the participant's own return files (`peap_return.tsv`, `peap_survey.tsv`, `rebuild_report.*`) are added when found, and must carry the same ID;
        - a manifest (file, bytes, sha256, what was done) and a README are written inside the zip, and the zip's own sha256 is printed.
      It never uploads anything. The participant is asked to open the zip and read it before sending it.
draw  The optional task T7: a reproducible, personal draw of 3 to 10 isolates from a pool the owner has prepared. The pool is sorted by a hash of the
      isolate and a fixed seed; participant Pnn takes block nn of ten rows and keeps the first N of them. So a draw is the same every time, a smaller N is the
      start of a larger one, and no two participants share an isolate. Isolates in an exclusion file (registered, holdout, evaluation, or `public-v1`) are
      removed first, by sample, assembly, BioSample and BioProject.

Standard library only. Exit codes: 0 done, 1 a file could not be written, 2 the request is wrong (ID, study, pool, mismatch).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from . import __version__, issue_report

PARTICIPANT = re.compile(r"^P\d{2}$")
DEFAULT_MAX_MB = 25                      # GitHub's limit for an attached file is 25 MB; a bigger zip is sent privately
PER_FILE_MAX = 50 * 1024 * 1024          # one file bigger than this is left out and named in the manifest
TEXT_SUFFIXES = {".tsv", ".csv", ".txt", ".md", ".json", ".log", ".html", ".htm", ".yml", ".yaml", ".sh", ".err", ".out", ".events", ".jsonl", ".cfg", ".ini", ".toml", ".xml", ".tex", ""}
TABLE_SUFFIXES = {".tsv", ".csv"}
SKIP_NOTE = "binary, sequence or alignment data, never included"
PATH_HEADER = re.compile(r"(^|_)(path|paths|dir|dirs|directory|folder)$|_(file|files|log|logfile)$|^(path|abs_path|dir|directory|folder)$", re.I)
ABS_PATH = re.compile(r"^(~|/|[A-Za-z]:[\\/]|\\\\)\S*[\\/]\S*")
RETURN_FILES = ("peap_return.tsv", "peap_survey.tsv", "rebuild_report.tsv", "rebuild_report.txt")
BLOCK = 10                               # rows kept for each participant in a draw
DRAW_MIN, DRAW_MAX = 3, 10
EXCLUDE_KEYS = ("sample_id", "assembly_accession", "biosample", "bioproject")
DEFAULT_SEED = "peap-t7-v1"


class PackError(Exception):
    """A request that cannot be met; the message says what to change."""


# ------------------------------------------------------------------------------------------------------------------------------------------ text
def _who():
    home = str(Path(os.path.expanduser("~")))
    user = os.path.basename(home.rstrip("/\\")) or os.environ.get("USER") or os.environ.get("USERNAME") or ""
    try:
        host = issue_report._safe_hostname()
    except Exception:  # noqa: BLE001
        host = ""
    return home, user, host


def looks_like_path(value: str) -> bool:
    return bool(ABS_PATH.match(value.strip()))


def drop_path_columns(text: str) -> tuple:
    """(table text with the path columns removed, [names of the removed columns]). A column goes when its name says it holds a path, or when at least 90% of
    its non-empty cells are absolute paths. Comment lines (#) stay; rows of a different length are kept as they are."""
    lines = text.split("\n")
    head_at = next((i for i, l in enumerate(lines) if l.strip() and not l.startswith("#")), None)
    if head_at is None:
        return text, []
    sep = "," if lines[head_at].count(",") > lines[head_at].count("\t") else "\t"
    header = lines[head_at].rstrip("\r").split(sep)
    rows = [l.rstrip("\r").split(sep) for l in lines[head_at + 1:] if l.strip() and not l.startswith("#")]
    drop = []
    for i, name in enumerate(header):
        if PATH_HEADER.search(name.strip()):
            drop.append(i)
            continue
        cells = [r[i].strip() for r in rows if len(r) > i and r[i].strip()]
        if cells and sum(1 for c in cells if looks_like_path(c)) / len(cells) >= 0.9:
            drop.append(i)
    if not drop:
        return text, []
    gone = set(drop)
    out = []
    for n, line in enumerate(lines):
        if n < head_at or not line.strip() or line.startswith("#"):
            out.append(line)
            continue
        cells = line.rstrip("\r").split(sep)
        out.append(sep.join(c for i, c in enumerate(cells) if i not in gone) + ("\r" if line.endswith("\r") else ""))
    return "\n".join(out), [header[i].strip() for i in drop]


class Packer:
    def __init__(self, participant, home=None, user=None, host=None, per_file_max=PER_FILE_MAX):
        self.participant = participant
        self.home, self.user, self.host = (home, user, host) if home is not None else _who()
        self.per_file_max = per_file_max
        self.files = []             # (arcname, bytes, treatment, source)
        self.skipped = []           # (source, reason)

    def clean(self, text, tables=False):
        return issue_report.redact(text, self.home, self.user, self.host, tables=tables)

    def add_bytes(self, arc, data: bytes, treatment, source=""):
        self.files.append((arc, data, treatment, source))

    def add_file(self, arc, path: Path, logs=False):
        suffix = path.suffix.lower()
        try:
            size = path.stat().st_size
        except OSError as exc:
            self.skipped.append((str(arc), f"could not be read: {exc.strerror or exc}"))
            return
        if suffix not in TEXT_SUFFIXES:
            self.skipped.append((str(arc), SKIP_NOTE))
            return
        if size > self.per_file_max:
            self.skipped.append((str(arc), f"larger than {self.per_file_max // (1024 * 1024)} MB ({size // (1024 * 1024)} MB): send it separately if it is needed"))
            return
        try:
            raw = path.read_bytes()
        except OSError as exc:
            self.skipped.append((str(arc), f"could not be read: {exc.strerror or exc}"))
            return
        if b"\x00" in raw[:4096]:
            self.skipped.append((str(arc), SKIP_NOTE))
            return
        text = raw.decode("utf-8", errors="replace")
        treatment = ["redacted"]
        if suffix in TABLE_SUFFIXES:
            text, dropped = drop_path_columns(text)
            if dropped:
                treatment.append("path columns dropped: " + ", ".join(dropped))
            text = self.clean(text, tables=True)
        else:
            text = self.clean(text, tables=not logs and suffix in {".json", ".md", ".html", ".htm"})
        self.add_bytes(arc, text.encode("utf-8"), "; ".join(treatment), str(path.name))

    def add_tree(self, arc_root, folder: Path, logs=False):
        if not folder.is_dir() or folder.is_symlink():
            return 0
        n = 0
        for base, dirs, names in os.walk(folder, followlinks=False):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not os.path.islink(os.path.join(base, d)))
            for name in sorted(names):
                full = Path(base) / name
                rel = full.relative_to(folder).as_posix()
                if name.startswith(".") or full.is_symlink():
                    self.skipped.append((f"{arc_root}/{rel}", "hidden file or link, never included"))
                    continue
                self.add_file(f"{arc_root}/{rel}", full, logs=logs)
                n += 1
        return n


def _read_table(path: Path):
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as fh:
            lines = [l for l in fh.read().splitlines() if l.strip() and not l.startswith("#")]
    except OSError:
        return []
    return list(csv.DictReader(lines, delimiter="\t"))


def alias_tables(packer: Packer, results: Path):
    """The four short run tables the return specification names, taken from the full results (path columns left out)."""
    out = []
    ts = results / "tool_status.tsv"
    if ts.is_file():
        rows = _read_table(ts)
        keep = [c for c in ("sample", "tool", "status", "runtime_seconds", "peak_rss_kb") if rows and c in rows[0]]
        if keep:
            body = "\t".join(keep) + "\n" + "\n".join("\t".join(str(r.get(c, "")).replace("\t", " ").replace("\n", " ") for c in keep) for r in rows) + "\n"
            packer.add_bytes("peap_tool_status.tsv", body.encode("utf-8"), "columns " + ",".join(keep), "tool_status.tsv")
            out.append("peap_tool_status.tsv")
    for src, name in (("disk_usage.tsv", "peap_disk_usage.tsv"), ("benchmark.scores.core.tsv", "peap_scores_core.tsv")):
        p = results / src
        if p.is_file():
            text, dropped = drop_path_columns(p.read_text(encoding="utf-8", errors="replace"))
            packer.add_bytes(name, packer.clean(text, tables=True).encode("utf-8"), "copy" + (f"; path columns dropped: {', '.join(dropped)}" if dropped else ""), src)
            out.append(name)
    manifest = results / "run_manifest.json"
    if manifest.is_file():
        try:
            hardware = json.loads(manifest.read_text(encoding="utf-8"))["platform"]["hardware"]
            body = "key\tvalue\n" + "".join(f"{k}\t{str(v).replace(chr(9), ' ').replace(chr(10), ' ')}\n" for k, v in hardware.items())
            packer.add_bytes("peap_hardware.tsv", packer.clean(body, tables=True).encode("utf-8"), "from run_manifest.json platform.hardware", "run_manifest.json")
            out.append("peap_hardware.tsv")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return out


def own_files(packer: Packer, folder: Path, participant: str) -> list:
    """The participant's return files found in `folder`. A file carrying another participant ID is an error; a missing one is only reported."""
    found, problems = [], []
    for name in RETURN_FILES:
        p = folder / name
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if name in ("peap_return.tsv", "peap_survey.tsv"):
            ids = {r.get("participant_id") or (r.get("value") if r.get("key") == "participant_id" else None) for r in _read_table_text(text)}
            ids.discard(None)
            ids.discard("")
            if ids and ids != {participant}:
                problems.append(f"{name} carries the participant ID {', '.join(sorted(ids))}, not {participant}")
                continue
        packer.add_bytes(name, packer.clean(text, tables=name.endswith(".tsv")).encode("utf-8"), "redacted (read it: your own notes are checked for names, e-mail and tokens, not for meaning)", name)
        found.append(name)
    if problems:
        raise PackError("; ".join(problems) + ". Fix the file or give the right --participant.")
    return found


def _read_table_text(text):
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("#")]
    return list(csv.DictReader(lines, delimiter="\t"))


# ------------------------------------------------------------------------------------------------------------------------------------------ the return forms
TASKS = ("T1", "T2", "T3", "T4", "T5", "T6")
RETURN_HEADER = ("participant_id", "task", "status", "minutes", "needed_help", "stuck_at", "issue", "note")
YES = {"y", "yes", "true", "1"}
NO = {"n", "no", "false", "0"}


def _cell(text, limit=300):
    return " ".join(str(text or "").replace("\t", " ").split())[:limit]


def detect_threads(study_dir: Path) -> str:
    """The --threads value of the study's last recorded command, or 'default'."""
    try:
        runs = json.loads((Path(study_dir) / "study.json").read_text(encoding="utf-8")).get("runs") or []
    except (OSError, ValueError, AttributeError):
        return "default"
    for run in reversed(runs):
        m = re.search(r"--threads[ =](\d+)", str(run.get("command", "")) if isinstance(run, dict) else "")
        if m:
            return m.group(1)
    return "default"


def detect_tasks(study_dir: Path, root, return_dir: Path) -> dict:
    """{task: (status, note)} for what the study and the return folder show by themselves: T1 (the demo report exists), T3 (the run's tables), T6 (the rebuild
    report). T2, T4 and T5 are the participant's own judgement, so they are never guessed."""
    found = {}
    demo = (Path(root) / "results_demo" / "benchmark.report.html") if root else None
    if demo and demo.is_file():
        found["T1"] = ("pass", "the demo report exists (found by plasbench peap pack)")
    status = Path(study_dir) / "results" / "tool_status.tsv"
    scores = Path(study_dir) / "results" / "benchmark.scores.core.tsv"
    if status.is_file():
        rows = _read_table(status)
        failed = sum(1 for r in rows if (r.get("status") or "").strip().lower() == "failed")
        if rows and scores.is_file() and not failed:
            found["T3"] = ("pass", f"{len(rows)} tool runs, none failed (found by plasbench peap pack)")
        elif rows:
            found["T3"] = ("partial", f"{len(rows)} tool runs, {failed} failed" + ("" if scores.is_file() else ", no core scores table") + " (found by plasbench peap pack)")
    txt = Path(return_dir) / "rebuild_report.txt"
    if txt.is_file():
        m = re.search(r"reproduced\s*=\s*(\d+)\D+different\s*=\s*(\d+)", txt.read_text(encoding="utf-8", errors="replace"))
        if m:
            ok = int(m.group(1)) > 0 and int(m.group(2)) == 0
            found["T6"] = ("pass" if ok else "fail", f"reproduced={m.group(1)}, different={m.group(2)} (read from rebuild_report.txt)")
    return found


NETWORK_FS = ("nfs", "nfs4", "cifs", "smb", "smb3", "lustre", "gpfs", "beegfs", "ceph", "glusterfs", "afs", "sshfs", "fuse.sshfs", "panfs", "ocfs2")


def _mount_type(path: Path):
    """The file-system type of the mount holding `path` (Linux), or ''."""
    try:
        best, kind = "", ""
        for line in Path("/proc/mounts").read_text(encoding="utf-8", errors="replace").splitlines():
            parts = line.split()
            if len(parts) >= 3:
                mount = parts[1].replace("\\040", " ")
                if (str(path) == mount or str(path).startswith(mount.rstrip("/") + "/")) and len(mount) >= len(best):
                    best, kind = mount, parts[2]
        return kind
    except OSError:
        return ""


def _rotational(path: Path):
    """True for a spinning disk, False for a flash disk, None when the system does not say (Linux)."""
    try:
        st = os.stat(path)
        base = Path(f"/sys/dev/block/{os.major(st.st_dev)}:{os.minor(st.st_dev)}")
        for candidate in (base / "queue" / "rotational", base / ".." / "queue" / "rotational"):
            if candidate.is_file():
                return candidate.read_text().strip() == "1"
    except (OSError, AttributeError, ValueError):
        pass
    return None


def detect_storage(study_dir: Path) -> str:
    """local_ssd, local_hdd, network_or_shared or not_sure, from what the system reports about the study folder. A guess the system makes cannot be better than the
    system: a virtual disk (WSL, a virtual machine) reports what its host chose, so the record carries the evidence too (peap_resources.tsv)."""
    kind = _mount_type(Path(study_dir).resolve())
    if kind in NETWORK_FS or kind.startswith("fuse."):
        return "network_or_shared"
    rot = _rotational(Path(study_dir).resolve())
    return "not_sure" if rot is None else ("local_hdd" if rot else "local_ssd")


def resources_record(study_dir: Path) -> list:
    """[(key, value)]: what the computer is and what the run was given, measured, so the participant does not have to say it."""
    import platform
    import shutil
    rows = [("os", platform.platform()), ("python", platform.python_version()), ("wsl", "yes" if os.environ.get("WSL_DISTRO_NAME") else "no"),
            ("cores_seen", str(os.cpu_count() or ""))]
    try:
        hardware = json.loads((Path(study_dir) / "results" / "run_manifest.json").read_text(encoding="utf-8"))["platform"]["hardware"]
        rows += [(f"run_{k}", str(v)) for k, v in hardware.items()]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        rows.append(("run_hardware", "not recorded by the run"))
    rows.append(("threads_setting", detect_threads(study_dir)))
    kind = _mount_type(Path(study_dir).resolve()) if sys.platform.startswith("linux") else ""
    rows += [("study_filesystem", kind or "unknown"), ("study_disk_rotational", {True: "yes", False: "no", None: "unknown"}[_rotational(Path(study_dir).resolve()) if sys.platform.startswith("linux") else None]),
             ("storage_type", detect_storage(study_dir) if sys.platform.startswith("linux") else "not_sure")]
    try:
        free = shutil.disk_usage(str(study_dir)).free / (1024 ** 3)
        rows.append(("study_disk_free_gb", f"{free:.0f}"))
    except OSError:
        pass
    return [(k, v.replace("\t", " ").replace("\n", " ")) for k, v in rows]



def make_forms(participant, study_dir, root, return_dir, ask=None, hardware=None) -> list:
    """Write peap_return.tsv and peap_survey.tsv into `return_dir` when they are not there, filled in as far as the study shows. With `ask` (a function taking a question
    and a default) the few answers only the participant has are asked, each one skippable. Existing files are never touched. Returns the names written."""
    return_dir = Path(return_dir)
    written = []
    auto = detect_tasks(study_dir, root, return_dir)
    need_return = not (return_dir / "peap_return.tsv").exists()
    need_survey = not (return_dir / "peap_survey.tsv").exists()
    answers = {}
    if ask and (need_return or need_survey):
        print("[plasbench] A few questions only you can answer. Press Enter to skip any of them (you can edit the files afterwards).")
    def q(key, text, default=""):
        answers[key] = _cell(ask(text, default)) if ask else default
        return answers[key]
    if need_return:
        status, notes = {}, {}
        for t, (st, note) in auto.items():
            status[t], notes[t] = st, note
        if ask:
            for t, text in (("T2", "T2: did you say that the demo data are synthetic? (yes/no)"), ("T4", "T4: did you correctly say whether any claim is supported? (yes/no)"),
                            ("T5", "T5: after you interrupted a run, was no finished work repeated? (yes/no, Enter if you did not try)")):
                a = q(t, text).lower()
                if a in YES:
                    status[t] = "pass"
                elif a in NO:
                    status[t] = "fail"
            help_tasks = q("help", "Did you go outside the guide to get past anything (ask someone, search the web, open an issue)? Which tasks, e.g. T1,T3 (Enter for none)").upper()
            issues = q("issues", "The GitHub issue number(s) you opened, e.g. 412,415 (Enter for none)") if help_tasks else ""
            stuck = q("stuck", "Where did you get stuck, in a few words (Enter for nowhere)") if help_tasks else ""
        else:
            help_tasks = issues = stuck = ""
        helped = {t.strip() for t in re.split(r"[ ,;]+", help_tasks) if t.strip()}
        lines = ["\t".join(RETURN_HEADER)]
        for t in TASKS:
            st = status.get(t, "not_attempted")
            lines.append("\t".join([participant, t, st, "", ("yes" if t in helped else "no") if st != "not_attempted" else "", _cell(stuck) if t in helped else "",
                                     _cell(issues) if t in helped else "", _cell(notes.get(t, ""))]))
        t7 = sorted(return_dir.glob(f"peap_t7_{participant}.draw.json"))
        if t7:
            lines.append("\t".join([participant, "T7", "partial", "", "", "", "", "a T7 draw was made; set the status once its run finished"]))
        lines.append("\t".join([participant, "W1", "not_attempted", "", "", "", "", "wave 2 only"]))
        (return_dir / "peap_return.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
        written.append("peap_return.tsv")
    if need_survey:
        if ask:
            hours = q("hours", "About how many hours did you spend in all? (a whole number)")
            again = q("again", "Would you run PlasBench again on your own data? (yes/maybe/no)").lower()
            clear = q("clear", "What was clearest? (one line)")
            confusing = q("confusing", "What was most confusing? (one line)")
            support = q("support", "May the developer ask you for a written statement of support later? (yes/no)").lower()
        else:
            hours = again = clear = confusing = support = ""
        storage = detect_storage(study_dir) if sys.platform.startswith("linux") else "not_sure"
        mbps = "not_sure"
        rows = [("participant_id", participant), ("total_hours", hours), ("would_use_again", again if again in ("yes", "maybe", "no") else ""), ("clearest", clear),
                ("most_confusing", confusing), ("storage_type", storage),
                ("internet_mbps", mbps or "not_sure"), ("threads_setting", detect_threads(study_dir)),
                ("may_be_asked_for_support", "yes" if support in YES else ("no" if support in NO else ""))]
        (return_dir / "peap_survey.tsv").write_text("key\tvalue\n" + "".join(f"{k}\t{_cell(v)}\n" for k, v in rows), encoding="utf-8", newline="")
        written.append("peap_survey.tsv")
    return written


def window_path(path: Path) -> str:
    """The path as the participant's file manager shows it (Windows form under WSL), or the path itself."""
    path = Path(path).resolve()
    distro = os.environ.get("WSL_DISTRO_NAME")
    if distro and str(path).startswith("/") and not str(path).startswith("/mnt/"):
        return "\\\\wsl$\\" + distro + str(path).replace("/", "\\")
    m = re.match(r"^/mnt/([a-z])/(.*)$", str(path))
    if distro and m:
        return m.group(1).upper() + ":\\" + m.group(2).replace("/", "\\")
    return str(path)


def open_folder(path: Path) -> bool:
    """Show the folder in the computer's file manager; False when nothing could be started (the path is printed anyway)."""
    import shutil
    import subprocess
    folder = str(Path(path).resolve().parent)
    try:
        if os.environ.get("WSL_DISTRO_NAME") and shutil.which("explorer.exe"):
            subprocess.Popen(["explorer.exe", window_path(Path(folder))])
        elif sys.platform == "win32":
            os.startfile(folder)  # noqa: S606 - the participant's own folder
        elif sys.platform == "darwin" and shutil.which("open"):
            subprocess.Popen(["open", folder])
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", folder])
        else:
            return False
        return True
    except OSError:
        return False



def build(participant, study_dir: Path, return_dir=None, root=None, how="", study_name=None, include_logs=True, include_results=True, per_file_max=PER_FILE_MAX, home=None, user=None, host=None, environment=None):
    """(Packer, notes) for one study. `environment` is the text of the environment report (made here with issue-report when None)."""
    if not PARTICIPANT.match(participant or ""):
        raise PackError("the participant ID is P and two digits, for example P03 (it was given to you when you were accepted)")
    study_dir = Path(study_dir)
    if not study_dir.is_dir():
        raise PackError(f"the study folder {study_dir} does not exist")
    packer = Packer(participant, home, user, host, per_file_max)
    notes = []
    results, logs = study_dir / "results", study_dir / "logs"
    if not results.is_dir() and not logs.is_dir():
        raise PackError(f"{study_dir} has no results/ or logs/ folder, so there is nothing to pack. Run a task first, or point --study at the study you ran")
    if include_results and results.is_dir():
        packer.add_tree("results", results)
        if alias_tables_exist(results):
            notes.append("short run tables made: " + ", ".join(alias_tables(packer, results)))
    elif include_results:
        notes.append("no results/ folder in the study")
    if include_logs and logs.is_dir():
        packer.add_tree("logs", logs, logs=True)
    elif include_logs:
        notes.append("no logs/ folder in the study")
    record = study_dir / "study.json"
    if record.is_file():
        packer.add_file("study.json", record)
    if environment is None:
        try:
            environment = issue_report.collect(root, how, study_name, 0, False, True, False)["markdown"]
        except Exception as exc:  # noqa: BLE001 - the pack still goes ahead without it
            environment = f"(the environment report could not be made: {type(exc).__name__}: {exc})"
            notes.append("the environment report could not be made; run `plasbench issue-report --out peap_environment.md` and send it too")
    packer.add_bytes("peap_environment.md", packer.clean(environment).encode("utf-8"), "made by plasbench issue-report; redacted", "")
    packer.add_bytes("peap_resources.tsv", packer.clean("key\tvalue\n" + "".join(f"{k}\t{v}\n" for k, v in resources_record(study_dir)), tables=True).encode("utf-8"),
                     "measured by plasbench peap pack", "")
    found = own_files(packer, Path(return_dir) if return_dir else Path.cwd(), participant)
    for needed in ("peap_return.tsv", "peap_survey.tsv"):
        if needed not in found:
            notes.append(f"{needed} was not found in {Path(return_dir) if return_dir else Path.cwd()}: add it to the zip by running pack again from the folder that holds it, or send it with the zip")
    return packer, notes


def alias_tables_exist(results: Path) -> bool:
    return any((results / n).is_file() for n in ("tool_status.tsv", "disk_usage.tsv", "benchmark.scores.core.tsv", "run_manifest.json"))


def manifest_text(packer: Packer, participant) -> str:
    rows = ["file\tbytes\tsha256\ttreatment\tsource"]
    for arc, data, treatment, source in sorted(packer.files, key=lambda f: f[0]):
        rows.append(f"{arc}\t{len(data)}\t{hashlib.sha256(data).hexdigest()}\t{treatment}\t{source}")
    for source, why in packer.skipped:
        rows.append(f"{source}\t0\t\tleft out: {why}\t")
    return "\n".join(rows) + "\n"


README = """PlasBench Early Access Pilot: return pack for {participant}
Made by `plasbench peap pack` (PlasBench {version}) on {when} UTC.

What is in this zip
  results/, logs/   the full results and logs folders of the study you ran, as text; files that are not text, and any file over the size limit, are
                    named in PACK_MANIFEST.tsv and left out
  study.json        the study's record
  peap_*.tsv/md     the run tables, hardware and environment the return specification asks for, and your own return files when they were found
  PACK_MANIFEST.tsv every file with its size, sha256 and what was done to it

What was done to the text
  Secrets, e-mail addresses, your user name and home folder were replaced; in logs, network addresses too. Columns of tables that hold file paths were
  removed (named in the manifest). Checksums, accession numbers and versions in tables are left as they are.
  The pack cannot know what is private to you in your own notes. Open the zip and read it before you send it.

Where it goes
  Return issue (public): https://github.com/ubeffiong/plasbench/issues/new?template=peap-return.yml  (a file over 25 MB cannot be attached)
  Privately: the e-mail addresses in the pilot guide.
"""


def write_zip(packer: Packer, participant, out: Path, when=None) -> dict:
    when = when or time.strftime("%Y-%m-%d %H:%M", time.gmtime())
    packer.add_bytes("README_PACK.txt", README.format(participant=participant, version=__version__, when=when).encode("utf-8"), "generated", "")
    manifest = manifest_text(packer, participant).encode("utf-8")
    entries = sorted(packer.files, key=lambda f: f[0]) + [("PACK_MANIFEST.tsv", manifest, "generated", "")]
    out = Path(out)
    fd, tmp = tempfile.mkstemp(prefix=out.name + ".", suffix=".part", dir=str(out.parent))
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for arc, data, _t, _s in entries:
                info = zipfile.ZipInfo(arc, time.gmtime()[:6])
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                zf.writestr(info, data)
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    return {"path": str(out), "bytes": out.stat().st_size, "sha256": digest, "files": len(entries), "skipped": len(packer.skipped)}


def _ask(text, default=""):
    try:
        reply = input(f"  {text} " + (f"[{default}] " if default else "")).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    return reply or default


def pack_command(args, root, how) -> int:
    participant = (args.participant or "").strip()
    try:
        if args.study_dir:
            study_dir, name = Path(args.study_dir).expanduser(), None
        else:
            from . import studies
            if not root:
                raise PackError("no PlasBench folder was found; give the study's folder with --study-dir")
            name = args.study
            if not name:
                listed = [e for e in studies.list_studies(root) if e.get("available", True)]
                if not listed:
                    raise PackError("no study was found; give --study NAME or --study-dir FOLDER")
                study_dir, name = Path(listed[0]["path"]), listed[0].get("name")
            else:
                study_dir = studies.study_path(root, name)
        out = Path(args.out).expanduser() if args.out else Path.cwd() / f"peap_return_{participant}.zip"
        if out.exists() and not args.force and not args.dry_run:
            raise PackError(f"{out} already exists; add --force to replace it, or choose another name with --out")
        return_dir = Path(args.return_dir).expanduser() if args.return_dir else Path.cwd()
        made = []
        if not args.dry_run and PARTICIPANT.match(participant) and Path(study_dir).is_dir():
            made = make_forms(participant, study_dir, root, return_dir, ask=None if (args.yes or not sys.stdin.isatty()) else _ask)
        packer, notes = build(participant, study_dir, return_dir, root, how, name, not args.no_logs, not args.no_results)
        for f in made:
            notes.append(f"{f} was made for you in {return_dir} from what the study shows and your answers; open it and correct anything that is wrong, then run this command again")
    except PackError as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - a study that does not resolve is a request error
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    total = sum(len(f[1]) for f in packer.files)
    print(f"[plasbench] {len(packer.files)} file(s), {total / 1024 / 1024:.1f} MB before compression; {len(packer.skipped)} left out.")
    for source, why in packer.skipped[:20]:
        print(f"[plasbench]   left out: {source} ({why})")
    if len(packer.skipped) > 20:
        print(f"[plasbench]   ... and {len(packer.skipped) - 20} more (PACK_MANIFEST.tsv lists all)")
    for note in notes:
        print(f"[plasbench] NOTE: {note}")
    if args.dry_run:
        for arc, data, treatment, _s in sorted(packer.files, key=lambda f: f[0]):
            print(f"  {len(data):>10}  {arc}  [{treatment}]")
        print("[plasbench] Dry run: nothing was written.")
        return 0
    try:
        result = write_zip(packer, participant, out)
    except OSError as exc:
        print(f"[plasbench] ERROR: could not write {out}: {exc.strerror or exc}", file=sys.stderr)
        return 1
    mb = result["bytes"] / 1024 / 1024
    where = window_path(Path(result["path"]))
    print()
    print("[plasbench] Your PEAP return file is ready:")
    print(f"    {where}   ({mb:.1f} MB, {result['files']} files)")
    print(f"    sha256 {result['sha256']}")
    if sys.stdout.isatty() and not args.no_open and open_folder(Path(result["path"])):
        print("    (the folder is open in your file manager)")
    print("[plasbench] Before you send it: open the zip and read README_PACK.txt and PACK_MANIFEST.tsv. Nothing was uploaded.")
    if mb > args.max_mb:
        print(f"[plasbench] To send: it is over {args.max_mb} MB, too large to attach to a GitHub issue. E-mail it or share it privately (the addresses are in the pilot guide), "
              "or make a smaller one with --no-logs.")
    else:
        print("[plasbench] To send: drag the file into a PEAP return issue, https://github.com/ubeffiong/plasbench/issues/new?template=peap-return.yml (it is public), "
              "or share it privately (the addresses are in the pilot guide).")
    return 0


# ------------------------------------------------------------------------------------------------------------------------------------------ draw
def _sheet(path: Path):
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            lines = [l for l in fh.read().splitlines() if l.strip() and not l.lstrip().startswith("#")]
    except OSError as exc:
        raise PackError(f"cannot read {path}: {exc.strerror or exc}")
    if not lines:
        raise PackError(f"{path} has no rows")
    reader = csv.DictReader(lines, delimiter="\t")
    return list(reader.fieldnames or []), list(reader)


def draw(pool: Path, participant, n=DRAW_MAX, excludes=(), seed=DEFAULT_SEED) -> tuple:
    """(header, rows, provenance dict). Deterministic: the same pool, exclusions, seed and participant give the same rows."""
    if not PARTICIPANT.match(participant or ""):
        raise PackError("the participant ID is P and two digits, for example P03")
    k = int(participant[1:])
    if k < 1:
        raise PackError("participant numbers start at P01")
    if not (DRAW_MIN <= n <= DRAW_MAX):
        raise PackError(f"the number of isolates is {DRAW_MIN} to {DRAW_MAX}")
    header, rows = _sheet(Path(pool))
    if "sample_id" not in header:
        raise PackError(f"{pool} has no sample_id column; it must be a sample sheet")
    ids = [r.get("sample_id", "").strip() for r in rows]
    if any(not i for i in ids) or len(set(ids)) != len(ids):
        raise PackError(f"{pool} has an empty or repeated sample_id; every row needs its own")
    banned, used = {key: set() for key in EXCLUDE_KEYS}, []
    for ex in excludes:
        eh, erows = _sheet(Path(ex))
        present = [c for c in EXCLUDE_KEYS if c in eh]
        if not present:
            raise PackError(f"{ex} has none of the columns {', '.join(EXCLUDE_KEYS)}, so it cannot exclude anything")
        for r in erows:
            for c in present:
                v = (r.get(c) or "").strip()
                if v:
                    banned[c].add(v)
        used.append({"file": Path(ex).name, "sha256": hashlib.sha256(Path(ex).read_bytes()).hexdigest(), "columns": present, "rows": len(erows)})
    kept = [r for r in rows if not any((r.get(c) or "").strip() in banned[c] for c in EXCLUDE_KEYS if c in header)]
    ordered = sorted(kept, key=lambda r: hashlib.sha256(f"{seed}|{r['sample_id'].strip()}".encode()).hexdigest())
    block = ordered[(k - 1) * BLOCK:k * BLOCK]
    if len(block) < n:
        raise PackError(f"the pool leaves {len(kept)} isolates after the exclusions, too few for {participant} (block {k} needs rows {(k - 1) * BLOCK + 1} to {(k - 1) * BLOCK + n}). "
                        "Use a larger pool or fewer participants")
    chosen = block[:n]
    prov = {"participant": participant, "n": n, "seed": seed, "block": k, "block_size": BLOCK, "pool": Path(pool).name,
            "pool_sha256": hashlib.sha256(Path(pool).read_bytes()).hexdigest(), "pool_rows": len(rows), "excluded_rows": len(rows) - len(kept),
            "excluded_by": used, "isolates": [r["sample_id"].strip() for r in chosen], "plasbench": __version__}
    return header, chosen, prov


def draw_command(args, root, how) -> int:
    participant = (args.participant or "").strip()
    try:
        if not args.pool:
            raise PackError("give the pool sheet with --pool FILE (the owner supplies it)")
        excludes = [Path(e).expanduser() for e in (args.exclude or [])]
        public_v1 = (Path(root) / "cohorts" / "public-v1.tsv") if root else None
        if public_v1 and public_v1.is_file() and not args.keep_public_v1:
            excludes.append(public_v1)          # T3 already ran these; T7 is for isolates the participant has not run
        header, rows, prov = draw(Path(args.pool).expanduser(), participant, args.n, excludes, args.seed)
        out = Path(args.out).expanduser() if args.out else Path.cwd() / f"peap_t7_{participant}.tsv"
        if out.exists() and not args.force:
            raise PackError(f"{out} already exists; add --force to replace it, or choose another name with --out")
        with open(out, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=header, delimiter="\t", lineterminator="\n", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        side = out.with_suffix(".draw.json")
        side.write_text(json.dumps(prov, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except PackError as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"[plasbench] ERROR: could not write the sheet: {exc.strerror or exc}", file=sys.stderr)
        return 1
    print(f"[plasbench] {participant}: {len(rows)} isolate(s) drawn ({', '.join(prov['isolates'])}).")
    print(f"[plasbench] Wrote {out} and {side.name} (what the draw came from). Run it with:")
    print(f"    plasbench run --cohort {out} --study pilot-t7 --threads 4")
    return 0


# ------------------------------------------------------------------------------------------------------------------------------------------ parser
def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("action", choices=("pack", "draw"), help="pack: zip the study's full results and logs for your PEAP return. draw: your personal isolates for task T7.")
    parser.add_argument("--participant", required=True, metavar="Pnn", help="Your participant ID (P and two digits).")
    parser.add_argument("--study", help="pack: the study to pack (default: the most recently updated study).")
    parser.add_argument("--study-dir", metavar="FOLDER", help="pack: the study folder itself, instead of --study.")
    parser.add_argument("--return-dir", metavar="FOLDER", help="pack: where peap_return.tsv, peap_survey.tsv and rebuild_report.* are (default: this folder).")
    parser.add_argument("--out", metavar="FILE", help="Where to write (default: peap_return_<ID>.zip for pack, peap_t7_<ID>.tsv for draw).")
    parser.add_argument("--force", action="store_true", help="Replace the output file if it exists.")
    parser.add_argument("--dry-run", action="store_true", help="pack: list what would go in the zip and write nothing.")
    parser.add_argument("--no-logs", action="store_true", help="pack: leave the logs out (a smaller zip).")
    parser.add_argument("--no-results", action="store_true", help="pack: leave the results out.")
    parser.add_argument("--max-mb", type=float, default=DEFAULT_MAX_MB, metavar="MB", help=f"pack: say so when the zip is bigger than this (default {DEFAULT_MAX_MB}, GitHub's limit for an attachment).")
    parser.add_argument("--yes", action="store_true", help="pack: do not ask the few questions only you can answer (the forms are filled in as far as the study shows).")
    parser.add_argument("--no-open", action="store_true", help="pack: do not open the folder of the finished zip.")
    parser.add_argument("--pool", metavar="FILE", help="draw: the pool sample sheet the owner supplied.")
    parser.add_argument("--n", type=int, default=DRAW_MAX, metavar="N", help=f"draw: how many isolates, {DRAW_MIN} to {DRAW_MAX} (default {DRAW_MAX}; fewer is the start of the same list).")
    parser.add_argument("--exclude", action="append", metavar="FILE", help="draw: a sheet of isolates never to draw (registered, holdout, evaluation, public-v1); repeatable.")
    parser.add_argument("--keep-public-v1", action="store_true", help="draw: do not leave out the isolates of public-v1 (they are left out by default: T3 already ran them).")
    parser.add_argument("--seed", default=DEFAULT_SEED, help="draw: the seed text (leave it unless the owner says otherwise).")


def command(args, root, how) -> int:
    return pack_command(args, root, how) if args.action == "pack" else draw_command(args, root, how)
