#!/usr/bin/env python3
"""Mobile element context of annotated reference plasmids (docs/INSERTION_SEQUENCE_PLAN.md, phase 5, the parts that need no tool results).

Describes the truth; it scores no tool and changes no score or rank. Reads a data folder of annotated isolates (one folder per sample with
truth.tsv, truth_features.tsv and annotation_provenance.json, as written by stage 2 or scripts/is_census_annotate.sh) and writes:

  <prefix>.composite.tsv   candidate composite transposons: two IS loci of the same element (or, without ISFinder, the same family) on one
                           plasmid, at most --max-span bp apart, with the resistance genes between them. CANDIDATES: orientation is not
                           in the feature table, so inverted or direct repeats are not told apart, and no curation has confirmed one.
  <prefix>.neighbours.tsv  each resistance gene within 1 kb of an IS: the nearest IS on each side, with the distance, and whether it is flanked
  <prefix>.cross.tsv       IS copies per plasmid beside its replicon types and relaxase (MOB) types
  <prefix>.shared.tsv      elements present on a plasmid and on the chromosome, with copies on each side (needs ISEScan scope "all" or ISFinder)
  <prefix>.summary.json    counts, the callers that ran, and what was not measured

"Not searched" and "caller failed" are blank, never zero. Whether a TOOL keeps a composite transposon whole, breaks it or loses it is a
measure of tools and belongs to phase 3, which waits for the census decision; it is not done here. Unit transposons, integrons, gene
cassettes and ICEs need a named database or caller per type and are not done. Standard library only.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
import is_loci  # noqa: E402
from stratify_recovery import AMR_CALLERS, NEAR_IS_BP, read_feature_rows  # noqa: E402

IS = "insertion_sequence"
MIN_CARGO_BP = 200        # two IS closer than this leave no room for cargo: one element split in two calls, not a composite
NOT_A_NAME = {"new", "ISNCY", "unknown", ""}      # ISEScan labels that name no family: two of them are not "the same element"
MAX_SPAN_BP = 20000       # a composite transposon is two IS around cargo; 20 kb is generous and is a setting, not a finding

COMPOSITE_FIELDS = ("sample", "sequence_id", "left_start", "left_end", "right_start", "right_end", "element", "basis", "span_bp",
                    "amr_genes_between", "amr_genes", "status")
NEIGHBOUR_FIELDS = ("sample", "sequence_id", "gene", "gene_start", "gene_end", "left_is", "left_distance", "right_is", "right_distance", "flanked")
CROSS_FIELDS = ("sample", "sequence_id", "replicon_types", "mob_types", "is_copies")
SHARED_FIELDS = ("sample", "element", "plasmid_sequence", "copies_on_plasmid", "copies_on_chromosome")


def _name(locus):
    """What names a locus: the ISFinder element name when ISFinder reported it, else ISEScan's family."""
    return locus["label"] if "isfinder" in locus.get("source", "") else (locus.get("family") or locus["label"])


def _basis(locus):
    return "element" if "isfinder" in locus.get("source", "") else "family"


def composites(sample, sequence, loci, genes, max_span=MAX_SPAN_BP, min_cargo=MIN_CARGO_BP):
    """Candidate composite transposons on one sequence: consecutive loci of the same name that are not nested, within max_span."""
    out = []
    mine = sorted((f for f in loci if f["sequence_id"] == sequence), key=lambda f: (f["start"], f["end"]))
    by_name = {}
    for locus in mine:
        if _name(locus) in NOT_A_NAME:
            continue
        by_name.setdefault((_name(locus), _basis(locus)), []).append(locus)
    for (name, basis), group in sorted(by_name.items()):
        for left, right in zip(group, group[1:]):
            if right["start"] - left["end"] < min_cargo:
                continue                                    # overlapping or touching loci are nested, duplicated or split calls, not two flanks
            span = right["end"] - left["start"]
            if span > max_span:
                continue
            between = [g for g in genes if left["end"] <= g["start"] and g["end"] <= right["start"]]
            inside_other = any(left["end"] <= o["start"] and o["end"] <= right["start"] for o in mine)
            out.append({"sample": sample, "sequence_id": sequence, "left_start": left["start"], "left_end": left["end"],
                        "right_start": right["start"], "right_end": right["end"], "element": name, "basis": basis, "span_bp": span,
                        "amr_genes_between": len(between), "amr_genes": ";".join(sorted({g["label"] for g in between})),
                        "status": "candidate" + ("; family only, ISFinder did not name the element" if basis == "family" else "")
                                  + ("; another IS lies between" if inside_other else "")})
    return out


def neighbours(sample, sequence, loci, genes):
    out = []
    mine = [f for f in loci if f["sequence_id"] == sequence]
    for gene in genes:
        left = [(gene["start"] - f["end"], f) for f in mine if f["end"] <= gene["start"] and gene["start"] - f["end"] <= NEAR_IS_BP]
        right = [(f["start"] - gene["end"], f) for f in mine if f["start"] >= gene["end"] and f["start"] - gene["end"] <= NEAR_IS_BP]
        inside = [f for f in mine if f["start"] < gene["end"] and gene["start"] < f["end"]]     # the gene overlaps an IS call
        if not (left or right or inside):
            continue
        near_left, near_right = (min(left, key=lambda x: x[0]) if left else None), (min(right, key=lambda x: x[0]) if right else None)
        out.append({"sample": sample, "sequence_id": sequence, "gene": gene["label"], "gene_start": gene["start"], "gene_end": gene["end"],
                    "left_is": _name(near_left[1]) if near_left else (_name(inside[0]) if inside else ""),
                    "left_distance": near_left[0] if near_left else (0 if inside else ""),
                    "right_is": _name(near_right[1]) if near_right else "", "right_distance": near_right[0] if near_right else "",
                    "flanked": "yes" if (near_left or inside) and near_right else "no"})
    return out


def read_isolate(sample, sample_dir):
    """(loci, genes, replicons, mobs, truth rows, caller record) for one measured isolate, or (None, reason)."""
    record = census.provenance(sample_dir)
    if record is None:
        return None, "no annotation_provenance.json"
    callers = record.get("callers") or {}
    ran = [n for n in ("isescan", "isfinder") if (callers.get(n) or {}).get("status") == "ok"]
    if not ran:
        return None, "no insertion sequence caller finished"
    try:
        truth = census.read_tsv(sample_dir / "truth.tsv")
    except OSError:
        return None, "no truth.tsv"
    if not (sample_dir / "truth_features.tsv").is_file():
        return None, "no truth_features.tsv"
    if any((r.get("molecule_type") or "").upper() == "REVIEW" for r in truth):
        return None, "truth.tsv has REVIEW rows"
    rows = read_feature_rows(str(sample_dir / "truth_features.tsv"))
    loci = is_loci.resolve([r for r in rows if r.get("feature_type") == IS])[0]
    return {"loci": loci, "rows": rows, "truth": truth, "callers": callers, "ran": ran}, ""


def analyse(data_dir, max_span=MAX_SPAN_BP):
    comp, near, cross, shared, skipped, used = [], [], [], [], [], []
    for sample_dir in sorted(p for p in Path(data_dir).iterdir() if p.is_dir()):
        sample = sample_dir.name
        got, reason = read_isolate(sample, sample_dir)
        if got is None:
            skipped.append({"sample": sample, "reason": reason})
            continue
        used.append(sample)
        loci, rows, callers = got["loci"], got["rows"], got["callers"]
        amr_ok = any((callers.get(n) or {}).get("status") == "ok" for n in AMR_CALLERS)
        replicon_ok = (callers.get("abricate_replicon") or {}).get("status") == "ok"
        mob_ok = (callers.get("mob_typer") or {}).get("status") == "ok"
        chromosomes = {r["sequence_id"] for r in got["truth"] if (r.get("molecule_type") or "").upper() == "CHROMOSOME"}
        searched = "isfinder" in got["ran"] or (callers.get("isescan") or {}).get("chromosome_searched") is not False
        for plasmid in (r for r in got["truth"] if (r.get("molecule_type") or "").upper() == "PLASMID"):
            sequence = plasmid["sequence_id"]
            genes = []
            if amr_ok:
                genes = [{"start": s, "end": e, "label": ""} for s, e in census.merge_intervals(
                    [r for r in rows if r.get("sequence_id") == sequence and r.get("feature_type") == "amr"])]
                labelled = [r for r in rows if r.get("sequence_id") == sequence and r.get("feature_type") == "amr"]
                for gene in genes:
                    gene["label"] = ";".join(sorted({r["label"] for r in labelled if r["start"] < gene["end"] and gene["start"] < r["end"]}))
                comp += composites(sample, sequence, loci, genes, max_span)
                near += neighbours(sample, sequence, loci, genes)
            else:
                found = composites(sample, sequence, loci, [], max_span)       # the pair is real; the cargo count is then blank, not zero
                for row in found:
                    row["amr_genes_between"] = row["amr_genes"] = ""
                comp += found
            kinds = lambda kind: sorted({r["label"] for r in rows if r.get("sequence_id") == sequence and r.get("feature_type") == kind})
            cross.append({"sample": sample, "sequence_id": sequence,
                          "replicon_types": ";".join(kinds("replicon")) if replicon_ok else "",
                          "mob_types": ";".join(kinds("mob")) if mob_ok else "",
                          "is_copies": sum(1 for f in loci if f["sequence_id"] == sequence)})
            if searched:
                on_plasmid = Counter(_name(f) for f in loci if f["sequence_id"] == sequence)
                on_chromosome = Counter(_name(f) for f in loci if f["sequence_id"] in chromosomes)
                shared += [{"sample": sample, "element": e, "plasmid_sequence": sequence, "copies_on_plasmid": n, "copies_on_chromosome": on_chromosome[e]}
                           for e, n in sorted(on_plasmid.items()) if on_chromosome[e]]
    return comp, near, cross, shared, skipped, used


def write(data_dir, prefix, max_span=MAX_SPAN_BP):
    comp, near, cross, shared, skipped, used = analyse(data_dir, max_span)
    census.write_tsv("%s.composite.tsv" % prefix, COMPOSITE_FIELDS, comp)
    census.write_tsv("%s.neighbours.tsv" % prefix, NEIGHBOUR_FIELDS, near)
    census.write_tsv("%s.cross.tsv" % prefix, CROSS_FIELDS, cross)
    census.write_tsv("%s.shared.tsv" % prefix, SHARED_FIELDS, shared)
    summary = {"isolates_used": len(used), "isolates_skipped": skipped, "max_span_bp": max_span, "composite_candidates": len(comp),
               "composite_candidates_with_resistance_cargo": sum(1 for r in comp if r["amr_genes_between"] not in ("", 0)),
               "resistance_genes_near_is": len(near), "flanked_by_is_both_sides": sum(1 for r in near if r["flanked"] == "yes"),
               "plasmids": len(cross), "plasmids_without_replicon_type": sum(1 for r in cross if r["replicon_types"] == ""),
               "elements_shared_with_chromosome": len(shared),
               "meaning": "Description of annotated loci on reference plasmids. Composite transposons are candidates (orientation is not checked). "
                          "No tool is scored; whether tools keep these elements is phase 3."}
    Path("%s.summary.json" % prefix).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", required=True, help="folder with one annotated folder per isolate")
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--max-span", type=int, default=MAX_SPAN_BP, help="largest distance (bp) between two flanking IS (default %d)" % MAX_SPAN_BP)
    args = parser.parse_args(argv)
    if not Path(args.data).is_dir():
        raise SystemExit("ERROR: not a folder: %s" % args.data)
    Path(args.out_prefix).parent.mkdir(parents=True, exist_ok=True)
    s = write(args.data, args.out_prefix, args.max_span)
    print("Mobile element context: %d isolate(s), %d plasmid(s); %d composite candidate(s), %d resistance gene(s) near an IS, %d element(s) shared with the chromosome. %d isolate(s) skipped."
          % (s["isolates_used"], s["plasmids"], s["composite_candidates"], s["resistance_genes_near_is"], s["elements_shared_with_chromosome"], len(s["isolates_skipped"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
