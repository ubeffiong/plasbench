#!/usr/bin/env python3
"""metamorphic_audit.py: an invariant tool scores 1.0, tools that depend on order, strand, name, threads or luck are caught."""
import csv
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "metamorphic_audit.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import metamorphic_audit as ma  # noqa: E402

STUBS = {
    # deterministic: depends only on what each contig is (its length), so every transform leaves it alone
    "good": """
import sys, os
asm, out, tool = sys.argv[1:4]
recs, name, parts = [], None, []
for line in open(asm):
    line = line.rstrip()
    if line.startswith('>'):
        if name: recs.append((name, ''.join(parts)))
        name, parts = line[1:].split()[0], []
    else: parts.append(line)
if name: recs.append((name, ''.join(parts)))
keep = [(n, s) for n, s in recs if len(s) < 3000]
with open(os.path.join(out, f'pred_{tool}.plasmid.fasta'), 'w') as f:
    for n, s in keep: f.write(f'>{n}\\n{s}\\n')
with open(os.path.join(out, f'pred_{tool}.bins.tsv'), 'w') as f:
    f.write('bin_id\\tsequence_id\\n')
    for n, s in keep: f.write(f'bin_{len(s) // 1000}\\t{n}\\n')
""",
}
COMMON = STUBS["good"].split("keep = ")[0]
STUBS["order"] = COMMON + """
keep = recs[:3]
with open(os.path.join(out, f'pred_{tool}.plasmid.fasta'), 'w') as f:
    for n, s in keep: f.write(f'>{n}\\n{s}\\n')
"""
STUBS["name"] = COMMON + """
keep = sorted(recs)[:3]
with open(os.path.join(out, f'pred_{tool}.plasmid.fasta'), 'w') as f:
    for n, s in keep: f.write(f'>{n}\\n{s}\\n')
"""
STUBS["strand"] = COMMON + """
keep = [(n, s) for n, s in recs if s[0] == 'A']
with open(os.path.join(out, f'pred_{tool}.plasmid.fasta'), 'w') as f:
    for n, s in keep: f.write(f'>{n}\\n{s}\\n')
"""
STUBS["bins"] = COMMON + """
keep = [(n, s) for n, s in recs if len(s) < 3000]
with open(os.path.join(out, f'pred_{tool}.plasmid.fasta'), 'w') as f:
    for n, s in keep: f.write(f'>{n}\\n{s}\\n')
with open(os.path.join(out, f'pred_{tool}.bins.tsv'), 'w') as f:
    f.write('bin_id\\tsequence_id\\n')
    for i, (n, s) in enumerate(keep): f.write(f'bin_{i % 2 if s[1] == "A" else 5}\\t{n}\\n')
"""
STUBS["threads"] = COMMON + """
threads = int(sys.argv[4])
keep = [(n, s) for n, s in recs if len(s) < 3000][: (4 if threads == 1 else 3)]
with open(os.path.join(out, f'pred_{tool}.plasmid.fasta'), 'w') as f:
    for n, s in keep: f.write(f'>{n}\\n{s}\\n')
"""
STUBS["random"] = COMMON + """
import random
keep = [(n, s) for n, s in recs if random.random() < 0.5]
with open(os.path.join(out, f'pred_{tool}.plasmid.fasta'), 'w') as f:
    for n, s in keep: f.write(f'>{n}\\n{s}\\n')
"""
STUBS["fails"] = "import sys\nsys.exit(3)\n"


def make_assembly(path):
    rng = random.Random(7)
    lengths = [900, 1200, 1500, 2100, 2600, 4200, 5200, 6100]  # some below, some above the 3000 stub threshold
    recs = []
    for i, n in enumerate(lengths):
        body = "".join(rng.choice("ACGT") for _ in range(n - 2))
        recs.append((f"contig_{chr(ord('a') + i)}", "A" + body + "A"))  # starts and ends with A: a flip changes the first base
    ma.write_fasta(path, recs)
    return recs


def audit_tool(tmp, stub, extra=""):
    script = os.path.join(tmp, f"stub_{stub}.py")
    with open(script, "w") as fh:
        fh.write(STUBS[stub])
    asm = os.path.join(tmp, "asm.fasta")
    if not os.path.isfile(asm):
        make_assembly(asm)
    out = os.path.join(tmp, f"out_{stub}")
    cmd = f"{sys.executable} {script} {{assembly}} {{outdir}} {{tool}}{extra}"
    done = subprocess.run([sys.executable, SCRIPT, "audit", "--assembly", asm, "--tool", stub, "--tool-cmd", cmd,
                           "--out-dir", out], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    rows = list(csv.DictReader(open(os.path.join(out, "benchmark.metamorphic.tsv"), newline=""), delimiter="\t"))
    summary = list(csv.DictReader(open(os.path.join(out, "benchmark.metamorphic.summary.tsv"), newline=""), delimiter="\t"))
    return {r["transform"]: r for r in rows}, summary[0]


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    # --- the building blocks
    check("reverse complement of a mixed-case IUPAC string", ma.revcomp("AACCGGTTRYn") == "nRYAACCGGTT")
    check("a sequence and its reverse complement share one canonical form", ma.canonical("AAACCG") == ma.canonical(ma.revcomp("AAACCG")))
    a = {"x": "1", "y": "1", "z": "2"}
    check("partition agreement ignores bin names", ma.partition_agreement(a, {"x": "p", "y": "p", "z": "q"}) == 1.0)
    check("partition agreement drops when the grouping differs", ma.partition_agreement(a, {"x": "p", "y": "q", "z": "q"}) < 1.0)

    with tempfile.TemporaryDirectory() as tmp:
        asm = os.path.join(tmp, "asm.fasta")
        recs = make_assembly(asm)
        original = dict(recs)
        variants = ma.make_variants(asm, os.path.join(tmp, "v"), seed=3)
        check("four variants are written", sorted(variants) == ["combined", "rename", "reorder", "revcomp"])
        check("the order variant changes the order but not the content",
              [n for n, _ in ma.read_fasta(variants["reorder"][0])] != [n for n, _ in recs]
              and {variants["reorder"][1][n]: s for n, s in ma.read_fasta(variants["reorder"][0])} == original)
        flipped = {variants["revcomp"][1][n]: s for n, s in ma.read_fasta(variants["revcomp"][0])}
        n_flipped = sum(flipped[k] != original[k] for k in original)
        check("the strand variant flips some contigs, and only to their reverse complement",
              0 < n_flipped < len(original) + 1 and all(flipped[k] in (original[k], ma.revcomp(original[k])) for k in original))
        check("the name variant gives every contig a new name that maps back",
              all(n != variants["rename"][1][n] for n in variants["rename"][1]) and set(variants["rename"][1].values()) == set(original))
        check("the same seed gives the same variants", ma.make_variants(asm, os.path.join(tmp, "v2"), seed=3)["combined"][1] == variants["combined"][1])

        # --- the audit on stub tools
        rows, summary = audit_tool(tmp, "good")
        check("an invariant tool is identical under every transform", all(r["status"] == "identical" for r in rows.values()) and len(rows) == 5)
        check("an invariant tool has stability 1.0 and no breaking transform", summary["stability_score"] == "1.0000" and summary["breaking_transforms"] == "none")
        check("its base overlap is 1.0", summary["mean_base_overlap"] == "1.0000")

        rows, summary = audit_tool(tmp, "order")
        check("a tool that takes the first contigs is caught by the reorder and combined variants",
              rows["reorder"]["status"] == "differs_in_calls" and rows["combined"]["status"] == "differs_in_calls")
        check("it is not blamed for the strand change", rows["revcomp"]["status"] == "identical")
        check("its stability is below 1", float(summary["stability_score"]) < 1.0)

        rows, _ = audit_tool(tmp, "name")
        check("a tool that depends on contig names is caught by the rename variant", rows["rename"]["status"] == "differs_in_calls")
        check("it is not blamed for the order change", rows["reorder"]["status"] == "identical")

        rows, _ = audit_tool(tmp, "strand")
        check("a tool that depends on the written strand is caught by the strand variant", rows["revcomp"]["status"] == "differs_in_calls")
        check("a changed call set lowers the base overlap below 1", float(rows["revcomp"]["base_overlap"]) < 1.0 and int(rows["revcomp"]["contigs_changed"]) > 0)

        rows, _ = audit_tool(tmp, "bins")
        check("the same calls grouped differently is reported as a bin difference, not a call difference",
              any(r["status"] == "differs_in_bins" for r in rows.values()) and not any(r["status"] == "differs_in_calls" for r in rows.values()))

        rows, _ = audit_tool(tmp, "threads", " {threads}")
        check("a tool whose answer depends on the thread count is caught by the threads run", rows["threads"]["status"] == "differs_in_calls")
        check("the thread check is skipped when the command has no {threads}", "threads" not in audit_tool(tmp, "good")[0])

        rows, summary = audit_tool(tmp, "fails")
        check("a tool that fails is reported as not_run, not as invariant",
              list(rows) == ["baseline"] and rows["baseline"]["status"] == "not_run" and summary["stability_score"] == "")

        # a random tool must not look invariant (the repeat run exposes it)
        rows, _ = audit_tool(tmp, "random")
        check("a random tool is caught by the repeat run or another transform", any(r["status"] != "identical" for r in rows.values()))

        # --- the compare command
        base_fa = os.path.join(tmp, "b.fasta")
        var_fa = os.path.join(tmp, "v.fasta")
        mp = os.path.join(tmp, "map.tsv")
        ma.write_fasta(base_fa, [("c1", "ACGT" * 10)])
        ma.write_fasta(var_fa, [("zzz", ma.revcomp("ACGT" * 10))])
        with open(mp, "w") as fh:
            fh.write("variant_id\toriginal_id\nzzz\tc1\n")
        done = subprocess.run([sys.executable, SCRIPT, "compare", "--baseline-fasta", base_fa, "--variant-fasta", var_fa, "--map", mp],
                              capture_output=True, text=True)
        check("compare maps a renamed, flipped answer back and calls it identical", done.returncode == 0 and done.stdout.startswith("identical"))
        done = subprocess.run([sys.executable, SCRIPT, "compare", "--baseline-fasta", base_fa, "--variant-fasta", var_fa],
                              capture_output=True, text=True)
        check("without the map the same answer is a difference (exit 1)", done.returncode == 1 and done.stdout.startswith("differs_in_calls"))

    print("ALL METAMORPHIC AUDIT CHECKS PASSED" if ok else "METAMORPHIC AUDIT CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
