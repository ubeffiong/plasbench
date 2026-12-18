#!/usr/bin/env python3
"""python/import_conjscan.py on MacSyFinder/CONJScan rows in the shape a real run wrote (MacSyFinder 2.1.6, CONJScan 2.1.0)."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import import_conjscan as imp  # noqa: E402
import is_census as census  # noqa: E402

COLS = "replicon\thit_id\tgene_name\thit_pos\tmodel_fqn\tsys_id\tsys_loci\tlocus_num\tsys_wholeness\tsys_score\tsys_occ\thit_gene_ref\thit_status\thit_seq_len\thit_i_eval\thit_score\thit_profile_cov\thit_seq_cov\thit_begin_match\thit_end_match\tcounterpart\tused_in"


def hit(replicon, n, model, sys_id):
    return "\t".join([replicon, "%s_%d" % (replicon, n), "g", str(n), "CONJScan/Chromosome/" + model, sys_id, "1", "1", "0.9", "11", "1", "g", "mandatory", "100", "1e-9", "50", "0.9", "0.9", "1", "99", "", ""])


SOLUTION = "# macsyfinder 2.1.6\n" + COLS + "\n" + "\n".join([
    hit("c1", 10, "T4SS_typeG", "c1_T4SS_typeG_3"), hit("c1", 12, "T4SS_typeG", "c1_T4SS_typeG_3"),
    hit("c1", 20, "MOB", "c1_MOB_1"),                                   # 8 kb from the T4SS: an ICE
    hit("c1", 400, "MOB", "c1_MOB_9"),                                  # far from any T4SS: an IME
    hit("c1", 900, "T4SS_typeF", "c1_T4SS_typeF_5"),                    # a T4SS alone: left out
    hit("c1", 12, "dCONJ_typeG", "c1_dCONJ_typeG_5"),                   # degenerate: left out
]) + "\n"
# Prodigal headers: gene n sits at n*1000 .. n*1000+900
PROT = "\n".join(">c1_%d # %d # %d # 1 # ID=1_%d;partial=00\nMKV" % (n, n * 1000, n * 1000 + 900, n) for n in (10, 12, 20, 400, 900)) + "\n"
failures = []


def check(label, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + label + ("" if ok else "  [%s]" % (detail,)))
    if not ok:
        failures.append(label)


with tempfile.TemporaryDirectory() as tmp:
    sol, prot = Path(tmp) / "best_solution.tsv", Path(tmp) / "prot.faa"
    sol.write_text(SOLUTION, encoding="utf-8")
    prot.write_text(PROT, encoding="utf-8")
    check("gene positions are read from the Prodigal headers", imp.read_positions(prot)["c1_10"] == (10000, 10900))
    rows, skipped = imp.convert(sol, prot, version="2.1.0")
    kinds = [(r["element_type"], r["name"]) for r in rows]
    check("a T4SS with a relaxase nearby is an ICE, a lone relaxase an IME", kinds == [("ice", "c1_T4SS_typeG_3+c1_MOB_1"), ("ime", "c1_MOB_9")], kinds)
    ice = rows[0]
    check("the ICE spans the T4SS and the relaxase, 0-based half open", (ice["start"], ice["end"]) == (9999, 20900), ice)
    check("a lone T4SS and a degenerate system are left out and counted", dict(skipped) == {"T4SS system without a relaxase": 1, "degenerate (dCONJ) system": 1}, dict(skipped))
    check("rows say they are predictions of the module", all("not curated" in r["source"] and "2.1.0" in r["source"] for r in rows))
    far, _ = imp.convert(sol, prot, max_gap=100)
    check("a smaller --max-gap makes the relaxase an IME", [r["element_type"] for r in far] == ["ime", "ime"], [r["element_type"] for r in far])
    out = Path(tmp) / "d" / "truth_mobile_elements.tsv"
    check("it writes a table", imp.main(["--solution", str(sol), "--proteins", str(prot), "--out", str(out)]) == 0 and len(census.read_tsv(out)) == 2)
    try:
        imp.main(["--solution", str(sol), "--proteins", str(prot), "--out", str(out)])
        refused = False
    except SystemExit as exc:
        refused = "exists" in str(exc)
    check("an existing table is never overwritten", refused)
    import is_context as ctx
    check("is_context.read_elements accepts the rows", len(ctx.read_elements(out.parent, {"c1": 5000000})) == 2)
    other = Path(tmp) / "other.faa"
    other.write_text(">c1_1 # 1 # 9 # 1 # x\nM\n", encoding="utf-8")
    try:
        imp.convert(sol, other)
        caught = False
    except SystemExit as exc:
        caught = "not the one MacSyFinder searched" in str(exc)
    check("a protein file that is not the one searched is rejected", caught)

# att-site boundaries: a direct repeat flanking the module extends the span; none leaves it as it was
import random as _random
_rng = _random.Random(11)
def _dna(n): return "".join(_rng.choice("ACGT") for _ in range(n))
ATT = "GGATCCTTAGCATTCGAATGCC"                                  # 22 bp
_left, _mod, _right = _dna(3000), _dna(5000), _dna(3000)
_seq = _left + ATT + _mod + ATT + _right
_m_start, _m_end = len(_left) + len(ATT) + 500, len(_left) + len(ATT) + 4000      # a module inside the element
_found = imp.find_att_sites(_seq, _m_start, _m_end)
check("a direct repeat on each side of the module is found, with its length", _found == (len(_left), len(_left) + len(ATT) + len(_mod) + len(ATT), len(ATT)), _found)
check("no repeat: nothing is invented", imp.find_att_sites(_dna(9000), 3000, 6000) is None)
_rows, _n = imp.refine_boundaries([{"sequence_id": "c", "start": _m_start, "end": _m_end, "element_type": "ice", "name": "x", "parent": "", "source": "macsyfinder"}], {"c": _seq})
check("refine extends the span and says it is a candidate", _n == 1 and _rows[0]["start"] == len(_left) and "att-site candidate" in _rows[0]["source"], _rows)
_rows2, _n2 = imp.refine_boundaries([{"sequence_id": "c", "start": 3000, "end": 6000, "element_type": "ime", "name": "y", "parent": "", "source": "macsyfinder"}], {"c": _dna(9000)})
check("no repeat: the module span stays and the source says so", _n2 == 0 and (_rows2[0]["start"], _rows2[0]["end"]) == (3000, 6000) and "module span only" in _rows2[0]["source"], _rows2)
_rows3, _ = imp.refine_boundaries([{"sequence_id": "zz", "start": 1, "end": 5, "element_type": "ime", "name": "z", "parent": "", "source": "m"}], {})
check("no sequence: unchanged, and says so", _rows3[0]["start"] == 1 and "no sequence given" in _rows3[0]["source"])


if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL CONJSCAN IMPORT TESTS PASSED")
