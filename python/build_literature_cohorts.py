#!/usr/bin/env python3
"""
build_literature_cohorts.py -- cohorts for published plasmid benchmarks that build_publication_cohorts.py cannot make.

  pub-connor2025            Connor et al. 2025 (bioRxiv 10.1101/2025.07.24.666686): Klebsiella pneumoniae species complex isolates
                            from Hetland et al. Reference genomes are deposited at NCBI. The accessions come from the study's
                            "Table 1. Genome quality and metadata" (Figshare 10.6084/m9.figshare.29040521, CC BY 4.0).
  pub-teixeira2025-selfbuild  Teixeira et al. 2025: the isolates with long and short reads but no deposited complete assembly, whose
                            truth PlasBench builds by hybrid assembly (truth_source=self_assembled_hybrid, build_hybrid_truth.py).

Every row is checked against public metadata before it is written (NCBI Datasets for assemblies, the ENA Portal API for runs).
A row that fails a check is left out and listed in the audit with the reason. These checks are recorded in the .publication.json;
they are NOT a `validate-cohort --online` lock. No contact address or API key is sent; requests are paced.

Usage:
  python python/build_literature_cohorts.py connor   --table table1.xlsx --cache cache/ --out-dir cohorts
  python python/build_literature_cohorts.py teixeira --cache cache/ --out-dir cohorts

Standard library only.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import cohort_schema  # noqa: E402
from truth_provenance import classify_method  # noqa: E402
from validate_cohort import derive_truth_technology  # noqa: E402

AGENT = "PlasBench-cohort-builder"
DATASETS = "https://api.ncbi.nlm.nih.gov/datasets/v2/genome"
ENA = "https://www.ebi.ac.uk/ena/portal/api/search"
# The umbrella project, and the study's submission project, whose genomes the umbrella report does not all include.
CONNOR_PROJECTS = ("PRJEB74192", "PRJNA1098507")
XLSX_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RUN_FIELDS = "run_accession,sample_accession,secondary_sample_accession,study_accession,secondary_study_accession,instrument_platform,library_layout,base_count,first_public"
HEADER = list(cohort_schema.COHORT_COLUMNS) + ["truth_source", "long_read_sra_run", "reads_biosample", "reads_bioproject", "plasmid_accessions",
                                               "isolation_source_category", "first_read_year", "published_sample", "published_studies",
                                               "truth_match", "paper_run_used", "clonal_label"]


# -- network ------------------------------------------------------------------------------------------------------

class Web:
    """GET and POST with a disk cache, pacing and retries."""

    def __init__(self, cache, pause=0.35):
        self.cache, self.pause = cache, pause
        os.makedirs(cache, exist_ok=True)

    def fetch(self, url, form=None):
        key = hashlib.sha256((url + json.dumps(form, sort_keys=True)).encode()).hexdigest()
        path = os.path.join(self.cache, key)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                return handle.read()
        data = urllib.parse.urlencode(form).encode() if form else None
        last = None
        for attempt in range(6):
            time.sleep(self.pause)
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={"User-Agent": AGENT}), timeout=120) as response:
                    text = response.read().decode("utf-8")
                with open(path + ".tmp", "w", encoding="utf-8", newline="") as handle:
                    handle.write(text)
                os.replace(path + ".tmp", path)
                return text
            except (urllib.error.URLError, OSError) as exc:
                last = exc
                time.sleep(min(60, 3 * 2 ** attempt))
        raise SystemExit(f"ERROR: no answer from {url.split('?')[0]} after 6 attempts ({last}); run again to continue from the cache")

    def pages(self, url):
        token, results = "", []
        while True:
            page = json.loads(self.fetch(url + (f"&page_token={urllib.parse.quote(token)}" if token else "")))
            results += page.get("reports", [])
            token = page.get("next_page_token", "")
            if not token:
                return results


def run_metadata(web, accessions):
    """{run accession: ENA record} for the runs ENA knows."""
    found = {}
    accessions = sorted(set(accessions))
    for start in range(0, len(accessions), 150):
        text = web.fetch(ENA, form={"result": "read_run", "includeAccessions": ",".join(accessions[start:start + 150]),
                                    "fields": RUN_FIELDS, "format": "tsv", "limit": "0"})
        for row in csv.DictReader(text.splitlines(), delimiter="\t"):
            found[row["run_accession"]] = row
    return found


# -- parsing ------------------------------------------------------------------------------------------------------

def read_xlsx(path):
    """Rows of the first sheet of a small .xlsx as dicts keyed by the header row that starts with 'strain'."""
    with zipfile.ZipFile(path) as archive:
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            for item in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall(XLSX_NS + "si"):
                strings.append("".join(t.text or "" for t in item.iter(XLSX_NS + "t")))
        rows = []
        for row in ET.fromstring(archive.read("xl/worksheets/sheet1.xml")).iter(XLSX_NS + "row"):
            cells = {}
            for cell in row.findall(XLSX_NS + "c"):
                column = re.match(r"[A-Z]+", cell.get("r")).group(0)
                value, kind = cell.find(XLSX_NS + "v"), cell.get("t")
                if kind == "s" and value is not None:
                    cells[column] = strings[int(value.text)]
                elif kind == "inlineStr":
                    cells[column] = "".join(t.text or "" for t in cell.iter(XLSX_NS + "t"))
                else:
                    cells[column] = value.text if value is not None else ""
            rows.append(cells)
    for index, cells in enumerate(rows):
        if str(cells.get("A", "")).strip().lower() == "strain":
            header = {column: str(name).strip() for column, name in cells.items() if str(name).strip()}
            return [{name: str(row.get(column, "")).strip() for column, name in header.items()} for row in rows[index + 1:]]
    raise SystemExit(f"ERROR: {path}: no header row starting with 'strain'")


def expand_accessions(text):
    """'CP153558-CP153560, CP1' -> {'CP153558', 'CP153559', 'CP153560', 'CP1'}; versions dropped."""
    result = set()
    for part in re.split(r"[;,\s]+", text or ""):
        part = part.strip()
        if not part:
            continue
        match = re.fullmatch(r"([A-Z_]+)(\d+)(?:\.\d+)?[-–]([A-Z_]+)?(\d+)(?:\.\d+)?", part)
        if match and (match.group(3) in (None, match.group(1))):
            end = match.group(4)
            if match.group(3) is None and len(end) < len(match.group(2)):   # abbreviated: JAMCDJ010000001-4
                end = match.group(2)[:-len(end)] + end
            low, high = int(match.group(2)), int(end)
            if not 0 <= high - low <= 100:
                raise ValueError(f"implausible accession range {part!r}")
            result.update(f"{match.group(1)}{number:0{len(match.group(2))}d}" for number in range(low, high + 1))
        else:
            result.add(re.sub(r"\.\d+$", "", part))
    return result


def linked_biosamples(biosample):
    """Every BioSample an NCBI BioSample record names: itself plus its cross-references."""
    found = {biosample.get("accession", "")}
    for attribute in biosample.get("attributes", []):
        name = str(attribute.get("name", "")).lower()
        if "biosample" in name or "note" in name:
            found.update(re.findall(r"SAM(?:N|EA|D)\d+", str(attribute.get("value", ""))))
    for entry in biosample.get("sample_ids", []):
        found.update(re.findall(r"SAM(?:N|EA|D)\d+", str(entry.get("value", ""))))
    return found - {""}


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def run_problems(record, biosample, platform_set, paired):
    if record is None:
        return ["run not found at ENA"]
    problems = []
    if record["instrument_platform"] not in platform_set:
        problems.append(f"platform is {record['instrument_platform']}")
    if paired and record["library_layout"] != "PAIRED":
        problems.append("library is not paired")
    if biosample not in (record["sample_accession"], record["secondary_sample_accession"]):
        problems.append(f"run belongs to BioSample {record['sample_accession']}, not {biosample}")
    return problems


def origin(host, source):
    text = f"{host} {source}".lower()
    if "human" in text:
        return "Human clinical"
    if any(word in text for word in ("pig", "broiler", "turkey", "cattle", "dog", "bird", "animal", "fish", "cow", "sheep", "horse")):
        return "Animal"
    if any(word in text for word in ("water", "marine", "soil", "environment", "sediment", "seawater", "sewage")):
        return "Environmental"
    return "Unclassified"


# -- Connor ---------------------------------------------------------------------------------------------------------

def build_connor(args, web):
    isolates = [r for r in read_xlsx(args.table) if re.fullmatch(r"(ERR|SRR|DRR)\d+", r.get("Illumina read accession", ""))
                or r.get("BioSample accession", "").startswith("SAM")]
    reports = [r for project in CONNOR_PROJECTS for r in web.pages(f"{DATASETS}/bioproject/{project}/dataset_report?page_size=1000")]
    by_sample, by_strain = {}, {}
    for report in reports:
        info = report.get("assembly_info", {})
        if info.get("assembly_level") != "Complete Genome" or not report["accession"].startswith("GCA_"):
            continue
        for sample in linked_biosamples(info.get("biosample", {})):
            by_sample.setdefault(sample, []).append(report)
        strain = report.get("organism", {}).get("infraspecific_names", {}).get("strain", "")
        if strain:
            by_strain.setdefault(strain, []).append(report)
    runs = run_metadata(web, [r["Illumina read accession"] for r in isolates] + [r.get("ONT read accession", "") for r in isolates
                                                                                  if r.get("ONT read accession", "").startswith(("ERR", "SRR", "DRR"))])
    rows, audit = [], []
    for number, isolate in enumerate(isolates, 1):
        strain, sample, run = isolate["strain"], isolate.get("BioSample accession", ""), isolate.get("Illumina read accession", "")

        def leave(reason):
            audit.append({"isolate": strain, "biosample": sample, "outcome": "left out", "reason": reason})

        candidates = {r["accession"]: r for r in by_sample.get(sample, [])} or {r["accession"]: r for r in by_strain.get(strain, [])}
        if not candidates:
            leave("no complete GenBank assembly under the study's BioProjects for this BioSample or strain")
            continue
        try:
            published = expand_accessions(isolate.get("GenBank accession", ""))
        except ValueError as exc:
            leave(str(exc))
            continue
        chosen, plasmids, problem = None, [], "the assembly's replicons are not the accessions the table lists"
        for accession, report in sorted(candidates.items(), reverse=True):
            records = web.pages(f"{DATASETS}/accession/{accession}/sequence_reports?page_size=1000")
            deposited = {re.sub(r"\.\d+$", "", r.get("genbank_accession", "")) for r in records}
            if deposited != published:
                continue
            chosen = report
            plasmids = sorted(r.get("genbank_accession", "") for r in records
                              if r.get("assigned_molecule_location_type", "").lower() == "plasmid")
            break
        if chosen is None:
            leave(problem)
            continue
        info = chosen["assembly_info"]
        biosample = info.get("biosample", {})
        if sample not in linked_biosamples(biosample):
            leave(f"NCBI does not link the assembly's BioSample {biosample.get('accession')} to {sample}")
            continue
        if not plasmids:
            leave("the assembly declares no plasmid replicon")
            continue
        record = runs.get(run)
        problems = run_problems(record, sample, {"ILLUMINA"}, paired=True)
        if problems:
            leave("; ".join(problems))
            continue
        method, technology = info.get("assembly_method", ""), info.get("sequencing_tech", "")
        truth_technology = derive_truth_technology(technology)
        if not truth_technology:
            leave("NCBI records no long-read platform for the assembly")
            continue
        strategy, polish, _ = classify_method(method, technology)
        long_run = isolate.get("ONT read accession", "")
        size = chosen.get("assembly_stats", {}).get("total_sequence_length", "")
        rows.append({
            "sample_id": f"connor_{slug(strain)}", "assembly_accession": chosen.get("paired_accession") or chosen["accession"],
            "sra_run": run, "organism": chosen["organism"].get("organism_name", ""), "truth_technology": truth_technology,
            "truth_quality_tier": "B", "biosample": biosample.get("accession", ""), "bioproject": info.get("bioproject_accession", ""),
            "sample_origin": isolate.get("Source", ""), "read_depth_x": isolate.get("Illumina read depth", ""),
            "assembly_plasmid_count": str(len(plasmids)), "source_study": "", "truth_assembly_strategy": strategy, "truth_polish_reads": polish,
            "assembly_method": method, "assembly_sequencing_technology": technology, "genome_size": size,
            "truth_release_date": info.get("release_date", ""), "truth_source": "ncbi_deposited",
            "long_read_sra_run": long_run if long_run in runs else "", "reads_biosample": sample,
            "reads_bioproject": record["study_accession"], "plasmid_accessions": ";".join(plasmids),
            "isolation_source_category": origin(isolate.get("Host", ""), isolate.get("Source", "")),
            "first_read_year": record.get("first_public", "")[:4], "published_sample": strain, "published_studies": "connor2025",
            "truth_match": "exact", "paper_run_used": "inferred", "clonal_label": isolate.get("SL", "")})
        audit.append({"isolate": strain, "biosample": sample, "outcome": "included", "reason": "all checks passed"})
        if number % 50 == 0:
            print(f"  {number}/{len(isolates)} checked, {len(rows)} included", flush=True)
    comments = [
        "PlasBench publication cohort: Connor et al. 2025, short-read plasmid tools on the Klebsiella pneumoniae species complex (bioRxiv 10.1101/2025.07.24.666686).",
        "Isolates and accessions: Hetland et al., Figshare 10.6084/m9.figshare.29040521 (CC BY 4.0). The preprint reports 568 isolates; which table rows it used is not listed.",
        "One study: under PlasBench's rule these isolates share few independent clusters. Truth was polished with Illumina reads, so it is not independent.",
        "biosample/bioproject describe the reference assembly; reads_biosample/reads_bioproject describe the reads (linked by NCBI BioSample cross-reference).",
        "Do not pool with other publication cohorts into one leaderboard."]
    return "pub-connor2025", rows, audit, comments, {
        "label": "Connor et al. 2025 (Klebsiella species complex)", "citation": "Connor et al. 2025, bioRxiv, doi 10.1101/2025.07.24.666686",
        "published_summary": {"metric": "median per-isolate F1 (QUAST-based), as reported in the preprint; not a PlasBench definition",
                              "values": {"plascope": 0.9494, "mob_recon": 0.9447, "platon": 0.8903, "plasmer": 0.8615, "plasmidhunter": 0.7708, "plasmidspades": 0.5643},
                              "assembly": "SPAdes 3.15.4", "isolates_reported": 568},
        "published_outcomes": "connor2025", "candidates": len(isolates), "table_sha256": hashlib.sha256(open(args.table, "rb").read()).hexdigest(),
        "checks": ["GenBank complete assembly whose replicon accessions equal the study table's", "assembly BioSample cross-references the reads' BioSample",
                   "at least one declared plasmid", "Illumina paired-end run on that BioSample (ENA)", "a long-read platform recorded for the assembly"]}


# -- Teixeira self-build --------------------------------------------------------------------------------------------

def build_teixeira(args, web):
    ledger = os.path.join(ROOT, "cohorts", "candidates", "teixeira2025_self_build_candidates.tsv")
    with open(ledger, newline="", encoding="utf-8") as handle:
        candidates = list(csv.DictReader((l for l in handle if l.strip() and not l.startswith("#")), delimiter="\t"))
    runs = run_metadata(web, [c["sra_run"] for c in candidates] + [c["long_read_sra_run"] for c in candidates])
    rows, audit = [], []
    for candidate in candidates:
        sample, short, long_run = candidate["biosample"], candidate["sra_run"], candidate["long_read_sra_run"]
        problems = ["short: " + p for p in run_problems(runs.get(short), sample, {"ILLUMINA"}, paired=True)]
        problems += ["long: " + p for p in run_problems(runs.get(long_run), sample, {"OXFORD_NANOPORE", "PACBIO_SMRT"}, paired=False)]
        record = runs.get(short) or {}
        projects = {r.get("study_accession") for r in (runs.get(short), runs.get(long_run)) if r}
        if not problems and len(projects) != 1:
            problems.append("short and long reads are in different BioProjects")
        if problems:
            audit.append({"isolate": candidate["paper_identifier"], "biosample": sample, "outcome": "left out", "reason": "; ".join(problems)})
            continue
        rows.append({
            "sample_id": candidate["sample_id"], "assembly_accession": "", "sra_run": short, "organism": candidate["organism"],
            "truth_technology": "hybrid", "truth_quality_tier": "B", "biosample": sample, "bioproject": record["study_accession"],
            "truth_assembly_strategy": "short_read_first_hybrid", "truth_polish_reads": "same_as_benchmark",
            "assembly_method": "Unicycler hybrid, built by PlasBench", "truth_source": "self_assembled_hybrid", "long_read_sra_run": long_run,
            "first_read_year": record.get("first_public", "")[:4], "published_sample": candidate["paper_identifier"],
            "published_studies": "teixeira", "truth_match": "rebuilt_not_compared", "paper_run_used": "yes", "source_study": ""})
        audit.append({"isolate": candidate["paper_identifier"], "biosample": sample, "outcome": "included", "reason": "both runs verified"})
    comments = [
        "PlasBench publication cohort: Teixeira et al. 2025 isolates with no deposited complete assembly (doi 10.1093/bib/bbaf589).",
        "truth_source=self_assembled_hybrid: PlasBench builds each reference from the isolate's own long and short reads, and rejects it unless it closes.",
        "The truth depends on the benchmarked reads (never independent) and may differ from the publication's hybrid assemblies. Sensitivity analysis only.",
        "A cohort row does not mean a truth was built: isolates whose assembly does not close drop out at stage 2.",
        "Compare with the paper: plasbench compare-published --results-dir <results> --samples cohorts/pub-teixeira2025-selfbuild.tsv"]
    return "pub-teixeira2025-selfbuild", rows, audit, comments, {
        "label": "Teixeira et al. 2025, rebuilt truth", "citation": "Teixeira et al. 2025, Briefings in Bioinformatics, doi 10.1093/bib/bbaf589",
        "candidates": len(candidates), "published_outcomes": "teixeira2025",
        "checks": ["Illumina paired-end run on the declared BioSample (ENA)", "Nanopore or PacBio run on the same BioSample", "both runs in one BioProject"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("study", choices=("connor", "teixeira"))
    parser.add_argument("--table", help="connor: the study's Table 1 .xlsx")
    parser.add_argument("--cache", required=True, help="folder for cached responses (a rerun continues from it)")
    parser.add_argument("--out-dir", default=os.path.join(ROOT, "cohorts"))
    args = parser.parse_args(argv)
    if args.study == "connor" and not args.table:
        parser.error("connor needs --table")
    from plasbench_common import net_require
    net_require(["ncbi_datasets", "ena"], action="Building a literature cohort from public metadata")
    web = Web(args.cache)
    name, rows, audit, comments, meta = (build_connor if args.study == "connor" else build_teixeira)(args, web)
    if not rows:
        raise SystemExit("ERROR: no isolate passed every check; nothing was written")
    duplicates = [k for k, n in Counter(r["sample_id"] for r in rows).items() if n > 1] + \
                 [k for k, n in Counter(r["biosample"] for r in rows).items() if n > 1]
    if duplicates:
        raise SystemExit("ERROR: duplicate sample ids or BioSamples: " + ", ".join(duplicates[:5]))
    rows.sort(key=lambda r: r["sample_id"])
    cohort_schema.write_tsv(os.path.join(args.out_dir, name + ".tsv"), rows, HEADER, label=name, comment_lines=comments)
    cohort_schema.write_tsv(os.path.join(args.out_dir, "candidates", name + ".audit.tsv"), audit,
                            ["isolate", "biosample", "outcome", "reason"], label="audit")
    left = Counter(re.sub(r"SAM[A-Z]*\d+", "<BioSample>", a["reason"]) for a in audit if a["outcome"] == "left out")
    meta.update({"schema_version": 1, "cohort": name, "generated": date.today().isoformat(), "isolates": len(rows),
                 # The fields the window's cohort card reads (publicationCard in plasbench/data/ui.html).
                 "note": " ".join(comments[1:]), "compare_command": f"plasbench compare-published --results-dir <results> --samples cohorts/{name}.tsv",
                 "funnel": [{"stage": "Isolates in the study table or list", "n": meta["candidates"]}, {"stage": "Passed every metadata check", "n": len(rows)}],
                 "truth_match": [{"value": k, "n": v} for k, v in Counter(r["truth_match"] for r in rows).most_common()],
                 "verification": "public metadata checks by build_literature_cohorts.py; no validate-cohort --online lock yet",
                 "left_out": [{"reason": k, "n": v} for k, v in left.most_common()],
                 "species": [{"value": k, "n": v} for k, v in Counter(" ".join(r["organism"].split()[:2]) for r in rows).most_common(12)],
                 "bioprojects": len({r["bioproject"] for r in rows})})
    with open(os.path.join(args.out_dir, name + ".publication.json"), "w", encoding="utf-8", newline="") as handle:
        json.dump(meta, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print(f"{name}: {len(rows)} of {meta['candidates']} isolate(s) written; {meta['bioprojects']} BioProject(s)")
    for entry in meta["left_out"][:8]:
        print(f"  left out {entry['n']}: {entry['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
