#!/usr/bin/env python3
"""Does a defect in one contig stay in that contig, or does it spread to the tool's answer on the others?

Real assemblies have defects: two plasmids merged into one contig, one plasmid split, a plasmid joined to chromosome, a contig lost,
contamination added. A tool should be wrong about the damaged contig at worst; a tool whose answer on the untouched contigs also
changes has a dependence on the whole input that the user cannot see. This builds one defective copy of an assembly per defect, runs the
tool command on each, maps the answers back to the original contig names and reports, per defect:

  affected         the original contigs the defect touched
  called_before    how many of them the tool called plasmid on the intact assembly
  called_after     how many of them (or of the derived contigs standing in for them) it calls plasmid on the defective one
  collateral       how many UNTOUCHED contigs changed their call; `contained` when 0, `collateral` otherwise

Defects (seeded): `merge` (two contigs joined end to end), `split` (one contig cut in two), `chimera` (the first half of one contig joined
to the second half of another), `drop` (one contig removed), `contaminant` (two random contigs added). `contaminant` has no affected original
contig; there `called_after` counts the added contigs the tool calls plasmid, and collateral still counts changes among the originals.

Not assessed: whether a tool flags or warns about the defect (a warning is not in the FASTA answer), and whether the damaged contig's call
is right (that needs the truth). Standard library only. Descriptive; it never changes a score or a rank. The command runs through a POSIX shell.
"""
import argparse
import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metamorphic_audit as ma  # noqa: E402

DEFECTS = ("merge", "split", "chimera", "drop", "contaminant")
FIELDS = ("tool", "defect", "status", "affected", "called_before", "called_after", "collateral", "detail")


def make_defects(records, seed=1, contaminant_length=1500):
    """{defect: ([(new_id, sequence)], {new_id: [original ids it stands for]}, [affected original ids])}"""
    rng = random.Random(seed)
    ids = [n for n, _ in records]
    seqs = dict(records)
    out = {}
    if len(records) >= 2:
        a, b = rng.sample(ids, 2)
        rest = [(n, s) for n, s in records if n not in (a, b)]
        out["merge"] = (rest + [(f"{a}__{b}__merged", seqs[a] + seqs[b])], {f"{a}__{b}__merged": [a, b]}, [a, b])
        out["chimera"] = (rest + [(f"{a}__{b}__chimera", seqs[a][: len(seqs[a]) // 2] + seqs[b][len(seqs[b]) // 2:])],
                          {f"{a}__{b}__chimera": [a, b]}, [a, b])
        d = rng.choice(ids)
        out["drop"] = ([(n, s) for n, s in records if n != d], {}, [d])
    long_ids = [n for n, s in records if len(s) >= 200]
    if long_ids:
        c = rng.choice(long_ids)
        half = len(seqs[c]) // 2
        out["split"] = ([(n, s) for n, s in records if n != c] + [(f"{c}__a", seqs[c][:half]), (f"{c}__b", seqs[c][half:])],
                        {f"{c}__a": [c], f"{c}__b": [c]}, [c])
    junk = [(f"contam_{i + 1}", "".join(rng.choice("ACGT") for _ in range(contaminant_length))) for i in range(2)]
    out["contaminant"] = (records + junk, {n: [] for n, _ in junk}, [])
    return out


def call_sets(fasta):
    """The ids a tool called plasmid (original ids, or the ids of derived contigs)."""
    if fasta and os.path.isfile(fasta):
        return {n for n, _ in ma.read_fasta(fasta)}
    return set()


def audit(assembly, tool, cmd_template, out_dir, seed=1, timeout=None, defects=DEFECTS):
    records = ma.read_fasta(assembly)
    originals = [n for n, _ in records]
    base_fasta, _bins, why = ma.run_tool(cmd_template, assembly, os.path.join(out_dir, "baseline"), tool, None, timeout)
    if base_fasta is None:
        return [dict(zip(FIELDS, (tool, "baseline", "not_run", "", "", "", "", f"the baseline run gave no answer ({why})")))]
    base_called = call_sets(base_fasta)
    rows = []
    variants = make_defects(records, seed)
    for defect in defects:
        if defect not in variants:
            rows.append(dict(zip(FIELDS, (tool, defect, "not_applicable", "", "", "", "", "the assembly is too small for this defect"))))
            continue
        recs, derived, affected = variants[defect]
        path = os.path.join(out_dir, f"defect_{defect}.fasta")
        os.makedirs(out_dir, exist_ok=True)
        ma.write_fasta(path, recs)
        fasta, _b, why = ma.run_tool(cmd_template, path, os.path.join(out_dir, defect), tool, None, timeout)
        if fasta is None:
            rows.append(dict(zip(FIELDS, (tool, defect, "not_run", ",".join(affected), "", "", "", why))))
            continue
        called = call_sets(fasta)
        touched = set(affected)
        collateral = [o for o in originals if o not in touched and ((o in base_called) != (o in called))]
        if defect == "contaminant":
            before, after = "", sum(n in called for n in derived)
        elif defect == "drop":
            before, after = sum(o in base_called for o in affected), ""
        else:
            before = sum(o in base_called for o in affected)
            after = sum(any(o in origs and n in called for n, origs in derived.items()) for o in affected)
        rows.append(dict(zip(FIELDS, (tool, defect, "contained" if not collateral else "collateral", ",".join(affected) or "none",
                                      before, after, len(collateral), ",".join(collateral[:5]) + ("..." if len(collateral) > 5 else "")))))
    return rows


def summarise(rows):
    ran = [r for r in rows if r["status"] in ("contained", "collateral")]
    return {"tool": rows[0]["tool"] if rows else "", "defects_run": len(ran), "contained": sum(r["status"] == "contained" for r in ran),
            "collateral": sum(r["status"] == "collateral" for r in ran)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--assembly", required=True)
    ap.add_argument("--tool", required=True)
    ap.add_argument("--tool-cmd", required=True, help="shell command with {assembly} {outdir} {tool}; it must write pred_<tool>.plasmid.fasta into {outdir}")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--out", help="TSV to write (default <out-dir>/benchmark.defect_injection.tsv)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=None)
    ap.add_argument("--defects", default=",".join(DEFECTS))
    args = ap.parse_args(argv)
    chosen = [d for d in args.defects.split(",") if d]
    if any(d not in DEFECTS for d in chosen):
        ap.error(f"--defects must be among {', '.join(DEFECTS)}")
    rows = audit(args.assembly, args.tool, args.tool_cmd, args.out_dir, args.seed, args.timeout, chosen)
    out = args.out or os.path.join(args.out_dir, "benchmark.defect_injection.tsv")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(FIELDS), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    s = summarise(rows)
    print(f"{s['tool']}\t{s['contained']} contained, {s['collateral']} with collateral changes, of {s['defects_run']} defects run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
