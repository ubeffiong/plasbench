"""`plasbench explain` and `plasbench troubleshoot`: why did it fail, offline, with no model.

One adapter over the knowledge PlasBench already has: the exit-code meanings (exitcodes.py), the failure signatures (config/resource_signatures.tsv through
python/resource_adapt.classify), the assembler, Docker, download and install diagnosis (python/*_diagnosis.py) and the symptom table config/troubleshooting.tsv (the one
source the window's help and the AI help index also read). Each source is asked the same way, `findings(text, exit_code)`, and answers a list of
{source, cause, title, evidence, advice, commands}. Nothing is run and nothing is changed; the commands are for you to run.

Standard library only.
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
from pathlib import Path

TABLE = "config/troubleshooting.tsv"
TAIL_BYTES = 200_000


def _python(root):
    d = str(Path(root) / "python")
    if d not in sys.path:
        sys.path.insert(0, d)


def table(root) -> list:
    try:
        lines = [ln for ln in (Path(root) / TABLE).read_text(encoding="utf-8").splitlines(True) if not ln.startswith("#")]
    except OSError:
        return []
    return list(csv.DictReader(io.StringIO("".join(lines)), delimiter="\t"))


def _evidence(text, rx, limit=3):
    out = []
    for ln in (text or "").splitlines():
        if re.search(rx, ln, re.I):
            out.append(ln.strip()[:240])
    return out[-limit:]


def findings(root, text: str, exit_code=None, tool: str = "") -> list:
    """Every source's findings for this text (and exit code), most specific first. Never raises: a source that fails is skipped."""
    _python(root)
    text = text or ""
    out = []

    def add(source, cause, title, evidence=(), advice="", commands=()):
        out.append({"source": source, "cause": cause, "title": title, "evidence": [e for e in evidence if e], "advice": advice, "commands": list(commands)})
    try:
        import resource_adapt
        hit = resource_adapt.classify(tool, text, exit_code)
        if hit:
            ladder = " -> ".join(hit["ladder"])
            add("config/resource_signatures.tsv", hit["cause"], f"{hit['cause'].replace('_', ' ')} (signature {hit['id']}, matched by {hit['by']})",
                _evidence(text, r"memory|space|alloc|limit|Too many|thread|Killed") if hit["by"] == "message" else [f"exit status {exit_code}"],
                f"PlasBench's automatic ladder for this: {ladder}. See docs/RESOURCE_ADAPTATION.md.", [])
    except Exception:  # noqa: BLE001
        pass
    try:
        import assembler_diagnosis
        d = assembler_diagnosis.diagnose(text, {"exit_code": exit_code})
        if d["cause"] != "unknown":
            add("python/assembler_diagnosis.py", d["cause"], d["title"], d["evidence_lines"], d["advice"])
    except Exception:  # noqa: BLE001
        pass
    if re.search(r"docker|container|daemon|image", text, re.I):
        try:
            import docker_diagnosis
            d = docker_diagnosis.diagnose(text)
            if d["cause"] != "unknown":
                add("python/docker_diagnosis.py", d["cause"], d["title"], d["evidence_lines"], " ".join(d["advice"]), d["commands"])
        except Exception:  # noqa: BLE001
            pass
    try:
        import download_diagnosis
        d = download_diagnosis.diagnose(text)
        if d:
            add("python/download_diagnosis.py", d["cause"], d["title"], [d["evidence"]], d["plain"] + " What to check: " + d["check"], ["plasbench net"])
    except Exception:  # noqa: BLE001
        pass
    try:
        import install_diagnosis
        d = install_diagnosis.diagnose(text)
        if d:
            add("python/install_diagnosis.py", d["cause"], d["title"], [d.get("path")], d["advice"])
    except Exception:  # noqa: BLE001
        pass
    for row in table(root):
        try:
            if re.search(row["symptom_regex"], text, re.I) and row.get("id") not in {o["cause"] for o in out}:
                add(TABLE, row["id"], row["title"], _evidence(text, row["symptom_regex"]), "Fix: " + row["fix"] + "  Guide: " + row["doc"],
                    [c.strip() for c in (row["diagnose"] + " ; " + row["fix"]).split(";") if c.strip().startswith("plasbench ")])
        except re.error:
            continue
    return out


def exit_findings(code, command=None):
    from . import exitcodes
    if code is None:
        return []
    return [{"source": "plasbench/exitcodes.py", "cause": f"exit_{code}", "title": f"exit code {code}: {exitcodes.explain(code, command)}", "evidence": [], "advice": "", "commands": []}]


def read_tail(path, max_bytes=TAIL_BYTES) -> str:
    p = Path(path)
    size = p.stat().st_size
    with open(p, "rb") as fh:
        if size > max_bytes:
            fh.seek(size - max_bytes)
        return fh.read().decode("utf-8", "replace")


def study_text(root, name):
    """(text, exit_code, label) for a study: its newest log tail plus the failure files of its results folder."""
    from . import study_manage
    folder = study_manage.study_dir(root, name)
    parts, label = [], str(folder)
    logs = sorted((folder / "logs").glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True) if (folder / "logs").is_dir() else []
    for lg in logs[:3]:
        parts.append(f"== {lg.name}\n" + read_tail(lg, 60_000))
    for fname in ("score_failures.tsv", "tool_status.tsv", "assembly_status.tsv"):
        f = folder / "results" / fname
        if f.is_file():
            body = "\n".join(ln for ln in f.read_text(encoding="utf-8", errors="replace").splitlines() if re.search(r"fail|error|timeout|oom|killed", ln, re.I))[:20_000]
            if body:
                parts.append(f"== {fname}\n{body}")
    return "\n".join(parts), None, label


def explain(root, code=None, text=None, log=None, study=None, last=False, command=None) -> dict:
    label = ""
    if last:
        from . import studies
        listed = studies.list_studies(root)
        if not listed:
            raise ValueError("no study found: nothing has been run yet")
        study = listed[0]["name"]
    if log:
        text, label = read_tail(log), str(log)
    if study:
        text, code2, label = study_text(root, study)
        code = code if code is not None else code2
    text = text or ""
    found = exit_findings(code, command) + findings(root, text, code)
    if not text.strip() and code is None:
        raise ValueError("nothing to explain: give an exit code, --log FILE, --text STRING, --study NAME or --last")
    return {"input": label or ("text" if text else f"exit {code}"), "exit_code": code, "findings": found, "recognised": len(found) > (1 if code is not None else 0),
            "tail": "\n".join(text.splitlines()[-8:]) if text else ""}


def render(result) -> str:
    lines = [f"Explaining {result['input']}"]
    if not result["recognised"]:
        lines.append("No known cause matched. Read the end of the log, then run `plasbench issue-report` and paste the block into a GitHub issue; `plasbench troubleshoot TEXT` searches the symptom table.")
    for i, f in enumerate(result["findings"], 1):
        lines.append(f"\n{i}. {f['title']}   [{f['source']}]")
        for e in f["evidence"]:
            lines.append(f"     evidence: {e}")
        if f["advice"]:
            lines.append(f"     {f['advice']}")
        for c in f["commands"]:
            lines.append(f"     try: {c}")
    return "\n".join(lines)


def search(root, query: str, limit: int = 5) -> list:
    """The rows of config/troubleshooting.tsv that best match `query`: a symptom regex that matches ranks first, then a BM25 ranking over the row text (plasbench/ai_kb.py)."""
    rows = table(root)
    if not rows or not query.strip():
        return []
    from . import ai_kb
    chunks = [{"kind": "troubleshooting", "title": r["title"], "text": " ".join([r["title"], r["symptom_regex"].replace("|", " "), r["diagnose"], r["fix"]])} for r in rows]
    kb = ai_kb.KB(chunks)
    scores = kb.score_all(query)
    ranked = []
    for i, r in enumerate(rows):
        direct = 0
        try:
            direct = 100 if re.search(r["symptom_regex"], query, re.I) else 0
        except re.error:
            pass
        s = direct + scores.get(i, 0.0)
        if s > 0:
            ranked.append((s, r))
    ranked.sort(key=lambda x: -x[0])
    return [dict(r, score=round(s, 2)) for s, r in ranked[:limit]]


def render_search(hits) -> str:
    if not hits:
        return "No troubleshooting entry matches. Try other words, or `plasbench explain --log FILE`, or `plasbench issue-report`."
    out = []
    for h in hits:
        out.append(f"* {h['title']}\n    diagnose: {h['diagnose']}\n    fix:      {h['fix']}\n    guide:    {h['doc']}")
    return "\n".join(out)
