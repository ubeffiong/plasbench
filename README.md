<p align="center"><img src="docs/images/plasbench-logo.svg" alt="PlasBench" width="400"></p>

# PlasBench: A Benchmarking Framework for Plasmid Reconstruction Tools

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.22549345.svg)](https://doi.org/10.5281/zenodo.22549345) Every GitHub release is archived on Zenodo; this DOI always points to the latest one, and the Zenodo record lists each version's own DOI.

> **Benchmarking plasmid reconstruction and classification tools against complete reference assemblies.**

> **[Open Plasmid Benchmarking Initiative (OPBI)](https://ubeffiong.github.io/plasbench/)** · the proposed programme PlasBench powers: how to take part.

> **[Open the sample HTML report](https://htmlpreview.github.io/?https://github.com/ubeffiong/plasbench/blob/main/docs/sample_report/benchmark.report.html)** (opens in your browser, nothing to install; Ctrl-click, Cmd-click or middle-click to open it in a new tab). It is the report PlasBench writes, built from the offline demo; the data are synthetic (the report opens with a "Demonstration data" banner), so its numbers are not real results. To open it from a clone instead: [docs/sample_report/benchmark.report.html](docs/sample_report/benchmark.report.html).

**What PlasBench measures** (the full table, with the command, output file, report section and test for each, is [docs/CAPABILITIES.md](docs/CAPABILITIES.md)):

- **Accuracy:** base-level precision, recall and F1; length-weighted binning F1; complete plasmid reconstruction (CPRR); every endpoint with study-clustered intervals and paired tests.
- **Why a reconstruction fails:** PlasEval-style decomposition into extra, missing, split and joined sequence; per-plasmid outcome (perfect, fragmented, merged, partial, missed); chromosome contamination; bin quality tiers; repeat-resolved lower and upper bounds.
- **What the biology changes:** recovery by replicon type, mobility, plasmid size and resistance genes; a multivariable model of the drivers; copy number, repeat content and per-isolate difficulty; scenario tags.
- **What it costs:** runtime, peak memory, CPU use, failure causes and scaling for every tool; a score, reliability and speed trade-off; resource-aware planning.
- **Under which sequencing conditions:** read-depth and read-quality ladders, reads simulated from a real reference, calibration of the statistics by simulation.
- **What it costs, per unit of accuracy:** accuracy per thread-hour with a study-clustered interval, and which tools another tool matches on accuracy, compute and memory.
- **Which tool, for what:** one report section reading those tables together (by plasmid characteristic, how plasmids fail, what it costs, where a tool breaks in a simulated condition), with an evidence word on every cell and no score.
- **Repeats and mobile elements:** whether each copy of a repeated sequence or insertion sequence is kept whole, truncated, missed or unplaceable, whether a resistance gene stays with its mobile context, and a census of insertion sequences in a cohort. Descriptive only: no score or rank changes ([insertion sequences](docs/INSERTION_SEQUENCES.md), [repeat-aware design](docs/REPEAT_AWARE_DESIGN.md)).
- **What is new after v0.6.3 and what is still provisional:** [the draft v0.6.4 notes](docs/releases/v0.6.4.md) (one scoring change, version 3.0; the mobile element, repeat and linkage measures are provisional until a person has reviewed them and they have run on real assembler output).
- **Which taxa the cohorts can speak for:** `plasbench coverage` counts the truth the cohorts hold per taxon, so a conclusion is not applied to a taxon without it.
- **What is not built yet** is listed there too: per-run disk and I/O.

**Every command, with examples, exit codes and what to do when it fails:** [docs/COMMANDS.md](docs/COMMANDS.md), or offline:
`plasbench commands`, `plasbench commands run`, `plasbench commands --search "disk space"`. Without a window (servers, HPC):
[docs/HPC.md](docs/HPC.md), [command-line recipes](docs/CLI_RECIPES.md), [window-to-command table](docs/CLI_PARITY.md), [troubleshooting](docs/TROUBLESHOOTING.md). Large cohorts:
[insertion sequences](docs/INSERTION_SEQUENCES.md), [filters](docs/FILTERS.md), [batches](docs/BATCHES.md), [freeing disk space](docs/CLEANUP.md), [support tools such as MultiQC](docs/SUPPORT_TOOLS.md).

**How it uses your computer or cluster** (what runs in parallel, memory-aware sizing, what to type on a laptop, a server or a cluster): [docs/RESOURCES_AND_PARALLEL.md](docs/RESOURCES_AND_PARALLEL.md).

**Running and operating, by level of experience:** [every option of `plasbench run`, the stages, the arrangements and the checks](docs/RUN_GUIDE.md) · [setup, checks, and the whole life of a run, from beginner to expert, with the failure playbook](docs/OPERATING_RUNS.md) · [every tool: install, switch on, its settings, what to do when it fails](docs/TOOL_COMMANDS.md). **Choosing a cohort:** `plasbench cohorts info NAME` (or the card under the cohort picker of New benchmark) says where a cohort came from, why and how it was selected, and what it can and cannot show; see [4.1](#41-run-a-cohort-that-ships-with-plasbench) and [docs/COHORTS.md](docs/COHORTS.md#about-this-cohort-the-card).

**Docs:** **[Open Plasmid Benchmarking Initiative (OPBI)](https://ubeffiong.github.io/plasbench/)** · **[Run it: step-by-step lab guide](#3-standard-lab-workflow-from-a-new-machine-to-your-first-leaderboard)** · [FAQ](FAQ.md) · [Evaluation framework](#evaluation-framework-outcomes-metrics-and-endpoints) · [Benchmark workflow](#benchmark-workflow) · [Scoring at a glance](#how-scoring-works-at-a-glance) · [Methods](docs/METHODS.md) · [Real-data evaluation](#a-real-data-evaluation-cohort-1) · [Release notes](docs/releases/v0.5.0.md) · [QA result](docs/QA_RESULT_2026_11_18.md) · [Audit status](docs/AUDIT_2026_11_17_STATUS.md)

> **Want to run it?** The dry-lab route is written out command by command in
> **[Section 3: from a new machine to your first leaderboard](#3-standard-lab-workflow-from-a-new-machine-to-your-first-leaderboard)**
> (Steps 1-11: terminal, conda, download, install, databases, NCBI key, first run, reading
> the results). [Section 0](#0-which-route-do-i-take) helps you pick a route (laboratory,
> metagenomic, container, source). Cohort-building and every other command are in
> [Section 4](#4-cohort-studies--every-manipulation-end-to-end).

PlasBench is an Ubuntu-first framework that **benchmarks how well
plasmid-reconstruction tools recover plasmids**, using complete (long-read)
assemblies as ground truth.

**Read support:** the default workflow consumes paired-end short-read FASTQ files
(`*_1.fastq.gz`, `*_2.fastq.gz`), normally Illumina, and that is what a plain
`plasbench run` benchmarks. Long reads (ONT/PacBio) serve two distinct roles:

- **As ground truth** — the complete reference assembly every tool is scored
  against is itself long-read or hybrid. This is true on every run.
- **As a reconstruction input**, for tools that take long reads natively:
  `flye_mob_recon`, `hybracter_long` and `trycycler_mob_recon` (long reads
  alone), and `plassembler` and `hybracter_hybrid` (long + short). Each is
  off by default and switched on individually — see
  [§4.9](#49-long-read-and-hybrid-tools-and-the-circularity-constraint).

Those two roles cannot be filled by the same reads: a tool handed the reads its
own truth was built from is scored against its own input. PlasBench refuses that
by default, which is why the long-read track needs a cohort declaring
independence rather than just a flag. §4.9 covers it in full.

Results are never pooled across these input tracks. Aggregation writes one
leaderboard per track — short-read, long-read and hybrid — and the HTML report
ranks within each, so a tool given long reads is never ranked against one given
only short reads. The combined `benchmark.leaderboard.tsv` holds every track's
table, each ranked within its own track (`analysis_track` column; rank restarts
per track).

**Metagenomics (experimental):** a separate track for mixed communities. It can score your own tool tables, or assemble a community from reads, run tools,
build truth from reference genomes and write its own `metagenomics.report.html`. Its truth, metrics and statistics are its own; it names no overall winner,
makes no host-linkage claim, and several of its tool adapters have not yet been run on real data. Start with
[the metagenomics guide](docs/METAGENOMICS.md), [its standards](docs/METAGENOMIC_STANDARDS.md) and
[what has and has not been validated](docs/METAGENOMIC_VALIDATION.md).

A small physical control: `plasbench materialize-meta-bmock12 --out-dir "$HOME/.local/share/plasbench/metagenomics/controls"` downloads and verifies BMock12's
assembly, graph and gold standard (not its ~64 Gbp of reads). It is chromosome-only truth: it measures false positives, never plasmid recall.

**Start here:** [quick start](docs/QUICKSTART.md) · [which tools are covered and how far each is checked](docs/TOOL_COVERAGE.md) · [what an external review found and what is fixed](docs/REVIEW_STATUS.md) · [architecture](docs/ARCHITECTURE.md) · [settings](docs/SETTINGS.md) · [environment variables outside the settings](docs/ENVIRONMENT_VARIABLES.md) · [tool compatibility](docs/COMPATIBILITY.md)

## Tool coverage

Validation levels: *real binary checked* (a reviewed record of the real program running), *adapter tested* (the output reader is tested with a stand-in; the tool was not run), *run once on one isolate* (the add-on works end to end; it says nothing about tool quality) and *untested*. No tool has a ranked result on an independent cohort yet. The full list, with baselines, the metagenomics track, assemblers and the tools that were tried and not built, is in [docs/TOOL_COVERAGE.md](docs/TOOL_COVERAGE.md).

### Reconstruction tools (binning and reassembly)

Built in (they run by default; the track is the input type):

| Tool | Task | Track | Validation level |
|---|---|---|---|
| MOB-suite (MOB-recon) | binning | short read | real binary checked |
| plasmidSPAdes | reassembly | short read | real binary checked |
| gplas2 (MOB-seeded and external-label variants) | binning | short read | adapter tested |
| plsMD | reassembly | short read | adapter tested |
| PlasBin-Flow (imports its finished output) | binning | short read | adapter tested; never run, needs Gurobi |
| Flye + MOB-recon | binning | long read | adapter tested |
| Trycycler + MOB-recon | binning | long read | adapter tested |
| Hybracter (long-read and hybrid modes) | reassembly | long read, hybrid | adapter tested |
| Plassembler | reassembly | hybrid | untested, needs a real-binary check |

Optional add-ons (off the default path, under `tools.d/available`):

| Tool | Task | Validation level |
|---|---|---|
| SCAPP | reassembly | run once on one isolate (F1 0.055) |
| Recycler | reassembly | run once on one isolate (0 of 1 plasmids recovered) |
| gplasCC | binning | run once on one isolate (F1 0.808) |
| Plasmid Extractor | reassembly | run once on one isolate (recall 0) |
| HyAsP | binning | adapter tested with a stand-in output only |
| PlasMAAG | binning | written, never run (needs about 32 GB RAM) |
| PlasBin-HMF | binning | import only, never run (needs Gurobi) |
| gplas (original) | binning | run once on one isolate (F1 0.758) |
| plasmidID | reassembly | run once on one isolate (F1 0.094) |

### Classification tools (contig labels)

A classifier labels each contig as plasmid or chromosome. It makes no bins, so it is scored per base on the contigs it calls plasmid. All of them are short-read tools (they read the assembly or the assembly graph).

Built in:

| Tool | Task | Track | Validation level | Limits to know |
|---|---|---|---|---|
| Platon | classification | short read | real binary checked | |
| geNomad | classification | short read | adapter tested | |
| PLASMe | classification | short read | adapter tested | |
| RFPlasmid | classification | short read | adapter tested | one model per species or genus |
| PlasmidHunter | classification | short read | adapter tested | |
| Plasmer | classification | short read | adapter tested | needs a custom conda channel and a documented 32 GB RAM minimum |
| PlaScope | classification | short read | adapter tested | E. coli and Klebsiella only |
| PlasmidEC | classification | short read | adapter tested | pre-loaded models for eight species only |
| plASgraph2 | classification | short read | adapter tested | reads the assembly graph; one label per node |
| PlasmidFinder (replicon baseline, through Abricate) | classification | short read | see the add-on row below | marks a contig only when it carries a replicon hit |

Optional add-ons:

| Tool | Task | Validation level |
|---|---|---|
| PlasClass | classification | run once on one isolate (F1 0.562) |
| mlplasmids | classification | run once on one isolate (F1 0.891, Klebsiella pneumoniae model) |
| PlasFlow | classification | run once on one isolate (F1 0.437) |
| Deeplasmid | classification | run once on one isolate (F1 0.602); scored from the log of a real Docker run, because the add-on's own command has not been run end to end |
| PlasmidFinder (full add-on) | classification | run once on one isolate (F1 0.100, precision 1.000, recall 0.053) |

## Where PlasBench is published

| Place | What it gives you | Status on 6 December 2026 |
|---|---|---|
| [GitHub Releases](https://github.com/ubeffiong/plasbench/releases) | Source archive with checksum and component list; the primary download | Current release |
| [Container image (GHCR)](https://github.com/ubeffiong/plasbench/pkgs/container/plasbench) | The same environment on any machine with Docker | Current release |
| [Zenodo (software)](https://doi.org/10.5281/zenodo.22549345) | A permanent DOI to cite; each version has its own | Current release |
| Zenodo (cohort data) | A DOI for the benchmark cohort files | Current release |
| [bio.tools](https://bio.tools/plasbench) | A searchable, standard description | Current release |
| [WorkflowHub](https://workflowhub.eu/workflows/2418) | The scoring workflow as a citable package | Current release |
| Bioconda | One-command installation | Not yet available: [awaiting review](https://github.com/bioconda/bioconda-recipes/pull/72811) |
| BioContainers | Containers built from the Bioconda package, for Nextflow, Snakemake and HPC | Follows Bioconda |
| Galaxy Tool Shed | Align, score and aggregate steps in a web interface | Lists an earlier version; the tools need the Bioconda package |
| OSF Registries | Time-stamped preregistration of the study protocol (not a software download) | **Not yet registered** |

Being listed is not evidence of use, quality or endorsement by these services.

## Research question and what is established

> **How much of the apparent difference between plasmid tools survives independent truth, accounting for failed runs,
> non-independent isolates, species balance and stricter scoring, and which conclusions can a given run support?**

PlasBench is a benchmarking **instrument**. It does not yet hold a result that supports saying one tool is better than
another: the real run shipped here (10 isolates, version 0.2.3) shows only that the pipeline works end to end on real reads.
Its claimed contribution is the integration of evaluation safeguards, not a new metric, dataset or finding. The testable
hypotheses, their decision rules and their registration status are in [the research question](docs/RESEARCH_QUESTION.md);
every run states which claims its evidence supports (`benchmark.evidence_status.md`) and whether each safeguard changed the
ranking (`benchmark.safeguard_ablation.tsv`). What was adopted from earlier benchmarks, and what is still missing, is in
[prior work](docs/PRIOR_WORK_ADOPTION.md).

## Take part: contribute a run

PlasBench is the engine of the proposed **[Open Plasmid Benchmarking Initiative](https://ubeffiong.github.io/plasbench/)** (OPBI). Anyone can take part.

* **After a run**, see what you could contribute and how. It is optional, and nothing is sent unless you choose to:

  ```bash
  plasbench submission offer --results-dir results
  ```

  In the window: **Runs & reports**, then **Submit…** on the run. Signed in to GitHub, a checked bundle can go straight to the
  [submissions repository](https://github.com/ubeffiong/plasbench-submissions); otherwise it goes through Zenodo.
* **The early access pilot** has two helpers: `plasbench peap pack` zips a study's results and logs (secrets and e-mail removed, path columns dropped) for your return, and `plasbench peap draw` gives the 3 to 10 isolates for the optional task T7. See [the pilot guide](docs/initiative/peap/PILOT_GUIDE.md).
* **Data protection:** a submission is public and should be treated as permanent. Never include patient or personal data, or sequences you may not share.
* **The registered comparison** (not yet registered or run): [plan](docs/REGISTRATION_PLAN.md), [how to run it](docs/COHORT_RUN.md),
  [outside rebuild](docs/OUTSIDE_REBUILD.md). Where the project stands: [conditions](docs/FEATURE_FREEZE.md).

## Why PlasBench: merits over ad-hoc tool comparisons

PlasBench does not compete with plasmid-reconstruction tools; it is the common
yardstick for them. Its merits are measured against how tools are usually
compared today: a one-off table in a tool's own paper, or a lab's private script
run on whichever isolates were to hand. The statements below describe what this
repository implements; the **Limits** list says what it does not claim.

| Typical ad-hoc comparison | PlasBench |
|---|---|
| Each tool scored in its own way (contigs called, plasmids recovered, bins matched), so numbers cannot be lined up | One metric for every tool: the prediction is projected onto the complete reference and scored **per reference base** (TP/FP/FN, precision, recall, F1) with primary alignments only, so repeats cannot inflate a claim ([scoring](#how-scoring-works-at-a-glance)) |
| Tools that crash or time out quietly drop out, which flatters hard-isolate performance | A failed run on a plasmid-bearing isolate scores **F1 = 0**, so a tool cannot climb the ranking by failing on hard isolates; resource kills (exit 124/137) can instead be excluded with `--resource-failures exclude`, and either way the count is reported |
| Short-read, long-read and hybrid tools ranked in one list | Separate leaderboards per input track and per task (classification, binning reconstruction, sequence reassembly); results are never pooled across tracks or tasks |
| Isolates from one outbreak or study treated as independent, which narrows confidence intervals | Cluster bootstrap and cluster-wise sign-flip permutation tests (clonal groups from the sample sheet or Mash single-linkage), paired comparisons with Holm correction, and a species-balanced headline |
| A rank with no sense of how fragile it is | Rank-robustness analysis (filters incl. minimum alignment length, the headline endpoints, CPRR thresholds), power analysis, and a significance flag for the leader against the runner-up |
| Tools tested on genomes that were in their training or reference database | Database-overlap screen against each tool's database release date; if dates are missing, the report says leakage was **not assessed** instead of printing a clean-looking zero |
| Truth of unknown quality | Truth tiers with provenance, truth-label audits, a negative-control (zero-plasmid) isolate guard, and an explicit rule that a tool is never scored against reads its own truth was built from |
| "Use tool X" advice from a single average | Recommendations are evidence-gated and **withheld** when coverage of a stratum (species, size band, replicon type) is too thin ([§4.5](#45-recommendations-and-why-they-are-usually-withheld)) |
| Results that cannot be rerun | Pinned conda lock file, container, per-run manifest with tool versions and checksums, deterministic seeds for every resampling step, and an offline synthetic demo (`test/run_demo.sh`) that exercises every stage without downloads |
| One tool, one parser, one script | A registry of 23 integrated tools and three trivial baselines (`config/tool_capabilities.tsv`) behind a single contract, a Galaxy wrapper, and a separate graph-aware metagenomic track with its own three-class truth contract |

**Cost of running it.** The Python analysis stages are cheap next to assembly and
the external tools. After the performance audit (synthetic inputs, one 12-core
Windows machine, single timed runs, so treat as indicative): the exact base-level
precision-recall sweep went from 4.8 s to 0.014 s at 1,600 scored records and now
scales close to linearly; the paired bootstrap and permutation statistics run in
parallel across tool pairs (28 pairs in about 4 s against 15 to 44 s serial before)
and give byte-identical results to the previous implementation. Parallelism is
bounded and checked at the shell level (`MAX_PARALLEL_SAMPLES`,
`MAX_PARALLEL_TOOLS`, with an oversubscription warning). `PLASBENCH_STATS_WORKERS=1`
forces the serial path.

A second audit ([docs/PERFORMANCE_AUDIT.md](docs/PERFORMANCE_AUDIT.md)) then replaced a cubic bin
matcher with a rectangular one (`score_bins.py` on 2,000 one-contig bins: 41.6 minutes → 0.4 s), removed
exact-fraction overhead from the leaderboard statistics (2–4× faster aggregation), indexed and deduplicated
with hash maps where scans were quadratic, streamed reference reads, parallelised ENA downloads (both mates
plus byte ranges, MD5-verified) and stage 6's advisory analyses, reused one minimap2 index per sample, and
fingerprinted tool-result reuse so an upgrade or a changed setting re-runs the tool. The bundled demo runs in
180 s instead of 646 s (WSL Ubuntu), and 527 of its 528 output files are byte-identical; the report differs only
in timestamps. With `THREADS` unset, the cores are now shared across the parallel job slots instead of every job
requesting all of them.

**Maintainability.** The shared scientific definitions (interval coverage and
overlap, single-linkage clustering, Mash sketch size, tool display names) live once
in `python/plasbench_common.py` and are pinned by `test/test_plasbench_common.py`,
so two scorers cannot quietly disagree about what a covered base is. The test
suite is plain scripts (`bash test/run_tests.sh`) and includes an equivalence test
for the incremental precision-recall sweep.

**Limits (what this does not claim).**

- Stage timings for assembly and the external tools have not been measured on a real
  cohort here; they depend on your hardware and cohort and will dominate wall time.
- Scores are only as good as the reference assemblies; the truth tiers and audits
  exist to make that visible, not to remove it.
- Every tool carries a validation tier (real binary checked, adapter tested, untested) and every database a version, source, release date and checksum (blank = not recorded); a weekly workflow runs the real MOB-suite, Platon and plasmidSPAdes on a known plasmid. Shown in *Truth plasmids in tool databases*.
- AMR placement attributes genes by the tool's evaluation task (one-to-one bin matching for binners, best plasmid per record for classifiers and reassemblers; classifiers get no AMR-PRR). It also reports flank context, resistance genes kept together and AMR-PRR; `plasbench promote-amr-truth` turns a reviewed draft into curated AMR truth (name, database version and confirmation required).
- More figures: isolate complexity against performance, an outcome view of the plasmid matrix, identity shading and resistance-region brackets on the circular maps, true/false-positive encodings in the 3D landscape, and an evidence panel under the recommendation.
- Settings new in 0.4, all in `config/config.sh` and recorded in the run manifest: `HEADLINE_INDEPENDENCE`, `HEADLINE_REFERENCE_INDEPENDENCE`, `PLASBENCH_CI_METHOD`, `STATS_VALIDATION_WORKERS`, `HEADLINE_MIN_CLUSTERS`, `ALLOW_PRIMARY_FALLBACK`, `RUN_STATS_VALIDATION`, `STATS_VALIDATION_MODE`, `CHROMID_MIN_BP`, `LARGE_PLASMID_BP`, `AMR_FLANK_BP`, `RUN_RANK_SENSITIVITY` (see the Scientific guide's settings tables).
- A radar fingerprint per analysis track shows each tool's accuracy, recovery, reconstruction, structure, verified sequence, efficiency and reliability as one shape (a picture of the table beside it, not a score).
- The numeric tool x metric heatmap (one block per analysis track) now includes SV-PRR and the predicted-sequence burden columns beside F1, MCC, binning F1 and CPRR.
- The recommender evaluation compares the single best tool, an organism recommender and a feature-conditioned one (nearest similar isolates, truth-free features), with calibration and abstention; an arm adds value only when it beats the single best tool on average and in most of at least three studies.
- A dataset-characterisation table describes every isolate (organism, depth, read quality, assembly, repeat content), marking each column as knowable without a reference or benchmark-only; it appears in the *Isolate difficulty* tab.
- SV-PRR sits beside CPRR in the leaderboard: the share of truth plasmids that are correct and also untouched by an alignment-derived structural call (reported, never ranked, unvalidated).
- The leaderboard reports the burden of predicted sequence that precision does not charge (unmapped, off-truth and multi-mapped shares, and the gap between permissive and strict precision), shown in the report beside strict precision.
- Every metric is registered in `config/metrics.tsv` (rung of a five-step evaluation ladder from detection to biological validity, whether it ranks tools, how well it is grounded, where its column lives); the report shows the ladder and its gaps, and a test keeps the registry, the glossary and the output in step.
- The truth audit flags chromid and integrated-plasmid candidates, very large plasmids, fusions, tandem multimers (dimers and higher) and read-depth anomalies, and lists which tools share a database with the evidence that labelled the truth.
- The committed full run (docs/stats_validation/, 86 scenario rows, 1,000 replicates each, production resampling counts, seed 20261114, all three interval methods and the leaderboard rule) found: the paired tests and the Holm adjustment are calibrated in every structure; the cluster-robust t interval covers 94-96% of a nominal 95% with balanced or moderately unbalanced studies but only 64-79% when one study holds about 60% of the isolates or two hold 80%. The leaderboard therefore falls back to the percentile cluster bootstrap when one study holds more than 30% of the isolates (`PLASBENCH_DOMINANT_SHARE`), which lifts coverage there to 87-91%: better, still below 95%. A dominant species (stratified) reaches 88-93%. No method is adequate for every structure, so the statistical procedures stay provisional and intervals from a cohort dominated by one or two studies are optimistic. Full details: [docs/STATS_VALIDATION.md](docs/STATS_VALIDATION.md).
- The statistics are checked by simulation (`plasbench analysis simulate-validation`, `RUN_STATS_VALIDATION=1`, `STATS_VALIDATION_WORKERS`): interval coverage, type-I error and power under study-to-study differences, correlated isolates, unequal study sizes and missing data, shown in the report under Sensitivity, power and reproducibility. A first smoke run shows the percentile cluster bootstrap under-covers with few studies, so its intervals are optimistic.
- **Scoring decisions are confirmed and recorded.** The project owner confirmed all 29 proposed pre-registered decisions on 16 November 2026 (70 decisions in all; the record is `config/prereg_decisions.tsv`). They are explained in plain words in [docs/PREREGISTRATION.md](docs/PREREGISTRATION.md) and in the window under **Set up > Scoring decisions**, where each can be changed with a name and a reason and the decisions can be locked; from the command line use `plasbench analysis prereg list | show | set | lock`. Changing one means results before and after are not comparable. The time limit per tool per isolate is **no limit** by default: 7200 s (two hours) was confirmed and then changed the same day, because slow tools and large isolates take many hours, a pipeline with many tools and inputs can run for days, and a timeout scores the tool zero, which biases the ranking (the change is in the record). Set a generous limit (for example 172800 s) only to stop a truly stuck run.
- Each reference carries a structured **evidence record** (technology, circularity, long-read support, replicon evidence, structure, independent validation; declared, inferred or unknown), kept field by field; the reference tier is derived from it.

- A reference qualifies for the **primary analysis** only if it passes BOTH of two separate checks: its **reference quality** is within the tier limit (`HEADLINE_MAX_REFERENCE_TIER`, default 2: validated or partially validated) AND its **evaluation independence** is `independent` (`HEADLINE_INDEPENDENCE`). Independent means long-read-only or long-read-first truth polished with no reads or reads independent of the benchmark; partially independent is long-read-first truth polished with the benchmark's own reads (or unrecorded); dependent is a short-read-first hybrid; unknown is an unrecorded strategy, never assumed independent. The qualifying references must come from at least `HEADLINE_MIN_CLUSTERS` (default 5, the interval minimum) independent clusters (BioProjects or clonal groups), counted over the qualifying references only. Sensitivity analysis 1 adds partially independent references; sensitivity analysis 2 uses every reference; dependent and unknown references never enter the primary analysis. If the primary analysis is unavailable the ranking is shown as provisional, never as the headline.
- Recommendations are advisory and withheld when evidence is thin; PlasBench does not
  identify, cluster or classify the plasmids in your own sample (see the table below).
- No claim is made here about how any named competing benchmark performs; the
  comparison above is against common ad-hoc practice.

## What the HTML report adds

**See it first:** [open the sample report](https://htmlpreview.github.io/?https://github.com/ubeffiong/plasbench/blob/main/docs/sample_report/benchmark.report.html) (or open [docs/sample_report/benchmark.report.html](docs/sample_report/benchmark.report.html) in a browser after cloning). It is built from the synthetic offline demo and says so in a banner at the top, so its numbers are not real results; see [docs/sample_report/](docs/sample_report/README.md).

### A real-data evaluation: cohort 1

[`results_real_cohort1/`](results_real_cohort1/README.md) is a **real PlasBench run on real data**, not the demo: **10 public isolates with downloaded reads and deposited reference assemblies** (seven urinary *E. coli*, two AR Bank isolates and one *Salmonella*), scored for **three real tools**, `mob_recon`, `platon` and `plasmidspades`, and the coverage baseline. All four completed on all ten isolates. Open [`results_real_cohort1/benchmark.report.html`](results_real_cohort1/benchmark.report.html) for the full report.

| Reference tier | Isolates | What the run measured |
|---|---|---|
| Tier 3 (provisional: 8 short-read-first references, 1 unknown) | 9 | Length-weighted binning F1 0.82 for `mob_recon`, with 9 of 20 plasmids correctly reconstructed. Base-level F1 0.91 for `platon`, 0.60 for `plasmidspades`, 0.45 for the coverage baseline. |
| Tier 2 (long-read-first, polished with the benchmark's own reads) | 1 | `mob_recon` binning F1 0.84 and 0 of 2 plasmids correctly reconstructed. |

**How to read it.** It shows that the pipeline runs end to end on real reads and real references, and it gives a descriptive comparison of three real tools on ten real isolates. It is **not a ranking**: only 1 of the 10 references reaches Tier 2, so the headline ranking rests on one isolate. Nine of the ten references are Tier 3 because they were assembled short-read-first, which favours tools that use the same short reads. It was built with PlasBench 0.2.3 and predates the unaligned-sequence columns of the binning score and the run-table check; it has not been rebuilt with this release. The larger run on the independent-truth subset of public-v4 (7,227 verified isolates) is the evaluation that can support a ranking, and it is still to be done.

The report is one self-contained file that opens on an **Overview** and shows **one view at a time**, chosen from a fixed left rail (Overview,
Recommendation, Figures, Plasmid maps, Detailed results, Data quality, Methods and limits, Scorecard (exploratory), Appendix) beside a slim top bar with a
jump-to-section search (on a phone the palette, collapse and print actions sit behind one menu button). The analyses are ordered for someone reading to decide
(headline result, the practical recommendation, the figures that answer the main question, the maps, the detailed tables, data quality, the limits, then the
exploratory scorecard and the appendix), and related analyses are merged into one
tabbed section (for example *Ranking confidence* holds the paired tests, rank sensitivity, power, database leakage and reproducibility; *Cohort and truth quality*
holds eight data-quality checks; *Method ranking* holds the metric chart, graded recovery, negative control and baselines). Old section links still work: each merged
section keeps its id as a tab. Long tables show their first 12 rows with a filter and *Show all*. Nothing is removed: a feature manifest test checks that every
table, chart, control, download and definition of the earlier report is still present. **Full PDF**: the *Print / Save PDF* button, or
`plasbench report-pdf --report results/benchmark.report.html [--out report.pdf]`, writes every view in order (cover and contents, then each view on a new
page with every fold open and every note printed in full). Besides the leaderboard it contains:

- **A weighted scorecard** of 17 metrics (A1-E3) with grade bands, shown beside the leaderboard and never replacing it. Scores are piecewise linear
  (100/85/60/0), the overall is renormalised over the metrics that could be scored, and scenario views (simple, complex, annotated, challenging) flag
  fewer than 5 samples as underpowered. Only the identity bands are fixed; the others are proposed. SNP concordance and structural variant F1 are
  not available because no truth variant set exists. See section 7.10 of the [scientific guide](docs/SCIENTIFIC_GUIDE.md).
- **Circular plasmid maps**, one per truth plasmid: truth genes, one ring per tool, GC content and GC skew.
- **A figure gallery**, each figure with a side setup panel (layers, filters, the plotted data as a table, drilldown, SVG / PNG / CSV export):
  the **reconstruction ladder** ([docs/images/reconstruction_ladder.svg](docs/images/reconstruction_ladder.svg)) shows which score layer judges each step from contigs to a
  verified plasmid and keeps three distinctions explicit (binning is not reconstruction, circular is not correct, 3D appearance is illustrative); a **3D landscape** of
  accuracy, completeness and structural fidelity; a **tool-by-metric heatmap** with clustering; **CPRR distributions** (violin or box with every isolate) and a **forest plot**
  of CPRR differences by species, plasmid size and reference tier; and an interactive **precision-recall** plot with iso-F1 lines and false positives per recovered plasmid.
  The plasmid viewer also draws each tool's alignment blocks against the truth plasmid in a linear **Reference versus reconstruction** pane linked to the circular map.
  Tables that a figure now draws are folded until opened; nothing is removed.
- **More figures for comparing tools and explaining their errors:**
  - a **radar fingerprint** of each tool per analysis track (accuracy F1, recovery, CPRR, SV-PRR, verified sequence,
    runtime and reliability; an axis with no data is left out, not drawn as 0), with its numbers in a table;
  - the numeric **tool × metric heatmap** now also carries SV-PRR, the unverified-sequence shares and the precision
    gap (lower-is-better columns have their colour flipped), each with a per-isolate drill-down;
  - a **complexity** figure: each tool's base F1 on each isolate against the isolate's characteristics (plasmid
    count, largest repeat fraction, contigs, read depth), each marked as knowable without a reference or not;
  - under each coverage matrix, an **outcome table**: per plasmid and tool, perfect, partial, fragmented, merged,
    fragmented and merged, or missed (a tool that writes no bins is *not assessable*, not a miss);
  - the **plasmid maps** (static and interactive) shade each tool's ring by alignment identity and bracket the
    resistance regions;
  - the **3D landscape** can size and colour runs by true-positive or false-positive bases.
- **Recommendation evidence:** the *Recommendations* view explains each recommendation (expected performance,
  independent studies, reference quality, how similar your isolates are, uncertainty) and says why when none is given.
- **Dataset characteristics** (*Isolate difficulty* tab): one row per isolate built from measurements the pipeline
  already makes, each column marked truth-free (knowable for a new isolate) or truth-derived (benchmark only).
- **Truth audits** (*Truth labels* tab): flags for integrated plasmids, chromids, secondary chromosomes, large and
  multi-replicon plasmids, multimers and collapsed repeats, and a table of the tools that share a marker database with
  the evidence that labelled the truth.
- **A "?" help button on every section and tab** that explains the analysis in plain language: what it shows, the data used, how it was made, how to read it, why it matters and what to keep in mind.
- **An Artifact explorer** listing every file the run produced, each with a description of what it is, which step wrote it and where the report shows it.
- Grouped, collapsible navigation, per-plasmid detail, an assembly-quality section and links to `leaderboard.md` and `scoring_spec.md`.

## Insertion sequences and mobile elements

Short reads break at repeats, so PlasBench can also ask what happens to the insertion sequences (IS) of each reference plasmid and to the genes beside
them. All of it is exploratory: **it changes no score, rank or recommendation.** IS calling on the references is off until you switch it on (`ANNOTATE_WITH_ISESCAN=1`, or `RUN_PROFILE=thorough`; see
[Settings](docs/SETTINGS.md)); without calls, these tables are not written and the report sections say "Not run".

A benchmark run (stage 6) writes the recovery and context tables itself and shows them in the report. You can also run each analysis by hand:

| Question | Command (`plasbench analysis ...`) |
|---|---|
| Do my cohorts hold enough IS-bearing plasmids from independent studies? | `is-census --samples SHEET --data-dir data --out-prefix OUT` |
| What context do IS have on the references (candidate composite transposons, neighbouring genes, sharing with the chromosome)? | `mobile-context --data data --out-prefix OUT` |
| Which IS, and which gene to IS links, does each tool keep? | `is-retention --results-dir results --data-dir data --scores results/scores.tsv --out-prefix results/benchmark` |
| Which curated elements and neighbouring genes does each tool keep together? | `is-context` (same arguments as `is-retention`) |
| Do identical IS copies, fragmentation around them or resistance gene linkage explain a loss, rather than the tool? (report section "Repeat complexity and reconstruction"; stage 6 writes it when IS are annotated, `RUN_REPEAT_AWARE=0` turns it off) | `repeat-aware all --results-dir results --data-dir data --samples SHEET --scores results/scores.tsv --out-prefix results/benchmark` |
| The reference catalogue of IS and curated elements, with a stable id and a confidence for each | `is-truth --data-dir data --samples SHEET --scores results/scores.tsv --out-prefix results/benchmark` |
| Curate composite transposons, or apply a person's review of them | `is-curate candidates`, `decide`, `build`, `check`, `apply-review` ([rules](docs/MOBILE_ELEMENT_CURATION.md)) |
| Check a sample of the recovery outcomes by hand, judged again from the raw alignments | `mge-handcheck --results-dir results --out results/benchmark.mge_handcheck.tsv --seed 12345` ([method and results](docs/MGE_HANDCHECK.md)) |
| Integrons, gene cassettes and ICE/IME modules as element truth | `import-integronfinder --integrons X.integrons --out ...`, `import-conjscan ...` |
| Transposon calls from MobileElementFinder as element truth | `import-mefinder --csv CALLS.csv --out data/SAMPLE/truth_mobile_elements.tsv` |

Every option is in the [command reference](docs/COMMANDS.md), and how each value is computed is in [Methods](docs/METHODS.md).

Read these limits with any result:

- The reference annotation comes from callers, which can be wrong or incomplete. Name the callers and versions beside a result.
- Transposons, integrons and conjugative elements are reported per tool only where someone listed them in `data/<sample>/truth_mobile_elements.tsv`.
  Rows from `import-mefinder` are a caller's predictions, not curated truth.
- The per-tool outcomes were checked by a script on two real isolates (one *E. coli*, one *Klebsiella*): 86 % to 97 % of the sampled outcomes agree. A person has not yet reviewed the table, so treat the recovery, linkage and structure figures as provisional ([the check](docs/MGE_HANDCHECK.md)). The element callers have been run on real isolates only for the census and these checks, not as a benchmark.
- ISFinder is not shipped. Download it yourself under its terms. MobileElementFinder (GPL-3) is also yours to install.

## Posterior-graph track: calibrated junctions, identifiability and abstention

*Experimental. Not part of `scores.tsv`, the headline or any rank; no scoring number in a run changes.* Full file contract, commands and
column list: [docs/POSTERIOR_GRAPH.md](docs/POSTERIOR_GRAPH.md). Worked example: `demo/posterior_graph/`.

**The problem.** A FASTA or a bin table asserts one answer. Where an identical repeat (an IS26, a transposon) sits on two molecules, short reads
cannot say which flank belongs with which, so any single answer there is a guess, and a benchmark that scores only the guess rewards luck. The
track lets a tool submit a probability for every junction it considers and a mask of the switches it will not resolve, and scores whether that
uncertainty is calibrated and whether it abstained where abstaining was right.

### The formulation (as proposed, in the maintainer's notation)

An assembly graph $G=(V,E)$: unitigs $u\in V$ of length $\ell_u$, junctions $e=(u,v)\in E$. Replicons $k=0$ (chromosome) and $k=1\dots K-1$ (plasmids).
Latent variables: copy numbers $c_{u,k}\in\mathbb{Z}_{\ge0}$ with $c_u=\sum_k c_{u,k}$; edge traversals $f_{e,k}\in\mathbb{Z}_{\ge0}$ (or walk weights $w_{p,k}$
over candidate closed cycles $p\in\mathcal{P}$); plasmid presence $z_k\in\{0,1\}$; junction-support indicators $y_e\in\{0,1\}$.

Hard constraints. Flow conservation at every unitig, circular closure for plasmids, and read-bridge consistency (a bridged junction cannot have $f=0$ in every replicon):

$$\sum_{e\in\delta^-(u)} f_{e,k}=c_{u,k}=\sum_{e\in\delta^+(u)} f_{e,k}\qquad\forall u\in V,\ \forall k$$

Energy (negative log posterior):

$$\mathcal{E}=\sum_{u\in V}\psi_{\text{depth}}\!\left(d_u\mid\hat\mu_k,\phi_k,\textstyle\sum_k c_{u,k}\right)+\sum_{e\in E}\psi_{\text{link}}(r_e,\mathbf{f}_{e,\cdot})+\sum_{k=1}^{K-1}\psi_{\text{bio}}(\mathcal{G}_k,z_k)+\lambda_{\text{pars}}\sum_{k=1}^{K-1}z_k$$

Inference: MAP plus annealed Gibbs or parallel tempering (or GFlowNet over cycle bases) to draw $M$ decompositions $\{(\mathbf f^{(m)},\mathbf c^{(m)})\}$.
Marginal edge posterior $\hat p_e=\frac1M\sum_m\mathbb{I}[\sum_k f^{(m)}_{e,k}>0]$; switch entropy $H_u\in[0,1]$ over the in- and out-flow distribution at a branching node.
Regimes: *locked core* ($H_u<\tau_{\text{low}}$, emitted), *ambiguous switchboard* ($H_u\ge\tau_{\text{low}}$, junction alternatives, switch masked), *abstain*
(equivalence class larger than $\kappa$ or conflicting links, `abstain: true`, outside the hard-penalty denominator).

### What is implemented, and where it differs

`python/flow_posterior.py` is a reference sampler; `python/posterior_graph_score.py` scores; `python/posterior_graph.py` holds the contract and validator.

**Variables.** A closed walk $p$ (a circular molecule, a list of oriented segments) holds $w_p\in\{0,\dots,W\}$ copies. The plasmid copy number of segment $u$ is
$a_u=\sum_p n_{p,u}\,w_p$, with $n_{p,u}$ the times $p$ passes $u$ on either strand. Flow conservation holds by construction because every candidate is a closed walk.
Candidates are the simple closed walks of each strongly connected component plus joins of two simple walks that meet at an oriented node (bounded by length and effort; when the bound
is hit the file says `enumeration_truncated` and every switch abstains).

**Energy.** $E(\mathbf w)=E_{\text{data}}+E_{\text{prior}}$, in nats.

$$E_{\text{data}}=\sum_{u}\psi_{\text{depth}}(u,a_u)+\sum_{t\in\mathcal{L}}\psi_{\text{link}}(t,F_t)\qquad E_{\text{prior}}=\sum_{p:\,w_p>0}\bigl(\lambda+\psi_{\text{bio}}(p)\bigr)$$

* **Depth.** The observed read count is $n_u=d_u\ell_u/L$ ($L$ = read length). Inside the chromosome component the chromosome adds $c\in\{0,1,2\}$ copies with prior $\pi_c$ (default 0.02, 0.96, 0.02), summed out:
  $\psi_{\text{depth}}(u,a)=-\log\sum_{c}\pi_c\,\mathrm{NB}\!\left(n_u;\ \mu_u(c+a),\ \alpha\right)$; outside it $c=0$. $\mu_u(c)=(\rho c+\varepsilon\rho)\,\ell_u/L$,
  $\mathrm{NB}$ has variance $\mu+\alpha\mu^2$ (default $\alpha=0.03$, about 17 % depth spread) and is extended to non-integer $n$ (a quasi-likelihood). $\rho$, the single-copy depth, is the length-weighted median depth of the chromosome component;
  that component is the largest connected component by bases unless `--chromosome-nodes` names it. **Depth is taken as given: there is no GC correction.**
* **Links.** For a listed junction $t=(\text{prev},u,\text{next})$ with $s_t$ bridging reads (long reads, mate spans, Hi-C contacts expressed as junction support):
  $s_t\sim\mathrm{Poisson}(\kappa F_t+\varepsilon_\ell)$, $F_t=\sum_p m_{p,t}w_p$. Without a link table this term is absent; a junction not in the table is not penalised.
* **Complexity.** $\lambda=\max(2,\tfrac12\ln N)$ nats per plasmid in use ($N$ = segments modelled): an MDL/BIC penalty.
* **Biology.** Optional table of replicon, relaxase and core-gene counts per segment: $\psi_{\text{bio}}(p)=-\beta_{\text{rep}}\,\mathbb{I}[\text{replicon or relaxase locus on }p]+\beta_{\text{core}}\min(\text{core markers on }p,5)$ (defaults 2.0 and 3.0, untuned). Tools that already use these loci to decide are not independent evidence; see [reference-free evidence](docs/METHODS.md).

**Sampler.** Metropolis, four chains per ensemble, with symmetric moves (the walk to change is drawn with fixed weights that favour walks the chromosome cannot explain and walks deeper than one copy; the weights do not depend on the state, so the moves stay symmetric): change one walk's copies by $\pm k$; move $k$ copies between two walks; **merge** two walks $p,q$ into their join $r$ ($w_p{-}1,w_q{-}1,w_r{+}1$) or split it back. The merge and split moves
leave every segment's copy number unchanged, so they travel along the set of decompositions the data cannot separate; single-walk moves would cross it only through states the likelihood forbids. Chains are compared: if they disagree by more than 0.2 in how often a reported junction is used, the file
is `converged: false` and every switch abstains. The check covers the junctions the file reports and each reported replicon's median copy number (the largest relative difference between chains).

**Identifiability, and the deviation that matters most.** The proposal measures ambiguity as entropy over *flow* at a node. For the textbook case (plasmids $xR$ and $yR$ sharing $R$) that is uninformative: two plasmids and one concatemer $xRyR$ use exactly the same edges with the same flow.
They differ in how a way in is **paired** with a way out. So:

* A *junction* is $(\text{prev},u,\text{next})$, and a configuration at a switch $u$ is the set of junctions at $u$ that some plasmid walk uses in a sample.
* $H_u=-\sum_s q_s\ln q_s\ /\ \ln S_u$, where $q_s$ is the share of samples with configuration $s$ and $S_u$ the number of configurations seen ($H_u=0$ when only one is seen).
* Two ensembles are sampled. **Posterior**: target $e^{-E_{\text{data}}-E_{\text{prior}}}$, which includes parsimony. **Equivalence**: target $e^{-E_{\text{data}}}$, flat over complexity: every decomposition the data fit equally well. With $x{=}y$ the equivalence entropy at $R$ is high, while the posterior concentrates on the
  one-walk concatemer because $\lambda$ prefers fewer plasmids and reports it with confidence the data never gave. **The mask and the abstained switches' probabilities come from the equivalence ensemble**; the posterior's entropy is reported beside it so the difference is visible.
* $\tau_{\text{low}}=0.5$ by default. A switch with $H_u\ge\tau_{\text{low}}$ is `abstain: true`, its `candidate_junctions` list the pairings seen, and its reported $p$ is the equivalence marginal. Elsewhere $p$ is the posterior marginal. $p$ is always the probability that *some plasmid walk uses the junction*.

**Scoring** (`posterior_graph_score.py`). Truth is a table of closed walks on the same graph (from a closed hybrid or long-read assembly mapped to the unitigs); rows named `chromosome` only mark segments the chromosome also passes. A segment the truth passes two or more times is
`repeat_ambiguous` (coverage cannot pair its flanks); otherwise `unique`.

| Quantity | Definition |
|---|---|
| Brier | mean of $(p_t-y_t)^2$ over the junctions at the truth-traversed switches ($y_t=1$ if a truth plasmid uses $t$; $p_t=0$ if unlisted) |
| ECE | ten equal-width bins of $p$: $\sum_b \frac{n_b}{N}\lvert \bar y_b-\bar p_b\rvert$ |
| Item decision | at a switch $u$, $D_u=\{t:p_t\ge0.5\}$; correct iff $D_u$ equals the truth set at $u$ |
| Uncertainty $U_u$ | the file's `switch_entropy`, else $\max_t 4p_t(1-p_t)$; abstained iff $U_u\ge\tau_{\text{low}}$ |
| Risk-coverage | items taken from least to most uncertain, equal $U$ taken together; risk = share wrong. `auc_rc` = mean risk (lower is better); `accuracy_at_80` = 1 − risk at the first point with coverage ≥ 0.8 |
| False certainty | wrong share among items not abstained; on `repeat_ambiguous` this is the chimera and merge penalty |
| Locked recall | truth plasmid junctions at switches with $p\ge0.5$ **and** not abstained, over all of them |
| Gates (`all` row) | on `unique` items: declared coverage ≥ 0.5 and locked recall ≥ 0.5 (a tool must resolve what can be resolved); on `repeat_ambiguous` items: false certainty ≤ 0.2 (it must not be sure where nothing can be). The values (0.5, 0.5, 0.2) are **experimental and non-gating**: they live in `config/posterior_graph_gates.tsv`, every scored row carries `gate_status = experimental`, and the command exits 0 unless `--enforce-gates` is given (exit 4). They stay so until a synthetic IS-swap panel and a clade/time holdout calibration have been run |

The summary is read per stratum (`unique`, `repeat_ambiguous`, `all`). **It has no rank column and PlasBench does not rank tools on it**: the project's rule is that nothing is ranked until the registered protocol says so.

### In the pipeline, and what to do when it degrades

Stage 6 can run the track for every sample (`RUN_POSTERIOR_GRAPH=1`; default off, an advisory job that cannot fail the run). For each sample it reads `<data-dir>/<sample>/assembly_graph.gfa`, runs the reference sampler, validates and scores any `<data-dir>/<sample>/posterior_graph/*.json` files a tool left there (against `<data-dir>/<sample>/truth_walks.tsv` when it exists) and writes `benchmark.posterior_graph_status.tsv` (one row per producer, with a status), `benchmark.posterior_switches.tsv`, `benchmark.posterior_graph.tsv`, `benchmark.posterior_junctions.tsv` and `benchmark.posterior_plasmids.tsv`, plus a switch block in the report. The statuses are `written`, `scored`, `invalid`, `no_graph`, `no_depth`, `too_large` (more segments than `POSTERIOR_GRAPH_MAX_SEGMENTS`) and `error`; a sample never stops the others. A SPAdes 3 graph with `KC:i:` read counts and no `DP:f:` depth is read through its counts and lengths. When enumeration is truncated (a repeat-rich chromosome) the file says `enumeration_truncated` and every switch abstains with the reason `unreliable_inference`: read that as "not resolved", not as an error. A `demo/posterior_graph/` oracle graph and truth table ship with the repository for a first run.

### What the proposal asked for that is not built

* Sequence and protein encoders, masked mobilome language models, graph neural networks, leave-cluster-out training: **not built.** The biology term uses counts you supply.
* Methylation (6mA/5mC) and Hi-C modelling: **not built** as channels. Any physical linkage can enter only as junction support in the link table.
* GC-corrected depth: **not built**; supply corrected depth.
* Annealed Gibbs, parallel tempering, GFlowNet: **not built**. Plain Metropolis with four chains and a disagreement check.
* A chromosome as a walk with its own conservation constraint: **not built**; the chromosome contributes 0, 1 or 2 copies to a segment inside its component. Candidates join at most two simple closed walks.
* Temporal and clade holdouts, swap-and-spike chimeras with real cassettes, wet-lab spike-ins, optical or proximity maps, methylation-concordance audits: **not run.** Only the in-silico identifiability oracle exists.
* Scoring through `plasbench submission` intake: a bundle may now carry a posterior file (`role: posterior_graph`; it is checked against the contract and its `sample_id`, error code `SUB_POSTERIOR_GRAPH`), but the benchmark panels hold no assembly graph and no truth walks, so intake cannot score it; scoring runs as `plasbench analysis posterior-graph-score` or in the opt-in stage-6 job below. No result from the track has been checked against real isolates.

### Checked so far

`test/test_posterior_graph.py` builds a graph whose answer is known: two plasmids sharing a repeat $R$ (truth: two plasmids), a second repeat $R_2$ (truth: one concatemer) and a switch with a dead-end spur. It checks that the sampler's equivalence entropy is high at both repeats and zero at the spur, that the posterior entropy is lower than the equivalence entropy
(the prior hides the ambiguity), that long-read link support at $R$ collapses the entropy there and not at $R_2$, that an abstaining tool passes every gate, and that a tool that is sure and wrong, a tool that always guesses the same pairing (right at $R$, wrong at $R_2$) and a tool that abstains everywhere are each caught by the gate meant for them.
The test takes its random seed from `PB_TEST_SEED` (default 1); it passed for seeds 1 to 8 when it was written, so the results do not rest on one random draw. On this graph a confident lucky guess scores worse on Brier than honest uncertainty, which is the point of scoring calibration. None of this shows the sampler is accurate on real graphs.

One scale check was run by hand and is not a test: a synthetic graph of 1,500 chromosome segments with 30 insertion-sequence nodes, each on three chromosome positions, plus four planted plasmids at 2, 8, 8 and 4 copies. The sampler returned those four plasmids at 2, 8, 8 and 4 copies in 12 seconds. The chromosome's insertion sequences create many
short closed walks (the circles that excision between two copies would make), so the candidate limit was reached, the file said `enumeration_truncated`, and all 191 switches abstained. That is the intended outcome for a repeat-rich chromosome: the sampler does not claim to resolve it. Raise `--max-cycles` and `--max-walks`, or lower `--max-bp`, to widen or narrow the search.

```bash
plasbench analysis flow-posterior --gfa demo/posterior_graph/oracle.gfa --sample oracle --out oracle.posterior.json
plasbench analysis posterior-graph-validate oracle.posterior.json --gfa demo/posterior_graph/oracle.gfa
plasbench analysis posterior-graph-score --gfa demo/posterior_graph/oracle.gfa --truth-walks demo/posterior_graph/oracle_truth_walks.tsv \
  --pred sampler=oracle.posterior.json --out benchmark.posterior_graph.tsv
```

## Evidence-fusion audit (PEFR): what the evidence supports, claim by claim

**What it is.** For an isolate with no reference, `plasbench analysis pefr-audit` reads the evidence PlasBench already holds (the reference-free checks, the consensus table, and the posterior-graph switches when that track ran) and says, for each tool's prediction and each of six claims, whether the evidence **supports, contradicts or leaves it open**. It is the first stage of a layered evidence-fusion design (below), built as an auditor: it rebuilds nothing, chooses no tool and gives no probability. Commands, columns and caveats are in [docs/PEFR.md](docs/PEFR.md); the rules are the table [config/pefr_rules.tsv](config/pefr_rules.tsv).

### The formulation (as proposed)

For a candidate path or sequence hypothesis $H$ and data $D$ (reads, pair linkage, assembly graph, coverage and k-mer spectra, optional long reads or other orthogonal evidence):

$$\log P(H\mid D)=C+\log P(H)+\sum_{g} w_g\,\ell_g(H;D_g)$$

where $g$ indexes **evidence families** (not every feature), $\ell_g$ is the likelihood contribution of family $g$ and the weights $w_g$ are calibrated on held-out cases. It is defensible only if dependence between families is modelled or controlled (mapping and k-mer support come from the same reads and must not be counted as two votes), and the posterior is a probability only if calibrated on held-out labelled examples; otherwise the output is a standardised evidence description. The proposal also separates the output into claims (sequence supported, plasmid-derived, molecule membership, structure and order, circular closure, cargo context), an identifiability state (resolved by current data, supported but not unique, not identifiable with this library) and the next evidence needed, asks for the explanations that remain open (chromosomal segment, integrated element, repeat-ambiguous path, fusion of replicons, unplaced or novel sequence), and asks that ablation show the fused model beats its strongest single family before it ships.

### What is implemented, and where it differs

No posterior over $H$ is computed and no $w_g$ is fitted: the weights need a calibration set that does not exist yet (multi-clade closed genomes with hidden truth), and fitting them on a handful of isolates would overfit. The audit keeps the *structure* of the formula (families, not features) and replaces the sum by a rule that cannot overstate:

* **Observations.** One row of `pefr_rules.tsv` reads one measured value $x$ against two thresholds and gives a signal $s\in\{+1,0,-1\}$ (supports, neutral, contradicts). For a *low-is-better* row with support threshold $a$ and contradiction threshold $b$: $s=-1$ if $x\ge b$; $s=+1$ if $x\le a$; else $0$. A *high-is-better* row is the mirror image; `closed_ratio` uses $x=\text{bins closed}/\text{bins assessed}$; a presence row gives $+1$ (support rows) or $-1$ (contradiction rows) when a count is above 0 and $0$ otherwise, because the absence of a marker proves nothing. A blank threshold is never reached.
* **Families.** Rows of one family are never separate votes. A family contradicts a claim if any row does; it supports it if every threshold row supports it and, for a family of markers, at least one marker is found; a row with no support threshold (a guard) can only contradict, never support and never block support. A family has a role: `data` (reads, graph, orthogonal files), `prior` (annotation: replicon, relaxase, markers) or `shared` (agreement between tools that bin the same assembly); and an origin: `same_reads` (the reads, the assembly graph and the assembler's depth all come from the data the assembly was built from), `sequence_only`, `tool_outputs` or `separate_data`.
* **Claim state** (a state, never a number), for claim $\kappa$ with families $F_\kappa$:

$$\text{state}(\kappa)=\begin{cases}\texttt{not\_measured}&F_\kappa=\emptyset\\ \texttt{contradicted}&\exists g\in F_\kappa:\ s_g=-1\\ \texttt{supported}&\exists g:\ s_g=+1,\ \text{role}(g)=\text{data}\\ \texttt{prior\_only}&\text{else if}\ \exists g:\ s_g=+1,\ \text{role}(g)=\text{prior}\\ \texttt{shared\_only}&\text{else if}\ \exists g:\ s_g=+1,\ \text{role}(g)=\text{shared}\\ \texttt{neutral}&\text{otherwise}\end{cases}$$

  Contradicting evidence counts whatever its role; supporting evidence from a prior or from agreement is discounted.
* **Independence is two separate statements.** `tool_uses_evidence` (yes, no, unknown) comes from `config/tool_evidence_use.tsv` and says whether the tool's own method uses the evidence; unknown is never read as independent. `independent_support` is `yes` only when a supporting data family comes from data other than the reads the assembly was built from (a spanning technology, or a second library declared with `--independent-reads`) **and** the tool does not use it; `unknown` when that data is separate but the tool's use is unknown; `no` otherwise. Checking a prediction against the reads that built the assembly is internal consistency, not independent validation, and carries the caveat `internal_consistency`.
* **Read caps.** Mapping and k-mer checks may use only the first reads of a file (`REFERENCE_FREE_MAP_MAX_PAIRS`, `REFERENCE_FREE_KMER_MAX_PAIRS`). The evidence table now records `map_pairs_used`, `map_pairs_capped`, `kmer_pairs_used` and `kmer_pairs_capped` for the isolate; a read-based claim carries `reads_capped(...)` only when a check stopped at its cap, `reads_cap_unknown(...)` for an older table that does not say, and nothing when every read was used. Depth and junction figures for a low-copy plasmid are lower bounds when capped.
* **Sensitivity.** `threshold_stable = no` marks a state that changes when the claim's thresholds are moved by $\pm10\,\%$ (jointly, and one rule at a time); `benchmark.pefr_sensitivity.tsv` gives, for each rule and each claim, the predictions that change. A threshold that is a whole number (none, at least one, all) is a count or share boundary and is not moved. The 10 % is `--perturb`.
* **Identifiability** is read from the posterior-graph track (a switch is a segment whose pairings depth and links cannot settle): `resolved` if none abstains, `not_identifiable` if all do, `supported_not_unique` otherwise, and `not_assessed` when the track did not run or its sampler did not settle (an unsettled sampler abstains everywhere, which says nothing about the data).
* **Alternatives** (`benchmark.pefr_alternatives.tsv`): by fixed rules from the observations, the explanations the evidence does not rule out, each with the observations behind it: chromosomal segment (a universal marker, ribosomal RNA or a very uneven depth), repeat-ambiguous path (collapsed or duplicated k-mers, or switches the graph leaves open), fusion of replicons or chimeric join (discordant pairs, a depth drop, an uneven depth), integrated element (a replicon or relaxase marker beside a chromosomal marker), and novel or unplaced sequence (the reads support it and no marker places it). They are hypotheses, not findings.
* **Next steps** follow the states by a fixed rule (deeper reads, long reads, Hi-C, junction PCR, a chromosome check, linkage before assigning AMR or insertion sequences), one row per reason.
* **Ablation** (`benchmark.pefr_ablation.tsv`): for every claim and every family present, the state recomputed without that family; it shows which family a statement rests on. It is not the held-out ablation the proposal asks for (that needs labels).
* **Hidden-reference test.** `hidden_reference_validation.py` now adds each claim as a metric of category `pefr` (the state as an ordered score: contradicted < neutral < shared_only < prior_only < supported), so the claims meet the same registered test as every other reference-free metric (within-isolate Spearman across tools, resampling by independence cluster, a fixed discovery and held-out split, validated only when both halves agree). A claim that is not `validated` there stays a description. No cohort has been run through it yet.
* **Reproducible by construction.** The rules file's SHA-256 and the inputs' SHA-256 go into `benchmark.pefr.provenance.json`; the same inputs give the same tables.

### The corrections the proposal makes, and how each is followed

| Assumption in the draft checklist | What the audit does instead |
|---|---|
| A circular graph path shows a plasmid | Closure is its own claim (`circular_closure`) from graph topology; it never feeds `plasmid_derived`, and a supported closure still asks for independent spanning evidence before the circle is called closed |
| A plasmid has a replication and a partition gene | Replicon and relaxase markers only *support* (`prior_only`); their absence is neutral, never a failure |
| Uniform, raised depth marks a plasmid | Depth is used only to *contradict* (a very uneven depth along a prediction, or across the contigs of one bin); no row treats depth as a signature, so `plasmid_derived` and `molecule_membership` cannot be `supported` from reads alone |
| Core genes exclude a plasmid | A universal marker or rRNA *contradicts* `plasmid_derived` as a warning that names the next step (check for chromosomal sequence) and opens `chromosomal_segment` and, beside a replicon marker, `integrated_element`; absence is neutral |
| Mapping and k-mer completeness are one check | They are one family (`reads`) because they come from the same reads, so they are never two votes; k-mer support says words occur, mapping says where; neither says which molecule owns a repeat |
| Consensus among tools is a vote | Agreement is a `shared` family: it cannot make a claim `supported` on its own, and a contig that only one tool placed and that carries AMR or an insertion sequence contradicts that tool's `cargo_context` |
| One overall confidence number | Six claims, each a state with the families behind it |
| Reads that built the assembly validate it | They do not: `internal_consistency` is a caveat on every read-based claim, and `independent_support` stays `no` until the evidence is separate data |

### Phase two: corrected depth, junction likelihoods, recurrence and the joint posterior

`plasbench analysis pefr-evidence` (stage 6, `RUN_PEFR_EVIDENCE=1`) adds three kinds of evidence beside the reference-free table, in that table's own format (`benchmark.pefr_extra_evidence.tsv`), and the audit reads them through three new rule families. `plasbench analysis pefr-posterior` (stage 6, `RUN_PEFR_POSTERIOR=1`) puts the families in one model. `plasbench analysis pefr-panel` builds the synthetic panel. None of them changes a score, and nothing ranks by them.

* **GC-corrected depth and copy-number classes** (`pefr_depth.py`, `benchmark.pefr_depth.tsv`). The assembler's depth $d_c$ of contig $c$ with GC fraction $g_c$ is corrected for the isolate's own GC bias: $\ln d_c = a + b\,(g_c-\bar g)$ is fitted by length-weighted least squares over the contigs of at least 1000 bases whose depth lies within a factor of 2 of the length-weighted median (refitted once on the corrected depth), $\tilde d_c = d_c\,e^{-b(g_c-\bar g)}$, the chromosome depth $\rho$ is the length-weighted median of $\tilde d_c$ over the fit contigs, and the copy ratio is $r_c=\tilde d_c/\rho$. No slope is fitted when the fit contigs differ in GC by less than 0.04 (status `no_gc_range`: the depth is left as it is), and $|b|\le 6$. The ratios are grouped by a one-dimensional Gaussian mixture on $\log_2 r_c$ (shared variance with a floor of 0.2, length-weighted EM, one to four components, chosen by BIC). For one tool's bin the evidence is the length-weighted spread $\mathrm{CV}=\sigma(\tilde d)/\bar{\tilde d}$ of the corrected depth of its contigs and the number of copy-number classes they fall in; both can only *contradict* `molecule_membership` (CV above 0.40, two or more classes), because a repeat or a collapsed contig also differs in depth.
* **Per-junction likelihoods and masks** (`pefr_junctions.py`, `benchmark.pefr_junctions.tsv`, `benchmark.pefr_masks.tsv`). The reads are mapped onto each predicted FASTA (the same capped sample as the other checks). A forward mate faces the right end of its record and a reverse mate the left end; a pair is a candidate for the junction between the two ends it faces when the two distances to those ends add up to at most the insert maximum $I$ (the 99.5th percentile of the proper pairs' insert sizes, 300 to 2000). With $n$ spanning pairs observed, $\lambda_{\text{true}}=\bar S\,\min(D_{e_1},D_{e_2})/\bar D$ ($\bar S$ the mean number of proper pairs straddling an interior point, $\bar D$ the mean interior depth, $D_e$ the depth 1 to 2 insert maxima in from the end) and $\lambda_{\text{null}}=\max(0.02\,\lambda_{\text{true}},0.05)$:
  $$\mathrm{LLR}=n\ln\frac{\lambda_{\text{true}}}{\lambda_{\text{null}}}-(\lambda_{\text{true}}-\lambda_{\text{null}}),\qquad P(\text{joined})=\frac{1}{1+e^{-\mathrm{LLR}}}.$$
  `ends_joined_fraction` is the share of record ends with a junction of $P\ge0.5$ (it supports `circular_closure` at 1 and contradicts at 0; reads are the same data the assembly came from, so this stays internal consistency), and `bin_linked_fraction` the share of a multi-contig bin's bases in its largest set of records linked by such junctions (under 0.5 contradicts `molecule_membership`). Masks are windows of 250 bases that are uncovered, below 0.25 or above 1.8 times the record's median window depth, or where half or more of the reads have MAPQ 0, merged where they touch; a masked window is where the reads cannot vouch for the prediction, not where it is wrong, and more than half masked contradicts `structure_order`.
* **Cross-isolate recurrence** (`pefr_cross.py`, `benchmark.pefr_cross_isolate.tsv`). Each prediction becomes a FracMinHash sketch (canonical 21-mers whose 64-bit hash is under $2^{64}/100$); $\mathrm{recurrence}(P)=|S_P\cap\bigcup S_Q|/|S_P|$ over the predictions $Q$ for isolates of other independence clusters (BioProject, else the isolate itself). It is a `shared` family: other tools' output on other assemblies can repeat one tool's mistake, so it can give `shared_only` for `plasmid_derived`, never `supported`.
* **The joint posterior** (`pefr_posterior.py`, `config/pefr_hypotheses.tsv`). A prediction is one of five hypotheses $H$: `plasmid_single`, `chromosomal_segment`, `chimeric_join`, `repeat_collapsed_or_duplicated`, `unsupported_sequence`. Each measured evidence family $g$ (a claim and its family) gives a signal $s_g\in\{-1,0,+1\}$ and
  $$\log P(H\mid D)=C+\log\pi_H+\sum_{g\ \text{measured}}w_g\,d_g\,\log P(s_g\mid H),\qquad d_g=\begin{cases}1/\sqrt{n_{\text{reads}}}&\text{family from the reads}\\1&\text{otherwise}\end{cases}$$
  where $n_{\text{reads}}$ is how many measured families come from the same reads (they are not independent), $C$ normalises, and a family that was not measured adds nothing. $\pi_H$ and $P(s\mid H)$ are the maintainer's starting values in the table. The output is the five probabilities, the entropy $-\sum p\ln p/\ln 5$, the margin between the best two, and `resolved` only if the best has $p\ge0.80$ and leads by $\ge0.40$; otherwise `unresolved: A or B` (the abstention).
* **Learned weights and calibration** (`plasbench analysis pefr-posterior calibrate --labels labels.tsv`). With predictions whose explanation is known, the priors and emissions are re-estimated by Dirichlet smoothing toward the table (10 pseudo-observations), the weights are fitted by gradient descent on log loss $+\,0.1\sum(w_g-1)^2$ with $w_g\in[0,3]$, and everything is scored on held-out independence clusters (5 folds): multiclass Brier score, log loss, accuracy, top-class expected calibration error over 10 bins, the calibration slope of $p(\text{plasmid\_single})$, selective accuracy at 80 % coverage and the risk-coverage area, against the prior alone and the strongest single family. The gate `passed` needs the fused model to beat the strongest single family on held-out log loss with a calibration error of at most 0.10; with fewer than 10 clusters the status is `too_few_clusters` and nothing is claimed. Fitted weights go to `benchmark.pefr_weights.tsv`, never into `config/`; until the gate has passed on a hidden-reference cohort every probability is labelled `uncalibrated`.
* **The synthetic repeat panel** (`pefr_panel.py`, `plasbench analysis pefr-panel --isolates 24 --seed 7`). Each seeded isolate has a chromosome of three segments of different GC separated by three copies of one 1.2 kb insertion sequence, two plasmids that carry the same sequence (copy numbers 3 to 6 and 8 to 12 times the chromosome's), a third whose 1 kb direct repeat the assembler collapses, a mobile element common to every isolate, and a GC bias drawn per isolate. Paired reads (100 bases, insert 300 ± 30, 0.5 % error) are simulated from the truth. Nine predictions are made wrong in a known way (a correct plasmid twice, a chromosomal segment, two chimeric bins, a duplicated backbone, a collapsed repeat, random bases, 4 % substitutions) and one is a real plasmid without its repeat (`truncated_A`, a known blind spot, kept out of the calibration). The real evidence chain runs on them (minimap2, k-mer support, depth, junctions, recurrence, the audit, the posterior) and `posterior_graph_run.py` runs on a graph with the shared repeat; the panel counts the isolates the audit calls structurally `resolved` while the repeat is shared (false certainty). **What the first run of the panel found (24 isolates, seed 7, 216 labelled predictions; the maintainer's own simulation, not real isolates):** with the expert starting values the leading explanation is the right one for 102 predictions (47 %): all 24 of `fabricated`, `true_A` and `true_B`, 19 of 24 `chimeric_AB`, 7 of 24 `chimeric_chrom`, 4 of 24 `substituted`, and none of `chromosome_segment`, `collapsed_C` or `duplicated`; no prediction reaches the 0.80 needed to be called resolved, so all 240 are `unresolved`. With the priors, emissions and weights learned on other clusters (held-out by cluster) the leading explanation is right for 78.7 % (85.0 % at 80 % coverage), the log loss is 0.60 against 1.11 for the strongest single family (`sequence_supported/reads`) and 1.58 for the prior alone, but the calibration error is 0.177 (the gate allows 0.10) and the slope of p(plasmid_single) is 3.7 (the probabilities are less sure than the outcomes warrant), so the gate is `not_passed` and every probability stays `uncalibrated`. On the graph with the repeat shared by the chromosome and both plasmids, the posterior-graph track called the structure `resolved` in 6 of 24 isolates (false certainty: the repeat's switch entropy was 0.45, under its abstention level), `not_identifiable` in 5 and `not_assessed` (sampler unreliable) in 13. These are the panel's findings; no threshold was moved to improve them.

Deviations from the plan, stated: the emission tables and the abstention thresholds are the maintainer's choices and have not been fitted to real data; the posterior is a naive-Bayes factor model over the audit's signals with a discount for shared reads, not a flow or cycle-decomposition model of the assembly graph (the posterior-graph track holds that sampler, and the audit only reads its switches); junction likelihoods are a two-rate Poisson model with fixed parameters, not a fitted insert-size and orientation model; recurrence is a sketch containment, not a learned mobilome encoder, and cannot tell a shared backbone from a shared mistake; depth correction needs chromosome contigs that differ in GC and is skipped otherwise; the hidden-reference test adds `p_plasmid_single` computed from the reference-free table alone, without the stage 2 mapping.

### Phase three: the graph-level cycle model, a fitted insert model, orthogonal evidence, the encoder and conditional reconstruction

All of this is experimental and descriptive: it is read by no scorer, ranking or recommender, and every table is beside the evidence in `benchmark.pefr_*.tsv`. Commands: `plasbench analysis pefr-structure` (stage 6, `RUN_PEFR_STRUCTURE=1`), `plasbench analysis pefr-encoder train|score` (`PEFR_ENCODER_MODEL`), `plasbench analysis pefr-posterior calibrate-real`.

* **Graph-level cycle model** (`pefr_graph.py`, `benchmark.pefr_switches.tsv`, `benchmark.pefr_walks.tsv`, `benchmark.pefr_graph_identifiability.tsv`). A *switch* is an oriented segment with at least two predecessors and two successors. Its pairings are the $p\times q$ ways to go in and come out. A pairing is *bridged* when at least 2 pieces of separate or reach-spanning evidence (a long read, or a read pair across a repeat shorter than the reach) run through it. A switch is `resolved` when every pairing it needs is bridged, `partly_resolved` when some are, `short_bridgeable` when the repeat is shorter than the pair reach, otherwise `ambiguous`. The isolate is `resolved` only if no switch is open, `supported_not_unique` if some are partly settled, otherwise `not_identifiable`. Closed walks (simple oriented cycles, at most 2000 and 16 segments) are `locked` only if every switch they pass is bridged; otherwise `abstained`, with the other pairings named. A walk with a chromosome-like segment (copy ratio near 1 and long) is not offered as a plasmid. The audit takes the most cautious of this and the sampler's reading.
* **Fitted insert-size model** (`pefr_junctions.py`). Median $m$ and robust spread $s=1.4826\,\mathrm{MAD}$ of the isolate's own proper pairs give the reach $m+4s$ (kept within 300 to 2000); the null rate is the library's share of improper same-record pairs (kept within 0.005 to 0.20). Fewer than 20 pairs: the old defaults, and the table says so.
* **Long-read bridges and Hi-C cohesion** (`pefr_orthogonal.py`, `benchmark.pefr_bridges.tsv`, `benchmark.pefr_hic.tsv`). Long reads (`long_reads.fastq`) are mapped with `minimap2 -x map-ont`; a read bridges $a\to r\to b$ when it covers at least 90 % of the middle segment and at least 200 aligned bases of each flank. Hi-C reads (`hic_R1/R2.fastq`) give contacts between contigs; a bin's cohesion is its *weakest* pair, $(\mathrm{obs}+0.5)/(\mathrm{exp}+0.5)$ with $\mathrm{exp}=C\,l_il_j/\sum l_kl_m$, so one stray contig cannot hide behind a tight core.
* **Sequence encoder** (`pefr_encoder.py`). Canonical 4-mer frequencies and GC of 2 kb windows, a logistic model, validated by leaving whole isolates out (needs at least 10 isolates and held-out AUROC at least 0.85). It yields one prior-only evidence row (`plasmid_like_fraction`). No model ships; without one the row is blank (`no_model`), and an unvalidated model is refused.
* **Temperature recalibration** (`calibrate`). A single temperature $T$ rescales the posterior, $p_H\propto p_H^{1/T}$, chosen on inner cross-fitted predictions from a grid of 0.30 to 3.00 to minimise log loss, then applied to the held-out fold. The error before it is reported beside the error after.
* **Real-isolate calibration** (`calibrate-real`). Takes scored predictions and the sample sheet, asks whether the posterior's $p(\text{plasmid\_single})$ ranks predictions as the benchmark's own precision does (AUROC at precision 0.90), grouped by independence cluster; below 10 clusters it says `too_few_clusters`.

On the synthetic panel (24 isolates, seed 7, 216 labelled predictions, the maintainer's own simulation): the calibration error is 0.059 after the temperature step against 0.177 before (limit 0.10), held-out accuracy 78.7 %, 85.0 % at 80 % coverage, log loss 0.447 against 1.111 for the strongest single family; the gate passes. Short reads alone leave all 24 isolates `not_identifiable` (the sampler had called 6 of the 24 shared-repeat graphs resolved; the graph model calls none); with long reads all 24 become `resolved`, both true plasmids are written in every isolate and nothing outside the truth is written. Hi-C cohesion is 26.2 on average for the true plasmid bin and 0.71 for the chimera. **This shows the code works on a simulation built by its author; it is not evidence about real isolates.**

Not built, stated plainly: no real labelled cohort has been run (`calibrate-real` is expected to say `too_few_clusters`), the temperature is fitted on the synthetic panel only, no encoder model ships and none has been validated on real sequence, and long reads and Hi-C are exercised only on simulated reads.

### Phase four: soft sequence evidence, the Bayes factor, a target-decoy table, a perturbation arm and files a person can open

Review of the fourth plan (a factor-graph framework with scores for topology, depth, k-mers, markers, composition and database evidence) against what PEFR already does. Most of it was built: closed walks and switches (phase three), scale-free depth consistency (the coefficient of variation, not a raw variance, so a 2x and a 100x plasmid are read alike), GC-corrected copy classes, junction likelihoods, the k-mer checks of the predicted sequence, replicon and marker evidence, long-read and Hi-C links, equivalence classes in the identifiability state, and calibration. Four parts of that plan were **not** adopted as written, because they would undo corrections PEFR had already made: a plasmid is not required to contain a replication or partition gene (a marker is a soft prior; no replicon is neutral, never a contradiction), a core chromosomal marker is a warning and not a heavy penalty, k-mer completeness is not computed against "the reads of the bin" (that set is chosen by the answer, so the row says it is circular), and k-mer support and depth are not multiplied as independent factors (they come from the same reads, so they sit in the same family and are discounted by $1/\sqrt{n_{\text{reads}}}$ in the posterior). What was missing, and is now built (experimental, descriptive, no score changes; commands `plasbench analysis pefr-inference`, `pefr-export`, `pefr-posterior decoy-fdr`, `pefr-panel --perturb N`):

* **K-mer completeness of the mapped reads** (`pefr_composition.py`, evidence row `kmer_read_completeness`). Of the canonical 21-mers that are *solid* among the reads that map onto a prediction, the share found in the prediction. A k-mer is solid when it is seen at least `max(2, floor(0.25 × d))` times, where `d` is the k-mer depth read off the spectrum of those k-mers: the first count `c ≥ 2` at which the number of distinct k-mers stops falling (`n(c) ≤ n(c+1)`) is the valley between the error peak and the real peak, and `d` is the median count among k-mers seen at least that many times (no valley, as at very low depth: the plain cutoff of 2). The cutoff has to follow the depth because errors repeat by chance at high depth: on the synthetic panel a plasmid at about 160× had 19 324 distinct error k-mers seen exactly twice beside 7 160 real ones, so a fixed cutoff of 2 gave a completeness of 0.23 against the *true* sequence, while the depth-aware cutoff gives 0.9999:
  $$\mathrm{KComp}=\frac{|\{\kappa:\ n_{\text{reads}}(\kappa)\ge 2\}\cap K_{\text{pred}}|}{|\{\kappa:\ n_{\text{reads}}(\kappa)\ge 2\}|}.$$
  At most 20 000 mapped reads are used, and fewer than 500 solid k-mers give a blank with the reason. It sees the clipped and mismatching parts of reads that only partly map, not sequence the prediction lacks entirely; the family is `same_reads`, so it is internal consistency (rule `seq_kmer_incomplete`: support at 0.98 or more, contradict under 0.90, in the same reads family as the other read checks). Merqury asks this of the whole genome with the whole read set; this is the plasmid-sized, mapped-read version, and says so.
* **GC consistency inside a bin** (`bin_gc_spread_z`, `gc_offset_z`). With $\bar g$ and $s_g$ the length-weighted GC and spread among the isolate's chromosome-like contigs (copy ratio at most 1.5, at least 1 kb, at least three of them, spread floor 0.01), a bin of contigs $i$ with GC $g_i$ and length $\ell_i$ has $z_{\text{spread}}=\mathrm{SD}_\ell(g_i)/s_g$ and $z_{\text{offset}}=|\bar g_{\text{bin}}-\bar g|/s_g$. Only the spread has a rule (`mem_gc_spread`, a guard row: contradict at 2.5 or more, never supports), because mixed composition inside one bin suggests a merge while an unusual GC says nothing certain about a plasmid; the offset is reported and read by no rule. Both are `sequence_only` evidence.
* **Bayes factor** (`log10_bayes_factor_plasmid` in `benchmark.pefr_posterior_summary.tsv`). The posterior odds of `plasmid_single` over its prior odds, $\log_{10}\dfrac{p/(1-p)}{\pi/(1-\pi)}$: how many tenfold steps the evidence moved "one real plasmid" against the other four explanations (positive favours it, 0 is no movement). It uses the tempered posterior, so it is only as good as the calibration.
* **Target-decoy table** (`plasbench analysis pefr-posterior decoy-fdr --labels labels.tsv`, `benchmark.pefr_decoy_fdr.tsv`). With labelled predictions, targets are those labelled `plasmid_single` and decoys the rest (chromosome segments, chimeric joins, collapsed or doubled repeats, unsupported sequence). At each threshold $t$ on $p(\text{plasmid\_single})$: $\mathrm{FPR}(t)=d_{\ge t}/d$ and $\mathrm{FDR}_{\text{obs}}(t)=d_{\ge t}/(d_{\ge t}+n_{\ge t})$. The decoys are known wrong, so this is a rate observed on the labelled set, **not** an estimate for real isolates.
* **Perturbation arm** (`plasbench analysis pefr-panel --perturb N`, `benchmark.pefr_panel_perturbation.tsv`). The first $N$ synthetic isolates are judged again on the first 50 %, 20 % and 10 % of their read pairs; the table gives the mean $p(\text{plasmid\_single})$ of true plasmids and of decoys and the unresolved share at each fraction and says whether the confidence in the true plasmids fell. A sound audit loses confidence as the data thins and does not gain it for decoys.
* **Equivalence classes and a Bandage view** (`pefr_export.py`, `plasbench analysis pefr-export`, stage 6 `RUN_PEFR_EXPORT=1`). For each isolate with an assembly graph, `results/<sample>/pefr_inference/equivalence_classes.json` holds the locked core, each open repeat switch as an equivalence class with its alternative walks, the identifiability and why, the next steps, the graph's SHA-256 and the posterior of each prediction; `bandage_nodes.csv` colours the nodes (green locked, orange abstained only, grey chromosome-like, blue other) in the layout Bandage reads for CSV data (not opened in Bandage here). `benchmark.pefr_exports.tsv` lists the files with their hashes.
* **One command** (`pefr_inference.py`, `plasbench analysis pefr-inference --results-dir results --data-dir data --sample-sheet samples.tsv`). Runs evidence, structure, audit, posterior and export in order on a results folder (with `--labels` also calibration and the target-decoy table); a step that fails is named and the others still run.

Bounds, so nothing blows up on a repeat-dense graph: cycles are enumerated up to 2000 walks of at most 16 segments and the table says when that was cut short; sampling stays in the posterior-graph track (`RUN_POSTERIOR_GRAPH`, off by default). The posterior is a number between 0 and 1 for ranking explanations; it is called calibrated only where the held-out gate reads `passed` on enough independent clusters (today: the maintainer's synthetic panel only), otherwise it is a standardized evidence score.

### Hardening of the evidence-fusion work: what was found by testing it against bad input, and what the tests guard

The commands were fed what real runs produce on a bad day: tables that are not UTF-8 or are missing columns, numbers no measurement can be, sample names that are paths, graphs with dangling links, alignments cut in half, corrupt models, degenerate labels. `test/test_pefr_adversarial.py` keeps each fault below fixed; `python/pefr_guard.py` holds the shared guards. None of this changes a score, a rank or a threshold; it removes ways for a fault in an input to become a finding.

| Fault found | What it did | The rule now |
|---|---|---|
| A value no measurement can be (NaN, infinity, a negative depth, a completeness of 5) | an infinity on a "high is good" metric cleared its support threshold and counted as support | `in_domain(metric, v)`: `v` finite and `v >= 0`; a share, fraction, completeness or dissimilarity also `v <= 1`; otherwise the rule's status is `invalid_value` and the family is not measured. `bins_closed > bins_assessed` is invalid too |
| Bytes that are not UTF-8, a malformed CSV row, an unreadable file | a traceback from every command | `pefr_guard.guarded`: one line on stderr and exit 2 (the code already used for a missing folder); only those input errors are caught, a real bug still shows its traceback |
| A sample or tool name from a table used as a path (`../x`) | the structure and export commands would write outside the results folder | `safe_name`: not empty, not `.` or `..`, no `/`, `\`, `:` or control character; an unsafe name is skipped and recorded (`unsafe_sample_name`) |
| A cap (`REFERENCE_FREE_MAP_MAX_PAIRS` and the like) set to text, 0 or a negative number | a traceback, or no reads used | `positive_int`: the default stands |
| A link overlap (`77M` in a SPAdes or Bandage graph) ignored when joining segments | a written plasmid sequence repeated the overlapping bases and was too long | a circular walk of segments `s_0 .. s_(n-1)` with link overlaps `o_i` (the overlap of the link into segment `i`, `o_0` that of the closing link) is `s_0 + s_1[o_1:] + ... + s_(n-1)[o_(n-1):]` with the last `o_0` bases removed; its length is `sum(len) - sum(o)`. A link that is not plain matches (`5M2I3M`), a `*` sequence or a missing segment gives no sequence (`not_written`), never a guessed one. Segments written as `*` take their length from `LN:i:` |
| Links to segments that are not in the file, a bad orientation, an overlap longer than a segment, a second segment of one name, a depth tag of `nan`, `inf`, a negative or text | `KeyError`, `ValueError`, or a NaN depth | dropped and counted in the graph's `dropped` record; a depth must be finite and not negative |
| A dense graph | the cycle search was cut by the number of cycles found, not by the work done, so a graph with astronomically many paths and few cycles could run for hours | the search also stops after `MAX_STEPS = 300 000` node expansions and says it was cut |
| A few chimeric long reads at high depth | with `MIN_SUPPORT = 2` fixed, 3 chimeric reads among 300 would "bridge" a false pairing and lock a walk | a pairing `(p, r, s)` is bridged only when `n(p,r,s) >= 2` **and** `n(p,r,s) >= 0.10 * sum over s of n(p,r,s)`: a share of the reads that enter the repeat from the same entrance |
| A switch with bridged pairings in the switches table | export did `int("p+>x+;q+>y+")` and crashed the first time long reads bridged anything | the bridged count is the number of pairings in the cell; every count is read by `_count` (blank, text, NaN or negative is 0) |
| A segment name with a comma or a quote | a broken Bandage CSV | written with the `csv` module |
| An empty or tiny prediction record | the encoder divided by zero | no windows, no score |
| A corrupt or hand-edited encoder model | a traceback, or a column of NaN | `load_model` checks the shape and finiteness; exit 2 |
| The encoder scoring isolates it was trained on | it would hand the audit its own training labels back as evidence | the model records `trained_on`; a prediction for such an isolate is `trained_on_this_isolate`, blank |
| Weights from a file | a negative or infinite weight turned evidence upside down or poisoned every probability | `read_weights`: finite, `0 <= w <= 3` (temperature `0.3 .. 3.0`); the file carries the calibration gate it was fitted under and a gate other than `passed` is warned about |
| Labels with a missing column, an unknown hypothesis, or two labels for one prediction | `KeyError`, or the last label won silently | `read_labels` refuses all three; labels that match no prediction are counted and said |
| A calibration whose labels are all one hypothesis | accuracy 1.0 and a small ECE: the gate said `passed` having learned nothing | the gate passes only with fused log loss below the strongest single family **and** ECE at most 0.10 **and** at least 2 hypotheses with at least 5 labels each |
| `--min-precision` of 0, 5 or NaN | every outcome 0 or 1: a degenerate calibration, silently | refused: `0 < p <= 1` |
| A garbled SAM or PAF line, a position of 0, a record of length 0 | `ValueError`, or a division by zero | skipped; a bin of empty records links a share of 0 |

**The mapped-read k-mer completeness is circular, and now says what it cannot see.** A prediction whose tail was replaced by foreign sequence scores near 1 (the reads for the missing part do not map, so they are not in the denominator); a prediction with a changed base every 30 positions scores well below 1. The test states both.

**What this does not show.** The tests prove the listed faults are fixed and the invariants hold (probabilities sum to 1 and lie in [0, 1], a Bayes factor is positive exactly when the evidence moved plasmid above its prior, every rate in the target-decoy table is between 0 and 1). They do not show that the evidence, the thresholds or the posterior are right on real isolates: no real isolate has been run. A fault that only appears with a tool, a graph format or a read library the tests did not build is not covered.

#### What the stage-4 panel run measured (24 synthetic isolates, seed 7, `--perturb 6`)

The maintainer's synthetic panel, finished code, WSL with minimap2; one run, not repeated. Nothing here is a real isolate or a real-cohort result.

| Quantity | Value | Reading |
|---|---|---|
| Held-out accuracy / log loss | 0.787 / 0.457 on 216 labelled predictions | strongest single family 1.111, prior only 1.582 |
| Calibration error before / after the temperature step | 0.172 / 0.066 (median temperature 0.40) | gate needs at most 0.10; gate passed |
| Calibration slope | 1.69 | above 1: the model is under-confident |
| Accuracy at 80 % coverage | 0.850 | |
| Isolates called resolved with the repeat shared | 0 of 24 | no false certainty on this panel |
| Target-decoy at threshold 0.5 and 0.6 | 24 of 48 targets pass, 0 of 168 decoys | nothing passes from 0.7: the uncalibrated score is under-confident |
| Mean p(plasmid) of true plasmids, all / 50 % / 20 % / 10 % of reads | 0.552 / 0.322 / 0.122 / 0.122 | confidence falls with less data, as it should |
| Same, decoys | 0.263 / 0.213 / 0.130 / 0.125 | |

Limits: synthetic reads, a panel the maintainer built and also calibrated on (cross-fitted), six isolates in the perturbation arm.

### Real data: a fitted composition model that did not validate, and a long-read bridge check

`plasbench analysis pefr-training-data` fetches complete RefSeq genomes of several genera, drops every assembly and BioSample named under `cohorts/`, and splits each genome into a plasmid and a chromosome file by record header, writing `labels.tsv` (with the genus as `group`) and a SHA-256 manifest. `pefr-encoder train` then fits the 4-mer composition model (137 numbers per 2 kb window, ridge logistic regression) and validates it twice: whole isolates held out, and whole genera held out; it is `validated` only if **both** held-out AUROCs reach 0.85 with at least 10 isolates. On 55 real genomes in 10 genera the AUROCs were **0.717** (isolates out) and **0.630** (genera out) at 60 windows per class, **0.717** and **0.610** at 150, so **the model did not validate and none ships**; the scorer refuses an unvalidated model. The weak figure is the finding: at 2 kb a plasmid's composition is close to its host's. No other window size or k was tried on these genomes, because choosing one that passes on the same held-out genomes would be fitting to the test. `plasbench analysis pefr-orthogonal-check` places a real isolate's contigs on its closed assembly (a replicon is in a contig's set when it covers at least 80 % of the contig, so a repeat found whole on two replicons belongs to both) and judges each long-read bridge as `same_molecule` (one replicon holds all three contigs), `crosses` or `not_judged`. On two real trial isolates with real nanopore reads: all 207 bridges of a one-plasmid *Salmonella* join one molecule; on an eight-plasmid *E. coli* (first 300,000 reads) 447 of 526 judged bridges do (**0.850**) and 79 cross molecules, so a long-read bridge is evidence for a join, not proof of one. Two isolates, one run each; the closed assemblies used reads of the same BioSamples. The table and limits are in [docs/PEFR.md](docs/PEFR.md).

### Not built, and what each needs

* **Calibration on real isolates.** The probabilities start from the maintainer's values; on the synthetic panel the held-out gate was not passed. A real calibration needs multi-clade closed-genome holdouts with hidden truth and at least 10 independence clusters; the real cohorts held locally have 11, 4 and 1 isolates and their labels are not hypotheses. No state or probability is calibrated. The sensitivity table shows how brittle the thresholds are: on the one real isolate, four states flip when thresholds move by 10 %.
* **Mappability- and repeat-corrected depth beyond the masks**, simulated reads from each hypothesis on the real isolate, a second mapper and several k-mer sizes.
* **A learned mobilome or protein encoder that validates.** The 4-mer composition model was fitted on real genomes with genus-held-out validation and did not reach the bar (above); a protein or replicon-grammar model, or longer windows, would need a fresh set of genomes held back for it. Recurrence is a sketch containment and cannot tell a shared backbone from a shared mistake.
* **Orthogonal evidence** beyond a supplied structural-validation file: long-read spanning molecules, a second library, Hi-C, junction PCR. Without one, closure stays "reads and graph only" and nothing is independent of the assembly.
* **Graph provenance:** many tools write a FASTA or bins without unitig identifiers, so graph and agreement evidence cannot be tied to them (`not_assembly_contigs`); structural claims from the graph are then not measured, with the reason, and nothing is inferred.
* **Conditional reconstruction** (rebuilding a plasmid from the evidence) is not built. The claims ledger lists the audit's states and the stage 2 evidence as `software_only`, and the calibration and shared-repeat claims as `untested`.

### Checked so far

`test/test_pefr_audit.py` builds evidence whose answer is known: a clean prediction, one with discordant pairs, one with a chromosomal marker beside a replicon marker (contradiction beats the prior), one with no graph, open ends, no prediction, agreement only, no marker at all, a tool that uses the evidence, AMR placed by one tool, a validated closure item. It checks each state, each caveat, the independence rules (unknown is never independent; the reads that built the assembly are never independent unless declared otherwise), the read-cap caveat in its three cases, the alternatives, a value just under a threshold that flips under a 10 % move and one far from every threshold that does not, the ordered scores handed to the hidden-reference test, the ablation, the next steps, identifiability from the posterior-graph job's real tables on the oracle graph (its repeats come out `supported_not_unique`), determinism, the rules digest, bad rules and a missing table, and that no scorer reads the output. On the one real isolate it was run on (a public isolate, eight predictions, from earlier reference-free runs; no graph job, so identifiability was `not_assessed`): `sequence_supported` was contradicted for deeplasmid (unsupported k-mer share 0.1045), gplas (0.1003) and gplasCC (0.1126) and neutral for mlplasmids (0.0999). gplas and mlplasmids differ by 0.0004 and land in different states, and the sensitivity table flags it: the three states next to the 0.10 threshold are marked unstable. `plasmid_derived` was contradicted for PlasFlow (a universal marker on its prediction), and `structure_order` for the baseline (collapsed k-mers) and plasmidID (excess k-mers). That run shows the table is readable and the states move with the observations; it does not show they are right.


`test/test_pefr_stage2.py` checks stage 2 on inputs whose answer is known: depth built with a GC bias of 2.0 comes back as copy ratios of 1 and 4 (and no slope is fitted from contigs of one GC), read pairs placed across a join give it a probability near 1 while none leave the ends open, a stretch with no reads is masked, recurrence ignores the isolate's own cluster, the posterior sums to one and adds nothing for a family that was not measured, fitted weights stay between 0 and 3, fewer than 10 clusters give `too_few_clusters`, and a seeded synthetic isolate runs through the whole chain (minimap2 present) with the same bytes on a second run.

## Per-bin biological check: does each predicted plasmid make sense?

**What it is.** `plasbench analysis bin-scorecard` (stage 6, `RUN_BIN_SCORECARD`, on by default; also for any plasmid FASTA you give it) asks, for every predicted bin and without a reference, whether its content is what a self-replicating plasmid would hold and whether its contigs belong together. It is a third question beside reconstruction ("can the tool recover plasmids?") and benchmarking ("how accurately?"): *do the recovered plasmids make biological sense?* It is descriptive, changes no score, rank or recommendation, and its thresholds are uncalibrated. Details and commands: [docs/BIN_SCORECARD.md](docs/BIN_SCORECARD.md).

**Where it sits.** PlasBench now has three questions, answered by three separate pieces that do not feed each other. *Reconstruction*: can a tool recover plasmids
(stages 1 to 4). *Biological check*: does each recovered bin make sense as a plasmid, which is this section and needs no reference. *Benchmarking*: how accurately
was it done against a reference (stage 5 scores). The second never changes the third: it adds no number to a score, a rank or a recommendation.

### The formulation (as proposed, in the maintainer's checklist)

* **Replicon.** At least one intact replication gene (MOB-typer, PlasmidFinder). None: an incomplete bin or a chromosomal element. Two incompatible replicons of the same group: two plasmids falsely merged.
* **Mobility.** Relaxase, mate-pair formation and conjugation genes against size: under 15 kb usually mobilizable or not, over 30 kb often conjugative, a 100 kb bin with none to be inspected.
* **Maintenance.** `parA`/`parB` partition genes and toxin-antitoxin modules (`ccdAB`, `hok/sok`) on large low-copy plasmids.
* **Contamination.** No 16S/23S rRNA and no universal single-copy markers (CheckM2 or BUSCO).
* **Copy number.** $\mathrm{CN}_i = D_i / D_{\mathrm{chromosome}}$ for each contig; contigs of one plasmid share one copy number. A short contig carrying an insertion sequence may sit at 2 to 3 times the depth and is flagged but not a reason to reject the bin; a bin half at 1.2x and half at 8.5x merged a low-copy and a high-copy plasmid.
* A scorecard of healthy bin versus likely chimera on replicon, mobility, core genes and depth.

### What is implemented, and where it differs

* **Per bin, six categories, no number.** Replicon, mobility, maintenance, contamination, depth and structure each get `ok`, `flag`, `fail` or `not_measured` with a reason, and the bin a summary of `no_flags`, `review`, `suspect` or `not_assessed`. The checklist's "pass" is not used because it reads as "correct". A bin that is both chimeric and contaminated keeps both flags.
* **No replicon is a flag, not a failure** (the maintainer's choice, matching PEFR): novel or incomplete plasmids can lack one. Two alleles of one replicon type in one bin are a `fail`; two different types are accepted only when `config/replicon_compatibility.tsv` lists them as co-resident (the F-type combinations), otherwise flagged `unreviewed`.
* **Mobility is size-conditional and uses what MOB-typer reports** (relaxase, mate-pair type, oriT, its own mobility call, newly kept by `--mob-extended`). A bin at or above 50 kb with no relaxase and no mate-pair gene is flagged; a small bin is never flagged for lacking them. The checklist's 30 kb and 50 kb are one threshold here, the stricter, in `config/bin_scorecard_rules.tsv`.
* **Maintenance genes by exact symbol, no weighting.** `parA`, `parB`, `parM`, `ccdAB`, `hok/sok`, `relBE`, `vapBC`, `mazEF`, `higBA`, `pemIK`, `stbDE`; `parC`, `parD` and `parE` are excluded because they are also chromosomal. The expectation depends on size (a large bin with none is flagged) but nothing is weighted or added up. The old test in `annotate_proteins.py` looked for "para" and "parb" anywhere in the text and is now exact; this changes the protein-category column, not any score.
* **Contamination uses rRNA and universal markers, not tRNA, and not CheckM2 or BUSCO.** Plasmids carry tRNA genes, and CheckM2 and BUSCO completeness is not defined for a plasmid, so the existing CheckM marker HMMs (prodigal and hmmsearch) are used on the bin's own contigs. One 16S or 23S gene or one marker is a flag; two or more distinct are a fail. Under 20 kb the marker check is not measured (short bins give noise).
* **Depth is relative to an estimate and masks repeats by evidence.** Per-contig depth is the median of window means from the minimap2 alignment (reads below the mapping-quality cutoff add nothing; the assembler's header depth is the labelled fallback). The chromosome estimate is the length-weighted median of long contigs in no bin (the way `copy_number.py` does it), because nothing is verified without a reference. The bin's copy number is the length-weighted median with a MAD. A contig under 2 kb that carries an insertion sequence or is mostly multi-mapped is masked and listed (found by feature, not by the name "IS26"). A bin whose long contigs split into two groups at least 2x apart, each holding at least 3 kb, is a `fail`.
* **Structure** reuses what PEFR reads: graph closure per bin, discordant pairs and low-depth windows per contig. GC difference from the chromosome is shown without a threshold.
* **It is validated against the truth, not assumed.** `benchmark.bin_scorecard_validation.tsv` gives, per rule and size band, sensitivity, specificity and positive predictive value for "merged" and "contaminated" bins on isolates with a reference, with intervals resampled over isolates. Rules that read replicon or mobility markers use only isolates whose truth was not labelled by the same markers (they would agree with themselves).
* **What if the flagged bins were left out?** `benchmark.bin_scorecard_whatif.tsv` gives approximate precision and recall with and without the bins the check flagged, per isolate and pooled. It credits each bin to the truth plasmid it overlaps most (no one-to-one match), so it is not the scorer's `lw_bin_f1` and says so; no headline score changes.
* **Standalone and in a run.** One module for both; `--components` runs a subset. The rules file's SHA-256 goes into `benchmark.bin_scorecard.provenance.json`.
* **Shown in the report.** The report's **Bins** page draws every table above: all bins in a sortable, filterable table, one drawer per bin (contig ring in length order, which is not a genome map; length-weighted copy-number strip; each check with its reason and whether the tool used the same evidence), the validation, what-if and calibration tables, and the program versions the scorecard called (`tool_versions` in its provenance file). Descriptive and uncalibrated, it changes no score or rank. The bin's assembly subgraph, its alignment to the reference, graph-walk order for the ring and an option that hides isolate ids are not built. `docs/BIN_SCORECARD.md` has the page, `config/bin_report_wiring.tsv` the place of every column.

### Added on 29 December, and what each is not

* **A threshold sweep that proposes and never applies** (`bin-scorecard-calibrate`). For `discordant_flag`, `low_window_flag`, `bimodal_ratio`, `kmer_collapsed_flag`, `kmer_excess_flag` and `fail_distinct_hits` it reports sensitivity and specificity at every candidate value the cohort produced, with isolate-resampled intervals and Youden's J = sensitivity + specificity - 1, and one proposal row per threshold. A value is suggested only with at least 5 isolates and 10 problem and 10 clean bins; the rules table is never edited. J treats a missed chimera and a false alarm as equally bad, which is a cost judgment, and the cohort that suggests a value also judges it, so a proposal needs checking on isolates it was not fitted on. No cohort has been run through it, so nothing is calibrated.
* **Replicon pairs seen on sequenced plasmids** (`replicon-cooccurrence`). `config/replicon_cooccurrence.tsv` lists each pair of named replicon types on at least 5 of MOB-suite's 23,240 complete plasmids and on at least 5 % of the rarer type's plasmids. It is observation, not a ruling: a chimeric entry in the database would be counted. The table lists pairs at 5 plasmids and 5 %, but the scorecard accepts a listed pair only at **20 plasmids and 10 % of the rarer type** (`OBSERVED_MIN_PLASMIDS`, `OBSERVED_MIN_SHARE`, written to the provenance file; 22 of the 36 listed pairs pass); the rest stay `unreviewed` and are flagged. The maintainer chose this bar over a pair-by-pair reading, so no person has read the accepted pairs. The curated table's citations were checked against Crossref (Carattoli et al. 2005; Villa et al. 2010) for existence and bibliographic details, not re-read in full.
* **Partition and toxin-antitoxin genes by Pfam family when Bakta and Prokka are absent** (`maintenance-hmm`). Twelve families, each accession and name verified against the downloaded HMM, scored with their own gathering thresholds. It is a domain search: broad families (MinD/ParA-like, PIN) also occur on chromosomes, and the table says which are broad. Setup does not download the HMMs.
* **Depth from long reads**, minimap2 with a long-read preset, the same window-median depth; read pairs do not exist, so the pair check stays blank, and so do the k-mer checks.
* **k-mer collapse and excess per bin**, the per-prediction figures of `reference_free_checks.py` computed on each bin's own k-mers against the short reads, flagged at 0.10 (uncalibrated).
* **CONJScan's plasmid models on bins**, switched on when MacSyFinder is installed. An earlier version of this section said the models were chromosome-only; that was wrong, CONJScan ships `CONJScan/Plasmids`. It has not been run against a real MacSyFinder here.

### Added on 2 January: where features lie, and linked charts in the report

* **`benchmark.bin_features.tsv`** (`plasbench analysis bin-scorecard`, append-only contract, columns `sample, tool, bin_id, contig, contig_length, contig_offset, feature_type, label, source, start, end, strand`). One row per annotated feature of each predicted bin: replicons, mobility and conjugation genes, oriT, chromosomal rRNA, resistance genes and insertion sequences, with the contig, the contig's offset in the bin (contigs laid end to end, longest first) and its start and end. **What it is not:** the maintenance genes (partition, toxin-antitoxin) come from a protein table or a Pfam search that has no coordinates, so they are not on the map; a bin that was not annotated has no rows, which is not the same as having no features; a blank position is written blank, never 0.
* **The feature map in a bin's detail panel.** A circle with one ring per kind of feature **only** when the assembly graph closes the bin (`graph_closed = yes`); otherwise the contigs sit on a line and the panel says a boundary is not a join, because contigs of an open bin are not known to be adjacent. A feature with no position is left out and counted.
* **A replicon network per bin.** An edge for each pair of replicons: green when `config/replicon_compatibility.tsv` lists the pair as found together, blue dashed for a listed multi-allele type, red for two alleles of one type that are not listed (a chimera candidate), grey dashed for any other pair, which is *unverified* and is never drawn as compatible.
* **Linked charts under the matrix** (*Explore the bins*): parallel coordinates of seven features and a GC-difference against copy-number scatter, each with a brush; a ridgeline, a treemap, summaries by size band and up to four bins pinned side by side. Formulas: the ridgeline is a Gaussian kernel density of `log2(median copy number)`, `f(x) = (1 / (n h)) * sum_i exp(-0.5 * ((x - x_i) / h)^2) / sqrt(2 pi)` with bandwidth `h = 0.3` (log2 units, fixed, not estimated); the treemap gives each block an area proportional to the bases of the bins shown; a box is the quartiles of the copy-number MAD by size band, with the range as whiskers. A brush keeps a bin only if every brushed feature has a value inside the range, so a blank is never kept and never read as zero. **What they are not:** none of it computes a score, and the brush hides rows of the table, it does not re-run a check.
* **Provenance extras.** Which tools use which evidence themselves (from `config/tool_evidence_use.tsv`), the SHA-256 of `scores.tsv` at report time with the statement that no flag reads it, and the parameters of each rule as hover text on the check's *rules* link.

### Not built, and what each needs

A report panel for scored isolates and for the validation and calibration tables (the panel in "Isolates without a reference" is drawn); calibrated thresholds (the command exists; it needs a large cohort with an independent truth and a second set of isolates to check a proposal on); a reviewed replicon compatibility table (the observed one is data, and a person should read it); gene-level partition and toxin-antitoxin calls without Bakta or Prokka; real runs of the long-read depth, per-bin k-mer, Pfam and CONJScan additions on real isolates with reads.

### Checked so far

`test/test_bin_scorecard.py` builds bins whose answer is known: a healthy single-replicon bin, two alleles of one type, an unreviewed pair of types, a large bin with no mobility genes against a small one, parA found by exact name and "paraquat" not, a 16S and a 23S gene, a short bin with markers, a 1.2x and 8.5x split, an insertion-sequence contig at 3x that does not fail the bin, a multi-mapped repeat, a run with nothing installed (everything `not_assessed`), and that no scorer reads the tables. `test/test_bin_scorecard_validation.py` builds six isolates with a clean, a merged and a contaminated bin each and checks the counts, the interval, "too few isolates" and the marker-labelled-truth guard. **No real-data run has been made yet**: the thresholds have never been examined on a real cohort.

### Shown in the report: the Reliability and models view

**What it is.** A view of the existing `benchmark.report.html` (no second page) that shows what each evaluation-side model may say yet, and draws every model table as a card with its table, CSV and evidence chip. It is descriptive and exploratory: it reads the tables and cards the analyses wrote and changes no score, rank or recommendation. With no model output the page is byte for byte what it was. See [docs/REPORT_MODELS.md](docs/REPORT_MODELS.md).

**What it shows.** *What may be said yet*: a state chip per model and a progress bar toward its gate (clusters, or held-out units for the conformal gate, from `config/model_gates.tsv`), the reason a model is withheld, the command that runs a model that has not been run, and the cohort run's batch count from `batches/state.json`. *Calibration*: the reliability of the calibrated contig probability, error before and after, precision by tier. *Conformal reliability*: observed against nominal coverage per stratum and the bound per unit. *Evidence families*: each family in sensitivity / false-positive space and the dependence between families. *Repeat copy number*: the feasible copies of each molecule and the alternative assignments. *Ablation*, *Feature models* and *Exact dissimilarity*: the differences against the baseline, against ridge, and the registered value beside the exact one. *Model cards*: algorithm, parameters, seeds, how the run ended, strata, gates and the SHA-256 of every input, with a copy button.

**Formulas and choices.** The reliability curve is the isotonic (pool-adjacent-violators) fit of the observed plasmid share against the calibrated probability, drawn with ten equal-width bins and their Wilson intervals; outcomes come from joining `consensus_contigs.truth_label` by sample and contig, so it exists only for isolates with a reference. The conformal coverage band is `observed +/- 1.96 * se`; **this chart's design is the maintainer's own, no published convention was found, and the help text says so.** A copy-number range is read from `feasible_ranges` (`molecule:n` or `molecule:lo-hi`). **Choice:** the isotonic curve is drawn with the ten bins beside it, because the look of a binned reliability diagram depends on the binning (the binning-free CORP curve of Dimitriadis et al. is the model for this).

**The command bar.** A bar over the view filters the rows already on the page: free text, model state, and a query over column headers such as `stratum = all and heldout_units >= 200`. Operators are `=`, `!=`, `<`, `<=`, `>`, `>=` and `~` (contains), joined by `and`; numbers compare as numbers; a blank never passes a number test; `or` and `not` are refused with a reason and nothing is evaluated as code. The grammar has a Python form (`python/report_query.py`) and a JavaScript form in the page, and `test/test_report_query.py` requires the same answers from both. The bar hides table rows, **dims the chart marks of the rows it hides** (range, bar, stacked-bar, matrix and scatter charts; a curve cannot be dimmed and its card says so) and folds away a card when none of its rows match; the axes never move. The filter is kept in the address, the text box is shared with the Bins search, and **Figure pack (zip)** saves the visible cards as SVG and CSV stamped with the version line.

**Not built.** Linked filtering of a chart's own marks by the bar (the bar acts on tables and cards, not on points); a chart-level brush for the model charts; the conformal and feature-model charts on real data, because the independent-truth cohort run has not produced tables yet (every fitted model is withheld on the 10 shipped isolates) and the charts show the withheld reason instead.

**Checked.** `test/test_model_report_wiring.py` keeps every column of the fifteen model tables and every card key on a card; `test/test_model_charts.py` plants a miscalibration and checks it shows; `test/test_report_budget.py` measures the size and build time; the bar, the brushes and the cross-view search are driven in a headless browser (`PLASBENCH_BROWSER_TESTS=1`, Chrome or Edge).

### Shown in the report: the Evidence workbench view

**What it is.** A view of the existing `benchmark.report.html` (no second page, no command of its own) that lists every PEFR, posterior-graph and model table the run wrote, says where each is drawn, and lets the reader pick an isolate, a tool or a record so that every panel of the view follows. Descriptive and exploratory: nothing here scores or ranks a tool, no scorer reads it, and the browser never recomputes a number.

**What it shows (package W0).** A board with one row per table: its row count and its state, which is *not run* (the run did not write it, never an empty panel read as zero), *planned Wn* (the package that will draw it is not built yet) or *drawn elsewhere* (the Reliability and models view draws it). Counts of isolates and predictions audited, tables written and tables still to draw, and models withheld; "not measured" when the table behind a count does not exist. A bar selects an isolate, a tool or free text, and rows or marks that name another isolate or tool dim or hide; a click, or Enter on a focused row, opens a drawer with the record and its source table. The selection is announced as a `pb:select` event and written after the section name in the address (`#wb-overview?wb=...`), and a reload restores it.

**Formulas.** None yet: this package only counts rows and filters what is on the page. The packages that follow draw the formulas they display (the posterior over explanations, the junction log-likelihood ratio, the GC-corrected copy ratio, expected calibration error, Brier score, conformal coverage and the reliability bound, switch entropy) and this section gains each one, with its choices and what it is not, when its package lands.

**Not built.** The claim matrix and posterior ribbon (W1), the circular evidence map, assembly-graph explorer and contact matrix (W2), the depth, mask and reliability panels with linked brushing into the Reliability and models cards (W3), and the lineage, recurrence and compare panels (W4). `config/workbench_wiring.tsv` names the package for every column; `docs/REPORT_WORKBENCH.md` has the plan.

**Checked.** `test/test_workbench_wiring.py` (every column of the PEFR and posterior-graph tables has a place, and a built package has none left undrawn), `test/test_workbench_view.py` (byte-identical page without the tables, one section, deterministic, escaped) and `test/test_workbench_browser.py` (selection, drawer, keyboard, address restore, in a real browser).

## Tool agreement: do the tools repeat each other, and do they make different mistakes?

**What it is.** `plasbench analysis consensus-evidence` (stage 6, `RUN_CONSENSUS_EVIDENCE`, on by default) reads the files stages 4 and 5 wrote and asks what has to be known before a consensus of plasmid tools is worth building: whether the tools that agree repeat each other's evidence, and whether their mistakes differ. It runs no tool and changes no score or rank. Details, columns and limits: [docs/CONSENSUS.md](docs/CONSENSUS.md).

**Formulas.** Support is counted in independent evidence families (`config/tool_families.tsv`), not tools: a tool that depends on another (gplas2_mob on MOB-recon, PlasmidEC on RFPlasmid, PlaScope and Platon) adds no family. For two tools, over contigs labelled PLASMID or CHROMOSOME, with contig length as weight, let a, b, c, d be the bases both right, only A right, only B right, both wrong. Yule's Q = (ad - bc)/(ad + bc); Cohen's kappa = (p_o - p_e)/(1 - p_e) with p_o = (a + d)/n and p_e = ((a + b)(a + c) + (c + d)(b + d))/n^2. Bin overlap is the length-weighted Jaccard |X intersect Y| / |X union Y| of two bins, one from each tool. The interval is a cluster bootstrap over isolates (1000 resamples, at least five isolates).

**Tiers.** From the same recorded outputs it also gives every contig a tier (`benchmark.consensus_contigs.tsv`): 1 when a strict majority of the independent families that could assess it, at least two, call it plasmid and the agreed core holds a MOB-recon replicon or relaxase hit; 2 when it is single-family with an IS or AMR gene, short and repeat-like, or its core has no replicon; 3 on a conflict between families, or a single family at chromosomal depth with no replicon. Each row carries the rule id and reason. `benchmark.consensus_bins.tsv` flags a database bin spanning graph bins of different depth (`database_over_merge`) or of the same depth (`graph_fragmentation`); a diagnostic only. The thresholds (`config/consensus_rules.tsv`) are fixed judgment calls, not fitted to any cohort. A table of typical size per replicon (`config/replicon_typical_size.tsv`, wide ranges with sources, not validated on a cohort) adds a size check to the bin diagnostics; it never changes a tier.

**Deviations and what is not built.** The shared assembly is checked by sequence, not by name: by SHA-256 of each contig against a graph segment of the same name on either strand, and, because SPAdes names its segments 5, 7, 19 and its contigs NODE_1_length_..., by finding each graph segment inside the contigs. A tool that labels graph segments (gplas2) is projected onto the contigs by that placement (a contig is plasmid when at least half of its bases lie in plasmid segments). **Fused methods (opt-in, all off by default):** `consensus_k`, `consensus_k_rules` and `consensus_mob_gplas2` (`RUN_CONSENSUS_K`, `RUN_CONSENSUS_K_RULES`, `RUN_CONSENSUS_MOB_GPLAS2`; `CONSENSUS_MIN_FAMILIES`, default 2) turn the agreement into a prediction scored like any tool. They are a labelled derived arm: their scores go to `scores.derived.tsv`, never `scores.tsv`, so no ranking, comparison or recommendation sees them (a test checks `scores.tsv` is byte-identical with them on and off), and `benchmark.derived_arm.tsv` shows each beside its parents, with the best-parent-per-isolate oracle labelled as one. This keeps them out of the files instead of marking them in the ranking code, as the plan first said. The report has a **Tool agreement** section for the tiers, diversity, bin diagnostics and the derived arm. The first evaluation (three isolates of the registration trial, `docs/validation/CONSENSUS.md`) is exploratory: `consensus_k` was at or above its parents on all three, but three isolates are below the floor of five and the parents' errors are strongly correlated, so there is no claim that a fused method beats its parents. The family assignments are a judgment from tool documentation and are marked untested in the claims ledger.

## Evaluation-side models: what each assumes, when it is withheld, and what is not built

**What it is.** A set of deterministic statistical models that sit beside the benchmark and never inside a score: calibration of PlasBench's own evidence, estimates of how often each family of tools is wrong without a reference, repeat multiplicity from read depth, and a reference-free reliability score. None of them judges a tool; none changes `scores.tsv`, a rank, an endpoint or `config/prereg.tsv`. The scope decision (models that serve evaluation) and the dependency decision (Python standard library only; no LightGBM, no MILP solver, no numpy) were taken on 2026-12-29 by the maintainer.

**Shared rules (built: `python/calibration_tools.py`, `config/model_gates.tsv`).** Every analysis writes a model card (`<table>.card.json`: algorithm, parameters, seeds, iterations, convergence, work counters, strata, gates, SHA-256 of every input; no time stamps, so the same run writes the same bytes) and a `status` column on every row, from one vocabulary: `ok`, `withheld`, `too_few_clusters`, `in_domain`, `low_support_backoff`, `out_of_domain_uncalibrated`, `ambiguous`, `infeasible`, `underdetermined`, `work_limit_reached`. Work limits are counted steps, never wall-clock time. Splits are by cluster (first eight bytes of sha256 of the cluster label), and a test fails if one cluster sits in two folds.

**Formulas.** Calibration maps a raw score `s` to a probability: Platt, `p = sigmoid(a * logit(s) + b)`, fitted by Newton steps with step halving; temperature, `p = sigmoid(logit(s) / T)`, by golden-section search on `log T`; isotonic, the pool-adjacent-violators fit. Expected calibration error is `ECE = sum_k (n_k / n) * |mean_pred_k - rate_k|` over ten equal-width bins, reported per stratum, and the number that counts is the worst stratum, not the mean. **Deviation from the proposal:** it asked for isotonic regression as the calibrator. Isotonic overfits small samples, so it is used only above a size gate that a committed simulation sets (`docs/calibration_gate_simulation.tsv`, 60 seeds, three true curves): from 500 points up its error stays within 0.005 of Platt's, below that Platt is used. A test re-derives the gate from the table. The simulation validates the code; it says nothing about real data.

**Built.** Calibrated tier precision (`plasbench analysis consensus-calibration`): empirical precision of each tier, a calibrator from the share of independent families calling a contig plasmid, validated leaving one genus out with the clusters shared with that genus purged, and abstention (`ambiguous`, `out_of_domain_uncalibrated`) counted. **Also built.** Latent-class error rates of the independent evidence families (`plasbench analysis latent-class-tools`): sensitivity and specificity of each family estimated from the votes alone, stated as conditional on contigs that at least one tool called plasmid, with a residual-dependence test that flags families which repeat each other and a check against truth where truth exists. **Also built.** Repeat multiplicity from read depth (`plasbench analysis repeat-depth`): every integer copy assignment of a repeat that its depth supports, with a Huber slack, feasible ranges, relative likelihoods, an `underdetermined` flag for molecules of equal depth, and a check of a tool's own placement. The formula is `depth(repeat) ~ sum over molecules j of n_j * depth(molecule j)`, `n_j` a whole number of copies; **deviations from the proposal:** it asked for a negative-binomial count model and a single integer-programming answer; depth is a mean rather than a count, so a Huber loss on the relative residual is used and every assignment within a likelihood margin is reported, because equal-depth molecules have no unique answer. **Also built.** A reference-free reliability bound (`plasbench analysis conformal-confidence`): split conformal prediction of a loss, `P(loss <= predicted + q) >= 1 - alpha` with `q` the k-th smallest calibration residual, `k = ceil((n + 1)(1 - alpha))`, per stratum of taxon group, sequencing mode and size class, backing off only to an ancestor stratum that itself has enough units and independence clusters, and an audit of held-out coverage. **Deviations from the proposal:** it asked for a single nonconformity score combining coverage variance, circularity, completeness and consensus; the predictor of the loss is an input here, and the residual is signed so the result is an upper bound on loss; cross-conformal for few clusters is not built (the answer is withheld instead); the statement is marginal and is worded as empirically calibrated, never guaranteed. **Also built.** An advisory comparison of the ridge difficulty model with naive Bayes and boosted stumps (`plasbench analysis feature-models`): leave-one-group-out AUC, a challenger adopted only when the interval of its improvement over the baseline excludes zero, cross-fitted Platt calibration. **Not built:** the order-k Markov composition feature, because it is a plasmid-versus-chromosome classifier that needs a labelled sequence set. **Also built.** A shadow-mode ablation (`plasbench analysis model-ablation`): each layer against the simplest baseline that applies on the same labelled contigs, overall and in the worst genus, with `adds_value` only when the interval of the improvement excludes zero, and a neutrality test that no scorer imports a layer and no existing file changes. **Validation document.** [docs/MODEL_VALIDATION.md](docs/MODEL_VALIDATION.md) is generated from the gate file, the simulation and the cohort sheets: what each number means, the gates it must pass, the wording rules, and that the cohort that ships (10 isolates in 4 bioprojects) is below the cluster gate. **Also built (2026-12-29).** `plasbench analysis dissim-exact` writes an exact repeat-aware dissimilarity beside the registered `bin_dissimilarity` (it never replaces it): the search is split over the independent components of the bin graph, each with its own call budget. On the 53-isolate PlasEval cohort (212 tool-isolate pairs, `docs/validation/dissim_exact_ecoli53.tsv`) the registered search reached its call cap on 2; the exact method finished one of them (the registered upper bound was 0.003 above it) and reached its own, ten times larger, budget on the other (79 repeat families in one component), so that value is still an upper bound. Whether the registered value should ever move is the owner's decision (`docs/FEATURE_FREEZE.md`). `tools.d/available/reference_arm` is a labelled reference arm (exact cycle packing in the assembly graph, connected-components fallback, standard library only): off by default, never in scoring, never a vote, unit-tested on planted graphs and **not yet run on a real cohort**. `plasbench analysis cohort-run-kit` writes, and never runs, the plan and scripts for the independent-truth cohort (140 isolates, 80 clusters, which meets the cluster gate on paper; roughly 38 GB of reads by a rough estimate), and `plasbench analysis reproduction-kit` is the one command an outside group runs to rebuild these analyses and compare them with recorded hashes (`docs/reproduction_hashes.tsv`); nobody outside the project has done so yet. **What else is not built.** A MILP binner and a gradient-boosted classifier (the proposal's reconstruction pieces) are not built: they would add third-party dependencies, and a model that competes with the tools judged stays a labelled reference arm at most. On the shipped data (10 isolates in 4 bioprojects) every fitted model returns `withheld` or `too_few_clusters`, by design; the gates in `config/model_gates.tsv` (at least 20 clusters, 10 per half, 3 organisms; 200 held-out units before a coverage claim) fill in when the independent-truth cohort has been run. The wording is "empirically calibrated under stated conditions", never "guaranteed".

## Scientific guide for domain experts

> **Start here if you need to decide whether to trust, use, or independently check PlasBench.**
> The **[Scientific Guide](docs/SCIENTIFIC_GUIDE.md)** explains what PlasBench does, how it does it,
> and why, in terms a microbiologist, bioinformatician, AMR scientist, programme lead or reviewer can
> judge without reading the code. It states the scope plainly, defines every metric, lists what has
> A sceptical outside assessment, with every claim tied to a file and line, is in the [independent review](docs/INDEPENDENT_REVIEW.md);
> every review received and what validated each answer is in the [external review and validation log](docs/EXTERNAL_REVIEW_LOG.md). The 215-question reviewer assessment, with a status and the evidence for each question, is the [reviewer assessment matrix](docs/REVIEWER_ASSESSMENT_MATRIX.md). **Everything PlasBench implements, with the file, setting, output, report section and test for each, is listed in the [implementation catalogue](docs/IMPLEMENTATION_CATALOGUE.md).**
> and has not been validated, and tells each kind of expert how to check the claims themselves.

**In one paragraph.** PlasBench benchmarks plasmid-*reconstruction* tools. For isolates that have a
complete long-read or hybrid reference, it runs the tools on the isolate's short reads, maps each
tool's predicted plasmid sequence onto the reference, and scores recovery per reference base, per
plasmid and per bin. It ranks tools within separate input tracks and tasks, with uncertainty that
respects non-independent isolates, and it reports how fragile the ranking is and whether database
overlap could have inflated it.

| PlasBench does | PlasBench does not |
|---|---|
| Compare plasmid-reconstruction and classification tools on a common, reproducible footing | Identify, cluster or classify the plasmids in *your* sample |
| Show how and where each tool fails (contamination, splits, merges, missed plasmids, AMR genes) | Annotate or interpret the plasmids in *your* sample |
| Recommend a tool for a sample without truth, from benchmark evidence | Infer transmission, outbreaks or horizontal gene transfer |
| Report what it could not assess (for example database leakage) | Diagnose, or prove a plasmid is closed or clinically meaningful |

**Contents of the guide**

<!-- GUIDE-TOC -->
1. [What PlasBench is, and what it is not](docs/SCIENTIFIC_GUIDE.md#1-what-plasbench-is-and-what-it-is-not)
2. [Concepts and vocabulary](docs/SCIENTIFIC_GUIDE.md#2-concepts-and-vocabulary)
3. [How it works in one page](docs/SCIENTIFIC_GUIDE.md#3-how-it-works-in-one-page)
4. [Inputs](docs/SCIENTIFIC_GUIDE.md#4-inputs)
5. [The pipeline, stage by stage](docs/SCIENTIFIC_GUIDE.md#5-the-pipeline-stage-by-stage)
6. [The tools evaluated](docs/SCIENTIFIC_GUIDE.md#6-the-tools-evaluated)
7. [Scoring: what is measured, how, and why](docs/SCIENTIFIC_GUIDE.md#7-scoring-what-is-measured-how-and-why)
8. [Ranking and statistics](docs/SCIENTIFIC_GUIDE.md#8-ranking-and-statistics)
9. [Truth quality and leakage controls](docs/SCIENTIFIC_GUIDE.md#9-truth-quality-and-leakage-controls)
10. [Long-read and hybrid tracks](docs/SCIENTIFIC_GUIDE.md#10-long-read-and-hybrid-tracks)
11. [The metagenomic track](docs/SCIENTIFIC_GUIDE.md#11-the-metagenomic-track)
12. [Operational mode: using the evidence](docs/SCIENTIFIC_GUIDE.md#12-operational-mode-using-the-evidence)
13. [Outputs and how to read them](docs/SCIENTIFIC_GUIDE.md#13-outputs-and-how-to-read-them)
14. [Reproducibility and provenance](docs/SCIENTIFIC_GUIDE.md#14-reproducibility-and-provenance)
15. [Configuration reference](docs/SCIENTIFIC_GUIDE.md#15-configuration-reference)
16. [A guide for domain experts: how to check it yourself](docs/SCIENTIFIC_GUIDE.md#16-a-guide-for-domain-experts-how-to-check-it-yourself)
17. [Validation status and known limitations](docs/SCIENTIFIC_GUIDE.md#17-validation-status-and-known-limitations)
18. [Scope matrix](docs/SCIENTIFIC_GUIDE.md#18-scope-matrix)
19. [Further documentation](docs/SCIENTIFIC_GUIDE.md#19-further-documentation)
<!-- /GUIDE-TOC -->

**Reading paths.** *Microbiologist or AMR scientist:* sections 1, 4, 7, 13, 16.1, 17.
*Bioinformatician:* sections 3, 5 to 8, 15, 16.2. *Public-health or programme lead:* sections 1, 12, 13,
16.3, 17, 18. *Reviewer or funder:* sections 1, 17, 18, 16.4.

## How PlasBench compares with plsMD, PlasEval and GAEMR

PlasBench compares plasmid-reconstruction tools. Three neighbouring projects were reviewed in detail while building it
([plsMD](https://github.com/Genomics-and-Metagenomics-Unit-57357/plsMD), [PlasEval](https://github.com/cchauve/PlasEval) and
[GAEMR](https://github.com/broadinstitute/GAEMR)); they do different jobs, and each does something well that PlasBench borrowed or
cannot match. This table states only what was verified in their repositories and in this one. A second, sourced comparison with PlasmidToolBenchmarking and the Plassembler simulation benchmark, with what was and was not read, is in [docs/GAP_ANALYSIS.md](docs/GAP_ANALYSIS.md).

| | PlasBench | plsMD | PlasEval | GAEMR |
|---|---|---|---|---|
| Main job | Benchmark many reconstruction and classification tools | Reconstruct plasmids from a Unicycler assembly using PLSDB | Score plasmid bins against truth bins | Evaluate a genome assembly in general |
| Runs and compares several tools on one footing | Yes: a registry of 20 real tools, three trivial baselines and five demo stand-ins, with separate short-read, long-read and hybrid tracks | One tool | No (scores bin files you supply) | No |
| Builds its own truth | Yes: complete long-read or hybrid references with evidence labels, reference tiers, labelling schemes, a dimer check, ambiguous replicons set aside | No: validated on the authors' own samples | No: truth bins must be supplied | No |
| Scores against the reference rather than the assembly | Yes (per reference base), plus a contig layer and PlasEval-style bin agreement | Contig-level BLAST validation | Contig-level only | Reference comparison of an assembly |
| Statistics across isolates | Cluster bootstrap, sign-flip permutation, Wilcoxon, Holm, species-balanced headline, rank-robustness variants | No significance testing in its validation scripts | Per-sample values only | None (single-assembly report) |
| Treats failures honestly | A failed run scores 0, an undefined metric is blank, infrastructure failures are rerun and never scored | Not applicable | Not applicable | Not applicable |
| Screens for database leakage | Date screen and sequence-level containment for each tool's database | No overlap check in the validation scripts, although it reconstructs against PLSDB | Not applicable | Not applicable |
| Self-frozen protocol (not externally registered) | Frozen parameter table, run manifest, cohort locks, container recipe | Docker image | Python script | Python 2.7 package (GPL-2.0) |
| Tells you what is not established | Yes: validity tier, "not assessed" and "Not run" notes, a limitations section | Not provided | Not provided | Not provided |

**What PlasBench offers a user that the others do not**

1. **A fair comparison.** Every tool is scored on the same truth, the same alignment filters and the same failure rule, and a tool must
   beat three one-line baselines (depth, reference alignment, replicon marker) to count as adding anything.
2. **Truth you can audit.** Labels are checked against replicon, MOB, rRNA and long-read evidence; uncertain replicons are set aside
   rather than guessed; each reference carries a tier that says how it was built.
3. **Uncertainty that respects the data.** Isolates from one study or clone are not treated as independent, so intervals are wide
   when the cohort is thin, and a ranking is reported with how fragile it is.
4. **Failure modes, not just a score.** Perfect, fragmented, merged and missed plasmids; chromosome contamination; AMR genes on the
   right plasmid; plasmid copy number; assembly adequacy; and whether tools agree with each other.
5. **Leakage made visible.** A tool that searches a database is judged separately on plasmids inside and outside it.
6. **A recommendation with its evidence.** The operational mode recommends a tool for a sample only when the evidence gates are met, and
   states whether that recommendation has been tested on held-out studies.
   The optional learned model behind it uses truth-free features only (read depth, the isolate's own assembly statistics, organism metadata); a model fitted on the truth's plasmid size, plasmid count or AMR annotation is refused.

**Where the others are better, or PlasBench is weaker**

- **One small real-data evaluation ships, not a validated ranking.** `results_real_cohort1/` scores three real tools on 10 real isolates (see
  [A real-data evaluation](#a-real-data-evaluation-cohort-1)), but only one of its references reaches reference Tier 2, so it supports no ranking.
  The bundled sample report still comes from a synthetic demo. plsMD and PlasEval report results on real data in their publications; the
  larger run on the independent-truth subset of public-v4 is still to be done.
- **PlasEval is the peer-reviewed reference for bin dissimilarity.** PlasBench now computes the same dissimilarity itself, repeat-aware: a contig
  that sits in several bins is paired copy by copy (branch and bound, capped by `DISSIMILARITY_MAX_CALLS`). Run against the original program
  (`github.com/acme92/PlasEval`, commit 8238356) on Linux, it agreed on best-match precision, recall and F1 and on the dissimilarity in all 59
  cross-check cases, 44 of them with repeated contigs (`test/test_plaseval_crosscheck.py`, run against a PlasEval checkout). That is
  agreement on small constructed and random cases, not on real data, and the original program remains the reference. The paper's 53 isolates ship as the `plaseval-ecoli53` cohort with the paper's published bins, and a
  comparison gate (`RUN_PLASEVAL_GATE`) repeats this check against the original program on every run where it is installed
  (`docs/PLASEVAL_REPLICATION.md`).
  **Result against the original program (reference run, 16 Nov 2026, PlasEval commit 8238356, alpha 0.5):** on the paper's 53 isolates and four tools (212 isolate-tool pairs) the original finished 211 pairs and PlasBench's dissimilarity **agreed within 0.001 on 210 of them** (gplas2, HyAsP and MOB-recon on all 53 isolates each, differences 0.000000; PlasBin-flow on 51 of 52). There were **no disagreements**. One pair, EC_9226_3S1_D with PlasBin-flow (26 repeat families), differs by 0.003 (PlasBench 0.5415, original 0.5385): PlasBench's repeat search hit its call cap there, so its value is a stated upper bound, not an error. One pair, EC_9226_C5_H with PlasBin-flow, did not finish in the original within 900 s and is not compared. The original's answers are kept in `cohorts/plaseval_ecoli53/original_reference.tsv`.
  **Confirm it yourself.** `python python/plaseval_replication.py --out-dir out` re-scores the cohort and writes `out/plaseval_replication.html`; its section *Comparison with the original PlasEval program* shows the verdict, a per-tool table, the agreement scatter and the pairs not compared. Without a PlasEval checkout it compares with the recorded reference run (and says so on the page); with `--plaseval-src` it re-runs the original. The finished page from the reference run is `cohorts/plaseval_ecoli53/replication_report.html`.
- **plsMD reconstructs** ordered, overlap-trimmed plasmids from references and reports copy number and mob-typing for each; PlasBench only
  evaluates such output. Its plsMD wrapper was tested with a stand-in binary and then run once for real on one isolate (31 December 2026, strict F1 0.204 because 79% of its prediction fell outside the alignment gate, one isolate, not a ranking; see `docs/tool-inventory/RUNS.md`).
- **GAEMR is broader as assembly QC** (contamination screening by BLAST taxonomy, gap analysis, insert sizes). PlasBench takes a few of its
  ideas (chimeric contigs, depth anomalies, repeat content) and nothing more.
- The shipped cohorts are small and taxonomically narrow, there is no laboratory confirmation, and PlasBench does not identify, cluster or
  relate the plasmids in your own sample; it benchmarks the tools that do reconstruct them.

See sections 7.9 and 17 of the [Scientific Guide](docs/SCIENTIFIC_GUIDE.md) for the definitions and the limits.

## Evaluation framework: outcomes, metrics and endpoints

A plasmid tool can fail in three separate ways: it can miss plasmid sequence (detection), it can put
the right contigs in the wrong groups (binning), or it can produce a plasmid whose sequence or structure
does not match the reference (sequence reconstruction). PlasBench scores each of these on its own, then
combines them into one per-plasmid verdict, the **correct plasmid reconstruction rate (CPRR)**.

| Evaluation outcome | What it measures | Recommended metrics | PlasBench columns |
|---|---|---|---|
| **Plasmid detection** | Whether plasmid-derived sequence and contigs are identified as plasmid | Precision, recall, F1 (base-level and contig-level); MCC | `mean_precision`, `mean_recall`, `mean_f1`, `micro_f1`, `mean_contig_f1_bp`, `mean_contig_mcc_bp` |
| **Plasmid binning** | Whether contigs from the same plasmid are grouped together, and only with each other | Length-weighted precision, recall, F1; ARI; per-plasmid outcomes; PlasEval (external cross-check) | `ranking_score` (`lw_bin_f1`), `mean_lw_bin_f1_assembly_aware`, `mean_bin_ari`, `total_outcome_*` |
| **Sequence reconstruction** | Whether the reconstructed plasmid sequence matches the reference | Sequence identity, aligned coverage, structural concordance (NGOC, split and merge events) | `benchmark.accuracy.tsv`, `benchmark.missing_regions.tsv`, `benchmark.ngoc.tsv` |
| **Overall (per plasmid)** | Whether each reference plasmid was reconstructed correctly on every criterion above | **CPRR** | `cprr`, `cprr_ci_low`, `cprr_ci_high`, `<tool>.cprr.tsv` |

Notation used below: *P* is the set of truth (reference) plasmids, *B* the set of bins a tool
outputs, *L(p)* the length of truth plasmid *p*, and *m(p)* the bin matched to *p* by the optimal
one-to-one matching (below). All base counts come from `minimap2` primary alignments with overlapping
intervals merged, so no reference base is counted twice.

### 1. Plasmid detection

**Question:** of all the sequence the tool calls plasmid, how much really is, and how much of the real
plasmid sequence did it find?

**Base-level (every tool).** Each reference base is labelled `PLASMID` or `CHROMOSOME`, and the tool's
predicted-plasmid FASTA is projected onto the reference.

| Count | Definition |
|---|---|
| TP | plasmid reference bases covered by a prediction |
| FP | chromosome reference bases covered by a prediction |
| FN | plasmid reference bases not covered by any prediction |
| TN | chromosome reference bases not covered (used only for MCC and specificity) |

$$
\text{Precision}=\frac{TP}{TP+FP}\qquad
\text{Recall}=\frac{TP}{TP+FN}\qquad
F_1=\frac{2\cdot\text{Precision}\cdot\text{Recall}}{\text{Precision}+\text{Recall}}
$$

$$
\text{MCC}=\frac{TP\cdot TN-FP\cdot FN}{\sqrt{(TP+FP)(TP+FN)(TN+FP)(TN+FN)}}\qquad
\text{Specificity}=\frac{\text{chromosome bp}-FP}{\text{chromosome bp}}
$$

F2 and F0.5 (`mean_f2`, `mean_f0_5`) are also reported. Values are macro-averaged (per isolate, then
averaged, species-balanced where possible) and micro-averaged (bases pooled over all isolates); the two
can rank tools differently, so both appear.

**Contig-level (tools that classify assembly contigs).** Each assembly contig is labelled against the
truth: plasmid or chromosome if it matches with **≥ 95% identity over ≥ 80% of its length**. Contigs
shorter than **1 kb**, contigs matching both a plasmid and the chromosome (`AMBIGUOUS`) and unplaced
contigs are excluded, and each excluded group is counted and reported. Precision, recall, F1 and MCC
are then computed twice: by contig count, and weighted by contig length (`*_count`, `*_bp`).
Implementation: `python/contig_classification.py`, cross-checked by an independent alignment-free
scorer (`python/contig_crosscheck.py`).

### 2. Plasmid binning

**Question:** did the tool put each plasmid's contigs into one bin, and keep other molecules out of it?

**Optimal matching.** A bin can overlap several plasmids and a plasmid can be spread across several
bins, so precision and recall are only meaningful after each bin is paired with at most one plasmid.
PlasBench uses a **Hungarian maximum-weight bipartite match** that maximises total aligned plasmid
bases (`python/score_bins.py`), not a greedy overlap rule. Let *a(b, p)* be the bases of plasmid *p*
covered by bin *b*, and *A(b)* all reference bases (chromosome, other plasmids) that bin *b* aligns to.

**Length-weighted binning metrics (the reconstruction ranking endpoint).**

$$
\text{LW precision}=\frac{\sum_{p\in P} a\big(m(p),p\big)}{\sum_{b\in B} A(b)}\qquad
\text{LW recall}=\frac{\sum_{p\in P} a\big(m(p),p\big)}{\sum_{p\in P} L(p)}\qquad
\text{LW }F_1=\frac{2\cdot\text{LW precision}\cdot\text{LW recall}}{\text{LW precision}+\text{LW recall}}
$$

Because the weights are base pairs, a small correctly binned plasmid cannot outweigh a large
mis-binned one. Chromosome bases, bases of other plasmids and unmatched bins all count against
precision. An **assembly-aware** recall (`lw_bin_recall_assembly_aware`) replaces the denominator
with the plasmid bases the assembly actually contains, so a tool is not blamed for assembly gaps.

**Per-plasmid outcome states** (`<tool>.plasmid_outcomes.tsv`; thresholds pre-registered in
`config/prereg.tsv`). The *best bin* is the bin holding most of the plasmid's bases.

| Outcome | Rule |
|---|---|
| `missed` | best-bin recall < 0.50, or no bin at all |
| `fragmented` | another bin also holds ≥ 20% of the plasmid |
| `merged` | the best bin also holds ≥ 20% of another truth plasmid |
| `fragmented_and_merged` | both of the above |
| `perfect` | best-bin recall and precision ≥ 0.95, neither fragmented nor merged |
| `partial` | anything else |

**Descriptive agreement statistics** (never ranked): base-pair-weighted Adjusted Rand Index
(`mean_bin_ari`), NMI, variation of information, homogeneity, completeness and V-measure, with the
unclaimed chromosome left out. **Bin quality tiers**: *high* is ≥ 90% complete and ≤ 5% contaminated;
*medium* is ≥ 50% complete and ≤ 10% contaminated (`benchmark.bin_quality.tsv`).

**PlasEval.** PlasEval results can be imported as an external cross-check with
`plasbench import-external-benchmark`. PlasBench also computes the PlasEval-style dissimilarity itself, repeat-aware; a first-class adapter
that runs the original program as a scorer, and a run on real data, are still open (see [What is still open](#what-is-still-open)).

### 3. Sequence reconstruction

**Question:** once a plasmid is found and binned, is its sequence correct, complete and in the right order?

| Metric | Definition | Output |
|---|---|---|
| **Sequence identity** | matching bases / alignment block length over the bin's alignments to the plasmid; mismatch, insertion and deletion rates decoded from the CIGAR (the four shares of alignment columns sum to 100%) | `benchmark.accuracy.tsv` |
| **Aligned coverage (completeness)** | *a(m(p), p) / L(p)*: the share of the reference plasmid covered by its matched bin | `<tool>.cprr.tsv` (`coverage`) |
| **Missing regions** | count, total length and longest gap of uncovered reference sequence per plasmid | `benchmark.missing_regions.tsv` |
| **Structural concordance (NGOC)** | share of adjacent feature pairs on the reference that are still adjacent, in the same orientation and on the same record in the reconstruction; strand- and circularity-aware | `benchmark.ngoc.tsv` |
| **Split and merge events** | whether a plasmid is spread across bins, or shares its bin with another plasmid | outcome table above |
| **Structural variants** | alignment-derived inversion, relocation and duplication calls (unvalidated) | `call_structural_variants.py` |
| **Feature preservation** | per feature kind (replicon, mobility, AMR, IS, gene): full length, truncated or missed; a truncated gene does not count as recovered | `benchmark.feature_preservation.tsv` |

$$
\text{Identity}(p)=\frac{\text{matching bases}}{\text{alignment block length}}\qquad
\text{Coverage}(p)=\frac{a\big(m(p),p\big)}{L(p)}\qquad
\text{NGOC}=\frac{\text{conserved adjacent feature pairs}}{\text{adjacent feature pairs in the reference}}
$$

Identity is left **blank** where the reference was polished with the benchmark's own reads, because the
truth would then carry those reads' errors (`python/mask_accuracy.py`).

### Correct plasmid reconstruction rate (CPRR)

$$
\text{CPRR}=\frac{\text{Number of correctly reconstructed plasmids}}{\text{Total expected reference plasmids}}\times 100
$$

The denominator is every truth plasmid in the scored samples, including plasmids the tool missed
entirely, so a tool cannot raise its CPRR by declining to predict. Plasmids are pooled across samples
(a micro average), and the 95% confidence interval is a 1,000-resample **cluster bootstrap** that
resamples independent isolate clusters, not individual plasmids (`cprr_fields` in
`python/headline_design.py`).

A plasmid counts as correctly reconstructed only when it meets **every** pre-specified criterion
(`correct_reconstruction` in `python/score_bins.py`):

| Criterion | Rule (default) | Column in `<tool>.cprr.tsv` | Option |
|---|---|---|---|
| **Correct plasmid identification** | the plasmid is matched to a bin by the optimal one-to-one matching | `identified` | – |
| **Correct contig assignment, without substantial contamination** | ≥ 95% of the matched bin's aligned bases belong to this plasmid, so chromosome and other plasmids together are ≤ 5% | `share_ok` (`bin_share`) | `--cprr-min-share` |
| **Not fragmented** | no other bin holds ≥ 10% of the plasmid | `not_split` | `--split-threshold` |
| **Adequate reference coverage** | the matched bin covers ≥ 95% of the reference plasmid | `coverage_ok` (`coverage`) | `--cprr-min-coverage` |
| **High sequence identity** | the matched alignments reach ≥ 99% identity; applied only where base-level comparison is valid (not for truth polished with the benchmark's own reads) | `identity_ok` (`identity`) | `--cprr-min-identity` |
| **Correct structural organisation, including circularity where established** | *Proposed; not yet part of the CPRR verdict.* Structure is currently reported beside CPRR as NGOC, split and merge events and SV calls, and circular references as `complete_circular_plasmid_recall`, which shows the reference circle was fully covered but does not claim the tool closed it. | – | – |

Each plasmid row records `correct` (all criteria) and `correct_without_identity` (all except identity).
The aggregate uses `correct` where identity is valid for the sample and `correct_without_identity`
where it is not, so CPRR is never penalised for errors that are in the truth rather than the tool.

CPRR is defined only for tools that output bins; classification-only tools show "not bin-scored".
Circularity is still **not** a CPRR criterion.

### Pre-registered endpoints, by task

Three evaluation tasks answer three different questions and are ranked separately, never against one another. The task of a tool is the `evaluation_task` of its row in
`config/tool_capabilities.tsv`; the endpoints are in `config/prereg.tsv` (`primary_endpoint`, `primary_endpoint_reassembly`; `ranking_metric()` in `python/headline_design.py`):

| Task | Question | Primary endpoint (ranks tools) | Key secondary |
|---|---|---|---|
| Classification | Is this sequence plasmid-derived? | Base-level F1 | MCC, precision, recall |
| Binning reconstruction | Are the existing contigs grouped into the right plasmids? | Length-weighted binning F1 (`lw_bin_f1`) | CPRR |
| Sequence reassembly | Is the plasmid sequence produced, completely and accurately? | **Isolate-level CPRR** (`sample_cprr`): correct plasmids / truth plasmids per isolate, averaged over isolates | Length-weighted binning F1 |

**Why three.** A classifier labels sequence, a binner groups contigs that already exist, a reassembler writes new sequence. Judging a reassembler by whether it labelled sequence, or a
binner by whether it produced a plasmid, asks a question the tool does not attempt. Before this change (v0.4.0 and earlier) the task was decided by whether a tool was binning-capable, so plasmidSPAdes was ranked as a
classifier and Plassembler, Hybracter and plsmd shared a track with the binners; that is fixed. CPRR is judged per isolate, which keeps the same per-isolate bootstrap, species macro-average and paired tests.
From short reads complete recovery is rare, so a reassembler's CPRR can sit near zero there; binning F1 is reported beside it. The revised endpoints are marked *proposed* in the pre-registration until you confirm them.

**CPRR robustness outputs** (descriptive; they never change a rank):

| Output | What it shows | Where |
|---|---|---|
| Threshold sweep | Pooled and isolate-weighted CPRR with the coverage and bin-share criteria both set to each value from 0.80 to 0.99 (step 0.01); identification, not-split and identity unchanged | `benchmark.cprr_threshold_sweep.tsv` |
| Sweep AUC | Normalised area under the pooled CPRR curve over 0.80-0.99, so no single cut-off decides how a tool reads | leaderboard `cprr_auc` |
| Isolate-weighted CPRR | Mean of per-isolate rates, so an isolate with many plasmids cannot dominate | leaderboard `cprr_isolate_mean`, `cprr_isolates` |
| Stratified CPRR | CPRR per plasmid size band, replicon, MOB type and AMR carriage, and per reference tier | `benchmark.recovery_by_replicon.tsv` (`cprr`, `n_cprr_assessed`); `benchmark.reference_tiers.tsv` (`cprr`) |

## Running on an HPC cluster (no GUI)

No window, root, Docker or compute-node internet is needed. On the login node, then submit:

```bash
plasbench hpc doctor --cohort public-v1                      # what this machine offers; exit 3 lists the fixes
plasbench hpc prestage --cohort public-v1 --dbs              # download inputs and databases
plasbench hpc script --scheduler slurm --cohort public-v1 --batch-size 5 --plan --out v1.sbatch   # never submits by itself
jid=$(sbatch --parsable v1.sbatch); sbatch --dependency=afterok:"$jid" v1.consolidate.sbatch
plasbench status --study public-v1 --exit-code               # 0 clean, 1 problems, 2 running, 3 stale or pending
plasbench results show --study public-v1                     # leaderboard as text
```

PBS, SGE, LSF and HTCondor (`--scheduler pbs|sge|lsf|condor`), Apptainer, scratch, quotas, requeue and troubleshooting: [docs/HPC.md](docs/HPC.md).

## Benchmark workflow

The benchmark runs as numbered stages (`scripts/run_all.sh`; run selected stages with
`bash scripts/run_all.sh 3 4 5`, or everything with `plasbench run`). A sample that fails a stage is
recorded and skipped, not fatal to the run.

<p align="center"><img src="docs/images/workflow.svg" alt="PlasBench workflow: a, inputs and truth construction; b, short-read assembly and the tools; c, scoring layers, statistics and the recommendation" width="100%"></p>

*Figure. The pipeline at a glance: a, inputs and truth construction; b, short-read assembly and the tools, grouped by class; c, scoring layers, statistics and the recommendation. Regenerate it with `python python/report_workflow.py --out docs/images/workflow.svg`.*

The same flow as numbered stages:

```mermaid
flowchart TD
    A[Cohort TSV<br/>accessions] --> S0[0 Setup<br/>check tools and databases]
    S0 --> S1[1 Download<br/>complete reference + matched Illumina reads]
    S1 --> S2[2 Truth<br/>label each reference sequence plasmid / chromosome]
    S1 --> S3[3 Assemble<br/>fastp trimming + SPAdes / Unicycler]
    S3 --> S4[4 Run tools<br/>each enabled tool + its adapter]
    S1 -. long reads, opt-in .-> S7[7 Long-read / hybrid reconstruction<br/>Flye+MOB-recon, Plassembler, Hybracter]
    S4 --> F[Standard predicted-plasmid FASTA<br/>and bin table per tool]
    S7 --> F
    S2 --> S5
    F --> S5[5 Score<br/>minimap2 to reference; detection, binning,<br/>sequence and CPRR metrics]
    S5 --> S6[6 Aggregate<br/>per-track leaderboards, CIs, paired tests,<br/>diagnostics, HTML report]
    S6 --> S8[8 Operational reconstruction<br/>run the selected method on a new sample]
```

| Stage | Script | What it does | Main outputs |
|---|---|---|---|
| 0 Setup | `00_setup.sh` | Creates directories, checks required tools and databases, and offers to install missing ones (conda manager, tool profiles, Platon, MOB-suite and Bakta databases). | ready environment |
| 1 Download | `01_download.sh` | Per sample, downloads the complete long-read/hybrid reference assembly with its NCBI sequence report (ground truth) and the matched Illumina reads from SRA. | `results/download_status.tsv` |
| 2 Truth | `02_truth.sh` | Builds the truth table from the sequence report: every reference sequence labelled plasmid or chromosome. Headline uses NCBI labels (Scheme 3); other schemes are sensitivity analyses. | `truth.tsv` (`sequence_id`, `molecule_type`, `length`) |
| 3 Assemble | `03_assemble.sh` | Quality-trims reads (fastp) and assembles them (SPAdes/Unicycler) into the shared contig set the classification tools use. | contigs; `results/assembly_status.tsv` |
| 4 Run tools | `04_run_tools.sh` | Runs each enabled tool (mob_recon, Platon, plasmidSPAdes, gplas and others in `adapters/REGISTRY.md`); its adapter writes a standard output. | `results/<sample>/pred_<tool>.plasmid.fasta`, bin tables |
| 7 Long-read / hybrid (optional) | `07_long_read_reconstruct.sh` | Native long-read and hybrid tools, each off by default; runs before scoring so its predictions join the same pass. Needs a cohort declaring read independence from the truth (§4.9). | long-read and hybrid predictions |
| 5 Score | `05_score.sh` | Maps each prediction to the reference with minimap2 (primary alignments only) and computes the detection, binning, sequence-reconstruction and CPRR metrics above. | per-sample score rows, `<tool>.cprr.tsv`, `<tool>.plasmid_outcomes.tsv` |
| 6 Aggregate | `06_aggregate.sh` | Builds one leaderboard per input track (short-read, long-read, hybrid), with bootstrap CIs, paired permutation and Wilcoxon tests (Holm-corrected), diagnostics and the HTML report. Ranks each track on its pre-registered endpoint (above). | leaderboard TSV + Markdown, `benchmark.cprr_threshold_sweep.tsv` and other `benchmark.*.tsv`, HTML report |
| 8 Operational (separate) | `08_operational_reconstruct.sh` | For one new sample with no reference truth, runs only the method the benchmark selected; it is not scored. | reconstructed plasmids for that sample |

Results are never pooled across input tracks, and a tool that crashes on a sample scores F1 = 0 there,
so it cannot improve its rank by failing on hard isolates.

## How scoring works (at a glance)

One metric covers every tool, whether it classifies existing contigs (Platon,
mob_recon) or reassembles plasmids (plasmidSPAdes, gplas): each tool's predicted
plasmid sequence is projected onto the complete reference, and the score is
computed **per reference base**. Implementation: `python/score_plasmids.py`
(called by `scripts/05_score.sh`); full details in [docs/METHODS.md](docs/METHODS.md).

**Procedure (per sample and tool)**

1. **Truth.** Every base of the complete long-read/hybrid reference is labelled
   `PLASMID` or `CHROMOSOME` (`truth.tsv`: `sequence_id`, `molecule_type`, `length`).
2. **Prediction.** The tool emits a FASTA of the sequence it believes is plasmid
   (an empty file if it predicts nothing).
3. **Mapping.** The FASTA is mapped to the reference with
   `minimap2 --secondary=no`. Primary alignments only, so repeats cannot inflate
   a claim across several replicons. Optional filters: minimum alignment length,
   identity, MAPQ and query coverage. Query coverage counts all of a record's
   alignments to one reference sequence together, so a circular plasmid that starts
   elsewhere than its reference is kept whole.
4. **Coverage.** Overlapping alignments are merged, so each reference base counts once.
5. **Confusion matrix** (positive class = plasmid):

| Term | Meaning |
|---|---|
| **TP** | reference **plasmid** bases covered by a prediction |
| **FP** | reference **chromosome** bases covered by a prediction |
| **FN** | reference **plasmid** bases not covered |

### Base-level metrics (precision, recall, F1)

All three are computed from the base counts TP, FP and FN above, once per
(sample, tool) pair. Each task has its own ranking endpoint (see the [endpoints by task](#pre-registered-endpoints-by-task)):
base-level F1 for classification, length-weighted binning F1 for binning reconstruction, isolate-level CPRR
for sequence reassembly. A leader is named only when it also leads under strict scoring and the paired test separates it from the runner-up there too.

#### Precision = TP / (TP + FP)

- **What it is:** of all the reference bases the tool claimed as plasmid, the fraction
  that really are plasmid.
- **Example:** a tool covers 100 kb, of which 90 kb is true plasmid and 10 kb is
  chromosome. Precision is 90 / 100 = 0.90.
- **Why it is used:** it is the complement of chromosomal contamination. A tool can
  recover every plasmid by calling the whole genome plasmid, and precision is what
  punishes that. It matters to anyone who will act on the output, for example when
  annotating resistance genes as plasmid-borne.
- **Reading it:** 1.0 means no chromosome was claimed. Low values mean the tool is
  pulling in chromosomal sequence.

#### Recall = TP / (TP + FN)  (also called completeness)

- **What it is:** of all the true plasmid bases, the fraction the tool recovered.
- **Example:** an isolate has 200 kb of true plasmid and the tool covers 150 kb of it.
  Recall is 150 / 200 = 0.75.
- **Why it is used:** it is the complement of missed plasmid. A tool that predicts one
  tiny correct contig has perfect precision but near-zero recall, and recall is what
  exposes that.
- **Reading it:** 1.0 means every true plasmid base was covered. Low values mean
  plasmids were missed or only partly recovered.

#### F1 = 2 · precision · recall / (precision + recall)

- **What it is:** the harmonic mean of precision and recall.
- **Why it is used:** precision and recall trade off against each other, so neither
  alone ranks tools fairly. The harmonic mean is low if *either* is low, so a tool
  cannot score well by maximising one at the expense of the other. It is the
  classification endpoint (mean F1 across samples); the other tasks rank on their own endpoints.
- **Reading it:** 1.0 is perfect reconstruction at base level. 0 means no overlap with
  the true plasmid sequence.

**Edge cases (deliberate):**

| Situation | Precision | Recall | F1 | Reason |
|---|---|---|---|---|
| Tool predicts nothing, isolate has plasmids | blank | 0 | **0** | Abstaining must be penalised. Leaving F1 blank would drop exactly the samples a tool failed on from its average. |
| Isolate has no true plasmid, tool predicts nothing | blank | blank | blank | The tool did the right thing. Scoring it 0 would read as failure. |
| Isolate has no true plasmid, tool predicts something | 0 (TP is always 0) | blank | blank | Recall and F1 are undefined with nothing to recall. Use the negative-control metrics below. |

Undefined values are written as blank, never as `0`, so a missing value cannot be
mistaken for a real zero.

### Supplementary metrics (they never replace a task's endpoint)

These explain *why* an F1 came out as it did. They are reported next to the primary
metrics but never used to rank tools.

#### Per-plasmid recovery (object-level view)

Base-level recall pools all plasmids together, so it cannot tell "one big plasmid
fully recovered and three small ones missed" from "all four partly recovered". These
metrics count whole plasmids instead. For each true plasmid, `completeness` is its
covered length divided by its total length.

| Metric | Definition | Why it is used |
|---|---|---|
| `plasmid_recall` | Fraction of true plasmids with completeness at or above the recovery threshold (default 0.90, set with `--plasmid-recovery-threshold`). `recovered_plasmid_count` is the numerator. | A "how many plasmids did it get" answer, which is how users often think about the problem. |
| `plasmid_recall_ge50` | Fraction of true plasmids at least 50% covered. | Separates a half-assembled plasmid from one that was barely started. |
| `plasmid_recall_ge90` | Fraction of true plasmids at least 90% covered. | The stricter band, kept at a fixed value even if the configurable threshold changes. |
| `complete_circular_plasmid_recall` | Fraction of circular truth plasmids that are essentially fully covered (completeness ≥ 0.99995). Only defined when circular truth is supplied with `--circular-plasmids`. | The strictest per-plasmid claim. It shows whether a plasmid was recovered whole. |

Two tools can share the same `plasmid_recall` and mean F1 while one has plasmids
50% complete and the other 100% complete. The graded bands expose that difference.

#### Negative-control metrics (false-positive behaviour)

On an isolate with no true plasmid, precision, recall and F1 are undefined (see the
edge-case table), so these are the only metrics that can measure false positives there.

| Metric | Definition | Why it is used |
|---|---|---|
| `isolate_specificity` | (chromosome bp − FP) / chromosome bp: the fraction of chromosome *not* wrongly claimed. The classic true-negative rate. | Tells you how clean a tool is on a plasmid-free genome. |
| `chromosome_fp_bp` | Number of chromosome bases claimed as plasmid (equal to FP). | The absolute amount of contamination. |
| `fp_predicted_record_count` | Number of distinct predicted contigs with any coverage on chromosome. | "How many separate contigs were wrongly called plasmid" can be more informative than "how many bases". |

#### Prediction-side diagnostics (not counted as FP)

These describe predicted bases that cannot be scored as TP or FP. They are kept out of
the confusion matrix on purpose, so the core precision stays conservative and defensible.

| Metric | Definition | Why it is used |
|---|---|---|
| `mapped_pred_bp` | Predicted bases that align to a truth-labelled reference sequence. | The denominator-side view of what could be scored. |
| `unmapped_pred_bp` | Predicted bases that align nowhere. | Likely mis-assembly or contamination, a failure mode different from calling chromosome plasmid. |
| `off_truth_pred_bp` | Predicted bases that align only to a reference sequence absent from the truth table (e.g. a contig the NCBI sequence report never classified). | A different failure from "does not align at all". Not scorable either way. |
| `ambiguously_mapped_pred_bp` (and `unambiguously_mapped_pred_bp`) | Predicted bases with retained alignments to *both* a plasmid and a chromosome sequence, found with a secondary-alignment run. | Flags repeats and shared elements where the molecular assignment is genuinely uncertain. It never changes TP, FP or F1. |

**The burden of unverified sequence, per tool.** The leaderboard pools these diagnostics over the isolates, so a
tool whose output largely cannot be checked is visible at a glance (columns appended last; blank, never 0, when the
scores do not carry them):

| Leaderboard column | Meaning |
|---|---|
| `total_predicted_bp`, `total_unmapped_pred_bp`, `total_off_truth_pred_bp`, `total_ambiguous_pred_bp` | Predicted bases in total, and those that align nowhere, only off the truth, or to both a plasmid and a chromosome. |
| `unmapped_fraction`, `off_truth_fraction`, `ambiguous_fraction` | The same as shares of the predicted bases. |
| `precision_gap` | Permissive minus strict precision: how much precision rests on bases that could not be scored. |

The report shows them in *Ranking confidence* (unmapped, off-truth, alternative placement, precision gap).

#### SV-PRR (CPRR with the structural calls beside it)

- **What it is:** among the plasmids a tool reconstructs correctly by CPRR, the share that no structural-variant
  call touches (`sv_prr`, `sv_prr_correct`, `sv_prr_plasmids` in the leaderboard; per isolate in
  `structural_summary.tsv`).
- **Why it is used:** a plasmid can pass CPRR's coverage and identity bars and still carry a rearrangement.
- **How to read it:** it is reported beside CPRR and **never ranks tools**. CPRR, its definition and every rank are
  unchanged. The structural calls are alignment-derived and not yet supported by reads or the assembly graph, so
  SV-PRR is no more validated than they are.

#### AMR gene recall and circular plasmid recall

- **`amr_gene_recall`:** fraction of curated antimicrobial-resistance gene intervals on
  true plasmids that are at least 90% covered (`--amr-gene-recovery-threshold`).
  *Why:* resistance genes are the usual reason to reconstruct plasmids, so it measures
  recovery of the sequence that matters most clinically. It needs a curated AMR truth TSV.
- **`circular_plasmid_recall` / `circular_truth_plasmid_recovery`:** fraction of
  circular reference plasmids recovered at the recovery threshold. *Why:* it shows
  whether tools recover circular replicons. It only says the *reference* plasmid is
  circular and covered. It does not claim the tool closed the circle.

Both are blank unless the matching curated truth file is supplied.

#### PR-AUC (threshold-free ranking quality)

- **What it is:** the area under the precision-recall curve for tools that give each
  contig a probability instead of only a yes/no call (the `adapters/SCORES.md` contract).
  The script includes contigs in order of descending probability, recomputes precision and
  recall at each threshold, and integrates with the trapezoid rule. The curve starts at
  (recall 0, precision 1.0), the standard convention.
- **Why it is used:** F1 depends on the tool's own chosen cut-off. PR-AUC shows how good
  the underlying scores are, whatever cut-off is used. It is output only for tools that
  supply probabilities, and the curve points go to `--pr-curve-out`.

### Scoring parameters

| Option | Default | Effect |
|---|---|---|
| `--min-alignment-length` | 1 | Drop alignments shorter than this many bases. |
| `--min-alignment-identity` | 0.0 | Drop alignments with matches / block length below this. |
| `--min-alignment-mapq` | 0 | Drop alignments with lower mapping quality. |
| `--min-alignment-query-coverage` | 0.0 | Drop a record's alignments to a reference sequence when together they cover less than this fraction of the record. |
| `--plasmid-recovery-threshold` | 0.90 | Completeness needed to count a plasmid as recovered. |
| `--amr-gene-recovery-threshold` | 0.90 | Coverage needed to count an AMR gene as recovered. |

These are the script's own defaults, which keep every alignment. The pipeline, the Galaxy wrapper and the
installed `plasbench-score` command apply the **pre-registered** filters instead: length 200, identity 0.90,
MAPQ 20 and query coverage 0.20 (`config/prereg.tsv`; `MIN_ALIGNMENT_*` in `config/config.sh`).
`plasbench-score` fills in any of the four that a call leaves out, and a direct `score_plasmids.py` run with
none of them prints a note saying so.

**Aggregation and ranking** (`python/aggregate_results.py`)

- Tools are ranked separately within each track (short-read, long-read, hybrid), and within each of the three evaluation tasks, on that task's pre-registered endpoint: length-weighted binning F1 for binning reconstruction, isolate-level CPRR for sequence reassembly, base-level F1 for classification (see [Pre-registered endpoints, by task](#pre-registered-endpoints-by-task)).
- Ranking uses only plasmid-bearing samples that every tool in the track has a result
  for (`ranking_basis = shared_samples`). A tool that crashed on a sample counts as
  F1 = 0 there, so it cannot rise by failing on hard isolates.
- Uncertainty: a deterministic 1,000-resample bootstrap CI on mean F1, paired per-sample
  differences with win/tie/loss counts, and `significant_vs_runner_up` (sign-flip
  permutation test, Holm-corrected: exact (every sign pattern) for 6 to 12 independent units, 10,000 permutations above that; needs at least 6 independent
  units, otherwise `not_assessed`).

**Optional diagnostics (never ranked).** Stage 6 also writes
`benchmark.recovery_by_replicon.tsv`, which breaks per-plasmid recovery down by replicon
(Inc/rep) and MOB type, and the HTML report shows it next to an optional QUAST structural
summary (`RUN_QUAST_DIAGNOSTICS=1`, off by default; see [INSTALL.md](INSTALL.md)). The same
stage also writes a ranking-robustness table, a truth-label audit and the evidence-gated
performance-by-stratum table, each shown in the report. A draft AMR truth can be generated
from reference annotation with `plasbench derive-amr-truth` (or `DERIVE_AMR_TRUTH_DRAFT=1`);
it is never scored until a human reviews and promotes it. Every standalone analysis is
available as `plasbench analysis <name>` (`plasbench analysis --list`). Details:
[docs/METHODS.md](docs/METHODS.md).

**Caveats.** The metric is base-level: a plasmid split into many contigs scores the
same as one assembled whole (bin-level, split and merge metrics are reported
separately). Metagenomic communities use a different scorer (`python/metagenomics.py`); see the
[metagenomics guide](docs/METAGENOMICS.md).

For each isolate the pipeline:

1. downloads a **complete reference assembly** (long-read/hybrid → ground truth) and the
   **matched Illumina reads** from NCBI/SRA;
2. labels every reference sequence **plasmid vs chromosome** from the NCBI sequence report;
3. QC-trims and assembles the short reads;
4. runs each plasmid tool (**mob_recon, Platon, plasmidSPAdes**, gplas optional);
5. maps each tool's predicted-plasmid sequence back onto the reference and computes
   **base-level precision / recall / F1**;
6. aggregates all samples into a **leaderboard** (TSV + Markdown) for the pitch.

> **One metric, every tool.** Classification tools and re-assembly tools are made
> comparable by projecting each tool's predicted-plasmid sequence onto the reference and
> asking, per reference base: *did the tool correctly call this base as plasmid?*
> `recall` = completeness (fraction of true plasmid recovered); `precision` = 1 −
> chromosomal contamination.

---

## Metric framework, implementation review and roadmap

Benchmarking plasmid **reconstruction** is not benchmarking classification or assembly. A reconstruction tool is not only
answering "is this contig a plasmid?"; it must group contigs into bins that each correspond to one original plasmid, recover as
much of that plasmid as it can, keep its sequence, structure and features intact, and avoid pulling in chromosome or other
plasmids. No single number captures that, so PlasBench reports several, at three levels and in five dimensions.

| Level | Question | Typical metrics |
|---|---|---|
| **Base pair** | How much plasmid sequence is recovered, how pure and how accurate is it? | recall (completeness), precision, F1, identity |
| **Contig / bin** | Were contigs grouped correctly, and are plasmids whole or fragmented? | length-weighted binning F1, CPRR, split and merge events, bin quality tiers |
| **Structural and functional** | Are the right bases in the right order, and are the genes and features still there? | NGOC, inversions, full-length feature recovery, AMR gene recall |

**Recall and precision, defined for reconstruction.** For a truth plasmid *p* matched to a bin *q*: recall = (bases of *p* covered
by *q*) / (length of *p*), also called coverage or completeness; precision = (bases of *q* that align to *p*) / (length of *q*),
also called query coverage or purity. F1 is their harmonic mean. These are only meaningful after an **optimal one-to-one
matching** of bins to truth plasmids, because a bin can partly overlap several plasmids and a plasmid can be split across several
bins. PlasBench does this with a Hungarian maximum-weight bipartite match (`python/score_bins.py`), not a greedy overlap rule.

**Why clustering statistics are not the primary score.** NMI, homogeneity and completeness treat every contig equally (ignoring
length), are inflated by the huge chromosome bin, and are not repeat-aware (an IS element can legitimately sit in several
plasmids). PlasBench reports NMI, variation of information, homogeneity, completeness and V-measure only as **descriptive**
secondary metrics, weighted by base pairs and with the unclaimed chromosome left out, so two of those three objections are
addressed in the implementation. Repeat-aware matching is implemented for the PlasEval-style dissimilarity (`python/bin_agreement.py`), not for these clustering statistics; repeat effects are also reported as diagnostics.

### The five dimensions

Each dimension is measured, reported on its own, and shown in the HTML report. None of them changes the headline ranking
(the length-weighted binning F1 for binning reconstruction, isolate-level CPRR for sequence reassembly, base-level F1 for classification, with CPRR or binning F1 as the key secondary endpoint).

| Dimension | Question | Status | What PlasBench reports | Script |
|---|---|---|---|---|
| **1. Reconstruction accuracy** | Are the aligned bases correct? | **Done** | Identity, mismatch, insertion and deletion rates (shares of alignment columns, summing to 100%), decoded from the alignment CIGAR. Blank where the truth was polished with the benchmark's own reads, because the truth would then carry the reads' errors. SNP concordance is not computed: it needs known variant positions, which a single same-isolate reference does not have. | `alignment_accuracy.py`, `mask_accuracy.py` |
| **2. Completeness** | How much of each plasmid is recovered? | **Done** | Reference coverage (recall), missing bases, number and length of missing regions, per-plasmid completeness, plasmid recall, 50% and 90% bands, complete circular recall, CPRR. | `score_plasmids.py`, `alignment_accuracy.py` |
| **3. Structural fidelity** | Is the structure, order and topology right? | **Done** (with limits) | NGOC (adjacent feature pairs still adjacent, same orientation, same record; strand and circularity aware), bin split and merge events, circular recall, alignment-derived inversion, relocation and duplication calls (unvalidated), bin quality tiers (high, medium) and homogeneity and completeness. | `feature_preservation.py`, `bin_quality.py`, `call_structural_variants.py` |
| **4. Biological feature preservation** | Are genes and functional elements retained? | **Done** | Per feature kind (replicon, mobility, AMR, insertion sequence, gene): expected, full length, truncated, missed, and mean covered fraction. A truncated gene is not counted as recovered. AMR gene recall against curated truth. | `feature_preservation.py` |
| **5. Computational performance** | Is it efficient and reliable? | **Done** | Success rate, resource failures kept apart from tool failures, median and 90th percentile runtime, peak memory, thread-seconds per recovered plasmid, CPU utilisation (where recorded), and a runtime and memory scaling exponent against reference size. | `performance_summary.py` |

The same layer adds: **statistical power** (the smallest paired difference this cohort can detect, per tool pair, and the
clusters needed for a target difference: `power_analysis.py`), **scenario tags** (simple, complex, annotated, challenging,
plasmid-free, with performance per scenario so a tool cannot look better because it met easier isolates: `scenario_tags.py`),
and **reproducibility across repeated runs** (`compare_runs.py`, which needs two or more result directories).

### Why the composite is optional, and how it is built

A weighted composite is easy to read and easy to misuse: weights are a judgement, speed can buy back missing plasmids, and
near-duplicate metrics double-count. PlasBench therefore pre-specifies **endpoints** for the headline and offers a composite
only as an optional, descriptive view (`python/composite_score.py`, shown in the report as "Five-dimension view"):

- weights live in `config/composite_weights.tsv` (default accuracy 30, completeness 20, structure 25, biology 15,
  performance 10, described as a proposal, not a standard);
- each component becomes a 0-100 score and a dimension is the mean of its components;
- a dimension is used only if **every** tool in the track has it, otherwise it is dropped for all and listed, and weights are
  renormalised, so a composite is never compared across tools scored on different dimensions;
- **gates**: a tool whose accuracy or completeness dimension is below its minimum (default 50) is shown but **not ranked**,
  however fast it is;
- **sensitivity**: the rank with each dimension left out, and over 500 random reweightings its mean, best and worst rank and
  the share of draws in which it is first. A ranking that does not survive this should not be reported as a ranking.

Raw values and dimension scores always appear next to it. The composite never changes the leaderboard.

### Which task is being benchmarked?

All of them, in separate tracks that are never pooled. Tools that take **reads** and tools that take an **assembly** are ranked
within their own input track (`short_read`, `long_read`, `hybrid`). Tools that **reconstruct** plasmids (bins) are ranked apart
from tools that only **classify** contigs. **Metagenomic** communities use a separate bin-scoring track with its own truth
([docs/METAGENOMICS.md](docs/METAGENOMICS.md)). Evaluation metrics, truth and thresholds differ by task, so one undifferentiated
scorecard is not used.

### How PlasBench maps to the individual metrics

| Metric | Status | What PlasBench does | Where |
|---|---|---|---|
| Base-pair recall, precision, F1 | Done | Plasmid bases covered (TP), chromosome bases covered (FP), plasmid bases missed (FN). | `score_plasmids.py`; `mean_f1` |
| Recall / precision after optimal matching | Done (binning-capable tools) | Hungarian match; length-weighted binning F1 is the reconstruction headline. | `score_bins.py`; `ranking_score` |
| Proportion perfectly reconstructed | Done | CPRR: truth plasmids reconstructed whole, alone and accurately. | `<tool>.cprr.tsv`; `cprr` |
| Nucleotide identity, mismatch, indel rates | Done | Where truth is independent of the benchmark's reads. | `benchmark.accuracy.tsv` |
| Missing regions | Done | Count, total and longest gap per truth plasmid. | `benchmark.missing_regions.tsv` |
| Sensitivity and specificity | Done | Base-level sensitivity equals recall; specificity is per isolate. Contig-level versions are below. | `recall`; `isolate_specificity` |
| Contig-level classification (count-based and length-weighted) | Done | Assembly contigs labelled against truth (≥ 95% identity over ≥ 80% of the contig; contigs < 1 kb excluded; contigs matching both plasmid and chromosome are AMBIGUOUS and excluded, not multi-assigned; unplaced contigs excluded); each counted and excluded group is reported. Precision, recall and F1 per contig and per base. Tools that output reassembled sequences are marked not applicable. | `contig_classification.py`; `mean_contig_f1_count`, `mean_contig_f1_bp` |
| Matthews correlation coefficient | Done | Count-based and length-weighted, because plasmid contigs are a small minority. | `mean_contig_mcc_count`, `mean_contig_mcc_bp` |
| Micro versus macro averaging | Done | `mean_*` and the ranking score are macro (per isolate, then averaged; species-balanced when possible); `micro_precision/recall/f1` pool bases over all isolates. The two can rank tools differently, so both are reported. | `micro_f1`; `mean_f1` |
| Adjusted Rand Index | Done (descriptive) | Base-pair weighted, over the same contingency table as NMI. AMI is not computed. | `bin_ari`; `mean_bin_ari` |
| Completeness against the assembled length | Done | Binning recall also measured against the plasmid bases the assembly's plasmid contigs cover, so tools are not blamed for assembly gaps. | `lw_bin_recall_assembly_aware`, `mean_lw_bin_f1_assembly_aware` |
| Probability calibration | Done (probability tools) | Brier score, expected calibration error, reliability diagram. | `<tool>.calibration.tsv`; `mean_brier_score` |
| Trivial baselines | Done | `baseline_coverage` and `baseline_reference` scored like tools; each tool says whether it beats them. | `baseline_predictors.py`; `beats_best_baseline` |
| NMI, variation of information, homogeneity, completeness, V-measure | Done (descriptive) | Base-pair weighted; unclaimed chromosome excluded. | `bin_summary`; `benchmark.bin_quality.tsv` |
| Bin quality tiers (high, medium) and yield | Done | At least 90% complete and at most 5% contaminated is high; at least 50% and 10% is medium. | `benchmark.bin_quality.tsv` |
| NGOC (gene-order conservation) | Done | Projection of truth features through the alignments; gene-order with a gene table, landmark-order with landmarks only. | `benchmark.ngoc.tsv` |
| Feature and gene recovery | Done | Full length, truncated, missed. | `benchmark.feature_preservation.tsv` |
| Median and IQR by size band and ARG status | Done | Per-plasmid completeness within <10 kb, 10-50 kb, >50 kb and by resistance-gene carriage. | `benchmark.recovery_by_replicon.tsv` |
| Repeat-aware matching | Done for the PlasEval-style dissimilarity | Branch-and-bound pairing of repeated contig copies in `bin_agreement.py`, with a labelled cap; agrees with the original program on 59 cross-check cases (44 with repeats). Not applied to the one-to-one binning F1 or the clustering statistics, whose repeat effects remain diagnostics. | `bin_agreement.py`; `repeat_ambiguity_bp`; `test/test_plaseval_crosscheck.py` |
| Base-level MCC, F2, F0.5, abstention rate | Done | MCC with chromosome bases not predicted as true negatives (blank, never 0, when undefined); F2 and F0.5; abstention rate = share of isolates where the tool returned nothing. | `mean_mcc`, `mean_f2`, `mean_f0_5`, `mean_abstention_rate` |
| Per-plasmid outcome states | Done (binning tools) | Perfect, fragmented, merged, partial, missed per truth plasmid, with contamination of its best bin; thresholds pre-registered. | `<tool>.plasmid_outcomes.tsv`; `total_outcome_*` |
| Contig-level binning F1; shared and unassigned contig lengths | Done (parallel layer) | Hungarian matching over PLASMID contigs; never the headline. | `contig_bin_f1_bp`; `contigs_ambiguous_bp`, `contigs_unplaced_bp` |
| Independent second scorer (contig layer) | Done | Alignment-free k-mer labels and separately written metrics, compared per sample and tool. | `contig_crosscheck.py`; `benchmark.contig_crosscheck.tsv` |
| AMR placement | Done (curated AMR truth) | Each gene copy on its own plasmid (level 2) and a same-replicon plasmid (level 1), per gene class. | `benchmark.amr_placement.tsv` |
| Labelling schemes | Done | Headline on pre-registered Scheme 3 (NCBI labels); Scheme 1 and the evidence scheme re-ranked as sensitivity analyses. | `benchmark.label_schemes.tsv`; `scheme:*` rank variants |
| Wilcoxon signed-rank and equivalence | Done | Beside the permutation test; exact for n ≤ 25; equivalence within ±0.05. | `wilcoxon_p_value_holm`, `equivalent` |
| Recommender regret and gap closed | Done (synthetic data only) | Leave-one-study-out regret, near-optimal and top-1 rates, gap closed, `benchmark_only` verdict; warning PPV and sensitivity; leave-taxon-out. | `benchmark.recommender_eval.tsv`, `benchmark.warning_eval.tsv`, `benchmark.leave_taxon_out.tsv` |
| Database-dependent recovery vs novel plasmids | Done (installed databases) | Two checks. Date screen: release dates are filled for every installed or pinned database (MOB-suite, Platon, geNomad, PlaScope, RFPlasmid). Sequence check: each truth plasmid is aligned to the tool's own database FASTA (MOB-suite's found automatically; others via `TOOL_DATABASE_FASTAS`), and per-plasmid recovery is reported inside vs outside it. | `flag_database_overlap.py`, `database_containment.py`; `mean_recovery_in_tool_database` |

### The headline metric set

| Task | Headline numbers | Where to read them |
|---|---|---|
| Classification (plasmid vs chromosome) | Length-weighted F1 and MCC, with count-based versions beside them; base-level F1 as both macro and micro averages | Report "Classification and reconstruction metrics"; leaderboard `mean_contig_f1_bp`, `mean_contig_mcc_bp`, `mean_f1`, `micro_f1` |
| Reconstruction (which contigs form one plasmid) | Length-weighted binning F1 (the ranking endpoint) and ARI | `ranking_score`, `mean_bin_ari`, assembly-aware `mean_lw_bin_f1_assembly_aware` |
| Error types | Perfect (CPRR and per-plasmid outcomes), fragmented, merged, chromosomal contamination, missed plasmids | `cprr`, `total_outcome_*`, report "Plasmid outcomes" |

Everything else is supplementary. Related metric definitions appear in the gplas/gplas2, HyAsP and
PlasBin-flow papers and in published comparisons of MOB-recon, plasmidSPAdes and Platon; verify each source's
exact definitions before citing them alongside PlasBench's.

### What is still open

These need data, compute or an external tool, not code, or are being done elsewhere. Nothing below is claimed as done.

| Priority | Gap | Why it is still open |
|---|---|---|
| 1 | **A real-data run on `public-v3` (98 isolates), published with intervals, per-sample tables and the manifest** | Needs compute and data. Every ranking and performance claim depends on it. |
| 2 | **More species reaching the species-balanced minimum** | `public-v3` has 22 independent long-read-first *E. coli* clusters but only 5-13 for each other species; NCBI ran short of qualifying genomes within the search limits. |
| 2b | **Database dates and sequence checks for tools not yet installed** | Plassembler/Hybracter, PLASMe, PlasmidHunter, Plasmer and plASgraph2 databases are not installed here, so their dates are blank with the reason. |
| 3 | **Independent audit of references, and read support for every truth replicon** | Needs the reads and curation. |
| 4 | **An external validation cohort, and a simulation that the intervals have their nominal coverage under clustered sampling** | Needs data and a study design. |
| 5 | **Plasmid-free, hard-structure and taxonomically broader isolates** | Data curation. |
| 6 | **The result of the PlasEval comparison gate on the 53-isolate cohort, and a first-class adapter** | The cohort, the paper's bins, the gate and the error-profile charts are built; the gate needs the original program and a machine that can run it. |
| 7 | **Contig-level abstention (unclassified) rate** | No wrapped tool reports an explicit "unclassified" contig call; isolate-level abstention is reported. |
| 7b | **Register the protocol externally** | The pre-registered parameters are frozen inside the repository (`config/prereg.lock.json`), but nothing is registered with a timestamping registry. [Steps](docs/PROTOCOL_REGISTRATION.md). |
| 7c | **Recommender on a multi-study real cohort** | `public-v1` has few independent studies; the recommender's verdict needs a broader real cohort. The contig layer is now cross-checked every run against an independent alignment-free scorer. |
| 8 | **NGA50, AMI, and multi-membership scoring of ambiguous contigs** | NGA50 needs contig-level misassembly breaks; AMI's expected-information term is impractical over base counts; ambiguous contigs are currently excluded (the stated rule), not multi-assigned. |
| 8b | **Stratification by plasmid copy number** | Needs per-plasmid read depth for every truth plasmid; size, ARG status, species, tier and database membership are stratified already. |
| 9 | **Documentation split**: a short quick start plus reference documents | A README this long is hard to keep true; a larger editorial task. |

### Scoring specification and panel examination

The pre-registered scoring specification and the panel's examination (rounds 1-5 and the
edge-case lab) are implemented on top of the metrics above:
[docs/PREREGISTRATION.md](docs/PREREGISTRATION.md) lists every frozen decision,
[docs/PANEL_ALIGNMENT.md](docs/PANEL_ALIGNMENT.md) maps each panel question to the change, and
the [question bank](docs/FAQ_QUESTION_BANK.md#panel-examination-rounds-1-5-and-edge-case-lab)
answers each one. Recorded decisions: the headline is scored on **NCBI labels** (Scheme 3), and a
**tool crash or missing output scores F1 = 0**. Each addition has its own report section and an
explicit "not run" note when it is switched off.

### Areas of expansion

- **Cohort breadth**: cap *E. coli*, add *Enterococcus*, *Pseudomonas*, *Vibrio*, Gram-positive and African clinical, veterinary and environmental isolates; fill blank depth, plasmid-count and study fields.
- **Scenario benchmarks**: a curated panel per scenario (simple, complex, annotated, challenging) once enough isolates exist ([docs/SCENARIOS.md](docs/SCENARIOS.md)).
- **Long-read track**: a long-read depth ladder and a clear statement of which samples qualify.
- **Metagenomic track**: more real physical-community truth, beyond the BMock12 control.
- **Temporal and geographic hold-outs**: evaluate on isolates newer than every tool's database.
- **Surveillance outputs**: per-tool yield of resistance-plasmid recovery by gene class (ESBL, carbapenemase, colistin), once curated AMR truth exists for enough isolates.
- **Usability**: a pre-built container or notebook route for laboratories without Linux administration.

What this benchmark does **not** do, and should not be read as doing: identify the plasmids in your sample, infer
outbreaks or transmission, or confirm that a candidate is a real closed plasmid. See the [FAQ](FAQ.md) for the evidence behind each statement,
the section-by-section answers to the reviewer question bank, and the list of what is still open.

---

## 0. Which route do I take?

| You are… | Go to | You need |
|---|---|---|
| a laboratory that wants to run the benchmark | **[Section 3 — step by step](#3-standard-lab-workflow-from-a-new-machine-to-your-first-leaderboard)** | a Linux machine, or Windows with WSL2 |
| a laboratory benchmarking a mixed community | [Metagenomic workflow](#metagenomic-community-workflow) below, then [`docs/METAGENOMICS.md`](docs/METAGENOMICS.md) | declared community manifest, graph/bin outputs, and truth when scoring is required |
| a laboratory recording PCR, conjugation, long-read, or Hi-C evidence | [Orthogonal validation](#orthogonal-validation-evidence) below | reviewable evidence TSV with accession, DOI, protocol, or laboratory-record reference |
| someone who would rather install nothing | [Container](#container) below | Docker only |
| someone who would rather not use the command line | [The PlasBench window](#the-plasbench-window-no-command-line) below | PlasBench installed, and a web browser |
| modifying PlasBench, or citing exact source | [Source checkout](#source-checkout) below | git and conda |

**If you are not sure, use [Section 3](#3-standard-lab-workflow-from-a-new-machine-to-your-first-leaderboard).**
It writes out every command, from a machine with nothing installed to a finished
leaderboard, and assumes no prior experience with conda or bioinformatics tooling.

The short version of that route is:

```bash
curl -fL -O https://raw.githubusercontent.com/ubeffiong/plasbench/main/scripts/install_latest.sh
bash install_latest.sh --tools
conda activate plasbench
plasbench test
```

…but there are databases and an NCBI key to set up as well, so follow Section 3 rather
than only these six lines.

---

### The PlasBench window (no command line)

Everything in this README can also be done from the PlasBench window, and the command line stays fully supported:
every page runs an ordinary `plasbench` command, and the window has its own terminal.

**Starting it.** The installer puts a **PlasBench icon** on your desktop and in the applications (Start) menu.
Double-click it: PlasBench starts and its window opens. Double-click it again while PlasBench is running and you get the
same window back; a second copy is not started. **Quit** (top right) stops PlasBench. Its studies, settings and jobs
are kept. From a terminal the same thing is:

```bash
plasbench ui                 # start PlasBench and open its window
plasbench ui --tab           # open it in a normal browser tab instead of an app window
plasbench ui --no-browser    # only print the address (a server, or another browser)
plasbench desktop-icon       # (re)make the icon; --remove takes it away, --no-desktop keeps it to the menu
plasbench picker-check       # Browse does not open the folder window? PASS or FAIL per step (--interactive lets you pick a folder)
plasbench runtime status      # where the tools run (conda or Docker) and what Docker looks like; use conda|docker, check, pull, build
plasbench runtime use docker  # run the tools in a container of the PlasBench image (PLASBENCH_RUNTIME); `plasbench run --runtime docker` for one run
plasbench runtime doctor      # Docker engine health: PASS/FAIL per check with evidence, proxies, a numbered plan of safe steps (exit 0 healthy, 3 problems; --json)
```

The window is a page served only to this computer (127.0.0.1). Each start gets its own session key, so other programs
and web pages cannot use it, and nothing is sent anywhere. It opens as an app-style window, with no tabs or address
bar, in Edge or Chrome when either is installed. Otherwise it opens in your default browser.

**What the icon does on each kind of computer**

| Computer | The icon | Where the tools run |
|---|---|---|
| Linux (Ubuntu, Debian, Fedora, ...) | applications menu + desktop (`~/.local/share/applications/plasbench.desktop`) | natively, from the `plasbench` conda environment |
| macOS (Intel or Apple Silicon) | `~/Applications/PlasBench.app` + a link on the desktop | natively, from the `plasbench` conda environment (Apple Silicon: Rosetta for tools without an arm64 build) |
| Windows | install PlasBench **inside WSL2 (Ubuntu)**; the installer then puts the icon on the **Windows** desktop and Start menu. It starts PlasBench inside Ubuntu, and the window opens in your Windows browser. | inside WSL2: the benchmark tools are Linux programs and do not run on Windows itself |

The icon runs `scripts/plasbench_launcher.sh`. That script finds conda, mamba or micromamba and activates the
`plasbench` environment. Then it starts the window and writes its messages to `~/.plasbench/ui/launcher.log`. Every
check, install and run started from the window finds the environment's tools, however the window was started.

**Conda or Docker?** Conda is the normal way: `plasbench install-tools` (or **Set up this computer**) creates the
`plasbench` environment in your home folder, without administrator rights. Docker is an alternative, not a
requirement. The release image `ghcr.io/ubeffiong/plasbench` carries every tool. `scripts/docker_run.sh plasbench run
...` runs a command in it, with your downloads, settings and studies folder mounted, so results land in the same
study folders. **Set up this computer → This computer** shows what this computer is, the way PlasBench should run
there, what is still missing, and the Docker command when Docker is available.

**No Docker yet?** `plasbench install-tools docker` (or **Install Docker** on the Tools page) detects your computer and Docker's state and installs Docker Desktop where it can: `winget` on Windows and WSL 2 (Windows asks you to approve the installer; you accept Docker's licence yourself) or Homebrew on macOS. On Linux, and for Docker Engine inside WSL, it prints the exact sudo commands for you to run: PlasBench never runs sudo. Exit code 20 means steps were handed to you (the window shows *Waiting for you to finish in ...* and a **Re-check** button). See INSTALL.md, "Installing Docker".

| Page | What you do there |
|---|---|
| **Home** | See how ready this computer is, the next setup step, and your latest results. Run the offline demo in one click. |
| **Set up this computer** | A checklist of everything PlasBench needs (Python, Bash, conda, the core tools, databases, NCBI access, disk space), each with an **Install** or **Fix** button. Enter your NCBI email and API key. Install any tool profile, upgrade PlasBench, or run the test suite. |
| **Tools** | Every built-in tool and every tool you added: task, track, input, whether it is installed, its reference database, and a switch for whether it runs by default. Install a missing tool from its row. |
| **Add your own tool** | A form that writes the tool's manifest for you ([Section 5.11](#511-add-your-own-tool-and-benchmark-it)), with insertable `{contigs}`, `{graph}`, … placeholders, a live check that lists anything to fix, and **Save & install**. **How it works** explains every section, placeholder and output format, and walks through a full example (adding MOB-recon as your own tool) that you can load into the form. |
| **Settings** | Every setting PlasBench reads, its default and its explanation, searchable. Your changes are saved to `config/local.env` on this computer, and clearing one returns to the default. |
| **Workspace & studies** | Every benchmark is a study with its own folder (results, report, logs and a record of how it was run). Choose and check the workspace that holds them (free space, drive type, cloud-sync warnings), see every study, open its report or folder, start a new one. **Manage** a study from its row: notes and tags, rename, copy, archive and restore (nothing is deleted), delete (shows what goes and needs the name typed back), export and import a zip bundle with checksums. `git init` lives in the working directory, one repository for all studies. |
| **New benchmark** | A five-step wizard: the isolates (demo, a bundled cohort, your own sheet, or the metagenomic track), the tools (built-in on/off and your own), resources, outputs and stages, then a review of the exact command before it starts. |
| **Your own isolates** | Point PlasBench at the folder(s) where your reads and reference genomes are. **1 Get a sheet**: download a template (your own isolates, a public NCBI cohort, a truth table) with the rules written in it. **2 Find my files**: it finds every isolate, shows its reads, the reference it was matched to and how sure that is, its labels and a guessed organism; you fix a name, tick what you want and **Place the selected isolates** (originals never changed). **3 Quick test**: opens every file the way a run will and passes, warns or fails each thing, including whether the reads come from the reference's isolate; each failure says what to do and links to the [guide](docs/INPUT_GUIDE.md), and **Fix what can be fixed** repairs what has one right answer. **Label sequences** is the one decision left to you: which reference sequences are plasmids. Then **Benchmark this sheet**. Adding a single isolate by hand (`plasbench init-local`) is still there. |
| **Cohorts** | The bundled study sets. **Details** shows what each holds: description, isolates and species, plasmids in the truth, read depth, BioProjects and the download size. Breakdowns cover organism, truth tier, how the truth was assembled, origin and country. A searchable table lists every sample, with NCBI links, host, isolation source, collection date and how its reference was sequenced (from the cohort's lock). Validate a cohort, or benchmark it in one click. |
| **Runs & reports** | **Run sessions**: every benchmark you started, grouped as ongoing (with stage, isolate and percentage progress), needing attention (failed, interrupted or cancelled: one click to **Resume**, finished work is kept) and completed (open the report, run again). Runs are detached from the window, so closing it, losing the connection or quitting with *Quit and keep running* does not stop them, and a new window finds them again. Below, every results folder with the leader of each task: open the report, export a PDF, or rebuild the report. |
| **Jobs** | Everything started from the window, with its exact command line, how it ended, its full log, and **Run again**. |
| **Version control** | Git without the command line, for your **runs**: **one repository, in the working directory** (where `git init` lives), holding every study's record, sample sheets, settings, result tables, reports, figures and logs, with one history and one remote. A study that already has a repository of its own keeps it. The PlasBench program is not tracked, because updates replace it. A managed `.gitignore` keeps heavy data out: reads (FASTQ, SRA, FAST5/POD5), alignments (BAM, SAM, CRAM and their indexes), variants (VCF/BCF), assemblies and sequences (FASTA, GFA, GFF), aligner indexes and tool databases, archives, tmp folders and credentials. You can add your own rules under **Ignored files**, and **Test a path** shows which rule decides. You get status, staging, commit, branches, remote, fetch/pull/push, and a colour-coded history: you are here, pushed, not yet pushed, and merges, with details on hover. Diffs and commits open as tabs, and every commit is checked for raw data, secrets, patient identifiers and files too large for GitHub. Git is optional: `plasbench install-git` installs Git for Windows with Git Bash on Windows, or the conda-forge git elsewhere. |
| **All commands** | Every `plasbench` command and option as a form, generated from the command line itself, so nothing is missing. Each shows the command it will run before you run it. |
| **Guides** | This README and every guide, readable in the window. |

**Run sessions: following, resuming and never losing a run.** Every benchmark you start from the window (`plasbench run`, the demo, a report build) runs under a **detached runner**
(`plasbench/jobrunner.py`) that is not a child of the window, so a run keeps going if the window is closed, the connection drops, the terminal that started `plasbench ui` is closed, or you
choose **Quit and keep running**. Beside each run's log the runner keeps its process id, a heartbeat and its exit code, and a new window reads them and finds the run again. On
**Runs & reports > Run sessions**:

| Group | What it holds | What you can do |
|---|---|---|
| **Ongoing** | runs going now, including ones started by an earlier window | follow progress (stage, isolate, percentage, last log line), open the live log, answer a question the run asks, Cancel |
| **Needs attention** | failed, interrupted (the computer or PlasBench went away) or cancelled runs | **Resume** (the same command again: finished work is kept and reused), read the log, open the folder, Remove |
| **Completed** | finished runs | open the report, read the log, Run again, open the folder |

*Details* on a card shows the stages (done, current, waiting), the exact command, the results folder and, for a resumed run, the run it continues. A run that stopped while nobody was looking is
announced once with a **Resume** button, and the *Runs & reports* entry shows a badge with the number; `#runs/attention` opens that group directly. Progress is read from the run's own log (`Running
stages`, `STAGE n`, `=== ... on <isolate> ===`, `Stage n ... complete`), so it works for a run started earlier and for one that has ended. It is an estimate for a person watching, never a
measurement: a log without markers (the offline demo) gives an indeterminate bar and the last log line, and a run that has not ended never shows 100%. If the connection drops the window shows a
banner and keeps retrying; the full-screen notice appears only after about 45 seconds and says the runs are not lost. A run whose runner disappeared without recording an exit (the machine was shut
down) is shown as *interrupted*, never as still running.

**The console** is fixed at the bottom of the window. It opens at a quarter of the window's height; drag its top edge
to resize it, or collapse it to its title bar. It has two tabs:

* **Job output.** What a command started from the window prints, live. You can keep working, cancel it, or copy its
  log. When a command asks a question (for example "Install the missing items now? [y/N]"), the console highlights it.
  Answer in its reply box or with its Yes/No buttons.
* **Session log.** What happened in this session, one line per event: the window started, commands started from
  the pages and how they ended, answers typed into their questions, cancels, terminal commands, settings, workspace
  and study changes. Earlier sessions can be chosen from its list. **Save as script** downloads the session as a
  bash script that repeats it: every command that succeeded, in order and in its folder. Failed or cancelled
  commands, PowerShell commands and typed answers are kept as comments, so read the script before running it. The log
  is kept in `~/.plasbench/ui/sessions.jsonl`. Secret settings are never written to it, and answers typed with "hide"
  are masked.
* **Terminal.** Type your own commands, as in any terminal: `ls studies`, `tail -n 40 logs/run.log`, `plasbench
  check`, `git log`. Commands start in the PlasBench folder, and `cd` moves within it and the studies workspace (not
  elsewhere on the disk). `plasbench` there always means this PlasBench folder. The command box is one line, grows as you type (Shift+Enter adds a line, Enter runs), and can be dragged taller.
  Up and Down recall earlier commands,
  and each command is recorded in `~/.plasbench/ui/terminal_history.jsonl`. On Linux and macOS it is your login shell,
  with the environment's tools on PATH. On Windows it is Ubuntu (WSL) when installed, with PowerShell as an option.
  Commands receive no keyboard input, so start interactive or long work from the pages, where its questions are
  answered in Job output.

**Side panel and tabs.** **Panel** in the top bar opens a panel on the right, as wide as the navigation on the
left, with three tabs:

* **Studies** (the default) is a folder tree of your studies. Expand a study to see its results, logs and record. A
  report opens in a report tab, and a table, log or text file opens as a read-only tab. Each study also has buttons
  for its report, its Git and its folder.
* **Jobs** lists what is running and what ran, with cancel, and shows a job's output in the console.
* **Git** (Ctrl+Shift+G) shows the chosen study's changes, commit, branches, remote, tracked files and a
  colour-coded history.

The main area works like a browser. It opens with an **Overview** tab, and every page you open from the navigation
becomes its own tab. Reports, files, diffs and commits open in tabs next to the one you are on. A report tab has
**Open in browser**, and Ctrl+click on any report link opens it in your browser directly. Close a tab with its × or
a middle-click.

The Terminal tab offers each Linux distribution installed in WSL (Ubuntu, Debian, ...), Git Bash and PowerShell on
Windows, and your login shell elsewhere. `git` and `plasbench` work in each. If WSL does not respond, the terminal
says so and suggests `wsl --shutdown`.

**Help on every page.** Each page has a **Help** button, the **?** in the top bar does the same, and so does
<kbd>F1</kbd>. It explains what the page is for, how to use it step by step, what is good to know, and the
equivalent command.

The window never does anything the command line cannot, so a colleague can repeat any step by copying its command.
`--port` chooses the port.

On a remote server, start it there and forward the port to your own computer, then open the printed address
locally: `ssh -L 8770:127.0.0.1:8770 you@server`, then `plasbench ui --no-browser` on the server.

---

### Container

**Docker from the window.** On **Set up this computer**, the **Environment** card switches where the tools run, Conda or Docker (`plasbench runtime use docker`); runs started by the window or `plasbench run` then execute inside this image with your folders mounted at the same paths, and an image that cannot be pulled is built from this Dockerfile after you agree (`plasbench runtime build`). Settings: `PLASBENCH_RUNTIME`, `PLASBENCH_DOCKER_IMAGE`, `PLASBENCH_DOCKER_PULL`, `PLASBENCH_DOCKER_EXTRA`. See the User Guide, "Choosing where tools run".


The image carries every tool and the MOB-suite database already built in.

```bash
docker pull ghcr.io/ubeffiong/plasbench:latest
docker run --rm ghcr.io/ubeffiong/plasbench:latest plasbench demo
```

Or build it yourself from a release archive or a checkout:

```bash
docker build -t plasbench:local .
docker run --rm plasbench:local plasbench demo
```

Run a real benchmark, keeping every output on the host:

```bash
docker run --rm \
  -v "$PWD/config:/work/config:ro" \
  -v "$PWD/data:/work/data" \
  -v "$PWD/logs:/work/logs" \
  -v "$PWD/results:/work/results" \
  -e DATA_DIR=/work/data \
  -e LOG_DIR=/work/logs \
  -e RESULTS_DIR=/work/results \
  -e PLATON_DB=/work/data/db/platon/db \
  --env-file .ncbi.env \
  plasbench:local plasbench --project-root /opt/plasbench run \
  --samples /work/config/accessions.tsv
```

**The Platon database is not bundled.** Mount one at `/work/data/db/platon/db`
(see [step 7a](#step-7--install-the-two-reference-databases) for how to obtain it), or
set `RUN_PLATON=0`. MOB-suite's database *is* baked into the published image; if you
build your own image without it, mob_recon downloads ~450 MB on first use, so mount a
persistent volume over its default directory to avoid re-fetching it on every run:

```bash
-v plasbench-mobsuite-db:/opt/conda/envs/mobsuite/lib/python3.10/site-packages/mob_suite/databases
```

For a run that records the image digest into `run_manifest.json`, use
`scripts/docker_run.sh` in place of plain `docker run`, with the same mounts. It also takes
`PLASBENCH_DATA_DIR` (the host data folder, default `<root>/data`) and `PLASBENCH_WORKSPACE` (the studies folder).

**Docker and the window.** `plasbench ui` is for your own computer (it listens on 127.0.0.1 and opens that
computer's folder window for Browse). A window inside a container has no desktop: Browse uses the built-in
browser at the mounted folders, and **Add another folder** writes the `docker run -v` command that mounts one more
(shown and copied, never run). From a window on your computer, **Run in Docker instead** (folder chooser and
Settings) appears only when Docker is running and `scripts/docker_run.sh` exists; it writes the command with your
data and studies folders mounted, and does not start anything itself.

---

### Source checkout

Use this only if you intend to modify PlasBench or cite an exact source state.

```bash
git clone https://github.com/ubeffiong/plasbench.git
cd plasbench
bash env/bootstrap_conda.sh      # installs a conda manager if you have none
bash env/setup_conda.sh          # creates the 'plasbench' environment
conda activate plasbench
python -m pip install --no-deps .
plasbench check --yes            # installs any missing tool or database
plasbench test && plasbench demo
```

`make dist` rebuilds the release archive into `dist/`.

---

### Where else to look

- **[docs/SCIENTIFIC_GUIDE.md](docs/SCIENTIFIC_GUIDE.md)** — what PlasBench does, how, and
  why; its scope; every metric; how to validate it; and what has and has not been shown.
- **[`FAQ.md`](FAQ.md)** — the hard questions a reviewer or new user will ask (scope, truth,
  scoring, statistics, leakage, reproducibility), each answered with the file or test that
  supports it and an explicit list of what is still open.
- **[Section 3](#3-standard-lab-workflow-from-a-new-machine-to-your-first-leaderboard)** — every
  command, from a bare machine to a leaderboard, with what to do when a step fails.
- **[Section 4](#4-cohort-studies--every-manipulation-end-to-end)** — running and
  building cohort studies, and every option available.
- [Reporting an issue](#reporting-an-issue) — what to send when something fails (and `plasbench issue-report`, one paste of diagnostics).
- [`docs/AI_HELP.md`](docs/AI_HELP.md) — the AI help in its own drawer of the window (and `plasbench ask`): answers from these guides with free models, the exact command and where to run it, and a button that runs it after you confirm.
- `plasbench --help`, `plasbench run --help` — the full option list.
- `plasbench docs --topic outputs`, `plasbench docs --topic troubleshooting` — the same
  guide in the terminal.
- [`docs/CONCEPT_NOTE.md`](docs/CONCEPT_NOTE.md) or `plasbench concept-note` — a
  non-technical overview for partners and funders.
- [`docs/EXTERNAL_EVIDENCE.md`](docs/EXTERNAL_EVIDENCE.md) — safely importing
  published benchmark evidence and using the candidate-quality research dataset.
- [`docs/METAGENOMICS.md`](docs/METAGENOMICS.md) — separate graph-aware
  community/bin benchmarking, its input contract, scoring limits, and report.
- [`docs/ORTHOGONAL_VALIDATION.md`](docs/ORTHOGONAL_VALIDATION.md) — preserving
  independent laboratory or technology evidence without inflating a computational claim.
- [`docs/GOVERNANCE.md`](docs/GOVERNANCE.md) — public cohort release, review,
  tool-refresh, representation, and conflict-of-interest standards.
- [`CHANGELOG.md`](CHANGELOG.md) and [`docs/RELEASES.md`](docs/RELEASES.md) —
  what changed in each release, which distribution to use, verification,
  upgrades, rollbacks, and release limits.

---

## Everything the window does, from the command line

The window is optional: on a server, over SSH or on a cluster every page of `plasbench ui` has a command. The full table, page by page and action by action, is [docs/CLI_PARITY.md](docs/CLI_PARITY.md); failures are covered by [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

| Window page | Commands |
|---|---|
| Set up this computer | `plasbench setup` (`--fix --yes`), `plasbench update-tools` (installed tool versions; `update-tools PROFILE --yes` updates, with or without a new release), `plasbench databases list`, `plasbench support-tools list`, `plasbench computer`, `plasbench runtime status` |
| Settings | `plasbench settings list`, `describe KEY`, `set KEY=VALUE`, `unset KEY`; one run only: `plasbench run --set KEY=VALUE` |
| Workspace & studies | `plasbench workspace show`, `plasbench study list`, `study rename|clone|archive|restore|delete|export|import|resume NAME` |
| Storage, Batches, Cohorts | `plasbench disk-usage`, `plasbench clean`, `plasbench batches status`, `plasbench cohorts list`, `plasbench cohorts info NAME` (the About card: origin, why and how selected, independence, limits, then the counts), `plasbench cohort-summary` |
| Runs & reports, Submit results | `plasbench runs list`, `plasbench status`, `plasbench report`, `plasbench submission create` |
| When something fails | `plasbench explain --last`, `plasbench troubleshoot TEXT`, `plasbench issue-report` |

```bash
plasbench setup
plasbench settings set THREADS=8
plasbench study resume NAME --dry-run
plasbench explain --last
```

## Reporting an issue

First try `plasbench explain --last` (offline) and [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

**[Open a New issue](https://github.com/ubeffiong/plasbench/issues/new/choose)** and choose a form: **Bug report**, **Feature request** or **Question**. The Bug report form asks for
everything in this section, so you can fill it in as you read. Issues are enabled on <https://github.com/ubeffiong/plasbench/issues>, and the fastest way to get a fix is a report that a
maintainer can understand and reproduce **without asking you anything back**. That takes ten minutes of care from you and saves days of messages.

In one line: *say what you did, paste the complete error text, and paste the output of* `plasbench issue-report`.

### Before you write

1. **Search first.** Open the [existing issues](https://github.com/ubeffiong/plasbench/issues?q=is%3Aissue) (closed ones too) and search for a word from your error message. If the
   problem is already reported, add your details there (your version, your system, and anything new) instead of opening a second issue. Also read the troubleshooting tables in
   this README (section 3A) and the [User Guide](docs/USER_GUIDE.md#troubleshooting).
2. **One problem per issue.** Two different failures are two issues, even when they happened in the same run. A bug, a feature idea and a question are three different forms.
3. **Use a title that says what failed.** The formula is `<command or page> fails with <short message> on <OS or environment>`:
   - Good: `plasbench run fails at stage 3 with "spades-hammer ... err code: -9" on WSL2 Ubuntu 24.04`
   - Good: `Window shows "older than the page" banner after plasbench upgrade on Ubuntu 22.04`
   - Poor: `it doesn't work`, `error`, `help please`

### What to send (the checklist)

**(a) What you were trying to do, what you expected, what happened.** Three plain sentences are enough:

```
I was trying to: run cohort 1 with 12 isolates.
I expected: all 12 isolates to be assembled and a report at the end.
Instead: stage 3 stopped for isolate SRR1234567 and the run ended with exit code 4.
```

**(b) The exact command, or the exact buttons you clicked, in order.** Copy the command from your terminal; do not retype it from memory. In the window, list the buttons:
*New benchmark > Cohort 1 > Run*. Say which of these you used: the `plasbench` command in a terminal, or the PlasBench window.

**(c) The COMPLETE error output.** This is the most useful single thing you can send. Copy the whole message, from the command you typed to the last line, as **text**:
not a screenshot of part of it, and not your own summary of it ("it said something about memory"). A screenshot cannot be searched, and the line that matters is often above
the part that fits on the screen.

*How to copy from each place:*

| Where you ran PlasBench | How to copy the text |
|---|---|
| Ubuntu or any Linux terminal, and the Ubuntu (WSL) window | Select the text with the mouse, then **Ctrl+Shift+C** (plain Ctrl+C stops the program). Paste with **Ctrl+Shift+V**. |
| Windows Terminal (WSL, PowerShell, cmd) | Select with the mouse, then **Ctrl+Shift+C** or **right-click** (with a selection, right-click copies). Paste with **Ctrl+Shift+V** or right-click. |
| Windows PowerShell or Command Prompt (the old console window) | Select with the mouse and press **Enter** (or right-click), or turn on Quick Edit mode in the window's Properties. Paste with right-click. |
| macOS Terminal or iTerm2 | Select, then **Cmd+C**. Paste with **Cmd+V**. |
| The PlasBench window | The console at the bottom has a **Copy** button that copies the tab you are looking at: the job's output (open it from the **Jobs** list) or the **Terminal** tab. Click it, then paste. |
| Docker mode | Copy from the terminal that started the container as above; for a run, the log files are still written in your study folder (see (f)). |

*Long output: save it to a file as it happens.* Add `2>&1 | tee plasbench-error.log` to the command, so everything (normal output and error messages) is shown **and** saved:

```bash
plasbench run --cohort public-v1 2>&1 | tee plasbench-error.log
```

PowerShell:

```powershell
plasbench run --cohort public-v1 2>&1 | Tee-Object -FilePath plasbench-error.log
```

Pitfalls of `| tee`:
- The exit status you see afterwards is `tee`'s (0), not PlasBench's. In bash run `set -o pipefail` first, or read `${PIPESTATUS[0]}` right after the command, and report that number.
- A program that is piped can behave differently: colours and progress bars switch off, and a question that waits for your answer may not be visible. Use `--yes` only if you
  already read what it will do. If the problem is the question itself, use `script -q plasbench-session.log` (Linux and macOS) instead, which records the whole terminal session;
  type `exit` to stop recording.
- If the program already ran and you did not use `tee`, the study folder still has the log files (see (f)): attach those.

*Paste or attach?* Paste inline when it is shorter than about 100 lines. For anything longer, **attach the file** (drag it into the issue box) **and** paste the last 40 to 60
lines inline, so the reader sees the failure at once. Always put pasted output inside a fenced code block so GitHub keeps its line breaks. Type three backticks on a line, paste, and
type three backticks on a line again:

````
```
[2026-11-21 10:14:03] ERROR: the run stopped in stage 3 (scripts/03_assemble.sh): exit 4
== Error ==  system call for: "['.../spades-hammer', '.../corrected/configs/config.info']" finished abnormally, err code: -9
```
````

**(d) Screenshots are an addition, never a replacement.** For a problem in the window (a banner, a button that does nothing, a layout problem) a screenshot of the **whole window**,
including the banner and the page name, helps. Mark the problem with an arrow or a box if you can. Paste the text of any message in the screenshot as well, and say which page you were on.

**(e) Versions: what you run it on.** Copy these into the issue (each is one line; skip those that do not apply):

```bash
plasbench --version                       # the PlasBench version
uname -a                                  # Linux, WSL and macOS: the kernel
cat /etc/os-release                       # Linux and WSL: the distribution and its version
python --version                          # the Python that runs plasbench
conda --version                           # or: mamba --version
docker version                            # Docker mode only: client and server
docker info                               # Docker mode only: engine, storage driver, root directory
```

```powershell
ver                                       # Windows version (winver opens a window with the same)
wsl.exe -l -v                             # which WSL distributions exist, running, and WSL 1 or 2
python --version
docker version
```

Also say **how PlasBench was installed**: the installer script (`install.sh`), a release archive you unpacked, a source checkout (`git clone`), or the Docker image (give its tag
and digest: `docker image inspect ghcr.io/ubeffiong/plasbench:<tag> --format '{{.Id}}'`); where it is installed (the folder `plasbench ui-state` prints); and whether you used the
window or the command line.

**(f) PlasBench's own diagnostics.** These commands only read; none of them starts a run or changes anything unless it says so.

| Command | When to run it | What it tells us |
|---|---|---|
| `plasbench issue-report` | **Always.** One paste does most of the work below | Version, install, computer, WSL/Docker kind, Python/conda/Docker versions, disk space, the latest run's status, the last 60 lines of its newest log and of each failed assembler or tool log, with secrets removed. `--out report.md` saves it to a file; `--include-logs 120` adds lines; `--study NAME` picks a study |
| `plasbench logs` / `plasbench tail --follow` | You need the console output of a run, for example on a server | The end of the newest run log (`--events` for the step events) |
| `plasbench status` and `plasbench diagnose` | A run failed, stopped or looks stuck | Stage, isolate and step, how long, CPU and memory, plain hints (add `--study NAME` if it is not the newest study) |
| `plasbench profile-run` | You want to know where a run's time went | A per-stage, per-step and per-isolate time table, the annotation callers' times, any time the computer was asleep, and the five biggest costs with a suggestion for each (`--json`, `--summary`) |
| `plasbench check` | A tool or database is missing or will not start | Tool and database checks. **It offers to install what is missing**, so answer **n** if you only want to report |
| `plasbench ui-state` | The window says it is older than the page, or shows the wrong version | Which program and which folder the window runs, every installed copy |
| `plasbench picker-check` | **Browse** does not open the folder window | PASS or FAIL for each step |
| `plasbench runtime doctor` and `plasbench runtime check` | Docker mode: the engine, the image or a container does not work | `doctor`: the Docker engine's health, PASS or FAIL per check with evidence and a numbered plan of safe steps; `check`: a step-by-step test of the image and a mounted folder (`plasbench runtime status` shows the setting) |
| `plasbench net` | A download or an install cannot reach the internet | Which services (NCBI, ENA, GitHub, conda, ...) answer, and why not |
| `plasbench net-bench` | Downloads are slow | Measures how fast ENA delivers to this computer with 1, 4, 8 and 16 connections (small time-boxed reads, nothing saved) and recommends `ENA_MAX_CONNECTIONS`; run it twice, single measurements are noisy |

*Files to attach from the study folder.* A study is a folder in the workspace (the window's **Workspace** page shows where). Attach what exists:

| File | What it is |
|---|---|
| `logs/run_<date>-<time>.log` (`logs/run.latest.log` points at the newest) | Everything the run printed |
| `logs/run_errors.log` | One line per failure, with a plain-words cause |
| `logs/<sample>.<tool>.log` (for example `logs/SRR1234567.spades.log`) | One tool on one isolate: this holds the real error of a failed step |
| `results/assembly_status.tsv` | Stage 3: one line per isolate with its status, reason and PlasBench's diagnosis |
| `results/tool_status.tsv` | Stage 4: one line per isolate and tool with its status and reason |
| `results/run_events.jsonl` | The run's step-by-step events (what `plasbench status` reads) |
| `results/run_manifest.json` | The settings, versions and inputs of the run |

*Do not share* (and remove from anything you attach): **tokens, passwords and API keys**: your NCBI key (kept in `.ncbi.env` and `config/local.env`), GitHub tokens
(`ghp_...`, `github_pat_...`), personal access tokens, cookies and `Authorization` headers; **private or patient data**: patient identifiers, sample names that identify a person,
and the read files themselves (FASTQ/FASTA are large and may be private: describe them, do not attach them). PlasBench removes tokens from its own logs and from
`plasbench issue-report`, but **read what you paste once before you post it**: you are the last check. To remove tokens and your home folder from a log file yourself (Linux, WSL):

```bash
sed -E -e "s#$HOME#~#g" \
       -e 's/(ghp_|gho_|github_pat_|sk-)[A-Za-z0-9_-]{16,}/<removed>/g' \
       -e 's/((api_key|API_KEY|token|TOKEN|password|PASSWORD)=)[^& ]+/\1<removed>/g' \
       plasbench-error.log > plasbench-error.redacted.log
```

**(g) About your data.** Say which cohort or sample sheet (for example `public-v1`, or "my own sheet with 8 isolates"), how many isolates, whether you used `--max-isolates`, the
accession numbers that fail (for example `SRR1234567`), and whether the input is public or your own. Do not attach your own reads.

**(h) How often, and what you tried.** Does it happen every time or sometimes? Did it work before, and with which PlasBench version? What did you already try (re-running,
`plasbench upgrade`, a different folder, `--yes`, restarting the window)? A failure that happens on one isolate only, or only the first time, points to different causes.

**(i) Security problems: do not post them.** If you found something that could expose a computer or credentials (for example the window reachable from another machine, or a token
written into a log), do **not** open a public issue. Follow [SECURITY.md](SECURITY.md). A report of a failing tool, a wrong result, or a crash is an ordinary issue.

**(j) Feature requests and questions are not bugs.** *Feature request*: say what you cannot do today, what you would like, and what you do instead. *Question* ("how do I ...",
"what does this metric mean"): use the Question form after looking in the [FAQ](FAQ.md), this README and the [User Guide](docs/USER_GUIDE.md). If something *fails with an error*,
it is a bug report even when you are not sure it is a bug.

**(k) What happens next.** The form adds the label `bug`, `enhancement` or `question`. Issues are read by the maintainer; a change that fixes one is a pull request that names it
(`Fixes #N`), and every pull request needs the maintainer's review. Security reports follow [SECURITY.md](SECURITY.md) (acknowledged within 7 days). The project promises
no other response time, and nothing is sent or collected by PlasBench itself: a report exists only when you post it.

### The one-paste way: `plasbench issue-report`

```bash
plasbench issue-report                      # print the block; select it and copy
plasbench issue-report --out report.md      # also save it, to attach
plasbench issue-report | clip.exe           # WSL: straight to the Windows clipboard   (macOS: | pbcopy ; Linux: | xclip -selection clipboard)
plasbench issue-report --open               # also open the GitHub form in your browser (version and a short summary are filled in)
```

In the window: **More (top right) > Report an issue > Prepare diagnostics > Copy diagnostics**, then **Open the GitHub issue form** and paste. It is read-only (no install, no
download, no network unless you add `--net`), removes tokens, passwords, e-mail and IP addresses, your user name (shown as `~` or `<user>`) and this computer's name, never
prints environment variables beyond an allow-list (`PLASBENCH_*`, `READ_SOURCE`, `WSL_DISTRO_NAME`, the scheme of `DOCKER_HOST`), never includes the contents of reads or sample sheets,
and stops at 200 KB with a note. It does not replace (a) to (c): the error text and what you did still come from you.

### Fillable template

Copy this into the Bug report form (the form has a box for each part), or into any place that takes text:

````markdown
### What happened
I was trying to ... and instead ...

### What you expected
I expected ...

### Steps to reproduce
1.
2.
3.

### The exact command or buttons
```
plasbench ...
```

### Complete error output
```
(paste the whole text here; attach the file if it is longer than about 100 lines)
```

### PlasBench version
plasbench --version prints:

### Environment
Ubuntu / Linux, WSL2, Windows native, macOS or Docker mode:

### Install method
Installer script, release archive, source checkout or Docker image (tag):

### Diagnostics
(paste the output of `plasbench issue-report`)

### Logs and attachments
plasbench-error.log, logs/run_*.log, results/assembly_status.tsv, ...
Did it work before (which version)? Every time or sometimes? What I already tried:
````

### Three examples: good and poor reports

**1. A stage 3 (SPAdes) failure.**

*Poor:* title `SPAdes error`; text: "The run failed at assembly, please help." There is nothing to act on: no command, no version, no message.

*Good:* title `plasbench run fails at stage 3 with "spades-hammer ... err code: -9" on WSL2 Ubuntu 24.04`. It includes:
- the command: `plasbench run --cohort public-v1 --max-isolates 12`;
- the version, `plasbench --version`, and that it is WSL2 with 8 GB of memory (from `plasbench issue-report`);
- the tail of the log of the failed isolate, pasted in a code block, with the line PlasBench wrote about it:

```
$ tail -n 20 logs/SRR1234567.spades.log
...
== Error ==  system call for: "['/home/<user>/miniforge3/envs/plasbench/bin/spades-hammer', '.../corrected/configs/config.info']" finished abnormally, err code: -9
$ cat results/assembly_status.tsv
sample       status  contigs  reason                                  runtime_seconds  cause          advice
SRR1234567   failed           spades: out_of_memory (exit status -9)  412              out_of_memory  ...
```

- the files `logs/run_20261121-101403.log` and `results/assembly_status.tsv` attached; "it works for the other 11 isolates; this one has 6 GB of reads".

**2. A window banner problem.**

*Poor:* "The window shows a red banner." (Which banner? Which page? Which version?)

*Good:* title `Window shows "older than the page" banner after plasbench upgrade on Ubuntu 22.04`. It includes: a screenshot of the **whole window** with the banner, the banner's text
pasted, the page you were on, the output of `plasbench ui-state` (it lists the version of every installed copy, which is the usual cause), how you started the window (desktop icon
or `plasbench ui`) and the output of `plasbench issue-report`.

**3. A Docker install permission error.**

*Poor:* "Docker doesn't install, permission problem."

*Good:* title `Docker mode: "permission denied ... /var/run/docker.sock" on Ubuntu 24.04 after plasbench install-tools --profile docker`. It includes the command, the **whole** error:

```
permission denied while trying to connect to the Docker daemon socket at unix:///var/run/docker.sock: Get "http://%2Fvar%2Frun%2Fdocker.sock/v1.47/containers/json": dial unix /var/run/docker.sock: connect: permission denied
```

and the output of `docker version`, `id` (are you in the `docker` group?), `ls -l /var/run/docker.sock`, `plasbench runtime check`, and `plasbench issue-report`, and whether you restarted the
session after being added to the group (a new login is needed).

---

## Ownership, Citation, And Branding

PlasBench is open-source software under the [GNU General Public License,
version 3](LICENSE), copyright 2026 Ubokobong Effiong. Releases v0.1.0 through
v0.1.4 were published under the MIT License; this applies from this point
forward. Please cite the version and benchmark cohort used in
research outputs; citation metadata is in [`CITATION.cff`](CITATION.cff).
The PlasBench name and branding may not be used to imply endorsement or an
official release of a modified version. See [`NOTICE`](NOTICE) and
[`TRADEMARKS.md`](TRADEMARKS.md).

## Acknowledgements

PlasBench acknowledges the International Research Center of Excellence at the
Institute of Human Virology Nigeria (IHVN) as the professional organisation of
project lead Ubokobong Effiong
([ORCID 0009-0004-2463-2501](https://orcid.org/0009-0004-2463-2501)). This acknowledgement does not by itself imply
institutional ownership, funding, endorsement, or approval. See
[`ACKNOWLEDGMENTS.md`](ACKNOWLEDGMENTS.md).

---

## Support tools and companions

Besides the plasmid tools it scores, PlasBench uses support tools (data download, trimming, assembly, alignment, annotation), optional companions (MultiQC, QUAST, a
browser for PDF export), runtimes and databases. None is scored. MultiQC is an optional companion: the report's QC panel is PlasBench's own, and a missing MultiQC
never fails a run. They are all listed here, generated from `config/support_tools.tsv`; `docs/SUPPORT_TOOLS.md` describes each one.

```bash
plasbench support-tools status             # what is installed on this computer, with versions
plasbench support-tools needs              # what your current settings use
plasbench support-tools show multiqc       # one tool in full: purpose, install, what happens without it
plasbench install-tools multiqc            # install an optional companion (see the Install column)
```

<!-- support-tools:readme-table:start -->
| Tool | What it is for | Kind | Needed | Stages | Install |
| --- | --- | --- | --- | --- | --- |
| NCBI Datasets CLI (`ncbi_datasets`) | Downloads each isolate's finished reference assembly and its sequence report (which says which replicons are plasmids) from NCBI. | data-acquisition | required | 1, 2 | `plasbench install-tools core` |
| SRA Toolkit (prefetch, fasterq-dump) (`sra_tools`) | Fetches Illumina (and long) reads from the NCBI Sequence Read Archive and converts them to FASTQ. | data-acquisition | needed for some runs | 1 | `plasbench install-tools core` |
| Entrez Direct (esearch, efetch) (`entrez_direct`) | NCBI's command-line metadata queries. | data-acquisition | optional | 1 | `plasbench install-tools entrez-direct` |
| aria2 (`aria2c`) | Optional multi-connection downloader for the ENA read files. | data-acquisition | optional | 1 | `plasbench install-tools aria2` |
| unzip (`unzip`) | Unpacks the zip archive that NCBI Datasets returns for each reference assembly. | data-acquisition | required | 0, 1 | `plasbench install-tools core` |
| pigz (`pigz`) | Parallel gzip: makes compressing and decompressing read files faster on many cores. | data-acquisition | optional | 1, 3 | `plasbench install-tools pigz` |
| fastp (`fastp`) | Trims adapters and poor-quality ends from the Illumina reads before assembly and writes the per-sample QC numbers (fastp.json) that PlasBench's own... | qc | required | 3, 6 | `plasbench install-tools core` |
| SPAdes (`spades`) | Assembles the trimmed reads into the contigs that every reconstruction tool then works on. | assembly | required | 3 | `plasbench install-tools assembly` |
| Unicycler (`unicycler`) | Alternative assembler that gives cleaner assembly graphs. | assembly | optional | 3 | `plasbench install-tools assembly` |
| minimap2 (`minimap2`) | Aligns each predicted plasmid back to the finished reference; those alignments are what the scores (precision, recall, F1) are computed from. | scoring | required | 2, 3, 5, 6 | `plasbench install-tools core` |
| Mash (`mash`) | Fast k-mer distances: groups near-identical isolates into clonal groups (so they are not counted as independent), matches truth plasmids to the pla... | scoring | optional | 2, 3, 6 | `plasbench install-tools utilities` |
| samtools (`samtools`) | Read-depth calculations behind the isolate difficulty features and the read-depth anomaly scan of the truth plasmids. | scoring | optional | 2, 3 | `plasbench install-tools utilities` |
| seqtk (`seqtk`) | Subsamples reads: builds the depth-ladder cohorts (plasbench depth-ladder) and supports the read-depth difficulty feature. | scoring | optional | 3 | `plasbench install-tools core` |
| Filtlong (`filtlong`) | Filters long reads by quality and length for the read-quality ladder (plasbench read-quality-ladder) and read-quality measurements. | scoring | optional | 1 | `plasbench install-tools long-read` |
| GFA dead-end counter (deadends) (`deadends`) | Counts dead ends in the assembly graph, one of the isolate difficulty features. | scoring | optional | 3 | Download a release binary from https://github.com/rrwick/GFA-dead-end-counter, make it executable and put it on PATH (see INSTALL.md). |
| BLAST+ (blastn) (`blast`) | Annotates insertion sequences by aligning the reference with a curated ISFinder FASTA (annotate_reference.py --isfinder) and supports plasmid-novel... | annotation | optional | 2 | `plasbench install-tools reference-annotation` |
| abricate (`abricate`) | Finds antimicrobial-resistance genes and plasmid replicons on the reference by BLAST against its own bundled databases (ncbi, plasmidfinder). | annotation | optional | 2 | `plasbench install-tools reference-annotation` |
| AMRFinderPlus (`amrfinder`) | NCBI's curated AMR-gene finder, run once on each reference. | annotation | optional | 2 | `plasbench install-tools reference-annotation` |
| ISEScan (`isescan`) | Finds insertion sequences on the reference plasmids (minutes per genome). | annotation | optional | 2 | `plasbench install-tools reference-annotation` |
| IntegronFinder (`integron_finder`) | Finds integrons and their gene cassettes on the reference (minutes per genome). | annotation | optional | 2 | Install it in its own conda environment: conda create -n pb-integron -c conda-forge -c bioconda integron_finder. Then set INTEGRON_FINDER to that environment's bin/integron_finder and ANNOTATE_WITH_INTEGRONFINDER=1. |
| MacSyFinder (CONJScan) (`macsyfinder`) | Finds conjugation modules, so ICEs and IMEs, on the chromosome (minutes per genome). | annotation | optional | 2 | Install it in its own conda environment: conda create -n pb-integron -c conda-forge -c bioconda macsyfinder prodigal hmmer; then macsydata install --user CONJScan. Set MACSYFINDER to that environment's bin/macsyfinder and ANNOTATE_WITH_CONJSCAN=1. |
| MobileElementFinder (`mefinder`) | Finds composite and unit transposons on the reference (about a minute per genome). | annotation | optional | 2 | pip install MobileElementFinder in its own environment (it needs BLAST+). Then set MEFINDER to its bin/mefinder and ANNOTATE_WITH_MEFINDER=1. |
| barrnap (`barrnap`) | Finds rRNA genes; they are chromosomal evidence used to check the plasmid/chromosome labels of the truth. | annotation | optional | 2 | `plasbench install-tools utilities` |
| MOB-typer (`mob_typer`) | Replicon and relaxase typing of the reference plasmids. | annotation | optional | 2 | `plasbench install-tools reference-annotation` |
| Bakta (`bakta`) | Annotates the genes of predicted plasmids so their protein content can be compared. | annotation | optional | 5 | `plasbench install-tools annotation` |
| Prokka (`prokka`) | Alternative gene annotator (PROTEIN_ANNOTATION_ENGINE=prokka) for the protein-content comparison. | annotation | optional | 5 | `plasbench install-tools annotation-prokka` |
| MultiQC (`multiqc`) | Optional companion that draws the community-standard MultiQC report from the same fastp (and QUAST) files. | report-companion | optional | 6 | `plasbench install-tools multiqc` |
| QUAST (`quast`) | Supplementary assembly-quality diagnostics: compares each prediction with the reference with QUAST. | report-companion | optional | 5 | `plasbench install-tools quast` |
| Edge or Chrome (PDF export) (`browser_pdf`) | Prints the finished HTML report to PDF with a headless browser (plasbench report-pdf). | report-companion | optional | 6 | Install Microsoft Edge or Google Chrome (or set PLASBENCH_BROWSER to a Chromium-based browser). |
| InSilicoSeq (iss) (`insilicoseq`) | Simulates Illumina reads for synthetic benchmarks. | simulation | optional | 1 | `plasbench install-tools simulate` |
| Badread (`badread`) | Simulates long reads for synthetic benchmarks. | simulation | optional | 1 | `plasbench install-tools simulate` |
| Python 3 (`python3`) | Runs PlasBench itself and all scoring and report code (standard library only, Python 3.9 or newer). | runtime | required | 0, 1, 2, 3, 4, 5, 6 | `bash env/setup_conda.sh` |
| git (`git`) | Records the code revision in run provenance, installs pinned source tools (gplas2, PLASMe, plASgraph2 and others) and powers plasbench update. | runtime | optional | 0 | Windows: winget install Git.Git. macOS: xcode-select --install. Linux: sudo apt install git. |
| Docker (container engine) (`docker`) | Optional. | runtime | optional | 0, 4 | `plasbench install-tools docker` |
| conda / mamba / micromamba (`conda`) | Creates the environment PlasBench's tools are installed into. | runtime | required | 0 | `plasbench install-conda` |
| curl or wget (`curl_wget`) | Downloads databases (PLSDB, PlaScope), Miniforge and releases in the installer scripts. | runtime | optional | 0 | Linux: sudo apt install curl. macOS and Windows 10 or later ship curl. |
| Nextflow (mobilome-map) (`nextflow`) | Runs the EBI mobilome-annotation pipeline for the experimental metagenomics track; needs Docker. | metagenomics | optional | 4 | `plasbench install-tools mobilome-map` |
| Flye, Medaka, bwa, Polypolish and pypolca (`long_first_truth`) | Build a truth reference long-read-first (python/long_first_truth.py): Flye assembles, Medaka corrects ONT assemblies, Polypolish and pypolca correc... | assembly | optional | 2 | `plasbench install-tools truth-route (bwa, Polypolish 0.6 or later, pypolca), plasbench install-tools long-read (Flye) and, for ONT, plasbench install-tools trycycler (Medaka). Set HYBRID_TRUTH_PLATFORM (ont or hifi) and, for ONT, HYBRID_TRUTH_MEDAKA_MODEL.` |

The databases (MOB-suite, Platon, geNomad, PLASMe, Plassembler, Bakta, AMRFinderPlus, abricate, PLSDB, the plasmid reference set) are listed in [docs/SUPPORT_TOOLS.md](docs/SUPPORT_TOOLS.md).
<!-- support-tools:readme-table:end -->

---

## 1. What you need

| Requirement | Why | Where it's covered |
|---|---|---|
| Ubuntu 20.04+ (or WSL2 on Windows) | the scripts are bash | — |
| `conda`/`mamba` (Miniforge recommended) | installs all bio-tools | `INSTALL.md` |
| ~20–40 GB free disk | assemblies + reads + intermediates | — |
| Internet access to NCBI/SRA | downloads data | — |
| Python ≥ 3.9 | CLI and scoring scripts | installed by the Conda environment |

You do **not** need to know how every tool works to run this. The only script worth
reading closely is `python/score_plasmids.py` — that is the benchmark's logic.

---

## 2. Repository layout

```
plasbench/
├── README.md                 <- this file
├── INSTALL.md                <- environment + tool installation
├── docs/
│   ├── FINDING_DATA.md       <- how to find matched complete-assembly + Illumina pairs
│   └── METHODS.md            <- the scoring model, for your write-up / methods section
│   └── images/reference/     <- local, uncommitted third-party figures used as report design references (its README maps each to a planned feature)
├── config/
│   ├── config.sh             <- EDIT THIS: paths, threads, which tools to run
│   └── accessions.tsv        <- EDIT THIS: your sample sheet (isolate → accessions)
├── env/
│   ├── environment.yml       <- conda environment definition
│   ├── setup_conda.sh        <- creates the env
│   └── download_platon_db.sh <- one-time Platon DB download
├── scripts/                  <- numbered bash stages + run_all.sh orchestrator
│   ├── lib.sh 00_setup.sh 01_download.sh 02_truth.sh
│   ├── 03_assemble.sh 04_run_tools.sh 05_score.sh 06_aggregate.sh
│   └── run_all.sh
├── adapters/                 <- convert each tool's output to a standard FASTA
├── python/                   <- make_truth.py, score_plasmids.py, aggregate_results.py
├── test/                     <- run_demo.sh (offline), test_scoring.py (unit test)
├── data/                     <- created at runtime (per-sample downloads)
├── results/                  <- created at runtime (per-sample outputs + leaderboard)
└── logs/                     <- created at runtime (one log per tool per sample)
```

---

## 3. Standard lab workflow: from a new machine to your first leaderboard

Follow **steps 1–11 in order** for a normal first installation and benchmark.
They are the expected laboratory workflow. The support, recovery, and upgrade
guides begin only after step 11 and are **not** extra steps you must perform
when everything has worked normally.

**Every command on this page is complete. Copy and paste it exactly as written.**
Nothing here is a placeholder, and you never have to go and look something up
elsewhere. Each step says what you should see when it works, and what to do when it
does not.

Work through the steps in order. Steps 1–9 are done once per machine. Step 10 onwards
is what you repeat for each study.

### What the machine needs

| | Minimum | Comfortable | Why |
|---|---|---|---|
| CPU | 4 cores | 8–16 cores | Assembly and BLAST dominate the run |
| RAM | 8 GB | 16–32 GB | SPAdes scales with **read count**. A 250× isolate needed **7.8 GB** for k-mer counting alone and failed under a 7 GB cap |
| Free disk | 30 GB | 60–100 GB | ~630 MB per isolate (mostly reads and intermediates that `plasbench clean --policy reads` removes once an isolate is finished, see docs/CLEANUP.md), plus 2.9 GB MOB-suite and 2.7 GB Platon databases |
| Internet | required for steps 3, 7, 8, 10 | | Scoring itself is offline |

**Time.** Steps 1–9 take 1–3 hours, mostly downloading. After that, budget roughly
30–60 minutes per isolate. A 10-isolate cohort is an overnight job.

---

### Step 1 — Open the right terminal

**On Linux or macOS:** open Terminal. Nothing else to do; go to step 2.

**On Windows:** you need WSL2. PlasBench does not run in PowerShell or CMD.

Open **PowerShell as Administrator** (right-click the Start button → *Terminal
(Admin)*) and run:

```powershell
wsl --install
```

Restart the computer when it asks. After restarting, open the **Ubuntu** app from the
Start menu. It will ask you to create a username and password the first time — this is
a Linux account inside Windows, unrelated to your Windows password.

Check you are in the right place:

```bash
uname -s
```

It must print `Linux`. If it prints anything else you are still in PowerShell — open
the Ubuntu app instead.

**Every remaining command in this document goes in that Linux shell.**

---

### Step 2 — Install conda

First check whether you already have it:

```bash
conda --version
```

If that prints a version number (for example `conda 26.5.3`), skip to step 3.
The commands below are an **only-if-needed recovery branch** for a machine
without Conda; they are not part of the normal path when Conda is already available.

If it says `command not found`, install Miniforge:

```bash
cd ~
curl -fL -O "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
bash "Miniforge3-$(uname)-$(uname -m).sh" -b
~/miniforge3/bin/conda init bash
exec bash
```

That downloads about 120 MB. The last line restarts your shell, so your prompt will
change to start with `(base)`.

Confirm it worked:

```bash
conda --version
```

This must now print a version number before you continue.

---

### Step 3 — Download PlasBench

#### First option: install the latest stable release automatically

This is the recommended path for most laboratory users. It always resolves the
latest published GitHub release, verifies its SHA-256 checksum, installs it in
**one folder, `~/PlasBench`**, and starts the normal installer. Add `--tools` to
install the benchmark tools and their databases at the same time. Running the same
command later updates that folder in place (see [Upgrade an existing installation](#upgrade-an-existing-installation)).

```bash
cd ~
curl -fL -O https://raw.githubusercontent.com/ubeffiong/plasbench/main/scripts/install_latest.sh
bash install_latest.sh --tools
```

The script prints the installed version and folder when it completes. PlasBench
always lives in `~/PlasBench`, so define `PB` once for the later commands in this guide:

```bash
PB="$HOME/PlasBench"
cd "$PB"
```

In a new terminal, define `PB` again before any command below that uses it.
To install into another location, set `PLASBENCH_INSTALL_DIR=/path/to/location`
before running the installer; PlasBench then lives in `/path/to/location/PlasBench`
(use that as `PB`).

#### I already downloaded the release file

Use this when `plasbench-<version>.tar.gz` is already on your disk: you downloaded it in a browser, copied it from another computer, or this computer
cannot reach GitHub. Nothing below needs the `curl` commands of the first option.

**1. Get the two files.** Open <https://github.com/ubeffiong/plasbench/releases/latest> and, under **Assets**, download `plasbench-<version>.tar.gz` and
`plasbench-<version>.tar.gz.sha256`. Use these two, not the "Source code" links. Keep the names exactly as downloaded: PlasBench refuses a file that is not
named `plasbench-<version>.tar.gz`, and a browser that downloads the same file twice may rename the second one to `plasbench-<version> (1).tar.gz` (rename it back).

**2. Put both files in one folder where Linux can see them.** On Ubuntu or macOS that is usually `~/Downloads`. On **Windows with WSL**, copy them from the
Windows Downloads folder, which WSL shows under `/mnt/c/Users/<you>/Downloads/`:

```bash
cp /mnt/c/Users/<you>/Downloads/plasbench-<version>.tar.gz* ~/
```

(Or, in Windows Explorer, paste both files into `\\wsl.localhost\Ubuntu\home\<you>`; replace `Ubuntu` with your distribution's name.) Working from your Linux home folder is
faster than working from `/mnt/c`.

**3. Check the download.** In the folder that holds both files:

```bash
cd ~
sha256sum -c plasbench-<version>.tar.gz.sha256
```

It must print `plasbench-<version>.tar.gz: OK`. On Windows, before copying, the same check in PowerShell is
`Get-FileHash "$HOME\Downloads\plasbench-<version>.tar.gz" -Algorithm SHA256`: the hash it prints must equal the first word inside the `.sha256` file
(`Get-Content "$HOME\Downloads\plasbench-<version>.tar.gz.sha256"`). The installer below repeats this check itself and stops before changing anything if it fails.

**4. Install it.** Two ways; the first is recommended because it installs into the one folder `~/PlasBench`, which later updates reuse. The installer script is inside
the archive (`scripts/install_latest.sh`), so you do not need to download it:

```bash
cd ~
tar -xzOf plasbench-<version>.tar.gz plasbench-<version>/scripts/install_latest.sh > install_latest.sh
bash install_latest.sh --archive "$PWD/plasbench-<version>.tar.gz" --tools
```

`--archive` installs the file you give it and downloads nothing (it checks `plasbench-<version>.tar.gz.sha256` beside it; with no `.sha256` it prints the file's SHA-256 so you
can compare it with the release page yourself). Leave out `--tools` to install only PlasBench and install the benchmark tools later; add `--yes` to answer every question with yes.

The other way unpacks the archive and runs the installer inside it, exactly as in the alternative route below; PlasBench then lives in that extracted folder, and the first
`plasbench upgrade` later moves it into `~/PlasBench`:

```bash
cd ~
tar -xzf plasbench-<version>.tar.gz
cd plasbench-<version>
./install.sh --tools
```

**What it needs.**

- **conda** (Miniforge, mamba or micromamba). If none is installed, `install.sh` offers to install Miniforge (about 120 MB, needs the internet), or install it first with
  [Step 2 — Install conda](#step-2--install-conda).
- **Internet, only for what the file does not contain.** The release file holds PlasBench's code. A *first* install still downloads the conda packages of the `plasbench`
  environment (and, with `--tools`, the tools and their databases). An *update* of an existing install from a newer file reuses the existing environment, tools and databases and needs
  no internet. For a computer with no internet in its terminal, see [Q25 in the FAQ](FAQ.md#q25-the-installer-says-could-not-resolve-host-is-plasbench-broken); `PLASBENCH_OFFLINE=1` makes
  the online-only steps stop at once with a plain message instead of waiting.

**Where it installs.** `~/PlasBench`, or `$PLASBENCH_INSTALL_DIR/PlasBench` when you set `PLASBENCH_INSTALL_DIR=/path/to/location` first.

**Upgrading later from a newer downloaded file.** Download the newer `plasbench-<version>.tar.gz` (and its `.sha256`) the same way and run the same command with the new
file, or, from inside `~/PlasBench` with the environment active, `plasbench upgrade --archive /path/to/plasbench-<version>.tar.gz`, or use **Set up this computer, Updates, Install from a
file** in the window. Your studies, settings, databases and tools are kept (see [Upgrade an existing installation](#upgrade-an-existing-installation)).

**Check that it worked.**

```bash
conda activate plasbench
plasbench --version        # prints the version you installed
plasbench ui-state         # the evidence: which folder and version are installed and which one the window runs
```

**If it fails.**

| Message | Meaning and fix |
|---|---|
| `ERROR: --archive must be named plasbench-<version>.tar.gz (got ...)` | The file was renamed (often `... (1).tar.gz`). Rename it back to exactly `plasbench-<version>.tar.gz`. |
| `ERROR: --archive file not found` | The path is wrong. Give the full path of the Linux copy (`"$PWD/plasbench-<version>.tar.gz"`); in WSL a Windows path `C:\...` is `/mnt/c/...`. |
| `plasbench-<version>.tar.gz: FAILED` or `computed checksum did NOT match` | The file is damaged or incomplete. Download it again. Nothing was changed. |
| `ERROR: no conda-family package manager is available` | Install Miniforge ([Step 2](#step-2--install-conda)), open a new terminal and run the command again. |

#### Alternative: choose or inspect a specific release version

Use this route only when you need to install an older release, reproduce a
published run exactly, or inspect the download commands before executing them.
Resolve the latest version first instead of guessing:

```bash
VERSION="$(curl -fsSL https://api.github.com/repos/ubeffiong/plasbench/releases/latest | grep -m1 '"tag_name"' | sed -E 's/.*"v([^"]+)".*/\1/')"
echo "$VERSION"
```

Then, with a version number in hand (either from `$VERSION` above, or the one already in
this guide):

```bash
cd ~
test -n "$VERSION" || { echo "Could not resolve a release version" >&2; exit 1; }
curl -fL -O "https://github.com/ubeffiong/plasbench/releases/download/v${VERSION}/plasbench-${VERSION}.tar.gz"
curl -fL -O "https://github.com/ubeffiong/plasbench/releases/download/v${VERSION}/plasbench-${VERSION}.tar.gz.sha256"
sha256sum -c "plasbench-${VERSION}.tar.gz.sha256"
```

The last command must print exactly:

```
plasbench-<resolved-version>.tar.gz: OK
```

If instead you see `curl: (22) ... 404`, the version number in the URL is wrong — check
<https://github.com/ubeffiong/plasbench/releases> for the current one and substitute it
in all three commands.

If you see `sha256sum: ... no properly formatted checksum lines found`, the download
failed and left an error page in place of the file. Delete both files and run the three
commands again:

```bash
rm -f "plasbench-${VERSION}.tar.gz" "plasbench-${VERSION}.tar.gz.sha256"
```

Already have the file? See [I already downloaded the release file](#i-already-downloaded-the-release-file) for the one-command route (`install_latest.sh --archive`).

Now unpack it:

```bash
tar -xzf "plasbench-${VERSION}.tar.gz"
PB="$HOME/plasbench-${VERSION}"
cd "$PB"
```

---

### Step 4 — Install PlasBench and the bioinformatics tools

```bash
./install.sh --tools
```

On a new machine this is the long step: **30–90 minutes**, downloading roughly
1 GB of tools. On an existing installation it reuses the environment and does
not refresh Conda package indexes unless you explicitly pass `--refresh-env`.
It prints numbered phases so you can tell waiting from stuck:

```
[plasbench-install] ===== step 2/4: conda environment 'plasbench' =====
[plasbench-install] ===== step 3/4: the plasbench command =====
[plasbench-install] ===== step 4/4: bioinformatics tools and databases =====
```

Long silent pauses during step 2/4 are normal — conda is solving dependencies.

**Do not press Ctrl+C.** Interrupting this can leave a half-built environment. If it
does get interrupted, delete the environment and start step 4 again:

```bash
conda env remove -n plasbench -y
./install.sh --tools
```

---

### Step 5 — Activate the environment

```bash
conda activate plasbench
plasbench --version
```

You should see your prompt change to start with `(plasbench)`, and the version print:

```
plasbench <installed-version>
```

**You must run `conda activate plasbench` in every new terminal window** before using
PlasBench. If `plasbench` ever says `command not found`, this is almost always why.

---

### Step 6 — Check it works, before downloading any data

These two commands need no internet and no databases. Run them now, because if they
fail, nothing later will be meaningful.

```bash
plasbench test
```

Must end with:

```
ALL PLASBENCH TESTS PASSED
```

```bash
plasbench demo
```

This runs a complete synthetic benchmark and writes a report. It ranks three fake tools
of known behaviour — one accurate, one that over-claims, one that under-claims — so you
can see the scoring separate those before trusting it on real data.

---

### Step 7 — Install the two reference databases

PlasBench needs a database for Platon and one for MOB-suite. Together they are about
5.6 GB on disk. Do both.

`./install.sh` configures a reusable data directory outside the versioned release
folder. By default it is `~/.local/share/plasbench/data` (or
`$XDG_DATA_HOME/plasbench/data` when `XDG_DATA_HOME` is set). This means databases and
downloaded reads survive upgrades. To choose a different shared location before the
first install, use `PLASBENCH_DATA_DIR=/path/to/plasbench-data ./install.sh --tools`.

#### 7a — Platon database

First check whether the database is already present. This is safe to run on
every installation or upgrade: it exits without downloading when it finds a
populated database directory.

```bash
bash env/download_platon_db.sh
```

If it says `already present ... nothing to do`, continue to step 7b. Otherwise it
downloads Platon's database (1.69 GB from Zenodo), checks its size and unpacks it.
The download resumes: run the same command again after an interruption and it
continues where it stopped. The manual route below does the same by hand, for
when the script cannot be used.

```bash
source config/local.env
PLATON_DB="$PLASBENCH_DATA_DIR/db/platon/db"
if [[ -d "$PLATON_DB" && -n "$(find "$PLATON_DB" -type f -print -quit)" ]]; then
  echo "Platon database already present at $PLATON_DB; no download needed."
else
  mkdir -p "$(dirname "$PLATON_DB")"
  cd "$(dirname "$PLATON_DB")"
  curl -fL -C - --retry 10 --retry-all-errors -o db.tar.gz https://zenodo.org/records/4066768/files/db.tar.gz
fi
```

Only when the database is absent, this is a 1.69 GB download. **`-C -` means it
resumes**: if it stops partway, run the exact same block again and it continues
from the partial archive rather than starting over.

Check you got the whole file before unpacking it:

```bash
ls -l db.tar.gz
```

The size must be **1690687855**. If it is smaller, run the `curl` command again.

Then check the content against the SHA-256 pinned in `config/download_checksums.tsv`; it must print `db.tar.gz: OK`.
Do not unpack a file that fails it:

```bash
echo "68e6875b4a75fe156aa694e6baf1634c91f6b254e7945a6b56906d021edfeb9f  db.tar.gz" | sha256sum -c -
```

If you downloaded an archive, then unpack it. This command safely does nothing
when no archive was needed:

```bash
if [[ -f db.tar.gz ]]; then
  tar -xzf db.tar.gz
  rm -f db.tar.gz
fi
ls "$PLASBENCH_DATA_DIR/db/platon/db" | wc -l
```

The last command should print **31**.

#### 7b — MOB-suite database

```bash
cd "$PB" # Set PB to the directory printed in step 3 if this is a new terminal.
bash env/download_mobsuite_db.sh
```

Answer `y` when it asks. This downloads about 450 MB and then spends roughly 10 minutes
building indexes and a taxonomy database. The taxonomy step prints counters rather than
a percentage and can sit still for minutes — that is normal, not a hang.

If it is already installed, the script tells you so and does nothing:

```
[ok]   MOB-suite DB already present at /home/you/miniforge3/envs/plasbench-mobsuite/lib/python3.10/site-packages/mob_suite/databases
```

The download resumes: if the connection drops, or you stop it, run the same command
again and it continues from where it stopped. While the internet is down it waits and
carries on when the connection returns, instead of failing. **If it still cannot
finish**, see step 7c.

#### 7c — Troubleshooting only: if a database download will not complete

**Do not run this subsection during a normal installation.** Use it only after
the standard Platon or MOB-suite database download has repeatedly failed. It is
an alternative recovery route, not a third database-installation task.

On a slow or unreliable connection the MOB-suite download may never finish. Both
databases are ordinary data files with no absolute paths inside them, so a copy from
another machine works. If a colleague has a working PlasBench install, ask them for the
two directories and copy them in.

Find where the MOB-suite database belongs on **your** machine — this command prints the
exact path, you do not need to work it out. Run it from the PlasBench folder: MOB-suite
lives in its own environment (`plasbench-mobsuite`), and this follows the `mob_recon`
wrapper to it:

```bash
conda activate plasbench
bash -c 'source scripts/lib.sh; mobsuite_db_dir'
```

Copy their `databases` directory into the path it printed, then copy their Platon `db`
directory into `$PLASBENCH_DATA_DIR/db/platon/db`. Confirm both:

```bash
MOB_DB="$(bash -c 'source scripts/lib.sh; mobsuite_db_dir')"
ls "$MOB_DB" | wc -l                                    # expect 31
ls "$PLASBENCH_DATA_DIR/db/platon/db" | wc -l           # expect 31
```

#### 7d — Databases for the optional tools (AMRFinderPlus, RFPlasmid, Plasmer)

`install.sh --tools` installs these three programs, but each needs its own reference data,
which the installer does not fetch. You need them only for what you use: AMRFinderPlus
for resistance-gene context in the report, RFPlasmid and Plasmer only when you switch
those tools on (`--rfplasmid on`, `--plasmer on`). Skip any you do not need;
`plasbench check` (Step 9) lists whatever is still missing.

Run everything below in the `plasbench` environment, from the PlasBench folder:

```bash
conda activate plasbench
cd "$PB"   # the PlasBench folder from step 3
```

**AMRFinderPlus** (about 1 minute):

```bash
amrfinder -u
```

**RFPlasmid** uses CheckM, which needs its reference data (about 1.4 GB) once. Conda
often downloads the file during the install already, so check first:

```bash
checkm taxon_list | head -3
```

If that prints a table of taxa, you are done. If it says the data root is not set, run:

```bash
DB_DIR="${PLASBENCH_DB_DIR:-$HOME/.plasbench/databases}/checkm_data"
mkdir -p "$DB_DIR" && cd "$DB_DIR"
f="$(ls "$CONDA_PREFIX"/staging/checkm_data_2015_01_16.tar.gz 2>/dev/null || true)"
if [[ -z "$f" ]]; then
  curl -fL -C - --retry 10 -O https://zenodo.org/records/7401545/files/checkm_data_2015_01_16.tar.gz
  f=checkm_data_2015_01_16.tar.gz
fi
tar -xzf "$f"
checkm data setRoot "$DB_DIR"
cd "$PB"
checkm taxon_list | head -3   # should now print a table
```

This reuses the file conda already downloaded and only downloads it when it is missing.

**Plasmer** needs **at least 32 GB of RAM** (Plasmer's own documented minimum) and a
database you download yourself. Check the memory first:

```bash
free -g
```

If the `total` in the `Mem:` row is under 32, leave Plasmer off and skip the rest of this
section. (On WSL, the Linux side only gets part of the computer's RAM; the limit can be
raised in `%UserProfile%\.wslconfig`.)

1. From [Plasmer's Zenodo record](https://doi.org/10.5281/zenodo.7030674) (or the
   [Google Drive mirror](https://drive.google.com/drive/folders/1C1XLqTuPVfwyB7N3b5QAU09Rn-Qq7RdD))
   download both `plasmerMainDB.tar.xz` and `customizedKraken2DB.tar.xz`. On Zenodo you
   can right-click each Download button, copy the link, and fetch it in the terminal with
   `curl -fL -C - -O <link>`.
2. Put both files in the folder PlasBench reads Plasmer's database from, check them, and
   unpack both there:

```bash
PLASMER_DIR="$(bash -c 'source config/config.sh; echo "$PLASMER_DB"')"
echo "$PLASMER_DIR"          # by default ~/.plasbench/databases/plasmer
mkdir -p "$PLASMER_DIR"
# move the two downloaded .tar.xz files into "$PLASMER_DIR", then:
cd "$PLASMER_DIR"
sha1sum plasmerMainDB.tar.xz customizedKraken2DB.tar.xz
#   expect 0b08f5c30d60b137f54de6024ab7557031850db6  plasmerMainDB.tar.xz
#          b14efdd9232fd5f6d066716bd8e3e6ca80c9c0de  customizedKraken2DB.tar.xz
tar -xJf plasmerMainDB.tar.xz
tar -xJf customizedKraken2DB.tar.xz
cd "$PB"
```

Plasmer expects both archives unpacked into the same folder, and PlasBench passes that
folder to it. Because this is PlasBench's default location, you do not need to set
`PLASMER_DB`; set it only if you keep the database somewhere else.

---

### Step 8 — Give NCBI your email and API key

PlasBench downloads reference genomes and sequencing reads from NCBI. Without a key you
are limited to about 3 requests per second and large cohorts hit rate limits.

1. Create a free account at <https://account.ncbi.nlm.nih.gov/>
2. Sign in, click your username (top right), choose **Account settings**
3. Scroll to **API Key Management** and click to create a key
4. Copy the key

Now write it into a file PlasBench reads. Replace the two values with your own, but keep
everything else exactly as shown:

```bash
cd "$PB"
cat > .ncbi.env <<'EOF'
NCBI_API_KEY=paste_your_key_here
NCBI_EMAIL=your.email@example.org
EOF
chmod 600 .ncbi.env
```

Check it saved:

```bash
cat .ncbi.env
```

This file is ignored by Git and is never included in a release archive. Do not share it.

---

### Step 9 — Confirm the whole installation

```bash
cd "$PB"
plasbench check
```

Every line should read `[ok]`, ending with:

```
Core dependency check PASSED.
```

If it offers to install something you have already installed, answer **`N`** and tell us
— that means the check is not finding it where you put it.

**Your installation is now complete.** Everything above is done once per machine.

---

### Step 10 — Run your first benchmark

Start with `public-v1`: 10 isolates, the smallest shipped cohort. First confirm the
cohort has not been altered:

```bash
cd "$PB"
plasbench validate-cohort --samples cohorts/public-v1.tsv --verify-lock cohorts/public-v1.lock.json
```

Expect:

```
COHORT LOCK VERIFIED: 10 evidence record(s)
COHORT VALIDATION PASSED: 10 samples (schema verified)
```

Now run it. Set `--threads` to your core count and `--memory-gb` to a little under your
RAM:

```bash
plasbench run --cohort public-v1 --threads 4 --memory-gb 7
```

Before anything is downloaded it shows you what it is about to fetch, and waits:

```
About to download from NCBI:
  reference assemblies :   10  ~115.4 MB
  Illumina read sets   :   10  ~3.5 GB  (2.8 GB - 3.8 GB)
  ESTIMATED TOTAL      :       ~3.6 GB
Download these files now? [y/N]
```

Answer `y` to continue. Samples already on disk are excluded from that total, so
re-running shows only what is still missing. There is no prompt when the run is not
attached to a terminal (under `nohup`, in CI, in a container) or when you set
`DOWNLOAD_CONFIRM=0`. Budget roughly three times the download size on disk, for
assemblies, trimmed reads and tool output.

**This takes several hours** — roughly 30–60 minutes per isolate. It downloads about
6 GB. You can stop it with Ctrl+C and start it again later with the same command:
finished work is reused, so it picks up where it left off.

To leave it running after closing your terminal:

```bash
nohup plasbench run --cohort public-v1 --threads 4 --memory-gb 7 > ~/plasbench-run.log 2>&1 &
```

Then watch progress with:

```bash
tail -f ~/plasbench-run.log
```

Press Ctrl+C to stop watching — that stops the *watching*, not the run.

The run works through seven stages, printed as it goes:

```
>>>>> STAGE 0 : 00_setup.sh        checks tools
>>>>> STAGE 1 : 01_download.sh     downloads genomes and reads from NCBI
>>>>> STAGE 2 : 02_truth.sh        labels each reference sequence plasmid or chromosome
>>>>> STAGE 3 : 03_assemble.sh     assembles the short reads
>>>>> STAGE 4 : 04_run_tools.sh    runs each plasmid tool
>>>>> STAGE 5 : 05_score.sh        scores each tool against the truth
>>>>> STAGE 6 : 06_aggregate.sh    builds the leaderboard
```

It finishes with `############ DONE ############`.

**Watch stage 2.** It prints a line per isolate like
`3 plasmid, 1 chromosome sequences (0 unresolved)`. The number in brackets must be
**0**. A reference sequence that cannot be labelled (absent from the sequence report,
a location type other than Plasmid or Chromosome, or contradictory entries) is written as
`REVIEW`, and the run stops with a message naming it rather than guessing, because a wrong
guess would quietly bias the scores. Decide each one, edit `truth.tsv`, and re-run. Set
`ALLOW_DEFAULTED_TRUTH=1` only to deliberately restore the old behaviour of treating them
as chromosome.

---

### Step 11 — Look at the results

```bash
cd "$PB"
cat results/benchmark.leaderboard.md
```

That is the ranking. At the end of an interactive `plasbench run`, `plasbench report`, or
`plasbench demo`, PlasBench prints the absolute report path and asks whether to open it.
For a non-interactive run, or to reopen any finished report later, use:

```bash
plasbench open-report --results-dir results
```

To open automatically without a prompt, add `--open-report` to `run`, `report`, or `demo`.
To suppress the interactive prompt, add `--no-report-prompt`.

To open the full interactive report manually from **Windows**, run:

```bash
explorer.exe "$(wslpath -w results/benchmark.report.html)"
```

On Linux with a desktop, use `xdg-open results/benchmark.report.html`.

Check nothing failed silently:

```bash
cut -f1,2,3 results/tool_status.tsv
cat results/assembly_status.tsv
```

Every tool should say `completed` or `reused`. `skipped` means that tool produced no
result for that isolate and was left out of the scoring. `failed` on a
plasmid-bearing isolate counts as F1 = 0 for that tool's ranking — a crash is the
tool's result, not a free pass.

**How to read the leaderboard.** Tools are ranked within their input track *and*
task. Binning tools are ranked on **binning reconstruction** by `ranking_score`, the
length-weighted binning F1 (the primary endpoint: plasmid bases placed in the
correct bin), with **CPRR** (`cprr`, the share of truth plasmids reconstructed
correctly) as the secondary endpoint. Reassemblers are ranked on **sequence reassembly** by isolate-level CPRR and
classifiers on **classification** by base-level F1, each on their own. The ranking score is averaged per species when
enough independent isolates exist, uses independent references within reference tiers 1-2 only (from at least `HEADLINE_MIN_CLUSTERS` independent clusters), and covers the
samples every tool in the group was scored on (`n_ranking_samples`). A tool that
predicts nothing, or fails, on an isolate with plasmids scores 0 there. See
[docs/METHODS.md](docs/METHODS.md#research-design-endpoints-reference-standard-and-species-balance).
`mean_f1` remains the base-level F1 for every tool.
`mean_plasmid_recall` is the fraction of *whole plasmids* recovered. These are very
different numbers and the second is usually far lower. If your question is "do I have
this entire resistance plasmid?", read `mean_plasmid_recall`. Also read the confidence
interval: two tools whose intervals overlap are not distinguishable at this sample size,
however different their averages look.

`mean_plasmid_recall` answers one question at one configured threshold: recovered, or
not. The report's "Graded plasmid recovery" section breaks that into intermediate bands —
the fraction of a tool's plasmids at least half covered, at least 90% covered, and (for
isolates with known circular truth) essentially fully covered and circular — so you can
see whether a tool's misses tend to be near-complete or barely started. Supplementary
only; `mean_f1` and `mean_plasmid_recall` remain the ranking metrics.

---

## 3A. Support, recovery, and upgrades — use only when needed

You have completed the normal first-run workflow after step 11. This section
is intentionally separate: use the relevant item only if you see a problem,
need to recover a failed install/download, or want to move to a newer version.
None of these actions are required for a successful ordinary benchmark run.

### Troubleshooting a specific message

Not listed? See [Reporting an issue](#reporting-an-issue): copy the whole error and run `plasbench issue-report`.

| What you see | What it means | What to do |
|---|---|---|
| `plasbench: command not found` | Environment not active | `conda activate plasbench` |
| `conda: command not found` | Step 2 not done, or shell not restarted | Run step 2, then `exec bash` |
| Browse does not open the folder window (WSL, Windows, Linux, Docker) | `powershell.exe` not reachable from WSL, interop off, a locked-down PowerShell, no desktop session, or Docker (no desktop) | `plasbench picker-check` prints PASS or FAIL for each step; Settings, **Test the folder window**, does the same; see the User Guide, "The folder window does not open" |
| `curl: (6) Could not resolve host: raw.githubusercontent.com` (or `api.github.com`) | This computer's DNS is not working, common in WSL2 or behind a VPN; not a PlasBench problem | In PowerShell run `wsl --shutdown`, reopen Ubuntu and retry; turn a VPN off or on. With no internet here, download `plasbench-<version>.tar.gz` and its `.sha256` from the Releases page on another computer, then `tar -xzf` it and run `bash plasbench-<version>/scripts/install_latest.sh --archive <path to the .tar.gz> --tools` |
| `sha256sum: no properly formatted checksum lines found` | Download returned an error page | `rm` both files, redo step 3 |
| `curl: (22) ... 404` | Wrong version in the URL | Check the Releases page for the current version |
| `set: pipefail: invalid option name` | Archive from before v0.1.1 | Reinstall using the latest-release command in step 3 |
| `sample-sheet checksum differs from verification lock` | Cohort file altered, or from before v0.1.1 | Reinstall the latest release, then revalidate the cohort lock |
| SPAdes: `needs approx N GB` | Isolate too deep for your RAM | Raise `--memory-gb`, or use `--parallel-samples 1` |
| Clicking the PlasBench icon opens nothing | A window that could not open (a stale lock in its browser profile, or no Chrome/Edge) | PlasBench now clears stale locks, checks that the window appeared, and retries with a fresh profile and then your default browser by itself. If nothing opens, the launcher shows a notification and `~/.plasbench/ui/launcher.log` says what happened and gives the address to open by hand |
| The window says it is reconnecting | The connection to PlasBench was interrupted (a busy moment, the computer asleep, PlasBench closed) | Wait: it retries and reconnects by itself, and your runs keep going meanwhile. **Retry now** checks at once. If it says the window must be reopened, PlasBench was restarted: start it again from the icon or with `plasbench ui` |
| `[MISS] Platon DB not found` | Step 7a incomplete | `plasbench check` and answer `y` (it downloads and resumes), or redo step 7a |
| `command unavailable` for a tool | Tool not installed | `plasbench install-tools all` |
| Stage 2 stops: `truth table ... still says REVIEW` | A reference sequence could not be labelled plasmid or chromosome | Open `truth.tsv`, replace each `REVIEW` after inspecting that sequence, re-run |
| Download stops partway, repeatedly | Connection drops on large transfers | Run the same command again: Platon and MOB-suite downloads resume. If it never finishes, step 7c — copy the databases from another machine |
| `the run stopped in stage N (...): killed (SIGKILL)` | Usually out of memory, or WSL or the system ended the run | Lower `--memory-gb` or `--parallel-samples`, close other programs, re-run: finished work is reused |
| `the previous run stopped before it finished` | The last run was cut off (WSL or the computer stopped) | Nothing to fix: re-run, and finished work is reused |
| A stage stops with a red message naming a script and a command | A command inside that stage failed | Read the message and `logs/run_errors.log`, which keeps every stop with its time, stage, command and exit code |

To see what PlasBench is doing in more detail, every stage writes a log, and every stop
is recorded in `logs/run_errors.log`:

```bash
ls "$PB/logs/"
cat "$PB/logs/run_errors.log"
```

---

### Transfer databases and staged cohort files from another PC

Use this optional procedure when a second PC already has the PlasBench
databases, downloaded references, or paired FASTQ files. It avoids downloading
the same large files again. Only copy from a trusted machine that used the same
or a compatible PlasBench release; transfer files do not replace cohort
validation or the benchmark's provenance records.

On the **source PC**, activate the environment and identify the stable shared
data directory. The default is shown below, but its `config/local.env` file may
name a different location:

```bash
cd "$PB"
source config/local.env
echo "$PLASBENCH_DATA_DIR"
```

Copy the complete shared directory to an external drive or a network location.
`rsync` is preferred because it resumes interrupted copies and preserves file
timestamps; omit `--delete` so a transfer can never remove destination files.

```bash
rsync -a --info=progress2 "$PLASBENCH_DATA_DIR/" /media/$USER/USB_DRIVE/plasbench-data/
(cd "$PLASBENCH_DATA_DIR" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > plasbench-data.sha256
```

Copy `plasbench-data.sha256` beside the transferred `plasbench-data/` directory.
On the **destination PC**, install PlasBench normally first, then copy into its
configured shared directory and verify the files before running a cohort:

```bash
cd "$PB"
source config/local.env
rsync -a --info=progress2 /media/$USER/USB_DRIVE/plasbench-data/ "$PLASBENCH_DATA_DIR/"
cd "$PLASBENCH_DATA_DIR"
sha256sum -c /media/$USER/USB_DRIVE/plasbench-data.sha256
```

That shared directory includes staged reference FASTA files and paired FASTQs
under `<shared-data-directory>/<sample_id>/`, as well as Platon and other
PlasBench-managed databases under `db/`. Re-running `plasbench run` reuses valid files already
there; it downloads only missing inputs.

MOB-suite's database is different: it lives inside the Conda environment, not
inside `$PLASBENCH_DATA_DIR`. Install the same MOB-suite package version on the
destination first, then copy only its `databases/` directory. These commands
print the exact source and destination paths without guessing where Conda was
installed:

```bash
MOB_DB="$(bash -c 'source scripts/lib.sh; mobsuite_db_dir')"
echo "$MOB_DB"
rsync -a --info=progress2 /path/from/source-PC/mob_suite/databases/ "$MOB_DB/"
plasbench check
```

For cohort definitions, copy the small text files from `cohorts/` and their
matching `*.lock.json` evidence files, then validate them on the destination.
Do **not** overwrite a released cohort with different content under the same
name; use a new cohort name for a changed sample sheet.

```bash
rsync -a --info=progress2 /path/from/source-PC/plasbench/cohorts/ "$PB/cohorts/"
plasbench validate-cohort --samples cohorts/my-cohort.tsv --verify-lock cohorts/my-cohort.lock.json
```

Do not transfer `.ncbi.env` unless both machines are under the same authorized
control: it contains an NCBI API key and email. Create a separate local file on
the destination instead. Results can be copied for viewing, but should not be
merged with a newly run benchmark; each run's `run_manifest.json` preserves its
own provenance.

---

### Upgrade an existing installation

One command, run from inside your current install directory:

```bash
./update.sh
# Equivalent when you are in the PlasBench install directory:
plasbench upgrade
```

**From the window:** `plasbench ui`, then **Set up this computer, Updates**. **Check for updates** asks GitHub whether a newer release exists and shows its date and what changed; **Download and install** verifies the
download against the release's checksum, installs it into this folder and offers **Restart window** (see "Updating PlasBench from the window" in the user guide). **Install from a file** installs a release file you already
downloaded, with no internet. From a terminal: `plasbench upgrade --check-only`, `plasbench upgrade --archive /path/to/plasbench-<version>.tar.gz`, `plasbench upgrade --rollback`.

**No internet on this computer?** See [I already downloaded the release file](#i-already-downloaded-the-release-file): on another computer download `plasbench-<version>.tar.gz` and its `.sha256` from the
Releases page, copy both here and run `plasbench upgrade --archive "$PWD/plasbench-<version>.tar.gz"` (or `bash install_latest.sh --archive ...`).

That's it — remember `./update.sh`, the same way you already remember `./install.sh`.
It finds the latest release, downloads and verifies it, and **updates your `PlasBench`
folder in place**. Only the files the previous release installed are replaced (a release
file you edited is backed up to `.plasbench-backup/` first); everything that is yours stays
exactly where it is:

| Kept as it is | Where |
|---|---|
| Your studies (every run, its results, report and logs) | `PlasBench/studies/`, or your chosen workspace |
| Your settings for this computer | `config/local.env`, `.ncbi.env`, `config/local.tsv` |
| Your own tools | `~/.plasbench/tools/` and `tools.d/<your tool>/` |
| Downloaded reads and references | the shared data folder (`~/.local/share/plasbench/data` by default) |
| Tool environments and databases | your conda environments and `~/.plasbench/databases` |

The new code is installed into the existing `plasbench` environment **without refreshing
Conda packages or tools** (`./update.sh --refresh-tools` refreshes them when release notes ask).

**Coming from an older install in a versioned folder** (`~/plasbench-0.2.3` and earlier)?
Run `./update.sh` there, or run `install_latest.sh` again. Either one installs the new
release into `~/PlasBench`, moves the old folder's runs into `PlasBench/studies/`, copies
its settings and own tools, moves its downloads to the shared data folder once (never
copied, never downloaded again), and then asks before deleting the old folder (`--yes`
deletes it without asking; `--keep-old` keeps it). Finish with:

```bash
cd ~/PlasBench
conda activate plasbench
plasbench --version         # should print the new version
```

If `./update.sh` says a destination directory already exists, or you'd rather do each
part by hand (say, on a machine with no internet access to GitHub's API), see what it
automates:

- **The conda environment and tools** are reused unchanged. This avoids repeated Conda
  channel-index downloads and package linking on ordinary code updates. If a future
  release specifically requires new dependency versions, run `./update.sh --refresh-tools`.
  To force a fully clean environment instead, remove it first, deliberately:
  `conda env remove -n plasbench`.
- **Reads and the Platon database** live in the stable shared data directory. The default
  is `~/.local/share/plasbench/data`; set `PLASBENCH_DATA_DIR` before installation to
  choose another location. You may delete an old version directory after confirming the
  upgrade: its `data/` link points to the shared files, not a separate copy. MOB-suite's
  database remains inside the shared conda environment and carries over automatically.
- **Anything you added yourself** — `config/local.tsv`, `.ncbi.env` — copy those specific
  files into the new directory; nothing shipped by the release needs it.

Once you've confirmed the new version works, the old directory can be deleted or kept
around. The shared data remains available to every installed release.

---

## 3B. Reference after the normal workflow

The material below is reference material. It is useful after your first run,
but it is not another installation sequence and does not replace steps 1–11.

### Quick reference: one example, every command, and reading the report

#### A complete end-to-end example

Everything below this line assumes you've done steps 1–9 (installed, activated, got the
databases). This one block goes from nothing run yet to an HTML report:

```bash
conda activate plasbench
plasbench run --cohort public-v1 --threads 8 --memory-gb 16
```

That downloads `public-v1`'s 10 isolates, assembles them, runs the default tools
(`mob_recon`, `platon`, `plasmidSPAdes`), scores every prediction against the complete
reference, and writes `results/benchmark.report.html` — open that file in a browser (see
below for how to read it). Re-running the same command later reuses everything already
completed (see [step 10](#step-10--run-your-first-benchmark)) instead of starting over.

**Compare with a published benchmark.** `cohorts/pub-plsmd-novel.tsv`, `pub-plsmd-filtered.tsv`, `pub-mobsuite.tsv`, `pub-teixeira2025.tsv` and the mixed `publication-v1.tsv`
(168 isolates) hold the isolates of published benchmarks, verified at NCBI, with the papers' own outcomes shipped in `cohorts/published/`. After a run,
`plasbench compare-published --results-dir results --samples cohorts/pub-plsmd-novel.tsv` puts PlasBench's per-plasmid recall or contig results beside the paper's, tool by tool,
and says whether the tool order agrees; stage 6 does it automatically and the report gets a "Comparison with published outcomes" section. It is a comparison for your
own justification, not a gate: [`docs/PUBLICATION_COMPARISON.md`](docs/PUBLICATION_COMPARISON.md) says what is compared, how to read a gap and what is not covered.

**Run only part of a cohort.** A large cohort (for example `public-v4`) is more than most computers should
download in one go. `--max-isolates N` runs only N isolates of the cohort or sample sheet; N is whatever you
choose (40 below is only an example):

```bash
plasbench run --cohort public-v4 --max-isolates 40
```

The N isolates are a **balanced selection**, so a small run is a fair miniature of the cohort rather than whatever
species happens to be first in the file: species with at least 10 isolates take turns (largest first, then the small
ones), within a species recent and older genomes alternate, long-read-first truths come before the others, and
every study contributes one isolate before any study contributes a second. The order depends only on the rows'
own values, so it is the same on every computer, and `public-v4` is written in this order. Use
`--isolate-order file` to take the first N rows exactly as they appear instead.

The cohort file is not changed (its lock still matches); a copy with the chosen rows, `<name>.balanced_40.tsv`, is
written next to the results and used for the run. In the window, **New benchmark** has the same choice under *How
many isolates*. If N is larger than the cohort, all of it runs. A sheet with no `organism` column has nothing to
balance on and is read in file order.

**Run a large cohort in batches.** `--batch-size N` cuts the cohort into batches of N isolates, runs them one after another, and builds one
consolidated leaderboard and report. [`docs/BATCHES.md`](docs/BATCHES.md) explains plan, resume and merging results from several computers:

```bash
plasbench run --cohort public-v4 --batch-size 1000 --cleanup reads --all-batches   # 8 batches, then one report
plasbench batches status --study public-v4
plasbench batches consolidate --study public-v4 --from /other/computer/batches
```

#### Metagenomic community workflow

This is a **separate** workflow for mixed communities, including wastewater,
environmental, gut, or multi-sample surveillance data. Do not use an isolate
sample sheet or compare the resulting ranks with an isolate leaderboard.

**Start with the included real physical control.** BMock12 is a real 12-strain
mock community with a separately released, checksum-pinned assembly graph and
contig-level source-genome truth. Use the same `plasbench run --cohort ...`
pattern as the isolate workflow. This command automatically downloads or reuses
about 30 MB of benchmark artifacts, not the approximately 64-Gbp raw-read run:

```bash
# Run/normalize the selected metagenomic tool(s) first and put their tables in
# predictions_meta/. Then run the bundled cohort in one command.
plasbench run --mode meta --cohort bmock12 \
  --predictions-dir predictions_meta \
  --results-dir results_meta_bmock12 \
  --open-report
```

The completed report is
`results_meta_bmock12/metagenomics.report.html`. BMock12's public gold standard
labels source-genome membership rather than validated plasmid replicons. It is
therefore a **chromosome-specificity and plasmid false-positive control**. It
can show whether a tool incorrectly calls known chromosomal scaffold content as
plasmid, but cannot measure plasmid recall, validate plasmid closure, or select
a best metagenomic reconstructor. Re-running the same `plasbench run` command
reuses every checksum-verified control artifact.

If you only want to inspect or download the control before running a tool, use:

```bash
plasbench materialize-meta-bmock12 \
  --out-dir "$HOME/.local/share/plasbench/metagenomics/controls"
```

##### Metagenomic preparation: full laboratory flow

Follow these steps in order for every new project. PlasBench can assemble and run tools for you (`plasbench run --mode meta --meta-tools ...`, see
[the guide](docs/METAGENOMICS.md#the-workflow)), or score tables you made yourself. Assembly, co-assembly, host depletion and tool choice change the
scientific question: record them. The steps below are the route for your own tool runs.

**Step 1 - decide which result you need.** Choose one route before copying any
files. Do not switch routes after tools have run.

| Your material | What PlasBench can do | What it cannot claim |
|---|---|---|
| BMock12 bundled physical control | Score chromosome specificity and plasmid false positives against released contig truth | Plasmid recall, circularity, or the best reconstruction |
| Your community with an independently deposited contig/bin truth table | Score compatible reconstruction and classifier outputs | Host linkage or clinical confirmation from a bin alone |
| Your wastewater, stool, soil, or outbreak community without contig truth | Preserve predictions, evidence, and a report for review | A benchmark rank, a tool recommendation, or ground-truth accuracy |

**Step 2 - create a clean project layout.** Keep the raw laboratory delivery
read-only. Work on copies or symbolic links beneath one project directory.

```bash
mkdir -p meta_project/{raw_fastq,trimmed_fastq,assembly,predictions_meta,results_meta,metadata}
cd meta_project

# Example names: do not use spaces, commas, or duplicate sample identifiers.
ln -s /path/from_the_sequencing_facility/community_01_R1.fastq.gz raw_fastq/community_01_R1.fastq.gz
ln -s /path/from_the_sequencing_facility/community_01_R2.fastq.gz raw_fastq/community_01_R2.fastq.gz
```

Each paired-end Illumina sample needs an R1 and R2 FASTQ from the *same library
and sample*. Keep the facility checksum sheet, run accession, extraction kit,
library kit, read length, date, and any host-depletion or plasmid-enrichment
step in your laboratory record. For long reads, keep the ONT/PacBio FASTQ and
declare it in the manifest as supporting evidence; do not call it host linkage
unless you have a separately validated linking analysis.

**Step 3 - check the files before analysis.** These checks are fast and do not
alter data. A failed gzip check means stop and request/re-download the affected
file; do not try to assemble it.

```bash
gzip -t raw_fastq/community_01_R1.fastq.gz
gzip -t raw_fastq/community_01_R2.fastq.gz

# Record the exact delivered files for the run manifest and laboratory archive.
sha256sum raw_fastq/community_01_R1.fastq.gz raw_fastq/community_01_R2.fastq.gz \
  | tee metadata/community_01.reads.sha256
```

Run your laboratory's approved read QC and trimming procedure next. If you use
host-read removal, record the exact depletion reference and version. Never mix
pre- and post-depletion reads in the same assembly. Preserve the retained read
pair names and write down the final read count/depth. PlasBench treats these as
upstream provenance, not a property of the plasmid tool.

**Step 4 - assemble consistently.** Use one declared assembler and parameter
set within a comparability group. A single community can use a per-sample
assembly; a multisample study may use a co-assembly only when every sample in
that community points to the same co-assembly identifier. Keep the final FASTA
and, for graph-aware tools, the final GFA and path file. For example, a
laboratory may run its validated MEGAHIT procedure like this:

```bash
megahit \
  -1 trimmed_fastq/community_01_R1.fastq.gz \
  -2 trimmed_fastq/community_01_R2.fastq.gz \
  -o assembly/community_01 \
  --num-cpu-threads 8

# Expected assembly handoff for a contig-based tool:
# assembly/community_01/final.contigs.fa
```

MEGAHIT is an example, not a PlasBench recommendation. Record its version and
all options. A graph-aware method additionally needs the compatible assembly
graph produced by its assembler; do not invent a GFA by converting FASTA.

**Step 5 - create and validate the community manifest.** Start from the
shipped header, retain every column, and populate the paths relative to the
manifest file whenever possible. This makes the project portable between
computers.

```bash
cp "$PB/cohorts/metagenomics.example.tsv" metadata/meta_samples.tsv
# Edit metadata/meta_samples.tsv in a spreadsheet or text editor.
# Do not rename its column headers.

plasbench meta validate -s metadata/meta_samples.tsv
```

For a truth-backed benchmark, `truth_contigs_tsv` is required and must map each
assembled contig to a `truth_bin_id` and `biological_class`. For an operational
community without truth, set `truth_status` to `unavailable`, leave the truth
path blank, and use the resulting report only for evidence review. Before a
public scored-cohort release, run:

```bash
plasbench meta validate -s metadata/meta_samples.tsv --release-ready
plasbench audit-meta-cohort --manifest metadata/meta_samples.tsv \
  --out results_meta/cohort_audit.json --release-ready
```

**Step 6 - run your selected metagenomic tools and normalize their outputs.**
Run each tool with the same declared assembly/read input. Keep its unmodified
output and log under `tool_raw/`; put only PlasBench-normalized tables below
`predictions_meta/`. This protects the benchmark from adapter changes and lets
another analyst inspect the original result.

```text
meta_project/
  tool_raw/
    graph_tool/community_01/...
    classifier_tool/community_01/...
  predictions_meta/
    graph_tool/community_01.bins.tsv
    classifier_tool/community_01.classification.tsv
```

Use `*.bins.tsv` only when the tool actually reconstructs or bins contigs.
Use `*.classification.tsv` for a classifier; it must retain plasmid,
chromosome, and phage probabilities or explicitly declare the classes the tool
does not support. For PPR-Meta or PlasmidHunter, PlasBench can normalize their
probability tables without fabricating bins:

```bash
plasbench normalize-meta-classifier --tool ppr_meta \
  --input tool_raw/ppr_meta/community_01.csv \
  --threshold 0.70 \
  --out predictions_meta/ppr_meta/community_01.classification.tsv
```

**Step 7 - run PlasBench and open the report.** This is the metagenomic
equivalent of `plasbench run --cohort public-v1` for isolates:

```bash
plasbench run --mode meta \
  --samples metadata/meta_samples.tsv \
  --predictions-dir predictions_meta \
  --results-dir results_meta \
  --open-report
```

When it finishes, the terminal prints the absolute path and an open command.
The report is `results_meta/metagenomics.report.html`. Re-run exactly the same
command after adding another tool: existing input artifacts remain in place and
the report is rebuilt from the current normalized tables.

**Step 8 - review before sharing.** Read the decision-boundary banner first.
Then check the community-by-tool matrix, classifier versus reconstruction
sections, bin contamination, uncertainty calls, source-study balance, database
identity, and raw-artifact links. Do not report a truth-unavailable community
as a sensitivity/specificity benchmark. Do not present a candidate plasmid bin
as a confirmed host-plasmid link, circular plasmid, transmission event, or
clinical finding without independent evidence.

**Use this route for your own truth-backed community.** Before scoring, make a
community manifest and normalize each tool's output into one of these exact
paths (tool directory names are your choice):

```text
predictions_meta/
  graph_tool/community_01.bins.tsv
  classifier_tool/community_01.classification.tsv
```

`*.bins.tsv` is for a genuine plasmid-bin/reconstruction method. Each row
declares a predicted bin and one constituent contig. `*.classification.tsv` is
for a contig classifier and preserves plasmid/chromosome/virus probabilities;
it never fabricates bins. The full column contracts and adapters are in
[`adapters/METAGENOMICS.md`](adapters/METAGENOMICS.md). A truth-backed manifest
must reference a local `truth_contigs_tsv` whose rows contain
`contig_id`, `truth_bin_id`, and `biological_class` (`plasmid`, `chromosome`,
or `virus`).

```bash
# 1. Check the community manifest and its declared reads/assembly/graph/truth files.
plasbench meta validate -s meta_samples.tsv

# 2. Require additional provenance fields before publishing a scored cohort.
plasbench meta validate -s meta_samples.tsv --release-ready

# 3. Normalize a probability classifier. This remains separate from bin recovery.
plasbench normalize-meta-classifier --tool ppr_meta --input ppr_meta.csv \
  --threshold 0.70 --out predictions_meta/ppr_meta/community_01.classification.tsv

# 4. Score already-normalized tool bin tables and generate a separate report.
plasbench meta score -s meta_samples.tsv -p predictions_meta -o results_meta

# Equivalent shortcut: -m/--mode accepts meta, beta, or metagenomics.
plasbench run -m meta -s meta_samples.tsv -p predictions_meta -o results_meta
```

The output is `results_meta/metagenomics.report.html`, with three-class
plasmid/chromosome/virus truth, global bin matching, split/merge diagnostics,
separate chromosome/virus contamination, three-class classifier metrics, and
non-scoring imported mobilome evidence. A candidate bin is **not** a host
assignment, closed plasmid, or clinical confirmation. See
[`docs/METAGENOMICS.md`](docs/METAGENOMICS.md) and the
[metagenomic adapter contract](adapters/METAGENOMICS.md).

**Important cohort boundary.** `cohorts/metagenomics-real-v1.tsv` is an
accession-resolved review panel for Zymo physical-mock and wastewater studies,
not an executable truth-scored leaderboard. Wastewater data remain useful for
evidence review but have no deposited contig-level plasmid gold standard. The
new `cohorts/metagenomics-physical-mock-v1.tsv` records BMock12 (materialized
by the command above), MBARC-26, and an HMP mock candidate. MBARC-26 and HMP
remain unscored until their complete versioned component references and
independent contig-level projections are curated. See
[`docs/COHORTS.md`](docs/COHORTS.md) for the evidence and release rules.

#### Orthogonal validation evidence

Computational recovery metrics and visual evidence are not wet-lab
confirmation. Preserve independent evidence without changing benchmark scores:

```bash
plasbench validate-orthogonal-evidence \
  --evidence orthogonal_evidence.tsv \
  --out results/orthogonal_validation.summary.json
```

The evidence TSV records a sample, evidence type, status, and a public or
laboratory reference. Supported types include independent long reads, hybrid
assemblies, targeted PCR, plasmid extraction, conjugation, Hi-C, and optical
mapping. Its summary is available in the report's Results file explorer; it
does not prove host linkage, transferability, circular closure, or clinical
impact by itself. See [`docs/ORTHOGONAL_VALIDATION.md`](docs/ORTHOGONAL_VALIDATION.md).

#### Every `plasbench` command

Every command also accepts `--help` for its complete, authoritative option list — this
table is a map of what exists, not a substitute for that. Options in *italics* are the
ones you'll actually reach for most often; every command has more than shown here.

| Command | What it does | Common options |
|---|---|---|
| `run` | Run the full isolate benchmark, selected stages, or the separate metagenomic workflow. | *`-c`/`--cohort`*, *`-s`/`--samples`*, *`-t`/`--threads`*, *`-o`/`--results-dir`*, `--decision-profile`, `-m meta`, `--meta-tools`, `--meta-assembler`, `-p predictions_meta`, `--write-script`, one on/off flag per isolate tool (e.g. `--platon off`) |
| `metagenomics` / `meta` / `beta` | The separate, experimental community track: sheets, truth, simulation, scoring, reports and format conversion. Never mixes with isolate scores. | `validate`, `score`, `report`, `init-sheet`, `simulate`, `build-truth`, `compare`, `tools`, `hpc-script` and more: `plasbench meta --help` |
| `materialize-meta-bmock12` | Download, checksum-verify, and convert BMock12's released real physical-community graph/assembly/truth artifacts into a scoreable manifest. Does not download raw reads. | *`--out-dir`*, `--source-manifest`, `--retries` |
| `audit-meta-cohort` | Check community regimes, study balance, and reference-cluster leakage before release. | `--manifest`, `--out`, `--release-ready` |
| `design-meta-synthetic` | Write a deterministic, container-pinned community simulation design without pretending it has generated reads. | `--members`, `--out-dir`, `--seed`, simulator/image/digest identity |
| `validate-meta-intake` | Validate the governance record for an external tool, workflow, data source, or evidence provider. | `--intake` |
| `normalize-meta-classifier` | Normalize PPR-Meta or PlasmidHunter contig probabilities without inventing bins. | `--tool`, `--input`, `--out`, `--threshold` |
| `import-mobilome-evidence` | Import MAP-compatible GFF3 as non-scoring mobilome context. | `--gff`, `--community`, `--sample`, `--out` |
| `report` | Re-render the leaderboard/HTML report from scores already on disk — no re-running any tool. | Same input/output flags as `run` (`--results-dir`, `--cohort`, ...) |
| `demo` | Offline synthetic demo — no data, no tools, no network. Good for "is my install even working." | none |
| `status` | What a run is doing now: running, finished or cut off; the stage, isolate and step and for how long; progress; CPU and memory of its processes; the machine's memory and disk; the newest log; and plain hints (each with its evidence) when it looks stuck. | `--study`, `--results-dir`, `--json`, `--watch` |
| `diagnose` | `status` plus the busiest processes of the run: the command to use when a run seems stuck. | `--study`, `--results-dir`, `--json`, `--watch` |
| `check-results` | Say which report sections a finished results folder can draw and which missing per-sample files stop the rest (alignment blocks, truth tables, read QC), with whether each can be rebuilt. Exit 3 when a section cannot draw. | *`results_dir`*, `--data-dir`, `--samples`/`--cohort`, `--json` |
| `regenerate-visuals` / `rebuild-report` | Rebuild, in place, the per-sample files the report's figures read from an old or published results folder, from what is present (predictions and alignments, the data folder's reference and truth tables, reads): the same scripts the stages call, byte-identical output, never overwriting a file without `--force`, never touching scores or the `benchmark.*` tables. Records `regenerated_inputs.json`, which the report's Run metadata shows. Exit 0 when nothing is left missing, 3 when something is. | *`results_dir`*, `--data-dir`, `--samples`/`--cohort`, `--only`, `--predictions-dir`, `--dry-run`, `--yes`, `--force`, `--report`, `--json` |
| `test` | The full offline regression suite (what CI runs). | none |
| `check` | Check configured tools/databases; offers to install what's missing. | `--yes` |
| `ui-state` | Say which PlasBench the window runs and whether the installed program matches your PlasBench folder: running version and folder, every copy of `plasbench` visible to this Python and the conda environments next to it, the PlasBench folder and how it was found, and the running window's own state. Paste it when the window says it is older than the page. | `--json` |
| `stop` | End every PlasBench window server of this user on this computer: a safety net for stale windows and servers (several windows, ports 8770 and 8771 both busy, a window that keeps asking to be reopened). Only servers PlasBench itself recorded and verified are ended: it asks each politely first, then terminates, and kills only after a grace period (default 10 s). Another program holding a PlasBench port is reported and left alone. Runs keep going in the background and are listed unless you add `--runs` (finished work is kept; you can resume). `--wsl-shutdown` (WSL only) finally runs `wsl --shutdown` from Windows: it ends EVERY WSL distribution and Docker Desktop's engine, so it needs `--yes` and, with runs active, `--runs`. Exit 0 nothing left running (or only runs you chose to keep), 3 something could not be ended, 2 usage. | `--all`, `--runs`, `--windows`, `--dry-run`, `--yes`, `--json`, `--wsl-shutdown` |
| `issue-report` | Print one ready-to-paste Markdown block for a GitHub issue: PlasBench version and install, computer, WSL or Docker, Python/conda/Docker versions, free disk, the latest study's run status and the last lines of its newest run log and of each failed assembler or tool log. Read-only; tokens, passwords, e-mail and IP addresses, your user name and the computer's name are removed; capped at 200 KB. See [Reporting an issue](#reporting-an-issue). | `--study`, `--out FILE`, `--include-logs N`, `--net`, `--hostname`, `--open`, `--title` |
| `ask` | Ask the AI help a question about PlasBench: prints the answer from the guides, its sources and any proposed commands (never run). Free models only; sign in once in the window. See [docs/AI_HELP.md](docs/AI_HELP.md). | `--provider`, `--model`, `--brief`, `--json`, `--accept-notice` |
| `ai` | `plasbench ai status` shows where you are signed in for the AI help; `plasbench ai signout` deletes the stored key. | `status`, `signout`, `--provider` |
| `install-conda` | Detect (or install) a conda-family manager. | `--yes`, `--prefix` |
| `net` | Which online services this computer can reach (NCBI, ENA, GitHub, conda, ...), and what to do when one is not; exit 0 online, 3 otherwise. `PLASBENCH_OFFLINE=1` switches every online-only action off. | `--service`, `--json` |
| `install-tools` | Install one dependency profile (`core`, `reconstruction`, `long-read`, `docker`, `all`, ...). `docker` installs Docker Desktop through winget or Homebrew with `--yes`, else prints the exact steps (exit 20); never sudo. | *`profile`* (positional) |
| `tools` | Add your own tool: `new NAME` (a commented manifest; `--task a,b` for several tasks, `--source installed\|conda\|pip\|url\|local\|script`, `--url`, `--sha256`, `--local-path`, `--output-format a,b\|auto`), `validate [NAME]` (per task: native, derived or not possible, with the fix; and the source), `list`, `show NAME`, `add PATH`, `install NAME`. `install-tools NAME` also installs a user tool, downloading an `https` source or copying a local folder. | *`--task`*, *`--source`*, *`--url`*, *`--sha256`*, *`--local-path`*, *`--output-format`* |
| `init-local` | Register one of your own isolates: stages its files and appends a sample-sheet row. | *`--sample`*, *`--reads-1`/`--reads-2`*, `--reference`, `--samples` |
| `intake` | Your own isolates in bulk: `template` (a sheet to fill in), `scan FOLDER...` (find isolates, change nothing), `stage FOLDER...` (place them, write the sheet), `check [--fix]` (the quick test). For one mixed folder, `scan-isolates` finds the pairs by itself. Guide: [docs/INPUT_GUIDE.md](docs/INPUT_GUIDE.md). | *`template\|scan\|stage\|check`*, `--data-dir`, `--samples`, `--fix` |
| `scan-isolates` | Point at ONE folder (sub-folders and unrelated files allowed): finds each isolate's paired reads and complete reference, says how sure it is and why, and flags what needs attention. Changes nothing unless `--write-sheet`, which places the complete isolates through the same code as `init-local`. See also `intake scan` / `intake stage`, the sheet-first route. Exit 0 when every isolate is complete, 3 when some need attention. | *`FOLDER`*, `--json`, `--max-depth`, `--write-sheet`, `--data-dir`, `--link`, `--yes` |
| `validate-cohort` | Check a cohort sheet's schema, or verify it against NCBI online. | *`--samples`*, `--online`, `--write-lock`, `--verify-lock`, `--ledger` |
| `validate-orthogonal-evidence` | Validate optional independent laboratory/technology evidence without changing computational scores. | *`--evidence`*, `--out` |
| `amr-truth` | Curate AMR truth: `draft` (several sources, never scored), `compare`, `promote` (a named curator, or two for `curated_double`) and `check`; a curated entry of the truth store is picked up by stages 2 and 5. See [docs/AMR_CURATION.md](docs/AMR_CURATION.md). | *`draft`*, *`compare`*, *`promote`*, *`check`* |
| `derive-amr-truth` | Draft AMR truth from reference annotation; never writes `truth_amr.tsv`. | *`--features`*, *`--truth`*, *`--out`* |
| `promote-amr-truth` | Promote a REVIEWED AMR truth draft to `truth_amr.tsv`; refuses without your name, the real database version and the explicit confirmation. | *`--draft`*, *`--truth`*, *`--reviewed-by`*, *`--database-version`*, *`--confirm-reviewed`*, `--out`, `--force` |
| `audit-truth-labels` | Screen PLASMID/CHROMOSOME truth labels against replicon/MOB evidence (advisory). | `--data-dir`, `--out` |
| `collect-truth-provenance` | Record each truth assembly's construction (long-read-first or short-read-first) and polishing reads from NCBI evidence. | *`--samples`*, *`--evidence-out`*, `--sheet-out`, `--api-key` |
| `candidate-dataset` | Build an auditable, label-safe candidate-quality dataset from a completed run. | *`--scores`*, *`--samples`*, *`--results-dir`*, *`--out-prefix`*, `--tool-status` |
| `discover-design-cohort` | Find long-read-first, one-per-BioProject NCBI isolates until each species reaches a cluster target. | *`--species`* (repeatable), *`--out`*, `--existing`, `--ledger`, `--target-clusters` |
| `discover-cohort` | Search NCBI for candidate complete-assembly/paired-Illumina pairs. | *`--organism`* (repeatable), `--country`, `--max-assemblies`, `--out-dir` |
| `curate-cohort` | Strictly screen candidates into `accepted.tsv`/`rejected.tsv` with reasons. | *`--candidates`*, *`--out-dir`*, `--ledger` |
| `review-candidates` | Turn a large candidate set into a balanced, capped shortlist. | `--candidates`, `--max-per-bioproject`, `--max-per-organism` |
| `import-contributed-cohort` | Select a seeded, one-per-read-BioProject candidate cohort from the contributed RefSeq/SRA pool (unverified until `validate-cohort --online`). | *`--out-dir`*, `--released-after`, `--released-before`, `--date-basis`, `--species`, `--max-clusters-per-species`, `--seed` |
| `resolve-contributed-cohort` | Verify importer candidates at NCBI (needs `NCBI_API_KEY`), choose the real BioProject and best SRA run, run the pre-download read-QC check, and pick the final per-species rows. | *`--candidates`* (repeatable), *`--out-dir`*, `--target-per-species`, `--min-recent`, `--cache` |
| `selection-report` | Write `cohorts/<name>.selection.json`: where a cohort's genomes came from, the criteria, how many were available and passed each stage, why others failed, and the sequence information of the selected genomes (the window's Cohorts page opens it as a pop-up). | *`--name`*, *`--sheet`*, *`--importer-dir`*, *`--resolver-dir`*, *`--out`* |
| `build-publication-cohorts` | Build the publication cohorts (`pub-*.tsv`, `publication-v1.tsv`) from the candidate ledgers, `public-v4` and NCBI resolution, checking that each assembly's plasmids are the paper's truth plasmids. | *`--resolved`*, *`--online`*, *`--audit`* |
| `compare-published` | Put the results of a run on a publication's isolates beside the publication's own outcomes (matched by BioSample, studies apart): tables, JSON and an optional page. | *`--results-dir`*, *`--samples`*, *`--html`* |
| `build-ledger` | Regenerate the cross-cohort BioSample dedup ledger from every `cohorts/*.lock.json`. | `--cohorts-dir`, `--out` |
| `prepare-contribution` | Validate a new isolate and stage it on a local git branch, ready for a PR. | *`--cohort`*, *`--new-rows`*, *`--scores`*, `--tool-status` |
| `select-candidates` | Recompute recommendations from an existing `scores.tsv` (what stage 6 calls internally). | `--scores`, `--samples`, `--results-dir`, `--min-samples`, `--min-coverage` |
| `select-unknown` | Pick an evidence-gated method for a sample with no ground truth. | *`--recommendations`*, *`--sample-id`*, `--organism`, `--gram-group` |
| `reconstruct` | Reconstruct plasmids for ONE new operational isolate, using only the recommended (or `--tool`-forced) method. | *`--sample`*, *`--sra`*, `--tool`, `--organism`, `--read-depth-x` |
| `depth-ladder` / `depth-report` | Build a fixed-depth subsampling series from staged reads, then summarize F1 vs depth. | `--samples`, `--data-dir`, `--out-dir`, `--depths` |
| `read-quality-ladder` / `read-quality-report` | The long-read analog of the depth ladder, sweeping length/quality instead of coverage. | `--samples`, `--data-dir`, `--out-dir`, `--rungs` |
| `docs` | Print this user guide, or one topic (`--topic outputs`, `--topic commands`, ...). | `--topic` |
| `concept-note` | Print the non-technical project summary. | none |

#### The sample sheet: what it is, and how to get one

Every command that takes `--samples`/`--cohort` reads the same schema: a tab-separated
file, one isolate per row, documented in full in
[`config/accessions.tsv`](config/accessions.tsv)'s own header comment (open that file —
every column is explained there, including which ones are optional). You rarely need to
write one by hand:

- **Your own isolate:** `plasbench init-local --sample NAME --reads-1 ... --reads-2 ...`
  appends a correctly-formed row to `config/local.tsv` for you.
- **A cohort from public data:** `plasbench discover-cohort --organism "..."` followed by
  `plasbench curate-cohort` produces `accepted.tsv` in exactly this schema — see
  [4.2](#42-build-a-cohort-of-your-own) for the full walkthrough. Offline, `plasbench import-contributed-cohort`
  selects candidates from the shipped contributed pool (see `docs/COHORTS.md`); they still need `validate-cohort --online`.
- **A cohort PlasBench already ships:** `cohorts/public-v1.tsv` and `cohorts/public-v2.tsv`
  are ordinary examples of this same schema — open either one directly to see real,
  filled-in rows.

#### Seeing the exact commands PlasBench runs

For `run`/`report`, add `--write-script FILE` instead of running immediately: it writes
the exact resolved shell commands (every stage, every argument, every environment
variable) to a plain, editable bash script instead of executing them, so you can read or
change it before running it yourself:

```bash
plasbench run --cohort public-v1 --write-script run_public_v1.sh
cat run_public_v1.sh    # read exactly what would run
bash run_public_v1.sh   # then run it, once you're satisfied
```

The cohort-building commands (`discover-cohort`, `curate-cohort`, `build-ledger`,
`validate-cohort`, `prepare-contribution`) don't wrap a multi-stage pipeline the way
`run` does — each one already *is* a single, direct invocation of one Python script
under [`python/`](python/), so `--help` on the command shows its complete, real argument
list, and the script itself (e.g. `python/discover_ncbi_cohort.py`) is the literal,
readable source of what NCBI queries and validation rules it applies — there is no
separate "generated command" to extract, because you're already looking at it.

#### Reading `benchmark.report.html`

The report is one self-contained HTML file (no server needed — open it directly in a
browser) with a left-hand navigation jumping between sections. In the order they appear:

| Section | What it shows |
|---|---|
| Run and output metadata | When this run happened, how many score rows, how many artifacts, and the completed/reused/failed/skipped counts at a glance |
| Automated interpretation | A plain-language summary generated from the scores and execution statuses below |
| Performance profile | A bar chart of mean precision/recall/F1 per tool |
| Benchmark method ranking | The sortable leaderboard — every tool's mean scores across the cohort, including whether the top-ranked tool's lead over the runner-up is statistically significant (paired permutation test), and the supplementary Mean NMI/Mean VI bin-clustering-quality columns |
| Operational method recommendations | Which tool this cohort's evidence currently supports per stratum, and why (or why a recommendation is withheld — see [4.5](#45-recommendations-and-why-they-are-usually-withheld)) |
| Leave-one-study-out validation | For each held-out study, whether the recommended method actually held up when trained on everything else |
| Selected reconstructions | One card per sample: the actual chosen FASTA output, downloadable, with its decision explained |
| All sample-tool scores | Every individual score row, filterable by sample/tool/organism/depth/F1 band, with a CSV export button. A sample with `truth_source=self_assembled_hybrid` carries a "self-built truth" badge next to its name |
| Paired tool comparisons | Statistical head-to-head: is tool A's F1 actually different from tool B's on the samples they share |
| Bin reconstruction diagnostics | Split/merge/contamination diagnostics for tools that report discrete bins (e.g. `mob_recon`) |
| Zero-plasmid isolates (negative control) | Per tool, false-positive behavior on isolates with NO true plasmid at all — the only samples that can directly measure it, since precision/recall/F1 are correctly undefined there |
| Cohort QC flags | Statistical outliers (assembly N50, GC%, ...) — advisory only, never excludes a sample |
| Execution health | Every tool run's actual status (completed/reused/failed/skipped), runtime, and peak memory |
| Tool drill-down | Click into one tool to see its score distribution across every sample |
| Sample drill-down | Click into one sample to compare every tool that ran on it, side by side |
| Keys, legend, and metric definitions | Every term the report uses, defined once — the same text also appears as a tooltip wherever that term is used |
| Artifact explorer | Every file this run produced or consumed, browsable and downloadable directly from the report |
| Scoring method and interpretation | The precision/recall/F1 definitions in full, and what "run integrity" means for a failed tool |

Every column heading in a table is clickable to sort by it; hovering most terms shows the
same definition as the Keys section, so you rarely need to leave the page you're on.


### Appendix A — Selection criteria: what makes a sequence eligible

Not every complete assembly with reads attached can be benchmarked against. A row is
admissible only if it can support an *honest* measurement, and every rule below is
machine-enforced by `plasbench validate-cohort --online`
(`python/validate_cohort.py`) — not left to the curator's judgement.

#### Sheet-level checks (offline, no network)

| Check | Rule |
|---|---|
| Required columns | `sample_id`, `assembly_accession`, `sra_run`, `organism`, `truth_technology`, `truth_quality_tier`, `biosample`, `bioproject` |
| `sample_id` | present and unique across the sheet |
| `assembly_accession` | matches `^GC[AF]_\d+\.\d+$` |
| `sra_run` | matches `^(SRR|ERR|DRR)\d+$` |
| `truth_technology` | one of `long_read`, `hybrid` |
| `truth_quality_tier` | one of `A`, `B`, `C`: the **curation grade** of the row, not a measure of how good the reference is. `A` = every evidence check passed and a reviewed publication or collection names the study; `B` = checks passed but no curator has approved it (every automatically contributed row, such as all of `public-v4`); `C` = not verified online. The reference tier that decides the headline (1-3) is derived separately from how the assembly was built and polished (`benchmark.truth_provenance.tsv`); the grade only matters to it in that a reference cannot be Tier 1 without grade `A`. The report calls this column *Curation grade*. |
| `read_depth_x` | numeric and greater than zero when supplied |

#### Evidence checks (online, against NCBI)

Each is a rule about whether the isolate can serve as ground truth at all:

| # | Check | Why it exists |
|---|---|---|
| 1 | Assembly status is **Complete Genome** — in both the Assembly summary and the Datasets v2 assembly level | A draft reference has fragmented plasmids, so it cannot define what "complete" means |
| 2 | Assembly **declares plasmid replicons** | An isolate with no plasmids cannot measure recall — only precision. Recall needs something to find |
| 3 | `sequencing_tech` names an explicit **long-read platform** (`nanopore`, `ont`, `pacbio`, `smrt`, `minion`, `promethion`, `sequel`, `revio`) | Ground truth must come from data that can close a plasmid. A short-read-only reference would make the benchmark circular |
| 4 | Declared `truth_technology` **matches that evidence** | Stops a row claiming `hybrid` when NCBI shows no long-read platform |
| 5 | Assembly BioSample **and** SRA BioSample both equal the row's `biosample` | The reference and the reads must be the *same isolate*. Without this you are scoring one strain's reads against another strain's genome |
| 6 | Row's `bioproject` appears in the assembly's BioProjects **and** equals the run's BioProject | Shared provenance, not a coincidental accession pairing |
| 7 | SRA platform is **ILLUMINA** | The benchmark measures plasmid recovery from routine short reads; that is the input under test |
| 8 | SRA layout is **PAIRED** | Paired-end is what the assembly stage consumes |
| 9 | Declared tier **matches the evidence-derived tier** | A curator cannot label a row `A` that the evidence only supports as `B` |

Any failure is a rejection, not a warning. `plasbench curate-cohort` applies the same
rules to a candidate table and writes `accepted.tsv` alongside a `rejected.tsv` that
records the reason for every exclusion — the curation audit trail a released cohort
needs.

#### Practical constraint: read volume

Admissibility is not the whole story. Assembly memory scales with read count, not genome
size, so a very deep run can exceed the RAM available: a ~250x *Salmonella* isolate needs
about 7.8 GB for SPAdes k-mer counting alone. When choosing among eligible isolates,
check `read_depth_x` against your assembly budget, or subsample deliberately and record
that you did — a documented depth is a defensible benchmark input; a silent OOM is not.

### Appendix B — Cohort criteria: what makes a *set* of sequences a cohort

Individually valid rows do not automatically make a usable benchmark cohort.

**1. Evidence tier.** Every row carries a curation-confidence grade, derived from the
evidence rather than asserted:

- **A** — all evidence checks passed **and** `source_study` names a reviewed publication
  or collection. Release-ready.
- **B** — all evidence checks passed, but `source_study` is empty or still a placeholder
  (matching `pending`, `needs_`, `unverified`, `unknown`, `tbd`, `candidate`). Complete,
  but not curator-approved.
- **C** — not yet verified online. Running `--online` always resolves a row to A or B.

**2. Independent studies.** Tool *recommendations* — as opposed to a leaderboard — require
leave-one-study-out validation, which needs at least **two** distinct `source_study`
groups. Each task is validated on its own tools, and a failed run counts as zero. A cohort drawn from a single study can still be benchmarked and ranked, but
PlasBench will withhold every operational recommendation with the reason
`independent-study validation unavailable`. This is deliberate: a ranking is a
measurement, a recommendation is advice, and advice needs evidence that it generalises
beyond one collection.

**3. Enough samples, and enough coverage of them.** `RECOMMENDATION_MIN_SAMPLES`
(default 5) and `RECOMMENDATION_MIN_COVERAGE` (default 0.80) gate whether a tool has
enough independent evidence in a stratum to be recommended within it. Strata below the
threshold are reported but marked ineligible.

**4. Deliberate diversity, because the metrics are stratified.** Leaderboards are broken
down by organism, Gram group, collection country, sample origin, truth technology,
plasmid size band, plasmid count band, read-depth band and AMR carriage. A cohort should
therefore spread across the axes you intend to draw conclusions about — and in
particular should include plasmid-carrying isolates deliberately, so recall is
measurable, and both Gram groups if Gram-positive performance matters to you. A stratum
of one isolate is a signal to investigate, not a result.

**5. Versioned and locked.** A released cohort ships as `cohorts/<name>.tsv` plus a
`<name>.lock.json` holding the retrieved NCBI evidence and the sheet's SHA-256. Anyone
can re-verify with:

```bash
plasbench validate-cohort --samples cohorts/public-v2.tsv --verify-lock cohorts/public-v2.lock.json
```

This makes a cohort citable: the panel, the evidence behind it, and the checksum that
ties them together all travel with the release. See `cohorts/README.md` and
`docs/COHORTS.md` for the curation workflow, and `docs/FINDING_DATA.md` for how to find
matched pairs in the first place.

## 4. Cohort studies — every manipulation, end to end

A *cohort* is the panel of isolates a benchmark is measured on. Everything about the
credibility of a leaderboard traces back to it: which isolates, on what evidence, spread
across which strata, and pinned so someone else can re-verify it. This section covers the
whole lifecycle — discover, screen, balance, validate, lock, run, stratify, extend — and
the manipulations available at each stage.

The rules a row and a set must satisfy are in
[Appendix A](#appendix-a--selection-criteria-what-makes-a-sequence-eligible) and
[Appendix B](#appendix-b--cohort-criteria-what-makes-a-set-of-sequences-a-cohort). This
section is the *how*.

---

### 4.1 Run a cohort that ships with PlasBench

The fastest honest start. Verify it against its lock, then run it by name:

```bash
plasbench validate-cohort --samples cohorts/public-v2.tsv \
                          --verify-lock cohorts/public-v2.lock.json
plasbench run --cohort public-v2
```

`--cohort NAME` is shorthand for `--samples cohorts/NAME.tsv`. Every cohort that ships (the table is checked against the sheets by `test/test_cohort_about.py`; `plasbench cohorts list` prints the same list):

| Cohort | Isolates | Lock | What it is for, and where it came from |
|---|---:|---|---|
| `public-v1` | 10 | yes | Frozen tier-A seed panel for reproducible headline results and citation: nine clinical *E. coli* and one *Salmonella*; reviewed studies |
| `public-v2` | 32 | yes | Extended working panel: the ten v1 rows plus 22 isolates from six organisms and five African countries (Egypt, Nigeria, South Africa, Tanzania, Kenya); 22 are tier B |
| `public-v3` | 98 | yes | Design cohort: public-v2 with truth provenance recorded from NCBI, plus long-read-first isolates found by a design rule (one per BioProject) |
| `public-v4` | 7227 | yes | The large validation panel: every genome of the contributed RefSeq/SRA pool that verified at NCBI; balanced order, so `--max-isolates N` is a fair miniature; tier B; mixed truth independence |
| `negative-controls-v1` | 136 | yes | Plasmid-free negative controls, for false-positive plasmid calls only (single-replicon RefSeq complete genomes) |
| `plaseval-ecoli53` | 53 | no | Replication of the PlasEval paper's *E. coli* binning comparison; not a headline panel (truth shares the benchmark's reads) |
| `pub-plsmd-novel` | 68 | yes | The plsMD paper's novel set (Lotfi et al. 2026); published recall ships |
| `pub-plsmd-filtered` | 63 | yes | The plsMD paper's filtered benchmark (63 of its 80 isolates resolve); published recall ships |
| `pub-mobsuite` | 95 | yes | The MOB-suite benchmark (Robertson and Nash 2018; 95 of its 133 genomes resolve) |
| `pub-teixeira2025` | 5 | yes | The few of Teixeira et al. 2025's 250 isolates that have a deposited complete assembly; the paper's calls ship for all 250 |
| `pub-teixeira2025-selfbuild` | 232 | no | Teixeira et al. isolates without a deposited assembly: PlasBench builds the truth from the reads; sensitivity analysis only |
| `pub-connor2025` | 487 | no | *Klebsiella pneumoniae* complex (Connor et al. 2025 preprint): one study, truth polished with the reads; descriptive comparison only |
| `publication-v1` | 168 | yes | The four publication cohorts together, each isolate once; never pool the studies into one leaderboard |
| `evaluation-study-v1` | 2000 | no | The external Evaluation Study, not run on this sheet: recent public-v4 isolates, none of them registered; mostly not independent truth ([about](docs/EVALUATION_STUDY_COHORT.md)) |
| `proposed-independent-v1` | 140 | no | Proposed, not yet run: public-v4 isolates with independent long-read-only truth from species with enough studies; the first real comparison |

The metagenomic sheets (`metagenomics-physical-mock-v1`, `metagenomics-real-v1` and its accession list, three schema examples) belong to the metagenomics track, and `accepted_accessions` is the accession ledger, not a cohort: it cannot be run. Supporting table: `proposed-independent-v1.sources`.
**Before you pick one, read its About card** (`plasbench cohorts info NAME`, or under the cohort picker in the window): where it came from, why and how its isolates were chosen, the evidence grade, whether the truth is independent of the reads, what it is not for, and its limits.

`--verify-lock` re-checks the sheet's SHA-256 and the stored NCBI evidence, so you are
re-verifying a published panel rather than trusting it. A mismatch is a hard failure.

**Know the cohort before you run it.** Every cohort that ships has an About card: why it exists, where it came from, how and by whom its isolates were chosen, the evidence grade, whether its truth is independent of the reads, what it is and is not for, and its limits. It is shown in the window under the cohort picker of **New benchmark** and on the **Cohorts** page, and on the command line:

```bash
plasbench cohorts list                  # every cohort: rows, kind, locked or not
plasbench cohorts info public-v4        # the About card first, then the counts and the README section
plasbench cohorts info public-v4 --json # the same as data (the card is under "about")
plasbench cohort-summary --cohort public-v4   # dates, organisms, countries, sources: for choosing isolates
```

The words are curated in `plasbench/cohort_notes.py`; every number is counted from the sheet and its lock when asked, so none can go stale. A test fails when a cohort sheet is added without a description, so a new cohort cannot ship without saying where it came from.

**Choose isolates by date, organism, place or source.** A large cohort rarely needs to run whole. See what it holds, then filter; the filters run before
`--independent-truth-only` and `--max-isolates`, and nothing is dropped silently:

```bash
plasbench cohort-summary --cohort public-v4        # oldest / latest of every date field, top organisms, regions, countries
plasbench run --cohort public-v4 --organism "Klebsiella pneumoniae" --date-from 2023 --max-isolates 40
plasbench run --cohort public-v4 --country Switzerland --date-from 2022 --date-to 2023 --source-category "Human clinical"
plasbench run --cohort public-v4 --organism "E. coli" --where "read_depth_x >= 50" --include-missing
plasbench coverage --rank family                  # which taxa have enough independent truth for a conclusion to apply
plasbench enrich-sheet --samples my_isolates.tsv   # your own sheet has no dates? fetch them from NCBI into a new sheet
```

Partial dates mean the whole year or month, isolates with a missing value are left out (and counted) unless you add `--include-missing`, and public-v4's
collection date, country and host come from its lock. Every option, the date rules and more recipes: [`docs/FILTERS.md`](docs/FILTERS.md).

---

### 4.2 Build a cohort of your own

Four commands, in the order you would normally use them.

#### Discover candidates from NCBI

```bash
plasbench discover-cohort \
    --organism "Klebsiella pneumoniae" \
    --organism "Escherichia coli" \
    --country Nigeria \
    --max-assemblies 200 \
    --out-dir candidates/
```

| Option | Effect |
|---|---|
| `--organism` | Scientific name; **repeat** for each taxon |
| `--country` | Require the deposited BioSample `geo_loc_name` to contain this string |
| `--max-assemblies` | Cap the NCBI search, so a broad query cannot run away |
| `--email`, `--api-key` | Sent to E-utilities; default to `NCBI_EMAIL`/`NCBI_API_KEY` |

Searches for complete assemblies with a matched paired-Illumina run. The output is
candidates, **not** a cohort — nothing is accepted yet.

#### Screen candidates strictly

```bash
plasbench curate-cohort --candidates candidates/accepted.tsv --out-dir curated/
```

Applies every rule in Appendix A and writes two files:

- `curated/accepted.tsv` — rows that passed, in cohort schema, tier already derived
- `curated/rejected.tsv` — every rejected row **with its reason**

The rejected table is the curation audit trail. Keep it: it is the evidence that a
released cohort was screened rather than assembled by hand.

#### Balance the shortlist

```bash
plasbench review-candidates --candidates curated/accepted.tsv --out-dir shortlist/ \
    --max-per-bioproject 3 \
    --max-per-organism 8
```

Caps how much of the panel any single BioProject or organism can occupy. Without this a
search returns whatever a few large depositors happened to submit, and a leaderboard then
measures those studies rather than the tools. It writes three files into `shortlist/`:

- `balanced_shortlist.pending_review.tsv` — the capped shortlist, for you to review
- `candidates.enriched.tsv` — every candidate with the metadata used to balance them
- `study_dependence.tsv` — how many candidates each BioProject contributed

This is an **additive, non-release** shortlist, not a finished cohort. Copy the rows you
want into `cohorts/my-cohort.tsv` yourself, then validate and lock it below.

#### Validate and lock

```bash
plasbench validate-cohort --samples cohorts/my-cohort.tsv --online \
                          --write-lock cohorts/my-cohort.lock.json
```

| Option | Effect |
|---|---|
| *(none)* | Schema only: columns, accession formats, allowed tier and technology values |
| `--online` | Also verify against NCBI: assembly level, plasmid replicons, long-read evidence, BioSample/BioProject linkage, Illumina, paired |
| `--write-lock` | Record the retrieved evidence plus the sheet's SHA-256 (requires `--online`) |
| `--verify-lock` | Re-check an existing lock; fails if the sheet changed |
| `--email`, `--api-key` | E-utilities contact and key |

> **Generate the lock on the platform you release from.** The lock pins the SHA-256 of the
> sheet's bytes. A sheet checked out with CRLF line endings hashes differently from the LF
> copy Git stores, so a lock written on Windows fails on Linux with *"sample-sheet checksum
> differs from verification lock"*. `.gitattributes` forces LF for `*.tsv` and `*.json`
> precisely to keep this stable.

#### Building your own truth, when a source has reads but no assembly

Some real cohort sources only ever deposit raw reads — a long-read (ONT/PacBio) run and a
paired-end Illumina run under one BioSample — without ever formally submitting a finished
assembly. `discover-cohort`/`curate-cohort` above can't help there: they both require an
existing Complete Genome assembly to check. For exactly this gap, PlasBench builds the
truth reference itself, via a hybrid (long+short read) Unicycler assembly, and three
scripts (not yet wired into `plasbench` itself — run them with `python3 python/...`) turn a
BioSample-only candidate table all the way into that truth:

```bash
# 1. Resolve BioSample -> assembly_accession/sra_run wherever an existing
#    assembly already exists; where none does, check for the raw material
#    instead (a long-read run + a paired Illumina run on the same BioSample).
python3 python/resolve_ncbi_accessions.py \
    --candidates my_biosample_candidates.tsv \
    --out-dir resolution/ --email you@example.org

# resolution/resolved.tsv            -- curate-cohort-ready (an assembly exists)
# resolution/self_build_candidates.tsv -- no assembly, but reads exist for both
# resolution/unresolved.tsv          -- neither; each row has a specific reason

# 2. Build a cohort sheet from resolution/self_build_candidates.tsv: keep
#    assembly_accession blank/NA, and add two columns --
#    truth_source=self_assembled_hybrid and long_read_sra_run=<the ONT/PacBio run>.
#    See config/accessions.tsv's own header comment for the full column list.

# 3. Run it like any other cohort. Stage 1 additionally fetches the long
#    reads; stage 2 builds truth.tsv itself instead of downloading one.
plasbench run --cohort my-self-built-cohort
```

Chromosome/plasmid labeling comes only from Unicycler's own reported topology (a circular
contig at or above `HYBRID_TRUTH_MIN_CHROMOSOME_LENGTH`, default 1.5 Mb, is chromosome;
every other circular contig is plasmid) — never a gene-content classifier, since several of
those (`mob_recon`, PlaScope, RFPlasmid, ...) are themselves benchmarked tools here. An
assembly that does not fully circularize is rejected outright, never accepted as a partial
truth. Because the truth comes from the isolate's own long reads, `validate_cohort.py`
refuses to let a `self_assembled_hybrid` row ever declare
`truth_independent_of_long_reads=yes` — these isolates automatically skip every long-read/
hybrid tool in [4.9](#49-long-read-and-hybrid-tools-and-the-circularity-constraint) and
contribute to the short-read leaderboard only. See
[`docs/COHORTS.md`](docs/COHORTS.md#truth_source--long_read_sra_run-optional-self-built-hybrid-truth)
and [`docs/METHODS.md`](docs/METHODS.md) for the full method and rationale, and
[`docs/FINDING_DATA.md`](docs/FINDING_DATA.md) for a real worked example (Teixeira et al.
2025's 250-isolate cohort) including one candidate-extraction script specific to that
paper's own supplementary table.

#### Simulated reads from a real reference, when you need to control the read-generating process

The opposite gap from the one above: `assembly_accession` is a REAL, independently-deposited
Complete Genome assembly (required, downloaded and used as truth unchanged, exactly like an
`ncbi_deposited` row) — but the reads are generated locally instead of downloaded from SRA,
via `python/simulate_reads.py` (InSilicoSeq for short reads, Badread for long reads). Useful
when you need a *specific, chosen* depth, seed, or error model rather than whatever a real
deposited run happens to have — e.g. a depth-degradation sweep, or an exactly reproducible
run.

```bash
# Add truth_source=simulated plus four columns to a cohort sheet whose
# assembly_accession is real: simulation_seed, simulation_short_depth_x,
# simulation_long_depth_x (all required), and optionally
# simulation_short_error_model / simulation_long_error_model. sra_run still
# needs a value, but it is reused as the local read-file prefix, not a real
# SRA accession -- see config/accessions.tsv's header comment.
plasbench install-tools simulate   # insilicoseq + badread
plasbench run --cohort my-simulated-cohort
```

Short-read depth is applied uniformly across every reference contig (chromosome and
plasmid(s) alike); Badread's read-length distribution is left at its own natural default,
never forced to a fixed length. The HTML report marks every simulated sample with a distinct
"simulated reads" badge (visually different from `self_assembled_hybrid`'s "self-built
truth" badge above — the situations are opposite) so a simulated isolate is never mistaken
for a real-world result. See
[`docs/COHORTS.md`](docs/COHORTS.md#truth_sourcesimulated-reads-generated-locally-from-a-real-reference)
for the full column reference.

---

### 4.3b Free disk space

Reads, trimmed reads and tool work folders are only needed to re-run something. Look, then clean (a dry run unless you add `--apply`):

```bash
plasbench disk-usage --study my-cohort                    # read-only: sizes per category and what each policy frees
plasbench clean --study my-cohort --policy reads          # dry run: shows the plan, deletes nothing
plasbench clean --study my-cohort --policy reads --apply  # asks you to type yes after the byte total
plasbench run --cohort my-cohort --cleanup reads          # clean after the whole run succeeds
```

Policies: `minimal` (download leftovers, tool output folders), `reads` (also raw and trimmed reads), `aggressive` (also assembler work folders and old logs). Predictions, scores, truth, contigs and the reference are never deleted, and only isolates with complete results are touched. See [docs/CLEANUP.md](docs/CLEANUP.md).

### 4.3 Run the study

```bash
plasbench run --cohort my-cohort                      # everything
plasbench run --cohort my-cohort --threads 8 --memory-gb 16
plasbench run 5 6 --cohort my-cohort                  # re-score and re-aggregate only
plasbench run --cohort my-cohort --write-script run.sh   # emit commands, run nothing
```

Manipulations worth knowing:

| Goal | How |
|---|---|
| Compare a different tool set | `--mob-recon on --platon on --plasmidspades off` |
| Change the assembler for everyone | `--assembler unicycler` (required for gplas2 modes) |
| Re-run one tool after upgrading it | `--force-rerun-tools` |
| Work offline from pre-staged reads | `--local-inputs` |
| Restrict scoring to one track only | `--analysis-track long_read` (or `hybrid`); not needed for a normal mixed run |
| Put outputs somewhere else | `--data-dir`, `--results-dir`, `--log-dir` |
| Use a Platon database elsewhere | `--platon-db "$PLASBENCH_DATA_DIR/db/platon/db"` |
| Run more samples at once | `--parallel-samples N` — each concurrent assembly needs its own memory budget |
| Run more tools at once | `--parallel-tools N` — cheaper to raise than parallel samples |
| Inspect before committing | `--write-script run.sh`, then read or edit it |

Stages are numbered `0`–`7`; pass the ones you want. Re-running is safe: completed work is
reused, and a sample that fails is recorded and skipped rather than aborting the cohort.

---

### 4.4 Read the study, including the strata

Beyond `benchmark.leaderboard.tsv`:

```
benchmark.stratified.tsv            per-stratum leaderboards
benchmark.paired_comparisons.tsv    Holm-corrected paired permutation tests
benchmark.recommendations.tsv       operational advice, or the reason it was withheld
benchmark.recommendation_validation.tsv   leave-one-study-out check
```

Stratification axes, all derived from the cohort sheet — which is why the optional columns
are worth filling in:

| Axis | Column |
|---|---|
| organism | `organism` |
| Gram group | `gram_group` |
| collection country | `collection_country` |
| sample origin | `sample_origin` |
| truth technology | `truth_technology` |
| plasmid size band | derived from the truth labels |
| plasmid count band | derived from the truth labels |
| read-depth band | `read_depth_x` |
| AMR carriage | derived from annotation |

A stratum below `RECOMMENDATION_MIN_SAMPLES` (default 5) is reported but marked
**ineligible** — a signal to investigate, not a finding.

Regenerate the leaderboard and HTML report from existing scores without re-running
anything:

```bash
plasbench report --results-dir results
```

---

### 4.5 Recommendations, and why they are usually withheld

```bash
plasbench select-candidates --scores results/scores.tsv \
                            --samples cohorts/my-cohort.tsv \
                            --results-dir results \
                            --out-prefix results/benchmark \
                            --tool-status results/tool_status.tsv \
                            --min-samples 5 \
                            --min-coverage 0.80 \
                            --analysis-track short_read
```

A ranking is a measurement; a recommendation is advice, and advice has to generalise.
PlasBench withholds one unless leave-one-study-out validation can run, which needs at
least **two independent `source_study` groups**. A single-study cohort still produces a
valid leaderboard, and `benchmark.recommendations.tsv` will say
`independent-study validation unavailable` rather than guessing.

`--min-samples` and `--min-coverage` loosen or tighten the evidence gate. Loosening them
for a small cohort is a choice you should be able to defend in a methods section.

**Three ways to recommend, compared on the same held-out studies.** `benchmark.recommender_arms.tsv` scores:

| Arm | Picks |
|---|---|
| Single best | The tool that does best across all training studies: the baseline. |
| Organism | The best tool for the isolate's species. |
| Feature-conditioned | The best tool among the five most similar training isolates, using only **truth-free** dataset characteristics (`benchmark.dataset_features.tsv`); a reference-derived column is refused. |

Each arm is reported with its regret, top-1 and near-optimal rates, improvement over the single best, the studies in
which it beat it, calibration, abstention and the regret when it does answer. A smarter arm counts as adding value
only if it beats the single best on average **and** in most of at least three studies; otherwise the single best (or no
recommendation) stands. The existing recommender outputs are unchanged; the table is in the report's
*Recommendations* evaluation detail.

---

### 4.6 Apply the study to a new isolate

```bash
# Which method does the benchmark support for this kind of sample?
plasbench select-unknown --sample-id new_isolate_01 \
                         --organism "Klebsiella pneumoniae" \
                         --gram-group Gram-negative \
                         --recommendations results/benchmark.recommendations.tsv \
                         --results-dir results

# Reconstruct with that one method -- not every benchmarked tool
plasbench reconstruct --sample new_isolate_01 --sra SRR12345678 \
                      --recommendations results/benchmark.recommendations.tsv
```

`reconstruct` is the operational endpoint: a surveillance laboratory wants one method,
chosen on evidence, not a bake-off on every sample. Override the choice with
`--tool mob_recon` when you need to.

---

### 4.7 Depth-sweep: how far can you cut sequencing?

```bash
plasbench depth-ladder --samples cohorts/my-cohort.tsv \
                       --data-dir data --out-dir depth/ \
                       --depths 20,40,60,80,120 --seed 42
plasbench run --samples depth/depth_ladder.samples.tsv --local-inputs
plasbench depth-report --scores results/scores.tsv \
                       --manifest depth/depth_ladder.manifest.tsv \
                       --out-prefix results/depth --metric plasmid_recall
```

Deterministic subsampling (fixed `--seed`) to each target depth, then the same benchmark
at every level. `--metric` chooses what the SVG plots — `plasmid_recall` is usually the
one that matters, since it answers "how deep must I sequence to recover whole plasmids?"
rather than "how deep to recover most plasmid bases?".

Aggregation knows subsamples of one isolate are correlated and does not treat them as
independent evidence.

---

### 4.8 Extending and releasing a cohort

Adding an isolate is one row plus re-validation:

```bash
# append the row, then:
plasbench validate-cohort --samples cohorts/my-cohort.tsv --online \
                          --write-lock cohorts/my-cohort.lock.json
plasbench run --cohort my-cohort        # only the new isolate is processed
```

Everything already computed is reused, so growing a cohort costs only the new isolates.

To release one, ship `cohorts/<name>.tsv` and `<name>.lock.json` together, and cite the
version used. Anyone can then re-verify the panel, the evidence behind it, and the
checksum tying them together with a single `--verify-lock`.

---


### 4.9 Long-read and hybrid tools, and the circularity constraint

Five tools reconstruct from **long reads**, optionally plus short reads, and
none is on by default: `flye_mob_recon` and `trycycler_mob_recon`
(long-read-only; two independent assembler paths, since assembler choice
materially affects plasmid completeness on ONT data), `plassembler` and
`hybracter_hybrid` (hybrid: long + short reads), and `hybracter_long`
(long-read-only, Hybracter's own assembler). All five need one thing the
short-read tools do not: a cohort where the long reads are not the reads the
truth came from.

**Install and run any combination:**

```bash
plasbench install-tools long-read      # flye_mob_recon
plasbench install-tools trycycler      # trycycler_mob_recon
plasbench install-tools plassembler; bash env/download_plassembler_db.sh   # plassembler
plasbench install-tools hybracter      # hybracter_long, hybracter_hybrid (reuses the Plassembler DB)

# Stage the long reads for each sample as data/<sample>/long_reads.fastq.gz
# (stage 1 already downloaded the short reads), then run any combination:
plasbench run --cohort my-cohort --plassembler on --hybracter-long on
```

That produces `results/benchmark.long_read.leaderboard.tsv` and/or
`.hybrid.leaderboard.tsv` (each tool's track comes from
`config/tool_capabilities.tsv`, never a flag you have to remember to pass).
Stage 7 is part of the default stage list, so one invocation scores every
enabled tool -- long-read, hybrid, and short-read -- in the same pass, and
aggregation writes one leaderboard per track and never mixes them, so a
long-read or hybrid tool is never ranked against a short-read-only one.
Nothing about `plasbench run --cohort public-v2` changes if you enable none
of these: the short-read benchmark is exactly what it was.

**The constraint.** PlasBench's truth labels come from a complete long-read or
hybrid assembly. Give one of these tools the same long reads that produced
that assembly and you are scoring it against its own input: it will look
near-perfect for reasons that say nothing about the tool. Short-read tools
have no such exposure, which is why this never came up for them.

So a sample is only eligible when the cohort says so explicitly:

```
sample_id  assembly_accession  sra_run  ...  truth_independent_of_long_reads
s1         GCF_...             SRR...   ...  yes
```

Anything else — column absent, value empty, `no` — is skipped and recorded as
`circular truth: truth_technology=<X> derives from the supplied long reads`.

Each tool has its own override variable
(`FLYE_MOB_RECON_ALLOW_CIRCULAR_TRUTH`, `PLASSEMBLER_ALLOW_CIRCULAR_TRUTH`,
`HYBRACTER_LONG_ALLOW_CIRCULAR_TRUTH`, `HYBRACTER_HYBRID_ALLOW_CIRCULAR_TRUTH`,
`TRYCYCLER_MOB_RECON_ALLOW_CIRCULAR_TRUTH`) that overrides this for every
sample and stamps each affected row in `tool_status.tsv`, so a compromised
result cannot later be mistaken for an independent one. Use it for
exploration, not for a published number.

Building an eligible cohort is a real piece of work, not a flag. See
[`docs/FINDING_DATA.md`](docs/FINDING_DATA.md) for concrete sourcing patterns
(orthogonal-technology truth, optical-mapping-confirmed assemblies, held-out
long reads, multi-run BioProjects) and [`docs/METHODS.md`](docs/METHODS.md)
for what each costs you in review.

Long-read plasmid recovery is at least as sensitive to read length and
quality (R9 vs R10 chemistry) as to depth. To measure that, use the
read-quality ladder in [4.10](#410-read-lengthquality-sweep-the-long-read-analog-of-the-depth-ladder)
below — the long-read analog of the depth sweep in
[4.7](#47-depth-sweep-how-far-can-you-cut-sequencing).

---

### 4.10 Read-length/quality sweep: the long-read analog of the depth ladder

On ONT data, plasmid recovery is at least as sensitive to **read length and
quality** (R9 vs R10 chemistry) as it is to depth. The depth ladder in
[4.7](#47-depth-sweep-how-far-can-you-cut-sequencing) cannot answer that: it
subsamples reads at random, which changes how many reads you have, not how good
they are. The read-quality ladder filters instead, with `filtlong`.

```bash
plasbench install-tools long-read      # brings flye + filtlong, if you have not already

plasbench read-quality-ladder --samples cohorts/my-cohort.tsv \
                              --data-dir data --out-dir read-quality/ \
                              --rungs 1000:8,5000:10,20000:15

plasbench run --samples read-quality/read_quality_ladder.samples.tsv \
              --data-dir read-quality/data --results-dir read-quality/results \
              --local-inputs --flye-mob-recon on

plasbench read-quality-report --scores read-quality/results/scores.tsv \
                              --manifest read-quality/read_quality_ladder.manifest.tsv \
                              --out-prefix read-quality/results/read_quality \
                              --metric plasmid_recall
```

**`--rungs` is a list of `MIN_LENGTH:MIN_MEAN_Q` pairs, one derived cohort per
rung.** They are *combined* cutoffs, not two independent axes — `5000:10` means
"reads at least 5 kb long **and** of mean quality at least 10". The default
`1000:8,5000:10,20000:15` is a rough "raw ONT / R9-typical / R10-typical"
progression. Pick your own rungs to match the chemistries you are deciding
between.

There is no `--seed` here, and that is not an omission: `filtlong` applies
absolute thresholds rather than sampling, so every rung is already
deterministic. That is the one real difference from the depth ladder, which
needs a seed because it samples.

**A strict rung can legitimately filter out everything.** Rather than hand you
a cohort that scores zero for a reason that has nothing to do with the tool,
the ladder stops with an error naming the sample and the rung that emptied it,
so you can loosen that rung or drop that sample. The floor is one surviving
read by default; to demand a realistic minimum, call the script directly, which
also exposes the `filtlong` binary path:

```bash
python3 python/make_read_quality_ladder.py --samples cohorts/my-cohort.tsv \
        --data-dir data --out-dir read-quality/ --rungs 5000:10,20000:15 \
        --min-retained-reads 500
```

This ladder is for the long-read and hybrid tools (`flye_mob_recon`,
`plassembler`, `hybracter_long`, `hybracter_hybrid`, `trycycler_mob_recon`) —
run it with those switched on, as above. Running it against the short-read
tools measures nothing, since they never read the long-read file the ladder
filters. Everything in [4.9](#49-long-read-and-hybrid-tools-and-the-circularity-constraint)
still applies: the derived cohort inherits its parent's
`truth_independent_of_long_reads`, so if the parent was ineligible every rung
is skipped too.

Like the depth ladder, aggregation knows the rungs of one isolate are
correlated and does not count them as independent evidence.

---

### 4.11 ML classifiers, and reading a precision–recall curve

Six machine-learning tools sit alongside the classical short-read ones, all
off by default and independently switchable:

| Tool | What it is | Input |
|---|---|---|
| `genomad` | Gene-based neural classifier | assembly contigs |
| `plasme` | Alignment + transformer hybrid | assembly contigs |
| `plasgraph2` | Graph neural network over assembly-graph nodes | assembly graph |
| `rfplasmid` | Random forest over marker genes, plasmid genes, and kmers (per species/genus model) | assembly contigs |
| `plasmidhunter` | Diamond+Prodigal gene-content Naive Bayes classifier (one species-agnostic model) | assembly contigs |
| `plasmer` | kmer-db/Prodigal/HMMER/BLAST/Infernal/Diamond/Kraken2 ensemble feeding a random forest | assembly contigs |

**geNomad and RFPlasmid install from bioconda; PlasmidHunter installs from PyPI
plus two bioconda dependencies; Plasmer installs from its own custom conda
channel; PLASMe and plASgraph2 install from neither** — the latter two are
git checkouts with their own environments, so `plasbench install-tools`
prints the exact commands instead of attempting an install that would fail:

```bash
plasbench install-tools genomad; bash env/download_genomad_db.sh
plasbench run --cohort my-cohort --genomad on

plasbench install-tools plasme          # prints the git clone + conda steps
bash env/download_plasme_db.sh          # ~12.4 GB
plasbench run --cohort my-cohort --plasme on

plasbench install-tools plasgraph2      # prints the git clone + pip steps
plasbench run --cohort my-cohort --plasgraph2 on \
              --plasgraph2-model-dir /path/to/plASgraph2/model/ESKAPEE_model

plasbench install-tools rfplasmid       # bioconda; also needs a one-time CheckM data setup, see INSTALL.md
plasbench run --cohort my-cohort --rfplasmid on

plasbench install-tools plasmidhunter   # own python 3.10 env (plasbench-plasmidhunter), wrapper in the main env
plasbench run --cohort my-cohort --plasmidhunter on

plasbench install-tools plasmer         # conda, from Plasmer's own custom channel; documents a ~32GB RAM minimum
# download Plasmer's database separately (Zenodo/Google Drive) and set PLASMER_DB to it
plasbench run --cohort my-cohort --plasmer on
```

All six are short-read-track tools, so they appear in
`benchmark.short_read.leaderboard.tsv` next to MOB-Recon and Platon and are
ranked on the same `mean_f1`. All six are contig **classifiers**, not
binners: they say "this contig is plasmid", never "these three contigs are one
plasmid". The report labels their bin diagnostics *not applicable* rather than
inventing a bin score — see [`adapters/REGISTRY.md`](adapters/REGISTRY.md).

**What is genuinely new: PR-AUC.** A classical tool gives one hard answer. An
ML tool scores *every* contig it looked at and then applies a threshold, so it
has a whole curve of possible answers, and the single F1 you see is just the
one point its default threshold happens to land on. Where a tool exposes those
per-contig probabilities, PlasBench sweeps every one of them as a threshold and
reports the area under the resulting precision–recall curve:

```bash
cut -f1,2,3,4,5 results/scores.tsv | head    # per sample+tool, now incl. pr_auc
grep pr_auc results/benchmark.leaderboard.tsv
```

- `mean_pr_auc` and `n_pr_scored` appear in the leaderboard, and the HTML report
  draws the curve itself on each per-sample view.
- Tools without probabilities show **`not probability-scored`**, not a zero.
  Nothing is penalised for being a hard-call tool.
- **Ranking is still `mean_f1`.** PR-AUC is a supplementary column, because it
  only exists for some tools and comparing it against tools that have none
  would not be a like-for-like ranking.

Read it as *"how good could this tool be if I tuned its threshold?"* against
F1's *"how good is it out of the box?"*. A tool with mediocre F1 but high PR-AUC
is one whose default threshold is wrong for your data, not one that cannot find
your plasmids — and that is an actionable difference.

The mechanism is an adapter contract, documented in
[`adapters/SCORES.md`](adapters/SCORES.md): an adapter may additionally write
`pred_<tool>.candidates.fasta` (every contig the tool scored, not just the ones
it called plasmid) and `pred_<tool>.scores.tsv` (`record_id`, `probability`).
When both exist, the curve is computed; when they do not, the tool is scored
exactly as before. `pred_<tool>.plasmid.fasta` keeps its meaning — the tool's
actual hard call — so adding a curve never moves the F1 that was already
there.

---

## 5. Running PlasBench on your own FASTQ files

Everything so far downloads isolates from NCBI. This section is for benchmarking
**your own sequencing data**. Every command is complete; copy it as written.

### 5.0a The quickest route: point PlasBench at your folders

You do not have to know the file layout in advance. Say where your reads and reference genomes are; PlasBench finds each isolate, places the files, and tests that it can read and use them **before** a run spends hours. The full guide, with one section per message you may see, is [docs/INPUT_GUIDE.md](docs/INPUT_GUIDE.md). In the window: **plasbench ui**, then **Your own isolates**.

```bash
# 1. (optional) a sheet to fill in by hand, with the rules written at the top: local | cohort | truth
plasbench intake template local --out config/local.tsv

# 2. find isolates in your folder(s): reads, references, labels. Changes nothing.
plasbench intake scan /path/to/your/folder

# 3. place them where a run expects them and write the sample sheet
plasbench intake stage /path/to/your/folder

# 4. the quick test: opens every file the way a run will; add --fix to repair what can be repaired
plasbench intake check --fix
```

What it does for you: pairs read files by name (`_1/_2`, `_R1/_R2`, Illumina `_S1_L001_R1_001`, several lanes joined into one isolate); matches each reference FASTA to its isolate by name or folder and **says how sure it is**, refusing to guess when two isolates could own one file; reads the organism from the FASTA header (as a guess to confirm); compresses uncompressed reads; drafts the truth table from the FASTA headers.

What it will not do: decide which sequences are plasmids. That is the ground truth every score is judged against, so anything a header does not state is left as `REVIEW` for you (the window has a **Label sequences** table for it), and a run will not start while any `REVIEW` remains. It never changes your original files.

The quick test checks that the reads open and are paired, the reference is a complete DNA genome with unique names, the truth table matches the reference, and, because no file name can show this, **that the reads actually come from the reference's isolate** (21-letter words from a sample of the reads are looked up in the reference: 80% or more is a pass, 30-80% a warning, less a failure). Every failure names the file, says what to do in plain steps and links to its section of the guide; `--fix` repairs what has one right answer (a `.gz` that is plain text, differently named read files, a missing or untidy truth table, the template's example row).

### 5.0 Prepare inputs before running: choose one route

Do not start with `plasbench run` until you know which input route describes
your study. PlasBench does **not** accept FASTQ paths directly on the `run`
command. This is intentional: a benchmark needs a durable sample sheet and a
per-sample folder so that inputs, truth, tool outputs, checksums, and the final
report all remain connected. `--reads-1` and `--reads-2` belong to
`plasbench init-local`, which stages files; `plasbench run --samples ...` then
uses the staged files.

| Your starting material | Use this route | What you prepare | What PlasBench does |
|---|---|---|---|
| A complete NCBI genome plus matched Illumina SRA run | [Curated NCBI benchmark](#route-a-curated-ncbi-benchmark) | A full cohort TSV with accessions and metadata | Downloads reads/reference, builds truth labels, assembles, runs tools, scores, and reports |
| Your paired Illumina FASTQs plus a complete assembly of the same isolate | [Local truth-set benchmark](#end-to-end-local-input-example-stage-validate-run-and-open-the-report) | R1, R2, complete reference FASTA, and reviewed truth labels | Uses only your local files; no NCBI download |
| Your paired Illumina FASTQs plus ONT/PacBio reads, but no deposited complete assembly | [Self-built hybrid truth benchmark](#route-c-self-built-hybrid-truth-benchmark) | R1, R2, long-read FASTQ, and a carefully reviewed cohort row | Builds a strict Unicycler hybrid truth; only short-read tools are eligible for that sample |
| A complete reference where you want controlled synthetic read conditions | [Simulated benchmark](#route-d-simulated-benchmark) | Curated NCBI reference accession and simulation settings | Downloads the reference, simulates paired short and long reads, and records seed/profile provenance |
| A new isolate without a known complete reference | [Operational reconstruction](#route-e-operational-reconstruction) | Paired reads only, or an SRA run | Reconstructs candidates but does not claim benchmark scores or a verified "best" sequence |

**Keep these routes separate.** A real cohort, synthetic cohort, self-built
truth cohort, and operational sample answer different scientific questions.
They must use separate sample sheets and result directories. PlasBench keeps
short-read, long-read, and hybrid leaderboards separate; you should also avoid
combining synthetic and real outcomes into one published conclusion.

#### Input-preparation checklist for every laboratory sample

1. Give the isolate a stable `sample_id`: letters, digits, `.`, `_`, and `-`
   only. Do not use spaces, `/`, `:`, or a changing patient/sample description.
2. Confirm that R1 and R2 originate from the **same paired-end library** and
   same isolate. Do not pair files merely because their filenames are similar.
3. Keep original FASTQs read-only in your laboratory archive. Let
   `init-local --link hardlink` or `--link symlink` avoid needless duplicate
   copies where your filesystem supports it.
4. Ensure reads are paired, non-empty, and gzip-compressed. PlasBench rejects
   single-end inputs and a plain-text file renamed with `.gz`.
5. For a scored benchmark, confirm that the reference FASTA comes from the
   **same biological isolate** as the reads. A reference from a related strain
   is not valid truth.
6. Review every reference sequence as `PLASMID` or `CHROMOSOME`. Never infer
   molecule type from sequence length. If you have NCBI's
   `sequence_report.jsonl`, retain it with the reference.
7. For a long-read/hybrid reconstruction comparison, document whether the
   long reads are independent of the reads used to create truth. If they are
   the same, PlasBench correctly skips long-read/hybrid tool scoring rather
   than producing a circular result.
8. Use a new results directory for each scientific run. Reusing the same
   directory is appropriate only when resuming the same sample sheet and
   settings.

#### Required on-disk layout

The local directory name is always the `sample_id`. The read prefix is the
value in the `sra_run` column for local rows. The following is the complete
layout for a scored local short-read benchmark:

```text
data/
  isolate_001/
    isolate_001_1.fastq.gz      # paired forward reads
    isolate_001_2.fastq.gz      # paired reverse reads
    reference.fna               # complete same-isolate reference
    truth.tsv                   # reviewed PLASMID/CHROMOSOME labels
    sequence_report.jsonl       # optional preferred NCBI source for labels
config/
  local.tsv                     # one row per isolate
```

For a self-built hybrid truth sample, add
`data/<sample_id>/long_reads.fastq.gz`. For a simulated sample, do **not** put
ad hoc reads in the directory: PlasBench creates the short and long FASTQs from
the declared reference and records `simulation_provenance.json`. For an
operational sample, omit `reference.fna` and `truth.tsv`; that sample cannot
produce an F1 score, plasmid recall, or an evidence-backed selection claim.

#### Route A: Curated NCBI benchmark

Use this when NCBI already has both a complete/hybrid assembly and a matched
paired-end Illumina run for the same isolate. Start by copying the full header
from `config/accessions.tsv` into a new study sheet. The following is an
**illustrative row shape only**: replace every accession and curator field with
verified values before running it.

```tsv
sample_id	assembly_accession	sra_run	organism	truth_technology	truth_quality_tier	biosample	bioproject	sample_origin	read_depth_x	source_study	gram_group	collection_country
isolate_001	GCF_012345678.1	SRR012345678	Escherichia coli	hybrid	C	SAMN01234567	PRJNA012345	clinical	80	pending_review	Gram-negative	Nigeria
```

Preparation and run:

```bash
# 1. Save your completed rows as cohorts/my_cohort.tsv.
# 2. Verify the accession pairing online, then lock the reviewed evidence.
plasbench validate-cohort --samples cohorts/my_cohort.tsv --online \
  --write-lock cohorts/my_cohort.lock.json

# 3. Download, benchmark, and write a separate report directory.
plasbench run --samples cohorts/my_cohort.tsv \
  --results-dir results/my_cohort \
  --threads 8 --memory-gb 24 --open-report
```

The `assembly_accession` supplies the reference/truth source and `sra_run`
supplies the paired short reads. Do not run the illustrative accessions above:
they only demonstrate the columns. A failed online validation is a data-curation
task, not a reason to weaken the cohort requirements.

#### Route C: Self-built hybrid truth benchmark

Use this only when the same BioSample has paired Illumina reads and ONT/PacBio
reads but **no deposited complete assembly**. The row still needs the full
curated schema; these are the extra fields that change the workflow:

```tsv
sample_id	assembly_accession	sra_run	organism	truth_technology	truth_quality_tier	biosample	bioproject	truth_source	long_read_sra_run
isolate_002	NA	SRR_SHORT_READS	Klebsiella pneumoniae	hybrid	C	SAMN_REAL_SAMPLE	PRJNA_REAL_STUDY	self_assembled_hybrid	SRR_LONG_READS
```

Prepare and run it as follows:

```bash
# Put the completed full-schema row in cohorts/self_build.tsv, then verify it.
plasbench validate-cohort --samples cohorts/self_build.tsv --online \
  --write-lock cohorts/self_build.lock.json

# Stage 1 fetches both short and long reads. Stage 2 runs Unicycler and accepts
# truth only when its strict circular-contig checks pass.
plasbench run --samples cohorts/self_build.tsv \
  --results-dir results/self_build \
  --threads 8 --memory-gb 24 --open-report
```

PlasBench writes `data/isolate_002/reference.fna`, `truth.tsv`, and
`truth_provenance.json` only after a strict hybrid assembly succeeds. Because
the long reads created this truth, long-read and hybrid reconstruction tools are
automatically excluded for this sample; its valid contribution is to the
short-read track.

#### Route D: Simulated benchmark

Use this to control depth, error profile, and random seed while preserving an
exact real complete reference as truth. Create a **separate** full-schema TSV;
the added simulation fields are shown below. The accession and metadata values
are examples, not a runnable cohort:

```tsv
sample_id	assembly_accession	sra_run	organism	truth_technology	truth_quality_tier	biosample	bioproject	truth_source	simulation_seed	simulation_short_depth_x	simulation_long_depth_x	simulation_short_error_model	simulation_long_error_model
synthetic_001	GCF_012345678.1	synthetic_001	Escherichia coli	hybrid	C	SAMN01234567	PRJNA012345	simulated	42	80	40	novaseq	nanopore2020
```

```bash
# Install InSilicoSeq and Badread once, then validate and run the separate track.
plasbench install-tools simulate
plasbench validate-cohort --samples cohorts/synthetic.tsv --online \
  --write-lock cohorts/synthetic.lock.json
plasbench run --samples cohorts/synthetic.tsv \
  --results-dir results/synthetic \
  --threads 8 --memory-gb 24 --open-report
```

Stage 1 downloads `assembly_accession`, creates the paired short reads and long
reads, and writes `simulation_provenance.json`. Do not add a real SRA accession
to `sra_run` for this route: it is a safe local read-prefix label such as
`synthetic_001`, not a download instruction.

#### Route E: Operational reconstruction

Use this only when no complete truth reference exists and your purpose is to
recover candidates for follow-up, not to benchmark a method. For a public SRA
run, the focused operational command is:

```bash
plasbench reconstruct \
  --sample new_isolate_001 \
  --sra SRR012345678 \
  --organism "Escherichia coli" \
  --gram-group Gram-negative \
  --results-dir results/new_isolate_001
```

The command downloads that run, consults benchmark recommendations when they
are available, and writes candidates plus a cautionary selection report. It
does not create F1, recall, a validated structural claim, or a statement that a
candidate is biologically complete. See [Section 5.9](#59-operational-mode-reconstruct-without-scoring)
for the local operational-sheet alternative and the evidence limits.

#### Sample-sheet fields: use the smallest valid sheet for the route

A local truth-set sheet may use the three columns below. The third field is a
local filename prefix, not an SRA accession:

```tsv
sample_id	assembly_accession	sra_run
isolate_001	LOCAL	isolate_001
```

A curated or self-built cohort must instead use the full schema in
[`config/accessions.tsv`](config/accessions.tsv), including `organism`, truth
metadata, `biosample`, and `bioproject`. Important extended fields are:

| Field | When required | Meaning |
|---|---|---|
| `truth_source` | Optional; defaults to `ncbi_deposited` | Use `self_assembled_hybrid` only when there is no deposited complete assembly; use `simulated` only for controlled synthetic reads from a real complete reference |
| `long_read_sra_run` | `self_assembled_hybrid` only | Matched ONT/PacBio run used together with the short reads to build truth |
| `truth_independent_of_long_reads` | Long-read/hybrid tool eligibility | Set `yes` only when the tool's long reads did not create the truth reference |
| `simulation_seed` | `simulated` only | Integer seed; it makes generated reads reproducible |
| `simulation_short_depth_x` and `simulation_long_depth_x` | `simulated` only | Requested coverage for InSilicoSeq and Badread |
| `simulation_short_error_model` and `simulation_long_error_model` | Optional for `simulated` | Override the configured simulator profiles when scientifically justified |

Validate a curated sheet before downloading anything:

```bash
plasbench validate-cohort --samples cohorts/my_cohort.tsv --online \
  --write-lock cohorts/my_cohort.lock.json
```

This checks accession identity, complete-reference evidence, BioSample and
BioProject consistency, and paired Illumina evidence. It does not make a weak
or mismatched biological pairing valid; review source-study metadata before
adding it to a release cohort.

#### How prepared inputs enter the pipeline command

The input route is carried by the TSV supplied to `--samples`; the files are
then found in `--data-dir/<sample_id>/`. This keeps one auditable declaration
of every isolate rather than a long command containing individual FASTQ paths.

| Prepared input | End-to-end command shape | Where PlasBench gets the files |
|---|---|---|
| Curated deposited cohort | `plasbench run --samples cohorts/my_cohort.tsv --results-dir results/my_cohort` | Downloads `assembly_accession` and `sra_run` after validation |
| Locally staged truth-set | `plasbench run --samples config/local.tsv --local-inputs --data-dir "$PB/data"` | Uses `data/<sample_id>/` only; it never contacts NCBI |
| Self-built hybrid truth cohort | `plasbench run --samples cohorts/self_build.tsv --results-dir results/self_build` | Downloads `sra_run` plus `long_read_sra_run`, then creates `reference.fna` and `truth.tsv` in stage 2 |
| Synthetic cohort | `plasbench run --samples cohorts/synthetic.tsv --results-dir results/synthetic` | Downloads the declared real reference, then creates reads from the simulation fields |

For example, these are complete minimal commands once the named TSV files have
already been prepared and validated:

```bash
# A real NCBI-backed study.
plasbench run --samples cohorts/my_cohort.tsv \
  --threads 8 --memory-gb 24 \
  --results-dir results/my_cohort \
  --open-report

# A controlled synthetic study. Install simulators once before the first run.
plasbench install-tools simulate
plasbench run --samples cohorts/synthetic.tsv \
  --threads 8 --memory-gb 24 \
  --results-dir results/synthetic \
  --open-report
```

Do not add a synthetic row to a real-cohort TSV merely because its reference is
real. Its reads and error model are generated, so it needs its own cohort name,
result directory, interpretation, and release metadata.

#### End-to-end local input example: stage, validate, run, and open the report

This example is the normal route for a laboratory isolate with paired Illumina
FASTQs and an independently produced complete reference assembly. Replace only
the three paths on the `init-local` command. The complete reference must belong
to `isolate_001`, not a reference strain or another patient isolate.

```bash
# 1. Enter your PlasBench checkout or extracted release directory.
export PB="/path/to/your/extracted-or-cloned-plasbench"
cd "$PB"
conda activate plasbench

# 2. Confirm software and databases before starting a long run.
plasbench check --yes

# 3. Stage the inputs. --link hardlink avoids copying large FASTQs when the
#    source and PlasBench data directory are on the same filesystem.
plasbench init-local \
  --sample isolate_001 \
  --reads-1 /lab/incoming/isolate_001_R1.fastq.gz \
  --reads-2 /lab/incoming/isolate_001_R2.fastq.gz \
  --reference /lab/assemblies/isolate_001_complete.fasta \
  --samples config/local.tsv \
  --data-dir "$PB/data" \
  --link hardlink

# 4. Inspect and correct every REVIEW row before continuing. This is the
#    ground truth used for all scores.
cat "$PB/data/isolate_001/truth.tsv"

# Edit only if init-local reported REVIEW values:
nano "$PB/data/isolate_001/truth.tsv"

# 5. Run the pipeline. The --samples file is how the staged FASTQs enter the
#    pipeline; --local-inputs guarantees that no NCBI/SRA download is attempted.
REQUIRE_CURATED_METADATA=0 plasbench run \
  --samples config/local.tsv \
  --data-dir "$PB/data" \
  --results-dir "$PB/results/isolate_001_benchmark" \
  --log-dir "$PB/logs/isolate_001_benchmark" \
  --local-inputs \
  --threads 4 \
  --memory-gb 12 \
  --mob-recon on \
  --platon on \
  --plasmidspades on \
  --open-report
```

The final command runs stages 0-6 by default. It validates the exact FASTQ,
reference, and truth-table paths before computing; reuses completed work if the
same run is resumed; prints the report file path; and opens
`$PB/results/isolate_001_benchmark/benchmark.report.html` in your browser.
The benchmarked reconstructed plasmid FASTAs remain under the selected results
directory, including the per-sample `selected_candidate/` folder when truth-set
selection is available.

### 5.1 Two modes — pick one first

**Benchmarking** scores tools, so it needs a known answer. FASTQ alone is not
enough: PlasBench has to be told which sequences really are plasmids, or there is
nothing to be right or wrong about. Per isolate you supply **four** files.

**Operational reconstruction** just recovers plasmids from a new isolate and
scores nothing. That needs only the two FASTQ files — see
[§5.9](#59-operational-mode-reconstruct-without-scoring).

| File | What it is |
|---|---|
| `<prefix>_1.fastq.gz` | your forward reads |
| `<prefix>_2.fastq.gz` | your reverse reads |
| `reference.fna` | the **complete** assembly of that same isolate — the ground truth |
| `truth.tsv` | which sequences in it are plasmid and which are chromosome |

Reads must be **paired and gzipped**. Single-end input is rejected. `<prefix>` is
any name you choose.

---

### 5.2 The easy way: `plasbench init-local`

One command puts the files where they belong, writes the truth table, and adds
the sample-sheet row:

```bash
conda activate plasbench
cd "$PB"

plasbench init-local \
    --sample my_isolate \
    --reads-1 /path/to/your_R1.fastq.gz \
    --reads-2 /path/to/your_R2.fastq.gz \
    --reference /path/to/your_assembly.fasta
```

It prints what it did:

```
reads      -> data/my_isolate/my_isolate_1.fastq.gz , my_isolate_2.fastq.gz
reference  -> data/my_isolate/reference.fna
truth      -> data/my_isolate/truth.tsv (3 sequence(s), 1 needing review)
created config/local.tsv with one row
```

**Molecule types are filled in from your FASTA headers where they say so.** A
header reading `... chromosome, complete genome` becomes `CHROMOSOME`; one reading
`... plasmid pABC, complete sequence` becomes `PLASMID`. Anything else is written
as `REVIEW` and you are told:

```
ACTION REQUIRED: 1 sequence(s) in data/my_isolate/truth.tsv say REVIEW.
Their FASTA headers did not state whether they are plasmid or chromosome, and
PlasBench will not guess -- that is the ground truth every score depends on.
```

That refusal is deliberate. Guessing from length would be easy and wrong: small
chromosomal contigs and large plasmids overlap, and a wrong label does not cause
an error, it silently changes every number in the leaderboard.

Open the file and replace each `REVIEW`:

```bash
nano data/my_isolate/truth.tsv
```

Useful options:

| Option | Use |
|---|---|
| `--prefix NAME` | Read filename prefix (default: the sample id) |
| `--link symlink` | Link instead of copying — no second copy of large FASTQ files |
| `--sequence-report FILE` | Supply NCBI's `sequence_report.jsonl` and no truth table is written by hand at all |
| `--samples PATH` | Sheet to create or append to (default `config/local.tsv`) |
| `--data-dir PATH` | Where sample directories live (default `data`) |
| `--force` | Overwrite an existing `truth.tsv` |

Run it once per isolate; rows accumulate in the same sheet.

---

### 5.3 Or do it by hand

**Make the folders.** `my_isolate` becomes a directory name, so use letters,
digits, dot, dash, underscore only:

```bash
cd "$PB"
mkdir -p data/my_isolate config
```

**Copy the files in.** The `_1`/`_2` suffixes and the name `reference.fna` are
required exactly as written:

```bash
cp /path/to/your_R1.fastq.gz    data/my_isolate/myreads_1.fastq.gz
cp /path/to/your_R2.fastq.gz    data/my_isolate/myreads_2.fastq.gz
cp /path/to/your_assembly.fasta data/my_isolate/reference.fna
```

**List your sequence names:**

```bash
grep '^>' data/my_isolate/reference.fna
```

**Write the truth table** using exactly those names:

```bash
cat > data/my_isolate/truth.tsv <<'EOF'
sequence_id	molecule_type	length
chr1	CHROMOSOME	5012345
pA	PLASMID	91234
EOF
```

Three **tab**-separated columns. `sequence_id` is the first word of the FASTA
header, without `>`, and is case-sensitive. Only `PLASMID` and `CHROMOSOME` are
recognised.

If your assembly came from NCBI, drop its `sequence_report.jsonl` into the sample
directory instead and skip this step entirely — PlasBench builds the table itself.

**Write the sample sheet:**

```bash
cat > config/local.tsv <<'EOF'
sample_id	assembly_accession	sra_run
my_isolate	LOCAL	myreads
EOF
```

`sample_id` is your folder name. `assembly_accession` can be anything non-empty
(`LOCAL`) because nothing is downloaded. `sra_run` is your read prefix **without**
`_1.fastq.gz`.

---

### 5.4 Everything is checked before the run starts

`plasbench run --local-inputs` validates all of it up front and stops if anything
is wrong — nothing is downloaded, assembled or scored until the inputs are sound.
It checks, per isolate:

- both read files exist, are non-empty, and are **really** gzipped (a `.gz` name
  is not proof), and are not the same file twice
- `reference.fna` exists, is non-empty, has FASTA records, and has no duplicate
  sequence ids
- a truth table or `sequence_report.jsonl` exists
- every truth id exists in the reference, every reference sequence appears in the
  truth table, molecule types are `PLASMID` or `CHROMOSOME`, and no `REVIEW`
  placeholder remains

Failures name the file, say what is wrong, and give the command that fixes it:

```
LOCAL INPUTS NOT USABLE -- 2 problem(s) found before anything was run:

  - [my_isolate] myreads_1.fastq.gz is not gzipped, despite the .gz name.
      Compress it:  gzip -c myreads_1.fastq.gz > myreads_1.fastq.gz.tmp && mv ...
  - [my_isolate] no truth.tsv and no sequence_report.jsonl
      PlasBench needs to know which of these sequences are plasmids:
        NZ_CP01.1
        NZ_CP02.1
      Generate a template you then edit:
      plasbench init-local --sample my_isolate ... --force
```

### 5.5 Checking by hand, before you run

Every mistake in a truth table is silent. A mistyped id becomes a plasmid no tool
recovered; an omitted sequence lets chromosomal contamination go uncounted; an
unrecognised label is scored as chromosome. None of them raise an error on their
own — they just change the result.

Check it in a second:

```bash
python3 python/validate_truth_table.py \
    --truth data/my_isolate/truth.tsv \
    --reference data/my_isolate/reference.fna \
    --check-lengths
```

```
truth table verified: 3 sequence(s), 2 plasmid, 1 chromosome
```

`plasbench run` performs this check itself in stage 2 and refuses to continue if
it fails, so a bad table costs you seconds rather than a night of compute.

---

### 5.6 Run it

```bash
conda activate plasbench
cd "$PB"

REQUIRE_CURATED_METADATA=0 plasbench run \
    --samples config/local.tsv \
    --local-inputs \
    --threads 4 \
    --memory-gb 7
```

**`REQUIRE_CURATED_METADATA=0` is not optional.** By default a sheet must carry
eight columns including `biosample` and `bioproject`, which you will not have for
an in-house isolate. Without it you get `uncurated sample-sheet row 2` and nothing
runs.

**`--local-inputs` means never contact NCBI.** A missing file becomes an error
naming the exact path, instead of an attempted download.

Set `--memory-gb` to a little under your available RAM, and `--threads` to your
core count.

---

### 5.7 Results

```bash
cat results/benchmark.leaderboard.md
cut -f1,2,3 results/tool_status.tsv
```

Check that stage 2 reported `(0 unresolved)` for each isolate. A non-zero count
means a reference sequence could not be labelled and was written as `REVIEW`, which stops
the run until you decide.

---

### 5.8 More isolates

Once per isolate:

```bash
plasbench init-local --sample isolate_two \
    --reads-1 /path/to/two_R1.fastq.gz \
    --reads-2 /path/to/two_R2.fastq.gz \
    --reference /path/to/two_assembly.fasta
```

Or by hand — one directory and one sheet row each:

```
data/isolate_two/reads2_1.fastq.gz
data/isolate_two/reads2_2.fastq.gz
data/isolate_two/reference.fna
data/isolate_two/truth.tsv
```

```
isolate_two	LOCAL	reads2
```

A leaderboard over few isolates has wide confidence intervals. Read
[§3, step 11](#step-11--look-at-the-results) on interpreting them before drawing
conclusions from two or three samples.

---

### 5.9 Operational mode: reconstruct without scoring

To recover plasmids from a new isolate with no ground truth, set
`assembly_accession` to `NA` (an empty field also works). The pipeline skips the reference and truth entirely
and you supply only the two FASTQ files:

```
sample_id	assembly_accession	sra_run
new_isolate	NA	newreads
```

`plasbench intake stage` writes such a row for you when it finds reads with no reference.

Such a row can sit in a benchmark sheet: its tools run, but it is not scored and
does not count towards the leaderboard, recommendations, cost figures or
recommendation coverage.

Better still, use the dedicated command, which runs only the method your own
benchmark selected rather than every tool:

```bash
plasbench reconstruct --sample new_isolate --sra SRR12345678
```

---

### 5.10 Mixing your isolates with a public cohort

Keep them in separate sheets and run them separately. A cohort sheet carries
curation metadata and a verification lock; a local sheet does not, and
`REQUIRE_CURATED_METADATA=0` would switch that checking off for the public rows
too. Two runs into two `--results-dir` directories keeps both honest.

---

### 5.10a Where each run is kept: study folders

Every benchmark is a **study** with its own folder, so one cohort's results never mix with another's:

```
$PB/studies/<study>/
    study.json   the sample sheet (with its checksum), the cohort, and every command run in this study
    results/     predictions, scores, leaderboard and benchmark.report.html
    logs/        tool and mapping logs
    tmp/         scratch space
```

`plasbench run --cohort cohort1` keeps everything in `studies/cohort1/`; `--samples my_isolates.tsv` in
`studies/my_isolates/`. Name it yourself with `--study NAME`, and rebuild one study's report with
`plasbench report --study NAME`. `--results-dir DIR` still writes exactly where you say instead. Downloads, tool
environments and databases are shared between studies, so a second study of the same isolates downloads nothing
again.

The folder that holds the studies is the **workspace**: `$PB/studies` by default. Put it on a larger or external
disk from the window's **Workspace & studies** page, or set `PLASBENCH_WORKSPACE=/path/to/folder` in
`config/local.env`.

---

### 5.11 Add your own tool and benchmark it

You can benchmark any plasmid reconstruction or classification tool, your own or someone else's, beside the
built-in ones without changing PlasBench's code. You describe the tool in one small text file, a **manifest**.
PlasBench then installs it, runs it on every sample, converts its output, and scores, ranks and reports it exactly
like a built-in tool. The full reference is [docs/ADDING_TOOLS.md](docs/ADDING_TOOLS.md); this section walks
through the setup.

**What you need:** a working PlasBench (Steps 1–9 above), and the tool's command line, or a folder of outputs you
already produced from the same assemblies.

**One tool, several tasks; where it comes from; what it writes.** `task = classification, binning_reconstruction` declares a tool that
does several tasks: the command runs once per sample, each task becomes its own leaderboard row (`My tool (classification)`,
`My tool (binning)`), and a task the tool's output cannot honestly produce is a validation error that says what to add (bins give
classification; labels give binning only as one flagged bin per plasmid contig; a plasmid FASTA gives sequence reassembly only).
`[install] method = url` downloads an **https** URL (archive, git repository or file; pin it with `sha256`) into `src/`, and
`method = local` copies, or links, a tool already on your computer; `{src}` in the command is that folder. `format = auto` recognises
the files the tool wrote by their content, and `format = contig_bins, contig_labels` declares several. Details, the derivation
table and the safety rules for URLs: [docs/ADDING_TOOLS.md](docs/ADDING_TOOLS.md).

**Prefer a form?** `plasbench ui` → **Add your own tool** fills in the same manifest from a form, checks it as you
type, and saves and installs it ([The PlasBench window](#the-plasbench-window-no-command-line)). The steps below
are the same either way.

#### Step 1 — Create the manifest

```bash
plasbench tools new my_binner
```

This writes a commented template to `~/.plasbench/tools/my_binner/plasbench-tool.ini`. The name must be lower-case
letters, digits and `_`, and cannot be a built-in tool's name. Any scripts the tool needs can sit in the same folder.

#### Step 2 — Fill it in

A manifest has five sections. Here is a complete one for a graph-based binning tool that writes a table of
contigs and their plasmid bins:

```ini
[tool]
name = my_binner
display_name = My Binner                 # what the report calls it
task = reconstruction                    # reconstruction = groups contigs into plasmids; classification = labels contigs
analysis_track = short_read              # short_read | long_read | hybrid (tools are ranked only within a track)
version_command = mybinner --version     # recorded with the results

[install]
method = conda                           # conda | pip | script | none (already on PATH)
packages = mybinner=1.4.2
channels = conda-forge, bioconda
verify_command = mybinner --help

[database]
uses_reference_database = no             # yes + release_date = YYYY-MM-DD turns on the truth-leakage check

[run]
mode = command
command = mybinner --gfa {graph} --contigs {contigs} --threads {threads} --out {outdir}/run
requires = graph, contigs                # a sample missing one is skipped with the reason

[output]
format = contig_bins
path = run/bins.tsv                      # where the tool writes it, relative to {outdir}
contig_column = contig_id                # column names (or 1-based numbers) in the tool's table
bin_column = plasmid_bin
contig_id_strip_regex = _length_.*$      # make the tool's contig ids match the assembly's
```

**Mapping PlasBench's inputs onto your tool (`[run] command`).** Write the command as you would type it, with
these placeholders where the sample's files go. PlasBench substitutes each one, safely quoted:

| Placeholder | Becomes |
|---|---|
| `{contigs}` | the sample's assembly contigs (FASTA) |
| `{graph}` | the sample's assembly graph (GFA) |
| `{reads_1}`, `{reads_2}` | the trimmed short reads |
| `{long_reads}` | the sample's long reads |
| `{outdir}` | an empty folder for this tool and sample; write the output here |
| `{threads}`, `{sample}`, `{db}`, `{tool_dir}` | thread count, sample id, `[database] path`, the manifest's folder |

**Mapping your tool's output onto PlasBench's (`[output] format`).** Pick the shape your tool writes:

| Your tool writes | `format` | Map with |
|---|---|---|
| a table: one row per contig with its plasmid bin | `contig_bins` | `contig_column`, `bin_column` |
| a table: one row per contig with a plasmid/chromosome label and/or a probability | `contig_labels` | `contig_column`, `label_column` + `plasmid_values`, `score_column` (adds a precision–recall curve), `threshold` |
| one FASTA of predicted plasmid sequence | `plasmid_fasta` | nothing (each record is one plasmid) |
| a folder with one FASTA per plasmid | `fasta_dir` | `fasta_glob` |
| anything else | `adapter` | your own small script, which writes PlasBench's files |

Tables may be tab-, comma- or whitespace-separated (`delimiter`), with or without a header (`header`). If the
tool decorates contig ids (`NODE_1_length_5000_cov_12`, `contig_7 len=4512`), use `contig_id_strip_regex` or
`contig_id_from = first_token` so they match the assembly's ids. `tools.d/examples/` has a worked manifest for
every format.

#### Step 3 — Validate it

```bash
plasbench tools validate my_binner
```

Every problem is listed with its fix, for example a placeholder the command uses but `requires` does not list, a
misspelt key, or a `contig_bins` output on a classification task. Nothing is run.

#### Step 4 — Install it

```bash
plasbench install-tools my_binner
```

The tool goes into its own environment (`plasbench-my_binner`), so its dependencies never disturb PlasBench's.
`verify_command` then confirms it works. Use `method = script` with a shipped `install.sh` for anything conda or pip
cannot install (a git checkout, a licensed tool), or `method = none` if it is already on your `PATH`.

#### Step 5 — Check it with the rest of the installation

```bash
USER_TOOLS=my_binner plasbench check
```

The tool is listed as `[ok]`, or as `[MISS]` with the install command. `plasbench check --yes` installs it.

#### Step 6 — Benchmark it

Add `--tool` to the run you would make anyway. The built-in tools run as usual and yours runs beside them:

```bash
plasbench run --samples config/my_isolates.tsv --tool my_binner
```

Repeat `--tool` for several tools, or use `--tool all` for every installed user tool. To make it permanent, set
`USER_TOOLS=my_binner` in `config/config.sh`.

#### Step 7 — Read the results

| Where | What you see |
|---|---|
| `benchmark.leaderboard.tsv` and the HTML report | your tool, under its `display_name`, ranked in its task and track with the built-in tools |
| `tool_status.tsv` | one row per sample: `completed`, `reused`, `skipped` (with the reason) or `failed` (with the exit code) |
| `results/<sample>/pred_my_binner.*` | the converted predictions, plus a `.provenance.json` saying how the output was read |
| `run_manifest.json` → `user_tools` | the manifest's path and checksum, task, track and version; the report's *Tool version* column says `(user tool)` |

A result is reused on the next run only while the manifest, the command and the inputs are unchanged. Editing the
manifest re-runs the tool.

#### Already have the tool's outputs? Use import mode

If you ran the tool yourself, for example on another machine or because it needs a licence, point PlasBench at the
outputs instead of a command. They must have been made from the **same assemblies** PlasBench scores:

```ini
[install]
method = none

[run]
mode = import
dir = /data/my_binner_outputs            # one file per sample
pattern = {sample}.tsv                   # file name for each sample id
```

The `[output]` mapping is the same as above. An output that names contigs the assembly does not have is skipped
as unusable, not scored as a failure.

#### When something goes wrong

| Message | Meaning and fix |
|---|---|
| `unknown user tool(s): …` | the name after `--tool` or in `USER_TOOLS` has no manifest; `plasbench tools list` shows what PlasBench can see |
| `skipped … manifest unusable` | run `plasbench tools validate NAME` and fix what it lists |
| `skipped … input graph unavailable for this sample` | a file in `requires` was not produced for that sample (here the assembly graph) |
| `skipped … output unusable for this assembly` | the output's contig ids are not the assembly's: see the log in `logs/<sample>.<tool>.log`, then set `contig_id_strip_regex` / `contig_id_from`, or re-run the tool on the same assembly |
| `failed … exit_code=N` | the command itself failed; its full output is in `logs/<sample>.<tool>.log` |
| `environment plasbench-NAME not found; running from PATH` | install it first with `plasbench install-tools NAME` |

#### Sharing a tool

Send the tool's folder (manifest plus any scripts). The recipient adds it with
`plasbench tools add path/to/my_binner`, which validates it and copies it to `~/.plasbench/tools/`. A team can
instead keep shared tools in one folder and set `PLASBENCH_TOOLS_PATH` to it. In command mode PlasBench runs the
command the manifest contains, as you, so read a manifest you receive before adding it, as you would any script.
`PLASBENCH_USER_TOOLS=off` hides every user tool for a run.
`plasbench tools remove my_binner` deletes a tool you added. The whole add-your-tool path is tested end to end with fake tools by `test/test_add_tool_e2e.sh`, and every tool install is proved on Linux by `.github/workflows/tool-install-proof.yml` (see `docs/TOOL_INSTALL_AUDIT.md`, *CI proof*).

---

## 6. Contributing

Contributions are welcome — bug reports, cohort additions, new tool adapters,
documentation fixes. This section says how, and what happens to your
contribution once you send it. **Security problems** are reported privately, not as an issue: see [SECURITY.md](SECURITY.md). CI runs the test suite on Python 3.9, 3.11 and 3.13 (the supported range is 3.9 and later).

**Maintainer:** [@ubeffiong](https://github.com/ubeffiong). All pull requests are
reviewed and merged by the maintainer; `main` is protected and cannot be pushed
to directly, and `CODEOWNERS` requires that review even from a collaborator who
has write access.

**One reviewer is a known constraint, stated plainly rather than left for you to
discover.** Review is deliberately centralised while the benchmark's claims are
still being established — a change that quietly moves a leaderboard number is
worse than a slow merge. The cost is real: if the maintainer is unavailable,
nothing merges, and that matters more as the surface grows (this project now
carries adapters for a dozen tools across three analysis tracks and two scoring
axes). Two things follow for you as a contributor:

- **Expect review to take time, and design for it.** Small, self-contained pull
  requests with a test move faster than large ones. [§6.2](#62-suggesting-a-change-before-writing-it)
  exists so you do not write a large change before that conversation happens.
- **The test suite is the safety net that does not depend on a person.** It
  runs offline in a few minutes and every regression it catches is one that does
  not need a reviewer to notice. If you are adding behaviour, the test matters
  as much as the code.

Additional maintainers will be added as the project's contributor base grows;
if you are using PlasBench seriously and want to help carry that, open an issue
saying so.

---

### 6.1 Reporting a problem

Open an issue: <https://github.com/ubeffiong/plasbench/issues>

A benchmark result depends on the machine it ran on, so please include:

```bash
plasbench --version
conda list --export | grep -E "spades|platon|minimap2"
mob_recon --version          # MOB-suite runs from its own environment, plasbench-mobsuite
uname -a && free -g | head -2
```

…plus what you ran, what happened, and what you expected. If a stage failed,
`logs/<sample>.<stage>.log` holds the tool's own output and is usually the
fastest route to the cause.

**For a wrong or surprising *score*, include the cohort and the truth table.**
A score that looks wrong is far more often a truth-table problem than a scoring
bug, and `results/scores.tsv` plus `data/<sample>/truth.tsv` let that be settled
in minutes.

---

### 6.2 Suggesting a change before writing it

For anything larger than a fix, open an issue first and describe the change. That
is not a formality — a new tool adapter or cohort has design consequences
(analysis tracks, circularity, evidence tiers) that are much cheaper to discuss
before the code exists than after.

Particularly worth discussing first:

- a new benchmarked tool, especially one that is not short-read-only
- changes to the scoring metric or to what counts as ground truth
- new cohorts, or changes to an existing cohort's composition
- anything that changes an existing leaderboard number

---

### 6.3 Sending a pull request

```bash
# 1. Fork on GitHub, then clone your fork
git clone https://github.com/<your-username>/plasbench.git
cd plasbench

# 2. Branch
git checkout -b fix-truth-table-parsing

# 3. Set up the environment
./install.sh --tools
conda activate plasbench

# 4. Make your change, then run the full suite
bash test/run_tests.sh

# 5. Commit and push
git commit -am "fix(truth): reject a sequence id that is not in the reference"
git push origin fix-truth-table-parsing

# 6. Open the pull request against ubeffiong/plasbench, branch main
```

**The test suite must pass.** It runs entirely offline, needs no bioinformatics
tools for most modules, and takes a few minutes:

```
ALL PLASBENCH TESTS PASSED
```

**New behaviour needs a test.** Look at `test/` for the pattern: each file drives
a real script with stubbed binaries and asserts on observable output. The tests
that matter most are the ones covering things that fail *silently* — a wrong
truth label, a skipped sample, a tool that produced no output — because those
change results without raising an error.

**Line endings matter.** `.gitattributes` forces LF for `*.sh`, `*.tsv` and
`*.json`. A shell script committed with CRLF fails on Linux with
`set: pipefail: invalid option name`, and a cohort TSV with CRLF breaks the
SHA-256 its lock pins.

---

### 6.4 What the review will look at

- **Does it change any existing leaderboard number?** If so, say which and why in
  the PR description. That is not disqualifying, but it must be deliberate and
  explained.
- **Does it fail loudly?** A change that makes a bad input produce a wrong number
  instead of an error will be sent back, however convenient the behaviour.
- **Is ground truth still independent of the tools being scored?** Nothing may
  derive a truth label from the output of a tool under evaluation.
- **Does the test suite still pass, and is the new behaviour tested?**
- **Does the documentation match?** If you change a command's arguments or
  outputs, update the README section that documents it.

---

### 6.5 Contributing a cohort

Cohorts carry a higher bar than code, because every leaderboard built on one
inherits its problems. See
[§4.2](#42-build-a-cohort-of-your-own) for the tooling and
[Appendix A](#appendix-a--selection-criteria-what-makes-a-sequence-eligible) /
[Appendix B](#appendix-b--cohort-criteria-what-makes-a-set-of-sequences-a-cohort)
for the rules.

**Adding new isolate(s) to an existing public cohort** (`public-v1`,
`public-v2`): use `plasbench prepare-contribution` — it wraps schema
validation, NCBI-linked evidence verification, cross-cohort BioSample dedup,
a privacy/content screen, and metric sanity bounds into one command, and
ends in a local git branch with everything already committed, ready for you
to push and open a PR. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the full
step-by-step; nothing is ever pushed on your behalf.

**Proposing a new, separate panel** (e.g. `public-v3`) is a larger change:
follow [§6.2](#62-suggesting-a-change-before-writing-it) and open an issue
first. A cohort PR should include:

- the sheet (`cohorts/<name>.tsv`) and its lock (`cohorts/<name>.lock.json`),
  generated with `--online --write-lock` on a **Linux** checkout so the lock pins
  the LF checksum
- the `rejected.tsv` from `curate-cohort`, so the screening is auditable
- a note on study independence: how many distinct `source_study` groups it spans,
  since leave-one-study-out validation needs at least two

---

### 6.6 Code of conduct

Be straightforward and civil. Disagreement about methods is the point of a
benchmark; personal remarks are not. The maintainer may close or lock any thread
that stops being about the work.

---

### 6.7 Licence and attribution

PlasBench is GPL-3.0 licensed. By contributing you agree your contribution is
released under the same licence.

Contributors are credited in the commit history. If your contribution is
substantial and you would like to be listed in `CITATION.cff` for academic
credit, say so in the pull request.

---

## 7. How scoring works (short version)

For each sample and tool:
- `minimap2 --secondary=no -x asm5 reference.fna pred_<tool>.plasmid.fasta > <tool>.paf`
- The reference's true plasmid/chromosome labels come from the NCBI sequence report.
- Every reference base **covered** by a predicted-plasmid alignment is a base the tool
  "claimed" as plasmid. Then:
  - **TP** = true-plasmid bases covered · **FP** = chromosome bases covered ·
    **FN** = true-plasmid bases *not* covered
  - `precision = TP/(TP+FP)`, `recall = TP/(TP+FN)`, `f1` = harmonic mean.

Overlapping alignments are merged so bases are never double-counted (unit-tested).
Secondary mappings are excluded so repetitive sequence is assigned from each
predicted contig's best reference hit rather than counted on multiple replicons.
An optional all-mappings diagnostic reports predicted bases with both plasmid and
chromosome placements without changing F1.
Predicted sequence that doesn't map to the reference at all is reported separately as
`unmapped_pred_bp` rather than silently punished; sequence that maps only to a reference
contig absent from truth is reported separately again as `off_truth_pred_bp`. Full
rationale in `docs/METHODS.md`.

Each tool is scored under **its own** analysis track, read from
`config/tool_capabilities.tsv` — so one run can score short-read, long-read and
hybrid tools together, and aggregation still writes one leaderboard per track
without ever mixing them.

A tool that also publishes a per-contig probability gets one extra, optional
metric on top of the above: `pr_auc`, the area under its precision–recall curve
swept across every threshold. It never replaces a task's ranking endpoint and never changes F1 — see
[4.11](#411-ml-classifiers-and-reading-a-precisionrecall-curve) and
[`adapters/SCORES.md`](adapters/SCORES.md).

---

## 8. Extending it (good hackathon sprints)

- **Add a tool**: no code changes. Describe it in one `plasbench-tool.ini` manifest (how to install it, how to run
  it on each sample or where its existing outputs are, and how to read its output), then
  `plasbench install-tools NAME` and `plasbench run --tool NAME`. It is run, scored, ranked and reported like a
  built-in tool. See [docs/ADDING_TOOLS.md](docs/ADDING_TOOLS.md) and the examples in `tools.d/examples/`.
- **Add bin-level metrics** (did the tool get the *right number* of distinct plasmids?)
  alongside the base-level metric.
- **Stratify** results by plasmid size, replicon type (Inc group), or AMR-gene carriage.
- **Vary read depth** (subsample with `seqtk`) to chart recovery vs coverage.
- **Wrap in Nextflow/Snakemake** for cluster-scale runs (the stages map 1:1 to processes).

---

## 9. Reproducibility notes

- Regenerate the explicit lock with `bash env/lock_environment.sh`; do not overwrite it with `conda env export`.
- Runs record tool versions, settings, database identity, input checksums, and execution details in `run_manifest.json`.
- Versioned public benchmark panels and the external submission bundle contract are documented in
  [docs/BENCHMARK_PANELS_AND_SUBMISSIONS.md](docs/BENCHMARK_PANELS_AND_SUBMISSIONS.md); inspect them with `plasbench panels validate`, and create, check, package or share a result bundle with `plasbench submission` (or the **Submit results** page of `plasbench ui`).
- The external benchmark program (protocol decisions, baselines, exposure audit, release gate and rehearsal) is under
  `plasbench benchmark`; see [docs/EXTERNAL_BENCHMARK_PROTOCOL.md](docs/EXTERNAL_BENCHMARK_PROTOCOL.md).
- Binning metric review state is separate from metric definitions and is available with `plasbench metric-audit list`; see [docs/METRIC_AUDIT.md](docs/METRIC_AUDIT.md).
- Deposit your curated sample sheet + truth tables on **Zenodo** for a citable dataset —
  this is the actual publishable artifact PlasBench asks for.

## 10. License
GPL-3.0-only — see `LICENSE`. (Releases v0.1.0 through v0.1.4 were published
under the MIT License.)
