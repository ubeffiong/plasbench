#!/usr/bin/env python3
"""benchmark.bin_features.tsv: where each annotated feature of a predicted bin lies, and the map the report draws from it.

  * bin_feature_rows gives one row per annotated feature with the contig, the contig's offset in the bin (longest first) and the start and end on the contig; a bin with no annotation gives no rows;
  * the table keeps its contract columns, is written sorted and byte-identically twice, and a feature with a blank position is written blank, never 0;
  * the map is a circle only when the assembly graph closes the bin; otherwise contigs sit on a line and the page says a boundary is not a join;
  * a feature without a position is left out of the map and counted; a bin whose isolate has no feature rows says the annotation did not run, and a bin with rows but no positions says so;
  * the descriptive-only wall: no scorer reads the table.
Standard library only.
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_scorecard as bs  # noqa: E402
import bin_view_fixture as fx  # noqa: E402
import report_bin_charts as bc  # noqa: E402
import report_bins_view as bv  # noqa: E402
import table_contracts as tc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


def seq(n):
    return "ACGT" * (n // 4)


def feat(seqid, start, end, kind, label, source="x"):
    return {"sequence_id": seqid, "start": start, "end": end, "feature_type": kind, "label": label, "source": source, "version": "t", "strand": "+"}


COMPAT = bs.load_compatibility()
sequences = {"short": seq(400), "long": seq(2000)}
ev = bs.Evidence(sequences, {"long": [feat("long", "30", "80", "insertion_sequence", "IS26"), feat("long", "5", "50", "replicon", "IncFIB")], "short": [feat("short", "", "", "amr", "blaX")]},
                 {"mob_typer": "ok"}, None, None, None, None, "reads", None, 0.5, None, COMPAT, declarations={})
unit = {"sample": "s", "tool": "t", "bin_id": "b", "members": ["short", "long"]}
print("the rows")
rows = bs.bin_feature_rows(unit, ev)
check("one row per feature, longest contig first, features by position", [(r["contig"], r["label"]) for r in rows] == [("long", "IncFIB"), ("long", "IS26"), ("short", "blaX")], [(r["contig"], r["label"]) for r in rows])
check("the offset of the second contig is the length of the first", [r["contig_offset"] for r in rows] == [0, 0, 2000] and rows[2]["contig_length"] == 400, [r["contig_offset"] for r in rows])
check("a blank position stays blank, never zero", rows[2]["start"] == "" and rows[2]["end"] == "", rows[2])
none = bs.Evidence(sequences, None, {}, None, None, None, None, "reads", None, 0.5, None, COMPAT, declarations={})
check("a bin that was not annotated has no rows", bs.bin_feature_rows(unit, none) == [])

print("the table")
with tempfile.TemporaryDirectory() as tmp:
    bs.write_outputs(os.path.join(tmp, "a"), [], [], [], features=list(reversed(rows)))
    bs.write_outputs(os.path.join(tmp, "b"), [], [], [], features=rows)
    a, b = open(os.path.join(tmp, "a.bin_features.tsv"), "rb").read(), open(os.path.join(tmp, "b.bin_features.tsv"), "rb").read()
    check("written sorted, so the order of the input does not matter", a == b)
    header = a.decode().splitlines()[0].split("\t")
    check("the header is the contract's", header == tc.load()["benchmark.bin_features.tsv"][1], header)
    bs.write_outputs(os.path.join(tmp, "c"), [], [], [], features=None)
    check("no features still writes the file, with only a header", open(os.path.join(tmp, "c.bin_features.tsv")).read().count("\n") == 1)

print("the map")
contigs = [{"contig": "long", "length_bp": "2000"}, {"contig": "short", "length_bp": "400"}]
features = [{"contig": "long", "start": "5", "end": "50", "feature_type": "replicon", "label": "IncFIB", "source": "x"}, {"contig": "short", "start": "", "end": "", "feature_type": "amr", "label": "blaX", "source": "y"}]
circle, line = bc.feature_map(features, contigs, "yes"), bc.feature_map(features, contigs, "no")
check("a closed bin is drawn as arcs on a circle", "<path" in circle.svg and "closed by the assembly graph" in circle.svg)
check("an open bin is drawn on a line and says a boundary is not a join", "<rect" in line.svg and "<path" not in line.svg and "not a join" in line.svg)
check("a feature with no position is left out and counted", circle.drawn == 1 and circle.omitted == 1, (circle.drawn, circle.omitted))
check("the map is deterministic", bc.feature_map(features, contigs, "yes").svg == circle.svg)
check("no features, no map, and the reason says so", not bc.feature_map([], contigs, "no").svg and "annotation" in bc.feature_map([], contigs, "no").note)
check("every lane has its own label", all(t in line.svg for t in ("Replicon",)))

print("in the report")
with tempfile.TemporaryDirectory() as tmp:
    res = os.path.join(tmp, "res")
    wide, *_ = fx.make(res)
    island = bv.Data(res).island()
    have = [v for v in island.values() if "Where the annotated features lie" in v]
    check("bins with feature rows show the map in the detail panel", len(have) > 0, len(have))
    check("a circle appears only for bins the graph closes", all(("a circle, because" in v) == ("closed by the assembly graph" in v) for v in have))
    check("a bin of an isolate with no feature rows shows no map", len(have) < len(island), (len(have), len(island)))
    check("the note says maintenance genes are not on the map", all("Maintenance genes come from a protein table" in v for v in have))

print("the wall")
for name in ("report_layout", "plan_analyses", "recommend"):
    path = os.path.join(ROOT, "python", name + ".py")
    if os.path.isfile(path):
        check("%s does not read bin_features" % name, "bin_features" not in open(path, encoding="utf-8").read())

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
