#!/usr/bin/env python3
"""Composite transposon curation helper (python/is_curate.py): evidence, decisions and the check of a curated table, on constructed cases."""
import csv
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import is_curate as cur  # noqa: E402
import is_context as ic  # noqa: E402
import is_truth as it  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


def table(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


random.seed(11)
rand = lambda n: "".join(random.choice("ACGT") for _ in range(n))
element, other = rand(820), rand(1300)
mutated = element[:400] + ("A" if element[400] != "A" else "C") + element[401:]
sequence = rand(1000) + element + rand(1500) + cur.reverse_complement(element) + rand(1000) + mutated + rand(800) + element + rand(500) + other + rand(600)
a, b, c, d = 1000, 3320, 5140, 6760          # copies: element, inverted element, one-base variant, element
check("a copy and its reverse complement are the same element, inverted", cur.compare(element, cur.reverse_complement(element)) == (1.0, "inverted"))
check("a one-base difference is still the same element", cur.compare(element, mutated)[0] > 0.99)

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    data = root / "data" / "s1"
    data.mkdir(parents=True)
    (data / "reference.fna").write_text(f">p1\n{sequence}\n", encoding="utf-8")
    table(data / "truth.tsv", ["sequence_id", "molecule_type", "length"], [["p1", "PLASMID", len(sequence)]])
    header = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls", "strand", "completeness"]
    copy = lambda s, e, fam="IS6": ["p1", s, e, "insertion_sequence", fam, "isescan", "1", fam, 1, "", "complete"]
    table(data / "truth_features.tsv", header, [
        copy(a, a + 820), copy(b, b + 820), copy(c, c + 820), copy(d, d + 820),
        ["p1", a + 900, a + 1700, "amr", "blaTEM-1", "amrfinder", "1", "", "", "", ""],
        ["p1", c + 900, c + 1500, "amr", "sul2", "amrfinder", "1", "", "", "", ""]])
    table(root / "sheet.tsv", ["sample_id"], [["s1"]])
    rows = cur.candidates(str(root / "data"), {"s1"})
    by_ends = {(r["left_start"], r["right_end"]): r for r in rows}
    first = by_ends[(a, b + 820)]
    check("two copies in opposite orientation are listed but do not meet the criteria for IS6",
          (first["orientation"], first["c3_orientation_known_for_family"], first["meets_all"]) == ("inverted", "no", "no"), first)
    second = by_ends[(c, d + 820)]
    check("two alike copies in direct orientation with a gene between them meet every criterion",
          (second["orientation"], second["meets_all"], second["cargo_genes"]) == ("direct", "yes", "sul2"), second)
    check("a pair with another copy of the family between them is not adjacent", (a, d + 820) in by_ends and by_ends[(a, d + 820)]["c4_adjacent"] == "no")
    decisions = [cur.decide(r) for r in rows]
    check("only the clean pair is accepted, the rest are rejected with a reason",
          [d[0] for d in decisions].count("accept") == 1 and all(d[2] for d in decisions), decisions)
    check("a curator's note makes a case unresolved", cur.decide(second, {("s1", "p1", c, d + 820): "complex region"})[0] == "unresolved")

    chosen = [dict(zip(("decision", "evidence_strength", "reason"), cur.decide(r)), sample="s1", sequence_id="p1", left_start=r["left_start"],
                   right_end=r["right_end"]) for r in rows]
    out = root / "curated"
    count = cur.build(rows, chosen, out, "tester", "2026-12-16")
    written = read(out / "s1.mobile_elements.tsv")
    check("only accepted pairs are written, pending review", count == 1 and written[0]["review_status"] == "pending_human_review"
          and written[0]["element_type"] == "composite_transposon", written)
    check("a curated table passes the check against the reference", cur.check(str(root / "data"), {"s1"}, str(out)) == [])
    bad = dict(written[0], start=str(a), end=str(b + 820))
    table(out / "s1.mobile_elements.tsv", list(bad), [list(bad.values())])
    check("a curated pair that is inverted, or not a pair, fails the check", len(cur.check(str(root / "data"), {"s1"}, str(out))) >= 1)

    # Second look: perfect terminal repeats pass; a flank with its repeat spoiled is weakened. Status is never changed.
    table(out / "s1.mobile_elements.tsv", list(written[0]), [list(written[0].values())])
    checked = cur.review(str(root / "data"), {"s1"}, str(out))
    check("a random element has no IS6 repeat, so the second look weakens it and says why",
          len(checked) == 1 and checked[0]["verdict"] == "weakened" and "terminal" in checked[0]["note"], checked)
    check("the second look leaves the review status alone", read(out / "s1.mobile_elements.tsv")[0]["review_status"] == "pending_human_review")
    check("terminal repeats are found as the reverse complement of the far end",
          cur.terminal_repeats("GGCACTGTTGCAAA" + "T" * 20 + cur.reverse_complement("GGCACTGTTGCAAA"))[2] == 14)

    # A person's review: accept confirms, change relabels as a resistance island, ambiguous keeps the row but makes it uncertain.
    base = {"sample": "s1", "sequence_id": written[0]["sequence_id"], "start": written[0]["start"], "end": written[0]["end"],
            "reviewer": "tester", "reviewed_on": "2026-12-17", "note": "checked"}
    for verdict, status, kind in (("accept", "reviewed", "composite_transposon"), ("change", "reviewed_changed", "resistance_island"),
                                  ("ambiguous", "reviewed_ambiguous", "composite_transposon")):
        table(out / "s1.mobile_elements.tsv", list(written[0]), [list(written[0].values())])
        changed, unmatched = cur.apply_review([dict(base, review=verdict)], str(out))
        row = read(out / "s1.mobile_elements.tsv")[0]
        check("review %s -> %s, %s" % (verdict, status, kind), (changed, unmatched, row["review_status"], row["element_type"], row["reviewed_by"], row["review_note"]) ==
              (1, [], status, kind, "tester", "checked"), row)
    table(out / "s1.mobile_elements.tsv", list(written[0]), [list(written[0].values())])
    cur.apply_review([dict(base, review="change")], str(out))
    check("a changed row is named RI- and still passes the check against the reference",
          read(out / "s1.mobile_elements.tsv")[0]["name"].startswith("RI-") and cur.check(str(root / "data"), {"s1"}, str(out)) == [])
    check("a review line that matches no row is reported", cur.apply_review([dict(base, review="accept", start="1")], str(out))[1] != [])
    try:
        cur.apply_review([dict(base, review="maybe")], str(out))
        check("an unknown review word is refused", False)
    except ValueError:
        check("an unknown review word is refused", True)
    table(out / "s1.mobile_elements.tsv", list(written[0]), [list(written[0].values())])
    cur.apply_review([dict(base, review="change")], str(out))
    check("a resistance island counts as a structure for the benchmark and is not a composite transposon",
          "resistance_island" in ic.ELEMENT_TYPES and ic.components({"element_type": "resistance_island", "sequence_id": "p1", "start": 0, "end": 10},
                                                                      [{"sequence_id": "p1", "start": 1, "end": 3}, {"sequence_id": "p1", "start": 6, "end": 9}]) != [])

    # The review status reaches the catalogue: moderate until a person has reviewed it.
    table(data / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name", "parent", "review_status"],
          [["p1", c, d + 820, "composite_transposon", "T1", "", "pending_human_review"],
           ["p1", 100, 900, "unit_transposon", "T2", "", "reviewed"], ["p1", 1000, 1900, "unit_transposon", "T3", "", ""]])
    check("the reader keeps the review status", [e["review_status"] for e in ic.read_elements(data, {"p1": len(sequence)})] ==
          ["pending_human_review", "reviewed", ""])

sys.exit(1 if failures else 0)
