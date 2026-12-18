#!/usr/bin/env python3
"""python/curate_is_real.py on constructed plasmids with known answers (no BLAST: the match is injected)."""
import json
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import curate_is_real as cur  # noqa: E402
import is_census as census  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + label + ("" if ok else "  [%s]" % (detail,)))
    if not ok:
        failures.append(label)


rng = random.Random(3)
rand = lambda n: "".join(rng.choice("ACGT") for _ in range(n))
ir = "GGCACTGTTGCAAA"
core = rand(800)
element = ir + core + cur.revcomp(ir)                                  # inverted repeats at both ends
plasmid = rand(300) + "TTGCA" + element + "TTGCA" + rand(300)            # a 5 bp target site duplication
start = 300 + 5
end = start + len(element)

check("revcomp", cur.revcomp("AACG") == "CGTT")
check("the inverted repeat is found", cur.inverted_repeat(element) >= len(ir))
check("random sequence has no long inverted repeat", cur.inverted_repeat(rand(900)) == 0)
check("a one-in-eight mismatch is allowed", cur.inverted_repeat(("GGCACTGTTGCAAT" + core + cur.revcomp(ir)), 14) >= 14)
check("the target site duplication is found, with its sequence", cur.target_site_duplication(plasmid, start, end) == (5, "TTGCA"), cur.target_site_duplication(plasmid, start, end))
check("no duplication where the sides differ", cur.target_site_duplication(rand(100) + element + rand(100), 100, 100 + len(element))[0] < cur.MIN_TSD)
check("near the end of the sequence no error", cur.target_site_duplication("ACGT", 0, 4) == (0, ""))
check("ISFinder header split", cur.split_name("IS200C_IS200/IS605_IS200") == ("IS200C", "IS200/IS605") and cur.split_name("ISBj2_B_IS5_IS5") == ("ISBj2_B", "IS5") and cur.split_name("IS26") == ("IS26", ""))

locus = {"sequence_id": "p1", "start": start, "end": end}
good = cur.judge("s", locus, plasmid, ("IS26", "IS6", "+", 99.5, 0.99))
check("all three signs: curated", good["verdict"] == "curated" and good["element"] == "IS26" and good["tsd"] == "TTGCA", good)
check("a weak match is not curated, and says why", "covers" in cur.judge("s", locus, plasmid, ("IS26", "IS6", "+", 99.5, 0.6))["reason"])
check("no match is not curated", cur.judge("s", locus, plasmid, None)["verdict"] == "not_curated")
plain = rand(300) + element + rand(300)
bad = cur.judge("s", {"sequence_id": "p1", "start": 300, "end": 300 + len(element)}, plain, ("IS26", "IS6", "+", 99.9, 1.0))
check("no duplication: not curated, reason names it", bad["verdict"] == "not_curated" and "target site duplication" in bad["reason"], bad)

# families that make no target site duplication: judged by the full-length match alone, at a stricter match, and marked
ns = cur.judge("s", {"sequence_id": "p1", "start": 300, "end": 300 + len(element)}, plain, ("IS110x", "IS110", "+", 99.2, 0.995))
check("IS110, no duplication, strict match: curated, tier match_only", ns["verdict"] == "curated" and ns["tier"] == "match_only", ns)
check("a normal family keeps tier full", bad["tier"] == "full")
nw = cur.judge("s", {"sequence_id": "p1", "start": 300, "end": 300 + len(element)}, plain, ("IS200x", "IS200/IS605", "+", 96.0, 0.97))
check("IS200/IS605 with only the ordinary match is not curated, and the reason says what it needs", nw["verdict"] == "not_curated" and "stricter" in nw["reason"], nw)
check("IS91 is in the set, a normal family is not", cur.family_key("is91") in cur.NO_TSD_FAMILIES and cur.family_key("IS6") not in cur.NO_TSD_FAMILIES)

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp) / "data" / "iso1"
    d.mkdir(parents=True)
    other = rand(2000)
    (d / "reference.fna").write_text(">p1\n%s\n>chr\n%s\n" % (plasmid, other), encoding="utf-8")
    census.write_tsv(d / "truth.tsv", ("sequence_id", "molecule_type", "length"), [{"sequence_id": "p1", "molecule_type": "PLASMID", "length": len(plasmid)}, {"sequence_id": "chr", "molecule_type": "CHROMOSOME", "length": 2000}])
    feats = [{"sequence_id": "p1", "start": start, "end": end, "feature_type": "insertion_sequence", "label": "IS6", "source": "isescan", "version": "t", "family": "IS6", "n_calls": 1},
             {"sequence_id": "p1", "start": 10, "end": 600, "feature_type": "insertion_sequence", "label": "IS3", "source": "isescan", "version": "t", "family": "IS3", "n_calls": 1},
             {"sequence_id": "chr", "start": 100, "end": 900, "feature_type": "insertion_sequence", "label": "IS3", "source": "isescan", "version": "t", "family": "IS3", "n_calls": 1}]
    census.write_tsv(d / "truth_features.tsv", ("sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls"), feats)
    (Path(tmp) / "data" / "not_an_isolate").mkdir()
    out = Path(tmp) / "set"
    summary = cur.curate(Path(tmp) / "data", "unused", out, "tester", hit_function=lambda seq: ("IS26", "IS6", "+", 99.5, 0.99))
    truth = census.read_tsv(out / "truth.tsv")
    check("one locus curated; the other plasmid locus fails, the chromosome one is not examined", summary["curated"] == 1 and summary["loci_examined"] == 2, summary)
    check("the truth row has the locus, element, family and a complete flag", (truth[0]["sequence_id"], int(truth[0]["start"]), int(truth[0]["end"]), truth[0]["element"], truth[0]["complete"]) == ("p1", start, end, "IS26", "yes"), truth)
    check("sequences.fna holds only the plasmid with a curated locus", (out / "sequences.fna").read_text(encoding="utf-8").count(">") == 1)
    check("the summary names the curator, the reasons and the limits", summary["curator"] == "tester" and summary["not_curated_by_reason"] and len(summary["limits"]) == 4 and "not_an_isolate" in json.dumps(summary["isolates_skipped"]))
    check("the evidence of every examined locus is written", len(census.read_tsv(out / "curation.evidence.tsv")) == 2)

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL CURATION TESTS PASSED")
