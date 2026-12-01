#!/usr/bin/env python3
"""python/score_bins.py against an independently written oracle (test/oracle_binning.py), on the edge cases the 2026 critique raises, plus
metamorphic properties. Agreement is evidence for a reviewer; it is not the independent review (config/metric_audit.tsv stays as it is).

Plain script; standard library only.
"""
import csv
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "test"))
sys.path.insert(0, str(ROOT / "python"))
import metric_cards  # noqa: E402
from oracle_binning import length_weighted  # noqa: E402

ok = True


def check(label, condition, detail=""):
    global ok
    ok &= bool(condition)
    print(f"  {'PASS' if condition else 'FAIL'}: {label}" + (f"  {detail}" if detail and not condition else ""))


def score(folder, contigs, plasmids, chromosomes):
    """contigs: [(contig, bin or None, replicon or None, start, end)]. Runs the real scorer; returns its summary row and the oracle's answer."""
    folder.mkdir()
    truth = "".join(f"{n}\tPLASMID\t{length}\n" for n, length in plasmids.items()) + "".join(f"{n}\tCHROMOSOME\t{length}\n" for n, length in chromosomes.items())
    (folder / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\n" + truth, encoding="utf-8")
    binned = [c for c in contigs if c[1] is not None]
    (folder / "bins.tsv").write_text("bin_id\tsequence_id\n" + "".join(f"{b}\t{name}\n" for name, b in sorted({(c[0], c[1]) for c in binned})), encoding="utf-8")
    rows = []
    for name, _bin, replicon, start, end in contigs:
        if replicon is None:
            continue
        length, target = end - start, plasmids.get(replicon, chromosomes.get(replicon))
        rows.append(f"{name}\t{length}\t0\t{length}\t+\t{replicon}\t{target}\t{start}\t{end}\t{length}\t{length}\t60\ttp:A:P\n")
    (folder / "pred.paf").write_text("".join(rows), encoding="utf-8")
    done = subprocess.run([sys.executable, str(ROOT / "python" / "score_bins.py"), "--truth", str(folder / "truth.tsv"), "--paf", str(folder / "pred.paf"),
                           "--bins", str(folder / "bins.tsv"), "--out", str(folder / "matches.tsv"), "--summary", str(folder / "summary.tsv")],
                          capture_output=True, text=True)
    if done.returncode:
        return None, done.stderr
    with open(folder / "summary.tsv", newline="", encoding="utf-8") as handle:
        summary = next(csv.DictReader(handle, delimiter="\t"))
    bins = {c[1] for c in binned}
    alignments = [(c[1], c[2], c[3], c[4]) for c in binned if c[2] is not None]
    return summary, length_weighted(bins, alignments, plasmids, chromosomes)


def values(summary):
    return {k: (None if summary[f"lw_bin_{k}"] == "" else float(summary[f"lw_bin_{k}"])) for k in ("precision", "recall", "f1")}


def agrees(summary, expected):
    got = values(summary)
    return all((got[k] is None) == (expected[k] is None) and (got[k] is None or abs(got[k] - expected[k]) < 6e-5) for k in got), (got, expected)


P, C = {"pA": 1000, "pB": 100}, {"chr": 5000}
CASES = {
    "exact": [("a", "1", "pA", 0, 1000), ("b", "2", "pB", 0, 100)],
    "labels permuted": [("a", "2", "pA", 0, 1000), ("b", "1", "pB", 0, 100)],
    "length imbalance, small plasmid missed": [("a", "1", "pA", 0, 1000)],
    "length imbalance, large plasmid missed": [("b", "1", "pB", 0, 100)],
    "everything merged": [("a", "1", "pA", 0, 1000), ("b", "1", "pB", 0, 100)],
    "one plasmid split": [("a", "1", "pA", 0, 500), ("b", "2", "pA", 500, 1000), ("c", "3", "pB", 0, 100)],
    "large chromosome in a bin": [("a", "1", "pA", 0, 1000), ("c", "1", "chr", 0, 5000)],
    "chromosome left unbinned": [("a", "1", "pA", 0, 1000), ("c", None, "chr", 0, 5000)],
    "repeat expansion within a bin": [("a", "1", "pA", 0, 600), ("r1", "1", "pA", 0, 600), ("r2", "1", "pA", 0, 600)],
    "same region in two bins": [("a", "1", "pA", 0, 600), ("r", "2", "pA", 0, 600)],
    "unassigned contig": [("a", "1", "pA", 0, 400), ("u", None, "pA", 400, 1000)],
    "contig aligning nowhere": [("a", "1", "pA", 0, 1000), ("x", "2", None, 0, 0)],
    "only chromosome binned": [("c", "1", "chr", 0, 800)],
    "no bins at all": [],
}

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    results = {}
    print("edge cases: scorer against oracle")
    for number, (name, contigs) in enumerate(CASES.items()):
        summary, expected = score(t / f"case{number}", contigs, P, C)
        if summary is None:
            check(f"{name}: the scorer runs", False, expected[-300:])
            continue
        results[name] = values(summary)
        good, detail = agrees(summary, expected)
        check(name, good, detail)
    print("no true plasmid")
    for number, contigs in enumerate(([("c", "1", "chr", 0, 800)], [])):
        summary, expected = score(t / f"zero{number}", contigs, {}, C)
        good, detail = agrees(summary, expected) if summary else (False, expected)
        check(f"recall and F1 are undefined, never perfect ({'chromosome binned' if contigs else 'nothing predicted'})", good and values(summary)["f1"] is None, detail)
    print("random cases")
    rng = random.Random(20261201)
    disagreements = []
    for number in range(40):
        plasmids = {f"p{i}": rng.randint(50, 400) for i in range(rng.randint(1, 3))}
        contigs = []
        for index in range(rng.randint(1, 6)):
            replicon = rng.choice(list(plasmids) + ["chr"])
            size = plasmids.get(replicon, 600)
            start = rng.randint(0, size - 20)
            contigs.append((f"c{index}", rng.choice(["1", "2", "3", None]), replicon, start, rng.randint(start + 10, size)))
        summary, expected = score(t / f"random{number}", contigs, plasmids, {"chr": 600})
        good, detail = agrees(summary, expected) if summary else (False, expected)
        if not good:
            disagreements.append((number, contigs, detail))
    check("40 random cases agree", not disagreements, disagreements[:2])
    print("metamorphic properties")
    check("relabelling bins changes nothing", results["exact"] == results["labels permuted"])
    check("weighting is by length: missing the small plasmid costs less recall than missing the large one",
          results["length imbalance, small plasmid missed"]["recall"] > results["length imbalance, large plasmid missed"]["recall"])
    check("binned chromosome never improves the score", results["large chromosome in a bin"]["f1"] < results["length imbalance, small plasmid missed"]["f1"])
    check("chromosome left out of every bin changes nothing", results["chromosome left unbinned"] == results["length imbalance, small plasmid missed"])
    check("duplicate contigs inside one bin are counted once", results["repeat expansion within a bin"]["recall"] <= 600 / 1100 + 1e-4)
    check("an empty prediction is not perfect", results["no bins at all"]["recall"] == 0.0 and results["no bins at all"]["f1"] == 0.0)

print("metric cards")
cards = metric_cards.load()
audit = metric_cards.audit_ids()
check("every audited binning metric has a card", set(cards) == audit, set(cards) ^ audit)
check("docs/METRIC_CARDS.md is current (python python/metric_cards.py --write-doc)",
      metric_cards.DOC.is_file() and metric_cards.DOC.read_text(encoding="utf-8").replace("\r\n", "\n") == metric_cards.render())
print()
if not ok:
    print("METRIC ORACLE TESTS FAILED")
    sys.exit(1)
print("ALL METRIC ORACLE TESTS PASSED")
