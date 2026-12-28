# Finding out what is wrong on a cluster: a checklist

For anyone running PlasBench on a cluster (a login node and compute nodes, a scheduler, no desktop) who needs to say *what* went wrong in a form the maintainers can use. Each step only looks: none of them installs, downloads or changes anything, unless it says so. Do the steps in order and send back the files named at the end.

The first real cluster report (28 December 2026) was a full run of the test suite that stopped at test 147 of 615 on `test_native_picker.py`, which had inherited the SSH session. It was a test bug, fixed in #322. The report could not say which version it came from, and the 468 tests after the failure never ran. The steps below exist so that the next report can.

## 0. Get the fixed version

```bash
cd /path/to/plasbench
git pull                      # a git clone: the fix is on main
git log -1 --format='%h %s'   # write this down; it is the version you tested
```

A numbered release contains a fix only if it was cut after the fix was merged; v0.6.3 does not contain the one above. For a release archive, say which archive.

## 1. Run the test suite as a job, and keep going after a failure

Do not run the suite on a login node: the slowest test took 49 minutes on one cluster. Submit it as a job (4 CPUs and 8 GB are enough; ask for 3 hours), with the environment that has PlasBench's tools active:

```bash
export PB_KEEP_GOING=1                          # every test runs; the failures are listed at the end; exit code 1 if any
export PB_STATUS_FILE=$PWD/pb_tests.status.tsv  # one line per test: name, ok/FAILED/TIMEOUT, exit code, seconds
export PB_LOG_FILE=$PWD/pb_tests.log            # the whole console log, starting with where it ran
bash test/run_tests.sh
```

* Each test runs in its own session under a time limit (`PB_TEST_TIMEOUT`, 7200 seconds by default with `PB_KEEP_GOING=1`), so one hung test is reported by name and does not hold the job.
* To split it over several jobs: `PB_SHARD=1 PB_SHARDS=5 bash test/run_tests.sh` (and 2 to 5), each with its own `PB_LOG_FILE`.
* To run again only what failed: `PB_KEEP_GOING=1 PB_ONLY="test_a.py test_b.sh" bash test/run_tests.sh`.
* The first lines of the log say where it ran: the git commit and whether the checkout has uncommitted changes, the PlasBench version, Python, the computer, the scheduler job and node, whether the session was SSH (only the variable names, never the addresses), which programs were found and which were not. A test that needs a missing program (`node`, `samtools`, `amrfinder`, ...) prints `skip` and still passes; the log counts the skips at the end.

## 2. Check this node and a compute node

```bash
plasbench hpc doctor                            # login node: scheduler, CPUs and memory, scratch, quota, file systems, network, conda, containers, databases
plasbench hpc doctor --compute                  # inside a job: no internet expected; checks that every input and database is present
plasbench doctor                                # the tools and databases the configured run needs (exit 3 lists what is missing)
plasbench support-tools list --missing          # helper programs that are not installed (AMRFinderPlus, abricate, ISEScan, barrnap, ...)
```

`plasbench hpc doctor` exits 3 with a numbered fix list. Paste that list as it is.

## 3. Check the plasmid reconstruction tools (one by one)

```bash
plasbench check                                 # which configured tools and databases are present; do not add --yes: that installs what is missing
plasbench install-tools list                    # every registered tool with its install mode and its verify_command (for example `platon --version`)
```

Run each `verify_command` from that table inside the environment a job will use, and write down for each tool: found or not, its version, and the first error line when it fails. (`plasbench install-tools validate` only checks PlasBench's own registry, not this computer.) The start of any run log also lists every switched-on tool as `[ok]` or `[--]` with the database it found.

Then run one isolate end to end before any batch: `plasbench run -s one_isolate.tsv` (a sheet with a single row). The run log names the failing tool and its exit code; `plasbench status` and `plasbench diagnose` show them for a run that is going or stopped.

## 4. If a run fails or stalls

```bash
plasbench status --study NAME                   # what the run is doing, from its heartbeat; works from the login node while the job runs elsewhere
plasbench diagnose --study NAME                 # the same plus the busiest processes: for a run that seems stuck
plasbench issue-report --study NAME --out pb_issue_report.md --include-logs 120 --net
```

`plasbench issue-report` writes one block that is safe to send: secrets, e-mail and IP addresses, your user name and the computer's name are removed. On a cluster it now also has a **Cluster** section: whether it ran inside a scheduler job (job id, partition, nodes, CPUs and memory asked for), whether the session was SSH (names only), loaded modules, the Slurm, Apptainer and Singularity versions, the temporary and scratch folders, the limits of the process (CPUs it may use, the cgroup memory limit, open files, processes), and the file system type of the temporary folder and of the PlasBench folder (a network file system such as NFS or Lustre explains slow starts and lock errors). `--net` adds which online services can be reached from this node.

## 5. What to send back

| File | From | Why |
|---|---|---|
| `pb_tests.log` and `pb_tests.status.tsv` | step 1 | which tests failed, which version and which computer, with every other test's result |
| the output of `plasbench hpc doctor` and `plasbench hpc doctor --compute` | step 2 | what the node is missing |
| `pb_issue_report.md` | step 4 | the whole picture for one failing run, in a form safe to share |
| the scheduler's own output file and the job's accounting line (`sacct -j JOB --format=JobID,State,ExitCode,MaxRSS,Elapsed,NodeList`) | the cluster | out-of-memory kills and time limits show here, not in PlasBench's logs |
| the git commit (step 0) | step 0 | everything above is only useful against a known version |

Do not send tokens, `config/local.env`, or the data. If the log shows a path you would rather not share, replace it before sending; the report tools already remove the user name.

## What the checks cannot tell

* A passing suite shows that PlasBench's code and its tests work on that node. It does not show that every reconstruction tool is installed or that a run of many isolates finishes: for that, steps 3 and 4 on a one-isolate sheet, then a small batch ([HPC guide](HPC.md)).
* A cluster run with recovery after a killed job (`plasbench batches status`, then resubmit the array index) has not been proven on a real Slurm cluster yet ([review status](REVIEW_STATUS.md), "Slurm and Apptainer proof"). Say so in any report that depends on it.

### A test that takes far longer on the cluster than elsewhere

`test_aggregate.py` took 2,940 seconds in the first cluster log. On a laptop it takes about 40 seconds, and almost all of that is the report rebuild, which starts about 75 programs one after another. A shared disk makes each start slower, and I could not reproduce the cluster's time here, so the cause is not yet known. To find it, run the test once with the launch log on, as a job:

```bash
export PB_LAUNCH_LOG=$HOME/launches.tsv; rm -f "$PB_LAUNCH_LOG"
PYTHONPATH=test/pb_launch_log python3 test/test_aggregate.py
sort -rn "$PB_LAUNCH_LOG" | head -20      # seconds, then the program
```

The test now prints `PB_STEP report rebuild: N s` for its slow step. Send back the 20 lines and that line. Two settings help on a cluster: `PB_SKIP_TOOL_PROBES=1` makes the run manifest skip starting each installed tool to ask its version (the aggregation test sets it), and `PB_TOOL_PROBE_TIMEOUT=N` shortens the 15 seconds each probe may take. Both default to the old behaviour for real runs.
