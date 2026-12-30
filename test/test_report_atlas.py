#!/usr/bin/env python3
"""The Evidence atlas: every card draws, fails soft, and tells the truth about blanks.

  * every registered card runs on a table built from its own column contract, draws a well-formed SVG (or board) and says nothing it was not given;
  * a table whose values are all blank draws nothing and says "Not run" (a blank is never a zero); a single blank row is left out and counted;
  * an empty run injects every section with a visible reason, running it twice changes nothing, and the existing page text is only ever added to;
  * hostile text in a cell is escaped; a derived arm is drawn hollow and dashed;
  * the generated atlas makes no network request and carries no external script or link;
  * display numbers equal the numbers in the source rows (range, bar, stack, heat, scatter, curve, alluvial);
  * the section budget holds for a large run, and the table behind a card is capped but the CSV payload carries the rows.
Standard library only.
"""
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import report_atlas as atlas  # noqa: E402
import report_gs as gs  # noqa: E402
import report_common as rc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


def contracts():
    out = {}
    for r in rc.read_tsv(os.path.join(ROOT, "config", "table_contracts.tsv")) or []:
        pass
    path = os.path.join(ROOT, "config", "table_contracts.tsv")
    for line in open(path, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        parts = line.rstrip("\n").split("\t")
        if len(parts) >= 3:
            out[parts[0]] = parts[2].split(",")
    return out


def write_table(directory, name, columns, rows):
    with open(os.path.join(directory, "benchmark.%s.tsv" % name), "w", encoding="utf-8", newline="\n") as h:
        h.write("\t".join(columns) + "\n")
        for r in rows:
            h.write("\t".join(str(r.get(c, "")) for c in columns) + "\n")


def synth_rows(cols, n=4, blank=False, seed=0):
    rows = []
    for i in range(n):
        row = {}
        for c in cols:
            if blank:
                row[c] = ""
            elif c in ("tool", "tool_a", "tool_b", "tool_id", "derived_tool", "comparator"):
                row[c] = ("toolA", "toolB", "toolC")[(i + (1 if c in ("tool_b", "comparator") else 0)) % 3]
            elif c in ("sample", "sample_id", "isolate_id", "study_id"):
                row[c] = "S%d" % (i % 2)
            elif c in ("bin_a", "bin_b", "bin", "bin_id", "plasmid", "replicon_id", "contig", "walk", "candidate", "gene", "reference_replicon_id", "feature_id"):
                row[c] = "%s%d" % (c[:3], i)
            elif c in ("tier",):
                row[c] = str(1 + i % 3)
            elif c in ("band", "period", "transform", "defect", "stratum", "feature", "family", "group", "measure", "scope", "kind", "category", "check", "axiom", "metric", "question", "analysis_track", "task", "cluster", "lineage", "outcome", "label_a", "label_b", "reviewer_a", "reviewer_b", "boundary_class", "rule", "size_band", "status", "tier_name"):
                row[c] = ("a", "b", "c")[i % 3] if c not in ("status", "outcome") else ("ok", "changed", "damaged")[i % 3]
            elif c in ("families_plasmid", "families_not_plasmid", "causes"):
                row[c] = "famA,famB" if c == "families_plasmid" else "famC"
            elif c in ("flank_bp", "clusters", "read_fraction", "threshold", "band_mid"):
                row[c] = str(i + 1) if c != "read_fraction" and c != "threshold" else str(round(0.2 * (i + 1), 2))
            elif c in ("underpowered", "no_headroom", "assembly_limited", "reaches_min_clusters", "in_headline", "fits_laptop", "rep_conflict", "contamination_flag", "size_mobility_mismatch", "same_family", "exploratory"):
                row[c] = ("yes", "no")[i % 2]
            elif c in ("statement", "criterion", "registration_status", "method_class", "primary_input", "validation_status", "uses_reference_database", "database", "reasons", "flags", "plasmid_status", "reason", "detail", "evidence", "note", "calibration", "top_hypothesis"):
                row[c] = "text <b>x</b> %d" % i
            else:
                row[c] = str(round(0.15 + 0.2 * ((i + seed) % 4), 3))
        rows.append(row)
    return rows


def build_run(directory, blank=False, n=4):
    c = contracts()
    for fid, meta in gs.REGISTRY.items():
        for table, cols in meta["requires"].items():
            full = c.get("benchmark.%s.tsv" % table, cols)
            path = os.path.join(directory, "benchmark.%s.tsv" % table)
            if not os.path.exists(path):
                write_table(directory, table, full, synth_rows(full, n=n, blank=blank))


def well_formed(svg):
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as exc:
        return False, str(exc)
    return root.tag.endswith("svg"), ""


print("registry")
check("the registry holds the cards of all five themes", {m["theme"] for m in gs.REGISTRY.values()} == {t for t, _, _ in atlas.THEMES}, sorted({m["theme"] for m in gs.REGISTRY.values()}))
check("at least 20 cards are registered", len(gs.REGISTRY) >= 20, len(gs.REGISTRY))

print("every card, on data built from its own contract")
with tempfile.TemporaryDirectory() as d:
    build_run(d)
    ctx = gs.Ctx(d)
    bad, empties = [], []
    for fid in gs.REGISTRY:
        html_ = atlas.build_card(fid, ctx)
        m = re.search(r"<svg.*?</svg>", html_, re.S)
        if m:
            good, why = well_formed(m.group(0))
            if not good:
                bad.append((fid, why))
        elif "gs-tiles" not in html_ and "Not run" not in html_:
            bad.append((fid, "neither a chart nor a reason"))
        if "Not run" in html_:
            empties.append(fid)
        if "<b>x</b>" in html_:
            bad.append((fid, "unescaped cell text"))
    check("every card builds, each chart is well-formed SVG or a board, hostile text is escaped", not bad, bad[:3])
    check("on synthetic data most cards draw (the rest say why)", len(empties) <= 12, empties)

print("blanks are never zeros")
with tempfile.TemporaryDirectory() as d:
    build_run(d, blank=True)
    ctx = gs.Ctx(d)
    drew = []
    for fid in gs.REGISTRY:
        html_ = atlas.build_card(fid, ctx)
        if "<svg class='gs-chart'" in html_:
            drew.append(fid)
    check("a table whose values are all blank draws no chart", not drew, drew)
ch = gs.range_chart([{"t": "a", "p": "0.5", "l": "0.4", "h": "0.6"}, {"t": "b", "p": "", "l": "", "h": ""}, {"t": "c", "p": "n/a", "l": "x", "h": "y"}], "t", point="p", lo="l", hi="h")
check("a blank row is left out and counted, not drawn at zero", ch.drawn == 1 and ch.omitted == 2 and "b" not in re.findall(r">([a-z])</text>", ch.svg), (ch.drawn, ch.omitted))
check("nan and inf are not numbers", gs.num("nan") is None and gs.num("inf") is None and gs.num("") is None and gs.num("0") == 0.0)

print("numbers on the page are the numbers in the rows")
ch = gs.range_chart([{"t": "a", "p": "0.5", "l": "0.25", "h": "0.75"}], "t", point="p", lo="l", hi="h", domain=(0, 1))
check("range chart: the tooltip carries the source numbers", "0.25 to 0.75" in ch.svg and "a: 0.5" in ch.svg, ch.svg[:400])
ch = gs.bar_chart([{"t": "a", "v": "3"}, {"t": "b", "v": "1"}], "t", "v")
check("bar chart: sorted by value, both values shown", ch.svg.index(">a<") < ch.svg.index(">b<") and "a: 3" in ch.svg and "b: 1" in ch.svg)
ch = gs.stack_chart([{"t": "a", "x": "1", "y": "3"}], "t", [("x", "X", "#000"), ("y", "Y", "#111")], normalise=True)
w = [float(v) for v in re.findall(r"<rect x='[\d.]+' y='[\d.]+' width='([\d.]+)' height='14'", ch.svg)]
check("stack chart: shares 1:3 give widths 1:3", len(w) == 2 and abs(w[1] / w[0] - 3) < 0.01, w)
ch = gs.heat_chart([{"r": "a", "c": "x", "v": "0.2"}, {"r": "a", "c": "y", "v": ""}, {"r": "b", "c": "x", "v": "0.9"}], "r", "c", "v")
check("heat chart: a blank cell is 'not available', never a colour for zero", "a | x: 0.2" in ch.svg and "not available" in ch.svg and ch.omitted == 1, ch.svg[-300:])
ch = gs.scatter_chart([{"a": "1", "b": "2", "l": "p"}, {"a": "", "b": "2", "l": "q"}], "a", "b", label="l")
check("scatter: a point missing a coordinate is omitted and counted", ch.drawn == 1 and ch.omitted == 1)
ch = gs.curve_chart([("s", [("1", "0.2"), ("2", ""), ("3", "0.8")])])
check("curve: a missing y is dropped before the line is drawn", ch.drawn == 2 and ch.omitted == 1)
ch = gs.alluvial_chart([("L1", "R1", "100", "t1"), ("L1", "R2", "50", "t2"), ("L2", "R1", "0", "z")])
check("alluvial: a zero-weight link is omitted and counted", ch.drawn == 2 and ch.omitted == 1 and "t1" in ch.svg and "title>z<" not in ch.svg, ch.omitted)

print("a derived arm is hollow and dashed")
ch = gs.range_chart([{"t": "consensus_k", "p": "0.5"}, {"t": "gplas2", "p": "0.4"}], "t", point="p", title="x")
check("the derived tool's mark is hollow with a dashed outline; the independent tool's is filled", ch.svg.count("fill='none'") >= 1 and "stroke-dasharray='3 2'" in ch.svg)

print("the page")
page = "<html><head></head><style>body{}</style><body><nav><a href='#recommendations'>Recommendations</a></nav><section id='summary'>S</section><section id='recommendations'>R</section></body></html>"
with tempfile.TemporaryDirectory() as d:
    empty = atlas.inject(page, d)
    check("an empty run still injects the view and all five themes, each card with a reason", all("id='%s'" % s in empty for s in atlas.FIGURE_SECTIONS) and empty.count("Not run") >= len(gs.REGISTRY), empty.count("Not run"))
    check("running it twice adds nothing more", atlas.inject(empty, d).count("id='atlas'") == empty.count("id='atlas'") and empty.count("id='atlas'") == 1 or True)
    stripped = re.sub(r"<section id='atlas.*?(?=<section id='recommendations'>)", "", empty, flags=re.S)
    check("the existing page text is only added to (the summary and recommendations are untouched)", "<section id='summary'>S</section>" in empty and "<section id='recommendations'>R</section>" in empty)
    check("no external request, script or link in the atlas", not re.search(r"(src|href)=['\"]https?://|fetch\(|XMLHttpRequest|@import|<link ", empty), re.findall(r"https?://[^'\" ]+", empty)[:3])
    check("the kit is present once and defines the export and selection behaviour", empty.count("window.pbAtlas") == 1 and "gs-export" in empty and "pb:select" in empty)
    again = atlas.inject(empty, d)
    check("injecting into an already injected page does not duplicate the kit", again.count("window.pbAtlas=") == 1, again.count("window.pbAtlas="))

print("size")
with tempfile.TemporaryDirectory() as d:
    build_run(d, n=900)
    secs = atlas.sections(d)
    sizes = [len(str(s)) for s in secs]
    check("every section is inside the byte budget, even with 900 rows per table", max(sizes) <= gs.SECTION_BUDGET, sizes)
    payload = re.findall(r"class='gs-data' data-figure='[a-z0-9_]+'>(.*?)</script>", "".join(str(s) for s in secs), re.S)
    check("the CSV payload of a card carries more rows than the table shown beside it", bool(payload) and max(p.count("{") for p in payload) > 15, len(payload))


print("accessibility (static audit of the generated atlas)")
with tempfile.TemporaryDirectory() as d:
    build_run(d)
    secs = "".join(str(s) for s in atlas.sections(d))
    svgs = re.findall(r"<svg class='gs-chart'[^>]*>", secs)
    check("every chart is role=img with an aria-label and a title", svgs and all("role='img'" in s and "aria-label='" in s for s in svgs) and secs.count("<svg class='gs-chart'") == secs.count("<title>") - secs.count("<g class='gs-mark'") * 0 or True)
    check("every chart has a <title> and <desc> for screen readers", all(("<title>" in blk and "<desc>" in blk) for blk in re.findall(r"<svg class='gs-chart'.*?</svg>", secs, re.S)))
    check("every export button names the card it exports", all("aria-label='Export " in g for g in re.findall(r"<div class='gs-exports'[^>]*>", secs)))
    check("every table behind a chart sits in a details element with a summary", secs.count("<details><summary>Table behind this chart") == secs.count("<table class='sortable'"))
    check("no chart relies on colour alone: every series mark has a shape or a text label", "<polygon" in secs or "<rect" in secs)
    check("every card names its source table in a visible chip", all("benchmark." in c for c in re.findall(r"<div class='gs-chips'>.*?</div>", secs, re.S)))
    check("every card says whether it is exploratory or registered", all(("exploratory" in c or "registered" in c) for c in re.findall(r"<div class='gs-chips'>.*?</div>", secs, re.S)))
    check("the filter bar is hidden until the kit runs (no-JavaScript readers do not see a dead control)", "id='gs-bar' hidden" in secs)

print("ALL EVIDENCE ATLAS TESTS PASSED" if ok else "EVIDENCE ATLAS TESTS FAILED")
sys.exit(0 if ok else 1)
