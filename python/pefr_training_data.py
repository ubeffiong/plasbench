#!/usr/bin/env python3
"""
pefr_training_data.py -- fetch labelled plasmid and chromosome sequence for the PEFR sequence encoder (docs/PEFR.md, "A fitted composition model").

The encoder (pefr_encoder.py) needs real sequence with a trusted label. NCBI RefSeq complete genomes give it: a complete genome lists each replicon, and its FASTA header says "plasmid" or
"chromosome". This command picks complete RefSeq genomes of several genera, downloads them, splits each into a plasmid file and a chromosome file, and writes the label table
`pefr_encoder.py train` reads (isolate, class, fasta, group = genus) plus a manifest with the accession and SHA-256 of every file.

Leakage is the risk. The model is meant to score predictions on the benchmark's cohorts, so no assembly or BioSample named in any cohort file under cohorts/ is used, and the fit is validated
by leaving whole genera out, not only whole isolates (pefr_encoder.py). What this does NOT remove: a training genome can still be a near-relative of a benchmark isolate (same species, same
outbreak); the manifest lets that be checked. The class label comes from the header text of the record, not from a curated review: a record whose header names neither is skipped.

  pefr_training_data.py --out-dir training --per-genus 6 --genera Escherichia,Klebsiella
  -> training/labels.tsv, training/manifest.tsv, training/<genus>/<accession>.{plasmid,chromosome}.fasta

Needs the network (NCBI Datasets API). Standard library only.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

API = "https://api.ncbi.nlm.nih.gov/datasets/v2"
GENERA = ["Escherichia", "Klebsiella", "Salmonella", "Enterobacter", "Citrobacter", "Acinetobacter", "Pseudomonas", "Staphylococcus", "Enterococcus", "Bacillus", "Vibrio", "Shigella"]
PER_GENUS = 6
MIN_PLASMID_BP = 3000          # a record shorter than this is not a usable plasmid sample for 2 kb windows
MIN_CHROMOSOME_BP = 500000
LABEL_FIELDS = ["isolate", "class", "fasta", "group"]
MANIFEST_FIELDS = ["isolate", "genus", "organism", "biosample", "class", "records", "bp", "sha256", "fasta"]
ACCESSION_PATTERN = re.compile(r"GC[AF]_[0-9]+\.[0-9]+|GC[AF]_[0-9]+|SAM[NED]A?[0-9]+")


def excluded_identifiers(cohort_dir):
    """Every assembly accession and BioSample named anywhere under cohorts/ (the benchmark's own isolates), without version numbers for assemblies so a newer version is excluded too."""
    found = set()
    for path in Path(cohort_dir).rglob("*"):
        if path.suffix.lower() not in (".tsv", ".json", ".txt", ".csv") or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for hit in ACCESSION_PATTERN.findall(text):
            found.add(hit.split(".")[0])
    return found


def get(url, retries=3, pause=2.0):
    last = None
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "plasbench-training-data"})
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            last = error
            time.sleep(pause * (attempt + 1))
    raise RuntimeError(f"could not fetch {url}: {last}")


def candidates(genus, limit):
    """The first `limit` complete RefSeq genome reports of a genus, in the order the API lists them."""
    query = urllib.parse.urlencode({"filters.assembly_level": "complete_genome", "filters.assembly_source": "refseq", "page_size": str(limit)})
    reply = json.loads(get(f"{API}/genome/taxon/{genus}/dataset_report?{query}"))
    return reply.get("reports", [])


def read_records(text):
    """[(header, sequence)] of a FASTA text."""
    records, header, parts = [], None, []
    for line in text.splitlines():
        if line.startswith(">"):
            if header is not None:
                records.append((header, "".join(parts).upper()))
            header, parts = line[1:].strip(), []
        elif header is not None:
            parts.append(line.strip())
    if header is not None:
        records.append((header, "".join(parts).upper()))
    return records


def classify(header):
    """'plasmid', 'chromosome' or None from a RefSeq record header. A header that names a plasmid is a plasmid whatever else it says."""
    text = header.lower()
    if "plasmid" in text:
        return "plasmid"
    if "chromosome" in text or "complete genome" in text:
        return "chromosome"
    return None


def genome_fasta(accession):
    """The FASTA text of every replicon of one assembly."""
    blob = get(f"{API}/genome/accession/{accession}/download?include_annotation_type=GENOME_FASTA&filename=g.zip")
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        names = [n for n in archive.namelist() if n.endswith((".fna", ".fa", ".fasta"))]
        return "\n".join(archive.read(n).decode("utf-8", errors="replace") for n in names)


def write_fasta(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f">{h}\n" + "\n".join(s[i:i + 80] for i in range(0, len(s), 80)) + "\n" for h, s in records)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--cohorts", default=str(Path(__file__).resolve().parent.parent / "cohorts"), help="folder whose accessions and BioSamples are never used")
    parser.add_argument("--genera", default=",".join(GENERA))
    parser.add_argument("--per-genus", type=int, default=PER_GENUS)
    parser.add_argument("--look", type=int, default=60, help="how many candidate genomes to look at per genus")
    args = parser.parse_args(argv)
    if args.per_genus < 1 or args.look < args.per_genus:
        print("error: --per-genus must be at least 1 and --look at least --per-genus", file=sys.stderr)
        return 2
    from plasbench_common import net_require
    net_require(["ncbi_datasets"], action="Fetching complete genomes to fit the PEFR composition model")
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    banned = excluded_identifiers(args.cohorts)
    print(f"[pefr_training_data] {len(banned)} accession(s) and BioSample(s) under {args.cohorts} are excluded", file=sys.stderr)
    labels, manifest, seen_biosamples = [], [], set()
    for genus in [g for g in args.genera.split(",") if g.strip()]:
        taken = 0
        try:
            reports = candidates(genus.strip(), args.look)
        except (RuntimeError, ValueError) as error:
            print(f"[pefr_training_data] {genus}: {error}", file=sys.stderr)
            continue
        for report in reports:
            if taken >= args.per_genus:
                break
            accession = report.get("accession", "")
            biosample = (report.get("assembly_info", {}).get("biosample", {}) or {}).get("accession", "")
            paired = (report.get("paired_accession") or "")
            if {accession.split(".")[0], paired.split(".")[0], biosample} & banned or (biosample and biosample in seen_biosamples):
                continue
            try:
                records = read_records(genome_fasta(accession))
            except (RuntimeError, zipfile.BadZipFile) as error:
                print(f"[pefr_training_data] {accession}: {error}", file=sys.stderr)
                continue
            plasmids = [(h, s) for h, s in records if classify(h) == "plasmid" and len(s) >= MIN_PLASMID_BP]
            chromosomes = [(h, s) for h, s in records if classify(h) == "chromosome" and len(s) >= MIN_CHROMOSOME_BP]
            if not plasmids or not chromosomes:
                continue
            isolate = f"{genus.strip().lower()}_{accession.replace('.', '_')}"
            organism = report.get("organism", {}).get("organism_name", "")
            for cls, recs in (("plasmid", plasmids), ("chromosome", chromosomes)):
                path = out / genus.strip().lower() / f"{accession}.{cls}.fasta"
                digest = write_fasta(path, recs)
                labels.append({"isolate": isolate, "class": cls, "fasta": str(path), "group": genus.strip().lower()})
                manifest.append({"isolate": isolate, "genus": genus.strip().lower(), "organism": organism, "biosample": biosample, "class": cls, "records": len(recs),
                                 "bp": sum(len(s) for _, s in recs), "sha256": digest, "fasta": str(path)})
            if biosample:
                seen_biosamples.add(biosample)
            taken += 1
            print(f"[pefr_training_data] {genus} {accession}: {len(plasmids)} plasmid record(s), {len(chromosomes)} chromosome record(s)", file=sys.stderr)
        print(f"[pefr_training_data] {genus}: {taken} isolate(s)", file=sys.stderr)
    for name, fields, rows in (("labels.tsv", LABEL_FIELDS, labels), ("manifest.tsv", MANIFEST_FIELDS, manifest)):
        with open(out / name, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(f"[pefr_training_data] {len({r['isolate'] for r in labels})} isolate(s) in {len({r['group'] for r in labels})} genus/genera -> {out / 'labels.tsv'}, {out / 'manifest.tsv'}", file=sys.stderr)
    return 0 if labels else 1


if __name__ == "__main__":
    sys.exit(main())
