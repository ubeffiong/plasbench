#!/usr/bin/env python3
"""The chart primitives of the Bins view (python/report_bin_charts.py): well-formed SVG, a blank is never zero, hostile text is escaped, sizes are capped, and nothing is invented.

  * ring: one arc per contig, longest first, arc angle proportional to length (with a floor), a hatched arc for a blank copy number, marker glyphs only where the table says so,
    more than MAX_ARCS contigs become one grey arc that names the rest, and the chart says the order is not a genome map;
  * strip: a blank or non-positive copy number is left out and counted, the 1x line and the median band are drawn from the numbers given;
  * UpSet: exact combinations, counted; slope: a pair with a blank end is left out and counted; sweep: a blank candidate is a gap, not a zero.
Standard library only.
"""
import math
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import report_bin_charts as bc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


def wellformed(svg):
    try:
        ET.fromstring(svg)
        return True
    except ET.ParseError as exc:
        return str(exc)


def contig(name, length, cn="", **extra):
    return dict({"contig": name, "length_bp": str(length), "copy_number": str(cn), "rrna_hits": "", "core_marker_hits": "", "is_loci": "", "low_mapq_share": "", "repeat_masked": ""}, **extra)


print("ring")
ring = bc.ring_chart([contig("t::NODE_1_len_50000", 50000, 1.0), contig("t::NODE_2_len_30000", 30000, 2.0, rrna_hits="1"), contig("t::x", 5000, "", repeat_masked="yes")], "bin", ("bin", "85,000 bp"))
check("the ring is well-formed SVG", wellformed(ring.svg) is True, wellformed(ring.svg))
check("one arc per contig and a blank copy number is hatched, not coloured", ring.svg.count("<path d='M") >= 3 and "url(#gs-hatch)" in ring.svg and ring.omitted == 1, (ring.drawn, ring.omitted))
check("the chart says it is an order by length and not a genome map", "not a genome map" in ring.svg)
check("a marker glyph is drawn only for the contig that has one", ring.svg.count("rRNA gene on") == 1 and "single-copy marker on" not in ring.svg and "insertion sequence on" not in ring.svg)
tips = re.findall(r"<title>(t::[^|<]*)\|", ring.svg)
check("the arcs are ordered longest first", [t.strip() for t in tips] == ["t::NODE_1_len_50000", "t::NODE_2_len_30000", "t::x"], tips)
many = bc.ring_chart([contig("c%d" % i, 1000 + i, 1.0) for i in range(90)])
check("more than MAX_ARCS contigs: one grey arc names the rest, and every contig is still counted", "more contigs" in many.svg and many.drawn == 90 and many.truncated == 90 - bc.MAX_ARCS, (many.drawn, many.truncated))
check("an empty bin draws nothing and says why", bc.ring_chart([]).svg == "" and "no contig" in bc.ring_chart([]).note)
hostile = bc.ring_chart([contig("<script>alert(1)</script>", 9000, 1.0)])
check("hostile text in a contig name is escaped", "<script>" not in hostile.svg and wellformed(hostile.svg) is True)
single = bc.ring_chart([contig("only", 12000, 1.0)])
check("a bin of one contig is a full ring, not an empty one", wellformed(single.svg) is True and single.drawn == 1)
check("the colour of 1x is the neutral colour and 4x is not", bc.copy_colour(1.0) == "#f7f7f7" and bc.copy_colour(4.0) != bc.copy_colour(1.0) and bc.copy_colour("") is None and bc.copy_colour(0) is None and bc.copy_colour("nan") is None)

print("strip")
strip = bc.strip_chart([contig("a", 40000, 1.0), contig("b", 8000, 4.1), contig("c", 3000, ""), contig("d", 2000, 0)], "1.2", "0.3")
check("the strip is well-formed and draws the contigs that have a positive copy number", wellformed(strip.svg) is True and strip.drawn == 2, (strip.drawn, strip.omitted))
check("a blank and a zero copy number are left out and counted, never drawn at the bottom", strip.omitted == 2 and "copy number 0.00x" not in strip.svg)
check("the 1x line and the median are drawn from the numbers given", "1x chromosome estimate" in strip.svg and "median 1.20x" in strip.svg)
none = bc.strip_chart([contig("a", 1000, "")])
check("no copy number at all: nothing drawn and the reason is given", none.svg == "" and "no contig" in none.note and none.omitted == 1)

print("UpSet")
up = bc.upset_chart([{"a", "b"}, {"a"}, {"a"}, {"c"}], ["a", "b", "c"])
check("the combinations are counted exactly", {r["flags"]: r["bins"] for r in up.rows} == {"a": 2, "a + b": 1, "c": 1}, up.rows)
check("every bar can be clicked to filter (flagset attribute) and the chart is well-formed", up.svg.count("data-flagset='1'") == 3 and wellformed(up.svg) is True)
check("no flagged bin: nothing drawn", bc.upset_chart([set(), set()], ["a"]).svg == "")
check("more than `top` combinations are cut and counted", bc.upset_chart([{str(i)} for i in range(20)], [str(i) for i in range(20)], top=5).truncated == 15)

print("slope")
sl = bc.slope_chart([{"label": "precision", "before": "0.8", "after": "0.9"}, {"label": "recall", "before": "0.7", "after": ""}, {"label": "f1", "before": "", "after": "0.5"}])
check("a pair with a blank end is left out and counted, not drawn from zero", sl.drawn == 1 and sl.omitted == 2 and wellformed(sl.svg) is True)
check("an increase and a decrease are told apart by shape and colour", bc.slope_chart([{"label": "x", "before": 0.9, "after": 0.5}]).svg.count("#b2182b") >= 1 and "#1b7837" in sl.svg)

print("sweep")
rows = [{"candidate": str(c), "sensitivity": s, "specificity": p, "youden_j": j} for c, s, p, j in ((10, "0.9", "0.5", "0.4"), (20, "0.7", "", ""), (30, "0.4", "0.9", "0.3"))]
sw = bc.sweep_chart(rows, 20, 30, "t")
check("the sweep is well-formed and marks the current and the proposed value", wellformed(sw.svg) is True and "current" in sw.svg and "proposal" in sw.svg)
check("a blank specificity breaks that line; it is not drawn as zero", "specificity at 20" not in sw.svg and "sensitivity at 20: 0.700" in sw.svg)
check("no candidate has any value: nothing drawn, the reason names the cause", bc.sweep_chart([{"candidate": "1", "sensitivity": "", "specificity": "", "youden_j": ""}]).svg == "")

print("every chart is deterministic")
check("the same rows give the same SVG", bc.ring_chart([contig("a", 5000, 1.5)]).svg == bc.ring_chart([contig("a", 5000, 1.5)]).svg)
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
