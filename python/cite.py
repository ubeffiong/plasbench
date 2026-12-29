#!/usr/bin/env python3
"""Print the block a tool paper should use to cite a PlasBench result.

A PlasBench number is only citable together with the software release that produced it, the cohort
it was scored on and the tools and scoring version involved. This reads the release from
CITATION.cff (version, DOI, date) and, when given, a run's `run_manifest.json` (software version,
scoring version, the data id and sample-sheet checksum of the cohort, and each tool's version) and
a cohort `*.lock.json` (its name and sample-sheet checksum), and prints one block:

  text    a paragraph to paste into a methods section (default)
  bibtex  a @software entry for the release
  json    the same facts as data

It never invents a fact: a field it cannot find is printed as `not recorded`, and a run made with a
different PlasBench version from the one in CITATION.cff is flagged, because the DOI then names a
release the run did not use. The block ends with the neutrality statement: developers may run
their own tool and the protocol is published before results. Standard library only.
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOT_RECORDED = "not recorded"
NEUTRALITY = ("Tool developers may run their own tool through PlasBench; the protocol is published before any results, and a result from a tool's own "
              "author is labelled as such, not treated as independent.")


def read_citation(path):
    """The release facts of CITATION.cff: title, version, doi, date-released and the author names. A line-based reader for the few top-level keys used."""
    facts, authors, family = {}, [], None
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            match = re.match(r'^(title|version|doi|date-released|repository-code):\s*"?([^"#]*?)"?\s*(#.*)?$', line)
            if match:
                facts[match.group(1)] = match.group(2).strip()
            m = re.match(r'^\s+-?\s*family-names:\s*"?([^"]+)"?\s*$', line)
            if m:
                family = m.group(1).strip()
            m = re.match(r'^\s+given-names:\s*"?([^"]+)"?\s*$', line)
            if m and family is not None:
                authors.append(f"{family}, {m.group(1).strip()}")
                family = None
    facts["authors"] = authors
    return facts


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def gather(citation, manifest=None, lock=None, lock_name=None):
    facts = {"title": citation.get("title") or NOT_RECORDED, "version": citation.get("version") or NOT_RECORDED, "doi": citation.get("doi") or NOT_RECORDED,
             "released": citation.get("date-released") or NOT_RECORDED, "url": citation.get("repository-code") or NOT_RECORDED, "authors": citation.get("authors") or []}
    manifest = manifest or {}
    data = manifest.get("data_version") or {}
    facts["run"] = {"plasbench_version": manifest.get("tool_version") or NOT_RECORDED, "scoring_version": manifest.get("scoring_version") or NOT_RECORDED,
                    "data_id": data.get("data_id") or NOT_RECORDED, "panel_id": data.get("panel_id") or NOT_RECORDED,
                    "sample_sheet_sha256": data.get("sample_sheet_sha256") or NOT_RECORDED, "from_manifest": bool(manifest)}
    tools = {}
    for name, record in sorted((manifest.get("tools") or {}).items()):
        if isinstance(record, dict) and record.get("available"):
            tools[name] = record.get("version") or NOT_RECORDED
    facts["run"]["tools"] = tools
    facts["cohort"] = {"lock": lock_name or NOT_RECORDED, "sample_sheet": (lock or {}).get("sample_sheet") or NOT_RECORDED,
                       "sample_sheet_sha256": (lock or {}).get("sample_sheet_sha256") or NOT_RECORDED, "from_lock": bool(lock)}
    notes = []
    run_version = facts["run"]["plasbench_version"]
    if manifest and run_version != NOT_RECORDED and facts["version"] != NOT_RECORDED and run_version != facts["version"]:
        notes.append(f"The run was made with PlasBench {run_version}, but CITATION.cff names release {facts['version']}: cite the release that produced the run, not this DOI.")
    if lock and manifest and facts["cohort"]["sample_sheet_sha256"] != NOT_RECORDED and facts["run"]["sample_sheet_sha256"] != NOT_RECORDED \
            and facts["cohort"]["sample_sheet_sha256"] != facts["run"]["sample_sheet_sha256"]:
        notes.append("The run's sample sheet does not match the cohort lock's checksum: the run was not scored on this cohort as locked.")
    if not manifest:
        notes.append("No run manifest was given: the run's software version, scoring version, data id and tool versions are not recorded here.")
    if not lock:
        notes.append("No cohort lock was given: the cohort is not recorded here.")
    facts["notes"] = notes
    return facts


def render_text(f):
    run, cohort = f["run"], f["cohort"]
    tools = ", ".join(f"{n} {v}" for n, v in run["tools"].items()) or NOT_RECORDED
    lines = [f"Cite the software: {', '.join(f['authors']) or NOT_RECORDED}. {f['title']}, version {f['version']} ({f['released']}). doi:{f['doi']}. {f['url']}",
             f"Cohort: {cohort['lock']} (sample sheet {cohort['sample_sheet']}, sha256 {cohort['sample_sheet_sha256']}).",
             f"Run: PlasBench {run['plasbench_version']}, scoring version {run['scoring_version']}, data id {run['data_id']}, panel {run['panel_id']}.",
             f"Tools: {tools}.", NEUTRALITY]
    lines += [f"NOTE: {n}" for n in f["notes"]]
    return "\n".join(lines)


def render_bibtex(f):
    year = f["released"][:4] if re.match(r"\d{4}", f["released"]) else ""
    key = "plasbench" + (year or "")
    fields = [("title", f["title"]), ("author", " and ".join(f["authors"])), ("version", f["version"]), ("year", year), ("doi", f["doi"]), ("url", f["url"])]
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v and v != NOT_RECORDED)
    return f"@software{{{key},\n{body}\n}}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--citation", default=os.path.join(ROOT, "CITATION.cff"))
    ap.add_argument("--manifest", help="a run's run_manifest.json")
    ap.add_argument("--cohort-lock", help="a cohort's *.lock.json")
    ap.add_argument("--format", choices=("text", "bibtex", "json"), default="text")
    args = ap.parse_args(argv)
    try:
        citation = read_citation(args.citation)
        manifest = read_json(args.manifest) if args.manifest else None
        lock = read_json(args.cohort_lock) if args.cohort_lock else None
    except (OSError, ValueError) as exc:
        print(f"cannot read an input: {exc}", file=sys.stderr)
        return 2
    facts = gather(citation, manifest, lock, os.path.basename(args.cohort_lock) if args.cohort_lock else None)
    print({"text": render_text, "bibtex": render_bibtex, "json": lambda x: json.dumps(x, indent=2)}[args.format](facts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
