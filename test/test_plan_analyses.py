#!/usr/bin/env python3
"""plan_analyses.py: each analysis of the plan runs when its inputs exist, is skipped with a reason when they do not, a failure is written down and stops nothing, and every analysis the plan names is in the wiring registry."""
import csv
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import plan_analyses as pa  # noqa: E402

SCRIPT = ROOT / "python" / "plan_analyses.py"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def tsv(path, header, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        f.write("\t".join(header) + "\n" + "".join("\t".join(str(x) for x in r) + "\n" for r in rows))


rng = random.Random(7)
dna = lambda n: "".join(rng.choice("ACGT") for _ in range(n))

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    R, D = tmp / "results", tmp / "data"
    samples = [f"s{i}" for i in range(6)]
    score_rows, sheet_rows = [], []
    for i, s in enumerate(samples):
        chrom, plasmid = dna(6000), dna(3000)
        (D / s).mkdir(parents=True)
        (D / s / "reference.fna").write_text(f">chr\n{chrom}\n>p1\n{plasmid}\n")
        tsv(D / s / "truth.tsv", ["sequence_id", "molecule_type", "length"], [("chr", "CHROMOSOME", 6000), ("p1", "PLASMID", 3000)])
        tsv(D / s / "truth_features.tsv", ["sequence_id", "start", "end", "feature_type", "label"], [("p1", 100, 400, "replicon", "IncF"), ("p1", 600, 900, "mob", "MOBF")])
        for tool, good in (("toolA", True), ("toolB", i % 2 == 0)):
            (R / s).mkdir(parents=True, exist_ok=True)
            (R / s / f"pred_{tool}.plasmid.fasta").write_text(f">c1\n{plasmid if good else dna(1500)}\n")
            tsv(R / s / f"{tool}.per_plasmid.tsv", ["sequence_id", "completeness", "recovered"], [("p1", 0.95 if good else 0.1, 1 if good else 0)])
            (R / s / f"{tool}.pred_vs_ref.paf").write_text(f"c1\t3000\t0\t3000\t+\tp1\t3000\t0\t3000\t3000\t3000\t60\n" if good else "")
            score_rows.append((s, tool, "short_read", 0.95 if good else 0.1))
        score_rows.append((s, "baseline_all", "short_read", 0.4))
        sheet_rows.append((s, f"PRJ{i}", "2018-01-01" if i < 3 else "2025-01-01"))
    tsv(R / "scores.tsv", ["sample", "tool", "analysis_track", "f1"], score_rows)
    tsv(tmp / "samples.tsv", ["sample_id", "bioproject", "truth_release_date"], sheet_rows)

    def run(*extra):
        r = subprocess.run([sys.executable, str(SCRIPT), "--results-dir", str(R), "--data-dir", str(D), "--scores", str(R / "scores.tsv"), "--sample-sheet", str(tmp / "samples.tsv"),
                            "--axiom-trials", "50", *extra], capture_output=True, text=True)
        rows = {x["analysis"]: x for x in csv.DictReader(open(R / "benchmark.plan_analyses.tsv"), delimiter="\t")} if (R / "benchmark.plan_analyses.tsv").is_file() else {}
        return r, rows

    r, rows = run()
    check("it runs and writes the status table", r.returncode == 0 and rows, r.stderr + r.stdout[-500:])
    ran = {n for n, x in rows.items() if x["status"] == "ran"}
    check("the analyses that need only scores, a sheet, truth and predictions ran",
          {"metric-axioms", "tool-cards", "irt-rank", "rank-equivalence", "baseline-skill", "deposition-split", "plasmid-lineage", "difficulty-model", "ladder", "epi-fidelity", "class-agreement"} <= ran,
          {n: (x["status"], x["reason"]) for n, x in rows.items() if x["status"] != "ran"})
    check("their tables exist", all((R / f"benchmark.{t}.tsv").is_file() for t in ("irt_rank", "baseline_skill", "deposition_split", "ladder", "epi_fidelity", "class_agreement", "difficulty_model", "plasmid_lineage")))
    skipped = {n: x["reason"] for n, x in rows.items() if x["status"] == "skipped"}
    check("what lacks an input is skipped with the reason named, not run on nothing", "no truth ledger" in skipped.get("truth-ledger", "") and "plsdb_novelty" in skipped.get("generalisation-curve", "")
          and "cost_accuracy" in skipped.get("cost-estimate", "") and "records.tsv" in skipped.get("selective-prediction", ""), skipped)
    check("no failure on a healthy run", not [n for n, x in rows.items() if x["status"] == "failed"], {n: x["reason"] for n, x in rows.items() if x["status"] == "failed"})
    check("the scratch folder is removed", not (R / ".plan_analyses").exists())
    check("the ladder weights the payload the truth files name", any(line.split("\t")[10] for line in (R / "benchmark.ladder.tsv").read_text().splitlines()[1:]))
    check("every analysis a run starts has a status row", set(rows) >= {n for n, (how, why) in pa.WIRING.items() if how == "stage6" and "own stage-6 job" not in why and n != "plan-analyses"},
          {n for n, (how, why) in pa.WIRING.items() if how == "stage6" and "own stage-6 job" not in why and n != "plan-analyses"} - set(rows))
    os.environ["PLASMIDEC_MIN_LENGTH"] = "1000"
    check("a tool's own length filter is passed on, and an unknown one is not guessed", pa.min_length_args(["plasmidec", "mob_recon"]) == ["--min-length", "plasmidec=1000"])
    check("relaxase features written as mob by annotate_reference.py are compared as mobility",
          any(x["kind"] == "mobility" and x["labelled_plasmids"] == "6" for x in csv.DictReader(open(R / "benchmark.class_agreement.tsv"), delimiter="\t")))
    check("baseline_ rows are not run as tools", "baseline_all" not in (R / "benchmark.ladder.tsv").read_text())

    # the ledger chain: one contested replicon, re-scored through the real scorer
    tsv(D / "truth_ledger.tsv", ["sample_id", "replicon_id", "reviewer", "decided_utc", "sequence_present", "plasmid_status", "topology", "ambiguity_flags", "technologies", "independent_technologies", "notes"],
        [("s0", "p1", "r1", "2026-12-01", "confirmed", "plasmid", "unknown", "review", "nanopore", 1, ""), ("s0", "p1", "r2", "2026-12-02", "confirmed", "chromosome", "unknown", "review", "nanopore", 1, "")])
    ledger_chain = ("truth-ledger", "boundary-classes", "boundary-stratum", "truth-uncertainty", "ledger-readings")
    r, rows = run("--only", ",".join(ledger_chain))
    check("with a ledger each step runs and has its own status row: ledger, boundary classes, stratum, uncertainty, readings and the region",
          [rows.get(n, {}).get("status") for n in ledger_chain] == ["ran"] * 5 and all((R / f"benchmark.{t}.tsv").is_file() for t in ("truth_ledger", "boundary_classes", "boundary_stratum", "truth_uncertainty", "ledger_variants", "truth_region_ledger", "rank_stability_ledger")),
          (rows, [p.name for p in R.glob("benchmark.*")]))
    check("tables that name a tool carry its analysis track", all("analysis_track" in (R / f"benchmark.{t}.tsv").read_text().splitlines()[0] for t in ("ladder", "ladder_summary", "epi_fidelity", "class_agreement", "difficulty_model", "boundary_stratum")))

    # a failing analysis is written down and stops nothing
    (D / "truth_ledger.tsv").write_text("not\ta ledger\n")
    r, rows = run("--only", "truth-ledger,truth-uncertainty,tool-cards")
    check("a broken input fails that analysis with its reason, and the next analysis still runs",
          rows["truth-ledger"]["status"] == "failed" and rows["truth-ledger"]["reason"] and rows["tool-cards"]["status"] == "ran" and r.returncode == 0, rows)
    check("a step that needs the failed ledger is skipped, not run on the earlier table", rows["truth-uncertainty"]["status"] == "skipped" and "truth-ledger failed" in rows["truth-uncertainty"]["reason"], rows["truth-uncertainty"])
    r, rows = run("--only", "ladder", "--max-plasmids", "3")
    check("a pooled pairwise analysis over the limit is skipped, saying to run it per isolate", rows["ladder"]["status"] == "skipped" and "per isolate" in rows["ladder"]["reason"], rows["ladder"])
    r, rows = run("--skip", "ladder,epi-fidelity,class-agreement,truth-ledger")
    check("--skip leaves an analysis out of the table", "ladder" not in rows and "irt-rank" in rows)

# every analysis with a claim tier is in the wiring registry, and the registry names only real commands
sys.path.insert(0, str(ROOT))
from plasbench import cli  # noqa: E402
tiers = [l.split("\t")[0] for l in (ROOT / "config" / "claim_tiers.tsv").read_text().splitlines() if l and not l.startswith("#")][1:]
check("every analysis with a claim tier is in the wiring registry", not [t for t in tiers if t not in pa.WIRING], [t for t in tiers if t not in pa.WIRING])
check("the registry names only commands that exist", not [n for n in pa.WIRING if n not in cli.ANALYSES], [n for n in pa.WIRING if n not in cli.ANALYSES])
check("docs/PLAN_WIRING.md is the registry rendered (python3 python/plan_analyses.py --write-doc)", (ROOT / "docs" / "PLAN_WIRING.md").read_text(encoding="utf-8") == pa.render_wiring())
check("every manual entry says why a run does not start it", all(why for how, why in pa.WIRING.values() if how == "manual"))
check("every recipe's analysis is in the registry", all(name in pa.WIRING for name, _ in pa.recipes(pa.Context(type("A", (), dict(results_dir=str(ROOT), data_dir=None, scores="x", sample_sheet=None, ledger=None, max_plasmids=1, axiom_trials=1))()))), "")

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL PLAN ANALYSES TESTS PASSED")
