#!/usr/bin/env python3
"""
biosample_source_lookup.py -- read the isolation source and host of a cohort's isolates from their NCBI BioSample records, so "Unclassified" can be classified.

For each biosample in a cohort sheet whose isolation_source_category is Unclassified it asks NCBI (esearch for the accession, then efetch of that record), checks that the
record returned carries the accession asked for, and keeps the free-text attributes isolation_source, host, host_disease, env_broad_scale and sample_type. It then proposes
a category from keywords (the rules are below and are deliberately cautious): a record that fits no rule stays Unclassified, and nothing is guessed.

  python python/biosample_source_lookup.py --sheet cohorts/proposed-independent-v1.tsv --out cohorts/proposed-independent-v1.sources.tsv

The output is a separate table (the sheet is not changed): biosample, the attributes, proposed_category, rule. A person reviews it before the categories are copied to a sheet.
Network use: two requests per BioSample, at most 3 a second (NCBI's limit without an API key). Standard library only.
"""

import argparse
import csv
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plasbench_common import net_require  # noqa: E402

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
KEEP = ("isolation_source", "host", "host_disease", "env_broad_scale", "sample_type", "source_type")
RULES = (  # (category, pattern over the joined attributes); the first match wins, and an animal host is read before any human-looking word such as "feces"
    ("Animal", r"\b(cattle|cow|bovine|bos taurus|pig|swine|porcine|sus scrofa|boar|horse|equine|dog|canine|cat|feline|bird|avian|chicken|turkey|sheep|ovine|goat|animal|livestock|mouse|rodent)\b"),
    ("Food", r"\b(food|meat|beef|pork|poultry|milk|cheese|egg|vegetable|lettuce|fish|shrimp|seafood|retail|carcass)\b"),
    ("Environmental", r"\b(water|soil|sewage|wastewater|river|lake|sediment|environment\w*|sink|drain|biofilm|farm)\b"),
    ("Human clinical", r"\b(blood|urine|sputum|wound|stool|feces|faeces|rectal|clinical|patient|bronch\w*|abscess|csf|cerebrospinal|swab|tracheal|perianal|respiratory|secretion|infect\w*|bacteremia|sepsis|diarrh\w*|hus)\b"),
)
MISSING = re.compile(r"^(missing|not collected|not applicable|not available|na|n/a|unknown|none|not provided|not specified|)$", re.I)
HUMAN_HOST = re.compile(r"homo sapiens|\bhuman\b", re.I)


def get(url, retries=3):
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "plasbench-cohort-curation"})
            with urllib.request.urlopen(request, timeout=40) as response:
                return response.read().decode("utf-8", "replace")
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return ""


def fetch(accession):
    """{attribute: value} of the BioSample `accession`, or None when the record cannot be found or does not carry that accession."""
    found = get(BASE + "esearch.fcgi?db=biosample&retmode=xml&term=" + urllib.parse.quote(accession + "[Accession]"))
    time.sleep(0.34)
    ids = re.findall(r"<Id>(\d+)</Id>", found)
    if len(ids) != 1:
        return None
    text = get(BASE + "efetch.fcgi?db=biosample&retmode=xml&id=" + ids[0])
    time.sleep(0.34)
    if not text:
        return None
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None
    sample = root.find(".//BioSample")
    if sample is None or accession not in {sample.get("accession")} | {i.text for i in sample.iter("Id") if i.text}:
        return None
    values = {}
    for attribute in sample.iter("Attribute"):
        for name in (attribute.get("attribute_name"), attribute.get("harmonized_name")):
            if name in KEEP and (attribute.text or "").strip():
                values[name] = attribute.text.strip()
    return values


def classify(values):
    """(category, rule) from the text of the attributes; Unclassified when nothing in them says where the isolate came from."""
    host = values.get("host", "")
    source = " ".join(values.get(k, "") for k in ("isolation_source", "host_disease", "env_broad_scale", "sample_type", "source_type")).lower()
    if not HUMAN_HOST.search(host) and not MISSING.match(host.strip()):
        source = host.lower() + " " + source        # a stated non-human host decides first
    for category, pattern in RULES:
        if re.search(pattern, source):
            return category, "keyword in isolation_source and related fields"
    if HUMAN_HOST.search(values.get("host", "")) and not source.strip():
        return "Unclassified", "host is human but no source is stated; not called clinical"
    return "Unclassified", "no rule matched"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sheet", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    net_require(["ncbi"], action="Reading BioSample records at NCBI")
    with open(args.sheet, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    todo = [r for r in rows if r.get("isolation_source_category") == "Unclassified" and r.get("biosample")]
    fields = ["sample_id", "biosample", *KEEP, "proposed_category", "rule"]
    done = 0
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in todo:
            values = fetch(row["biosample"])
            if values is None:
                writer.writerow({"sample_id": row["sample_id"], "biosample": row["biosample"], "proposed_category": "Unclassified", "rule": "record not retrieved"})
                continue
            category, rule = classify(values)
            done += category != "Unclassified"
            writer.writerow({"sample_id": row["sample_id"], "biosample": row["biosample"], **values, "proposed_category": category, "rule": rule})
    print(f"{len(todo)} unclassified isolates looked up; {done} could be classified -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
