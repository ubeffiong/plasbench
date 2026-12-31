# Quick start

One route: Ubuntu or WSL with conda. Other routes are in [INSTALL](../INSTALL.md); only Linux, WSL and the container are tested.

## 1. See it work (no tools, no downloads)

```bash
git clone https://github.com/ubeffiong/plasbench && cd plasbench
bash install.sh
conda activate plasbench
plasbench demo
```

Open `results_demo/benchmark.report.html`. **The demo data are synthetic: no number in it says anything about a real tool.**

## 2. Run three real tools on ten isolates

First read where the cohort came from and what it can show: `plasbench cohorts info public-v1` (origin, why and how it was chosen, independence, limits).

```bash
plasbench install-tools core --yes     # MOB-suite, Platon, plasmidSPAdes and their databases (several GB)
plasbench check
plasbench run --cohort public-v1 --threads 8
```

Allow hours, and tens of GB of disk. The same command resumes after an interruption.

Which tools PlasBench covers (reconstruction, classification, baselines, the metagenomics track), how far each has been checked, and which were tried and not built: [TOOL_COVERAGE.md](TOOL_COVERAGE.md).

## 3. Read the result, in this order

| File in `results/` | Question it answers |
|---|---|
| `benchmark.output_validation.tsv` | Are the numbers possible at all? An `error` row means stop |
| `benchmark.evidence_status.md` | **Which statements may you make from this run?** Only those marked `yes` |
| `benchmark.leaderboard.md` | Ranks within each task and input track, with warnings |
| `benchmark.report.html` | Per-isolate detail and figures |
| `run_manifest.json` | Versions, settings, databases, scoring version and run id |

A ranking marked **provisional** is not a result. A leader with `leader_confirmed_strict = no` must not be called best.
Ten isolates cannot support a comparison between tools.

## 4. If something fails

```bash
plasbench status            # what is running or stopped, and why
plasbench diagnose
plasbench issue-report      # a redacted report to attach to an issue
```

### Reading the Bins view

Open the report and choose **Bins**. Filter by isolate, tool or summary, click a column heading to sort, and click a bin to open its drawer (the address records which bin, so a link opens it). A flag is a thing to look at, not a verdict: the rules are uncalibrated, and a check marked as using the tool's own evidence cannot confirm that tool. A blank or "not measured" means the evidence was missing, never zero.

## 5. Keep it reproducible

```bash
plasbench analysis archive-run create --results-dir results --data-dir data --sample-sheet <sheet.tsv> --out run-archive
plasbench analysis archive-run rebuild run-archive
```

## Insertion sequences (optional, described and never scored)

```bash
plasbench analysis --list                                              # every insertion sequence analysis starts with is- (and mobile-context)
```

With a benchmark run, set `ANNOTATE_WITH_ISESCAN=1` (and `ISFINDER_FASTA=your_file.fna`) to add the report section. All commands: [INSERTION_SEQUENCES.md](INSERTION_SEQUENCES.md).

To see whether repeats, rather than the tool, explain a loss (identical IS copies, fragmentation around them, resistance gene linkage), a run with IS calls adds the **Repeat complexity and reconstruction** report section on its own (`RUN_REPEAT_AWARE=0` turns it off); from finished results: `plasbench analysis repeat-aware all --results-dir results --data-dir data --samples sheet.tsv --scores results/scores.tsv --out-prefix results/benchmark`.

To see which tools repeat each other's evidence and which plasmid contigs several independent kinds of evidence agree on, stage 6 writes the tool agreement tables and the report's **Tool agreement** section on its own (`RUN_CONSENSUS_EVIDENCE=0` turns it off); from finished results: `plasbench analysis consensus-evidence --results-dir results`. To score a fused prediction beside its parent tools, set `RUN_CONSENSUS_K=1` (and the parents must have run); it appears in `benchmark.derived_arm.tsv` and the report, never in the ranking. Method and limits: [CONSENSUS.md](CONSENSUS.md).

## Metagenomic communities (experimental, separate track)

```bash
plasbench install-tools metagenomics
plasbench meta init-sheet --reads-dir reads/ --out meta_samples.tsv
plasbench run --mode meta -s meta_samples.tsv --meta-tools genomad --study meta-first
```

Without truth, outputs are kept for review and nothing is ranked. To try it with known answers, see
[METAGENOMICS.md](METAGENOMICS.md#start-to-finish-with-a-simulated-community).
