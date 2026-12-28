#!/usr/bin/env python3
"""defect_injection.py: the defects are built as described; damage that stays local is `contained`, damage that spreads is `collateral`."""
import csv
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "defect_injection.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import defect_injection as di  # noqa: E402
import metamorphic_audit as ma  # noqa: E402

COMMON = """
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
"""
LOCAL = COMMON + """
keep = [(n, s) for n, s in recs if len(s) < 3000]
with open(os.path.join(out, f'pred_{tool}.plasmid.fasta'), 'w') as f:
    for n, s in keep: f.write(f'>{n}\\n{s}\\n')
"""
GLOBAL = COMMON + """
lengths = sorted(len(s) for _, s in recs)
mid = len(lengths) // 2
median = lengths[mid] if len(lengths) % 2 else (lengths[mid - 1] + lengths[mid]) / 2
keep = [(n, s) for n, s in recs if len(s) < median]
with open(os.path.join(out, f'pred_{tool}.plasmid.fasta'), 'w') as f:
    for n, s in keep: f.write(f'>{n}\\n{s}\\n')
"""


def make_assembly(path):
    rng = random.Random(9)
    recs = [(f"c{i}", "".join(rng.choice("ACGT") for _ in range(n))) for i, n in enumerate([1000, 1400, 1800, 2200, 2600, 4100, 5000, 6200])]
    ma.write_fasta(path, recs)
    return recs


def audit(tmp, stub, text):
    script = os.path.join(tmp, f"stub_{stub}.py")
    open(script, "w").write(text)
    asm = os.path.join(tmp, "asm.fasta")
    if not os.path.isfile(asm):
        make_assembly(asm)
    out = os.path.join(tmp, f"out_{stub}")
    done = subprocess.run([sys.executable, SCRIPT, "--assembly", asm, "--tool", stub, "--tool-cmd", f"{sys.executable} {script} {{assembly}} {{outdir}} {{tool}}", "--out-dir", out],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return {r["defect"]: r for r in csv.DictReader(open(os.path.join(out, "benchmark.defect_injection.tsv"), newline=""), delimiter="\t")}, done.stdout


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    with tempfile.TemporaryDirectory() as tmp:
        recs = make_assembly(os.path.join(tmp, "a.fasta"))
        seq = dict(recs)
        d = di.make_defects(recs, seed=4)
        check("five defects are built", sorted(d) == sorted(di.DEFECTS))
        new, derived, affected = d["merge"]
        merged_id = next(iter(derived))
        check("merge: the two contigs become one of the summed length", len(affected) == 2 and dict(new)[merged_id] == seq[affected[0]] + seq[affected[1]] and len(new) == len(recs) - 1)
        new, derived, affected = d["split"]
        c = affected[0]
        check("split: one contig becomes two halves that rejoin to the original", dict(new)[f"{c}__a"] + dict(new)[f"{c}__b"] == seq[c] and len(new) == len(recs) + 1)
        new, derived, affected = d["chimera"]
        a, b = affected
        check("chimera: the first half of one joined to the second half of the other", dict(new)[next(iter(derived))] == seq[a][: len(seq[a]) // 2] + seq[b][len(seq[b]) // 2:])
        new, derived, affected = d["drop"]
        check("drop: one contig is gone and nothing else changed", len(new) == len(recs) - 1 and affected[0] not in dict(new) and all(dict(new)[n] == seq[n] for n, _ in new))
        new, derived, affected = d["contaminant"]
        check("contaminant: two new contigs, the originals untouched", len(new) == len(recs) + 2 and affected == [] and set(derived) == {"contam_1", "contam_2"})
        check("the same seed gives the same defects", di.make_defects(recs, seed=4)["merge"] == d["merge"])
        check("a one-contig assembly can still be split, contaminated, but not merged", sorted(di.make_defects(recs[:1], seed=1)) == ["contaminant", "split"])

        # a tool that judges each contig by its own length: damage stays with the damaged contig
        rows, summary = audit(tmp, "local", LOCAL)
        check("a per-contig tool has no collateral for any defect", all(r["status"] == "contained" for r in rows.values()) and len(rows) == 5)
        check("it is reported as five contained of five", "5 contained, 0 with collateral changes, of 5" in summary)
        check("a dropped contig has no call afterwards", rows["drop"]["called_after"] == "")
        check("contaminant contigs are counted: the 1500 bp ones are called by this tool", rows["contaminant"]["called_after"] == "2")
        check("merging two short contigs past the length limit changes the damaged contigs' call", rows["merge"]["status"] == "contained")

        # a tool whose call depends on the median length of the whole assembly: defects spread
        rows, _ = audit(tmp, "global", GLOBAL)
        check("a whole-input tool shows collateral for some defect", any(r["status"] == "collateral" for r in rows.values()))
        check("the collateral contigs are named", all(r["detail"] for r in rows.values() if r["status"] == "collateral"))
        check("the number of collateral contigs is given", all(int(r["collateral"]) > 0 for r in rows.values() if r["status"] == "collateral"))

        # a failing tool
        rows, _ = audit(tmp, "fails", "import sys\nsys.exit(2)\n")
        check("a tool that fails on the intact assembly is reported as not_run", list(rows) == ["baseline"] and rows["baseline"]["status"] == "not_run")

        asm = os.path.join(tmp, "asm.fasta")
        bad = subprocess.run([sys.executable, SCRIPT, "--assembly", asm, "--tool", "x", "--tool-cmd", "true", "--out-dir", os.path.join(tmp, "o"), "--defects", "melt"], capture_output=True, text=True)
        check("an unknown defect name is refused", bad.returncode == 2)

    print("ALL DEFECT INJECTION CHECKS PASSED" if ok else "DEFECT INJECTION CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
