#!/usr/bin/env python3
"""Keep the support-tools tables in README.md and docs/SUPPORT_TOOLS.md equal to config/support_tools.tsv, so the documentation cannot drift from the registry.

  python3 python/build_support_tools_doc.py --write     rewrite the generated blocks (everything between the marker comments) in both files
  python3 python/build_support_tools_doc.py --check     exit 1 and name the file when a generated block differs from what the registry produces

A generated block starts at `<!-- support-tools:NAME:start -->` and ends at `<!-- support-tools:NAME:end -->`. Everything outside the markers is hand-written and left alone;
a file's line endings (LF or CRLF) are kept. Blocks: `readme-table` (README.md), `table` and `tools` (docs/SUPPORT_TOOLS.md). Standard library only.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import support_tools  # noqa: E402

KIND_TITLES = {
    "data-acquisition": "Data download", "qc": "Read quality control", "assembly": "Assembly", "scoring": "Scoring helpers", "annotation": "Annotation",
    "report-companion": "Report companions", "simulation": "Read simulation", "runtime": "Runtimes", "metagenomics": "Metagenomics", "database": "Databases",
}
FILES = {"README.md": ("readme-table",), "docs/SUPPORT_TOOLS.md": ("table", "tools")}
NEED_WORDS = {"required": "required", "conditional": "needed for some runs", "optional": "optional"}


def first_sentence(text, limit=150):
    match = re.match(r"(.+?[.!?])(\s|$)", text.strip())
    sentence = match.group(1) if match else text.strip()
    return sentence if len(sentence) <= limit else sentence[: limit - 3].rstrip() + "..."


def cell(text):
    return text.replace("|", "\\|").replace("\n", " ")


def table(rows):
    lines = ["| Tool | What it is for | Kind | Needed | Stages | Install |", "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        install = f"`{r['install_how']}`" if r["install_how"].startswith(("plasbench", "bash", "python3", "amrfinder", "abricate")) else cell(r["install_how"])
        lines.append(f"| {cell(r['name'])} (`{r['id']}`) | {cell(first_sentence(r['role']))} | {r['kind']} | {NEED_WORDS[r['requirement']]} | "
                     f"{', '.join(support_tools.split_list(r['stages']))} | {install} |")
    return "\n".join(lines)


def paragraphs(rows):
    out = []
    for kind in support_tools.KINDS:
        group = [r for r in rows if r["kind"] == kind]
        if not group:
            continue
        out.append(f"### {KIND_TITLES[kind]}\n")
        for r in group:
            keys = support_tools.settings_in(r)
            when = {"always": "every run", "~always": "used whenever it is present", "on_demand": "only when you use the feature that calls it"}.get(r["needed_when"])
            if when is None:
                when = "when " + " or ".join(f"`{c.strip().lstrip('~')}`" for c in r["needed_when"].split(";")) + (" (used when present for the `~` conditions)" if "~" in r["needed_when"] else "")
            verify = f" Verify: `{r['verify_command']}`." if r["verify_command"] else ""
            pinned = f" Pinned: {r['pinned']}." if r["pinned"] else ""
            body = (f"**{r['name']}** (`{r['id']}`, {NEED_WORDS[r['requirement']]}; stage {', '.join(support_tools.split_list(r['stages']))}). {r['role']} "
                    f"Needed: {when}; default: {r['default_state']}. Output: {r['output']} "
                    f"Install: `{r['install_how']}` ({r['install_mode'].replace('_', ' ')}).{pinned}{verify} "
                    f"Without it: {r['when_absent']}" + (f" Troubleshooting: {r['notes']}" if r["notes"] else ""))
            out.append(body + ("\n" if not keys else "\n"))
    return "\n".join(out).rstrip()


def block_text(name, rows):
    if name == "readme-table":
        return table([r for r in rows if r["kind"] != "database"]) + "\n\nThe databases (MOB-suite, Platon, geNomad, PLASMe, Plassembler, Bakta, AMRFinderPlus, abricate, PLSDB, the plasmid reference set) are listed in [docs/SUPPORT_TOOLS.md](docs/SUPPORT_TOOLS.md)."
    if name == "table":
        return table(rows)
    if name == "tools":
        return paragraphs(rows)
    raise KeyError(name)


def render(path: Path, rows, names):
    """The file's text with every generated block replaced; returns (new_text, original_text)."""
    raw = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for name in names:
        pattern = re.compile(rf"(<!-- support-tools:{re.escape(name)}:start -->\n).*?(<!-- support-tools:{re.escape(name)}:end -->)", re.S)
        if not pattern.search(text):
            raise ValueError(f"{path.name}: marker pair for block '{name}' not found")
        text = pattern.sub(lambda m: m.group(1) + block_text(name, rows) + chr(10) + m.group(2), text, count=1)
    return (text.replace("\n", "\r\n") if crlf else text), raw


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    rows = support_tools.load(args.root)
    stale = []
    for rel, names in FILES.items():
        path = args.root / rel
        try:
            new, old = render(path, rows, names)
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        if new != old:
            if args.write:
                path.write_bytes(new.encode("utf-8"))
                print(f"updated {rel}")
            else:
                stale.append(rel)
    if stale:
        print("Out of date with config/support_tools.tsv: " + ", ".join(stale) + ". Run: python3 python/build_support_tools_doc.py --write", file=sys.stderr)
        return 1
    if args.check:
        print("support-tools documentation matches config/support_tools.tsv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
