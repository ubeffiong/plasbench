# PlasBench Scientific Guide

**What PlasBench does, how it does it, why, and how to check it.**
This guide is for the people who must decide whether to trust and use the tool: microbiologists, bioinformaticians, AMR and public-health scientists, laboratory leads, programme implementers and reviewers. It describes PlasBench at version 0.6.3 (the version in `pyproject.toml`; `test/test_doc_versions.py` keeps the two in step). It does not require you to read the source code, and it tells you where the code is when you want to.

<!-- TOC -->
- [1. What PlasBench is, and what it is not](#1-what-plasbench-is-and-what-it-is-not)
  - [1.1 The question PlasBench answers](#11-the-question-plasbench-answers)
  - [1.2 Why this is worth doing](#12-why-this-is-worth-doing)
  - [1.3 What it is not](#13-what-it-is-not)
  - [1.4 What you can decide with it](#14-what-you-can-decide-with-it)
  - [1.5 Who should use it, and when not to](#15-who-should-use-it-and-when-not-to)
- [2. Concepts and vocabulary](#2-concepts-and-vocabulary)
- [3. How it works in one page](#3-how-it-works-in-one-page)
- [4. Inputs](#4-inputs)
  - [4.1 What a sample needs](#41-what-a-sample-needs)
  - [4.2 Where truth comes from](#42-where-truth-comes-from)
  - [4.3 How a sequence gets its label](#43-how-a-sequence-gets-its-label)
  - [4.4 Reference tiers](#44-reference-tiers)
  - [4.5 Evidence labels, and what is set aside](#45-evidence-labels-and-what-is-set-aside)
  - [4.6 Independence of observations](#46-independence-of-observations)
  - [4.7 The shipped cohorts](#47-the-shipped-cohorts)
  - [4.8 Bringing your own isolates](#48-bringing-your-own-isolates)
- [5. The pipeline, stage by stage](#5-the-pipeline-stage-by-stage)
- [6. The tools evaluated](#6-the-tools-evaluated)
- [7. Scoring: what is measured, how, and why](#7-scoring-what-is-measured-how-and-why)
  - [7.1 Projection onto the reference](#71-projection-onto-the-reference)
  - [7.2 The confusion matrix (positive class = plasmid)](#72-the-confusion-matrix-positive-class--plasmid)
  - [7.3 What the base-level metric hides, and the diagnostics that expose it](#73-what-the-base-level-metric-hides-and-the-diagnostics-that-expose-it)
  - [7.4 Plasmid-level recovery](#74-plasmid-level-recovery)
  - [7.5 Bin-level metrics (binning-capable tools only)](#75-bin-level-metrics-binning-capable-tools-only)
  - [7.6 Threshold-free ranking quality](#76-threshold-free-ranking-quality)
  - [7.7 Structural evidence](#77-structural-evidence)
  - [7.8 Scoring-specification additions](#78-scoring-specification-additions)
  - [7.9 Bin agreement, assembly adequacy, copy number and truth quality](#79-bin-agreement-assembly-adequacy-copy-number-and-truth-quality)
  - [7.10 Weighted scorecard and grade bands](#710-weighted-scorecard-and-grade-bands)
- [8. Ranking and statistics](#8-ranking-and-statistics)
  - [8.1 Tracks and tasks](#81-tracks-and-tasks)
  - [8.2 The headline](#82-the-headline)
  - [8.3 Failures](#83-failures)
  - [8.4 Uncertainty](#84-uncertainty)
  - [8.5 How fragile is the ranking?](#85-how-fragile-is-the-ranking)
  - [8.6 Does per-isolate recommendation add anything?](#86-does-per-isolate-recommendation-add-anything)
- [9. Truth quality and leakage controls](#9-truth-quality-and-leakage-controls)
- [10. Long-read and hybrid tracks](#10-long-read-and-hybrid-tracks)
- [11. The metagenomic track](#11-the-metagenomic-track)
- [12. Operational mode: using the evidence](#12-operational-mode-using-the-evidence)
- [13. Outputs and how to read them](#13-outputs-and-how-to-read-them)
  - [13.1 The files](#131-the-files)
  - [13.2 The scores.tsv columns](#132-the-scorestsv-columns)
  - [13.3 The HTML report](#133-the-html-report)
  - [13.4 How to read a leaderboard](#134-how-to-read-a-leaderboard)
  - [13.5 What you can and cannot conclude](#135-what-you-can-and-cannot-conclude)
- [14. Reproducibility and provenance](#14-reproducibility-and-provenance)
- [15. Configuration reference](#15-configuration-reference)
- [16. A guide for domain experts: how to check it yourself](#16-a-guide-for-domain-experts-how-to-check-it-yourself)
  - [16.1 For a microbiologist or AMR scientist: is the biology right?](#161-for-a-microbiologist-or-amr-scientist-is-the-biology-right)
  - [16.2 For a bioinformatician: is the computation right?](#162-for-a-bioinformatician-is-the-computation-right)
  - [16.3 For a public-health or programme lead: is it usable and safe to rely on?](#163-for-a-public-health-or-programme-lead-is-it-usable-and-safe-to-rely-on)
  - [16.4 For a reviewer or funder: what would count as evidence?](#164-for-a-reviewer-or-funder-what-would-count-as-evidence)
- [17. Validation status and known limitations](#17-validation-status-and-known-limitations)
  - [17.1 What has been established](#171-what-has-been-established)
  - [17.2 What has not been shown yet](#172-what-has-not-been-shown-yet)
  - [17.3 What would establish the claims](#173-what-would-establish-the-claims)
  - [17.4 Methodological limits](#174-methodological-limits)
  - [17.5 Behaviour in difficult cases](#175-behaviour-in-difficult-cases)
- [18. Scope matrix](#18-scope-matrix)
- [19. Further documentation](#19-further-documentation)
<!-- /TOC -->

---

## 1. What PlasBench is, and what it is not

### 1.1 The question PlasBench answers

> *For short-read bacterial isolate data of a given kind, which plasmid-reconstruction method recovers the true plasmids most accurately, how sure can we be, and where does each method fail?*

PlasBench is a **benchmarking framework**. It takes bacterial isolates for which a complete, long-read or hybrid reference genome exists, runs plasmid-reconstruction and plasmid-classification tools on the isolate's short reads, and scores each tool's output against the complete reference. It reports the result as a ranked, uncertainty-aware leaderboard, with the diagnostics needed to interpret it.

### 1.2 Why this is worth doing

Plasmids carry much of the antimicrobial-resistance (AMR) burden, but they are hard to reconstruct from short reads: they contain repeats, vary in copy number, and share sequence with chromosomes and with each other. Different tools therefore give different answers for the same isolate. Published comparisons use different datasets and different definitions of success, so they cannot be combined. PlasBench exists so that:

- every tool is judged **by the same ground truth and the same metrics**;
- the evidence behind a ranking (samples, species, studies, reference quality, database overlap) is **visible and reproducible**;
- a laboratory can run the **same comparison on its own isolates** before choosing a pipeline for its own work.

### 1.3 What it is not

| PlasBench is not | What to use instead, or what is true |
|---|---|
| A plasmid **identification** tool for your sample | Run a reconstruction tool (PlasBench can recommend one). PlasBench scores tools; it is not itself a caller. |
| A **surveillance, outbreak or transmission** system | It produces no epidemiological output. Genomic similarity, a shared resistance gene and a shared replicon are not evidence of transmission, and PlasBench makes no such claim. |
| A **diagnostic** or clinical-validation tool | It is research software. Its outputs are computational candidates and are never a substitute for laboratory confirmation. |
| A way to prove a plasmid is **closed, circular or biologically intact** | Base-level and plasmid-level recovery against a reference do not prove closure. Closure needs separate evidence. |

### 1.4 What you can decide with it

- Which tool to adopt for short-read plasmid reconstruction in a given taxon, with an interval around the answer.
- Whether a tool's apparent accuracy survives a change of scoring choice, a different reference standard, or removal of isolates it may have seen during training.
- How often, and how, each tool fails: contamination with chromosome, split or merged plasmids, missed small plasmids, incomplete AMR-gene recovery.
- Whether a result from your own isolates agrees with a published ranking.

### 1.5 Who should use it, and when not to

**Use PlasBench if** you need an evidence-based choice between plasmid tools, you want to audit a published ranking, you are building a surveillance pipeline and need to know which plasmid caller to trust, or you are developing a tool and need a fair test.

**Do not use PlasBench if** you want to *annotate or interpret the plasmids in your sample*, compare plasmids between isolates, or infer spread between patients. It does none of these.

---

## 2. Concepts and vocabulary

| Term | Meaning in PlasBench |
|---|---|
| **Truth / reference** | A complete assembly of the isolate (long-read or hybrid) in which every sequence is labelled PLASMID or CHROMOSOME. |
| **Prediction** | The FASTA of sequence a tool believes is plasmid, after PlasBench's adapter standardises it. |
| **Projection** | Mapping a prediction onto the truth with minimap2, so that every tool is scored on the same reference bases. |
| **Base-level scoring** | TP, FP and FN are counted per reference base. |
| **Binning / reconstruction** | Grouping contigs into per-plasmid bins. Tools that do this are scored on bins as well. |
| **Classification** | Calling each contig plasmid or chromosome without grouping. These tools are scored on base-level F1 only. |
| **Track** | The kind of input a tool consumes: `short_read`, `long_read` or `hybrid`. Tracks are never ranked against each other. |
| **Task** | `classification`, `binning_reconstruction` or `sequence_reassembly` (the registry's `evaluation_task`). Each task has its own headline metric and is ranked on its own. |
| **Reference tier** | How trustworthy a sample's truth is: tier 1 (validated), 2, or 3 (provisional). |
| **Cluster** | A set of isolates that are not independent (same BioProject or study, or the same clonal group). Statistics resample clusters, not isolates. |
| **Headline** | The pre-specified ranking: task metric, reference tiers 1 to 2, species-balanced where data allow. |
| **Failure-as-zero** | A tool that crashes or predicts nothing on a plasmid-bearing isolate scores 0 there, so it cannot gain by failing on hard isolates. |
| **Circularity** | Scoring a tool on truth that was built from the same reads the tool uses. PlasBench blocks this. |
| **Operational mode** | Running one tool on a sample that has no truth, chosen from benchmark evidence. |

---

## 3. How it works in one page

```
 matched data                        PlasBench                                    output
 ────────────                        ─────────                                    ──────
 complete reference  ──►  2 truth: label every sequence PLASMID / CHROMOSOME
 (long-read/hybrid)             │   (evidence-checked; ambiguous replicons set aside)
                                ▼
 paired short reads  ──►  1 download ► 3 trim (fastp) + assemble (SPAdes)
                                │
                                ▼
                          4 run each tool ► adapter ► predicted-plasmid FASTA (+ bins, + scores)
                                │
                                ▼
                          5 map prediction onto truth (minimap2, primary only, filtered)
                            score bases, plasmids, bins, AMR genes, structure
                                │
                                ▼
                          6 aggregate: per-track, per-task ranking with intervals,
                            robustness, leakage and reference-tier analyses ──►  leaderboard,
                                                                                 HTML report,
                                                                                 manifest
```

**Design principles, and the reason for each**

1. **One metric for every tool.** Classifiers and assemblers produce different outputs, so each prediction is projected onto the same reference and scored per base. This is the only way a contig classifier and a plasmid assembler can be compared fairly.
2. **The truth never comes from a tool under test.** Labels come from the deposited record or from assembly topology, never from a gene-content classifier, because a tool scored on labels it helped create would score trivially well.
3. **Failure counts.** Abstaining or crashing scores 0 on isolates that have plasmids, so a tool cannot rise by avoiding hard cases.
4. **Compare like with like.** Tracks and tasks are separate leaderboards. A tool is never penalised for a task it does not attempt.
5. **Uncertainty is part of the result.** Samples from one study are correlated, so intervals resample clusters, and no interval or p-value is reported when there are too few independent units.
6. **Undefined is not zero.** Where a metric has no meaning (recall on an isolate with no plasmid) it is left blank, never `0`.
7. **Every number is traceable.** Run manifests, lock files and checksums let a second group reproduce a result.
8. **Say what is not assessed.** Missing evidence is reported as missing (for example, database leakage that could not be checked), not silently dropped.

---

## 4. Inputs

### 4.1 What a sample needs

| Item | Detail |
|---|---|
| Paired short reads | Usually Illumina `*_1.fastq.gz` and `*_2.fastq.gz`. A single-end run counts as failed. |
| A complete reference | A long-read or hybrid assembly of **the same isolate**, with plasmids present. |
| Metadata | `sample_id`, `assembly_accession`, `sra_run`, `organism`, `truth_technology`, `truth_quality_tier`, `biosample`, `bioproject`. Optional: origin, read depth, plasmid count, source study, clonal group, provenance columns. |

You can use public NCBI data (PlasBench downloads and checks it) or your own files (`plasbench intake`, [Section 4.8](#48-bringing-your-own-isolates); one isolate at a time, `plasbench init-local`). Cohort rules are in [docs/COHORTS.md](COHORTS.md).

### 4.2 Where truth comes from

| `truth_source` | What it is | Independent of long reads? |
|---|---|---|
| `ncbi_deposited` (default) | The deposited Complete Genome assembly, labelled from NCBI's `assigned_molecule_location_type`. | Depends on the cohort row. |
| `self_assembled_hybrid` | PlasBench builds the truth with a Unicycler hybrid assembly when no assembly was deposited. Labels come from circularity and length only. Rejected if the chromosome is shorter than 1,500,000 bp or any contig is not circular. | **Never.** It cannot declare independence. |
| `simulated` | A real Complete Genome plus reads simulated from it (InSilicoSeq short, Badread long). | Yes, by construction. Reports mark these samples "simulated reads". |

### 4.3 How a sequence gets its label

`python/make_truth.py` reads the NCBI sequence report and labels each reference sequence. A sequence that cannot be labelled unambiguously is written as **`REVIEW`**, never guessed. That covers an id absent from the report, a location type other than Plasmid or Chromosome (for example Segment or Unlocalized), and a report that labels the same accession both plasmid and chromosome. `validate_truth_table.py` rejects `REVIEW`, so stage 2 stops until a person decides.

*Why:* a wrongly guessed CHROMOSOME label would charge every tool that correctly calls a real plasmid with false-positive bases and remove those bases from recall's denominator, biasing every score. `ALLOW_DEFAULTED_TRUTH=1` restores the old guess-chromosome behaviour for users who have reviewed the warnings.

### 4.4 Reference tiers

`python/truth_provenance.py` assigns each sample a tier from how its reference was built:

| Tier | Meaning | In the headline? |
|---|---|---|
| **1 validated** | Long-read-only or long-read-first truth; polishing reads `none` or independent of the benchmark; cohort quality tier A; replicon labels evidence-checked. | Yes |
| **2** | Long-read-first truth that fails a tier-1 condition (for example polished with the benchmark's own reads, cohort tier B, or labels not evidence-checked). | Yes |
| **3 provisional** | Short-read-first hybrid, unknown strategy, or cohort tier C. | No. Reported as a sensitivity analysis. |

Tier values come, in priority order, from sample-sheet columns (`truth_assembly_strategy`, `truth_polish_reads`), from `truth_source`, and from NCBI's assembly method and sequencing technology by pattern matching. Derived values are heuristics and say so in `provenance_source`. A long-read-first assembly with Illumina recorded is *assumed* to have been polished with the benchmark's own run.

`base_level_metrics_valid` is `yes` only when polish is `none` or `independent`. It controls whether the CPRR identity criterion applies (section 7.5).

**Quality and independence are separate.** A long-read-first reference polished with the benchmark's own Illumina reads can be structurally sound (tier 2) and still not independent of the data it is used to score, and the dependence reaches the sequence-overlap measurements, not only identity. Each reference therefore carries `reference_quality` (the tier: validated, partially validated, provisional), `evaluation_independence` (`independent`, `partially_independent`, `dependent` or `unknown`, with `independence_reason`) and a `reference_group` that combines the two:

| Reference group | Interpretation |
|---|---|
| `tier1_independent` | Primary independent validation |
| `tier2_independent` | Primary: independent, reference-qualified |
| `tier2_partially_independent` | Long-read-first structure polished with the benchmark's own reads: sensitivity analysis 1 |
| `tier2_unknown` | Not shown to be independent: sensitivity analysis only |
| `tier3` | Provisional, exploratory (short-read-first or unknown strategy) |

By default (`HEADLINE_INDEPENDENCE=independent`, pre-registered and confirmed) only independent references within the tier limit enter the primary analysis, from at least `HEADLINE_MIN_CLUSTERS` independent clusters; the older two-valued `HEADLINE_REFERENCE_INDEPENDENCE=any` accepts every class (the tier alone decides). Every run writes `benchmark.reference_independence.tsv`: each tool's mean, rank and their change from the independent class, on each evaluation-independence class, with sample and cluster counts. The headline design table records the composition of the references behind the primary analysis.

### 4.5 Evidence labels, and what is set aside

When reference annotation has run (default on), `python/label_truth_evidence.py` checks each truth replicon against replicon type, MOB relaxase, a Mash match to a plasmid reference sketch, rRNA genes, and long-read depth. It labels each replicon `PLASMID`, `CHROMOSOME` or `AMBIGUOUS`:

- **AMBIGUOUS** covers a plasmid carrying rRNA genes, a chromosome-labelled secondary replicon without rRNA or with plasmid markers (chromid-like), a marker-free plasmid, or a plasmid with long-read depth under the threshold.
- Ambiguous replicons are **removed from `truth.scored.tsv`**, so predictions on them are neither credited nor penalised (they appear as `off_truth_pred_bp`). `truth.tsv` is never modified.
- If the annotation callers did not run, source labels are kept and the row says `not_evaluated`. This is never read as "consistent".

*Known limit:* the markers come from databases similar to those several tools use, so marker-free plasmids are under-represented in scored truth.

### 4.6 Independence of observations

Isolates from one study or one clone are not independent. A **cluster** joins isolates that share a BioProject (or study) **or** a clonal group. Clonal groups come from a declared `clonal_group` column, else from single-linkage Mash clustering of the reference genomes at distance 0.0005 (about 99.95% identity), else each isolate stands alone. All bootstrap and permutation procedures resample whole clusters.

### 4.7 The shipped cohorts

| Cohort | Size | Composition | Status |
|---|---|---|---|
| `public-v1` | 10 isolates | 9 *E. coli* (clinical urine, one study) and 1 *Salmonella* Tennessee, all tier A, all hybrid truth | Frozen smoke-test panel. |
| `public-v3` | 98 isolates | 36 *E. coli*, 17 *K. pneumoniae*, 16 *Salmonella*, 13 *A. baumannii*, 10 *E. faecium*, 5 *E. hormaechei*, 1 *S. aureus*; 10 tier A and 88 tier B; 81 BioProjects | Candidate panel for the first real-data run. It has not been run end to end; none of its 98 references is Tier 1, so the primary analysis is unavailable on it until the independence audit is done. |
| `public-v4` | 7,227 isolates | 943 species, 1,818 BioProjects, all tier B; 1,539 recent (public from 2025-01-01) and 5,688 older; 3,616 long-read-first (1,130 of them long-read-only and headline-eligible by default), 2,738 short-read-first, 873 unclassified truths | The large validation panel: every genome of the contributed pool that verified at NCBI, verified online (7,227 of 7,227) and written in balanced order so `--max-isolates N` is a fair miniature. Not a designed sample: species and studies are unequal, and only the 1,130 long-read-only rows are headline-eligible under the default independence setting (two species, E. coli and K. pneumoniae, reach 20 such studies; four if partially independent long-read-first rows are admitted). The pre-download read-QC check passed 7,081 and flagged 146; the post-download gate and any tool run are still to do. The cohort design is a cohort-selection decision, not a scoring decision, so it is recorded in `cohorts/README.md` and not in the pre-registration. |
| `pub-plsmd-novel`, `pub-plsmd-filtered`, `pub-mobsuite`, `pub-teixeira2025`, `publication-v1` | 68, 63, 95, 5, 168 isolates | all tier B; truth plasmids exactly the paper's for 291 of 294 rows (1 superset, 2 subset), 5 inferred | The isolates of published benchmarks (plsMD 2026, MOB-suite 2018, Teixeira 2025), verified online, with the papers' own outcomes in `cohorts/published/`. Their purpose is to let a user compare a PlasBench run with the paper (`plasbench compare-published`; see `docs/PUBLICATION_COMPARISON.md`). Not designed samples; studies are never pooled. No tool has been run on them yet. |
| `negative-controls-v1` | 136 isolates | 12 species, 88 BioProjects, all tier B, all plasmid-free in the reference | The first real negative controls: RefSeq complete genomes with one replicon, long-read truth and a paired Illumina run, verified online. They let a run measure false-positive plasmid calling on real isolates (the zero-plasmid scoring path). A single-replicon assembly shows the submitter deposited no plasmid, not that the strain has none; no tool has been run on them. |
| `public-v2` | 32 isolates | 17 *E. coli*, 6 *Salmonella*, 5 *Klebsiella*, 3 *Acinetobacter*, 1 *S. aureus*; 10 tier A and 22 tier B; 22 isolates with African origin metadata (Egypt 9, South Africa 4, Nigeria 4, Tanzania 3, Kenya 2) | Working panel. The added rows lack read depth and plasmid counts, and geography is deposited metadata, not curator-verified. |

Neither public panel declares truth independence, so the long-read and hybrid tools are skipped on them unless explicitly overridden (section 10). Discovery of candidate cohorts is covered in [docs/COHORTS.md](COHORTS.md). `plasbench discover-cohort` rejects any assembly that is not a Complete Genome, does not declare plasmid replicons, lacks explicit long-read evidence, or has no linked paired-Illumina run from the same BioSample and BioProject, so many public genomes do not qualify.

---

### 4.8 Bringing your own isolates

Your own sequencing data enters through `plasbench intake` (or **Your own isolates** in the window), which is built to fail early and plainly: a wrong input that is not caught changes the leaderboard without any error appearing.

* **Find, do not assume.** `scan` pairs read files by name (several lanes become one isolate), matches each reference FASTA to its isolate by name or folder with a stated confidence, and refuses to give one FASTA to several isolates. It reads the organism off the FASTA header and labels it a guess.
* **Never decide the ground truth.** Which reference sequences are plasmids is set from what the FASTA header states, and otherwise left as `REVIEW` for a person; the run refuses to start while any remains. Sequence length is never used to decide.
* **Check the one thing a file name cannot show.** The quick test compares a sample of the reads with the reference by 21-mer containment (no aligner needed). Reads of the same isolate are found in the reference almost completely (pass at 80% or more); a close relative partly (warning, 30-80%); another organism hardly at all (failure). A scored benchmark against the genome of a different strain would otherwise run to completion and report meaningless recall.
* **Every message has a code, steps and a guide section** ([docs/INPUT_GUIDE.md](INPUT_GUIDE.md)); `check --fix` repairs only what has one right answer and records what it did. A reference that is a draft assembly, protein, ambiguous, or from the wrong isolate is explained, not repaired.

Reads-only isolates (`assembly_accession` = `NA`) are reconstructed but cannot be scored.

## 5. The pipeline, stage by stage

`plasbench run` runs stages 0 1 2 3 4 7 5 6 (stage 7 precedes scoring so its predictions are scored in the same pass). Finished work is reused, so an interrupted run resumes.

| Stage | Script | What it does | How | Why |
|---|---|---|---|---|
| 0 | `00_setup.sh` (`plasbench check`) | Checks the software and databases that the enabled tools need; offers to install what is missing. | Looks for core binaries and, for each enabled `RUN_*` flag, its databases. | Fail early, before hours of computation. |
| 1 | `01_download.sh` | Downloads the reference and the reads. | `datasets download genome ... --include genome,seq-report,gff3`; `prefetch` then `fasterq-dump --split-files`, compressed. Shows a size estimate and asks first on a terminal. | Provenance and reproducibility; the user sees what will be fetched. `LOCAL_INPUTS_ONLY=1` never contacts NCBI. |
| 2 | `02_truth.sh` | Builds and validates truth, computes reference statistics, annotates, assigns evidence labels. | `make_truth.py`, `validate_truth_table.py` (hard gate), `annotate_reference.py`, `label_truth_evidence.py`. | Scores are only as good as the truth. |
| 3 | `03_assemble.sh` | Trims reads and assembles them. | `fastp --length_required 50`, otherwise fastp defaults; `spades.py` with its own k-mer selection and a memory cap (or Unicycler). | This is the realistic starting point for most laboratories. |
| 4 | `04_run_tools.sh` | Runs each enabled tool and standardises its output. | Per-tool commands in [section 6](#6-the-tools-evaluated); adapters write `pred_<tool>.plasmid.fasta`. A failed run records its exit code. | One output contract for every tool. |
| 7 | `07_long_read_reconstruct.sh` | Runs the long-read and hybrid tools. | See [section 10](#10-long-read-and-hybrid-tracks). Off unless a tool flag is set. | Same scoring for long-read methods, behind the circularity guard. |
| 5 | `05_score.sh` | Scores every prediction. | minimap2, then `score_plasmids.py`, `score_bins.py`, merge scripts, structural calls. | Section 7. |
| 6 | `06_aggregate.sh` | Ranks tools and writes the report. | `aggregate_results.py` plus the design, robustness and leakage analyses and `build_html_report.py`. | Section 8. |
| 8 | `08_operational_reconstruct.sh` (`plasbench reconstruct`) | Runs one tool on a sample with no truth. | Section 12. | Turns benchmark evidence into a practical choice. |

**Recording failures.** Each stage records what did not work instead of hiding it: `download_status.tsv`, `assembly_status.tsv`, `tool_status.tsv` (completed, reused, failed with `exit_code=N`, or skipped with a reason), `score_failures.tsv`. A tool run that fails is the tool's result and is scored accordingly (section 8.3).

**Equal compute.** Every tool gets its own `<TOOL>_THREADS` setting defaulting to the same `THREADS`, so no tool is silently favoured. `scripts/thread_scaling_sweep.sh` tests whether results depend on the thread count.

---

## 6. The tools evaluated

The registry is `config/tool_capabilities.tsv`. Only `mob_recon`, `platon` and `plasmidspades` run by default; everything else is opt-in.

The table below covers the built-in tools only. The optional add-ons under `tools.d/available` (SCAPP, Recycler, gplasCC, Plasmid Extractor, HyAsP, PlasMAAG, PlasBin-HMF, PlasClass, mlplasmids, PlasFlow, Deeplasmid and PlasmidFinder), the baselines, the metagenomics track and the tools that were tried and not built are in [TOOL_COVERAGE.md](TOOL_COVERAGE.md), with the validation level of each. A tool that ran once on one isolate has shown that its add-on works, not how good the tool is.

| Tool | Class | Bins | Input | Track | Needs independent long-read truth |
|---|---|---|---|---|---|
| mob_recon | binning | yes | assembly | short_read | no |
| platon | classification | no | assembly | short_read | no |
| plasmidspades | reassembly | no | paired reads | short_read | no |
| gplas2_mob | binning | yes | assembly graph | short_read | no |
| gplas2_external | binning | yes | assembly graph | short_read | no |
| genomad, plasme, rfplasmid, plasmidhunter, plasmer | ML classification | no | assembly | short_read | no |
| plasgraph2 | ML classification | no | assembly graph | short_read | no |
| plascope | classification | no | assembly | short_read | no |
| plasmidec | classification | no | assembly | short_read | no |
| flye_mob_recon, trycycler_mob_recon | binning | yes | long reads | long_read | yes |
| hybracter_long | reassembly | yes | long reads | long_read | yes |
| plassembler, hybracter_hybrid | reassembly | yes | hybrid reads | hybrid | yes |
| plsmd | reassembly | yes | assembly (Unicycler) | short_read | no |
| plasbin_flow | binning | yes | assembly graph (output adapted) | short_read | no |

**How each is run** (details in `scripts/04_run_tools.sh` and `07_long_read_reconstruct.sh`):

- **mob_recon** `--infile contigs --outdir ... --num_threads N --force`; its plasmid FASTAs are concatenated and each file is one bin.
- **platon** with its database; every contig is its own bin but, because it is a classifier, it is not bin-scored.
- **plasmidspades** `-1 -2 -o ... --threads --memory`; every contig is treated as a plasmid prediction.
- **gplas2_mob** converts MOB hard labels into a seed classifier and runs `gplas`; **gplas2_external** takes a user-supplied classifier table.
- **geNomad** (`end-to-end`), **PLASMe** (probability threshold 0.5), **RFPlasmid** (species model, default Enterobacteriaceae), **PlasmidHunter**, **Plasmer**, **PlaScope** (E. coli and Klebsiella databases only), **plASgraph2** (CPU).
- **Long-read and hybrid:** Flye then MOB-recon; Plassembler; Hybracter (long or hybrid); Trycycler (subsample, Flye, cluster, reconcile, consensus, then MOB-recon; Medaka optional).

- **plsMD** (opt-in, `RUN_PLSMD=1`) reconstructs each plasmid by BLASTing contigs against a PLSDB index (`PLSMD_DB`) and typing replicons, then orders the contigs and trims assembly overlaps. It needs a Unicycler assembly (`ASSEMBLER=unicycler`), is Docker-packaged upstream (`PLSMD_CMD`), and is skipped with a recorded reason, not failed, when the command, the index or a Unicycler assembly is missing. Each reconstructed plasmid is one bin. Because it reconstructs *against PLSDB*, which probably contains the truth genomes, read its score with the database-overlap and containment tables.
- **PlasBin-flow** (opt-in, `RUN_PLASBIN_FLOW=1`) bins contigs of an assembly graph with a flow-based mixed-integer program (MIT licence; it needs a Gurobi licence, a gzipped GFA with `dp` or `KC` tags, a contig plasmid-score file and a GC-probability file). PlasBench therefore does **not** run it: like `gplas2_external` it adapts the tool's own output, `PLASBIN_FLOW_OUTPUTS_DIR/<sample>.tsv`, made from the same assembly. A contig that PlasBin-flow lists in several bins is placed in the first (the others are recorded in the provenance JSON). An output naming contigs this assembly lacks is a skip with the reason, never relabelled.
- **Trivial baselines.** `baseline_coverage` (depth), `baseline_reference` (alignment to a plasmid reference set) and `baseline_replicon` (a replicon marker from Abricate `REPLICON_ABRICATE_DBS`; a Col hit is dropped when an Inc hit is on the same contig, the rule plsMD uses) are scored like tools. A tool that does not beat them adds nothing a one-line rule does not already give.

**Databases and leakage.** Many tools score contigs against a database of public plasmids or a model trained on one. Those sources overlap the public complete genomes PlasBench uses as truth. `config/tool_database_releases.tsv` records, per tool, which database it uses and (when you fill it in) its release date. Plassembler, Hybracter and PLASMe use PLSDB-derived data. PlasmidSPAdes uses no reference database.

**The adapter contract** keeps tools comparable:

- Every adapter writes `pred_<tool>.plasmid.fasta`, the standardised hard call (an empty file is a valid "predicted nothing").
- Binning-capable tools also write `pred_<tool>.bins.tsv` (`bin_id`, `sequence_id`; each record exactly once) ([adapters/BINS.md](../adapters/BINS.md)).
- Tools that give a per-record probability may write `pred_<tool>.candidates.fasta` and `pred_<tool>.scores.tsv` so a threshold-free PR-AUC can be computed ([adapters/SCORES.md](../adapters/SCORES.md)). Only geNomad, PLASMe, plASgraph2, RFPlasmid, PlasmidHunter and Plasmer provide this.
- The metagenomic track has its own contracts ([adapters/METAGENOMICS.md](../adapters/METAGENOMICS.md)).

To add a tool, register it in `config/tool_capabilities.tsv`, add an adapter that meets the contract, and add its database entry. See the contributing section of the README.

---

## 7. Scoring: what is measured, how, and why

### 7.1 Projection onto the reference

Each prediction FASTA is mapped to the truth with `minimap2 --secondary=no -c -x asm5` (same isolate, so at most about 5% divergence). Alignments are kept only if they pass four filters:

| Filter | Default | Why |
|---|---|---|
| Alignment length | 200 bp | Ignore short spurious hits. |
| Identity (matches / block length) | 0.90 | Ignore poor matches. |
| MAPQ | 20 | Repeats that map equally well to several places have MAPQ near 0; excluding them stops an arbitrary choice of "primary" placement from deciding TP or FP. |
| Query coverage per record and reference sequence | 0.20 | Ignore small local placements of a long contig. |

Filters apply to each alignment, not to the whole record. A record that is half plasmid and half chromosome contributes both of its primary pieces, so it is charged for its chromosome half. Any secondary alignment row (`tp:A:S`) in a supplied PAF is ignored with a warning. Overlapping alignments are merged, so each reference base counts once.

### 7.2 The confusion matrix (positive class = plasmid)

- **TP**: reference **plasmid** bases covered by a prediction.
- **FP**: reference **chromosome** bases covered by a prediction.
- **FN**: reference plasmid bases not covered.

| Metric | Definition | Why |
|---|---|---|
| **Precision** | TP / (TP + FP) | The complement of chromosomal contamination. Matters when plasmid-borne resistance is being reported. |
| **Recall** | TP / (TP + FN) | Completeness: how much true plasmid was recovered. |
| **F1** | 2PR / (P + R) | A tool cannot score well by maximising one at the expense of the other. |

**Undefined values.** A tool that predicts nothing on an isolate that has plasmids scores recall 0 and **F1 = 0** (precision left blank). On an isolate with no true plasmid, recall and F1 are blank, never `0`; use the negative-control metrics instead. This rule exists so that abstaining on hard isolates cannot raise a tool's average.

### 7.3 What the base-level metric hides, and the diagnostics that expose it

Predicted bases with **no retained alignment** (unmapped, or removed by the filters) are neither TP nor FP. Precision is therefore conservative about what it can attribute and **optimistic about noise**: a tool that emits chimeric or repeat-rich contigs that fail the MAPQ filter pays no precision penalty. Read these diagnostics beside precision and F1:

| Diagnostic | Meaning |
|---|---|
| `strict_precision` | TP / (TP + FP + unmapped predicted bases). Charges unmapped output. Mixes reference and query bases, so it is an approximation. |
| `unmapped_pred_bp`, `off_truth_pred_bp` | Predicted bases with no retained alignment, and bases that align only to a sequence absent from the truth table. |
| `ambiguously_mapped_pred_bp` | Predicted bases with retained placements on both plasmid and chromosome. A repeat flag, never a change to F1. |
| `redundant_pred_bp` | Reference bases claimed more than once. A multimer or duplicated record earns no extra TP and no penalty; this shows it. |
| `recall_ceiling`, `ceiling_adjusted_recall` | Truth plasmids are tiled into 1,000 bp windows (step 250) and mapped back with the scorer's filters; a window is *scorable* only if it maps to its own origin. The ceiling is the largest recall any tool could reach once repeats shared with the chromosome are discounted. A conservative approximation. |
| `isolate_specificity`, `chromosome_fp_bp`, `fp_predicted_record_count` | Negative-control metrics: how much chromosome was wrongly claimed. Most informative on isolates with no plasmid. |

`test/test_scoring_adversarial.py` pins this behaviour with hand-computed cases (chimeric contig, repeat at MAPQ 0 versus 20, multimer, truncated plasmid, secondary rows).

### 7.4 Plasmid-level recovery

Base-level recall pools all plasmids, so it cannot tell one large plasmid recovered and three small ones missed from four partly recovered.

| Metric | Definition |
|---|---|
| `plasmid_recall` | Fraction of true plasmids covered to at least 90% (`PLASMID_RECOVERY_THRESHOLD`). |
| `plasmid_recall_ge50`, `_ge90` | Fixed 50% and 90% bands. |
| `complete_circular_plasmid_recall` | Circular truth plasmids covered to at least 0.99995. Only defined when a curated circular list is supplied. It shows the *reference* plasmid was covered, not that the tool closed the circle. |
| `amr_gene_recall` | Fraction of curated AMR-gene intervals on true plasmids covered to at least 90%. Needs a curated `truth_amr.tsv`; blank otherwise. PlasBench never calls AMR genes on predictions. |

### 7.5 Bin-level metrics (binning-capable tools only)

Bins are matched to truth plasmids by a **Hungarian maximum-weight one-to-one assignment**, not a greedy rule.

| Metric | Definition |
|---|---|
| `lw_bin_f1` (**primary endpoint for reconstruction**) | Length-weighted binning F1 with an ungated match. Recall = bases placed in the correct matched bin over all truth-plasmid bases. Precision = those bases over all bases the bins align to (chromosome, other plasmids and unmatched bins count against it). |
| `bin_f1` | Count-based F1 over bins matched only if truth completeness ≥ 0.9 and bin purity ≥ 0.9. Supplementary. |
| `split_events`, `merge_events` | Plasmids spread across several bins, and bins holding several plasmids (≥ 10% each). |
| `contamination_fraction`, `contaminated_bins` | Chromosome-aligned bases in bins. |
| `nmi`, `variation_of_information` | Agreement between bins and truth plasmids over a base-weighted contingency table with virtual "unassigned" and "chromosome" categories. NMI cannot separate a merged bin from random assignment; VI can, so both are reported. Supplementary. |
| **CPRR** (correct plasmid reconstruction rate) | The share of truth plasmids reconstructed *correctly*: matched to a bin, coverage ≥ 0.95, that bin ≥ 95% from this plasmid, not split, and (where `base_level_metrics_valid` is yes) alignment identity ≥ 0.99. Pooled over plasmids with a cluster bootstrap interval. The thresholds are pre-specified and must not be tuned. |
| `perfect_reference_recovery`, `strict_reference_reconstruction` | Yes/no quality screens. They are not claims of nucleotide identity, closure or clinical fitness. |

*Why length-weighted:* a count-based metric lets a tool that recovers many small plasmids outrank one that recovers the large, AMR-carrying plasmid. Weighting by length reflects the sequence that matters.

### 7.6 Threshold-free ranking quality

For tools that give per-record probabilities, **PR-AUC** is the area under the precision-recall curve over every distinct probability, so a tool is not judged only at its own cut-off. It is supplementary and absent (never 0) for other tools.

### 7.7 Structural evidence

`python/call_structural_variants.py` reads each predicted record's alignment blocks and reports alignment-derived discordances (inter-replicon junction, inversion, relocation, reference deletion or insertion, tandem duplication) and a `collinear_fraction`. Every call is marked `validated: false`: these are candidate misassemblies, not confirmed ones. They never change scores. Replicon and MOB-type breakdowns of recovery (`stratify_recovery.py`) are descriptive only; groups under five plasmids are flagged underpowered.

### 7.8 Scoring-specification additions

These were added for the pre-registered scoring specification ([PREREGISTRATION.md](PREREGISTRATION.md)). None of them changes the ranking metric.

| Measure | Definition |
|---|---|
| `mcc` | Matthews correlation over reference bases; true negatives (`TN_bp`) are chromosome bases not predicted as plasmid. Blank, never 0, when a marginal is zero (for example a plasmid-free isolate). |
| `f2`, `f0_5` | F-beta weighting recall (F2) or precision (F0.5), with the same undefined rules as F1. |
| `abstention_rate` | 1 when the tool returned nothing on the isolate; averaged over isolates it is the abstention rate. |
| Per-plasmid outcomes | Per truth plasmid, judged on the bin holding most of it (`score_bins.py --outcomes-out`): *perfect* (that bin's precision and recall ≥ `PERFECT_THRESHOLD`), *fragmented* (another bin holds ≥ `FRAGMENT_SHARE`), *merged* (its bin also holds that share of another plasmid), *missed* (best-bin recall < `MISSED_RECALL`), else *partial*. Counted as `outcome_*` columns. |
| Contig layer | A parallel layer, never the headline: `contig_classification.py` labels assembly contigs against the reference and scores each tool per contig (count and length), with MCC, contig-level binning F1 (`contig_bin_f1_bp`), and the lengths of shared (`contigs_ambiguous_bp`) and unassigned (`contigs_unplaced_bp`) contigs. Its recall denominator is the summed length of contigs assigned to each plasmid, a contig-layer-only definition. |
| AMR placement | `score_amr_placement.py`: each curated AMR gene copy is matched by position; level 2 asks whether the bin holding it is matched to the gene's own plasmid, level 1 whether that plasmid shares a replicon type. Reported per gene class (`config/amr_gene_classes.tsv`) in `benchmark.amr_placement.tsv`. |

### 7.9 Bin agreement, assembly adequacy, copy number and truth quality

Added after reviewing three other repositories (PlasEval, plsMD, GAEMR). All are descriptive and none changes a ranking. PlasEval and plsMD have no licence file visible and GAEMR is GPL-2.0, so every item is reimplemented from the published definition or the idea; no code was copied.

| Item | Definition and where it comes from |
|---|---|
| `bestmatch_f1_bp`, `bestmatch_f1_count` (and precision, recall) | PlasEval's evaluation: each predicted bin is credited to the truth bin it overlaps most, each truth bin to the predicted bin that overlaps it most, **not one-to-one**; contig-weighted and base-weighted. It is the "best match" sensitivity analysis the scoring specification asks for and a cross-check of the one-to-one bin score. Shared (`AMBIGUOUS`) and misjoined (`CHIMERIC`) contigs are excluded and counted (`bestmatch_contigs_excluded`). |
| `bin_dissimilarity`, `dissim_split_cost`, `dissim_join_cost` | PlasEval's comparison: contig cost is length^`DISSIMILARITY_ALPHA` (0.5); extra and missing contigs, plus the cost of splitting each predicted bin into the cells it shares with truth bins and of joining cells into truth bins; normalised to [0, 1]. A **split** is a predicted bin spanning several plasmids (over-merging); a **join** is a plasmid spread over several bins (over-splitting). Repeated contigs are excluded (PlasEval pairs them by branch and bound; this layer does not). `benchmark.tool_agreement.tsv` gives the same dissimilarity between every pair of tools, so you can see whether tools agree with each other. `<tool>.plaseval.truth_bins.tsv` and `.pred_bins.tsv` are exported in PlasEval's input format (`plasmid`, `contig`, `contig_len`) so you can cross-check with the original. |
| `CHIMERIC` contig label | From GAEMR's scaffold-accuracy idea: a contig with a plasmid segment and a chromosome segment (each at least `--chimeric-min-segment`, 0.20, of it) that together cover it is an assembly misjoin, counted apart from `UNPLACED`. `contigs_chimeric` and `contigs_chimeric_bp` are in `scores.tsv`. The label table also gains `plasmids`, every truth plasmid a contig meets the coverage threshold on. |
| Assembly adequacy (`benchmark.assembly_adequacy.tsv`) | From plsMD's dataset gate: the share of truth plasmid bases the isolate's own short-read assembly contains (`plasmid_adequacy`), flagged below `MIN_ASSEMBLY_ADEQUACY` (0.90), with chimeric and unplaced shares and the assembly's N50 and GC. Report-only: a tool cannot recover what the assembler never built, which the recall ceiling and assembly-aware recall already handle. |
| Copy number (`benchmark.copy_number.tsv`) | From plsMD's plasmid copy number: for each matched bin, the length-weighted contig depth over the chromosomal depth estimate (long assembly contigs outside any bin), against the truth plasmid-to-chromosome long-read depth ratio. Reports `log2(predicted / truth)`. Needs SPAdes or Unicycler depth headers and `truth_long_read_depth.tsv` (written only when long reads are staged); otherwise the row says why. Matters for resistance-gene dosage. |
| Repeat content (`benchmark.repeat_content.tsv`) | From GAEMR's k-mer repeat statistics (k = `REPEAT_KMER`, 29): per truth replicon, the share of canonical k-mers repeated inside it, and for plasmids the share shared with the chromosome or other plasmids. `repeat_rich` marks 5% or more. It explains why contigs are shared and plasmids are hard to separate. |
| Truth depth anomalies (`RUN_TRUTH_DEPTH_ANOMALIES`, off) | From GAEMR's coverage-anomaly windows: windows of benchmark-read depth beyond `DEPTH_ANOMALY_Z` (3) robust SD of the replicon median, clustered by distance. A high region can be a collapsed repeat or an integrated element, a low one a deletion or misjoin in the truth. Needs minimap2 and samtools. Never edits the truth. |
| Origin-wrap handling | A circular replicon has no fixed start. Two query-adjacent alignment blocks that meet across the reference origin are a rotation, not a tandem duplication: `call_structural_variants.py` no longer calls one and tallies `origin_wraps`. Every truth replicon is assumed circular for this purpose. |

### 7.10 Weighted scorecard and grade bands

The report shows a weighted scorecard beside the leaderboard. It is another view of the same results, never the ranking: the pre-specified endpoints and the leaderboard are unchanged. Its metrics, weights and thresholds are in `config/scorecard.tsv`. The weights sum to 100.

| Id | Metric | Weight | Source |
|---|---|---|---|
| A1 | Nucleotide identity | 10 | `benchmark.accuracy.tsv`, weighted by aligned columns |
| A2 | Mismatch rate | 5 | `benchmark.accuracy.tsv` |
| A3 | Insertion/deletion accuracy (1 minus insertion and deletion rate) | 5 | `benchmark.accuracy.tsv` |
| A4 | SNP concordance | 10 | needs a truth variant set |
| B1 | Reference coverage | 10 | `scores.tsv` `recall` |
| B2 | Reconstruction completeness | 5 | `scores.tsv` `plasmid_recall_ge90` |
| B3 | Plasmid recovery rate | 5 | `scores.tsv` `plasmid_recall` |
| C1 | Structural accuracy (alignment-derived, unvalidated) | 8 | `benchmark.ngoc.tsv`, else the collinear fraction |
| C2 | Structural variant F1 | 7 | needs a truth variant set |
| C3 | Circularization accuracy | 5 | `scores.tsv` `complete_circular_plasmid_recall` |
| C4 | Repeat resolution | 5 | per-plasmid completeness of repeat-rich truth plasmids |
| D1 | Gene recovery | 5 | `scores.tsv` `amr_gene_recall` |
| D2 | Annotation concordance (coordinate-based, not orthology) | 5 | `alignment_blocks.json` |
| D3 | Functional element completeness | 5 | `benchmark.feature_preservation.tsv` |
| E1 | Runtime | 4 | `benchmark.performance.tsv` |
| E2 | Memory consumption | 3 | `benchmark.performance.tsv` |
| E3 | Reconstruction success rate | 3 | `benchmark.performance.tsv` |

**Score transform.** Each metric has four thresholds (excellent, good, moderate, floor) and a direction. The score is piecewise linear through excellent = 100, good = 85, moderate = 60, floor = 0, clamped to 0-100. For a higher-is-better metric a value at or above `excellent` scores 100 and a value at or below `floor` scores 0; a lower-is-better metric is the mirror image. Example for A1: 99.9 scores 100, 99.0 scores 85, 95.0 scores 60, 90 scores 0, and 99.45 scores 92.5.

**Grade bands.** A metric's band is excellent, good, moderate or poor by the thresholds themselves; a value on an edge takes the better band. The overall score is the weighted mean of the scores of the metrics that could be scored, with the weights renormalised: `overall = sum(w x score) / sum(w)` over scored metrics. The **scored weight share** is the weight of the scored metrics over the total weight; a share below 0.5 is marked provisional. Overall bands are 90 or more excellent, 75 or more good, 55 or more moderate, otherwise poor. A metric that cannot be scored is listed with the reason and its weight is left out, never counted as zero.

**Fixed and proposed.** Only the identity bands (A1: 99.9, 99.0, 95.0 percent, the stated definition) have status `fixed`. Every other scorecard threshold was `proposed` and was confirmed as it stands by the project owner on 16 November 2026 (`config/prereg_decisions.tsv`); the bands are changeable defaults in `config/scorecard.tsv`, and a change is recorded as a decision.

**A4 and C2 are `undefined`.** SNP concordance and structural variant F1 would need a truth variant set that the benchmark does not carry. No thresholds were invented for them: they have no bands, are shown as not available, and their weight (17 of 100) is excluded from the overall. The bands should be set once real values exist.

**Scenarios.** The scorecard can be restricted to subsets of samples, taken from `benchmark.scenarios.tsv`. They are not exclusive: one sample can be in several. *complex* is a sample tagged `multi_plasmid`, `large_plasmid` or `repeat_rich`; *annotated* is tagged `annotated`; *challenging* is tagged `low_depth` or has `read_quality_band` low; *simple* has plasmids, none of the complex tags, and read depth of at least 30x (a blank depth does not qualify). Each scenario scorecard states its number of samples, and fewer than `SCORECARD_MIN_SAMPLES` (5) is flagged *underpowered*: read it as an illustration. Runtime, memory and success rate are per-tool summaries and are not scored inside a scenario.

---

## 8. Ranking and statistics

### 8.1 Tracks and tasks

A leaderboard is produced for each (track, task). A long-read tool is never ranked against a short-read tool, and the three tasks are three different questions that are never ranked against one another (a tool would be scored zero on a task it does not attempt).

| Task (`evaluation_task`) | Question | Tools | Ranking metric |
|---|---|---|---|
| `binning_reconstruction` | are the existing contigs grouped into the right plasmids? | tools that group contigs (MOB-recon, gplas2, PlasBin-flow) | length-weighted binning F1 (`lw_bin_f1`) |
| `sequence_reassembly` | is the plasmid sequence produced, completely and accurately? | tools that produce plasmid sequences (plasmidSPAdes, Plassembler, Hybracter, plsmd) | isolate-level CPRR (`sample_cprr`) |
| `classification` | is this sequence plasmid-derived? | tools that label contigs (Platon, geNomad, PLASMe, ...) | base-level F1 |

The task is read from the registry's `evaluation_task` column, not inferred from `binning_capable` (which only says whether the output is a set of per-plasmid units that the bin metrics can score: yes for binning and reassembly, no for classification).
Before this change plasmidSPAdes was ranked as a classifier and Plassembler, Hybracter and plsmd shared one track with the binners; that conflation is fixed. From short reads complete recovery is rare, so a reassembler's CPRR can floor out; binning F1 is reported beside it.

### 8.2 The headline

1. **Reference standard.** Only samples with reference tier ≤ 2 whose reference is independent of the benchmark reads (section 4.4) enter the primary analysis. If none qualifies, or they come from fewer than `HEADLINE_MIN_CLUSTERS` independent clusters, the primary analysis is **unavailable**: the same numbers are computed on all samples but labelled provisional everywhere, never silently promoted to the headline.
2. **Shared samples.** Each tool is ranked on the samples that every ranked tool has, so a tool cannot benefit from failing on hard isolates. If the tools share none, each uses its own samples and `ranking_basis` says so.
3. **Species balance.** The ranking score is the mean of per-species means over species with at least 20 independent clusters, so one over-represented species cannot dominate. Smaller species are described only. With no qualifying species the pooled mean is used and the basis column says so.
4. Ties rank by tool name, so the order never depends on row order.

### 8.3 Failures

A tool run that failed (`tool_status.tsv`) on a plasmid-bearing sample scores 0 for that tool. A tool that failed on **every** sample still gets a leaderboard row (score 0), in its own track, ranked last. A sample missing for any other reason (no status, skipped, scoring failure) is removed from every tool's ranking.

Exit codes 124 (timeout) and 137 (SIGKILL, the usual out-of-memory kill) are classed as **resource failures**: the machine ran out of time or memory, which says little about accuracy. By default they score 0 like any failure. `aggregate_results.py --resource-failures exclude` drops such samples from every tool's ranking instead. Either way `n_failed_resource` is reported.

**Outcome states.** Every run ends in one state, counted per tool in `benchmark.outcome_states.tsv` and the report: completed, reused, failed (tool), failed (resource), infrastructure failure, or not applicable (skipped). An **infrastructure failure** (exit 125, 126 or 127: the container or command never started; or a full disk) says nothing about the tool, so it is recorded as `infrastructure_failure`, never scored, and should be rerun. A failed run is retried `TOOL_RETRIES` times (default 1; timeouts and out-of-memory kills are not retried), and `TOOL_TIMEOUT_SECONDS` gives every tool the same wall-time budget. Exit code, failure class and attempts are columns of `tool_outcomes.tsv`; `tool_status.tsv` keeps its fixed schema, and aggregation falls back to the exit code in its `reason` text for older results.

### 8.4 Uncertainty

| Procedure | Detail |
|---|---|
| Interval | `PLASBENCH_CI_METHOD` (default `cluster_t`; for a species-balanced, stratified mean `PLASBENCH_CI_METHOD_STRATIFIED`, default `bootstrap_t`, see section 8.4): a cluster-robust standard error of the mean (CR1, with the small-sample factor G/(G−1)) and a Student t critical value on G−1 degrees of freedom; with species strata, the macro mean's variance is the sum of the strata variances over S², on the summed degrees of freedom. Reported only with at least 5 values and 5 independent clusters. The method is recorded in the leaderboard (`ci_method`), the comparisons and the headline design table. `percentile` (the earlier 1,000-resample cluster percentile bootstrap) and `bootstrap_t` (the studentized cluster bootstrap) remain available. Why `cluster_t`: see *Interval calibration* below. |
| Pairwise comparison | Two-sided sign-flip permutation test on paired per-sample differences (10,000 permutations, fixed seed), flipping whole clusters together; at least 6 independent clusters (with 5 the smallest attainable two-sided p is 0.0625, which can never reach 0.05). Up to 12 clusters every sign pattern is enumerated (an exact p-value, no random numbers); above 12 the 10,000-permutation estimate is used. `permutation_method`, `min_attainable_p` and `p_status` (ok / underpowered / not_estimated) are written beside every p-value. |
| Multiplicity | Holm correction across all pairs within one (track, task). |
| Wilcoxon signed-rank | Reported beside the permutation test, never replacing it: exact for up to 25 non-zero differences (conditional on ties), normal approximation with continuity correction above; zero differences dropped; Holm-adjusted (`wilcoxon_p_value_holm`). |
| Equivalence | `equivalent = yes` when the mean difference and its interval lie inside ±`SMALLEST_DIFFERENCE` (0.05); `not_assessed` without an interval, because a small mean difference with no interval is not evidence that two tools perform alike. |
| Effect status | Read from the estimate and its interval first, with significance beside it: `equivalent` (the whole interval within ±0.05), `practically_different` (the whole interval beyond +0.05 or −0.05), `different_size_unclear` (excludes 0 but reaches inside ±0.05), `inconclusive` (includes 0 and reaches beyond ±0.05: neither difference nor equivalence is shown), `not_assessable`. `testable` says whether a permutation test was possible. A non-significant comparison is never reported as equal performance. |
| `significant_vs_runner_up` | Whether the top tool's Holm-adjusted p-value against the runner-up is below 0.05. It describes the cohort, not the field. |
| Guard | Aggregation refuses to rank samples derived from the same genome (for example depth-ladder runs), because that would shrink the interval falsely. |

With few independent clusters the output is `not_assessed`, by design. Treat blank intervals as information, not as an omission.

**Interval calibration.** `python/simulate_validation.py` simulates paired differences with between-study variation, correlated isolates, unequal study sizes and missing observations, and measures the coverage of all three interval methods on the same data, together with the permutation test's type-I error and power, a species-stratified case and the family-wise error of Holm-adjusted pairwise tests among tools that do not differ. The full run (`--mode full`, 1,000 replicates per scenario, seed 20261114; the table is `docs/validation/stats_validation_full.tsv`) gives, for a nominal 95%: with balanced studies (6 to 30), a strong study effect, one isolate per study or two species strata, the cluster t interval covers 94-97% while the percentile cluster bootstrap covers 83-93% (it is too narrow, most of all with few studies); the studentized bootstrap is close to the cluster t (93-96%) but has no stratified form. With **unbalanced study sizes and missing isolates every method under-covers**: cluster t 91-93%, studentized bootstrap 92-95%, percentile 88-92%. Those rows are reported as *below nominal*: read intervals from a cohort whose studies differ greatly in size as somewhat optimistic. The sign-flip test's type-I error is within tolerance in every scenario, and Holm-adjusted pairwise tests among tools that do not differ keep the family-wise error at 4.7% (6 comparisons, 12 studies) and 4.9% (28 comparisons, 20 studies). The default is therefore `cluster_t`; run the simulation again (`plasbench analysis simulate-validation --mode full`) after changing a method.

**Holm and few clusters.** With 28 pairwise comparisons even 12 independent clusters cannot give a Holm-adjusted p below 0.05 (`holm_min_attainable_p` says so per comparison). That is why the effect, its interval and the effect status are the primary reading of a comparison, not its p-value.

### 8.5 How fragile is the ranking?

`python/rank_sensitivity.py` (stage 6; `RUN_RANK_SENSITIVITY=0` skips it) writes `benchmark.rank_robustness.tsv`. Per track it re-scores every PAF already on disk with one filter changed at a time (MAPQ 0 and 30, identity 0.80 and 0.95, query coverage 0, minimum alignment length 100 and 500 bp) and re-ranks under strict F1, per-plasmid recovery (50% and 90% completeness) and the length-weighted binning F1 (the short-read headline endpoint). It also re-ranks the correct plasmid reconstruction rate (CPRR, the long-read and hybrid headline) at coverage and bin-share thresholds 0.80, 0.90, 0.95 and 0.99 from `benchmark.cprr_threshold_sweep.tsv`; those rows are compared with the pre-registered 0.95 ranking (the `compared_with` column), not with the F1 baseline. For each variant it reports each tool's mean, rank, change from baseline, **Kendall's tau** against the baseline order, and whether the top tool is unchanged. A first place that does not survive a defensible change of filter is not a finding. It uses the samples that have a PAF, so failure-as-zero is not applied, and it warns if its recomputed baseline differs from `scores.tsv`.

Further axes: the two non-primary **labelling schemes** (`scheme:nonchromosomal`, `scheme:evidence`, each re-scored against its own truth file), `min_contig=500` (predicted records under 500 bp ignored), `micro_f1` (bases pooled), `public_only` and `in_house_only` (isolates with or without an NCBI sequence report), `grade_c_excluded`, and the metrics MCC, F2, F0.5 and the contig-layer F1s.

### 8.6 Does per-isolate recommendation add anything?

`python/evaluate_recommender.py` (stage 6, `RUN_RECOMMENDER_EVAL`) compares five ways of choosing a tool for a held-out isolate against the single best tool, using the tools of one task (`--task`, default `binning_reconstruction`): the best tool in its organism, and three nearest-neighbour arms on truth-free dataset features -- by the numeric features alone, among same-species isolates only, and species first, then genus, then Gram group. Distances use robust scaling (median and MAD) and charge a feature one isolate has and the other lacks. An isolate farther from the training data than the training isolates are from each other is **out of range** and is not recommended from neighbours (the arm abstains to the single best); every neighbour recommendation records the spread of the neighbours' scores and how many studies they come from (`benchmark.recommender_knn.tsv`). The same arms are evaluated under five holdouts that answer different questions -- one isolate, one study, one clonal group, a study together with every isolate clonal with it, and one species (`benchmark.recommender_holdouts.tsv`) -- and an arm is enabled only when it adds value under leave-one-study-out **and** under the strictest design the run can build. `benchmark.recommender_sensitivity.tsv` shows how the numeric arm moves with K, the scaling, the missingness penalty, abstention and each feature left out, and `benchmark.recommender_feature_correlation.tsv` flags features that carry the same information (for example N50 and contig count). The ridge model (`fit_recommendation_model.py`, off by default) is activated only when this evaluation shows that per-isolate choice beats the single best tool out of study, and only when its out-of-study 90% prediction intervals cover at least 80% (calibration, assessed separately from accuracy).

The organism arm uses the leave-one-study-out folds. In each fold the recommender picks the best training tool in the held-out isolate's organism (falling back to the single best training tool). On each held-out isolate it reports **regret** (best tool's F1 minus the recommended tool's), the near-optimal rate (regret ≤ `NEAR_OPTIMAL_MARGIN`), top-1 rate, Kendall's tau between training and held-out rankings, the single best tool's regret and the **gap closed** (1 − recommender regret / single-best regret), for F1, F2 and F0.5. When the oracle gap (mean best score − mean single-best score) is below `ORACLE_GAP_FLOOR` the verdict is `benchmark_only`: report the leaderboard and do not recommend per isolate. `evaluate_warnings.py` scores every existing warning (cohort QC outliers, the assembly QC gate) by PPV, sensitivity and firing rate against failed recommendations (regret > `RECOMMENDATION_FAILURE_REGRET`); where a warning's validity limit applies it says *could not be applied*. `leave_taxon_out.py` repeats the regret analysis holding out one genus or phylum at a time; isolates with `split=holdout` stay locked until they are evaluated once with `--confirm-holdout`.

---

## 9. Truth quality and leakage controls

| Risk | Control | Where |
|---|---|---|
| Truth labels wrong or uncertain (chromids, integrated plasmids, mislabels) | Evidence labels; ambiguous replicons set aside; `REVIEW` for unresolvable sequences. | Sections 4.3 to 4.5 |
| Truth not trustworthy because of how it was built | Reference tiers; tier 3 excluded from the headline and shown as a sensitivity analysis. | `benchmark.truth_provenance.tsv`, `benchmark.reference_tiers.tsv` |
| Recovery may depend on whether the plasmid is already in a public database | `plsdb_novelty.py` (stage 6 when a PLSDB FASTA exists: `RUN_PLSDB_NOVELTY` auto/off, `PLSDB_FASTA`, `NOVELTY_KNOWN_COVERAGE` 0.80, `NOVELTY_KNOWN_IDENTITY` 0.95, `NOVELTY_RELATED_COVERAGE` 0.30): each truth plasmid is classed known, related or novel by the best PLSDB record (minimap2 asm20) and recovery is compared across classes, with the gap to known and a study-clustered interval. Novel is relative to the PLSDB release used. Descriptive. | Report section "Novelty against PLSDB"; `benchmark.plsdb_novelty*` |
| Plasmid size, repeats, replicon family, species and data age are confounded in one-factor breakdowns | `performance_drivers.py` (stage 6, `RUN_PERFORMANCE_DRIVERS` 1/0): one model per tool of per-plasmid completeness on size, repeats, replicon family, resistance genes, species, read depth, arm and PLSDB novelty; cluster-robust (CR1) intervals with t on studies - 1 degrees of freedom, "supported" only beyond an interval widened for the number of terms and with a stable sign across study resamples; not estimable under 30 plasmids or 5 studies. Associations, not causes. | Report section "Performance drivers"; `benchmark.performance_drivers.*` |
| False-positive plasmid calls could not be measured on real isolates | Plasmid-free negative controls (`negative-controls-v1`, `discover_plasmid_free.py`) scored through the zero-plasmid path; a control row must have an assembly that declares no plasmid (`control_type=plasmid_free` in `validate-cohort`). | `cohorts/README.md` |
| A result cannot be justified against published work | Publication cohorts with the papers' own outcomes; `compare-published` (stage 6 runs it when the sheet holds published isolates; `RUN_PUBLISHED_COMPARISON`, `auto` or `off`) matches by BioSample, keeps studies apart and counts a published value PlasBench could not match as "published only", never zero. Descriptive: never changes a score or ranking. | `docs/PUBLICATION_COMPARISON.md`; report section "Comparison with published outcomes" |
| Tools may have seen the truth genomes (database or training overlap) | Date screen: each truth assembly's public date (assembly or first read, `LEAKAGE_DATE_BASIS`) against each tool's database release date, or one fixed `LEAKAGE_CUTOFF_DATE`. | `flag_database_overlap.py`, `benchmark.database_overlap.tsv` |
| Non-independent isolates | Clusters by study and clone. | Section 4.6 |
| One species dominating | Species-balanced headline. | Section 8.2 |
| Sampling and repeats limit what any tool can score | Recall ceiling. | Section 7.3 |
| Reads used to polish the truth | `base_level_metrics_valid`; CPRR identity criterion applied only where valid. | Section 4.4 |
| Isolate difficulty confounds the comparison | Benchmark-only descriptors: assembly-graph dead ends, plasmid-to-chromosome depth ratio, plasmid-to-chromosome Mash distance (`RUN_DIFFICULTY_FEATURES`, off by default). | `compute_difficulty_features.py` |
| Cohort outliers | Robust z-score flags (advisory). | `benchmark.cohort_qc_flags.tsv` |
| Which labels count as truth | Pre-registered Scheme 3 (NCBI `assigned_molecule_location_type`, pinned by the sequence report's SHA-256) scores the headline (`TRUTH_LABEL_SCHEME=ncbi`); Scheme 1 (non-chromosomal) and the evidence scheme are re-ranked as sensitivity analyses. Isolates without an NCBI record are marked `not_applicable:<truth_source>`. | `benchmark.label_schemes.tsv`, `benchmark.label_scheme_summary.tsv` |
| Truth plasmid closed as a tandem multimer (dimer, trimer, up to 6 copies) | `detect_dimers.py` compares the k equal parts and reports the largest copy number (`copies`); with `COLLAPSE_DIMERS=1` the monomer is scored (original kept as `reference.precollapse.fna`), otherwise it is flagged and AMBIGUOUS under the evidence scheme. | `<sample>/truth.corrections.tsv` |
| Truth quality | Grade A (tier 1 and `same_extraction=yes` declared), B (other tier 1 and tier 2), C (tier 3); `grade_c_excluded` is a rank-sensitivity axis. | `benchmark.truth_provenance.tsv` |
| A mixed or contaminated assembly | Assembly QC gate (size, GC spread across long contigs), advisory, before operational ranking and for every cohort assembly. | `benchmark.assembly_qc.tsv`, `<sample>/assembly_qc.tsv` |

**The database-overlap screen is only as good as its inputs.** It needs `database_release_date` filled in for each tool in `config/tool_database_releases.tsv`; until then every database-using pair is `unknown`. When no pair can be judged, the leaderboard (stderr, Markdown and HTML) says explicitly that **leakage was not assessed**, instead of showing 0 / 0 / blank. It is a date-based screen, not proof that a genome is or is not in a database, and it does not measure sequence-level similarity to a tool's training data.

---

## 10. Long-read and hybrid tracks

Long reads play two distinct roles: as the **truth** (every run) and as a **reconstruction input** for the five long-read and hybrid tools. A tool given the reads its own truth was built from is scored against its own input, so PlasBench refuses by default.

**The circularity guard** (`long_read_truth_eligible` in `scripts/lib.sh`): a tool whose registry entry says `requires_independent_long_read_truth = yes` runs on a sample only if

- the sample sheet declares `truth_independent_of_long_reads` as yes/true/1, or
- the per-tool override `<TOOL>_ALLOW_CIRCULAR_TRUTH=1` is set (the override is recorded in `tool_status.tsv`).

A missing or blank value is treated as "assume circular", by design. Skips are logged with a `circular truth:` reason. Eligible long-read cohorts are those with truth independent of the reads, held-out long reads, or simulated data. `self_assembled_hybrid` truth can never qualify.

**Related experiments**

- **Depth ladder** (`plasbench depth-ladder`, `depth-report`): subsamples paired reads with `seqtk` (default 20, 40, 80, 160×; fixed seed) to separate a weak tool from too little data. Rungs are correlated, so they are refused as a headline leaderboard.
- **Read-quality ladder** (`read-quality-ladder`, `read-quality-report`): filters long reads by length and mean quality (Filtlong) for the long-read and hybrid tracks.
- **Simulated reads** (`truth_source=simulated`): a real reference with reads simulated at a declared depth, seed and error model. Short-read depth is uniform across all replicons, a documented simplification.

---

## 11. The metagenomic track

A separate, experimental track for mixed communities (wastewater, gut, environmental). It does not reuse isolate truth and its results are never compared with
isolate results. Full detail: [docs/METAGENOMICS.md](METAGENOMICS.md); definitions and sources: [docs/METAGENOMIC_STANDARDS.md](METAGENOMIC_STANDARDS.md).

- **Truth**: per contig, `plasmid`, `chromosome`, `virus` or `unknown`; shared sequence may belong to several plasmids. Built from complete references by alignment, or supplied.
- **Reconstruction**: one-to-one bin matching; precision, recall and F1 by contig count and bp; near-complete and medium-quality plasmids; AMBER-style purity, completeness and ARI; false positives.
- **Classification**: per-class metrics, macro F1, MCC and average precision; never pooled with reconstruction.
- **Statistics**: within one regime, truth status and comparison group only; intervals from 5 independent units, paired tests from 6; missing and failed runs counted.
- **Workflow**: assembly, truth, tools, scoring and report through `plasbench run --mode meta`. Several adapters have not been run on real data.
- **BMock12 control**: a real 12-strain mock with source-genome truth only. It measures plasmid **false positives**, never recall, precision or ranking.
- **Limits**: no real plasmid-positive truth is shipped; the real community sheets are review lists.

---

## 12. Operational mode: using the evidence

Operational mode helps a laboratory apply benchmark evidence to a **sample that has no truth**.

- `plasbench reconstruct --sample ID --sra RUN` runs stage 1 (reads only), assembly, and exactly **one** tool, chosen as the evidence-gated recommendation for the sample's organism, then Gram group, then overall, or given with `--tool`. The output is always flagged `truth_available: false` and `confidence_tier: confirmation_required`.
- `plasbench select-candidates` creates the recommendation tables (`benchmark.recommendations.tsv`, `benchmark.stratified.tsv`) and copies the best **already-generated** prediction for each benchmark sample into `selected_candidates/<sample>/` with a `selection_report.json`. `plasbench select-unknown` applies those tables to a sample without truth. No consensus is fabricated and no tool is re-run.
- **Evidence gates**: a method is recommended for a stratum only with at least 5 samples and at least 80% coverage (`RECOMMENDATION_MIN_SAMPLES`, `RECOMMENDATION_MIN_COVERAGE`). A method tested on a small subset cannot become a recommendation.
- **Decision profiles** change only the ranking, never eligibility: `accuracy_first` (default), `amr_surveillance`, `rapid_screening`, `amr_context` (needs curated AMR truth, and falls back visibly otherwise).
- **Recommendation model** (`RUN_RECOMMENDATION_MODEL`, off by default): a small ridge regression of F1 and plasmid recall from isolate features. It runs only when leave-one-study-out validation shows at least 5% improvement over a per-tool baseline, with at least 3 studies and 20 samples; otherwise every script behaves as if it did not exist. Its inputs are truth-free by construction: the read depth measured from the reads, the statistics of the isolate's own short-read assembly (GC, N50, contig count, size) and organism metadata (tool, organism, Gram group). The truth's plasmid size and count and its AMR annotation are known only in a retrospective benchmark, so `python/recommendation_model.py` bars them (`TRUTH_DERIVED_FIELDS`, `assert_truth_free`) and `load_model` refuses a model fitted with them (refit with this release). It is not meaningful on the shipped public cohorts.

**Nearest-reference screen (experimental, unvalidated; off by default).** `RUN_PLASMID_NOVELTY_CLASSIFICATION=1` reports how close each predicted record is, by Mash distance, to a 16-plasmid curated set. Calls are `close_reference_match`, `no_close_reference`, `insufficient_reference`. It is **not** a test of whether a plasmid is novel, and a Mash distance of 0.05 is not "95% similar" for plasmids: two equal-size sequences sharing about 35% of their k-mers reach it, and an exact piece under about 21% of a reference falls outside it. The result is shown in the report with its caveat. See [docs/OPERATIONAL_SELECTION.md](OPERATIONAL_SELECTION.md).

---

## 13. Outputs and how to read them

### 13.1 The files

| File | Contents |
|---|---|
| `results/scores.tsv` | One row per (sample, tool): the base-level, plasmid-level, bin-level and diagnostic columns (13.2). |
| `results/benchmark.leaderboard.tsv` / `.md`, `benchmark.<track>.leaderboard.*` | The ranked results, per (track, task). |
| `benchmark.paired_comparisons.tsv` | Pairwise differences, intervals and Holm-adjusted p-values. |
| `benchmark.species.tsv`, `benchmark.reference_tiers.tsv`, `benchmark.headline_design.tsv` | Per-species means, tier sensitivity, the ranking metric and basis. |
| `benchmark.rank_robustness.tsv` | How the ranking moves under changed scoring choices (8.5). |
| `benchmark.database_overlap.tsv` | Samples whose truth predates a tool's database. |
| `benchmark.truth_provenance.tsv`, `benchmark.clonal_groups.tsv` | How each truth was built, and the clusters. |
| `benchmark.recovery_by_replicon.tsv` | Descriptive recovery by replicon and MOB type. |
| `benchmark.cohort_qc_flags.tsv` | Outlier flags. |
| `benchmark.recommendations.tsv`, `benchmark.stratified.tsv`, `selected_candidates/` | Operational recommendations and selected predictions. |
| `benchmark.recommendation_validation.tsv` | Leave-one-study-out check of the recommendation. |
| `benchmark.report.html` | The interactive report (13.3). |
| `run_manifest.json` | Provenance (section 14). |
| `download_status.tsv`, `assembly_status.tsv`, `tool_status.tsv`, `score_failures.tsv` | What did not work, and why. |
| `results/<sample>/` | Predictions, PAFs, per-plasmid tables, bin matches, CPRR rows, PR curves, structural events and visualisation JSON. |
| `data/<sample>/` | Reference, truth tables, labels, features, reads, assembly. |

### 13.2 The `scores.tsv` columns

- **Identity**: `sample`, `tool`, `analysis_track`.
- **Confusion matrix**: `true_plasmid_bp`, `TP_bp`, `FP_bp`, `FN_bp`.
- **Predicted-sequence accounting**: `mapped_pred_bp`, `unambiguously_mapped_pred_bp`, `unmapped_pred_bp`, `off_truth_pred_bp`, `ambiguously_mapped_pred_bp`, `predicted_record_count`.
- **Plasmid-level and AMR**: `true_plasmid_count`, `recovered_plasmid_count`, `plasmid_recall`, `true_amr_gene_count`, `recovered_amr_gene_count`, `amr_gene_recall`, circular-plasmid counts and recalls.
- **Alignment accounting**: `alignment_total`, `alignment_retained`, `filtered_alignment_count`.
- **Headline base-level**: `precision`, `recall`, `f1`.
- **Negative controls**: `isolate_specificity`, `chromosome_fp_bp`, `fp_predicted_record_count`.
- **Graded recovery**: the `_ge50`, `_ge90` and complete-circular columns.
- **Diagnostics**: `redundant_pred_bp`, `strict_precision`, `scorable_plasmid_bp`, `recall_ceiling`, `ceiling_adjusted_recall`.
- **Binning**: `bin_precision`, `bin_recall`, `bin_f1`, `matched_bins`, `unmatched_bins`, `missed_plasmids`, `split_events`, `merge_events`, `contaminated_bins`, `chromosome_aligned_bp`, `repeat_ambiguity_bp`, `bin_total_mapped_bp`, `contamination_fraction`, `nmi`, `variation_of_information`, `perfect_reference_recovery`, `strict_reference_reconstruction`, `lw_bin_precision`, `lw_bin_recall`, `lw_bin_f1`, `cprr_plasmids`, `cprr_correct`, `cprr_correct_without_identity`.
- **Threshold-free**: `pr_auc`, `pr_n_thresholds`.
- **Bin agreement and contig misjoins** (section 7.9): `bestmatch_precision_bp`, `bestmatch_recall_bp`, `bestmatch_f1_bp`, `bestmatch_f1_count`, `bestmatch_contigs_excluded`, `bin_dissimilarity`, `dissim_split_cost`, `dissim_join_cost`, `contigs_chimeric`, `contigs_chimeric_bp`.

Blank always means "not defined or not assessed", never zero.

### 13.3 The HTML report

**Download the best reconstruction of an isolate.** In the plasmid matrix of the Summary each isolate has a small FASTA button. It downloads the isolate's selected reconstruction when the report is open inside its results folder, and is greyed out (with the reason) when the report has been moved away from its results or no reconstruction was selected for that isolate.

**Tool validation and database provenance.** Two things stand behind a tool's score: its adapter and its database. Each tool has a *validation tier*: **real binary checked** (a weekly workflow runs the real tool on a known plasmid and validates what comes out: exit codes, the adapter's files, that contig names survive, a missing database named before the run), **adapter tested** (the adapter is tested against recorded or stand-in output; the real binary has not been checked) or **untested**. No tool is `real binary checked` until a reviewed workflow run says so. Each database has a version, source, release date and checksum; a blank is *not recorded*, never a guess, and a checksum is filled in only from a real download (`python python/database_provenance.py checksum PATH`). Both are shown in *Truth plasmids in tool databases* and recorded in `run_manifest.json`.

**AMR plasmid context.** Placing a resistance gene on the right plasmid is not the whole story. Beside the placement the report gives the **flank context** of each recovered copy (how much of the 1 kb on either side the same record covers: was the gene recovered with its surroundings or as a fragment), whether two copies that share a plasmid were **kept together** by the tool, and **AMR-PRR**: of the plasmids that carry a curated AMR copy, the share whose copies are all on the right plasmid and that were also reconstructed correctly. All three are reported, not ranked, and rest on curated truth. **How a gene is attributed depends on what the tool outputs.** A binner's bins are matched one-to-one with the plasmids (a plasmid is one bin, so a fragmented plasmid leaves the other bin wrong). A classifier's or reassembler's records are each attributed to the plasmid they overlap most, so two contigs that each carry a resistance gene of the same plasmid are both correct: that is gene-recovery credit, not evidence that the tool linked the genes. AMR-PRR and the pairs-kept-together figure need a plasmid-level reconstruction, so a classifier has neither (the report says "not applicable (classifier)"). A draft derived from reference annotation (`derive-amr-truth`) is not curated: it becomes truth only after you review it and run `plasbench promote-amr-truth` with your name, the database version and the explicit confirmation.

**Complexity, outcomes, maps and evidence.** *Does isolate complexity explain performance?* plots each tool's F1 on each isolate against isolate characteristics (each marked knowable without a reference or needing it) with a rank correlation only when there are at least five isolates; with few isolates it describes the data and does not show cause. The plasmid matrix has an outcome view (perfect, partial, fragmented, merged, missed; not assessable when a tool wrote no bins). The circular maps shade each tool ring by the identity of the aligned stretch and bracket resistance regions (resistance genes within 5 kb); identity is alignment-derived. The recommendation comes with an evidence panel (expected performance, independent studies, reference quality, dataset similarity, uncertainty, and why a recommendation is withheld). The 3D landscape can size or colour points by true- or false-positive bases.

**The radar fingerprint.** *Fingerprint of each tool* draws, per analysis track, one polygon per tool over seven axes: accuracy (F1), recovery, reconstruction (CPRR), structure (SV-PRR), verified sequence (one minus the unmapped predicted share), efficiency (the runtime score) and reliability (share of isolates completed), each 0 at the centre to 1 at the rim. It is a view of the numbers the heatmap holds, not a score: polygon area ranks nothing, an axis that is not available is skipped rather than drawn as zero, and the table beneath the chart is the record.

**The tool x metric heatmap.** *Performance of every tool across every metric* shows each tool (rows, one block per analysis track) against every scorecard metric and the leaderboard metrics, with the number in each cell and colour for how good it is (modes: raw, scorecard score, rank, z-score; optional clustering and significance rings). The leaderboard family includes F1, MCC, binning F1, CPRR, SV-PRR and the predicted-sequence burden (unmapped, off-truth, multi-mapped shares and the precision gap; lower is better, colour flipped). A blank cell is 'not available', never zero.

**Three ways of choosing a tool.** Besides the single best tool and the organism recommender, the evaluation tries a **feature-conditioned** choice: the tool that did best on the most similar training isolates, judged only by features knowable without a reference (depth, read quality, the isolate's own assembly). All three run over the same leave-one-study-out folds. For each the report gives regret, top-1 and near-optimal rates, how much it improves on the single best tool and in how many studies, how well its predicted score matches the realised score (calibration) and how often it would abstain (predicted score under the floor). An arm is said to add value only when it beats the single best tool on average and in a majority of at least three studies; with fewer studies it is 'not assessed'. The feature-conditioned arm is an evaluation only: nothing recommends with it unless this verdict says it adds value.

**Dataset characteristics.** `benchmark.dataset_features.tsv` (built by `characterise_dataset.py`) has one row per isolate and composes what the pipeline already measures: organism, Gram group, read depth and quality, the isolate's own assembly (size, contigs, N50, GC) and, from the reference, its plasmid count, repeat content and difficulty signals. Each column is marked as knowable without a reference (**truth-free**: the only kind a live recommendation may use) or as needing the reference (**truth-derived**: shown to explain results, never a model input). It is the input for the dataset-aware recommender comparison and the complexity figures. A value that was not measured is blank, never zero.

**SV-PRR.** CPRR leaves order, orientation and circularity out on purpose (its definition is pre-registered). SV-PRR (`sv_prr`, beside CPRR in the leaderboard) counts a truth plasmid only when it meets every CPRR criterion and no alignment-derived structural call (inversion, relocation, deletion, insertion, duplication, chimeric junction) touches it; rotations of a circular plasmid are not calls. It is reported, never ranked, and is as unvalidated as the calls: a call can be a tool misassembly, a real rearrangement in the isolate or a reference error, and there is no read or graph support.

**The burden of unverified predicted sequence.** Precision does not charge predicted bases that never aligned (they are not false positives in the permissive precision). The leaderboard therefore also carries, pooled over the isolates, `unmapped_fraction` (predicted bases with no retained alignment), `off_truth_fraction` (aligned only off the labelled truth), `ambiguous_fraction` (mapped bases that align to both a plasmid and a chromosome: a conflicting molecular assignment; blank when the ambiguity alignment, `REPORT_MAPPING_AMBIGUITY`, was not made) and `precision_gap` (permissive minus strict precision). They sit beside strict precision in *Ranking confidence*; none changes a rank. A blank value means the scores did not carry the column.

**The metric registry and the evaluation ladder.** Every metric PlasBench reports is listed in `config/metrics.tsv` (loaded and validated by `python/metric_registry.py`) with what the definition leaves out: its rung, the tool types it can score, what it needs, whether it ranks tools or is only reported, how well it is grounded (a published definition, defined by PlasBench, an unvalidated estimate, or not available), the table and column that hold it, its scorecard id and the section that shows it. The wording of each definition stays in the glossary; a test (`test/test_metric_wiring.py`) checks the two against each other and against the demo output, so a metric cannot be added to one and forgotten in the other. The rungs are five different questions, asked in order: **Detection** (did the tool identify plasmid-derived sequence: F1, MCC), **Sequence recovery** (how much of each reference plasmid: plasmid recall, completeness), **Binning** (were the right contigs put together: length-weighted binning F1, split, merge), **Sequence reconstruction** (does the plasmid match in sequence and structure: CPRR, identity, NGOC) and **Biological validity** (were resistance genes kept, in the right plasmid: AMR recovery and placement). Computational efficiency sits beside the ladder. A tool can do well on one rung and badly on the next. The report's *Classification and reconstruction metrics* section lists the ladder and states its gaps: today no metric on the sequence-recovery or biological-validity rungs is used for ranking, and nothing on the biological-validity rung rests on a published definition.

**More truth audits.** Beside its finding, each audited truth sequence carries flags: integrated_plasmid_candidate, chromid_candidate, secondary_chromosome (>= `CHROMID_MIN_BP`, default 350 kb), large_plasmid (>= `LARGE_PLASMID_BP`, default 500 kb), multi_replicon_plasmid, marker_free_plasmid, multimer_<k>x, collapsed_repeat_candidate and low_depth_region. They mark chromid and integrated-plasmid candidates, very large plasmids, fusions, tandem multimers (dimers and higher) and read-depth anomalies for review; they never relabel a sequence or change a score. A second table lists the benchmarked tools whose database is the same as, or may overlap with, the database that labelled the truth (MOB-suite tools share the MOB-typing evidence): a tool can agree with the truth through shared evidence. The size thresholds are pre-registered as proposed. The effect of excluding the ambiguous sequences is the `evidence` label scheme in the ranking-sensitivity table.

**Are the intervals and tests calibrated?** `python/simulate_validation.py` (`plasbench analysis simulate-validation --mode smoke|full`; `RUN_STATS_VALIDATION=1` for stage 6) simulates paired differences with study-to-study differences, correlated isolates, unequal study sizes and missing observations, runs the report's own interval and permutation functions on them and measures interval coverage (nominal 95%), the rejection rate at 0.05 (the type-I error when the true effect is 0, the power otherwise) and how often either could be estimated at all. The results table is under *Sensitivity, power and reproducibility*. **Finding from the first smoke runs:** the percentile cluster bootstrap under-covers with few independent studies (coverage roughly 0.85 to 0.94 across the smoke scenarios, standard error about 0.03, mostly below 0.95), so the leaderboard intervals are optimistic for cohorts of that size; the sign-flip test kept its type-I error near 0.05 in the same runs. A smoke run (100 replicates) only exposes gross failures; the full run (1,000) is the evidence. The simulation does not change a score or a rank.

**Statistics validation.** The committed full run (docs/stats_validation/, 86 scenario rows, 1,000 replicates each, production resampling counts, seed 20261114, all three interval methods and the leaderboard rule) found: the paired tests and the Holm adjustment are calibrated in every structure; the cluster-robust t interval covers 94-96% of a nominal 95% with balanced or moderately unbalanced studies but only 64-79% when one study holds about 60% of the isolates or two hold 80%. The leaderboard therefore falls back to the percentile cluster bootstrap when one study holds more than 30% of the isolates (`PLASBENCH_DOMINANT_SHARE`), which lifts coverage there to 87-91%: better, still below 95%. A dominant species (stratified) reaches 88-93%. No method is adequate for every structure, so the statistical procedures stay provisional and intervals from a cohort dominated by one or two studies are optimistic. The report's Statistical validation tab shows the status, a table by number of independent studies and every scenario; see docs/STATS_VALIDATION.md.

**Reference quality and evaluation independence are separate questions.** *Quality* is how far the reference itself can be trusted (validated, partially validated, provisional: tier 1, 2, 3). *Independence* is whether the reference is independent of the evidence the benchmarked tools use: independent (long-read-first, polished with no reads or reads independent of the benchmark), partially independent (long-read-first structure, polished with the benchmark's own reads, so the bases are not independent), dependent (short-read-first hybrid: truth and tools share the Illumina assembly graph) or unknown (never assumed independent). A tier-2 reference can be fully independent (cohort tier B, labels not checked) and then qualifies; a tier-1-looking reference that is not independent does not. The tiers stay for reporting; they are no longer the only eligibility mechanism. The report's Headline design tab shows both columns and a per-tool sensitivity table by independence class.

**Three populations.** Primary: independent references within the tier limit (`HEADLINE_INDEPENDENCE`, default `independent`). Sensitivity 1: plus partially independent references (`independent_or_partial_references` in the rank-sensitivity table). Sensitivity 2: every reference, including dependent and unknown ones (exploratory). Dependent and unknown references never enter the primary analysis.

**When the primary analysis is available.** It needs references that are independent and in tiers 1 to `HEADLINE_MAX_REFERENCE_TIER` (2), from at least `HEADLINE_MIN_CLUSTERS` (5, the interval minimum) independent clusters (counted over the qualifying references only); with fewer, or none, it is unavailable and the ranking is shown as provisional, because a headline from fewer clusters would carry no interval and no test. `ALLOW_PRIMARY_FALLBACK=1` keeps the all-sample numbers as the headline with the warning in every label. All four settings (`HEADLINE_MAX_REFERENCE_TIER`, `HEADLINE_INDEPENDENCE`, `HEADLINE_MIN_CLUSTERS`, `ALLOW_PRIMARY_FALLBACK`) are pre-registered and recorded in the run manifest.

**How many independent units a test needs.** An interval needs at least 5 independent units (`MIN_CLUSTERS_CI`); a sign-flip permutation test needs at least 6 (`MIN_CLUSTERS_TEST`), because with n units there are only 2**n sign patterns and the smallest two-sided p-value is 2/2**n: 0.0625 for 5 units (never significant at 0.05), 0.03125 for 6. Up to 12 units (`EXACT_MAX_UNITS`) the p-value is exact; above, Monte Carlo. Significance is judged on the Holm-adjusted p over all m comparisons that have a p-value, so the smallest p a comparison can ever reach is m times its own floor (`holm_min_attainable_p`): a comparison for which that is above 0.05 is flagged `underpowered` rather than reported as a null result (with 28 pairs even a 12-unit exact test cannot be significant). A NaN difference gives no p-value and no interval (`not_estimated`), never a number. The thresholds are pre-registered (`min_clusters_ci`, `min_clusters_test`, `exact_permutation_max_units`).

**Reference evidence record.** Each truth assembly carries six separate evidence fields (assembly technology, circularity evidence, long-read support, replicon/MOB evidence, structural integrity, independent validation), each `declared`, `inferred` or `unknown`, in `benchmark.truth_provenance.tsv` and the *Evidence recorded* column of the headline design table. They are kept individually, not collapsed into one score; the tier is derived from them. An unknown value never demotes a reference; an explicit adverse one caps it at Tier 2. Set the optional sample-sheet columns (`truth_circularity_evidence`, `truth_read_support`, `truth_structural_integrity`, `truth_independent_validation`, see docs/COHORTS.md) to record what you know.

**The primary analysis can be unavailable.** The headline needs references the pre-specified criteria accept (reference tiers 1-2 AND independent: long-read-first, polished with no reads or reads independent of the benchmark). When no sample has one, PlasBench does not substitute lower-quality references silently: `primary_status` is `unavailable`, the Summary and the ranking carry a banner, the leader is labelled provisional, and the same numbers are shown only as the provisional ranking on all samples (`population` column). Public-v3 is in this state today (0 of 98 isolates are Tier 1). `ALLOW_PRIMARY_FALLBACK=1` keeps the all-sample numbers as the headline with the warning (`fallback_allowed`). A leaderboard from an older run has no status and is read as available.

**Design references.** The report's planned figures (identity rings and resistance-region brackets on the plasmid maps, a numeric tool-by-metric heatmap, a true/false-positive 3D scatter and a radar fingerprint per task) follow four published reference figures kept locally in `docs/images/reference/` (not committed; its README maps each to the feature it inspires).

**Help on every analysis.** Each section and tab has a green **?** button beside its title. It opens a dialog with six plain-language parts: what the analysis shows, the data it uses, how it was made, how to read it, why it matters and what to keep in mind. The texts are in `python/report_help_text.py`; `test/test_report_help.py` requires an entry for every section and tab, so a new analysis cannot be added without its explanation. The button is hidden when the report is printed or saved as PDF.

**Section review (2026-11-10).** Recommendations are made for one task, by default `binning_reconstruction` (`--task sequence_reassembly` and `--task classification` choose the others); the other tasks are ranked in their own leaderboards and are never compared with it in one 'recommended overall' line (`benchmark.recommendations.tsv` carries a `task` column; `select_operational_method.py --task all` restores the old pooled behaviour with a warning). Each result has one home: *Start here* (no separate interpretation section), Plasmid maps (all per-plasmid results), one run-outcomes table with a reason column, one *Reference standard* group, one searchable glossary table, and the Artifact explorer for files (each file described). A section that only says 'Not run: reason' is not shown; Run metadata lists every analysis that was not run, once, with its reason (set the switch named there to run it). The interactive cohort dashboard is optional (`REPORT_EMBED_DASHBOARD=1`, about 1 MB, default off).

**Layout.** The report opens on an Overview and shows one view at a time from a fixed left rail, with a slim top bar (search, colour-blind palette, expand all, print or save as PDF). Views are ordered for someone reading to decide: Overview, Recommendation, Figures (the CPRR differences and distributions first, the exploratory 3D landscape last, then the interactive cohort dashboard), Plasmid maps (with the reconstruction evidence explorer), Detailed results, Data quality, Methods and limits, Scorecard (exploratory: it is not the ranking, the leaderboard is) and Appendix. The Overview opens with the headline numbers and the *Start here* findings; the numbers appear once (in the Summary), not also in the banner. Tool ids are replaced by their display names when the report is built, so a printout, a PDF and a page read without JavaScript show the same names. Data-quality sections are cards with a status computed from the section itself. Every fold starts expanded and can be collapsed (the top-bar button collapses or expands all folds of the view on show). The sections of the view on show are listed under *On this page* at the bottom of the left rail. The **Isolate** filter in the top bar (default all isolates) re-scores the report card, the scorecard overall and the whole Scorecard on one isolate (the scorecard code is applied to that isolate's rows alone, so a metric that needs several isolates may be not available) and narrows the *Which tool recovered which plasmid* matrix to that isolate's plasmids; the matrix shows, per truth plasmid and tool, the share of the plasmid covered (alignment-derived; it does not show that the plasmid was assembled in one piece or ordered and oriented correctly) and marks the best tool, with ties listed rather than broken. Related analyses are merged into one tabbed section and every old section id still resolves, as a panel of its container, so older links keep working: *Ranking confidence* (basis and metric checks, paired tests, filter and metric sensitivity, power, database leakage, reproducibility), *Method ranking* (headline, precision recall and F1, metric framework, MCC and F-beta, graded recovery, negative control, baselines and calibration), *Cohort and truth quality*, *Run outcomes and cost*, *Bin diagnostics*, *Scorecard* (with the five-dimension composite as its *Weights and sensitivity* tab), *Recommendations* (with evidence by stratum and the selected reconstructions) and the *Reference tables* appendix. The two large interactive explorers (the cohort dashboard and the reconstruction evidence explorer) are written into their frames only when first shown, or when the page is printed or exported to PDF, so the report opens quickly; a *Load now* button loads one on demand. Condensing is presentation only: long tables show their first 12 rows with a filter that searches every row and a *Show all* button, and every row, tab and fold is present in the page, in print and without JavaScript. A manifest of the earlier report's features (test/fixtures/report_feature_manifest.tsv) is checked by test/test_report_feature_manifest.py so that a merge cannot silently drop a table, chart, control, download or definition. **Full PDF:** the *Print / Save PDF* button, or `plasbench report-pdf`, writes every view in order with a cover and contents, each view on a new page, every fold open and every note printed inline. The Summary shows the report-card grade, the scorecard overall (score, band, scored weight share) and the composite as three separate views and says which is which; the leaderboard is the only ranking. The ranking metric is named wherever the ranking score is quoted, and a failed run on a plasmid-bearing isolate is F1 = 0 in the ranking. The scenario table and the scorecard scenarios use one tag definition: the first counts each isolate once, the second counts it under every tag it has.

A single self-contained file. Its main sections are: Summary (report card and "start here" findings), Run metadata, Insights, Chart, **Leaderboard**, Robustness (ranked-on samples, independent clusters, strict precision, recall ceiling, database overlap), **Headline design** (reference standard, tier sensitivity, species balance), Recommendations, Validation, Selected reconstructions (with the experimental nearest-reference block when present), an interactive cohort dashboard and reconstruction-evidence explorer, All scores, Statistics, Bin diagnostics, Zero-plasmid controls, Graded recovery, Isolate difficulty, Cohort QC, Replicon recovery, QUAST diagnostics, Execution health, Tool and sample drill-downs, Legend, Artifact explorer and Method. This release adds, as part of the same report:

- a **weighted scorecard** (with its definitions and a per-scenario view; section 7.10) and a column-group switch for the scores table;
- a **figure gallery** (group Figures), every figure with a side setup panel, hover and focus tooltips, drilldown, a no-JavaScript static fallback and SVG, PNG and CSV export:
  the **reconstruction ladder** (which score layer judges each step from contigs to a verified plasmid; it counts, from this run's own files, plasmids recovered as one clean bin that still carry an alignment-derived structural event, and truth plasmids recovered as complete circular that still carry one: events are unvalidated and "complete circular" means covered, not that the circle was closed correctly); the **3D landscape** (accuracy as alignment identity, precision where identity is absent and flagged; completeness as recall, per-plasmid recall or CPRR; structural fidelity as NGOC, collinear fraction or 1/(1+events per Mb); a run missing a chosen metric is listed as not plotted, never drawn at zero; coincident points are stacked with a count badge, not jittered; the 3D view is an illustrative projection of metrics, not a physical structure); the **tool heatmap** (colours are relative within a column for raw, rank and z-score and absolute for the 0-100 score; lower-is-better metrics are flipped and marked; clustering is a layout aid at this tool count; a dot marks equivalence only, and a Holm p of 0.05 or more is not equivalence; C1 is unvalidated); **CPRR distributions** (the isolate is the unit; blank CPRR is excluded and counted; violins use a Silverman bandwidth with a 0.02 floor, clipped to 0 to 1, and groups under 5 isolates show points only); the **forest plot** (stratum intervals are pooled-plasmid Wilson, not cluster-aware, unless marked as a cluster bootstrap; strata under 5 isolates are drawn hollow and labelled underpowered); and the **precision-recall plot** (AP is the step sum over R and P, which differs from the pipeline's trapezoid PR-AUC; curves are base-level; macro F1 is computed from mean precision and mean recall). Tables a figure now draws are folded into closed details with a note saying what the figure covers.
- the plasmid viewer's **Reference versus reconstruction** pane draws each tool's alignment blocks against the truth plasmid, linked to the circular map; its "ordered and oriented?" readout uses only alignment blocks and structural_calls.json (collinear fraction, order conflicts, events), is alignment-derived and unvalidated, and cannot tell a misassembly from a real rearrangement or a reference error;
- an **interactive plasmid map viewer** (hover tooltips, drilldown, zoom and rotate, filters, per-plasmid Tools / Features / Events tables and exports, with static maps as the no-JavaScript fallback) and **3D views** of the contig layer, the recommender evaluation and AMR placement;
- **circular plasmid maps**, one per truth plasmid per sample: rings from the outside are a kb scale, truth genes on the forward and reverse strand, features of unknown strand (replicon, mobility, insertion sequences, AMR), one ring per tool (filled where truth bases are covered, pale and dashed where not, black ticks for structural events), GC content and GC skew. At most `MAP_MAX_TOOLS` (8) tools are drawn and plasmids longer than `MAP_MAX_BP` (600,000 bp) are not drawn;
- a **per-plasmid detail section**, an **assembly-quality section** and a **depth strip**;
- a **data inventory** appendix ("Data in this report") listing every output file the pipeline wrote and where the report shows it, so nothing is silently missing;
- **grouped, collapsible navigation**, and links to `leaderboard.md` and `scoring_spec.md`;
- a corrected paired-comparison table and corrected overlap wording.

The report offers sortable tables, filters, CSV and BED export, a colour-blind-safe palette and a print view. Unmeasured values are shown as "not measured", never zero, and read coverage is never displayed because it is not measured. Explanatory notes (section leads, how-to-read lines and the plasmid viewer and 3D view hints) sit behind a small circled "i" beside the heading and open on hover, keyboard focus or tap, while status lines, warnings, "Not run" notices and values stay on the page and the print view shows every note inline.

### 13.4 How to read a leaderboard

1. Check the **basis** first: which track and task, how many samples (`n_ranking_samples`), how many independent clusters, whether the score is species-balanced or pooled, and which reference tiers.
2. Read the **interval**. If intervals overlap, the tools are not distinguishable on this cohort. A blank interval means too few independent units.
3. Read **precision beside recall**, and `strict_precision` beside precision. A high F1 with a large `unmapped_pred_bp` is not the same result as a high F1 with none.
4. Read **plasmid-level recovery** (`plasmid_recall`) and CPRR when your question is "did I get the whole resistance plasmid?". They are usually far lower than base-level recall.
5. Check the **robustness table** for rank changes under other scoring choices.
6. Check the **leakage line**. If it says leakage was not assessed, treat database-based tools' ranks as provisional.
7. Check **failures**: `n_failures_scored_zero` and `n_failed_resource`.

### 13.5 What you can and cannot conclude

| You may conclude | You may not conclude |
|---|---|
| Under this cohort, reference standard and scoring, tool A recovered more plasmid sequence than tool B, with this uncertainty. | That tool A is best for your taxon, unless your taxon is in the cohort with enough independent isolates. |
| A tool leaves a lot of unmapped or chromosomal output. | That its plasmid calls are wrong in a specific isolate. |
| A reconstruction matched a reference plasmid at the stated coverage, share and identity. | That the sequence is closed, circular or clinically validated. |
| A tool recovered a curated AMR-gene interval. | That the gene is plasmid-borne in your sample, or that it spread between hosts. |
| A predicted record is close, by Mash distance, to a reference plasmid. | That it is the same plasmid, belongs to a cluster, or is novel or not novel. |

---

## 14. Reproducibility and provenance

| Mechanism | What it gives you |
|---|---|
| **`run_manifest.json`** | Tool version, time, platform, container image and digest, database identity (path, file count, hash over names, sizes and times), model status, an allow-list of settings, SHA-256 of the sample sheet and every `truth.tsv`, tool versions for 23 binaries, runtime and memory per run, SHA-256 of every `benchmark*` output, and selected candidates. |
| **Cohort lock files** (schema 1.1) | `sample_sheet_sha256` plus NCBI assembly and SRA evidence per sample; `--verify-lock` fails on any change. A cross-cohort BioSample ledger prevents the same isolate entering twice. |
| **Environment lock** | `env/environment.lock.yml` (explicit, linux-64) built by `env/lock_environment.sh`. |
| **Container** | `Dockerfile` pins its base image by digest and builds from the lock. MOB-suite and gplas2 get separate environments. Databases are not baked in; `scripts/docker_run.sh` records the image digest. |
| **Release archives** | `make_release.sh` builds a checksummed archive; the release workflow verifies it; a Zenodo upload workflow and citation metadata are provided. |
| **Determinism** | The scorer uses only the Python standard library; bootstrap and permutation use fixed seeds. |
| **Pre-registration** | The decisions are explained in plain words in [PREREGISTRATION.md](PREREGISTRATION.md) and in the window under **Set up > Scoring decisions**, where they can be seen, changed (with a name and a reason) and locked; `plasbench analysis prereg` does the same from the command line. `config/prereg.tsv` lists every scoring decision; `plasbench analysis freeze-prereg --write` locks its SHA-256 in `config/prereg.lock.json`. The manifest records the hash, whether the lock matches, the parameters still `proposed` or `TO_FIX` (a plan with any is a draft), and every setting that departs from the plan. `REQUIRE_PREREG=1` makes stage 4 refuse to run until the lock matches and nothing is `proposed` or `TO_FIX`; `freeze-prereg --write --strict` refuses to freeze a draft. |

**Gaps to know about:** database release dates are blank until you fill them in, the manifest's database identity hashes names, sizes and times (not contents), the allow-list of settings omits some newer variables, and the MOB-suite database lives inside the conda environment (copy it with the environment).

---

## 15. Configuration reference

All settings are environment variables read by `config/config.sh` (override them on the command line or in `config/local.env`). `RUN_*` flags are 1 (on) or 0 (off).

**Compute**

| Variable | Default | Meaning |
|---|---|---|
| `THREADS` | CPU count | Threads per tool. A `<TOOL>_THREADS` variable exists per tool and defaults to this. |
| `MEMORY_GB` | 85% of available minus 512 MB (2 to 64 GB) | Memory for assembly; raised for one isolate when SPAdes states a larger need that fits (`AUTO_RESOURCES`). |
| `MAX_PARALLEL_SAMPLES`, `MAX_PARALLEL_TOOLS` | 1, 1 | Fully sequential by default. |

**Tools**

| Variable | Default | Meaning |
|---|---|---|
| `RUN_MOB_RECON`, `RUN_PLATON`, `RUN_PLASMIDSPADES` | 1 | On by default. |
| `RUN_PLSMD`, `PLSMD_CMD`, `PLSMD_DB`, `PLSMD_THREADS` | 0, plsMD, empty, `THREADS` | plsMD: command (the Docker wrapper works), PLSDB BLAST index prefix, threads. Needs `ASSEMBLER=unicycler`. |
| `RUN_PLASBIN_FLOW`, `PLASBIN_FLOW_OUTPUTS_DIR` | 0, empty | Adapt PlasBin-flow output files, one `<sample>.tsv` per sample, from the same assembly. |
| `RUN_BASELINE_REPLICON`, `REPLICON_ABRICATE_DBS` | 0, plasmidfinder | Replicon-marker baseline and the Abricate databases it searches. |
| `RUN_GPLAS2_MOB`, `RUN_GPLAS2_EXTERNAL`, `RUN_GENOMAD`, `RUN_PLASME`, `RUN_PLASGRAPH2`, `RUN_RFPLASMID`, `RUN_PLASMIDHUNTER`, `RUN_PLASMER`, `RUN_PLASCOPE`, `RUN_PLASMIDEC` | 0 | Short-read tools, opt-in. |
| `PLASMIDEC_CMD`, `PLASMIDEC_THREADS`, `PLASMIDEC_MIN_LENGTH`, `PLASMIDEC_CLASSIFIERS` | plasmidEC.sh, `THREADS`, 1000, empty | PlasmidEC: how it is started, threads, the shortest contig it classifies, and (lowercase, comma separated) the classifiers to use instead of its default. Eight species only; others are skipped with a reason. |
| `RUN_FLYE_MOB_RECON`, `RUN_PLASSEMBLER`, `RUN_HYBRACTER_LONG`, `RUN_HYBRACTER_HYBRID`, `RUN_TRYCYCLER_MOB_RECON` | 0 | Long-read and hybrid tools, opt-in, behind the circularity guard. |
| `<TOOL>_ALLOW_CIRCULAR_TRUTH` | 0 | Override the circularity guard for one tool (recorded). |
| `FORCE_RERUN_TOOLS` | 0 | Ignore completed-result markers. |

**Reads and assembly**

| Variable | Default | Meaning |
|---|---|---|
| `ASSEMBLER` | spades | `spades` or `unicycler`. |
| `MIN_READ_LEN` | 50 | fastp length filter. |
| `FASTP_EXTRA` | empty | Extra fastp arguments. |

**Scoring**

| Variable | Default | Meaning |
|---|---|---|
| `MINIMAP2_PRESET` | asm5 | Alignment preset. |
| `MIN_ALIGNMENT_LENGTH`, `_IDENTITY`, `_MAPQ`, `_QUERY_COVERAGE` | 200, 0.90, 20, 0.20 | Alignment filters. |
| `PLASMID_RECOVERY_THRESHOLD`, `AMR_GENE_RECOVERY_THRESHOLD` | 0.90, 0.90 | Coverage to count as recovered. |
| `CPRR_MIN_COVERAGE`, `CPRR_MIN_SHARE`, `CPRR_MIN_IDENTITY` | 0.95, 0.95, 0.99 | Pre-specified; do not tune. |
| `RUN_SCORABLE_TRUTH`, `SCORABLE_WINDOW_BP`, `SCORABLE_STEP_BP` | 1, 1000, 250 | Recall-ceiling diagnostic. |
| `REPORT_MAPPING_AMBIGUITY` | 1 | Second, secondary-mapping PAF for the ambiguity diagnostic. |
| `RUN_BIN_AGREEMENT`, `DISSIMILARITY_ALPHA` | 1, 0.5 | Best-match scores and split/join dissimilarity (section 7.9); alpha 0 ignores contig length, 1 weights fully. |
| `RUN_COPY_NUMBER` | 1 | Tool versus truth plasmid copy number where depth headers and truth depth exist. |
| `RUN_ASSEMBLY_ADEQUACY`, `MIN_ASSEMBLY_ADEQUACY` | 1, 0.90 | Share of truth plasmids the assembly contains, and the flag threshold. |
| `RUN_REPEAT_CONTENT`, `REPEAT_KMER` | 1, 29 | K-mer repeat content of the truth. |
| `RUN_TRUTH_DEPTH_ANOMALIES`, `DEPTH_WINDOW_BP`, `DEPTH_ANOMALY_Z` | 0, 1000, 3 | Read-depth anomaly windows on the truth (needs minimap2 and samtools). |

**Truth and design**

| Variable | Default | Meaning |
|---|---|---|
| `RUN_REFERENCE_ANNOTATION` | 1 | Annotate the reference (replicon, MOB, AMR, rRNA, IS). |
| `RUN_TRUTH_LABEL_EVIDENCE` | 1 | Evidence labels; ambiguous replicons set aside. |
| `ANNOTATION_REPLICON_DB` | plasmidfinder | Abricate replicon database(s), comma or space separated; extra ones (for example one built from MOB-suite's `rep.dna.fas`) add replicon evidence. |
| `ANNOTATE_WITH_ISESCAN` | 0 | Insertion sequences by ISEScan (family); `ISESCAN_SCOPE=plasmids` (default) or `all`. See [INSERTION_SEQUENCES.md](INSERTION_SEQUENCES.md). |
| `ANNOTATE_WITH_INTEGRONFINDER` | 0 | Integrons and their gene cassettes by IntegronFinder (a separate install); written to `truth_mobile_elements.tsv`. |
| `ANNOTATE_WITH_MEFINDER` | 0 | Composite and unit transposons by MobileElementFinder (a separate GPL-3 install); written to `truth_mobile_elements.tsv`. |
| `ANNOTATE_WITH_CONJSCAN` | 0 | ICE and IME conjugation modules on the chromosome by MacSyFinder with the CONJScan models (a separate GPL-3 install); written to `truth_mobile_elements.tsv` as module spans, not att-site boundaries. |
| `ISFINDER_FASTA` | empty | A curated ISFinder FASTA you downloaded from ISFinder under its terms (never shipped); adds BLAST-based IS annotation beside ISEScan and feeds the `repeat_rich` tag. |
| `ALLOW_DEFAULTED_TRUTH` | 0 | Restore guess-chromosome for unresolved sequences. |
| `HEADLINE_MAX_REFERENCE_TIER` | 2 | Highest tier in the headline. |
| `HEADLINE_REFERENCE_INDEPENDENCE` | independent | `independent`: a tier 1-2 reference polished with the benchmark's own reads is a dependent reference (sensitivity analysis only); `any`: the tier alone decides. |
| `PLASBENCH_CI_METHOD` | cluster_t | Interval method of the leaderboard and the paired comparisons: `cluster_t`, `bootstrap_t` or `percentile` (section 8.4). |
| `PLASBENCH_CI_METHOD_STRATIFIED` | bootstrap_t | The same, for a species-balanced (stratified) mean: the studentised cluster bootstrap, which the full simulation found at least as good as `cluster_t` in every stratified design and 6 points better with a dominant species. |
| `MIN_SPECIES_CLUSTERS` | 20 | Clusters a species needs to enter the species-balanced headline. |
| `CLONAL_MASH_DISTANCE` | 0.0005 | Clonal-group threshold. |
| `EXCLUDE_DATABASE_OVERLAP` | 0 | 1 drops possible-overlap rows before ranking (default is report only). |
| `RUN_RANK_SENSITIVITY` | 1 | Write `benchmark.rank_robustness.tsv`. |
| `RUN_REPEAT_AWARE` | 1 | Write the repeat-aware insertion sequence tables (`benchmark.is_copy_recovery*.tsv`, `reference_repeat_groups`): identical copies kept apart, collapse told from ambiguity. Only when IS calls exist. |
| `HEADLINE_INDEPENDENCE` | independent | Evaluation-independence classes the primary analysis accepts (comma-separated from independent, partially_independent, dependent, unknown), in addition to the tier limit. |
| `HEADLINE_MIN_CLUSTERS` | 5 | Independent clusters the references in the headline tiers must come from for the primary analysis to be available (else provisional). |
| `ALLOW_PRIMARY_FALLBACK` | 0 | 1 keeps the all-sample numbers as the headline when the primary analysis is unavailable, with the warning in every label. |
| `RUN_STATS_VALIDATION`, `STATS_VALIDATION_MODE` | 0, smoke | Run the statistics simulation in stage 6 (`smoke`: seconds, indicative; `full`: minutes, the evidence). |
| `CHROMID_MIN_BP`, `LARGE_PLASMID_BP` | 350000, 500000 | Size thresholds of the truth audit flags `secondary_chromosome` and `large_plasmid` (advisory). |
| `AMR_FLANK_BP` | 1000 | Bases either side of an AMR gene copy whose coverage by the same record is its flank context. |
| `COHORT_QC_FLAGS_ENABLED` | 1 | Advisory outlier flags. |
| `TRUTH_LABEL_SCHEME` | ncbi | Scored labelling scheme: `ncbi` (pre-registered primary), `nonchromosomal` or `evidence`. |
| `RUN_DIMER_DETECTION`, `COLLAPSE_DIMERS` | 1, 1 | Detect tandem-dimer truth plasmids; score the monomer. |
| `DIMER_MIN_IDENTITY`, `DIMER_MIN_HALF_COVERAGE` | 0.95, 0.90 | Dimer test on the two halves. |

**Scoring specification**

| Variable | Default | Meaning |
|---|---|---|
| `REQUIRE_PREREG` | 0 | 1: stage 4 refuses to run unless the pre-registration lock matches and nothing is `proposed` or `TO_FIX`. |
| `PERFECT_THRESHOLD`, `FRAGMENT_SHARE`, `MISSED_RECALL` | 0.95, 0.20, 0.50 | Per-plasmid outcome thresholds. |
| `TOOL_RETRIES`, `TOOL_TIMEOUT_SECONDS` | 1, blank | Automatic retries of a failed run; the same wall-time budget for every tool, per tool per isolate (blank = no limit, the confirmed default: a timeout scores a slow tool zero, so set one only to stop a truly stuck run, and make it generous, for example 172800 s). |
| `REPORT_EMBED_DASHBOARD` | 0 | 1 embeds the interactive cohort dashboard in the HTML report (about 1 MB; it repeats the heatmap and metric tables). |
| `RUN_RECOMMENDER_EVAL` | 1 | Recommender, warning and leave-taxon-out evaluation in stage 6. |
| `NEAR_OPTIMAL_MARGIN`, `ORACLE_GAP_FLOOR`, `RECOMMENDATION_FAILURE_REGRET` | 0.05, 0.02, 0.10 | Recommender evaluation thresholds. |
| `RECOMMENDATION_MIN_EXPECTED_SCORE` | 0.40 | Below this expected F1 no tool is recommended (decision D11). |
| `SMALLEST_DIFFERENCE` | 0.05 | Equivalence margin for paired comparisons. |
| `RUN_AMR_PLACEMENT` | 1 | AMR gene placement, when curated AMR truth exists. |
| `RUN_ASSEMBLY_QC_GATE`, `ASSEMBLY_QC_MAX_SIZE_MB`, `ASSEMBLY_QC_MAX_GC_SPREAD` | 1, 8.5, 0.12 | Advisory assembly QC gate. |
| `RUN_CONTIG_CROSSCHECK`, `CONTIG_CROSSCHECK_SCALED` | 1, 10 | Independent alignment-free second scorer for the contig layer. |
| `READ_SOURCE` | auto | Short reads from the SRA Toolkit, falling back to ENA (HTTPS, MD5-verified) if `prefetch` fails; `sra` or `ena` to force one. |
| `PLASBENCH_DB_DIR` | `~/.plasbench/databases` | One store per machine for every tool database (Platon, geNomad, PLASMe, Plassembler, Plasmer, PlaScope, Bakta, PLSDB, the plasmid reference set, and MOB-suite's database, which its environment links to). New checkouts, new `DATA_DIR`s and rebuilt environments reuse it. `bash env/preserve_databases.sh` moves databases from old `DATA_DIR/db` folders into it. |
| `PRESERVE_DOWNLOADS` | 1 | Keep downloads for future runs: a SHA-256 manifest per sample (`downloads.sha256`), read files made read-only, and a later run with the same `DATA_DIR` verifies them instead of downloading again. |

**Operational mode and optional diagnostics**

| Variable | Default | Meaning |
|---|---|---|
| `RECOMMENDATION_MIN_SAMPLES`, `RECOMMENDATION_MIN_COVERAGE` | 5, 0.80 | Evidence gates. |
| `DECISION_PROFILE` | accuracy_first | Recommendation weighting. |
| `RUN_RECOMMENDATION_MODEL` | 0 | Ridge model, gated by validation. |
| `RUN_PLASMID_NOVELTY_CLASSIFICATION` | 0 | Experimental nearest-reference screen. |
| `RUN_DIFFICULTY_FEATURES`, `RUN_QUAST_DIAGNOSTICS`, `RUN_PROTEIN_ANNOTATION` | 0 | Optional diagnostics. |

**Report build** (the scorecard thresholds and weights are in `config/scorecard.tsv`, not here)

| Variable | Default | Meaning |
|---|---|---|
| `SCORECARD_MIN_SAMPLES` | 5 | A scenario scorecard with fewer samples is flagged underpowered (section 7.10). |
| `MAP_MAX_BP` | 600000 | Plasmids longer than this get a one-line note instead of a circular map. A constant in `python/report_maps.py`, not read from the environment. |
| `MAP_MAX_TOOLS` | 8 | Most tool rings drawn on one map (the top tools of the leaderboard). A constant in `python/report_maps.py`, not read from the environment. |

**Command-line reference** (`plasbench --help` lists all):

| Group | Commands |
|---|---|
| Run | `run`, `report`, `reconstruct`, `select-candidates`, `select-unknown`, `open-report`, `report-pdf` |
| Set up and check | `check`, `install-conda`, `install-tools`, `upgrade`, `test`, `demo`, `docs`, `concept-note` |
| Cohorts | `init-local`, `intake`, `validate-cohort`, `curate-cohort`, `discover-cohort`, `review-candidates`, `build-ledger`, `prepare-contribution` |
| Experiments | `depth-ladder`, `depth-report`, `read-quality-ladder`, `read-quality-report` |
| Evidence | `validate-orthogonal-evidence`, `import-external-benchmark`, `candidate-dataset` |
| Evaluation additions (run as `plasbench analysis <name>`) | `bin-agreement`, `assembly-adequacy`, `copy-number`, `repeat-content`, `truth-depth-anomalies` |
| Metagenomics | `metagenomics` (aliases `meta`, `beta`), `audit-meta-cohort`, `design-meta-synthetic`, `validate-meta-intake`, `materialize-meta-bmock12`, `normalize-meta-classifier`, `import-mobilome-evidence` |

---

## 16. A guide for domain experts: how to check it yourself

You do not need to take any statement here on trust. This section tells you how to verify each part, by the kind of expertise you bring.

### 16.1 For a microbiologist or AMR scientist: is the biology right?

| Check | How |
|---|---|
| Are the truth labels right for my isolates? | Open `data/<sample>/truth.tsv`, `truth_labels.tsv` and `truth_features.tsv`. Confirm each PLASMID has a replicon or relaxase marker and no rRNA, and each CHROMOSOME has rRNA. Read the `AMBIGUOUS` rows. Check the lengths against what you know. |
| Is the reference truly complete and from the same isolate? | The cohort lock records BioSample, BioProject and platforms. Check them against the source publication. For your own isolates, confirm long-read depth across each plasmid. |
| Is the plasmid count plausible? | Compare `true_plasmid_count` with your own knowledge of the isolate. A small cryptic plasmid missing from the reference will penalise a tool that finds it. |
| Does a "recovered" plasmid make sense? | Open `results/<sample>/<tool>.per_plasmid.tsv` and the structural events. Look at the alignment explorer in the report. |
| Are resistance genes handled the way I would? | `truth_amr.tsv` must be curated by you (gene, coordinates, database version). PlasBench does not call AMR genes on predictions, so the recall is of *your* curated intervals. |

### 16.2 For a bioinformatician: is the computation right?

| Check | How |
|---|---|
| Does the software behave? | `plasbench test` (offline regression suite), then `plasbench demo`. The scoring tests use hand-computed values: for example `test/test_scoring.py` and `test/test_scoring_adversarial.py`. |
| Is the score what I would compute? | Take one sample. Open `<tool>.pred_vs_ref.paf`, merge the retained alignments per reference sequence yourself, and count covered plasmid and chromosome bases. Compare with `TP_bp`, `FP_bp`, `FN_bp`. |
| Do the filters matter? | Run `rank_sensitivity.py`, or re-run `score_plasmids.py` with other `--min-alignment-*` values. Read `benchmark.rank_robustness.tsv`. |
| Does an independent scorer agree? | `python/compare_scoring_methods.py` compares PlasBench's scoring with a BLAST-based approximation for the same sample and tool (a labelled proxy, not an equivalence claim). Cross-checks with an external evaluator can be archived with `import-external-benchmark`. |
| Are the statistics right? | Read `python/headline_design.py` and `aggregate_results.py`. Check that the same seed gives the same interval, that whole clusters are resampled, and that `test/test_aggregate*.py` and `test_research_design.py` pass. |
| Can I reproduce a published run? | Verify the cohort lock (`validate-cohort --verify-lock`), use the environment lock or container digest, compare checksums in `run_manifest.json`. |

### 16.3 For a public-health or programme lead: is it usable and safe to rely on?

- Run the **small public cohort** first and confirm your installation reproduces the documented numbers' structure (the demo is synthetic and is not performance evidence).
- Read [section 13.5](#135-what-you-can-and-cannot-conclude) and [section 17](#17-validation-status-and-known-limitations) before using any ranking in a decision.
- Treat the operational recommendation as a **candidate choice that needs confirmation**, particularly for carbapenemase, outbreak or novel-plasmid claims.
- Note the platform requirements: Linux or WSL2, about 5.6 GB of databases, 30 to 90 minutes to install, and several hours for a ten-isolate cohort.

### 16.4 For a reviewer or funder: what would count as evidence?

See [section 17.3](#173-what-would-establish-the-claims). In short: real-data results on an independent, taxonomically broad cohort, with the robustness and leakage tables, and a truth-label audit.

---

## 17. Validation status and known limitations

This section records what has and has not been shown, so that a reader can judge the evidence. It separates *methodological limits* (inherent to the approach) from *work not yet done*.

### 17.1 What has been established

- The scoring arithmetic is covered by hand-computed unit tests, including adversarial cases (chimeric contigs, repeats at different MAPQ, multimers, truncated plasmids, secondary rows).
- The ranking rules guard against known benchmark-gaming routes: abstention and failure score zero, shared-sample ranking, cluster-aware resampling, a circularity guard for long-read truth, and an explicit refusal to rank correlated samples.
- Failure handling, tie-breaking, undefined-metric handling, study grouping and the leakage warning are covered by tests.
- The Continuous Integration job runs the full offline suite, the demo and a container build.
- The scoring-specification additions (MCC, F-beta, outcome states, label schemes, dimer collapse, recommender regret, Wilcoxon, AMR placement) are checked against hand calculations in their tests. They are verified mechanically on synthetic data only.

### 17.2 What has not been shown yet

| Not yet established | Consequence for you |
|---|---|
| **The only real-data result is small and descriptive.** `results_real_cohort1/` scores three real tools on 10 real isolates, but only 1 of the 10 references reaches reference Tier 2, so it supports no ranking. The bundled sample report and leaderboards come from a synthetic demo and are explicitly not performance evidence. | Run a cohort yourself (the independent-truth subset of public-v4 is the intended panel) before drawing any conclusion about a tool. |
| Database release dates are blank in `config/tool_database_releases.tsv`. | Database leakage is reported as *not assessed* until you fill them in. |
| The shipped cohorts are small and taxonomically narrow: 17 of 32 `public-v2` isolates are *E. coli*, `public-v1` is mostly one study, and the added rows lack depth and plasmid counts. | A headline can rarely reach the 20-cluster species minimum, so the pooled basis often applies, and intervals are often unavailable; and when no isolate has a Tier 1-2 reference the primary analysis is reported unavailable. Do not generalise to other taxa. |
| The nearest-reference Mash screen has not been validated against any independent plasmid partition and uses a 16-plasmid reference set. | Use it only as a distance report. |
| No laboratory (PCR, long-read confirmation) evidence is bundled. | Computational concordance is not biological confirmation. |
| All 70 pre-registered decisions are confirmed (the project owner confirmed 29 on 16 November 2026; `interval_method_stratified` was added on 17 November 2026), but a decision is only as good as the data it was made without: the public-v3 run has not happened, so the 5-study minimum, and the 30% dominant-study limit have not been tested on real data. The tool time limit was changed from 7200 s to no limit on the day it was confirmed (see the decision record). The A4/C2 scorecard bands are `unavailable` by design (no independent truth variant set exists, so no threshold is invented). | Read the decisions as the plan, not as a validation. If real data show a decision is wrong, change it with a recorded reason ([PREREGISTRATION.md](PREREGISTRATION.md)); results before and after are not comparable. |
| The public-v3 cohort (98 isolates) has not been run end to end; only *E. coli* reaches the 20-cluster species minimum. | Until it is run, the species-balanced headline would in practice be an *E. coli* headline; smaller species are reported descriptively. A larger real-data run (only 10 isolates have been run so far, `results_real_cohort1`) is the next milestone, ahead of new metrics. |
| Most registered tools are `adapter_tested`, not `real_binary_checked`; the weekly real-binary check covers MOB-suite, Platon and plasmidSPAdes (plasmidSPAdes on real reads of *E. coli* EcPF14); eight more tools have one hand-run local record each, awaiting review (`docs/TOOL_COVERAGE.md`), and measures how much of the known plasmid each tool returned. On 2026-11-17 MOB-suite and Platon returned all of it and plasmidSPAdes about 10% (it called 50 kb that was mostly other sequence); the floors in `test/real_tools/expected.tsv` are set just under these values as regression guards, not as a standard of good performance. | Registered is not validated. Read each tool's validation tier, and its date, before relying on its score. |
| The contig layer's independent cross-check agrees on synthetic data; real-data agreement is read per run in `benchmark.contig_crosscheck.tsv`. | Check that table before citing contig-level numbers. |
| The recommender evaluation has run only on synthetic data. | Its verdict on a real cohort is unknown. |
| The plsMD wrapper has been tested only with a fake binary, and its PLSDB release date is blank. | Run it on a real cohort with the real tool before reading its score; until the date is entered leakage for plsMD is *not assessed*. |
| Bin agreement (best match, dissimilarity) was reimplemented from PlasEval's published definitions, including its repeat-aware pairing of repeated contigs. It agrees with the original program (best-match precision, recall and F1, contig- and base-weighted, and the normalised dissimilarity) on 59 cases, 44 of them with repeated contigs, in `test/test_plaseval_crosscheck.py`, which runs only when you point `PLASEVAL_SRC` at a PlasEval checkout. | Agreement is shown on small constructed and random cases and PlasEval's own examples, not on real data. A repeat search that reaches its call cap is labelled `capped` and keeps the best pairing found. |
| The PLSDB address in plsMD's Dockerfile (`.../plsdb2025/download_fasta`) answers a redirect to an HTML download page, not a FASTA file. | `env/download_plsdb.sh` refuses anything that does not start with `>`; take the direct link from PLSDB's download page and pass it as `PLSDB_URL`, or use the pinned Figshare file of release 2024_05_31_v2 (`https://ndownloader.figshare.com/files/49859772`, SHA-256 checked, `.bz2` unpacked). |
| PlasBin-flow is adapted from its own output and has not been run end to end (it needs a Gurobi licence). | The adapter is tested on synthetic output; compare a real output file before relying on it. |
| Copy number needs truth long-read depth and assembly depth headers, which most short-read cohorts lack. | Expect `no_truth_depth` or `no_depth_headers` rows outside the long-read and hybrid cohorts. |
| Repeated contigs are excluded, not paired, in the dissimilarity, and every replicon is assumed circular for origin-wrap handling. | A linear replicon whose ends were joined by a misassembly would read as a wrap. |

### 17.3 What would establish the claims

1. A full run of the working cohort for all default tools, with archived scores, manifest, robustness table and leakage table.
2. Filled database release dates, and ideally a sequence-level screen of truth plasmids against each tool's database.
3. An independent audit of truth labels and of the completeness of each reference.
4. Agreement with an independent scorer, and a simulation check that the intervals have their nominal coverage under clustered sampling.
5. External cohorts: other sequencing platforms, species, geographies, clinical and environmental isolates, with AMR-positive and AMR-negative isolates and some independent laboratory confirmation.

### 17.4 Methodological limits

| Limit | Why it matters | What to do |
|---|---|---|
| **Truth is an assembly.** Labels come from the submitter's record or from topology. Chromids, integrated plasmids, collapsed repeats and missed small plasmids can be wrong. | A correct tool can be penalised. | Use the evidence labels and tiers; audit the labels (16.1). |
| **Survivorship.** Only isolates with finished long-read or hybrid assemblies and matched public reads qualify, which favours less repeat-rich genomes. | Results may overstate performance on hard isolates. | Add difficult isolates; compare isolate difficulty descriptors with your own data. |
| **Precision is optimistic about unmapped output.** | Chimeric or repeat-rich output can go unpunished. | Read `strict_precision` and the robustness table. |
| **Base-level F1 is dominated by large plasmids.** | A recovered megaplasmid can mask missed small plasmids. | Read plasmid-level recovery, CPRR and per-plasmid tables. |
| **Repeats and IS elements** shared between plasmid and chromosome are filtered by MAPQ. | They cap recall and hide contamination. | Read the recall ceiling and ambiguity diagnostics. |
| **Fragmentation is invisible to base-level scoring.** A plasmid split into many contigs scores the same as one assembled whole. | A usable reconstruction is not the same as a high F1. | Read bin metrics, split and merge events. |
| **Long-read independence is scarce.** | Few samples qualify for the long-read track. | Use held-out reads or simulation. |
| **Database leakage is date-based.** | It cannot prove inclusion or absence. | Fill the dates; interpret as a screen. |
| **Short-read assembly parameters** use SPAdes defaults and a trimmed-read length filter; results depend on the assembler. | A different assembler changes what tools receive. | Compare `ASSEMBLER` settings. |

**Limits of the maps and the scorecard.** The static maps show the truth annotation and which truth bases each tool covers; they do not show per-base wrong-replicon placement. Truth features and AMR rows carry no strand, so they are drawn on a separate ring. D2 (annotation concordance) is coordinate-based, not orthology. C1 (structural accuracy) is derived from alignments and is not validated against reads or an assembly graph. E1 and E2 depend on the hardware and thread count, so compare them only between runs on the same machine. A4 and C2 are not available (section 7.10).

### 17.5 Behaviour in difficult cases

| Case | What PlasBench does |
|---|---|
| Several plasmids in one isolate | Scored per base, per plasmid and per bin; bins matched one-to-one. |
| Near-identical co-resident plasmids | Shared regions may fall below MAPQ 20 and cap recall; reported by the ceiling and ambiguity diagnostics. |
| Very large or very small plasmids | Large plasmids dominate pooled F1; small ones may be missed. Read per-plasmid recovery. |
| Divergent plasmids | A prediction that fails the identity or `asm5` filters is unmapped and not a false positive. |
| Fragmented or incomplete reconstruction | Recovery bands and split events show it; base F1 does not penalise splitting. |
| Plasmids rich in insertion sequences or transposons | Repeats are filtered by MAPQ; contamination can be hidden; structural calls flag discordances. |
| Plasmid-chromosome integration, chromids | Truth label may be ambiguous; such replicons are set aside when evidence conflicts. |
| Chromosome called plasmid | False positives are counted (unless the call falls in a filtered repeat). |
| Contaminated reads | Unmapped output is reported, not scored as false positive. |
| Different species, locations or times | Species-balanced where data allow; geography and date are metadata, and there is no temporal evaluation. |
| A tool needs a database that is missing | The tool is skipped with a recorded reason and does not score as zero. |
| The machine runs out of memory | Recorded as a resource failure and, by default, scored as 0; `--resource-failures exclude` changes this. |

---

## 18. Scope matrix

| Capability | Status |
|---|---|
| Benchmark short-read plasmid reconstruction and classification tools against a complete reference | **Implemented**; validated by unit tests and a 10-isolate real-data run, not yet by a published run large enough to rank. |
| Per-track, per-task, species-balanced, cluster-aware ranking with intervals | **Implemented.** |
| Reference-tier, species, robustness and leakage analyses | **Implemented.** |
| Long-read and hybrid tool benchmarking behind a circularity guard | **Implemented**, opt-in; few eligible samples exist. |
| Separate metagenomic bin and classifier scoring | **Implemented**; limited to negative-control and review panels. |
| Operational method recommendation for a sample without truth | **Implemented**; evidence-gated and needs confirmation. |
| Learned recommendation model | **Implemented, off by default**, gated by validation. |
| Nearest-reference Mash screen | **Experimental, unvalidated, off by default.** |
| Pre-registration freeze, label schemes, dimer collapse, outcome states | **Implemented**; tested on synthetic data. |
| Contig-level scoring layer | **Implemented, parallel to the reference layer**, cross-checked every run against an independent alignment-free scorer (`benchmark.contig_crosscheck.tsv`). |
| Recommender regret, warning PPV, leave-taxon-out | **Implemented**; tested on synthetic data only. |
| AMR placement by gene class | **Implemented**; needs curated `truth_amr.tsv`. |
| Plasmid identification for a user's sample | **Not a PlasBench function.** |
| Transmission, outbreak or horizontal-gene-transfer inference | **Not implemented and not claimed.** |
| Clinical or diagnostic use | **Out of scope.** |

---

## 19. Further documentation

| Document | Covers |
|---|---|
| [README](../README.md) | Installation and step-by-step workflows for a laboratory. |
| [docs/USER_GUIDE.md](USER_GUIDE.md) | The full user guide, including the recommendation model and `reconstruct`. |
| [docs/METHODS.md](METHODS.md) | The scoring and research-design specification, written to be lifted into a methods section. |
| [docs/COHORTS.md](COHORTS.md) | Cohort format, validation, discovery, curation, tiers and public panels. |
| [docs/GOVERNANCE.md](GOVERNANCE.md) | Release, review and retirement policy. |
| [docs/METAGENOMICS.md](METAGENOMICS.md) | The separate metagenomic track. |
| [docs/OPERATIONAL_SELECTION.md](OPERATIONAL_SELECTION.md) | Recommendations, `reconstruct` and the nearest-reference screen. |
| [docs/FINDING_DATA.md](FINDING_DATA.md) | How to find matched reference and read pairs. |
| [docs/SCENARIOS.md](SCENARIOS.md) | Scenario-specific cohorts (outbreak, metagenomic). |
| [docs/EXTERNAL_EVIDENCE.md](EXTERNAL_EVIDENCE.md), [docs/ORTHOGONAL_VALIDATION.md](ORTHOGONAL_VALIDATION.md) | Keeping published or laboratory evidence separate from native scores. |
| [docs/VISUAL_QUALITY.md](VISUAL_QUALITY.md) | The visual explorer. |
| [docs/CONCEPT_NOTE.md](CONCEPT_NOTE.md) | A non-technical overview for partners and funders. |
| [CHANGELOG.md](../CHANGELOG.md), [docs/RELEASES.md](RELEASES.md) | What changed, and how to choose and verify a release. |

**Background reading** (check the original papers before citing): Ondov et al. 2016, *Genome Biology* (Mash); Arredondo-Alonso et al. 2017, *Microbial Genomics* (limits of plasmid reconstruction from short reads); Robertson and Nash 2018, *Microbial Genomics* (MOB-suite); Galata et al. 2019 and Schmartz et al. 2022, *Nucleic Acids Research* (PLSDB); Schwengers et al. 2020, *Microbial Genomics* (Platon); Camargo et al. 2023, *Nature Biotechnology* (geNomad); Teixeira et al. 2025, *Briefings in Bioinformatics* (benchmarking plasmid detection and reconstruction from short reads, cited in `docs/METHODS.md`).

To cite PlasBench, use the version and cohort you ran and the metadata in `CITATION.cff`.
