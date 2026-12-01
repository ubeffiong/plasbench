#!/usr/bin/env python3
"""Validate the scorers on simulated truth with a real aligner: known repeats, merges, splits, chimeras and foreign sequence.

Every expectation follows from how the genome is built. The registered metrics are asserted AS THEY ARE, including their
blind spots, so a change in behaviour is noticed; the resolved columns (python/repeat_resolution.py) must close each one.
Needs minimap2 (prints SKIP without it).
"""

import csv
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []
OBSERVED = []
TABLE = ROOT / "docs" / "validation" / "simulated_truth.tsv"
TABLE_COLUMNS = ["case", "precision", "recall", "f1", "lw_bin_f1", "bin_f1", "cprr_plasmids", "cprr_correct_without_identity",
                 "f1_resolved_lower", "f1_resolved_upper", "f1_resolved_strict", "lw_bin_f1_resolved_lower", "lw_bin_f1_resolved_upper",
                 "lw_bin_f1_resolved_strict", "multimap_chromosome_bp", "multimap_plasmid_bp", "multimap_mixed_bp", "noalignment_pred_bp"]
if not shutil.which("minimap2"):
    print("SKIP: minimap2 is not on PATH")
    sys.exit(0)

rng = random.Random(1)


def sequence(n):
    return "".join(rng.choice("ACGT") for _ in range(n))


IS = sequence(2000)                                   # on the chromosome four times and on p1 once
chromosome_parts = [sequence(60000) for _ in range(5)]
CHR_IS = sequence(3000)                               # on both chromosomes only
CHR1 = IS.join(chromosome_parts) + CHR_IS + sequence(5000)
CHR2 = sequence(30000) + CHR_IS + sequence(30000)
P1_A, P1_B = sequence(30000), sequence(30000)
P1, P2 = P1_A + IS + P1_B, sequence(20000)
REFERENCE = {"chr1": CHR1, "chr2": CHR2, "p1": P1, "p2": P2}
FILTERS = ["--min-alignment-length", "200", "--min-alignment-identity", "0.90", "--min-alignment-mapq", "20",
           "--min-alignment-query-coverage", "0.20"]


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def fasta(path, records):
    path.write_bytes(("".join(f">{name}\n{seq}\n" for name, seq in records.items())).encode("utf-8"))


def last_row(path):
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))[-1]


def call(command, output=None):
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{command}\n{done.stderr}")
    if output:
        output.write_bytes((done.stdout).encode("utf-8"))


def score(work, name, records, bins):
    folder = work / name
    folder.mkdir()
    fasta(folder / "pred.fasta", records)
    (folder / "bins.tsv").write_bytes(("bin_id\tsequence_id\n" + "".join(f"{b}\t{s}\n" for s, b in bins.items())).encode("utf-8"))
    reference, pred = str(work / "ref.fna"), str(folder / "pred.fasta")
    call(["minimap2", "--secondary=no", "-c", "-x", "asm5", reference, pred], folder / "p.paf")
    call(["minimap2", "-c", "--secondary=yes", "-N", "50", "-x", "asm5", reference, pred], folder / "all.paf")
    common = ["--truth", str(work / "truth.tsv"), "--paf", str(folder / "p.paf"), "--pred-fasta", pred,
              "--ambiguity-paf", str(folder / "all.paf")]
    call([sys.executable, str(ROOT / "python" / "score_plasmids.py"), *common, "--sample", name, "--tool", "probe",
          "--out", str(folder / "scores.tsv"), *FILTERS])
    call([sys.executable, str(ROOT / "python" / "score_bins.py"), *common, "--bins", str(folder / "bins.tsv"),
          "--out", str(folder / "matches.tsv"), "--summary", str(folder / "summary.tsv"), *FILTERS])
    result = {**last_row(folder / "scores.tsv"), **last_row(folder / "summary.tsv")}
    OBSERVED.append({**{c: result.get(c, "") for c in TABLE_COLUMNS}, "case": name})
    return result


def near(row, column, value, tolerance=0.01):
    return row.get(column, "") != "" and abs(float(row[column]) - value) <= tolerance


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    fasta(work / "ref.fna", REFERENCE)
    (work / "truth.tsv").write_bytes(("sequence_id\tmolecule_type\tlength\n" + "".join(
        f"{n}\t{'CHROMOSOME' if n.startswith('chr') else 'PLASMID'}\t{len(s)}\n" for n, s in REFERENCE.items())).encode("utf-8"))

    print("ideal plasmids")
    r = score(work, "ideal", {"x": P1, "y": P2}, {"x": "bx", "y": "by"})
    check("registered and resolved values are all 1", all(near(r, c, 1) for c in
          ("f1", "lw_bin_f1", "f1_resolved_lower", "f1_resolved_upper", "f1_resolved_strict", "lw_bin_f1_resolved_lower", "lw_bin_f1_resolved_strict")), r)

    print("a shared repeat emitted as its own contig (correct short-read output)")
    r = score(work, "shared", {"a": P1_A, "i": IS, "b": P1_B, "c": P2}, {"a": "bx", "i": "bx", "b": "bx", "c": "by"})
    check("the registered score gives no recall for it", near(r, "recall", 80000 / 82000, 0.002), r["recall"])
    check("it is counted as a mixed multi-mapper", near(r, "multimap_mixed_bp", 2000, 50), r["multimap_mixed_bp"])
    check("the bounds bracket the truth", float(r["f1_resolved_lower"]) < float(r["f1"]) < float(r["f1_resolved_upper"]) and near(r, "f1_resolved_upper", 1, 0.002), r)
    check("binning bounds bracket it too", float(r["lw_bin_f1_resolved_lower"]) <= float(r["lw_bin_f1"]) <= float(r["lw_bin_f1_resolved_upper"]), r)

    print("a chromosome-only repeat called plasmid")
    r = score(work, "chromrepeat", {"x": P1, "y": P2, "j": CHR_IS}, {"x": "bx", "y": "by", "j": "bz"})
    check("the registered score does not charge it (the blind spot)", near(r, "precision", 1, 0.0001) and r["FP_bp"] == "0", r)
    check("it is counted as chromosome-only", near(r, "multimap_chromosome_bp", 3000, 50), r["multimap_chromosome_bp"])
    check("both bounds charge it", near(r, "f1_resolved_upper", 2 * 82 / (2 * 82 + 3), 0.002) and float(r["f1_resolved_upper"]) < 1, r)
    check("the binning bounds charge it", float(r["lw_bin_f1_resolved_upper"]) < 1, r)

    print("a chromosomal copy of a shared repeat called plasmid")
    r = score(work, "sharedcall", {"x": P1, "y": P2, "j": IS}, {"x": "bx", "y": "by", "j": "bz"})
    check("the lower bound charges it and the upper bound cannot credit it twice",
          near(r, "f1_resolved_lower", 2 * 82 / (2 * 82 + 2), 0.002) and near(r, "precision", 1, 0.0001), r)

    print("foreign sequence in a bin")
    foreign = sequence(500000)
    r = score(work, "foreign", {"x": P1, "y": P2, "z": foreign}, {"x": "bx", "y": "by", "z": "bx"})
    check("the registered scores stay 1 (the blind spot)", near(r, "f1", 1, 0.0001) and near(r, "lw_bin_f1", 1, 0.0001), r)
    check("the strict resolved values charge it", near(r, "noalignment_pred_bp", 500000, 100)
          and float(r["f1_resolved_strict"]) < 0.3 and float(r["lw_bin_f1_resolved_strict"]) < 0.3, r)

    print("a chimera that fails the query-coverage filter")
    r = score(work, "chimera", {"x": P1, "y": P2 + sequence(180000)}, {"x": "bx", "y": "by"})
    check("the registered score loses the plasmid part", near(r, "recall", 62 / 82, 0.002), r["recall"])
    check("resolution restores the recall and charges the rest", near(r, "recall_resolved_lower", 1, 0.002) and float(r["f1_resolved_strict"]) < 0.5, r)

    print("two chromosomes sharing coordinates in one bin")
    piece1, piece2 = CHR1[1000:21000], CHR2[1000:21000]
    r = score(work, "twochrom", {"x": P1, "y": P2, "c1": piece1, "c2": piece2}, {"x": "bx", "y": "bx", "c1": "bx", "c2": "bx"})
    check("chromosome bases of both replicons are counted", near(r, "chromosome_aligned_bp", 40000, 100), r["chromosome_aligned_bp"])

    print("merges and splits")
    merged = score(work, "merged", {"x": P1, "y": P2}, {"x": "b", "y": "b"})
    check("a merge lowers binning, not base detection", near(merged, "f1", 1, 0.0001) and float(merged["lw_bin_f1"]) < 0.8, merged)
    pieces = {f"s{i}": P1[i * 10000:(i + 1) * 10000 if i < 5 else len(P1)] for i in range(6)}
    split = score(work, "split", {**pieces, "y": P2}, {**{k: "b" + k for k in pieces}, "y": "by"})
    check("a split lowers binning", float(split["lw_bin_f1"]) < 0.5, split["lw_bin_f1"])

# The published expected-versus-observed table (docs/validation/simulated_truth.tsv). UPDATE_SIMULATED_TRUTH=1 rewrites it, in a reviewed commit.
if os.environ.get("UPDATE_SIMULATED_TRUTH") == "1":
    TABLE.parent.mkdir(parents=True, exist_ok=True)
    with open(TABLE, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=TABLE_COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(OBSERVED)
print("published table")
if TABLE.is_file():
    with open(TABLE, newline="", encoding="utf-8") as handle:
        published = {r["case"]: r for r in csv.DictReader(handle, delimiter="\t")}
    check("every case is published", set(published) == {r["case"] for r in OBSERVED}, sorted(set(published) ^ {r["case"] for r in OBSERVED}))
    drift = []
    for row in OBSERVED:
        for column in TABLE_COLUMNS[1:]:
            old, new = published.get(row["case"], {}).get(column, ""), row[column]
            if (old == "") != (new == "") or (old and abs(float(old) - float(new)) > (200 if column.endswith("_bp") else 0.005)):
                drift.append(f"{row['case']} {column}: published {old}, observed {new}")
    check("observed values match the published table", not drift, drift[:6])
else:
    check("docs/validation/simulated_truth.tsv exists", False)

if FAILURES:
    print(f"SIMULATED TRUTH TESTS FAILED: {len(FAILURES)}")
    sys.exit(1)
print("ALL SIMULATED TRUTH TESTS PASSED")
