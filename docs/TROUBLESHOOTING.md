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
- Fix: preview then delete: `plasbench clean --study NAME --policy reads`, then add `--apply --yes`. Or move the big folders: `plasbench settings set DATA_DIR=/bigger/disk/data`, `plasbench workspace set /bigger/disk/studies --create`; `plasbench study delete-data NAME --yes`. Then resume. For large cohorts use `--batch-size` with `--cleanup-after-batch` ([BATCHES.md](BATCHES.md)).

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
