#!/usr/bin/env python3
"""Draft AMR truth for one reference genome from several automated sources, and promote a reviewed table into the store. See docs/AMR_CURATION.md.

Sources: the AMRFinderPlus and abricate:ncbi rows of the reference annotation, and optionally an NCBI RefSeq/PGAP GFF given as a local file.
Agreement between them is NOT curation and is never labelled curated: they draw on shared reference databases, so they can agree and be wrong
together.

The comparison rule
  * Only sequences that truth.tsv labels PLASMID.
  * Locus: calls on one sequence that overlap by at least half of the shorter call, linked transitively.
  * Compatible names: equal ignoring case and spaces, or one is the family name and the other that family followed by '-' and an allele number
    (blaTEM and blaTEM-1). Two different allele numbers are not compatible.
  * GFF: an overlapping CDS or gene with no gene name is shown but is not a call. A GFF feature alone starts a locus only when its gene name
    begins with a prefix of config/amr_gene_classes.tsv (the GFF does not say which genes confer resistance).
  * agreement: 'single_source' one source calls the locus; 'agree' two or more, one call each, all names compatible; 'disagree' otherwise.
    A source that did not call a locus does not count against it.

Standard library only.
"""
import argparse
import csv
import datetime
import json
import os
import re
import sys
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import amr_truth_store as store_mod  # noqa: E402
import validate_amr_truth as vat  # noqa: E402
from plasbench_common import iter_fasta, read_tsv_rows, sha256  # noqa: E402

SOURCES = ("amrfinderplus", "abricate_ncbi", "pgap")
FEATURE_SOURCES = {"amrfinderplus": "amrfinderplus", "abricate:ncbi": "abricate_ncbi"}
CALLERS = {"amrfinderplus": "amrfinder", "abricate_ncbi": "abricate_amr"}
AUTOMATED = ("sequence_id", "start", "end", "amrfinderplus_call", "abricate_ncbi_call", "pgap_call", "agreement", "name_match")
DECISIONS = ("decision", "final_gene_name", "final_start", "final_end", "curator_note")
REVIEW_FIELDS = ("locus_id",) + AUTOMATED + DECISIONS
TRUTH_FIELDS = ("sequence_id", "start", "end", "gene_name", "gene_id", "copy_id", "database", "database_version", "evidence_tier")
CLASSES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "amr_gene_classes.tsv")
MIN_OVERLAP = 0.5
NOTE = "Agreement between automated sources is not curation: they share reference databases."


def _norm(name):
    return re.sub(r"\s+", "", name or "").casefold()


def compatible(a, b):
    """'exact', 'family' or '' (not compatible)."""
    a, b = _norm(a), _norm(b)
    if a == b:
        return "exact"
    short, long = sorted((a, b), key=len)
    return "family" if short and re.fullmatch(re.escape(short) + r"-\d+", long) else ""


def _overlap(a, b):
    shared = min(a["end"], b["end"]) - max(a["start"], b["start"])
    return a["sequence_id"] == b["sequence_id"] and shared > 0 and shared >= MIN_OVERLAP * min(a["end"] - a["start"], b["end"] - b["start"])


def read_gff(path):
    """CDS (and gene features without a CDS) of a GFF3 file: 0-based half-open, with the gene name or ''."""
    found = {}
    with open(path, encoding="utf-8-sig") as handle:
        for line in handle:
            if line.startswith("##FASTA"):
                break
            parts = line.rstrip("\r\n").split("\t")
            if line.startswith("#") or len(parts) != 9 or parts[2] not in ("CDS", "gene", "pseudogene"):
                continue
            try:
                start, end = int(parts[3]) - 1, int(parts[4])
            except ValueError:
                raise ValueError(f"GFF coordinates are not integers: {line.strip()[:80]}")
            attributes = dict(item.split("=", 1) for item in parts[8].split(";") if "=" in item)
            gene = re.sub(r"\s+", "_", unquote(attributes.get("gene", "")).strip())
            key = (parts[0], start, end)
            gene = gene or found.get(key, {}).get("gene", "")
            found[key] = {"sequence_id": parts[0], "start": start, "end": end, "gene": gene, "source": "pgap"}
    if not found:
        raise ValueError(f"{path} has no gene or CDS features: is it a GFF3 file?")
    return sorted(found.values(), key=lambda c: (c["sequence_id"], c["start"], c["end"]))


def read_amr_calls(features, provenance):
    """(calls, sources, warnings). The annotation record's amr_calls keeps both rows of an identical call; truth_features.tsv keeps only one."""
    rows = [r for r in read_tsv_rows(features, comments=False) if r.get("feature_type") == "amr"]
    record, warnings = {}, []
    if provenance and os.path.isfile(provenance):
        with open(provenance, encoding="utf-8") as handle:
            record = json.load(handle)

    def key(row):
        return (row.get("sequence_id"), str(row.get("start")), str(row.get("end")), row.get("label"), row.get("source"))

    stored = record.get("amr_calls")
    if stored is not None and {key(r) for r in rows} <= {key(r) for r in stored}:
        rows = stored
    else:
        warnings.append("the annotation record does not list the calls of each source (annotated by an earlier version, or not given): where two sources "
                        "made an identical call only one is in truth_features.tsv, so agreement is understated. Remove truth_features.tsv and re-run stage 2.")
    calls, other = [], 0
    for row in rows:
        source = FEATURE_SOURCES.get(row.get("source"))
        if not source:
            other += 1
            continue
        calls.append({"sequence_id": row["sequence_id"], "start": int(row["start"]), "end": int(row["end"]),
                      "gene": re.sub(r"\s+", "_", (row.get("label") or "").strip()), "source": source, "version": row.get("version") or "unreported"})
    if other:
        warnings.append(f"{other} AMR row(s) from other databases are not compared")
    callers = record.get("callers") or {}
    sources = {}
    for source, caller in CALLERS.items():
        status = callers.get(caller) or {}
        mine = [c for c in calls if c["source"] == source]
        sources[source] = {"status": status.get("status") or ("ok" if mine else "unknown"),
                           "caller_version": status.get("version") or (mine[0]["version"] if mine else "unreported")}
        if sources[source]["status"] != "ok":
            warnings.append(f"{source}: status {sources[source]['status']}: a locus it does not list is not evidence that it found nothing")
    return calls, sources, warnings


def build_loci(calls, gff, prefixes):
    """Group the calls into loci and judge agreement."""
    seeds = list(calls) + [c for c in gff if c["gene"] and any(_norm(c["gene"]).startswith(p) for p in prefixes)]
    groups = []
    for call in sorted(seeds, key=lambda c: (c["sequence_id"], c["start"], c["end"], c["source"], c["gene"])):
        joined = [g for g in groups if any(_overlap(call, member) for member in g)]
        merged = [call] + [member for g in joined for member in g]
        groups = [g for g in groups if not any(g is j for j in joined)] + [merged]
    loci = []
    for group in groups:
        anchors = [member for member in group]
        for feature in gff:      # GFF features at this locus, named or not
            if feature not in group and any(_overlap(feature, member) for member in anchors):
                group.append(feature)
        by_source = {s: sorted((c for c in group if c["source"] == s), key=lambda c: (c["start"], c["end"], c["gene"])) for s in SOURCES}
        named = {s: [c for c in v if c["gene"]] for s, v in by_source.items()}
        voting = [s for s in SOURCES if named[s]]
        matches = [compatible(a["gene"], b["gene"]) for i, s in enumerate(voting) for t in voting[i + 1:] for a in named[s] for b in named[t]]
        one_each = all(len(named[s]) == 1 for s in voting)
        if len(voting) < 2:
            agreement = "single_source" if one_each else "disagree"
        else:
            agreement = "agree" if one_each and all(matches) else "disagree"
        called = [c for c in group if c["gene"]]
        locus = {"sequence_id": group[0]["sequence_id"], "start": min(c["start"] for c in called), "end": max(c["end"] for c in called),
                 "agreement": agreement, "name_match": ("family" if "family" in matches else "exact") if agreement == "agree" else ""}
        for source in SOURCES:
            locus[source + "_call"] = "|".join(f"{c['gene'] or '(unnamed)'}@{c['start']}-{c['end']}" for c in by_source[source])
        loci.append(locus)
    loci.sort(key=lambda x: (x["sequence_id"], x["start"], x["end"]))
    for number, locus in enumerate(loci, 1):
        locus["locus_id"] = f"L{number:04d}"
    return loci


def named_calls(locus, source):
    """[(gene, start, end)] of one source at one locus, unnamed features left out."""
    found = []
    for call in (locus[source + "_call"] or "").split("|"):
        if call and not call.startswith("(unnamed)@"):
            gene, span = call.rsplit("@", 1)
            found.append((gene, *map(int, span.split("-"))))
    return found


def _truth_rows(truth, reference):
    lengths = {name: len(sequence) for name, _header, sequence in iter_fasta(reference)}
    rows = {r["sequence_id"]: r for r in read_tsv_rows(truth, comments=False)}
    for name, row in rows.items():
        if lengths.get(name) != int(row["length"]):
            raise ValueError(f"truth.tsv and the reference FASTA disagree about {name}: they are not the same genome")
    return rows


def _write_tsv(path, fields, rows):
    with open(path + ".tmp", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(path + ".tmp", path)


def _write_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(path + ".tmp", path)


def draft(features, truth, reference, accession, out, gff=None, provenance=None, force=False, classes=CLASSES):
    """Write the review table `out` and its draft record `out`.record.json; return (loci, warnings)."""
    if not store_mod.ACCESSION.match(accession or ""):
        raise ValueError("--accession must be a versioned assembly accession such as GCF_000000000.1")
    if os.path.basename(out) == "truth_amr.tsv":
        raise ValueError("a draft is never written as truth_amr.tsv")
    record_path = out + ".record.json"
    if (os.path.exists(out) or os.path.exists(record_path)) and not force:
        raise ValueError(f"{out} already exists (it may hold curator decisions); pass --force to replace it")
    records = _truth_rows(truth, reference)
    if provenance is None:
        provenance = os.path.join(os.path.dirname(os.path.abspath(features)), "annotation_provenance.json")
    calls, sources, warnings = read_amr_calls(features, provenance)
    gff_calls = read_gff(gff) if gff else []
    if gff_calls and not any(c["sequence_id"] in records for c in gff_calls):
        raise ValueError("no sequence id of the GFF is in truth.tsv (a GenBank assembly and a RefSeq GFF name sequences differently)")
    sources["pgap"] = {"status": "ok" if gff else "not_given", "caller_version": os.path.basename(gff) if gff else "", "file_sha256": sha256(gff) if gff else ""}
    plasmid = {n for n, r in records.items() if r["molecule_type"].strip().upper() == "PLASMID"}

    def usable(call):
        return call["sequence_id"] in plasmid and 0 <= call["start"] < call["end"] <= int(records[call["sequence_id"]]["length"])

    dropped = sum(not usable(c) for c in calls)
    if dropped:
        warnings.append(f"{dropped} AMR call(s) are not on a plasmid of truth.tsv or fall outside it, and are not in the table")
    prefixes = [_norm(r["gene_prefix"]) for r in read_tsv_rows(classes) if r.get("gene_prefix")]
    loci = build_loci([c for c in calls if usable(c)], [c for c in gff_calls if usable(c)], prefixes)
    _write_tsv(out, REVIEW_FIELDS, [dict(locus, **{c: "" for c in DECISIONS}) for locus in loci])
    _write_json(record_path, {"schema_version": store_mod.SCHEMA, "accession": accession, "reference_sha256": sha256(reference), "sources": sources,
                              "loci": {x["locus_id"]: {k: str(x[k]) for k in AUTOMATED} for x in loci}, "note": NOTE})
    return loci, warnings


def read_record(path):
    with open(path, encoding="utf-8") as handle:
        record = json.load(handle)
    if not isinstance(record, dict) or record.get("schema_version") != store_mod.SCHEMA or not isinstance(record.get("loci"), dict):
        raise ValueError(f"{path} is not a draft record written by 'amr-truth draft'")
    return record


def read_review(path, record):
    """{key: decision} of one curator's table; ValueError on a changed, missing or undecided row. The key is the locus id, or the content of an added row."""
    rows = read_tsv_rows(path, comments=False)
    if rows and not set(REVIEW_FIELDS) <= set(rows[0]):
        raise ValueError(f"{path}: the review table needs the columns {', '.join(REVIEW_FIELDS)}")
    decisions, seen, undecided = {}, set(), []
    for row in rows:
        row = {k: (v or "").strip() for k, v in row.items() if k}
        locus = row["locus_id"]
        added = locus.startswith("added")
        if locus in seen or not (added or locus in record["loci"]):
            raise ValueError(f"{path}: locus_id {locus!r} is repeated or unknown (a row you add has an id starting with 'added')")
        seen.add(locus)
        if not added and any(row[k] != record["loci"][locus][k] for k in AUTOMATED):
            raise ValueError(f"{path}: {locus}: an automated column was changed; put corrections in the final_ columns")
        decision = row["decision"].lower()
        if decision not in ("accept", "reject"):
            undecided.append(locus)
            continue
        if added and decision != "accept":
            raise ValueError(f"{path}: {locus}: an added row is accepted or removed")
        item = {"decision": decision}
        if decision == "accept":
            if not vat.GENE.match(row["final_gene_name"]):
                raise ValueError(f"{path}: {locus}: an accepted row needs final_gene_name (no spaces)")
            try:
                item.update(sequence_id=row["sequence_id"], gene=row["final_gene_name"], start=int(row["final_start"]), end=int(row["final_end"]))
            except ValueError:
                raise ValueError(f"{path}: {locus}: an accepted row needs integer final_start and final_end (0-based, end excluded)")
        key = f"added {item['sequence_id']}:{item['start']}-{item['end']}:{item['gene']}" if added else locus
        decisions[key] = item
    missing = sorted(set(record["loci"]) - seen)
    if missing:
        raise ValueError(f"{path}: {len(missing)} locus row(s) were removed ({', '.join(missing[:5])}); reject a row instead")
    if undecided:
        raise ValueError(f"{path}: {len(undecided)} row(s) are undecided ({', '.join(undecided[:5])}); decision must be accept or reject")
    return decisions


def differences(first, second):
    """The keys on which two curators' decisions differ."""
    return sorted(k for k in set(first) | set(second) if first.get(k) != second.get(k))


def _database_versions(items, needed):
    versions = {}
    for item in items or []:
        source, _, version = item.partition("=")
        version = version.strip()
        if source not in SOURCES or version.casefold() in ("", "unreported", "unknown", "none", "na", "tbd", "?") or "<" in version or ";" in version:
            raise ValueError(f"--database-version must be SOURCE=VERSION with SOURCE one of {', '.join(SOURCES)} and a real version (got {item!r})")
        versions[source] = version
    missing = [s for s in needed if s not in versions]
    if missing or not versions:
        raise ValueError("--database-version is required for: " + ", ".join(missing or SOURCES[:1]))
    return versions


def promote(record_path, reviews, truth, reference, tier, curators, versions, date, confirmed, store=store_mod.DEFAULT_STORE, force=False, today=None):
    """Write the store entry; return its provenance. Raises ValueError with the reason when it must not."""
    if not confirmed:
        raise ValueError("--confirm-reviewed is required: promotion is a deliberate human step")
    if tier not in store_mod.TIERS:
        raise ValueError("--tier must be one of " + ", ".join(store_mod.TIERS))
    curators = [" ".join((c or "").split()) for c in curators or []]
    problem = store_mod.curator_problem(tier, curators)
    if problem:
        raise ValueError(problem)
    wanted = store_mod.CURATORS_PER_TIER[tier]
    reviews = list(reviews or [])
    if len(reviews) != wanted:
        raise ValueError(f"tier {tier} takes {wanted} --review table(s)" + (", one per curator in the same order" if wanted else " (a draft is the automated calls)"))
    if wanted == 2 and os.path.samefile(reviews[0], reviews[1]):
        raise ValueError("curated_double needs two review tables, one filled in by each curator")
    try:
        when = datetime.date.fromisoformat(date or "")
    except ValueError:
        raise ValueError("--date must be the review date, YYYY-MM-DD")
    if when > (today or datetime.date.today()):
        raise ValueError("--date is in the future")
    record = read_record(record_path)
    accession = str(record.get("accession"))
    if not store_mod.ACCESSION.match(accession):
        raise ValueError("the draft record has no valid assembly accession")
    if sha256(reference) != record.get("reference_sha256"):
        raise ValueError("the reference FASTA is not the one the draft was made from (SHA-256 differs)")
    _truth_rows(truth, reference)
    decisions = [read_review(path, record) for path in reviews]
    if len(decisions) == 2:
        differing = differences(*decisions)
        if differing:
            raise ValueError(f"the two curators differ on {len(differing)} locus/loci ({', '.join(differing[:5])}); resolve them in both tables first")
    called = [s for s in SOURCES if any(named_calls(x, s) for x in record["loci"].values())]
    versions = _database_versions(versions, called)
    if decisions:
        accepted = [(k, d["sequence_id"], d["start"], d["end"], d["gene"]) for k, d in decisions[0].items() if d["decision"] == "accept"]
    else:
        accepted = []
        for key, locus in record["loci"].items():
            gene, start, end = next(call for s in SOURCES for call in named_calls(locus, s))
            accepted.append((key, locus["sequence_id"], start, end, gene))
    if not accepted:
        raise ValueError("no gene copy was accepted: an empty truth table is not stored")
    rows, copies = [], set()
    for key, sequence, start, end, gene in sorted(accepted, key=lambda a: (a[1], a[2], a[3], a[4])):
        locus = record["loci"].get(key)
        used = [s for s in SOURCES if locus and named_calls(locus, s)]
        copy_id = f"{sequence}:{start}-{end}:{gene}"
        if copy_id in copies:
            raise ValueError(f"the gene copy {copy_id} is accepted twice")
        copies.add(copy_id)
        rows.append({"sequence_id": sequence, "start": start, "end": end, "gene_name": gene, "gene_id": gene, "copy_id": copy_id,
                     "database": "+".join(used) or "added_by_curator", "database_version": ";".join(f"{s}={versions[s]}" for s in used) or "not_from_a_database",
                     "evidence_tier": "auto_derived" if tier == "draft" else tier})
    truth_path, provenance_path = store_mod.entry_paths(store, accession)
    if (os.path.exists(truth_path) or os.path.exists(provenance_path)) and not force:
        raise ValueError(f"the store already has an entry for {accession}; pass --force to replace it")
    os.makedirs(store, exist_ok=True)
    staged = truth_path + ".new"
    _write_tsv(staged, TRUTH_FIELDS, rows)
    try:
        vat.validate(staged, truth)
    except ValueError:
        os.remove(staged)
        raise
    os.replace(staged, truth_path)
    provenance = {"schema_version": store_mod.SCHEMA, "accession": accession, "reference_sha256": record["reference_sha256"], "tier": tier,
                  "curators": curators, "date": when.isoformat(), "database_versions": versions, "sources": record.get("sources"),
                  "gene_copies": len(rows), "truth_file": os.path.basename(truth_path), "truth_sha256": sha256(truth_path),
                  "draft_record_sha256": sha256(record_path), "review_sha256": [sha256(p) for p in reviews], "note": NOTE}
    _write_json(provenance_path, provenance)
    return provenance


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    d = sub.add_parser("draft")
    for name in ("--features", "--truth", "--reference", "--accession", "--out"):
        d.add_argument(name, required=True)
    d.add_argument("--gff")
    d.add_argument("--annotation-provenance")
    d.add_argument("--force", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("--record", required=True)
    c.add_argument("--review", action="append", required=True)
    p = sub.add_parser("promote")
    for name in ("--record", "--truth", "--reference", "--date"):
        p.add_argument(name, required=True)
    p.add_argument("--tier", required=True, choices=store_mod.TIERS)
    p.add_argument("--review", action="append", default=[])
    p.add_argument("--curator", action="append", default=[])
    p.add_argument("--database-version", action="append", default=[])
    p.add_argument("--store", default=store_mod.DEFAULT_STORE)
    p.add_argument("--confirm-reviewed", action="store_true")
    p.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "draft":
            loci, warnings = draft(args.features, args.truth, args.reference, args.accession, args.out, args.gff, args.annotation_provenance, args.force)
            for warning in warnings:
                print(f"WARNING: {warning}", file=sys.stderr)
            counts = ", ".join(f"{sum(x['agreement'] == a for x in loci)} {a}" for a in ("agree", "disagree", "single_source"))
            print(f"Wrote {len(loci)} locus/loci ({counts}) to {args.out}. DRAFT. {NOTE}")
        elif args.action == "compare":
            if len(args.review) != 2:
                raise ValueError("compare takes exactly two --review tables")
            record = read_record(args.record)
            first, second = (read_review(path, record) for path in args.review)
            differing = differences(first, second)
            total = len(set(first) | set(second))
            print(f"The curators agree on {total - len(differing)} of {total} locus/loci.")
            for key in differing:
                print(f"  differ: {key}: {first.get(key, 'absent')} / {second.get(key, 'absent')}")
            return 1 if differing else 0
        else:
            info = promote(args.record, args.review, args.truth, args.reference, args.tier, args.curator, args.database_version, args.date,
                           args.confirm_reviewed, args.store, args.force)
            print(f"Stored {info['gene_copies']} gene copy/copies for {info['accession']} as {info['tier']} in {args.store}.")
    except (ValueError, OSError) as exc:
        raise SystemExit(f"ERROR: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
