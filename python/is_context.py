#!/usr/bin/env python3
"""Mobile element context on the reference plasmids, and what each tool keeps of it (docs/INSERTION_SEQUENCE_PLAN.md, phase 5).

  python python/is_context.py --results-dir results --data-dir data --samples sheet.tsv --scores results/scores.tsv \
      --out-prefix results/benchmark

Four tables, all descriptive; none changes a score or ranking:
  mge_structural_preservation  curated elements (composite or unit transposons, integrons, gene cassettes, ICEs, IMEs) per tool: preserved, broken,
                  partially_preserved, lost or unplaceable; for an integron with curated cassettes, whether their order survived in one record
  is_neighbours   the gene on each side of every IS copy: whether one record still holds both
  is_plasmids     IS copies and families of each plasmid beside its replicons and mobility
  is_shared       elements found on both a plasmid and the chromosome, with copy numbers and sequence similarity

Curated truth: data/<sample>/truth_mobile_elements.tsv with sequence_id, start, end (0-based, half open), element_type, name and, for a
cassette, parent (the integron's name). PlasBench never infers these elements. Neighbouring genes come from truth_proteins.tsv when
present, else from truth_features.tsv. `similarity` is the share of matching bases difflib finds between two copies (best of both
strands); it is not an aligner's percent identity. Chromosome copies are only known when the caller searched the chromosome.

Standard library only.
"""

import argparse
import difflib
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
import is_loci  # noqa: E402
import is_retention as retention  # noqa: E402
from aggregate_results import read_failed_samples  # noqa: E402
from plasbench_common import iter_fasta, read_truth_table  # noqa: E402
from stratify_recovery import read_feature_rows  # noqa: E402

ELEMENT_TYPES = ("composite_transposon", "unit_transposon", "resistance_island", "integron", "gene_cassette", "ice", "ime")
NEIGHBOUR_BP = 5000           # a gene further than this from an IS is not its neighbour
MAX_PAIRS = 20                # copy pairs compared for the similarity of one shared element

ELEMENT_FIELDS = ("feature_id", "sample", "study", "tool", "analysis_track", "sequence_id", "feature_type", "name", "start", "end", "outcome",
                  "cassettes", "cassette_order_kept", "is_components", "is_components_recovered")
NEIGHBOUR_FIELDS = ("sample", "study", "tool", "analysis_track", "sequence_id", "is_element", "is_start", "is_end", "side", "gene",
                    "distance", "kept")
PLASMID_FIELDS = ("sample", "study", "organism", "sequence_id", "replicons", "mobility", "is_copies", "is_families", "is_elements")
SHARED_FIELDS = ("sample", "study", "element", "plasmid_copies", "chromosome_copies", "similarity_min", "similarity_max")
SUMMARY_FIELDS = ("tool", "analysis_track", "measure", "group", "n", "n_plasmids", "preserved", "broken", "missing", "unplaceable",
                  "preserved_fraction", "underpowered", "partially_preserved")
SUFFIXES = ("mge_structural_preservation", "is_neighbours", "is_plasmids", "is_shared", "is_context_summary")


def read_elements(sample_dir, lengths):
    """Curated elements of one isolate; ValueError for a row that cannot be what it says."""
    path = Path(sample_dir) / "truth_mobile_elements.tsv"
    if not path.is_file():
        return []
    out = []
    for number, row in enumerate(census.read_tsv(path), start=2):
        kind, name, sequence = (row.get("element_type") or "").strip().lower(), (row.get("name") or "").strip(), row.get("sequence_id")
        try:
            start, end = int(row["start"]), int(row["end"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("%s row %d: start and end must be integers" % (path, number))
        if kind not in ELEMENT_TYPES or not name:
            raise ValueError("%s row %d: element_type must be one of %s and name must be given" % (path, number, ", ".join(ELEMENT_TYPES)))
        if sequence not in lengths or not 0 <= start < end <= lengths[sequence]:
            raise ValueError("%s row %d: the interval is not inside a sequence of truth.tsv" % (path, number))
        source = (row.get("source") or "").strip()
        status = (row.get("review_status") or "").strip()
        if not status and "not curated" in source.lower():
            status = "caller_prediction"        # written by import_mefinder.py / import_integronfinder.py / import_conjscan.py: a caller's output, not a person's
        if any(o["sequence_id"] == sequence and o["start"] == start and o["end"] == end and o["element_type"] == kind and o["name"] == name for o in out):
            continue                     # the same element listed twice is one element
        out.append({"sequence_id": sequence, "start": start, "end": end, "element_type": kind, "name": name,
                    "parent": (row.get("parent") or "").strip(), "review_status": status, "source": source})
    return out


def neighbours(locus, genes):
    """[(side, gene, distance)]: the nearest gene wholly before and wholly after the copy, within NEIGHBOUR_BP."""
    out = []
    before = [g for g in genes if g["end"] <= locus["start"] and locus["start"] - g["end"] <= NEIGHBOUR_BP]
    after = [g for g in genes if g["start"] >= locus["end"] and g["start"] - locus["end"] <= NEIGHBOUR_BP]
    if before:
        gene = max(before, key=lambda g: (g["end"], g["start"]))
        out.append(("left", gene, locus["start"] - gene["end"]))
    if after:
        gene = min(after, key=lambda g: (g["start"], g["end"]))
        out.append(("right", gene, gene["start"] - locus["end"]))
    return out


def together(prediction, sequence_id, first, second):
    """Whether one alignment chain holds both intervals and what lies between them."""
    full = prediction.options["full_coverage"]
    both = (min(first[0], second[0]), max(first[1], second[1]))
    return any(retention.covered(c, *first) >= full and retention.covered(c, *second) >= full and retention.covered(c, *both) >= full
               for c in prediction.retained.get(sequence_id, []))


def components(element, loci):
    """The IS copies wholly inside a transposon, in order; [] for other element types."""
    if element["element_type"] not in ("composite_transposon", "unit_transposon", "resistance_island"):
        return []
    return sorted(((f["start"], f["end"]) for f in loci if f["sequence_id"] == element["sequence_id"]
                   and f["start"] >= element["start"] and f["end"] <= element["end"]))


def element_outcome(prediction, element, loci=()):
    """preserved (one record holds it whole, so order and orientation are those of the reference), partially_preserved, unplaceable,
    broken (some of it is recovered) or missing.

    partially_preserved: a transposon with two or more IS copies inside, where one record still holds everything between the outer two
    together with one of them."""
    sequence, start, end = element["sequence_id"], element["start"], element["end"]
    found = prediction.retained.get(sequence, [])
    if any(retention.covered(c, start, end) >= prediction.options["full_coverage"] for c in found):
        return "preserved"
    parts = components(element, loci)
    if len(parts) >= 2 and parts[0][1] < parts[-1][0]:
        cargo = (parts[0][1], parts[-1][0])
        if any(together(prediction, sequence, cargo, part) for part in (parts[0], parts[-1])):
            return "partially_preserved"
    if prediction.unplaceable(sequence, start, end, prediction.options["full_coverage"]):
        return "unplaceable"
    if any(retention.covered(c, start, end) > 0 for c in found):
        return "broken"
    return "missing" if prediction.checked else ""


def cassette_state(prediction, integron, elements):
    """(number of curated cassettes, "yes"/"no"/""): their order survives when one chain holds every one of them."""
    cassettes = [e for e in elements if e["element_type"] == "gene_cassette" and e["parent"] == integron["name"]
                 and e["sequence_id"] == integron["sequence_id"]]
    if not cassettes:
        return 0, ""
    first = min(e["start"] for e in cassettes), max(e["end"] for e in cassettes)
    kept = any(retention.covered(c, *first) >= prediction.options["full_coverage"]
               for c in prediction.retained.get(integron["sequence_id"], []))
    return len(cassettes), "yes" if kept else "no"


def reverse_complement(sequence):
    return sequence.translate(str.maketrans("ACGTacgt", "TGCAtgca"))[::-1]


def similarity(first, second):
    return max(difflib.SequenceMatcher(None, first, other, autojunk=False).ratio() for other in (second, reverse_complement(second)))


def shared_elements(sample_dir, truth, loci):
    """Elements (by element name) on at least one plasmid and on the chromosome, with the similarity of their copies."""
    by_name = defaultdict(lambda: {"PLASMID": [], "CHROMOSOME": []})
    for locus in loci:
        molecule = truth.get(locus["sequence_id"], ("",))[0]
        if molecule in ("PLASMID", "CHROMOSOME") and locus.get("label"):
            by_name[locus["label"]][molecule].append(locus)
    both = {name: group for name, group in by_name.items() if group["PLASMID"] and group["CHROMOSOME"]}
    if not both:
        return []
    reference = Path(sample_dir) / "reference.fna"
    wanted = {f["sequence_id"] for group in both.values() for copies in group.values() for f in copies}
    sequences = {name: sequence for name, _, sequence in iter_fasta(str(reference), wanted=wanted)} if reference.is_file() else {}
    rows = []
    for name, group in sorted(both.items()):
        values = []
        pairs = [(p, c) for p in group["PLASMID"] for c in group["CHROMOSOME"]][:MAX_PAIRS]
        for plasmid, chromosome in pairs:
            a = sequences.get(plasmid["sequence_id"], "")[plasmid["start"]:plasmid["end"]].upper()
            b = sequences.get(chromosome["sequence_id"], "")[chromosome["start"]:chromosome["end"]].upper()
            if a and b:
                values.append(similarity(a, b))
        rows.append({"element": name, "plasmid_copies": len(group["PLASMID"]), "chromosome_copies": len(group["CHROMOSOME"]),
                     "similarity_min": retention.number(min(values) if values else None),
                     "similarity_max": retention.number(max(values) if values else None)})
    return rows


def describe(sample_dir):
    """(truth, circular, loci, genes, features, elements) of one isolate, or None when it has no IS call and no curated element."""
    sample_dir = Path(sample_dir)
    if not (sample_dir / "truth.tsv").is_file():
        return None
    truth = read_truth_table(str(sample_dir / "truth.tsv"))[0]
    rows = read_feature_rows(str(sample_dir / "truth_features.tsv"))
    loci = is_loci.resolve([r for r in rows if r.get("feature_type") == retention.IS])[0]
    elements = read_elements(sample_dir, {name: length for name, (_, length) in truth.items()})
    if not loci and not elements:
        return None
    circular = set()
    if (sample_dir / "truth_circular.tsv").is_file():
        circular = {r["sequence_id"] for r in census.read_tsv(sample_dir / "truth_circular.tsv") if r.get("sequence_id")}
    loci = is_loci.join_at_origin(loci, {name: length for name, (_, length) in truth.items()}, circular)
    genes = read_feature_rows(str(sample_dir / "truth_proteins.tsv")) or [
        r for r in rows if r.get("feature_type") not in (retention.IS, "replicon", "mob")]
    return truth, circular, loci, genes, rows, elements


def assess(results_dir, data_dir, runs, studies, failed, filters, options):
    elements_out, neighbour_out, plasmid_out, shared_out = [], [], [], []
    cache = {}
    for sample in sorted({s for s, _, _ in runs}):
        cache[sample] = describe(Path(data_dir) / sample)
        if cache[sample] is None:
            continue
        truth, _, loci, _, rows, _ = cache[sample]
        study, organism = studies.get(sample, (census.UNKNOWN_STUDY, ""))
        for sequence, (molecule, _) in sorted(truth.items()):
            if molecule != "PLASMID":
                continue
            mine = [f for f in loci if f["sequence_id"] == sequence]
            labels = lambda kind: ";".join(sorted({r.get("label", "") for r in rows if r.get("sequence_id") == sequence
                                                   and r.get("feature_type") == kind} - {""}))
            plasmid_out.append({"sample": sample, "study": study, "organism": organism, "sequence_id": sequence,
                                "replicons": labels("replicon"), "mobility": labels("mob"), "is_copies": len(mine),
                                "is_families": ";".join(sorted({retention.family_of(f) for f in mine} - {"not_recorded"})),
                                "is_elements": ";".join(sorted({f.get("label", "") for f in mine} - {""}))})
        shared_out.extend(dict(row, sample=sample, study=study) for row in shared_elements(Path(data_dir) / sample, truth, loci))
    for sample, tool, track in sorted(runs):
        if cache.get(sample) is None:
            continue
        truth, circular, loci, genes, _, elements = cache[sample]
        lengths = {name: length for name, (_, length) in truth.items()}
        loaded = retention.predictions(results_dir, sample, tool, lengths, circular, filters, options, sample in failed.get(tool, ()))
        if loaded is None:
            continue
        prediction = loaded[0]
        base = {"sample": sample, "study": studies.get(sample, (census.UNKNOWN_STUDY, ""))[0], "tool": tool, "analysis_track": track}
        for element in elements:
            if truth[element["sequence_id"]][0] != "PLASMID":
                continue          # chromosomal elements are outside the plasmid benchmark
            parts = components(element, loci)
            recovered = sum(any(retention.covered(c, *part) >= options["full_coverage"]
                                for c in prediction.retained.get(element["sequence_id"], [])) for part in parts)
            count, order = cassette_state(prediction, element, elements) if element["element_type"] == "integron" else (0, "")
            elements_out.append(dict(base, feature_id=is_loci.feature_id(sample, element["sequence_id"], element["element_type"], element["name"],
                                                           element["start"], element["end"]),
                                     sequence_id=element["sequence_id"], feature_type=element["element_type"], name=element["name"],
                                     start=element["start"], end=element["end"], outcome=element_outcome(prediction, element, loci),
                                     cassettes=count or "", cassette_order_kept=order,
                                     is_components=len(parts) if parts else "", is_components_recovered=recovered if parts else ""))
        for locus in loci:
            sequence = locus["sequence_id"]
            if truth.get(sequence, ("",))[0] != "PLASMID":
                continue
            for side, gene, distance in neighbours(locus, [g for g in genes if g.get("sequence_id") == sequence]):
                kept = together(prediction, sequence, (gene["start"], gene["end"]), (locus["start"], locus["end"]))
                neighbour_out.append(dict(base, sequence_id=sequence, is_element=locus.get("label", ""), is_start=locus["start"],
                                          is_end=locus["end"], side=side, gene=gene.get("gene") or gene.get("label") or "", distance=distance,
                                          kept="yes" if kept else "no" if prediction.checked or prediction.retained else ""))
    return elements_out, neighbour_out, plasmid_out, shared_out


def summarise(elements, neighbour_rows):
    groups = defaultdict(list)     # (tool, track, measure, group) -> [(plasmid, outcome)]
    for row in elements:
        groups[(row["tool"], row["analysis_track"], "element", row["feature_type"])].append(((row["sample"], row["sequence_id"]), row["outcome"]))
    for row in neighbour_rows:
        if row["kept"]:
            outcome = "preserved" if row["kept"] == "yes" else "broken"
            groups[(row["tool"], row["analysis_track"], "neighbour_of_is", "all")].append(((row["sample"], row["sequence_id"]), outcome))
    table = []
    for (tool, track, measure, group), items in sorted(groups.items()):
        assessed = [outcome for _, outcome in items if outcome]
        plasmids = len({plasmid for plasmid, outcome in items if outcome})
        table.append({"tool": tool, "analysis_track": track, "measure": measure, "group": group, "n": len(assessed), "n_plasmids": plasmids,
                      "preserved": assessed.count("preserved"), "broken": assessed.count("broken"), "missing": assessed.count("missing"),
                      "unplaceable": assessed.count("unplaceable"), "partially_preserved": assessed.count("partially_preserved"),
                      "preserved_fraction": retention.number(assessed.count("preserved") / len(assessed) if assessed else None),
                      "underpowered": "true" if plasmids < retention.MIN_PLASMIDS else "false"})
    return table


def run(results_dir, data_dir, sheet, scores, tool_status, out_prefix):
    studies = census.read_cohort([sheet]) if sheet and Path(sheet).is_file() else {}
    scored = census.read_tsv(scores) if scores and Path(scores).is_file() else []
    runs = {(r["sample"], r["tool"], r.get("analysis_track") or "short_read") for r in scored if r.get("sample") and r.get("tool")}
    failed = read_failed_samples(tool_status) if tool_status else {}
    tracks = {tool: track for _, tool, track in runs}
    have = {(s, t) for s, t, _ in runs}
    samples = {s for s, _, _ in runs}
    runs |= {(s, tool, tracks.get(tool, "short_read")) for tool, names in failed.items() for s in names if s in samples and (s, tool) not in have}
    elements, neighbour_rows, plasmids, shared = assess(results_dir, data_dir, runs, studies, failed, retention.alignment_filters(),
                                                        retention.settings())
    tables = {"mge_structural_preservation": (ELEMENT_FIELDS, elements), "is_neighbours": (NEIGHBOUR_FIELDS, neighbour_rows),
              "is_plasmids": (PLASMID_FIELDS, plasmids), "is_shared": (SHARED_FIELDS, shared),
              "is_context_summary": (SUMMARY_FIELDS, summarise(elements, neighbour_rows))}
    for name, (fields, rows) in tables.items():
        path = Path("%s.%s.tsv" % (out_prefix, name))
        if rows:
            census.write_tsv(path, fields, rows)
        elif path.is_file():
            path.unlink()
    return len(plasmids)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--samples", default="", help="the run's sample sheet (study and organism of each isolate)")
    parser.add_argument("--scores", required=True, help="scores.tsv: which tools ran on which isolates")
    parser.add_argument("--tool-status", default="", help="tool_status.tsv: a failed run recovered nothing")
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    try:
        plasmids = run(args.results_dir, args.data_dir, args.samples, args.scores, args.tool_status, args.out_prefix)
    except ValueError as exc:
        sys.exit("ERROR: %s" % exc)
    print("IS context: %d plasmid(s) described%s" % (plasmids, "" if plasmids else "; no table written (no IS call or curated element)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
