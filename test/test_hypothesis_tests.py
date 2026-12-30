#!/usr/bin/env python3
"""H8 to H10: each is judged from its own evidence, never below the cluster minimum, and reversed evidence reverses the outcome."""
import csv
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "python", "hypothesis_tests.py")
rnd = random.Random(5)
dna = lambda n: "".join(rnd.choice("ACGT") for _ in range(n))

def write(path, text):
    open(path, "w", newline="").write(text)

def run(d, *extra):
    out = os.path.join(d, "out.tsv")
    r = subprocess.run([sys.executable, TOOL, "--out", out, "--hypotheses", os.path.join(d, "hyp.tsv"), "--capabilities", os.path.join(d, "caps.tsv")] + list(extra), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = list(csv.DictReader(open(out), delimiter="\t"))
    return {x["hypothesis"]: x for x in rows}

HYP = ("id\tvariant\tcriterion\tthreshold\tstatement\tregistration_status\n"
       "H1\twithout_failure_accounting\torder_changes\t0.8\tskipped by this evaluator\tconfirmed\n"
       "H8\thypothesis_tests\tmerge_rate_higher_with_shared_is\t0\ts8\tproposed\n"
       "H9\thypothesis_tests\tml_slope_more_negative\t0.1\ts9\tproposed\n"
       "H10\thypothesis_tests\tbinners_degrade_more\t0.1\ts10\tproposed\n")
CAPS = ("tool\tmethod_class\nmerger\tbinning\nclean\tbinning\ntA\tml_classification\ntB\tml_classification\ntC\tml_classification\n"
        "oA\tclassification\noB\tclassification\noC\tclassification\nbA\tbinning\nbB\tbinning\nbC\tbinning\n")

with tempfile.TemporaryDirectory() as d:
    p = lambda n: os.path.join(d, n)
    write(p("hyp.tsv"), HYP)
    write(p("caps.tsv"), CAPS)
    # H8: twelve studies of two isolates; in one isolate of each study the two plasmids share IS26, in the other they do not.
    truth, feats, sheet = {}, [], ["sample_id\tsource_study\n"]
    merger, merger_rev, clean = {}, {}, {}
    for g in range(12):
        for half in (0, 1):
            s = f"g{g}h{half}"
            a, b = dna(500), dna(500)
            truth[f"{s}/a"], truth[f"{s}/b"] = a, b
            feats.append(f"{s}/a\t1\t100\tinsertion_sequence\tIS26\n")
            if half == 0:
                feats.append(f"{s}/b\t1\t100\tinsertion_sequence\tIS26\n")
            for rec, merge in ((merger, half == 0), (merger_rev, half == 1)):
                if merge:
                    rec[f"{s}/r1"] = a + b
                else:
                    rec[f"{s}/r1"], rec[f"{s}/r2"] = a, b
            clean[f"{s}/r1"], clean[f"{s}/r2"] = a, b
            sheet.append(f"{s}\tstudy{g}\n")
    fa = lambda path, recs: write(path, "".join(f">{k}\n{v}\n" for k, v in recs.items()))
    fa(p("truth.fa"), truth); fa(p("merger.fa"), merger); fa(p("rev.fa"), merger_rev); fa(p("clean.fa"), clean)
    write(p("features.tsv"), "sequence_id\tstart\tend\tfeature_type\tlabel\n" + "".join(feats))
    write(p("sheet.tsv"), "".join(sheet))
    common = ["--truth", p("truth.fa"), "--features", p("features.tsv"), "--sample-sheet", p("sheet.tsv")]
    t = run(d, *common, "--min-clusters", "5", "--pred", f"merger={p('merger.fa')}", "--pred", f"clean={p('clean.fa')}")
    assert t["H8"]["outcome"] == "supported" and t["H8"]["n_clusters"] == "12" and "H1" not in t, t["H8"]
    t = run(d, *common, "--min-clusters", "5", "--pred", f"merger={p('rev.fa')}", "--pred", f"clean={p('clean.fa')}")
    assert t["H8"]["outcome"] == "not_supported", t["H8"]  # merging the plasmids WITHOUT a shared IS reverses it
    t = run(d, *common, "--min-clusters", "20", "--pred", f"merger={p('merger.fa')}")
    assert t["H8"]["outcome"] == "not_assessable" and "needs 20" in t["H8"]["observed"], t["H8"]
    # H9
    def slopes(ml, other):
        rows = [("tA", ml[0]), ("tB", ml[1]), ("tC", ml[2]), ("oA", other[0]), ("oB", other[1]), ("oC", other[2])]
        write(p("slopes.tsv"), "tool\tplasmids\tslope_recovered_per_distance\tstatus\n" + "".join(f"{t}\t30\t{v}\tok\n" for t, v in rows))
    slopes((-0.8, -0.9, -0.7), (-0.1, -0.2, -0.15))
    assert run(d, "--slopes", p("slopes.tsv"))["H9"]["outcome"] == "supported"
    slopes((-0.1, -0.2, -0.15), (-0.8, -0.9, -0.7))
    assert run(d, "--slopes", p("slopes.tsv"))["H9"]["outcome"] == "not_supported"
    write(p("slopes.tsv"), "tool\tplasmids\tslope_recovered_per_distance\tstatus\ntA\t30\t-0.5\tok\noA\t30\t-0.1\tok\n")
    assert run(d, "--slopes", p("slopes.tsv"))["H9"]["outcome"] == "not_assessable"
    # H10
    def stress(binner, classifier, genomes=25):
        head = "row_type\tanalysis_track\ttool\tknob\tvalue\tgenomes\trelative_to_baseline\n"
        rows = ""
        for t in ("bA", "bB", "bC"):
            rows += "".join(f"point\tshort_read\t{t}\tmixed_strain\t{v}\t{genomes}\t{binner if v == 0.01 else 0.95}\n" for v in (0.01, 0.05))
        for t in ("oA", "oB", "oC"):
            rows += "".join(f"point\tshort_read\t{t}\tmixed_strain\t{v}\t{genomes}\t{classifier if v == 0.01 else 0.97}\n" for v in (0.01, 0.05))
        write(p("stress.tsv"), head + rows)
    stress(0.4, 0.9)
    assert run(d, "--stress", p("stress.tsv"), "--min-clusters", "20")["H10"]["outcome"] == "supported"
    stress(0.9, 0.4)
    assert run(d, "--stress", p("stress.tsv"))["H10"]["outcome"] == "not_supported"
    stress(0.4, 0.9, genomes=6)
    assert run(d, "--stress", p("stress.tsv"))["H10"]["outcome"] == "not_assessable"
    # Without evidence every hypothesis is not assessable, never silently dropped.
    t = run(d)
    assert [t[h]["outcome"] for h in ("H8", "H9", "H10")] == ["not_assessable"] * 3
# The real file carries the three hypotheses as confirmed by the owner (2026-12-29), never as registered before a deposit exists.
rows = list(csv.DictReader((l for l in open(os.path.join(ROOT, "config", "research_hypotheses.tsv")) if not l.startswith("#")), delimiter="\t"))
real = {r["id"]: r for r in rows}
assert all(real[h]["variant"] == "hypothesis_tests" and real[h]["registration_status"] == "confirmed" for h in ("H8", "H9", "H10")), real
print("ALL HYPOTHESIS TESTS PASSED")
