# Running the registered comparison

**For the IHVN Bioinformatics Team.** Linux 64-bit, conda or mamba, internet for downloads. Read [REGISTRATION_PLAN.md](REGISTRATION_PLAN.md) first.

**Order:** set up → trial run → send back the measurements → protocol is registered → **only then** run the cohort and the negative controls.
These steps have not yet been run end to end on a server: report anything that fails, with the output of `plasbench issue-report`.

## 1. Environments from the locks

```bash
git clone https://github.com/ubeffiong/plasbench.git && cd plasbench
git checkout <commit given for this run>          # do not change it during a run
conda create -n plasbench --file env/environment.genomad.lock.yml
conda activate plasbench
pip install --no-deps -e .
conda create -n plasbench-mobsuite --file env/mobsuite.lock.yml     # must have this name, next to the main environment
plasbench install-tools mobsuite --yes            # reuses that environment and writes the wrappers
plasbench install-tools gplas2 --yes              # built from the pinned commit; NOT from the lock
conda list -n plasbench-gplas2 --explicit --md5 > gplas2.installed.txt
diff <(grep ^https env/gplas2.lock.yml | sort) <(grep ^https gplas2.installed.txt | sort)   # keep any difference with the results
```

## 2. Databases

```bash
export GENOMAD_DB="$HOME/plasbench-db/genomad"
bash env/download_mobsuite_db.sh --yes
bash env/download_platon_db.sh
bash env/download_genomad_db.sh --yes
(cd "$GENOMAD_DB" && grep -v '^#' "$OLDPWD/env/genomad_db.files.sha256" | sha256sum -c --quiet)    # must print nothing
```

If the last command reports a difference, stop and say so: the geNomad database is not the registered one.

## 3. Tool set

```bash
export RUN_GENOMAD=1 RUN_GPLAS2_MOB=1      # MOB-recon, Platon and plasmidSPAdes are on by default
plasbench check
```

## 4. Trial run (four isolates, before registration)

```bash
/usr/bin/time -v plasbench run --samples docs/registration/trial-isolates.tsv --study opbi-trial 2>&1 | tee trial.log
plasbench results --help                    # shows where the study's data and results folders are
du -sh <study data folder> <study results folder>
```

**Send back:** `trial.log`, the results folder's `run_manifest.json` and `tool_status.tsv`, the two disk sizes, CPUs, memory, free disk and the
scheduler (Slurm, PBS, SGE or none). Do not use the trial's scores for any statement about the tools.

## 5. The registered run (only after the registration has a date)

Two studies. With a scheduler, `plasbench hpc script` writes the job array and the consolidate job; read them before submitting.

```bash
plasbench hpc script --scheduler slurm --samples cohorts/proposed-independent-v1.tsv --study opbi-cohort --batch-size 5 --plan --out hpc-cohort
plasbench hpc script --scheduler slurm --samples cohorts/negative-controls-v1.tsv    --study opbi-negatives --batch-size 5 --plan --out hpc-negatives
```

Check that the generated scripts keep `RUN_GENOMAD=1 RUN_GPLAS2_MOB=1`. Without a scheduler:

```bash
plasbench run --samples cohorts/proposed-independent-v1.tsv --study opbi-cohort --batch-size 5 --all-batches
plasbench run --samples cohorts/negative-controls-v1.tsv --study opbi-negatives --batch-size 5 --all-batches
```

Do not delete predictions, alignments, truth tables or contig labels: the archive needs them. Failed runs stay in the results; do not remove isolates.

## 6. Archive

For each study:

```bash
plasbench analysis archive-run create --results-dir <results> --data-dir <data> --sample-sheet <sheet> --out run-archive
plasbench analysis archive-run rebuild run-archive --manifest-sha256 <digest printed by create> --report rebuild_report.tsv
```

Send both archives and their digests to the project owner, who deposits them on Zenodo. Someone outside the project then rebuilds them
([PROTOCOL_REGISTRATION.md](PROTOCOL_REGISTRATION.md), step 7).
