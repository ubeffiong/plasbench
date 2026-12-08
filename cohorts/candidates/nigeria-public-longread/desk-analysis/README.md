# Desk analysis of public Nigerian isolates (outside PlasBench, replicable)

Prepares public Nigerian isolates so that PlasBench 0.6.3 can score them, with a **long-read-only reference** (no short-read polishing) as the truth. This replaces PlasBench's own `self_assembled_hybrid` build (a Unicycler hybrid that uses the benchmarked short reads and is not independent). The preparation lives here, not in PlasBench (feature freeze); PlasBench only scores the finished folders, through `plasbench init-local` and `plasbench run --samples`.

**PlasBench version.** Written and tried against **PlasBench 0.6.3**. Older versions (0.5.x and earlier) are untested here: the scripts only need `plasbench init-local` (present since 0.1.x) and `plasbench run --samples ... --data-dir ... --study ...`, but their flags and results may differ, so use 0.6.3 for anything you report. Newer versions: check the same two commands still exist.

Status: exploratory and unreviewed by a second person. Accessions, search method and credits: [../DATA_SOURCES.md](../DATA_SOURCES.md) and [../README.md](../README.md).

## What is run

| Order | Tier | Isolates | Short reads | Note |
|---|---|---|---|---|
| 1 | A | 54 (all) | real public Illumina | main run, about 154 GB of reads in total |
| 2 | C | 53 of 122 (`cohort/tierC_prelim.tsv`) | simulated from the reference | seeded stratified subset (up to 10 per BioProject, seed 20261207); report separately, simulated reads are cleaner than real ones |
| 3 | B | 22 | real, environment or animal source | sensitivity |

A reference is accepted only if every contig is circular and exactly one is a chromosome of at least 1.5 Mb (the same rule as `python/build_hybrid_truth.py`). Rejected isolates are counted with the reason, never rescued or replaced. Expect many rejections for low-depth nanopore data.

## Replicate (Linux, macOS with conda, or WSL)

1. Install PlasBench 0.6.3 and its tools: `pip install plasbench==0.6.3` then `plasbench install-tools`. Also install the helpers: `conda env create -f environment.yml && conda activate nigeria-desk` (this includes PlasBench 0.6.3 and Flye, InSilicoSeq, seqkit, seqtk, samtools, minimap2). Needs git, curl and python3. If you already have a PlasBench conda environment with these tools, activate it instead.
2. Get these files only (needs git 2.25 or newer; on a cluster try `module load git`):
   ```
   git clone --depth 1 --filter=blob:none --sparse --branch data/nigeria-public-candidates https://github.com/ubeffiong/plasbench.git plasbench-nigeria
   cd plasbench-nigeria && git sparse-checkout set cohorts/candidates/nigeria-public-longread
   cd cohorts/candidates/nigeria-public-longread/desk-analysis
   ```
   (After the branch is merged, use `--branch main`.)
3. Prepare tier A: `bash scripts/run_all.sh A 2` (2 isolates at once; `THREADS=8` each by default). Resumable: rerun the same command after any stop. It writes `sheets/tierA.tsv`, `data/<isolate>/` (reads, `reference.fna`, `truth.tsv`, `truth_provenance.json`) and `status/<isolate>.status`. Then `python3 scripts/summarize.py . A` for accepted and rejected counts with reasons.
4. Score: `plasbench run --samples "$PWD/sheets/tierA.tsv" --data-dir "$PWD/data" --study nigeria-tierA`.
   In the window ("Your own isolate" or samples step): Sample sheet = the full path of `sheets/tierA.tsv`, Data folder = the full path of `data`. They exist only after step 3 has accepted at least one isolate.
5. Tier C subset: `COHORT=cohort/tierC_prelim.tsv bash scripts/run_all.sh C 2`, then `plasbench run --samples "$PWD/sheets/tierC.tsv" --data-dir "$PWD/data" --study nigeria-tierC`. (`python3 scripts/make_subset.py .` regenerates the same subset.) Then tier B: `bash scripts/run_all.sh B 2`.

Needs about 30 GB free per concurrent isolate while building (raw long reads are deleted afterwards; `KEEP_LONG=1` keeps them), 16 GB memory per assembly, and internet access to ENA on the machine that downloads (on a cluster, a login or data-transfer node). Expect days of compute for tier A.

## Keep with the results
`status/` files, each `truth_provenance.json` (records `short_reads_used: false`), the PlasBench report folders, and the versions (`plasbench --version`, `flye --version`).

## Limits
- References are long-read assemblies that no one has checked; they can still contain errors. Optional long-read-only polishing: `--medaka-model` (never polish with short reads).
- Simulated reads (tier C) test the pipeline and the references, not tool performance on real reads.
- Most of tier A comes from one BioProject (PRJNA1509477): report per project and do not read results as national.
- Country is submitter-declared; read depth and layout were checked, licence and consent terms were not. Check each BioProject's data-use terms before publication and credit the submitting groups.

## On an HPC (not yet tested on one)
- Run step 2 (the clone), the conda environment and `plasbench install-tools` on a **login node**; do not run assemblies there.
- `run_all.sh` runs several Flye jobs at once: submit it as a job (example below), not on the login node. Put `work/` and `data/` on scratch (about 30 GB per concurrent isolate).
- Reads are downloaded from ENA inside each isolate's job, so **compute nodes need internet**. If they have none, download first on a login or data-transfer node (`OUT=work/<isolate>/reads bash scripts/fetch.sh <run accession>`, for the long and short runs listed in `cohort/tierA.tsv`; finished downloads are reused), then run the assembly step; a dedicated prefetch script is not yet provided.
- Slurm example (placeholders: adapt partition, account, modules):
```
#!/bin/bash
#SBATCH --job-name=nigeria-tierA
#SBATCH --cpus-per-task=32
#SBATCH --mem=64G
#SBATCH --time=72:00:00
#SBATCH --output=tierA_%j.log
source ~/miniforge3/etc/profile.d/conda.sh && conda activate nigeria-desk
cd /path/to/desk-analysis
THREADS=8 bash scripts/run_all.sh A 4
python3 scripts/summarize.py . A
```
It resumes if the job is killed: resubmit. Score in a second job with the `plasbench run` command of step 4.
