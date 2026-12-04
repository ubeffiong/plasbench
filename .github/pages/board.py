"""The leaderboard box of the OPBI page: "coming later" until every gate is met, then the boards, drawn without any chart library.

Gates, all of them, for a panel's board to appear:
  1. every condition in docs/FEATURE_FREEZE.md is ticked;
  2. the entries were re-scored by python/opbi_leaderboard.py (docs/leaderboard/<panel>/), and the table is the one that was computed;
  3. every isolate of the panel is counted for every tool, failures included;
  4. a leader is named only if the paired test separates it AND it leads, and is separated, under strict scoring;
  5. a reviewer with no stake signed off exactly that table, at least 14 days after the developers were told, and no submission in it was withdrawn.
Standard library only.
"""
import csv
import datetime
import hashlib
import html
import json
from pathlib import Path

import visuals

NOTICE_DAYS = 14
SIGNOFF_COLUMNS = ["panel_id", "leaderboard_sha256", "reviewer", "affiliation", "no_stake", "developers_notified", "reviewed", "evidence"]


class BoardError(Exception):
    pass


def esc(value, limit=160):
    return html.escape(" ".join(str(value).split())[:limit], quote=True)


def signoffs(root):
    path = Path(root) / "docs" / "leaderboard" / "signoffs.tsv"
    lines = [x for x in path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").split("\n") if x.strip() and not x.startswith("#")] if path.is_file() else []
    if not lines or lines[0].split("\t") != SIGNOFF_COLUMNS:
        raise BoardError("docs/leaderboard/signoffs.tsv needs the columns: " + ", ".join(SIGNOFF_COLUMNS))
    rows = []
    for line in lines[1:]:
        cells = line.split("\t")
        if len(cells) != len(SIGNOFF_COLUMNS):
            raise BoardError(f"signoffs.tsv: a row has {len(cells)} cells, expected {len(SIGNOFF_COLUMNS)}")
        rows.append(dict(zip(SIGNOFF_COLUMNS, (c.strip() for c in cells))))
    return rows


def signed(panel_id, sha, rows, today):
    """(True, "") or (False, what is missing)."""
    mine = [r for r in rows if r["panel_id"] == panel_id and r["leaderboard_sha256"] == sha]
    if not mine:
        return False, "no sign-off for this table by a reviewer with no stake"
    row = mine[-1]
    try:
        told, reviewed = datetime.date.fromisoformat(row["developers_notified"]), datetime.date.fromisoformat(row["reviewed"])
    except ValueError:
        return False, "the sign-off dates are not YYYY-MM-DD"
    if row["no_stake"].lower() != "yes" or not row["reviewer"] or not row["evidence"].startswith("https://"):
        return False, "the sign-off needs a named reviewer, a declaration of no stake and an https evidence link"
    opens = told + datetime.timedelta(days=NOTICE_DAYS)
    if reviewed < told or today < opens:
        return False, f"developers have until {opens.isoformat()} to respond or withdraw"
    return True, ""


def boards(root):
    """[(meta, rows or None, problem)] of the computed leaderboards."""
    found = []
    for meta_path in sorted((Path(root) / "docs" / "leaderboard").glob("*/meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        table = meta_path.with_name("leaderboard.tsv")
        data = table.read_bytes().replace(b"\r\n", b"\n") if table.is_file() else b""
        if hashlib.sha256(data).hexdigest() != meta.get("leaderboard_sha256"):
            found.append((meta, None, "the table is not the one that was computed: compute it again"))
            continue
        rows = list(csv.DictReader(data.decode("utf-8").splitlines(), delimiter="\t"))
        short = [r["tool"] for r in rows if r.get("is_baseline") not in ("yes", "True") and int(r.get("n_completed") or 0) + int(r.get("n_failed") or 0) < meta["panel_samples"]]
        problem = f"not every isolate is counted for: {', '.join(short)}" if short else ""
        detail = meta_path.with_name("per_isolate.tsv")
        kept = detail.read_bytes().replace(b"\r\n", b"\n") if detail.is_file() else b""
        if meta.get("per_isolate_sha256") and hashlib.sha256(kept).hexdigest() != meta["per_isolate_sha256"]:
            problem = "the per-isolate scores are not the ones that were computed: compute them again"
        positions = meta_path.with_name("coverage.tsv")
        held = positions.read_bytes().replace(b"\r\n", b"\n") if positions.is_file() else b""
        if meta.get("coverage_sha256") and hashlib.sha256(held).hexdigest() != meta["coverage_sha256"]:
            problem = "the recovered positions are not the ones that were computed: compute them again"
        found.append((meta, rows, problem))
    return found


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def leader(rows):
    """The tool that may be named, or None (gate 4)."""
    real = [r for r in rows if r.get("is_baseline") not in ("yes", "True")]
    if len(real) < 2:
        return None
    top = min(real, key=lambda r: int(r.get("rank") or 10 ** 6))
    yes = lambda key: str(top.get(key, "")).strip().lower() in ("true", "yes", "1")
    return top["tool"] if yes("significant_vs_runner_up") and yes("leader_confirmed_strict") and yes("strict_significant_vs_runner_up") else None


def chart(rows, named, total):
    """A dot-and-interval plot: score with its confidence interval, and how many isolates completed."""
    left, width, row_h = 170, 360, 34
    height = row_h * len(rows) + 34
    x = lambda v: left + max(0.0, min(1.0, v)) * width
    parts = [f'<svg viewBox="0 0 {left + width + 110} {height}" role="img" aria-label="Scores with confidence intervals" style="width:100%;height:auto">']
    for tick in (0, 0.25, 0.5, 0.75, 1):
        parts.append(f'<line x1="{x(tick)}" y1="8" x2="{x(tick)}" y2="{height - 24}" stroke="var(--line)"/><text x="{x(tick)}" y="{height - 8}" font-size="11" '
                     f'text-anchor="middle" fill="var(--muted)">{tick:g}</text>')
    for i, row in enumerate(rows):
        y = 22 + i * row_h
        base = row.get("is_baseline") in ("yes", "True")
        colour = "var(--muted)" if base else "var(--accent)"
        score = number(row.get("ranking_score"))
        low, high = number(row.get("ranking_ci_low")), number(row.get("ranking_ci_high"))
        star = " ★" if row["tool"] == named else ""
        parts.append(f'<text x="{left - 10}" y="{y + 4}" font-size="12" text-anchor="end" fill="var(--fg)">{esc(row["tool"], 28)}{star}</text>')
        if score is not None:
            if low is not None and high is not None:
                parts.append(f'<line x1="{x(low)}" y1="{y}" x2="{x(high)}" y2="{y}" stroke="{colour}" stroke-width="3" stroke-linecap="round"/>')
            parts.append(f'<circle cx="{x(score)}" cy="{y}" r="6" fill="{colour}"><title>{esc(row["tool"])}: {score:.3f}</title></circle>')
        done = int(row.get("n_completed") or 0)
        parts.append(f'<rect x="{left + width + 12}" y="{y - 5}" width="50" height="10" fill="var(--line)"/><rect x="{left + width + 12}" y="{y - 5}" '
                     f'width="{50 * done / max(total, 1):.0f}" height="10" fill="{colour}"/><text x="{left + width + 68}" y="{y + 4}" font-size="11" fill="var(--muted)">{done}/{total}</text>')
    return "".join(parts) + "</svg>"


def board_html(meta, rows, detail=""):
    named = leader(rows)
    ordered = sorted(rows, key=lambda r: int(r.get("rank") or 10 ** 6))
    if named:
        verdict = f"<p><strong>{esc(named)}</strong> ★ is separated from the next tool, also under strict scoring.</p>"
    elif sum(r.get("is_baseline") not in ("yes", "True") for r in rows) < 2:
        verdict = "<p><strong>One tool only:</strong> reported, not compared.</p>"
    else:
        verdict = "<p><strong>No leader.</strong> The evidence does not separate the tools; the order shown is not a ranking claim.</p>"
    body = "".join(f"<tr><td>{esc(r['tool'])}</td><td class=\"num\">{esc(r.get('ranking_score') or 'n/a')}</td><td class=\"num\">{esc(r.get('ranking_ci_low') or '')}–{esc(r.get('ranking_ci_high') or '')}</td>"
                   f"<td class=\"num\">{esc(r.get('n_completed'))}</td><td class=\"num\">{esc(r.get('n_failed'))}</td></tr>" for r in ordered)
    return (f"<h3>{esc(meta['title'])}</h3><p>{esc(meta['task'].replace('_', ' '))} · {meta['panel_samples']} isolates · measure: {esc(ordered[0].get('ranking_metric', ''))} · computed {esc(meta['computed'])}</p>"
            f"{verdict}<figure class=\"zoom-me board\">{chart(ordered, named, meta['panel_samples'])}</figure>"
            f'<div class="scroll"><table><tr><th>Tool</th><th>Score</th><th>Interval</th><th>Completed</th><th>Failed (scored zero)</th></tr>{body}</table></div>{detail}')


def panel_species(root, meta):
    """({isolate: species}, [every isolate]) of a panel."""
    try:
        panel = json.loads((Path(root) / "cohorts" / "panels" / meta["panel_id"] / meta["release"] / "panel.json").read_text(encoding="utf-8"))
        lines = [x for x in (Path(root) / panel["cohort_sheet"]).read_text(encoding="utf-8-sig").splitlines() if not x.startswith("#")]
        species = {r["sample_id"]: " ".join((r.get("organism") or "unknown").split()[:2]) for r in csv.DictReader(lines, delimiter="\t")}
    except (OSError, ValueError, KeyError):
        return {}, []
    return species, list(species)


def render(root, items, accepted_ids, today=None, allowed=frozenset(), links=None):
    """(html of the box, [panels whose computed table still needs a sign-off]). items: the conditions [(text, met)]."""
    today = today or datetime.date.today()
    met = sum(done for _text, done in items)
    rows_signed = signoffs(root)
    published, waiting, needs_review = [], [], []
    computed = boards(root)
    for meta, rows, problem in computed:
        reason = problem
        if not reason and met < len(items):
            reason = "the evidence conditions are not all met"
        withdrawn = [s["id"] for s in meta["submissions"] if s["id"] not in accepted_ids]
        if not reason and withdrawn:
            reason = "a submission in this table was withdrawn: compute it again"
        if not reason and [s["id"] for s in meta["submissions"] if s["id"] not in allowed]:
            reason = "a submitter in this table has not consented to display, or has withdrawn consent: compute it again"
        if not reason:
            ok, reason = signed(meta["panel_id"], meta["leaderboard_sha256"], rows_signed, today)
            if not ok and "no sign-off" in reason:
                needs_review.append(f"{meta['panel_id']} {meta['leaderboard_sha256']}")
        if reason:
            waiting.append((meta, reason))
        else:
            folder = Path(root) / "docs" / "leaderboard" / meta["panel_id"]
            species, samples = panel_species(root, meta)
            detail = visuals.matrix(meta["task"], visuals.read_tsv(folder / "per_isolate.tsv"), species, samples)
            if meta["panel_id"] in (links or {}):
                detail += f'<p><a class="btn" href="{links[meta["panel_id"]]}">Explore plasmids by species, isolate and plasmid</a></p>'
            published.append(board_html(meta, rows, detail))
    if published:
        text = "".join(published) + "<p>Public data: reproducible comparisons, not blind or independent performance claims.</p>"
        return text, needs_review
    steps = [(f"All {len(items)} evidence conditions met ({met} so far)", met == len(items)),
             ("Entries re-scored on the same isolates and truth", bool(computed)),
             ("Every isolate counted, failures included", bool(computed) and not any(p for _m, _r, p in computed)),
             ("A leader named only if separated, also under strict scoring", True),
             (f"Reviewed by someone with no stake, {NOTICE_DAYS} days after developers are told", False)]
    chips = "".join(f'<li>{"✔" if done else "○"} {esc(text)} <strong>{"ready" if done else "waiting"}</strong></li>' for text, done in steps)
    why = "".join(f"<li>{esc(m['title'])}: {esc(r)}</li>" for m, r in waiting)
    return ('<div class="start"><div><h3>Leaderboards: coming later</h3><p>No tool is ranked yet. A board appears here by itself once all of this is true.</p>'
            f'<ul>{chips}</ul>{("<p>Computed but not shown:</p><ul>" + why + "</ul>") if why else ""}</div></div>'), needs_review
