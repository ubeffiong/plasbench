#!/usr/bin/env python3
"""IS screening, database record and detection benchmark (python/is_screen.py, is_db.py, is_detection.py) on constructed cases."""
import json
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import is_census as census  # noqa: E402
import is_db  # noqa: E402
import is_detection as det  # noqa: E402
import is_screen  # noqa: E402

FAILURES = []


def check(label, ok):
    print(("  PASS: " if ok else "  FAIL: ") + label)
    if not ok:
        FAILURES.append(label)


rng = random.Random(7)


def dna(n):
    return "".join(rng.choice("ACGT") for _ in range(n))


def fasta(path, records):
    path.write_text("".join(">%s\n%s\n" % r for r in records), encoding="utf-8")
    return path


def fails(call):
    try:
        call()
    except SystemExit:
        return True
    return False


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    elements = fasta(tmp / "el.fna", [("IS26 family=IS6", dna(820)), ("IS1A|IS1", dna(768)), ("odd", dna(900))])
    library = det.elements_of(elements)
    check("the family comes from the header and is never guessed", [e[1] for e in library] == ["IS6", "IS1", ""])

    backbones = fasta(tmp / "bb.fna", [("b%d" % i, dna(5000)) for i in range(12)])
    sim = tmp / "sim"
    det.build([backbones], elements, sim, excluded={"b0"}, seed=3, negatives=0.25)
    records = dict(is_screen.read_fasta(sim / "sequences.fna"))
    truth = census.read_tsv(sim / "truth.tsv")
    check("an excluded backbone is not used", not any(n.startswith("b0__") for n in records))
    check("some sequences have nothing inserted", any(n.endswith("__neg") for n in records))
    check("every variant is inserted", {t["variant"] for t in truth} == set(det.VARIANTS))
    bases = {e[0]: e[2] for e in library}
    good = True
    for t in truth:
        piece = records[t["sequence_id"]][int(t["start"]):int(t["end"])]
        if t["variant"] == "full":
            expected = bases[t["element"]]
            good = good and piece == (expected if t["orientation"] == "+" else expected.translate(det.COMPLEMENT)[::-1])
    check("the recorded coordinates hold exactly the inserted element", good)
    ends = [t for t in truth if t["variant"] == "contig_end"]
    check("a contig-end copy is cut into two partial loci at the ends",
          len(ends) == 2 and all(t["complete"] == "no" for t in ends) and int(ends[1]["start"]) == 0
          and int(ends[0]["end"]) == len(records[ends[0]["sequence_id"]]))
    again = tmp / "again"
    det.build([backbones], elements, again, excluded={"b0"}, seed=3)
    check("the same seed builds the same files", (again / "sequences.fna").read_bytes() == (sim / "sequences.fna").read_bytes())

    def call(t, shift=0, family=None, label=None):
        return {"sequence_id": t["sequence_id"], "start": int(t["start"]) + shift, "end": int(t["end"]) + shift,
                "family": t["family"] if family is None else family, "label": label or t["element"], "source": "isescan",
                "feature_type": "insertion_sequence"}

    perfect = [call(t) for t in truth]
    row = next(r for r in det.score(truth, perfect) if r["variant"] == "all" and r["min_overlap"] == 0.5)
    check("perfect calls score 1", (row["precision"], row["recall"], row["f1"], row["median_start_error"]) == ("1.0000", "1.0000", "1.0000", 0))
    check("one call matches one copy only", len(det.match(truth[:1], [call(truth[0]), call(truth[0])], 0.5)) == 1)
    shifted = det.score(truth, [call(t, shift=30) for t in truth])
    check("boundary error is in bases", next(r for r in shifted if r["variant"] == "all")["median_start_error"] == 30)
    wrong = det.score(truth, [call(t, family="IS999") for t in truth])
    check("a wrong family is counted, and an unknown truth family is not", next(r for r in wrong if r["variant"] == "all")["family_accuracy"] == "0.0000")
    nothing = next(r for r in det.score(truth, [], callers=["isescan"]) if r["variant"] == "all")
    check("a caller that ran and found nothing has recall zero, precision blank", (nothing["recall"], nothing["precision"]) == ("0.0000", ""))
    check("copy-number error is zero for perfect calls", det.copy_number_error(truth, perfect) == "0.0000")

    calls_path = tmp / "features.tsv"
    census.write_tsv(calls_path, ("sequence_id", "start", "end", "feature_type", "label", "source", "family"), perfect)
    det.write_report(sim, calls_path, tmp / "rep")
    text = (tmp / "rep.md").read_text(encoding="utf-8")
    check("every report states the simulation limit", det.LIMIT in text and "nothing inserted: 0" in text)

    empty = tmp / "none"
    empty.mkdir()
    census.write_tsv(empty / "features.tsv", ("sequence_id", "start", "end", "feature_type"), [])
    check("nothing is scored when it is not known that a caller ran", fails(lambda: det.write_report(sim, empty / "features.tsv", empty / "r")))
    (empty / "annotation_provenance.json").write_text(json.dumps({"callers": {"isescan": {"status": "failed"}}}), encoding="utf-8")
    check("a failed caller is not scored as finding nothing", fails(lambda: det.write_report(sim, empty / "features.tsv", empty / "r")))

    kept, held = det.holdout(elements, {"IS6"}, tmp / "reduced.fna")
    check("a held-out family leaves the database", (kept, held) == (2, 1) and "IS26" not in (tmp / "reduced.fna").read_text(encoding="utf-8"))
    check("holding out an unknown family is refused", fails(lambda: det.holdout(elements, {"ISx"}, tmp / "x.fna")))
    check("unscreened backbones must be asked for", fails(lambda: det.main(["build", "--backbones", str(backbones), "--elements", str(elements), "--out", str(tmp / "y")])))

    record = is_db.build([elements], tmp / "db", "test 1")
    check("the database record has version, count and checksums", record["version"] == "test 1" and record["records"] == 3 and len(record["combined_sha256"]) == 64)
    check("a duplicated name is refused", fails(lambda: is_db.build([elements, elements], tmp / "db2", "v")))
    check("protein input is refused", fails(lambda: is_db.build([fasta(tmp / "p.faa", [("p", "MKLVF")])], tmp / "db3", "v")))

    plasmid = fasta(tmp / "p1.fasta", [("c1", dna(3000)), ("c2", dna(3000))])

    def fake(fasta_path, features_path, provenance_path, isfinder, amr, threads, work):
        census.write_tsv(features_path, ("sequence_id", "start", "end", "feature_type", "label", "source", "family"), [
            {"sequence_id": "c1", "start": 10, "end": 800, "feature_type": "insertion_sequence", "label": "IS6", "source": "isescan", "family": "IS6"},
            {"sequence_id": "c2", "start": 1000, "end": 1800, "feature_type": "insertion_sequence", "label": "IS6", "source": "isescan", "family": "IS6"},
            {"sequence_id": "c1", "start": 1200, "end": 1900, "feature_type": "amr", "label": "blaX", "source": "amrfinderplus", "family": ""}])
        provenance_path.write_text(json.dumps({"callers": {"isescan": {"status": "ok"}, "amrfinder": {"status": "ok"}}}), encoding="utf-8")

    summary = is_screen.screen([plasmid], tmp / "screen", annotate=fake)
    seqs = {r["sequence_id"]: r for r in census.read_tsv(tmp / "screen" / "screen.sequences.tsv")}
    check("fragmented input is flagged", seqs["c1"]["flags"] == "several_records;is_at_end" and seqs["c2"]["flags"] == "several_records")
    check("a gene near an IS is reported", (seqs["c1"]["amr_genes_near_is"], seqs["c2"]["amr_genes_near_is"]) == ("1", "0"))
    shared = census.read_tsv(tmp / "screen" / "screen.shared.tsv")
    check("an element on two sequences is shared", shared[0]["sequences"] == "2" and summary["is_copies"] == 2)

    def broken(fasta_path, features_path, provenance_path, *rest):
        census.write_tsv(features_path, ("sequence_id",), [])
        provenance_path.write_text(json.dumps({"callers": {"isescan": {"status": "failed"}}}), encoding="utf-8")

    summary = is_screen.screen([plasmid], tmp / "screen2", annotate=broken)
    rows = census.read_tsv(tmp / "screen2" / "screen.sequences.tsv")
    check("a failed caller gives blanks, never zero", summary["is_copies"] is None and rows[0]["is_copies"] == "" == rows[0]["amr_genes"])

if FAILURES:
    print("%d FAILED" % len(FAILURES))
    sys.exit(1)
print("ALL IS DETECTION AND SCREENING TESTS PASSED")
