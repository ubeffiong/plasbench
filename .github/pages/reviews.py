"""Expert reviews on the OPBI page. Only someone signed in to a GitHub account can write one: a review is a GitHub issue made with the "OPBI review"
form, so the account, the date and every edit are on record there. It is shown only after a maintainer adds the label `review-approved`. Ratings are about the programme and its methods, never about a tool: they cannot become a popularity ranking.
Everything a reviewer typed is escaped. Standard library only.
"""
import html
import json
import re
import subprocess

LABEL = "review-approved"
SUBJECTS = ("Programme and governance", "Protocol and registration", "Datasets and panels", "Evaluation methods", "Website and documentation")
FIELDS = {"What did you review?": "subject", "Rating": "rating", "Your review": "text", "Your name": "name", "Affiliation": "affiliation",
          "Relationship to PlasBench or a benchmarked tool": "interest", "Consent": "consent"}
NEW = "https://github.com/ubeffiong/plasbench/issues/new?template=opbi-review.yml"


class ReviewError(Exception):
    pass


def esc(value, limit):
    return html.escape(" ".join(str(value).split())[:limit], quote=True)


def fetch(repository, run=subprocess.run):
    done = run(["gh", "api", "--paginate", f"repos/{repository}/issues?labels={LABEL}&state=all&per_page=100"], capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise ReviewError("the approved reviews could not be read from GitHub: " + (done.stderr or "")[-300:])
    return json.loads(done.stdout or "[]")


def parse(issue):
    """A review from an issue made by the form, or None when it is incomplete, off-subject or lacks consent."""
    if "pull_request" in issue:
        return None
    account = issue.get("user") or {}
    login = str(account.get("login") or "")
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", login) or account.get("type") != "User":      # a person's account, not a bot
        return None
    answers = {}
    for heading, body in re.findall(r"^### (.+?)\s*\n(.*?)(?=^### |\Z)", (issue.get("body") or "").replace("\r\n", "\n"), flags=re.M | re.S):
        if heading in FIELDS:
            answers[FIELDS[heading]] = body.strip()
    rating = re.match(r"[1-5]", answers.get("rating", ""))
    if (answers.get("subject") not in SUBJECTS or not rating or not answers.get("text") or answers.get("text") == "_No response_"
            or not answers.get("name") or "- [x]" not in answers.get("consent", "").lower()
            or answers.get("interest", "") in ("", "_No response_")):
        return None
    blank = lambda v: "" if v == "_No response_" else v
    return {"login": login, "subject": answers["subject"], "rating": int(rating.group()), "text": answers["text"], "name": answers["name"],
            "affiliation": blank(answers.get("affiliation", "")), "interest": answers["interest"], "date": str(issue.get("created_at", ""))[:10],
            "url": str(issue.get("html_url", ""))}


def render(issues):
    reviews = sorted((r for r in (parse(i) for i in issues) if r), key=lambda r: r["date"], reverse=True)
    add = f'<p><a class="btn main" href="{NEW}">Add a review</a></p><p>A GitHub account is needed; your account name is shown. Reviews are public, are checked before they appear, and rate the programme and its methods, not tools.</p>'
    if not reviews:
        return "<p>No expert review has been published yet.</p>" + add
    average = sum(r["rating"] for r in reviews) / len(reviews)
    cards = ""
    for r in reviews:
        stars = "★" * r["rating"] + "☆" * (5 - r["rating"])
        link = f' · <a href="{esc(r["url"], 300)}">record</a>' if r["url"].startswith("https://github.com/") else ""
        cards += (f'<div><h3><span aria-label="{r["rating"]} out of 5">{stars}</span> {esc(r["subject"], 60)}</h3><p>{esc(r["text"], 900)}</p>'
                  f'<p><strong>{esc(r["name"], 80)}</strong>{", " + esc(r["affiliation"], 100) if r["affiliation"] else ""} · '
                  f'<a href="https://github.com/{esc(r["login"], 40)}">@{esc(r["login"], 40)}</a> · {esc(r["date"], 10)}{link}<br>'
                  f'Declared interest: {esc(r["interest"], 200)}</p></div>')
    return (f"<p><strong>{average:.1f} / 5</strong> from {len(reviews)} published review(s).</p>"
            f'<div class="cols">{cards}</div>' + add)
