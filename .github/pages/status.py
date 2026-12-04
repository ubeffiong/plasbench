"""The parts of the OPBI landing page that are read from the repositories, so that the page cannot claim what they do not record.

    conditions, feature freeze      docs/FEATURE_FREEZE.md (a condition is met only when its box is ticked)
    whether tools can be compared   docs/RESEARCH_QUESTION.md
    framework facts                 config/tool_capabilities.tsv, cohorts/panels/, pyproject.toml
    accepted submissions            a checkout of the submissions repository, with PlasBench's own listing rules (python/sync_submissions.py)
    value metrics                   docs/initiative/metrics.tsv (a value needs a date and an https evidence link)

Anything that cannot be read raises StatusError: the build stops and the published site stays as it was, rather than showing a zero or a guess.
Standard library only.
"""
import csv
import datetime
import html
import json
import math
import re
import sys
from pathlib import Path

TOTALS = ("conditions", "met")
METRIC_COLUMNS = ["id", "promise", "measure", "target", "value", "as_of", "evidence"]


class StatusError(Exception):
    pass


def esc(value, limit=120):
    return html.escape(" ".join(str(value).split())[:limit], quote=True)


def read(root, path):
    file = Path(root) / path
    if not file.is_file():
        raise StatusError(f"{path} is missing")
    return file.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def conditions(root):
    """[(text, met)] from the first section of FEATURE_FREEZE.md that holds check boxes."""
    for section in re.split(r"^## ", read(root, "docs/FEATURE_FREEZE.md"), flags=re.M):
        found = re.findall(r"^[-*] \[([ xX])\] (.+(?:\n {2,}\S.*)*)", section, flags=re.M)
        if found:
            return [(" ".join(text.split()), mark.lower() == "x") for mark, text in found]
    raise StatusError("docs/FEATURE_FREEZE.md holds no condition check boxes")


def freeze_in_force(root):
    text = read(root, "docs/FEATURE_FREEZE.md")
    if re.search(r"^\*\*In force", text, flags=re.M):
        return True
    if re.search(r"^\*\*Lifted", text, flags=re.M):
        return False
    raise StatusError("docs/FEATURE_FREEZE.md says neither '**In force' nor '**Lifted'")


def comparison_claim(root):
    """The status cell of 'One tool is better than another', without Markdown."""
    row = re.search(r"^\| *One tool is better than another *\|(.+)\| *$", read(root, "docs/RESEARCH_QUESTION.md"), flags=re.M)
    if not row:
        raise StatusError("docs/RESEARCH_QUESTION.md no longer has the 'One tool is better than another' row")
    return row.group(1).replace("*", "").strip()


def facts(root):
    lines = [x for x in read(root, "config/tool_capabilities.tsv").split("\n") if x.strip() and not x.startswith("#")]
    tools = [row["tool"] for row in csv.DictReader(lines, delimiter="\t")]
    baselines = [t for t in tools if t.startswith("baseline_")]
    real = [t for t in tools if t not in baselines and not t.endswith("_like")]      # *_like are the demo stand-ins
    latest = {}
    for manifest in (Path(root) / "cohorts" / "panels").glob("*/*/panel.json"):
        panel = json.loads(manifest.read_text(encoding="utf-8"))
        key = tuple(int(x) for x in panel["release"].split("."))
        if key >= latest.get(panel["panel_id"], ((),))[0]:
            latest[panel["panel_id"]] = (key, panel)
    version = re.search(r'^version\s*=\s*"([^"]+)"', read(root, "pyproject.toml"), flags=re.M)
    if not real or not latest or not version:
        raise StatusError("the tool registry, the panels or the version could not be read")
    return {"version": version.group(1), "integrations": len(real), "baselines": len(baselines),
            "panels": sum(p["status"] == "public_regression" for _, p in latest.values())}


def submissions(root, checkout):
    """(accepted rows, number left out), by the same rules as the public listing."""
    sys.path.insert(0, str(Path(root) / "python"))
    try:
        import sync_submissions
        rows, skipped = sync_submissions.collect(checkout)
    except (ImportError, OSError, ValueError, KeyError) as exc:
        raise StatusError(f"the submissions repository could not be read: {exc}") from exc
    return rows, len(skipped)


def metrics(root):
    lines = [x for x in read(root, "docs/initiative/metrics.tsv").split("\n") if x.strip() and not x.startswith("#")]
    if not lines or lines[0].split("\t") != METRIC_COLUMNS:
        raise StatusError("docs/initiative/metrics.tsv needs the columns: " + ", ".join(METRIC_COLUMNS))
    out = []
    for number, line in enumerate(lines[1:], start=2):
        cells = line.split("\t")
        if len(cells) != len(METRIC_COLUMNS):
            raise StatusError(f"metrics.tsv row {number}: {len(cells)} cells, expected {len(METRIC_COLUMNS)} (keep the tabs of empty cells)")
        row = dict(zip(METRIC_COLUMNS, (c.strip() for c in cells)))
        if row["value"]:
            try:
                datetime.date.fromisoformat(row["as_of"])
            except ValueError:
                raise StatusError(f"metrics.tsv {row['id']}: a value needs as_of as YYYY-MM-DD") from None
            if not row["evidence"].startswith("https://"):
                raise StatusError(f"metrics.tsv {row['id']}: a value needs an https evidence link")
        out.append(row)
    if not out:
        raise StatusError("metrics.tsv lists no metric")
    return out


def ring(items):
    """The plasmid map: one arc per condition, solid when met and dashed while open."""
    n, met = len(items), sum(m for _, m in items)

    def point(angle, radius):
        a = math.radians(angle - 90)
        return f"{120 + radius * math.cos(a):.1f} {120 + radius * math.sin(a):.1f}"

    step, gap, arcs, labels = 360 / n, min(6.0, 90 / n), [], []
    for i, (_, done) in enumerate(items):
        start, end = i * step + gap / 2, (i + 1) * step - gap / 2
        look = 'stroke="var(--accent)"' if done else 'stroke="var(--open)" stroke-dasharray="3 3"'
        arcs.append(f'<path d="M{point(start, 90)}A90 90 0 {int(end - start > 180)} 1 {point(end, 90)}" {look}/>')
        x, y = point(i * step + step / 2, 66).split()
        labels.append(f'<text x="{x}" y="{float(y) + 4:.1f}">{i + 1}</text>')
    return (f'<svg viewBox="0 0 240 240" role="img" aria-label="Plasmid map of {n} evidence conditions; {met} met">'
            f'<g fill="none" stroke-width="16">{"".join(arcs)}</g>'
            f'<g font-family="IBM Plex Mono, monospace" font-size="12" fill="var(--fg)" text-anchor="middle">{"".join(labels)}</g>'
            f'<text x="120" y="118" text-anchor="middle" font-family="Space Grotesk, sans-serif" font-size="34" font-weight="700" fill="var(--fg)">{met} / {n}</text>'
            '<text x="120" y="140" text-anchor="middle" font-size="11" fill="var(--muted)">conditions met</text></svg>')


def standing(items, frozen, claim, found):
    open_ones = sum(not m for _, m in items)
    if claim.lower().startswith("not supported"):
        lead = "<strong>No result yet supports saying one tool is better than another.</strong>"
    else:
        lead = f"<strong>Comparing tools: {esc(claim, 300)}</strong>"
    if frozen:
        state = "Development is under a feature freeze until these conditions are met:"
    elif open_ones:
        state = "The feature freeze has been lifted. These conditions for a scientific claim are tracked:"
    else:
        state = "All conditions are recorded as met. Each claim still depends on its own evidence:"
    rows = "".join(f'<li>{esc(text, 300)} <strong>{"Met" if met else "Open"}</strong></li>' for text, met in items)
    return (f"<p>The software exists (PlasBench {esc(found['version'])}: {found['integrations']} tool integrations, {found['baselines']} baselines, "
            f"{found['panels']} public regression panels). {lead} {state}</p><ol>{rows}</ol>"
            '<p>Read from <a href="https://github.com/ubeffiong/plasbench/blob/main/docs/FEATURE_FREEZE.md">the condition record</a>.</p>')


def submission_block(rows, left_out, repository, pages=None):
    link = f'<a href="https://github.com/{esc(repository)}">submissions repository</a>'
    if not rows:
        text = f"<p>No submission has been accepted yet. The {link} is open.</p>"
    else:
        pages = pages or {}
        name = lambda t: f'<a href="tools/{esc(pages[t], 80)}">{esc(t, 60)}</a>' if t in pages else esc(t, 60)
        body = "".join(f"<tr><td>{name(r['tool_id'])}</td><td>{esc(r['tool_version'], 40)}</td><td>{esc(r['panel_id'], 60)} {esc(r['panel_release'], 20)}</td>"
                       f"<td>{esc(r['samples'], 20)}</td><td>{esc(r['added'], 20)}</td></tr>"
                       for r in sorted(rows, key=lambda r: (r["panel_id"], r["tool_id"], r["submission_id"])))
        tools = len({r["tool_id"] for r in rows})
        text = (f"<p><strong>{len(rows)}</strong> accepted submission(s) of <strong>{tools}</strong> tool(s) in the {link}.</p>"
                '<div class="scroll"><table><tr><th>Tool</th><th>Version</th><th>Panel</th><th>Samples completed</th><th>Accepted</th></tr>'
                f"{body}</table></div>")
    if left_out:
        text += f"<p>{left_out} folder(s) are not listed: withdrawn, repeated or no longer passing the checks.</p>"
    return text + "<p>Accepted means complete and traceable. It does not mean the results are correct, and nothing here is a ranking.</p>"


def metric_block(rows):
    body = ""
    for row in rows:
        value = "not yet measured"
        if row["value"]:
            value = f'<a href="{esc(row["evidence"], 400)}">{esc(row["value"], 60)}</a> ({esc(row["as_of"])})'
        body += f"<tr><td>{esc(row['promise'])}</td><td>{esc(row['measure'], 200)}</td><td class=\"num\">{esc(row['target'])}</td><td>{value}</td></tr>"
    measured = sum(bool(r["value"]) for r in rows)
    return ('<div class="scroll"><table><tr><th>Promise</th><th>Measure</th><th>Month 12 target</th><th>Measured</th></tr>'
            f"{body}</table></div><p>{measured} of {len(rows)} measured. A figure appears only with its date and evidence. Misses are reported with hits.</p>")


def fill(page, blocks):
    """Replace every <!--auto:NAME--> ... <!--/auto:NAME--> region. Each block must have exactly one region and each region a block."""
    for name, content in blocks.items():
        pattern = re.compile(rf"(<!--auto:{name}-->).*?(<!--/auto:{name}-->)", re.S)
        page, count = pattern.subn(lambda m: m.group(1) + content + m.group(2), page)
        if count != 1:
            raise StatusError(f"index.html has {count} '{name}' regions, expected 1")
    unknown = set(re.findall(r"<!--auto:([a-z-]+)-->", page)) - set(blocks)
    if unknown:
        raise StatusError(f"index.html has regions nothing fills: {', '.join(sorted(unknown))}")
    return page


def landing(root, template, checkout, repository, issues=(), today=None, site=None, consent_issues=(), author_of=None):
    items = conditions(root)
    frozen = freeze_in_force(root)
    rows, left_out = submissions(root, checkout)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(root) / "python"))
    import board
    import dashboards
    import explorer
    import opbi_consent
    import reviews
    try:
        who = author_of or (lambda folder: opbi_consent.submitter(checkout, repository, folder))
        allowed = opbi_consent.resolve(root, rows, checkout, list(consent_issues), who)["display"]
    except opbi_consent.ConsentError as exc:
        raise StatusError(str(exc)) from exc
    links = {}
    if site is not None:
        accepted = {r["submission_id"] for r in rows}
        try:
            open_ids = dashboards.published_panels(root, items, accepted, today, allowed)
            links = explorer.build(root, [m for m, _r, _p in board.boards(root) if m["panel_id"] in open_ids], lambda r, m: board.panel_species(r, m)[0], site, dashboards.CSS)
        except (OSError, ValueError, KeyError, board.BoardError) as exc:
            raise StatusError(f"the plasmid explorer could not be built: {exc}") from exc
    try:
        leaderboard, waiting = board.render(root, items, {r["submission_id"] for r in rows}, today, allowed, links)
    except (board.BoardError, OSError, ValueError, KeyError) as exc:
        raise StatusError(f"the leaderboard could not be read: {exc}") from exc
    landing.needs_review = waiting
    pages = {}
    if site is not None:
        try:
            pages = dashboards.build(root, checkout, rows, items, site, today, allowed)
        except (OSError, ValueError, KeyError, board.BoardError) as exc:
            raise StatusError(f"the tool pages could not be built: {exc}") from exc
    return fill(template, {
        "leaderboard": leaderboard,
        "reviews": reviews.render(list(issues)),
        "ring": ring(items),
        "standing": standing(items, frozen, comparison_claim(root), facts(root)),
        "built-in": "A pull request with adapter and tests. " + ("Opens after the feature freeze." if frozen else "Open now; review capacity is limited."),
        "submissions": submission_block(rows, left_out, repository, pages),
        "metrics": metric_block(metrics(root)),
    })
