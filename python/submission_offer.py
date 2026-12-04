#!/usr/bin/env python3
"""
submission_offer.py -- what a finished run could contribute: the invitation, the data protection notice, the panels it matches and the next command.

Two routes: signed in to GitHub (through PlasBench or `gh auth login`), a bundle can go straight to the submissions repository; otherwise it goes through
Zenodo. Read only. It creates, sends and publishes nothing: `submission create`, `package` and `submit` do that, each only when asked.
Standard library only.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import benchmark_panels
import submission_bundle

ROOT = Path(__file__).resolve().parents[1]

INVITATION = ("Would you like to contribute this run? Shared results help everyone see where plasmid tools do well and where they struggle. "
              "It is optional, and credit goes to you.")
DATA_PROTECTION = (
    "Nothing is sent unless you choose to send it, and you can read every file first.",
    "A submission is public and should be treated as permanent. It holds the predicted plasmid files, tool and database versions, parameters, "
    "the run environment, run time and memory per isolate, and the licence and contact you give.",
    "Do not submit patient or personal data, clinical information, restricted or unpublished sequences, or anything you have no right to share.",
    "Reads are not part of a submission. Publication is refused when a file holds a local path or an e-mail address other than your contact, "
    "but that check is a safety net: you are responsible for what you share.",
    "The licence you choose lets others reuse what you publish: CC0 without even credit, CC BY with credit. If you need to control reuse, or plan your own paper first, do not submit yet.",
    "OPBI lists an accepted submission. It charts, ranks or writes about it only if you separately agree, from your own account, and you can withdraw that agreement.",
    "You can ask for a submission to be withdrawn from the listing; copies already made cannot be recalled.",
)


SUBMISSIONS = "ubeffiong/plasbench-submissions"


def notice():
    return {"invitation": INVITATION, "data_protection": list(DATA_PROTECTION)}


def github_account(root=ROOT, gh=None, run=subprocess.run):
    """The GitHub login this computer is signed in with, or "" (never raises; reads `gh auth status`, which does not change anything)."""
    gh = gh or ([shutil.which("gh")] if shutil.which("gh") else None)
    if not gh:
        return ""
    sys.path.insert(0, str(Path(root)))
    try:
        from plasbench import ghsignin
        info = ghsignin.account_status(gh, run)
    except (ImportError, OSError, ValueError):
        return ""
    return info.get("user") or "" if info.get("signed_in") else ""


def route(account):
    if account:
        return {"via": "github", "account": account, "steps": [
            "Make and check the bundle.",
            f"Preview what would be public, then confirm: PlasBench opens a pull request on {SUBMISSIONS} from your account.",
            "The pull request shows your GitHub account and commit e-mail."]}
    return {"via": "zenodo", "account": "", "steps": [
        "Make and check the bundle, then package it as a zip.",
        "Upload the zip as a new record at https://zenodo.org/uploads/new with the same licence, and publish it. It is public at once.",
        f"Send the DOI of that version to the curator, as written at https://github.com/{SUBMISSIONS}#without-a-github-account.",
        "Prefer GitHub? Sign in from the window (Version control) or with: gh auth login"]}


def _panels(root):
    """[(manifest path, panel, sample ids)] of the usable public panels, newest release of each panel only."""
    latest = {}
    for manifest in (Path(root) / "cohorts" / "panels").glob("*/*/panel.json"):
        try:
            _path, panel = benchmark_panels.load_manifest(manifest)
            if panel.get("status") != "public_regression":
                continue
            rows, _columns = benchmark_panels.read_tsv(Path(root) / panel["cohort_sheet"])
            release = tuple(int(x) for x in str(panel["release"]).split("-")[0].split("."))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if release >= latest.get(panel["panel_id"], ((),))[0]:
            latest[panel["panel_id"]] = (release, manifest, panel, {r.get("sample_id") for r in rows if r.get("sample_id")})
    return [(m, p, ids) for _key, (_r, m, p, ids) in sorted(latest.items())]


def offer(results_dir, root=ROOT, account=None):
    """The invitation for one results folder: which of its tools fit which panel, or why nothing can be submitted yet."""
    folder = Path(results_dir)
    answer = dict(notice(), results=str(folder), matches=[], reason="", route=route(github_account(root) if account is None else account))
    try:
        status = submission_bundle.run_status(folder)
    except (OSError, ValueError, submission_bundle.BundleError):
        status = {}
    done = {}
    for (sample, tool), row in status.items():
        if row.get("status") in ("completed", "reused") and not tool.startswith("baseline_") and not tool.endswith("_like"):
            done.setdefault(tool, set()).add(sample)
    if not done:
        answer["reason"] = "No completed result of a real tool was found in this folder (demo and baseline results are not submitted)."
        return answer
    registry = submission_bundle.registry()
    for manifest, panel, ids in _panels(root):
        for tool, samples in sorted(done.items()):
            shared = len(samples & ids)
            if shared and (registry.get(tool) or {}).get("evaluation_task", panel["evaluation_task"]) == panel["evaluation_task"]:
                answer["matches"].append({"tool": tool, "panel_id": panel["panel_id"], "release": panel["release"], "task": panel["evaluation_task"],
                                          "panel": Path(manifest).relative_to(root).as_posix(), "covered": shared, "samples": len(ids)})
    answer["matches"].sort(key=lambda m: (-m["covered"] / max(m["samples"], 1), m["tool"], m["panel_id"]))
    if not answer["matches"]:
        answer["reason"] = ("This run shares no isolate with a published panel, so there is nothing to compare it against yet. "
                            "To contribute, run a panel's cohort (plasbench panels list).")
    return answer


def render(answer):
    lines = [answer["invitation"], "", "Data protection:"] + [f"  - {line}" for line in answer["data_protection"]] + [""]
    if not answer["matches"]:
        return "\n".join(lines + [answer["reason"]])
    lines.append("This run can be submitted for:")
    lines += [f"  {m['tool']:<16} {m['panel_id']} {m['release']}: {m['covered']} of {m['samples']} panel isolates completed" for m in answer["matches"]]
    first = answer["matches"][0]
    lines += ["", "Isolates that did not complete are listed as such, with the reason; they are not hidden.", "",
              "Make and check a bundle (nothing is sent):",
              f"  plasbench submission create --panel {first['panel']} --results-dir \"{answer['results']}\" --tool {first['tool']} \\",
              "    --tool-source release:<version> --license CC-BY-4.0 --contact \"<public contact>\"",
              "Then read the files before sending anything. To zip the checked bundle:",
              "  plasbench submission package <bundle>/submission.json --panel <panel.json>", ""]
    way = answer["route"]
    lines.append(f"You are signed in to GitHub as {way['account']}: submit directly." if way["via"] == "github" else "You are not signed in to GitHub: submit through Zenodo.")
    lines += [f"  {n}. {step}" for n, step in enumerate(way["steps"], 1)]
    if way["via"] == "github":
        lines.append(f"  plasbench submission submit <bundle>/submission.json --panel <panel.json> --repo {SUBMISSIONS} --dry-run   (then without --dry-run)")
    lines.append("In the window: Runs & reports, then Submit on this run.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", type=Path, default=ROOT / "results", help="The finished run's results folder.")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    answer = offer(args.results_dir)
    print(json.dumps(answer, indent=2) if args.json else render(answer))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
