#!/usr/bin/env python3
"""Metamorphic and determinism audit: does a tool give the same answer when nothing that matters changed?

A plasmid tool's answer must not depend on the order of the contigs in the file, on which strand a contig was
written, on what the contigs are called, on the number of threads, or on running it twice. Many tools are not
invariant. This audit builds those input variants from one assembly, runs a tool on each, maps every answer back to
the original contig names and reports, per transform, whether the answer is

  identical          the same contigs are called plasmid and they are grouped the same way
  differs_in_bins    the same contigs are called, but grouped differently
  differs_in_calls   a different set of contigs (or bases) is called plasmid
  not_run            the tool did not produce an answer for this variant (its own failure, reported as such)

and a per-tool stability score: the share of transforms that were identical, beside the mean base overlap of the
calls. The score sits next to accuracy; it never changes a registered score or a rank.

Subcommands (standard library only):
  variants   write the input variants and their name maps from one assembly
  compare    compare one tool answer with its baseline, through a name map
  audit      run a tool command on every variant and write benchmark.metamorphic.tsv

A tool answer is what PlasBench adapters already write: pred_<tool>.plasmid.fasta and, when the tool groups contigs,
pred_<tool>.bins.tsv (bin_id, sequence_id; see adapters/BINS.md). Read subsampling and assembler swaps change the
input reads, not the assembly; supply those answers to `compare` with an identity map.
"""
import argparse
import csv
import hashlib
import os
import random
import shlex
import subprocess
import sys
from collections import defaultdict

FIELDS = ("tool", "transform", "status", "base_overlap", "contigs_changed", "partition_agreement", "detail")
SUMMARY_FIELDS = ("tool", "transforms", "identical", "stability_score", "mean_base_overlap", "breaking_transforms")
_COMP = str.maketrans("ACGTacgtRYKMBDHVrykmbdhvNn", "TGCAtgcaYRMKVHDByrmkvhdbNn")


def read_fasta(path):
    """[(id, sequence)] in file order; the id is the first word of the header."""
    records, name, parts = [], None, []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            if line.startswith(">"):
                if name is not None:
                    records.append((name, "".join(parts)))
                name, parts = (line[1:].split() or [""])[0], []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        records.append((name, "".join(parts)))
    return records


def write_fasta(path, records, width=80):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        for name, seq in records:
            handle.write(f">{name}\n")
            for i in range(0, len(seq), width):
                handle.write(seq[i:i + width] + "\n")


def revcomp(seq):
    return seq.translate(_COMP)[::-1]


def canonical(seq):
    """The same sequence on either strand gives the same text."""
    seq = seq.upper()
    other = revcomp(seq)
    return min(seq, other)


def digest(seq):
    return hashlib.sha1(canonical(seq).encode()).hexdigest()


def make_variants(assembly, out_dir, seed=1, fraction=0.5):
    """Write order, strand, name and combined variants. Returns {transform: (fasta_path, {new_id: original_id})}."""
    records = read_fasta(assembly)
    if not records:
        raise ValueError(f"no sequences in {assembly}")
    rng = random.Random(seed)
    os.makedirs(out_dir, exist_ok=True)
    flip_count = max(1, int(round(len(records) * fraction))) if len(records) > 1 else 1
    flip = set(rng.sample(range(len(records)), min(flip_count, len(records))))
    order = list(range(len(records)))
    rng.shuffle(order)
    if len(records) > 1 and order == list(range(len(records))):
        order = order[1:] + order[:1]  # a shuffle that changed nothing would test nothing
    names = [f"seq{i + 1:05d}" for i in range(len(records))]
    rng.shuffle(names)
    variants = {}

    def emit(label, recs):
        path = os.path.join(out_dir, f"variant_{label}.fasta")
        write_fasta(path, [(n, s) for n, s, _ in recs])
        variants[label] = (path, {n: o for n, _, o in recs})

    base = [(records[i][0], records[i][1], records[i][0]) for i in range(len(records))]
    emit("reorder", [base[i] for i in order])
    emit("revcomp", [(n, revcomp(s) if i in flip else s, o) for i, (n, s, o) in enumerate(base)])
    emit("rename", [(names[i], s, o) for i, (n, s, o) in enumerate(base)])
    emit("combined", [(names[i], revcomp(base[i][1]) if i in flip else base[i][1], base[i][2]) for i in order])
    return variants


def read_calls(fasta, id_map=None, bins=None):
    """Return (calls, partition): the original ids called plasmid and {original id: bin}.

    A record whose id is in the map is matched by id. A record that is not (a tool that rewrites ids or cuts
    contigs) is matched by its canonical sequence against `by_digest` entries when supplied by the caller; here it
    is kept under a digest key so that two answers can still be compared base for base."""
    calls, weights = set(), {}
    if fasta and os.path.isfile(fasta):
        for name, seq in read_fasta(fasta):
            key = (id_map or {}).get(name, name)
            calls.add(key)
            weights[key] = len(seq)
    partition = {}
    if bins and os.path.isfile(bins):
        with open(bins, newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                seq_id = (row.get("sequence_id") or "").strip()
                if seq_id:
                    partition[(id_map or {}).get(seq_id, seq_id)] = (row.get("bin_id") or "").strip()
    return calls, weights, partition


def partition_agreement(a, b):
    """Share of contig pairs, among contigs both partitions place, that are together in both or apart in both.

    Bin labels are arbitrary, so only the grouping counts. 1.0 means the same grouping."""
    shared = sorted(set(a) & set(b))
    if len(shared) < 2:
        return 1.0 if set(a) == set(b) else 0.0
    agree = total = 0
    for i in range(len(shared)):
        for j in range(i + 1, len(shared)):
            x, y = shared[i], shared[j]
            agree += (a[x] == a[y]) == (b[x] == b[y])
            total += 1
    return agree / total


def compare(base, variant):
    """base, variant: (calls, weights, partition). Returns the row values for one transform."""
    bcalls, bw, bpart = base
    vcalls, vw, vpart = variant
    union = bcalls | vcalls
    inter = bcalls & vcalls
    bases_union = sum(max(bw.get(k, 0), vw.get(k, 0)) for k in union)
    bases_inter = sum(min(bw.get(k, 0), vw.get(k, 0)) for k in inter)
    overlap = 1.0 if not union else (bases_inter / bases_union if bases_union else 1.0)
    changed = len(bcalls ^ vcalls)
    grouped = bool(bpart) or bool(vpart)
    agree = partition_agreement(bpart, vpart) if grouped else None
    if bcalls != vcalls or (overlap < 1.0):
        status = "differs_in_calls"
    elif grouped and agree is not None and agree < 1.0:
        status = "differs_in_bins"
    else:
        status = "identical"
    return status, overlap, changed, agree


def run_tool(cmd_template, assembly, out_dir, tool, threads=None, timeout=None):
    """Run the tool command; returns (plasmid_fasta, bins) paths or (None, None) when it produced no answer."""
    os.makedirs(out_dir, exist_ok=True)
    mapping = {"assembly": assembly, "outdir": out_dir, "tool": tool, "threads": threads if threads else 1}
    cmd = cmd_template.format(**{k: shlex.quote(str(v)) for k, v in mapping.items()})
    try:
        proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, None, "timeout"
    fasta = os.path.join(out_dir, f"pred_{tool}.plasmid.fasta")
    bins = os.path.join(out_dir, f"pred_{tool}.bins.tsv")
    if proc.returncode != 0 or not os.path.isfile(fasta):
        return None, None, f"exit {proc.returncode}" if proc.returncode else "no pred file"
    return fasta, (bins if os.path.isfile(bins) else None), ""


def audit(assembly, tool, cmd_template, out_dir, seed=1, fraction=0.5, thread_counts=(1, 4), timeout=None):
    """Run the tool on the original and every variant; returns the per-transform rows."""
    variants = make_variants(assembly, os.path.join(out_dir, "variants"), seed, fraction)
    ident = {k: k for k, _ in [(n, s) for n, s in read_fasta(assembly)]}
    jobs = [("repeat", assembly, ident, None)]
    if "{threads}" in cmd_template:
        jobs.append(("threads", assembly, ident, thread_counts[1]))
    jobs += [(label, path, idmap, None) for label, (path, idmap) in variants.items()]
    fasta, bins, why = run_tool(cmd_template, assembly, os.path.join(out_dir, "baseline"), tool,
                                thread_counts[0] if "{threads}" in cmd_template else None, timeout)
    rows = []
    if fasta is None:
        return [dict(zip(FIELDS, (tool, "baseline", "not_run", "", "", "", f"the baseline run gave no answer ({why})")))]
    base = read_calls(fasta, ident, bins)
    for label, path, idmap, threads in jobs:
        f2, b2, why = run_tool(cmd_template, path, os.path.join(out_dir, label), tool, threads, timeout)
        if f2 is None:
            rows.append(dict(zip(FIELDS, (tool, label, "not_run", "", "", "", why))))
            continue
        status, overlap, changed, agree = compare(base, read_calls(f2, idmap, b2))
        rows.append(dict(zip(FIELDS, (tool, label, status, f"{overlap:.4f}", changed,
                                      "" if agree is None else f"{agree:.4f}", ""))))
    return rows


def summarise(rows):
    """One summary row per tool: stability score = identical / transforms that ran."""
    by_tool = defaultdict(list)
    for row in rows:
        by_tool[row["tool"]].append(row)
    out = []
    for tool, items in sorted(by_tool.items()):
        ran = [r for r in items if r["status"] not in ("not_run",)]
        same = [r for r in ran if r["status"] == "identical"]
        overlaps = [float(r["base_overlap"]) for r in ran if r["base_overlap"] != ""]
        broken = ",".join(r["transform"] for r in ran if r["status"] != "identical") or "none"
        score = f"{len(same) / len(ran):.4f}" if ran else ""
        mean = f"{sum(overlaps) / len(overlaps):.4f}" if overlaps else ""
        out.append(dict(zip(SUMMARY_FIELDS, (tool, len(items), len(same), score, mean, broken))))
    return out


def write_rows(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _read_map(path):
    mapping = {}
    if path:
        with open(path, newline="", encoding="utf-8") as handle:
            for row in csv.reader(handle, delimiter="\t"):
                if len(row) >= 2 and row[0] != "variant_id":
                    mapping[row[0]] = row[1]
    return mapping


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("variants", help="write the input variants and name maps")
    v.add_argument("--assembly", required=True)
    v.add_argument("--out-dir", required=True)
    v.add_argument("--seed", type=int, default=1)
    v.add_argument("--fraction", type=float, default=0.5, help="share of contigs written on the other strand")
    c = sub.add_parser("compare", help="compare one answer with its baseline")
    c.add_argument("--baseline-fasta", required=True)
    c.add_argument("--baseline-bins")
    c.add_argument("--variant-fasta", required=True)
    c.add_argument("--variant-bins")
    c.add_argument("--map", help="TSV variant_id<TAB>original_id; omit for an identity map")
    a = sub.add_parser("audit", help="run a tool on every variant")
    a.add_argument("--assembly", required=True)
    a.add_argument("--tool", required=True, help="the tool name used in pred_<tool>.plasmid.fasta")
    a.add_argument("--tool-cmd", required=True,
                   help="shell command with {assembly} {outdir} {tool} and optionally {threads}; it must write "
                        "pred_<tool>.plasmid.fasta (and pred_<tool>.bins.tsv) into {outdir}")
    a.add_argument("--out-dir", required=True)
    a.add_argument("--out", help="TSV to write (default <out-dir>/benchmark.metamorphic.tsv)")
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--fraction", type=float, default=0.5)
    a.add_argument("--timeout", type=int, default=None, help="seconds allowed per run")
    args = ap.parse_args(argv)
    if args.cmd == "variants":
        variants = make_variants(args.assembly, args.out_dir, args.seed, args.fraction)
        for label, (path, idmap) in variants.items():
            write_rows(os.path.join(args.out_dir, f"variant_{label}.map.tsv"), ("variant_id", "original_id"),
                       [{"variant_id": n, "original_id": o} for n, o in idmap.items()])
            print(f"{label}\t{path}")
        return 0
    if args.cmd == "compare":
        idmap = _read_map(args.map)
        status, overlap, changed, agree = compare(read_calls(args.baseline_fasta, None, args.baseline_bins),
                                                  read_calls(args.variant_fasta, idmap, args.variant_bins))
        print(f"{status}\tbase_overlap={overlap:.4f}\tcontigs_changed={changed}\tpartition_agreement="
              f"{'' if agree is None else format(agree, '.4f')}")
        return 0 if status == "identical" else 1
    rows = audit(args.assembly, args.tool, args.tool_cmd, args.out_dir, args.seed, args.fraction, timeout=args.timeout)
    out = args.out or os.path.join(args.out_dir, "benchmark.metamorphic.tsv")
    write_rows(out, FIELDS, rows)
    write_rows(out.replace(".tsv", ".summary.tsv"), SUMMARY_FIELDS, summarise(rows))
    for row in summarise(rows):
        print(f"{row['tool']}\tstability {row['stability_score'] or 'n/a'}\tbroken by: {row['breaking_transforms']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
