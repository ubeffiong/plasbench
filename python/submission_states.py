#!/usr/bin/env python3
"""The life of a submission in an intake archive: states, who changed them and why, export/import, and the public listing.

Each archived submission has history.jsonl beside its read-only files: a hash chain, so an edited or removed entry is detected. A state is what the
last intact entry says. Only a "published" submission appears in a public listing.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

STATES = ("received", "schema_valid", "provenance_incomplete", "scientifically_ineligible", "scored_private", "published", "withdrawn", "rejected")
ALLOWED = {
    None: ("received", "rejected"),
    "received": ("schema_valid", "provenance_incomplete", "rejected"),
    "schema_valid": ("scored_private", "scientifically_ineligible", "withdrawn"),
    "provenance_incomplete": ("scientifically_ineligible", "withdrawn"),
    "scored_private": ("published", "scientifically_ineligible", "withdrawn"),
    "scientifically_ineligible": ("withdrawn",),
    "published": ("withdrawn",),
    "withdrawn": (),
    "rejected": (),
}
ZERO = "0" * 64
HISTORY = "history.jsonl"


class StateError(ValueError):
    pass


def _digest(entry):
    return hashlib.sha256(json.dumps({k: v for k, v in entry.items() if k != "hash"}, sort_keys=True).encode("utf-8")).hexdigest()


def history(folder):
    """The intact history of a submission folder. Raises StateError when it was edited, truncated in the middle or holds an impossible step."""
    path = Path(folder) / HISTORY
    if not path.is_file():
        return []
    previous, state, entries = ZERO, None, []
    try:
        lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, UnicodeError, ValueError) as exc:
        raise StateError(f"{path}: cannot be read: {exc}")
    for number, entry in enumerate(lines, 1):
        if not isinstance(entry, dict) or entry.get("previous") != previous or entry.get("hash") != _digest(entry) or entry.get("to") not in ALLOWED.get(state, ()):
            raise StateError(f"{path}: entry {number} was edited, inserted or is not a permitted change")
        previous, state = entry["hash"], entry["to"]
        entries.append(entry)
    return entries


def current(folder):
    entries = history(folder)
    return entries[-1]["to"] if entries else None


def change(folder, to, actor, reason):
    entries = history(folder)
    state = entries[-1]["to"] if entries else None
    if to not in STATES:
        raise StateError(f"unknown state '{to}' (states: {', '.join(STATES)})")
    if to not in ALLOWED.get(state, ()):
        raise StateError(f"a submission cannot go from {state or 'nothing'} to {to}; from here: {', '.join(ALLOWED.get(state, ())) or 'nowhere'}")
    if not str(actor).strip() or not str(reason).strip():
        raise StateError("a state change names who made it and why")
    entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "from": state, "to": to, "actor": str(actor).strip(),
             "reason": " ".join(str(reason).split()), "previous": entries[-1]["hash"] if entries else ZERO}
    entry["hash"] = _digest(entry)
    with open(Path(folder) / HISTORY, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def missing_provenance(payload, uses_database):
    """What stops a schema-valid submission from being complete enough to score and publish."""
    missing = []
    if not str(payload.get("license") or "").strip():
        missing.append("license")
    if not (str(payload.get("contact") or "").strip() or str(payload.get("citation") or "").strip()):
        missing.append("contact or citation")
    if uses_database and not payload.get("databases"):
        missing.append("the identity of the reference database the tool uses")
    return missing


def render_listing(rows):
    """Markdown for published submissions only. `rows` come from submission_intake.listing()."""
    lines = ["# External submissions", "", "<!-- Written by `plasbench submission list --write-doc`. Only submissions a curator marked published appear. -->", "",
             "A listed submission is complete and traceable. Listing does not verify that the tool produced the files, and nothing here is a ranking.", ""]
    published = [r for r in rows if r["state"] == "published"]
    if not published:
        return "\n".join(lines + ["No submission has been published.", ""])
    lines += ["| Panel | Release | Tool | Version | Submission | Published | Content digest |", "|---|---|---|---|---|---|---|"]
    clean = lambda v: " ".join(str(v).replace("|", "/").replace("<", "(").replace(">", ")").split())[:120]
    for row in sorted(published, key=lambda r: (r["panel_id"], r["panel_release"], r["tool_id"], r["submission_id"])):
        lines.append("| " + " | ".join(clean(row[key]) for key in ("panel_id", "panel_release", "tool_id", "tool_version", "submission_id", "state_at"))
                     + f" | `{row['digest'][:16]}` |")
    return "\n".join(lines + [""])
