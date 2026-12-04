#!/usr/bin/env python3
"""
opbi_consent.py -- may OPBI show or use a submission beyond listing it?

Publishing a submission (with its CC0-1.0 or CC-BY-4.0 licence) is not consent for OPBI to chart it, rank it or write about it. That needs a separate
agreement from the person who submitted it:

  on GitHub       the submitter opens an "OPBI consent" issue in the submissions repository. It counts only when its author is the account that opened
                  the pull request which added the submission. The issue is the record; editing it changes the answer; closing it withdraws it.
  without GitHub  a submission the curator added for someone (it has an origins/ record) takes its consent from docs/leaderboard/consents.tsv.

A row in consents.tsv can never give consent for a submission made from a GitHub account (the curator cannot agree on someone's behalf); it can only
record a withdrawal (no). Anything that cannot be verified is not consent.

  display      dashboards and leaderboards on the OPBI website
  publication  may be contacted about use in an OPBI paper (authorship and wording are agreed then)
Standard library only.
"""
import datetime
import json
import re
import subprocess
from pathlib import Path

COLUMNS = ["submission_id", "display", "publication", "given_by", "date", "evidence"]
LABEL = "consent"
FIELDS = {"Submission ID": "submission_id", "Display on OPBI dashboards and leaderboards": "display", "Contact me about use in a paper": "publication",
          "Confirmation": "confirmation"}


class ConsentError(Exception):
    pass


def table(root):
    """{submission_id: latest row} of consents.tsv. A damaged record raises: it must never read as consent."""
    path = Path(root) / "docs" / "leaderboard" / "consents.tsv"
    if not path.is_file():
        return {}
    lines = [x for x in path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").split("\n") if x.strip() and not x.startswith("#")]
    if not lines or lines[0].split("\t") != COLUMNS:
        raise ConsentError("docs/leaderboard/consents.tsv needs the columns: " + ", ".join(COLUMNS))
    found = {}
    for line in lines[1:]:
        cells = [c.strip() for c in line.split("\t")]
        if len(cells) != len(COLUMNS):
            raise ConsentError(f"consents.tsv: a row has {len(cells)} cells, expected {len(COLUMNS)}")
        row = dict(zip(COLUMNS, cells))
        if row["display"] not in ("yes", "no") or row["publication"] not in ("yes", "no"):
            raise ConsentError(f"consents.tsv {row['submission_id']}: display and publication are yes or no")
        if "yes" in (row["display"], row["publication"]):
            try:
                datetime.date.fromisoformat(row["date"])
            except ValueError:
                raise ConsentError(f"consents.tsv {row['submission_id']}: a consent needs its date as YYYY-MM-DD") from None
            if not row["given_by"] or not row["evidence"].startswith("https://"):
                raise ConsentError(f"consents.tsv {row['submission_id']}: a consent needs who gave it and an https link where they did")
        found[row["submission_id"]] = row
    return found


def parse_issue(issue):
    """The answer in one OPBI consent issue, or None: not open, not a person's account, incomplete or unconfirmed."""
    account = issue.get("user") or {}
    if "pull_request" in issue or issue.get("state") != "open" or account.get("type") != "User" or not account.get("login"):
        return None
    answers = {}
    for heading, body in re.findall(r"^### (.+?)\s*\n(.*?)(?=^### |\Z)", (issue.get("body") or "").replace("\r\n", "\n"), flags=re.M | re.S):
        if heading in FIELDS:
            answers[FIELDS[heading]] = body.strip()
    if "- [x]" not in answers.get("confirmation", "").lower() or answers.get("display") not in ("yes", "no") or answers.get("publication") not in ("yes", "no") \
            or not answers.get("submission_id"):
        return None
    return {"submission_id": answers["submission_id"], "display": answers["display"], "publication": answers["publication"], "login": account["login"],
            "updated": str(issue.get("updated_at", "")), "url": str(issue.get("html_url", ""))}


def _gh(args, run=subprocess.run):
    done = run(["gh", "api"] + args, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise ConsentError("GitHub could not be asked about consent: " + (done.stderr or "")[-300:])
    return json.loads(done.stdout or "[]")


def fetch_issues(repository, run=subprocess.run):
    return _gh(["--paginate", f"repos/{repository}/issues?labels={LABEL}&state=open&per_page=100"], run)


def submitter(checkout, repository, folder, run=subprocess.run):
    """The GitHub login that opened the pull request which first added the submission, or "" when it cannot be established."""
    log = run(["git", "-C", str(checkout), "log", "--diff-filter=A", "--format=%H", "--", f"{folder}/submission.json"], capture_output=True, text=True)
    commits = (log.stdout or "").split()
    if log.returncode or not commits:
        return ""
    pulls = _gh([f"repos/{repository}/commits/{commits[-1]}/pulls"], run)
    return str(((pulls[0] if pulls else {}).get("user") or {}).get("login") or "")


def resolve(root, rows, checkout, issues, author_of):
    """{"display": ids, "publication": ids} for the accepted submissions `rows`. author_of(folder) -> the submitter's login."""
    recorded = table(root)
    answers = sorted((a for a in (parse_issue(i) for i in issues) if a), key=lambda a: a["updated"])
    result = {"display": set(), "publication": set()}
    for row in rows:
        sid, folder = row["submission_id"], row["folder"]
        by_curator = (Path(checkout) / "origins" / f"{Path(folder).name}.json").is_file()
        withdrawn = recorded.get(sid, {})
        if by_curator:
            granted = {key: withdrawn.get(key) == "yes" for key in result}
        else:
            mine = [a for a in answers if a["submission_id"] == sid]
            author = author_of(folder) if mine else ""
            own = [a for a in mine if author and a["login"].lower() == author.lower()]      # somebody else's issue about it counts for nothing
            granted = {key: bool(own) and own[-1][key] == "yes" and withdrawn.get(key) != "no" for key in result}
        for key in result:
            if granted[key]:
                result[key].add(sid)
    return result
