#!/usr/bin/env python3
"""Insertion sequences are counted once per locus, and kept in feature preservation when the protein table is scored.

Before the fix:
  * annotate_reference.py removed only calls identical in coordinates AND label. ISEScan labels a family (IS6) and ISFinder an
    element (IS26), so one element called by both was written twice; several ISFinder entries hitting one locus were written
    once each. IS load bands, arg_near_is, repeat_rich and IS recovery counts were inflated.
  * 05_score.sh scored the protein table instead of truth_features.tsv when both existed, so whole IS elements had no recovery row.

Cases, by hand (0-based half-open):
  locus A  ISEScan IS6 1000..1820, ISFinder IS26 1005..1820 (99%, full) and IS15DIV 1010..1815 (96%) -> one locus, IS26, family IS6
  locus B  ISEScan IS3 5000..6300 only                                                              -> one locus, family IS3
  nested   ISFinder IS1 8000..13000 and IS26 9000..9820 inside it (overlap 820/5000 = 0.16)          -> two loci
  tandem   ISFinder IS26 20000..20820 and 20820..21640 (no overlap)                                   -> two loci
  partial  ISFinder ISa 30000..31000 and ISb 30300..31300 (overlap 700/1000 = 0.70 < 0.80)            -> two loci
  a replicon and an AMR gene pass through unchanged.
"""
import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "python"))

import is_loci  # noqa: E402
import annotate_reference as ar  # noqa: E402

TAB, NL = "\t", "\n"


def call(seq, start, end, label, source, score=None):
    feature = {"sequence_id": seq, "start": start, "end": end, "feature_type": "insertion_sequence", "label": label,
               "source": source, "version": source + " 1"}
    if score is not None:
        feature["score"] = score
    return feature


CALLS = [
    call("p1", 1000, 1820, "IS6", "isescan"),
    call("p1", 1010, 1815, "IS15DIV", "isfinder", 0.96 * 0.98),
    call("p1", 1005, 1820, "IS26", "isfinder", 0.99),
    call("p1", 5000, 6300, "IS3", "isescan"),
    call("p1", 8000, 13000, "IS1", "isfinder", 0.95),
    call("p1", 9000, 9820, "IS26", "isfinder", 0.99),
    call("p1", 20000, 20820, "IS26", "isfinder", 0.99),
    call("p1", 20820, 21640, "IS26", "isfinder", 0.99),
    call("p1", 30000, 31000, "ISa", "isfinder", 0.95),
    call("p1", 30300, 31300, "ISb", "isfinder", 0.95),
]
OTHERS = [{"sequence_id": "p1", "start": 100, "end": 400, "feature_type": "replicon", "label": "IncFII", "source": "abricate", "version": "1"},
          {"sequence_id": "p1", "start": 1100, "end": 1900, "feature_type": "amr", "label": "blaTEM-1", "source": "amrfinder", "version": "1"}]


def main():
    ok = True

    def check(label, condition, detail=""):
        nonlocal ok
        ok &= bool(condition)
        print(f"  {'PASS' if condition else 'FAIL'}: {label}" + ("" if condition else f"  [{detail}]"))

    print("is_loci.resolve")
    snapshot = json.dumps(CALLS, sort_keys=True)
    out, summary = is_loci.resolve(OTHERS + CALLS)
    loci = [f for f in out if f["feature_type"] == "insertion_sequence"]
    at = {f["start"]: f for f in loci}
    check("ten calls become eight loci", len(loci) == 8 and summary["calls"] == 10 and summary["loci"] == 8, [(f["start"], f["label"]) for f in loci])
    a = at.get(1000, {})
    # ragged boundaries: the same family merges from 0.5, a different or generic one does not
    def raw(start, end, label, source, family=""):
        return {"sequence_id": "q9", "start": start, "end": end, "feature_type": "insertion_sequence", "label": label, "source": source,
                "family": family, "version": "t", "score": 0.99}
    ragged = is_loci.resolve([raw(1000, 2500, "IS5", "isescan"), raw(1300, 2400, "ISKpn26", "isfinder", "IS5")])[0]
    check("same family and overlap 0.73: one locus, ISFinder's name, ISEScan's family", len(ragged) == 1 and ragged[0]["label"] == "ISKpn26" and ragged[0]["family"] == "IS5", ragged)
    other = is_loci.resolve([raw(1000, 2500, "IS5", "isescan"), raw(1300, 2400, "IS903B", "isfinder", "IS3")])[0]
    check("two callers naming different families over the same bases (overlap 0.73, 100% inside) are one locus", len(other) == 1 and other[0]["source"] == "isescan+isfinder", other)
    generic = is_loci.resolve([raw(1000, 2500, "ISNCY", "isescan"), raw(1300, 2400, "ISKpn21", "isfinder", "ISNCY")])[0]
    check("a generic family (ISNCY) is not agreement by itself, but the same bases from two callers are one locus", len(generic) == 1, generic)
    nest = is_loci.resolve([raw(1000, 2500, "IS5", "isescan"), raw(1300, 1700, "IS1", "isfinder", "IS1")])[0]
    check("a short element inside a long one (overlap 0.27) is a nest: two loci", len(nest) == 2, nest)
    partial = is_loci.resolve([raw(1000, 2000, "IS5", "isescan"), raw(1600, 2600, "IS3", "isfinder", "IS3")])[0]
    check("different callers, different families, overlap 0.25 and only partly inside: two loci", len(partial) == 2, partial)
    same_caller = is_loci.resolve([raw(1000, 2500, "IS5", "isescan"), raw(1300, 2400, "IS3", "isescan")])[0]
    check("one caller is never merged with itself across families", len(same_caller) == 2, same_caller)
    low = is_loci.resolve([raw(1000, 5400, "IS1", "isescan"), raw(1000, 1768, "ISKpn14", "isfinder", "IS1")])[0]
    check("same family but overlap 0.17 (an ISEScan call far longer than the element) stays two", len(low) == 2, low)
    slash = is_loci.resolve([raw(1000, 2500, "IS200_IS605", "isescan"), raw(1300, 2400, "IS200C", "isfinder", "IS200/IS605")])[0]
    check("IS200_IS605 and IS200/IS605 are one family", len(slash) == 1, slash)
    tandem = is_loci.resolve([raw(1000, 2000, "IS5", "isescan"), raw(2000, 3000, "IS5", "isescan"), raw(1010, 1990, "IS5", "isfinder", "IS5")])[0]
    check("adjacent copies of one family stay two loci", len(tandem) == 2, tandem)
    only = is_loci.resolve([dict(call("q1", 100, 900, "IS200C", "isfinder", 0.99), family="IS200/IS605")])[0]
    check("an ISFinder-only locus keeps the family from its FASTA header", only[0]["family"] == "IS200/IS605" and only[0]["label"] == "IS200C", only)
    check("locus A: ISEScan coordinates, the best ISFinder name, ISEScan's family, both sources",
          (a.get("end"), a.get("label"), a.get("family"), a.get("source"), a.get("n_calls")) == (1820, "IS26", "IS6", "isescan+isfinder", 3), a)
    check("locus B: ISEScan alone keeps its family as label and family", (at.get(5000, {}).get("label"), at.get(5000, {}).get("family")) == ("IS3", "IS3"))
    check("a nested IS stays separate from the IS around it", 8000 in at and 9000 in at)
    check("tandem copies stay separate", 20000 in at and 20820 in at)
    check("a 70% overlap is two loci", 30000 in at and 30300 in at)
    check("an ISFinder-only locus has no family (ISEScan did not report one)", at.get(20000, {}).get("family") == "")
    check("summary counts: one locus by both callers, one extra ISFinder hit merged",
          summary["loci_found_by_both_callers"] == 1 and summary["extra_isfinder_hits_merged"] == 1, summary)
    check("replicon and AMR features pass through unchanged", [f for f in out if f["feature_type"] != "insertion_sequence"] == OTHERS)
    check("no score column is left on a written record", all("score" not in f for f in loci))
    check("the input is not modified", json.dumps(CALLS, sort_keys=True) == snapshot)
    again, _ = is_loci.resolve(list(reversed(OTHERS + CALLS)))
    check("the result does not depend on input order",
          json.dumps([f for f in again if f["feature_type"] == "insertion_sequence"], sort_keys=True) == json.dumps(loci, sort_keys=True))
    check("reciprocal overlap is measured on the longer call", abs(is_loci.reciprocal_overlap((0, 100), (0, 50)) - 0.5) < 1e-9
          and is_loci.reciprocal_overlap((0, 10), (10, 20)) == 0.0)

    print("annotate_reference: ISEScan and ISFinder on one element write one row (callers faked)")
    tmp = Path(tempfile.mkdtemp(prefix="isloci_"))
    reference = tmp / "ref.fna"
    reference.write_text(">p1" + NL + "A" * 40000 + NL)
    isfinder = tmp / "isfinder.fna"
    isfinder.write_text(">IS26" + NL + "ACGT" + NL)
    blast = NL.join([TAB.join(["p1", "IS26", "99.0", "815", "1006", "1820", "1", "815", "820"]),
                     TAB.join(["p1", "IS15DIV", "96.0", "805", "1011", "1815", "1", "805", "820"])])
    ar.shutil.which = lambda name: ("/fake/" + name) if name == "blastn" else None
    ar.run = lambda command, timeout: (blast, "") if command[0].endswith("blastn") else (None, "not faked")
    ar.tool_version = lambda *a, **k: "fake 1.0"
    ar.call_isescan = lambda *a, **k: ([call("p1", 1000, 1820, "IS6", "isescan")], {"status": "ok", "version": "isescan 1", "features": 1})
    os.environ["ANNOTATE_WITH_ISESCAN"] = "1"
    features_tsv, prov = tmp / "features.tsv", tmp / "prov.json"
    sys.argv = ["annotate_reference.py", "--reference", str(reference), "--out", str(features_tsv), "--provenance", str(prov),
                "--isfinder-fasta", str(isfinder), "--cache-dir", ""]
    ar.main()
    with open(features_tsv, newline="") as handle:
        rows = [r for r in csv.DictReader(handle, delimiter=TAB) if r["feature_type"] == "insertion_sequence"]
    check("one insertion sequence row (it was three)", len(rows) == 1, rows)
    check("it carries the ISFinder name, the ISEScan family and both sources",
          rows and (rows[0]["label"], rows[0]["family"], rows[0]["source"]) == ("IS26", "IS6", "isescan+isfinder"), rows)
    record = json.loads(prov.read_text())
    check("the provenance records the grouping", record.get("insertion_sequence_loci", {}).get("loci") == 1
          and record["insertion_sequence_loci"]["calls"] == 3, record.get("insertion_sequence_loci"))
    check("the cache revision changed, so an older annotation is not reused", ar.PARSER_REVISION >= 3)

    print("feature_preservation: insertion sequences kept when the protein table is scored")
    truth, paf, proteins, landmarks = (tmp / n for n in ("truth.tsv", "x.paf", "proteins.tsv", "landmarks.tsv"))
    truth.write_text("sequence_id\tmolecule_type\tlength\np1\tPLASMID\t40000\n")
    paf.write_text(TAB.join(["q1", "40000", "0", "40000", "+", "p1", "40000", "0", "40000", "40000", "40000", "60"]) + NL)
    proteins.write_text("sequence_id\tstart\tend\tcategory\tgene\n" + "p1\t100\t400\treplicon\trepA\np1\t1100\t1900\tamr\tblaTEM-1\n"
                        "p1\t1100\t1700\tmobile_element\ttnpA\n")
    landmarks.write_text(features_tsv.read_text() + "p1\t100\t400\treplicon\tIncFII\tabricate\t1\t\t\n")

    def preserve(extra):
        out, ngoc = tmp / f"fp{extra}.tsv", tmp / f"ng{extra}.tsv"
        for path in (out, ngoc):
            path.unlink(missing_ok=True)
        args = [sys.executable, os.path.join(ROOT, "python", "feature_preservation.py"), "--truth", str(truth), "--paf", str(paf),
                "--features", str(proteins), "--sample", "s", "--tool", "t", "--out", str(out), "--ngoc-out", str(ngoc)]
        if extra:
            args += ["--extra-features", str(landmarks), "--extra-kinds", "insertion_sequence"]
        done = subprocess.run(args, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        read = lambda p: list(csv.DictReader(open(p, newline=""), delimiter=TAB))
        return {r["feature_kind"]: r for r in read(out)}, read(ngoc)[0]

    before, ngoc_before = preserve(False)
    after, ngoc_after = preserve(True)
    check("without the landmark table there is no insertion_sequence row (the old behaviour)", "insertion_sequence" not in before)
    check("with it, one insertion_sequence row, full length", after.get("insertion_sequence", {}).get("n_expected") == "1"
          and after["insertion_sequence"]["n_full_length"] == "1", after.get("insertion_sequence"))
    check("the landmark table's replicon is not read (no double count)", after["replicon"]["n_expected"] == "1")
    check("the `all` row is unchanged", {k: after["all"][k] for k in ("n_expected", "n_full_length")}
          == {k: before["all"][k] for k in ("n_expected", "n_full_length")}, (before["all"], after["all"]))
    check("NGOC is unchanged", ngoc_after == ngoc_before, (ngoc_before, ngoc_after))

    print("05_score.sh passes the landmark table's insertion sequences when it scores the protein table")
    script = (Path(ROOT) / "scripts" / "05_score.sh").read_text(encoding="utf-8")
    check("the extra-features arguments are built and passed",
          'EXTRA_FEATURE_ARGS=(--extra-features "$FEATURES" --extra-kinds insertion_sequence)' in script
          and '${EXTRA_FEATURE_ARGS[@]+"${EXTRA_FEATURE_ARGS[@]}"}' in script)

    print()
    if not ok:
        print("IS LOCI TESTS FAILED")
        sys.exit(1)
    print("ALL IS LOCI TESTS PASSED")


if __name__ == "__main__":
    main()
