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


def check(label, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + label + ("" if ok or not detail else "  %s" % (detail,)))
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

    def paf(q, qlen, qs, qe, strand, target, ts, te, cigar):
        return "\t".join(map(str, (q, qlen, qs, qe, strand, target, 5000, ts, te, 100, 100, 60, "cg:Z:" + cigar)))

    hits = det.parse_paf([paf("c1", 3000, 0, 3000, "+", "s", 1000, 4000, "3000M")])
    check("a truth interval is moved onto the contig", det.project(hits[0], 2000, 2800) == (1000, 1800, 800))
    reverse = det.parse_paf([paf("c1", 3000, 0, 3000, "-", "s", 1000, 4000, "3000M")])
    check("and onto a reverse-complemented contig", det.project(reverse[0], 2000, 2800) == (1200, 2000, 800))
    indel = det.parse_paf([paf("c1", 3010, 0, 3010, "+", "s", 0, 3000, "500M10I2500M")])
    check("an insertion in the contig shifts the positions", det.project(indel[0], 1000, 1800) == (1010, 1810, 800))
    base = {"sequence_id": "s", "element": "E", "family": "IS6", "orientation": "+", "variant": "full", "divergence": 0, "complete": "yes"}
    two = [dict(base, start=2000, end=2800), dict(base, start=4500, end=5000)]
    rows, lost, collapsed = det.lift(two, hits)
    check("a copy no contig holds is lost by the assembly, not by a caller", (len(rows), lost, collapsed) == (1, 1, 0))
    cut = det.parse_paf([paf("c1", 1400, 0, 1400, "+", "s", 1000, 2400, "1400M")])
    check("a copy cut by the contig end is partial", det.lift(two[:1], cut)[0][0]["complete"] == "no")
    repeat = det.parse_paf([paf("r", 800, 0, 800, "+", "s", 1000, 1800, "800M"), paf("r", 800, 0, 800, "+", "s", 3000, 3800, "800M")])
    rows, lost, collapsed = det.lift([dict(base, start=1000, end=1800), dict(base, start=3000, end=3800)], repeat)
    check("a collapsed repeat is one locus", (len(rows), collapsed) == (1, 1))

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

# MobileElementFinder output, in the shape its real run wrote (comment lines, header, quoted contig header text).
MEF = """#date: 2026-12-16_14:23
#sample: reference
#mge_finder version: 1.1.2
#mgedb version: 1.1.1
mge_no,name,synonyms,prediction,type,allele_len,depth,e_value,identity,coverage,gaps,substitution,contig,start,end,cigar
1,ISKpn26,,predicted,insertion sequence,1196,,0,1.0,1.0,0,0,"s1 a long header, complete genome",792022,793217,M1196
2,Tn3,,predicted,unit transposon,5000,,0,1.0,1.0,0,0,"s1 a long header, complete genome",10,5010,M5000
3,cn_1,,predicted,composite transposon,4000,,0,1.0,1.0,0,0,s2,100,4100,M4000
4,ISEc9,ISEcp1,predicted,insertion sequence,1656,,0,1.0,1.0,0,0,s2,2000,1000,M1656
"""
with tempfile.TemporaryDirectory() as t:
    mef_path = Path(t) / "mef.csv"
    mef_path.write_text(MEF, encoding="utf-8")
    mef_rows, mef_version = det.parse_mefinder(mef_path)
    check("MobileElementFinder: only insertion sequences kept", [r["label"] for r in mef_rows] == ["ISKpn26", "ISEc9"])
    check("MobileElementFinder: 1-based inclusive becomes 0-based half open, reversed ends sorted",
          (mef_rows[0]["start"], mef_rows[0]["end"], mef_rows[1]["start"], mef_rows[1]["end"]) == (792021, 793217, 999, 2000))
    check("MobileElementFinder: sequence id is the first word of the header, version read",
          mef_rows[0]["sequence_id"] == "s1" and mef_version == "1.1.2" and mef_rows[0]["family"] == "")
    truth = [{"sequence_id": "s1", "start": "792021", "end": "793217", "family": "IS5", "element": "ISKpn26", "variant": "full"}]
    scored = det.score(truth, mef_rows[:1], callers=["mefinder"])
    check("MobileElementFinder rows score; family accuracy not measured without a family",
          scored[0]["caller"] == "mefinder" and scored[0]["recall"] == "1.0000" and scored[0]["family_accuracy"] == "")

# ISEScan hold-out: a copy of the model folder without a family
import os
with tempfile.TemporaryDirectory() as t:
    src = Path(t) / "bin"
    (src / "pHMMs").mkdir(parents=True)
    (src / "isescan.py").write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    prof = "".join("HMMER3/f\nNAME  %s.faa\nLENG  3\nHMM  A C\n  1 0.1 0.2\n//\n" % n for n in ("IS6_1", "IS6_2", "IS200_IS605_14", "IS3_9", "new_7"))
    (src / "pHMMs" / "clusters.faa.hmm").write_text(prof, encoding="utf-8")
    (src / "pHMMs" / "clusters.single.faa").write_text(">IS6|a||protein\nMKV\n>IS3|b||protein\nMKL\n>new_7|new||protein\nMKA\n", encoding="utf-8")
    out = Path(t) / "reduced"
    try:
        counts = det.reduce_isescan(["IS6"], out, src / "isescan.py")
        linked = True
    except OSError:                       # no symlinks (Windows without the right): the rest of the logic is what is tested
        linked = False
        counts = None
    if linked:
        check("a family's profiles and single clusters are removed, others kept whole", counts == (3, 2, 2, 1), counts)
        text = (out / "pHMMs" / "clusters.faa.hmm").read_text(encoding="utf-8")
        check("no model of the held-out family remains and every kept profile is closed", "IS6_" not in text and text.count("NAME") == 3 and text.count("//") == 3)
        check("the family name IS200_IS605 is one family, not IS200", det._family_of("IS200_IS605_14.faa") == "IS200_IS605" and det._family_of("IS6|x||protein") == "IS6")
        try:
            det.reduce_isescan(["IS999"], Path(t) / "none", src / "isescan.py")
            refused = False
        except SystemExit as exc:
            refused = "no ISEScan model" in str(exc)
        check("a family with no model is refused, not silently left in", refused)
    else:
        check("family names are parsed (symlinks unavailable here)", det._family_of("IS200_IS605_14.faa") == "IS200_IS605")

# a curated real set reports no precision
truth_c = [{"sequence_id": "p1", "start": "100", "end": "900", "family": "IS6", "element": "IS26", "variant": "full"}]
calls_c = [{"sequence_id": "p1", "start": 100, "end": 900, "source": "isescan", "label": "IS6", "family": "IS6"},
           {"sequence_id": "p1", "start": 5000, "end": 5800, "source": "isescan", "label": "IS3", "family": "IS3"}]
curated_rows = det.score(truth_c, calls_c, callers=["isescan"], precision_meaningful=False)
check("a curated real set: recall is reported, precision and F1 are blank", curated_rows[0]["recall"] == "1.0000" and curated_rows[0]["precision"] == "" and curated_rows[0]["f1"] == "")
check("the simulated default still reports precision", det.score(truth_c, calls_c, callers=["isescan"])[0]["precision"] == "0.5000")
with tempfile.TemporaryDirectory() as t:
    sim = Path(t) / "set"
    sim.mkdir()
    (sim / "sequences.fna").write_text(">p1\nACGT\n", encoding="utf-8")
    census.write_tsv(sim / "truth.tsv", det.TRUTH_FIELDS if hasattr(det, "TRUTH_FIELDS") else ("sequence_id", "start", "end", "element", "family", "orientation", "variant", "divergence", "complete"), truth_c)
    (sim / "truth.meta.json").write_text(json.dumps({"kind": "curated_real"}), encoding="utf-8")
    calls_dir = Path(t) / "calls"
    calls_dir.mkdir()
    census.write_tsv(calls_dir / "features.tsv", ("sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls"),
                     [dict(c, feature_type="insertion_sequence", version="t", n_calls=1) for c in calls_c])
    (calls_dir / "annotation_provenance.json").write_text(json.dumps({"callers": {"isescan": {"status": "ok"}}}), encoding="utf-8")
    det.write_report(sim, calls_dir / "features.tsv", str(Path(t) / "rep"))
    text = (Path(t) / "rep.md").read_text(encoding="utf-8")
    check("the report of a curated set says so and gives its own limit", "curated real sequence" in text and "not a false call" in text and "easier than nature" not in text)

if FAILURES:
    print("%d FAILED" % len(FAILURES))
    sys.exit(1)
print("ALL IS DETECTION AND SCREENING TESTS PASSED")
