#!/usr/bin/env python3
"""config/tool_evidence_use.tsv: what each tool's own method uses (python/tool_evidence_use.py).

A claim that a tool does or does not use some evidence decides whether a reference-free metric is called circular for it, so an unsourced claim is a defect: every yes or
no needs a basis, a source and a date, every registered tool and add-on must be covered for every kind of evidence, and anything not settled reads as unknown.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import tool_evidence_use as teu  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:600]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


table = teu.load()
registered = {r["tool"] for r in read_tsv_rows(ROOT / "config" / "tool_capabilities.tsv")}
addons = {p.name for p in (ROOT / "tools.d" / "available").iterdir() if (p / "plasbench-tool.ini").is_file()}
check("the file is read", len(table) > 150, len(table))
check("every registered tool and add-on is covered for every kind of evidence", not teu.problems(table, registered | addons), teu.problems(table, registered | addons)[:6])
check("the file has no bad value, no yes or no without basis, source and date", not teu.problems(table), teu.problems(table)[:6])
check("every source is a web address or a file of this repository",
      all(r["source"].startswith(("http://", "https://")) or (ROOT / r["source"]).is_file() for r in table.values() if r["uses"] in ("yes", "no")),
      [r["source"] for r in table.values() if r["uses"] in ("yes", "no") and not r["source"].startswith("http") and not (ROOT / r["source"]).is_file()][:3])
check("the synthetic demo tools are not_applicable, not claimed", all(teu.declared(t, k, table) == "not_applicable" for t in ("mob_like", "platon_like", "spades_like", "gplas_like", "weak_like") for k in teu.KINDS))
check("a tool that is not in the file is not_reviewed, and is read as unknown", teu.declared("my_user_tool", "read_depth", table) == teu.NOT_REVIEWED and teu.circular("my_user_tool", "read_depth", table) == "unknown")
check("unknown is never turned into no", teu.circular("mob_recon", "replicon_markers", table) == "unknown" and teu.declared("mob_recon", "replicon_markers", table) == "unknown")
check("the documented cases", teu.circular("platon", "replicon_markers", table) == "yes" and teu.circular("gplas2_mob", "assembly_graph", table) == "yes"
      and teu.circular("mlplasmids", "read_depth", table) == "no" and teu.circular("plasmidspades", "read_depth", table) == "yes")
bad = dict(table)
bad[("x", "read_depth")] = {"tool": "x", "evidence": "read_depth", "uses": "no", "basis": "", "source": "", "checked": ""}
check("a no without a basis and a source is rejected", any("needs a basis" in p for p in teu.problems(bad)))
bad[("x", "read_depth")] = {"tool": "x", "evidence": "read_depth", "uses": "maybe", "basis": "b", "source": "s", "checked": "d"}
check("a value outside yes, no, unknown, not_applicable is rejected", any("uses must be" in p for p in teu.problems(bad)))
if FAILURES:
    print("TOOL EVIDENCE USE TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL TOOL EVIDENCE USE TESTS PASSED")
