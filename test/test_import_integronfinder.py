#!/usr/bin/env python3
"""python/import_integronfinder.py on IntegronFinder rows in the shape its real run wrote (2.0.6)."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import import_integronfinder as imp  # noqa: E402
import is_census as census  # noqa: E402

HEAD = "ID_integron\tID_replicon\telement\tpos_beg\tpos_end\tstrand\tevalue\ttype_elt\tannotation\tmodel\ttype\tdefault\tdistance_2attC\tconsidered_topology"
ROWS = [
    "integron_01\tNZ_CP043357.1\tNZ_CP043357.1_2966\t3126008\t3126355\t-1\tNA\tprotein\tprotein\tNA\tcomplete\tNo\tNA\tlin",
    "integron_01\tNZ_CP043357.1\tattc_001\t3126458\t3126517\t-1\t1.7e-07\tattC\tattC\tattc_4\tcomplete\tNo\tNA\tlin",
    "integron_01\tNZ_CP043357.1\tNZ_CP043357.1_2967\t3126519\t3127298\t-1\tNA\tprotein\tprotein\tNA\tcomplete\tNo\tNA\tlin",
    "integron_01\tNZ_CP043357.1\tNZ_CP043357.1_2968\t3127456\t3128346\t1\t3.8e-23\tprotein\tintI\tintersection_tyr_intI\tcomplete\tNo\tNA\tlin",
    "integron_01\tNZ_CP043359.1\tNZ_CP043359.1_90\t79524\t80537\t-1\t2.1e-24\tprotein\tintI\tintersection_tyr_intI\tIn0\tNo\tNA\tlin",
    "integron_01\tNZ_CP043360.1\tattc_001\t100\t160\t1\t1e-05\tattC\tattC\tattc_4\tCALIN\tNo\tNA\tlin",
]
failures = []


def check(label, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + label + ("" if ok else "  [%s]" % (detail,)))
    if not ok:
        failures.append(label)


with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "x.integrons"
    path.write_text("# integron_finder 2.0.6 \n# cmd: integron_finder x.fna\n" + HEAD + "\n" + "\n".join(ROWS) + "\n", encoding="utf-8")
    rows, left, version = imp.convert(path)
    check("the version comes from the header", version == "2.0.6", version)
    names = [(r["element_type"], r["name"]) for r in rows]
    check("a complete integron and its cassettes are kept, In0 and CALIN are left out and counted",
          names == [("integron", "NZ_CP043357.1_integron_01"), ("gene_cassette", "NZ_CP043357.1_integron_01:cassette1"), ("gene_cassette", "NZ_CP043357.1_integron_01:cassette2")]
          and dict(left) == {"In0": 1, "CALIN": 1}, (names, dict(left)))
    integron = rows[0]
    check("the integron spans its first to last feature, 0-based half open", (integron["start"], integron["end"]) == (3126007, 3128346), integron)
    check("the integrase is not a cassette; cassettes are in genome order with the integron as parent",
          [(r["start"], r["end"], r["parent"]) for r in rows[1:]] == [(3126007, 3126355, "NZ_CP043357.1_integron_01"), (3126518, 3127298, "NZ_CP043357.1_integron_01")])
    check("rows say they are predictions", all("not curated" in r["source"] and "2.0.6" in r["source"] for r in rows))
    every, left2, _ = imp.convert(path, ("complete", "In0", "CALIN"))
    check("--types adds In0 and CALIN integrons but cassettes only for complete ones", [r["element_type"] for r in every].count("integron") == 3 and [r["element_type"] for r in every].count("gene_cassette") == 2 and not left2)
    out = Path(tmp) / "d" / "truth_mobile_elements.tsv"
    check("it writes a table", imp.main(["--integrons", str(path), "--out", str(out)]) == 0 and len(census.read_tsv(out)) == 3)
    try:
        imp.main(["--integrons", str(path), "--out", str(out)])
        refused = False
    except SystemExit as exc:
        refused = "exists" in str(exc)
    check("an existing table is never overwritten", refused)
    import is_context as ctx
    check("is_context.read_elements accepts the rows", len(ctx.read_elements(out.parent, {"NZ_CP043357.1": 5000000})) == 3)
    bad = Path(tmp) / "bad.integrons"
    bad.write_text("a\tb\n1\t2\n", encoding="utf-8")
    try:
        imp.convert(bad)
        rejected = False
    except SystemExit as exc:
        rejected = "not an IntegronFinder" in str(exc)
    check("a file that is not IntegronFinder output is rejected", rejected)

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL INTEGRONFINDER IMPORT TESTS PASSED")
