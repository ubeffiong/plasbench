"""Checks for the automated parts of the OPBI page. Run by .github/workflows/opbi-site.yml before every build: python .github/pages/test_status.py"""
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
failures = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f" [{detail}]"))
    if not ok:
        failures.append(label)


def stops(label, action):
    try:
        action()
    except status.StatusError:
        check(label, True)
    else:
        check(label, False, "no error")


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    (work / "docs" / "initiative").mkdir(parents=True)

    def write(path, text):
        (work / path).write_text(text, encoding="utf-8")

    write("docs/FEATURE_FREEZE.md", "# F\n\n**In force** now.\n\n## Exit conditions\n\n- [x] One is\n  done\n- [ ] Two\n- [X] Three\n\n## Other\n\n- [ ] not a condition\n")
    got = status.conditions(work)
    check("ticked boxes are met, wrapped lines are joined, later sections are ignored", got == [("One is done", True), ("Two", False), ("Three", True)], got)
    check("freeze in force is read", status.freeze_in_force(work) is True)
    ring = status.ring(got)
    check("the ring counts what is ticked", "2 / 3" in ring and ring.count("<path") == 3 and ring.count("stroke-dasharray") == 1, ring[:200])
    write("docs/FEATURE_FREEZE.md", "# F\n\n**Lifted on a date.**\n")
    check("a lifted freeze is read", status.freeze_in_force(work) is False)
    stops("no check boxes stops the build", lambda: status.conditions(work))
    stops("a missing file stops the build", lambda: status.comparison_claim(work))

    header = "\t".join(status.METRIC_COLUMNS)
    write("docs/initiative/metrics.tsv", header + "\neasy\tEasy\tDemo\t80%\t\t\t\n")
    check("an empty value is 'not yet measured'", "not yet measured" in status.metric_block(status.metrics(work)))
    for label, row in (("a value without a date stops the build", "easy\tEasy\tDemo\t80%\t70%\t\thttps://x.example/e"),
                       ("a value without evidence stops the build", "easy\tEasy\tDemo\t80%\t70%\t2027-01-01\t"),
                       ("a row with missing cells stops the build", "easy\tEasy\tDemo\t80%")):
        write("docs/initiative/metrics.tsv", header + "\n" + row + "\n")
        stops(label, lambda: status.metrics(work))

row = {"tool_id": "<script>alert(1)</script>", "tool_version": "1", "panel_id": "p", "panel_release": "1.0.0", "samples": "5 of 5", "added": "2027-01-01", "submission_id": "s"}
block = status.submission_block([row], 1, "owner/repo")
check("text from a submission is escaped", "<script>" not in block and "&lt;script&gt;" in block, block)
check("accepted and left-out folders are counted", "<strong>1</strong> accepted" in block and "1 folder(s) are not listed" in block)
check("no submission is said plainly", "No submission has been accepted yet" in status.submission_block([], 0, "owner/repo"))
stops("a missing region stops the build", lambda: status.fill("<p></p>", {"ring": "x"}))
stops("an unfilled region stops the build", lambda: status.fill("<!--auto:ring--><!--/auto:ring--><!--auto:new--><!--/auto:new-->", {"ring": "x"}))

# the real repository and the real template, with an empty submissions repository
with tempfile.TemporaryDirectory() as tmp:
    empty = Path(tmp) / "subs"
    (empty / "submissions").mkdir(parents=True)
    (empty / "WITHDRAWN.tsv").write_text("submission_id\tdate\treason\n", encoding="utf-8")
    page = status.landing(ROOT, Path(__file__).with_name("index.html").read_text(encoding="utf-8"), empty, "owner/repo")
    items = status.conditions(ROOT)
    check("the real page builds and shows the repository's count", f"{sum(m for _, m in items)} / {len(items)}" in page and "No submission has been accepted yet" in page)
    shutil.rmtree(empty / "submissions")
    stops("an unreadable submissions repository stops the build instead of showing zero", lambda: status.submissions(ROOT, empty))

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("OPBI PAGE STATUS TESTS PASSED")
