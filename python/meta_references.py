"""Fetch the checksum-pinned reference panel (config/metagenomic_reference_panel.tsv) from NCBI and write the replicon table that
`meta simulate` and `meta build-truth` read. A record whose sequence does not match its pinned SHA-256 is refused."""
from __future__ import annotations

import hashlib
import time
import urllib.error
import urllib.request
from pathlib import Path

from meta_common import ROOT, atomic_text, read_tsv, write_tsv

PANEL = ROOT / "config" / "metagenomic_reference_panel.tsv"
EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


def record_url(row: dict[str, str]) -> str:
    url = f"{EFETCH}?db=nuccore&id={row['accession']}&rettype=fasta&retmode=text"
    if row.get("start"):
        url += f"&seq_start={row['start']}&seq_stop={row['stop']}"
    return url


def sequence_of(text: str) -> str:
    lines = text.strip().splitlines()
    if not lines or not lines[0].startswith(">"):
        raise ValueError("the service did not return a FASTA record")
    return "".join(lines[1:]).upper()


def _download(url: str, retries: int) -> str:
    from plasbench_common import net_require
    net_require(["ncbi"], action="Downloading the pinned reference panel", hint="Verified files are kept; re-run when online.")
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "plasbench-reference-fetch"})
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read().decode("ascii")
        except (OSError, urllib.error.URLError) as exc:
            if attempt == retries:
                raise ValueError(f"could not fetch {url}: {exc}") from exc
            time.sleep(min(30, 2 ** attempt))
    raise AssertionError("unreachable")


def fetch(out_dir: Path, panel: Path = PANEL, retries: int = 4, download=_download) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for row in read_tsv(panel):
        name = row["replicon_id"]
        target = out_dir / f"{name}.fasta"
        sequence = sequence_of(target.read_text(encoding="ascii")) if target.is_file() else ""
        if hashlib.sha256(sequence.encode()).hexdigest() != row["sha256"]:
            sequence = sequence_of(download(record_url(row), retries))
            found = hashlib.sha256(sequence.encode()).hexdigest()
            if found != row["sha256"] or len(sequence) != int(row["length"]):
                raise ValueError(f"{name} ({row['accession']}): checksum or length differs from the pinned panel; NCBI may have changed the record. "
                                 "Nothing was written for it.")
            atomic_text(target, f">{name}\n{sequence}\n")
            print(f"[metagenomics] fetched and verified {name} ({row['accession']})")
        else:
            print(f"[metagenomics] reusing verified {name}")
        rows.append({"replicon_id": name, "fasta": target.name, "biological_class": row["biological_class"], "genome_id": row["genome_id"],
                     "record": "", "circular": row["circular"], "copy_number": row["copy_number"], "abundance": row["abundance"]})
    table = out_dir / "replicons.tsv"
    write_tsv(table, rows, ["replicon_id", "fasta", "biological_class", "genome_id", "record", "circular", "copy_number", "abundance"])
    return table


def _fetch(args) -> int:
    table = fetch(args.out_dir, args.panel or PANEL)
    print(f"[metagenomics] replicon table: {table}\n[metagenomics] next: plasbench meta simulate --replicons {table} --out-dir sim --seed 42")
    return 0


def add_commands(sub) -> None:
    p = sub.add_parser("fetch-references", help="Download the pinned reference panel of the synthetic community.")
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--panel", type=Path)
    p.set_defaults(handler=_fetch)
