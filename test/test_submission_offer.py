#!/usr/bin/env python3
"""The invitation to submit (python/submission_offer.py): it sends nothing, states data protection, picks the route by GitHub sign-in, and matches a run to panels."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))
import benchmark_panels  # noqa: E402
import submission_offer as so  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f" [{detail}]"))
    if not ok:
        failures.append(label)


rows, _columns = benchmark_panels.read_tsv(ROOT / "cohorts" / "proposed-independent-v1.tsv")
ids = [r["sample_id"] for r in rows[:3]]


def run_folder(tmp, lines):
    folder = Path(tmp)
    (folder / "tool_status.tsv").write_bytes(("sample\ttool\tstatus\n" + "".join("\t".join(x) + "\n" for x in lines)).encode("utf-8"))
    return folder


with tempfile.TemporaryDirectory() as tmp:
    folder = run_folder(tmp, [(ids[0], "platon", "completed"), (ids[1], "platon", "completed"), (ids[2], "platon", "failed"),
                              (ids[0], "mob_recon", "completed"), (ids[0], "baseline_coverage", "completed")])
    before = sorted(p.name for p in folder.iterdir())
    answer = so.offer(folder, ROOT, account="")
    found = {(m["tool"], m["panel_id"], m["covered"]) for m in answer["matches"]}
    check("a classifier fits the classification panel, with the completed isolates counted", ("platon", "opbi-independent-classification", 2) in found, found)
    check("a binning tool fits the binning panel only", {m[1] for m in found if m[0] == "mob_recon"} == {"opbi-independent-binning"}, found)
    check("baselines are never offered", not any(m[0].startswith("baseline_") for m in found), found)
    check("nothing is written or changed", sorted(p.name for p in folder.iterdir()) == before)
    text = so.render(answer)
    check("the data protection notice is shown before any command", text.index("Data protection") < text.index("plasbench submission create")
          and "patient or personal data" in text and "permanent" in text, text[:400])
    check("not signed in: the Zenodo route", answer["route"]["via"] == "zenodo" and "zenodo.org/uploads/new" in text and "gh auth login" in text)
    signed = so.render(so.offer(folder, ROOT, account="someone"))
    check("signed in to GitHub: the direct route, with a preview first", "signed in to GitHub as someone" in signed and "--dry-run" in signed and "zenodo.org" not in signed)

with tempfile.TemporaryDirectory() as tmp:
    nothing = so.offer(run_folder(tmp, [("my_isolate", "platon", "completed")]), ROOT, account="")
    check("isolates of no panel: said plainly, no command", not nothing["matches"] and "no isolate" in nothing["reason"] and "submission create" not in so.render(nothing))
with tempfile.TemporaryDirectory() as tmp:
    check("a folder without results: said plainly", "No completed result" in so.offer(tmp, ROOT, account="")["reason"])

from plasbench import cli, submission_api  # noqa: E402

args = cli.build_parser().parse_args(["submission", "offer", "--results-dir", "x", "--json"])
command = cli.submission_command(args)
check("the command line runs the offer", command[1].endswith("submission_offer.py") and "--results-dir" in command and "--json" in command, command)
page = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
check("the window has the button, the notice and a consent box that gates publishing",
      "onclick=\"submitRun(" in page and 'id="sb_protect"' in page and 'id="sb_consent"' in page and '!$("#sb_consent").checked' in page)
check("the window route answers without a results folder", submission_api.get(ROOT, "submission/offer", {})["data_protection"])

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("SUBMISSION OFFER TESTS PASSED")
