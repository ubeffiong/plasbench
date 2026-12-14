"""Build the public OPBI site from docs/initiative/ (.github/workflows/opbi-site.yml publishes it to the gh-pages branch).

    python .github/pages/build.py --out site --submissions PATH_TO_CHECKOUT [--repository owner/name]

index.html is filled from the repositories (status.py); the documents listed in PAGES are rendered with GitHub's Markdown API (needs `gh`, signed in or GH_TOKEN).
A document that is not listed in PAGES is never published, and links to it are removed from the pages that are.
"""
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "python"))
import opbi_consent  # noqa: E402
import reviews  # noqa: E402
import status  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
md_dir = ROOT / "docs" / "initiative"
site = pathlib.Path(sys.argv[sys.argv.index("--out") + 1]).resolve()
PAGES = {"README.md": ("specification.html", "Programme specification"),
         "PARTNER_CONTRIBUTOR_BRIEF.md": ("partner-brief.html", "Partner and contributor brief"),
         "PEAP_CHARTER.md": ("peap.html", "PlasBench Early Access Pilot"),
         "peap/INVITATION.md": ("peap-invitation.html", "PEAP invitation"),
         "peap/PILOT_GUIDE.md": ("peap-guide.html", "PEAP participant guide"),
         "peap/RETURN_FILE_SPEC.md": ("peap-return-file.html", "PEAP return file specification"),
         "peap/PACKAGE.md": ("peap-package.html", "PEAP Pilot Package")}
UNPUBLISHED = ["FUNDER_CONCEPT_NOTE.md"]      # shared directly with funders, never on the site


def drop_links(markdown):
    """Remove links to unpublished documents, with the separator or lead-in that goes with them."""
    for name in UNPUBLISHED:
        link = rf"\[[^\]]*\]\({re.escape(name)}\)"
        markdown = re.sub(rf"Companion documents:\s*{link}\s*·\s*", "Companion document: ", markdown)
        markdown = re.sub(rf"\s*·\s*{link}|{link}\s*·\s*", "", markdown)
        assert name not in markdown, f"a link to {name} is written in a way this builder cannot remove"
    return markdown


CSS = """:root{color-scheme:light;--bg:#f6f8fb;--panel:#fff;--fg:#122033;--muted:#52627a;--line:#d5deea;--accent:#0b6e99;--open:#b4620a;--soft:#e7f2f8}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0d1624;--panel:#131f31;--fg:#e8eef7;--muted:#9fb0c8;--line:#26364f;--accent:#5cc3ec;--open:#f0a54a;--soft:#16293d}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.65 Inter,system-ui,sans-serif}
.wrap{max-width:60rem;margin:0 auto;padding:1.5rem 16px 3rem}
nav{display:flex;flex-wrap:wrap;gap:.4rem 1.2rem;padding-bottom:.8rem;border-bottom:1px solid var(--line);font-size:.93rem}
nav a[aria-current]{font-weight:700;color:var(--fg);text-decoration:none}
a{color:var(--accent)}
.draft{border:1px solid var(--open);color:var(--open);padding:.5rem .8rem;border-radius:6px;font-size:.9rem;margin:1rem 0}
h1,h2,h3,h4{font-family:"Space Grotesk",system-ui,sans-serif;line-height:1.2;margin:2rem 0 .6rem}
h1{font-size:clamp(1.7rem,4.5vw,2.4rem);margin-top:1rem}
h2{border-bottom:1px solid var(--line);padding-bottom:.3rem}
table{display:block;overflow-x:auto;border-collapse:collapse;font-size:.92rem;max-width:100%}
th,td{border:1px solid var(--line);padding:.45rem .65rem;text-align:left;vertical-align:top;background:var(--panel)}
th{background:var(--soft)}
pre{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:1rem;overflow-x:auto;font-size:.85rem}
pre.mermaid{background:#fff;color:#122033;text-align:center}
code{font-family:"IBM Plex Mono",ui-monospace,monospace;font-size:.9em}
blockquote{margin:1rem 0;padding:.4rem 1rem;border-left:4px solid var(--accent);background:var(--soft)}
hr{border:0;border-top:1px solid var(--line);margin:2rem 0}
details{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:.6rem 1rem}
.brand{display:inline-block;background:#fff;border-radius:8px;padding:.35rem .7rem;margin-bottom:1rem;line-height:0}
.brand img{width:min(14rem,60vw);height:auto}"""
# the white plate behind the logo keeps its dark lettering readable in a dark theme
BRAND = '<a class="brand" href="./"><img src="plasbench-logo.png" width="1600" height="320" alt="PlasBench"></a>'


def slug(text):
    return re.sub(r"[^\w\- ]", "", html.unescape(re.sub(r"<[^>]+>", "", text)).strip().lower()).replace(" ", "-")


def render(markdown):
    done = subprocess.run(["gh", "api", "markdown", "--input", "-"], input=json.dumps({"text": markdown, "mode": "markdown"}).encode("utf-8"),
                          capture_output=True, check=True)
    return done.stdout.decode("utf-8")


site.mkdir(parents=True, exist_ok=True)
problems = []
for source, (name, title) in PAGES.items():
    text = drop_links((md_dir / source).read_text(encoding="utf-8"))
    diagrams = []

    def keep(match):
        diagrams.append(match.group(1))
        return f"OPBIDIAGRAM{len(diagrams) - 1}X"

    text = re.sub(r"```mermaid\n(.*?)```", keep, text, flags=re.S)
    body = render(text)
    for number, diagram in enumerate(diagrams):
        marker = f"OPBIDIAGRAM{number}X"
        block = f'<pre class="mermaid">{html.escape(diagram, quote=False)}</pre>'
        body, count = re.subn(rf"<p[^>]*>\s*{marker}\s*</p>", lambda m: block, body)
        assert count == 1, (source, marker)
    # heading ids, so that the contents list works
    body = re.sub(r"<(h[1-6])[^>]*>(.*?)</\1>", lambda m: f'<{m.group(1)} id="{slug(m.group(2))}">{m.group(2)}</{m.group(1)}>', body, flags=re.S)
    body = body.replace('href="#user-content-', 'href="#')
    for other, (target, _) in PAGES.items():
        # a link may be written from the document's own folder: PEAP_CHARTER.md says peap/X.md, a PEAP page says X.md or ../PEAP_CHARTER.md
        for written in {other, other.rsplit("/", 1)[-1] if source.startswith("peap/") else other, "../" + other if "/" not in other else other}:
            body = body.replace(f'href="{written}"', f'href="{target}"').replace(f'href="{written}#', f'href="{target}#')

    links = ['<a href="./">OPBI home</a>'] + [f'<a href="{n}"' + (' aria-current="page"' if n == name else "") + f">{t}</a>" for s, (n, t) in PAGES.items() if "/" not in s]    # the PEAP pages are reached from the PEAP page
    script = '<script src="zoom.js"></script>'
    if diagrams:      # the diagrams are drawn first, then made expandable
        script += ('<script type="module">import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs";'
                   'mermaid.initialize({startOnLoad:false,theme:"neutral"});await mermaid.run();window.opbiZoom();</script>')
    (site / name).write_text(
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{title} · Open Plasmid Benchmarking Initiative</title>\n"
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&family=IBM+Plex+Mono&display=swap">\n'
        f"<style>\n{CSS}\n</style>\n</head>\n<body>\n<main class=\"wrap\">\n{BRAND}\n<nav>{''.join(links)}</nav>\n"
        '<div class="draft">Draft for review. Everything here is a proposal.</div>\n'
        f"{body}\n</main>\n{script}\n</body>\n</html>\n", encoding="utf-8", newline="\n")
    problems += [f"{name}: broken anchor {h}" for h in re.findall(r'href="(#[^"]+)"', body) if f'id="{h[1:]}"' not in body]
    problems += [f"{name}: unrewritten link {h}" for h in re.findall(r'href="([^"]*\.md)"', body) if not h.startswith("http")]
    print("built", name, "with", len(diagrams), "diagrams")

def option(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


try:
    checkout = option("--submissions")
    if not checkout:
        raise status.StatusError("--submissions PATH is required")
    def consent_issues():
        kept = option("--consents")
        if kept:
            return json.loads(pathlib.Path(kept).read_text(encoding="utf-8"))
        return opbi_consent.fetch_issues(option("--repository", "ubeffiong/plasbench-submissions"))

    saved = option("--reviews")
    issues = json.loads(pathlib.Path(saved).read_text(encoding="utf-8")) if saved else reviews.fetch(option("--review-repository", "ubeffiong/plasbench"))
    landing = status.landing(ROOT, pathlib.Path(__file__).with_name("index.html").read_text(encoding="utf-8"), pathlib.Path(checkout),
                             option("--repository", "ubeffiong/plasbench-submissions"), issues,
                             site=site if option("--drilldown") == "public" else None, consent_issues=consent_issues())      # tool pages and plasmid explorer: off unless asked for
except (status.StatusError, reviews.ReviewError, opbi_consent.ConsentError) as exc:
    sys.exit(f"ERROR: {exc}")
(site / "index.html").write_text(landing, encoding="utf-8", newline="\n")
if option("--needs-review"):
    pathlib.Path(option("--needs-review")).write_text("".join(f"{x}\n" for x in status.landing.needs_review), encoding="utf-8")
shutil.copyfile(pathlib.Path(__file__).with_name("zoom.js"), site / "zoom.js")
shutil.copyfile(ROOT / "docs" / "images" / "plasbench-logo.png", site / "plasbench-logo.png")
(site / ".nojekyll").write_text("", encoding="utf-8")
if problems:
    sys.exit("\n".join(problems))
