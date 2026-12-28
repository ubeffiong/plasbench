#!/usr/bin/env python3
"""python/report_mge_maps.py directly: a locus across the origin, a blank that is never zero, the burden plot's hollow dot, star and escaping, and an empty section."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import report_mge_maps as m  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


check("a locus across the origin is two pieces", m.spans(-100, 50, 1000) == [(900, 1000), (0, 50)], m.spans(-100, 50, 1000))
check("a locus inside the plasmid is one piece, clipped to its length", m.spans(900, 1200, 1000) == [(900, 1000)], m.spans(900, 1200, 1000))
check("a blank or missing number is the default, never 0", m.number("") is None and m.number(None) is None and m.number("x") is None and m.number("", 7) == 7)
check("a number with a decimal point is read", m.number("12.0") == 12)

row = lambda tool, stratum, joined, low="", high="", plasmids="6", under="false": {"stratifier": "is_burden", "tool": tool, "stratum": stratum, "joined_fraction": joined,
                                                                                    "ci_low": low, "ci_high": high, "n_copies": "20", "n_plasmids": plasmids, "underpowered": under}
check("no rows gives no plot", m.burden_plot([]) == "")
check("a stratum with no joined share is not drawn", m.burden_plot([row("t", "1-4", "")]) == "")
check("another stratifier is ignored", m.burden_plot([dict(row("t", "1-4", "0.5"), stratifier="is_density")]) == "")
svg = m.burden_plot([row("toolA", "0", "0.9", "0.8", "0.95"), row("toolA", "1-4", "0.5", plasmids="3", under="true"), row("toolA", "5+", "0.2", "0.1", "0.3")])
check("the plot has the three strata in order", svg.index("0 IS") < svg.index("1-4 IS") < svg.index("5+ IS"), svg[:300])
check("a stratum with no interval is a hollow dot with 'n/a'", "fill='#fff'" in svg and "n/a to n/a" in svg)
check("an underpowered stratum is starred", "n=20/3 *" in svg and "underpowered" in svg)
check("a tool name is escaped", "<b>" not in m.burden_plot([row("<b>x</b>", "0", "0.5", "0.4", "0.6")]) and "&lt;b&gt;" in m.burden_plot([row("<b>x</b>", "0", "0.5", "0.4", "0.6")]))
check("with no reference insertion sequences the section is empty", m.section([], [], [], [], [], []) == "")

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL REPORT MGE MAPS TESTS PASSED")
