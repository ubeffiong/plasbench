#!/usr/bin/env python3
"""
model_validation_report.py -- writes docs/MODEL_VALIDATION.md: what each evaluation-side number means, where it is calibrated, the gates it must pass, and which models are withheld on the data that ships

Generated from config/model_gates.tsv, docs/calibration_gate_simulation.tsv and the cohort sheets under cohorts/, so the document cannot say something the gates and the data do not. The wording rules are the project's:
a probability is "empirically calibrated under stated conditions"; a bound is marginal over units drawn like the calibration set; nothing is "guaranteed"; a model that cannot be fitted says so.

    model_validation_report.py            # rewrite docs/MODEL_VALIDATION.md
    model_validation_report.py --check    # exit 1 when the committed document is out of date

Standard library only; the same inputs give the same bytes.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibration_tools as ct  # noqa: E402
from aggregate_results import sample_clusters  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "MODEL_VALIDATION.md")
COHORTS = (
    ("cohorts/public-v1.tsv", "cohort 1: the real tool run that ships (`results_real_cohort1`)"),
    ("cohorts/proposed-independent-v1.tsv", "the independent-truth cohort, designed and not yet run"),
    ("cohorts/negative-controls-v1.tsv", "negative controls, designed"),
    ("cohorts/evaluation-study-v1.tsv", "the large evaluation study sheet, designed"),
)
# name, command, what the number means, assumptions, the gates that decide whether it is reported, the data it needs
MODELS = (
    ("consensus_calibration", "consensus-calibration",
     "The share of each consensus tier that really is plasmid, with a cluster-bootstrap interval, and an out-of-fold calibrated probability from the share of independent families that call a contig plasmid.",
     "Contigs that carry a tier and a truth label; the calibrator never sees the contig's genus nor any cluster shared with it; the calibration contigs resemble the new ones (a distance test abstains when they do not).",
     ("min_clusters", "min_organisms", "isotonic_min_points", "isotonic_min_clusters", "stratum_min_points", "ambiguous_band", "domain_quantile"),
     "benchmark.consensus_contigs.tsv with truth labels, and the sample sheet"),
    ("latent_class_tools", "latent-class-tools",
     "How often each independent evidence family is wrong on contigs that at least one tool called plasmid, estimated from the votes alone. Conditional on that selection; not a population error rate.",
     "Families err independently given the true class (tested pairwise); at least three families; the votes are the only data.",
     ("min_clusters", "latent_min_families", "latent_min_votes", "latent_dependence_z", "latent_shrink_m", "ambiguous_band"),
     "benchmark.consensus_contigs.tsv"),
    ("repeat_depth_decomposition", "repeat-depth",
     "Every whole-number assignment of copies of a repeat to molecules that its read depth supports, with relative likelihoods and ranges. Equal-depth molecules give `underdetermined`.",
     "Depth is roughly the sum of the copies; a relative standard deviation of the measurement; a repeat's reads map where they belong.",
     ("repeat_rel_sd", "repeat_nmax", "repeat_margin", "repeat_hard_z", "repeat_huber_delta", "repeat_work_limit"),
     "a repeat's depth and the molecules' depths"),
    ("conformal_confidence", "conformal-confidence",
     "A reliability lower bound for a reconstruction without a reference: of units like these with a reported reliability of at least X, at least 95 percent were that reliable. Marginal, never guaranteed.",
     "Units are drawn like the calibration units; strata and independence clusters are the protection; the reference-free predictor of the loss is an input.",
     ("conformal_alpha", "conformal_min_units", "conformal_stratum_min_units", "conformal_stratum_min_clusters", "conformal_coverage_se"),
     "a calibration table with predicted and observed loss, plus a held-out table to audit coverage"),
    ("feature_model_comparison", "feature-models",
     "Whether a non-linear model predicts recovery from features a tool never sees better than the ridge baseline, out of fold, with an interval of the improvement that excludes zero.",
     "Leave-one-group-out; the groups are lineages or independence clusters; fixed rounds, no early stopping on the data judged.",
     ("min_clusters", "feature_boost_rounds", "feature_adopt_resamples"),
     "a feature table with an outcome and a group"),
    ("model_ablation", "model-ablation",
     "Whether each layer beats the simplest baseline that applies on the same labelled contigs, overall and in the worst genus; a layer that does not is reported as `does_not_add_value`.",
     "Labelled contigs that somebody called plasmid; independence clusters resampled; abstentions counted.",
     ("min_clusters", "stratum_min_points"),
     "benchmark.consensus_contigs.tsv with truth labels"),
)


def fmtv(value):
    return ct.fmt(value, 6) if isinstance(value, float) else str(value)


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in row) + " |" for row in rows]
    return out


def simulation_summary():
    rows = ct.read_simulation(os.path.join(ROOT, "docs", "calibration_gate_simulation.tsv"))
    grid = sorted({int(r["n_train"]) for r in rows})
    mean = {}
    for r in rows:
        mean.setdefault((int(r["n_train"]), r["method"]), []).append(float(r["mean_ece"]))
    lines = []
    for n in grid:
        cell = {m: sum(v) / len(v) for (g, m), v in mean.items() if g == n}
        lines.append((n, ct.fmt(cell["uncalibrated"], 3), ct.fmt(cell["platt"], 3), ct.fmt(cell["isotonic"], 3), "isotonic" if cell["isotonic"] <= cell["platt"] + 0.005 else "Platt"))
    return lines, ct.derive_isotonic_gate(rows)


def build():
    gates = ct.load_gates()
    rows_g = read_tsv_rows(os.path.join(ROOT, "config", "model_gates.tsv"), missing=list)
    sim, derived = simulation_summary()
    L = []
    L.append("# Evaluation-side models: what each number means, and when it is withheld")
    L.append("")
    L.append("Generated by `python python/model_validation_report.py` from `config/model_gates.tsv`, `docs/calibration_gate_simulation.tsv` and the cohort sheets; do not edit by hand "
             "(`--check` fails when it is out of date). These models sit beside the benchmark. None of them reads a scorer or changes `scores.tsv`, a rank, an endpoint or `config/prereg.tsv`; "
             "`test/test_models_neutrality.py` checks that.")
    L.append("")
    L.append("## Wording rules")
    L.append("")
    L.append("* A calibrated probability is **empirically calibrated under stated conditions** (a stratum, a size, a number of independent clusters). It is not an \"85 percent true chance\" outside them.")
    L.append("* A reliability bound is **marginal** over units drawn like the calibration set: \"of held-out units with a reported reliability of at least X, at least 95 percent were that reliable\". "
             "It is never described as guaranteed precision.")
    L.append("* A model that cannot be fitted says so (`too_few_clusters`, `underdetermined`, `out_of_domain_uncalibrated`, `withheld`) and carries no number. An abstention is counted, not dropped.")
    L.append("* A layer that does not beat the simplest baseline is reported as `does_not_add_value` and is not tuned until it passes.")
    L.append("* Simulated data checks that the code works. It says nothing about real plasmid data.")
    L.append("")
    L.append("## The models")
    L.append("")
    L += table(["Module", "Command", "What the number means", "Assumes", "Needs"],
               [(f"`{m}.py`", f"`plasbench analysis {c}`", means, assumes, needs) for m, c, means, assumes, _, needs in MODELS])
    L.append("")
    L.append("## Gates, fixed before any real result")
    L.append("")
    L.append("`config/model_gates.tsv` is append-only. A value is written with its date and its basis before a real result is looked at; a test fails if two rows share a name or if the isotonic size gate "
             "stops agreeing with the committed simulation.")
    L.append("")
    L += table(["Gate", "Value", "Set on", "Basis"], [(f"`{r['gate']}`", fmtv(gates[r["gate"].strip()]), r["set_on"], r["basis"]) for r in rows_g])
    L.append("")
    L.append("### The gates each model reads")
    L.append("")
    L += table(["Module", "Gates"], [(f"`{m}.py`", ", ".join(f"`{g}` = {fmtv(gates[g])}" for g in names)) for m, _, _, _, names, _ in MODELS])
    L.append("")
    L.append("## Isotonic against Platt: the simulation behind `isotonic_min_points`")
    L.append("")
    L.append("Mean expected calibration error over three true curves (identity, sigmoid, step), 60 seeds each, on 5000 fresh test points. Isotonic overfits small samples, so it is allowed only from the first "
             f"n at which it stays within 0.005 of Platt for every larger n: **{derived if derived is not None else 'never'}** (`isotonic_min_points` = {fmtv(gates['isotonic_min_points'])}).")
    L.append("")
    L += table(["Training points", "Uncalibrated", "Platt", "Isotonic", "Lower error"], sim)
    L.append("")
    L.append("## What the data that ships can support")
    L.append("")
    L.append(f"A fitted model needs at least {int(gates['min_clusters'])} independence clusters (a BioProject, else a source study, else the isolate) and {int(gates['min_organisms'])} organisms before it reports a number. "
             "The sheets in the repository:")
    L.append("")
    cohort_rows = []
    for path, what in COHORTS:
        full = os.path.join(ROOT, path)
        clusters, column = sample_clusters(full)
        n, k = len(clusters), len(set(clusters.values()))
        state = "meets the cluster gate" if k >= gates["min_clusters"] else "below the cluster gate: every fitted model is `too_few_clusters`"
        cohort_rows.append((f"`{path}`", what, n, k, column or "isolate", state))
    L += table(["Sheet", "What it is", "Isolates", "Clusters", "Cluster column", "Against the gate"], cohort_rows)
    L.append("")
    L.append("A sheet that meets the gate is not a result: the cohort has to be run, truth labels attached and the analyses executed. Until then the table above is the whole answer to \"how reliable is it?\": "
             "counts and withheld statuses, not probabilities.")
    L.append("")
    L.append("## Reproducing it")
    L.append("")
    L.append("```bash")
    L.append("python python/calibration_tools.py --check-gates          # the gate file against the committed simulation")
    L.append("python python/model_validation_report.py --check          # this document against its sources")
    L.append("python test/test_models_neutrality.py                     # no scorer imports a layer; no existing file changes")
    L.append("```")
    L.append("")
    return "\n".join(L)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="exit 1 when docs/MODEL_VALIDATION.md differs from what the sources produce")
    args = parser.parse_args(argv)
    text = build()
    if args.check:
        current = open(OUT, encoding="utf-8", newline="").read() if os.path.isfile(OUT) else None
        if current != text:
            print("docs/MODEL_VALIDATION.md is out of date: run python python/model_validation_report.py")
            return 1
        print("docs/MODEL_VALIDATION.md is current")
        return 0
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print(f"wrote {os.path.relpath(OUT, ROOT)} ({len(text)} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
