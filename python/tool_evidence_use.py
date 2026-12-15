#!/usr/bin/env python3
"""
tool_evidence_use.py -- does a tool's own method use a given kind of evidence?

config/tool_evidence_use.tsv records, per tool and kind of evidence, whether the tool's method takes it as an input, with the sentence that says so and where it
was read. The reference-free evidence table uses it to say whether a metric is circular for a tool: finding replicon markers on the bins of a tool that bins by
replicon markers proves little.

Kinds: read_depth, assembly_graph, replicon_markers, relaxase_markers, amr_genes, rrna_genes.
Values: yes | no (both need a basis and a source) | unknown (the source was read and does not say) | not_applicable (a synthetic demo stand-in).
A tool that is not in the file is not_reviewed. Nothing is ever inferred from a tool's class or name: "unknown" is the honest default, and an unknown is never
read as independent. Standard library only.

  tool_evidence_use.py check      validate the file and the coverage of every registered tool
  tool_evidence_use.py show TOOL
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plasbench_common import read_tsv_rows  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "config" / "tool_evidence_use.tsv"
KINDS = ("read_depth", "assembly_graph", "replicon_markers", "relaxase_markers", "amr_genes", "rrna_genes")
VALUES = ("yes", "no", "unknown", "not_applicable")
NOT_REVIEWED = "not_reviewed"


def load(path=PATH):
    """{(tool, kind): row}."""
    return {(r["tool"], r["evidence"]): r for r in read_tsv_rows(path, missing=list)}


def declared(tool, kind, table=None):
    """yes | no | unknown | not_applicable | not_reviewed. A tool or kind that is not in the file is not_reviewed, never 'no'."""
    row = (table if table is not None else load()).get((tool, kind))
    return row["uses"] if row else NOT_REVIEWED


def circular(tool, kind, table=None):
    """The word the evidence table uses for tool_uses_same_evidence: yes, no, or unknown (anything not settled by a source)."""
    value = declared(tool, kind, table)
    return value if value in ("yes", "no") else "unknown"


def problems(table=None, tools=()):
    """Every way the file is wrong, as strings: bad values, a yes/no without basis or source, a tool of `tools` that is missing a kind."""
    table = load() if table is None else table
    found = []
    for (tool, kind), row in sorted(table.items()):
        if kind not in KINDS:
            found.append(f"{tool}/{kind}: not a known kind of evidence")
        if row.get("uses") not in VALUES:
            found.append(f"{tool}/{kind}: uses must be one of {', '.join(VALUES)} (got {row.get('uses')!r})")
        if row.get("uses") in ("yes", "no") and not (row.get("basis", "").strip() and row.get("source", "").strip()):
            found.append(f"{tool}/{kind}: a {row.get('uses')} needs a basis and a source")
        if row.get("uses") in ("yes", "no") and not row.get("checked", "").strip():
            found.append(f"{tool}/{kind}: a {row.get('uses')} needs the date it was checked")
    for tool in sorted(tools):
        for kind in KINDS:
            if (tool, kind) not in table:
                found.append(f"{tool}/{kind}: missing (record it as unknown if the source does not say)")
    return found


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["show"] and len(argv) == 2:
        table = load()
        for kind in KINDS:
            row = table.get((argv[1], kind))
            print(f"{kind:18} {declared(argv[1], kind, table):14} {row['basis'] if row else ''}")
        return 0
    found = problems()
    for line in found:
        print("  " + line)
    print("tool evidence use: " + ("ok" if not found else f"{len(found)} problem(s)"))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
