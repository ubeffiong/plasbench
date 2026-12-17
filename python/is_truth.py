#!/usr/bin/env python3
"""The reference truth catalogue of mobile elements on the reference plasmids (docs/INSERTION_SEQUENCE_PLAN.md, section 9).

  python python/is_truth.py --data-dir data --samples sheet.tsv --scores results/scores.tsv --out-prefix results/benchmark

Built from the reference annotation alone: no tool result is read, so it can be checked before any tool is judged. Four tables:
  truth_mge_features  one row per insertion sequence locus or curated element, with a stable feature_id, its confidence and its context
  arg_mge_links       every resistance gene within 1 kb of an insertion sequence
  mge_context         one row per reference plasmid: copy number, density, families, diversity, resistance genes
  mge_provenance      which caller ran on each isolate, with version, database, search scope and the grouping rule

Confidence (fixed before any tool result):
  high       curated by a person and reviewed (or a table with no review_status column), or reported by both IS callers
  moderate   reported by one caller
  uncertain  marked partial by the caller, or touching the end of a sequence that is not circular (it may continue beyond)
An element reported as two pieces at both ends of a circular sequence is one feature with a negative start (split_at_origin).
validation_status is curated, automated, or uncertain (an automated call of uncertain confidence). PlasBench does not infer composite
transposons or other elements: they come from data/<sample>/truth_mobile_elements.tsv. A blank is "not recorded", never "no".

It changes no score or ranking. Standard library only.
"""

import argparse
import datetime
import hashlib
import platform
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import annotate_reference  # noqa: E402
import plasbench  # noqa: E402
import is_census as census  # noqa: E402
import is_content  # noqa: E402
import is_context  # noqa: E402
import is_loci  # noqa: E402
import is_retention as retention  # noqa: E402
from stratify_recovery import NEAR_IS_BP, read_feature_rows  # noqa: E402

FEATURE_FIELDS = ("study_id", "isolate_id", "plasmid_id", "feature_id", "feature_type", "family", "element_name", "start", "end",
                  "strand", "length", "completeness", "caller", "database_version", "confidence", "validation_status", "review_status", "upstream_gene",
                  "upstream_distance", "downstream_gene", "downstream_distance", "nearest_arg", "arg_distance", "arg_within_1kb",
                  "composite_element", "copies_on_plasmid", "on_chromosome")
LINK_FIELDS = ("study_id", "isolate_id", "plasmid_id", "feature_id", "element_name", "family", "confidence", "gene", "gene_start",
               "gene_end", "distance", "gene_position")
CONTEXT_FIELDS = ("study_id", "isolate_id", "plasmid_id", "length", "is_copies", "is_per_10kb", "is_families", "shannon_families",
                  "simpson_families", "repeated_elements", "amr_genes", "amr_genes_near_is", "composite_transposons")
PROVENANCE_FIELDS = ("study_id", "isolate_id", "status", "reason", "caller", "caller_status", "version", "database", "database_sha256",
                     "chromosome_searched", "grouping_min_reciprocal_overlap")
RUN_FIELDS = ("key", "value")
TABLES = (("truth_mge_features", FEATURE_FIELDS), ("arg_mge_links", LINK_FIELDS), ("mge_context", CONTEXT_FIELDS),
          ("mge_provenance", PROVENANCE_FIELDS))


feature_id = is_loci.feature_id


def distance(a_start, a_end, b_start, b_end, length, circular):
    """Bases between two intervals, across the origin of a circular sequence when that is shorter."""
    shifts = (-length, 0, length) if circular else (0,)
    return min(max(0, max(a_start, b_start + s) - min(a_end, b_end + s)) for s in shifts)


def isolate_tables(sample, study, data_dir):
    """(feature rows, link rows, plasmid rows, provenance rows) of one isolate."""
    sample_dir = Path(data_dir) / sample
    isolate, plasmid_rows, loci = census.census_isolate(sample, study, "", data_dir)
    record = census.provenance(sample_dir) or {}
    base = {"study_id": study, "isolate_id": sample}
    provenance = []
    for name in ("isescan", "isfinder"):
        caller = (record.get("callers") or {}).get(name) or {}
        provenance.append(dict(base, status=isolate["status"], reason=isolate["reason"], caller=name,
                               caller_status=caller.get("status", ""), version=caller.get("version", ""),
                               database=caller.get("database", ""), database_sha256=caller.get("database_sha256", ""),
                               chromosome_searched=isolate.get("chromosome_searched", ""),
                               grouping_min_reciprocal_overlap=is_loci.MIN_RECIPROCAL_OVERLAP))
    if isolate["status"] != "measured":
        return [], [], [], provenance
    truth = census.read_tsv(sample_dir / "truth.tsv")
    lengths = {r["sequence_id"]: int(r["length"]) for r in truth if str(r.get("length", "")).isdigit()}
    molecules = {r["sequence_id"]: (r.get("molecule_type") or "").upper() for r in truth}
    circular = set()
    if (sample_dir / "truth_circular.tsv").is_file():
        circular = {r["sequence_id"] for r in census.read_tsv(sample_dir / "truth_circular.tsv")}
    rows = read_feature_rows(str(sample_dir / "truth_features.tsv"))
    genes = read_feature_rows(str(sample_dir / "truth_proteins.tsv")) or [
        r for r in rows if r.get("feature_type") not in (retention.IS, "replicon", "mob", "rRNA")]
    resistance = retention.resistance_genes(sample_dir, rows)
    curated = is_context.read_elements(sample_dir, lengths)
    has_curation = (sample_dir / "truth_mobile_elements.tsv").is_file()
    composites = [e for e in curated if e["element_type"] == "composite_transposon"]
    loci = is_loci.join_at_origin(loci, lengths, circular)
    chromosome_searched = isolate.get("chromosome_searched") == "yes"
    on_chromosome = {f.get("label") for f in loci if molecules.get(f["sequence_id"]) == "CHROMOSOME"}
    measured_amr = isolate.get("amr_measured")

    entries = [dict(f, feature_type=retention.IS, name=f.get("label", ""), family=retention.family_of(f), caller=f.get("source", ""))
               for f in loci if molecules.get(f["sequence_id"]) == "PLASMID"]
    entries += [dict(e, feature_type=e["element_type"], family="", caller="curated", version="", curated=True)
                for e in curated if molecules.get(e["sequence_id"]) == "PLASMID"]
    features, links = [], []
    for entry in sorted(entries, key=lambda f: (f["sequence_id"], f["start"], f["end"], f["feature_type"])):
        plasmid, start, end = entry["sequence_id"], entry["start"], entry["end"]
        length, ring = lengths.get(plasmid, 0), plasmid in circular
        strand = entry.get("strand") or ""
        completeness = entry.get("completeness") or ("" if entry["caller"] != "curated" else "complete")
        level = is_loci.confidence(entry["caller"], completeness, start, end, length, ring)
        # A table with a review_status column is a curator's work that someone else may not have checked yet: it is moderate until "reviewed".
        predicted = bool(entry.get("curated")) and entry.get("review_status") == "caller_prediction"      # an element caller's output, never curated truth
        pending = bool(entry.get("curated")) and entry.get("review_status", "") not in ("", "reviewed")
        if pending and level == "high":
            level = "moderate"
        if entry.get("curated") and entry.get("review_status") == "reviewed_ambiguous":
            level = "uncertain"         # a person looked and could not confirm the boundaries: kept and shown, never in a headline figure
        identifier = feature_id(sample, plasmid, entry["feature_type"], entry["name"], start, end)
        sides = {side: (gene.get("gene") or gene.get("label") or "", gap) for side, gene, gap in
                 is_context.neighbours(entry, [g for g in genes if g.get("sequence_id") == plasmid])}
        up, down = (sides.get("right"), sides.get("left")) if strand == "-" else (sides.get("left"), sides.get("right"))
        near = sorted((distance(start, end, a, b, length, ring), name, a, b) for seq, a, b, name in resistance if seq == plasmid)
        nearest = near[0] if near else None
        features.append(dict(
            base, plasmid_id=plasmid, feature_id=identifier, feature_type=entry["feature_type"], family=entry["family"],
            element_name=entry["name"], start=start, end=end, strand=strand, length=end - start, completeness=completeness,
            caller=(entry.get("source") or "element caller") if predicted else entry["caller"], database_version=entry.get("version", ""), confidence=level,
            validation_status="automated" if predicted else "curated" if entry["caller"] == "curated" else "uncertain" if level == "uncertain" else "automated",
            review_status=entry.get("review_status", "") if entry.get("curated") else "",
            upstream_gene=up[0] if up else "", upstream_distance=up[1] if up else "",
            downstream_gene=down[0] if down else "", downstream_distance=down[1] if down else "",
            nearest_arg=nearest[1] if nearest else "", arg_distance=nearest[0] if nearest else "",
            arg_within_1kb=("yes" if nearest and nearest[0] <= NEAR_IS_BP else "no") if measured_amr or resistance else "",
            composite_element=";".join(e["name"] for e in composites if e["sequence_id"] == plasmid and start >= e["start"]
                                       and end <= e["end"] and entry["feature_type"] == retention.IS),
            copies_on_plasmid=sum(1 for f in entries if f["sequence_id"] == plasmid and f["name"] == entry["name"]
                                  and f["feature_type"] == entry["feature_type"]),
            on_chromosome=("yes" if entry["name"] in on_chromosome else "no") if chromosome_searched and entry["caller"] != "curated" else ""))
        if entry["feature_type"] != retention.IS:
            continue
        for gap, name, a, b in near:
            if gap <= NEAR_IS_BP:
                side = "overlapping" if gap == 0 and a < end and b > start else \
                       ("downstream" if (a >= end) != (strand == "-") else "upstream")
                links.append(dict(base, plasmid_id=plasmid, feature_id=identifier, element_name=entry["name"], family=entry["family"],
                                  confidence=level, gene=name, gene_start=a, gene_end=b, distance=gap, gene_position=side))
    plasmids = []
    for row in plasmid_rows:
        families = Counter(name for name in row["_families"] if name)
        shannon = simpson = ""
        if sum(families.values()) >= is_content.MIN_COPIES_FOR_DIVERSITY:
            _, shannon, simpson = is_content.diversity(families)
        length = lengths.get(row["sequence_id"], 0)
        plasmids.append(dict(base, plasmid_id=row["sequence_id"], length=length, is_copies=row["is_copies"],
                             is_per_10kb="%.3f" % (row["is_copies"] * 10000.0 / length) if length else "",
                             is_families=row["is_families"], shannon_families=shannon, simpson_families=simpson,
                             repeated_elements=row["repeated_elements"], amr_genes=row["amr_genes"],
                             amr_genes_near_is=row["amr_genes_near_is"],
                             composite_transposons=sum(e["sequence_id"] == row["sequence_id"] for e in composites) if has_curation else ""))
    return features, links, plasmids, provenance


def git_commit():
    try:
        done = subprocess.run(["git", "-C", str(HERE.parent), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def run_metadata(sheet, scores):
    """What is needed to reproduce the mobile element tables of one run; a blank value is "not recorded"."""
    digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest() if path and Path(path).is_file() else ""
    values = [("generated_utc", datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
              ("plasbench_version", plasbench.__version__), ("git_commit", git_commit()), ("python_version", platform.python_version()),
              ("platform", platform.platform()), ("cohort_sheet_sha256", digest(sheet)), ("scores_sha256", digest(scores)),
              ("annotation_parser_revision", annotate_reference.PARSER_REVISION),
              ("resolver_min_reciprocal_overlap", is_loci.MIN_RECIPROCAL_OVERLAP), ("arg_is_distance_bp", NEAR_IS_BP)]
    values += [("evaluation_%s" % k, v) for k, v in sorted(retention.settings().items())]
    values += [("alignment_%s" % k, v) for k, v in sorted(retention.alignment_filters().items())]
    return [{"key": k, "value": v} for k, v in values]


def run(data_dir, sheet, scores, out_prefix):
    known = census.read_cohort([sheet]) if sheet and Path(sheet).is_file() else {}
    scored = {(r.get("sample") or "").strip() for r in census.read_tsv(scores)} if scores and Path(scores).is_file() else set(known)
    collected = [[], [], [], []]
    for sample in sorted(s for s in scored if s):
        for into, rows in zip(collected, isolate_tables(sample, known.get(sample, (census.UNKNOWN_STUDY, ""))[0], data_dir)):
            into.extend(rows)
    # Without a finished IS caller or a curated element there is nothing to describe, and an old table must not stay.
    measured = bool(collected[2] or collected[0])
    for (name, fields), rows in zip(TABLES, collected):
        path = Path("%s.%s.tsv" % (out_prefix, name))
        if measured:
            census.write_tsv(path, fields, rows)
        elif path.is_file():
            path.unlink()
    metadata = Path("%s.mge_run.tsv" % out_prefix)
    if measured:
        census.write_tsv(metadata, RUN_FIELDS, run_metadata(sheet, scores))
    elif metadata.is_file():
        metadata.unlink()
    return len(collected[0])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--samples", default="", help="the run's sample sheet (the study of each isolate)")
    parser.add_argument("--scores", default="", help="scores.tsv: only the isolates of this run are described")
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    try:
        count = run(args.data_dir, args.samples, args.scores, args.out_prefix)
    except ValueError as exc:
        sys.exit("ERROR: %s" % exc)
    print("IS truth catalogue: %d reference feature(s)%s" % (count, "" if count else "; no IS call or curated element"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
