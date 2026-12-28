#!/usr/bin/env python3
"""How accurate is the repeat-aware module's "potentially collapsed" call? Measured on simulated reads where the repeat count is known.

The module (python/repeat_aware.py) calls a copy of a repeated insertion sequence `potentially_collapsed` when a tool's reconstruction holds fewer
regions for the repeat than the reference has copies. That is an argument from counts. This script measures it against a truth that does not use the
module's own logic:

  1. Build a plasmid with `copies` copies of one insertion sequence (1,300 bp, some on each strand), each copy unique-flanked by 3,000 random bp, with
     `divergence` substitutions per base in each copy relative to a common ancestor (pairwise difference about twice that).
  2. Simulate paired-end reads (2 x 150, 400 +/- 40 bp inserts, 60x, 0.2 % substitution errors), assemble them with SPAdes (the real program).
  3. Truth, by exact string matching on the assembly: the repeat is *resolved* when the contigs hold at least as many intact copies of the distinct copy
     sequences as the reference has copies; otherwise it is *collapsed or broken*. Per copy, it is *anchored* when its own sequence plus 200 bp of each
     flank occurs intact in one contig.
  4. Two calls are scored against that truth: the module's `potentially_collapsed` call (any copy of the group), and the broader signal "any copy is not
     `fully_recovered`" (reported as `incomplete_*`), because the first can be too narrow to carry information. Align the contigs to the reference with minimap2 exactly as stage 5 does (primary and all placements), run the module's `copies`
     stage, and read each copy's `recovery_class`.

What it can and cannot say. The truth is the assembly's own content, so it says whether the call agrees with what the assembler produced, not whether the
assembler was right to. A repeat broken at its ends (no contig holds an intact copy) counts as "collapsed or broken" in the truth, and the call may name it
`potentially_collapsed`, `unplaced` or `missed`: the table reports every class, so the reader can see it. One plasmid shape, one assembler (SPAdes), one read
profile and a linear reference: a measurement of this call under these conditions, not of every assembler.

  python test/validation/validate_collapse.py --replicates 10 --out docs/validation/repeat_collapse.tsv

Needs spades.py and minimap2 on the PATH. Deterministic for a given --seed. Standard library plus those two programs.
"""
import argparse
import csv
import json
import random
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

COMPLEMENT = str.maketrans("ACGT", "TGCA")
IS_LENGTH, SEGMENT, FLANK = 1300, 3000, 200
FIELDS = ["copies", "divergence_percent", "replicates", "assembled", "truth_collapsed_or_broken", "collapse_called", "true_positive", "false_positive", "false_negative",
          "true_negative", "sensitivity", "specificity", "classes_of_missed_collapse", "copies_total", "copies_anchored_truth", "called_fully_recovered", "recovered_agrees",
          "recovered_false_positive", "recovered_false_negative", "incomplete_called", "incomplete_true_positive", "incomplete_false_positive",
          "incomplete_sensitivity", "incomplete_specificity"]


def revcomp(sequence):
    return sequence.translate(COMPLEMENT)[::-1]


def random_dna(rng, length):
    return "".join(rng.choice("ACGT") for _ in range(length))


def mutate(rng, sequence, rate):
    if rate <= 0:
        return sequence
    out = list(sequence)
    for i, base in enumerate(out):
        if rng.random() < rate:
            out[i] = rng.choice([b for b in "ACGT" if b != base])
    return "".join(out)


def build_plasmid(rng, copies, divergence):
    """(reference, [(start, end, strand)], [copy sequence on the forward strand]): `copies` unique-flanked copies of one element."""
    ancestor = random_dna(rng, IS_LENGTH)
    pieces, loci, sequences, position = [random_dna(rng, SEGMENT)], [], [], SEGMENT
    for _ in range(copies):
        sequence = mutate(rng, ancestor, divergence)
        strand = rng.choice("+-")
        pieces.append(sequence if strand == "+" else revcomp(sequence))
        loci.append((position, position + IS_LENGTH, strand))
        sequences.append(sequence)
        position += IS_LENGTH
        pieces.append(random_dna(rng, SEGMENT))
        position += SEGMENT
    return "".join(pieces), loci, sequences


def simulate_reads(rng, reference, depth=60, length=150, insert=400, spread=40, error=0.002):
    """(R1 text, R2 text): paired-end reads from both strands with substitution errors."""
    pairs = int(len(reference) * depth / (2 * length))
    first, second = [], []
    palette = "+5:?@ABCDEFGHIIII"  # varied scores, so SPAdes can detect the Phred offset
    for i in range(pairs):
        fragment = max(length + 10, int(rng.gauss(insert, spread)))
        fragment = min(fragment, len(reference))
        start = rng.randrange(0, len(reference) - fragment + 1)
        piece = reference[start:start + fragment]
        if rng.random() < 0.5:
            piece = revcomp(piece)
        left, right = mutate(rng, piece[:length], error), mutate(rng, revcomp(piece[-length:]), error)
        first.append("@r%d/1\n%s\n+\n%s\n" % (i, left, "".join(rng.choices(palette, k=length))))
        second.append("@r%d/2\n%s\n+\n%s\n" % (i, right, "".join(rng.choices(palette, k=length))))
    return "".join(first), "".join(second)


def occurrences(contigs, query):
    """How many times `query` occurs in the contigs, on either strand."""
    found = 0
    for contig in contigs:
        for text in {query, revcomp(query)}:
            start = contig.find(text)
            while start >= 0:
                found += 1
                start = contig.find(text, start + 1)
    return found


def truth(contigs, reference, loci, sequences):
    """{"resolved": bool, "intact_copies": int, "anchored": [bool per copy]} by exact matching on the assembly."""
    intact = sum(occurrences(contigs, s) for s in set(sequences))
    anchored = [occurrences(contigs, reference[max(0, a - FLANK):b + FLANK]) > 0 for a, b, _ in loci]
    return {"resolved": intact >= len(loci), "intact_copies": intact, "anchored": anchored}


def read_fasta(path):
    sequences, current = [], []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            if current:
                sequences.append("".join(current))
            current = []
        else:
            current.append(line.strip().upper())
    if current:
        sequences.append("".join(current))
    return sequences


def write_table(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def assemble(directory, first, second, threads, memory):
    (directory / "r1.fastq").write_text(first, encoding="utf-8")
    (directory / "r2.fastq").write_text(second, encoding="utf-8")
    done = subprocess.run(["spades.py", "-1", str(directory / "r1.fastq"), "-2", str(directory / "r2.fastq"), "-o", str(directory / "spades"), "-t", str(threads),
                           "-m", str(memory), "--phred-offset", "33"], capture_output=True, text=True, timeout=1800)
    contigs = directory / "spades" / "contigs.fasta"
    if done.returncode != 0 or not contigs.is_file():
        print("[validate_collapse] SPAdes failed (exit %d): %s" % (done.returncode, " | ".join(l.strip() for l in (done.stdout + done.stderr).splitlines() if "ERROR" in l or "rror" in l)[-500:]), flush=True)
        return None
    return contigs


def align(reference_path, contigs_path, results):
    """Primary and all-placements PAF, as scripts/05_score.sh makes them."""
    for name, extra in (("tool.pred_vs_ref.paf", ["--secondary=no"]), ("tool.pred_vs_ref.all.paf", ["--secondary=yes", "-N", "50"])):
        with open(results / name, "w", encoding="utf-8") as handle:
            subprocess.run(["minimap2", "-c", *extra, "-x", "asm5", "-t", "2", str(reference_path), str(contigs_path)], stdout=handle, stderr=subprocess.DEVNULL, check=True, timeout=600)


def confusion(truth_positive, called):
    return {(True, True): "tp", (False, True): "fp", (True, False): "fn", (False, False): "tn"}[(truth_positive, called)]


def ratio(numerator, denominator):
    return "%.3f" % (numerator / denominator) if denominator else ""


def summarise(records):
    """One row per (copies, divergence) from per-plasmid records."""
    groups = defaultdict(list)
    for r in records:
        groups[(r["copies"], r["divergence"])].append(r)
    rows = []
    for (copies, divergence), items in sorted(groups.items()):
        built = [r for r in items if r["assembled"]]
        counts, missed_classes, incomplete = Counter(), Counter(), Counter()
        copy_counts = Counter()
        for r in built:
            counts[confusion(not r["resolved"], r["collapse_called"])] += 1
            incomplete[confusion(not r["resolved"], any(k != "fully_recovered" for k in r["classes"]))] += 1
            if not r["resolved"] and not r["collapse_called"]:
                missed_classes.update(r["classes"])
            for anchored, klass in zip(r["anchored"], r["classes"]):
                copy_counts["copies"] += 1
                copy_counts["anchored"] += anchored
                copy_counts["called"] += klass == "fully_recovered"
                copy_counts[confusion(anchored, klass == "fully_recovered")] += 1
        rows.append({"copies": copies, "divergence_percent": "%g" % (divergence * 100), "replicates": len(items), "assembled": len(built),
                     "truth_collapsed_or_broken": counts["tp"] + counts["fn"], "collapse_called": counts["tp"] + counts["fp"], "true_positive": counts["tp"],
                     "false_positive": counts["fp"], "false_negative": counts["fn"], "true_negative": counts["tn"],
                     "sensitivity": ratio(counts["tp"], counts["tp"] + counts["fn"]), "specificity": ratio(counts["tn"], counts["tn"] + counts["fp"]),
                     "classes_of_missed_collapse": ";".join("%s=%d" % kv for kv in sorted(missed_classes.items())),
                     "copies_total": copy_counts["copies"], "copies_anchored_truth": copy_counts["anchored"], "called_fully_recovered": copy_counts["called"],
                     "recovered_agrees": copy_counts["tp"] + copy_counts["tn"], "recovered_false_positive": copy_counts["fp"], "recovered_false_negative": copy_counts["fn"],
                     "incomplete_called": incomplete["tp"] + incomplete["fp"], "incomplete_true_positive": incomplete["tp"], "incomplete_false_positive": incomplete["fp"],
                     "incomplete_sensitivity": ratio(incomplete["tp"], incomplete["tp"] + incomplete["fn"]),
                     "incomplete_specificity": ratio(incomplete["tn"], incomplete["tn"] + incomplete["fp"])})
    return rows


def run(args):
    import repeat_aware as ra
    rng = random.Random(args.seed)
    work = Path(tempfile.mkdtemp(prefix="collapse_validation_"))
    try:
        data, results = work / "data", work / "results"
        samples, truths, scores = [], {}, []
        for copies in args.copies:
            for divergence in args.divergence:
                if copies == 1 and divergence > 0:
                    continue
                for replicate in range(args.replicates):
                    name = "c%d_d%g_r%d" % (copies, divergence * 100, replicate)
                    reference, loci, sequences = build_plasmid(rng, copies, divergence)
                    sample_dir, result_dir, scratch = data / name, results / name, work / "scratch" / name
                    for folder in (sample_dir, result_dir, scratch):
                        folder.mkdir(parents=True)
                    (sample_dir / "reference.fna").write_text(">p1\n%s\n" % reference, encoding="utf-8")
                    write_table(sample_dir / "truth.tsv", ["sequence_id", "molecule_type", "length"], [["p1", "PLASMID", len(reference)]])
                    write_table(sample_dir / "truth_features.tsv", ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls"],
                                [["p1", a, b, "insertion_sequence", "IS_SIM", "simulated", "1", "IS6", 1] for a, b, _ in loci])
                    first, second = simulate_reads(rng, reference)
                    contigs_path = assemble(scratch, first, second, args.threads, args.memory)
                    record = {"copies": copies, "divergence": divergence, "assembled": contigs_path is not None, "name": name}
                    if contigs_path:
                        record.update(truth(read_fasta(contigs_path), reference, loci, sequences))
                        align(sample_dir / "reference.fna", contigs_path, result_dir)
                        scores.append([name, "tool", "short_read"])
                        record["starts"] = [a for a, _, _ in loci]
                    truths[name] = record
                    samples.append(name)
                    print("[validate_collapse] %s assembled=%s%s" % (name, bool(contigs_path), "" if not contigs_path else " resolved=%s intact=%d/%d" % (record["resolved"], record["intact_copies"], copies)), flush=True)
        write_table(work / "scores.tsv", ["sample", "tool", "analysis_track"], scores)
        write_table(work / "status.tsv", ["sample", "tool", "status", "reason"], [])
        write_table(work / "sheet.tsv", ["sample_id", "cluster_key"], [[s, s] for s in samples])
        ra.run(str(results), str(data), str(work / "sheet.tsv"), str(work / "scores.tsv"), str(work / "status.tsv"), str(work / "out"), "copies")
        calls = defaultdict(dict)
        table = work / "out.is_copy_recovery.tsv"
        if table.is_file():
            with open(table, newline="", encoding="utf-8") as handle:
                for r in csv.DictReader(handle, delimiter="\t"):
                    calls[r["isolate_id"]][int(r["start"])] = r["recovery_class"]
        records = []
        for name, r in truths.items():
            if r["assembled"]:
                classes = [calls[name].get(start, "not_assessed") for start in r["starts"]]
                r.update({"classes": classes, "collapse_called": "potentially_collapsed" in classes})
            records.append(r)
        return summarise(records)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replicates", type=int, default=10)
    parser.add_argument("--copies", type=int, nargs="+", default=[1, 2, 3, 5])
    parser.add_argument("--divergence", type=float, nargs="+", default=[0.0, 0.005, 0.01, 0.02], help="substitutions per base of each copy against a common ancestor")
    parser.add_argument("--seed", type=int, default=20261228)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--memory", type=int, default=4, help="SPAdes memory limit, GB")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    for program in ("spades.py", "minimap2"):
        if not shutil.which(program):
            sys.exit("%s is not on the PATH" % program)
    rows = run(args)
    write_table(args.out, FIELDS, [[r[f] for f in FIELDS] for r in rows])
    versions = {p: subprocess.run([p, "--version"], capture_output=True, text=True).stdout.strip() or subprocess.run([p, "--version"], capture_output=True, text=True).stderr.strip()
                for p in ("spades.py", "minimap2")}
    Path(args.out).with_suffix(".json").write_text(json.dumps({"seed": args.seed, "replicates": args.replicates, "copies": args.copies, "divergence": args.divergence,
                                                            "read_profile": "2x150, insert 400+/-40, 60x, 0.2% substitutions", "is_length": IS_LENGTH, "flank_segment": SEGMENT,
                                                            "truth": "exact string matching on the SPAdes contigs", "versions": versions}, indent=2) + "\n", encoding="utf-8")
    print("[validate_collapse] %d row(s) -> %s" % (len(rows), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
