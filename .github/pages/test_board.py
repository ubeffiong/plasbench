"""Checks for the leaderboard gates, the charts and the reviews. Run by .github/workflows/opbi-site.yml before every build."""
import datetime
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import board  # noqa: E402
import reviews  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f" [{detail}]"))
    if not ok:
        failures.append(label)


COLUMNS = ["rank", "tool", "is_baseline", "ranking_score", "ranking_ci_low", "ranking_ci_high", "ranking_metric", "n_completed", "n_failed",
           "significant_vs_runner_up", "leader_confirmed_strict", "strict_significant_vs_runner_up"]
ROWS = [["1", "good<tool>", "no", "0.90", "0.85", "0.94", "f1", "10", "0", "True", "yes", "True"],
        ["2", "other", "no", "0.60", "0.50", "0.70", "f1", "8", "2", "", "", ""]]
TODAY = datetime.date(2027, 6, 1)
ALL_MET = [("a", True), ("b", True)]
IDS = {"s1", "s2"}

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    folder = root / "docs" / "leaderboard" / "opbi-x"
    folder.mkdir(parents=True)
    header = "\t".join(board.SIGNOFF_COLUMNS)

    def signoff(*cells):
        (root / "docs" / "leaderboard" / "signoffs.tsv").write_text(header + "\n" + ("\t".join(cells) + "\n" if cells else ""), encoding="utf-8")

    def table(rows):
        data = ("\t".join(COLUMNS) + "\n" + "".join("\t".join(r) + "\n" for r in rows)).encode("utf-8")
        (folder / "leaderboard.tsv").write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        (folder / "meta.json").write_text(json.dumps({"panel_id": "opbi-x", "title": "Panel X", "task": "classification", "panel_samples": 10, "computed": "2027-05-01",
                                                      "leaderboard_sha256": sha, "submissions": [{"id": "s1"}, {"id": "s2"}]}), encoding="utf-8")
        return sha

    signoff()
    (folder / "meta.json").unlink(missing_ok=True)
    text, need = board.render(root, ALL_MET, IDS, TODAY)
    check("nothing computed: coming later", "coming later" in text and "<svg" not in text and not need)
    sha = table(ROWS)
    good = ("opbi-x", sha, "Reviewer", "Elsewhere", "yes", "2027-05-01", "2027-05-20", "https://example.org/review")
    text, need = board.render(root, ALL_MET, IDS, TODAY)
    check("computed but unsigned: hidden, and a review is asked for", "<svg" not in text and need == [f"opbi-x {sha}"], need)
    signoff(*good)
    check("a condition still open: hidden", "<svg" not in board.render(root, [("a", True), ("b", False)], IDS, TODAY)[0])
    check("a withdrawn submission: hidden", "withdrawn" in board.render(root, ALL_MET, {"s1"}, TODAY)[0])
    check("inside the 14 days: hidden", "<svg" not in board.render(root, ALL_MET, IDS, datetime.date(2027, 5, 10))[0])
    signoff(*good[:4], "no", *good[5:])
    check("a reviewer with a stake: hidden", "<svg" not in board.render(root, ALL_MET, IDS, TODAY)[0])
    signoff(*good)
    text = board.render(root, ALL_MET, IDS, TODAY)[0]
    check("every gate met: the board and its chart appear, escaped", "<svg" in text and "good&lt;tool&gt;" in text and "good<tool>" not in text)
    check("a separated leader is named, with failures shown", "is separated from the next tool" in text and "Failed (scored zero)" in text and "8/10" in text)
    sha = table([ROWS[0][:-1] + ["False"], ROWS[1]])
    signoff("opbi-x", sha, *good[2:])
    check("not separated under strict scoring: no leader", "No leader" in board.render(root, ALL_MET, IDS, TODAY)[0])
    sha = table([ROWS[0], ["2", "other", "no", "0.6", "0.5", "0.7", "f1", "7", "0", "", "", ""]])
    signoff("opbi-x", sha, *good[2:])
    check("an isolate not counted: hidden", "not every isolate is counted" in board.render(root, ALL_MET, IDS, TODAY)[0])
    with open(folder / "leaderboard.tsv", "a", encoding="utf-8") as handle:
        handle.write("3\thand-added\n")
    check("a table edited by hand: hidden", "not the one that was computed" in board.render(root, ALL_MET, IDS, TODAY)[0])


def issue(**over):
    answers = {"What did you review?": "Evaluation methods", "Rating": "4 - good", "Your review": "<script>x</script> sound", "Your name": "A Person",
               "Affiliation": "_No response_", "Relationship to PlasBench or a benchmarked tool": "none", "Consent": "- [X] I agree"}
    answers.update(over)
    return {"body": "".join(f"### {k}\n\n{v}\n\n" for k, v in answers.items()), "created_at": "2027-01-02T00:00:00Z", "html_url": "https://github.com/o/r/issues/1"}


text = reviews.render([issue()])
check("an approved review is shown, escaped, with its declared interest", "<script>" not in text and "&lt;script&gt;" in text and "Declared interest: none" in text and "4.0 / 5" in text, text[:200])
for label, bad in (("without consent", {"Consent": "- [ ] I agree"}), ("about a tool", {"What did you review?": "My favourite tool"}),
                   ("without a declared interest", {"Relationship to PlasBench or a benchmarked tool": "_No response_"})):
    check(f"a review {label} is not shown", "No expert review" in reviews.render([issue(**bad)]))

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("OPBI BOARD AND REVIEW TESTS PASSED")
