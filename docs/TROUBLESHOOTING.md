# Troubleshooting: symptom, diagnose, fix

Every entry works from a terminal (no window needed). Start with the offline helpers (no model, no internet):

```bash
plasbench explain --last                 # why did the newest study's run stop? cause, evidence lines, commands to try
plasbench explain 137                    # what an exit code means
plasbench explain --log study/logs/S1.spades.log
plasbench troubleshoot "another run in progress"     # search config/troubleshooting.tsv
plasbench status --study NAME            # where the run is now (stage, isolate, step, CPU, memory)
plasbench diagnose --study NAME          # the same plus the busiest processes
plasbench issue-report --study NAME      # one paste for a GitHub issue (secrets removed)
```

`plasbench explain` combines `plasbench/exitcodes.py`, `config/resource_signatures.tsv` (read through `python/resource_adapt.py`), `python/assembler_diagnosis.py`,
`python/docker_diagnosis.py`, `python/download_diagnosis.py`, `python/install_diagnosis.py` and `config/troubleshooting.tsv`. Exit codes: 0 a cause was recognised,
3 nothing matched, 2 nothing was given to explain.

A study folder holds `results/`, `logs/`, `tmp/` and `study.json`. Files worth reading in `results/`: `tool_status.tsv`, `assembly_status.tsv`, `score_failures.tsv`, `run_events.jsonl`.
See also [SUBMISSION_TROUBLESHOOTING.md](SUBMISSION_TROUBLESHOOTING.md), [CLEANUP.md](CLEANUP.md), [BATCHES.md](BATCHES.md).

## Run stuck or no progress
- Diagnose: `plasbench status --study NAME` (step, time on it, typical time), `plasbench diagnose --study NAME`, `plasbench computer`.
- Fix: a long assembly is normal; compare with the typical time. If memory is nearly used, see [Out of memory](#out-of-memory). If no process is alive: `plasbench study resume NAME`.

## Run killed (137, 143, 124)
- 137 is SIGKILL (nearly always the out-of-memory killer, or WSL ending it); 143 is SIGTERM (cancelled, `plasbench stop`, a scheduler's time limit); 124 is the `timeout` wrapper (`TOOL_TIMEOUT_SECONDS`).
- Diagnose: `plasbench explain 137`, `plasbench explain --last`, `plasbench computer`, `dmesg | grep -i kill` (Linux), your scheduler's accounting.
- Fix: 137: `plasbench run --cohort NAME --threads 2 --memory-gb 8`. 143: run again. 124: `plasbench settings describe TOOL_TIMEOUT_SECONDS`, then `plasbench settings set TOOL_TIMEOUT_SECONDS=7200`. Then `plasbench study resume NAME`; finished steps are kept.

## Out of memory
- Diagnose: `plasbench explain --last` (signatures `spades_hammer_need`, `bad_alloc`, `oom_kill`), `plasbench computer` (memory and limits).
- Fix: `--threads`, `--memory-gb`, `--parallel-samples 1`, a larger machine or batch job. The retry ladder is in [RESOURCE_ADAPTATION.md](RESOURCE_ADAPTATION.md). WSL: `memory=` in `.wslconfig`, then `wsl --shutdown`.

## Out of disk space (disk_guard, exit 6)
- Diagnose: `plasbench setup --only disk`, `plasbench disk-usage --study NAME`, `plasbench workspace show`. `disk_guard` in `scripts/lib.sh` stops a stage with exit 6 before the disk fills.
- Fix: preview then delete: `plasbench clean --study NAME --policy reads`, then add `--apply --yes`. Or move the big folders: `plasbench settings set DATA_DIR=/bigger/disk/data`, `plasbench workspace set /bigger/disk/studies --create`; `plasbench study delete-data NAME --yes`. Then resume. For large cohorts use `--batch-size` with `--cleanup` ([BATCHES.md](BATCHES.md)).

## Stale lock, "another run in progress"
- The lock is `results/.run.lock` (with `.run.lock.heartbeat`). A lock whose process is gone is taken over automatically; the message `another PlasBench run is already using ...` names the pid.
- Diagnose: `plasbench status --study NAME`. Fix: wait, or `plasbench stop --runs` (stops runs), or give the new run its own `--study`. If processes of a killed run remain, the message gives the `kill -- -PGID` to use.

## Stale .run_in_progress marker
- `results/.run_in_progress` stays when a run was cut off; `plasbench diagnose` says the run left its markers but no process is alive. Fix: `plasbench study resume NAME`; the marker is replaced.

## Download failures
- Diagnose: `plasbench net`, `plasbench explain --last` (TLS, certificate, DNS, disk full), `plasbench setup --only ncbi_email --only ncbi_key`.
- Fix: downloads resume, so run again. `plasbench settings set READ_SOURCE=ena`. Against rate limits (HTTP 429) set a contact and key: `plasbench settings set NCBI_EMAIL=you@example.org`, `echo "$KEY" | plasbench settings set NCBI_API_KEY=-`. Behind a proxy set `HTTPS_PROXY`. Speed: `plasbench net-bench`.

## Checksum mismatch and partial files
- Reads are MD5-checked and chunked: unfinished files are `<file>.part` with `<file>.part.state` in the data folder. Fix: delete the named `.part` and `.part.state` files and run again; never edit them.

## Tool install failures
- Diagnose: `plasbench setup`, `plasbench support-tools list --missing`, `plasbench install-tools NAME --dry-run`, `plasbench explain --log install.log`.
- Fix: `plasbench install-conda --yes`, then `plasbench install-tools NAME --yes`. A read-only environment: `bash env/setup_conda.sh` creates one you own. Or containers: `plasbench runtime use docker`. Exit 20 means a manual step (the notice lists it), 21 means add `--yes`.

## Docker and runtime problems
- Diagnose: `plasbench runtime check`, `plasbench runtime status`, `plasbench explain --log docker-error.log`.
- Fix: `plasbench runtime pull --yes`, start the Docker engine, or go back with `plasbench runtime use conda`.

## Database missing or corrupt
- Diagnose: `plasbench databases status` (path, installed or missing, where it comes from).
- Fix: `plasbench databases install platon --yes` (also mobsuite, genomad, plasme, plassembler, bakta, plascope, plsdb). A half-downloaded folder: remove it and install again. AMRFinder: `plasbench install-tools reference-annotation --yes`. Point at a copy elsewhere: `plasbench settings set PLATON_DB=/path`.

## A tool fails for one isolate
- Diagnose: `plasbench study show NAME`; read `results/tool_status.tsv` and `results/assembly_status.tsv` (one row per tool or isolate with the cause), then that isolate's log in `logs/`; `plasbench explain --study NAME`.
- Fix: correct the cause (memory, disk, input) and run again: only unfinished work is redone. A tool failing everywhere is not an isolate problem: `plasbench setup`.

## SPAdes stops with "Failed to determine offset"
- The reads' quality characters do not show their encoding. An archive that kept no real scores writes `?` for every base. Diagnose: `plasbench explain --study NAME` names `quality_encoding_unknown`; the short-read check marks the sample WARN ("every base has one quality score").
- Fix: none needed once the fix of 28 December 2026 is in your version (v0.6.3 does not have it): PlasBench passes `--phred-offset 33` to SPAdes, Unicycler and plasmidSPAdes for such reads. Mean quality, Q20 and Q30 are not measurements for these reads; treat the sample as a sensitivity case.

## SPAdes runs for hours in error correction
- Noisy reads give very many distinct k-mers, and the Hamming-graph step (`spades-hammer`) then runs for hours. One trial isolate took 6.3 hours at 3 threads (1.94 million reads, 134.6 million k-mers). It was slow, not stuck.
- Diagnose: the last lines of `assembly/spades.log` ("Clustering Hamming graph", "Collecting K-mer information") and the memory in `tool_status.tsv`. Fix: wait, give the run more threads and memory, or trim the reads harder. Stop the run only when `spades.log` has not changed for much longer than the clustering took.

## Census: "the reference could not be prepared"
- The reference download for an isolate failed. In the census this was transient for six isolates and went away on a second run. Diagnose: read `<sample>/reference.download.log`, which keeps the download's messages and names the cause. Fix: run `scripts/is_census_annotate.sh` again for those isolates.

## Empty prediction scored F1 = 0
- An adapter that writes the wrong header or no rows gives an empty prediction. Diagnose: `results/score_failures.tsv`, `plasbench tools validate NAME`. Fix the adapter output, then `plasbench run --tool NAME --force-rerun-tools --study NAME`.

## Cohort validation failures
- Diagnose: `plasbench cohorts info NAME`, `plasbench validate-cohort --samples cohorts/NAME.tsv`, `plasbench scan-isolates FOLDER`. Fix the columns it names ([INPUT_GUIDE.md](INPUT_GUIDE.md)). Your own isolates may need `--local-inputs`. Filters that select nothing: `plasbench cohort-summary --cohort NAME` ([FILTERS.md](FILTERS.md)).

## Report not building or huge
- Diagnose: `plasbench check-results DIR`. Fix: `plasbench report --study NAME`; missing figure inputs: `plasbench regenerate-visuals DIR --yes`; a PDF: `plasbench report-pdf --results-dir DIR`.

## Wrong results after changing settings
- Finished tool results are reused when their inputs and settings fingerprint match. Diagnose: `plasbench settings list`. Fix: `plasbench run --study NAME --force-rerun-tools`. A one-off value without saving: `plasbench run --study NAME --set THREADS=4`.

## Resuming after a crash
- `plasbench study resume NAME --dry-run` prints the recorded command; without `--dry-run` it runs it again in the same study. Finished steps are skipped. Batched runs: `plasbench batches status --study NAME`.

## Comparing two runs
- `plasbench analysis compare-runs --help`; find the runs with `plasbench runs list` and `plasbench runs show NAME`.

## Reproducing an issue
- `plasbench issue-report --study NAME --out report.md`, plus `plasbench computer --json` and `plasbench settings list --json`. Settings output hides secrets; never paste an API key.

## WSL specifics
- Keep the data folder on Ubuntu's disk, not `/mnt/c` (slow, file locks). Memory and CPUs: `.wslconfig`, then `wsl --shutdown` from Windows. `plasbench computer` shows the drives and the limits PlasBench sees.

## A batch or a job array task failed

Diagnose:

```bash
plasbench batches status --study NAME
plasbench logs --study NAME
```

Fix: re-run only that batch (finished isolates are reused): plasbench run --cohort public-v4 --batch-size 1000 --batch 3 --study NAME ; then plasbench batches consolidate --study NAME

## The batch plan no longer matches the sheet, size or order

Diagnose:

```bash
plasbench batches status --study NAME
```

Fix: repeat the original options, or start a new plan (old batches are kept under batches/superseded/): plasbench run --cohort public-v4 --batch-size 500 --study NAME --replan

## Merging batch results is refused

Diagnose:

```bash
plasbench batches status --study NAME
```

Fix: results from different versions or settings: re-run the older batch; the same isolate twice: plasbench batches consolidate --study NAME --prefer latest

## The metadata filters match no isolate

Diagnose:

```bash
plasbench cohort-summary --cohort public-v4
```

Fix: loosen the dates or names, keep rows with blank metadata with --include-missing, or fill them first: plasbench enrich-sheet --samples my.tsv

## --local-inputs: files are missing on the compute node

Diagnose:

```bash
plasbench hpc doctor --compute --cohort public-v1
```

Fix: on a node with internet: plasbench hpc prestage --cohort public-v1 ; your own files: plasbench scan-isolates /data/isolates

## A compute node has no internet

Diagnose:

```bash
plasbench net
plasbench hpc doctor
```

Fix: download on the login node (plasbench hpc prestage --cohort public-v1), then run with --local-inputs and PLASBENCH_OFFLINE=1

## Another node holds the results folder

Diagnose:

```bash
plasbench status --study NAME
```

Fix: check the scheduler (squeue, qstat) and stop that job there; a dead job's lock is taken over once its heartbeat is older than PLASBENCH_LOCK_STALE_SECONDS; use one study per task

## Reads were removed by cleanup but are wanted again

Diagnose:

```bash
plasbench disk-usage --study NAME
```

Fix: set CLEANUP_REFETCH_READS=1 in the environment, then: plasbench run --study NAME

## The run uses more CPUs or memory than the job was given

Diagnose:

```bash
plasbench hpc doctor
plasbench computer
```

Fix: state the allocation: plasbench run --study NAME --threads 8 --memory-gb 32 --parallel-samples 1

## A tool's output format changed and its adapter refused it

Diagnose:

```bash
plasbench logs --study NAME
plasbench support-tools status
```

Fix: install the pinned tool version (plasbench install-tools list), or update the adapter in adapters/

## Apptainer or Singularity does not run the tools

Diagnose:

```bash
plasbench runtime status
plasbench runtime doctor
```

Fix: plasbench runtime pull ; or go back to conda: plasbench runtime use conda

## A job succeeded although some tool runs failed

Diagnose:

```bash
plasbench status --study NAME --exit-code
plasbench results show --study NAME --tool-status
```

Fix: export PLASBENCH_FAIL_ON_WARNINGS=1 in the job script when a dependency must not start

## A sample sheet saved on Windows

Diagnose:

```bash
plasbench validate-cohort --samples my.tsv
```

Fix: stages strip the carriage returns; for other programs: sed -i 's/\r$//' my.tsv

## A changed setting has no effect

Diagnose:

```bash
plasbench settings describe THREADS
```

Fix: an environment variable overrides config/local.env: unset it, or set it for one run with --set KEY=VALUE

## No MultiQC report

Diagnose:

```bash
plasbench support-tools show multiqc
```

Fix: plasbench install-tools multiqc ; plasbench settings set MULTIQC_REPORT=on ; then plasbench report --study NAME

## Metagenomic runs

The messages of the metagenomic track and their fixes are listed in
[METAGENOMICS.md](METAGENOMICS.md#when-something-goes-wrong); `plasbench troubleshoot metagenomic` lists them from the terminal.
