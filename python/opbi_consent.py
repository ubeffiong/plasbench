#!/usr/bin/env python3
"""
opbi_consent.py -- may OPBI show or use a submission beyond listing it?

Publishing a submission (with its CC0-1.0 or CC-BY-4.0 licence) is not consent for OPBI to chart it, rank it or write about it. That needs the
submitter's separate agreement, recorded by the curator in docs/leaderboard/consents.tsv. No row means no. A later row for the same submission
replaces the earlier one, so consent can be withdrawn.

  display      the submitter agrees to dashboards and leaderboards on the OPBI website
  publication  the submitter agrees to be contacted about use in an OPBI paper (authorship and wording are agreed then)
Standard library only.
"""
import datetime
from pathlib import Path

COLUMNS = ["submission_id", "display", "publication", "given_by", "date", "evidence"]


class ConsentError(Exception):
    pass


def read(root):
    """{submission_id: latest row}. A damaged record raises: it must never read as consent."""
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


def may_display(root):
    """The submission ids whose submitter agreed to dashboards and leaderboards."""
    return {key for key, row in read(root).items() if row["display"] == "yes"}
