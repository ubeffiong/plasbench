#!/usr/bin/env python3
"""The shipped AMR truth store (cohorts/amr_truth/) and its automatic pickup by a run. See docs/AMR_CURATION.md.

One genome has two files: <accession>.truth_amr.tsv and <accession>.provenance.json (written by python/amr_truth_curation.py). An entry is
tied to the exact reference by its assembly accession AND the SHA-256 of the reference FASTA, because the coordinates are only true for those bytes.

Pickup copies a matching entry to data/<sample>/truth_amr.tsv only when the entry is intact, its tier is curated or curated_double, and the
user has no truth_amr.tsv of their own. What happened is written to data/<sample>/amr_truth_pickup.json, which is also how a copy made by
PlasBench is told from a user's file: a copy that no longer belongs (pickup off, entry gone or damaged, reference changed) is removed, and a
copy somebody edited is never deleted. A draft is never used.

Standard library only.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate_amr_truth as vat  # noqa: E402
from plasbench_common import sha256  # noqa: E402

TIERS = ("draft", "curated", "curated_double")
USABLE = ("curated", "curated_double")
CURATORS_PER_TIER = {"draft": 0, "curated": 1, "curated_double": 2}
ACCESSION = re.compile(r"^GC[AF]_\d{9}\.\d+$")
PROVENANCE_SUFFIX = ".provenance.json"
TRUTH_SUFFIX = ".truth_amr.tsv"
RECORD = "amr_truth_pickup.json"
SCHEMA = "1"
DEFAULT_STORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cohorts", "amr_truth")

# Names that are not a person. One of these words anywhere in the name is enough.
PLACEHOLDER_TOKENS = {"test", "tester", "testing", "placeholder", "curator", "reviewer", "example", "dummy", "fake", "anonymous", "anon", "unknown",
                      "tbd", "todo", "name", "yourname", "admin", "user", "demo", "sample", "someone", "nobody", "none", "foo", "bar", "automated",
                      "claude", "chatgpt", "gpt", "copilot", "gemini", "assistant", "bot", "llm"}
PLACEHOLDER_NAMES = {"john doe", "jane doe", "a n other"}


def name_key(name):
    """A person's name for comparison: case, punctuation, spacing and word order ('Okafor, Ada' = 'ada okafor') do not make a second person."""
    return " ".join(sorted(re.findall(r"[^\W_]+", (name or "").casefold())))


def placeholder_reason(name):
    """Why `name` cannot be a curator, or '' when it can."""
    words = re.findall(r"[^\W\d_]+", (name or "").casefold())
    if sum(len(w) for w in words) < 3 or "<" in name or ">" in name:
        return "is empty, too short or a template"
    if " ".join(words) in PLACEHOLDER_NAMES or PLACEHOLDER_TOKENS.intersection(words):
        return "looks like a placeholder, test or assistant name"
    return ""


def curator_problem(tier, curators):
    """The reason these curators do not support this tier, or ''."""
    need = CURATORS_PER_TIER[tier]
    if len(curators) != need:
        return f"tier {tier} needs exactly {need} named curator(s), got {len(curators)}"
    for name in curators:
        why = placeholder_reason(name)
        if why:
            return f"curator name {name!r} {why}"
    if len({name_key(n) for n in curators}) != need:
        return "curated_double needs two different people; the same name was given twice"
    return ""


def entry_paths(store, accession):
    return os.path.join(store, accession + TRUTH_SUFFIX), os.path.join(store, accession + PROVENANCE_SUFFIX)


def load_entry(store, accession):
    """The entry of `accession` as a dict with 'problem' ('' when intact)."""
    truth, record = entry_paths(store, accession)
    entry = {"accession": accession, "truth": truth, "provenance": {}, "problem": ""}
    try:
        with open(record, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as exc:
        entry["problem"] = f"provenance record unreadable: {exc}"
        return entry
    entry["provenance"] = data
    tier, curators = data.get("tier"), data.get("curators")
    if data.get("schema_version") != SCHEMA:
        entry["problem"] = "provenance schema_version is not " + SCHEMA
    elif data.get("accession") != accession or not ACCESSION.match(accession):
        entry["problem"] = "provenance accession is invalid or differs from the file name"
    elif not re.match(r"^[0-9a-f]{64}$", str(data.get("reference_sha256"))):
        entry["problem"] = "provenance has no reference SHA-256"
    elif tier not in TIERS or not isinstance(curators, list) or not all(isinstance(n, str) for n in curators):
        entry["problem"] = "provenance tier or curators are invalid"
    elif curator_problem(tier, curators):
        entry["problem"] = curator_problem(tier, curators)
    elif not data.get("date") or not data.get("database_versions"):
        entry["problem"] = "provenance has no date or database versions"
    elif not os.path.isfile(truth):
        entry["problem"] = "truth file is missing"
    elif sha256(truth) != data.get("truth_sha256"):
        entry["problem"] = "truth file differs from the checksum in its provenance record"
    return entry


def entries(store):
    """Every entry of the store, including a truth file without a record."""
    if not os.path.isdir(store):
        return []
    names = set()
    for name in os.listdir(store):
        for suffix in (PROVENANCE_SUFFIX, TRUTH_SUFFIX):
            if name.endswith(suffix):
                names.add(name[:-len(suffix)])
    return [load_entry(store, name) for name in sorted(names)]


def match(store, accession, reference_sha):
    """(status, detail, entry): may an entry be used for this reference? status: ready, no_entry, no_accession, mismatch, damaged or draft_ignored."""
    accession = "" if accession in (None, "NA") else accession.strip()
    found = [e for e in entries(store) if e["accession"] == accession or e["provenance"].get("reference_sha256") == reference_sha]
    if not found:
        return ("no_entry", "the store has no entry for this reference", None) if accession else ("no_accession", "the sample has no assembly accession", None)
    broken = [e for e in found if e["problem"]]
    if broken:
        return "damaged", "; ".join(f"{e['accession']}: {e['problem']}" for e in broken), None
    exact = [e for e in found if e["accession"] == accession and e["provenance"]["reference_sha256"] == reference_sha]
    if not exact:
        why = "; ".join(f"entry {e['accession']} is for reference sha256 {e['provenance']['reference_sha256'][:12]}" for e in found)
        return "mismatch", f"{why}; this sample is {accession or 'without an accession'} with sha256 {reference_sha[:12]}", None
    entry = exact[0]
    if entry["provenance"]["tier"] not in USABLE:
        return "draft_ignored", f"entry {accession} is a {entry['provenance']['tier']}; only curated entries are used as truth", entry
    return "ready", "", entry


def read_record(sample_dir):
    try:
        with open(os.path.join(sample_dir, RECORD), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _release_previous(sample_dir, previous, reference_sha):
    """Take back a copy an earlier pickup made. Unchanged: remove it. Altered and the reference changed: set it aside. Otherwise it is the user's now."""
    target = os.path.join(sample_dir, "truth_amr.tsv")
    installed = previous.get("installed_sha256")
    if not installed or not os.path.isfile(target):
        return ""
    if sha256(target) == installed:
        os.remove(target)
        return ""
    if previous.get("reference_sha256") != reference_sha:
        aside = target + ".set-aside"
        os.replace(target, aside)
        return f"the reference changed and the installed truth_amr.tsv had been altered; it was moved to {os.path.basename(aside)}"
    return "the installed truth_amr.tsv was edited; it is now treated as your own file"


def pickup(sample_dir, accession, store=DEFAULT_STORE, enabled=True):
    """Install (or withdraw) the store's truth for one sample; return the record written to <sample_dir>/amr_truth_pickup.json."""
    reference = os.path.join(sample_dir, "reference.fna")
    target = os.path.join(sample_dir, "truth_amr.tsv")
    reference_sha = sha256(reference) if os.path.isfile(reference) else ""
    note = _release_previous(sample_dir, read_record(sample_dir), reference_sha)
    record = {"status": "disabled", "detail": "AMR_TRUTH_PICKUP=0", "accession": "" if accession == "NA" else accession, "reference_sha256": reference_sha}
    if enabled:
        status, detail, entry = match(store, accession, reference_sha) if reference_sha else ("no_entry", "no reference.fna", None)
        if os.path.exists(target):
            detail = "your own truth_amr.tsv is used and was not changed" + (f" (store: {status}; {detail})" if status not in ("no_entry", "no_accession") else "")
            record.update(status="user_file", detail=detail, store_status=status)
        else:
            record.update(status=status, detail=detail)
            if status == "ready":
                try:
                    vat.validate(entry["truth"], os.path.join(sample_dir, "truth.tsv"))
                    with open(entry["truth"], "rb") as handle:
                        content = handle.read()
                    with open(target, "xb") as handle:          # never over an existing file
                        handle.write(content)
                    info = entry["provenance"]
                    record.update(status="installed", detail=f"{info['tier']} truth from the store", tier=info["tier"], curators=info["curators"],
                                  date=info["date"], database_versions=info["database_versions"], installed_sha256=sha256(target))
                except (OSError, ValueError, KeyError) as exc:
                    record.update(status="invalid_for_run", detail=f"the store entry does not fit this sample's truth.tsv: {exc}")
    if note:
        record["note"] = note
    if os.path.isdir(sample_dir):
        path = os.path.join(sample_dir, RECORD)
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as handle:
            json.dump(record, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(path + ".tmp", path)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    check = sub.add_parser("check", help="Check every entry of the store.")
    check.add_argument("--store", default=DEFAULT_STORE)
    pick = sub.add_parser("pickup", help="Used by stages 2 and 5 for one sample.")
    pick.add_argument("--sample-dir", required=True)
    pick.add_argument("--accession", default="")
    pick.add_argument("--store", default="")
    pick.add_argument("--enabled", default="1", choices=("0", "1"))
    args = parser.parse_args(argv)
    if args.action == "check":
        found = entries(args.store)
        for entry in found:
            info = entry["provenance"]
            if entry["problem"]:
                print(f"DAMAGED {entry['accession']}: {entry['problem']}")
            else:
                print(f"OK      {entry['accession']}: tier {info['tier']}, curators {', '.join(info['curators']) or 'none'}, {info['date']}")
        print(f"{len(found)} entry(ies) in {args.store}")
        return 1 if any(e["problem"] for e in found) else 0
    record = pickup(args.sample_dir, args.accession, args.store or DEFAULT_STORE, args.enabled == "1")
    name = os.path.basename(os.path.normpath(args.sample_dir))
    if record.get("note"):
        print(f"WARNING: {name}: {record['note']}", file=sys.stderr)
    if record["status"] in ("mismatch", "damaged", "invalid_for_run", "draft_ignored"):
        print(f"WARNING: {name}: AMR truth store entry NOT used ({record['status']}): {record['detail']}", file=sys.stderr)
    elif record["status"] == "installed":
        print(f"{name}: AMR truth from the store: {record['tier']}, curators {', '.join(record['curators'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
