#!/usr/bin/env python3
"""Census of insertion sequences (IS) on the reference plasmids of a cohort (docs/INSERTION_SEQUENCE_PLAN.md, phase 1).

It reads only what stage 2 already wrote (truth.tsv, truth_features.tsv, annotation_provenance.json) and the cohort sheet. It never
reads a tool's predictions or scores, and it changes no score or ranking. It answers one question: do enough independent studies
have IS-bearing plasmids, and resistance genes next to an IS, for the later phases to be worth building? The criterion is in
config/is_census_criterion.tsv and was fixed before any census was run.

  python python/is_census.py --samples cohorts/x.tsv [--samples y.tsv] --data-dir data --out-prefix results/is_census

Writes <prefix>.plasmids.tsv, <prefix>.isolates.tsv, <prefix>.groups.tsv, <prefix>.handcheck.tsv and <prefix>.summary.json.

Rules
  * "Not searched", "caller failed" and "not annotated" are blank, never zero.
  * A study is the cohort sheet's cluster_key, else bioproject. Isolates with neither share ONE unknown study, so a missing
    value can never add independence.
  * Decision: "go" when every required group meets both minima. Otherwise "incomplete" while any isolate is unmeasured (it could
    still change the answer), and "no_go" only when every isolate was measured.
  * Isolates of the registered study are refused unless --acknowledge-foreknowledge is given: looking at their references before
    the protocol is registered has to be declared in it.

Standard library only.
"""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import is_loci  # noqa: E402
from plasbench_common import tsv_reader  # noqa: E402
from stratify_recovery import AMR_CALLERS, NEAR_IS_BP, read_feature_rows  # noqa: E402

CRITERION = ROOT / "config" / "is_census_criterion.tsv"
REGISTERED = (ROOT / "cohorts" / "proposed-independent-v1.tsv", ROOT / "cohorts" / "negative-controls-v1.tsv")
IS = "insertion_sequence"
HANDCHECK_N = 30
UNKNOWN_STUDY = "unknown_study"

PLASMID_FIELDS = ("sample", "sequence_id", "study", "organism", "length", "callers", "is_copies", "is_families", "is_elements",
                  "repeated_elements", "elements_shared_with_chromosome", "amr_genes", "amr_genes_near_is")
ISOLATE_FIELDS = ("sample", "study", "organism", "status", "reason", "plasmids", "callers", "chromosome_searched", "loci",
                  "loci_both_callers", "annotation_seconds")
GROUP_FIELDS = ("group", "n_plasmids", "n_isolates", "n_studies", "meets_criterion")
CHECK_FIELDS = ("sample", "sequence_id", "start", "end", "label", "family", "source", "verdict", "note")


read_tsv = tsv_reader()


def write_tsv(path, fields, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_criterion(path=CRITERION):
    values = {row["key"]: row["value"] for row in read_tsv(path)}
    return {"min_plasmids": int(values["min_plasmids"]), "min_studies": int(values["min_studies"]),
            "required_groups": [g.strip() for g in values["required_groups"].split(",") if g.strip()], "fixed_on": values["fixed_on"]}


def read_cohort(paths):
    """{sample_id: (study, organism)} from one or more cohort sheets."""
    out = {}
    for path in paths:
        for row in read_tsv(path):
            sample = (row.get("sample_id") or "").strip()
            if sample and not sample.startswith("#"):
                study = (row.get("cluster_key") or "").strip() or (row.get("bioproject") or "").strip() or UNKNOWN_STUDY
                out[sample] = (study, " ".join((row.get("organism") or "").split()[:2]))
    return out


def registered_samples(paths=REGISTERED):
    return {s for p in paths if Path(p).is_file() for s in read_cohort([p])}


def provenance(sample_dir):
    try:
        return json.loads((sample_dir / "annotation_provenance.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def merge_intervals(rows):
    """Overlapping intervals counted once: two AMR databases reporting one gene are one gene."""
    merged = []
    for start, end in sorted((r["start"], r["end"]) for r in rows):
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def census_isolate(sample, study, organism, data_dir):
    """(isolate row, plasmid rows, IS loci) for one isolate. An unmeasured isolate gives no plasmid rows."""
    sample_dir = Path(data_dir) / sample
    base = {"sample": sample, "study": study, "organism": organism}

    def unmeasured(reason):
        return dict(base, status="not_measured", reason=reason), [], []

    record = provenance(sample_dir)
    if record is None:
        return unmeasured("no annotation_provenance.json")
    try:
        truth = read_tsv(sample_dir / "truth.tsv")
    except OSError:
        return unmeasured("no truth.tsv")
    if not (sample_dir / "truth_features.tsv").is_file():
        return unmeasured("no truth_features.tsv")
    callers = record.get("callers") or {}
    status = {name: (callers.get(name) or {}).get("status") for name in ("isescan", "isfinder")}
    ran = [name for name, value in status.items() if value == "ok"]
    if not ran:
        return unmeasured("no insertion sequence caller finished (isescan: %s, isfinder: %s)" % (status["isescan"], status["isfinder"]))
    if any((r.get("molecule_type") or "").upper() == "REVIEW" for r in truth):
        return unmeasured("truth.tsv has REVIEW rows: it is not known which sequences are plasmids")
    plasmids = [r for r in truth if (r.get("molecule_type") or "").upper() == "PLASMID"]
    chromosomes = {r["sequence_id"] for r in truth if (r.get("molecule_type") or "").upper() == "CHROMOSOME"}
    # ISFinder BLAST searches the whole reference; ISEScan says which scope it searched.
    chromosome_searched = "isfinder" in ran or (callers.get("isescan") or {}).get("chromosome_searched") is not False
    rows = read_feature_rows(str(sample_dir / "truth_features.tsv"))
    loci = is_loci.resolve([r for r in rows if r.get("feature_type") == IS])[0]     # tables written before grouping are grouped here
    lengths = {r["sequence_id"]: int(r["length"]) for r in truth if str(r.get("length", "")).isdigit()}
    circular_path = sample_dir / "truth_circular.tsv"
    circular = {r["sequence_id"] for r in read_tsv(circular_path)} if circular_path.is_file() else set()
    loci = is_loci.join_at_origin(loci, lengths, circular)      # one element split at the origin is one copy
    amr_measured = any((callers.get(name) or {}).get("status") == "ok" for name in AMR_CALLERS)
    on_chromosome = {f["label"] for f in loci if f["sequence_id"] in chromosomes}
    out = []
    for plasmid in plasmids:
        sequence = plasmid["sequence_id"]
        mine = [f for f in loci if f["sequence_id"] == sequence]
        labels = [f["label"] for f in mine]
        families = {f.get("family") or (f["label"] if f.get("source") == "isescan" else "") for f in mine} - {""}
        row = dict(base, sequence_id=sequence, length=plasmid.get("length", ""), callers="+".join(ran), is_copies=len(mine),
                   # Family names come from ISEScan only; without it they are not measured.
                   is_families=len(families) if "isescan" in ran else "",
                   is_elements=len(set(labels)), repeated_elements=sum(1 for name in set(labels) if labels.count(name) > 1),
                   elements_shared_with_chromosome=len(set(labels) & on_chromosome) if chromosome_searched else "",
                   amr_genes="", amr_genes_near_is="")
        row["_families"] = [f.get("family") or (f["label"] if f.get("source") == "isescan" else "") for f in mine] if "isescan" in ran else []
        row["_caller_versions"] = "; ".join("%s %s" % (name, (callers.get(name) or {}).get("version", "unreported")) for name in ran)
        row["_database"] = (callers.get("isfinder") or {}).get("database", "") if "isfinder" in ran else ""
        if amr_measured:
            genes = merge_intervals([r for r in rows if r.get("sequence_id") == sequence and r.get("feature_type") == "amr"])
            row["amr_genes"] = len(genes)
            row["amr_genes_near_is"] = sum(1 for start, end in genes
                                           if any(start - NEAR_IS_BP <= i["end"] and i["start"] - NEAR_IS_BP <= end for i in mine))
        out.append(row)
    seconds = [(callers.get(name) or {}).get("seconds") for name in ran]
    isolate = dict(base, status="measured", reason="" if amr_measured else "no AMR caller finished: resistance genes not measured",
                   plasmids=len(plasmids), callers="+".join(ran), chromosome_searched="yes" if chromosome_searched else "no",
                   loci=len(loci), loci_both_callers=sum(1 for f in loci if "+" in f.get("source", "")) if len(ran) == 2 else "",
                   annotation_seconds=max(s for s in seconds if s is not None) if any(s is not None for s in seconds) else "",
                   amr_measured=amr_measured)
    return isolate, out, [dict(f, sample=sample) for f in loci]


def group_table(plasmids, criterion):
    tests = {"all_plasmids": lambda r: True,
             "is_bearing": lambda r: r["is_copies"] > 0,
             "is_none": lambda r: r["is_copies"] == 0,
             "is_1_to_4": lambda r: 0 < r["is_copies"] < 5,
             "is_5_plus": lambda r: r["is_copies"] >= 5,
             "repeated_element": lambda r: r["repeated_elements"] > 0,
             "shares_element_with_chromosome": lambda r: r["elements_shared_with_chromosome"] not in ("", 0),
             "arg_carrying": lambda r: r["amr_genes"] not in ("", 0),
             "arg_near_is": lambda r: r["amr_genes_near_is"] not in ("", 0)}
    out = []
    for name, test in tests.items():
        members = [r for r in plasmids if test(r)]
        studies = {r["study"] for r in members}
        meets = len(members) >= criterion["min_plasmids"] and len(studies) >= criterion["min_studies"]
        out.append({"group": name, "n_plasmids": len(members), "n_isolates": len({r["sample"] for r in members}),
                    "n_studies": len(studies), "meets_criterion": ("yes" if meets else "no") if name in criterion["required_groups"] else ""})
    return out


def decide(groups, isolates, criterion):
    required = [g for g in groups if g["group"] in criterion["required_groups"]]
    if len(required) == len(criterion["required_groups"]) and required and all(g["meets_criterion"] == "yes" for g in required):
        return "go"
    incomplete = not isolates or any(i["status"] != "measured" or not i.get("amr_measured") for i in isolates)
    return "incomplete" if incomplete else "no_go"


def handcheck(loci, previous, count=HANDCHECK_N):
    """A fixed, reproducible sample of loci to inspect by hand (ordered by a hash of the locus). Verdicts already filled in are kept."""
    def key(f):
        return (f["sample"], f["sequence_id"], str(f["start"]), str(f["end"]))
    chosen = sorted(loci, key=lambda f: hashlib.sha256("|".join(key(f)).encode("utf-8")).hexdigest())[:count]
    kept = {key(r): r for r in previous}
    rows = [dict(f, verdict=kept.get(key(f), {}).get("verdict", ""), note=kept.get(key(f), {}).get("note", "")) for f in chosen]
    # A judged locus that left the sample is not thrown away.
    rows += [r for k, r in kept.items() if (r.get("verdict") or r.get("note")) and k not in {key(f) for f in chosen}]
    return rows


def run(samples, data_dir, out_prefix, criterion, acknowledged=False, registered=None):
    cohort = read_cohort(samples)
    if not cohort:
        raise SystemExit("ERROR: no sample_id found in the cohort sheet(s)")
    overlap = sorted(set(cohort) & (registered_samples() if registered is None else registered))
    if overlap and not acknowledged:
        raise SystemExit(
            "ERROR: %d isolate(s) are in the registered study (for example %s). Looking at their references before the protocol is registered "
            "must be declared in it. Declare it, then add --acknowledge-foreknowledge, or census other isolates." % (len(overlap), overlap[0]))
    isolates, plasmids, loci = [], [], []
    for sample, (study, organism) in sorted(cohort.items()):
        isolate, rows, found = census_isolate(sample, study, organism, data_dir)
        isolates.append(isolate)
        plasmids += rows
        loci += found
    groups = group_table(plasmids, criterion)
    measured = [i for i in isolates if i["status"] == "measured"]
    both = [i for i in measured if i["loci_both_callers"] != ""]
    seconds = sorted(i["annotation_seconds"] for i in measured if i["annotation_seconds"] != "")
    summary = {
        "decision": decide(groups, isolates, criterion), "criterion": criterion,
        "isolates": len(isolates), "isolates_measured": len(measured), "plasmids": len(plasmids),
        "registered_isolates_included": len(overlap), "cohort_sheets": [str(p) for p in samples],
        "caller_agreement": {"isolates_with_both_callers": len(both), "loci": sum(i["loci"] for i in both),
                             "loci_found_by_both": sum(i["loci_both_callers"] for i in both)},
        "annotation_seconds": {"measured_isolates": len(seconds), "median": seconds[len(seconds) // 2] if seconds else None,
                               "max": seconds[-1] if seconds else None},
        "meaning": "A census of annotated IS loci on the reference plasmids. It scores no tool and uses no prediction."}
    prefix = Path(out_prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    check_path = Path("%s.handcheck.tsv" % prefix)
    previous = read_tsv(check_path) if check_path.is_file() else []
    write_tsv("%s.plasmids.tsv" % prefix, PLASMID_FIELDS, plasmids)
    write_tsv("%s.isolates.tsv" % prefix, ISOLATE_FIELDS, isolates)
    write_tsv("%s.groups.tsv" % prefix, GROUP_FIELDS, groups)
    write_tsv(check_path, CHECK_FIELDS, handcheck(loci, previous))
    Path("%s.summary.json" % prefix).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def sheet_digest(path):
    """sha256 of a sheet with line endings normalised, so a checkout on another system does not look like a changed sheet."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def cohort_card(out_prefix, cohort_sheet, summary):
    """The record behind the insertion sequence line of a cohort's "About this cohort" card (plasbench/cohort_about.py): counts from this
    census restricted to the sheet it describes. The census must cover only isolates of that sheet; isolates it left out are counted."""
    ids = {(r.get("sample_id") or "").strip() for r in read_tsv(cohort_sheet)} - {""}
    isolates = read_tsv("%s.isolates.tsv" % out_prefix)
    extra = sorted({r["sample"] for r in isolates} - ids)
    if extra:
        raise SystemExit("ERROR: the census holds %d isolate(s) that are not in %s (for example %s); its counts would not describe that cohort" % (len(extra), cohort_sheet, extra[0]))
    groups = {g["group"]: g for g in read_tsv("%s.groups.tsv" % out_prefix)}
    return {"cohort": Path(cohort_sheet).stem, "sheet_sha256": sheet_digest(cohort_sheet), "decision": summary["decision"],
            "cohort_isolates": len(ids), "censused_isolates": len(isolates), "measured_isolates": summary["isolates_measured"], "plasmids": summary["plasmids"],
            "callers": sorted({c for r in isolates for c in (r.get("callers") or "").replace(";", ",").split(",") if c}),
            "groups": {name: {"plasmids": int(g["n_plasmids"]), "studies": int(g["n_studies"])} for name, g in groups.items()
                       if name in ("is_bearing", "is_5_plus", "arg_carrying", "arg_near_is")}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--samples", action="append", required=True, help="cohort sheet with sample_id and cluster_key or bioproject; repeatable")
    parser.add_argument("--data-dir", required=True, help="the data folder stage 2 annotated")
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--acknowledge-foreknowledge", action="store_true",
                        help="include isolates of the registered study; you must declare it in the protocol")
    parser.add_argument("--cohort-sheet", help="with --cohort-card: the cohort the card describes; the census may cover part of it, never more")
    parser.add_argument("--cohort-card", help="also write the record the 'About this cohort' card shows, normally cohorts/<name>.is_census.json")
    args = parser.parse_args(argv)
    if bool(args.cohort_card) != bool(args.cohort_sheet):
        parser.error("--cohort-card and --cohort-sheet go together")
    summary = run(args.samples, args.data_dir, args.out_prefix, read_criterion(), args.acknowledge_foreknowledge)
    print("Insertion sequence census: %d of %d isolate(s) measured, %d plasmid(s). Decision: %s"
          % (summary["isolates_measured"], summary["isolates"], summary["plasmids"], summary["decision"]))
    if args.cohort_card:
        card = cohort_card(args.out_prefix, args.cohort_sheet, summary)
        with open(args.cohort_card, "w", encoding="utf-8", newline="\n") as handle:      # Path.write_text(newline=) needs Python 3.10
            handle.write(json.dumps(card, indent=2, sort_keys=True) + "\n")
        print("Cohort card record: %s" % args.cohort_card)
    return 0


if __name__ == "__main__":
    sys.exit(main())
