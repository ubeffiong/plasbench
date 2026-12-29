#!/usr/bin/env python3
"""Build the knowledge index of PlasBench's AI help (plasbench/data/ai_kb.json.gz).

The assistant answers from PlasBench's own material, not from the model's memory. This script turns that material into small chunks (about 150-350 words, cut at
headings) that plasbench/ai_kb.py ranks with BM25 and the window sends, three to five at a time, with a question. The index is shipped inside the package
(package data), because the installed program (pip, conda, Docker) may not have the docs folder next to it.

Sources: the guides (README, FAQ, INSTALL, SUPPORT, docs/*), the workflow table (config/workflow_steps.tsv), the tool table (config/tool_capabilities.tsv), the Settings
of config/config.sh (key, default, comment), the metric and window help texts, the command line (built from the argparse parser of plasbench/cli.py, so it cannot drift),
the failure signatures (config/resource_signatures.tsv, the Docker and assembler diagnosis rules), the exit codes, the run profiles (config/run_profiles.tsv)
and the messages of `plasbench status` (python/run_status.py).

Deterministic: the same sources give the same bytes (sorted keys, gzip without a time stamp), so test/test_ai_kb.py can require that the shipped file is current:
    python python/build_ai_kb.py            # rebuild plasbench/data/ai_kb.json.gz
    python python/build_ai_kb.py --check    # exit 1 when the shipped file is out of date
Standard library only.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "plasbench" / "data" / "ai_kb.json.gz"
SCHEMA = 1

GUIDES = ["README.md", "FAQ.md", "INSTALL.md", "SUPPORT.md", "docs/USER_GUIDE.md", "docs/METHODS.md", "docs/SCIENTIFIC_GUIDE.md", "docs/METAGENOMICS.md", "docs/METAGENOMIC_STANDARDS.md", "docs/METAGENOMIC_VALIDATION.md",
          "docs/ADDING_TOOLS.md", "docs/RESOURCE_ADAPTATION.md", "docs/TOOL_INSTALL_AUDIT.md", "docs/publishing/README.md", "docs/INPUT_GUIDE.md", "docs/FINDING_DATA.md",
          "docs/COHORTS.md", "SECURITY.md", "docs/AI_HELP.md", "docs/AI_CAPABILITIES.md", "docs/TROUBLESHOOTING.md", "docs/CLI_PARITY.md", "docs/HPC.md", "docs/OPERATING_RUNS.md", "docs/RESOURCES_AND_PARALLEL.md", "docs/CLI_RECIPES.md",
          "docs/BENCHMARK_PANELS_AND_SUBMISSIONS.md", "docs/PEFR.md", "docs/CONSENSUS.md", "docs/POSTERIOR_GRAPH.md", "docs/CLAIMS_LEDGER.md", "docs/SUBMISSION_TROUBLESHOOTING.md", "docs/METRIC_AUDIT.md",
          "docs/EXTERNAL_BENCHMARK_PROTOCOL.md", "docs/RELEASE_CHECKLIST_EXTERNAL.md", "docs/METRIC_CARDS.md", "docs/FILTERS.md", "docs/BATCHES.md", "docs/CLEANUP.md", "docs/SUPPORT_TOOLS.md",
          "docs/GOLD_STANDARD_PLAN.md", "docs/PLAN_WIRING.md", "docs/MANUAL_ANALYSES.md", "docs/OUTBREAK_LINKAGE.md", "docs/CLAIM_TIERS.md", "docs/GOVERNANCE.md", "docs/METRIC_AXIOMS.md"]
MIN_WORDS, MAX_WORDS = 70, 330

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))


def words(text: str) -> int:
    return len(text.split())


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading (lower case, punctuation dropped, spaces to hyphens)."""
    s = re.sub(r"`([^`]*)`", r"\1", heading).strip().lower()
    s = re.sub(r"[^\w\- ]", "", s, flags=re.U)
    return re.sub(r"\s", "-", s)


def clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"<[^>\n]{1,200}>", "", text)
    text = re.sub(r"\[([^\]]+)\]\((?:[^)]+)\)", r"\1", text)    # links keep their words, not their addresses
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def blocks_of(body: str) -> list:
    """Paragraph-sized pieces; a code fence or a table stays in one piece."""
    out, cur, fence = [], [], False
    for line in body.split("\n"):
        if line.startswith("```"):
            fence = not fence
            cur.append(line)
            continue
        if fence:
            cur.append(line)
            continue
        if not line.strip():
            if cur:
                out.append("\n".join(cur))
                cur = []
            continue
        cur.append(line)
    if cur:
        out.append("\n".join(cur))
    return out


def split_words(block: str, limit: int) -> list:
    """A block longer than the limit (a huge table or code fence) is cut at line breaks."""
    if words(block) <= limit:
        return [block]
    parts, cur, n = [], [], 0
    for line in block.split("\n"):
        w = words(line)
        if cur and n + w > limit:
            parts.append("\n".join(cur))
            cur, n = [], 0
        cur.append(line)
        n += w
    if cur:
        parts.append("\n".join(cur))
    return parts


def pack(title: str, body: str, max_words: int = MAX_WORDS) -> list:
    """Cut one section into chunks of at most max_words, at block boundaries; a tiny last piece joins the one before."""
    pieces = []
    for b in blocks_of(body):
        pieces.extend(split_words(b, max_words))
    chunks, cur, n = [], [], 0
    for p in pieces:
        w = words(p)
        if cur and n + w > max_words:
            chunks.append("\n\n".join(cur))
            cur, n = [], 0
        cur.append(p)
        n += w
    if cur:
        chunks.append("\n\n".join(cur))
    if len(chunks) > 1 and words(chunks[-1]) < 40:
        last = chunks.pop()
        chunks[-1] += "\n\n" + last
    return chunks


def markdown_chunks(rel: str, text: str) -> list:
    """Chunks of one guide: a section per heading (levels 1-4), small sections joined with the next one, big sections cut."""
    text = clean(text)
    sections, stack, cur = [], [], {"path": [], "anchor": "", "lines": []}
    fence = False
    seen = {}
    for line in text.split("\n"):
        if line.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"^(#{1,4})\s+(.+?)\s*#*$", line)
        if m:
            sections.append(cur)
            level, title = len(m.group(1)), m.group(2).strip()
            stack = [s for s in stack if s[0] < level] + [(level, title)]
            base = slug(title)
            n = seen.get(base, 0)
            seen[base] = n + 1
            cur = {"path": [t for _, t in stack], "anchor": base if n == 0 else f"{base}-{n}", "lines": []}
        else:
            cur["lines"].append(line)
    sections.append(cur)
    out, carry = [], None
    for sec in sections:
        body = "\n".join(sec["lines"]).strip()
        path = sec["path"] or [Path(rel).stem]
        if carry:
            body = (carry["body"] + "\n\n" + (("## " + path[-1] + "\n") if sec["path"] else "") + body).strip()
            first = carry
            carry = None
        else:
            first = {"path": path, "anchor": sec["anchor"]}
        if not body:
            continue
        if words(body) < MIN_WORDS and sec is not sections[-1]:
            carry = {"path": first["path"], "anchor": first["anchor"], "body": body}
            continue
        for i, piece in enumerate(pack(" > ".join(first["path"]), body)):
            out.append({"src": rel, "title": " > ".join(first["path"]) + (f" (part {i + 1})" if i else ""), "anchor": first["anchor"], "kind": "guide", "text": piece})
    if carry:
        out.append({"src": rel, "title": " > ".join(carry["path"]), "anchor": carry["anchor"], "kind": "guide", "text": carry["body"]})
    return out


def tsv_rows(path: Path) -> list:
    with open(path, encoding="utf-8", newline="") as fh:
        lines = [l for l in fh if not l.startswith("#")]
    return list(csv.DictReader(io.StringIO("".join(lines)), delimiter="\t"))


def one(rel, title, text, kind):
    return {"src": rel, "title": title, "anchor": "", "kind": kind, "text": text.strip()}


def workflow_chunks() -> list:
    rel = "config/workflow_steps.tsv"
    steps = {}
    for r in tsv_rows(ROOT / rel):
        steps.setdefault((int(r["step_order"]), r["step_id"]), []).append(r)
    out = []
    for (order, sid), rows in sorted(steps.items()):
        head = rows[0]
        lines = [f"Workflow stage {head['stage']} - {head['step_name']} (script {head['script']}). {head['step_blurb']}"]
        for r in rows:
            bits = [f"- {r['label']} [{r['kind']}]: {r['description']}"]
            if r["setting_key"]:
                bits.append(f"Setting {r['setting_key']} on={r['on_value'] or '1'} off={r['off_value'] or '0'} default {r['default'] or 'on'}")
            if r["cli_flag"]:
                bits.append(f"flag {r['cli_flag']}")
            if r["requires"]:
                bits.append(f"requires {r['requires']}")
            if r["needs_internet"] and r["needs_internet"] != "no":
                bits.append(f"needs internet: {r['needs_internet']}")
            lines.append(" ".join(bits))
        text = "\n".join(lines)
        for i, piece in enumerate(pack(head["step_name"], text, MAX_WORDS)):
            out.append(one(rel, f"Workflow stage {head['stage']}: {head['step_name']}" + (f" (part {i + 1})" if i else ""), piece, "workflow"))
    return out


def tool_chunks() -> list:
    rel = "config/tool_capabilities.tsv"
    rows = tsv_rows(ROOT / rel)
    lines = [f"{r['tool']}: {r['method_class']}, binning={r['binning_capable']}, input={r['primary_input']}, track={r['analysis_track']}, validation={r['validation_status']}. {r['description']}" for r in rows]
    out, cur, n = [], [], 0
    for l in lines:
        if cur and n + words(l) > MAX_WORDS:
            out.append(one(rel, f"Tools and what each can do (part {len(out) + 1})", "\n".join(cur), "tools"))
            cur, n = [], 0
        cur.append(l)
        n += words(l)
    if cur:
        out.append(one(rel, f"Tools and what each can do (part {len(out) + 1})", "\n".join(cur), "tools"))
    return out


def support_tool_chunks() -> list:
    """The support-tool registry (config/support_tools.tsv): one line per tool, so the AI help can say what MultiQC or quast is, whether a run needs it and how to install it."""
    rel = "config/support_tools.tsv"
    rows = tsv_rows(ROOT / rel)
    lines = [f"{r['name']} ({r['id']}; {r['kind']}; {r['requirement']}; stages {r['stages'].replace('|', ', ')}): {r['role']} Needed: {r['needed_when']}; default: {r['default_state']}. "
             f"Install: {r['install_how']}. Verify: {r['verify_command'] or 'none'}. Without it: {r['when_absent']}"
             + (f" {r['notes']}" if r["notes"] else "") for r in rows]
    out, cur, n = [], [], 0
    for l in lines:
        if cur and n + words(l) > MAX_WORDS:
            out.append(one(rel, f"Support tools, companions and databases, not scored (part {len(out) + 1})", "\n".join(cur), "tools"))
            cur, n = [], 0
        cur.append(l)
        n += words(l)
    if cur:
        out.append(one(rel, f"Support tools, companions and databases, not scored (part {len(out) + 1})", "\n".join(cur), "tools"))
    return out


def settings_chunks() -> list:
    rel = "config/config.sh"
    from plasbench import webui
    rows = webui.Project(ROOT)._parse_config_sh(ROOT / rel)
    groups = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r)
    out = []
    for group, items in groups.items():
        cur, n, part = [], 0, 1
        for r in items:
            line = f"{r['key']} (default {r['default'] or 'empty'}): {r['comment']}".strip()
            line = re.sub(r"\s+", " ", line)
            if cur and n + words(line) > MAX_WORDS:
                out.append(one(rel, f"Settings: {group}" + (f" (part {part})" if part > 1 else ""), "\n".join(cur), "settings"))
                cur, n, part = [], 0, part + 1
            cur.append(line)
            n += words(line)
        if cur:
            out.append(one(rel, f"Settings: {group}" + (f" (part {part})" if part > 1 else ""), "\n".join(cur), "settings"))
    return out


def cli_chunks() -> list:
    rel = "plasbench/cli.py"
    from plasbench import ui_schema
    sch = ui_schema.schema()
    out = []

    def render(cmd, prefix):
        name = (prefix + " " + cmd["name"]).strip()
        head = f"plasbench {name}: {cmd['help'] or cmd['description'] or ''}".strip()
        lines = []
        for a in cmd["args"]:
            flags = " ".join(a.get("flags") or []) or a["dest"]
            extra = []
            if a.get("choices"):
                extra.append("choices " + "/".join(str(c) for c in a["choices"]))
            if a.get("default") not in (None, "", False, []):
                extra.append("default " + str(a["default"]).replace("\\", "/"))    # a Path default prints with the platform's separator: the index must not depend on the OS
            lines.append(f"  {flags}: {(a.get('help') or '').strip()} {'(' + '; '.join(extra) + ')' if extra else ''}".rstrip())
        subs = [s["name"] for s in cmd["subcommands"]]
        if subs:
            lines.append("  subcommands: " + ", ".join(subs))
        text = head + "\n" + "\n".join(lines)
        text = re.sub(r"[ \t]+", " ", text)
        for i, piece in enumerate(pack(name, text, MAX_WORDS)):
            out.append(one(rel, f"Command: plasbench {name}" + (f" (part {i + 1})" if i else ""), piece, "cli"))
        for s in cmd["subcommands"]:
            render(s, name)

    for cmd in sch["commands"]:
        render(cmd, "")
    glob = "\n".join(f"  {' '.join(a.get('flags') or [])}: {(a.get('help') or '').strip()}" for a in sch["global_args"])
    out.append(one(rel, "Command: global options of plasbench", "Options that go before the command name:\n" + glob, "cli"))
    cats = "\n".join(f"{c['title']}: {', '.join(c['commands'])}" for c in sch["categories"])
    out.append(one(rel, "Command: list of all plasbench commands by group", "plasbench commands grouped by purpose:\n" + cats, "cli"))
    return out


def help_chunks() -> list:
    out = []
    from report_help_text import FIELDS, HELP
    rel = "python/report_help_text.py"
    for key in sorted(HELP):
        ent = HELP[key]
        text = "\n".join(f"{label}: {ent[f]}" for f, label in FIELDS if ent.get(f))
        out.append(one(rel, f"Report section and metric help: {key.replace('_', ' ')}", text, "metrics"))
    from plasbench import ui_help
    rel = "plasbench/ui_help.py"
    cur, n, part = [], 0, 1
    for table in (ui_help.WIZARD, ui_help.ENVIRONMENT, ui_help.TOOLS):
        for key in sorted(table):
            ent = table[key]
            if not isinstance(ent, dict):
                continue
            summ = ent.get("summary") or ""
            ch = ent.get("choices")
            if isinstance(ch, dict) and ch:
                summ += " Choices: " + "; ".join(f"{k}: {v}" for k, v in ch.items())
            if ent.get("when"):
                summ += " " + ent["when"]
            line = re.sub(r"\s+", " ", f"{key}: {summ}").strip()
            if not summ:
                continue
            if cur and n + words(line) > MAX_WORDS:
                out.append(one(rel, f"Window help texts (part {part})", "\n".join(cur), "help"))
                cur, n, part = [], 0, part + 1
            cur.append(line)
            n += words(line)
    if cur:
        out.append(one(rel, f"Window help texts (part {part})", "\n".join(cur), "help"))
    return out


def readable_regex(rx: str) -> str:
    """A log-matching regular expression as words a person would paste: named groups, escapes and quantifiers dropped, alternatives joined with ' or '."""
    t = re.sub(r"\(\?P<\w+>[^)]*\)", "N", rx)
    t = re.sub(r"\(\?<?[!=][^)]*\)", "", t)
    t = re.sub(r"\.\{\d*,?\d*\}|\{\d*,?\d*\}|(?<![\\])[?*+]", " ", t)
    t = re.sub(r"(?<![\\])\[([A-Za-z])([a-z])\]", r"\2", t)
    t = t.replace(chr(92) + "s", " ")
    t = re.sub(r"[\\](.)", r"\1", t)
    t = t.replace("(", " ").replace(")", " ").replace("|", " or ")
    return re.sub(r"\s+", " ", t).strip()


def signature_chunks() -> list:
    out = []
    rel = "config/resource_signatures.tsv"
    # One chunk per signature: a pasted log line then meets a short chunk that is about it, not one line in a table of eighteen.
    for r in tsv_rows(ROOT / rel):
        text = (f"Failure signature {r['id']} ({r['cause'].replace('_', ' ')} problem; tools: {r['tool']}). Log text that shows it: {readable_regex(r['message_regex'])}"
                + (f". Exit codes {r['exit_codes']}" if r["exit_codes"] not in ("", "-") else "")
                + f". What PlasBench tries automatically: {r['ladder'].replace(',', ', then ').replace('_', ' ')}. Example or source: {r['note']}. See docs/RESOURCE_ADAPTATION.md.")
        out.append(one(rel, f"Failure signature: {r['id'].replace('_', ' ')} ({r['cause'].replace('_', ' ')})", re.sub(r"\s+", " ", text), "troubleshooting"))
    import assembler_diagnosis as ad
    rel = "python/assembler_diagnosis.py"
    for rule in ad.RULES:
        rid, title, conf, pats, _a, _b, advice = rule[:7]
        text = f"Assembler failure: {title}. Log text that shows it: " + "; ".join(p.replace("\\", "") for p in pats) + f"\nWhat to do: {advice}"
        out.append(one(rel, f"Assembler failure: {rid.replace('_', ' ')}", re.sub(r"[ \t]+", " ", text), "troubleshooting"))
    import docker_diagnosis as dd
    rel = "python/docker_diagnosis.py"
    for rule in dd.RULES:
        adv = rule["advice"]
        lines = [f"Docker problem: {rule['title']}. Error text that shows it: " + "; ".join(p.replace("\\", "") for p in rule["patterns"])]
        for env in sorted(adv):
            lines.append(f"[{env}] " + " ".join(adv[env]))
        text = re.sub(r"[ \t]+", " ", "\n".join(lines))
        for i, piece in enumerate(pack(rule["cause"], text, MAX_WORDS)):
            out.append(one(rel, f"Docker problem: {rule['cause'].replace('_', ' ')}" + (f" (part {i + 1})" if i else ""), piece, "troubleshooting"))
    return out


def profile_chunks() -> list:
    """The run profiles (config/run_profiles.tsv): what fast switches off, what thorough adds, and that none of them touches the leaderboard."""
    rel = "config/run_profiles.tsv"
    rows = tsv_rows(ROOT / rel)
    fast = [f"- {r['key']} = {r['fast']}: {r['label']} (saves {r['saving']}; {r['basis']})" for r in rows if r["fast"]]
    thorough = [f"- {r['key']} = {r['thorough']}: {r['label']}" for r in rows if r["thorough"]]
    head = ("Run profiles: fast, standard and thorough. Choose one with `plasbench run --profile fast|standard|thorough`, RUN_PROFILE, the New benchmark form or Settings. "
            "standard is the default and changes nothing. A profile only sets a key you did not set yourself, and it never changes the leaderboard, the scoring or the "
            "truth-label evidence (affects_headline is no for every key); the profile is recorded in the run manifest and the report.")
    nl = "\n"
    return [one(rel, "Run profiles: what fast switches off", head + nl + "The fast profile switches off:" + nl + nl.join(fast), "settings"),
            one(rel, "Run profiles: what thorough adds", head + nl + "The thorough profile turns on:" + nl + nl.join(thorough), "settings")]


def _literal_strings(node) -> str:
    """The text of a string or f-string node, with each {placeholder} shown as N."""
    import ast
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "N" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _literal_strings(node.left) + _literal_strings(node.right)
    return ""


def status_chunks() -> list:
    """The sentences `plasbench status` / `plasbench diagnose` (python/run_status.py hints) and the window print, taken from the code so they cannot drift: people paste them."""
    import ast
    rel = "python/run_status.py"
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    lines = []
    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef) and fn.name == "hints":
            for node in ast.walk(fn):
                if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "append" and node.args:
                    text = re.sub(r"\s+", " ", _literal_strings(node.args[0])).strip()
                    if len(text) > 25 and text not in lines:
                        lines.append(text)
    head = ("What `plasbench status` and `plasbench diagnose` say about a run (python/run_status.py), and what each message means. N stands for a number or a name. "
            "States: RUNNING, FINISHED, STOPPED (cut off, no record of why), not running, no run found here. A stopped run is resumed by running the same command again: "
            "finished isolates and tool results are reused.")
    out, cur, n, nl = [], [], 0, "\n"
    for l in lines:
        if cur and n + words(l) > MAX_WORDS - 60:
            out.append(one(rel, f"Run status messages and what they mean (part {len(out) + 1})", head + nl + nl.join(cur), "troubleshooting"))
            cur, n = [], 0
        cur.append("- " + l)
        n += words(l)
    if cur:
        out.append(one(rel, f"Run status messages and what they mean (part {len(out) + 1})", head + nl + nl.join(cur), "troubleshooting"))
    return out


def exit_chunks() -> list:
    from plasbench import exitcodes
    lines = [f"Exit code {k}: {v}" for k, v in sorted(exitcodes._MEANING.items())]
    lines += [f"Exit code {k} of plasbench install-tools: {v}" for k, v in sorted(exitcodes._INSTALL_MEANING.items())]
    return [one("plasbench/exitcodes.py", "Exit codes and what they mean", "\n".join(lines), "troubleshooting")]


def troubleshooting_chunks() -> list:
    """config/troubleshooting.tsv: the one symptom table that `plasbench explain --search`, `plasbench troubleshoot` and the window's help also read."""
    rel = "config/troubleshooting.tsv"
    out = []
    if not (ROOT / rel).is_file():
        return out
    for r in tsv_rows(ROOT / rel):
        text = (f"Symptom: {r['title']}. Log text or situation that shows it: {readable_regex(r['symptom_regex'])}. How to diagnose: {r['diagnose']}. How to fix: {r['fix']}. "
                f"Guide: {r['doc']}. Applies to: {r['applies_to']}.")
        out.append(one(rel, f"Troubleshooting: {r['title']}", re.sub(r"\s+", " ", text), "troubleshooting"))
    return out


def cohort_chunks() -> list:
    """One short chunk per benchmark cohort (plasbench/cohort_notes.py): why it exists, where it came from, how it was chosen, independence. Kept short on purpose: long cards
    crowded other answers out of the three excerpts the assistant gets (test/test_ai_hardening.py measures it)."""
    from plasbench import cohort_notes
    out = []
    for name, e in sorted(cohort_notes.ABOUT.items()):
        if e["kind"].split()[0] not in ("benchmark", "control", "replication", "publication", "proposed"):
            continue
        text = (f"Cohort {name} ({e['title']}). Why: {e['why']} Where it came from: {e['where_from']} How chosen: {e['how']} Truth independence: {e['independence']} "
                f"Details and counts: plasbench cohorts info {name}")
        out.append(one("plasbench/cohort_notes.py", f"Cohort: {name}", text, "cohorts"))
    return out


def addon_chunks() -> list:
    """The add-on tools under tools.d/available: they ship but are not listed until added, so the assistant must know they exist."""
    import user_tools
    out = []
    for a in user_tools.shipped_addons(ROOT):
        text = (f"{a['display_name']} ({a['name']}) is an add-on tool that ships with PlasBench but is not switched on or listed until you add it. {a['description']} "
                f"To use it: plasbench tools add {a['folder']} ; plasbench install-tools {a['name']} ; plasbench run --tool {a['name']} --cohort public-v1. {a['status'][:600]}")
        out.append(one(f"{a['folder']}/plasbench-tool.ini", f"Add-on tool: {a['display_name']} ({a['name']})", text, "tools"))
    return out


def build_chunks() -> list:
    chunks = []
    for rel in GUIDES:
        p = ROOT / rel
        if p.is_file():
            chunks.extend(markdown_chunks(rel, p.read_text(encoding="utf-8", errors="replace")))
    chunks += workflow_chunks() + tool_chunks() + support_tool_chunks() + settings_chunks() + cli_chunks() + help_chunks() + signature_chunks() + exit_chunks() + cohort_chunks() + addon_chunks() + profile_chunks() + status_chunks() + troubleshooting_chunks()
    for i, c in enumerate(chunks):
        c["id"] = i
    return chunks


def version() -> str:
    m = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "plasbench" / "__init__.py").read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def build_raw() -> bytes:
    """The index as JSON bytes: identical on every system. (The compressed file can differ between zlib builds, so freshness is judged on this, not on the .gz bytes.)"""
    payload = {"schema": SCHEMA, "chunks": build_chunks()}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def is_current(path=None, raw: bytes = None) -> bool:
    path = Path(path or OUT)
    try:
        return path.is_file() and gzip.decompress(path.read_bytes()) == (raw if raw is not None else build_raw())
    except (OSError, EOFError, gzip.BadGzipFile):
        return False


def build_bytes(raw: bytes = None) -> bytes:
    raw = raw if raw is not None else build_raw()
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as gz:
        gz.write(raw)
    return buf.getvalue()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 when the shipped index is not what the sources give")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    data = build_bytes()
    out = Path(args.out)
    if args.check:
        same = is_current(out)
        print("ai_kb.json.gz is current" if same else "ai_kb.json.gz is out of date: run python python/build_ai_kb.py")
        return 0 if same else 1
    with open(out, "wb") as fh:
        fh.write(data)
    n = len(json.loads(gzip.decompress(data).decode("utf-8"))["chunks"])
    print(f"wrote {out} ({len(data) // 1024} KB, {n} chunks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
