#!/usr/bin/env python3
"""Rewrite docs/EXTERNAL_SUBMISSIONS.md from a checkout of the submissions repository.

A folder is listed when it is on the checked-out branch (the curator merged it), still passes every rule with this PlasBench's validator, and is
not in WITHDRAWN.tsv. Anything else is reported and left out, whatever its pull request's check said. Reads files only.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_submission_pr  # noqa: E402
import submission_intake  # noqa: E402
from benchmark_panels import ROOT, read_tsv  # noqa: E402

DOC = ROOT / "docs" / "EXTERNAL_SUBMISSIONS.md"
REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")
SAFE_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
HEADER = ["# External submissions", "",
          "<!-- Written by python/sync_submissions.py from the submissions repository. Do not edit by hand. -->", "",
          "Listed submissions were accepted by the repository's curator and pass PlasBench's validator: they are complete and traceable. Listing does not",
          "verify that the named tool produced the files or that they are correct, and nothing here is a ranking.", ""]


def git(checkout, *args):
    done = subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, text=True, timeout=120)
    return done.stdout.strip() if done.returncode == 0 else ""


def withdrawn(checkout):
    """{submission_id}. A damaged file raises: it must not read as "nothing is withdrawn"."""
    path = Path(checkout) / "WITHDRAWN.tsv"
    if not path.is_file():
        raise ValueError("WITHDRAWN.tsv is missing from the checkout")
    lines = [x for x in path.read_text(encoding="utf-8-sig").splitlines() if x.strip() and not x.startswith("#")]
    if not lines or lines[0].split("\t")[:1] != ["submission_id"]:
        raise ValueError("WITHDRAWN.tsv lacks its submission_id header")
    return {line.split("\t")[0].strip() for line in lines[1:]}


def collect(checkout):
    """(rows to list, [reasons something was left out])."""
    checkout = Path(checkout).resolve()
    base = checkout / "submissions"
    if not base.is_dir():
        raise ValueError(f"{checkout} is not a submissions repository: it has no submissions/ folder")
    gone = withdrawn(checkout)
    found, skipped, seen = [], [], {}
    for folder in sorted(p for p in base.glob("*/*/*") if p.is_dir()):
        parts = folder.relative_to(base).parts
        label = "/".join(("submissions",) + parts)
        if not all(SAFE_PART.fullmatch(part) for part in parts):
            skipped.append(f"{label!r}: unsafe folder name")
            continue
        problems, payload = check_submission_pr.folder_problems(checkout, *parts)
        if problems:
            skipped.append(f"{label}: {' | '.join(problems)[:600]}")
            continue
        sid = payload["submission_id"]
        if sid in gone:
            skipped.append(f"{label}: withdrawn")
            continue
        added = git(checkout, "log", "--diff-filter=A", "--format=%cs", "--", f"{label}/submission.json").splitlines()
        files = ["submission.json"] + sorted({o["path"] for r in payload["results"] for o in r.get("outputs", [])})
        completed = sum(r["status"] == "completed" for r in payload["results"])
        source, doi = "pull request", ""
        if (checkout / "origins" / f"{parts[2]}.json").exists():
            origin_issues, record = check_submission_pr.origin_problems(checkout, parts[2])
            if origin_issues:
                skipped.append(f"{label}: listed, but its source is not shown: {origin_issues[0][:300]}")
                source = "not recorded"
            else:
                source, doi = record["received_via"], record.get("doi", "")
        row = {"source": source, "doi": doi, "panel_id": parts[0], "panel_release": parts[1], "tool_id": payload["tool"]["tool_id"], "tool_version": payload["tool"]["version"],
               "submission_id": sid, "added": added[-1] if added else "unknown", "samples": f"{completed} of {len(payload['results'])}",
               "license": payload.get("license", ""), "folder": label, "digest": submission_intake.content_digest(folder, files)}
        if sid in seen:
            skipped.append(f"{label}: submission_id {sid} is already used by {seen[sid]}")
        elif any(r["digest"] == row["digest"] for r in found):
            skipped.append(f"{label}: the same content is already listed")
        else:
            seen[sid] = label
            found.append(row)
    return found, skipped


def render(rows, repository, commit):
    lines = list(HEADER)
    if not rows:
        return "\n".join(lines + ["No submission has been accepted yet.", ""])
    clean = lambda v: re.sub(r"[|<>\[\]()`]", "/", " ".join(str(v).split()))[:120]
    linked = REPOSITORY.fullmatch(repository or "") and re.fullmatch(r"[0-9a-f]{40}", commit or "")
    lines += ["| Panel | Release | Tool | Version | Samples completed | License | Accepted | Source | Submission | Content digest |", "|---|---|---|---|---|---|---|---|---|---|"]
    for row in sorted(rows, key=lambda r: (r["panel_id"], r["panel_release"], r["tool_id"], r["submission_id"])):
        name = clean(row["submission_id"])
        if linked:
            name = f"[{name}](https://github.com/{repository}/tree/{commit}/{row['folder']})"
        source = f"[{row['doi']}](https://doi.org/{row['doi']})" if row.get("doi") else clean(row.get("source", "pull request"))
        cells = [clean(row[k]) for k in ("panel_id", "panel_release", "tool_id", "tool_version", "samples", "license", "added")] + [source, name, f"`{row['digest'][:16]}`"]
        lines.append("| " + " | ".join(cells) + " |")
    if linked:
        lines += ["", f"Source: `{repository}` at commit `{commit}`."]
    return "\n".join(lines + [""])


def sync(checkout, repository="", doc=None):
    rows, skipped = collect(checkout)
    text = render(rows, repository, git(checkout, "rev-parse", "HEAD"))
    doc = Path(doc or DOC)
    # a new commit that changes no listed row must not produce a new document
    old = doc.read_text(encoding="utf-8").replace("\r\n", "\n") if doc.is_file() else ""
    strip = lambda t: re.sub(r"[0-9a-f]{40}", "", t)
    changed = strip(old) != strip(text)
    if changed:
        doc.write_text(text, encoding="utf-8", newline="\n")
    return {"listed": len(rows), "skipped": skipped, "changed": changed}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--checkout", type=Path, required=True, help="Checkout (with history) of the submissions repository.")
    parser.add_argument("--repository", default="", help="owner/name, for links.")
    parser.add_argument("--doc", type=Path, help="Document to write (default: docs/EXTERNAL_SUBMISSIONS.md).")
    parser.add_argument("--report", type=Path, help="Write what was listed and left out (Markdown).")
    args = parser.parse_args(argv)
    try:
        result = sync(args.checkout, args.repository, args.doc)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    text = (f"{result['listed']} submission(s) listed; the document {'changed' if result['changed'] else 'is unchanged'}.\n"
            + ("\nLeft out:\n" + "\n".join(f"- {item}" for item in result["skipped"]) if result["skipped"] else ""))
    print(text)
    if args.report:
        args.report.write_text(text + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
