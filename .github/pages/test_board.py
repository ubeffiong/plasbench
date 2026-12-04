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
RENDER = board.render
board.render = lambda root, items, ids, today, allowed=frozenset(IDS): RENDER(root, items, ids, today, allowed)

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
    return {"user": {"login": "a-person", "type": "User"}, "body": "".join(f"### {k}\n\n{v}\n\n" for k, v in answers.items()), "created_at": "2027-01-02T00:00:00Z", "html_url": "https://github.com/o/r/issues/1"}


text = reviews.render([issue()])
check("an approved review is shown, escaped, with its declared interest", "<script>" not in text and "&lt;script&gt;" in text and "Declared interest: none" in text and "4.0 / 5" in text, text[:200])
check("the reviewer's GitHub account is shown", "@a-person" in text)
for who in ({}, {"login": "robot", "type": "Bot"}):
    check(f"a review without a person's account is not shown {who}", "No expert review" in reviews.render([dict(issue(), user=who)]))
for label, bad in (("without consent", {"Consent": "- [ ] I agree"}), ("about a tool", {"What did you review?": "My favourite tool"}),
                   ("without a declared interest", {"Relationship to PlasBench or a benchmarked tool": "_No response_"})):
    check(f"a review {label} is not shown", "No expert review" in reviews.render([issue(**bad)]))

import csv, io, random  # noqa: E402
import dashboards  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory() as tmp:
    sheet = [x for x in (ROOT / "cohorts" / "proposed-independent-v1.tsv").read_text(encoding="utf-8").splitlines() if not x.startswith("#")]
    ids = [r["sample_id"] for r in csv.DictReader(sheet, delimiter=chr(9))]
    sub = Path(tmp) / "subs" / "submissions" / "opbi-independent-classification" / "1.0.0" / "s1"
    sub.mkdir(parents=True)
    rng, results = random.Random(1), []
    for n, sample in enumerate(ids):
        if n % 11 == 0:
            results.append({"sample_id": sample, "status": "failed", "reason": "<b>out of memory</b>", "outputs": []})
            continue
        (sub / "m").mkdir(exist_ok=True)
        figures = [rng.randint(40, 400), rng.randint(2000000, 5000000), rng.randint(1, 30), rng.randint(5000, 300000)]
        names_row = ["runtime_seconds", "peak_rss_kb", "predicted_records", "predicted_bp"]
        (sub / "m" / f"{n}.tsv").write_text(chr(9).join(names_row) + chr(10) + chr(9).join(map(str, figures)) + chr(10), encoding="utf-8")
        results.append({"sample_id": sample, "status": "completed", "outputs": [{"role": "run_metrics", "path": f"m/{n}.tsv"}]})
    (sub / "submission.json").write_text(json.dumps({"submission_id": "s1", "tool": {"version": "1", "source": "release:v1"}, "results": results, "license": "CC0-1.0"}), encoding="utf-8")
    rows = [{"tool_id": "sampletool", "tool_version": "1", "panel_id": "opbi-independent-classification", "panel_release": "1.0.0", "folder": "submissions/opbi-independent-classification/1.0.0/s1",
             "added": "2027-01-01", "submission_id": "s1"}]
    check("without the submitter's consent there is no tool page", dashboards.build(ROOT, Path(tmp) / "subs", rows, [("a", False)], Path(tmp) / "none") == {})
    names = dashboards.build(ROOT, Path(tmp) / "subs", rows, [("a", False)], Path(tmp) / "site", allowed={"s1"})
    page = (Path(tmp) / "site" / "tools" / names["sampletool"]).read_text(encoding="utf-8")
    check("a tool page shows coverage, reasons, species, run time and provenance", all(x in page for x in ("Every isolate", "Why isolates have no result", "Completion by species", "Run time per isolate", "Immutable source")), page[:200])
    check("a submitter's text is escaped on the tool page", "<b>out of memory" not in page and "&lt;b&gt;out of memory" in page)
    check("no accuracy before the gates are met", "Accuracy is not shown yet" in page and "Precision against recall" not in page)
    check("one square for every panel isolate", page.count("data-iso=") == len(ids), (page.count("data-iso="), len(ids)))
    if len(sys.argv) > 1:
        import shutil
        shutil.copytree(Path(tmp) / "site", sys.argv[1], dirs_exist_ok=True)

import visuals  # noqa: E402

species = {"i1": "Escherichia coli", "i2": "Klebsiella pneumoniae"}
per = [{"tool": t, "sample": s, "f1": v, "precision": v, "recall": v} for t, s, v in (("a", "i1", "0.9"), ("a", "i2", "0.8"), ("b", "i1", "0.6"))]
grid = visuals.matrix("classification", per, species, ["i1", "i2"])
check("the matrix has a column per species and counts a missing result as zero", "Klebsiella pneumoniae" in grid and "0.300" in grid and "not a ranking claim" in grid, grid[:200])
positions = [{"sample": "i1", "tool": "a", "plasmid": "p</script>", "length": "1000", "intervals": "0-400;600-900"},
             {"sample": "i1", "tool": "b", "plasmid": "bad", "length": "100", "intervals": "0-900"}]
drawn = visuals.maps(positions, species, "a")
check("the maps carry the positions, ignore impossible ones, and cannot break out of their script", "[[0, 400], [600, 900]]" in drawn and "p</script>" not in drawn and '"bad"' not in drawn, drawn[:300])
check("no positions, no map", visuals.maps([], species) == "")

import explorer  # noqa: E402
sys.path.insert(0, str(ROOT / "python"))
import opbi_consent  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "docs" / "leaderboard").mkdir(parents=True)

    def consent(*rows):
        (root / "docs" / "leaderboard" / "consents.tsv").write_text(chr(9).join(opbi_consent.COLUMNS) + chr(10) + "".join(chr(9).join(r) + chr(10) for r in rows), encoding="utf-8")

    rows = [{"submission_id": "s1", "folder": "submissions/p/1.0.0/s1"}]

    def issue_by(login, display="yes", state="open", confirmed="- [X] I confirm", updated="2027-01-02", kind="User"):
        answers = {"Submission ID": "s1", "Display on OPBI dashboards and leaderboards": display, "Contact me about use in a paper": "no", "Confirmation": confirmed}
        return {"user": {"login": login, "type": kind}, "state": state, "updated_at": updated, "html_url": "https://github.com/o/r/issues/2",
                "body": "".join(f"### {k}" + chr(10) + chr(10) + v + chr(10) + chr(10) for k, v in answers.items())}

    def shown(*issues):
        return opbi_consent.resolve(root, rows, root, list(issues), lambda folder: "Submitter")["display"]

    consent()
    check("no record means no consent", shown() == set())
    check("the submitter's own open issue gives consent", shown(issue_by("submitter")) == {"s1"})
    for label, bad in (("somebody else", issue_by("stranger")), ("a closed issue (withdrawn)", issue_by("submitter", state="closed")),
                       ("an unconfirmed one", issue_by("submitter", confirmed="- [ ] I confirm")), ("a bot", issue_by("submitter", kind="Bot"))):
        check(f"{label} gives no consent", shown(bad) == set())
    check("the latest answer wins", shown(issue_by("submitter"), issue_by("submitter", display="no", updated="2027-02-01")) == set())
    consent(("s1", "yes", "no", "Curator", "2027-01-01", "https://example.org/x"))
    check("the curator cannot consent for a GitHub submitter", shown() == set())
    consent(("s1", "no", "no", "", "", ""))
    check("a recorded withdrawal still counts", shown(issue_by("submitter")) == set())
    (root / "origins").mkdir()
    (root / "origins" / "s1.json").write_text("{}", encoding="utf-8")
    consent(("s1", "yes", "no", "A Person", "2027-01-01", "https://example.org/permission"))
    check("a submission the curator added takes its consent from the record", shown() == {"s1"})
    consent(("s1", "yes", "no", "", "2027-01-01", ""))
    try:
        shown()
    except opbi_consent.ConsentError:
        check("a consent without who and where stops the build", True)
    else:
        check("a consent without who and where stops the build", False)
    signoff_root = root / "docs" / "leaderboard"
    (signoff_root / "signoffs.tsv").write_text(chr(9).join(board.SIGNOFF_COLUMNS) + chr(10), encoding="utf-8")
    (signoff_root / "p").mkdir()
    (signoff_root / "p" / "leaderboard.tsv").write_bytes(b"tool")
    (signoff_root / "p" / "meta.json").write_text(json.dumps({"panel_id": "p", "title": "P", "panel_samples": 0, "leaderboard_sha256": hashlib.sha256(b"tool").hexdigest(), "submissions": [{"id": "s9"}]}), encoding="utf-8")
    text = RENDER(root, [("a", True)], {"s9"}, TODAY, set())[0]
    check("a board holding a submission without consent is hidden", "has not consented" in text, text[:300])

payload = explorer.data([{"sample": "i1", "tool": "a", "plasmid": "p</script>", "length": "1000", "intervals": "0-960"},
                         {"sample": "i1", "tool": "b", "plasmid": "p</script>", "length": "1000", "intervals": ""}], {"i1": "Escherichia coli"})
html_page = explorer.page("Panel", payload, "")
check("the explorer holds the three levels and cannot be broken out of", payload["plasmids"][0]["share"] == {"a": 0.96, "b": 0.0} and "By species" in html_page
      and "One isolate, plasmid by plasmid" in html_page and "p</script>" not in html_page)
if len(sys.argv) > 2:
    import random
    rng, rows = random.Random(5), []
    species = {f"iso{i}": ("Escherichia coli", "Klebsiella pneumoniae", "Salmonella enterica")[i % 3] for i in range(60)}
    for sample in species:
        for k in range(rng.randint(1, 4)):
            length = int(10 ** rng.uniform(3.2, 5.4))
            for tool, share in (("tool_a", .8), ("tool_b", .55)):
                end = int(length * min(1, max(0, rng.gauss(share, .3))))
                rows.append({"sample": sample, "tool": tool, "plasmid": f"sample_p{k}", "length": str(length), "intervals": f"0-{end}" if end else ""})
    Path(sys.argv[2]).write_text(explorer.page("SAMPLE ONLY, invented numbers", explorer.data(rows, species), dashboards.CSS), encoding="utf-8")

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("OPBI BOARD AND REVIEW TESTS PASSED")
