#!/usr/bin/env python3
"""Chart marks are linked to the rows behind them, so the command bar can dim the marks of the rows it hides.

Checked for every primitive that draws one mark per row (range, bar, stack, heat, scatter):
  * a mark's data-row is the position of its row in the rows behind the card, and the mark names that row (its data-key or its title);
  * the link follows the row, not the position: reversing the input moves the indices and the marks still name their own rows;
  * a row the chart left out (no value) has no mark, and a row in the table that is not drawn is simply not linked;
  * when the card's rows are other objects than the chart's, or are cut by the cap, the attribute is removed, never left pointing at another row;
  * a curve or a legend has no data-row, and the card says how many marks are linked (data-linked);
  * the output is the same bytes twice (no address or order of a dict reaches it).
Standard library only.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import report_gs as gs  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


def rows_of(html):
    m = re.search(r"<script type='application/json' class='gs-data'[^>]*>(.*?)</script>", html, re.S)
    return json.loads(m.group(1).replace("<\\/", "</")) if m else []


def marks(html, attr="data-key"):
    """[(row index, the mark's key)] for every element that carries data-row."""
    out = []
    for m in re.finditer(r"<(?:g|text)\b([^>]*)>", html):
        a = m.group(1)
        r = re.search(r"data-row='(\d+)'", a)
        if r:
            k = re.search(attr + r"='([^']*)'", a)
            out.append((int(r.group(1)), k.group(1) if k else None))
    return out


DATA = [{"name": "alpha", "v": "0.2", "lo": "0.1", "hi": "0.3", "g": "a", "w": "0.5"},
        {"name": "bravo", "v": "0.9", "lo": "0.8", "hi": "0.95", "g": "b", "w": "0.1"},
        {"name": "empty", "v": "", "lo": "", "hi": "", "g": "a", "w": ""},
        {"name": "delta", "v": "0.5", "lo": "0.4", "hi": "0.6", "g": "b", "w": "0.7"}]
COLS = ["name", "v", "lo", "hi", "g", "w"]

BUILDERS = {
    "range": lambda rows: gs.range_chart(rows, "name", point="v", lo="lo", hi="hi"),
    "bar": lambda rows: gs.bar_chart(rows, "name", "v"),
    "stack": lambda rows: gs.stack_chart(rows, "name", [("v", "v", "#1b9e77"), ("w", "w", "#d95f02")]),
    "scatter": lambda rows: gs.scatter_chart(rows, "v", "w", label="name", group="g"),
}

print("each mark names its own row")
for kind, build in BUILDERS.items():
    rows = [dict(r) for r in DATA]
    html = gs.card("f_" + kind, kind, build(rows), ["x"], COLS, source_rows=rows)
    table = rows_of(html)
    pairs = marks(html)
    named = [(i, k) for i, k in pairs if k]
    check(f"{kind}: marks are linked", len(pairs) > 0 and f"data-linked='{len(pairs)}'" in html, (len(pairs), re.findall(r"data-linked='\d+'", html)))
    check(f"{kind}: every data-row is a position in the table behind the card", all(0 <= i < len(table) for i, _ in pairs), pairs)
    if named:
        check(f"{kind}: the mark names the row it points at", all(table[i]["name"] == k for i, k in named), named)
    check(f"{kind}: the row with no value has no mark", 2 not in {i for i, _ in pairs}, pairs)
    rev = [dict(r) for r in reversed(DATA)]
    html2 = gs.card("f_" + kind, kind, build(rev), ["x"], COLS, source_rows=rev)
    table2 = rows_of(html2)
    named2 = [(i, k) for i, k in marks(html2) if k]
    check(f"{kind}: reversing the input moves the indices and the marks still name their rows", all(table2[i]["name"] == k for i, k in named2) and (not named or {k for _, k in named} == {k for _, k in named2}), named2)
    again = [dict(r) for r in DATA]
    check(f"{kind}: the same bytes twice, from fresh objects", html == gs.card("f_" + kind, kind, build(again), ["x"], COLS, source_rows=again))

print("the heat matrix links its cells")
hrows = [{"a": "r1", "b": "c1", "z": "1"}, {"a": "r1", "b": "c2", "z": "2"}, {"a": "r2", "b": "c1", "z": ""}]
html = gs.card("f_heat", "heat", gs.heat_chart(hrows, "a", "b", "z"), ["x"], ["a", "b", "z"], source_rows=hrows)
table = rows_of(html)
pairs = marks(html)
check("heat: each drawn cell points at its own row", pairs and all(0 <= i < len(table) for i, _ in pairs) and {table[i]["a"] + "|" + table[i]["b"] for i, _ in pairs} <= {"r1|c1", "r1|c2", "r2|c1"}, pairs)
check("heat: the key of the mark is the row and column of the row it points at", all(k == table[i]["a"] + "|" + table[i]["b"] for i, k in marks(html) if k), marks(html))

print("a link is removed rather than left pointing at another row")
rows = [dict(r) for r in DATA]
copy = [dict(r) for r in DATA]                      # other objects with the same values: identity is the link, so nothing is linked
html = gs.card("f_copy", "copy", gs.bar_chart(rows, "name", "v"), ["x"], COLS, source_rows=copy)
check("rows that are copies are not linked", marks(html) == [] and "data-linked='0'" in html, marks(html))
sub = [rows[1], rows[3]]                            # the card's table holds only two of the rows that were drawn
html = gs.card("f_sub", "sub", gs.bar_chart(rows, "name", "v"), ["x"], COLS, source_rows=sub)
table = rows_of(html)
named = [(i, k) for i, k in marks(html) if k]
check("a subset links only the rows it holds, at their new positions", named and all(table[i]["name"] == k for i, k in named) and {k for _, k in named} == {"bravo", "delta"}, named)
many = [{"name": "n%d" % i, "v": str(i % 7), "w": str(i % 5)} for i in range(60)]
cut = gs.card("f_cut", "cut", gs.scatter_chart(many, "v", "w", label="name"), ["x"], ["name", "v", "w"], source_rows=many)
check("every linked mark of a long table points inside it", all(i < len(rows_of(cut)) for i, _ in marks(cut)) and marks(cut), marks(cut)[:3])

print("a curve has nothing to link and says so")
curve = gs.curve_chart([("s", [(0.0, 0.0), (1.0, 1.0)])], "c", diagonal=True)
html = gs.card("f_curve", "curve", curve, ["x"], ["x", "y"], source_rows=[{"x": "0", "y": "0"}])
check("no data-row on a curve, and the card counts zero linked marks", marks(html) == [] and "data-linked='0'" in html, marks(html))

print("a chart that is not run has no link")
html = gs.card("f_none", "none", gs.empty_chart("nothing"), ["x"], COLS, source_rows=[])
check("an empty chart is a not-run card with data-linked 0", "data-linked='0'" in html and "data-row" not in html, html[:200])

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
