#!/usr/bin/env python3
"""Mobile element context (python/mobile_context.py) on constructed isolates with known answers."""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import is_census as census  # noqa: E402
import mobile_context as mc  # noqa: E402

FAILURES = []
FEATURE = ("sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls")


def check(label, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + label + ("" if ok else "  [%s]" % (detail,)))
    if not ok:
        FAILURES.append(label)


def isolate(root, name, truth, features, callers):
    d = Path(root) / name
    d.mkdir(parents=True)
    census.write_tsv(d / "truth.tsv", ("sequence_id", "molecule_type", "length"), truth)
    census.write_tsv(d / "truth_features.tsv", FEATURE, features)
    (d / "annotation_provenance.json").write_text(json.dumps({"callers": callers}), encoding="utf-8")


def f(seq, start, end, kind, label, source="isescan", family=""):
    return {"sequence_id": seq, "start": start, "end": end, "feature_type": kind, "label": label, "source": source, "version": "t", "family": family, "n_calls": 1}


TRUTH = [{"sequence_id": "chr", "molecule_type": "CHROMOSOME", "length": 5000000}, {"sequence_id": "p1", "molecule_type": "PLASMID", "length": 90000},
         {"sequence_id": "p2", "molecule_type": "PLASMID", "length": 40000}]
OK = {"status": "ok"}
with tempfile.TemporaryDirectory() as tmp:
    feats = [f("p1", 1000, 2300, IS := "insertion_sequence", "IS26", "isfinder", "IS6"),
             f("p1", 6000, 7300, IS, "IS26", "isfinder", "IS6"),
             f("p1", 3000, 3800, "amr", "blaTEM-1", "amrfinderplus"),
             f("p1", 4000, 4500, "amr", "aph(6)-Id", "amrfinderplus"),
             f("p1", 20000, 21300, IS, "IS26", "isfinder", "IS6"),          # 14 kb from the second: another candidate pair
             f("p1", 50000, 51000, "amr", "sul1", "amrfinderplus"),          # far from every IS
             f("p1", 52000, 52100, "replicon", "IncFII", "abricate"),
             f("p2", 100, 1400, IS, "IS26", "isfinder", "IS6"),
             f("p2", 200, 1300, IS, "IS26", "isfinder", "IS6"),              # nested/duplicate: never a pair
             f("chr", 900, 2200, IS, "IS26", "isfinder", "IS6")]
    isolate(tmp, "s1", TRUTH, feats, {"isfinder": OK, "isescan": dict(OK, chromosome_searched=True), "amrfinder": OK, "abricate_replicon": OK, "mob_typer": OK})
    comp, near, cross, shared, skipped, used = mc.analyse(tmp)
    pairs = [(c["left_start"], c["right_start"]) for c in comp]
    check("two IS26 around cargo is a candidate composite transposon", (1000, 6000) in pairs, pairs)
    cargo = [c for c in comp if c["left_start"] == 1000][0]
    check("the resistance genes between the flanks are named", cargo["amr_genes_between"] == 2 and cargo["amr_genes"] == "aph(6)-Id;blaTEM-1", cargo)
    loci = [dict(r, start=int(r["start"]), end=int(r["end"])) for r in feats if r["feature_type"] == IS and r["sequence_id"] == "p1"]
    check("a pair over the span limit is not a candidate", mc.composites("s", "p1", loci, [], 100) == [] and len(mc.composites("s", "p1", loci, [], 20000)) == 2)
    check("overlapping calls are not paired", not [c for c in comp if c["sequence_id"] == "p2"], comp)
    near_pair = [dict(l, start=l["start"] + 0) for l in loci[:1]] + [dict(loci[0], start=loci[0]["end"] + 13, end=loci[0]["end"] + 900)]
    check("two calls 13 bp apart (one element split) are not a composite", mc.composites("s", "p1", near_pair, []) == [])
    generic = [dict(l, source="isescan", label="new", family="new") for l in loci]
    check("two calls with a generic ISEScan label are not 'the same element'", mc.composites("s", "p1", generic, []) == [])
    weak = [dict(l, source="isescan", label="IS6", family="IS6") for l in loci]
    check("a family-only pair says ISFinder did not name the element", all("family only" in c["status"] for c in mc.composites("s", "p1", weak, [])) and mc.composites("s", "p1", weak, []))
    check("a candidate is labelled a candidate, never confirmed", all(c["status"].startswith("candidate") for c in comp))
    check("genes near an IS are listed, far ones are not", sorted(n["gene"] for n in near) == ["blaTEM-1"], near)
    sul = [n for n in near if n["gene"] == "sul1"]
    check("sul1 far from every IS is not listed", not sul)
    bla = [n for n in near if n["gene"] == "blaTEM-1"]
    check("the nearest IS on each side is reported with its distance (blaTEM-1 is 700 bp from the left IS, 2200 from the right: only the left is near)",
          bla and bla[0]["left_is"] == "IS26" and bla[0]["left_distance"] == 700 and bla[0]["right_is"] == "" and bla[0]["flanked"] == "no", bla)
    row = [c for c in cross if c["sequence_id"] == "p1"][0]
    check("the cross table has the replicon type and the IS copies", row["replicon_types"] == "IncFII" and row["is_copies"] == 3 and row["mob_types"] == "", row)
    check("an element on the plasmid and the chromosome is shared, with copies on each side",
          any(s["element"] == "IS26" and s["plasmid_sequence"] == "p1" and s["copies_on_plasmid"] == 3 and s["copies_on_chromosome"] == 1 for s in shared), shared)

    # a caller that did not run gives blanks, never zeros
    isolate(tmp, "s2", TRUTH, feats, {"isfinder": OK})
    comp2, near2, cross2, shared2, skipped2, used2 = mc.analyse(tmp)
    mine = [c for c in comp2 if c["sample"] == "s2"]
    check("without a resistance caller the cargo count is blank, not zero", mine and all(c["amr_genes_between"] == "" for c in mine), mine[:1])
    check("without a resistance caller no gene neighbours are reported", not [n for n in near2 if n["sample"] == "s2"])
    c2 = [c for c in cross2 if c["sample"] == "s2" and c["sequence_id"] == "p1"][0]
    check("without replicon and MOB callers those columns are blank, not empty-found", c2["replicon_types"] == "" and c2["mob_types"] == "")

    # chromosome not searched (ISEScan plasmid scope only): no sharing is reported
    isolate(tmp, "s3", TRUTH, feats, {"isescan": dict(OK, chromosome_searched=False), "amrfinder": OK})
    shared3 = [s for s in mc.analyse(tmp)[3] if s["sample"] == "s3"]
    check("chromosome not searched: sharing is not reported", not shared3)

    # an isolate whose callers failed or whose truth is unreviewed is skipped with a reason
    isolate(tmp, "s4", TRUTH, feats, {"isescan": {"status": "failed"}})
    isolate(tmp, "s5", TRUTH[:1] + [{"sequence_id": "x", "molecule_type": "REVIEW", "length": 1}], feats, {"isfinder": OK})
    skipped = {s["sample"]: s["reason"] for s in mc.analyse(tmp)[4]}
    check("a failed caller and REVIEW truth are skipped with a reason", "s4" in skipped and "s5" in skipped and "REVIEW" in skipped["s5"], skipped)

    summary = mc.write(tmp, str(Path(tmp) / "out"))
    check("the files and summary are written", all((Path(tmp) / ("out." + x)).is_file() for x in ("composite.tsv", "neighbours.tsv", "cross.tsv", "shared.tsv", "summary.json"))
          and summary["composite_candidates"] >= 1 and "No tool is scored" in summary["meaning"])

if FAILURES:
    print("%d FAILED" % len(FAILURES))
    sys.exit(1)
print("ALL MOBILE CONTEXT TESTS PASSED")
