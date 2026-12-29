#!/usr/bin/env python3
"""
simulate_stress.py -- stress-test the biology: change one thing about a real complete genome, simulate reads, and see where a tool stops working.

Real sequencing data cannot say WHY a tool fails, because plasmid copy number, repeat load, relatedness between plasmids and contamination all vary at once and are not
known exactly. Here one factor at a time is changed in a REAL, complete reference, so the truth after the change is known exactly:

  copy_number        every plasmid is sequenced at VALUE x the chromosome's depth (reads only; the reference is unchanged). Any positive VALUE is allowed, including above 100 (a
                     high-copy replicon); the plasmid depth is held to --max-plasmid-depth by lowering the chromosome's depth, so the ratio asked for is the ratio simulated
  plasmid_count      the isolate has VALUE plasmids: the extra ones come from --donors (other real plasmids), fewer keeps the largest
  similarity         a second copy of the largest plasmid, diverged by a substitution rate of VALUE (0.01 = 1 percent), so two plasmids look alike
  inserted_repeats   VALUE copies of one 1.3 kb insertion-sequence-like element are placed in the chromosome and in every plasmid (a repeat shared by all replicons)
  contamination      a VALUE bp stretch of the chromosome is copied into the largest plasmid (a chromosomal region that sits on a plasmid)
  mixed_strain       a second strain of the species is sequenced with the first: its chromosome diverges from the first by a substitution rate of VALUE, it carries diverged
                     copies of every other plasmid of the reference (the shared ones), and the remaining plasmids stay in the first strain only; a donor plasmid, when --donors
                     is given, belongs to the second strain only. The manifest measures the realised chromosome divergence and the numbers of shared, first-only and second-only plasmids
  baseline           nothing changed (always included: the thresholds are relative to it)

Each condition is a local isolate: data/<sample>/reference.fna, truth.tsv, stress.json and, when InSilicoSeq is installed, the simulated paired reads. The row for the sample sheet
carries `truth_source=simulated`, so the report badges it and it never enters the primary headline (headline_design.Design.eligible). The manifest records what was asked and what
was MEASURED in the derived reference (the realised divergence, the number of repeat copies found, the length added), so a condition that did not do what it says is visible.
Depths are per replicon through InSilicoSeq's coverage table. Nothing is written into a real cohort's folders unless you point --out-dir there.

  simulate_stress.py --reference ref.fna --base ecoli1 --organism "Escherichia coli" --out-dir stress --knob similarity --values 0.01,0.05,0.1 --replicates 3 --seed 1 --short-depth 60
"""
import argparse
import csv
import json
import os
import random
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

KNOBS = ("copy_number", "plasmid_count", "similarity", "inserted_repeats", "contamination", "mixed_strain")
DEFAULT_MAX_PLASMID_DEPTH = 3000.0
ELEMENT_BP = 1300
BASES = "ACGT"
COMPLEMENT = str.maketrans("ACGTacgt", "TGCAtgca")
MANIFEST_FIELDS = ["sample", "base", "knob", "requested", "measured", "replicate", "seed", "short_depth", "note"]


def read_fasta(path):
    """[(id, description, sequence)] in file order."""
    records, name, desc, parts = [], None, "", []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(">"):
                if name is not None:
                    records.append((name, desc, "".join(parts)))
                header = line[1:].strip().split(None, 1)
                name, desc, parts = (header[0] if header else ""), (header[1] if len(header) > 1 else ""), []
            else:
                parts.append(line.strip().upper())
    if name is not None:
        records.append((name, desc, "".join(parts)))
    return records


def write_fasta(path, records, width=80):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        for name, desc, seq in records:
            handle.write(f">{name}{(' ' + desc) if desc else ''}\n")
            for i in range(0, len(seq), width):
                handle.write(seq[i:i + width] + "\n")


def revcomp(seq):
    return seq.translate(COMPLEMENT)[::-1]


def classify(records, truth=None):
    """(chromosome ids, plasmid ids). With a truth table its molecule types; otherwise the longest record is the chromosome and the rest are plasmids."""
    if truth:
        chromosomes = [r[0] for r in records if truth.get(r[0]) == "CHROMOSOME"]
        plasmids = [r[0] for r in records if truth.get(r[0]) == "PLASMID"]
        if chromosomes and len(chromosomes) + len(plasmids) == len(records):
            return chromosomes, plasmids
    longest = max(records, key=lambda r: len(r[2]))[0]
    return [longest], [r[0] for r in records if r[0] != longest]


def mutate(seq, rate, rng):
    """Substitute each base with probability `rate` by one of the other three; returns (new sequence, substitutions made)."""
    out, changed = [], 0
    for base in seq:
        if base in BASES and rng.random() < rate:
            out.append(rng.choice([b for b in BASES if b != base]))
            changed += 1
        else:
            out.append(base)
    return "".join(out), changed


def insert_at(seq, piece, rng):
    position = rng.randrange(0, len(seq) + 1)
    return seq[:position] + piece + seq[position:]


def build(records, knob, value, seed, truth=None, donors=None):
    """Apply one knob. Returns {'records': [(id, desc, seq)], 'chromosomes': [...], 'plasmids': [...], 'multipliers': {id: x}, 'measured': float, 'note': str}."""
    if knob not in KNOBS and knob != "baseline":
        raise ValueError(f"unknown knob {knob!r}; choose from {KNOBS}")
    rng = random.Random(f"{seed}:{knob}:{value}")
    chromosomes, plasmids = classify(records, truth)
    seqs = {r[0]: [r[1], r[2]] for r in records}
    order = [r[0] for r in records]
    multipliers = {}
    measured, note = 1.0, "nothing changed"
    largest = max(plasmids, key=lambda p: (len(seqs[p][1]), p)) if plasmids else None
    if knob == "copy_number":
        if not (float(value) > 0 and float(value) < float("inf")):
            raise ValueError(f"copy_number must be a positive finite number, got {value!r}")
        multipliers = {p: float(value) for p in plasmids}
        measured, note = float(value), "plasmid depth / chromosome depth, set in the coverage table (the reference is unchanged)"
    elif knob == "plasmid_count":
        want = int(value)
        ranked = sorted(plasmids, key=lambda p: (-len(seqs[p][1]), p))
        if want <= len(ranked):
            for p in ranked[want:]:
                order.remove(p)
                del seqs[p]
            plasmids = ranked[:want]
        else:
            pool = list(donors or [])
            if len(pool) < want - len(ranked):
                raise ValueError(f"plasmid_count {want} needs {want - len(ranked)} donor plasmid(s) but --donors gives {len(pool)}")
            for i in range(want - len(ranked)):
                name, desc, seq = pool[i]
                new = f"donor{i + 1}_{name}"
                seqs[new], order = [desc, seq], order + [new]
                plasmids = plasmids + [new]
        measured, note = float(len(plasmids)), "plasmid records in the derived reference"
    elif knob == "similarity":
        if largest is None:
            raise ValueError("similarity needs at least one plasmid")
        copy, changed = mutate(seqs[largest][1], float(value), rng)
        new = f"{largest}_copy"
        seqs[new], order, plasmids = [seqs[largest][0], copy], order + [new], plasmids + [new]
        measured, note = changed / len(copy), "realised substitution fraction between the plasmid and its copy"
    elif knob == "inserted_repeats":
        n = int(value)
        element = "".join(rng.choice(BASES) for _ in range(ELEMENT_BP))
        for name in chromosomes + plasmids:
            original = seqs[name][1]
            # every point is chosen on the ORIGINAL sequence and inserted from the highest down, so one copy can never cut another in two
            for i, position in sorted(enumerate(sorted(rng.randrange(0, len(original) + 1) for _ in range(n))), key=lambda item: -item[1]):
                seqs[name][1] = seqs[name][1][:position] + (element if i % 2 == 0 else revcomp(element)) + seqs[name][1][position:]
        found = sum(seqs[name][1].count(element) + seqs[name][1].count(revcomp(element)) for name in chromosomes + plasmids)
        measured, note = float(found), f"copies of the {ELEMENT_BP} bp element found in the derived reference (asked: {n} in each of {len(chromosomes) + len(plasmids)} replicons)"
    elif knob == "contamination":
        if largest is None:
            raise ValueError("contamination needs at least one plasmid")
        length = int(value)
        chromosome = seqs[chromosomes[0]][1]
        if length > len(chromosome):
            raise ValueError("contamination is longer than the chromosome")
        start = rng.randrange(0, len(chromosome) - length + 1)
        segment = chromosome[start:start + length]
        before = len(seqs[largest][1])
        seqs[largest][1] = insert_at(seqs[largest][1], segment, rng)
        measured = float(len(seqs[largest][1]) - before) if segment in seqs[largest][1] else 0.0
        note = "bp of chromosome sequence now inside the largest plasmid (0 if it is not found there)"
    elif knob == "mixed_strain":
        if not plasmids or not chromosomes:
            raise ValueError("mixed_strain needs a chromosome and at least one plasmid")
        rate = float(value)
        if not 0 < rate < 0.5:
            raise ValueError("mixed_strain is a substitution rate between 0 and 0.5 (0.01 = 1 percent)")
        ranked = sorted(plasmids, key=lambda p: (-len(seqs[p][1]), p))
        shared = ranked[0::2]            # the largest, then every other one: the second strain carries diverged copies of these
        first_only = [p for p in ranked if p not in shared]
        chromosome = chromosomes[0]
        copy, changed = mutate(seqs[chromosome][1], rate, rng)
        new_chromosome = f"{chromosome}_strainB"
        seqs[new_chromosome], order = [seqs[chromosome][0], copy], order + [new_chromosome]
        new_chromosomes = chromosomes + [new_chromosome]
        new_plasmids = list(plasmids)
        for p in shared:
            diverged, _ = mutate(seqs[p][1], rate, rng)
            name = f"{p}_strainB"
            seqs[name], order = [seqs[p][0], diverged], order + [name]
            new_plasmids.append(name)
        second_only = 0
        if donors:
            name, desc, seq = list(donors)[0]
            new = f"donor1_{name}_strainB"
            seqs[new], order = [desc, seq], order + [new]
            new_plasmids.append(new)
            second_only = 1
        chromosomes, plasmids = new_chromosomes, new_plasmids
        measured = changed / len(copy)
        note = (f"realised substitution fraction between the two strains' chromosomes; plasmids shared (diverged copies) {len(shared)}, "
                f"first strain only {len(first_only)}, second strain only {second_only}")
    out = [(name, seqs[name][0], seqs[name][1]) for name in order]
    return {"records": out, "chromosomes": chromosomes, "plasmids": plasmids, "multipliers": multipliers, "measured": measured, "note": note}


def depth_plan(depth, multipliers, names, cap=DEFAULT_MAX_PLASMID_DEPTH):
    """Per-record depths for the read simulator: ({record: depth}, chromosome depth used, whether it was lowered). A plasmid's depth is chromosome depth x its multiplier; when the highest would pass `cap`, every depth is scaled down by one factor, so the ratio between replicons is exactly the one asked for."""
    highest = max([depth * multipliers.get(n, 1.0) for n in names] or [depth])
    scale = min(1.0, cap / highest) if highest > 0 else 1.0
    return {n: depth * scale * multipliers.get(n, 1.0) for n in names}, depth * scale, scale < 1.0


def truth_rows(condition):
    return [(name, "CHROMOSOME" if name in condition["chromosomes"] else "PLASMID", len(seq)) for name, _desc, seq in condition["records"]]


def sample_name(base, knob, value, replicate):
    label = "baseline" if knob == "baseline" else f"{knob}-{value}"
    return f"stress_{base}_{label}_r{replicate}".replace(" ", "")


def read_truth(path):
    if not path or not os.path.isfile(path):
        return None
    with open(path, newline="", encoding="utf-8") as handle:
        return {r["sequence_id"]: r["molecule_type"] for r in csv.DictReader(handle, delimiter="\t") if r.get("sequence_id")}


def write_sample(out_dir, sample, condition, info):
    folder = Path(out_dir) / sample
    folder.mkdir(parents=True, exist_ok=True)
    write_fasta(folder / "reference.fna", condition["records"])
    with open(folder / "truth.tsv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["sequence_id", "molecule_type", "length"])
        writer.writerows(truth_rows(condition))
    (folder / "stress.json").write_text(json.dumps({**info, "multipliers": condition["multipliers"], "measured": condition["measured"], "note": condition["note"]}, indent=2) + "\n", encoding="utf-8")
    return folder


def simulate_reads(folder, sample, condition, depth, seed, model, threads, cap=DEFAULT_MAX_PLASMID_DEPTH):
    """Paired short reads with a per-replicon depth, through InSilicoSeq. Returns True when both files were written."""
    import simulate_reads as sim
    iss = shutil.which("iss")
    if not iss:
        return False
    records = sim.read_fasta_ids(folder / "reference.fna")
    per_record, used, lowered = depth_plan(depth, condition["multipliers"], [name for name, _ in records], cap)
    condition["depth_note"] = f"; chromosome depth lowered to {used:.4g}x so no plasmid passes {cap:g}x (the ratio asked for is kept)" if lowered else ""
    depth = used
    with tempfile.TemporaryDirectory(prefix="stress_reads_") as tmp:
        result, _command = sim.simulate_short_reads(iss, folder / "reference.fna", records, depth, model, seed, threads, Path(tmp), per_record=per_record)
        if result is None:
            return False
        shutil.move(str(result[0]), folder / f"{sample}_1.fastq.gz")
        shutil.move(str(result[1]), folder / f"{sample}_2.fastq.gz")
    return True


def append_rows(path, fields, rows):
    seen = set()
    new = not os.path.isfile(path) or os.path.getsize(path) == 0
    if not new:
        with open(path, newline="", encoding="utf-8") as handle:
            seen = {r.get("sample") or r.get("sample_id") for r in csv.DictReader(handle, delimiter="\t")}
    with open(path, "a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", restval="")
        if new:
            writer.writeheader()
        for row in rows:
            if (row.get("sample") or row.get("sample_id")) not in seen:
                writer.writerow(row)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reference", required=True, help="a real complete genome FASTA (chromosome and plasmids)")
    parser.add_argument("--truth", default="", help="truth.tsv (sequence_id, molecule_type, length) for the reference; else the longest record is the chromosome")
    parser.add_argument("--base", required=True, help="short name of the reference; becomes part of every sample name")
    parser.add_argument("--organism", default="")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--knob", required=True, choices=KNOBS)
    parser.add_argument("--values", required=True, help="comma-separated values of the knob")
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--short-depth", type=float, default=60.0)
    parser.add_argument("--max-plasmid-depth", type=float, default=DEFAULT_MAX_PLASMID_DEPTH, help="highest depth any replicon is simulated at; a high copy_number lowers the chromosome's depth to stay under it")
    parser.add_argument("--short-model", default="novaseq")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--donors", default="", help="FASTA of other real plasmids, for plasmid_count above the reference's own number")
    parser.add_argument("--no-reads", action="store_true", help="write the derived references and tables only (no read simulation)")
    args = parser.parse_args(argv)
    records = read_fasta(args.reference)
    if not records:
        raise SystemExit(f"{args.reference} has no records")
    truth, donors = read_truth(args.truth), (read_fasta(args.donors) if args.donors else None)
    values = [v.strip() for v in args.values.split(",") if v.strip()]
    manifest, sheet = [], []
    conditions = [("baseline", "")] + [(args.knob, v) for v in values]
    for knob, value in conditions:
        for rep in range(1, args.replicates + 1):
            seed = args.seed * 1000 + rep
            condition = build(records, knob, float(value) if value else 0, seed, truth, donors)
            sample = sample_name(args.base, knob, value, rep)
            info = {"sample": sample, "base": args.base, "knob": knob, "requested": value, "replicate": rep, "seed": seed, "short_depth": args.short_depth}
            folder = write_sample(args.out_dir, sample, condition, info)
            made = False if args.no_reads else simulate_reads(folder, sample, condition, args.short_depth, seed, args.short_model, args.threads, args.max_plasmid_depth)
            manifest.append({"sample": sample, "base": args.base, "knob": knob, "requested": value, "measured": f"{condition['measured']:.6g}", "replicate": rep, "seed": seed,
                             "short_depth": args.short_depth, "note": condition["note"] + condition.get("depth_note", "") + ("" if made or args.no_reads else "; reads NOT simulated (iss missing or failed)")})
            sheet.append({"sample_id": sample, "assembly_accession": "LOCAL", "sra_run": sample, "organism": args.organism, "truth_source": "simulated",
                          "source_study": f"stress:{args.base}", "stress_base": args.base, "stress_knob": knob, "stress_value": value, "simulation_seed": seed})
    append_rows(os.path.join(args.out_dir, "stress_manifest.tsv"), MANIFEST_FIELDS, manifest)
    append_rows(os.path.join(args.out_dir, "stress_samples.tsv"), list(sheet[0].keys()), sheet)
    print(f"[simulate_stress] {len(manifest)} condition(s) for {args.base} -> {args.out_dir} (truth_source=simulated; never in the primary headline)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
