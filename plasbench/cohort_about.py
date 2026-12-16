"""The "About this cohort" card: what a cohort is, where it came from, why and how its isolates were chosen, what it can and cannot show.

One card is built from four sources and nothing is typed twice:
  * plasbench/cohort_notes.py   the curated words (purpose, origin, method, who decided and when, independence, use and limits);
  * the sheet and its lock      counted here: isolates, species, tiers, truth technology and strategy, independence of the truth, studies, depth, download size,
                                whether the lock still matches the sheet and the date it was made;
  * the selection or publication report (cohorts/<name>.selection.json, <name>.publication.json)
                                the origin, the numbered rules, the funnel (how many were available and how many passed each stage), why others failed, the limits;
  * cohorts/panels/*/panel.json the versioned panel(s) that use the sheet: release, status, intended use, independence claim, limitations.
Shown by the window (the New benchmark step that picks a cohort, and the Cohorts page) and printed by `plasbench cohorts info NAME`. Nothing is fetched from the network.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from . import cohort_info, cohort_notes

# How independent a row's truth is of the Illumina reads a tool is tested on: the rule of the headline (python/truth_provenance.independence), read from the two columns that record it.
INDEPENDENCE_WORDS = {
    "independent": "independent (long-read truth, polished with no reads or with independent reads)",
    "partially_independent": "partly independent (long-read truth polished with the benchmark's own reads)",
    "dependent": "not independent (short-read-first hybrid: shares the benchmark's assembly graph)",
    "unknown": "not recorded",
}


def _species(organism) -> str:
    from . import roots
    roots.ensure_python_on_path(None)
    import plasbench_common
    return plasbench_common.species_name(organism)


def independence_class(row: dict) -> str:
    from . import roots
    roots.ensure_python_on_path(None)
    import truth_provenance
    return truth_provenance.independence((row.get("truth_assembly_strategy") or "").strip(), (row.get("truth_polish_reads") or "").strip())[0]


def _panels(root: Path, name: str) -> list:
    out = []
    for path in sorted((root / "cohorts" / "panels").glob("*/*/panel.json")):
        try:
            panel = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if Path(str(panel.get("cohort_sheet", ""))).stem == name:
            out.append({"panel_id": panel.get("panel_id"), "release": panel.get("release"), "title": panel.get("title"), "status": panel.get("status"),
                        "task": panel.get("evaluation_task"), "track": panel.get("analysis_track"), "intended_use": panel.get("intended_use"),
                        "independence_claim": panel.get("independence_claim"), "limitations": panel.get("limitations") or [], "released_at": panel.get("released_at"),
                        "manifest": path.relative_to(root).as_posix()})
    return out


def _facts(info: dict, rows: list) -> dict:
    """What can be counted, from the sheet and its lock (nothing typed)."""
    s = info.get("summary") or {}
    facts = {"rows": info.get("n"), "kind": info.get("kind")}
    if info.get("kind") == "isolate":
        classes = Counter(independence_class(r) for r in rows)
        facts.update({"isolates": s.get("isolates"), "organism_names": s.get("species"), "bioprojects": s.get("bioprojects"), "plasmids_in_truth": s.get("plasmids_total"),
                      "tiers": s.get("truth_quality_tier"), "truth_technology": s.get("truth_technology"), "truth_strategy": s.get("truth_assembly_strategy"),
                      "organisms": (s.get("organism") or [])[:6], "countries": (s.get("country") or [])[:6], "read_depth": s.get("depth"),
                      "download_gb": s.get("download_estimate_gb"), "reads_gbases": s.get("read_gbases_total"),
                      "independence": [{"class": k, "label": INDEPENDENCE_WORDS[k], "n": classes.get(k, 0)} for k in INDEPENDENCE_WORDS if classes.get(k)]})
        studies = {}
        for r in rows:
            if independence_class(r) == "independent":
                studies.setdefault(_species(r.get("organism")), set()).add((r.get("cluster_key") or r.get("bioproject") or "").strip())
        facts["independent_studies_by_species"] = sorted(({"species": k, "studies": len(v)} for k, v in studies.items() if k), key=lambda x: -x["studies"])[:6]
    else:
        facts.update({"samples": s.get("samples"), "communities": s.get("communities")})
    species = ((info.get("selection") or {}).get("selected") or {}).get("species")
    if isinstance(species, int):
        facts["species"] = species       # counted by the selection run, by species and not by organism name
    lock = info.get("lock") or {}
    facts["lock"] = {"present": lock.get("present"), "matches_sheet": lock.get("matches_sheet"), "verified": lock.get("samples"), "errors": lock.get("errors")}
    return facts


def _selection(report: dict | None) -> dict | None:
    if not report:
        return None
    src = report.get("source") or {}
    return {"origin": src.get("origin"), "pool_rows": src.get("pool_rows"), "source_notes": src.get("source_notes"), "commands": src.get("commands"),
            "rules": [{"id": c.get("id"), "rule": c.get("rule")} for c in report.get("criteria") or []],
            "funnel": [{"stage": f.get("stage"), "n": f.get("n"), "note": f.get("note")} for f in report.get("funnel") or []],
            "failures": {k: v[:12] for k, v in (report.get("failures") or {}).items() if isinstance(v, list)}, "limits": report.get("limits") or [], "generated": report.get("generated")}


def _publication(report: dict | None) -> dict | None:
    if not report:
        return None
    return {"label": report.get("label"), "citation": report.get("citation"), "note": report.get("note"), "isolates": report.get("isolates"), "candidates": report.get("candidates"),
            "funnel": report.get("funnel") or [], "left_out": report.get("left_out") or [], "compare_command": report.get("compare_command"), "generated": report.get("generated"),
            "published_outcomes": report.get("published_tables") or []}


def _insertion_sequences(root: Path, name: str) -> dict:
    """The insertion sequence census of a cohort, from cohorts/<name>.is_census.json (python/is_census.py --cohort-card). Without the record
    nothing is counted: the card says so and shows no number, because "not searched" is never zero."""
    try:
        record = json.loads((root / "cohorts" / f"{name}.is_census.json").read_text(encoding="utf-8"))
        groups = record["groups"]
        measured, total = int(record["measured_isolates"]), int(record["cohort_isolates"])
    except (OSError, ValueError, KeyError, TypeError):
        return {"counted": False, "text": "Not counted for this cohort."}
    from . import roots
    roots.ensure_python_on_path(None)
    import is_census
    stale = record.get("sheet_sha256") != is_census.sheet_digest(root / "cohorts" / f"{name}.tsv")

    def group(key):
        g = groups.get(key) or {}
        return f"{g.get('plasmids', 0)} (from {g.get('studies', 0)} studies)"

    text = (f"{measured} of {total} isolates searched with {', '.join(record.get('callers') or []) or 'callers not recorded'}: {record.get('plasmids')} plasmids; "
            f"with an insertion sequence {group('is_bearing')}; with five or more {group('is_5_plus')}; with a resistance gene near one {group('arg_near_is')}.")
    if measured < total:
        text += f" The other {total - measured} isolates are not counted."
    if stale:
        text += " The sheet has changed since this was counted."
    return {"counted": True, "stale": stale, "decision": record.get("decision"), "text": text}


def next_steps(name: str, kind: str) -> list:
    if kind == "isolate":
        return [f"plasbench cohorts info {name}", f"plasbench cohort-summary --cohort {name}", f"plasbench run --cohort {name} --max-isolates 5",
                f"plasbench run --cohort {name} --independent-truth-only --max-isolates 40", f"plasbench validate-cohort --samples cohorts/{name}.tsv"]
    if kind == "metagenomic":
        return [f"plasbench cohorts info {name}", f"plasbench meta validate -s cohorts/{name}.tsv", "plasbench run --mode meta --cohort bmock12 -p predictions_meta"]
    return [f"plasbench cohorts info {name}"]


def about(root, name: str, info: dict | None = None) -> dict:
    """The About card of one cohort as a dict (see the module text). Raises FileNotFoundError for a name that is not a cohort sheet."""
    root = Path(root)
    info = info or cohort_info.info(root, name)
    notes = cohort_notes.ABOUT.get(name) or {}
    rows = cohort_info._sheet(root / "cohorts" / f"{name}.tsv")[2]     # every row: info["rows"] stops at 3000 for the window
    return {"name": name, "known": bool(notes), "title": notes.get("title") or name, "kind": notes.get("kind") or info.get("kind"),
            "why": notes.get("why", ""), "where_from": notes.get("where_from", ""), "how": notes.get("how", ""), "decided": notes.get("decided", ""),
            "grade": notes.get("grade", ""), "independence": notes.get("independence", ""), "use_for": notes.get("use_for", []), "not_for": notes.get("not_for", []),
            "limits": notes.get("limits", []), "docs": notes.get("docs", []), "facts": _facts(info, rows), "selection": _selection(info.get("selection")),
            "publication": _publication(info.get("publication")),
            "insertion_sequences": _insertion_sequences(root, name) if (notes.get("kind") != "metagenomic" and info.get("kind") == "isolate") else None, "panels": _panels(root, name), "next": next_steps(name, info.get("kind", "isolate")),
            "sheet": f"cohorts/{name}.tsv"}


def render_text(card: dict) -> str:
    """The card as plain text, for `plasbench cohorts info NAME`."""
    def lines(label, text):
        return [f"  {label}: {text}"] if text else []

    f = card["facts"]
    out = [f"ABOUT {card['name']} - {card['title']}  ({card['kind']})"]
    out += lines("Why it exists", card["why"]) + lines("Where it came from", card["where_from"]) + lines("How the isolates were chosen", card["how"])
    out += lines("Decided", card["decided"]) + lines("Evidence grade", card["grade"]) + lines("Independence of the truth", card["independence"])
    if f.get("kind") == "isolate":
        out.append(f"  What is in it: {f.get('isolates')} isolates, {str(f['species']) + ' species' if f.get('species') else str(f.get('organism_names')) + ' distinct organism names'}, {f.get('bioprojects')} BioProjects, {f.get('plasmids_in_truth')} plasmids in the truth")
        if f.get("independence"):
            out.append("  Truth independence of the reads: " + "; ".join(f"{i['n']} {i['label']}" for i in f["independence"]))
    if card.get("insertion_sequences"):
        out.append("  Insertion sequences on the plasmids: " + card["insertion_sequences"]["text"])
    lock = f.get("lock") or {}
    out.append("  Verification lock: " + ("none" if not lock.get("present") else f"{lock.get('verified')} verified" + ("" if lock.get("matches_sheet") else ", but the sheet changed since")))
    if card["use_for"]:
        out.append("  Use it for: " + "; ".join(card["use_for"]))
    if card["not_for"]:
        out.append("  Do not use it for: " + "; ".join(card["not_for"]))
    for text in card["limits"]:
        out.append(f"  Limit: {text}")
    sel = card.get("selection")
    if sel:
        out.append(f"  Selection: {sel.get('origin') or ''}")
        out += [f"    {i + 1}. {r['rule']}" for i, r in enumerate(sel["rules"])]
        out += [f"    funnel: {x['stage']}: {x['n']}" for x in sel["funnel"]]
        for stage, reasons in sel["failures"].items():
            out += [f"    not taken ({stage}): {r['reason']}: {r['n']}" for r in reasons[:4]]
        out += [f"    caveat: {t}" for t in sel["limits"]]
    pub = card.get("publication")
    if pub:
        out.append(f"  Publication: {pub.get('citation') or pub.get('label')}")
        if pub.get("compare_command"):
            out.append(f"    compare: {pub['compare_command']}")
    for p in card["panels"]:
        out.append(f"  Panel {p['panel_id']} {p['release']}: {p['status']}; independence claim {p['independence_claim']}")
    if card["docs"]:
        out.append("  Read more: " + ", ".join(card["docs"]))
    out.append("  Next: " + " | ".join(card["next"][:3]))
    return "\n".join(out)
