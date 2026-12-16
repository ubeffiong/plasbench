# Reconnaissance (Phase 1)

State of the audit's starting point, `main` at 7bcc209. Architecture summary: [AUDIT_REPORT.md](AUDIT_REPORT.md), section B; the module-by-module list is
[docs/IMPLEMENTATION_CATALOGUE.md](../../docs/IMPLEMENTATION_CATALOGUE.md). The command and test tables below are generated from the branch, not typed.

## Stages and data flow

| Stage | Script | Reads | Writes |
|---|---|---|---|
| 0 setup | `00_setup.sh` | settings, installed tools | folders, checks |
| 1 download | `01_download.sh` | sample sheet | reference, sequence report, reads, `download_status.tsv` |
| 2 truth | `02_truth.sh` | sequence report | `truth.tsv`, label schemes, truth features |
| 3 assembly | `03_assemble.sh` | reads | trimmed reads, `contigs.fasta`, graph |
| 4 tools | `04_run_tools.sh` | contigs, graph, reads, databases | `pred_<tool>.plasmid.fasta`, bins, `tool_status.tsv`, `tool_outcomes.tsv` |
| 5 scoring | `05_score.sh` | predictions, truth | `scores.tsv`, per-tool detail tables |
| 6 aggregation | `06_aggregate.sh` | scores, statuses, sheet | leaderboards, statistics, recommendations, `run_manifest.json`, report |
| 7 long reads | `07_long_read_reconstruct.sh` | long (and short) reads | long-read and hybrid predictions |
| 8 operational | `08_operational_reconstruct.sh` | one unlabelled sample, a recommendation | that sample's reconstruction |

## Commands (95 top-level)

| Command | Sub-commands | Options | Purpose |
|---|---|---|---|
| `hpc` | 3 | 0 | Cluster tools: doctor (what this node offers), prestage (login-node downloads), script (SLURM/PBS/SGE job scripts) |
| `results` |  | 5 | Print results as plain text (no browser): `results show`. |
| `logs` |  | 6 | Print the end of a run's console log (or --events); --follow keeps reading. |
| `tail` |  | 6 | Same as logs. |
| `ui` |  | 6 | Open the PlasBench window: set up, add tools, run benchmarks and read results without the command line. |
| `install-git` |  | 2 | Install Git (optional): Git for Windows with Git Bash on Windows, conda-forge git elsewhere. |
| `ui-state` |  | 1 | Say which PlasBench the window runs: version and folder of the running program, every installed copy, the PlasBench fold |
| `stop` |  | 8 | End every PlasBench window server of this user on this computer (safety net for stale windows and servers); runs keep go |
| `issue-report` |  | 7 | Print one ready-to-paste block for a GitHub issue: versions, computer, Docker, the study's run status and the last lines |
| `ask` |  | 5 | Ask the AI help a question about PlasBench; prints the answer, its sources and any proposed commands (it never runs them |
| `ai` | 2 | 0 | AI help housekeeping: show where you are signed in, or sign out (deletes the stored key). |
| `settings` |  | 5 | The Settings page without the window: list, get, set, unset and describe the settings of this computer (config/local.env |
| `setup` |  | 5 | The window's setup checklist (Python, bash, conda, tools, databases, NCBI, disk) with the fix for each; --fix --yes inst |
| `doctor` |  | 5 | Alias of setup. |
| `databases` |  | 2 | The managed tool databases (MOB-suite, Platon, geNomad, PLASMe, Plassembler, PLSDB, Bakta, PlaScope, AMRFinder): where t |
| `study` |  | 11 | Manage studies without the window: list, show, path, create, rename, clone, archive, restore, delete, delete-data, expor |
| `workspace` |  | 2 | Where studies are kept: show, check a folder, set it. |
| `runs` |  | 2 | The Runs page without the window: list, show, add, forget, delete run result folders. |
| `cohorts` |  | 1 | The bundled cohorts: list (rows, kind, lock) or info NAME (species, verification lock, selection). |
| `computer` |  | 1 | This computer as PlasBench sees it: CPU, memory and limits (WSL, container, cgroup), drives and free space. |
| `explain` |  | 6 | Why did it fail, offline and without a model: exit code, a log, text or a study's logs, with evidence and safe next comm |
| `troubleshoot` |  | 6 | Search the troubleshooting table (symptom, how to diagnose, how to fix); no argument lists every entry. |
| `desktop-icon` |  | 2 | Put a PlasBench icon on the desktop and in the applications/Start menu; clicking it starts PlasBench. |
| `picker-check` |  | 3 | Check step by step why Browse does or does not open this computer's own folder window (WSL, Windows, macOS, Linux, Docke |
| `runtime` |  | 3 | Choose where PlasBench's tools run, conda or Docker: status, use, check, doctor, pull, build. |
| `demo` |  | 2 | Run the offline synthetic scoring and report demo. |
| `open-report` |  | 2 | Open a completed HTML report in the default browser. |
| `report-pdf` |  | 3 | Export a completed HTML report to a PDF with headless Edge or Chrome. |
| `regenerate-visuals` |  | 10 | Rebuild the per-sample files the report's figures need (alignments, truth tables, read QC) in an old or published result |
| `check-results` |  | 4 | Say which report sections a finished results folder can draw, and which missing files stop the rest. |
| `status` |  | 6 | Show what a run is doing now: stage, isolate and step, for how long, CPU and memory, progress so far, and plain hints wh |
| `diagnose` |  | 6 | Like status, plus the busiest processes of the run: use it when a run seems stuck. |
| `profile-run` |  | 5 | Where did the time of a run go: a per-stage, per-step and per-isolate table, the time the computer was asleep, and the f |
| `test` |  | 0 | Run the complete offline regression suite. |
| `net` |  | 2 | Check which online services this computer can reach (NCBI, ENA, GitHub, conda, ...) and what to do when one is not. |
| `net-bench` |  | 6 | Measure how fast ENA delivers to this computer with 1, 4, 8 and 16 connections (small time-boxed ranges, nothing saved)  |
| `upgrade` |  | 6 | Download the latest release and reuse this install's shared reads and databases. |
| `check` |  | 1 | Check configured runtime dependencies (tools and databases); offers to install what's missing. |
| `init-local` |  | 13 | Set up one of your own isolates: file layout, truth-table template, sheet row. |
| `scan-isolates` |  | 7 | Point at ONE folder: find each isolate's paired reads and complete reference in it (changes nothing unless --write-sheet |
| `intake` |  | 0 | Your own isolates: write a sheet template, find isolates in a folder, place them, and quick-test that PlasBench can use  |
| `validate-cohort` |  | 8 | Validate a cohort schema or verify its NCBI-linked pairs. |
| `panels` | 4 | 0 | List, validate, or lock versioned public benchmark-panel releases. |
| `submission` | 11 | 0 | Create, validate, package or submit an external benchmark result bundle. |
| `benchmark` |  | 0 | External benchmark program: protocol decisions, baselines, holdout exposure audit, metric cards, release gate and rehear |
| `metric-audit` |  | 1 | Show the independent review state of binning metric definitions. |
| `validate-orthogonal-evidence` |  | 2 | Validate optional laboratory or independent-technology evidence without changing computational scores. |
| `analysis` |  | 1 | Run one standalone analysis script on a completed run (see 'plasbench analysis --list'). |
| `derive-amr-truth` |  | 3 | Draft AMR truth from reference annotation (never writes truth_amr.tsv). |
| `amr-truth` | 4 | 0 | Curate AMR truth for a reference genome and manage the AMR truth store (docs/AMR_CURATION.md). |
| `promote-amr-truth` |  | 7 | Promote a reviewed AMR truth draft to truth_amr.tsv (a deliberate human step). |
| `audit-truth-labels` |  | 2 | Screen PLASMID/CHROMOSOME truth labels against replicon/MOB evidence (advisory). |
| `curate-cohort` |  | 5 | Strictly screen candidate assembly/SRA pairs and write accepted/rejected tables. |
| `build-ledger` |  | 2 | Regenerate the cross-cohort accession ledger from cohorts/*.lock.json. |
| `prepare-contribution` |  | 8 | Validate a new-isolate contribution and stage it on a local git branch for manual PR (schema, NCBI-linked evidence, cros |
| `cohort-summary` |  | 3 | Show what a cohort or sample sheet holds for choosing isolates: oldest and latest of every date field, missing counts, t |
| `enrich-sheet` |  | 5 | Add collection date, release dates, country, host and source to a sample sheet from NCBI (online; never changes the inpu |
| `discover-cohort` |  | 7 | Discover strict assembly/paired-Illumina candidate pairs from NCBI. |
| `collect-truth-provenance` |  | 4 | Record each truth assembly's construction (long-read-first/short-read-first) and polishing reads from NCBI evidence. |
| `discover-design-cohort` |  | 9 | Find long-read-first, one-per-BioProject NCBI isolates until each species reaches a cluster target. |
| `review-candidates` |  | 4 | Create an additive, non-release balanced shortlist from NCBI candidates. |
| `import-contributed-cohort` |  | 14 | Select a seeded, cluster-aware candidate cohort from the contributed RefSeq/SRA pool (unverified until validate-cohort - |
| `selection-report` |  | 8 | Write cohorts/<name>.selection.json: how a cohort was selected (shown as the Selection report pop-up in the window). |
| `compare-published` |  | 5 | Put PlasBench's results on a publication's isolates beside the publication's own outcomes (tables, JSON and an optional  |
| `build-publication-cohorts` |  | 3 | Build the publication cohorts (pub-*.tsv and publication-v1.tsv) from the candidate ledgers, public-v4 and NCBI resoluti |
| `resolve-contributed-cohort` |  | 7 | Verify importer candidates at NCBI, run the pre-download read-QC check, and choose the final per-species rows. |
| `install-conda` |  | 2 | Check for conda/mamba/micromamba; offer to install Miniforge if none is found. |
| `update-tools` |  | 5 | See installed tool versions and update tools, with or without a new PlasBench release (conda environments). |
| `install-tools` |  | 7 | Install, inspect, or verify registered bioinformatics tool profiles. |
| `support-tools` |  | 0 | List the support tools, companions and databases PlasBench uses besides the scored tools (MultiQC, fastp, SPAdes, abrica |
| `tools` | 7 | 0 | Add your own plasmid tool (one or several tasks; from conda, pip, an https URL or a folder on this computer): create, va |
| `candidate-dataset` |  | 5 | Build an auditable, label-safe candidate-quality dataset from a completed run. |
| `import-external-benchmark` |  | 6 | Archive source-labelled external benchmark evidence without altering native ranks. |
| `docs` |  | 1 | Print the comprehensive user guide or a topic. |
| `concept-note` |  | 0 | Print the non-technical researcher and donor concept note. |
| `metagenomics` | 25 | 0 | The separate metagenomic track: sheets, truth, scoring, report (experimental). |
| `audit-meta-cohort` |  | 3 | Audit a community manifest for regime coverage and duplicate-reference leakage. |
| `design-meta-synthetic` |  | 7 | Write a deterministic, provenance-pinned synthetic-community design; it does not fabricate reads. |
| `validate-meta-intake` |  | 1 | Validate an external metagenomic tool/dataset intake decision before implementation. |
| `materialize-meta-bmock12` |  | 3 | Download, checksum-verify, and convert BMock12's real physical-community gold standard. |
| `normalize-meta-classifier` |  | 4 | Normalize PPR-Meta, PlasmidHunter or geNomad output for the meta track. |
| `import-mobilome-evidence` |  | 4 | Import MAP-compatible GFF3 as non-scoring metagenomic evidence. |
| `report` |  | 71 | Regenerate the leaderboard and HTML report from scores. |
| `select-candidates` |  | 8 | Create conservative recommendations and copy existing selected candidates. |
| `select-unknown` |  | 7 | Choose an evidence-gated benchmark method for an unlabelled operational sample. |
| `reconstruct` |  | 12 | Reconstruct plasmids for ONE new operational sample using only the selected method, not every benchmarked tool. |
| `depth-ladder` |  | 5 | Create deterministic local-input depth-ladder cohorts using seqtk. |
| `depth-report` |  | 4 | Summarize a completed depth-ladder benchmark and create an SVG plot. |
| `read-quality-ladder` |  | 4 | Create deterministic local-input read-quality-ladder cohorts using filtlong. |
| `read-quality-report` |  | 4 | Summarize a completed read-quality-ladder benchmark and create an SVG plot. |
| `disk-usage` |  | 5 | Show what a study's folders hold and how much `plasbench clean` could free (read-only). |
| `clean` |  | 13 | Delete files you will not need again (reads, intermediates, leftovers, old logs) for finished isolates |
| `run` |  | 86 | Run the full benchmark or selected stages. |
| `batches` | 3 | 0 | Batched runs: plan, status and consolidate (docs/BATCHES.md). |
| `commands` |  | 4 | The command dictionary: every command with examples, options, exit codes and what to do when it fails. |

## Tests

655 registered in `test/run_tests.sh` and `test/shard_weights.tsv` (546 `.py`, 109 `.sh`). Real-binary checks are separate (`test/real_tools/`).

## Changes since v0.6.3

114 commits, 31,016 lines added. Lines added by top folder: docs 13,334, analysis 11,253, python 2,178, test 1,685, cohorts 998, tools.d 672, .github 306, config 272.

New modules (13): `build_capabilities.py`, `cost_accuracy.py`, `evidence_coverage.py`, `hidden_reference_validation.py`, `plasmid_diagnosis.py`, `record_host.py`, `reference_free_evidence.py`, `report_reads_only.py`, `report_which_tool.py`, `scored_tool_status.py`, `simulate_stress.py`, `stress_thresholds.py`, `tool_evidence_use.py`.
