#!/usr/bin/env python3
"""A configuration id beside each tool name: same configuration, same id; a different version or database, a different id; inputs never count."""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "test"))
import tool_configuration as tcf  # noqa: E402
import test_prior_work_analyses as fixture  # noqa: E402

FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


FP = "plasbench_fingerprint=1\ntool=mob_recon\nplasbench=0.5.8\nadapter=aa\nexecutable=x 1\ndatabase=mob|2023|abc\nparams=MOB_RECON_X=1;\ncontigs={c}\noutfile=none\nreads={r};\n"
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    for sample, contigs, reads, db in (("s1", "c1", "r1", "abc"), ("s2", "c2", "r2", "abc"), ("s3", "c3", "r3", "zzz")):
        (tmp / sample).mkdir()
        (tmp / sample / ".mob_recon.complete").write_text(FP.format(c=contigs, r=reads).replace("abc", db) if db != "abc" else FP.format(c=contigs, r=reads), encoding="utf-8")
    same = tcf.configuration_id(str(tmp), "mob_recon", ["s1", "s2"])
    check("two isolates with different inputs but one configuration share one id", len(same) == 10 and same != tcf.NOT_RECORDED, same)
    check("the order of isolates does not matter", tcf.configuration_id(str(tmp), "mob_recon", ["s2", "s1"]) == same)
    check("a different database record makes a mixed configuration", tcf.configuration_id(str(tmp), "mob_recon", ["s1", "s3"]) == "mixed (2)")
    check("a tool with no fingerprint is 'not recorded'", tcf.configuration_id(str(tmp), "platon", ["s1"]) == tcf.NOT_RECORDED)
    check("the label puts the id beside the name, and leaves the name bare when nothing is recorded", tcf.label("mob_recon", same) == f"mob_recon [{same}]" and tcf.label("platon", tcf.NOT_RECORDED) == "platon")

with tempfile.TemporaryDirectory() as tmp:
    results, _ = fixture.make_run(Path(tmp))
    for tool in ("mob_recon", "plasbin_flow"):
        for sample in {r["sample"] for r in fixture.read(results / "scores.tsv")}:
            (results / sample).mkdir(exist_ok=True)
            (results / sample / f".{tool}.complete").write_text(FP.replace("mob_recon", tool).format(c=sample, r=sample), encoding="utf-8")
    fixture.run("aggregate_results.py", "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv", "--sample-sheet", results / "samples.tsv",
                "--truth-provenance", results / "benchmark.truth_provenance.tsv", "--out-prefix", results / "benchmark")
    rows = {r["tool"]: r for r in fixture.read(results / "benchmark.leaderboard.tsv")}
    check("the leaderboard has a configuration_id column and the two tools differ", rows["mob_recon"]["configuration_id"] and rows["mob_recon"]["configuration_id"] != rows["plasbin_flow"]["configuration_id"], rows["mob_recon"].get("configuration_id"))
    core = fixture.read(results / "benchmark.leaderboard.core.tsv")
    check("it is in the core table", "configuration_id" in core[0])
    markdown = (results / "benchmark.leaderboard.md").read_text(encoding="utf-8")
    check("the markdown leaderboard prints it beside the tool name", f"mob_recon [{rows['mob_recon']['configuration_id']}]" in markdown)

if FAILURES:
    print("TOOL CONFIGURATION TESTS FAILED")
    sys.exit(1)
print("ALL TOOL CONFIGURATION TESTS PASSED")
