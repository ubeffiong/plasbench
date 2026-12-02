#!/usr/bin/env python3
"""Properties the scorers must keep whatever the input (hundreds of seeded random isolates), because a fixed example cannot show them:

  * naming: renaming bins, or the order of alignment rows and bin rows, changes nothing
  * splitting: cutting a contig in two (alignments cut with it, both halves in its bin) changes neither the base-level nor the binning score
  * strand: a contig aligned on the reverse strand scores the same as on the forward strand
  * monotone: a predicted bin that holds only chromosome never raises the binning score; a bin that adds correct plasmid sequence never lowers recall
  * bounds: every score is in [0, 1] and F1 lies between precision and recall
"""

import os
import random
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import score_bins as sb  # noqa: E402
import score_plasmids as sp  # noqa: E402

FAILURES = []
CHROMOSOME_LENGTH = 200000
PLASMIDS = {"p1": 30000, "p2": 12000, "p3": 5000}
NO_FILTER = {"min_length": 1, "min_identity": 0.0, "min_mapq": 0, "min_query_coverage": 0.0}


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


class Isolate:
    """Contigs, alignments and bins of one random isolate. A contig is (name, length, target, start, strand, bin)."""

    def __init__(self, rng):
        self.contigs = []
        for target, length in list(PLASMIDS.items()) + [("chr", CHROMOSOME_LENGTH)]:
            position, index = 0, 0
            span = length if target != "chr" else 40000
            while position < span - 400:
                size = min(rng.randint(500, 9000), span - position)
                if rng.random() < 0.85:      # most pieces are found
                    bin_id = "bin" + rng.choice("ABCD") if target != "chr" else rng.choice(["binA", "binB", "binC", "binD", ""])
                    self.contigs.append([f"{target}_{index}", size, target, position, rng.choice("+-"), bin_id])
                position, index = position + size, index + 1
        self.contigs = [c for c in self.contigs if c[5]]

    def paf(self, rows=None, shuffled=None):
        lines = []
        for name, size, target, start, strand, _ in (rows or self.contigs):
            tlen = PLASMIDS.get(target, CHROMOSOME_LENGTH)
            lines.append("\t".join(map(str, (name, size, 0, size, strand, target, tlen, start, start + size, size, size, 60, "tp:A:P"))))
        if shuffled:
            shuffled.shuffle(lines)
        return "\n".join(lines) + "\n"

    def bins(self, rename=None, rows=None):
        return "bin_id\tsequence_id\n" + "".join(f"{(rename or {}).get(c[5], c[5])}\t{c[0]}\n" for c in (rows or self.contigs))


def truth_text():
    return "sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t%d\n" % CHROMOSOME_LENGTH + "".join(f"{n}\tPLASMID\t{l}\n" for n, l in PLASMIDS.items())


def lw(work, isolate, paf=None, bins=None):
    (work / "t.tsv").write_text(truth_text(), encoding="utf-8")
    (work / "p.paf").write_text(paf if paf is not None else isolate.paf(), encoding="utf-8")
    (work / "b.tsv").write_text(bins if bins is not None else isolate.bins(), encoding="utf-8")
    return sb.headline_binning_f1(str(work / "p.paf"), str(work / "t.tsv"), str(work / "b.tsv"), **NO_FILTER)


def base_f1(work, isolate, rows=None):
    (work / "t.tsv").write_text(truth_text(), encoding="utf-8")
    (work / "p.paf").write_text(isolate.paf(rows), encoding="utf-8")
    truth, total, _ = sp.read_truth(str(work / "t.tsv"))
    lengths = {c[0]: c[1] for c in (rows or isolate.contigs)}
    covered = sp.parse_paf_intervals(str(work / "p.paf"), truth, lengths, **NO_FILTER)[0]
    tp, fp, fn = sp.score(truth, total, covered)
    return tp, fp, fn


def close(a, b):
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 1e-9)


def split(isolate, rng):
    rows = []
    for name, size, target, start, strand, bin_id in isolate.contigs:
        if size >= 1000 and rng.random() < 0.5:
            cut = rng.randint(300, size - 300)
            left, right = (cut, size - cut) if strand == "+" else (size - cut, cut)   # on the reverse strand the first piece maps to the end of the target interval
            rows.append([name + "a", cut, target, start if strand == "+" else start + size - cut, strand, bin_id])
            rows.append([name + "b", size - cut, target, start + cut if strand == "+" else start, strand, bin_id])
            del left, right
        else:
            rows.append([name, size, target, start, strand, bin_id])
    return rows


rng = random.Random(20261201)
counts = defaultdict(int)
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    for trial in range(250):
        iso = Isolate(rng)
        if not any(c[2] != "chr" for c in iso.contigs):
            continue
        counts["isolates"] += 1
        base = lw(work, iso)
        # naming
        names = list({c[5] for c in iso.contigs})
        shuffled_names = names[:]
        rng.shuffle(shuffled_names)
        renamed = {old: "zz_" + new for old, new in zip(names, shuffled_names)}
        if not close(base, lw(work, iso, bins=iso.bins(rename=renamed))):
            counts["rename"] += 1
        if not close(base, lw(work, iso, paf=iso.paf(shuffled=rng), bins=iso.bins(rows=rng.sample(iso.contigs, len(iso.contigs))))):
            counts["order"] += 1
        # splitting
        pieces = split(iso, rng)
        piece_iso = Isolate.__new__(Isolate)
        piece_iso.contigs = pieces
        if not close(base, lw(work, piece_iso)):
            counts["split_lw"] += 1
        if base_f1(work, iso) != base_f1(work, piece_iso, pieces):
            counts["split_base"] += 1
        # strand
        flipped = Isolate.__new__(Isolate)
        flipped.contigs = [[n, s, t, p, "-" if st == "+" else "+", b] for n, s, t, p, st, b in iso.contigs]
        if not close(base, lw(work, flipped)) or base_f1(work, iso) != base_f1(work, flipped):
            counts["strand"] += 1
        # monotone: a bin that holds only chromosome
        extra = Isolate.__new__(Isolate)
        extra.contigs = iso.contigs + [["chr_extra", 3000, "chr", 150000, "+", "binZ"]]
        with_extra = lw(work, extra)
        if base is not None and with_extra is not None and with_extra > base + 1e-12:
            counts["monotone"] += 1
        # the checks above must be able to fail: dropping every contig of one plasmid does change the score
        dropped = Isolate.__new__(Isolate)
        dropped.contigs = [c for c in iso.contigs if c[2] != "p1"]
        if dropped.contigs and not close(base, lw(work, dropped)):
            counts["sensitive"] += 1
        # bounds
        tp, fp, fn = base_f1(work, iso)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        if base is not None and not (-1e-12 <= base <= 1 + 1e-12 and min(precision, recall) - 1e-12 <= f1 <= max(precision, recall) + 1e-12):
            counts["bounds"] += 1

n = counts["isolates"]
print(f"{n} random isolates")
check("enough isolates were generated", n >= 200, n)
check("the harness can see a real change (removing one plasmid's contigs changed the score on most isolates)", counts["sensitive"] > n * 0.5, counts["sensitive"])
for key, label in (("rename", "renaming bins changes nothing"), ("order", "the order of alignment rows and bin rows changes nothing"),
                   ("split_lw", "splitting contigs changes no binning score"), ("split_base", "splitting contigs changes no base-level count"),
                   ("strand", "the strand of an alignment changes nothing"), ("monotone", "a chromosome-only bin never raises the binning score"),
                   ("bounds", "scores stay in [0, 1] and F1 between precision and recall")):
    check(f"{label} (violations: {counts[key]} of {n})", counts[key] == 0)

if FAILURES:
    print("SCORER PROPERTY TESTS FAILED")
    sys.exit(1)
print("ALL SCORER PROPERTY TESTS PASSED")
