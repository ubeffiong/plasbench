# Running PlasBench on an HPC cluster (no GUI)

Everything below is done from a shell: no window, no browser, no root, no Docker, and no internet on the compute nodes. Replace `public-v1` with your cohort
(`--samples my.tsv` works wherever `--cohort NAME` does) and `/project/me` with your project or scratch storage.

Commands used here: `plasbench hpc doctor|prestage|script`, `plasbench status|logs|tail`, `plasbench batches`, `plasbench results show`, `plasbench clean`,
`plasbench disk-usage`, `plasbench support-tools`. Batches are described in [BATCHES.md](BATCHES.md), filters in [FILTERS.md](FILTERS.md).

## 1. Install without root (login node)

```bash
tar -xzf plasbench-<version>.tar.gz && cd plasbench-<version>     # or: git clone ...
bash env/bootstrap_conda.sh --prefix /project/me/miniforge3       # only if no conda/mamba (or module) is available
bash install.sh --no-icon --tools --yes                           # environment "plasbench" and the tools
conda activate plasbench
```

Put everything large outside your home folder (home quotas are small). Add to `config/local.env` or your job environment:

```bash
export PLASBENCH_DATA_DIR=/project/me/plasbench/data           # references and reads, shared by every study
export PLASBENCH_DB_DIR=/project/me/plasbench/databases        # tool databases (default: ~/.plasbench/databases)
export PLASBENCH_WORKSPACE=/project/me/plasbench/studies       # studies, results, logs
export NCBI_API_KEY=...                                        # login node only; never put it on a command line or in a job script
```

If the cluster offers containers instead of conda, see [section 8](#8-apptainer--singularity).

## 2. Check the machine

```bash
plasbench hpc doctor                        # login node; exit 0 ready, 3 with a numbered fix list
plasbench hpc doctor --cohort public-v1     # also says which inputs are not downloaded yet
plasbench hpc doctor --json
```

It reports the scheduler, the CPUs and memory this session may use (and where that figure comes from), node-local scratch, home quota, whether `DATA_DIR`,
`PLASBENCH_DB_DIR` and the workspace are writable and on which file system, the network, conda and container runtimes, tool databases, stale or other-node
run locks, and `KEEP_AWAKE` / `PLASBENCH_OFFLINE`.

## 3. Prestage on the login node

Compute nodes usually have no internet. Download everything first (this runs stages 0 and 1 and, if asked, installs tools and databases):

```bash
plasbench hpc prestage --cohort public-v1 --dbs --dry-run                 # show the commands, change nothing
plasbench hpc prestage --cohort public-v1 --dbs --tools core
plasbench hpc prestage --cohort public-v4 -- --organism "Escherichia coli"   # run flags (filters ...) go after --
plasbench hpc prestage --cohort public-v4 --dbs --tools all --batch-size 200   # download every batch; the printed compute command runs all batches, then consolidates
plasbench hpc prestage --cohort public-v4 --dbs --enable genomad plasme --batch-size 200   # install only these tools and switch them on in the compute command (every tool: TOOL_COMMANDS.md)
```

It writes `<data-dir>/.prestaged.json` (accessions, bytes, database paths and dates, time, host) and prints the compute-node command. A failed step stops
it with that step's exit code; run it again and finished downloads are reused. If your site forbids heavy work on login nodes, run it on a data-transfer node.

## 4. Check the compute side

Inside an interactive job (`srun --pty bash`, `qsub -I`, `qrsh`):

```bash
export PLASBENCH_OFFLINE=1 KEEP_AWAKE=0
plasbench hpc doctor --compute --cohort public-v1
```

Here "no internet" is expected. Instead, every file stage 1 needs with `--local-inputs` and every database must be present, so the job cannot fail hours in
for want of a download. `--compute` checks the whole sheet: with filters, samples you did not select are listed as missing.

## 5. Generate and submit a job array

```bash
plasbench hpc script --scheduler slurm --cohort public-v4 --batch-size 200 --study v4 \
    --account mylab --partition bio --cpus 16 --mem-gb 64 --time 2-00:00:00 --requeue --plan --out v4.sbatch
```

* `--scheduler slurm|pbs|sge|lsf|condor`; `--partition` is the queue for PBS, SGE and LSF (HTCondor has none: it is refused); `--sge-pe` names the SGE parallel
  environment (default `smp`); `--lsf-mem-unit KB|MB|GB` is the unit your LSF site reads memory in (default MB); `--account` is the project (LSF `-P`) or the
  accounting group (HTCondor). Which scheduler does your cluster run? `plasbench hpc doctor` names it; the table in section 5a says what is supported.
* `--batch-size N` makes a job array, one batch per task (array index K runs `plasbench run ... --batch-size N --batch K --no-consolidate`). All tasks share
  one study; each batch has its own results, logs and lock under `studies/v4/batches/bNNNN/`.
* `--plan` writes the batch plan now (`plasbench batches plan`) and counts tasks from it, which is exact when run flags filter the sheet. Without `--plan`
  the count comes from the unfiltered sheet and the plan command is printed as the first submit command. The plan must exist before tasks start.
* `--single` (or no `--batch-size`) writes one job for the whole selection.
* `--cpus`, `--mem-gb`, `--time` are derived when omitted; the script header says how (8 CPUs; memory from `ASSEMBLY_SLOT_GB`; time from a planning figure of
  60 minutes per isolate per slot). They are estimates: check the first batch with `sacct -j JOB --format=Elapsed,MaxRSS` and adjust.
* `--modules "apptainer"`, `--conda-env NAME`, `--scratch PATH`, `--workspace DIR`, `--data-dir DIR`; run flags after `--`.
* Nothing is submitted. The submit commands are printed; `--submit` runs them. For SLURM they are:

```bash
jid=$(sbatch --parsable v4.sbatch)
sbatch --dependency=afterok:"$jid" v4.consolidate.sbatch      # PBS: qsub -W depend=afterok:ID ; SGE: qsub -hold_jid ID
                                                              # LSF: bsub -w "done(ID)" < file ; HTCondor: condor_submit_dag v4.condor.dag
```

### 5a. Which schedulers work

| Scheduler | `--scheduler` | Array | Waits for the batches | Tested how |
|---|---|---|---|---|
| Slurm | `slurm` | `#SBATCH --array` | `sbatch --dependency=afterok` | generated and syntax-checked; run on Slurm clusters |
| PBS Pro and Torque | `pbs` | `#PBS -J` (a one-batch run is not an array) | `qsub -W depend=afterok` | generated and syntax-checked |
| SGE (Sun, Open, Univa Grid Engine) | `sge` | `#$ -t` | `qsub -hold_jid` | generated and syntax-checked |
| IBM Spectrum LSF | `lsf` | `#BSUB -J name[1-N]`, element `LSB_JOBINDEX` | `bsub -w "done(ID)"` | generated and syntax-checked; **not run on an LSF cluster** |
| HTCondor | `condor` | `queue batch from seq 1 N`, batch number is the script's argument | a DAGMan file (`condor_submit_dag`) | generated and syntax-checked; **not run on an HTCondor pool** |

For LSF, check the memory unit (`lsadmin showconf lim | grep LSF_UNIT_FOR_LIMITS`) and whether `rusage` is per job or per core at your site
(`RESOURCE_RESERVE_PER_TASK`); the script says which unit it used. For HTCondor the files assume the project and results folders are on a file system every
execute node shares (no file transfer is written), and the `+MaxRuntime` line is a site convention: edit the `.sub` file for your pool's requirements.
A pool or a site with its own wrapper still works if you run `plasbench run --batch-size N --batch K` yourself from your job script.

**Not covered, and why:** AWS Batch, Google Cloud Batch and Kubernetes run containers, not scripts on shared nodes; use the container image with
`plasbench run --batch-size N --batch K` as the container command. Nextflow, Snakemake, CWL and WDL are workflow engines that sit on a scheduler: the CWL files
in `workflows/cwl` run the scoring steps, and a Nextflow or Snakemake wrapper is not provided. Tell us which one your cluster needs.

The script activates conda in a batch shell, loads modules, sets `PLASBENCH_OFFLINE=1 KEEP_AWAKE=0 PLASBENCH_COLOR=never NO_COLOR=1` and
`WORK_DIR` to the node-local scratch, passes `--parallel-samples`, `--threads` and `--memory-gb` to match the requested resources, and handles the
time-limit signal. It holds no secrets.

Add `--cleanup reads` after `--` to delete each finished batch's reads when disk is tight (a later rerun must then be prestaged again). See `plasbench disk-usage`.

## 6. Monitor

```bash
squeue -u "$USER"                          # qstat -t / qstat
plasbench batches status --study v4        # one line per batch
plasbench status --study v4 --exit-code    # 0 finished clean, 1 failed or finished with warnings, 2 running, 3 stale, pending or unknown
plasbench status --all                     # every study; worst exit code wins
plasbench logs --study v4 --batch 3 -n 80  # a batch's console log; --events for the event stream
plasbench tail --study v4 --follow         # follow the batch whose log changed last
```

"running" is decided from the run's heartbeat, so it also works from the login node while the job runs elsewhere.

## 7. Timeouts, requeue, partial results, consolidate

* SLURM sends `TERM` 120 s before the limit (`--signal=B:TERM@120`). The script stops the run, removes that batch's lock and, with `--requeue`, runs
  `scontrol requeue`. Finished isolates are reused, so each restart makes progress. An isolate that cannot finish within the limit needs a longer `--time`.
* Without `--requeue`, resubmit the failed indices: `sbatch --array=3,7 v4.sbatch`.
* PBS and SGE signal behaviour differs by site; if jobs are killed without warning, delete `studies/v4/batches/bNNNN/.lock` before resubmitting.
* LSF sends `TERM` two minutes before the run limit (`-wa TERM -wt 2`); with `--requeue` the script runs `brequeue` on its own element. HTCondor sends `SIGTERM`
  on removal or eviction and reruns an evicted job by itself, so no requeue is written; the script removes the old lock when the job ad says it started before.
* The consolidate job runs only if every task succeeded. Otherwise run it yourself; the report is labelled PARTIAL until every batch is done:

```bash
plasbench batches consolidate --study v4 --no-report-prompt
plasbench results show --study v4 --top 5 --tool-status      # leaderboard, failures and warnings as text
plasbench results show --study v4 --tsv > leaderboard.tsv
```

Fetch the HTML report to your own computer (it is self-contained):

```bash
scp cluster:/project/me/plasbench/studies/v4/results/benchmark.report.html .
```

`plasbench open-report` on a node without a display prints the path and exits 2 (set `PLASBENCH_NO_BROWSER=1` to force this anywhere).

## 8. Apptainer / Singularity

Runs the published image unprivileged. On a login node with internet:

```bash
module load apptainer                             # if your site uses modules
export PLASBENCH_SIF_DIR=/project/me/plasbench/images
plasbench runtime use apptainer                   # alias: singularity
plasbench runtime pull                            # apptainer pull docker://ghcr.io/ubeffiong/plasbench:vX.Y.Z
plasbench runtime doctor                          # apptainer present, image folder writable, image present
plasbench runtime status
```

Then `plasbench run ...` (or `--runtime apptainer` for one run) executes the stages with `apptainer exec --containall`, binding the data, database, results,
log, tmp and workspace folders at their own paths. `PLASBENCH_APPTAINER_IMAGE` names another `.sif` file or a `docker://` reference. The image is read-only:
tools it does not contain cannot be added to it, and the databases must be in `PLASBENCH_DB_DIR`. The cache goes beside the images unless
`APPTAINER_CACHEDIR` is set. In a generated script add `--modules apptainer`; the host still needs the `plasbench` command (a small Python environment is
enough), so keep `--conda-env` pointing at one.

## 9. File systems, scratch and locks

* Assemblies write tens of thousands of small files. Generated scripts set `WORK_DIR` to `$SLURM_TMPDIR` / `$TMPDIR`; with `WORK_DIR=auto`, Lustre, GPFS,
  BeeGFS, PanFS, WekaFS and NFS count as slow and a scheduler scratch folder is preferred over home. A RAM-backed `/tmp` counts against the job's memory.
* One study per concurrent writer, one batch per array task. Do not start two runs on the same results folder.
* A batch lock records host and process. A lock left on another node by a killed job is never taken over automatically: check the job is gone, then delete
  the `.lock` file (`plasbench hpc doctor` lists them). A requeued generated task removes its own.
* A run lock (`results/.run.lock`) written by another node is currently judged by process id on the node that looks. Until the change described in
  `docs/dev/HPC_SCRIPT_HOOKS.md` is applied, never point two nodes at one results folder. `python3 -I python/run_lock_host.py RESULTS_DIR` gives the
  host-aware verdict (heartbeat only for other nodes, `PLASBENCH_LOCK_STALE_SECONDS`, default 600).

## 10. CPUs and memory

```bash
python3 -I python/hpc_env.py json      # also: cores, mem-mb, scheduler, scratch
```

It takes the smallest of: control-group limits (v2 and v1, including parent groups), the CPU affinity mask, SLURM / PBS / SGE / LSF variables and
`OMP_NUM_THREADS`. The pipeline's own shell detection does not yet read all of these, so generated scripts pass `--threads`, `--parallel-samples` and
`--memory-gb`; do the same in hand-written jobs.

## 11. Troubleshooting

| Symptom | Command |
|---|---|
| Job fails at once: cannot activate conda | `plasbench hpc doctor --compute`; regenerate with `--conda-env NAME` or `--modules` |
| `local-inputs mode is missing for ...` | `plasbench hpc prestage --cohort NAME` on the login node |
| No internet error in a job | check `PLASBENCH_OFFLINE=1` and `--local-inputs` are set; `plasbench hpc doctor --compute --cohort NAME` |
| Out of memory (killed, exit 137) | `sacct -j JOB --format=MaxRSS`; raise `--mem-gb` or lower `--parallel-samples` |
| Time limit reached | `plasbench batches status --study S`; resubmit the array index, or smaller `--batch-size` |
| "being run by another process" | `plasbench hpc doctor`; delete the batch `.lock` once its job is gone |
| Disk quota exceeded | `plasbench disk-usage --study S`; `plasbench clean --study S --policy reads` (dry run until `--apply`); move `PLASBENCH_DATA_DIR` |
| Very slow assemblies | `python3 -I python/hpc_env.py scratch`; set `--scratch` to node-local disk |
| Consolidate job never ran | a task failed: `plasbench batches status`, then `plasbench batches consolidate --study S` |
| Which helper programs are missing | `plasbench support-tools list --missing` |
| `open-report` exits 2 | expected without a display: use `plasbench results show`, copy the report with `scp` |
| Sending a problem report from a cluster | Follow [the diagnostic checklist](HPC_DIAGNOSTICS.md): `PB_KEEP_GOING=1` for the suite, `plasbench hpc doctor`, `plasbench issue-report` (it has a Cluster section) |
| Running the test suite (`bash test/run_tests.sh`) on a login node | Run it in a job, not on the login node: `test_aggregate.py` alone took 49 minutes on one cluster. Tests that need a desktop or `node` (`test_ui_help.py`, `test_ui_dialogs.py`, `test_ut_multi_task_ui.py`, `test_folder_chooser.py`) print `skip` lines and still pass; `test_native_picker.py` used to fail over SSH because it inherited `SSH_CONNECTION` (fixed: it clears the SSH variables itself). Use `PB_SHARD=n PB_SHARDS=k` to split it ([CONTRIBUTING.md](../CONTRIBUTING.md)) |

## Sizing a job

Without `--cpus` and `--mem-gb`, `plasbench hpc script` takes the size of the smallest node the scheduler reports (`sinfo`, `pbsnodes`, `qhost`, `lshosts`, `condor_status`), within what one task can use, and falls back to 8 CPUs and 24 GB when it cannot ask. How a run parallelises inside a task, and what to type: [RESOURCES_AND_PARALLEL](RESOURCES_AND_PARALLEL.md).

## Metagenomic runs on a cluster

`plasbench hpc` writes isolate jobs only. For the metagenomic track use
`plasbench meta hpc-script -s meta_samples.tsv -o results_meta --scheduler slurm --meta-tools genomad --out run_meta.sbatch` and submit the script.
Resubmitting resumes finished steps. Containers, batches and `--cleanup` are not supported for this mode.
