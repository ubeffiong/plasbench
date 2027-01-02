#!/usr/bin/env python3
"""
maintenance_hmm.py -- partition and toxin-antitoxin genes of a plasmid bin without Bakta or Prokka

python/bin_scorecard.py looks for partition (par) and toxin-antitoxin genes by exact gene name in a protein annotation. Bakta and Prokka are optional and Bakta's database is
large, so without them that check said "not measured". This module is the fallback: prodigal calls the proteins and hmmsearch scores them against a small set of Pfam families
(config/maintenance_families.tsv) with each family's own gathering threshold (--cut_ga). It is a DOMAIN search, weaker than a gene name: broad families (MinD/ParA-like, PIN) also occur
on chromosomes, so the table says how specific each is, and a hit supports a maintenance system without proving one. Pfam is CC0 (InterPro).

  maintenance_hmm.py fetch  [--dir DIR]       download and verify the family HMMs into DIR (default $PLASBENCH_DB_DIR/maintenance, else ~/.plasbench/databases/maintenance)
  maintenance_hmm.py search --fasta F [--hmm H] [--threads N]    print the symbols found per record
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plasbench_common import net_require, read_tsv_rows  # noqa: E402

FAMILIES_PATH = Path(__file__).resolve().parent.parent / "config" / "maintenance_families.tsv"
API = "https://www.ebi.ac.uk/interpro/api/entry/pfam/{accession}?annotation=hmm"
EVALUE = "1e-5"


def load_families(path=FAMILIES_PATH):
    """{accession: {"pfam_name", "symbol", "role", "specificity"}}"""
    return {r["accession"]: r for r in read_tsv_rows(str(path), missing=list)}


def default_dir():
    return Path(os.environ.get("PLASBENCH_DB_DIR", str(Path.home() / ".plasbench" / "databases"))) / "maintenance"


def default_hmm():
    """MAINTENANCE_HMM, else <db dir>/maintenance/maintenance.hmm; None when absent."""
    given = os.environ.get("MAINTENANCE_HMM", "").strip()
    path = Path(given) if given else default_dir() / "maintenance.hmm"
    return path if path.is_file() else None


def hmm_header(text):
    """(name, accession without version) from the NAME and ACC lines of one HMM, or ('', '')."""
    name = re.search(r"^NAME\s+(\S+)", text, re.M)
    acc = re.search(r"^ACC\s+(PF\d+)", text, re.M)
    return (name.group(1) if name else ""), (acc.group(1) if acc else "")


def download(accession, opener=urllib.request.urlopen):
    """The HMM text of one Pfam family. Raises OSError on a network failure. Replaced by the tests."""
    with opener(API.format(accession=accession), timeout=60) as response:
        return gzip.decompress(response.read()).decode("utf-8")


def fetch_one(accession, fetcher, tries=3, pause=3.0):
    """(HMM text, '') for one family, or ('', why it is unavailable). InterPro answered HTTP 404 for PF06296 on one day and 200 on the next, so a 404 is tried `tries` times like any other
    network error; only a 404 on every try marks the family unavailable (skipped and recorded). Any other error that lasts is raised, because a family skipped for a passing network
    fault would silently shrink the search."""
    for attempt in range(tries):
        try:
            return fetcher(accession), ""
        except OSError as error:
            last = attempt + 1 == tries
            if getattr(error, "code", None) == 404:
                if last:
                    return "", f"InterPro answered HTTP 404 for its HMM on {tries} tries"
            elif last:
                raise
            time.sleep(pause)
    return "", ""


def fetch(directory=None, families=None, fetcher=download, pause=3.0):
    """Download every family, check that the accession and the Pfam name in the file are the ones the table lists, and write maintenance.hmm and maintenance.sources.json.
    A family InterPro has no HMM for is skipped and listed under `unavailable` in maintenance.sources.json with a warning; the search then runs without it.
    Raises ValueError when a file is not the family the table names (the table is not trusted over the source) or when no family could be downloaded. -> the path of maintenance.hmm."""
    directory = Path(directory or default_dir())
    directory.mkdir(parents=True, exist_ok=True)
    families = families or load_families()
    if fetcher is download:
        net_require(["interpro"], action="Downloading the Pfam families for the maintenance search", hint="Place a maintenance.hmm you downloaded elsewhere in the database folder.")
    parts, sources, unavailable = [], [], []
    for accession, info in sorted(families.items()):
        text, why = fetch_one(accession, fetcher, pause=pause)
        if why:
            unavailable.append({"accession": accession, "name": info["pfam_name"], "reason": why})
            print(f"maintenance_hmm.py: warning: {accession} {info['pfam_name']} skipped: {why}", file=sys.stderr)
            continue
        name, found = hmm_header(text)
        if found != accession or name != info["pfam_name"]:
            raise ValueError(f"{accession}: the downloaded HMM is {found} {name!r}, the table says {info['pfam_name']!r}")
        parts.append(text if text.endswith("\n") else text + "\n")
        sources.append({"accession": accession, "name": name, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()})
    if not parts:
        raise ValueError("no family could be downloaded: " + "; ".join(f"{u['accession']} {u['reason']}" for u in unavailable))
    target = directory / "maintenance.hmm"
    target.write_text("".join(parts), encoding="utf-8")
    (directory / "maintenance.sources.json").write_text(json.dumps({"fetched": datetime.now(timezone.utc).isoformat(), "families": sources, "unavailable": unavailable}, indent=2) + "\n", encoding="utf-8")
    return target


def parse_tblout(text):
    """[(protein, accession)] of an hmmsearch --tblout (the query accession has its version removed)."""
    hits = []
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 4:
            hits.append((parts[0], parts[3].split(".")[0]))
    return hits


def run_search(fasta, hmm, workdir, threads):
    """[(protein, accession)] from prodigal and hmmsearch --cut_ga. Raises OSError when a program is missing and RuntimeError when one fails. Replaced by the tests."""
    proteins, tbl = Path(workdir) / "maint_proteins.faa", Path(workdir) / "maint.tbl"
    for command in (["prodigal", "-q", "-p", "meta", "-i", str(fasta), "-a", str(proteins), "-o", os.devnull],
                    ["hmmsearch", "--noali", "--cut_ga", "--cpu", str(max(1, int(threads))), "--tblout", str(tbl), str(hmm), str(proteins)]):
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f"{command[0]} exited {done.returncode}: {(done.stderr or done.stdout)[-200:]}")
    return parse_tblout(tbl.read_text(encoding="utf-8")) if tbl.is_file() else []


def search(fasta, hmm=None, workdir=None, threads=4, families=None):
    """({record: {symbols}}, status). status is 'ok' or why nothing was searched. A prodigal protein is named <record>_<n>."""
    hmm = hmm or default_hmm()
    if hmm is None:
        return None, "maintenance_hmm_not_found"
    families = families or load_families()
    with tempfile.TemporaryDirectory(prefix="maint_") as tmp:
        try:
            hits = run_search(fasta, hmm, workdir or tmp, threads)
        except OSError:
            return None, "prodigal_or_hmmsearch_not_installed"
        except RuntimeError:
            return None, "maintenance_search_failed"
    found = defaultdict(set)
    for protein, accession in hits:
        if accession in families:
            found[protein.rsplit("_", 1)[0]].add(families[accession]["symbol"])
    return dict(found), "ok"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--dir")
    s = sub.add_parser("search")
    s.add_argument("--fasta", required=True)
    s.add_argument("--hmm")
    s.add_argument("--threads", type=int, default=4)
    args = parser.parse_args(argv)
    if args.command == "fetch":
        try:
            print(fetch(args.dir))
        except (OSError, ValueError) as error:
            print(f"maintenance_hmm.py: {error}", file=sys.stderr)
            return 1
        return 0
    found, status = search(args.fasta, args.hmm, threads=args.threads)
    if found is None:
        print(f"maintenance_hmm.py: {status}", file=sys.stderr)
        return 1
    for record, symbols in sorted(found.items()):
        print(record, ",".join(sorted(symbols)), sep="\t")
    return 0


if __name__ == "__main__":
    sys.exit(main())
