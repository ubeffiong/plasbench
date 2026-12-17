#!/usr/bin/env python3
"""python/import_mefinder.py on MobileElementFinder rows in the shape its real run wrote."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import import_mefinder as im  # noqa: E402
import is_census as census  # noqa: E402

CSV = """#date: 2026-12-16
#mge_finder version: 1.1.2
mge_no,name,synonyms,prediction,type,allele_len,depth,e_value,identity,coverage,gaps,substitution,contig,start,end,cigar
1,ISKpn1,,predicted,insertion sequence,1445,,0,1.0,1.0,0,0,"s1 header",100,1545,M1445
2,cn_2396_ISKpn26,,putative,composite transposon,2396,,0,0.99,1.0,0,12,"s1 header",10454,12850,
3,Tn3,,predicted,unit transposon,5000,,0,1.0,1.0,0,0,s2,900,100,
4,cn_9_IS26,,predicted,composite transposon,9000,,0,1.0,1.0,0,0,s2,2000,11000,
5,MITEYpe1,,predicted,mite,123,,0,1.0,1.0,0,0,s2,5,128,
6,Weird,,predicted,integrative element,1000,,0,1.0,1.0,0,0,s2,5,1005,
"""
failures = []


def check(label, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + label + ("" if ok else "  [%s]" % (detail,)))
    if not ok:
        failures.append(label)


with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "mef.csv"
    path.write_text(CSV, encoding="utf-8")
    rows, dropped, version = im.convert(path)
    check("composite and unit transposons are kept, IS, MITE and unknown types are not", [r["name"] for r in rows] == ["cn_2396_ISKpn26", "Tn3", "cn_9_IS26"], rows)
    check("types are mapped to the is_context names", [r["element_type"] for r in rows] == ["composite_transposon", "unit_transposon", "composite_transposon"])
    check("coordinates are 0-based half open and a reversed pair is sorted", (rows[0]["start"], rows[0]["end"], rows[1]["start"], rows[1]["end"]) == (10453, 12850, 99, 900))
    check("the sequence id is the first word of the header", rows[0]["sequence_id"] == "s1")
    check("dropped types are counted by name", dropped == {"insertion sequence": 1, "mite": 1, "integrative element": 1}, dict(dropped))
    check("the source column says these are predictions", all("not curated" in r["source"] and "1.1.2" in r["source"] for r in rows))
    only, dropped2, _ = im.convert(path, only_predicted=True)
    check("--only-predicted drops the putative composite transposon", [r["name"] for r in only] == ["Tn3", "cn_9_IS26"] and dropped2["composite transposon (putative)"] == 1, dropped2)
    out = Path(tmp) / "d" / "truth_mobile_elements.tsv"
    check("it writes a table is_context reads", im.main(["--csv", str(path), "--out", str(out)]) == 0 and len(census.read_tsv(out)) == 3)
    try:
        im.main(["--csv", str(path), "--out", str(out)])
        refused = False
    except SystemExit as exc:
        refused = "exists" in str(exc)
    check("an existing table (possibly curated) is never overwritten", refused)
    import is_context as ctx  # the same reader the analysis uses
    check("is_context.read_elements accepts the rows", len(ctx.read_elements(out.parent, {"s1": 100000, "s2": 100000})) == 3)

    # found in the real Klebsiella run: MobileElementFinder listed two structures twice (same name, same interval)
    twice = CSV + "7,cn_9_IS26,,predicted,composite transposon,9000,,0,1.0,1.0,0,0,s2,2000,11000,\n"
    path.write_text(twice, encoding="utf-8")
    rows2, dropped3, _ = im.convert(path)
    check("a structure MobileElementFinder lists twice is kept once", [r["name"] for r in rows2].count("cn_9_IS26") == 1 and dropped3["composite transposon (listed twice)"] == 1, dropped3)
    both = Path(tmp) / "dup"
    both.mkdir()
    census.write_tsv(both / "truth_mobile_elements.tsv", im.FIELDS, rows2 + [rows2[0]])
    check("is_context.read_elements counts a repeated row once", len(ctx.read_elements(both, {"s1": 100000, "s2": 100000})) == len(rows2))

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL MEFINDER IMPORT TESTS PASSED")
