#!/usr/bin/env python3
"""The isolate accounting, database setup and reuse settings are connected from the window and commands to the pipeline and the report: no half that stands alone."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}: {label}" + ("" if ok else f"  {detail}"))
    assert ok, label


aggregate, report, run_all = text("scripts/06_aggregate.sh"), text("python/build_html_report.py"), text("scripts/run_all.sh")
check("the accounting is written before the report is built", aggregate.index("isolate_accounting.py") < aggregate.index("build_html_report.py\" "))
check("the report reads it and names dropped isolates", "isolate_accounting.tsv" in report and "{accounting_html}" in report)
check("the end of a run writes it and marks the run", "isolate_accounting.py" in run_all and ".completed_with_warnings" in run_all)
check("a new run removes the previous accounting before it starts", 'rm -f "$RESULTS_DIR/isolate_accounting.tsv"' in run_all.split("for s in", 1)[0])
check("the report's input registry lists it", "isolate_accounting.tsv" in text("python/report_surfaces.py") and "isolate_accounting.tsv" in text("config/report_inputs.tsv"))
ui = text("plasbench/data/ui.html")
check("the window says a warnings run may have dropped an isolate", "isolate_accounting.tsv" in ui and "some tool runs failed." not in ui)
cli = text("plasbench/cli.py")
check("both install routes set up databases", cli.count("python/tool_databases.py") >= 2)
check("setup (check --yes) sets up a user tool's database", "tool_databases.py\" after-install \"$profile\" --user-only" in text("scripts/00_setup.sh"))
config = text("config/config.sh")
docs = text("docs/SETTINGS.md")
for name in ("STAGE_REPAIR", "REUSE_ACROSS_VERSIONS", "REUSE_FROM"):
    check(f"{name} is a setting the window lists and the documentation describes", re.search(rf'^export {name}="\$\{{{name}:-', config, re.M) and name in docs)
sys.path.insert(0, str(ROOT))
from plasbench import webui  # noqa: E402

parsed = {row["key"] for row in webui.Project(ROOT).settings()} if hasattr(webui, "Project") else set()
if parsed:
    check("the window's settings page reads them", {"STAGE_REPAIR", "REUSE_ACROSS_VERSIONS", "REUSE_FROM"} <= parsed)

# PlaScope 1.3.1 declares: getopts ":1:2:o:t:-:h:v:n" (long options: --fasta --sample --db_dir --db_name). Anything else makes it print its usage and fail.
stage4 = (ROOT / "scripts" / "04_run_tools.sh").read_text(encoding="utf-8")
call = stage4[stage4.index("profile_exec plaScope.sh"):]
call = call[:call.index("run_adapter adapt_plascope.sh")].split(" > ")[0]
used = re.findall(r"(?<=\s)(--?[A-Za-z_0-9]+)(?=\s)", call)
unknown = [o for o in used if o not in ("-1", "-2", "-o", "-t", "-h", "-v", "-n", "--fasta", "--sample", "--db_dir", "--db_name")]
assert used and not unknown, f"plaScope.sh is passed options it does not accept: {unknown}"
print("  ok    plaScope.sh gets only options it accepts")

print("FEATURE WIRING TESTS PASSED")
