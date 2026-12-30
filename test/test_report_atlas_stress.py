#!/usr/bin/env python3
"""The Evidence atlas on a cohort of 1,800 isolates: every table has 1,800 rows with a distinct isolate in each.

  * the build finishes in a stated time and every section stays inside the byte budget (what the chart cannot hold is thinned; the CSV payload carries the rows);
  * the whole atlas stays below a stated size, so the report does not grow without bound with the cohort;
  * the isolate count on the page is the real one (1,800), not the number of rows drawn;
  * no card fails: a card that cannot draw says why instead of raising.
Standard library only.
"""
import os
import re
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, os.path.join(ROOT, "test"))
import report_atlas as atlas  # noqa: E402
import report_gs as gs  # noqa: E402
from atlas_fixture import build_run  # noqa: E402

ISOLATES = 1800
MAX_SECONDS = 180
MAX_ATLAS_BYTES = 3_000_000
ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


def distinct_isolates(directory):
    for name in os.listdir(directory):
        if not name.endswith(".tsv"):
            continue
        path = os.path.join(directory, name)
        with open(path, encoding="utf-8", newline="") as handle:
            lines = handle.read().split("\n")
        header = lines[0].split("\t")
        cols = [i for i, c in enumerate(header) if c in ("sample", "sample_id", "isolate_id")]
        if not cols:
            continue
        out = [lines[0]]
        for n, line in enumerate(lines[1:]):
            if not line:
                continue
            parts = line.split("\t")
            for i in cols:
                parts[i] = "iso%04d" % n
            out.append("\t".join(parts))
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write("\n".join(out) + "\n")


with tempfile.TemporaryDirectory() as d:
    build_run(d, n=ISOLATES)
    distinct_isolates(d)
    start = time.time()
    secs = atlas.sections(d)
    took = time.time() - start
    sizes = [len(str(s)) for s in secs]
    text = "".join(str(s) for s in secs)
    check("a 1,800-isolate atlas is built in under %d s (took %.1f s)" % (MAX_SECONDS, took), took < MAX_SECONDS, took)
    check("every section is inside the byte budget", max(sizes) <= gs.SECTION_BUDGET, sizes)
    check("the whole atlas is under %.1f MB (is %.2f MB)" % (MAX_ATLAS_BYTES / 1e6, len(text) / 1e6), len(text) <= MAX_ATLAS_BYTES, len(text))
    check("the page states the real isolate count", re.search(r"<div class='gs-kpi-?v?[^>]*>%d<|>%d<" % (ISOLATES, ISOLATES), text) is not None, re.findall(r"isolates[^<]{0,40}", text)[:2])
    failed = text.count("could not be drawn")
    check("no card failed to draw", failed == 0, failed)
    payload = re.findall(r"class='gs-data' data-figure='[a-z0-9_]+' data-total='(\d+)'>(.*?)</script>", text, re.S)
    check("every card states how many rows its table has", len(payload) >= 20, len(payload))
    big = [(int(n), body.count("{")) for n, body in payload if int(n) >= ISOLATES]
    check("a card with 1,800 rows says so and its CSV holds the stated, capped number", bool(big) and all(n == ISOLATES and 0 < k < n for n, k in big), big[:4])
    check("a capped card tells the reader the whole table is in the results folder", text.count("the whole table is in the results folder") >= len(big), len(big))

print()
print("ALL ATLAS STRESS TESTS PASSED" if ok else "ATLAS STRESS TESTS FAILED")
sys.exit(0 if ok else 1)
