#!/usr/bin/env python3
"""Evidence for curating composite transposons on reference plasmids, and a check of a curated table (docs/MOBILE_ELEMENT_CURATION.md).

  python python/is_curate.py candidates --data-dir data --samples sheet.tsv --out candidates.tsv
  python python/is_curate.py decide --candidates candidates.tsv --decisions decisions.tsv --data-dir D --samples S [--notes notes.tsv]
  python python/is_curate.py build --candidates candidates.tsv --decisions decisions.tsv --out-dir DIR --data-dir D --samples S
  python python/is_curate.py check --data-dir data --samples sheet.tsv [--curated-dir cohorts/curation/publication-v1]

`candidates` lists every pair of same-family insertion sequence copies on a plasmid that has no copy of that family between them and at
least one resistance gene between them, with the evidence a curator weighs: the two copies' lengths and similarity, whether they are
direct or inverted, the span, the resistance genes and other insertion sequences between them, and which of the written criteria the pair
meets. It writes NOTHING that a benchmark reads: a pair is a composite transposon only when a person records it in
truth_mobile_elements.tsv. PlasBench never infers one.

`check` re-tests every curated composite transposon against the reference: the interval lies in the sequence, both ends are insertion
sequence calls of one family, their similarity and orientation are as recorded, and at least one resistance gene lies between them.

Similarity is the share of matching bases difflib finds between two copies (best of both strands); it is not an aligner's identity.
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
from plasbench_common import iter_fasta, read_truth_table  # noqa: E402
from stratify_recovery import read_feature_rows  # noqa: E402

CRITERIA_VERSION = "1"
MIN_SIMILARITY = 0.98          # C2: the two copies are the same element
MAX_LENGTH_DIFFERENCE = 0.10   # C1: both copies are full length, and of one length
MAX_SPAN_BP = 30000            # candidates further apart are not listed
MAX_IS26_SPAN_BP = 20000       # C5: a pseudo-compound transposon of the IS6 family is up to this long
CANDIDATE_FIELDS = ("sample", "sequence_id", "left_start", "left_end", "right_start", "right_end", "family", "left_length", "right_length",
                    "similarity", "orientation", "span", "cargo_genes", "other_is_inside", "c1_same_full_length", "c2_similar",
                    "c3_orientation_known_for_family", "c4_adjacent", "c5_span_ok", "meets_all")
# Orientation each IS family is known to flank composite transposons in (TnCentral, TnPedia, Harmer and Hall for IS26). A pair outside this is
# not excluded for ever: it is listed with c3 = no, for a curator to judge.
KNOWN_ORIENTATION = {"IS6": ("direct",), "IS5": ("inverted", "direct"), "IS1": ("direct",), "IS10": ("inverted",), "IS50": ("inverted",),
                     "IS4": ("inverted",), "IS903": ("inverted", "direct")}


def reverse_complement(sequence):
    return sequence.translate(str.maketrans("ACGTacgt", "TGCAtgca"))[::-1]


def compare(first, second):
    """(similarity, orientation): how alike two copies are, and whether the second is the same way round (direct) or reversed (inverted)."""
    direct = difflib.SequenceMatcher(None, first, second, autojunk=False).ratio()
    inverted = difflib.SequenceMatcher(None, first, reverse_complement(second), autojunk=False).ratio()
    return (direct, "direct") if direct >= inverted else (inverted, "inverted")


def isolate_pairs(sample, data_dir):
    sample_dir = Path(data_dir) / sample
    truth = read_truth_table(str(sample_dir / "truth.tsv"))[0]
    rows = read_feature_rows(str(sample_dir / "truth_features.tsv"))
    loci = is_loci.resolve([r for r in rows if r.get("feature_type") == "insertion_sequence"])[0]
    genes = [r for r in rows if r.get("feature_type") == "amr"]
    sequences = {name: seq for name, _, seq in iter_fasta(str(sample_dir / "reference.fna"),
                                                           wanted={f["sequence_id"] for f in loci})}
    out = []
    by_sequence = defaultdict(list)
    for locus in loci:
        if truth.get(locus["sequence_id"], ("",))[0] == "PLASMID":
            by_sequence[locus["sequence_id"]].append(locus)
    for sequence_id, found in sorted(by_sequence.items()):
        found.sort(key=lambda f: (f["start"], f["end"]))
        for i, left in enumerate(found):
            family = is_loci.family(left) or left.get("label", "")
            for right in found[i + 1:]:
                if right["start"] - left["end"] > MAX_SPAN_BP:
                    break
                if (is_loci.family(right) or right.get("label", "")) != family or right["start"] < left["end"]:
                    continue
                between = [f for f in found if f is not left and f is not right and f["start"] >= left["end"] and f["end"] <= right["start"]]
                inside = [g for g in genes if g["sequence_id"] == sequence_id and g["start"] >= left["end"] - 50 and g["end"] <= right["start"] + 50]
                if not inside:
                    continue
                a = sequences[sequence_id][left["start"]:left["end"]].upper()
                b = sequences[sequence_id][right["start"]:right["end"]].upper()
                similarity, orientation = compare(a, b)
                length_a, length_b = len(a), len(b)
                same_family_between = any((is_loci.family(f) or f.get("label", "")) == family for f in between)
                span = right["end"] - left["start"]
                c1 = abs(length_a - length_b) <= MAX_LENGTH_DIFFERENCE * max(length_a, length_b) and \
                    "partial" not in (left.get("completeness"), right.get("completeness"))
                c2 = similarity >= MIN_SIMILARITY
                c3 = orientation in KNOWN_ORIENTATION.get(family, ())
                c4 = not same_family_between
                c5 = span <= (MAX_IS26_SPAN_BP if family == "IS6" else MAX_SPAN_BP)
                flag = lambda ok: "yes" if ok else "no"
                out.append({"sample": sample, "sequence_id": sequence_id, "left_start": left["start"], "left_end": left["end"],
                            "right_start": right["start"], "right_end": right["end"], "family": family, "left_length": length_a,
                            "right_length": length_b, "similarity": "%.4f" % similarity, "orientation": orientation, "span": span,
                            "cargo_genes": ";".join(sorted({g["label"] for g in inside})),
                            "other_is_inside": ";".join("%s:%d-%d" % (f.get("label", ""), f["start"], f["end"]) for f in between),
                            "c1_same_full_length": flag(c1), "c2_similar": flag(c2), "c3_orientation_known_for_family": flag(c3),
                            "c4_adjacent": flag(c4), "c5_span_ok": flag(c5), "meets_all": flag(c1 and c2 and c3 and c4 and c5)})
    return out


def candidates(data_dir, samples):
    rows = []
    for sample in sorted(samples):
        folder = Path(data_dir) / sample
        if all((folder / name).is_file() for name in ("truth.tsv", "truth_features.tsv", "reference.fna")):
            rows.extend(isolate_pairs(sample, data_dir))
    return rows


def check(data_dir, samples, curated_dir=None):
    """[(sample, name, problem)] for every curated composite transposon that does not stand up to the reference."""
    problems = []
    for sample in sorted(samples):
        folder = Path(data_dir) / sample
        path = Path(curated_dir) / ("%s.mobile_elements.tsv" % sample) if curated_dir else folder / "truth_mobile_elements.tsv"
        if not path.is_file():
            continue
        found = {(p["sequence_id"], p["left_start"], p["right_end"]): p for p in isolate_pairs(sample, data_dir)}
        for row in census.read_tsv(path):
            if (row.get("element_type") or "").strip().lower() not in IS_PAIR_TYPES:
                continue
            key = (row.get("sequence_id"), int(row["start"]), int(row["end"]))
            pair = found.get(key)
            name = row.get("name", "")
            if pair is None:
                problems.append((sample, name, "no two same-family insertion sequence calls with a resistance gene between them end exactly at "
                                 "%s:%s-%s" % key))
                continue
            if row.get("orientation") and row["orientation"] != pair["orientation"]:
                problems.append((sample, name, "recorded %s, the sequence is %s" % (row["orientation"], pair["orientation"])))
            if pair["c2_similar"] != "yes":
                problems.append((sample, name, "the two copies are only %s alike" % pair["similarity"]))
            if pair["c4_adjacent"] != "yes":
                problems.append((sample, name, "another copy of the family lies between the ends"))
    return problems


IS_PAIR_TYPES = ("composite_transposon", "resistance_island")      # both are two insertion sequence copies around a segment
DECISION_FIELDS = ("sample", "sequence_id", "left_start", "right_end", "decision", "evidence_strength", "reason", "curator", "curated_on")
ELEMENT_FIELDS = ("sequence_id", "start", "end", "element_type", "name", "parent", "left_is", "right_is", "orientation", "similarity",
                  "cargo_genes", "other_is_inside", "evidence_strength", "criteria_version", "curator", "review_status", "curated_on", "sources",
                  "reviewed_by", "reviewed_on", "review_note")
SOURCES = ("Composite transposon: two insertion sequences flanking passenger genes, direct or inverted (TnCentral/TnPedia, "
           "tncentral.ncc.unesp.br; Wikipedia 'Insertion sequence'). IS26 pseudo-compound transposon: directly oriented IS26 copies around a "
           "segment (Harmer, Moran and Hall 2014, mBio; Harmer, Pong and Hall 2020).")


def failed_criteria(row):
    names = {"c1_same_full_length": "the copies differ in length or one is partial", "c2_similar": "the copies are only %s alike" % row["similarity"],
             "c3_orientation_known_for_family": "%s orientation is not one this family is known to flank transposons in" % row["orientation"],
             "c4_adjacent": "another copy of the family lies between them", "c5_span_ok": "the span of %s bp is longer than the limit" % row["span"]}
    return "; ".join(text for key, text in names.items() if row[key] != "yes")


def decide(row, notes=None):
    """(decision, evidence strength, reason) for one candidate, by the written criteria; `notes` {(sample, sequence, start, end): reason}
    holds a curator's judgement where the criteria do not settle it (decision unresolved)."""
    key = (row["sample"], row["sequence_id"], int(row["left_start"]), int(row["right_end"]))
    if notes and key in notes:
        return "unresolved", "", notes[key]
    if row["meets_all"] != "yes":
        return "reject", "", failed_criteria(row)
    clean = not row["other_is_inside"] and int(row["span"]) <= 10000
    return "accept", "strong" if clean else "moderate", ("both copies %s alike and direct; no insertion sequence between them; "
                                                         "resistance genes between them" % row["similarity"]) + \
        ("" if clean else "; another insertion sequence or a span over 10 kb lies between them, so the boundaries are less certain")


def build(rows, decisions, out_dir, curator, curated_on):
    """Writes one <sample>.mobile_elements.tsv per isolate from the ACCEPTED decisions; returns the number of elements."""
    accepted = {(d["sample"], d["sequence_id"], int(d["left_start"]), int(d["right_end"])): d for d in decisions if d["decision"] == "accept"}
    by_sample = defaultdict(list)
    for row in rows:
        decision = accepted.get((row["sample"], row["sequence_id"], int(row["left_start"]), int(row["right_end"])))
        if decision is None:
            continue
        by_sample[row["sample"]].append({
            "sequence_id": row["sequence_id"], "start": row["left_start"], "end": row["right_end"], "element_type": "composite_transposon",
            "name": "PCT-%s-%s" % (row["family"], row["left_start"]), "parent": "",
            "left_is": "%s-%s" % (row["left_start"], row["left_end"]), "right_is": "%s-%s" % (row["right_start"], row["right_end"]),
            "orientation": row["orientation"], "similarity": row["similarity"], "cargo_genes": row["cargo_genes"],
            "other_is_inside": row["other_is_inside"], "evidence_strength": decision["evidence_strength"], "criteria_version": CRITERIA_VERSION,
            "curator": curator, "review_status": "pending_human_review", "curated_on": curated_on, "sources": SOURCES,
            "reviewed_by": "", "reviewed_on": "", "review_note": ""})
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for sample, items in by_sample.items():
        census.write_tsv(Path(out_dir) / ("%s.mobile_elements.tsv" % sample), ELEMENT_FIELDS, sorted(items, key=lambda r: (r["sequence_id"], int(r["start"]))))
    return sum(len(v) for v in by_sample.values())


REVIEW_FIELDS = ("sample", "sequence_id", "name", "left_tir", "right_tir", "tir_matches_of_14", "tir_conserved_positions", "left_tsd",
                 "right_tsd", "structure_tsd", "cargo_inside", "verdict", "note")
TIR_LENGTH, TSD_LENGTH = 14, 8
# IS6 family: terminal inverted repeats of 14 bp, G at positions 1, 2 and 7 conserved (TnPedia IS6 family page; Harmer and Hall).
IS6_CONSERVED = (0, 1, 6)


def terminal_repeats(element):
    """(left end, reverse complement of right end, matching bases of TIR_LENGTH) for one insertion sequence copy."""
    left = element[:TIR_LENGTH].upper()
    right = reverse_complement(element[-TIR_LENGTH:]).upper()
    return left, right, sum(a == b for a, b in zip(left, right))


def repeat_flanks(sequence, start, end):
    """The TSD_LENGTH bases either side of [start, end) and whether they are the same (a target site duplication)."""
    if start < TSD_LENGTH or end + TSD_LENGTH > len(sequence):
        return "", "", "edge"
    left, right = sequence[start - TSD_LENGTH:start].upper(), sequence[end:end + TSD_LENGTH].upper()
    return left, right, "yes" if left == right else "no"


def review(data_dir, samples, curated_dir):
    """A second look at curated composite transposons by a different route from the criteria: the sequence of each flanking copy.
    Checks the terminal inverted repeats, target site duplications around each copy and around the whole structure, and that the resistance
    genes lie wholly inside. It records evidence and a verdict; it never marks anything reviewed."""
    out = []
    for sample in sorted(samples):
        folder = Path(data_dir) / sample
        path = Path(curated_dir) / ("%s.mobile_elements.tsv" % sample)
        if not path.is_file() or not (folder / "reference.fna").is_file():
            continue
        wanted = {r["sequence_id"] for r in census.read_tsv(path)}
        sequences = {name: seq for name, _, seq in iter_fasta(folder / "reference.fna", wanted=wanted)}
        genes = [r for r in census.read_tsv(folder / "truth_features.tsv") if r.get("feature_type") == "amr"]
        for row in census.read_tsv(path):
            if (row.get("element_type") or "").strip().lower() not in IS_PAIR_TYPES:
                continue
            seq = sequences.get(row["sequence_id"], "")
            ends = [tuple(int(v) for v in row[k].split("-")) for k in ("left_is", "right_is")]
            tirs, notes = [], []
            for start, end in ends:
                tirs.append(terminal_repeats(seq[start:end]))
            matches = min(t[2] for t in tirs)
            conserved = all(t[0][i] == "G" and t[1][i] == "G" for t in tirs for i in IS6_CONSERVED)
            tsds = [repeat_flanks(seq, s, e) for s, e in ends]
            whole = repeat_flanks(seq, int(row["start"]), int(row["end"]))
            inside = [g["label"] for g in genes if g["sequence_id"] == row["sequence_id"]
                      and int(g["start"]) >= ends[0][1] - 0 and int(g["end"]) <= ends[1][0] + 0]
            straddle = [g["label"] for g in genes if g["sequence_id"] == row["sequence_id"] and int(g["end"]) > int(row["start"])
                        and int(g["start"]) < int(row["end"]) and g["label"] not in inside]
            if matches < TIR_LENGTH - 1:
                notes.append("a flanking copy lacks the terminal inverted repeat (%d of %d bases)" % (matches, TIR_LENGTH))
            if not conserved:
                notes.append("conserved G positions of the IS6 terminal repeat not all present")
            if straddle:
                notes.append("resistance gene(s) cross a flanking copy: " + ",".join(straddle))
            if not inside:
                notes.append("no resistance gene wholly between the copies")
            if whole[2] == "no":
                notes.append("no %d-bp target duplication around the whole structure (expected when it lies in an array of IS26 copies or moved "
                             "as a translocatable unit)" % TSD_LENGTH)
            verdict = "supported" if not [n for n in notes if not n.startswith("no %d-bp" % TSD_LENGTH)] else "weakened"
            out.append({"sample": sample, "sequence_id": row["sequence_id"], "name": row["name"], "left_tir": tirs[0][0], "right_tir": tirs[1][0],
                        "tir_matches_of_14": matches, "tir_conserved_positions": "yes" if conserved else "no",
                        "left_tsd": "%s|%s|%s" % tsds[0], "right_tsd": "%s|%s|%s" % tsds[1], "structure_tsd": "%s|%s|%s" % whole,
                        "cargo_inside": ",".join(inside), "verdict": verdict, "note": "; ".join(notes)})
    return out


HUMAN_REVIEW_FIELDS = ("sample", "sequence_id", "start", "end", "review", "reviewer", "reviewed_on", "note")
# What a person's review does to a curated row. accept: confirmed (high confidence). change: still two copies of one insertion sequence
# around a segment, but not a plain composite transposon (the segment holds other insertion sequences or an integron), so it is relabelled
# resistance_island and stays moderate. ambiguous: the boundary could not be confirmed, so the row is kept but is "uncertain" and never counted
# in a headline figure.
REVIEW_EFFECT = {"accept": ("reviewed", None), "change": ("reviewed_changed", "resistance_island"), "ambiguous": ("reviewed_ambiguous", None)}


def apply_review(reviews, curated_dir):
    """Writes a person's review into the curated tables of curated_dir; returns (rows changed, reviews that matched no row)."""
    by_sample = defaultdict(dict)
    for r in reviews:
        if r["review"] not in REVIEW_EFFECT:
            raise ValueError("review must be one of %s, not %r" % (", ".join(REVIEW_EFFECT), r["review"]))
        by_sample[r["sample"]][(r["sequence_id"], int(r["start"]), int(r["end"]))] = r
    changed, matched = 0, set()
    for sample, wanted in by_sample.items():
        path = Path(curated_dir) / ("%s.mobile_elements.tsv" % sample)
        if not path.is_file():
            continue
        rows = census.read_tsv(path)
        for row in rows:
            key = (row["sequence_id"], int(row["start"]), int(row["end"]))
            review = wanted.get(key)
            if review is None:
                continue
            status, kind = REVIEW_EFFECT[review["review"]]
            row["review_status"] = status
            if kind and row["element_type"] != kind:
                row["name"] = row["name"].replace("PCT-", "RI-", 1)
                row["element_type"] = kind
            row["reviewed_by"], row["reviewed_on"], row["review_note"] = review["reviewer"], review["reviewed_on"], review["note"]
            matched.add((sample,) + key)
            changed += 1
        census.write_tsv(path, ELEMENT_FIELDS, rows)
    unmatched = sorted((s,) + k for s, w in by_sample.items() for k in w if (s,) + k not in matched)
    return changed, unmatched


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("candidates", "decide", "build", "check", "review", "apply-review"))
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--samples", required=True, help="a cohort sheet (sample_id column)")
    parser.add_argument("--candidates", default="", help="decide, build: the table `candidates` wrote")
    parser.add_argument("--decisions", default="", help="decide: the table to write; build: the table to read")
    parser.add_argument("--notes", default="", help="decide: a TSV (sample, sequence_id, left_start, right_end, reason) of unresolved cases")
    parser.add_argument("--curator", default="Claude (AI assistant), criteria v%s" % CRITERIA_VERSION)
    parser.add_argument("--curated-on", default="")
    parser.add_argument("--out-dir", default="", help="build: the folder for the per-isolate tables")
    parser.add_argument("--out", default="", help="candidates: the table to write (default: print a count)")
    parser.add_argument("--reviews", default="", help="apply-review: a TSV (sample, sequence_id, start, end, review, reviewer, reviewed_on, note); review is accept, change or ambiguous")
    parser.add_argument("--curated-dir", default="", help="check: a folder of <sample>.mobile_elements.tsv (default: each sample's own table)")
    args = parser.parse_args(argv)
    samples = set(census.read_cohort([args.samples]))
    if args.command in ("decide", "build"):
        rows = census.read_tsv(args.candidates)
        if args.command == "decide":
            notes = {(r["sample"], r["sequence_id"], int(r["left_start"]), int(r["right_end"])): r["reason"]
                     for r in (census.read_tsv(args.notes) if args.notes else [])}
            made = [dict(zip(("decision", "evidence_strength", "reason"), decide(r, notes)), sample=r["sample"], sequence_id=r["sequence_id"],
                         left_start=r["left_start"], right_end=r["right_end"], curator=args.curator, curated_on=args.curated_on) for r in rows]
            census.write_tsv(Path(args.decisions), DECISION_FIELDS, made)
            print("%d decision(s): %d accepted, %d rejected, %d unresolved" % (len(made), *(sum(d["decision"] == k for d in made)
                                                                                           for k in ("accept", "reject", "unresolved"))))
            return 0
        count = build(rows, census.read_tsv(args.decisions), args.out_dir, args.curator, args.curated_on)
        print("%d composite transposon(s) written, all pending human review" % count)
        return 0
    if args.command == "candidates":
        rows = candidates(args.data_dir, samples)
        if args.out:
            census.write_tsv(Path(args.out), CANDIDATE_FIELDS, rows)
        print("%d candidate pair(s) in %d isolate(s); %d meet every written criterion. Nothing was recorded as a transposon."
              % (len(rows), len({r["sample"] for r in rows}), sum(r["meets_all"] == "yes" for r in rows)))
        return 0
    if args.command == "review":
        rows = review(args.data_dir, samples, args.curated_dir)
        if args.out:
            census.write_tsv(Path(args.out), REVIEW_FIELDS, rows)
        weak = [r for r in rows if r["verdict"] != "supported"]
        for r in weak:
            print("%s: %s: %s" % (r["sample"], r["name"], r["note"]), file=sys.stderr)
        print("%d curated composite transposon(s) re-examined by sequence: %d supported, %d weakened. Review status is unchanged."
              % (len(rows), len(rows) - len(weak), len(weak)))
        return 0
    if args.command == "apply-review":
        if not args.reviews or not args.curated_dir:
            raise SystemExit("ERROR: apply-review needs --reviews and --curated-dir")
        changed, unmatched = apply_review(census.read_tsv(args.reviews), args.curated_dir)
        for key in unmatched:
            print("no curated row for %s" % (key,), file=sys.stderr)
        print("%d curated row(s) updated from the review; %d review line(s) matched no row" % (changed, len(unmatched)))
        return 1 if unmatched else 0
    problems = check(args.data_dir, samples, args.curated_dir or None)
    for sample, name, problem in problems:
        print("%s: %s: %s" % (sample, name, problem), file=sys.stderr)
    print("%d curated composite transposon problem(s)" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
