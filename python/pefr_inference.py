#!/usr/bin/env python3
"""
pefr_inference.py -- the whole reference-free inference chain on one results folder, in order (docs/PEFR.md, README "Phase four"). It runs, as the scripts they are:

  1. pefr_evidence   corrected depth, per-junction likelihoods and masks, k-mer completeness of the mapped reads, GC consistency, cross-isolate recurrence
  2. pefr_structure  the graph-level cycle model, long-read bridges and Hi-C cohesion where those reads exist, the conditional reconstruction
  3. pefr_audit      six claims per prediction as states, identifiability, alternatives, next steps, ablation and sensitivity
  4. pefr_posterior  five explanations scored against each other, with the log10 Bayes factor for plasmid against the rest and abstention
  5. pefr_export     equivalence_classes.json and bandage_nodes.csv for every isolate with a graph

It needs the reference-free evidence table (stage 6 writes it; `plasbench analysis reference-free-evidence` makes it). Each step reads only what the earlier ones wrote, changes no score, and a step
that fails is named while the others still run. Stage 6 does the same steps one by one (RUN_PEFR_EVIDENCE, RUN_PEFR_STRUCTURE, RUN_PEFR_AUDIT, RUN_PEFR_POSTERIOR, RUN_PEFR_EXPORT); this is the same
chain for a folder you already have.

  pefr_inference.py --results-dir results --data-dir data --sample-sheet samples.tsv [--no-long-reads] [--no-hic] [--no-reads] [--labels labels.tsv]

With --labels (sample, tool, hypothesis) it also writes the held-out calibration and the target-decoy table.
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pefr_guard import guarded  # noqa: E402
import pefr_audit  # noqa: E402
import pefr_evidence  # noqa: E402
import pefr_export  # noqa: E402
import pefr_posterior  # noqa: E402
import pefr_structure  # noqa: E402


def run(args):
    prefix = args.out_prefix or str(Path(args.results_dir) / "benchmark")
    base = ["--results-dir", args.results_dir]
    common = ["--out-prefix", prefix]
    evidence = ["--evidence", prefix + ".reference_free_evidence.tsv"]
    both = ["--in-prefix", prefix]
    sheet = ["--sample-sheet", args.sample_sheet] if args.sample_sheet else []
    steps = [("evidence", pefr_evidence.main, base + ["--data-dir", args.data_dir] + sheet + common + evidence + (["--no-reads"] if args.no_reads else [])),
             ("structure", pefr_structure.main, base + ["--data-dir", args.data_dir] + sheet + common + evidence + (["--no-long-reads"] if args.no_long_reads else []) + (["--no-hic"] if args.no_hic else [])),
             ("audit", pefr_audit.main, base + both + common),
             ("posterior", pefr_posterior.main, ["score"] + base + both + common)]
    if args.labels:
        steps += [("calibration", pefr_posterior.main, ["calibrate"] + base + both + common + ["--labels", args.labels]),
                  ("decoy", pefr_posterior.main, ["decoy-fdr"] + base + both + common + ["--labels", args.labels])]
    steps.append(("export", pefr_export.main, base + ["--data-dir", args.data_dir] + common))
    failed = []
    for name, fn, argv in steps:
        try:
            code = fn(argv)
        except SystemExit as exit_:
            code = exit_.code or 0
        except Exception as error:                     # one step failing must not stop the others
            print(f"pefr_inference: step {name} failed: {error}", file=sys.stderr)
            code = 1
        if code:
            failed.append(name)
            print(f"pefr_inference: step {name} did not finish (exit {code}); the steps after it that need its tables will say so", file=sys.stderr)
    print("pefr_inference: " + ("all steps finished" if not failed else "steps with a problem: " + ", ".join(failed)) + f" -> {prefix}.pefr_*.tsv (descriptive; not a score)", file=sys.stderr)
    return 1 if failed else 0


@guarded
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--sample-sheet")
    parser.add_argument("--out-prefix", help="default: <results-dir>/benchmark")
    parser.add_argument("--no-reads", action="store_true", help="skip the read mapping (junctions, masks, k-mer completeness)")
    parser.add_argument("--no-long-reads", action="store_true")
    parser.add_argument("--no-hic", action="store_true")
    parser.add_argument("--labels", help="TSV of sample, tool, hypothesis for predictions whose explanation is known: also calibrates and writes the target-decoy table")
    args = parser.parse_args(argv)
    if not Path(args.out_prefix or str(Path(args.results_dir) / "benchmark")).parent.exists():
        print(f"pefr_inference: {args.results_dir} does not exist", file=sys.stderr)
        return 2
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
