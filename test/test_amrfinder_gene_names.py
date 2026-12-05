#!/usr/bin/env python3
"""AMRFinderPlus gene names are read from both releases' column names; old cached annotations are not reused. No network, no AMRFinder."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import annotate_reference as ar  # noqa: E402


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}: {label}" + ("" if ok else f"  {detail}"))
    assert ok, label


ar.shutil.which = lambda name: "amrfinder"
ar.tool_version = lambda exe: "x"
ar.tool_readiness.check = lambda name: ("ok", "", "")
ar.tool_readiness.amrfinder_db_dir = lambda: None
for column in ("Gene symbol", "Element symbol"):
    text = f"Protein identifier\tContig id\tStart\tStop\tStrand\t{column}\tSequence name\nNA\tctg1\t11\t900\t+\tblaOXA-48\tx\nNA\tctg1\t1001\t1500\t-\tblaCTX-M-15\ty\n"
    ar.run = lambda argv, timeout, text=text: (text, None)
    features, meta = ar.call_amrfinder("ref.fna", 5, {"ctg1"})
    check(f"{column}: gene names are kept", [f["label"] for f in features] == ["blaOXA-48", "blaCTX-M-15"], [f["label"] for f in features])
    check(f"{column}: coordinates are 0-based half-open", (features[0]["start"], features[0]["end"]) == (10, 900))
ar.run = lambda argv, timeout: (f"Contig id\tStart\tStop\tGene symbol\n", None)
check("no gene found is no feature", ar.call_amrfinder("ref.fna", 5, {"ctg1"})[0] == [])
with tempfile.TemporaryDirectory() as tmp:
    ref = Path(tmp) / "r.fna"
    ref.write_text(">c\nACGT\n")
    new = ar.cache_key(ref, {"amrfinder": "3"})
    old_revision, ar.PARSER_REVISION = ar.PARSER_REVISION, 1
    check("an annotation cached by the earlier parser is not reused", ar.cache_key(ref, {"amrfinder": "3"}) != new)
    ar.PARSER_REVISION = old_revision
print("AMRFINDER GENE NAME TESTS PASSED")
