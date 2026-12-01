"""The Settings page without the window: list, describe, set and unset the settings of this computer (`plasbench settings ...`, and `plasbench run --set`).

It adds no rules of its own to the window's: the settings are the `export KEY=...` lines of config/config.sh read by the window's Project, a value is checked
by the same registries (config/setting_ranges.tsv, config/setting_options.tsv) and saved by the same Project.save_local_env, which writes config/local.env
atomically and keeps every other line and comment. What this module adds is what a terminal needs: an unknown name is refused with the nearest names, a flag must
be 0 or 1 and a number a number, a secret (the NCBI key) is never printed, and a value can come from standard input so it stays out of the shell history.

Standard library only.
"""
from __future__ import annotations

import difflib
import os
import re
import tempfile
from pathlib import Path

from . import loadcache

SECRET = re.compile(r"(?:^|_)(?:API_?KEY|TOKEN|SECRET|PASSWORD|PASSWD)$|_KEY$")
# Settings the program reads that config.sh does not export, so the window's list does not show them, but that are valid to save.
EXTRA_KEYS = {
    "NCBI_EMAIL": "Contact e-mail sent to NCBI with every request (NCBI asks for one; it is never shared by PlasBench).",
    "NCBI_API_KEY": "Your NCBI API key: raises the request limit from 3 to 10 per second. A secret: it is saved with owner-only permissions and never printed.",
    "PLASBENCH_WORKSPACE": "The folder that holds every study (see `plasbench workspace`).",
    "PLASBENCH_DATA_DIR": "The shared folder for downloaded reads and assemblies.",
}
KEY_RE = re.compile(r"[A-Z][A-Z0-9_]*")


class SettingError(ValueError):
    """A refused setting name or value; the message is a plain sentence."""


def is_secret(key: str) -> bool:
    return bool(SECRET.search(key or ""))


def mask(key: str, value) -> str:
    if value in (None, ""):
        return ""
    return "set (hidden)" if is_secret(key) else str(value)


def project(root):
    from .webui import Project
    return Project(Path(root))


def rows(root, proj=None) -> list:
    """Every setting of config/config.sh with its default, comment, group, kind, options, range, and the value saved for this computer (override) and in this shell (env)."""
    proj = proj or project(root)
    return proj.settings_resolved()


def _known(root, proj) -> dict:
    out = {r["key"]: r for r in rows(root, proj)}
    for key, text in EXTRA_KEYS.items():
        out.setdefault(key, {"key": key, "default": "", "comment": text, "group": "Other", "kind": "text", "override": proj.local_env().get(key), "env": os.environ.get(key)})
    for key, value in proj.local_env().items():      # a name saved by hand is still a setting of this computer
        if KEY_RE.fullmatch(key):
            out.setdefault(key, {"key": key, "default": "", "comment": "Saved in config/local.env.", "group": "Other", "kind": "text", "override": value, "env": os.environ.get(key)})
    return out


def find(root, key: str, proj=None) -> dict:
    proj = proj or project(root)
    known = _known(root, proj)
    key = (key or "").strip()
    if key in known:
        return known[key]
    up = key.upper()
    if up in known and up != key:
        raise SettingError(f"unknown setting '{key}'. Setting names are upper case: did you mean {up}?")
    near = difflib.get_close_matches(up, list(known), n=4, cutoff=0.6)
    raise SettingError(f"unknown setting '{key}'." + (" Did you mean " + ", ".join(near) + "?" if near else " `plasbench settings list` shows every setting."))


def effective(row: dict) -> tuple:
    """(value, source). config.sh sources config/local.env after the environment is read, so a saved value wins; an exported variable beats the default."""
    if row.get("override") not in (None,):
        return row["override"], "local.env"
    if row.get("env") not in (None,):
        return row["env"], "environment"
    resolved = row.get("resolved")
    default = row.get("default", "")
    return (resolved if resolved and row.get("computed") is None and "$" in str(default) else default), "default"


def describe(root, key: str, proj=None) -> dict:
    """Everything the window shows about one setting, as one dict: type, range or options, default, meaning, the effective value and where it comes from."""
    proj = proj or project(root)
    row = find(root, key, proj)
    value, source = effective(row)
    options = row.get("options") or {}
    rng = row.get("range") or {}
    kind = row.get("kind") or "text"
    out = {"key": row["key"], "group": row.get("group", ""), "type": {"flag": "flag (0 or 1)", "int": "whole number", "enum": "one of a list", "combo": "keywords or a number or a folder"}.get(kind, kind),
           "default": row.get("default", ""), "default_resolved": row.get("resolved"), "computed": bool(row.get("computed")),
           "value": mask(row["key"], value), "source": source, "saved": mask(row["key"], row.get("override")), "environment": mask(row["key"], row.get("env")),
           "secret": is_secret(row["key"]), "meaning": " ".join(str(row.get("comment") or EXTRA_KEYS.get(row["key"], "")).split()),
           "options": [{"value": o["value"], "label": o["label"], "meaning": o["meaning"]} for o in options.get("options", [])] if options else [],
           "number": options.get("number") if options else None, "range": rng.get("label") if rng else None}
    summary = ((row.get("tooltip") or {}).get("summary") or "").strip()
    if summary and summary not in out["meaning"]:
        out["help"] = summary
    out["ai_settable"] = row["key"] in ai_settable(root)
    return out


def ai_settable(root) -> set:
    path = Path(root) / "config" / "ai_settable.tsv"
    try:
        return {ln.split("\t")[0] for ln in path.read_text(encoding="utf-8").splitlines()[1:] if ln.strip() and not ln.startswith("#")}
    except OSError:
        return set()


def listing(root, proj=None, only_changed: bool = False, pattern: str = "") -> list:
    proj = proj or project(root)
    out = []
    for row in rows(root, proj):
        value, source = effective(row)
        if only_changed and source == "default":
            continue
        if pattern and pattern.lower() not in row["key"].lower() and pattern.lower() not in str(row.get("comment", "")).lower():
            continue
        out.append({"key": row["key"], "value": mask(row["key"], value), "source": source, "default": row.get("default", ""), "group": row.get("group", ""),
                    "type": row.get("kind", "text"), "secret": is_secret(row["key"])})
    return out


def check_value(root, row: dict, value: str, proj=None) -> None:
    """The window's checks (range, options) are run by save_local_env; these are the ones a terminal needs on top: a flag is 0 or 1 and a count is a number."""
    key, text = row["key"], str(value)
    if "\n" in text or "\r" in text:
        raise SettingError(f"{key}: a value cannot contain a line break.")
    if text == "":
        return
    if row.get("options"):
        return                                         # an enum or combo: setting_options.validate_changes decides
    default = str(row.get("default", ""))
    if row.get("kind") == "flag" and default in ("0", "1") and text not in ("0", "1"):
        raise SettingError(f"{key} is a switch: use 1 (on) or 0 (off), not '{text}'.")
    if row.get("kind") == "int" and not row.get("computed") and not re.fullmatch(r"\d+(?:\.\d+)?", text):
        raise SettingError(f"{key} takes a number, not '{text}'.")
    if row.get("computed") and row.get("kind") == "int" and not re.fullmatch(r"\d+", text):
        raise SettingError(f"{key} takes a whole number, not '{text}'.")


def parse_assignment(text: str) -> tuple:
    if "=" not in text:
        raise SettingError(f"'{text}' is not KEY=VALUE (for example THREADS=8).")
    key, value = text.split("=", 1)
    return key.strip(), value


def apply(root, assignments: dict, proj=None, dry_run: bool = False) -> dict:
    """Validate and save {KEY: value or None}; None removes the saved value. Returns {KEY: {"old", "new"}} (secrets masked). Nothing is written when any entry is refused."""
    proj = proj or project(root)
    known = _known(root, proj)
    for key, value in assignments.items():
        row = find(root, key, proj) if key not in known else known[key]
        if value is not None:
            check_value(root, row, value, proj)
    before = proj.local_env()
    if not dry_run:
        try:
            proj.save_local_env(dict(assignments))
            loadcache.clear()          # this process reads the file again at once (the remembered file stamp is a moment old)
        except ValueError as exc:
            raise SettingError(str(exc)) from None
    return {k: {"old": mask(k, before.get(k)), "new": mask(k, v) if v is not None else "(removed: back to the default)"} for k, v in assignments.items()}


def one_off(root, pairs, proj=None, keep_as=None) -> tuple:
    """For `plasbench run --set KEY=VALUE`: validate the pairs exactly as `settings set` would, without saving anything.
    Returns (env, settings_file): the variables to pass to the run and, when config/local.env also sets one of those keys (it is sourced after the
    environment and would win), the path of a temporary copy of it with the one-off values appended, to pass as PLASBENCH_LOCAL_SETTINGS. None otherwise."""
    proj = proj or project(root)
    known = _known(root, proj)
    env = {}
    for text in pairs or []:
        key, value = parse_assignment(text)
        row = known.get(key) or find(root, key, proj)
        check_value(root, row, value, proj)
        if value != "":
            try:
                proj.setting_ranges().validate_changes({key: value}, {}, proj.root)
                proj.setting_options().validate_changes({key: value}, {}, proj.root)
            except ValueError as exc:
                raise SettingError(str(exc)) from None
        env[key] = value
    saved = proj.local_env()
    if not env or not any(k in saved for k in env):
        return env, None
    import shlex
    path = proj.local_env_path()
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    if keep_as:     # a written script is run later: its settings file has to stay, beside the script
        tmp = os.path.abspath(str(keep_as))
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        tmp = tmp.replace("\\", "/")
    else:
        fd, tmp = tempfile.mkstemp(prefix="plasbench-oneoff-", suffix=".env")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text.rstrip("\n") + "\n# one-off values of this run (plasbench run --set); the saved file is unchanged\n")
        for key, value in env.items():
            fh.write(f"export {key}={shlex.quote(value)}\n")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    if not keep_as:
        import atexit
        atexit.register(lambda p=tmp: os.path.exists(p) and os.unlink(p))
    return env, tmp
