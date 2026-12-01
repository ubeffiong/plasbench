# HPC support: shell, config and window changes (sections 1 to 6 are applied; section 7 is still open)

The `hpc` command family (`plasbench/cmd_hpc.py`, `python/hpc_env.py`, `python/run_lock_host.py`, `plasbench/apptainer_runtime.py`) works without these.
They were left out because those files were being edited elsewhere. Anchors are function names or quoted lines. Apply, then run the named tests.

## 1. Host-aware run lock (`scripts/lib.sh`, function `acquire_run_lock`)

Problem: a lock written on another node is judged with a local `kill -0`, so a live run elsewhere can be taken over.

a. Add `holder_host my_host verdict vrc` to the `local` line.

b. Replace the opening of the stale test, directly after the line `[[ "$stale_after" =~ ^[0-9]+$ ]] || stale_after=60`:

```bash
        holder_host="$(sed -n 's/^host=//p' "$lock" | head -1)"
        my_host="$(python3 -I -c 'import socket; print(socket.gethostname())')"
        if [[ -n "$holder_host" && "$holder_host" != "$my_host" ]]; then
            # another computer: its pid means nothing here, only the heartbeat decides (limit PLASBENCH_LOCK_STALE_SECONDS, default 600)
            vrc=0
            verdict="$(python3 -I "${PROJECT_ROOT:?}/python/run_lock_host.py" "$RESULTS_DIR")" || vrc=$?
            if [[ "$vrc" -ne 1 && "$vrc" -ne 3 ]]; then
                _lock_guard_leave
                die "another PlasBench run holds $RESULTS_DIR from another computer: $(printf '%s' "$verdict" | cut -f2). Wait for it, or give this run its own results folder."
            fi
            warn "removing a stale run lock in $RESULTS_DIR: $(printf '%s' "$verdict" | cut -f2)"
            rm -f "$lock" "$lock.heartbeat"
        else
```

and close that `else` with `fi` immediately before the `fi` that ends `if [[ -s "$lock" ]]; then` (the existing same-host code, from
`if [[ "$holder_pid" != "$$" ]] && _pid_alive ...` to `rm -f "$lock" "$lock.heartbeat"`, becomes the else branch unchanged).

c. Record host and job when the lock is written (the `set -o noclobber` line):

```bash
    if ! ( set -o noclobber; printf 'pid=%s\npgid=%s\nstarted=%s\nwhat=%s\nhost=%s\njob=%s\n' "$$" "$my_pgid" "$(date '+%Y-%m-%d %H:%M:%S')" "$what" \
            "$(python3 -I -c 'import socket; print(socket.gethostname())')" "${SLURM_JOB_ID:-${PBS_JOBID:-${JOB_ID:-}}}${SLURM_ARRAY_TASK_ID:+_$SLURM_ARRAY_TASK_ID}" > "$lock" ) 2>/dev/null; then
```

Tests: `test_run_isolation_lock.sh`, `test_run_lock_race.sh`, `test_run_lock_heartbeat.sh`, `test_hpc_env.py`.

## 2. Host in the in-progress marker (`scripts/run_all.sh`, `RUN_MARK`)

Writer (in the stage loop):

```bash
    printf 'started %s, stage %s (%s), pid %s, host %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$s" "$scr" "$$" "$(python3 -I -c 'import socket; print(socket.gethostname())')" > "$RUN_MARK"
```

Guard (before `acquire_run_lock`): another host's marker is left to the run lock, which uses the heartbeat.

```bash
    marker_host="$(sed -n '1s/.*, host \([^ ]*\).*/\1/p' "$RUN_MARK")"
    if [[ -n "$marker_pid" && "$marker_pid" != "$$" ]] && { [[ -z "$marker_host" ]] || [[ "$marker_host" == "$(python3 -I -c 'import socket; print(socket.gethostname())')" ]]; } && _pid_alive "$marker_pid"; then
```

## 3. Scheduler- and cgroup-aware detection (`config/config.sh`)

`plasbench_detect_cores`, first line of the body:

```bash
    local _pb_c; _pb_c="$(python3 -I "$PROJECT_ROOT/python/hpc_env.py" cores 2>/dev/null || true)"
    [[ "$_pb_c" =~ ^[0-9]+$ && "$_pb_c" -ge 1 ]] && { echo "$_pb_c"; return; }
```

`plasbench_detect_memory_mb`, immediately before its final `echo "$mb"` (reads only the root cgroup today; this adds parent cgroups and scheduler limits):

```bash
    local _pb_cap; _pb_cap="$(python3 -I "$PROJECT_ROOT/python/hpc_env.py" mem-mb 2>/dev/null || true)"
    [[ "$_pb_cap" =~ ^[0-9]+$ && "$_pb_cap" -gt 0 && "$_pb_cap" -lt "$mb" ]] && mb="$_pb_cap"
```

Until then generated job scripts pass `--threads --parallel-samples --memory-gb`. `plasbench/computer_info.py` `cgroup_limits` (window's computer panel)
should likewise call `hpc_env.cgroup_limits`.

## 4. Node-local temporary folder (`config/config.sh`)

Replace `export TMP_DIR="${TMP_DIR:-$PROJECT_ROOT/tmp}"` with:

```bash
export TMP_DIR="${TMP_DIR:-${SLURM_TMPDIR:+$SLURM_TMPDIR/plasbench-tmp}}"
export TMP_DIR="${TMP_DIR:-$PROJECT_ROOT/tmp}"
```

`DOWNLOAD_TMP_DIR` needs no change (prestage runs on the login node). `python/work_dir.py` already prefers the scheduler's scratch folder.

## 5. `PLASBENCH_FAIL_ON_WARNINGS` (`scripts/run_all.sh`, `config/config.sh`)

A run that finishes with failed tool runs exits 0, so `afterok` dependencies treat it as clean. Opt-in, replacing the final `exit 0` of `run_all.sh`:

```bash
if [[ "${PLASBENCH_FAIL_ON_WARNINGS:-0}" == "1" && -f "$RESULTS_DIR/.completed_with_warnings" ]]; then
    warn "PLASBENCH_FAIL_ON_WARNINGS=1: exiting 1 because the run completed with warnings"
    exit 1
fi
exit 0
```

and in `config.sh`: `export PLASBENCH_FAIL_ON_WARNINGS="${PLASBENCH_FAIL_ON_WARNINGS:-0}"` (with a comment; add it to the Settings documentation).
Note that a batch run then marks that batch `failed`. Until applied, use `plasbench status --study S --exit-code` at the end of a job script.

## 6. The window and `PLASBENCH_RUNTIME=apptainer` (`plasbench/webui.py`)

`runtime_setting()` accepts only conda and docker, so the window reports a problem when the CLI saved apptainer. At the `chosen = dr.runtime_setting(root)`
block, and at the `if choice not in dr.RUNTIMES` check:

```python
    from . import apptainer_runtime
    if apptainer_runtime.canonical(dr.setting(root, "PLASBENCH_RUNTIME", "")):
        chosen, problem = "apptainer", ""
    else:
        ...existing try/except...
```

The page (`ui.html`) then needs an "apptainer (chosen on the command line)" label. `plasbench/ai_ui.py` `RUNTIMES` may stay as it is.

## 7. Remaining, no patch yet

* Apptainer: tested only with a fake binary. To confirm on a cluster: `runtime pull`, one demo-sized run, `--writable-tmpfs` support (some sites disable it),
  bind paths with symlinks. The Docker "extras" environment has no Apptainer counterpart.
* `plasbench/batching.py` `_FileLock`: a batch lock from another host is never stale. Recording the scheduler job id and a heartbeat would allow safe takeover.
* `run --write-script` still writes no conda activation or scheduler header and creates the study as a side effect; use `plasbench hpc script`.
* `--api-key` on the command line is visible in `ps`; use the `NCBI_API_KEY` environment variable.
* `plasbench hpc doctor --compute` checks the whole sheet, not the filtered selection.
