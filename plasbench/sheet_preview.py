"""The window's "Filter isolates" step: what a sheet holds (oldest / latest dates, organisms with counts, regions ...) and how many isolates a set of filters keeps.

A thin layer over plasbench/sheet_filter.py (the same engine `plasbench run --organism ...` uses), so the number the window shows is the number the run gets.
The sheet is a bundled cohort by name (cohorts/NAME.tsv) or a `.tsv` file of the person's own; the answer holds counts and values of the usual metadata fields only,
never file contents. Loaded sheets are kept for a short time so typing in the filter boxes does not re-read a 7,000-row file for every keystroke.
"""
from __future__ import annotations

import os
import re
import threading
from pathlib import Path

from . import sheet_filter

MAX_SHEET_BYTES = 200 * 2**20
_cache: dict = {}
_lock = threading.Lock()


def resolve(root, cohort="", samples="") -> Path:
    """The sheet to read. A cohort name is looked up in the project's cohorts folder only; a path must be a real .tsv file (no folders, no other file types)."""
    if cohort:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", str(cohort)):
            raise ValueError("not a cohort name")
        path = Path(root) / "cohorts" / f"{cohort}.tsv"
        if not path.is_file():
            raise FileNotFoundError(f"no cohort {cohort}")
        return path
    if not samples or "\0" in str(samples):
        raise ValueError("give a cohort or a sample sheet")
    p = Path(str(samples)).expanduser()
    p = Path(os.path.realpath(p if p.is_absolute() else Path(root) / p))
    if p.suffix.lower() not in (".tsv", ".txt"):
        raise PermissionError("only a sample sheet (.tsv) can be read here")
    if not p.is_file():
        raise FileNotFoundError(f"{p} is not a file")
    if p.stat().st_size > MAX_SHEET_BYTES:
        raise ValueError("this sheet is too large to preview")
    return p


def _sheet(path: Path):
    st = path.stat()
    lock = path.with_name(path.stem + ".lock.json")
    key = (str(path), st.st_mtime_ns, st.st_size, lock.stat().st_mtime_ns if lock.is_file() else 0)
    with _lock:
        hit = _cache.get(key)
        if hit is None:
            for k in [k for k in _cache if k[0] == key[0]]:
                del _cache[k]
            if len(_cache) >= 4:
                _cache.pop(next(iter(_cache)))
            hit = _cache[key] = sheet_filter.load_sheet(path)
    return hit


def preview(root, data: dict) -> dict:
    """{"ok", "total", "kept", "steps", "date_field", "message", "summary"?}: `data` has cohort or samples, optional filters (a FilterSpec dict) and summary=true."""
    path = resolve(root, str(data.get("cohort") or ""), str(data.get("samples") or ""))
    try:
        sheet = _sheet(path)
    except sheet_filter.FilterError as exc:
        return {"ok": False, "message": str(exc), "total": 0, "kept": 0, "steps": []}
    if "sample_id" not in sheet.columns:
        raise ValueError(f"{path.name} is not a sample sheet (no sample_id column)")
    out = {"ok": True, "sheet": path.name, "total": len(sheet.records), "kept": len(sheet.records), "steps": [], "date_field": "", "message": ""}
    if data.get("summary"):
        s = sheet_filter.summarize(sheet, top=12)
        for t in s["values"].values():
            t["all"] = t["all"][:200]
        s.pop("sheet", None)
        s["lock"] = {"present": bool(s["lock"]), "columns": (s["lock"] or {}).get("columns", [])}
        out["summary"] = s
    spec = sheet_filter.FilterSpec.from_dict(data.get("filters") or {})
    if not spec.is_empty():
        try:
            res = sheet_filter.filter_sheet(path, spec, None, sheet=sheet)
        except sheet_filter.FilterError as exc:
            if exc.result is None:                       # a bad option: nothing ran
                return {**out, "ok": False, "message": str(exc)}
            res = exc.result
            out["message"] = str(exc)
        out.update(kept=res.kept, steps=res.steps, date_field=res.date_field)
        out["lines"] = sheet_filter.explain(res.steps, res.total, spec.include_missing)
    return out
