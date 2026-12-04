"""One drill-down page per submitted tool (tools/<tool>.html).

Always shown (it describes what was submitted, and claims no performance): provenance, parameters and databases, coverage isolate by isolate and by
species, why isolates failed or were skipped, and run time, memory and output size where the submission carries them.
Shown only when the tool's panel board has passed every gate (board.py): accuracy per isolate, precision against recall, and accuracy by species.
Everything a submitter typed is escaped. No chart library. Standard library only.
"""
import csv
import html
import json
import re
import statistics
from pathlib import Path

import board
import visuals

SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$")
STATE = {"completed": ("var(--accent)", "completed"), "failed": ("var(--open)", "failed"), "skipped": ("var(--line)", "skipped"),
         "not_applicable": ("var(--soft)", "not applicable")}

CSS = """:root{color-scheme:light;--bg:#f6f8fb;--panel:#fff;--fg:#122033;--muted:#52627a;--line:#d5deea;--accent:#0b6e99;--open:#b4620a;--soft:#e7f2f8}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0d1624;--panel:#131f31;--fg:#e8eef7;--muted:#9fb0c8;--line:#26364f;--accent:#5cc3ec;--open:#f0a54a;--soft:#16293d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.6 Inter,system-ui,sans-serif}
.wrap{max-width:66rem;margin:0 auto;padding:1.5rem 16px 3rem}a{color:var(--accent)}
nav{display:flex;flex-wrap:wrap;gap:.4rem 1.2rem;border-bottom:1px solid var(--line);padding-bottom:.8rem;font-size:.93rem}
h1,h2,h3{font-family:"Space Grotesk",system-ui,sans-serif;line-height:1.2}h2{margin-top:2.5rem;border-bottom:1px solid var(--line);padding-bottom:.3rem}
.tiles{display:flex;flex-wrap:wrap;gap:.8rem}.tiles div{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:.7rem 1rem;min-width:9rem}
.tiles b{display:block;font-size:1.5rem}.tiles span{color:var(--muted);font-size:.85rem}
.scroll{overflow-x:auto}table{border-collapse:collapse;font-size:.9rem;width:100%;background:var(--panel)}
th,td{border:1px solid var(--line);padding:.35rem .6rem;text-align:left;vertical-align:top}th{background:var(--soft);cursor:pointer}
figure{margin:1rem 0}figure svg{max-width:100%;width:100%;height:auto}
.grid{display:flex;flex-wrap:wrap;gap:3px}.grid i{width:14px;height:14px;border-radius:3px;display:block;border:1px solid var(--line)}
.keys button{font:inherit;font-size:.85rem;border:1px solid var(--line);background:var(--panel);color:var(--fg);border-radius:999px;padding:.2rem .7rem;cursor:pointer;margin:0 .3rem .5rem 0}
.keys button[aria-pressed="true"]{background:var(--accent);color:var(--bg)}
.maps figure{width:19rem;max-width:100%;margin:0}.maps figcaption{font-size:.82rem;color:var(--muted)}select{font:inherit;max-width:100%}
.note{border:1px solid var(--open);border-radius:6px;padding:.6rem .9rem;font-size:.92rem}"""

SCRIPT = """document.querySelectorAll("table").forEach(t=>t.querySelectorAll("th").forEach((h,i)=>h.addEventListener("click",()=>{
const rows=[...t.querySelectorAll("tr")].slice(1),dir=h.dataset.dir=h.dataset.dir==="1"?"-1":"1";
rows.sort((a,b)=>{const x=a.cells[i].textContent,y=b.cells[i].textContent,n=parseFloat(x)-parseFloat(y);return(isNaN(n)?x.localeCompare(y):n)*dir;}).forEach(r=>r.parentNode.appendChild(r));})));
document.querySelectorAll(".keys button").forEach(b=>b.addEventListener("click",()=>{const on=b.getAttribute("aria-pressed")!=="true";
document.querySelectorAll(".keys button").forEach(x=>x.setAttribute("aria-pressed","false"));b.setAttribute("aria-pressed",on);
const want=on?b.dataset.state:"";document.querySelectorAll("[data-iso]").forEach(e=>{e.style.opacity=!want||e.dataset.iso===want?"1":".15";});}));"""


def esc(value, limit=200):
    return html.escape(" ".join(str(value).split())[:limit], quote=True)


def read_tsv(path):
    path = Path(path)
    if not path.is_file():
        return []
    return list(csv.DictReader(path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").splitlines(), delimiter="\t"))


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def species_of(root, panel_id, release):
    try:
        panel = json.loads((Path(root) / "cohorts" / "panels" / panel_id / release / "panel.json").read_text(encoding="utf-8"))
        lines = [x for x in (Path(root) / panel["cohort_sheet"]).read_text(encoding="utf-8-sig").splitlines() if not x.startswith("#")]
        return {r["sample_id"]: " ".join((r.get("organism") or "unknown").split()[:2]) for r in csv.DictReader(lines, delimiter="\t")}
    except (OSError, ValueError, KeyError):
        return {}


def load(checkout, row):
    """The accepted submission's manifest and its per-isolate run figures."""
    folder = Path(checkout) / row["folder"]
    payload = json.loads((folder / "submission.json").read_text(encoding="utf-8"))
    figures = {}
    for result in payload.get("results", []):
        for out in result.get("outputs", []):
            if out.get("role") == "run_metrics":
                target = (folder / out["path"]).resolve()
                if folder.resolve() in target.parents and target.is_file() and target.stat().st_size < 4000:
                    got = read_tsv(target)
                    if got:
                        figures[result["sample_id"]] = got[0]
    return payload, figures


def strip(values, unit, label):
    """A strip plot of one number per isolate, with the median."""
    values = [(s, v) for s, v in values if v is not None]
    if not values:
        return f"<p>{esc(label)}: not recorded in this submission.</p>"
    top = max(v for _s, v in values) or 1
    x = lambda v: 20 + 600 * v / top
    dots = "".join(f'<circle cx="{x(v):.1f}" cy="{20 + (i % 7) * 6}" r="3.5" fill="var(--accent)" opacity=".75"><title>{esc(s, 60)}: {v:g} {unit}</title></circle>'
                   for i, (s, v) in enumerate(values))
    median = statistics.median(v for _s, v in values)
    return (f'<h3>{esc(label)}</h3><figure class="zoom-me"><svg viewBox="0 0 640 90" role="img" aria-label="{esc(label)}">{dots}'
            f'<line x1="{x(median):.1f}" y1="8" x2="{x(median):.1f}" y2="66" stroke="var(--open)" stroke-width="2"/>'
            f'<text x="20" y="84" font-size="11" fill="var(--muted)">0</text><text x="620" y="84" font-size="11" text-anchor="end" fill="var(--muted)">{top:g} {unit}</text>'
            f'<text x="{x(median):.1f}" y="80" font-size="11" text-anchor="middle" fill="var(--fg)">median {median:g}</text></svg></figure>')


def coverage(payload, species):
    results = payload.get("results", [])
    counts = {k: sum(r.get("status") == k for r in results) for k in STATE}
    tiles = "".join(f"<div><b>{counts[k]}</b><span>{label}</span></div>" for k, (_c, label) in STATE.items() if counts[k] or k == "completed")
    keys = "".join(f'<button type="button" data-state="{k}" aria-pressed="false">{label} ({counts[k]})</button>' for k, (_c, label) in STATE.items() if counts[k])
    squares = "".join(f'<i data-iso="{esc(r.get("status"), 20)}" style="background:{STATE.get(r.get("status"), ("var(--line)", ""))[0]}" title="{esc(r.get("sample_id"), 60)} · '
                      f'{esc(species.get(r.get("sample_id"), "unknown"), 60)} · {esc(r.get("status"), 20)}{" · " + esc(r.get("reason"), 120) if r.get("reason") else ""}"></i>' for r in results)
    by = {}
    for r in results:
        entry = by.setdefault(species.get(r.get("sample_id"), "unknown"), [0, 0])
        entry[0] += r.get("status") == "completed"
        entry[1] += 1
    bars = "".join(f'<tr><td>{esc(name)}</td><td>{done} of {total}</td><td><svg viewBox="0 0 200 10" style="width:200px"><rect width="200" height="10" fill="var(--line)"/>'
                   f'<rect width="{200 * done / total:.0f}" height="10" fill="var(--accent)"/></svg></td></tr>' for name, (done, total) in sorted(by.items()))
    reasons = {}
    for r in results:
        if r.get("status") != "completed":
            key = (r.get("status"), " ".join(str(r.get("reason", "")).split())[:160])
            reasons[key] = reasons.get(key, 0) + 1
    why = "".join(f"<tr><td>{esc(s, 20)}</td><td>{esc(reason)}</td><td>{n}</td></tr>" for (s, reason), n in sorted(reasons.items(), key=lambda x: -x[1]))
    return (f'<div class="tiles">{tiles}</div><h3>Every isolate</h3><p class="keys">{keys}</p><div class="grid">{squares}</div>'
            f'<h3>Completion by species</h3><div class="scroll"><table><tr><th>Species</th><th>Completed</th><th>Share</th></tr>{bars}</table></div>'
            + (f'<h3>Why isolates have no result</h3><div class="scroll"><table><tr><th>State</th><th>Reason given</th><th>Isolates</th></tr>{why}</table></div>' if why else ""))


def provenance(payload, row):
    env = payload.get("runtime_environment", {})
    dbs = "".join(f"<li>{esc(d.get('database_id'), 60)} {esc(d.get('version'), 40)} <code>{esc(d.get('sha256'), 64)}</code></li>" for d in payload.get("databases", [])) or "<li>none declared</li>"
    rows = (("Submission", payload.get("submission_id")), ("Panel", f"{row['panel_id']} {row['panel_release']}"), ("Tool version", payload.get("tool", {}).get("version")),
            ("Immutable source", payload.get("tool", {}).get("source")), ("Parameters", json.dumps(payload.get("parameters", {}), sort_keys=True)),
            ("System", f"{env.get('os', '')}, Python {env.get('python', '')}, container {env.get('container_image', '')}"), ("Submitted", payload.get("submitted_at")),
            ("Selection rule", payload.get("evaluation", {}).get("selection_rule")), ("Licence", payload.get("license")), ("Citation", payload.get("citation", "none given")))
    body = "".join(f"<tr><td>{k}</td><td>{esc(v, 300)}</td></tr>" for k, v in rows)
    return f'<div class="scroll"><table><tr><th>Field</th><th>Value</th></tr>{body}</table></div><h3>Databases</h3><ul>{dbs}</ul>'


def performance(root, tool, panel_id, species, open_panels):
    """Accuracy views, only for a panel whose board has passed every gate."""
    if panel_id not in open_panels:
        return ('<p class="note">Accuracy is not shown yet. It appears here by itself when this panel\'s leaderboard passes every gate '
                '(<a href="../#leaderboard">what is still waiting</a>). Nothing on this page says how good a tool is.</p>')
    rows = [r for r in read_tsv(Path(root) / "docs" / "leaderboard" / panel_id / "per_isolate.tsv") if r.get("tool") == tool]
    out = []
    for column, label in (("f1", "Base-level F1"), ("lw_bin_f1", "Length-weighted binning F1"), ("sample_cprr", "Isolate-level CPRR")):
        values = [(r["sample"], number(r.get(column))) for r in rows]
        if any(v is not None for _s, v in values):
            out.append(strip(values, "", label + " per isolate"))
    points = [(r["sample"], number(r.get("recall")), number(r.get("precision"))) for r in rows]
    points = [p for p in points if p[1] is not None and p[2] is not None]
    if points:
        dots = "".join(f'<circle cx="{40 + 300 * x:.1f}" cy="{320 - 300 * y:.1f}" r="4" fill="var(--accent)" opacity=".6"><title>{esc(s, 60)} ({esc(species.get(s, ""), 40)}): '
                       f'recall {x:.3f}, precision {y:.3f}</title></circle>' for s, x, y in points)
        out.append('<h3>Precision against recall</h3><figure class="zoom-me" style="max-width:26rem"><svg viewBox="0 0 360 360" role="img" aria-label="Precision against recall">'
                   '<rect x="40" y="20" width="300" height="300" fill="none" stroke="var(--line)"/>' + dots +
                   '<text x="190" y="350" font-size="12" text-anchor="middle" fill="var(--fg)">recall (0 to 1)</text>'
                   '<text x="14" y="170" font-size="12" text-anchor="middle" fill="var(--fg)" transform="rotate(-90 14 170)">precision (0 to 1)</text></svg></figure>')
    by = {}
    for r in rows:
        value = number(r.get("f1"))
        if value is not None:
            by.setdefault(species.get(r["sample"], "unknown"), []).append(value)
    if by:
        body = "".join(f"<tr><td>{esc(k)}</td><td>{len(v)}</td><td>{statistics.median(v):.3f}</td><td>{min(v):.3f}</td><td>{max(v):.3f}</td></tr>" for k, v in sorted(by.items()))
        out.append(f'<h3>F1 by species (scored isolates; description, not a ranking)</h3><div class="scroll"><table><tr><th>Species</th><th>Scored</th><th>Median</th><th>Lowest</th><th>Highest</th></tr>{body}</table></div>')
    if rows:
        body = "".join(f"<tr><td>{esc(r['sample'], 60)}</td><td>{esc(species.get(r['sample'], ''), 40)}</td><td>{esc(r.get('precision'), 12)}</td><td>{esc(r.get('recall'), 12)}</td><td>{esc(r.get('f1'), 12)}</td></tr>" for r in rows)
        out.append(f'<details><summary>All scored isolates (click a heading to sort)</summary><div class="scroll"><table><tr><th>Isolate</th><th>Species</th><th>Precision</th><th>Recall</th><th>F1</th></tr>{body}</table></div></details>')
    out.append(visuals.maps(visuals.read_tsv(Path(root) / "docs" / "leaderboard" / panel_id / "coverage.tsv"), species, tool))
    return "".join(out) or "<p>No per-isolate scores were saved with this board.</p>"


def published_panels(root, items, accepted_ids, today=None, allowed=frozenset()):
    """Panel ids whose board passes every gate."""
    found = set()
    if sum(done for _t, done in items) < len(items):
        return found
    import datetime
    rows = board.signoffs(root)
    for meta, table, problem in board.boards(root):
        if not problem and not [s for s in meta["submissions"] if s["id"] not in accepted_ids or s["id"] not in allowed]:
            if board.signed(meta["panel_id"], meta["leaderboard_sha256"], rows, today or datetime.date.today())[0]:
                found.add(meta["panel_id"])
    return found


def build(root, checkout, rows, items, site, today=None, allowed=frozenset()):
    """Write tools/<tool>.html for every tool with an accepted submission; returns {tool: file name}."""
    open_panels = published_panels(root, items, {r["submission_id"] for r in rows}, today, allowed)
    rows = [r for r in rows if r["submission_id"] in allowed]      # no page for a submitter who has not agreed to it
    by_tool = {}
    for row in rows:
        if SAFE.fullmatch(row["tool_id"]):
            by_tool.setdefault(row["tool_id"], []).append(row)
    target = Path(site) / "tools"
    target.mkdir(parents=True, exist_ok=True)
    names = {tool: f"{tool}.html" for tool in sorted(by_tool)}
    for tool, mine in sorted(by_tool.items()):
        parts = []
        for row in sorted(mine, key=lambda r: (r["panel_id"], r["added"], r["submission_id"])):
            payload, figures = load(checkout, row)
            species = species_of(root, row["panel_id"], row["panel_release"])
            samples = [r.get("sample_id") for r in payload.get("results", []) if r.get("status") == "completed"]
            figure = lambda key, scale=1.0: [(s, None if number(figures.get(s, {}).get(key)) is None else round(number(figures[s][key]) / scale, 2)) for s in samples]
            parts.append(f'<h2>{esc(row["panel_id"])} {esc(row["panel_release"])} · version {esc(row["tool_version"], 40)}</h2>'
                         + coverage(payload, species)
                         + "<h3>Accuracy</h3>" + performance(root, tool, row["panel_id"], species, open_panels)
                         + "<h2>What the run cost and produced</h2><p>Hardware differs between submitters: these figures are not comparable across submissions.</p>"
                         + strip(figure("runtime_seconds", 60), "minutes", "Run time per isolate") + strip(figure("peak_rss_kb", 1024 * 1024), "GB", "Peak memory per isolate")
                         + strip(figure("predicted_bp", 1000), "kbp", "Predicted plasmid sequence per isolate") + strip(figure("predicted_records"), "records", "Predicted records per isolate")
                         + "<h2>How it was run</h2>" + provenance(payload, row))
        links = " ".join(f'<a href="{n}">{esc(t, 40)}</a>' for t, n in names.items())
        (target / names[tool]).write_text(
            '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{esc(tool)} · OPBI</title><style>{CSS}</style></head><body><main class=\"wrap\"><nav><a href=\"../\">OPBI home</a><a href=\"../#submissions\">All submissions</a>{links}</nav>"
            f"<h1>{esc(tool)}</h1><p>Accepted means complete and traceable. It does not mean the results are correct.</p>{''.join(parts)}</main>"
            f'<script src="../zoom.js"></script><script>{SCRIPT}</script></body></html>\n', encoding="utf-8", newline="\n")
    return names
