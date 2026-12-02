#!/usr/bin/env python3
"""Consolidate the results of several batches (or of runs made on other computers) into ONE results folder.

`plasbench run --batch-size N` runs a big cohort in batches, each in its own results folder (<study>/batches/bNNNN/results).
This script builds the union, so stage 6 and the report cover every isolate once:

  * per-sample folders  <batch>/results/<sample>/ are hard-linked into <out>/<sample>/ (copied when a hard link is not possible, and
    always copied for files that stage 6 itself writes). Nothing in a batch folder is moved, changed or deleted.
  * every top-level stage table that has a `sample` / `sample_id` column (scores.tsv, tool_status.tsv, assembly_status.tsv, ...) is
    concatenated in streaming fashion. Headers must agree exactly: a mismatch is an error, never a silent column shift.
    Tables that are not sample-keyed, and every benchmark.* table, are NOT copied: stage 6 regenerates them from the union.
  * a sample found in more than one source is owned by ONE source (the latest by default, `--prefer first` for the earliest). If the score
    rows of the copies differ the merge is refused unless --prefer is given. Every duplicate is listed in consolidation.json.
  * samples.tsv is the union of the sources' sample sheets (original lines, byte for byte).
  * consolidation.json records which batches are in, which are missing (the result is then labelled PARTIAL), duplicates, the table
    row counts and warnings about different tool sets or versions between sources.
  * unless --no-aggregate, stage 6 (scripts/run_all.sh 6: leaderboard, advisory analyses, report) is then run over the union.

Idempotent: running it again on unchanged inputs produces identical merged files. Standard library only, no network.
Source order (which one is "latest"): the plan's batches in batch order, then every --from in the order given.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEY_COLUMNS = ("sample", "sample_id")
EXCLUDED_TABLES = {"samples.tsv"}
# Files that stage 6 writes next to the evidence it validates: always copied, so a rewrite can never reach a batch folder through a hard link.
COPY_ALWAYS = re.compile(r"\.validation\.json$")
BANNER_MARK = "<!--plasbench-consolidation-->"
USABLE_STATES = ("done", "partial")


class Refuse(Exception):
    """A reason the consolidation must not go on; printed as `ERROR: ...`, exit status 2."""


# ----------------------------------------------------------------------------- small helpers
def atomic_write(path: Path, data: bytes | str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    raw = data.encode("utf-8") if isinstance(data, str) else data
    with open(tmp, "wb") as handle:
        handle.write(raw)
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


def split_sheet(raw: bytes):
    """(header line, data lines, sample-id column index): comment and blank lines skipped, every kept line exactly as written and newline-terminated."""
    header, rows = None, []
    for line in raw.split(b"\n"):
        if not line.strip() or line.lstrip().startswith(b"#"):
            continue
        if header is None:
            header = line.rstrip(b"\r")
        else:
            rows.append(line if line.endswith(b"\r") else line)
    if header is None:
        return None, [], 0
    columns = header.split(b"\t")
    idx = columns.index(b"sample_id") if b"sample_id" in columns else 0
    return header, rows, idx


def sheet_ids(rows, idx):
    return [r.split(b"\t")[idx].decode("utf-8", "replace").strip() for r in rows]


class Source:
    def __init__(self, name, kind, results_dir, sheet=None, batch_id=None, state=None, order=0):
        self.name, self.kind, self.results = name, kind, Path(results_dir)
        self.sheet, self.batch_id, self.state, self.order = sheet, batch_id, state, order
        self.sheet_header = None
        self.sheet_rows = {}      # sample -> original line
        self.sheet_order = []
        self.tables = {}          # table file name -> key column index
        self.not_merged = []
        self.claims = {}          # table -> set(sample)
        self.score_sig = {}       # sample -> signature of its score rows
        self.samples = set()      # samples this source has outputs for

    def label(self):
        return self.batch_id or self.name


# ----------------------------------------------------------------------------- discovering sources
def discover_sources(batches_dir, from_dirs, sheet_pool_paths):
    sources, plan, state = [], {}, {}
    if batches_dir:
        batches_dir = Path(batches_dir)
        plan = read_json(batches_dir / "plan.json")
        if not plan:
            raise Refuse(f"{batches_dir} has no plan.json: run `plasbench run ... --batch-size N` or `plasbench batches plan` first")
        state = read_json(batches_dir / "state.json").get("batches", {})
        for entry in plan.get("batches", []):
            bid = entry["id"]
            st = (state.get(bid) or {}).get("state", "pending")
            if st in USABLE_STATES and (batches_dir / bid / "results").is_dir():
                sources.append(Source(bid, "batch", batches_dir / bid / "results", batches_dir / bid / "samples.tsv", bid, st, len(sources)))
    for item in from_dirs or []:
        for src in expand_from(Path(item), len(sources)):
            sources.append(src)
            # keep the order index strictly increasing
            src.order = len(sources) - 1
    seen = {}
    for i, src in enumerate(sources):
        src.order = i
        seen[src.name] = seen.get(src.name, 0) + 1
        if seen[src.name] > 1:
            src.name = f"{src.name}#{seen[src.name]}"
    return sources, plan, state


def expand_from(path: Path, start: int):
    """A --from folder is a batches folder (plan.json), a batch folder (results/ + samples.tsv) or a results folder."""
    if not path.is_dir():
        raise Refuse(f"--from {path}: not a folder")
    if (path / "plan.json").is_file():
        plan = read_json(path / "plan.json")
        state = read_json(path / "state.json").get("batches", {})
        out = []
        for entry in plan.get("batches", []):
            bid = entry["id"]
            if (state.get(bid) or {}).get("state") in USABLE_STATES and (path / bid / "results").is_dir():
                out.append(Source(f"{path.name}/{bid}", "from", path / bid / "results", path / bid / "samples.tsv", bid, state[bid]["state"]))
        if not out:
            raise Refuse(f"--from {path}: a batches folder with no finished batch")
        return out
    if (path / "results").is_dir() and (path / "samples.tsv").is_file() and not (path / "scores.tsv").is_file():
        return [Source(path.name, "from", path / "results", path / "samples.tsv")]
    if not any((path / name).is_file() for name in ("scores.tsv", "tool_status.tsv")):
        raise Refuse(f"--from {path}: no scores.tsv or tool_status.tsv here; give a results folder, a batch folder or a batches folder")
    sheet = None
    for candidate in (path / "samples.tsv", path.parent / "samples.tsv"):
        if candidate.is_file():
            sheet = candidate
            break
    return [Source((path.parent.name if path.name == "results" else path.name) or str(path), "from", path, sheet)]


def inspect_source(src: Source, pool):
    """Reads the sheet, lists the tables and their key columns and collects the claims (which samples each table has rows for)."""
    if src.sheet and Path(src.sheet).is_file():
        header, rows, idx = split_sheet(Path(src.sheet).read_bytes())
        src.sheet_header = header
        for row in rows:
            sid = row.split(b"\t")[idx].decode("utf-8", "replace").strip()
            if sid and sid not in src.sheet_rows:
                src.sheet_rows[sid] = row
                src.sheet_order.append(sid)
    try:
        entries = sorted(os.scandir(src.results), key=lambda e: e.name)
    except OSError as exc:
        raise Refuse(f"cannot read {src.results}: {exc}")
    for entry in entries:
        name = entry.name
        if not (entry.is_file() and name.endswith(".tsv")) or name.startswith("benchmark.") or name in EXCLUDED_TABLES:
            continue
        with open(entry.path, "rb") as handle:
            head = handle.readline().rstrip(b"\r\n")
        if not head:
            continue
        columns = head.decode("utf-8", "replace").split("\t")
        key = next((columns.index(c) for c in KEY_COLUMNS if c in columns), None)
        if key is None:
            src.not_merged.append(name)
            continue
        src.tables[name] = key
    for name, key in src.tables.items():
        claimed = set()
        is_scores = name == "scores.tsv"
        sig = {}
        with open(Path(src.results) / name, "rb") as handle:
            handle.readline()
            for line in handle:
                line = line.rstrip(b"\r\n")
                if not line:
                    continue
                sample = line.split(b"\t", key + 1)[key].decode("utf-8", "replace")
                if src.sheet_rows and sample not in src.sheet_rows:
                    continue
                claimed.add(sample)
                if is_scores:
                    digest = int.from_bytes(hashlib.sha1(line).digest()[:8], "big")
                    sig[sample] = (sig.get(sample, 0) + digest) & 0xFFFFFFFFFFFFFFFF
        src.claims[name] = claimed
        if is_scores:
            src.score_sig = sig
        src.samples |= claimed


def header_of(path: Path) -> bytes:
    with open(path, "rb") as handle:
        return handle.readline().rstrip(b"\r\n")


# ----------------------------------------------------------------------------- the merge
def decide_owners(sources, prefer):
    """sample -> owning Source. `prefer` None/latest: later source wins; first: earlier wins. Returns (owner, duplicates)."""
    claimants = {}
    for src in sources:
        for sample in src.samples:
            claimants.setdefault(sample, []).append(src)
    owner, duplicates, conflicts = {}, [], []
    for sample in sorted(claimants):
        group = claimants[sample]
        if len(group) == 1:
            owner[sample] = group[0]
            continue
        win = group[0] if prefer == "first" else group[-1]
        sigs = {src.score_sig.get(sample) for src in group}
        conflicting = len(sigs) > 1
        duplicates.append({"sample": sample, "kept": win.label(), "dropped": [s.label() for s in group if s is not win],
                           "conflicting_scores": conflicting})
        if conflicting:
            conflicts.append(sample)
        owner[sample] = win
    if conflicts and prefer is None:
        shown = ", ".join(conflicts[:10]) + (f" and {len(conflicts) - 10} more" if len(conflicts) > 10 else "")
        raise Refuse(f"{len(conflicts)} sample(s) appear in more than one source with DIFFERENT scores ({shown}). "
                     "Decide which copy to keep: --prefer latest (the later source) or --prefer first")
    return owner, duplicates


def merge_tables(sources, owner, out: Path):
    names = sorted({n for s in sources for n in s.tables})
    report = {}
    for name in names:
        holders = [s for s in sources if name in s.tables]
        header = header_of(Path(holders[0].results) / name)
        for other in holders[1:]:
            h2 = header_of(Path(other.results) / name)
            if h2 != header:
                a, b = header.decode("utf-8", "replace").split("\t"), h2.decode("utf-8", "replace").split("\t")
                raise Refuse(f"{name}: the columns of {other.label()} differ from those of {holders[0].label()} "
                             f"(only in {other.label()}: {sorted(set(b) - set(a)) or 'none'}; only in {holders[0].label()}: {sorted(set(a) - set(b)) or 'none'}"
                             f"{'; same columns in another order' if sorted(a) == sorted(b) else ''}). Refusing to merge tables with different headers: "
                             "re-run the batch that was made with another PlasBench version or settings")
        target = out / name
        tmp = out / (name + f".tmp{os.getpid()}")
        rows = 0
        with open(tmp, "wb") as dest:
            dest.write(header + b"\n")
            for src in holders:
                key = src.tables[name]
                with open(Path(src.results) / name, "rb") as handle:
                    handle.readline()
                    for line in handle:
                        line = line.rstrip(b"\r\n")
                        if not line:
                            continue
                        sample = line.split(b"\t", key + 1)[key].decode("utf-8", "replace")
                        if owner.get(sample) is src:
                            dest.write(line + b"\n")
                            rows += 1
            dest.flush()
            try:
                os.fsync(dest.fileno())
            except OSError:
                pass
        os.replace(tmp, target)
        report[name] = {"rows": rows, "from": [s.label() for s in holders]}
    return report


def link_or_copy(src_path: str, dst_path: str, copy_only: bool) -> str:
    if not copy_only and not COPY_ALWAYS.search(src_path):
        try:
            os.link(src_path, dst_path)
            return "linked"
        except OSError:
            pass
    shutil.copy2(src_path, dst_path)
    return "copied"


def sync_tree(src: Path, dst: Path, copy_only: bool, counts: dict) -> None:
    """Make dst hold exactly src's files (links or copies). Existing correct files are kept, wrong or extra ones replaced or removed."""
    dst.mkdir(parents=True, exist_ok=True)
    wanted = set()
    for entry in os.scandir(src):
        wanted.add(entry.name)
        target = dst / entry.name
        if entry.is_symlink():
            counts["skipped_symlinks"] = counts.get("skipped_symlinks", 0) + 1
            continue
        if entry.is_dir():
            if target.is_symlink() or (target.exists() and not target.is_dir()):
                target.unlink()
            sync_tree(Path(entry.path), target, copy_only, counts)
            continue
        needs_copy = copy_only or bool(COPY_ALWAYS.search(entry.name))
        if os.path.lexists(target):
            try:
                st_s, st_t = entry.stat(), target.stat()
                linked = os.path.samestat(st_s, st_t)
                equal = st_s.st_size == st_t.st_size and st_s.st_mtime_ns == st_t.st_mtime_ns
                same = (not linked and equal) if needs_copy else (linked or equal)
            except OSError:
                same = False
            if same:
                counts["kept"] = counts.get("kept", 0) + 1
                continue
            os.unlink(target)
        action = link_or_copy(entry.path, str(target), copy_only)
        counts[action] = counts.get(action, 0) + 1
        counts["files"] = counts.get("files", 0) + 1
    for entry in list(os.scandir(dst)):
        if entry.name not in wanted:
            if entry.is_dir(follow_symlinks=False):
                shutil.rmtree(entry.path, ignore_errors=True)
            else:
                try:
                    os.unlink(entry.path)
                except OSError:
                    pass


def link_samples(sources, owner, out: Path, previous: set, copy_only: bool):
    counts = {}
    dirs = 0
    owners_dir = {}
    for sample, src in owner.items():
        if (Path(src.results) / sample).is_dir():
            owners_dir[sample] = src
    for sample, src in sorted(owner.items()):
        if sample in owners_dir:
            dirs += 1
            if dirs % 2000 == 0:
                print(f"[consolidate] {dirs} sample folders ...", flush=True)
            sync_tree(Path(src.results) / sample, out / sample, copy_only, counts)
    # a sample that the previous consolidation made and this one no longer has: remove OUR folder (never a batch folder)
    for sample in sorted(previous - set(owners_dir)):
        victim = out / sample
        if victim.is_dir() and not victim.is_symlink():
            shutil.rmtree(victim, ignore_errors=True)
    return dirs, counts


def build_sheet(sources, owner, out: Path, plan_note: str):
    header = None
    for src in sources:
        if src.sheet_header is None:
            continue
        if header is None:
            header = src.sheet_header
        elif src.sheet_header != header:
            raise Refuse(f"the sample sheet of {src.label()} has different columns from the sheet of an earlier source: the sources are not from the same cohort version")
    chosen = {}
    for src in sources:
        for sample in src.sheet_order:
            chosen.setdefault(sample, []).append(src)
    lines, seen = [], set()
    missing = []
    for src in sources:
        for sample in src.sheet_order:
            if sample in seen:
                continue
            seen.add(sample)
            win = owner.get(sample)
            if win is None or sample not in win.sheet_rows:
                win = chosen[sample][-1]
            lines.append(win.sheet_rows[sample])
    for src in sources:
        for sample in sorted(src.samples):
            if sample not in seen and sample not in missing:
                missing.append(sample)
    pool = {}
    if missing:
        raise Refuse(f"no sample-sheet rows were found for {len(missing)} sample(s) with results (for example {missing[0]}): a --from folder needs its samples.tsv "
                     "next to it, or give the cohort sheet with --sheet FILE")
    body = b"".join(r.rstrip(b"\r") + b"\n" for r in lines)
    note = f"# PlasBench consolidated sample sheet: {len(lines)} isolates. {plan_note}\n".encode("utf-8")
    atomic_write(out / "samples.tsv", note + (header or b"sample_id") + b"\n" + body)
    return len(lines)


# ----------------------------------------------------------------------------- manifests and warnings
UNRECORDED = "unrecorded"


def scoring_version_of(manifest: dict) -> str:
    """The scoring version a source's manifest records; a manifest without one was written before scoring versions existed (1.x); no manifest at all is unrecorded."""
    if not manifest:
        return UNRECORDED
    return str(manifest.get("scoring_version") or "1.x")


def scoring_major(version: str) -> str:
    return str(version).split(".")[0]


def check_scoring_versions(sources, facts, allow_mixed: bool):
    """(scoring version of each source, mixed). Sources whose scoring MAJOR version differs are not comparable (docs/SCORING_CHANGES.md): refuse unless
    --allow-mixed-scoring-versions, which the merged run then carries as `scoring_version: mixed` and a PARTIAL label. A minor difference or an
    unrecorded source is a warning only."""
    versions = {s.label(): facts[s.label()]["scoring_version"] for s in sources}
    majors = {scoring_major(v) for v in versions.values() if v != UNRECORDED}
    mixed = len(majors) > 1
    if mixed and not allow_mixed:
        detail = "; ".join(f"{label}: {version}" for label, version in versions.items())
        raise Refuse(f"the sources were scored with different scoring versions ({detail}). Scores of different major versions are not comparable "
                     "(docs/SCORING_CHANGES.md): re-score the older batches, or pass --allow-mixed-scoring-versions to merge anyway (the result is then "
                     "labelled PARTIAL: mixed scoring versions)")
    return versions, mixed


def manifest_facts(src: Source) -> dict:
    manifest = read_json(Path(src.results) / "run_manifest.json")
    tools = manifest.get("tools") or {}
    versions = {k: (v or {}).get("version") for k, v in tools.items() if isinstance(v, dict) and (v or {}).get("version")}
    names = set()
    path = Path(src.results) / "tool_status.tsv"
    if path.is_file():
        with open(path, "rb") as handle:
            head = handle.readline().rstrip(b"\r\n").decode("utf-8", "replace").split("\t")
            if "tool" in head:
                t = head.index("tool")
                for line in handle:
                    parts = line.rstrip(b"\r\n").split(b"\t")
                    if len(parts) > t:
                        names.add(parts[t].decode("utf-8", "replace"))
    return {"plasbench_version": manifest.get("tool_version"), "generated_at": manifest.get("generated_at"),
            "scoring_version": scoring_version_of(manifest),
            "tool_versions": versions, "tool_set": sorted(names)}


def compare_facts(sources, facts):
    warnings = []
    if len(sources) < 2:
        return warnings
    base = sources[0]
    for src in sources[1:]:
        a, b = facts[base.label()], facts[src.label()]
        if a["tool_set"] and b["tool_set"] and a["tool_set"] != b["tool_set"]:
            warnings.append(f"{src.label()} ran a different set of tools from {base.label()}: only in {base.label()}: "
                            f"{sorted(set(a['tool_set']) - set(b['tool_set'])) or 'none'}; only in {src.label()}: {sorted(set(b['tool_set']) - set(a['tool_set'])) or 'none'}. "
                            "Isolates are then ranked on different tools: compare tools only where every isolate has them")
        if a["plasbench_version"] and b["plasbench_version"] and a["plasbench_version"] != b["plasbench_version"]:
            warnings.append(f"{src.label()} was made with PlasBench {b['plasbench_version']}, {base.label()} with {a['plasbench_version']}")
        diff = sorted(k for k in set(a["tool_versions"]) & set(b["tool_versions"]) if a["tool_versions"][k] != b["tool_versions"][k])
        if diff:
            warnings.append(f"tool versions differ between {base.label()} and {src.label()}: " +
                            "; ".join(f"{k} {a['tool_versions'][k]} vs {b['tool_versions'][k]}" for k in diff[:8]))
    # one message per kind keeps a 8-batch consolidation readable
    return sorted(set(warnings), key=warnings.index)


def merged_run_id(out: Path, manifest: dict, sources, scoring_version: str) -> str:
    """The merged run's own content-derived id (write_manifest.run_identifier over the merged score table, sample sheet and the union of the truth
    tables); never a source's id."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import write_manifest as wm

    def sha(path):
        return {"sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).is_file() else None}
    truth = {}
    for src in sources:
        for sample, record in ((read_json(Path(src.results) / "run_manifest.json").get("input_checksums") or {}).get("truth_tables") or {}).items():
            truth.setdefault(sample, record)
    core = dict(manifest)
    core["scoring_version"] = scoring_version
    core["score_tables"] = {"scores.tsv": sha(out / "scores.tsv")}
    core["input_checksums"] = {"sample_sheet": sha(out / "samples.tsv"), "truth_tables": truth}
    return wm.run_identifier(core)


def write_manifest(out: Path, sources, facts, summary: dict, mixed: bool = False):
    latest = None
    for src in reversed(sources):
        path = Path(src.results) / "run_manifest.json"
        if path.is_file():
            latest = read_json(path)
            break
    manifest = dict(latest or {})
    parents = [read_json(Path(s.results) / "run_manifest.json").get("run_id") for s in sources]
    versions = sorted({facts[s.label()]["scoring_version"] for s in sources})
    scoring = "mixed" if mixed else next((v for v in versions if v != UNRECORDED), versions[0] if versions else UNRECORDED)
    manifest["scoring_version"] = scoring
    manifest["scoring_versions"] = versions
    manifest["parent_run_ids"] = [p for p in parents if p]
    manifest["run_id"] = merged_run_id(out, manifest, sources, scoring)   # the merged run's own id, never copied from a source
    manifest["consolidation"] = summary
    manifest["consolidated_sources"] = [{"source": s.label(), **facts[s.label()]} for s in sources]
    atomic_write(out / "run_manifest.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n")


# ----------------------------------------------------------------------------- stage 6 and the banner
def run_stage6(out: Path, args) -> int:
    env = os.environ.copy()
    env["RESULTS_DIR"] = out.resolve().as_posix()
    env["SAMPLE_SHEET"] = (out / "samples.tsv").resolve().as_posix()
    if args.data_dir:
        env["DATA_DIR"] = Path(args.data_dir).resolve().as_posix()
    if args.log_dir:
        Path(args.log_dir).mkdir(parents=True, exist_ok=True)
        env["LOG_DIR"] = Path(args.log_dir).resolve().as_posix()
    custom = os.environ.get("PLASBENCH_STAGE6_CMD")
    command = shlex.split(custom) if custom else [args.bash or os.environ.get("PLASBENCH_BASH") or "bash", "scripts/run_all.sh", "6"]
    print(f"[consolidate] stage 6 over the union: {' '.join(command)}  (RESULTS_DIR={env['RESULTS_DIR']})", flush=True)
    return subprocess.run(command, cwd=ROOT, env=env, check=False).returncode


def put_banner(out: Path, summary: dict) -> bool:
    report = out / "benchmark.report.html"
    if not report.is_file():
        return False
    text = report.read_text(encoding="utf-8", errors="surrogateescape")
    text = re.sub(re.escape(BANNER_MARK) + r".*?" + re.escape(BANNER_MARK), "", text, flags=re.S)
    if summary.get("partial"):
        label, colour = summary["label"], "#b45309"
        detail = ("The report covers only the batches that finished; missing: " + ", ".join(m["id"] for m in summary.get("batches_missing", [])) + "."
                  if summary.get("batches_missing") else "")
        if summary.get("mixed_scoring_versions"):
            detail += " Sources were scored with different scoring versions and are not comparable."
    else:
        label, colour = f"Consolidated from {len(summary['batches_included'])} source(s)", "#0f766e"
        detail = f"{summary['n_samples']} isolates."
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    banner = (f'{BANNER_MARK}<div role="note" style="margin:0;padding:8px 16px;background:{colour};color:#fff;font:600 14px/1.4 system-ui,sans-serif">'
              f'{esc(label)}. {esc(detail)}</div>{BANNER_MARK}')
    match = re.search(r"<body[^>]*>", text)
    if not match:
        return False
    text = text[:match.end()] + banner + text[match.end():]
    atomic_write(report, text.encode("utf-8", errors="surrogateescape"))
    return True


# ----------------------------------------------------------------------------- main
def consolidate(args) -> dict:
    batches_dir = Path(args.batches_dir) if args.batches_dir else None
    if not batches_dir and not args.from_dirs:
        raise Refuse("give --batches-dir DIR (a study's batches folder) and/or --from DIR")
    sources, plan, state = discover_sources(batches_dir, args.from_dirs, args.sheet)
    planned = plan.get("batches", [])
    missing = []
    if planned:
        have = {s.batch_id for s in sources if s.kind == "batch"}
        for entry in planned:
            if entry["id"] not in have:
                missing.append({"id": entry["id"], "state": (state.get(entry["id"]) or {}).get("state", "pending"), "rows": entry.get("rows")})
    if not sources:
        raise Refuse("nothing to consolidate: no batch is done or partial yet" + (" (run a batch first: `plasbench batches status`)" if batches_dir else ""))
    out = Path(args.out) if args.out else None
    if out is None:
        rel = plan.get("consolidated_dir", "../results")
        out = (batches_dir / rel).resolve() if batches_dir else None
    if out is None:
        raise Refuse("give --out DIR for the consolidated results")
    out = out.resolve()
    for src in sources:
        r = Path(src.results).resolve()
        if out == r or r in out.parents:
            raise Refuse(f"--out {out} is inside the results folder of {src.label()}: choose another folder")
    out.mkdir(parents=True, exist_ok=True)
    marker = out / ".consolidating"
    own = [n for n in ("scores.tsv", "tool_status.tsv") if (out / n).is_file()]
    if own and not (out / "consolidation.json").is_file() and not marker.is_file():
        raise Refuse(f"{out} already holds results that consolidation did not make ({', '.join(own)}); they would be overwritten. "
                     "Choose another folder with --out, or add that folder as a source with --from and write elsewhere")
    marker.write_text("consolidation in progress\n", encoding="utf-8")
    pool_rows = {}
    for src in sources:
        inspect_source(src, pool_rows)
    # --sheet fallback for sources without their own sheet
    pool = {}
    for sheet in args.sheet or []:
        header, rows, idx = split_sheet(Path(sheet).read_bytes())
        for row in rows:
            pool.setdefault(row.split(b"\t")[idx].decode("utf-8", "replace").strip(), (header, row))
    for src in sources:
        if not src.sheet_rows and pool:
            src.sheet_header = next(iter(pool.values()))[0]
            for sample in sorted(src.samples):
                if sample in pool:
                    src.sheet_rows[sample] = pool[sample][1]
                    src.sheet_order.append(sample)
    owner, duplicates = decide_owners(sources, args.prefer)
    previous = set(read_json(out / "consolidation.json").get("samples", []))
    facts = {s.label(): manifest_facts(s) for s in sources}
    warnings = compare_facts(sources, facts)
    scoring_versions, mixed = check_scoring_versions(sources, facts, args.allow_mixed_scoring_versions)
    if mixed:
        warnings.append("scoring versions differ between sources (" + ", ".join(f"{k}: {v}" for k, v in scoring_versions.items()) +
                        "): the merged result is labelled PARTIAL and its scoring_version is `mixed`")
    elif len(set(scoring_versions.values())) > 1:
        warnings.append("scoring versions differ in their minor number or are unrecorded (" + ", ".join(f"{k}: {v}" for k, v in scoring_versions.items()) + ")")
    table_report = merge_tables(sources, owner, out)
    dirs, counts = link_samples(sources, owner, out, previous, args.copy)
    print("[consolidate] per-sample folders: " + ", ".join(f"{counts.get(k, 0)} {k}" for k in ("linked", "copied", "kept")), flush=True)
    plan_note = f"Sources: {', '.join(s.label() for s in sources)}." + (f" PARTIAL: {len(sources)} of {len(planned)} batches." if missing else "")
    n_sheet = build_sheet(sources, owner, out, plan_note)
    not_merged = sorted({n for s in sources for n in s.not_merged})
    incomplete = [s.label() for s in sources if s.state == "partial"]
    partial = bool(missing) or bool(incomplete) or mixed
    n_rows_total = sum(int(e.get("rows") or 0) for e in planned) if planned else None
    label = None
    if incomplete and not missing:
        label = f"PARTIAL: {len(incomplete)} batch(es) with isolates that have no scores ({', '.join(incomplete[:6])})"
    if missing:
        done_rows = sum(int(e.get("rows") or 0) for e in planned if e["id"] not in {m["id"] for m in missing})
        label = f"PARTIAL: {len(planned) - len(missing)} of {len(planned)} batches ({done_rows} of {n_rows_total} isolates)"
    if mixed and not label:
        label = "PARTIAL: mixed scoring versions (" + ", ".join(sorted(set(scoring_versions.values()))) + ")"
    elif mixed:
        label += "; mixed scoring versions (" + ", ".join(sorted(set(scoring_versions.values()))) + ")"
    summary = {
        "schema": 1,
        "mixed_scoring_versions": mixed,
        "scoring_versions": scoring_versions,
        "partial": partial,
        "label": label,
        "batches_planned": len(planned) or None,
        "batches_included": [s.label() for s in sources],
        "batches_missing": missing,
        "n_samples": len(owner),
        "n_sheet_rows": n_sheet,
        "sources": [{"source": s.label(), "kind": s.kind, "path": str(s.results), "state": s.state, "samples": len(s.samples),
                     **facts[s.label()]} for s in sources],
        "duplicates": duplicates,
        "prefer": args.prefer,
        "tables": table_report,
        "tables_not_merged": not_merged,
        "warnings": warnings,
        "sample_dirs": dirs,
        "samples": sorted(owner),
    }
    stale = [p.name for p in (out / "benchmark.report.html",) if p.is_file()]
    summary["derived_outputs_stale"] = bool(stale) and args.no_aggregate
    atomic_write(out / "consolidation.json", json.dumps(summary, indent=2, sort_keys=True) + "\n")
    marker.unlink(missing_ok=True)
    write_manifest(out, sources, facts, {k: summary[k] for k in ("partial", "label", "batches_planned", "batches_included", "batches_missing", "n_samples",
                                                                  "mixed_scoring_versions", "scoring_versions")}, mixed)
    return {"out": out, "summary": summary}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batches-dir", help="a study's batches folder (holds plan.json and bNNNN/)")
    ap.add_argument("--from", dest="from_dirs", action="append", metavar="DIR",
                    help="also merge this results folder, batch folder or batches folder (repeatable; for runs made on other computers)")
    ap.add_argument("--sheet", action="append", metavar="FILE", help="sample sheet that holds the rows of --from results that come without their own samples.tsv (repeatable)")
    ap.add_argument("--out", help="where the union goes (default: the plan's consolidated folder, <study>/results)")
    ap.add_argument("--no-aggregate", action="store_true", help="only merge; do not run stage 6 and the report")
    ap.add_argument("--prefer", choices=("latest", "first"), help="which copy of a sample found in more than one source wins; needed when their scores differ")
    ap.add_argument("--allow-mixed-scoring-versions", action="store_true",
                    help="merge sources whose scoring major versions differ (not comparable); the result is labelled PARTIAL: mixed scoring versions")
    ap.add_argument("--copy", action="store_true", help="copy per-sample files instead of hard-linking them")
    ap.add_argument("--data-dir", help="DATA_DIR for stage 6 (the shared downloads folder)")
    ap.add_argument("--log-dir", help="LOG_DIR for stage 6")
    ap.add_argument("--bash", help="the bash executable for stage 6")
    ap.add_argument("--banner-only", action="store_true", help="only (re)apply the PARTIAL / consolidated banner to <out>/benchmark.report.html")
    ap.add_argument("--json", action="store_true", help="print consolidation.json's summary as JSON")
    args = ap.parse_args(argv)
    if args.banner_only:
        if not args.out:
            print("ERROR: --banner-only needs --out", file=sys.stderr)
            return 2
        summary = read_json(Path(args.out) / "consolidation.json")
        return 0 if summary and put_banner(Path(args.out), summary) else 1
    try:
        result = consolidate(args)
    except Refuse as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    out, summary = result["out"], result["summary"]
    for w in summary["warnings"]:
        print(f"[consolidate] WARNING: {w}", file=sys.stderr)
    for d in summary["duplicates"][:5]:
        print(f"[consolidate] duplicate {d['sample']}: kept {d['kept']}, dropped {', '.join(d['dropped'])}" + (" (scores differed)" if d["conflicting_scores"] else ""))
    if len(summary["duplicates"]) > 5:
        print(f"[consolidate] ... and {len(summary['duplicates']) - 5} more duplicates (all in consolidation.json)")
    print(f"[consolidate] {summary['label'] or 'complete'}: {summary['n_samples']} isolates with results from {len(summary['batches_included'])} source(s) -> {out}")
    code = 0
    if not args.no_aggregate:
        code = run_stage6(out, args)
        if code == 0:
            put_banner(out, summary)
        else:
            print(f"[consolidate] stage 6 failed with exit {code}; the merged tables are in {out}", file=sys.stderr)
    if args.json:
        print(json.dumps({k: v for k, v in summary.items() if k != "samples"}, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
