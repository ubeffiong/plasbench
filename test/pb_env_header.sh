#!/usr/bin/env bash
# What a test log needs to say about where it ran, so that a failure sent from another computer (a cluster login node, a compute node, a laptop) can be understood
# without asking. test/run_tests.sh prints this block at the top of every run (not for PB_LIST=1). It only looks: nothing is installed, started or changed, and it
# prints names, versions and yes/no answers, never passwords, tokens, addresses or the values of the SSH variables. The user name and home folder are not printed
# (the home folder shows as ~). A missing program is "not found", never an error, so the block cannot stop a run.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
short() { local p="$1"; if [ -n "${HOME:-}" ]; then case "$p" in "$HOME"*) p="~${p#"$HOME"}" ;; esac; fi; printf '%s' "$p"; }
have() { command -v "$1" > /dev/null 2>&1; }
yes_no() { if [ -n "${1:-}" ]; then echo yes; else echo no; fi; }
echo "=== PlasBench test run: where it ran ==="
echo "started (UTC)   : $(date -u '+%Y-%m-%d %H:%M:%S' 2> /dev/null || echo unknown)"
version="$(sed -n 's/^__version__ *= *"\(.*\)"/\1/p' "$ROOT/plasbench/__init__.py" 2> /dev/null | head -1)"
echo "PlasBench       : version ${version:-unknown}, folder $(short "$ROOT")"
if have git && git -C "$ROOT" rev-parse --git-dir > /dev/null 2>&1; then
    echo "git commit      : $(git -C "$ROOT" rev-parse --short=12 HEAD 2> /dev/null || echo unknown) on branch $(git -C "$ROOT" rev-parse --abbrev-ref HEAD 2> /dev/null || echo unknown) ($(git -C "$ROOT" describe --tags --always 2> /dev/null || echo no tag))"
    echo "changed files   : $(git -C "$ROOT" status --porcelain 2> /dev/null | wc -l | tr -d ' ') uncommitted (0 means the checkout is exactly that commit)"
else
    echo "git commit      : not a git checkout (a release archive or a copy): say which release or archive it came from"
fi
echo "python3         : $(python3 --version 2>&1 | head -1) at $(short "$(command -v python3 2> /dev/null || echo 'not found')")"
echo "bash            : ${BASH_VERSION:-unknown}"
echo "conda env       : ${CONDA_DEFAULT_ENV:-none active}"
echo "computer        : $(hostname -s 2> /dev/null || echo unknown), $(uname -sr 2> /dev/null || echo unknown), $(nproc 2> /dev/null || echo '?') CPUs, $(awk '/MemTotal/ {printf "%.0f GB", $2/1048576}' /proc/meminfo 2> /dev/null || echo '? GB') memory"
echo "folder is on    : $(stat -f -c %T "$ROOT" 2> /dev/null || echo unknown) file system"
if [ -n "${SLURM_JOB_ID:-}" ]; then
    echo "scheduler       : Slurm job ${SLURM_JOB_ID} on ${SLURM_JOB_NODELIST:-?}, ${SLURM_CPUS_PER_TASK:-?} CPUs per task, memory ${SLURM_MEM_PER_NODE:-${SLURM_MEM_PER_CPU:-?}} MB"
elif [ -n "${PBS_JOBID:-}" ]; then
    echo "scheduler       : PBS/Torque job ${PBS_JOBID}"
elif [ -n "${LSB_JOBID:-}" ]; then
    echo "scheduler       : LSF job ${LSB_JOBID}"
else
    echo "scheduler       : no job (a login node or a laptop: a long suite belongs in a job)"
fi
ssh_set=""; for v in SSH_CONNECTION SSH_TTY SSH_CLIENT; do if [ -n "${!v:-}" ]; then ssh_set="$ssh_set $v"; fi; done
echo "SSH session     : $(yes_no "$ssh_set")${ssh_set:+ (set:$ssh_set)}"
echo "desktop         : DISPLAY $(yes_no "${DISPLAY:-}"), WAYLAND_DISPLAY $(yes_no "${WAYLAND_DISPLAY:-}"), interactive terminal $([ -t 0 ] && echo yes || echo no)"
tools=""; missing=""
for t in git node minimap2 samtools docker apptainer singularity conda mamba amrfinder abricate isescan.py pyflakes blastn; do
    if have "$t"; then tools="$tools $t"; else missing="$missing $t"; fi
done
echo "programs found  :${tools:- none}"
echo "programs missing:${missing:- none} (a test that needs one prints skip and still passes)"
opts=""; for v in PB_SHARD PB_SHARDS PB_KEEP_GOING PB_ONLY PB_TEST_TIMEOUT PB_STATUS_FILE PB_LOG_FILE REQUIRE_NO_SKIPS REQUIRE_NO_SKIPS_EXCEPT PLASBENCH_BASH; do
    if [ -n "${!v:-}" ]; then opts="$opts $v=${!v}"; fi
done
echo "runner settings :${opts:- none}"
echo "=== end of where it ran ==="
