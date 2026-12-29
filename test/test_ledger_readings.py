#!/usr/bin/env python3
"""ledger_readings.py: tools are re-scored through the real scorer under each reading of the contested replicons; the order can flip; nothing on disk changes; truth_region reads the table."""
import csv
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "python" / "ledger_readings.py"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def tsv(path, header, rows):
    with open(path, "w") as f:
        f.write("\t".join(header) + "\n" + "".join("\t".join(str(x) for x in r) + "\n" for r in rows))


def paf(path, rows):
    with open(path, "w") as f:
        for q, qlen, t, tlen, ts, te in rows:
            f.write(f"{q}\t{qlen}\t0\t{qlen}\t+\t{t}\t{tlen}\t{ts}\t{te}\t{qlen}\t{qlen}\t60\n")


def digest(root):
    h = hashlib.sha256()
    for p in sorted(Path(root).rglob("*")):
        if p.is_file():
            h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    results = tmp / "results"
    for sample in ("s1", "s2"):
        d = results / sample
        d.mkdir(parents=True)
        truth = [("chr", "CHROMOSOME", 10000), ("pA", "PLASMID", 4000)] + ([("pB", "PLASMID", 3000)] if sample == "s1" else [])
        tsv(d / "truth.tsv", ["sequence_id", "molecule_type", "length"], truth)
        # toolX recovers pA only; toolY recovers pA and (in s1) pB
        for tool in ("toolX", "toolY"):
            contigs = [("cA", 4000, "pA", 4000, 0, 4000)] + ([("cB", 3000, "pB", 3000, 0, 3000)] if (tool == "toolY" and sample == "s1") else [])
            paf(d / f"{tool}.pred_vs_ref.paf", contigs)
            (d / f"pred_{tool}.plasmid.fasta").write_text("".join(f">{q}\n{'A' * n}\n" for q, n, *_ in contigs))
    tsv(tmp / "scores.tsv", ["sample", "tool", "analysis_track", "f1"], [(s, t, "short_read", 0) for s in ("s1", "s2") for t in ("toolX", "toolY")])
    tsv(tmp / "ledger.tsv", ["sample_id", "replicon_id", "reviewers", "sequence_present", "plasmid_status", "topology", "flags", "independent_technologies", "tier"],
        [("s1", "pB", 2, "confirmed", "plasmid", "unknown", "cointegrate", 1, "review"), ("s1", "pA", 2, "confirmed", "plasmid", "closed_circular", "none", 2, "confident")])
    tsv(tmp / "variants.tsv", ["sample_id", "replicon_id", "tier", "alternatives"], [("s1", "pB", "review", "chromosome,plasmid")])

    def run(*extra, ledger="ledger.tsv", variants="variants.tsv"):
        r = subprocess.run([sys.executable, str(SCRIPT), "--scores", str(tmp / "scores.tsv"), "--results-dir", str(results), "--ledger-table", str(tmp / ledger), "--variants", str(tmp / variants),
                            "--variants-out", str(tmp / "v.tsv"), "--readings-out", str(tmp / "r.tsv"), *extra], capture_output=True, text=True)
        return r, ({(x["variant"], x["tool"]): x for x in csv.DictReader(open(tmp / "v.tsv"), delimiter="\t")} if r.returncode == 0 else {})

    before = digest(results)
    r, rows = run()
    check("it runs", r.returncode == 0, r.stderr + r.stdout)
    f1 = lambda v, t: float(rows[(v, t)]["mean_value"])
    # s1 baseline (pB a plasmid): X recall 4/7 -> 0.7273, Y 1.0; s2: both 1.0
    check("the baseline is the truth as scored today", abs(f1("baseline", "toolX") - (0.727273 + 1.0) / 2) < 1e-4 and abs(f1("baseline", "toolY") - 1.0) < 1e-6, rows[("baseline", "toolX")])
    check("with pB as the ledger's own answer (plasmid) the primary reading equals the baseline", abs(f1("ledger:primary", "toolX") - f1("baseline", "toolX")) < 1e-9)
    check("with pB not a plasmid the order flips: X is now perfect and Y pays for pB as false positive",
          abs(f1("ledger:none_plasmid", "toolX") - 1.0) < 1e-6 and abs(f1("ledger:none_plasmid", "toolY") - (0.727273 + 1.0) / 2) < 1e-4, (rows[("ledger:none_plasmid", "toolX")], rows[("ledger:none_plasmid", "toolY")]))
    check("every reading has a row per tool, and the sample with nothing contested is scored once and counted", rows[("ledger:none_plasmid", "toolX")]["samples"] == "2", rows[("ledger:none_plasmid", "toolX")])
    check("nothing on disk changed: truth and results are byte-identical, no temp truth left behind", digest(results) == before and not list(results.rglob("*ledger*")))
    readings = list(csv.DictReader(open(tmp / "r.tsv"), delimiter="\t"))
    check("the readings table names the contested replicon on each side", {r["variant"] for r in readings} >= {"ledger:primary", "ledger:all_plasmid", "ledger:none_plasmid"} and
          [r for r in readings if r["variant"] == "ledger:none_plasmid"][0]["not_plasmid"] == "s1/pB", readings)

    # truth_region consumes the table: the order of X and Y is unstable across the plausible truths
    out_region, out_pairs = tmp / "region.tsv", tmp / "pairs.tsv"
    r2 = subprocess.run([sys.executable, str(ROOT / "python" / "truth_region.py"), "--variants", str(tmp / "v.tsv"), "--include", "^(baseline|ledger:.*)$", "--region-out", str(out_region), "--stability-out", str(out_pairs)],
                        capture_output=True, text=True)
    pairs = list(csv.DictReader(open(out_pairs), delimiter="\t")) if r2.returncode == 0 else []
    check("truth_region reads the table and calls the pair unstable", r2.returncode == 0 and pairs and pairs[0]["verdict"] == "unstable", (r2.stderr, pairs))

    tsv(tmp / "variants0.tsv", ["sample_id", "replicon_id", "tier", "alternatives"], [("s1", "pB", "single_technology", "plasmid")])
    r, _ = run(variants="variants0.tsv")
    check("a ledger with nothing contested says so and exits 1", r.returncode == 1 and "nothing to re-score" in r.stderr, r.stderr)

    # with many contested replicons the combinations are sampled, not enumerated
    many = [(f"s1", f"q{i}", "review", "chromosome,plasmid") for i in range(8)]
    tsv(tmp / "variants8.tsv", ["sample_id", "replicon_id", "tier", "alternatives"], many)
    tsv(tmp / "ledger8.tsv", ["sample_id", "replicon_id", "reviewers", "sequence_present", "plasmid_status", "topology", "flags", "independent_technologies", "tier"],
        [("s1", f"q{i}", 2, "confirmed", "ambiguous", "unknown", "review", 1, "review") for i in range(8)])
    r, rows = run("--readings", "6", ledger="ledger8.tsv", variants="variants8.tsv")
    names = {v for v, _ in rows}
    check("above the enumeration limit a fixed number of seeded combinations is scored beside the three named ones", r.returncode == 0 and len([n for n in names if n.startswith("ledger:r")]) == 6, sorted(names))

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL LEDGER READINGS TESTS PASSED")
