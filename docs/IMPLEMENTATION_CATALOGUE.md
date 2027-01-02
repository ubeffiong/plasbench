# PlasBench implementation catalogue

**What this is.** One document that lists everything PlasBench implements: what each capability does, why it exists, which files hold it, which setting
turns it on, which output it writes, where the HTML report shows it, which test checks it, and what it does *not* do. It is written for a reviewer, a
funder, a collaborator or a new user who has not read the code and should not have to.

**Why it exists.** Reviewers repeatedly asked for things PlasBench already did, because the work was spread over a README, a FAQ, a scientific guide,
a methods file, a changelog and the code. This catalogue is the index to all of them. It does not replace them: each section links to the document that
explains the method in depth.

**Size at the time of writing:** 461 analysis modules, 26 registered tools and baselines (20 real tools), 461 registered
outputs, 74 run switches, 817 test files and 91 merged pull requests. Sections 5 to 9 are generated from the repository itself, and a
test (`test/test_implementation_catalogue.py`) fails if a module, a tool or an output is missing from them, so they cannot silently go out of date.

## 1. How to read this document

**Status words** (the same meanings as in the FAQ and in [the reviewer assessment matrix](REVIEWER_ASSESSMENT_MATRIX.md)):

| Word | Meaning |
|---|---|
| **Implemented and tested** | The code exists and a test in `test/` exercises it. |
| **Implemented, not validated on real data** | It works on constructed or synthetic cases; no real-cohort result exists yet. |
| **Provisional** | A setting or threshold that is a stated convention, not derived from data. It is recorded with every run. |
| **Open** | Not done. The reason is given. |

**What "tested" does and does not mean.** A test shows the code does what its author intended on the cases the test builds. It does not show that the
scientific claim holds on real data. The one thing that has been checked against an independent reference implementation is the PlasEval-style binning
dissimilarity (section 3.8). Only a small real-data run exists (10 isolates, PlasBench 0.2.3, three real tools and a baseline: too small to rank tools, FAQ Q22); a run large enough to rank is the largest open item and it is stated again in section 11.

**Descriptive versus scoring.** Many analyses here are *descriptive*: they add a table or a figure and never change a score or a ranking. Where that is
true the section says so. The scores and rankings come from a small, fixed core (sections 3.2 to 3.4).

**Where to start, by question**

| If you want to know... | Open |
|---|---|
| What PlasBench claims and does not claim | [`SCIENTIFIC_GUIDE.md`](SCIENTIFIC_GUIDE.md) |
| How every score is computed | [`METHODS.md`](METHODS.md) |
| The answer to a specific reviewer question | [`../FAQ.md`](../FAQ.md) and [`REVIEWER_ASSESSMENT_MATRIX.md`](REVIEWER_ASSESSMENT_MATRIX.md) |
| Who reviewed the project and what validated each answer | [`EXTERNAL_REVIEW_LOG.md`](EXTERNAL_REVIEW_LOG.md) |
| A sceptical outside view of the weaknesses | [`INDEPENDENT_REVIEW.md`](INDEPENDENT_REVIEW.md) |
| How to install and run it | [`../README.md`](../README.md) |
| What changed in each release | [`../CHANGELOG.md`](../CHANGELOG.md) |

## 2. The pipeline in one table

PlasBench benchmarks tools that reconstruct or classify plasmids from sequencing data. For each isolate it has a **complete reference genome of the same
isolate** (the truth), runs the tools on a short-read assembly built from the isolate's reads, and scores each tool's predicted plasmid sequence against
the truth. It never compares one isolate's plasmids with another's, and it is not a diagnostic or an epidemiological tool.

| Stage | Script | What happens | Main outputs |
|---|---|---|---|
| 0 | `scripts/00_setup.sh` | Create folders, check required tools and databases, offer to install what is missing | `results/` layout |
| 1 | `scripts/01_download.sh` | Download each isolate's complete reference and matched Illumina reads; a failed download is recorded and skipped, not fatal | `data/<sample>/`, `download_status.tsv` |
| 2 | `scripts/02_truth.sh` | Label every reference sequence plasmid or chromosome; annotate replicons, MOB, IS elements and AMR genes; detect multimers; measure repeat content and depth anomalies | `truth.tsv`, `truth_features.tsv`, label-scheme and audit tables |
| 3 | `scripts/03_assemble.sh` | **Short-read QC gate**, quality trimming, assembly, assembly measurement and **assembly selection policy** | `short_read_qc.tsv`, `assembly_candidates.tsv`, `assembly_status.tsv` |
| 4 | `scripts/04_run_tools.sh` | Run each enabled tool; skip samples rejected by QC or without an eligible assembly, saying why; write one standard predicted-plasmid FASTA per tool | `<sample>/pred_<tool>.plasmid.fasta`, `tool_status.tsv` |
| 5 | `scripts/05_score.sh` | Map each prediction to the reference with minimap2 and score it at every layer; export bins; analyse candidate multiplicity | `scores.tsv`, per-plasmid tables, bin tables, multiplicity tables |
| 6 | `scripts/06_aggregate.sh` | Combine everything into the leaderboard, statistics, robustness analyses, audits, the PlasEval comparison gate and the HTML report | `benchmark.leaderboard.*`, `benchmark.*.tsv`, the report |
| 7 | `scripts/07_long_read_reconstruct.sh` | Optional native long-read and hybrid reconstruction (Flye, Plassembler, Hybracter, Trycycler) | long-read and hybrid predictions |
| 8 | `scripts/08_operational_reconstruct.sh` | For one new isolate with no truth, run only the single method the benchmark recommends | operational reconstruction and selection report |

`scripts/run_all.sh` runs the stages in order (`bash scripts/run_all.sh 3 4 5` runs only those). The same pipeline can be driven from a window
(`plasbench ui`, section 3.18) or from the command line (`python -m plasbench run`).

## 3. What was implemented, capability by capability

Each block answers the same five questions: what it does, why it exists, where it lives, what checks it, and what it does not do.

### 3.1 Ground truth and the reference standard

- **What.** Every reference sequence of an isolate is labelled plasmid or chromosome from the NCBI sequence report, never from a tool under test. Each
  truth assembly gets a **reference tier** (how it was built and polished), an **independence class** (independent, partially independent, dependent,
  unknown: whether the truth shares evidence with the tools), and a **structured evidence record** of six fields (assembly technology, circularity,
  read support, replicon evidence, structural integrity, independent validation). The headline ranking uses only independent references of tier 2 or
  better; if none qualifies, the primary analysis is reported as unavailable rather than quietly using weaker truth.
- **Why.** A benchmark is only as reliable as its truth. A short-read-first truth shares repeat-resolution errors with the tools it judges; a truth polished
  with the benchmark's own reads favours tools that use those reads.
- **Also checks.** Tandem multimers in the truth (`detect_dimers.py`: dimers up to six copies, collapsed or flagged), three labelling schemes compared
  (`label_schemes.py`), labels screened against replicon and MOB evidence (`audit_truth_labels.py`, `label_truth_evidence.py`), overlap between the databases
  that labelled the truth and the tools' own databases (`truth_marker_overlap.py`), k-mer repeat content (`repeat_content.py`) and read-depth anomalies
  (`truth_depth_anomalies.py`) of the truth.
- **Reference evidence audit (new).** `reference_evidence_audit.py` joins all of the above into one row per isolate: strong, usable with caveats or weak, with
  every reason in words (`benchmark.reference_evidence_audit.tsv`, report section *Reference evidence*). A missing input can only lower the status.
- **Where.** `python/make_truth.py`, `truth_provenance.py`, `collect_truth_provenance.py`, `reference_evidence_audit.py`; stage 2 and stage 6; `docs/METHODS.md`
  ("Ground truth", "Research design"). **Tests.** `test_make_truth.py`, `test_collect_truth_provenance.py`, `test_reference_evidence_audit.py`.
- **Limits.** Tiers rest on NCBI free text and sheet declarations, not on independent confirmation. A reference that is independent but wrong cannot be detected.

### 3.2 Scoring: what is measured for every tool on every isolate

PlasBench projects each tool's predicted sequence onto the isolate's reference with minimap2 and scores it in layers. The layers answer different
questions and are never merged into one number.

| Layer | Question | Module |
|---|---|---|
| Base-level confusion (precision, recall, F1) | How many plasmid bases were recovered, and how many chromosome bases were wrongly included? | `score_plasmids.py` |
| Masked nucleotide accuracy and missing regions | How accurate is the sequence where the truth can support a statement, and which plasmid regions are absent? | `alignment_accuracy.py`, `mask_accuracy.py`, `scorable_truth.py` |
| Bin matching and length-weighted binning F1 | For tools that group contigs, how well do the groups match the true plasmids (globally optimal one-to-one matching)? | `score_bins.py`, `matching.py` |
| CPRR (correct plasmid reconstruction rate) | What fraction of true plasmids is reconstructed to the stated coverage, identity and contamination limits? | `score_plasmids.py`, `plasbench_common.py` |
| Structure and feature preservation | Are genes and features kept, and in the right order (NGOC)? Are structural discordances present? | `feature_preservation.py`, `call_structural_variants.py` |
| Bin quality | How many bins reach each quality tier; homogeneity and completeness | `bin_quality.py` |
| Contig-level classification | Per-contig precision, recall, F1 and MCC, with an independent second scorer as a cross-check | `contig_classification.py`, `contig_crosscheck.py` |
| Burden of unverified sequence | How much predicted sequence has no reference support? | `score_plasmids.py` (leaderboard column) |

Failure is scored as zero and tools are ranked on the isolates all of them share, so a tool cannot gain by failing on hard isolates. The metric registry
(`metric_registry.py`, `config/metrics.tsv`) states what each metric is *for*, so a metric is not applied to a task it does not suit.

- **Tests.** `test_scoring.py`, `test_scoring_adversarial.py` (oracle, empty, whole-genome, chromosome-only and plasmid-free predictions, hand-computed
  expectations), `test_mask_accuracy.py`, `test_feature_preservation.py`, `test_bin_quality.py`, `test_zero_plasmid_isolate_scoring.py`.
- **Limits.** The alignment filters (200 bp, identity 0.90, query coverage 0.20, MAPQ 20) and the CPRR limits (95% coverage, 99% identity, 5%
  contamination) are provisional conventions. Their effect on the ranking is measured (3.5) but they are not expert-validated. By default a predicted base
  that never aligns is not counted as a false positive; the strict-F1 variant counts it.

### 3.3 Three evaluation tasks, three endpoints

- **What.** Each tool belongs to one task and is ranked only against tools of the same task: *classification* (labels sequence as plasmid or not; endpoint
  base-level F1), *binning reconstruction* (groups existing contigs; endpoint length-weighted binning F1) and *sequence reassembly* (produces new
  sequence; endpoint isolate-level CPRR). Task comes from the registry (`config/tool_capabilities.tsv`), not from the tool's output format.
- **Why.** Ranking a classifier and a reassembler on one number rewards the wrong behaviour. Strict derivation of the task was added after the third review.
- **Where.** `python/headline_design.py`, `tool_capabilities.py`; PRs #75, #90. **Tests.** `test_evaluation_task.py`, `test_tool_capabilities_registry.py`.

### 3.4 Statistics

- **What.** Exact means, a cluster-aware bootstrap and exact sign-flip permutation tests. The unit of resampling is the independent cluster (BioProject,
  clonal group), not the isolate, so many isolates from one study count once. A minimum number of clusters is enforced, and when one or two studies
  dominate a cohort the interval method falls back to a safer one and says so. Multiple comparisons are controlled with Holm correction.
  `power_analysis.py` states how large a difference the cohort could detect.
- **How it was checked.** `simulate_validation.py` measures interval coverage and the false-positive rate of the tests under the actual cluster structure;
  results are in `docs/STATS_VALIDATION.md`. The default cluster-robust interval can under-cover when one or two studies dominate: that is documented, not hidden.
- **Where.** `python/resampling.py`, `aggregate_results.py`, `simulate_validation.py`, `power_analysis.py`; PRs #57, #58, #77, #78, #90.
  **Tests.** `test_resampling_equivalence.py`, `test_aggregate.py`, `test_power_analysis.py`, `test_leaderboard_significance.py`.
- **Limits.** With fewer than six independent clusters a permutation test cannot reach p < 0.05. Real cohorts have not yet been used to validate coverage.

### 3.5 How fragile is a ranking?

- **Scoring choices (`rank_sensitivity.py`, `benchmark.rank_robustness.tsv`).** Re-ranks under changed alignment filters, minimum contig length, three labelling
  schemes, strict F1, per-plasmid recovery, micro versus macro averaging, cohort subsets (without lower-tier or partly dependent references) and the CPRR threshold
  sweep. Reports Kendall tau and whether the leader changes.
- **Cohort composition (new, `ranking_stability.py`).** Re-ranks after leaving out each study, then each species, and with every study weighted equally;
  reports the largest study's and species' share of the cohort, whether the leader changes and a verdict (stable, fragile, not assessed). Files:
  `benchmark.ranking_stability.tsv`, `.study_sensitivity.tsv`, `.species_sensitivity.tsv`; report section *Ranking stability*; switch `RUN_RANKING_STABILITY`.
- **Assembly (new, `assembler_sensitivity.py`).** Given the scores of two or more runs of the same cohort that differ only in the assembly, re-ranks the tools
  on the shared isolates and says whether the leader depends on the assembler. Switch: `ASSEMBLER_SENSITIVITY_RUNS`; optional standalone HTML.
- **Evidence and safeguards (`evidence_status.py`, `safeguard_ablation.py`, `contig_clustering.py`; shared loader `run_inputs.py`).** States which claims a
  run supports; removes or adds one safeguard at a time and judges the hypotheses of `config/research_hypotheses.tsv`; computes contig-level homogeneity,
  completeness and NMI as published benchmarks do and compares metric families. Switches: `RUN_EVIDENCE_ANALYSES`, `CONTIG_CLUSTERING_BOOTSTRAP`.
  Tests: `test_prior_work_analyses.py`. Descriptive only; tested on constructed runs, with no real multi-tool result yet. See `docs/RESEARCH_QUESTION.md`
  and `docs/PRIOR_WORK_ADOPTION.md`.
- **Filtered and repeated sequence (`repeat_resolution.py`).** Adds lower, upper and strict resolved values beside the registered scores; checked on
  simulated truth (`test_simulated_truth.py`).
- **Archive and rebuild (`archive_run.py`).** Checksummed copy of a run and re-scoring from it (`test_archive_run.py`); RFPlasmid model per organism
  (`rfplasmid_species.py`). No outside party has rebuilt a run yet.
- **Tests.** `test_rank_sensitivity.py`, `test_cprr_robustness.py`, `test_ranking_stability.py`, `test_assembler_sensitivity.py`.
- **Limits.** The two new analyses have run on constructed cohorts only. All three are descriptive and never change the leaderboard.

### 3.6 Leakage: can a tool have seen the answer?

- **What.** Each tool's own database release date is recorded and compared with the truth's release date, with a configurable cutoff policy (fixed date or date
  basis, settable in the window; PR #96). `flag_database_overlap.py` flags isolate-tool pairs where the truth may be in the tool's database;
  `database_containment.py` checks at the sequence level where the database is installed; recovery on plasmids absent from a tool's database is reported beside the headline.
- **Where.** `python/flag_database_overlap.py`, `database_containment.py`, `database_provenance.py`, `config/tool_database_releases.tsv`.
  **Tests.** `test_leakage_visibility.py`, `test_database_provenance.py`.
- **Limits.** For tools whose database is not installed the sequence-level screen cannot run and only the date screen applies. Not every tool publishes a date.

### 3.7 Pre-registration

- **What.** The scoring parameters that decide a ranking are written to `config/prereg.tsv`, can be proposed, edited as a draft and then frozen with a hash;
  a strict freeze refuses later change, and every run records the values it used.
- **Where.** `python/freeze_prereg.py`, `docs/PREREGISTRATION.md`; PRs #14, #55. **Tests.** `test_script_wiring.py` and the freeze checks in the preregistration tests.

### 3.8 Agreement with PlasEval (the binning evaluation framework)

- **What.** PlasBench computes the PlasEval-style normalised dissimilarity (extra, missing, split and join components) with **repeat-aware** pairing of contigs
  that sit in several bins (branch and bound, capped, with a stated upper bound when the cap is reached). The paper's 53 *E. coli* isolates ship as the
  `plaseval-ecoli53` cohort with the paper's published bins, and PlasBench's numbers were compared with the **original program** (github.com/acme92/PlasEval, commit
  8238356, never bundled).
- **Result.** On 59 constructed and random cases PlasBench and the original agree. On the paper's real bins the original finished 211 of 212 isolate-tool pairs
  and PlasBench agreed within 0.001 on 210, with no disagreement; one pair differs by 0.003 because PlasBench's search hit its cap there (an upper bound); one pair
  timed out in the original. See `docs/PLASEVAL_REPLICATION.md`.
- **Anyone can confirm it.** `python python/plaseval_replication.py --out-dir out` writes an HTML report with the comparison. It uses the original program if
  installed (`--plaseval-src`), otherwise the recorded reference run in `cohorts/plaseval_ecoli53/original_reference.tsv`, and says which. In a normal benchmark,
  stage 6 runs a **comparison gate** (`plaseval_gate.py`, `RUN_PLASEVAL_GATE`: auto, on, off) that compares every exported bin set with the original and writes a verdict
  (PASS, FAIL, PARTIAL, NOT_RUN, NO_DATA).
- **Where.** `python/bin_agreement.py`, `plaseval_gate.py`, `plaseval_replication.py`, `report_fig_binerrors.py`; `cohorts/plaseval_ecoli53/`; PRs #87, #91, #94.
  **Tests.** `test_bin_agreement.py`, `test_plaseval_crosscheck.py` (needs a PlasEval checkout), `test_plaseval_gate.py`, `test_plaseval_cohort.py`, `test_report_fig_binerrors.py`.
- **Limits.** This validates the binning dissimilarity, not every PlasBench metric. The paper's own printed figures have not been compared.

### 3.9 Input control: short-read QC and assembly selection

- **Short-read QC gate** (`short_read_qc.py`, stage 3, `SHORT_READ_QC_MODE`: off, report, enforce; default report). Before assembly each read pair is measured (file integrity,
  read count, estimated depth, read length, GC deviation) against thresholds in `config/short_read_qc_thresholds.tsv` and given PASS, WARN or REJECT with reasons.
  Integrity failures always reject. In *enforce* mode a REJECT is excluded from the primary analysis and stage 4 says why; in *report* mode nothing is excluded but every
  REJECT is flagged. Outputs: `short_read_qc.tsv`, `short_read_qc_status.tsv`; report section *Short-read QC*.
- **Assembly selection policy** (`assembly_selection.py`, `ASSEMBLY_SELECTION_MODE`: fixed or quality; `ASSEMBLY_ALSO` keeps alternative assemblers). Each candidate
  assembly is measured (contigs, N50, L50, length, GC, optional read support); the selection rule uses measured columns only, never the truth or any score, and nothing is
  silently substituted. An assembly outside the eligible size range is marked ineligible and its samples are skipped with the reason. Outputs: `assembly_candidates.tsv`;
  report section *Assembly selection*.
- **Assembly adequacy** (`assembly_adequacy.py`) separates "the assembly never contained the plasmid" from "the tool failed to find it".
- **Frozen thresholds** (`docs/THRESHOLD_FREEZE.md`). The ten short-read QC limits were frozen on 17 November 2026 from a real-read pilot (`qc_pilot.py`: the first read pairs of 40 real runs of
  public-v4, `docs/validation/short_read_qc_pilot.tsv`) and the ENA read counts of 7,129 runs; the file hash `0727af448900` is stored in every QC row. One value changed before freezing
  (`adapter_fraction` lost its reject limit: adapters are trimmed, and a good run had 66%). The assembly size limit (8.5 Mb) and GC spread limit (0.12) are frozen unchanged, with their evidence.
  Not frozen, with the reason: `MIN_ASSEMBLY_ADEQUACY` and the candidate-multiplicity limits need a real multi-tool run; `gc_deviation` is inert by default and not backed by the pilot.
- **Tests.** `test_short_read_qc.py`, `test_short_read_qc_stage.sh`, `test_assembly_selection.py`, `test_assembly_selection_stage.sh`, `test_assembly_adequacy.py`, `test_threshold_freeze.py`.
- **Limits.** The QC thresholds are not platform-specific (the pilot is Illumina paired reads from public runs). Running every tool on
  every alternative assembly is a separate run per condition (3.5).

- **Assembly failure diagnosis and resource check** (`assembler_diagnosis.py`, `preflight_resources.py`, stage 3, `ASSEMBLER_AUTO_RETRY`, `CAP_THREADS_TO_CPUS`, `PLASBENCH_SKIP_DISK_CHECK`). When fastp, SPAdes or Unicycler fails, the log is classified (disk full, out of memory,
  memory limit, threads, CPU feature, broken Python, truncated reads, mismatched mates, short or empty reads, read-only or missing files, stale output folder, missing tool, network, or "not recognised" with the last lines) and one block names the cause, the evidence line and the advice;
  `assembly_status.tsv` gains `cause` and `advice`. A cause that belongs to the computer stops stage 3 at the first isolate (exit 5); out of memory and a stale folder get one retry. Before stages 0, 2 and 3 free disk, memory, usable CPUs and writable folders are checked against an estimate: only the working set of the first isolates can block a run (exit 6), a whole cohort that will not fit is a warning with a `--max-isolates` suggestion, and a rolling guard (`disk_guard`, `PLASBENCH_DISK_RESERVE_GB`) stops stages 1 and 3 cleanly before an isolate that no longer fits. Under WSL the Windows drive holding Ubuntu's virtual disk is measured for the distribution this process runs in, with the evidence printed (`PLASBENCH_VDISK_MIN_GB`). Reference annotation is cached by reference checksum and tool versions (`ANNOTATION_CACHE_DIR`).
  **Tests.** `test_assembler_diagnosis.py` (fixtures written from knowledge of the message formats, not captured logs), `test_preflight_resources.py`, `test_disk_guard.sh`, `test_stage3_failure_diagnosis.sh`, `test_annotation_cache.py`, `test_run_status.py`.
### 3.10 Candidate multiplicity: when a tool reports several sequences for one plasmid

- **What.** Every predicted record is kept and accounted for. Per true plasmid the report gives the candidate count, the best single candidate's coverage, the **combined
  coverage as the union of aligned intervals** (never the sum of lengths), redundancy, off-target bases, chimeric candidates and unmapped bases. Each candidate gets a
  relationship: primary, complementary fragment, redundant, chimeric, off-target or unmapped. A tool cannot improve its score by emitting many overlapping candidates without it showing.
- **Outputs.** `benchmark.candidate_multiplicity.tsv`, `benchmark.candidates.tsv`, `benchmark.candidate_intervals.tsv`; report section *Reconstruction multiplicity* with
  coverage tracks drawn against the reference. The existing scores are unchanged.
- **Where.** `python/candidate_multiplicity.py`, `report_reviewers.py`. **Tests.** `test_candidate_multiplicity.py` (complete, fragmented, duplicated, chimeric, off-target cases), `test_report_reviewers.py`.
- **Limits.** Alternative circular paths are not modelled; repeat-driven ambiguity is flagged, not resolved. No real-cohort run has been reviewed yet.

### 3.11 AMR placement, structure and biological features

- **What.** AMR truth is drafted from reference annotation (never from a tool), reviewed by a person and promoted deliberately (`derive_amr_truth.py`, `promote_amr_truth.py`).
  `score_amr_placement.py` scores each gene copy at its position: not recovered, shared contig, unassigned contig, on the wrong plasmid or correctly placed, by output type.
  `feature_preservation.py` reports full-length versus partial recovery of replicon, mobility, IS and AMR features and gene-order conservation. SV-PRR reports CPRR counting
  structural discordance, beside CPRR, as an unvalidated descriptive measure.
- **AMR regions view (new).** `report_amr_regions.py` draws every resistance region of the truth (genes coloured by class, with insertion sequences, integrase or integron, replicon, mobility, transfer and metal-resistance context around them) with one lane per tool showing, gene by gene, correct plasmid, wrong plasmid, shared or unassigned contig, or not recovered, plus whether the flank is covered, and a verdict per region (intact, partial, lost; "attributed" for tools that do not bin). A funnel table shows where resistance information is lost: recovered, on the correct plasmid, flank covered, region intact. Interactive: choose a region, show or hide tools and gene classes, zoom, hover or focus to highlight a gene across every lane, click to pin its details. It re-draws what `score_amr_placement.py` already scored and changes no score.
- **Where.** `python/score_amr_placement.py`, `report_amr_regions.py`, `feature_preservation.py`, `call_structural_variants.py`, `annotate_reference.py`, `stratify_recovery.py` (recovery by replicon,
  MOB, size and AMR carriage). **Tests.** `test_amr_truth.py`, `test_derive_amr_truth.py`, `test_feature_preservation.py`, `test_stratify_recovery.py`, `test_report_amr_regions.py`.
- **Limits.** Mobile-element context and gene-neighbourhood preservation go only as far as the element and order checks; per-plasmid consistency of replicon, MOB and AMR is not cross-checked.

### 3.12 The recommender and the operational path

- **What.** A decision-support model recommends a tool for an isolate from **truth-free** features only (assembly statistics, depth and similar measured before any
  reconstruction); truth-derived fields are excluded by an enforced list. It is validated by holding out whole studies, clonal groups or species, compared with the
  global-best and organism-best baselines, checked for calibration, and it abstains when evidence is insufficient. Stage 8 reconstructs one new isolate using only the method
  the benchmark recommends, with a selection report.
- **Where.** `python/fit_recommendation_model.py`, `evaluate_recommender.py`, `leave_taxon_out.py`, `validate_recommendations.py`, `recommendation_model.py`,
  `select_operational_method.py`, `scripts/08_operational_reconstruct.sh`; PRs #49, #68. **Tests.** `test_fit_recommendation_model.py`, `test_recommendation_model_features.py`, `test_recommendation_validation.py`.
- **Limits.** Evidence so far is synthetic or from the shipped cohorts; evaluation on independent real studies is open.

### 3.13 Long-read and hybrid tracks

- **What.** Separate analysis tracks (short-read, long-read, hybrid) so tools are not ranked across technologies. Stage 7 runs native long-read and hybrid reconstruction
  (Flye with MOB-recon, Plassembler, Hybracter, Trycycler). A long-read-only assembler is not treated as a plasmid caller, because that would label chromosome as plasmid.
- **Where.** `scripts/07_long_read_reconstruct.sh`, `config/tool_capabilities.tsv` (`analysis_track`). **Tests.** `test_read_quality_ladder.py`, `test_depth_ladder.py` for the depth and quality ladders.

### 3.14 Metagenomics

- **What.** A separate workflow for graph-aware metagenomic predictions with its own endpoints and a physical mock-community control: validation of community manifests and tool
  intake, scoring, a synthetic-community design generator, truth-status labels, and an audit of comparability and leakage.
- **Where.** `python/metagenomics.py`, `audit_metagenomic_cohort.py`, `design_synthetic_communities.py`, `validate_metagenomic_intake.py`, `docs/METAGENOMICS.md`, `cohorts/metagenomics-*.tsv`.
  **Tests.** `test_metagenomics.py`, `test_metagenomic_classification.py`, `test_metagenomic_adversarial.py`, `test_metagenomics_real_cohort.py`.
- **Limits.** Independent metagenomic truth is limited; host assignment is separate from sequence recovery and is only partly evaluated.

### 3.15 Cohorts and data

- **What.** Locked, versioned cohorts: `public-v1`, `public-v2`, `public-v3` (98 isolates with provenance recorded from NCBI evidence), the PlasEval cohort `plaseval-ecoli53`
  (53 isolates), a contributed RefSeq/SRA candidate pool with a seeded, cluster-aware importer (PR #95), and the metagenomic cohorts. Tools for discovering, curating, validating and
  locking cohorts, a cross-cohort accession ledger, and a path for contributing a new isolate on a local git branch.
- **Where.** `cohorts/`, `python/discover_ncbi_cohort.py`, `curate_cohort.py`, `validate_cohort.py`, `build_accession_ledger.py`, `import_contributed_cohort.py`, `prepare_contribution.py`.
  **Tests.** `test_cohort_validation.py`, `test_accession_ledger.py`, `test_import_contributed_cohort.py`.
- **Candidate cohorts from publications (new).** The cohorts of three publications are adopted as *candidates*, not released benchmarks: plsMD filtered (80 isolates, 244 plasmids), plsMD novel (68 isolates, 269 plasmids, reported absent from PLSDB) and the MOB-suite benchmark (133 closed genomes, 377 plasmids), with the raw supplement tables, ENA run metadata, and a per-isolate ground-truth summary from the Teixeira repository. Every unresolved field is blank, never guessed: assembly accessions are not resolved, truth independence is unverified, and the caveats found while adopting them are written down (the plsMD filtered set is a subset of the MOB-suite set; 23 of 68 novel runs were public before the stated sequencing date; the novel runs fall in only 6 BioProjects, so they need dependence-aware holdouts). Files: `cohorts/candidates/PUBLICATION_COHORTS.md`, `python/build_publication_cohort_candidates.py`. **Tests.** `test_publication_cohort_candidates.py`.
- **Limits.** Cohorts are small and taxonomically narrow, mostly Gram-negative, with no plasmid-free isolates in the released cohort. The adopted candidates have no resolved assemblies yet.

### 3.16 Bring your own tool

- **What.** A user declares a tool in one manifest; PlasBench installs it, runs it, converts its output to the standard prediction files, scores it and reports it, with the same
  evaluation task and track rules as built-in tools. Commands: `plasbench tools list|validate|show|new|add|install`.
- **Where.** `python/user_tools.py`, `user_tool_adapter.py`, `user_tool_detect.py`, `user_tool_source.py`, `docs/ADDING_TOOLS.md`; PR #46 (several tasks, URL/local sources and `format = auto` added afterwards). **Tests.** `test_user_tools_manifest.py`, `test_user_tool_adapter.py`, `test_user_tool_detect.py`, `test_user_tool_source.py`, `test_user_tool_multitask.py`, `test_user_tool_stage.sh`, `test_user_tool_multitask_stage.sh`.

### 3.17 The HTML report

- **What.** One self-contained page with a left rail of views, the headline and recommendation first, then analytics in story order. It includes: the leaderboard and scorecard,
  radar fingerprints, precision-recall, a heat table of every metric, CPRR distributions and a forest plot, circular plasmid maps and an interactive map viewer, 3D views, the
  plasmid matrix with per-isolate FASTA download, the binning error profile (PlasEval cohort), the MultiQC-style QC table, the QUAST-style assembly heat table and the Alvis-style
  candidate tracks (new), ranking stability and reference evidence (new), the interactive AMR regions view and synteny ribbons (new: how each tool's records sit on a truth plasmid in order and orientation, with forward and reverse blocks, identity shading, filters and a details panel), and a "?" help dialog on every section. Nothing is hidden: a section with nothing to show says "Not run" and
  why, and every output file is registered with the section that shows it (section 7). Export to PDF with headless Edge or Chrome; a sample report built from offline demo data is
  linked from the README.
- **Where.** `python/build_html_report.py` and the `report_*` modules (section 6), `report_surfaces.py` (the registry), `docs/images/`. PRs #24-#38, #70, #94, #97.
  **Tests.** `test_report_javascript.py`, `test_visual_report.py`, `test_report_surfaces.py`, `test_report_reviewers.py`, `test_report_amr_regions.py`, `test_report_synteny.py`, `test_stage_dimensions.sh`.

### 3.18 The PlasBench window

- **What.** `plasbench ui` opens a local window (own browser profile, session key) to configure and run a benchmark, see what is already installed (databases, data, study
  folders), follow and resume runs that survive disconnects, edit `.gitignore`, set the leakage cutoff, check for updates and upgrade in one click, and read cohort details and help.
  A desktop icon launches it. Runs are sessions that can be listed, followed, resumed and reopened.
- **Studies and the working directory.** Every benchmark is a study folder in the working directory (`studies.py`, `workspace.py`): a validated workspace picker with recent folders, a lazy folder tree in the
  side panel, and `git init` in the **working directory** (one repository for all studies, with a managed ignore block that reaches into every study; a study with a repository of its own is left out).
  `study_manage.py` adds notes and tags, rename, copy, archive and restore (nothing is deleted), delete with the files and bytes shown first and the study's name typed back, and zip bundles with a
  manifest and checksums (import refuses path traversal, oversized bundles and damaged files). Design ideas follow GenoSuv's working folder; rename, copy, archive and bundles go beyond it.
- **Where.** `plasbench/` (`webui.py`, `appwindow.py`, `desktop.py`, `jobrunner.py`, `runprogress.py`, `updatecheck.py`, `studies.py`, `study_manage.py`, `workspace.py`, `gitops.py`); PRs #46, #47, #51, #72, #83, #86, #88, #89, #92, #96.
  **Tests.** `test_webui.py`, `test_job_survival.py`, `test_update_check.py`, `test_desktop_window.py`, `test_workspace_studies.py`, `test_study_manage.py`.

### 3.19 Installation, environments and databases

- **What.** `plasbench install-tools` installs registered tool profiles, each tool in its own pinned environment where it conflicts with others (MOB-suite, PlaScope, Plasmer, PlasmidHunter,
  Trycycler and Medaka); tool databases are kept once per machine; downloads are resumable; an optional tool that cannot install no longer fails `install-tools all`; an offline
  `--archive` install and a clear message for a DNS failure. Mash, samtools, barrnap and the annotation callers are wired into the install pipeline, and a drift test fails if
  code needs a binary the pipeline does not install.
- **Where.** `env/`, `scripts/install_latest.sh`, `scripts/00_setup.sh`, `python/tool_installer_registry.py`, `config/tool_installers.tsv`; PRs #15, #28, #29, #41-#43, #81, #82, #84, #85.
  **Tests.** `test_install_wiring.py`, `test_tool_installer_registry.py`, `test_container_hygiene.py`, `test_readme_install_paths.py`.

### 3.20 Reproducibility and provenance

- **What.** A run manifest records tool versions, database versions and dates, settings that change a ranking and checksums of the inputs (`write_manifest.py`); a conda lock file and a
  container pin the environment; `compare_runs.py` checks that a repeated run gives the same answer; every study can be its own git repository, with run folders, sequence and
  patient-level files kept out of git by rule and heavy files never tracked (PRs #53, #54, #56).
- **Tests.** `test_compare_runs.py`, `test_study_git_data_rules.py`, `test_git_heavy_files.py`, `test_container_hygiene.py`.
- **Limits.** Databases and some tools are not lock-pinned; an independent third-party re-run has not been made.

### 3.21 Performance and resources

- **What.** Per tool: wall-clock and CPU time, peak memory, success rate, resource failures (timeouts and out-of-memory kills, counted apart from tool failures), efficiency and scaling
  (`performance_summary.py`). Faster exact statistics, streaming and parallel downloads (PRs #16, #27), crash-safe and resumable stages 2 and 3 (PR #59), and a thread budget.
  Resource *estimates* for a full run are in the README; a measured pilot on the target hardware is open.
- **Tests.** `test_performance_summary.py`, `test_thread_budget.sh`, `test_parallel_execution.sh`, `test_assemble_crash_safe.sh`.

### 3.21a Guards on the run tables and on synthetic data

- **What.** Before anything is ranked, `run_consistency.py` checks that the score, status and failure tables describe the same runs: duplicate runs, a completed run with no score and
  no recorded failure, a score for a sample the status table does not list for a tool it does list (errors that stop aggregation unless `ALLOW_INCONSISTENT_RUNS=1`, when the report
  carries a banner), and a sample missing from the sheet or a tool the status table does not cover (warnings). A malformed or truncated score table stops with the file, line and
  value. `data_nature.py` refuses a run that mixes synthetic (`sample_origin = synthetic`) and real samples, and puts a "Demonstration data" banner on an all-synthetic report.
  `score_bins.py --pred-fasta` also counts the bases of a bin's contigs that align nowhere (`bin_unaligned_bp`, `lw_bin_f1_strict`) beside the headline.
- **Where.** `python/run_consistency.py`, `data_nature.py`, `score_bins.py`, `aggregate_results.py`, `build_html_report.py`; `docs/INDEPENDENT_VERIFICATION.md` section 12.
  **Tests.** `test_run_consistency.py`, `test_bin_unaligned.py`.

### 3.22 Review, evidence and documentation

- **What.** The independent review (`INDEPENDENT_REVIEW.md`, every claim tied to a file and line, with a checking test), the external review log (R1 to R9: who reviewed, what
  was found, what validated each answer), the 215-question assessment matrix, the 500-question and 108-question banks answered in `FAQ.md` and `FAQ_QUESTION_BANK.md`, the Scientific
  Guide and Methods, and this catalogue.
- **Tests.** `test_independent_review_ledger.py`, `test_external_review_log.py`, `test_reviewer_matrix.py`, `test_guide_docs.py`, `test_doc_versions.py`.

## 4. Following one number from raw data to the report

Take the dissimilarity between MOB-recon's bins and the truth for one isolate.

1. Stage 1 downloads the isolate's complete reference and reads. Stage 2 labels each reference sequence plasmid or chromosome (3.1).
2. Stage 3 checks the reads (QC gate), trims and assembles them, measures the candidate assemblies and picks one by a declared rule (3.9).
3. Stage 4 runs MOB-recon on the chosen assembly and writes its bins as a standard file.
4. Stage 5 maps the assembly contigs to the reference, matches each predicted bin to a true plasmid by globally optimal one-to-one matching, and exports the bins in PlasEval's
   input form. The dissimilarity is computed with repeat-aware pairing (3.8) and written to `scores.tsv`.
5. Stage 6 ranks the tools on their task's endpoint over the shared isolates with cluster-aware intervals (3.3, 3.4), re-ranks under changed choices and cohort subsets (3.5),
   compares the dissimilarity with the original PlasEval program if it is installed (3.8), and builds the report.
6. In the report the number appears in the leaderboard, in the binning error profile and in the agreement table, each with the file it came from (section 7).


## 5. The tools

The registry (`config/tool_capabilities.tsv`) lists 26 entries: 20 real tools and 6 baselines used to calibrate the scores (a baseline is a trivial predictor every real tool should beat). Each tool is bound to one evaluation task, and that task, not its output format, decides which endpoint ranks it.

| Tool | Method class | Track | Evaluation task | Validation status |
|---|---|---|---|---|
| `mob_recon` | binning | short_read | binning_reconstruction | real_binary_checked |
| `platon` | classification | short_read | classification | real_binary_checked |
| `plasmidspades` | reassembly | short_read | sequence_reassembly | real_binary_checked |
| `gplas2_mob` | binning | short_read | binning_reconstruction | real_binary_checked |
| `gplas2_external` | binning | short_read | binning_reconstruction | real_binary_checked |
| `flye_mob_recon` | binning | long_read | binning_reconstruction | adapter_tested |
| `plassembler` | reassembly | hybrid | sequence_reassembly | untested |
| `hybracter_long` | reassembly | long_read | sequence_reassembly | adapter_tested |
| `hybracter_hybrid` | reassembly | hybrid | sequence_reassembly | adapter_tested |
| `trycycler_mob_recon` | binning | long_read | binning_reconstruction | adapter_tested |
| `genomad` | ml_classification | short_read | classification | real_binary_checked |
| `plasme` | ml_classification | short_read | classification | adapter_tested |
| `rfplasmid` | ml_classification | short_read | classification | real_binary_checked |
| `plasmidhunter` | ml_classification | short_read | classification | real_binary_checked |
| `plasmer` | ml_classification | short_read | classification | adapter_tested |
| `plascope` | classification | short_read | classification | real_binary_checked |
| `plasgraph2` | ml_classification | short_read | classification | real_binary_checked |
| `plsmd` | reassembly | short_read | sequence_reassembly | adapter_tested |
| `plasbin_flow` | binning | short_read | binning_reconstruction | adapter_tested |
| `plasmidec` | classification | short_read | classification | real_binary_checked |
| `baseline_coverage` | baseline | short_read | classification | not_applicable |
| `baseline_reference` | baseline | short_read | classification | not_applicable |
| `baseline_replicon` | baseline | short_read | classification | not_applicable |
| `consensus_k` | consensus | short_read | binning_reconstruction | not_applicable |
| `consensus_k_rules` | consensus | short_read | binning_reconstruction | not_applicable |
| `consensus_mob_gplas2` | consensus | short_read | binning_reconstruction | not_applicable |

## 6. Every module

461 modules in `python/`. Every one has a header that says what it is for; the one-line summary below is taken from it.

### Truth, references and cohorts

| Module | What it does |
|---|---|
| `audit_truth_labels.py` | Screen truth labels (PLASMID / CHROMOSOME) against replicon and MOB evidence. |
| `build_accession_ledger.py` | Regenerate the cross-cohort accession ledger from every released lock file. |
| `build_hybrid_truth.py` | Build a truth reference in-house via hybrid (long+short read) assembly, |
| `build_plasmid_reference_set.py` | One-time build step for classify_operational_plasmid.py's small, curated |
| `characterise_dataset.py` | Characterise each isolate of the cohort in one table: benchmark.dataset_features.tsv (plan C1). |
| `collect_truth_provenance.py` | record how each cohort truth assembly was built, |
| `compute_assembly_stats.py` | Compute per-sample reference-assembly stats for cohort QC anomaly flagging. |
| `compute_difficulty_features.py` | Compute per-isolate DIFFICULTY features from the truth reference (and, |
| `curate_cohort.py` | Turn candidate assembly/SRA pairs into a strict, reviewable PlasBench cohort. |
| `detect_dimers.py` | find truth plasmids that are tandem multimers of themselves (dimers, trimers and higher, up to 6 copies) and, |
| `discover_design_cohort.py` | find NCBI isolates that satisfy the headline |
| `discover_ncbi_cohort.py` | Discover strict candidate pairs from NCBI for one or more organism names. |
| `discover_plasmid_free.py` | Find plasmid-free negative controls: complete genomes with a single replicon, a long-read truth and a paired Illumina run. |
| `estimate_download.py` | Estimate what stage 1 is about to download, before it downloads it. |
| `fetch_ena_reads.py` | download a paired-end run's FASTQ from ENA, the European |
| `import_contributed_cohort.py` | turn the contributed RefSeq/SRA candidate pool |
| `import_external_benchmark.py` | Archive external benchmark evidence without merging it into PlasBench scores. |
| `init_local_sample.py` | Scaffold one local isolate: file layout, truth-table template, sheet row. |
| `label_schemes.py` | every truth replicon's label under the three labelling |
| `label_truth_evidence.py` | confirm each truth replicon's plasmid/chromosome |
| `long_read_support.py` | mean long-read depth per truth replicon. |
| `make_depth_ladder.py` | Create deterministic paired-read depth-ladder inputs for PlasBench. |
| `make_read_quality_ladder.py` | Create deterministic long-read read-quality-ladder inputs for PlasBench. |
| `make_truth.py` | turn an NCBI 'sequence_report.jsonl' (from `datasets download |
| `materialize_bmock12_truth.py` | Materialize the independently released BMock12 contig-level gold standard. |
| `measure_depth.py` | Measure paired-read coverage against the labelled reference length. |
| `measure_read_quality.py` | Measure mean per-base Phred quality for a long-read FASTQ. |
| `parse_teixeira2025_supplement.py` | One-time migration: turn Teixeira et al. 2025's Supplementary Table S1 |
| `prepare_contribution.py` | Validate a new-isolate contribution and stage it on a local git branch. |
| `read_pairing.py` | Pair paired-end FASTQ files in a directory by common naming conventions. |
| `reference_evidence_audit.py` | one row per isolate: how far can its truth assembly be trusted, and why? |
| `repeat_content.py` | Per-replicon k-mer repeat content of the truth reference (descriptive only). |
| `resolve_ncbi_accessions.py` | Resolve BioSample-only candidates to assembly_accession/sra_run via NCBI. |
| `review_candidate_cohort.py` | Create evidence-preserving candidate and balanced-shortlist tables. |
| `scorable_truth.py` | which true-plasmid bases CAN a prediction be scored on? |
| `simulate_reads.py` | Simulate short+long reads from a REAL, complete reference assembly, for |
| `summarize_depth_ladder.py` | Summarize PlasBench score rows from a deterministic depth-ladder experiment. |
| `summarize_read_quality_ladder.py` | Summarize PlasBench score rows from a deterministic read-quality-ladder |
| `truth_amr_linkage.py` | how far the evidence goes for "this resistance gene sits on this plasmid" on the truth reference (advisory; never scored). |
| `truth_depth_anomalies.py` | Advisory truth QC: coverage-anomaly regions from benchmark-read depth. |
| `truth_exclusion_sensitivity.py` | the headline with and without the evidence-based truth exclusion (audit AU-051). |
| `truth_ledger.py` | Truth evidence ledger: three separate questions per replicon, who decided what, and where reviewers disagree. |
| `truth_locus_slices.py` | Small regional slices of the long-read alignments around each assessed locus, for looking at by hand. |
| `truth_marker_overlap.py` | which tools share a database with the evidence that labelled the truth? |
| `truth_provenance.py` | how was each truth assembly built, and how far can it |
| `truth_read_support.py` | what the long reads say about the structure of each truth replicon (advisory; never edits truth, never scored). |
| `truth_region.py` | How far does a tool's score, and a pair's order, move across the plausible truths? |
| `truth_uncertainty.py` | Score tools under every plausible truth, and inside and outside the confident part of the truth. |
| `validate_cohort.py` | Validate a PlasBench cohort locally and against linked NCBI metadata. |
| `validate_local_inputs.py` | Check every local input before a run spends hours on it. |
| `validate_truth_table.py` | Check a truth table against the reference it describes, before scoring uses it. |

### Input control and assembly

| Module | What it does |
|---|---|
| `assembler_diagnosis.py` | Say WHY an assembler (or a read-preparation tool) failed, from the tail of its log, and what to do about it. |
| `assembler_sensitivity.py` | does the tool ranking depend on the assembly the tools were given? |
| `assembly_adequacy.py` | Per-sample assembly adequacy: can the assembly support plasmid reconstruction at all? |
| `assembly_qc_gate.py` | flag assemblies that look mixed or contaminated before a |
| `assembly_selection.py` | Assembly selection policy: which short-read assembly the tools are run on, chosen by a declared rule and never by benchmark score. |
| `run_quast_diagnostics.py` | Optional QUAST supplementary diagnostics for ONE tool's predicted-plasmid |
| `short_read_qc.py` | Short-read QC and eligibility gate: PASS, WARN or REJECT before a sample is assembled or any tool is run. |

### Scoring (per sample and tool)

| Module | What it does |
|---|---|
| `alignment_accuracy.py` | Nucleotide-level accuracy and missing-region counts for one (sample, tool). |
| `amr_truth_curation.py` | Draft AMR truth for one reference genome from several automated sources, and promote a reviewed table into the store. See docs/AMR_CURATION.md. |
| `amr_truth_store.py` | The shipped AMR truth store (cohorts/amr_truth/) and its automatic pickup by a run. See docs/AMR_CURATION.md. |
| `baseline_predictors.py` | trivial reference points that every benchmarked |
| `bin_agreement.py` | Contig-level bin agreement in the spirit of PlasEval (BMC Bioinformatics 2024). |
| `bin_quality.py` | Quality-tier bin yield and homogeneity / completeness for one (sample, tool). |
| `call_structural_variants.py` | Call structural discordances between predicted records and truth replicons. |
| `candidate_multiplicity.py` | Candidate multiplicity and redundancy: what happens when a tool reports several sequences for one plasmid. |
| `contig_classification.py` | contig-level plasmid/chromosome classification |
| `contig_clustering.py` | binning tools judged as published plasmid benchmarks judge them, beside PlasBench's own endpoints. |
| `contig_crosscheck.py` | an independent second scorer for the contig layer. |
| `copy_number.py` | Plasmid copy-number (PCN) concordance: tool-estimated vs truth, descriptive only. |
| `copy_number_recall.py` | recall counted by plasmid copy number, beside the usual count of plasmids. |
| `derive_amr_truth.py` | Draft an AMR truth table from reference annotation output (opt-in, NOT curated). |
| `feature_preservation.py` | Biological feature preservation and gene-order conservation (NGOC) for one (sample, tool). |
| `import_mobilome_evidence.py` | Import MAP-style mobilome annotations as non-scoring PlasBench evidence. |
| `mask_accuracy.py` | Blank nucleotide-accuracy rates where the truth cannot support them. |
| `matching.py` | maximum-weight one-to-one matching (rectangular Hungarian). |
| `mob_to_gplas_classifier.py` | Convert MOB-recon plasmid membership into a validated gplas classifier TSV. |
| `normalize_metagenomic_classifier.py` | Normalize probability-bearing contig classifiers for the PlasBench meta track. |
| `plasbin_flow_adapter.py` | Adapt a pre-computed PlasBin-flow output TSV to PlasBench's standard form. |
| `plaseval_gate.py` | Comparison gate: does PlasBench agree with the original PlasEval program on this run's bins? |
| `plaseval_replication.py` | Score the PlasEval paper's published plasmid bins with PlasBench, and compare with the original program. |
| `promote_amr_truth.py` | Promote a REVIEWED AMR truth draft to the curated truth_amr.tsv (plan B4): a deliberate human step, with a record of who took it. |
| `score_amr_placement.py` | does a tool put each AMR gene copy on the right plasmid? |
| `score_bins.py` | Globally optimal predicted-bin versus true-plasmid matching from PAF. |
| `score_plasmids.py` | base-level scoring of plasmid-reconstruction predictions. |
| `validate_amr_truth.py` | Validate curated, versioned plasmid AMR truth annotations. |
| `validate_gplas_classifier.py` | Validate a gplas classifier TSV against the exact eligible GFA nodes. |
| `validate_orthogonal_evidence.py` | Validate an auditable optional orthogonal-validation evidence table. |
| `validate_structural_evidence.py` | Validate source-backed structural evidence without inferring biological closure. |

### Aggregation, statistics and robustness

| Module | What it does |
|---|---|
| `aggregate_results.py` | combine per-sample score rows into a per-tool |
| `clonal_groups.py` | group near-identical (clonal) isolates. |
| `compare_published.py` | Compare a PlasBench run with the outcomes a publication reported for the same isolates. |
| `compare_runs.py` | Reproducibility: do repeated runs of the same benchmark give the same answer? |
| `compare_scoring_methods.py` | One-off BLASTN-vs-minimap2 scoring cross-check (Phase E, Part 15 of the |
| `composite_score.py` | Optional, descriptive five-dimension view of each tool, with gates and weight sensitivity. |
| `database_containment.py` | is each truth plasmid already inside a tool's own |
| `database_provenance.py` | Tool and database provenance (plan E2 and E3): which database version and source stand behind each tool, and how far the tool has been validated. |
| `evaluate_warnings.py` | does each operational warning actually predict a failed |
| `evidence_coverage.py` | does the benchmark's evidence cover a sample like this one? |
| `flag_cohort_outliers.py` | Advisory-only statistical outlier flagging over a cohort's assembly stats. |
| `flag_database_overlap.py` | flag sample x tool pairs where the truth genome |
| `freeze_prereg.py` | freeze and verify the pre-registered scoring parameters. |
| `headline_design.py` | the benchmark's pre-specified headline design. |
| `leave_taxon_out.py` | does the recommender transfer to a genus or phylum it never |
| `merge_bin_metrics.py` | Join per-sample bin summaries into the canonical PlasBench score table. |
| `merge_pr_metrics.py` | Join per-sample PR-curve summaries into the canonical PlasBench score |
| `merge_tables.py` | Merge per-run shard TSVs (same header) into one table, in a stable order. |
| `metric_registry.py` | the one place that says what each metric is FOR. |
| `performance_summary.py` | Computational performance per tool: speed, memory, reliability, efficiency and scaling. |
| `plasbench_common.py` | Small helpers shared by the python/ scripts. |
| `power_analysis.py` | How large a difference between two tools can this cohort actually detect? |
| `rank_equivalence.py` | Are two tools different enough to matter, equivalent, or is the cohort unable to say? |
| `rank_sensitivity.py` | how much does the leaderboard depend on scoring choices? |
| `ranking_stability.py` | does the leaderboard survive removing a study or a species? |
| `reference_free_checks.py` | four more things that can be observed about a predicted plasmid with no reference (descriptive; never a score). |
| `reference_free_evidence.py` | what can be observed about the predictions for an isolate that has no reference. |
| `resampling.py` | exact means, cluster bootstrap and sign-flip permutation tests. |
| `scenario_tags.py` | Tag each isolate with a benchmark scenario and report tool performance per scenario. |
| `scored_tool_status.py` | tool_status.tsv without the runs on reads-only isolates. |
| `simulate_validation.py` | does PlasBench's cluster-aware statistics do what it claims? |
| `stratify_recovery.py` | Stratify per-plasmid recovery by replicon, mobility (MOB), size and AMR carriage. |
| `study_groups.py` | Shared source_study grouping for leave-one-study-out validation. |
| `tool_capabilities.py` | Read the versioned PlasBench tool-capability registry. |
| `tool_installer_registry.py` | Inspect and validate the install contract for every supported adapter. |
| `user_tool_adapter.py` | Convert a user tool's output into PlasBench's prediction files, driven by its manifest's [output] mapping. |
| `user_tool_detect.py` | Recognise what a user tool wrote, by CONTENT, for `[output] format = auto` (docs/ADDING_TOOLS.md, "Auto-detect"). |
| `user_tool_source.py` | Where a user tool comes from: download it (https only), or locate it on this computer (docs/ADDING_TOOLS.md, "Where the tool comes from"). |
| `user_tools.py` | User-added tools: declare a plasmid tool in one manifest and PlasBench installs, runs, scores and reports it. |
| `write_manifest.py` | Write a portable, machine-readable provenance manifest for a PlasBench run. |
| `write_operational_override_report.py` | Write a selection report for an explicit --tool override. |

### Recommender and operational path

| Module | What it does |
|---|---|
| `build_candidate_quality_dataset.py` | Build an auditable candidate-quality training dataset from a PlasBench run. |
| `classify_operational_plasmid.py` | Nearest-reference screen for the OPERATIONAL (no-truth) path. |
| `evaluate_recommender.py` | does recommending a tool per isolate beat simply using |
| `fit_recommendation_model.py` | Fit (and leave-one-study-out validate) the decision-support recommendation |
| `recommendation_model.py` | Shared pure-stdlib toolkit for the decision-support recommendation model. |
| `select_operational_method.py` | Create conservative method recommendations and reusable per-isolate candidates. |
| `select_unknown_sample.py` | Select an already-produced candidate for an operational sample without truth. |
| `validate_recommendations.py` | Leave-one-study-out validation of simple benchmark method rankings. |

### Metagenomics

| Module | What it does |
|---|---|
| `audit_metagenomic_cohort.py` | Audit a community manifest for comparability, coverage, and leakage risks. |
| `design_synthetic_communities.py` | Build a deterministic, truth-labelled community simulation design. |
| `metagenomics.py` | Validate, score, and report graph-aware metagenomic plasmid predictions. |
| `validate_metagenomic_intake.py` | Validate a candidate external tool/dataset before it enters PlasBench work. |

### HTML report

| Module | What it does |
|---|---|
| `build_enterprise_view.py` | Map measured PlasBench results into the enterprise dashboard's data model. |
| `build_explorer_view.py` | Map measured benchmark output into the reconstruction evidence explorer. |
| `build_guide_toc.py` | keep the Scientific Guide's contents lists in step with its |
| `build_html_report.py` | Build the self-contained HTML dashboard emitted after benchmark aggregation. |
| `build_implementation_catalogue.py` | write docs/IMPLEMENTATION_CATALOGUE.md. |
| `build_visualization_data.py` | Create bounded, reference-coordinate data for the offline visual explorer. |
| `export_report_pdf.py` | save the HTML report as one PDF with a headless Edge or Chrome. |
| `refresh_sample_report.py` | every generated demo report replaces the sample report in the repository. |
| `report_3d.py` | the server side of the three interactive 3D views in the report. |
| `report_aliases.py` | Legacy report section ids and where they live now. |
| `report_amr_regions.py` | resistance-region comparison: does each tool keep the AMR genes AND the mobile context around them, on the right plasmid? |
| `report_atlas.py` | the Evidence atlas: one view that draws the tables the analyses wrote, in two themes of linked, exportable cards. |
| `report_bin_charts.py` | the chart primitives of the Bins view: hand-written SVG, no library, the same honesty rules as report_gs.py. |
| `report_bins_view.py` | the Bins view of the HTML report (#bins): the per-bin biological check drawn from its tables, with a filterable matrix, a detail panel for |
| `report_collapse.py` | fold the tables that a figure now draws into closed <details>, in one place. |
| `report_common.py` | shared building blocks for the report modules added in the HTML overhaul. |
| `report_compare_apply.py` | turn the report's metric-by-tool tables into comparison tables (python/report_compare_table.py), keeping each original table. |
| `report_compare_table.py` | the comparison table: a QUAST-style grid of metrics (rows, in groups) by tools (columns) that opens into a side panel. |
| `report_condense.py` | shorten the report page from the inside: sub-tabs, windowed long tables, consistent table typography. |
| `report_consensus.py` | Report section `consensus`: do the tools repeat each other, and how well supported is each plasmid contig? Drawn only from the tables consensus_evidence.py wrot |
| `report_dimensions.py` | HTML sections for the further benchmark dimensions, built from stage-6 tables. |
| `report_evidence.py` | the "Evidence and robustness" view of the report: the tables of docs/GOLD_STANDARD_PLAN.md, shown with their state and claim tier. |
| `report_evidence_charts.py` | the static SVG charts of the evidence view (python/report_evidence.py). |
| `report_evidence_graph.py` | the assembly graph around one truth plasmid (section ev-graph of the evidence view). |
| `report_evidence_panels.py` | the ranking and truth panels of the evidence view (python/report_evidence.py). |
| `report_evidence_plasmid.py` | the plasmid-level panels of the evidence view: how far each plasmid was reconstructed and why not, where the resistance genes |
| `report_evidence_rest.py` | the remaining panels of the evidence view: what makes a plasmid hard, whether a probability can be trusted, how the tools behave |
| `report_fig_binerrors.py` | Binning error profile: why a binner scores as it does, not only how much. |
| `report_fig_complexity.py` | FIGURE 'Does isolate complexity explain performance?' (section fig-complexity). |
| `report_fig_consensus_graph.py` | Evidence atlas, theme 5: consensus, bins, assembly graph and PEFR. Where tools agree, how their bins overlap, what the graph allows, how the posterior behaves. |
| `report_fig_decision.py` | FIGURES 'Choosing a tool' (section fig-decision): six drawings that answer the questions a reader brings to a finished run. |
| `report_fig_facets.py` | stratified small-multiples heatmaps: tools across, strata down, one panel per metric, one shared 0-1 colour bar. |
| `report_fig_fingerprint.py` | FIGURE 'Fingerprint of each tool' (section fig-radar), compact small-multiples version. |
| `report_fig_heatmap.py` | FIGURE 'Performance of every tool across every metric' (section fig-heatmap). |
| `report_fig_ladder.py` | the reconstruction ladder: from contigs to a verified plasmid, and which score judges each step. |
| `report_fig_landscape.py` | the 3D landscape figure: accuracy, completeness and structural fidelity (section id fig-landscape). |
| `report_fig_mge_arcs.py` | Evidence atlas, theme 4: mobile elements and repeats. Copy recovery, ARG-MGE linkage, repeat complexity, retention, resistance-gene placement. |
| `report_fig_pr.py` | the interactive precision-recall figure (section `fig-pr`). |
| `report_fig_presence.py` | a clustered presence/absence matrix of the truth plasmids and their features, with prevalence bars and a tool overlay. |
| `report_fig_profile.py` | the PERFORMANCE PROFILE drawing of the report section 'Choosing a tool' (report_fig_decision.py). |
| `report_fig_radar.py` | FIGURE 'Fingerprint of each tool' (section fig-radar): a radar chart per analysis track, one polygon per tool. |
| `report_fig_stats.py` | two statistical figures of the report: CPRR distributions and a forest plot of CPRR differences. |
| `report_fig_synteny.py` | the redesigned synteny view (section learn-synteny): one comparison at a time, truth plasmid on top, one tool's records below. |
| `report_figures.py` | the figure modules of the report, injected in one place. |
| `report_gs.py` | the chart engine and card scaffolding of the Evidence atlas (view `atlas`). |
| `report_help.py` | a "?" help button on every section and every tab of the report, opening one shared help dialog. |
| `report_help_text.py` | the words behind the "?" help button on every section and tab of the HTML report. |
| `report_info.py` | move the report's explanatory notes into hover/focus "info" popovers. |
| `report_inputs.py` | the table of every file the report reads and how each one can be rebuilt (config/report_inputs.tsv). |
| `report_isolates.py` | the isolate filter, and "which tool recovered which plasmid". |
| `report_layout.py` | the report's page shell: top bar, left rail of views, one view at a time, analytics in story order. |
| `report_learnings.py` | HTML sections for the evaluation additions learned from PlasEval, plsMD and GAEMR. |
| `report_maps.py` | CGView / Proksee-style circular plasmid maps for the PlasBench report. |
| `report_merge.py` | fold related analyses into one container section with tabs, deleting nothing. |
| `report_mge_maps.py` | Maps of the mobile elements of each reference plasmid and what each tool kept (report section `mge-maps`). |
| `report_model_charts.py` | the charts of the "Reliability and models" view of the report (sections rel-calibration ... rel-exact). |
| `report_models_view.py` | the "Reliability and models" view of the HTML report (#rel-overview and the sections after it): what each evaluation-side model |
| `report_names.py` | reader-facing tool names, applied when the report is built. |
| `report_post.py` | the post-processing steps that reshape the finished report page, in one fixed order. |
| `report_prune.py` | a section or tab that holds only a "Not run" notice is not shown; what was not run is listed once, in Run metadata. |
| `report_query.py` | the small query language of the report's command bar, in Python, beside its twin in assets/report/models_kit.html (the browser runs the |
| `report_question_bank.py` | HTML report sections that answer reviewer |
| `report_readqc_panel.py` | The short-read QC panel: a MultiQC-style, interactive view of the QC gate, with a side panel for every sample. |
| `report_reads_only.py` | HTML section for isolates without a reference (reads-only): what can be said about them, and what cannot. |
| `report_recommend_evidence.py` | the evidence panel under the operational recommendation (plan D5). |
| `report_regenerated.py` | the Run metadata item that says which files of a results folder were rebuilt after the run. |
| `report_repeat_aware.py` | Report section `repeat-aware`: repeat complexity and reconstruction (panels A to E), drawn only from the tables repeat_aware.py wrote. |
| `report_reviewers.py` | Three dashboards for the report: short-read QC, assembly selection and reconstruction multiplicity. |
| `report_scorecard.py` | a weighted benchmark SCORECARD shown beside the existing composite. |
| `report_scoring_spec.py` | HTML report sections for the scoring specification and |
| `report_surfaces.py` | the registry of every pipeline output and its place in the report. |
| `report_svg.py` | small, dependency-free SVG toolkit for the PlasBench report. |
| `report_synteny.py` | synteny ribbons: how each tool's records sit on a truth plasmid, in order and orientation. |
| `report_which_tool.py` | HTML section "Which tool, for what": the report's existing tables read together, so a reader can ask which tool does well for which plasmids, how it fails, and  |
| `report_wiring.py` | wires pipeline outputs that the report did not show into HTML, and used to group the navigation (now python/report_layout.py). |
| `report_workbench.py` | the "Evidence workbench" view of the HTML report (#wb-overview and the sections the later packages add): every PEFR, posterior-graph and model |
| `report_workflow.py` | the PlasBench workflow figure, drawn once as docs/images/workflow.svg for the README. |

### Protein and annotation

| Module | What it does |
|---|---|
| `annotate_proteins.py` | Create provenance-aware bacterial protein annotations for a FASTA file. |
| `annotate_reference.py` | Derive replicon, MOB, IS, and AMR annotations for a reference by calling |

### Other

| Module | What it does |
|---|---|
| `adaptive_design.py` | Which candidate isolates would separate the tools that are still too close to call? |
| `adoption_snapshot.py` | Save today's public usage figures of PlasBench to a folder: release downloads, stars, forks, repository traffic, Zenodo and citation counts. |
| `alignment_gate_audit.py` | how much of a prediction does the alignment-quality gate leave out of the binning scores, and why? |
| `amr_chromosomal_leak.py` | does a tool put a CHROMOSOMAL resistance gene into its plasmid prediction? (descriptive; never ranks a tool) |
| `amr_gene_integrity.py` | is each recovered resistance gene copy still in frame in the tool's sequence? (descriptive; never ranks a tool) |
| `archive_run.py` | keep everything a finished run's scores rest on, and let someone else rebuild them. |
| `arm_gap.py` | How much does a tool's score move between two arms of the same experiment? |
| `attest.py` | Tamper-evident record of what a run read and wrote: a hash chain over files, checkable later by anyone. |
| `audit_three_class_scoring.py` | One-off three-class scoring audit (Phase E, Part 14 of the sibling-repo |
| `awake_clock.py` | Computer sleep (suspend) bookkeeping: find the time a computer was asleep during a run and take it out of every "how long did this take" figure. |
| `baseline_skill.py` | How much of the gap between a trivial rule and a perfect score does each tool close? |
| `benchmark_panels.py` | Validate and inventory versioned benchmark-panel releases. |
| `benchmark_policy.py` | Read and check config/external_benchmark_policy.tsv: the decisions of docs/EXTERNAL_BENCHMARK_PROTOCOL.md that code depends on. |
| `benchmark_submission.py` | Validate a versioned PlasBench benchmark submission bundle. |
| `bin_scorecard.py` | does each predicted plasmid BIN make biological sense? (descriptive; never a score) |
| `bin_scorecard_calibrate.py` | how would each numeric threshold of the per-bin check behave at other values, on isolates that have a reference? (a proposal, never applied) |
| `bin_scorecard_validation.py` | does each rule of the per-bin check (bin_scorecard.py) separate bad bins from good ones, on isolates that have a reference? |
| `biosample_source_lookup.py` | read the isolation source and host of a cohort's isolates from their NCBI BioSample records, so "Unclassified" can be classified. |
| `blind_release.py` | Release aggregate scores from a hidden-truth run, enforcing the rules of a blind round. |
| `boundary_classes.py` | Which truth replicons sit on the plasmid/chromosome boundary, and what stays out of the headline? |
| `boundary_stratum.py` | How do tools do on the replicons the headline leaves out? |
| `build_ai_kb.py` | Build the knowledge index of PlasBench's AI help (plasbench/data/ai_kb.json.gz). |
| `build_capabilities.py` | Write docs/CAPABILITIES.md, the one-page answer to "what does PlasBench measure, with which command, where, and how do I know it works?". |
| `build_literature_cohorts.py` | cohorts for published plasmid benchmarks that build_publication_cohorts.py cannot make. |
| `build_publication_cohort_candidates.py` | Build CANDIDATE ledgers for three published plasmid-reconstruction cohorts. |
| `build_publication_cohorts.py` | Build the publication cohorts: the isolates a published benchmark used, as runnable PlasBench cohorts. |
| `build_published_outcomes.py` | Turn the supplementary data of published plasmid benchmarks into long-format "published outcome" tables. |
| `build_reference_docs.py` | reference pages generated from the registries, so they cannot drift. |
| `build_selection_report.py` | write cohorts/<name>.selection.json: how a cohort was selected. |
| `build_support_tools_doc.py` | Keep the support-tools tables in README.md and docs/SUPPORT_TOOLS.md equal to config/support_tools.tsv, so the documentation cannot drift from the registry. |
| `bundled_database.py` | the databases some tools keep inside their own installation (RFPlasmid, PlasmidHunter). |
| `calibration_tools.py` | the shared, deterministic toolkit under PlasBench's model layers (descriptive; read by no scorer). |
| `check_prediction_fasta.py` | Stage-4 well-formedness check of a tool's prediction FASTA (audit AU-035). |
| `check_submission_pr.py` | The intake check of a submissions repository: a pull request adds exactly one new submission folder, and the folder meets the rules. |
| `circular_recovery.py` | did the tool return each truth plasmid as ONE record, and did it say that record is closed? (descriptive; never ranks a tool) |
| `cite.py` | Print the block a tool paper should use to cite a PlasBench result. |
| `claim_tiers.py` | Attach a claim tier to every analysis the gold-standard plan added, and refuse a claim stronger than its evidence. |
| `claims_ledger.py` | Write docs/CLAIMS_LEDGER.md from config/claims_ledger.tsv, and check the ledger. |
| `class_agreement.py` | Does a reconstructed plasmid carry the replicon or mobility class a surveillance study would read off it? |
| `classifier_table_for_gplas.py` | turn a contig classifier's calls (PlasmidEC, Platon, geNomad ...) into the table gplas2_external is seeded with. |
| `cleanup_state.py` | What `plasbench clean` left behind, readable from the pipeline's bash scripts (standard library only; Python 3.9 compatible). |
| `cluster_sensitivity.py` | Does counting independence by plasmid lineage, not by study, change how wide the intervals are? |
| `cohort_run_kit.py` | Prepare (never execute) the run of an independent-truth cohort, so the fitted evaluation-side models can leave `too_few_clusters`. |
| `cohort_schema.py` | the one definition of a PlasBench cohort sheet's columns, and the shared TSV writer and run-list parser. |
| `conformal_confidence.py` | a reference-free reliability bound for a reconstruction, calibrated on isolates that DO have a reference (descriptive; never a score, never a vote) |
| `consensus_calibration.py` | how often is a tier right, and is the probability behind it calibrated? (descriptive; never a score, never a vote) |
| `consensus_evaluate.py` | the evaluation of the fused (consensus) methods on a run that has already finished. |
| `consensus_evidence.py` | how much do the benchmarked tools AGREE, and do they make DIFFERENT mistakes? (descriptive; never a score) |
| `consensus_fuse.py` | the fused (consensus) methods: one prediction per isolate built from the recorded outputs of the tools that already ran. Opt-in; never a default. |
| `consensus_tiers.py` | per-contig confidence tiers from independent evidence, and diagnostics for bins that look merged or fragmented (descriptive; never a score). |
| `consolidate_results.py` | Consolidate the results of several batches (or of runs made on other computers) into ONE results folder. |
| `cost_accuracy.py` | what does a tool's accuracy cost in compute? (descriptive; sits beside the headline, never inside it) |
| `cost_estimate.py` | What does a tool cost to run, and does it fit on a laptop? |
| `data_nature.py` | Is this run made of synthetic (demo) data, real data, or a mix? A mix is refused, and a synthetic run says so inside its report. |
| `decision_summary.py` | the first page of a finished run: what can be chosen, and how sure that is. |
| `defect_injection.py` | Does a defect in one contig stay in that contig, or does it spread to the tool's answer on the others? |
| `deposition_split.py` | Do tools recover genomes deposited after their database was frozen as well as older ones? |
| `depth_cap.py` | The read-depth cap: fetch only the first N read pairs of a very deep short-read run (READ_DEPTH_CAP_X, default 150; 0 or `off` = whole files). |
| `derived_arm.py` | keep the fused (consensus) methods out of every ranking, and show how they do beside the tools they are built from. |
| `difficulty_model.py` | Predict how hard a plasmid is from features a tool never sees, and say when the prediction is not good enough to use. |
| `digital_twin.py` | Build a simulated twin of each real isolate, so the gap between real and simulated reads can be measured. |
| `disk_usage_record.py` | how much disk a run holds, recorded at the start and end of every stage (results/disk_usage.tsv). |
| `dissim_exact.py` | Exact repeat-aware dissimilarity, written beside the registered value (M3a). |
| `docker_diagnosis.py` | Say WHY a docker pull, build or start failed, from the words docker printed, and what to do about it. Never guess. |
| `docker_setup.py` | Docker in PlasBench's tools setup: detect the situation, diagnose it precisely, and install where a user-level process may, handing off where it may not. |
| `download_diagnosis.py` | Say, in plain words, why the SRA Toolkit's `prefetch` failed, from what it printed. Never guesses; promises no cure. |
| `download_progress.py` | How far a read download has got, for the run log. |
| `download_scratch.py` | Where a read download is written and checked: a fast local scratch folder when the data folder is on a slow mount, then moved into place. |
| `ena_download.py` | A resumable, chunked, parallel HTTP downloader for the big read files stage 1 fetches from ENA. |
| `epi_fidelity.py` | Do reconstructed plasmids preserve the relationships a surveillance study would use? |
| `evidence_status.py` | which conclusions does THIS run support, and what is missing for the rest? |
| `export_definition.py` | Export a run as a plain benchmark definition another framework can read. |
| `failure_causes.py` | Why did a tool fail on a truth plasmid? Named causes, each labelled as inferred. |
| `feature_model_comparison.py` | does a non-linear model predict how hard a unit is better than the ridge logistic baseline? (descriptive and advisory; never a score) |
| `flow_posterior.py` | Reference sampler for the posterior_graph track: copy numbers of closed walks on an assembly graph. |
| `generalisation_curve.py` | Does recovery fall as a plasmid gets further from what is already in the database? |
| `generate_install_audit.py` | Write docs/TOOL_INSTALL_AUDIT.md from the registries (config/tool_installers.tsv, config/metagenomic_tool_installers.tsv, config/source_tools.json). |
| `gfa_nodes_to_fasta.py` | Write the segments of an assembly graph (GFA) as a FASTA, named by segment. |
| `graph_eval.py` | Score plasmid reconstruction on the assembly graph, and bound it by what the graph allows. |
| `hidden_reference_validation.py` | does any reference-free evidence track accuracy? (the gate before it may sit beside a tool) |
| `holdout_governance.py` | Tools for running a blind hold-out honestly: an access log, a leak check and a blind audit packet. |
| `hpc_env.py` | What this job or login session may actually use: CPUs, memory, scratch space, scheduler, file systems. |
| `hypothesis_tests.py` | Judge the hypotheses H8 to H10 that are not about a safeguard (confirmed by the owner on 2026-12-29, not yet registered). |
| `import_conjscan.py` | MacSyFinder + CONJScan conjugation systems as ICE and IME rows of `truth_mobile_elements.tsv` (docs/INSERTION_SEQUENCE_PLAN.md, phase 5). |
| `import_integronfinder.py` | IntegronFinder's integrons and gene cassettes as `truth_mobile_elements.tsv` rows (docs/INSERTION_SEQUENCE_PLAN.md, phase 5). |
| `import_mefinder.py` | MobileElementFinder's transposon calls as `truth_mobile_elements.tsv` rows (docs/INSERTION_SEQUENCE_PLAN.md, phase 5). |
| `install_diagnosis.py` | Say WHY a package install failed when the cause is a read-only environment, in the style of assembler_diagnosis.py. |
| `intake.py` | Bring your own isolates: get the sheet right, point at your folders, check that PlasBench can see and use what you have. |
| `irt_calibration.py` | Do the 90% intervals of the item-response model cover the truth at 5, 10 and 20 clusters? |
| `irt_rank.py` | Rank posteriors that account for how hard each isolate is: "how likely is each tool to be the best?" |
| `is_census.py` | Census of insertion sequences (IS) on the reference plasmids of a cohort (docs/INSERTION_SEQUENCE_PLAN.md, phase 1). |
| `is_content.py` | What insertion sequences (IS) the truth plasmids of a run carry (docs/INSERTION_SEQUENCE_PLAN.md, phase 2). Descriptive only. |
| `is_context.py` | Mobile element context on the reference plasmids, and what each tool keeps of it (docs/INSERTION_SEQUENCE_PLAN.md, phase 5). |
| `is_curate.py` | Evidence for curating composite transposons on reference plasmids, and a check of a curated table (docs/MOBILE_ELEMENT_CURATION.md). |
| `is_loci.py` | One record per insertion sequence locus, whichever callers reported it. |
| `is_retention.py` | What each tool keeps of the insertion sequences (IS) on the reference plasmids (docs/INSERTION_SEQUENCE_PLAN.md, phase 3). |
| `is_truth.py` | The reference truth catalogue of mobile elements on the reference plasmids (docs/INSERTION_SEQUENCE_PLAN.md, section 9). |
| `isolate_accounting.py` | did every isolate of the sample sheet get through the run? |
| `keep_awake.py` | Ask the operating system not to put the computer to sleep while a PlasBench run is active, and let go when the run ends or dies. |
| `keep_report_inputs.py` | keep the small per-sample inputs the report needs inside the results folder. |
| `latent_class_tools.py` | how often is each evidence family wrong, estimated without trusting any one of them? (descriptive; never a score, never a vote, never a weight) |
| `leaderboard_split.py` | the leaderboard in pieces a person can read: one short core table, and detail tables written by column name. |
| `ledger_readings.py` | Score every tool against the truths the ledger says are plausible, through the unchanged scorer. |
| `long_first_truth.py` | the long-read-first route of build_hybrid_truth.py (`--route flye-polish`). |
| `long_read_facts.py` | what the long-read file of an isolate is, measured (descriptive; never excludes an isolate). |
| `long_read_platform.py` | Where the long reads of one isolate come from: the platform and instrument model ENA records for the long-read run. |
| `maintenance_hmm.py` | partition and toxin-antitoxin genes of a plasmid bin without Bakta or Prokka |
| `make_demo_readqc.py` | SYNTHETIC short-read QC and assembly-candidate tables for the six isolates of the offline demonstration. Never for real data. |
| `make_sbom.py` | a software bill of materials (CycloneDX 1.5, JSON) for a PlasBench release. |
| `make_submissions_repo.py` | Write a ready-to-push submissions repository from docs/submissions-repo-template, pinned to one PlasBench commit and one curator. |
| `make_workflow_crate.py` | Build the Workflow RO-Crate that WorkflowHub registers: dist/plasbench-score.crate.zip. |
| `manifest_contract.py` | the contract of run_manifest.json (config/manifest_contract.tsv): which keys a run's manifest must have. Append only. |
| `meta_adapters.py` | Turn a reconstruction tool's native output into PlasBench bins tables (<tool>/<community>.bins.tsv). |
| `meta_baselines.py` | Two simple baselines every graph or binning method should beat: every plasmid-called contig as its own bin, and the same restricted to contigs the |
| `meta_common.py` | Shared input/output, schema checks and declared standards of the metagenomic track (python/metagenomics.py and its helpers). |
| `meta_experiments.py` | Experiments around the scorer: stress designs that change one factor, consensus of several tools, replay of a recorded run, comparison across |
| `meta_external.py` | Truth from external benchmark material: CAMISIM gold-standard mappings (CAMI II) and folders of reference genomes (e.g. MBARC-26). |
| `meta_formats.py` | Sheet creation, Bioboxes interchange (the CAMI/AMBER format) and comparison of two metagenomic result folders. |
| `meta_insight.py` | What the results mean: truth evidence tiers, effect sizes, failure categories and multidimensional tool profiles. |
| `meta_references.py` | Fetch the checksum-pinned reference panel (config/metagenomic_reference_panel.tsv) from NCBI and write the replicon table that |
| `meta_report.py` | The self-contained metagenomic dashboard (metagenomics.report.html), built from the result tables in one folder. |
| `meta_score.py` | Score one community's reconstruction (bins) or classification table against its contig truth. Every step is linear in the number of contigs. |
| `meta_stats.py` | Summaries across communities. Results are only grouped within one information regime, truth status, comparison group and evaluation type. |
| `meta_truth.py` | Plasmid-positive truth: simulate a community from complete references, and project assembled contigs back onto those references. |
| `meta_workflow.py` | Sheet handling for the metagenomic workflow (scripts/meta/meta_run.sh); the shell script runs the tools, this keeps the sheet logic testable. |
| `metamorphic_audit.py` | Metamorphic and determinism audit: does a tool give the same answer when nothing that matters changed? |
| `metric_audit.py` | Validate and summarize the independent review status of binning metrics. |
| `metric_axioms.py` | Which sensible properties do PlasBench's bin-agreement metrics actually have? |
| `metric_cards.py` | Metric cards of the audited binning metrics (config/metric_cards.tsv), checked against the audit registry and written to docs/METRIC_CARDS.md. |
| `mge_handcheck.py` | A reproducible sample of mobile element outcomes, re-judged from the raw alignments, to see whether the scoring does what it says. |
| `mobile_context.py` | Mobile element context of annotated reference plasmids (docs/INSERTION_SEQUENCE_PLAN.md, phase 5, the parts that need no tool results). |
| `model_ablation.py` | does each evaluation-side layer add anything over the simplest rule that applies? (shadow mode: descriptive; never a score, never replaces a number) |
| `model_validation_report.py` | writes docs/MODEL_VALIDATION.md: what each evaluation-side number means, where it is calibrated, the gates it must pass, and which models are withheld on the da |
| `multiqc_note.py` | The one plain-language note on MultiQC versus PlasBench's own QC panel, shared by every place that shows it. |
| `ncbi_client.py` | one retry/pacing helper for every NCBI (E-utilities, Datasets) and ENA-portal client in PlasBench. |
| `net_bench.py` | plasbench net-bench: how fast does ENA deliver to THIS computer with 1, 4, 8 and 16 connections, and what should ENA_MAX_CONNECTIONS be? |
| `opbi_consent.py` | may OPBI show or use a submission beyond listing it? |
| `opbi_leaderboard.py` | re-score accepted submissions on one footing and compute the leaderboard tables of each OPBI panel. |
| `outbreak_linkage.py` | Would a reconstructed plasmid link the isolates of an outbreak the way the true plasmid does? |
| `panel_baseline.py` | Baseline snapshots of a panel run, and what differs between two of them. |
| `panel_cards.py` | a dataset card for every released benchmark panel: what is in it, what it can show and what it cannot, in one page. |
| `panel_exposure_audit.py` | Leakage controls for a blind holdout: an exposure audit, a tamper-evident access log, and retirement. |
| `panel_report.py` | The panel part of a run's report contract, rebuilt from the run folder alone: |
| `panel_summary.py` | Per-tool and per-stratum results of one panel run, on the panel task's headline measure, with every denominator. |
| `parallel_plan.py` | AUTO_PARALLEL: how many isolates a stage runs at the same time, sized to this computer. |
| `pefr_audit.py` | the evidence-fusion audit of a predicted plasmid, for an isolate that has no reference (PEFR, docs/PEFR.md). |
| `pefr_composition.py` | PEFR stage 4 evidence about a prediction's own sequence: k-mer completeness against the reads that map onto it, and GC consistency inside a bin (docs/PEFR.md). |
| `pefr_cross.py` | cross-isolate recurrence of a predicted sequence (a library of PEFR stage 2, run by pefr_evidence.py; docs/PEFR.md). |
| `pefr_depth.py` | GC-corrected depth and copy-number clusters of an isolate's assembly (a library of PEFR stage 2, run by pefr_evidence.py; docs/PEFR.md). |
| `pefr_encoder.py` | a trained sequence encoder for "does this look like a plasmid", checked by leave-isolate-out (PEFR stage 3, docs/PEFR.md). |
| `pefr_evidence.py` | the extra evidence of PEFR stage 2: corrected depth, per-junction likelihoods with sequence masks, and cross-isolate recurrence (docs/PEFR.md). |
| `pefr_export.py` | PEFR stage 4: the results a person can open (docs/PEFR.md). For each isolate that has an assembly graph it writes, under results/<sample>/pefr_inference/: |
| `pefr_graph.py` | the graph-level cycle model of PEFR stage 3: which closed walks the assembly graph and the bridging evidence settle, and a conditional reconstruction (docs/PEFR |
| `pefr_guard.py` | the one wrapper every PEFR command's main() runs inside. |
| `pefr_inference.py` | the whole reference-free inference chain on one results folder, in order (docs/PEFR.md, README "Phase four"). It runs, as the scripts they are: |
| `pefr_junctions.py` | per-junction likelihoods and sequence masks from the reads mapped onto a predicted plasmid (a library of PEFR stage 2, run by pefr_evidence.py). |
| `pefr_orthogonal.py` | orthogonal evidence for PEFR stage 3: long reads that span a repeat, and Hi-C contacts (docs/PEFR.md). |
| `pefr_orthogonal_check.py` | do the long-read bridges (pefr_orthogonal.py) join contigs of one molecule? A check on a REAL isolate that has a closed truth assembly (docs/PEFR.md). |
| `pefr_panel.py` | the synthetic repeat panel and the calibration run of PEFR stage 2 (docs/PEFR.md). |
| `pefr_posterior.py` | the joint posterior of PEFR stage 2: five explanations of a prediction scored against each other, with weights that can be learned (docs/PEFR.md). |
| `pefr_structure.py` | stage 3 of PEFR for an isolate with no reference: the repeat switches of the assembly graph, the bridges that long reads give them, Hi-C cohesion of each bin, t |
| `pefr_training_data.py` | fetch labelled plasmid and chromosome sequence for the PEFR sequence encoder (docs/PEFR.md, "A fitted composition model"). |
| `performance_drivers.py` | What drives per-plasmid reconstruction accuracy? A multivariable, study-clustered regression per tool. |
| `pipeline_overlap.py` | PIPELINE_OVERLAP=1 (default 0): start stage 2 (truth and reference annotation) for an isolate as soon as stage 1 has finished it, while stage 1 goes on download |
| `plan_analyses.py` | Run the descriptive analyses of docs/GOLD_STANDARD_PLAN.md that a finished run has the inputs for. |
| `plasmid_diagnosis.py` | one error profile per tool, comparable across binners and tools that write sequences. |
| `plasmid_lineage.py` | Group truth plasmids into lineages so that near-copies are not counted as independent evidence. |
| `plasmid_transport.py` | An optimal-transport distance between the plasmids of an isolate and what a tool reconstructed (experimental). |
| `plsdb_novelty.py` | How novel is each truth plasmid against PLSDB, and does recovery depend on it? |
| `posterior_graph.py` | The posterior_graph track: the file contract, the oriented assembly graph and the validator. |
| `posterior_graph_run.py` | Stage 6 of a run: the posterior-graph track for every sample that has an assembly graph (opt-in: RUN_POSTERIOR_GRAPH=1). |
| `posterior_graph_score.py` | Score posterior_graph files: calibrated junctions, selective accuracy, and an identifiability-stratified table. |
| `prefetch_history.py` | Remember, across runs, that the SRA Toolkit's `prefetch` does not work on this computer, so stage 1 stops losing about a minute per isolate to a call that will  |
| `preflight_resources.py` | Check, before the heavy stages, that the computer has what they need: disk, memory, CPUs and writable folders. |
| `prereg_admin.py` | read, confirm and change PlasBench's pre-registered scoring decisions, and keep a record of who decided what and when. |
| `propose_evaluation_study.py` | the 2,000 isolates of the external Evaluation Study, kept apart from the registered cohort. |
| `propose_independent_cohort.py` | a proposed cohort of isolates whose truth does not depend on the reads the tools are tested on. |
| `publish_biotools.py` | Update the bio.tools entry from docs/publishing/biotools.json (.github/workflows/publish-platforms.yml runs this after a release). |
| `qc_pilot.py` | A short-read QC pilot on real reads: the first part of each run's paired FASTQ files, measured with short_read_qc.py. |
| `real_record_review.py` | Who reviewed each real-run record, and may a tool be called `real_binary_checked`? |
| `reconstruction_ladder.py` | A named ladder of correctness for each truth plasmid, with chimera and rotation-invariant exactness. |
| `record_host.py` | which machine did this run use? One row per distinct host in results/run_hosts.tsv. |
| `regenerate_visuals.py` | say which report sections a finished results folder can draw, and rebuild the cheap missing inputs in place. |
| `registration_bundle.py` | everything a public registration of the protocol needs, in one file, and an honest list of what still blocks it. |
| `relabel_cohort_provenance.py` | Recompute a cohort sheet's truth_assembly_strategy and truth_polish_reads from the sheet's own assembly_method and assembly_sequencing_technology columns. |
| `release_gate.py` | May a release be published? Each release-supported tool (decision release_supported_tools) needs: |
| `release_rehearsal.py` | A repeatable, offline rehearsal of the external benchmark program, written as a record: pass, fail or not covered, never assumed. |
| `repeat_aware.py` | Repeat-aware evaluation of what each tool keeps of repeated insertion sequences (docs/REPEAT_AWARE_DESIGN.md). |
| `repeat_depth_decomposition.py` | how many copies of a repeat does the read depth support, and on which molecules? (descriptive; never a score) |
| `repeat_resolution.py` | score the predicted sequence that the primary alignment filters leave out. |
| `replicon_cooccurrence.py` | which replicon types sit together on one complete plasmid, counted from the MOB-suite plasmid database (not from memory) |
| `reproduce_check.py` | Does a rebuilt set of result tables match the published ones? |
| `reproduce_teixeira_reconstruction.py` | run PlasBench's contig-clustering code on a published benchmark's own predictions. |
| `reproduction_kit.py` | Reproduction kit for the evaluation-side models: rebuild the new analyses from a clean clone and compare them with recorded hashes. |
| `require_pinned_real_tool_inputs.py` | Fail a release real-tool check when a required database lacks a SHA-256 pin. |
| `resolve_contributed_cohort.py` | verify importer candidates against NCBI, run the |
| `resource_adapt.py` | Resource adaptation: classify why a tool failed for lack of a resource, choose ONE safe response, remember what an isolate needs. |
| `rfplasmid_species.py` | the RFPlasmid model for one isolate's organism. |
| `right_of_reply.py` | A right-of-reply round: tool developers see their results, and may answer, before anything is published. |
| `run_consistency.py` | Do the run tables agree before anything is ranked? |
| `run_inputs.py` | read a finished run the way the leaderboard reads it, for post-hoc analyses. |
| `run_lock_host.py` | Is a run lock live or stale when the results folder may be shared between machines? |
| `run_multiqc.py` | Optional MultiQC companion: run `multiqc` over the fastp (and QUAST) outputs of a run into results/multiqc/. Never fails the run. |
| `run_profile.py` | `plasbench profile-run`: where did the time of a run go? |
| `run_profiles.py` | Run profiles: fast, standard and thorough (config/run_profiles.tsv). |
| `run_sentinel.py` | The run's sentinel: one small background process that lives exactly as long as the run. |
| `run_status.py` | What is this run doing right now, and why might it look stuck? |
| `safeguard_ablation.py` | do PlasBench's evaluation safeguards change what can be concluded? |
| `selective_prediction.py` | Does a tool's probability say when to trust it? Log score and risk-coverage. |
| `setting_options.py` | The one registry of settings whose valid values are a finite known set (config/setting_options.tsv), and the checks built on it. |
| `setting_ranges.py` | The one table of what each numeric Scoring-decision setting accepts (config/setting_ranges.tsv), and the checks built on it. |
| `simulate_stress.py` | stress-test the biology: change one thing about a real complete genome, simulate reads, and see where a tool stops working. |
| `smoke_check.py` | A few-minute check a tool author runs before opening a pull request. |
| `source_install.py` | Install the source-distributed tools PlasBench can run, pinned, isolated and verified. |
| `stress_thresholds.py` | at what condition does a tool stop working? (from a stress run made with simulate_stress.py) |
| `strict_agreement.py` | does the leader still lead when unscored sequence is charged? |
| `strict_json.py` | Strict JSON reading for benchmark contracts: no duplicate keys, no NaN or Infinity, no number that overflows to infinity. |
| `submission_add.py` | For the curator: add a submission that did not arrive as a pull request (a Zenodo record, or a zip sent to you) to the submissions repository. |
| `submission_bundle.py` | Make a submission bundle from a finished run, package it, and (only when asked) offer it as a GitHub pull request. |
| `submission_help.py` | What each submission validation code means and how to fix it. |
| `submission_intake.py` | Take a submission in, and score it. |
| `submission_offer.py` | what a finished run could contribute: the invitation, the data protection notice, the panels it matches and the next command. |
| `submission_states.py` | The life of a submission in an intake archive: states, who changed them and why, export/import, and the public listing. |
| `support_tools.py` | Support tools, companions and databases: the registry (config/support_tools.tsv) and what is installed on this machine. |
| `sync_publishing_versions.py` | Bring the version written in the publishing files up to the version in pyproject.toml (run it in the version-bump commit of a release). |
| `sync_submissions.py` | Rewrite docs/EXTERNAL_SUBMISSIONS.md from a checkout of the submissions repository. |
| `table_contracts.py` | the column contracts of the tables other people read (config/table_contracts.tsv). |
| `taxon_coverage.py` | `plasbench coverage`: which taxa the cohorts hold enough truth for, so that a benchmark conclusion can apply to them. |
| `tool_cards.py` | Tool cards: one row per tool saying what it is, what it needs and what it was checked against. |
| `tool_complementarity.py` | do different tools recover different plasmids, and would combining them be worth studying? |
| `tool_configuration.py` | which configuration produced a tool's results: a short identifier to print beside the tool's name. |
| `tool_databases.py` | installing a tool sets up its database. |
| `tool_evidence_use.py` | does a tool's own method use a given kind of evidence? |
| `tool_install_proof.py` | Prove, on a clean Linux runner, that every tool PlasBench installs really installs (.github/workflows/tool-install-proof.yml). |
| `tool_readiness.py` | Is an annotation tool READY to work, not just present on PATH? |
| `trivial_baseline.py` | Trivial baselines: the floor a real plasmid tool has to clear. |
| `validate_outputs.py` | check that a run's result tables are internally possible before anyone reads them. |
| `validate_reference_materials.py` | Check a reference-material truth table before it is scored (docs/REFERENCE_MATERIALS.md). |
| `verify_platforms.py` | did every publishing platform receive a release? |
| `work_dir.py` | A fast work folder for stage 3 (fastp output and the assembly) when the data folder is on a slow file system. |


## 7. Every output file and where the report shows it

461 registered pipeline outputs, each with the module that writes it and where the report shows it. `shown` means the report draws or tabulates it; `partly` means it is available as a download or is summarised.

| Output | Written by | Report section | Shown | What it holds |
|---|---|---|---|---|
| `assembly_candidates.tsv` | assembly_selection.py | learn-assembly | shown | Assembly candidates and the selection: Per candidate assembly: contigs, N50, length, GC, read support, eligibility, and which was selected and why. |
| `assembly_status.tsv` | 03_assemble.sh | health | partly | How each assembly ended: Failures are counted in the health summary. |
| `benchmark.accuracy.masked.tsv` | mask_accuracy.py | accuracy-dimension | partly | Accuracy with low-confidence truth masked: Quoted beside the accuracy table. |
| `benchmark.accuracy.tsv` | alignment_accuracy.py | accuracy-dimension | shown | Nucleotide accuracy: Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold. |
| `benchmark.adaptive_design.tsv` | adaptive_design.py | ev-design | shown | Adaptive cohort design: candidate isolates to sequence next: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis adaptive-design. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.amr_placement.tsv` | score_amr_placement.py | amr-placement | shown | AMR placement: Per-tool correct-plasmid rate bars beside the 3D ring tower; table collapsed under the view. |
| `benchmark.arg_mge_linkage.tsv` | repeat_aware.py | repeat-aware | partly | Resistance gene and mobile element linkage per pair, by proximity tier: Offered as a download. Written only when there are IS calls and resistance genes. |
| `benchmark.arg_mge_links.tsv` | is_truth.py | is-truth | partly | Reference resistance gene and insertion sequence links: Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.arg_mge_pairs.tsv` | is_retention.py | atlas-mge | shown | Paired tests of resistance gene linkage: Card is_retention_pairs of the Evidence atlas draws it. Written only when there are IS calls or curated elements. |
| `benchmark.arg_mge_preservation.tsv` | is_retention.py | is-retention | shown | Resistance gene links kept by each tool: Written only when there are IS calls or curated elements. |
| `benchmark.arg_mge_summary.tsv` | repeat_aware.py | atlas-mge | shown | Resistance gene recovery and linkage preserved, by tool and tier: Card arg_mge_linkage of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls and resistance genes. |
| `benchmark.arg_recovery.tsv` | repeat_aware.py | atlas-mge | shown | Resistance gene recovery by sequence, per gene and tool: Card arg_placement of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls and resistance genes. |
| `benchmark.arm_gap.tsv` | arm_gap.py | ev-robustness | shown | Score gap between two arms (twin or database): Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis arm-gap. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.assembler_sensitivity.html` | assembler_sensitivity.py | learn-stability | partly | Assembler sensitivity, standalone page: The same analysis as a stand-alone page beside the report; written only when ASSEMBLER_SENSITIVITY_RUNS is set. |
| `benchmark.assembler_sensitivity.tsv` | assembler_sensitivity.py | learn-stability | partly | Assembler sensitivity: Per task: does the leader change with the assembly? Written only when ASSEMBLER_SENSITIVITY_RUNS is set. |
| `benchmark.assembly_adequacy.tsv` | assembly_adequacy.py | learn-adequacy | shown | Assembly adequacy: Table. |
| `benchmark.assembly_qc.tsv` | assembly_qc_gate.py | assembly-quality | shown | Assembly quality gate, all samples: The gate result of every sample is tabulated. |
| `benchmark.baseline_skill.tsv` | baseline_skill.py | ev-difficulty | shown | Skill over the best trivial baseline: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis baseline-skill. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.bin_checks.tsv` | bin_scorecard.py | reads-only | shown | Per-bin biological check: every check as a row: The same checks in long form, with the reason, the evidence source and whether the tool uses that evidence; linked from the per-bin panel and drawn in the Bins view and listed in the Artifact explorer. |
| `benchmark.bin_features.tsv` | bin_scorecard.py | all | shown | Per-bin biological check: where each annotated feature lies: The replicon, mobility, resistance, insertion-sequence and rRNA features of each bin with their positions, drawn as a map in the Bins detail panel (a circle only when the graph closes the bin). |
| `benchmark.bin_overlap_edges.tsv` | consensus_evidence.py | all | partly | How each tool's bins overlap the other tools' bins: For every pair of tools that group contigs into bins, the length-weighted overlap of each bin of one with each bin of the other, so bins are matched by content and not by name; listed in the Artifact explorer. |
| `benchmark.bin_quality.tsv` | bin_quality.py | bin-quality | shown | Bin quality tiers: Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold. |
| `benchmark.bin_scorecard.provenance.json` | bin_scorecard.py | all | shown | Per-bin biological check: provenance: The SHA-256 of the rules and replicon-compatibility tables and the statement that nothing is calibrated; drawn in the Bins view and listed in the Artifact explorer. |
| `benchmark.bin_scorecard.tsv` | bin_scorecard.py | reads-only | shown | Per-bin biological check: One row per predicted plasmid bin of an isolate without a reference: replicons, mobility, partition genes, chromosomal markers, copy-number spread against the chromosome estimate, each with a status (ok, flag, fail, not measured) and a summary (Isolates without a reference). Descriptive and uncalibrated, never a score; scored isolates' bins are in the table only. |
| `benchmark.bin_scorecard_calibration.tsv` | bin_scorecard_calibrate.py | all | shown | Per-bin biological check: each threshold swept over the cohort's values: Sensitivity and specificity of each numeric threshold at every candidate value, with isolate-resampled intervals and Youden's J; a curve to read, not a setting; drawn in the Bins view and listed in the Artifact explorer. |
| `benchmark.bin_scorecard_calibration_proposal.tsv` | bin_scorecard_calibrate.py | all | shown | Per-bin biological check: a proposal for each threshold: The current value and the value with the best J for each threshold, or why none is suggested (too few isolates or bins); a proposal only, the rules table is never changed; drawn in the Bins view and listed in the Artifact explorer. |
| `benchmark.bin_scorecard_contigs.tsv` | bin_scorecard.py | all | shown | Per-bin biological check: per contig: Depth, copy number, multi-mapped read share, repeat masking and marker hits of each contig of each bin, so a flag can be traced to its contig; drawn in the Bins view and listed in the Artifact explorer. |
| `benchmark.bin_scorecard_validation.tsv` | bin_scorecard_validation.py | all | shown | Per-bin biological check: how each rule behaves against the truth: Sensitivity, specificity and positive predictive value of each rule for merged plasmids and chromosomal content, by size band, with isolate-resampled intervals; drawn in the Bins view and listed in the Artifact explorer. |
| `benchmark.bin_scorecard_whatif.tsv` | bin_scorecard_validation.py | all | shown | Per-bin biological check: what if the flagged bins were left out: Approximate precision and recall of each tool's bins with and without the bins the check flagged (review or suspect, and suspect only), per isolate and pooled; not the scorer's figure and no headline score changes; drawn in the Bins view and listed in the Artifact explorer. |
| `benchmark.bin_truth_outcomes.tsv` | bin_scorecard_validation.py | all | shown | Per-bin biological check: the truth outcome of each bin: Whether each bin is clean, merged or contaminated according to the alignments to the reference; drawn in the Bins view and listed in the Artifact explorer. |
| `benchmark.boundary_classes.tsv` | boundary_classes.py | ev-truth | shown | Boundary classes: what stays out of the headline: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis boundary-classes. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.boundary_stratum.tsv` | boundary_stratum.py | ev-truth | shown | Boundary stratum: recovery of the replicons the headline leaves out: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis boundary-stratum. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.boundary_summary.tsv` | boundary_classes.py | ev-truth | shown | Boundary classes: counts: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis boundary-classes. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.candidate_dataset.card.json` | build_candidate_quality_dataset.py | None | not_surfaced | Candidate dataset card: What the candidate dataset holds, how it was built and what it may not be used for. |
| `benchmark.candidate_features.tsv` | build_candidate_quality_dataset.py | isolate-difficulty | partly | Candidate features (selection-model dataset): Truth-free features of each candidate, kept apart from the labels; the figure sections read the sample columns for their facets. |
| `benchmark.candidate_intervals.tsv` | candidate_multiplicity.py | learn-multiplicity | shown | Where each candidate lies on each plasmid: Drawn as tracks of candidates against the reference plasmid. |
| `benchmark.candidate_labels.tsv` | build_candidate_quality_dataset.py | None | not_surfaced | Candidate labels (selection-model dataset): Truth-derived labels kept apart from the features for later selection-model research; today's recommendations do not use them. |
| `benchmark.candidate_multiplicity.tsv` | candidate_multiplicity.py | learn-multiplicity | shown | Candidates per plasmid: Per truth plasmid: candidates, best and combined coverage, redundancy, outcome. |
| `benchmark.candidates.tsv` | candidate_multiplicity.py | learn-multiplicity | shown | Every predicted record: Per candidate: relationship to the others, chimera partners, off-target and unmapped bases. |
| `benchmark.class_agreement.tsv` | class_agreement.py | ev-epidemiology | shown | Replicon and mobility class agreement: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis class-agreement. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.clonal_groups.tsv` | clonal_groups.py | cohort-qc | shown | Clonal groups of isolates: The groups and their members are listed under the cohort QC flags. |
| `benchmark.cluster_sensitivity.tsv` | cluster_sensitivity.py | ev-difficulty | shown | Intervals under study and lineage clusters: Written by stage 6 when plasmid-lineage wrote lineage clusters. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.cohort_qc_flags.tsv` | flag_cohort_outliers.py | cohort-qc | shown | Cohort QC flags: Table. |
| `benchmark.complementarity_summary.tsv` | tool_complementarity.py | files | partly | Tool complementarity, summary: Per tool, per pair and the upper bounds of a combination. Listed in the Run files panel. |
| `benchmark.composite.tsv` | composite_score.py | composite | shown | Five-dimension composite: Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold. |
| `benchmark.composite_sensitivity.tsv` | composite_score.py | composite | shown | Composite weight sensitivity: Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold. |
| `benchmark.conflict_summary.json` | consensus_evidence.py | consensus | partly | Tool agreement: what was read and what was left out: The tools and evidence families used per isolate, the tools left out and why (a tool that writes sequences, another assembly, a prediction that is not on the shared contigs, a mismatching graph), the thresholds and the hashes of the inputs; its counts are summarised in the Tool agreement and contig tiers section; the file is listed in the Artifact explorer. |
| `benchmark.conformal.card.json` | conformal_confidence.py | rel-cards | shown | Conformal reliability model card: The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view. |
| `benchmark.conformal_coverage.tsv` | conformal_confidence.py | rel-conformal | shown | Conformal coverage by stratum: Observed against nominal coverage per stratum, with the gate on held-out units. Written by plasbench analysis; exploratory and descriptive. |
| `benchmark.conformal_risk.tsv` | conformal_confidence.py | rel-conformal | shown | Conformal reliability per unit: Predicted loss and reliability lower bound per unit; a unit out of domain has no bound. Written by plasbench analysis; exploratory and descriptive. |
| `benchmark.consensus_bins.tsv` | consensus_evidence.py | all | partly | Tiers: what looks merged or fragmented in each tool's bins: One row per bin of each tool that groups contigs: size, mean depth, replicon types, how many of its contigs fall in each tier, its best-matching bin of another tool, and a diagnostic where one database bin spans several graph bins (database_over_merge when their depths differ, graph_fragmentation when they do not); a diagnostic only, nothing is split or merged; listed in the Artifact explorer. |
| `benchmark.consensus_contigs.tsv` | consensus_evidence.py | all | partly | Tiers: how well each plasmid contig is supported by independent evidence: One row per contig that at least one tool called plasmid, in isolates where two or more independent evidence families could assess it: which families called it plasmid and which did not, depth against the chromosome, MOB-recon's replicon and relaxase hit, the tier (1 supported by independent families and a replicon, 2 uncertain, 3 conflict or likely chromosomal), the rule that decided it and the reason; listed in the Artifact explorer. Descriptive, not a score. |
| `benchmark.contig_clustering.tsv` | contig_clustering.py | files | partly | Contig clustering as published benchmarks compute it: Per tool, taxon group, scope and weighting. Listed in the Run files panel. |
| `benchmark.contig_crosscheck.tsv` | contig_crosscheck.py | contig-layer | shown | Contig cross-check: Marker on each 3D bar, per-tool rows in the detail panel (CSV export), full table collapsed under the view. |
| `benchmark.contig_manifest.tsv` | consensus_evidence.py | all | partly | Shared assembly: contigs, sequence hashes and graph identity: One row per contig of the assembly every tool was run on: length, depth, a hash of its sequence, whether the assembly graph holds the same sequence (checked by hash, not by name) and whether it is under the length floor; listed in the Artifact explorer. |
| `benchmark.copy_number.tsv` | copy_number.py | learn-copynumber | shown | Copy number: Table. |
| `benchmark.copy_number_recall.tsv` | copy_number_recall.py | files | partly | Recall counted by copy number: Recall weighted by each truth plasmid's copy number, beside the plain recall over the same plasmids. Listed in the Run files panel. |
| `benchmark.cost_accuracy.tsv` | cost_accuracy.py | which-tool | shown | Accuracy per thread-hour: Per tool: the ranking metric per thread-hour with a study-clustered interval, median peak memory and which tools dominate it. Descriptive (Which tool, for what). |
| `benchmark.cost_estimate.tsv` | cost_estimate.py | ev-cost | shown | Cost, carbon and laptop fit (assumed rates): Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis cost-estimate. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.cprr_threshold_sweep.tsv` | aggregate_results.py | leaderboard | partly | CPRR threshold sweep: Only the area under the sweep (cprr_auc) is shown, in the leaderboard; the per-threshold table is a downloadable file. |
| `benchmark.database_containment.tsv` | database_containment.py | database-membership | shown | Recovery inside and outside tool databases: Table. |
| `benchmark.database_overlap.tsv` | flag_database_overlap.py | database-membership | shown | Truth plasmids present in tool databases: Table. |
| `benchmark.database_provenance.tsv` | database_provenance.py | database-membership | shown | Tool and database provenance: Validation tier, database version, source, release date and checksum of each tool, in Truth plasmids in tool databases. |
| `benchmark.dataset_features.tsv` | characterise_dataset.py | isolate-difficulty | shown | Dataset characteristics: One row per isolate; every column marked as knowable without a reference or not (Isolate difficulty tab). |
| `benchmark.decision.md` | decision_summary.py | files | partly | Decision summary: The first page of the results, as Markdown. Listed in the Run files panel. |
| `benchmark.decision.tsv` | decision_summary.py | files | partly | Decision summary, one row per tool: Listed in the Run files panel. |
| `benchmark.defect_injection.tsv` | defect_injection.py | ev-robustness | shown | Defect injection: contained or collateral per tool: Written by running plasbench analysis defect-injection, not by stage 6; drawn in the Evidence and robustness view. |
| `benchmark.deposition_split.tsv` | deposition_split.py | ev-difficulty | shown | Recovery before and after the database release: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis deposition-split. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.derived_arm.tsv` | derived_arm.py | consensus | shown | Fused methods beside the tools they are built from: Per fused (consensus) method and metric: its mean over the isolates it ran on, and the same isolates for each parent tool, for the best parent of each isolate (an oracle) and for the best trivial baseline, with wins, ties and losses; drawn in the Tool agreement and contig tiers section. Descriptive: no test, no rank, and the fused methods are in no ranking. |
| `benchmark.difficulty_model.tsv` | difficulty_model.py | ev-difficulty | shown | Difficulty model per tool: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis difficulty-model. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.difficulty_plasmids.tsv` | difficulty_model.py | ev-difficulty | shown | Difficulty model: features and prediction per plasmid: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis difficulty-model. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.dissim_exact.card.json` | dissim_exact.py | rel-cards | shown | Exact dissimilarity card: The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view. |
| `benchmark.dissim_exact.tsv` | dissim_exact.py | rel-exact | shown | Exact dissimilarity: The registered dissimilarity beside the exact one; it changes no score. Written by plasbench analysis; exploratory and descriptive. |
| `benchmark.epi_fidelity.tsv` | epi_fidelity.py | ev-epidemiology | shown | Epidemiological fidelity: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis epi-fidelity. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.epi_fidelity_pairs.tsv` | epi_fidelity.py | ev-epidemiology | shown | True and reconstructed distance of every compared plasmid pair: Written by stage 6 (plan analyses) with the fidelity table. Exploratory; drawn as the distance scatter. |
| `benchmark.evidence_coverage.tsv` | evidence_coverage.py | reads-only | shown | Evidence coverage of reads-only isolates: Within, partly within or outside the scored isolates, with the reason per dimension (Isolates without a reference). |
| `benchmark.evidence_domain.tsv` | evidence_coverage.py | reads-only | partly | Scored isolates as the evidence-coverage reference: Truth-free features of each scored isolate that an isolate without a reference is compared with; listed in the Artifact explorer. |
| `benchmark.evidence_status.md` | evidence_status.py | files | partly | What the evidence supports, as Markdown: Readable summary. Listed in the Run files panel. |
| `benchmark.evidence_status.tsv` | evidence_status.py | files | partly | What the evidence supports: One row per claim. Listed in the Run files panel. |
| `benchmark.failure_causes.tsv` | failure_causes.py | ev-reconstruction | shown | Inferred causes of each failing plasmid: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis failure-causes. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.failure_causes_summary.tsv` | failure_causes.py | ev-reconstruction | shown | Inferred failure causes: counts: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis failure-causes. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.feature_model.card.json` | feature_model_comparison.py | rel-cards | shown | Feature-model comparison card: The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view. |
| `benchmark.feature_model_comparison.tsv` | feature_model_comparison.py | rel-features | shown | Feature-model comparison: The AUC difference of each feature model against ridge, out of fold. Written by plasbench analysis; exploratory and descriptive. |
| `benchmark.feature_model_units.tsv` | feature_model_comparison.py | rel-features | shown | Feature-model predictions per unit: Each unit's out-of-fold predictions and outcome. Written by plasbench analysis; exploratory and descriptive. |
| `benchmark.feature_preservation.tsv` | feature_preservation.py | feature-preservation | shown | Feature preservation: Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold. |
| `benchmark.generalisation.tsv` | generalisation_curve.py | ev-difficulty | shown | Recovery by distance to the PLSDB: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis generalisation-curve. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.generalisation_slope.tsv` | generalisation_curve.py | ev-difficulty | shown | Recovery slope on distance to the PLSDB: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis generalisation-curve. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.graph_eval.tsv` | graph_eval.py | ev-robustness | shown | Graph-native evaluation, per tool: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis graph-eval. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.graph_paths.tsv` | graph_eval.py | ev-robustness | shown | Graph-native evaluation, per plasmid with the ceiling: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis graph-eval. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.headline_design.tsv` | headline_design.py | headline-design | shown | Headline design (units of analysis): Table. |
| `benchmark.hidden_reference_validation.provenance.json` | hidden_reference_validation.py | reads-only | shown | Hidden-reference validation: record: The design fixed beforehand, the cohort status and the validated metrics (Isolates without a reference). |
| `benchmark.hidden_reference_validation.tsv` | hidden_reference_validation.py | reads-only | shown | Hidden-reference validation of the reference-free evidence: Whether any reference-free metric tracks accuracy across tools, with the cohort status (Isolates without a reference). Written only with HIDDEN_REFERENCE_VALIDATION=on. Descriptive. |
| `benchmark.hypothesis_outcomes.tsv` | safeguard_ablation.py | files | partly | Research hypothesis outcomes: config/research_hypotheses.tsv judged on this run. Listed in the Run files panel. |
| `benchmark.hypothesis_tests.tsv` | hypothesis_tests.py | ev-difficulty | shown | Hypotheses H8 to H10: Written by stage 6. The hypotheses are confirmed by the owner but not yet registered, so the outcomes are exploratory; drawn in the Evidence and robustness view. |
| `benchmark.input_consistency.tsv` | run_consistency.py | leaderboard | partly | Run tables that disagree: Empty when the tables agree; otherwise a banner above the ranking and this list. |
| `benchmark.input_fingerprint.json` | aggregate_results.py | leaderboard | partly | Input fingerprint: Which score table and tool set the leaderboard was ranked from; the report refuses a leaderboard paired with different scores. |
| `benchmark.irt_calibration.tsv` | irt_calibration.py | ev-robustness | shown | Interval calibration at 5, 10 and 20 clusters: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis irt-calibration. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.irt_isolates.tsv` | irt_rank.py | ev-ranking | shown | Rank posteriors: difficulty of each isolate: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis irt-rank. Exploratory; drawn in the Evidence and robustness view. |
| `benchmark.irt_pairs.tsv` | irt_rank.py | ev-ranking | shown | Rank posteriors: probability that one tool is above another: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis irt-rank. Exploratory; drawn in the Evidence and robustness view. |
| `benchmark.irt_rank.tsv` | irt_rank.py | ev-ranking | shown | Rank posteriors with isolate difficulty: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis irt-rank. Exploratory; drawn in the Evidence and robustness view. |
| `benchmark.irt_rank_distribution.tsv` | irt_rank.py | ev-ranking | shown | Rank posteriors: probability of each rank: Written by stage 6 (plan analyses) with the rank posteriors. Exploratory; drawn as the rank-probability chart. |
| `benchmark.is_census.groups.tsv` | is_census.py | is-census | shown | Insertion sequence census: adequacy groups: Written by stage 6 unless the sheet holds isolates of the registered study. |
| `benchmark.is_census.handcheck.tsv` | is_census.py | is-census | partly | Insertion sequence census: loci to check by hand: Written by stage 6 unless the sheet holds isolates of the registered study. |
| `benchmark.is_census.isolates.tsv` | is_census.py | is-census | partly | Insertion sequence census: per isolate: Written by stage 6 unless the sheet holds isolates of the registered study. |
| `benchmark.is_census.plasmids.tsv` | is_census.py | is-census | partly | Insertion sequence census: per plasmid: Written by stage 6 unless the sheet holds isolates of the registered study. |
| `benchmark.is_content.tsv` | is_content.py | is-content | shown | Insertion sequences on the reference plasmids: Written only when an IS caller ran. |
| `benchmark.is_context_summary.tsv` | is_context.py | is-context | shown | Mobile element context by tool: Written only when there are IS calls or curated elements. |
| `benchmark.is_copy_recovery.tsv` | repeat_aware.py | repeat-aware | partly | Insertion sequence copies kept, collapsed or ambiguous, per copy: Offered as a download. Written only when there are IS calls. |
| `benchmark.is_copy_recovery_summary.tsv` | repeat_aware.py | atlas-mge | shown | Insertion sequence copy recovery by tool: Card is_copy_recovery of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls. |
| `benchmark.is_diversity.tsv` | is_content.py | is-content | shown | Insertion sequence family diversity: Written only when an IS caller ran. |
| `benchmark.is_linkage.tsv` | is_retention.py | is-retention | shown | Resistance gene and insertion sequence linkage: Written only when there are IS calls or curated elements. |
| `benchmark.is_neighbours.tsv` | is_context.py | is-context | partly | Genes beside insertion sequences: Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.is_plasmids.tsv` | is_context.py | is-context | partly | Insertion sequences by replicon and mobility: Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.is_region_fragmentation.tsv` | repeat_aware.py | repeat-aware | partly | Reference windows around insertion sequence copies: how each tool covers them, with control windows: Offered as a download. Written only when there are IS calls. |
| `benchmark.is_region_fragmentation_summary.tsv` | repeat_aware.py | atlas-mge | shown | Window continuity by tool and window size, insertion sequence versus control windows: Card repeat_resolution of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls. |
| `benchmark.is_retention_pairs.tsv` | is_retention.py | atlas-mge | shown | Paired tests of joined insertion sequences: Card is_retention_pairs of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.is_retention_sensitivity.tsv` | is_retention.py | atlas-mge | shown | Insertion sequence recovery at other thresholds: Card is_retention_flank of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.is_retention_summary.tsv` | is_retention.py | is-retention | shown | Insertion sequence recovery by tool and family: Written only when there are IS calls or curated elements. |
| `benchmark.is_shared.tsv` | is_context.py | is-context | partly | Elements shared between plasmids and the chromosome: Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.label_scheme_summary.tsv` | label_schemes.py | label-schemes | shown | Labelling scheme summary: Table. |
| `benchmark.label_schemes.tsv` | label_schemes.py | label-schemes | shown | Labelling schemes, merged: Table. |
| `benchmark.ladder.tsv` | reconstruction_ladder.py | ev-reconstruction | shown | Correctness ladder per plasmid: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis ladder. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.ladder_summary.tsv` | reconstruction_ladder.py | ev-reconstruction | shown | Correctness ladder: counts per tool: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis ladder. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.latent_class.card.json` | latent_class_tools.py | rel-cards | shown | Latent-class model card: The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view. |
| `benchmark.latent_class_contigs.tsv` | latent_class_tools.py | ev-calibration | shown | Latent-class probability of each contested contig: Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.latent_class_pairs.tsv` | latent_class_tools.py | ev-calibration | shown | Evidence families that err together: Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.latent_class_tools.tsv` | latent_class_tools.py | ev-calibration | shown | Latent-class error rates of the evidence families: Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.leaderboard.core.tsv` | leaderboard_split.py | files | partly | Leaderboard, core columns: The short table: rank, endpoint with interval, counts, failures, strict value. Listed in the Run files panel. |
| `benchmark.leaderboard.detail.base_level.tsv` | leaderboard_split.py | files | partly | Leaderboard detail: base level: The leaderboard columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.leaderboard.detail.binning.tsv` | leaderboard_split.py | files | partly | Leaderboard detail: binning: The leaderboard columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.leaderboard.detail.contig_layer.tsv` | leaderboard_split.py | files | partly | Leaderboard detail: contig layer: The leaderboard columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.leaderboard.detail.database_leakage.tsv` | leaderboard_split.py | files | partly | Leaderboard detail: database leakage: The leaderboard columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.leaderboard.detail.failures.tsv` | leaderboard_split.py | files | partly | Leaderboard detail: failures: The leaderboard columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.leaderboard.detail.outcomes.tsv` | leaderboard_split.py | files | partly | Leaderboard detail: outcomes: The leaderboard columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.leaderboard.detail.plasmid_free_isolates.tsv` | leaderboard_split.py | files | partly | Leaderboard detail: plasmid free isolates: The leaderboard columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.leaderboard.detail.plasmid_recovery.tsv` | leaderboard_split.py | files | partly | Leaderboard detail: plasmid recovery: The leaderboard columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.leaderboard.detail.unaligned_sequence.tsv` | leaderboard_split.py | files | partly | Leaderboard detail: unaligned sequence: The leaderboard columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.leaderboard.md` | aggregate_results.py | files | shown | Leaderboard as Markdown: Linked from the Run files panel. |
| `benchmark.leaderboard.tsv` | aggregate_results.py | leaderboard | shown | Leaderboard: Ranked table. |
| `benchmark.leave_taxon_out.tsv` | leave_taxon_out.py | ev-difficulty | shown | Leave-taxon-out transfer: Table. |
| `benchmark.ledger_readings.tsv` | ledger_readings.py | ev-truth | shown | Readings of the truth ledger: which contested replicon is a plasmid in each: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis ledger-readings. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.ledger_variants.tsv` | ledger_readings.py | ev-truth | shown | Scores under each reading of the truth ledger: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis ledger-readings. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.manifest.json` | write_manifest.py | method | partly | Benchmark manifest: Settings appear in the method section. |
| `benchmark.metadata_completeness.tsv` | aggregate_results.py | metadata-completeness | shown | Metadata completeness: Table. |
| `benchmark.metamorphic.tsv` | metamorphic_audit.py | ev-robustness | shown | Invariance and determinism audit: Written by running plasbench analysis metamorphic-audit on a tool command, not by stage 6; drawn in the Evidence and robustness view. |
| `benchmark.metric_axioms.tsv` | metric_axioms.py | ev-design | shown | Properties of the bin-agreement metrics: Written by stage 6 (plan analyses); a property of the metrics, not of any run. Listed on the evidence board. |
| `benchmark.metric_family_agreement.tsv` | contig_clustering.py | files | partly | Agreement between metric families: Leader and order under each metric family. Listed in the Run files panel. |
| `benchmark.mge_boundaries.tsv` | is_retention.py | is-retention | shown | Insertion sequence boundary accuracy: Written only when there are IS calls or curated elements. |
| `benchmark.mge_context.tsv` | is_truth.py | is-truth | partly | Mobile element context of each reference plasmid: Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.mge_handcheck.tsv` | mge_handcheck.py | mge-handcheck | partly | Mobile element outcomes re-judged from the alignments: Written by running plasbench analysis mge-handcheck, not by stage 6; a person fills in person_agree. See docs/MGE_HANDCHECK.md. |
| `benchmark.mge_map_blocks.tsv` | is_retention.py | is-retention | partly | Where each tool's records lie on the reference plasmids (drawn as the maps): The maps are drawn from it. Written only when there are IS calls or curated elements. |
| `benchmark.mge_placement.tsv` | is_retention.py | is-retention | shown | Where recovered insertion sequences were put: Written only when there are IS calls or curated elements. |
| `benchmark.mge_provenance.tsv` | is_truth.py | is-truth | shown | Which insertion sequence callers ran: Written only when there are IS calls or curated elements. |
| `benchmark.mge_recovery.tsv` | is_retention.py | atlas-mge | shown | Insertion sequence recovery in place, per copy: Card mge_outcomes of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.mge_run.tsv` | is_truth.py | is-truth | partly | Mobile element run metadata: Written only when there are IS calls or curated elements. |
| `benchmark.mge_stratification.tsv` | is_retention.py | is-retention | shown | Insertion sequence recovery by reference plasmid type: Written only when there are IS calls or curated elements. |
| `benchmark.mge_structural_preservation.tsv` | is_context.py | is-context | partly | Curated mobile elements kept by each tool: Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.missing_regions.tsv` | alignment_accuracy.py | accuracy-dimension | shown | Missing regions: Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold. |
| `benchmark.model_ablation.card.json` | model_ablation.py | rel-cards | shown | Model ablation card: The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view. |
| `benchmark.model_ablation.tsv` | model_ablation.py | rel-ablation | shown | Model ablation: The F1 difference of each arm against the baseline with its interval. Written by plasbench analysis; exploratory and descriptive. |
| `benchmark.model_ablation_strata.tsv` | model_ablation.py | rel-ablation | shown | Model ablation by genus: The F1 of each arm in each genus. Written by plasbench analysis; exploratory and descriptive. |
| `benchmark.ngoc.tsv` | feature_preservation.py | feature-preservation | shown | Gene order conservation: Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold. |
| `benchmark.outbreak_linkage.tsv` | outbreak_linkage.py | ev-epidemiology | shown | Outbreak linkage: Written by running plasbench analysis outbreak-linkage or by stage 6 when an outbreak truth table is present. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.outcome_states.tsv` | aggregate_results.py | outcome-states | shown | Run outcome states: Table. |
| `benchmark.output_validation.tsv` | validate_outputs.py | files | partly | Output validation: Impossible or implausible values, if any. Listed in the Run files panel. |
| `benchmark.paired_comparisons.tsv` | aggregate_results.py | statistics | shown | Paired tool comparisons: Table. |
| `benchmark.panel_bundle.json` | panel_report.py | method | partly | Panel run card, metric inventory and download digests: Summarised in the method section and linked for download. |
| `benchmark.panel_summary.tsv` | panel_report.py | method | shown | Panel results by stratum: Table in the method section, with denominators; only for a declared public panel. |
| `benchmark.pefr.provenance.json` | pefr_audit.py | reads-only | partly | Evidence-fusion audit: provenance: The SHA-256 of the rules file, the inputs, the read caps and the statement that nothing is calibrated; listed in the Artifact explorer. |
| `benchmark.pefr_ablation.tsv` | pefr_audit.py | reads-only | shown | Evidence-fusion audit: what each family changes: What each claim would say without one evidence family; drawn in the reads-only section. |
| `benchmark.pefr_alternatives.tsv` | pefr_audit.py | reads-only | shown | Evidence-fusion audit: explanations left open: For each prediction, the explanations the evidence does not rule out (chromosomal segment, repeat-ambiguous path, fusion or chimeric join, integrated element, novel sequence) with the observations behind each (Isolates without a reference). Hypotheses, not findings. |
| `benchmark.pefr_bridges.tsv` | pefr_structure.py | reads-only | partly | PEFR stage 3: bridges: Long-read bridges across a contig (empty without long reads). Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_calibration.tsv` | pefr_posterior.py | reads-only | partly | PEFR stage 2: held-out calibration: Held-out Brier score, log loss, calibration error and selective accuracy against two baselines, or too_few_clusters; written only by the calibrate command. |
| `benchmark.pefr_calibration_real.tsv` | pefr_posterior.py | reads-only | partly | PEFR stage 3: calibration real: Does the posterior's probability of plasmid_single rank predictions the way the scorer does, on real isolates; too_few_clusters until there are ten. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_claims.tsv` | pefr_audit.py | reads-only | shown | Evidence-fusion audit: six claims per prediction: For each prediction of an isolate without a reference: sequence supported, plasmid or chromosome, one molecule, structure, closure and cargo, each a state (supported, contradicted, prior only, shared only, neutral, not measured) with the evidence families behind it (Isolates without a reference). Experimental, uncalibrated, not a score. |
| `benchmark.pefr_cross_isolate.tsv` | pefr_evidence.py | reads-only | partly | PEFR stage 2: recurrence across isolates: The share of each prediction's sketch found in predictions for isolates of other independence clusters; listed in the Artifact explorer. |
| `benchmark.pefr_decoy_fdr.tsv` | pefr_posterior.py | reads-only | partly | PEFR stage 4: decoy fdr: Target-decoy reading of p(plasmid_single) on labelled predictions: decoys passing each threshold; written only by the decoy-fdr command. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_depth.tsv` | pefr_evidence.py | reads-only | partly | PEFR stage 2: GC-corrected depth of every contig: Each contig's depth corrected for the isolate's own GC bias, its copy ratio to the chromosome and its copy-number class; the count is shown in Isolates without a reference. |
| `benchmark.pefr_encoder_cv.tsv` | pefr_encoder.py | reads-only | partly | PEFR stage 3: encoder cv: Held-out AUROC and window accuracy of the encoder by isolate; written only by the train command. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_encoder_evidence.tsv` | pefr_encoder.py | reads-only | partly | PEFR stage 3: encoder evidence: A prior-only evidence row per prediction from a composition model; blank unless a validated model is given. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_exports.tsv` | pefr_export.py | reads-only | shown | PEFR stage 4: exports: The equivalence-class JSON and Bandage CSV written for each isolate, with their SHA-256. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_extra_evidence.tsv` | pefr_evidence.py | reads-only | partly | PEFR stage 2: extra evidence rows: Corrected-depth, junction and recurrence rows in the evidence table's own format, read by the audit; listed in the Artifact explorer. |
| `benchmark.pefr_graph_identifiability.tsv` | pefr_structure.py | reads-only | partly | PEFR stage 3: graph identifiability: The graph model's reading of whether short reads can settle the structure; the audit takes the most cautious of it and the sampler's. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_hic.tsv` | pefr_structure.py | reads-only | partly | PEFR stage 3: hic: Hi-C contacts between contigs (empty without Hi-C reads). Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_identifiability.tsv` | pefr_audit.py | reads-only | shown | Evidence-fusion audit: can short reads settle the structure: Resolved, supported but not unique, not identifiable or not assessed, from the posterior-graph track's switches (Isolates without a reference). |
| `benchmark.pefr_junctions.tsv` | pefr_evidence.py | reads-only | partly | PEFR stage 2: junctions between record ends: Each candidate junction with its spanning read pairs, the pairs expected if joined and if not, and the probability that it is joined; the count is shown in Isolates without a reference. |
| `benchmark.pefr_labels.tsv` | pefr_panel.py | reads-only | partly | PEFR panel: labels: The known-target and decoy labels of the panel's predictions. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_masks.tsv` | pefr_evidence.py | reads-only | partly | PEFR stage 2: where the reads cannot vouch for a prediction: Uncovered, low-depth, excess-depth and ambiguous stretches of each predicted sequence; listed in the Artifact explorer. |
| `benchmark.pefr_next_steps.tsv` | pefr_audit.py | reads-only | shown | Evidence-fusion audit: what would settle what is left open: The evidence that would settle each open or contradicted claim, such as deeper reads, long reads, Hi-C or junction PCR (Isolates without a reference). |
| `benchmark.pefr_orthogonal_check.tsv` | pefr_orthogonal_check.py | reads-only | partly | PEFR real data: long-read bridges against a closed assembly: How many long-read bridges join contigs of one molecule of the closed assembly, and how many cross molecules. Written by `plasbench analysis pefr-orthogonal-check` for one isolate with a closed truth assembly; not by stage 6. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_orthogonal_evidence.tsv` | pefr_structure.py | reads-only | partly | PEFR stage 3: orthogonal evidence: Evidence rows from locked walks, long-read closed walks and Hi-C cohesion, in the audit's format. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_panel.tsv` | pefr_panel.py | reads-only | partly | PEFR panel: audit on the synthetic panel: The audit's states on a panel of known plasmids and decoys. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_panel_graph.tsv` | pefr_panel.py | reads-only | partly | PEFR panel: graph rows: The graph model's reading on the panel. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_panel_orthogonal.tsv` | pefr_panel.py | reads-only | partly | PEFR panel: orthogonal evidence: Long-read and Hi-C evidence rows on the panel. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_panel_perturbation.tsv` | pefr_panel.py | reads-only | partly | PEFR panel: perturbation arm: The same predictions judged on 50, 20 and 10 percent of the reads. Written by `plasbench analysis pefr-panel` into its own output folder, not by stage 6. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_posterior.provenance.json` | pefr_posterior.py | reads-only | partly | PEFR stage 2: posterior provenance: The SHA-256 of the hypotheses and rules files and the statement that nothing is calibrated; listed in the Artifact explorer. |
| `benchmark.pefr_posterior.tsv` | pefr_posterior.py | reads-only | partly | PEFR stage 2: probability of each explanation: The five probabilities for each prediction; the leading one is shown in Isolates without a reference. Not calibrated. |
| `benchmark.pefr_posterior_summary.tsv` | pefr_posterior.py | reads-only | shown | PEFR stage 2: leading explanation and abstention: The leading explanation of each prediction, its margin over the next, its entropy and whether the evidence separates them (Isolates without a reference). Not calibrated. |
| `benchmark.pefr_reconstruction.tsv` | pefr_structure.py | reads-only | shown | PEFR stage 3: reconstruction: What the conditional reconstruction wrote and what it refused, with the reason. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_sensitivity.tsv` | pefr_audit.py | reads-only | shown | Evidence-fusion audit: what moving a threshold does: For each rule and each claim, how many predictions change state when its thresholds move by 10 %; drawn in the reads-only section. |
| `benchmark.pefr_switches.tsv` | pefr_structure.py | reads-only | partly | PEFR stage 3: switches: The repeat switches of the assembly graph and whether the reads pair them. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_walks.tsv` | pefr_structure.py | reads-only | partly | PEFR stage 3: walks: Plasmid-candidate closed walks, locked or abstained, with the alternatives. Descriptive; listed in the Artifact explorer. |
| `benchmark.pefr_weights.tsv` | pefr_posterior.py | reads-only | partly | PEFR stage 2: learned family weights: The weights fitted by the calibrate command; never written into config. |
| `benchmark.performance.tsv` | performance_summary.py | performance | shown | Computational performance: Comparison table (python/report_compare_table.py): metrics by tools shaded by rank, with a side panel; the plain table is kept in a closed fold. |
| `benchmark.performance_drivers.json` | performance_drivers.py | learn-drivers | shown | Performance-drivers models: Per tool: plasmids, studies, R2, the size effect, drivers left out and warnings; or why it was not estimable. |
| `benchmark.performance_drivers.tsv` | performance_drivers.py | learn-drivers | shown | Performance drivers: Per tool and term: effect on per-plasmid recovery, 95% interval, status and the variance the driver explains. |
| `benchmark.performance_profile.tsv` | decision_summary.py | files | partly | Performance profile: Share of shared isolates within a margin of the best tool. Listed in the Run files panel. |
| `benchmark.plan_analyses.tsv` | plan_analyses.py | evidence-board | shown | Plan analyses: what ran, was skipped or failed: Written by stage 6 (plan-analyses). Exploratory and descriptive; listed on the evidence board. |
| `benchmark.plaseval_gate.json` | plaseval_gate.py | learn-agreement | shown | PlasEval gate verdict: PASS, FAIL, PARTIAL, NOT_RUN or NO_DATA, with the tolerance, the original's commit and the counts. |
| `benchmark.plaseval_gate.tsv` | plaseval_gate.py | learn-agreement | shown | Comparison with the original PlasEval program: Per isolate and tool: PlasBench's dissimilarity and best-match F1 against the original program's. |
| `benchmark.plasmid_diagnosis.tsv` | plasmid_diagnosis.py | which-tool | shown | Plasmid error profile: Per tool: the share of truth plasmids that were whole, fragmented, duplicated, chimeric or missed, comparable across binners and sequence-writing tools. Descriptive (Which tool, for what). |
| `benchmark.plasmid_lineage.tsv` | plasmid_lineage.py | ev-difficulty | shown | Plasmid lineages of the truth plasmids: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis plasmid-lineage. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.plasmid_lineage_samples.tsv` | plasmid_lineage.py | ev-difficulty | shown | Plasmid lineages as sample clusters: Written by plasbench analysis plasmid-lineage. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.plasmid_transport.tsv` | plasmid_transport.py | ev-difficulty | shown | Optimal-transport distance (experimental): Written by stage 6 for every run with truth plasmids. Experimental and descriptive, never used for a ranking; drawn in the Evidence and robustness view. |
| `benchmark.plsdb_novelty.json` | plsdb_novelty.py | learn-novelty | shown | PLSDB novelty summary: PLSDB file and provenance, thresholds, class counts and caveats. |
| `benchmark.plsdb_novelty.tsv` | plsdb_novelty.py | learn-novelty | partly | PLSDB novelty per truth plasmid: Best PLSDB record, coverage, identity and class (known, related, novel) for each truth plasmid; summarised by tool in the novelty table. |
| `benchmark.plsdb_novelty_recovery.tsv` | plsdb_novelty.py | learn-novelty | shown | Recovery by PLSDB novelty: Per tool and class: plasmids, studies, mean completeness, recovered share, and the gap to known with a study-clustered interval. |
| `benchmark.posterior_graph.tsv` | posterior_graph_run.py | reads-only | shown | Posterior-graph scoring, per stratum: Calibration, selective accuracy and the experimental abstention gates per tool, sample and stratum; written only where truth walks exist. Drawn in the reads-only section. Never ranked. |
| `benchmark.posterior_graph_status.tsv` | posterior_graph_run.py | reads-only | partly | Posterior-graph track: what ran for each sample: One row per sample and producer: written, scored, invalid, no_graph, no_depth, too_large or error, with the reason. Written only with RUN_POSTERIOR_GRAPH=1; listed in the Artifact explorer. Experimental. |
| `benchmark.posterior_junctions.tsv` | posterior_graph_run.py | reads-only | partly | Posterior-graph scoring, per junction: Every scored junction with its probability, truth, uncertainty and abstention, so any number can be re-derived. Listed in the Artifact explorer. |
| `benchmark.posterior_plasmids.tsv` | posterior_graph_run.py | reads-only | partly | Posterior-graph scoring, per truth plasmid: Each truth plasmid as resolved, abstained, wrong or without switches. Listed in the Artifact explorer. |
| `benchmark.posterior_switches.tsv` | posterior_graph_run.py | reads-only | shown | Switches the assembly graph leaves open: Per switch, how undetermined its pairings are by the data alone and with the parsimony prior, and whether it abstains (Isolates without a reference). Written only with RUN_POSTERIOR_GRAPH=1. Descriptive, not a score. |
| `benchmark.power.tsv` | power_analysis.py | power | shown | Statistical power: Table. |
| `benchmark.published_comparison.html` | compare_published.py | learn-published | partly | Published comparison, standalone page: The same comparison as a stand-alone page beside the report; the report's section shows the tables. |
| `benchmark.published_comparison.json` | compare_published.py | learn-published | shown | Published-comparison verdict: Per study and metric: the status, tool-order agreement, tools with no counterpart and the caveats. |
| `benchmark.published_comparison.tsv` | compare_published.py | learn-published | shown | Comparison with published outcomes: Per tool, metric and stratum: matched pairs, published mean, PlasBench mean, difference, correlation, agreement. |
| `benchmark.published_comparison_pairs.tsv` | compare_published.py | learn-published | partly | Every matched published pair: Each isolate or plasmid with the published value and PlasBench's; summarised in the comparison table. |
| `benchmark.rank_equivalence.tsv` | rank_equivalence.py | ev-ranking | shown | Pairwise verdicts against a practical margin: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis rank-equivalence. Exploratory; drawn in the Evidence and robustness view. |
| `benchmark.rank_robustness.tsv` | rank_sensitivity.py | rank-robustness | shown | Rank robustness: Table. |
| `benchmark.rank_stability_ledger.tsv` | truth_region.py | ev-truth | shown | Pair stability under the ledger's readings: Written by plasbench analysis truth-region. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.rank_stability_truth.tsv` | truth_region.py | ev-truth | shown | Rank stability of each pair over the plausible truths: Written by stage 6 (plan analyses) from benchmark.rank_robustness.tsv; drawn in the Evidence and robustness view. |
| `benchmark.ranking_stability.tsv` | ranking_stability.py | learn-stability | shown | Ranking stability: Per task: does the leader or the order change when one study or species is removed, or every study weighs the same. |
| `benchmark.recommendation_model.card.md` | fit_recommendation_model.py | recommendations | partly | Recommendation model card: Quoted in the recommendations. |
| `benchmark.recommendation_model.json` | fit_recommendation_model.py | recommendations | partly | Recommendation model: Described by its model card. |
| `benchmark.recommendation_validation.tsv` | validate_recommendations.py | validation | shown | Recommendation validation: Table. |
| `benchmark.recommendations.tsv` | select_operational_method.py | recommendations | shown | Recommendations: Table. |
| `benchmark.recommender_arms.tsv` | evaluate_recommender.py | recommender-eval | shown | Recommender: three ways of choosing a tool: Single best vs organism vs feature-conditioned, with calibration and abstention, in the detail tab. |
| `benchmark.recommender_eval.tsv` | evaluate_recommender.py | recommender-eval | shown | Recommender evaluation: Profile selector and summary beside the 3D strategy scene; table in a detail tab. |
| `benchmark.recommender_feature_correlation.tsv` | evaluate_recommender.py | recommender-eval | partly | Recommender: feature correlation: Used for the correlated-feature warning; the table is not tabulated. |
| `benchmark.recommender_holdouts.tsv` | evaluate_recommender.py | recommender-eval | shown | Recommender: holdout designs: Isolate, study, clonal-group, study-and-clonal and species holdouts, with verdicts, in the detail tab. |
| `benchmark.recommender_knn.tsv` | evaluate_recommender.py | recommender-eval | partly | Recommender: nearest-neighbour detail: Per-recommendation uncertainty and abstention feed the evidence panel; the detail table is not tabulated. |
| `benchmark.recommender_regret.tsv` | evaluate_recommender.py | recommender-eval | shown | Recommender regret per isolate: Each isolate is a column of bars in the 3D strategy scene (recommender, single best, oracle) with regret gaps; rows in the detail panel. |
| `benchmark.recommender_sensitivity.tsv` | evaluate_recommender.py | recommender-eval | partly | Recommender: sensitivity to K, scaling and features: Summarised in the evaluation verdict; the table is not tabulated. |
| `benchmark.recommender_verdict.json` | evaluate_recommender.py | recommender-eval | shown | Recommender verdict: Verdict text. |
| `benchmark.recovery_by_replicon.tsv` | stratify_recovery.py | replicon-recovery | shown | Recovery by replicon type: Table. |
| `benchmark.reference_evidence_audit.tsv` | reference_evidence_audit.py | learn-refaudit | shown | Reference evidence audit: Per isolate: how far the truth assembly can be trusted, with every reason. |
| `benchmark.reference_free_consensus.tsv` | reference_free_evidence.py | reads-only | shown | Reference-free consensus between tools, per contig: How many of the tools that bin the isolate's own contigs placed each contig, and the contigs only one tool placed that carry an AMR gene or an insertion sequence (Isolates without a reference). Descriptive, not a score. |
| `benchmark.reference_free_evidence.provenance.json` | reference_free_evidence.py | reads-only | partly | Reference-free evidence: provenance: Scope, isolates and the statement of what the table means; listed in the Artifact explorer. |
| `benchmark.reference_free_evidence.tsv` | reference_free_evidence.py | reads-only | shown | Reference-free evidence about predictions: Tool agreement as a bar per tool and every other row with whether the tool uses that evidence (Isolates without a reference). Descriptive, not a score. |
| `benchmark.reference_independence.tsv` | aggregate_results.py | headline-design | shown | Reference independence: Per tool and evaluation-independence class. |
| `benchmark.reference_repeat_groups.tsv` | repeat_aware.py | repeat-aware | partly | Groups of alike insertion sequence copies on the reference plasmids: Offered as a download. Written only when there are IS calls. |
| `benchmark.reference_tiers.tsv` | aggregate_results.py | headline-design | partly | Reference tiers: Tier counts are shown. |
| `benchmark.repeat_alternatives.tsv` | repeat_depth_decomposition.py | ev-reconstruction | shown | Alternative repeat copy assignments: Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.repeat_complexity.tsv` | repeat_aware.py | repeat-aware | partly | Repeat profile of each reference plasmid: IS count, density, families, identical copies: Offered as a download. Written only when there are IS calls. |
| `benchmark.repeat_complexity_models.tsv` | repeat_aware.py | repeat-aware | partly | Association of repeat burden with performance (exploratory): Offered as a download. Written only when there are IS calls. |
| `benchmark.repeat_complexity_pairs.tsv` | repeat_aware.py | repeat-aware | partly | Paired tool comparisons by repeat stratum: Offered as a download. Written only when there are IS calls. |
| `benchmark.repeat_complexity_performance.tsv` | repeat_aware.py | atlas-mge | shown | Performance by repeat complexity stratum, with denominators: Card repeat_complexity of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls. |
| `benchmark.repeat_complexity_sensitivity.tsv` | repeat_aware.py | repeat-aware | partly | Repeated groups at alternative similarity thresholds: Offered as a download. Written only when there are IS calls. |
| `benchmark.repeat_content.tsv` | repeat_content.py | learn-truthqc | shown | Repeat content of the truth: Table. |
| `benchmark.repeat_multiplicity.card.json` | repeat_depth_decomposition.py | rel-cards | shown | Repeat multiplicity model card: The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view. |
| `benchmark.repeat_multiplicity.tsv` | repeat_depth_decomposition.py | ev-reconstruction | shown | Repeat copy numbers the depth supports: Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.repeat_resolution_ambiguity.tsv` | repeat_aware.py | repeat-aware | partly | Repeat resolution per copy group: resolved, ambiguous or not evaluable: Offered as a download. Written only when there are IS calls. |
| `benchmark.repeat_resolution_ambiguity_summary.tsv` | repeat_aware.py | atlas-mge | shown | Repeat resolution by tool: Card repeat_resolution of the Evidence atlas draws it. Offered as a download. Written only when there are IS calls. |
| `benchmark.report.html` | build_html_report.py | None | shown | This report: The report itself. |
| `benchmark.reproducibility_tools.tsv` | compare_runs.py | reproducibility | shown | Reproducibility across runs: Table. |
| `benchmark.safeguard_ablation.tsv` | safeguard_ablation.py | files | partly | Safeguard ablation: Ranking with each safeguard removed or added. Listed in the Run files panel. |
| `benchmark.scenario_performance.tsv` | scenario_tags.py | scenarios | shown | Performance by scenario: Table. |
| `benchmark.scenarios.tsv` | scenario_tags.py | scenarios | partly | Scenario tags: Used to group the scenario table. |
| `benchmark.score_calibration.tsv` | consensus_calibration.py | ev-calibration | shown | Calibration of the evidence score by genus: Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.scores.core.tsv` | leaderboard_split.py | files | partly | Scores, core columns: One row per isolate and tool, short. Listed in the Run files panel. |
| `benchmark.scores.detail.alignment_filters.tsv` | leaderboard_split.py | files | partly | Scores detail: alignment filters: The scores.tsv columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.scores.detail.bestmatch_dissimilarity.tsv` | leaderboard_split.py | files | partly | Scores detail: bestmatch dissimilarity: The scores.tsv columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.scores.detail.binning.tsv` | leaderboard_split.py | files | partly | Scores detail: binning: The scores.tsv columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.scores.detail.calibration.tsv` | leaderboard_split.py | files | partly | Scores detail: calibration: The scores.tsv columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.scores.detail.contig_layer.tsv` | leaderboard_split.py | files | partly | Scores detail: contig layer: The scores.tsv columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.scores.detail.outcomes.tsv` | leaderboard_split.py | files | partly | Scores detail: outcomes: The scores.tsv columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.scores.detail.plasmid_recovery.tsv` | leaderboard_split.py | files | partly | Scores detail: plasmid recovery: The scores.tsv columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.scores.detail.unaligned_sequence.tsv` | leaderboard_split.py | files | partly | Scores detail: unaligned sequence: The scores.tsv columns of this group, with the key columns. Listed in the Run files panel. |
| `benchmark.scoring_spec.md` | report_scoring_spec.py | files | shown | Scoring specification (text): Linked from the Run files panel. |
| `benchmark.selective_prediction.tsv` | selective_prediction.py | ev-calibration | shown | Selective prediction: log score and risk-coverage: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis selective-prediction. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.selective_prediction_curve.tsv` | selective_prediction.py | ev-calibration | shown | Selective prediction: the risk-coverage points: Written by stage 6 (plan analyses) with the selective-prediction table. Exploratory; drawn as the risk-coverage curve. |
| `benchmark.species.tsv` | aggregate_results.py | headline-design | partly | Species of the cohort: Species counts are shown. |
| `benchmark.species_sensitivity.tsv` | ranking_stability.py | learn-stability | shown | Leave-one-species-out rankings: Table. |
| `benchmark.stage6_timing.tsv` | 06_aggregate.sh | files | partly | Stage 6 timing: Seconds each Python script of the aggregation took. Listed in the Run files panel. |
| `benchmark.stats_validation.tsv` | simulate_validation.py | stats-validation | shown | Statistical validation by simulation: Table. |
| `benchmark.stats_validation_by_studies.tsv` | simulate_validation.py | stats-validation | shown | Statistical validation by number of studies: Table. |
| `benchmark.stratified.tsv` | select_operational_method.py | stratified | shown | Performance by stratum: Table. |
| `benchmark.stress_thresholds.tsv` | stress_thresholds.py | which-tool | shown | Where a tool breaks under a simulated condition: Simulated truth only; written by plasbench analysis stress-thresholds (after the stress run), not by stage 6. |
| `benchmark.study_sensitivity.tsv` | ranking_stability.py | learn-stability | shown | Leave-one-study-out rankings: Table. |
| `benchmark.tier_calibration.card.json` | consensus_calibration.py | rel-cards | shown | Consensus calibration model card: The algorithm, parameters, seeds, convergence, strata, gate status and input hashes behind the matching tables; read in the Model cards section of the Reliability and models view. |
| `benchmark.tier_calibration.tsv` | consensus_calibration.py | ev-calibration | shown | Consensus tier precision: Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.tier_calibration_contigs.tsv` | consensus_calibration.py | ev-calibration | shown | Calibrated probability of each tiered contig: Written by stage 6 (plan analyses) when the consensus tables exist, or by plasbench analysis. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.tool_agreement.tsv` | bin_agreement.py | learn-agreement | shown | Tool-versus-tool dissimilarity: Matrix. |
| `benchmark.tool_cards.tsv` | tool_cards.py | ev-design | shown | Tool cards: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis tool-cards. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.tool_complementarity.tsv` | tool_complementarity.py | files | partly | Tool complementarity, per plasmid: Which tools recovered each plasmid. Listed in the Run files panel. |
| `benchmark.tool_diversity.tsv` | consensus_evidence.py | all | partly | Do two tools make different mistakes: For each pair of tools, on contigs whose truth label is plasmid or chromosome: Yule's Q and Cohen's kappa of being right or wrong together, the share of plasmid bases only one tool found, and the recall of the union and precision of the intersection, pooled over isolates with an interval resampled over isolates; listed in the Artifact explorer. Descriptive, not a score. |
| `benchmark.truth_depth_anomalies.tsv` | truth_depth_anomalies.py | learn-truthqc | shown | Depth anomalies of the truth: Table. |
| `benchmark.truth_exclusion_sensitivity.tsv` | truth_exclusion_sensitivity.py | truth-label-audit | shown | Headline with and without the truth exclusion: Table. |
| `benchmark.truth_exclusion_sensitivity_reconstruction.tsv` | truth_exclusion_sensitivity.py | truth-label-audit | shown | Reconstruction headlines under both truth schemes: Paired re-scores from retained stage-5 files; limited to tools with bins and samples with both truth tables. |
| `benchmark.truth_label_audit.tsv` | audit_truth_labels.py | truth-label-audit | shown | Truth-label audit: Table. |
| `benchmark.truth_ledger.tsv` | truth_ledger.py | ev-truth | shown | Truth evidence ledger: decisions per replicon: Written by stage 6 (plan analyses) when a truth ledger exists; drawn in the Evidence and robustness view. |
| `benchmark.truth_ledger_agreement.tsv` | truth_ledger.py | ev-truth | shown | Truth evidence ledger: reviewer agreement: Written by stage 6 (plan analyses) when a truth ledger exists; drawn in the Evidence and robustness view. |
| `benchmark.truth_ledger_variants.tsv` | truth_ledger.py | ev-truth | shown | Truth evidence ledger: alternative truths for a scorer: Written by stage 6 (plan analyses) when a truth ledger exists; drawn in the Evidence and robustness view. |
| `benchmark.truth_marker_overlap.tsv` | truth_marker_overlap.py | truth-label-audit | shown | Truth-marker databases shared with tools: Table. |
| `benchmark.truth_mge_features.tsv` | is_truth.py | is-truth | partly | Reference catalogue of mobile elements: Offered as a download. Written only when there are IS calls or curated elements. |
| `benchmark.truth_provenance.tsv` | truth_provenance.py | headline-design | shown | Truth provenance: Tier shown with the design. |
| `benchmark.truth_region.tsv` | truth_region.py | ev-truth | shown | Score interval over the plausible truths: Written by stage 6 (plan analyses) from benchmark.rank_robustness.tsv; drawn in the Evidence and robustness view. |
| `benchmark.truth_region_ledger.tsv` | truth_region.py | ev-truth | shown | Truth region under the ledger's readings: Written by plasbench analysis truth-region. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.truth_uncertainty.tsv` | truth_uncertainty.py | ev-truth | shown | Truth uncertainty: score under every plausible truth: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis truth-uncertainty. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.truth_uncertainty_pairs.tsv` | truth_uncertainty.py | ev-truth | shown | Truth uncertainty: pairwise order under every reading: Written by stage 6 (plan analyses) when its inputs exist, or by plasbench analysis truth-uncertainty. Exploratory and descriptive; drawn in the Evidence and robustness view. |
| `benchmark.warning_eval.tsv` | evaluate_warnings.py | recommender-eval | shown | Evaluation of the warnings: Tab in the recommender detail panel (CSV export), table collapsed under the view. |
| `benchmark.warnings.tsv` | evaluate_warnings.py | recommender-eval | partly | Warnings issued per isolate: Counted in the warning evaluation. |
| `benchmark.{track}.leaderboard.md` | aggregate_results.py | files | shown | Per-track leaderboard as Markdown: Linked from the Run files panel. |
| `benchmark.{track}.leaderboard.tsv` | aggregate_results.py | leaderboard | shown | Per-track leaderboard: One table per track. |
| `disk_usage.tsv` | disk_usage_record.py | method | partly | Disk held at each stage boundary: Recorded while the stages ran; the decision summary reads it for the disk each tool keeps. |
| `download_status.tsv` | 01_download.sh | health | partly | How each download ended: Failures are counted in the health summary. |
| `isolate_accounting.tsv` | 06_aggregate.sh | health | shown | Which isolates got through the run, and where one stopped: Dropped isolates are listed in the report. |
| `multiqc/multiqc_data/{any}` | run_multiqc.py | learn-readqc | partly | MultiQC data folder: MultiQC's own parsed data, kept beside its report and listed in the Artifact explorer. |
| `multiqc/multiqc_report.html` | run_multiqc.py | learn-readqc | shown | MultiQC report (optional companion): Linked from the QC panel as the Full MultiQC report (never embedded); written only when multiqc is installed and MULTIQC_REPORT is not off. |
| `multiqc/multiqc_run.json` | run_multiqc.py | learn-readqc | shown | MultiQC step status: Whether the optional MultiQC step ran, its version and any failure; the QC panel's MultiQC note reads it. |
| `orthogonal_validation.summary.json` | validate_orthogonal_evidence.py | orthogonal-evidence | shown | Orthogonal-evidence summary: Summarised. |
| `quast_diagnostics.tsv` | run_quast_diagnostics.py | quast-diagnostics | shown | QUAST diagnostics, merged: Table. |
| `regenerated_inputs.json` | regenerate_visuals.py | metadata | shown | Files rebuilt after the run: Run metadata says which files were regenerated after the run, when and from what. |
| `resource_profile.tsv` | 03_assemble.sh / resource_adapt.py | health | partly | Resources each isolate needed (learned): Memory and threads used, the memory a tool said it needed, attempts and assembly mode; also listed in the run metadata. |
| `run_manifest.json` | write_manifest.py | method | shown | Run manifest (versions, settings): Method and reproducibility section. |
| `samples.tsv` | curate_cohort.py | samples | shown | Sample sheet: Sample metadata drives the strata and the drill-down. |
| `score_failures.tsv` | 05_score.sh | outcome-states | shown | Runs that could not be scored: Listed with the reason. |
| `scores.derived.tsv` | derived_arm.py | consensus | partly | Scores of the fused (consensus) methods: Kept out of scores.tsv so that no ranking reads them; summarised beside their parents in the Tool agreement and contig tiers section. |
| `scores.tsv` | score_plasmids.py | scores | shown | Scores, one row per sample and tool: Table with filters and download. |
| `selected_candidates/{any}` | select_unknown_sample.py | selected | shown | Selected candidate downloads: Linked from the selection cards. |
| `short_read_qc.provenance.json` | make_demo_readqc.py | learn-readqc | shown | Marker: the QC tables are synthetic: Written only by the offline demo's generator; the QC panel then carries a Synthetic note. |
| `short_read_qc.tsv` | short_read_qc.py | learn-readqc | shown | Short-read QC metrics: The QC panel (MultiQC-style): General statistics with inline bars, per-metric distributions with the threshold lines, a side panel per sample with each metric as a gauge against its threshold, and the earlier table under All values. Not measured in this run is said when the table is absent. |
| `short_read_qc_status.tsv` | short_read_qc.py | learn-readqc | shown | Short-read QC decision: PASS, WARN or REJECT per sample and the action taken: Decisions and reasons in the QC panel. |
| `submissions.json` | submission_bundle.py | method | partly | Submission bundles made from this run: Listed in run_manifest.json. |
| `tool_outcomes.tsv` | aggregate_results.py | outcome-states | partly | Outcome of each tool run: Folded into outcome states. |
| `tool_status.derived.tsv` | 04_run_tools.sh | consensus | partly | How each fused (consensus) method run ended: Kept out of tool_status.tsv; a method that could not apply to an isolate is recorded as skipped with the reason. |
| `tool_status.tsv` | 04_run_tools.sh | outcome-states | shown | How each run ended: Every run's status and reason. |
| `truth_ledger.tsv` | truth_ledger.py | evidence-board | partly | Reviewer decisions on truth replicons (supplied): Input of the truth ledger; summarised by the plan analyses. |
| `{any}.log` | scripts/*.sh | None | partly | Run logs: Kept for debugging. It is listed in the Artifact explorer only. |
| `benchmark.leaderboard.tsv::Base-level accuracy` | aggregate_results.py | leaderboard | shown | Leaderboard columns: Base-level accuracy: Mean and interval columns of the leaderboard, as a comparison table (per-isolate values in its side panel) with the plain table folded; every column is under More columns of the leaderboard. |
| `benchmark.leaderboard.tsv::Bins` | aggregate_results.py | bin-diagnostics | shown | Leaderboard columns: Bins: Mean bin F1 and clustering agreement are shown; the counts are in the download; every column is under More columns of the leaderboard. |
| `benchmark.leaderboard.tsv::Calibration` | aggregate_results.py | baselines-calibration | shown | Leaderboard columns: Calibration: Shown for tools that give probabilities; every column is under More columns of the leaderboard. |
| `benchmark.leaderboard.tsv::Contig layer` | aggregate_results.py | contig-layer | shown | Leaderboard columns: Contig layer: Compared with the reference layer; every column is under More columns of the leaderboard. |
| `benchmark.leaderboard.tsv::Database leakage` | aggregate_results.py | database-membership | shown | Leaderboard columns: Database leakage: Recovery inside and outside the tool database; every column is under More columns of the leaderboard. |
| `benchmark.leaderboard.tsv::Plasmid recovery` | aggregate_results.py | leaderboard | shown | Leaderboard columns: Plasmid recovery: Recall, circular and perfect recovery and CPRR are in the leaderboard and graded-tiers comparison tables (the plain tables are folded under them); every column is under More columns of the leaderboard. |
| `benchmark.leaderboard.tsv::Predicted-sequence burden` | aggregate_results.py | robustness-main | shown | Leaderboard columns: Predicted-sequence burden: Unmapped, off-truth and multi-mapped shares and the precision gap, in Ranking confidence; every column is under More columns of the leaderboard. |
| `benchmark.leaderboard.tsv::Rank and basis` | aggregate_results.py | leaderboard | shown | Leaderboard columns: Rank and basis: Rank, basis and significance are columns of the leaderboard; every column is under More columns of the leaderboard. |
| `benchmark.leaderboard.tsv::Run counts` | aggregate_results.py | leaderboard | shown | Leaderboard columns: Run counts: Completed and failed runs are shown; the failure sub-counts are in the download; every column is under More columns of the leaderboard. |
| `benchmark.leaderboard.tsv::Zero-plasmid isolates` | aggregate_results.py | zero-plasmid | shown | Leaderboard columns: Zero-plasmid isolates: The negative-control section; every column is under More columns of the leaderboard. |
| `scores.tsv::Agreement` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Agreement: Best-match F1 and dissimilarity are shown as means; the cost components are in the download; every column is in the column-group table under All scores. |
| `scores.tsv::Bins` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Bins: Bin F1, splits and merges are shown; the other bin columns are in the download; every column is in the column-group table under All scores. |
| `scores.tsv::Calibration` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Calibration: PR-AUC, Brier score and calibration error are shown for tools that give probabilities; every column is in the column-group table under All scores. |
| `scores.tsv::Confusion and abstention` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Confusion and abstention: MCC, F2, F0.5 and abstention are shown as means; per-row values are in the download; every column is in the column-group table under All scores. |
| `scores.tsv::Contig layer` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Contig layer: Contig F1 and MCC are shown; the contig counts are in the download; every column is in the column-group table under All scores. |
| `scores.tsv::Core` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Core: Base counts, precision, recall and F1 are columns of the score table; every column is in the column-group table under All scores. |
| `scores.tsv::Diagnostics` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Diagnostics: Unmapped and ambiguous predicted bases are shown; alignment counts are in the download; every column is in the column-group table under All scores. |
| `scores.tsv::Graded recovery` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Graded recovery: Mean recall at 50 and 90 percent and the outcome totals are shown; per-row counts are not; every column is in the column-group table under All scores. |
| `scores.tsv::Identity` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Identity: Sample, tool and track label every row; every column is in the column-group table under All scores. |
| `scores.tsv::Recovery` | score_plasmids.py and the merge scripts | scores | shown | scores.tsv columns: Recovery: Recall, AMR and circular recovery are shown; the counts behind them are in the download only; every column is in the column-group table under All scores. |
| `{sample}/annotation_provenance.json` | annotate_reference.py | replicon-recovery | partly | Annotation database versions: Database versions are not repeated in the report. It is listed in the Artifact explorer only. |
| `{sample}/assembly.fasta` | 07_long_read_reconstruct.sh | None | partly | Long-read or hybrid assembly: Input of long-read tools. It is listed in the Artifact explorer only. |
| `{sample}/assembly_data_report.jsonl` | 01_download.sh | None | partly | NCBI assembly data report: Source of truth metadata. It is listed in the Artifact explorer only. |
| `{sample}/assembly_qc.tsv` | assembly_qc_gate.py | assembly-quality | shown | Assembly quality gate: The pass or fail of each assembly and its reasons are tabulated. |
| `{sample}/assembly_stats.tsv` | compute_assembly_stats.py | assembly-quality | shown | Assembly statistics (N50, contigs, GC): Size, contigs, N50 and GC of each assembly are tabulated. |
| `{sample}/contig_labels.kmer.tsv` | contig_crosscheck.py | contig-layer | shown | Contig labels by k-mer (independent scorer): Compared with the alignment labels in the cross-check. |
| `{sample}/contig_labels.tsv` | contig_classification.py | contig-layer | shown | Truth label of each contig: The contig layer scores against it; excluded contigs are counted. |
| `{sample}/contigs.fasta` | 03_assemble.sh | samples | partly | Short-read assembly: Contigs appear in the sequence and bin views. |
| `{sample}/contigs_vs_ref.paf` | 05_score.sh | contig-layer | partly | Contigs mapped to the reference: Gives contig labels; alignments are not listed. |
| `{sample}/difficulty_features.tsv` | compute_difficulty_features.py | isolate-difficulty | shown | Isolate difficulty features: Listed per isolate. |
| `{sample}/fastp.html` | 03_assemble.sh | None | partly | Read trimming report (HTML): Trimming log. It is listed in the Artifact explorer only. |
| `{sample}/fastp.json` | 03_assemble.sh | None | partly | Read trimming report: Trimming log. It is listed in the Artifact explorer only. |
| `{sample}/label_schemes.tsv` | label_schemes.py | label-schemes | shown | Label under each labelling scheme: Merged into the labelling-scheme table. |
| `{sample}/long_read_facts.tsv` | long_read_facts.py | None | partly | Facts of the long-read file: Reads, N50, depth against the reference and the platform with its source. It is listed in the Artifact explorer only. |
| `{sample}/observed_depth.tsv` | measure_depth.py | isolate-difficulty | partly | Observed read depth: Gives the depth stratum; not listed. |
| `{sample}/observed_read_quality.tsv` | measure_read_quality.py | isolate-difficulty | partly | Observed read quality: Gives the quality stratum; not listed. |
| `{sample}/plasmid_assembly_coverage.tsv` | assembly_adequacy.py | learn-adequacy | partly | How much of each truth plasmid the assembly contains: Summarised as assembly adequacy; the per-plasmid coverage is not listed. |
| `{sample}/plasmid_similarity.tsv` | compute_difficulty_features.py | isolate-difficulty | partly | Similarity between truth plasmids: Summarised as a difficulty signal. |
| `{sample}/reference.fna` | 01_download.sh | samples | partly | Truth plasmid sequences: Drawn in the sequence view. |
| `{sample}/reference.full.fna` | 01_download.sh | samples | partly | Complete reference genome: Used by the sequence view and scoring. |
| `{sample}/report_inputs.json` | keep_report_inputs.py | method | partly | Which report inputs were kept in the results folder: Lists the small per-sample inputs copied beside the results so the report can be rebuilt elsewhere. It is listed in the Artifact explorer only. |
| `{sample}/selected_candidate/{any}` | select_unknown_sample.py | selected | shown | Selected candidate sequence: Download link on the selection card. |
| `{sample}/selection_report.json` | select_unknown_sample.py | selected | shown | Operational selection report: Each card translates it into a decision. |
| `{sample}/sequence_report.jsonl` | 01_download.sh | None | partly | NCBI sequence report: Source of truth molecule types. It is listed in the Artifact explorer only. |
| `{sample}/simulation_provenance.json` | simulate_reads.py | None | partly | Read simulation provenance: Present only for simulated reads. It is listed in the Artifact explorer only. |
| `{sample}/structural_events.tsv` | call_structural_variants.py | samples | partly | Structural events versus the truth: Counts appear in the drill-down; the events are listed there per tool. |
| `{sample}/structural_summary.tsv` | call_structural_variants.py | samples | shown | Structural summary: Shown in the drill-down. |
| `{sample}/truth.corrections.tsv` | detect_dimers.py | label-schemes | shown | Dimer and multimer corrections to the truth: Every correction is listed with the dimers section. |
| `{sample}/truth.nonchromosomal.tsv` | label_schemes.py | label-schemes | partly | Truth, non-chromosomal labelling scheme: Counted in the labelling-scheme comparison; rows are not listed. |
| `{sample}/truth.scored.tsv` | label_truth_evidence.py | label-schemes | partly | Truth after evidence labelling (ambiguous removed): Counted in the labelling-scheme comparison; rows are not listed. |
| `{sample}/truth.tsv` | make_truth.py / build_hybrid_truth.py | samples | shown | Truth table (molecule labels): Sample drill-down and every score are computed from it; label audit summarises it. |
| `{sample}/truth_amr.draft.tsv` | derive_amr_truth.py | None | partly | Auto-derived AMR truth draft: A draft for curation, never scored. It is listed in the Artifact explorer only. |
| `{sample}/truth_amr.scored.tsv` | 05_score.sh | None | partly | AMR truth restricted to scored plasmids: Intermediate of the scorer. It is listed in the Artifact explorer only. |
| `{sample}/truth_amr.tsv` | validate_amr_truth.py | fig-presence | shown | Curated truth AMR genes: Drawn as the AMR gene-class and gene blocks of the feature matrix (prevalence bars, per-plasmid table); gene counts and placement also appear in AMR placement. |
| `{sample}/truth_amr_linkage.tsv` | truth_amr_linkage.py | learn-truthqc | shown | Resistance-gene linkage ladder: Rung and reason per resistance gene, as a table (advisory). |
| `{sample}/truth_circular.scored.tsv` | 05_score.sh | None | partly | Circular truth restricted to scored plasmids: Intermediate of the scorer. It is listed in the Artifact explorer only. |
| `{sample}/truth_circular.tsv` | make_truth.py | scores | partly | Truth circular plasmids: Appears as circular-truth recovery in the score table. |
| `{sample}/truth_depth.tsv` | 02_truth.sh | None | partly | Read depth of the truth: Input of the depth-window step. It is listed in the Artifact explorer only. |
| `{sample}/truth_depth_anomalies.tsv` | truth_depth_anomalies.py | learn-truthqc | shown | Depth-anomaly regions on the truth: The regions are marked on the depth strip; the per-replicon summary is tabulated. |
| `{sample}/truth_depth_anomaly_summary.tsv` | truth_depth_anomalies.py | learn-truthqc | shown | Depth-anomaly summary per replicon: Merged into the depth-anomaly table. |
| `{sample}/truth_depth_windows.tsv` | truth_depth_anomalies.py | learn-truthqc | shown | Read-depth windows along the truth: Drawn as a depth strip per sample with the anomalous regions marked. |
| `{sample}/truth_features.tsv` | annotate_reference.py | fig-presence | shown | Annotated features of the reference: Drawn as the replicon, MOB and other feature blocks of the feature matrix (with a per-plasmid table); the labels also feed recovery by plasmid type (replicon-recovery) and the strata of the facet heatmaps. |
| `{sample}/truth_labels.tsv` | label_truth_evidence.py | truth-label-audit | partly | Evidence label per truth replicon: Evidence-label counts are summarised; the per-replicon rows are not. |
| `{sample}/truth_long_read_depth.tsv` | 02_truth.sh | learn-copynumber | partly | Long-read depth of truth replicons: Gives the truth copy number; the depths are not listed. |
| `{sample}/truth_long_reads.paf` | 02_truth.sh | None | partly | Long reads mapped to the truth: Intermediate. It is listed in the Artifact explorer only. |
| `{sample}/truth_plasmid_windows.paf` | 02_truth.sh | None | partly | Window alignments on truth plasmids: Intermediate. It is listed in the Artifact explorer only. |
| `{sample}/truth_proteins.provenance.json` | annotate_proteins.py | None | partly | Truth protein annotation provenance: Recorded for reproducibility. It is listed in the Artifact explorer only. |
| `{sample}/truth_proteins.tsv` | annotate_proteins.py | feature-preservation | partly | Truth proteins: Used as the reference for feature preservation; proteins are not listed. |
| `{sample}/truth_provenance.json` | build_hybrid_truth.py | headline-design | partly | Truth provenance (how the truth was built): Summarised as the truth-provenance tier in the headline design. |
| `{sample}/truth_read_support.tsv` | truth_read_support.py | learn-truthqc | shown | Structural evidence per truth replicon: Closure, depth band and the evidence level per replicon, as a table (advisory). |
| `{sample}/truth_read_support_loci.tsv` | truth_read_support.py | None | partly | Spanning of insertion sequences and resistance genes on the truth: Counted into the loci-spanned column of the structural-evidence table. It is listed in the Artifact explorer only. |
| `{sample}/truth_reads.bam` | 02_truth.sh | None | partly | Reads mapped to the truth: Intermediate. It is listed in the Artifact explorer only. |
| `{sample}/truth_reads.bam.bai` | 02_truth.sh | None | partly | Index of the truth read mapping: Intermediate. It is listed in the Artifact explorer only. |
| `{sample}/truth_repeat_content.tsv` | repeat_content.py | learn-truthqc | shown | Repeat content of the truth: Merged into the repeat-content table. |
| `{sample}/truth_repeat_regions.tsv` | repeat_content.py | plasmid-maps | shown | Repeat regions of the truth: Drawn as the repeat track of the circular plasmid maps. |
| `{sample}/truth_scorable.provenance.json` | scorable_truth.py | None | partly | Scorable-truth provenance: Provenance. It is listed in the Artifact explorer only. |
| `{sample}/truth_scorable.tsv` | scorable_truth.py | learn-adequacy | partly | Which truth bases the assembly can reach: Gives the recall ceiling; the table is not listed. |
| `{sample}/visualization/alignment_blocks.json` | build_visualization_data.py | samples | shown | Alignment blocks for the sequence view: Drawn; the Synteny ribbons section joins each truth plasmid to each tool's records in order and orientation. |
| `{sample}/visualization/structural_calls.json` | call_structural_variants.py | samples | shown | Structural calls for the sequence view: Drawn. |
| `{sample}/visualization/structural_metrics.tsv` | build_visualization_data.py | samples | partly | Structural metrics for the sequence view: Drawn as marks, not listed. |
| `{sample}/{sample2}.mob_classifier.provenance.json` | mob_to_gplas_classifier.py | None | partly | MOB classifier provenance: Provenance. It is listed in the Artifact explorer only. |
| `{sample}/{sample2}.mob_classifier.tsv` | mob_to_gplas_classifier.py | None | partly | MOB classifier table (gplas2 seed): Intermediate. It is listed in the Artifact explorer only. |
| `{sample}/pred_{tool}.bins.tsv` | 04_run_tools.sh | bin-diagnostics | partly | Predicted bins (contig to bin): Scored as bin metrics; membership shown in the bin view. |
| `{sample}/pred_{tool}.candidates.fasta` | 04_run_tools.sh | baselines-calibration | partly | Scored candidate sequences: Source of the PR curve. |
| `{sample}/pred_{tool}.evidence.tsv` | 04_run_tools.sh | orthogonal-evidence | partly | Structural evidence supplied by the tool: Validated, summarised. |
| `{sample}/pred_{tool}.plasmid.fasta` | 04_run_tools.sh | samples | partly | Standardised plasmid prediction: Compared against the truth in the sequence view; sequences are not tabulated. |
| `{sample}/pred_{tool}.scores.tsv` | 04_run_tools.sh | baselines-calibration | partly | Per-record probability: Gives PR-AUC and calibration. |
| `{sample}/pred_{tool}.structural_evidence.validation.json` | validate_structural_evidence.py | orthogonal-evidence | partly | Validation of the supplied structural evidence: Summarised. |
| `{sample}/{tool}.accuracy.tsv` | alignment_accuracy.py | accuracy-dimension | partly | Nucleotide accuracy: Merged into benchmark.accuracy. |
| `{sample}/{tool}.amr_chromosomal_leak.tsv` | amr_chromosomal_leak.py | None | partly | Chromosomal resistance genes reported as plasmid-borne: Per chromosomal gene call: not in the prediction, leaked into it, or in a shared record (advisory). It is listed in the Artifact explorer only. |
| `{sample}/{tool}.amr_gene_integrity.tsv` | amr_gene_integrity.py | None | partly | Reading frame of recovered resistance genes: Per gene copy: intact, frameshift or not covered by one record (advisory). It is listed in the Artifact explorer only. |
| `{sample}/{tool}.amr_placement.tsv` | score_amr_placement.py | amr-placement | shown | AMR gene placement: Every gene copy is a marker on that tool's ring in the 3D ring tower, with a detail panel and CSV export; the AMR regions section draws each resistance region with its mobile context and one lane per tool. |
| `{sample}/{tool}.bestmatch.tsv` | bin_agreement.py | learn-agreement | partly | Best-match precision and recall: Merged into scores and summarised. |
| `{sample}/{tool}.bin_matches.tsv` | score_bins.py | bin-diagnostics | shown | Bin to plasmid matches: Drawn as the bin flow. |
| `{sample}/{tool}.bin_quality.tsv` | bin_quality.py | bin-quality | partly | Bin quality tier: Merged into benchmark.bin_quality. |
| `{sample}/{tool}.bin_summary.tsv` | score_bins.py | bin-diagnostics | partly | Bin summary: Counts appear in the bin diagnostics. |
| `{sample}/{tool}.calibration.tsv` | score_plasmids.py | baselines-calibration | shown | Calibration bins: Pooled into the calibration view. |
| `{sample}/{tool}.candidates_vs_ref.paf` | 05_score.sh | baselines-calibration | partly | Candidates mapped to the reference: Source of the PR curve. |
| `{sample}/{tool}.circular_recovery.tsv` | circular_recovery.py | None | partly | Truth plasmids returned as one closed record: Per truth plasmid: one record or not, and the tool's own topology flag where it writes one (advisory). It is listed in the Artifact explorer only. |
| `{sample}/{tool}.contig_classification.tsv` | contig_classification.py | contig-layer | partly | Contig-level classification: Scored; contigs are not listed. |
| `{sample}/{tool}.copy_number.tsv` | copy_number.py | learn-copynumber | partly | Copy number per matched bin: Merged into the copy-number table. |
| `{sample}/{tool}.cprr.tsv` | score_bins.py | bin-diagnostics | partly | Correct plasmid reconstruction per plasmid: Rate and counts shown; per-plasmid rows are not. |
| `{sample}/{tool}.dissim.tsv` | bin_agreement.py | learn-agreement | partly | Bin dissimilarity: Merged into scores and summarised. |
| `{sample}/{tool}.feature_preservation.tsv` | feature_preservation.py | feature-preservation | partly | Feature preservation: Merged into benchmark.feature_preservation. |
| `{sample}/{tool}.missing_regions.tsv` | alignment_accuracy.py | accuracy-dimension | partly | Truth regions the tool missed: Merged into benchmark.missing_regions. |
| `{sample}/{tool}.multiplicity.tsv` | candidate_multiplicity.py | learn-multiplicity | partly | Per-sample candidates per plasmid: Merged into benchmark.candidate_multiplicity.tsv, which the section shows. |
| `{sample}/{tool}.multiplicity_candidates.tsv` | candidate_multiplicity.py | learn-multiplicity | partly | Per-sample predicted records: Merged into benchmark.candidates.tsv, which the section shows. |
| `{sample}/{tool}.multiplicity_intervals.tsv` | candidate_multiplicity.py | learn-multiplicity | partly | Per-sample candidate intervals: Merged into benchmark.candidate_intervals.tsv, which the section drew as tracks. |
| `{sample}/{tool}.ngoc.tsv` | feature_preservation.py | feature-preservation | partly | Gene order conservation: Merged into benchmark.ngoc. |
| `{sample}/{tool}.per_plasmid.tsv` | score_plasmids.py | per-plasmid-detail | shown | Result for each truth plasmid: One row per truth plasmid and tool, with filters. |
| `{sample}/{tool}.plaseval.{any}` | bin_agreement.py | None | partly | PlasEval export files: For the external PlasEval tool. It is listed in the Artifact explorer only. |
| `{sample}/{tool}.plasmid_outcomes.tsv` | score_bins.py | per-plasmid-detail | shown | Outcome class of each truth plasmid: The outcome class of each truth plasmid is a column of the per-plasmid table. |
| `{sample}/{tool}.pr_curve.tsv` | score_plasmids.py | samples | shown | Precision-recall curve: Drawn in the drill-down. |
| `{sample}/{tool}.pr_summary.tsv` | score_plasmids.py | baselines-calibration | partly | Precision-recall summary: PR-AUC is merged into scores. |
| `{sample}/{tool}.pred_vs_ref.all.paf` | 05_score.sh | rank-robustness | partly | All prediction alignments, unfiltered: Re-scored for ranking robustness. |
| `{sample}/{tool}.pred_vs_ref.paf` | 05_score.sh | samples | partly | Prediction mapped to the reference: Drawn as alignment blocks. |
| `{sample}/{tool}.prediction_summary.tsv` | keep_report_inputs.py | method | partly | Prediction summary kept for report rebuilds (record, length, sequence hash): Lets a rebuild check that predictions supplied later are the ones that were scored. It is listed in the Artifact explorer only. |
| `{sample}/{tool}.proteins.provenance.json` | annotate_proteins.py | None | partly | Predicted protein provenance: Provenance. It is listed in the Artifact explorer only. |
| `{sample}/{tool}.proteins.tsv` | annotate_proteins.py | feature-preservation | partly | Predicted proteins: Compared with the truth proteins. |
| `{sample}/{tool}.quast_diagnostics.tsv` | run_quast_diagnostics.py | quast-diagnostics | partly | QUAST diagnostics: Merged into quast_diagnostics. |
| `{sample}/{tool}.records.tsv` | score_plasmids.py | evidence-board | partly | Per-record probability and outcome: Input of the selective-prediction analysis; summarised there. |
| `{sample}/{tool}.replicon_hits.tsv` | 04_run_tools.sh | None | partly | Replicon marker hits (baseline): Input of the replicon baseline. It is listed in the Artifact explorer only. |

## 8. Every run switch

These `RUN_*` settings in `config/config.sh` turn an analysis on or off (1 = on). Other settings (thresholds, paths, thread counts) are documented in the same file.

| Switch | Default | What it controls |
|---|---|---|
| `RUN_PROFILE` | `standard` | see the comment block above it in config/config.sh |
| `RUN_TRUTH_LABEL_EVIDENCE` | `1` | see the comment block above it in config/config.sh |
| `RUN_DIMER_DETECTION` | `1` | see the comment block above it in config/config.sh |
| `RUN_RECOMMENDER_EVAL` | `1` | see the comment block above it in config/config.sh |
| `RUN_AMR_PLACEMENT` | `1` | see the comment block above it in config/config.sh |
| `RUN_ASSEMBLY_QC_GATE` | `1` | see the comment block above it in config/config.sh |
| `RUN_TRUTH_EXCLUSION_SENSITIVITY` | `1` | see the comment block above it in config/config.sh |
| `RUN_MOB_RECON` | `1` | see the comment block above it in config/config.sh |
| `RUN_PLATON` | `1` | see the comment block above it in config/config.sh |
| `RUN_PLASMIDSPADES` | `1` | see the comment block above it in config/config.sh |
| `RUN_GPLAS2_MOB` | `0` | see the comment block above it in config/config.sh |
| `RUN_GPLAS2_EXTERNAL` | `0` | see the comment block above it in config/config.sh |
| `RUN_GENOMAD` | `0` | see the comment block above it in config/config.sh |
| `RUN_PLASME` | `0` | see the comment block above it in config/config.sh |
| `RUN_PLASGRAPH2` | `0` | see the comment block above it in config/config.sh |
| `RUN_RFPLASMID` | `0` | see the comment block above it in config/config.sh |
| `RUN_PLASMIDHUNTER` | `0` | see the comment block above it in config/config.sh |
| `RUN_PLASMER` | `0` | see the comment block above it in config/config.sh |
| `RUN_PLASCOPE` | `0` | see the comment block above it in config/config.sh |
| `RUN_FLYE_MOB_RECON` | `0` | see the comment block above it in config/config.sh |
| `RUN_PLASSEMBLER` | `0` | see the comment block above it in config/config.sh |
| `RUN_HYBRACTER_LONG` | `0` | see the comment block above it in config/config.sh |
| `RUN_HYBRACTER_HYBRID` | `0` | see the comment block above it in config/config.sh |
| `RUN_TRYCYCLER_MOB_RECON` | `0` | see the comment block above it in config/config.sh |
| `RUN_RECOMMENDATION_MODEL` | `0` | see the comment block above it in config/config.sh |
| `RUN_SCORABLE_TRUTH` | `1` | see the comment block above it in config/config.sh |
| `RUN_REFERENCE_ANNOTATION` | `1` | see the comment block above it in config/config.sh |
| `RUN_DIMENSION_ANALYSES` | `1` | see the comment block above it in config/config.sh |
| `RUN_DIFFICULTY_FEATURES` | `0` | see the comment block above it in config/config.sh |
| `RUN_QUAST_DIAGNOSTICS` | `0` | see the comment block above it in config/config.sh |
| `RUN_PLASMID_NOVELTY_CLASSIFICATION` | `0` | see the comment block above it in config/config.sh |
| `RUN_CONTIG_CLASSIFICATION` | `1` | see the comment block above it in config/config.sh |
| `RUN_CONTIG_CROSSCHECK` | `1` | see the comment block above it in config/config.sh |
| `RUN_DATABASE_CONTAINMENT` | `1` | see the comment block above it in config/config.sh |
| `RUN_BASELINE_COVERAGE` | `1` | see the comment block above it in config/config.sh |
| `RUN_BASELINE_REFERENCE` | `1` | see the comment block above it in config/config.sh |
| `RUN_BASELINE_REPLICON` | `0` | see the comment block above it in config/config.sh |
| `RUN_CONSENSUS_K` | `0` | see the comment block above it in config/config.sh |
| `RUN_CONSENSUS_K_RULES` | `0` | see the comment block above it in config/config.sh |
| `RUN_CONSENSUS_MOB_GPLAS2` | `0` | see the comment block above it in config/config.sh |
| `RUN_PROTEIN_ANNOTATION` | `0` | see the comment block above it in config/config.sh |
| `RUN_PLSMD` | `0` | see the comment block above it in config/config.sh |
| `RUN_BIN_AGREEMENT` | `1` | see the comment block above it in config/config.sh |
| `RUN_CANDIDATE_MULTIPLICITY` | `1` | see the comment block above it in config/config.sh |
| `RUN_REFERENCE_EVIDENCE_AUDIT` | `1` | per-isolate reference evidence audit (python/reference_evidence_audit.py) |
| `RUN_RANKING_STABILITY` | `1` | leave-one-study/species-out ranking stability (python/ranking_stability.py) |
| `RUN_COMPOSITE_VIEW` | `0` | 1: also write the weighted five-dimension composite (benchmark.composite*.tsv). Off by default: its weights are a proposal, not a standard |
| `RUN_EVIDENCE_ANALYSES` | `1` | evidence status, safeguard ablation and contig-clustering views (descriptive; docs/RESEARCH_QUESTION.md) |
| `RUN_PEFR_AUDIT` | `1` | 0: skip the evidence-fusion audit in stage 6 (benchmark.pefr_*.tsv; docs/PEFR.md). It only reads tables stage 6 already wrote, costs seconds and changes no score |
| `RUN_PEFR_EVIDENCE` | `1` | 0: skip PEFR stage 2 evidence in stage 6 (corrected depth, junction likelihoods and masks, cross-isolate recurrence; benchmark.pefr_depth/junctions/masks/cross_isolate.tsv). It maps at most REFERENCE_FREE_MAP_MAX_PAIRS read pairs onto each prediction, changes no score, and is skipped when the isolate has no reads |
| `RUN_PEFR_POSTERIOR` | `1` | 0: skip the joint posterior in stage 6 (benchmark.pefr_posterior*.tsv; docs/PEFR.md). It only reads tables stage 6 already wrote and changes no score |
| `RUN_PEFR_STRUCTURE` | `1` | 0: skip PEFR stage 3 in stage 6 (graph-level cycle model, long-read and Hi-C evidence when those reads exist, conditional reconstruction; benchmark.pefr_switches/walks/bridges/hic/reconstruction/graph_identifiability/orthogonal_evidence.tsv). Reads the contigs and reads already on disk, skips an isolate with no graph, and changes no score |
| `RUN_PEFR_EXPORT` | `1` | 0: skip the equivalence-class JSON and Bandage CSV written for each isolate with a graph (results/<sample>/pefr_inference/, benchmark.pefr_exports.tsv). Reads tables stage 6 already wrote and changes no score |
| `RUN_BIN_SCORECARD` | `1` | 0: skip the per-bin biological check in stage 6 (benchmark.bin_scorecard.tsv, bin_checks.tsv, bin_scorecard_contigs.tsv, bin_features.tsv, and bin_scorecard_validation.tsv for isolates with a reference; docs/BIN_SCORECARD.md). Annotates the contigs of the predicted bins only, descriptive, changes no score or rank |
| `RUN_CONSENSUS_EVIDENCE` | `1` | 0: skip the tool-agreement tables in stage 6 (benchmark.contig_manifest.tsv, bin_overlap_edges.tsv, tool_diversity.tsv; docs/CONSENSUS.md). Reads files stage 4 and 5 wrote, runs no tool and changes no score or rank |
| `RUN_POSTERIOR_GRAPH` | `0` | 1: run the experimental posterior-graph track in stage 6 for every sample with an assembly graph (benchmark.posterior_*.tsv; docs/POSTERIOR_GRAPH.md). Off by default: it costs minutes per isolate and changes no score |
| `RUN_PLASEVAL_GATE` | `auto` | see the comment block above it in config/config.sh |
| `RUN_COPY_NUMBER` | `1` | see the comment block above it in config/config.sh |
| `RUN_ASSEMBLY_ADEQUACY` | `1` | see the comment block above it in config/config.sh |
| `RUN_REPEAT_CONTENT` | `1` | see the comment block above it in config/config.sh |
| `RUN_TRUTH_DEPTH_ANOMALIES` | `0` | see the comment block above it in config/config.sh |
| `RUN_TRUTH_READ_SUPPORT` | `1` | see the comment block above it in config/config.sh |
| `RUN_TRUTH_LOCUS_SLICES` | `1` | see the comment block above it in config/config.sh |
| `RUN_AMR_CHROMOSOMAL_LEAK` | `1` | see the comment block above it in config/config.sh |
| `RUN_STRUCTURAL_TOOL_CHECKS` | `1` | see the comment block above it in config/config.sh |
| `RUN_LONG_READ_FACTS` | `1` | see the comment block above it in config/config.sh |
| `RUN_PLASBIN_FLOW` | `0` | see the comment block above it in config/config.sh |
| `RUN_STATS_VALIDATION` | `0` | see the comment block above it in config/config.sh |
| `RUN_RANK_SENSITIVITY` | `1` | see the comment block above it in config/config.sh |
| `RUN_REPEAT_AWARE` | `1` | 1 (default) writes the repeat-aware insertion sequence tables in stage 6 when IS calls exist; 0 skips them |
| `RUN_PUBLISHED_COMPARISON` | `auto` | see the comment block above it in config/config.sh |
| `RUN_PLASMIDEC` | `0` | see the comment block above it in config/config.sh |
| `RUN_PERFORMANCE_DRIVERS` | `1` | see the comment block above it in config/config.sh |
| `RUN_PLSDB_NOVELTY` | `auto` | see the comment block above it in config/config.sh |

## 9. History: every merged change

91 merged pull requests, in order. Each is a reviewed, tested change; the title says what it did.

| PR | Merged | What it did |
|---|---|---|
| #5 | 2026-11-08 | Fix leaderboard ranking fairness and add robustness diagnostics |
| #6 | 2026-11-08 | feat(diagnostics): AMR truth drafting, recovery by replicon/MOB, QUAST report section |
| #7 | 2026-11-08 | Research design: binning-F1 headline, CPRR, reference tiers, evidence labels, species balance |
| #8 | 2026-11-08 | fix(audit): truth labelling, ranking integrity, leakage visibility, rank robustness; Scientific Guide |
| #9 | 2026-11-08 | fix(report): list a tool that failed on every sample in benchmark.species.tsv |
| #10 | 2026-11-08 | Close the review gaps: accuracy, feature preservation, bin quality, performance, power, scenarios, optional composite; FAQ for the 500-question bank |
| #11 | 2026-11-08 | Question-bank gaps, verified database dates, and the public-v3 cohort |
| #12 | 2026-11-08 | Metric rubric: contig-level classification with MCC, ARI, assembly-aware binning, micro averaging, database membership |
| #13 | 2026-11-08 | docs: remove capabilities that are not part of the benchmarking pipeline |
| #14 | 2026-11-08 | Panel examination and scoring specification: NCBI-label primary, pre-registration, outcome states, recommender evaluation |
| #15 | 2026-11-08 | fix(install): wire mash, samtools, barrnap and the annotation callers into the install pipeline |
| #16 | 2026-11-08 | perf: faster exact statistics, shared helpers, leaner report builder |
| #17 | 2026-11-08 | Contig cross-check scorer, ENA read fallback and demo coverage |
| #19 | 2026-11-08 | plsMD adapter, replicon baseline, bin agreement and truth-QC analyses (PlasEval/GAEMR learnings) |
| #20 | 2026-11-08 | Finish the plsMD/PlasEval/GAEMR follow-ups: PlasBin-flow adapter, PlasEval cross-check, ISFinder evidence, repeat_rich fix |
| #21 | 2026-11-08 | Track-specific endpoints, CPRR robustness, README evaluation framework |
| #22 | 2026-11-09 | Re-point review ledger rows after #21 |
| #23 | 2026-11-09 | docs(readme): make the step-by-step lab guide findable again |
| #24 | 2026-11-09 | HTML report overhaul: plasmid maps, weighted scorecard, workflow figure, data inventory and wiring fixes |
| #25 | 2026-11-09 | Interactive plasmid map viewer, 3D views for contig layer, recommender and AMR placement, collapsed tables, workflow figure in the README |
| #26 | 2026-11-09 | Report overhaul: left-rail views, merged analytics, figure gallery, info tooltips, full PDF export |
| #27 | 2026-11-09 | Performance audit fixes: faster matching, exact statistics, streaming, parallel downloads |
| #28 | 2026-11-09 | Keep downloads for future runs; catch tools that cannot start |
| #29 | 2026-11-09 | MOB-suite in its own pinned environment; databases kept once per machine |
| #30 | 2026-11-09 | Load the two interactive explorers when first shown (page opens about 3x faster) |
| #31 | 2026-11-10 | Report order for readers who are deciding: recommendation second, one set of numbers, phone menu, explorers out of the Appendix, display names at build time |
| #32 | 2026-11-10 | Section review: one home per result, reconstruction-only recommendation, Not-run sections listed once |
| #34 | 2026-11-10 | Out-of-memory failures are resource failures; PDF export from WSL |
| #35 | 2026-11-10 | Help "?" button on every section and tab, and the 3D-chart fix |
| #36 | 2026-11-10 | Add a sample report (offline demo data) and link it from the README |
| #37 | 2026-11-10 | Per-isolate FASTA download button in the plasmid matrix; matrix and report-card notes as tooltips |
| #38 | 2026-11-10 | Every generated demo report replaces the sample report |
| #39 | 2026-11-10 | Release v0.2.0 |
| #40 | 2026-11-15 | README: link to open the sample report, directly under the title |
| #41 | 2026-11-13 | Isolated environments for PlaScope, Plasmer and PlasmidHunter; release v0.2.1 |
| #42 | 2026-11-13 | Trycycler and Medaka in their own environment; release v0.2.2 |
| #43 | 2026-11-13 | Resumable database downloads, Platon auto-download, CheckM fix, README Step 7d; release v0.2.3 |
| #44 | 2026-11-13 | Fix the doubled size in the download resume message |
| #45 | 2026-11-13 | Quiet the fake server's disconnect tracebacks in test_fetch_ena_parallel |
| #46 | 2026-11-13 | v0.3.0: bring your own tool, and the PlasBench window (plasbench ui) |
| #47 | 2026-11-14 | Ship the plasbench ui page (plasbench/data/ui.html was gitignored) |
| #48 | 2026-11-14 | Reference figures folder (local images, tracked README) |
| #49 | 2026-11-14 | Recommendation model: truth-free features only |
| #50 | 2026-11-14 | Strict eligibility: primary analysis unavailable when no reference qualifies |
| #51 | 2026-11-14 | PlasBench window: desktop icon, studies, one install folder, terminal, session log, help, cohort details |
| #52 | 2026-11-14 | Structured evidence record for every reference |
| #53 | 2026-11-15 | chore: keep sample-level data out of git by default |
| #54 | 2026-11-15 | fix(git): keep per-sample folders, sequence and clinical files out of study repositories |
| #55 | 2026-11-15 | Pre-registration: proposed values, draft state and a strict freeze |
| #56 | 2026-11-15 | Git: never track heavy files; edit .gitignore from the window |
| #57 | 2026-11-15 | Statistics core: six-unit minimum and exact permutation tests (stacked on #55) |
| #58 | 2026-11-15 | Statistics validated by simulation (stacked on #57) |
| #59 | 2026-11-15 | Crash-safe stage 3; faster, parallel, timed and resumable stage 2 |
| #60 | 2026-11-15 | Console colours: warnings yellow, errors red |
| #61 | 2026-11-15 | Runs never stop silently: every stop is reported on the console |
| #62 | 2026-11-15 | Rank sensitivity covers alignment length, headline endpoints and CPRR thresholds (stacked on #58) |
| #63 | 2026-11-15 | More truth audits: flags, higher multimers, marker-database overlap (stacked on #62) |
| #64 | 2026-11-15 | Metric registry and the evaluation ladder (stacked on #63) |
| #65 | 2026-11-15 | B2: burden of unverified predicted sequence in the leaderboard and report |
| #66 | 2026-11-15 | B3: SV-PRR beside CPRR |
| #67 | 2026-11-15 | C1: dataset characteristics (truth-free vs truth-derived columns) |
| #68 | 2026-11-15 | C2: single best vs organism vs feature-conditioned recommender |
| #69 | 2026-11-15 | D1: numeric heatmap gains SV-PRR and burden columns |
| #70 | 2026-11-15 | D2-D7: radar, complexity, outcome matrix, recommendation evidence, map identity and resistance brackets, TP/FP encodings |
| #71 | 2026-11-15 | README: document the features merged in #61-#70 |
| #72 | 2026-11-15 | Window: show and reuse what is already installed (databases, data and study folders) |
| #73 | 2026-11-15 | Make main green; AMR context, real-binary check, provenance and tiers, integration audit, and the end-to-end review fixes |
| #74 | 2026-11-15 | Release v0.4.0 |
| #75 | 2026-11-15 | Three explicit evaluation tasks: classification, binning reconstruction, sequence reassembly |
| #76 | 2026-11-15 | Second external review: P0 and P1 fixes |
| #77 | 2026-11-15 | AMR placement by output type, reference independence, full statistics simulation |
| #78 | 2026-11-15 | Full interval-method simulation results and write-up |
| #80 | 2026-11-15 | Release v0.4.0: changelog and release notes |
| #81 | 2026-11-16 | fix(install): explain a DNS or network failure and add an offline --archive install |
| #82 | 2026-11-16 | fix(launcher): do not abort on conda activate scripts that read unset variables |
| #83 | 2026-11-16 | fix(ui): open the window in its own clean browser profile and explain the session-key page |
| #84 | 2026-11-16 | fix(install): an optional tool that cannot install no longer fails install-tools all |
| #85 | 2026-11-16 | Release v0.4.1 |
| #86 | 2026-11-16 | feat(ui): check for updates and one-click upgrade in the window |
| #87 | 2026-11-16 | feat(bins): repeat-aware PlasEval dissimilarity, checked against the original; FAQ updated |
| #88 | 2026-11-16 | Window: persistent animated toast while a benchmark is running |
| #89 | 2026-11-16 | Run sessions: runs survive disconnects; list, follow, resume and open every run |
| #90 | 2026-11-16 | Third review: strict task derivation, dominated-cohort interval fallback, documentation sync |
| #91 | 2026-11-16 | feat(bins): the PlasEval-paper cohort, binning error-profile charts and a comparison gate against the original program |
| #92 | 2026-11-16 | Window: fix random disconnects, make Retry work, make the icon always open a window |
| #93 | 2026-11-16 | Record the confirmed scoring decisions; a way to change them; lock |
| #94 | 2026-11-16 | feat: short-read QC gate, assembly selection policy, candidate multiplicity analysis and an external review log |
| #95 | 2026-11-16 | Contributed RefSeq/SRA candidate pool and a seeded, cluster-aware cohort importer |
| #96 | 2026-11-16 | Configurable leakage screen (cutoff policy, fixed date, date basis), settable in plasbench ui |
| #97 | 2026-11-16 | feat: ranking stability, assembler sensitivity, reference evidence audit, 215-question assessment and the implementation catalogue |
| #99 | 2026-11-16 | Your own isolates: template, folder scan, quick test, and a plain way out of every error |

## 10. Tests and how to run them

The suite lives in `test/` (script-style Python tests, shell stage tests with stand-in tools, and real-binary checks). Run all of it with `python -m plasbench test` or
`bash test/run_tests.sh`; run one with `python test/test_<name>.py`. It runs on every pull request in CI (the `test` job and a container build). Shell stage tests need
Linux (WSL on Windows) and minimap2.

| Kind | What it proves | Examples |
|---|---|---|
| Unit and adversarial scoring | Each metric against hand-computed values and degenerate predictions | `test_scoring.py`, `test_scoring_adversarial.py` |
| Stage tests | A stage produces the right tables from stand-in tools | `test_stage_dimensions.sh`, `test_short_read_qc_stage.sh`, `test_assembly_selection_stage.sh` |
| Cross-checks | Agreement with an independent implementation | `test_plaseval_crosscheck.py`, `test_plaseval_gate.py`, `test_plaseval_cohort.py`, `test_scoring_real_minimap2.py` |
| Wiring and drift | Every script, tool and output is connected; nothing is declared but not installed | `test_script_wiring.py`, `test_install_wiring.py`, `test_report_surfaces.py` |
| Documentation | Documents agree with the code and each other | `test_guide_docs.py`, `test_independent_review_ledger.py`, `test_external_review_log.py`, `test_reviewer_matrix.py`, `test_implementation_catalogue.py` |

A passing test is not scientific validation (section 1). The independent evidence is listed in [`EXTERNAL_REVIEW_LOG.md`](EXTERNAL_REVIEW_LOG.md).

## 11. What is not implemented

Stated plainly so no one has to find it by looking. Full detail and a status for every reviewer question: [`REVIEWER_ASSESSMENT_MATRIX.md`](REVIEWER_ASSESSMENT_MATRIX.md).

- **A real-data run of the whole tool set that is large enough to rank.** A 10-isolate run exists (`results_real_cohort1`, FAQ Q22); nothing about ranking or generalisation is demonstrated until a larger one is published. This is the largest open item.
- **Independent third-party re-run** and an **external validation cohort**.
- **Frozen, platform-specific thresholds** for QC, assembly eligibility, candidate relationships and the CPRR limits, set from pilot data.
- **Evidence beyond NCBI metadata** for most references, and plasmid-free, hard-structure and taxonomically broader isolates in the released cohorts.
- **Telling a novel plasmid from an incorrect reconstruction** (the one major gap in the 215-question assessment).
- **A seven-step tool validation ladder.** The registry has four states; output-validated, benchmark-validated and real-data-validated tools are not claimed.
- **A real multi-assembler comparison and a real-cohort ranking-stability result**; the modules exist and are tested on constructed cohorts.
- **A measured resource pilot** on the target hardware; the resource figures in the README are estimates.
- **A comparison with the figures printed in the PlasEval paper**, and the one isolate-tool pair the original program could not finish.
- **Resolving the publication candidate cohorts** (assembly accessions, truth independence, read pairing) and a **performance-drivers analysis** (a regression of per-plasmid recovery on plasmid size, repeat content, assembly fragmentation and database membership, as in the Teixeira analysis repository); both are specified, not built.
- **Out of scope by design:** plasmid clustering, communities, database search, relatedness, backbone/accessory analysis, phylogeny, and any diagnostic or epidemiological inference.

## 12. Keeping this document true

Sections 5 to 9 are generated from the repository and checked by `test/test_implementation_catalogue.py`: adding a module, a registered tool or an output without listing it here
fails the test. Sections 3 and 4 are written by hand; the test also checks that every `python/`, `test/`, `config/`, `docs/`, `scripts/` and `cohorts/` path they name exists. When you
add a capability: write its section in 3, regenerate the indexes with `python python/build_implementation_catalogue.py`, and add the change to the changelog.
