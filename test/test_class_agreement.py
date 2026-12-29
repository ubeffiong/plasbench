#!/usr/bin/env python3
"""class_agreement.py: a merged record is typed as two plasmids, a split record loses its marker, an unmatched plasmid is left out, not matched to nothing."""
import csv
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "class_agreement.py")
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


rng = random.Random(5)
dna = lambda n: "".join(rng.choice("ACGT") for _ in range(n))
pA, pB, pC, pD = dna(3000), dna(3000), dna(3000), dna(3000)


def fasta(path, records):
    with open(path, "w") as f:
        for n, s in records:
            f.write(f">{n}\n{s}\n")


def run(tmp, preds, extra=()):
    out = os.path.join(tmp, "o.tsv")
    args = [sys.executable, SCRIPT, "--truth", os.path.join(tmp, "truth.fa"), "--features", os.path.join(tmp, "feat.tsv"), "--out", out, "--min-plasmids", "3"]
    for tool, recs in preds.items():
        path = os.path.join(tmp, tool + ".fa")
        fasta(path, recs)
        args += ["--pred", f"{tool}={path}"]
    r = subprocess.run(args + list(extra), capture_output=True, text=True, cwd=os.path.join(ROOT, "python"))
    assert r.returncode == 0, r.stderr
    return {(x["tool"], x["kind"]): x for x in csv.DictReader(open(out), delimiter="\t")}


with tempfile.TemporaryDirectory() as tmp:
    fasta(os.path.join(tmp, "truth.fa"), [("pA", pA), ("pB", pB), ("pC", pC), ("pD", pD)])
    with open(os.path.join(tmp, "feat.tsv"), "w") as f:
        f.write("sequence_id\tstart\tend\tfeature_type\tlabel\n")
        f.write("pA\t100\t400\treplicon\tIncF\npB\t100\t400\treplicon\tIncX\n")
        f.write("pC\t100\t400\treplicon\tIncF\npC\t2000\t2300\treplicon\tColE\n")   # two labels on one plasmid
        f.write("pA\t500\t800\tmobility\tMOBF\n")
        f.write("pD\t10\t20\treplicon\tTooShort\n")                                # shorter than k: skipped
    perfect = [("r1", pA), ("r2", pB), ("r3", pC), ("r4", pD)]
    merged = [("m1", pA + pB), ("r3", pC), ("r4", pD)]
    split_c = [("r1", pA), ("r2", pB), ("c1", pC[:2200]), ("c2", pC[2200:]), ("r4", pD)]
    gone = [("r1", pA), ("r2", pB)]
    out = run(tmp, {"perfect": perfect, "merged": merged, "split": split_c, "gone": gone})
    rep = lambda t: out[(t, "replicon")]
    check("a faithful reconstruction agrees exactly", rep("perfect")["exact_agreement"] == "1.0000" and rep("perfect")["foreign_label_share"] == "0.0000" and rep("perfect")["matched"] == "3", rep("perfect"))
    check("only plasmids with a feature of the kind are labelled (the too-short one is skipped and counted)", rep("perfect")["labelled_plasmids"] == "3" and rep("perfect")["skipped_features"] == "1", rep("perfect"))
    check("a merged record is typed as both plasmids: foreign labels, inexact", rep("merged")["foreign_label_share"] == "0.6667" and rep("merged")["exact_agreement"] == "0.3333", rep("merged"))
    check("the merge costs label precision, not recall", rep("merged")["mean_label_recall"] == "1.0000" and float(rep("merged")["mean_label_precision"]) < 1.0, rep("merged"))
    check("a split record that loses a marker has recall below 1 (pC keeps IncF but loses most of ColE: recall 0.5)",
          rep("split")["matched"] == "3" and abs(float(rep("split")["mean_label_recall"]) - (1 + 1 + 0.5) / 3) < 1e-3 and rep("split")["foreign_label_share"] == "0.0000", rep("split"))
    check("a split into two halves that each hold under half of the plasmid leaves it unmatched, not half-typed", run(tmp, {"halves": [("r1", pA), ("r2", pB), ("h1", pC[:1500]), ("h2", pC[1500:])]})[("halves", "replicon")]["unmatched"] == "1")
    check("a plasmid with no matching record is unmatched and out of the agreement", rep("gone")["unmatched"] == "1" and rep("gone")["matched"] == "2" and rep("gone")["exact_agreement"] == "1.0000", rep("gone"))
    check("the mobility kind is its own row with its own plasmids", out[("perfect", "mobility")]["labelled_plasmids"] == "1" and out[("perfect", "mobility")]["exact_agreement"] == "1.0000", out[("perfect", "mobility")])
    check("under the minimum the row says so", out[("perfect", "mobility")]["status"] == "too_few" and rep("perfect")["status"] == "exploratory", (out[("perfect", "mobility")]["status"], rep("perfect")["status"]))
    out = run(tmp, {"perfect": perfect}, ("--kinds", "amr"))
    check("a kind with no features is no_labels, not a perfect score", out[("perfect", "amr")]["status"] == "no_labels" and out[("perfect", "amr")]["exact_agreement"] == "", out[("perfect", "amr")])

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL CLASS AGREEMENT TESTS PASSED")
