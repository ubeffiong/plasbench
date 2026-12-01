"""`plasbench enrich-sheet`: add dates and places to a sample sheet that has none.

A sheet of your own isolates (plasbench intake, init-local) or a downloaded accession list carries accessions but no collection date, no release
date, no country. This asks NCBI for them, through the shared client (python/ncbi_client.py: pacing, retries, Retry-After), and writes a NEW sheet
(the input is never modified) with the columns

  collection_date, release_date (assembly first public), sra_first_public (the Illumina run's release date), geo_loc_name, country, host,
  isolation_source, isolation_source_category (a keyword guess, see categorise()), and biosample when the sheet lacked it.

A value the sheet already has is kept; only blanks are filled. Every answer is kept in a disk cache (one small JSON file per accession), so an
interrupted or repeated run fetches only what is missing, and a rerun after a network failure completes the blanks. Offline-safe: a failed lookup
leaves the cells blank and is reported; after 5 failures in a row NCBI is considered unreachable and the rest is left for the next run. The
filter options (`plasbench run --date-from ...`) then work on the enriched sheet.

Existing cells are copied exactly as written; comment lines are kept.
"""
from __future__ import annotations

import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
NEW_COLUMNS = ("collection_date", "release_date", "sra_first_public", "geo_loc_name", "country", "host", "isolation_source", "isolation_source_category")
GIVE_UP_AFTER = 5            # consecutive network failures


def _errors():
    from ncbi_client import PermanentError, TransientError
    return PermanentError, TransientError


# ---------------------------------------------------------------------------------------------------------------------- what NCBI says

def _day(text):
    """'2026/03/20 00:00' or '2026-03-20 14:33:12' -> '2026-03-20'; '' when there is none."""
    m = re.match(r"\s*(\d{4})[-/](\d{2})[-/](\d{2})", text or "")
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""


class NcbiSource:
    """The three lookups, over a client with `.get(url, params, as_json=...)` (ncbi_client.Client, or a fake in tests)."""

    def __init__(self, client):
        self.client = client

    def _uid(self, db, term):
        ids = self.client.get(EUTILS + "esearch.fcgi", {"db": db, "term": term, "retmax": 2, "retmode": "json"})["esearchresult"]["idlist"]
        if len(ids) != 1:
            raise _errors()[0](f"{term} is not a single {db} record at NCBI ({len(ids)} found)")
        return ids[0]

    def assembly(self, accession):
        uid = self._uid("assembly", f"{accession}[Assembly Accession]")
        r = self.client.get(EUTILS + "esummary.fcgi", {"db": "assembly", "id": uid, "retmode": "json"})["result"][uid]
        return {"release_date": _day(r.get("asmreleasedate_genbank") or r.get("seqreleasedate") or r.get("asmreleasedate_refseq")),
                "biosample": r.get("biosampleaccn", "")}

    def run(self, run):
        uid = self._uid("sra", f"{run}[Accession]")
        text = self.client.get(EUTILS + "efetch.fcgi", {"db": "sra", "id": uid, "rettype": "runinfo", "retmode": "text"}, as_json=False)
        import csv
        rows = [r for r in csv.DictReader(text.splitlines()) if r.get("Run") == run]
        if len(rows) != 1:
            raise _errors()[0](f"no run-info row for {run}")
        return {"sra_first_public": _day(rows[0].get("ReleaseDate", "")), "biosample": rows[0].get("BioSample", "")}

    def biosample(self, accession):
        uid = self._uid("biosample", f"{accession}[Accession]")
        text = self.client.get(EUTILS + "efetch.fcgi", {"db": "biosample", "id": uid, "retmode": "xml"}, as_json=False)
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise _errors()[1](f"unreadable BioSample record for {accession}: {exc}") from exc
        want = {"collection_date": "collection_date", "geo_loc_name": "geo_loc_name", "host": "host", "isolation_source": "isolation_source"}
        out = {k: "" for k in want}
        for a in root.iter("Attribute"):
            name = (a.get("harmonized_name") or a.get("attribute_name") or "").strip().lower()
            if name in want and not out[name]:
                out[name] = " ".join((a.text or "").split())
        return out


_FOOD = ("food", "meat", "milk", "cheese", "beef", "pork", "chicken meat", "retail", "vegetable", "fruit", "seafood", "fish", "egg", "dairy", "salad")
_ENV = ("soil", "water", "sediment", "sewage", "wastewater", "river", "lake", "sea", "environment", "sink", "surface", "air", "compost", "wetland")
_HUMAN = ("blood", "urine", "sputum", "wound", "swab", "clinical", "patient", "stool", "feces", "faeces", "rectal", "bronch", "cerebrospinal", "csf", "abscess",
          "tracheal", "pus", "throat", "nasal", "catheter", "tissue", "bile")
_ANIMAL = ("cattle", "bovine", "cow", "pig", "swine", "chicken", "poultry", "dog", "cat", "animal", "horse", "bird", "sheep", "goat", "turkey", "duck", "canine", "feline")


def categorise(isolation_source, host):
    """A keyword guess at the cohort's isolation_source_category (Food, Environmental, Human clinical, Animal, else Unclassified). Deliberately conservative."""
    s, h = (isolation_source or "").lower(), (host or "").lower()
    words = lambda text, keys: any(re.search(r"\b" + k, text) for k in keys)   # noqa: E731
    if words(s, _FOOD):
        return "Food"
    if words(s, _ENV) and not words(h, ("homo sapiens", "human")):
        return "Environmental"
    if "homo sapiens" in h or re.search(r"\bhuman\b", h) or words(s, _HUMAN):
        return "Human clinical"
    if words(h, _ANIMAL) or words(s, _ANIMAL):
        return "Animal"
    return "Unclassified"


# ---------------------------------------------------------------------------------------------------------------------- cache

class Cache:
    def __init__(self, folder):
        self.folder = Path(folder)

    def _path(self, kind, key):
        return self.folder / kind / (re.sub(r"[^A-Za-z0-9._-]", "_", key) + ".json")

    def get(self, kind, key):
        try:
            return json.loads(self._path(kind, key).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def put(self, kind, key, value):
        p = self._path(kind, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
        os.replace(tmp, p)


class Lookup:
    """Cached lookups with failure accounting. A permanent answer ('not found') is cached; a network failure is not."""

    def __init__(self, source, cache):
        self.source, self.cache = source, cache
        self.stats = {"fetched": 0, "from_cache": 0, "not_found": 0, "failed": 0, "not_attempted": 0}
        self.failures, self.consecutive, self.gave_up = [], 0, False

    def get(self, kind, key):
        if not key:
            return {}
        hit = self.cache.get(kind, key)
        if hit is not None:
            self.stats["from_cache"] += 1
            return {} if hit.get("_not_found") else hit
        if self.gave_up:
            self.stats["not_attempted"] += 1
            return {}
        permanent, transient = _errors()
        try:
            value = getattr(self.source, kind)(key)
        except permanent as exc:
            self.stats["not_found"] += 1
            self.cache.put(kind, key, {"_not_found": True, "reason": str(exc)[:200]})
            self.failures.append({"kind": kind, "key": key, "why": f"not found: {exc}"[:200]})
            self.consecutive = 0
            return {}
        except (transient, OSError, KeyError, ValueError) as exc:
            self.stats["failed"] += 1
            self.consecutive += 1
            self.failures.append({"kind": kind, "key": key, "why": f"network or reply problem: {exc}"[:200]})
            if self.consecutive >= GIVE_UP_AFTER:
                self.gave_up = True
            return {}
        self.consecutive = 0
        self.stats["fetched"] += 1
        self.cache.put(kind, key, value)
        return value


# ---------------------------------------------------------------------------------------------------------------------- the sheet

def enrich(source_path, out_path, source, cache_dir, progress=None):
    """Write the enriched copy of a sheet. Returns a report dict. `source` has assembly(acc), run(run) and biosample(acc)."""
    source_path, out_path = Path(source_path), Path(out_path)
    if out_path.resolve() == source_path.resolve():
        raise ValueError("--out is the input sheet: enrich-sheet never changes its input in place; choose another file")
    raw = source_path.read_bytes().decode("utf-8-sig")
    lines = [ln for ln in re.split(r"(?<=\n)", raw) if ln]
    eol = "\r\n" if any(ln.endswith("\r\n") for ln in lines[:5]) else "\n"
    pre, header, rows = [], None, []
    for ln in lines:
        if not ln.strip() or ln.lstrip().startswith("#"):
            if header is None:
                pre.append(ln.rstrip("\r\n"))
            continue
        if header is None:
            header = ln.rstrip("\r\n").split("\t")
        else:
            rows.append(ln.rstrip("\r\n").split("\t"))
    if header is None:
        raise ValueError(f"the sample sheet {source_path} has no header row")
    if not any(c in header for c in ("assembly_accession", "sra_run", "biosample")):
        raise ValueError(f"{source_path.name} has none of assembly_accession, sra_run or biosample, so there is nothing to look up at NCBI")
    cols = list(header) + [c for c in (*NEW_COLUMNS, "biosample") if c not in header]
    idx = {c: i for i, c in enumerate(cols)}
    lookup = Lookup(source, Cache(cache_dir))
    filled = {c: 0 for c in cols[len(header):]}
    table = []
    for n, row in enumerate(rows, 1):
        row = (row + [""] * len(header))[:len(header)] + [""] * (len(cols) - len(header))
        get = lambda c: row[idx[c]].strip() if c in idx else ""    # noqa: E731

        def put(c, v):
            if v and not get(c):
                row[idx[c]] = v
                filled[c] = filled.get(c, 0) + 1
        a = lookup.get("assembly", get("assembly_accession"))
        r = lookup.get("run", get("sra_run"))
        put("biosample", a.get("biosample") or r.get("biosample") or "")
        b = lookup.get("biosample", get("biosample"))
        put("release_date", a.get("release_date", ""))
        put("sra_first_public", r.get("sra_first_public", ""))
        for c in ("collection_date", "geo_loc_name", "host", "isolation_source"):
            put(c, b.get(c, ""))
        put("country", (get("geo_loc_name").split(":")[0].strip() if get("geo_loc_name") else ""))
        if b and not get("isolation_source_category"):
            put("isolation_source_category", categorise(get("isolation_source"), get("host")))
        table.append(row)
        if progress and n % 50 == 0:
            progress(f"{n} of {len(rows)} isolates")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(c + eol for c in pre) + "\t".join(cols) + eol + "".join("\t".join(r) + eol for r in table)
    tmp = out_path.with_name(out_path.name + ".tmp")
    tmp.write_bytes(body.encode("utf-8"))
    os.replace(tmp, out_path)
    report = {"input": str(source_path), "output": str(out_path), "rows": len(rows), "new_columns": cols[len(header):], "cells_filled": filled,
              "lookups": lookup.stats, "gave_up_offline": lookup.gave_up, "failures": lookup.failures[:50], "n_failures": len(lookup.failures),
              "cache": str(cache_dir)}
    (out_path.with_name(out_path.stem + ".enrich_report.json")).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def command(args, root, source=None) -> int:
    """plasbench enrich-sheet --samples FILE [--out FILE] [--cache DIR]"""
    path = Path(args.samples)
    if not path.is_file():
        print(f"[plasbench] ERROR: no sample sheet {path}", file=sys.stderr)
        return 2
    out = Path(args.out) if args.out else path.with_name(path.stem + ".enriched" + (path.suffix or ".tsv"))
    cache = Path(args.cache) if args.cache else out.with_name(out.stem + ".enrich_cache")
    if source is None:
        from . import netcheck
        try:
            netcheck.require(["ncbi"], action="plasbench enrich-sheet")
        except netcheck.NoInternet as exc:
            print(f"[plasbench] ERROR: {exc.message}", file=sys.stderr)
            return 3
        import ncbi_client
        email = ncbi_client.contact_email(getattr(args, "email", None))
        key = getattr(args, "api_key", None) or os.environ.get("NCBI_API_KEY") or ""
        source = NcbiSource(ncbi_client.Client(email=email, api_key=key, user_agent="PlasBench enrich-sheet"))
    try:
        report = enrich(path, out, source, cache, progress=lambda m: print(f"[plasbench] enrich-sheet: {m}", flush=True))
    except (ValueError, OSError) as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"[plasbench] enrich-sheet: wrote {report['output']} ({report['rows']} isolates; new columns: {', '.join(report['new_columns']) or 'none'})")
    print("[plasbench]   cells filled: " + ", ".join(f"{k} {v}" for k, v in report["cells_filled"].items()))
    s = report["lookups"]
    print(f"[plasbench]   lookups: {s['fetched']} from NCBI, {s['from_cache']} from the cache, {s['not_found']} not found, {s['failed']} failed, {s['not_attempted']} not attempted")
    if report["gave_up_offline"]:
        print("[plasbench]   NCBI stopped answering; the remaining lookups were skipped. Run the same command again to continue from the cache.", file=sys.stderr)
    for f in report["failures"][:5]:
        print(f"[plasbench]   {f['kind']} {f['key']}: {f['why']}", file=sys.stderr)
    print(f"[plasbench]   report: {Path(report['output']).with_name(Path(report['output']).stem + '.enrich_report.json')}")
    return 4 if (s["failed"] or s["not_attempted"]) else 0
