# Environment variables that are not in `config/config.sh`

`docs/SETTINGS.md` lists every setting of `config/config.sh`. The variables below are read by the code but are not settings of a run: credentials, hooks for tests, switches
of one command, and variables the operating system or a scheduler sets. `test/test_environment_variables.py` fails when the code reads a variable that is in none of
`config/config.sh`, `docs/SETTINGS.md` and this page, so the list cannot fall behind.

A blank or unset variable takes the default shown. "Test hook" means it exists so the tests can pretend to be another machine; do not set it in a real run.

## Read from the operating system, the scheduler or CI

PlasBench never asks you to set these; it reads them to find out where it is running.

| Variable | What reads it, and why |
|---|---|
| `CONDA_DEFAULT_ENV`, `CONDA_PREFIX` | the active conda environment, shown in `plasbench issue-report` and used to tell whether it is the PlasBench one |
| `CONDA_EXE` | the conda program used by the install proof (default `conda`) |
| `CONDA_ROOT`, `MAMBA_ROOT_PREFIX` | where to look for conda environments (`plasbench doctor`, platform information) |
| `DOCKER_HOST` | the Docker endpoint, read by the Docker health check |
| `GITHUB_SHA`, `GITHUB_STEP_SUMMARY` | set by GitHub Actions: the commit the release gate checks when `RELEASE_COMMIT` is unset, and the file the install proof writes its summary to |
| `LOCALAPPDATA` | on Windows, one of the places searched for a browser for the app window |
| `LOGNAME`, `USERNAME` | the user's name, for the cluster check and the issue report (after `USER`) |
| `PBS_TMPDIR` (after `SLURM_TMPDIR`) | a scheduler's node-local folder, preferred over the home folder for scratch files |
| `SHELL` | the shell the terminal helper starts |
| `TEMP` (after `TMPDIR`) | the temporary folder the issue report describes |
| `WSLENV`, `WSL_DISTRO_NAME` | the Windows Subsystem for Linux: which variables cross to the Windows side, and which distribution a shortcut starts |
| `XDG_DATA_HOME` | where the desktop launcher entry is written on Linux (default `~/.local/share`) |
| `APPDATA`, `USERPROFILE`, `SYSTEMROOT` | Windows folders: where Docker Desktop's settings are read, and where the native file picker finds its programs |
| `DISPLAY`, `WAYLAND_DISPLAY` | on Linux with neither set (and not WSL), no browser is opened: a cluster node or an SSH session without X forwarding |
| `SSH_CLIENT`, `SSH_CONNECTION`, `SSH_TTY` | tell the native file picker it runs in an SSH session, where a window cannot open |
| `WSL_INTEROP` | tells the native file picker whether Windows programs can be started from WSL |
| `LMOD_VERSION`, `LOADEDMODULES`, `MODULESHOME` | environment modules on a cluster, listed in the issue report |
| `PYTHONPATH` | the Python search path passed on to the child processes of a batch |
| `APPTAINER_CACHEDIR`, `SINGULARITY_CACHEDIR` | the Apptainer image cache; PlasBench sets it to `<image folder>/cache` when it is unset |

## Cluster schedulers

`plasbench hpc` and the resource check read these to learn the job, the CPUs and the memory the scheduler gave the run. None is set by PlasBench.

| Variable | Scheduler |
|---|---|
| `SLURM_JOB_ID`, `SLURM_JOBID`, `SLURM_ARRAY_TASK_ID`, `SLURM_CPUS_PER_TASK`, `SLURM_CPUS_ON_NODE`, `SLURM_NTASKS`, `SLURM_MEM_PER_NODE`, `SLURM_MEM_PER_CPU` | Slurm: the job id, the array task, and the CPUs and memory granted |
| `PBS_JOBID`, `PBS_ARRAY_INDEX`, `PBS_ARRAYID` | PBS and Torque: the job id and the array index |
| `LSB_JOBID`, `LSB_JOBINDEX` | LSF: the job id and the array index |
| `JOB_ID`, `SGE_TASK_ID`, `SGE_ROOT` | Sun Grid Engine: the job id, the task and the installation |
| `OMP_NUM_THREADS` | the thread count the job was given, used as a CPU limit when the scheduler states none |

## Credentials and licences

| Variable | Use |
|---|---|
| `BIOTOOLS_USERNAME`, `BIOTOOLS_PASSWORD` | the bio.tools account `publish_biotools.py` uses to register the tool entry. Never stored by PlasBench |
| `GRB_LICENSE_FILE`, `GRB_WLSACCESSID` | a Gurobi licence. PlasBin-Flow is not installed without one of these or `~/gurobi.lic` |
| `NCBI_API_KEY` | raises the NCBI request limit for `plasbench enrich-sheet` (the `--api-key` option overrides it) |
| `NCBI_EMAIL` | the contact address NCBI asks for; read from the environment or the local settings file |

## A run: what is evaluated and how

| Variable | Default | Effect |
|---|---|---|
| `ONLY_TOOL` | unset | run only this tool in stage 4 (for `gplas2_mob` the MOB-recon run it needs is added) |
| `ALLOW_DEFAULTED_TRUTH` | unset | `1`: let `make_truth.py` accept a truth table built from defaults when regenerating visuals (`--allow-default`) |
| `ALLOW_SYNTHETIC_WITH_REAL` | `0` | `1`: allow simulated and real isolates in one aggregate. Refused otherwise, because it mixes two kinds of data |
| `CLUSTER_FILE` | unset | a TSV (`sample_id`, `source_study`) that replaces the study clusters used for the resampling (`--cluster-file`) |
| `RESOURCE_FAILURES` | `score-zero` | `score-zero` or `exclude`: how a tool that ran out of memory or time enters the leaderboard |
| `RESOURCE_MAX_ATTEMPTS` | `2` | how often a tool that failed for lack of resources is retried with more |
| `RUN_EVENTS_FILE` | `<results>/run_events.jsonl` | the event log the run summary reads |
| `SENTINEL_INTERVAL_SECONDS` | `5` | how often the run sentinel checks the run |
| `PLASBENCH_STAGE6_CMD` | `bash scripts/run_all.sh 6` | the command `plasbench runs consolidate` uses for stage 6 over a union of runs |
| `PREREG_FILE`, `PREREG_LOCK` | `config/prereg.tsv`, `config/prereg.lock.json` | the pre-registration table and its lock, read for the run manifest |
| `PLASBENCH_PANEL_MANIFEST`, `PLASBENCH_PANEL_SELECTION_RULE` | unset, `not recorded` | declare the validated panel release and the rule that selected the isolates, for the manifest |
| `ORTHOGONAL_EVIDENCE` | `<data>/orthogonal_evidence.tsv` | the orthogonal-evidence table read by the analysis planner |
| `OUTBREAK_TRUTH` | `<data>/outbreak_truth.tsv` | the outbreak truth table read by the analysis planner |
| `TRUTH_LEDGER` | `<data>/truth_ledger.tsv` | the truth ledger read by the analysis planner (`--ledger` overrides) |
| `STRESS_THRESHOLDS` | unset | a TSV of stress-test thresholds for the planner |
| `PLAN_IRT_CALIBRATION` | `0` | `1`: plan the item-response calibration simulation, which does not depend on the run |
| `PLASBENCH_HOLDOUT` | unset | `1`: the run is a hold-out (so is one with a file named `HOLDOUT` in its results or data folder). The report is then withheld: a notice is written in its place, because nothing about single isolates may be shown |
| `PLASBENCH_STATS_WORKERS` | CPU count | processes for the headline resampling |
| `PLASBENCH_SAMPLE_REPORT` | `1` | `0`: do not refresh the committed sample report |
| `REFERENCE_FREE_ANNOTATION_TIMEOUT` | `3600` | seconds the per-bin check waits for the annotation step before giving up on it |
| `BIN_SCORECARD_ISESCAN` | `1` | `0`: do not switch ISEScan on for the per-bin check even when it is installed. An explicit `ANNOTATE_WITH_ISESCAN` (`config.sh` sets `0`) is respected either way |

## Downloads

| Variable | Default | Effect |
|---|---|---|
| `DOWNLOAD_PROGRESS_FILE` | unset | merge each download's progress into this JSON file (`results/download_progress.json`) |
| `ENA_BUDGET_FILE` | unset | where the shared ENA download budget is kept |
| `ENA_BUDGET_SHARE` | unset | set by the parent when several downloads run together: this process's share of the total budget |
| `ENA_LOOKUP_RETRIES` | `4` | attempts for the ENA file-size lookup |
| `ENA_RETRY_DELAY_SECONDS` | `15` | the wait before attempt n+1 is n times this (tests set 0) |
| `ENA_SEGMENT_MIN_BYTES` | `16777216` | a file smaller than this is read as one stream instead of in segments |
| `ENA_SIZE_TIMEOUT` | `20` | seconds for the size lookup |
| `ENA_PORTAL_URL` | the ENA portal | use another ENA portal address for the size estimate |
| `PLASBENCH_STUDY` | unset | the study's name; downloads go to `~/.plasbench/downloads/<study>` |
| `PLASBENCH_STATE_DIR` | `~/.plasbench` | where the download history is kept (kept for 24 hours, the last 20 entries) |
| `PLASBENCH_FORCE_VERSION` | the PlasBench and SRA versions | test hook: replaces the version stamp stored with the download history |
| `CLEANUP_REFETCH_READS` | unset | `1`: `plasbench clean` also removes reads so the next run fetches them again (as `FORCE_RERUN_TOOLS=1` does) |
| `PLASBENCH_CAP_MARGIN`, `PLASBENCH_CAP_SAFETY` | `1048576`, `1.05` | test hooks: the margin and safety factor of the read-depth cap (the prefix taken is this much longer than the proportional share) |

## Installing tools

| Variable | Default | Effect |
|---|---|---|
| `PLASBENCH_INSTALL_STOP_FILE` | unset | a file whose appearance stops a running source install cleanly |
| `PLASBENCH_SKIP_TOOL_DB` | unset | `1`: do not download tool databases during an install |
| `PLASBENCH_SOURCE_URL_<NAME>` | unset | replace the download address of tool `<NAME>` (upper case, non-letters as `_`). Read only when `PLASBENCH_SOURCE_TEST_OVERRIDES=1` |
| `PLASBENCH_SOURCE_TEST_OVERRIDES` | unset | test hook: allow the `PLASBENCH_SOURCE_URL_<NAME>` overrides |
| `PLASBENCH_TOOL_MAX_DOWNLOAD_MB` | from the tool table | the largest download a user-supplied tool source may be |
| `PLASBENCH_TOOL_READINESS` | `on` | `off`: skip the readiness checks (AMRFinderPlus database, ISEScan files) that stop a tool before it fails late |
| `PLASBENCH_USER_TOOLS` | on | `off`, `0`, `no`, `false` or `none`: ignore tools you added yourself |
| `PLASBENCH_EXTRA_HOME` | unset | the folder of extra tools for the install diagnosis (`--extras`) |
| `PROOF_ONLY` | all profiles | comma list of install profiles the install proof checks |
| `PB_SKIP_TOOL_PROBES` | unset | `1`: the run manifest does not start each tool to read its version |
| `PB_TOOL_PROBE_TIMEOUT` | `15` | seconds each version probe may take |
| `PLASBENCH_IN_DOCKER` | unset | set to `1` inside the PlasBench image: the AMRFinderPlus database is then `<database folder>/amrfinder/latest` |

## Docker and running on a cluster

| Variable | Default | Effect |
|---|---|---|
| `CONTAINER_IMAGE`, `CONTAINER_IMAGE_DIGEST` | unset | the image name and digest the run manifest records |
| `PLASBENCH_IMAGE_SOURCE`, `PLASBENCH_DOCKER_VERSION` | `unknown`, blank | where the image came from and the Docker version, for the manifest |
| `PLASBENCH_RUNTIME_EFFECTIVE` | set by the command | the runtime (`conda`, `docker`, `apptainer`) in use once `--runtime` and the `PLASBENCH_RUNTIME` setting (`docs/SETTINGS.md`) are resolved. Set by `plasbench run`; do not set |
| `PLASBENCH_RUNTIME_MOUNTS` | `[]` | JSON list of the folders mounted into the container, for the manifest |
| `PLASBENCH_DOCKER_HEALTH` | `on` | `off`, `0`, `no`, `false`: skip the Docker health check before a run |
| `PLASBENCH_DOCKER_PULL_RETRIES` | `2` | retries of an image pull (0 to 5) |
| `PLASBENCH_DOCKER_PULL_BACKOFF` | `5` | seconds before the first pull retry (it grows with each) |
| `PLASBENCH_DOCKER_SETTLE` | `3` | seconds to wait after Docker reports ready |
| `PLASBENCH_DOCKER_WAIT` | unset | seconds `docker_setup.py --wait` waits for Docker to start |
| `PLASBENCH_JOB_DIR`, `PLASBENCH_JOB_ID` | set by the web app | the folder and id of the job; the Docker health check writes `<id>.diagnosis.json` there |
| `PLASBENCH_JOB_RETENTION_DAYS` | `180` | days the web app keeps finished job records |
| `PLASBENCH_STALL_SECONDS` | `600` | seconds without output before the job runner shows a job as stalled (`0`: never) |

## Homes, the command line and the web app

| Variable | Default | Effect |
|---|---|---|
| `PLASBENCH_HOME` | found automatically | the folder of the PlasBench checkout. It is checked for `python/score_plasmids.py`, so a stale value fails at once |
| `PLASBENCH_WORKSPACE` | the default workspace | the folder of the study records (also read from `config/local.env`, where the window's Workspace page saves it) |
| `PLASBENCH_AI_HOME`, `PLASBENCH_UI_HOME` | `~/.plasbench/ai`, `~/.plasbench/ui` | where the AI helper keeps its settings and its log (`ui/ai.log`) |
| `PLASBENCH_BASH` | `bash` | the bash program used to start the stages (useful on Windows) |
| `PLASBENCH_BROWSER` | found automatically | the Chrome, Edge or Chromium program used to print the report to PDF (`plasbench report-pdf`) and by the browser tests. Used only if the file exists |
| `PLASBENCH_BROWSER_FLAGS` | none | extra flags for that browser |
| `PLASBENCH_DEBUG` | unset | any value: a file, encoding or CSV error in a script raises with its traceback instead of the short message |
| `PLASBENCH_LOCAL_SETTINGS` | `config/local.env` | set by `plasbench settings --local-env FILE` so the code reads that file instead |
| `PLASBENCH_NETWORK_SERVICES` | `config/network_services.tsv` | path of another catalogue of the network services `plasbench net` checks |
| `PLASBENCH_NO_RESTART` | unset | `1`: switch off the automatic restart of the window or server after an upgrade |
| `PLASBENCH_NO_BROWSER` | unset | `1`, `true`, `yes` or `on`: never open a browser (for a cluster node or a remote session) |
| `PLASBENCH_NO_LAUNCHER` | unset | `1`: do not write the `~/.local/bin/plasbench` launcher at install |
| `PLASBENCH_DOCKER_PLATFORM` | detected | test hook: pretend to be `windows`, `wsl2`, `macos`, `linux` or `container` in the Docker setup |
| `PLASBENCH_TMP_CANDIDATES` | unset | folders (separated like `PATH`) tried first for scratch space when a tool needs more than the default temporary folder offers |
| `PLASBENCH_PROBE_TTL` | `30` | seconds the answer to "is this program installed" is cached |
| `PLASBENCH_STARTED_VIA` | unset | how the command was started (shortcut, script), shown in the issue report |
| `PB_KEEP_AWAKE_PLATFORM` | detected | force the keep-awake method for a platform (test hook) |
| `PB_KEEP_AWAKE_START_TIMEOUT` | `30` | seconds to wait for the keep-awake helper to start |
| `RELEASE_COMMIT` | `GITHUB_SHA`, else `HEAD` | the commit the release gate checks |

## Test hooks

| Variable | Effect |
|---|---|
| `PLASBENCH_FORCE_FS_TYPE` | pretend the run folder is on this file-system type in the cluster check |
| `PLASBENCH_STOP_HOMES` | only these UI homes are stopped by `plasbench stop` |
| `PLASBENCH_STOP_PORTS` | `none`, or a range such as `8700-8710`: the ports `plasbench stop` looks at |
| `PLASBENCH_TEST_AVAILABLE_MB` | pretend the machine has this much free memory in the preflight check |
