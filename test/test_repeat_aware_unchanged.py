#!/usr/bin/env python3
"""The repeat-aware module changes nothing that already exists.

The same constructed run is built twice. In the first the existing stage 6 jobs run alone; in the second repeat_aware.py runs
first and again last, and the report is rebuilt. Every file the first run wrote must be byte-identical in the second (the report
page excepted: it gains a section, and its remaining text is compared with that section removed), and every file only the second
run wrote must be a documented repeat-aware table.
"""
import hashlib
from collections import Counter
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_is_report as base  # noqa: E402

ROOT = base.ROOT
sys.path.insert(0, str(ROOT / "python"))
import repeat_aware as ra  # noqa: E402

check, script = base.check, base.script


def existing(results, data, sheet):
    prefix = results / "benchmark"
    script("is_truth.py", "--data-dir", data, "--samples", sheet, "--scores", results / "scores.tsv", "--out-prefix", prefix)
    script("is_census.py", "--samples", sheet, "--data-dir", data, "--out-prefix", str(prefix) + ".is_census")
    for name in ("is_retention.py", "is_context.py"):
        script(name, "--results-dir", results, "--data-dir", data, "--samples", sheet, "--scores", results / "scores.tsv",
               "--tool-status", results / "tool_status.tsv", "--out-prefix", prefix)


def aware(results, data, sheet):
    script("repeat_aware.py", "all", "--results-dir", results, "--data-dir", data, "--samples", sheet, "--scores", results / "scores.tsv",
           "--tool-status", results / "tool_status.tsv", "--out-prefix", results / "benchmark")


def report(results, out):
    script("build_html_report.py", "--project-root", ROOT, "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv",
           "--leaderboard", results / "leaderboard.tsv", "--is-results-prefix", results / "benchmark", "--allow-input-mismatch", "--out", out)
    return out.read_text(encoding="utf-8")


CLOCK = re.compile(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")      # the one thing that legitimately differs between two runs: when they ran


def snapshot(folder):
    return {str(p.relative_to(folder)).replace("\\", "/"): hashlib.sha256(CLOCK.sub(b"TIME", p.read_bytes())).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()}


def prepare(folder):
    (folder).mkdir()
    results, data = base.build(folder)
    for sample in sorted(p.name for p in data.iterdir()):
        for tool, done in (("keeper", 1), ("breaker", 0), ("flaky", 1)):
            base.table(results / sample / f"{tool}.per_plasmid.tsv", ["sample", "tool", "analysis_track", "sequence_id", "length", "covered_bp", "completeness", "recovered"],
                       [[sample, tool, "short_read", "p", 30000, 30000 * done, float(done), done]])
    return results, data, folder / "sheet.tsv"


def strip(page, root):
    page = re.sub(r"<section id='repeat-aware'>.*?</section>", "", page, flags=re.S)
    page = re.sub(r"<a href='#repeat-aware'>[^<]*</a>", "", page)
    page = CLOCK.sub(b"TIME", page.encode()).decode()
    return page.replace(str(root), "ROOT").replace(str(root).replace("\\", "/"), "ROOT")


with tempfile.TemporaryDirectory() as temporary:
    top = Path(temporary)
    work = top / "run"                              # the same path both times: a table that records its own folder must not differ
    ra_results, ra_data, ra_sheet = prepare(work)
    existing(ra_results, ra_data, ra_sheet)
    plain_page = report(ra_results, work / "report.html")
    plain = snapshot(work)
    shutil.rmtree(work)

    results, data, sheet = prepare(work)
    aware(results, data, sheet)                     # first: nothing it writes may feed the existing jobs
    existing(results, data, sheet)
    aware(results, data, sheet)                     # and last, as stage 6 runs it
    aware_page = report(results, work / "report.html")
    after = snapshot(work)

    new_names = {"benchmark.%s.tsv" % n for n in ra.SUFFIXES}
    changed = sorted(f for f, h in plain.items() if f != "report.html" and after.get(f) != h)
    check("every file the existing jobs wrote is byte-identical", not changed, changed[:8])
    check("the run really wrote existing tables (the proof is not vacuous)", sum(f.startswith("results/benchmark.") for f in plain) >= 15, sorted(plain)[:5])
    extra = sorted(f for f in after if f not in plain and f != "report.html")
    check("the only new files are the documented repeat-aware tables", all(Path(f).name in new_names for f in extra), [f for f in extra if Path(f).name not in new_names])
    check("the repeat-aware tables were written", any(Path(f).name == "benchmark.is_copy_recovery.tsv" for f in extra), extra[:6])
    check("scores.tsv and the leaderboard are untouched", all(after[f] == plain[f] for f in ("results/scores.tsv", "results/leaderboard.tsv")))
    def lines(page):
        """The page as comparable lines: numbers masked (section, table and file counts rise by what was added) and the repeat-aware lines dropped."""
        out = Counter()
        # the Evidence atlas draws the repeat-aware tables as cards when they exist and says "Not run" when they do not, so its sections are set aside like the repeat-aware lines
        page = re.sub(r"<section id='atlas[^']*'.*?</section>", "", page, flags=re.S)
        for line in strip(page, work).replace("><", ">\n<").split("\n"):
            if any(k in line.lower() for k in ("repeat", "rpt-chip", "is_copy", "arg_mge", "arg_recovery", "is_region", "tracked artifacts", "class='file'", "rpt-card-body", " kb ", " b ")) or re.fullmatch(r"</?\w+>", line):
                continue            # the file explorer lists the new files; a bare tag only closes a dropped line
            out[re.sub(r"\d+", "#", line)] += 1
        return out
    plain_lines, aware_lines = lines(plain_page), lines(aware_page)
    check("the report outside the repeat-aware section is unchanged", plain_lines == aware_lines,
          (list((plain_lines - aware_lines).items())[:4], list((aware_lines - plain_lines).items())[:4]))
    again = snapshot(work)
    aware(results, data, sheet)
    check("running it again changes nothing (idempotent)", snapshot(work) == again)

if base.failures:
    sys.exit(1)
print("ALL REPEAT-AWARE UNCHANGED TESTS PASSED")
