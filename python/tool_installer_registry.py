#!/usr/bin/env python3
"""Inspect and validate the install contract for every supported adapter."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


DEMO_SUFFIX = "_like"
REQUIRED_COLUMNS = {
    "tool", "profile", "install_mode", "automated", "runtime",
    "database_mode", "verify_command", "notes",
}


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames is None or not REQUIRED_COLUMNS.issubset(reader.fieldnames):
            raise ValueError(f"{path} is missing required installer columns")
        rows = [{key: (value or "").strip() for key, value in row.items()} for row in reader]
    return _with_user_tools(path, rows)


def _with_user_tools(path: Path, rows):
    """User-declared tools (python/user_tools.py) join the built-in registries; any other file is unchanged."""
    try:
        import user_tools
    except ImportError:
        return rows
    return user_tools.merge_rows(path, rows)


def capability_tools(path: Path) -> set[str]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames is None or "tool" not in reader.fieldnames:
            raise ValueError(f"{path} has no tool column")
        rows = _with_user_tools(path, list(reader))
    return {str(row["tool"]).strip() for row in rows if str(row["tool"]).strip() and not str(row["tool"]).strip().endswith(DEMO_SUFFIX)}


def validate(rows: list[dict[str, str]], capabilities: set[str]) -> list[str]:
    errors: list[str] = []
    by_tool: dict[str, dict[str, str]] = {}
    for row in rows:
        tool = row["tool"]
        if tool in by_tool:
            errors.append(f"duplicate installer row for {tool}")
        by_tool[tool] = row
        if row["automated"] not in {"yes", "planned"}:
            errors.append(f"{tool}: automated must be yes or planned")
        if row["database_mode"] not in {"none", "automated", "manual"}:
            errors.append(f"{tool}: invalid database_mode {row['database_mode']!r}")
        if not row["profile"] or not row["verify_command"]:
            errors.append(f"{tool}: profile and verify_command are required")
    missing = sorted(capabilities - set(by_tool))
    extra = sorted(set(by_tool) - capabilities)
    errors.extend(f"missing installer contract for supported tool {tool}" for tool in missing)
    errors.extend(f"installer contract has no supported adapter: {tool}" for tool in extra)
    return errors


# Exit codes of `plasbench install-tools` (documented in INSTALL.md and FAQ.md). Anything not listed keeps its usual meaning (1 = the install
# failed, 2 = a wrong option or an unknown name, 137 = killed for memory).
EXIT_MANUAL = 20      # nothing failed: this profile cannot be installed automatically (researched, with evidence); the notice says how
EXIT_CONSENT = 21     # nothing was changed: a first install of a source-built tool needs --yes (or an answer of y) after the plan is shown
EXIT_NOTHING_TO_DO = 10   # internal to `resolve`: a built-in profile; env/install_tools.sh turns it into exit 0

# Profiles env/install_tools.sh installs through its own case branch although no registry row names them.
SCRIPT_PROFILES = ("core", "assembly", "mobsuite", "locked", "metagenomics", "simulate", "quast", "multiqc", "long-read", "utilities",
                   "reference-annotation", "annotation", "annotation-prokka", "gplas", "docker", "all")
# Profiles that check the internet themselves, and only for the route that needs it (Docker: winget or Homebrew; a hand-off or an already-working Docker fetches nothing), so
# neither the command line's pre-flight nor the window's gating asks for conda / PyPI / GitHub on their behalf.
SELF_GATED = ("docker",)
# Runtimes that are not adapters (no capability row) but are part of the tools setup: shown by `install-tools list` and `plan` after the adapters. Docker is a container engine:
# it runs PlasBench in a container (scripts/docker_run.sh) and is what Nextflow-based tools such as mobilome-map need. python/docker_setup.py installs it where a user-level
# process may (winget, Homebrew) and hands off the rest (a sudo script you run yourself); it never runs sudo and never accepts the Docker Desktop licence for you.
RUNTIME_ROWS = [{"tool": "docker", "profile": "docker", "install_mode": "guided_consent", "automated": "guided", "runtime": "container_engine", "database_mode": "none",
                 "verify_command": "docker info",
                 "notes": "Optional container engine (run PlasBench in a container; the runtime for mobilome-map's Nextflow route and plsmd's Dockerfile). winget/Homebrew with consent, else exact steps (exit 20)."}]
ACTIONS = ("list", "plan", "validate")
INSTALL_POINTER = "INSTALL.md, section 3, 'Tools that cannot be installed automatically (exit code 20)'"


def profile_kinds(rows: list[dict[str, str]]) -> dict[str, str]:
    """profile -> automatic | manual | builtin, from the registry rows. A profile is manual when no row of it installs automatically."""
    by_profile: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_profile.setdefault(row["profile"], []).append(row)
    kinds = {}
    for profile, group in by_profile.items():
        if all(r["install_mode"] == "builtin" for r in group):
            kinds[profile] = "builtin"
        elif any(r["automated"] == "yes" or r["install_mode"] == "user_none" for r in group):   # a user tool already on PATH: install-tools runs its verify_command, it is not a manual install
            kinds[profile] = "automatic"
        else:
            kinds[profile] = "manual"
    for profile in SCRIPT_PROFILES:
        kinds.setdefault(profile, "automatic")
    return kinds


def resolve(name: str, rows: list[dict[str, str]]) -> tuple[int, str]:
    """What `install-tools NAME` will do, without doing it: (exit code, message). 0 = an installer runs, 10 = nothing to install, 20 = manual,
    2 = not a known name (with the nearest names). A name that is no profile and is not close to one is left to conda as a package name."""
    import difflib
    kinds = profile_kinds(rows)
    tools = {r["tool"]: r["profile"] for r in rows}
    if name in ACTIONS:
        return 0, ""
    if name in tools and name not in kinds:     # a tool name given instead of its profile
        name = tools[name]
    kind = kinds.get(name)
    if kind == "builtin":
        return EXIT_NOTHING_TO_DO, (f"[PlasBench] {name}: nothing to install. These tools are built into PlasBench "
                                    "(they need no program or database of their own; see `plasbench install-tools plan` for what each one needs).")
    if kind == "manual":
        try:     # a profile whose manual status was researched: the verified reason, the evidence and a working recipe (config/source_tools.json)
            import source_install
            entry = source_install.load()["profiles"].get(name)
            if entry and entry["mode"] == "manual":
                return EXIT_MANUAL, source_install.manual_text(name, entry)
        except (ImportError, OSError, ValueError, KeyError):
            pass
        notes = sorted({r["notes"] for r in rows if r["profile"] == name and r["notes"]})
        tool_names = ", ".join(sorted(r["tool"] for r in rows if r["profile"] == name))
        lines = [f"[PlasBench] {name} needs a manual install. Nothing failed; PlasBench does not install this one for you (exit code {EXIT_MANUAL}).",
                 f"  Tools it provides: {tool_names}"]
        lines += [f"  Why: {note}" for note in notes]
        lines += ["  Next steps:",
                  "    1. Read the notes above and run `plasbench install-tools plan` (it shows the verification command for each tool).",
                  f"    2. Install it by hand, pinned to a revision you have checked: {INSTALL_POINTER}.",
                  "    3. Check it is found: `plasbench check`, then enable the tool in Settings."]
        return EXIT_MANUAL, "\n".join(lines)
    if kind is not None:
        return 0, ""
    known = sorted(set(kinds) | set(tools))
    near = difflib.get_close_matches(name, known, n=3, cutoff=0.75)
    if near:
        return 2, (f"[PlasBench] '{name}' is not a PlasBench install profile. Did you mean: {', '.join(near)}?\n"
                   "  `plasbench install-tools list` shows every profile. (A name that is not close to a profile is treated as a conda package name.)")
    return 0, ""


def needs_network(name: str, rows: list[dict[str, str]]) -> bool:
    """Will `install-tools NAME` go online? Only when an installer would run (resolve says 0) and NAME is not an inspection action: a built-in profile (nothing to
    install), a manual one (exit 20: the notice is printed and nothing is fetched) and a near-miss name (exit 2) must not be refused for lack of internet.
    The command-line pre-flight (plasbench/cli.py) and the window's gating (plasbench/netgate.py) both ask this."""
    return name not in ACTIONS and name not in SELF_GATED and resolve(name, rows)[0] == 0


def support_rows() -> list[dict[str, str]]:
    """The support tools and companions that have an automatic installer (config/support_tools.tsv: MultiQC, QUAST, abricate, ...), shown after the adapters so `list` and `plan`
    name them too. They are not adapters (no capability row, not scored); an unreadable support registry shows none rather than failing the listing."""
    try:
        import support_tools
        rows = support_tools.load()
    except (ImportError, OSError, ValueError):
        return []
    return [{"tool": r["id"], "profile": r["install_profile"], "install_mode": r["install_mode"], "automated": "yes",
             "runtime": "plasbench-" + r["own_env"] if r["own_env"] else "plasbench", "database_mode": "none",
             "verify_command": r["verify_command"], "notes": "Support tool, not scored (config/support_tools.tsv); `plasbench support-tools show " + r["id"] + "` says what it is for."}
            for r in rows if r["install_mode"] in support_tools.AUTOMATED_MODES and r["install_profile"]]


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=ACTIONS + ("resolve",))
    parser.add_argument("name", nargs="?", help="resolve: the profile or tool name to classify (prints what install-tools would do; installs nothing)")
    parser.add_argument("--registry", type=Path, default=root / "config" / "tool_installers.tsv")
    parser.add_argument("--metagenomic-registry", type=Path, default=root / "config" / "metagenomic_tool_installers.tsv",
                        help="Optional non-isolate adapter registry displayed with installation plans.")
    parser.add_argument("--capabilities", type=Path, default=root / "config" / "tool_capabilities.tsv")
    args = parser.parse_args(argv)
    if args.action == "resolve":
        if not args.name:
            print("ERROR: resolve needs a profile name", file=sys.stderr)
            return 2
        try:
            rows = read_tsv(args.registry)
            if args.metagenomic_registry.is_file():
                rows += read_tsv(args.metagenomic_registry)
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        code, message = resolve(args.name, rows)
        if message:
            print(message, file=sys.stderr if code == 2 else sys.stdout)
        return code
    try:
        rows = read_tsv(args.registry)
        errors = validate(rows, capability_tools(args.capabilities))
        meta_rows = read_tsv(args.metagenomic_registry) if args.metagenomic_registry.is_file() else []
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if args.action == "validate":
        if errors:
            print("INSTALLER REGISTRY INVALID:", file=sys.stderr)
            print("\n".join(f"  - {error}" for error in errors), file=sys.stderr)
            return 1
        print(f"INSTALLER REGISTRY VALID: {len(rows)} isolate adapters and {len(meta_rows)} metagenomic contracts covered")
        return 0
    if errors:
        print("WARNING: registry has validation errors; run 'install-tools validate' before installing.", file=sys.stderr)
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(("tool", "profile", "install_mode", "automated", "runtime", "database_mode", "verify_command", "notes"))
    for row in rows:
        writer.writerow(tuple(row[column] for column in ("tool", "profile", "install_mode", "automated", "runtime", "database_mode", "verify_command", "notes")))
    for row in meta_rows + RUNTIME_ROWS + support_rows():
        writer.writerow(tuple(row[column] for column in ("tool", "profile", "install_mode", "automated", "runtime", "database_mode", "verify_command", "notes")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
