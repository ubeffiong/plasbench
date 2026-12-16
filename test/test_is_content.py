#!/usr/bin/env python3
"""The per-plasmid insertion sequence table (python/is_content.py) on constructed isolates."""
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import is_census  # noqa: E402
import is_content as content  # noqa: E402

FAILURES = []


def check(label, ok):
    print(("  PASS: " if ok else "  FAIL: ") + label)
    if not ok:
        FAILURES.append(label)


def isolate(data, sample, loci, callers):
    folder = data / sample
    folder.mkdir(parents=True)
    (folder / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\np1\tPLASMID\t50000\n", encoding="utf-8")
    rows = "".join("p1\t%d\t%d\tinsertion_sequence\t%s\tisescan\t1.7\t%s\t1\n" % (i * 2000, i * 2000 + 800, name, name) for i, name in enumerate(loci))
    (folder / "truth_features.tsv").write_text("sequence_id\tstart\tend\tfeature_type\tlabel\tsource\tversion\tfamily\tn_calls\n" + rows, encoding="utf-8")
    (folder / "annotation_provenance.json").write_text(json.dumps({"callers": callers}), encoding="utf-8")


check("an even two-family mix", content.diversity(Counter({"IS1": 2, "IS6": 2})) == (2, "0.6931", "0.5000"))
check("one family has no diversity", content.diversity(Counter({"IS6": 4})) == (1, "0.0000", "0.0000"))
check("no copy gives blanks, not zeros", content.diversity(Counter()) == (0, "", ""))

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    data = tmp / "data"
    ok = {"isescan": {"status": "ok", "version": "1.7", "chromosome_searched": False}}
    isolate(data, "rich", ["IS1", "IS1", "IS6", "IS6", "IS6"], ok)
    isolate(data, "few", ["IS1"], ok)
    isolate(data, "off", [], {"isescan": {"status": "not_evaluated"}})
    sheet = tmp / "s.tsv"
    sheet.write_text("sample_id\tbioproject\torganism\n" + "".join("%s\tPRJ_%s\tEscherichia coli\n" % (s, s) for s in ("rich", "few", "off")), encoding="utf-8")
    measured = content.run(data, sheet, "", tmp / "benchmark")
    rows = {r["sample"]: r for r in is_census.read_tsv(tmp / "benchmark.is_content.tsv")}
    check("only isolates with a finished caller are measured", measured == 2)
    check("counts, families and versions", (rows["rich"]["is_copies"], rows["rich"]["is_families"], rows["rich"]["caller_versions"]) == ("5", "2", "isescan 1.7"))
    check("per-plasmid diversity only from five copies", rows["rich"]["shannon_families"] != "" and rows["few"]["shannon_families"] == "")
    check("an unmeasured isolate is blank, never zero", rows["off"]["status"] == "not_measured" and rows["off"]["is_copies"] == "")
    check("chromosome not searched and no AMR caller are blank", rows["rich"]["elements_shared_with_chromosome"] == "" == rows["rich"]["amr_genes"])
    table = is_census.read_tsv(tmp / "benchmark.is_diversity.tsv")
    check("diversity for all plasmids and per species", [r["scope"] for r in table] == ["all", "species"] and table[0]["families"] == "IS1:3;IS6:3")
    scores = tmp / "scores.tsv"
    scores.write_text("sample\toff\noff\tx\n", encoding="utf-8")
    check("with no measured isolate no table is left behind", content.run(data, sheet, scores, tmp / "benchmark") == 0
          and not (tmp / "benchmark.is_content.tsv").exists())

if FAILURES:
    print("%d FAILED" % len(FAILURES))
    sys.exit(1)
print("ALL IS CONTENT TESTS PASSED")
