#!/usr/bin/env python3
"""PB-002: the query-coverage filter counts all of a record's alignments to one reference sequence together.

A circular plasmid that the assembly starts elsewhere than the reference is mapped in two pieces; the smaller one is under
min_alignment_query_coverage on its own and used to be dropped, so a perfect prediction lost recall."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import repeat_resolution  # noqa: E402
import score_bins  # noqa: E402
import score_plasmids as sp  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


def paf(path, rows):
    """rows: (query, qlen, qstart, qend, target, tlen, tstart, tend[, identity[, tag]])"""
    lines = []
    for row in rows:
        q, qlen, qs, qe, t, tlen, ts, te = row[:8]
        identity = row[8] if len(row) > 8 else 1.0
        tag = row[9] if len(row) > 9 else "tp:A:P"
        lines.append("\t".join(map(str, (q, qlen, qs, qe, "+", t, tlen, ts, te, int((qe - qs) * identity), qe - qs, 60, tag))))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


FILTERS = {"min_length": 200, "min_identity": 0.90, "min_mapq": 20, "min_query_coverage": 0.20}
TRUTH = {"p1": ("PLASMID", 10000), "p2": ("PLASMID", 10000), "chr": ("CHROMOSOME", 100000)}
ROTATED = [("r", 10000, 0, 8100, "p1", 10000, 1900, 10000), ("r", 10000, 8100, 10000, "p1", 10000, 0, 1900)]

with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)

    def covered_bp(rows, target="p1"):
        lengths = {r[0]: r[1] for r in rows}
        result = sp.parse_paf_intervals(paf(folder / "s.paf", rows), TRUTH, lengths, **FILTERS)
        return sp.merge_intervals(result[0].get(target, []))[1], result

    bp, result = covered_bp(ROTATED)
    check("a rotated circular plasmid is recovered whole", bp == 10000, bp)
    check("both of its alignments are counted as retained", result[4]["alignment_retained"] == 2 and result[4]["filtered_alignment_count"] == 0, result[4])
    check("none of its bases is called unmapped", result[1] == 0, result[1])

    two = [("r", 10000, 0, 1500, "p1", 10000, 0, 1500), ("r", 10000, 5000, 6500, "p1", 10000, 5000, 6500)]
    check("two 15% pieces on one sequence are kept together", covered_bp(two)[0] == 3000, covered_bp(two)[0])
    check("one 15% piece alone is still dropped", covered_bp(two[:1])[0] == 0)
    same = [two[0], two[0][:6] + (5000, 6500)]
    check("the same query bases twice are counted once", covered_bp(same)[0] == 0, covered_bp(same)[0])
    apart = [two[0], ("r", 10000, 5000, 6500, "p2", 10000, 0, 1500)]
    check("pieces on different sequences are not added up", covered_bp(apart)[0] == 0 and covered_bp(apart, "p2")[0] == 0)
    weak = [two[0], two[1] + (0.5,)]
    check("a piece that fails the identity filter does not count towards coverage", covered_bp(weak)[0] == 0, covered_bp(weak)[0])
    secondary = [two[0], two[1] + (1.0, "tp:A:S")]
    check("a secondary row does not count towards coverage", covered_bp(secondary)[0] == 0, covered_bp(secondary)[0])

    rotated_paf = paf(folder / "r.paf", ROTATED)
    plasmid_iv = score_bins.collect_bin_intervals(rotated_paf, {"r": "bin1"}, {"p1": 10000, "p2": 10000}, {"chr": 100000}, **FILTERS)[0]
    check("the binning scorer keeps both pieces", sp.merge_intervals(plasmid_iv.get(("bin1", "p1"), []))[1] == 10000, dict(plasmid_iv))

    mixed = ROTATED + [("r", 10000, 0, 1500, "chr", 100000, 0, 1500), ("r", 10000, 8500, 10000, "chr", 100000, 5000, 6500)]
    mixed_paf = paf(folder / "m.paf", mixed)
    bases = sp.ambiguous_query_bp(mixed_paf, TRUTH, {"r": 10000}, 200, 0.90, 20, 0.20)
    check("the ambiguity measure applies the same rule", bases == 3000, bases)
    by_bin = score_bins.bin_ambiguity(mixed_paf, {"r": "bin1"}, {"p1": 10000}, {"chr": 100000}, 200, 0.90, 20, 0.20)
    check("so does the per-bin ambiguity", by_bin.get("bin1") == 3000, dict(by_bin))

    result = repeat_resolution.resolve(rotated_paf, rotated_paf, TRUTH, {"r": 10000}, {"p1": [("r", 0, 10000)]}, **FILTERS)
    check("repeat resolution sees no left-over bases", result is not None and sum(result["counts"].values()) == 0, result and result["counts"])

    truth = folder / "truth.tsv"
    truth.write_text("sequence_id\tmolecule_type\tlength\np1\tPLASMID\t10000\n", encoding="utf-8")
    windows = paf(folder / "w.paf", [("p1__PBWIN__0_10000", 10000, 0, 1500, "p1", 10000, 0, 1500),
                                     ("p1__PBWIN__0_10000", 10000, 5000, 6500, "p1", 10000, 5000, 6500)])
    import scorable_truth  # noqa: E402
    windows = Path(windows)
    windows.write_text(windows.read_text(encoding="utf-8").replace("__PBWIN__", scorable_truth.SEPARATOR), encoding="utf-8")
    out = folder / "scorable.tsv"
    done = subprocess.run([sys.executable, str(ROOT / "python" / "scorable_truth.py"), "intervals", "--truth", str(truth), "--paf", str(windows),
                           "--out", str(out), "--min-alignment-length", "200", "--min-alignment-identity", "0.9",
                           "--min-alignment-mapq", "20", "--min-alignment-query-coverage", "0.2"], capture_output=True, text=True)
    body = out.read_text(encoding="utf-8") if out.is_file() else done.stderr
    check("scorable truth applies the same rule", done.returncode == 0 and "p1\t0\t1500" in body and "p1\t5000\t6500" in body, body)

sys.exit(1 if failures else 0)
