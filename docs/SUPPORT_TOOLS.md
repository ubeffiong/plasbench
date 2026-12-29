# Support tools, companions and databases

PlasBench scores plasmid-reconstruction tools (MOB-recon, Platon, geNomad and the others in `config/tool_installers.tsv`). Around them it relies on other
programs and data that it does **not** score. They used to be invisible: they were absent from the tool lists and the setup checklist. This page names every
one of them, says what it is for, when it is needed, how to install and verify it, and what happens without it.

The single source of truth is `config/support_tools.tsv`; the tables below are generated from it (`python3 python/build_support_tools_doc.py --write`) and a
test fails when they disagree. `python/support_tools.py` reads it and checks this computer.

## The four groups

- **Scored tools** are the reconstruction tools under test. They are listed by `plasbench install-tools list`, have a capability row and appear in the leaderboard.
- **Support tools** are programs a stage needs to do its work: NCBI Datasets and the SRA Toolkit (download), fastp and SPAdes (trim and assemble), minimap2 (scoring
  alignments), Mash and samtools (helpers), abricate, AMRFinderPlus, ISEScan and barrnap (reference annotation). Some are required, some optional. None is scored.
- **Companions** are optional extras that add to the report without changing a score: MultiQC, QUAST and a browser for PDF export.
  MultiQC is **not** how PlasBench measures read quality. The built-in QC panel is PlasBench's own (fastp plus `python/short_read_qc.py`), applies PlasBench's
  thresholds and works offline in one file. MultiQC only draws the same fastp (and QUAST) files the community-standard way, as a separate file the report links to.
  A missing MultiQC never fails a run (`MULTIQC_REPORT=auto|on|off`, default `auto`: built when installed).
- **Databases** are reference data some tools read: MOB-suite, Platon, geNomad, PLASMe, Plassembler, Bakta, AMRFinderPlus, abricate, PLSDB and the PlasBench plasmid
  reference set.

## See what you have

```bash
plasbench support-tools status              # every tool: state here, version, how to install
plasbench support-tools status --missing    # only what is missing or broken
plasbench support-tools needs               # only what your current settings use
plasbench support-tools needs --profile fast --json
plasbench support-tools show multiqc        # full record: purpose, setting, install, what happens without it
plasbench support-tools list --kind report-companion
plasbench check                             # the setup check also mentions optional companions your settings use
```

States: `ok`, `missing`, `broken` (found but does not run), `unchecked` (a database that is checked with its own tool; add `--deep`) and `container` (the runtime is
Docker, so the tool lives in the container, which is not inspected from outside). Nothing is installed, downloaded or run beyond each tool's version query, and
no network is used. `--json` gives the same data for scripts and the window (schema `plasbench.support_tools/1`).

Install what has an automatic installer with `plasbench install-tools NAME` (the profile in the Install column); `plasbench install-tools list` shows them after the
scored tools. Where there is no installer the Install column gives the exact manual steps; PlasBench does not invent one.

Each run also records the support tools it used or lacked in `run_manifest.json` (`support_tools`) and in the report's Run metadata, with a line
"MultiQC companion: built / not installed / off".

## Summary table

<!-- support-tools:table:start -->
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
| MOB-suite database (`db_mobsuite`) | Reference data MOB-recon and MOB-typer classify against. | database | needed for some runs | 2, 4 | `plasbench check --yes` |
| Platon database (`db_platon`) | Reference data for the Platon classifier. | database | needed for some runs | 4 | `plasbench check --yes` |
| geNomad database (`db_genomad`) | Reference markers for geNomad. | database | optional | 4 | `bash env/download_genomad_db.sh --yes` |
| PLASMe database (`db_plasme`) | Reference data for PLASMe. | database | optional | 4 | `bash env/download_plasme_db.sh --yes` |
| Plassembler database (PLSDB) (`db_plassembler`) | Plasmid reference database used by Plassembler and Hybracter. | database | optional | 4, 7 | `bash env/download_plassembler_db.sh --yes` |
| Bakta database (`db_bakta`) | Reference database for Bakta (light version by default). | database | optional | 5 | `bash env/download_bakta_db.sh --yes` |
| AMRFinderPlus database (`db_amrfinder`) | AMR gene reference for AMRFinderPlus. | database | optional | 2 | `amrfinder -u` |
| abricate databases (ncbi, plasmidfinder) (`db_abricate`) | Gene and replicon databases abricate searches. | database | optional | 2 | `abricate --setupdb` |
| PLSDB (plasmid database) (`db_plsdb`) | Known-plasmid database used to call each truth plasmid known or novel, and by plsmd. | database | optional | 6 | `bash env/download_plsdb.sh --yes` |
| Plasmid reference set (Mash sketch) (`db_plasmid_reference`) | PlasBench-curated set of NCBI plasmids: used by the reference baseline and as truth-label evidence. | database | optional | 2, 4 | `python3 python/build_plasmid_reference_set.py (see docs/USER_GUIDE.md)` |
| Flye, Medaka, bwa, Polypolish and pypolca (`long_first_truth`) | Build a truth reference long-read-first (python/long_first_truth.py): Flye assembles, Medaka corrects ONT assemblies, Polypolish and pypolca correc... | assembly | optional | 2 | `plasbench install-tools truth-route (bwa, Polypolish 0.6 or later, pypolca), plasbench install-tools long-read (Flye) and, for ONT, plasbench install-tools trycycler (Medaka). Set HYBRID_TRUTH_PLATFORM (ont or hifi) and, for ONT, HYBRID_TRUTH_MEDAKA_MODEL.` |
<!-- support-tools:table:end -->

## Each tool

<!-- support-tools:tools:start -->
### Data download

**NCBI Datasets CLI** (`ncbi_datasets`, required; stage 1, 2). Downloads each isolate's finished reference assembly and its sequence report (which says which replicons are plasmids) from NCBI. Needed: every run; default: always used for NCBI cohorts. Output: data/<isolate>/ reference FASTA and sequence_report.jsonl; the truth table (results/truth/). Install: `plasbench install-tools core` (conda). Verify: `datasets --version`. Without it: Stage 1 stops with 'required command datasets not found' for any isolate that has to be fetched from NCBI. Your own local files do not need it. Troubleshooting: Part of the core profile. If `datasets` is missing after install, activate the environment (conda activate plasbench).

**SRA Toolkit (prefetch, fasterq-dump)** (`sra_tools`, needed for some runs; stage 1). Fetches Illumina (and long) reads from the NCBI Sequence Read Archive and converts them to FASTQ. The default route is ENA over HTTPS; the SRA Toolkit is the fallback, or the only route with READ_SOURCE=sra. Needed: when `READ_SOURCE=sra` or `READ_SOURCE=auto` (used when present for the `~` conditions); default: fallback when ENA fails (READ_SOURCE=auto). Output: data/<isolate>/ read FASTQ files; logs/<isolate>.prefetch.log. Install: `plasbench install-tools core` (conda). Verify: `prefetch --version`. Without it: With READ_SOURCE=auto the SRA route is skipped and ENA alone is tried; with READ_SOURCE=sra stage 1 stops for that isolate. Runs on local reads never need it. Troubleshooting: If prefetch keeps failing, PlasBench remembers it for 24 hours (~/.plasbench/prefetch_history.json) and goes to ENA first; set PREFETCH_FAIL_LIMIT=0 to try it anyway.

**Entrez Direct (esearch, efetch)** (`entrez_direct`, optional; stage 1). NCBI's command-line metadata queries. PlasBench's own code talks to the NCBI E-utilities over HTTPS directly, so no stage runs these programs; they are in the environment for your own metadata queries. Needed: only when you use the feature that calls it; default: declared in env/environment.yml; no stage calls it. Output: Nothing: not invoked by PlasBench. Install: `plasbench install-tools entrez-direct` (conda package). Verify: `esearch -version`. Without it: Nothing changes: no PlasBench stage uses it. Troubleshooting: Listed so that an installed copy is not mistaken for a requirement.

**aria2** (`aria2c`, optional; stage 1). Optional multi-connection downloader for the ENA read files. PlasBench's built-in resumable downloader is used unless you switch this on. Needed: when `ENA_USE_ARIA2=1`; default: off (ENA_USE_ARIA2=0). Output: The same read files as the built-in downloader. Install: `plasbench install-tools aria2` (conda package). Verify: `aria2c --version`. Without it: The built-in downloader is used (ENA_USE_ARIA2 is ignored). Troubleshooting: Only worth it on a fast link where the built-in downloader is the bottleneck.

**unzip** (`unzip`, required; stage 0, 1). Unpacks the zip archive that NCBI Datasets returns for each reference assembly. Needed: every run; default: always used for NCBI cohorts. Output: Unpacked reference files under data/<isolate>/. Install: `plasbench install-tools core` (conda). Verify: `unzip -v`. Without it: `plasbench check` reports it missing and stage 1 cannot unpack NCBI downloads. Troubleshooting: On Debian or Ubuntu `sudo apt install unzip` also works.

**pigz** (`pigz`, optional; stage 1, 3). Parallel gzip: makes compressing and decompressing read files faster on many cores. Needed: used whenever it is present; default: used when present. Output: The same files, produced faster. Install: `plasbench install-tools pigz` (conda package). Verify: `pigz --version`. Without it: PlasBench falls back to plain gzip; only slower.

### Read quality control

**fastp** (`fastp`, required; stage 3, 6). Trims adapters and poor-quality ends from the Illumina reads before assembly and writes the per-sample QC numbers (fastp.json) that PlasBench's own read-QC panel and MultiQC read. Needed: every run; default: always used. Output: Trimmed reads; data/<isolate>/fastp.json and fastp.html; results/short_read_qc.tsv and the report's QC panel. Install: `plasbench install-tools core` (conda). Verify: `fastp --version`. Without it: Stage 3 stops ('required command fastp not found').

### Assembly

**SPAdes** (`spades`, required; stage 3). Assembles the trimmed reads into the contigs that every reconstruction tool then works on. Also provides plasmidSPAdes, a scored tool. Needed: when `ASSEMBLER=spades`; default: default assembler. Output: results/<isolate>/assembly (contigs.fasta, assembly_graph.gfa); logs/<isolate>.spades.log. Install: `plasbench install-tools assembly` (conda). Verify: `spades.py --version`. Without it: Stage 3 stops for each isolate (with ASSEMBLER=spades). Troubleshooting: SPAdes memory grows with read depth; see the README section on what the machine needs.

**Unicycler** (`unicycler`, optional; stage 3). Alternative assembler that gives cleaner assembly graphs. Needed with ASSEMBLER=unicycler, and gplas2 requires it because SPAdes contig ids never match its graph segment ids. Needed: when `ASSEMBLER=unicycler`; default: off (ASSEMBLER=spades). Output: The same assembly files as SPAdes. Install: `plasbench install-tools assembly` (conda). Verify: `unicycler --version`. Without it: With ASSEMBLER=unicycler stage 3 stops; otherwise nothing changes.

**Flye, Medaka, bwa, Polypolish and pypolca** (`long_first_truth`, optional; stage 2). Build a truth reference long-read-first (python/long_first_truth.py): Flye assembles, Medaka corrects ONT assemblies, Polypolish and pypolca correct with short reads. Needed: when `HYBRID_TRUTH_ROUTE=flye-polish`; default: off (the default route is Unicycler). Output: reference.fna, truth.tsv and truth_provenance.json of the sample (route, platform, polishers and versions recorded). Install: `plasbench install-tools truth-route (bwa, Polypolish 0.6 or later, pypolca), plasbench install-tools long-read (Flye) and, for ONT, plasbench install-tools trycycler (Medaka). Set HYBRID_TRUTH_PLATFORM (ont or hifi) and, for ONT, HYBRID_TRUTH_MEDAKA_MODEL.` (isolated conda). Pinned: polypolish>=0.6, pypolca, bwa, flye; medaka from the trycycler profile. Verify: `polypolish --version`. Without it: The build stops with the name of the missing tool; no truth is written. Troubleshooting: Medaka needs the model of the basecaller and flow cell and is never defaulted. HiFi reads are not run through Medaka. A reference polished with the benchmark's short reads is recorded as partially independent.

### Scoring helpers

**minimap2** (`minimap2`, required; stage 2, 3, 5, 6). Aligns each predicted plasmid back to the finished reference; those alignments are what the scores (precision, recall, F1) are computed from. Needed: every run; default: always used. Output: results/<isolate>/*.paf alignments and every score table. Install: `plasbench install-tools core` (conda). Verify: `minimap2 --version`. Without it: Stage 5 (scoring) stops ('required command minimap2 not found').

**Mash** (`mash`, optional; stage 2, 3, 6). Fast k-mer distances: groups near-identical isolates into clonal groups (so they are not counted as independent), matches truth plasmids to the plasmid reference set, and supports difficulty features. Needed: used whenever it is present; default: used when present. Output: Clonal groups (results/clonal_groups.tsv) and the truth-evidence labels. Install: `plasbench install-tools utilities` (conda). Verify: `mash --version`. Without it: Clonal groups fall back to BioProject/study only, which can change the headline's independence clusters; truth evidence from the reference set is skipped. `plasbench check` says so. Troubleshooting: Also installed with the main environment (env/environment.yml).

**samtools** (`samtools`, optional; stage 2, 3). Read-depth calculations behind the isolate difficulty features and the read-depth anomaly scan of the truth plasmids. Needed: when `RUN_DIFFICULTY_FEATURES=1` or `RUN_TRUTH_DEPTH_ANOMALIES=1`; default: off (both features are off by default). Output: The difficulty-feature and depth-anomaly tables (descriptive; they never change a score). Install: `plasbench install-tools utilities` (conda). Verify: `samtools --version`. Without it: That feature's fields are left empty, never guessed.

**seqtk** (`seqtk`, optional; stage 3). Subsamples reads: builds the depth-ladder cohorts (plasbench depth-ladder) and supports the read-depth difficulty feature. Needed: only when you use the feature that calls it; default: used by depth-ladder commands and difficulty features. Output: Subsampled read files and depth-ladder cohorts. Install: `plasbench install-tools core` (conda). Verify: `seqtk`. Without it: `plasbench depth-ladder` stops; difficulty features omit the field. Troubleshooting: seqtk prints its usage and exits non-zero with no arguments; that still counts as working.

**Filtlong** (`filtlong`, optional; stage 1). Filters long reads by quality and length for the read-quality ladder (plasbench read-quality-ladder) and read-quality measurements. Needed: only when you use the feature that calls it; default: used by read-quality-ladder commands. Output: Filtered long-read sets and read-quality-ladder cohorts. Install: `plasbench install-tools long-read` (conda). Verify: `filtlong --version`. Without it: `plasbench read-quality-ladder` stops.

**GFA dead-end counter (deadends)** (`deadends`, optional; stage 3). Counts dead ends in the assembly graph, one of the isolate difficulty features. Needed: when `RUN_DIFFICULTY_FEATURES=1`; default: off. Output: The dead-end field of the difficulty-feature table. Install: `Download a release binary from https://github.com/rrwick/GFA-dead-end-counter, make it executable and put it on PATH (see INSTALL.md).` (manual). Verify: `deadends --help`. Without it: That one difficulty field is left empty; `plasbench check` marks it optional. Troubleshooting: No bioconda package exists, so PlasBench cannot install it.

### Annotation

**BLAST+ (blastn)** (`blast`, optional; stage 2). Annotates insertion sequences by aligning the reference with a curated ISFinder FASTA (annotate_reference.py --isfinder) and supports plasmid-novelty comparisons. Needed: only when you use the feature that calls it; default: used only with a curated ISFinder FASTA. Output: insertion_sequence features in the reference annotation. Install: `plasbench install-tools reference-annotation` (bundled). Verify: `blastn -version`. Without it: The ISFinder step is recorded as not evaluated ('blastn is not installed'). Troubleshooting: BLAST+ arrives as a dependency of abricate, so the reference-annotation profile provides it.

**abricate** (`abricate`, optional; stage 2). Finds antimicrobial-resistance genes and plasmid replicons on the reference by BLAST against its own bundled databases (ncbi, plasmidfinder). Also what the replicon baseline needs. Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_ABRICATE=1` or `RUN_BASELINE_REPLICON=1`; default: on (reference annotation). Output: results/annotation/ (replicon and AMR features); the report's replicon-recovery and AMR sections. Install: `plasbench install-tools reference-annotation` (conda). Verify: `abricate --version`. Without it: Its feature class is recorded as not evaluated, never as 'none found'. `plasbench check` lists it as optional. Troubleshooting: If it is installed but lists no databases run `abricate --setupdb`.

**AMRFinderPlus** (`amrfinder`, optional; stage 2). NCBI's curated AMR-gene finder, run once on each reference. Needs its own database, fetched once (about 100 MB). Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_AMRFINDER=1`; default: on (reference annotation). Output: AMR features in results/annotation/ and the report's AMR sections. Install: `plasbench install-tools reference-annotation` (conda). Verify: `amrfinder --version`. Without it: AMR genes are recorded as not evaluated. Troubleshooting: Run `amrfinder -u` (internet, once) if it says the database is missing; `plasbench check --yes` does it.

**ISEScan** (`isescan`, optional; stage 2). Finds insertion sequences on the reference plasmids (minutes per genome). By default only replicons the truth labels PLASMID are searched. Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_ISESCAN=1`; default: off (opt-in; the slowest caller). Output: Insertion-sequence features in results/annotation/ and the report. Install: `plasbench install-tools reference-annotation` (conda). Verify: `isescan.py --version`. Without it: Insertion sequences are recorded as not evaluated. Troubleshooting: fastcluster must stay below 1.3 beside NumPy 1.x; the reference-annotation profile pins it. Opt-in: set ANNOTATE_WITH_ISESCAN=1 (or RUN_PROFILE=thorough) to run it.

**IntegronFinder** (`integron_finder`, optional; stage 2). Finds integrons and their gene cassettes on the reference (minutes per genome). Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_INTEGRONFINDER=1`; default: off (opt-in). Output: truth_mobile_elements.tsv next to truth_features.tsv; the mobile element tables of is-context. Install: `Install it in its own conda environment: conda create -n pb-integron -c conda-forge -c bioconda integron_finder. Then set INTEGRON_FINDER to that environment's bin/integron_finder and ANNOTATE_WITH_INTEGRONFINDER=1.` (manual). Verify: `integron_finder --version`. Without it: Integrons are recorded as not evaluated; no mobile element truth is written for them. Troubleshooting: GPL-3. A separate environment keeps its HMMER, Infernal and Prodigal pins away from PlasBench's. Predictions are labelled not curated.

**MacSyFinder (CONJScan)** (`macsyfinder`, optional; stage 2). Finds conjugation modules, so ICEs and IMEs, on the chromosome (minutes per genome). Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_CONJSCAN=1`; default: off (opt-in). Output: Mobile elements marked as ICE (a T4SS and a relaxase within 30 kb) or IME (a relaxase alone), conjugation module span only. Install: `Install it in its own conda environment: conda create -n pb-integron -c conda-forge -c bioconda macsyfinder prodigal hmmer; then macsydata install --user CONJScan. Set MACSYFINDER to that environment's bin/macsyfinder and ANNOTATE_WITH_CONJSCAN=1.` (manual). Verify: `macsyfinder --version`. Without it: ICEs and IMEs are recorded as not evaluated; no mobile element truth is written for them. Troubleshooting: GPL-3. CONJScan models are applied to chromosome sequences only. Spans are the conjugation module, not the att-site boundaries. Predictions are labelled not curated.

**MobileElementFinder** (`mefinder`, optional; stage 2). Finds composite and unit transposons on the reference (about a minute per genome). Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_MEFINDER=1`; default: off (opt-in). Output: truth_mobile_elements.tsv next to truth_features.tsv; the mobile element tables of is-context. Install: `pip install MobileElementFinder in its own environment (it needs BLAST+). Then set MEFINDER to its bin/mefinder and ANNOTATE_WITH_MEFINDER=1.` (manual). Verify: `mefinder --version`. Without it: Composite and unit transposons are recorded as not evaluated. Troubleshooting: GPL-3, so PlasBench installs none of it. It fails on some sequence names, so it is given plain ids and the names are put back.

**barrnap** (`barrnap`, optional; stage 2). Finds rRNA genes; they are chromosomal evidence used to check the plasmid/chromosome labels of the truth. Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_BARRNAP=1` or `RUN_TRUTH_LABEL_EVIDENCE=1`; default: on (reference annotation). Output: rRNA features used by the truth-label evidence audit. Install: `plasbench install-tools utilities` (conda). Verify: `barrnap --version`. Without it: rRNA evidence is recorded as not evaluated.

**MOB-typer** (`mob_typer`, optional; stage 2). Replicon and relaxase typing of the reference plasmids. Part of the MOB-suite package, which also provides the scored tool MOB-recon. Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_MOB_TYPER=1`; default: on (reference annotation). Output: Replicon and relaxase features in results/annotation/. Install: `plasbench install-tools reference-annotation` (conda). Verify: `mob_typer --version`. Without it: Replicon typing by MOB-suite is recorded as not evaluated. Troubleshooting: Needs the MOB-suite database (see the MOB-suite database row).

**Bakta** (`bakta`, optional; stage 5). Annotates the genes of predicted plasmids so their protein content can be compared. Optional and descriptive. Needed: when `RUN_PROTEIN_ANNOTATION=1&PROTEIN_ANNOTATION_ENGINE=bakta`; default: off (RUN_PROTEIN_ANNOTATION=0). Output: Protein annotation tables next to the scores. Install: `plasbench install-tools annotation` (conda). Verify: `bakta --version`. Without it: With RUN_PROTEIN_ANNOTATION=1 `plasbench check` offers to install it; otherwise nothing changes. Troubleshooting: Needs the Bakta database (env/download_bakta_db.sh; `plasbench check --yes` offers it).

**Prokka** (`prokka`, optional; stage 5). Alternative gene annotator (PROTEIN_ANNOTATION_ENGINE=prokka) for the protein-content comparison. Needed: when `RUN_PROTEIN_ANNOTATION=1&PROTEIN_ANNOTATION_ENGINE=prokka`; default: off (alternative to Bakta). Output: Protein annotation tables next to the scores. Install: `plasbench install-tools annotation-prokka` (conda). Verify: `prokka --version`. Without it: Same as Bakta: only matters when you chose this engine.

### Report companions

**MultiQC** (`multiqc`, optional; stage 6). Optional companion that draws the community-standard MultiQC report from the same fastp (and QUAST) files. It is not a scored tool and PlasBench's built-in QC panel does not need it: the panel is PlasBench's own and applies PlasBench's thresholds; MultiQC only describes. Needed: when `MULTIQC_REPORT=on` or `MULTIQC_REPORT=auto` (used when present for the `~` conditions); default: auto: built when installed. Output: results/multiqc/multiqc_report.html (linked from the report's QC panel, never embedded) and results/multiqc/multiqc_run.json. Install: `plasbench install-tools multiqc` (isolated conda). Pinned: multiqc 1.25.2 (python 3.11). Verify: `multiqc --version`. Without it: Nothing fails: stage 6 records a warning and the report's QC panel says no MultiQC report is available. With MULTIQC_REPORT=on `plasbench check` offers to install it. Troubleshooting: Own conda environment (plasbench-multiqc) so its plotting libraries never touch the main one. MULTIQC_REPORT=off never runs it; MULTIQC_TIMEOUT_SECONDS (600) bounds the run.

**QUAST** (`quast`, optional; stage 5). Supplementary assembly-quality diagnostics: compares each prediction with the reference with QUAST. Shown in the report's QUAST diagnostics section; it never changes a score. Its output is also fed to MultiQC. Needed: when `RUN_QUAST_DIAGNOSTICS=1`; default: off (RUN_QUAST_DIAGNOSTICS=0). Output: results/quast_diagnostics.tsv and the report's QUAST diagnostics section. Install: `plasbench install-tools quast` (conda). Verify: `quast.py --version`. Without it: With RUN_QUAST_DIAGNOSTICS=1 `plasbench check` warns and the section is empty. Troubleshooting: Three QUAST runs per sample and tool; expect extra minutes.

**Edge or Chrome (PDF export)** (`browser_pdf`, optional; stage 6). Prints the finished HTML report to PDF with a headless browser (plasbench report-pdf). Needed: only when you use the feature that calls it; default: used only by plasbench report-pdf. Output: A PDF copy of the report. Install: `Install Microsoft Edge or Google Chrome (or set PLASBENCH_BROWSER to a Chromium-based browser).` (manual). Verify: `chromium --version`. Without it: `plasbench report-pdf` says no browser was found; the HTML report itself is unaffected. Troubleshooting: Edge ships with Windows. Detection also looks at the usual Windows, macOS and Linux install folders.

### Read simulation

**InSilicoSeq (iss)** (`insilicoseq`, optional; stage 1). Simulates Illumina reads for synthetic benchmarks. Needed: only when you use the feature that calls it; default: used only by read simulation. Output: Simulated read files and simulation_provenance.json. Install: `plasbench install-tools simulate` (conda). Verify: `iss --version`. Without it: Read simulation stops.

**Badread** (`badread`, optional; stage 1). Simulates long reads for synthetic benchmarks. Needed: only when you use the feature that calls it; default: used only by read simulation. Output: Simulated long-read files. Install: `plasbench install-tools simulate` (conda). Verify: `badread --version`. Without it: Long-read simulation stops.

### Runtimes

**Python 3** (`python3`, required; stage 0, 1, 2, 3, 4, 5, 6). Runs PlasBench itself and all scoring and report code (standard library only, Python 3.9 or newer). Needed: every run; default: always used. Output: Everything. Install: `bash env/setup_conda.sh` (guided). Verify: `python3 --version`. Without it: Nothing runs. Troubleshooting: The scoring scripts use only the standard library, so they also run outside the conda environment.

**git** (`git`, optional; stage 0). Records the code revision in run provenance, installs pinned source tools (gplas2, PLASMe, plASgraph2 and others) and powers plasbench update. Needed: only when you use the feature that calls it; default: used for updates, source installs and run provenance. Output: The code revision in run_manifest.json. Install: `Windows: winget install Git.Git. macOS: xcode-select --install. Linux: sudo apt install git.` (manual). Verify: `git --version`. Without it: Provenance says the revision is unknown; source-built tools and plasbench update cannot run.

**Docker (container engine)** (`docker`, optional; stage 0, 4). Optional. Runs PlasBench in a container, and is the engine that mobilome-map and plsmd need. Needed: when `PLASBENCH_RUNTIME=docker`; default: off (PLASBENCH_RUNTIME=conda). Output: The run happens in a container; run_manifest.json records the image. Install: `plasbench install-tools docker` (guided). Verify: `docker --version`. Without it: With PLASBENCH_RUNTIME=docker the run stops with the exact steps to install it. Troubleshooting: `plasbench install-tools docker` asks first, uses winget or Homebrew, never sudo, and never accepts the Docker Desktop licence for you. `plasbench runtime doctor` diagnoses a broken engine.

**conda / mamba / micromamba** (`conda`, required; stage 0). Creates the environment PlasBench's tools are installed into. Needed: when `PLASBENCH_RUNTIME=conda`; default: the default runtime. Output: The plasbench environment. Install: `plasbench install-conda` (guided). Verify: `conda --version`. Without it: `plasbench install-tools` cannot create environments; `plasbench install-conda` offers Miniforge. Troubleshooting: Not needed when you use the Docker runtime.

**curl or wget** (`curl_wget`, optional; stage 0). Downloads databases (PLSDB, PlaScope), Miniforge and releases in the installer scripts. Needed: only when you use the feature that calls it; default: used by the database and installer scripts. Output: Downloaded database archives. Install: `Linux: sudo apt install curl. macOS and Windows 10 or later ship curl.` (manual). Verify: `curl --version`. Without it: Those database downloads stop with an explanation.

### Metagenomics

**Nextflow (mobilome-map)** (`nextflow`, optional; stage 4). Runs the EBI mobilome-annotation pipeline for the experimental metagenomics track; needs Docker. Needed: only when you use the feature that calls it; default: used only by the metagenomics mobilome route. Output: Imported MAP-compatible GFF3 evidence (non-scoring). Install: `plasbench install-tools mobilome-map` (isolated source). Verify: `nextflow -version`. Without it: `plasbench import-mobilome-evidence` still works on a GFF3 you provide; only the automatic run needs it.

### Databases

**MOB-suite database** (`db_mobsuite`, needed for some runs; stage 2, 4). Reference data MOB-recon and MOB-typer classify against. Needed: when `RUN_MOB_RECON=1` or `ANNOTATE_WITH_MOB_TYPER=1`; default: installed once (2.9 GB). Output: Plasmid classifications of MOB-recon and MOB-typer. Install: `plasbench check --yes` (managed db). Without it: MOB-recon fails with a clear database message; typing is recorded as not evaluated. Troubleshooting: Built by env/download_mobsuite_db.sh (mob_init). Detection looks in the MOB-suite install and in the databases folder.

**Platon database** (`db_platon`, needed for some runs; stage 4). Reference data for the Platon classifier. Needed: when `RUN_PLATON=1`; default: installed once (2.7 GB). Output: Platon predictions. Install: `plasbench check --yes` (managed db). Without it: Platon fails with a database message. Troubleshooting: Built by env/download_platon_db.sh.

**geNomad database** (`db_genomad`, optional; stage 4). Reference markers for geNomad. Needed: when `RUN_GENOMAD=1`; default: off with geNomad. Output: geNomad predictions. Install: `bash env/download_genomad_db.sh --yes` (managed db). Without it: geNomad fails with a database message.

**PLASMe database** (`db_plasme`, optional; stage 4). Reference data for PLASMe. Needed: when `RUN_PLASME=1`; default: off with PLASMe. Output: PLASMe predictions. Install: `bash env/download_plasme_db.sh --yes` (managed db). Without it: PLASMe fails with a database message.

**Plassembler database (PLSDB)** (`db_plassembler`, optional; stage 4, 7). Plasmid reference database used by Plassembler and Hybracter. Needed: when `RUN_PLASSEMBLER=1`; default: off with Plassembler and Hybracter. Output: Plassembler results. Install: `bash env/download_plassembler_db.sh --yes` (managed db). Without it: Plassembler stops with a database message.

**Bakta database** (`db_bakta`, optional; stage 5). Reference database for Bakta (light version by default). Needed: when `RUN_PROTEIN_ANNOTATION=1&PROTEIN_ANNOTATION_ENGINE=bakta`; default: off with protein annotation. Output: Protein annotation tables. Install: `bash env/download_bakta_db.sh --yes` (managed db). Without it: Bakta cannot annotate; `plasbench check --yes` offers the download.

**AMRFinderPlus database** (`db_amrfinder`, optional; stage 2). AMR gene reference for AMRFinderPlus. Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_AMRFINDER=1`; default: fetched once (about 100 MB). Output: AMR features. Install: `amrfinder -u` (managed db). Verify: `amrfinder --database_version`. Without it: AMRFinderPlus fails in seconds; AMR genes are recorded as not evaluated. Troubleshooting: Checked through the tool itself, not a folder (python/tool_readiness.py).

**abricate databases (ncbi, plasmidfinder)** (`db_abricate`, optional; stage 2). Gene and replicon databases abricate searches. Needed: when `RUN_REFERENCE_ANNOTATION=1&ANNOTATE_WITH_ABRICATE=1`; default: ships with abricate. Output: AMR and replicon features. Install: `abricate --setupdb` (managed db). Verify: `abricate --list`. Without it: abricate lists no databases and its callers are not evaluated. Troubleshooting: Checked through the tool itself (python/tool_readiness.py).

**PLSDB (plasmid database)** (`db_plsdb`, optional; stage 6). Known-plasmid database used to call each truth plasmid known or novel, and by plsmd. Needed: when `RUN_PLSDB_NOVELTY=auto|1`; default: auto: used when downloaded. Output: The report's Novelty section. Install: `bash env/download_plsdb.sh --yes` (managed db). Without it: Novelty is skipped (RUN_PLSDB_NOVELTY=auto); nothing fails. Troubleshooting: Descriptive only; it never changes a score.

**Plasmid reference set (Mash sketch)** (`db_plasmid_reference`, optional; stage 2, 4). PlasBench-curated set of NCBI plasmids: used by the reference baseline and as truth-label evidence. Needed: when `RUN_BASELINE_REFERENCE=1` or `RUN_TRUTH_LABEL_EVIDENCE=1` (used when present for the `~` conditions); default: built once with build_plasmid_reference_set.py. Output: Reference-baseline predictions and truth-evidence labels. Install: `python3 python/build_plasmid_reference_set.py (see docs/USER_GUIDE.md)` (managed db). Without it: The reference baseline is skipped and the sketch evidence is not evaluated. Troubleshooting: Needs minimap2 and mash.
<!-- support-tools:tools:end -->
