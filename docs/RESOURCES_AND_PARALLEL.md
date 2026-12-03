# Resources and parallelism: how PlasBench uses your computer or cluster

PlasBench parallelises on one computer by running several isolates at once and dividing the CPU threads between them. Across computers it splits a cohort into batches that a
scheduler runs as separate jobs. **A single run never spreads over several nodes.** The numbers below come from the planner (`python/parallel_plan.py`); they are not measured
speed-ups, and PlasBench has not been benchmarked on a large server.

## What it detects

- **CPUs:** your scheduler or container allocation when there is one, otherwise all cores.
- **Memory:** what is free now, not the total. The assembly budget is 85% of that minus 0.5 GB, between 2 and 64 GB.
- **Your settings win:** anything you set yourself is used as given. Asking for more threads than exist is capped (`CAP_THREADS_TO_CPUS`).

## How each stage runs by default

| Stage | Isolates at a time | Planned per isolate |
|---|---|---|
| 1 download | 1 (`MAX_PARALLEL_DOWNLOADS`; up to 16 connections) | your network |
| 2 truth and annotation | several, automatic | 3 threads, about 1.5 GB |
| 3 assembly | several, if memory allows | 4 threads, about 10 GB until the run learns the real need |
| 4 plasmid tools | several, **if the tools' memory fits** | 4 threads, the memory of the hungriest enabled tool |
| 5 scoring | several, automatic | 2 threads, about 1 GB |
| 6 aggregation | 4 analyses at once (`STAGE6_PARALLEL_JOBS`) | light |

`AUTO_PARALLEL=0` runs one isolate at a time everywhere. `AUTO_PARALLEL_STAGE4=0` does so for stage 4 only. The run prints its plan at the start and again at each stage.
Results do not depend on the plan: every isolate writes its own files and tables are merged in sheet order.

## Stage 4: what decides how many isolates

One isolate's tools run one after another, so an isolate needs what its **hungriest enabled tool** needs (with `MAX_PARALLEL_TOOLS=N`, the N hungriest together), plus 15% and
0.5 GB. As many isolates run as fit in 85% of the free memory, with at least 4 threads each. plasmidSPAdes is given its share of the memory instead of the whole budget.

The figures are in [`config/tool_memory.tsv`](../config/tool_memory.tsv):

| Tool | Planned peak | Where the figure comes from |
|---|---|---|
| mob_recon | 2.95 GB | measured on 10 real isolates |
| Platon | 4.38 GB | measured on 10 real isolates |
| plasmidSPAdes | as an assembly (8 GB, or what the run learned) | it runs SPAdes |
| Plasmer | 32 GB | the tool's documented minimum |
| most other tools, and tools you added | 8 GB | **assumed, not measured** |
| baselines | 1 GB | light |

PlasmidEC and plsMD keep stage 4 at one isolate while enabled (they build environments, download or use a container on first use). If you know a tool's real peak, edit its row.
A tool that still runs out of memory is retried once with half the threads.

## Examples (default tools)

| Computer (CPUs, free memory) | Stage 2 | Stage 3 | Stage 4 | Stage 5 |
|---|---|---|---|---|
| A laptop: 6, about 5 GB | 2 | 1 | 1 | 3 |
| 16, 59 GB | 5 | 4 | 4 | 8 |
| 64, 244 GB | 21 | 16 | 16 | 32 |
| 128, 928 GB | 42 | 32 | 32 | 64 |

(Isolates at a time, assuming at least that many are waiting.)

## What to type

### A laptop

Keep the defaults. Under WSL with 6 processors and 8 GB, one assembly at a time is right.

```bash
plasbench run --cohort public-v4 --max-isolates 5
```

### One large server (64 CPUs, 256 GB)

The defaults now size every stage, stage 4 included:

```bash
plasbench run --cohort public-v4 --batch-size 200 --all-batches
```

To choose the numbers yourself:

```bash
plasbench run --cohort public-v4 --batch-size 200 --all-batches --parallel-samples 8 --threads 8 --memory-gb 24
```

- `--parallel-samples` applies to stages 2 to 5, stage 4 included, and turns the automatic sizing off.
- Check that samples x threads fits your CPUs, and samples x memory fits your RAM.
- If you give `--parallel-samples` but no `--memory-gb`, the free memory is now divided between the isolates (before, each was told it could use the whole machine).
  Without `--threads`, the threads are divided too.
- `--parallel-tools 2` also runs tools side by side; halve `--threads` if you use it.
- With your own number, the per-tool memory table is not consulted: lower it if you switch on a heavy tool (Plasmer alone needs about 32 GB).

### A cluster

```bash
plasbench hpc prestage --cohort public-v4 --dbs --batch-size 200
plasbench hpc script --scheduler slurm --cohort public-v4 --batch-size 200 --out run.sbatch
plasbench hpc script --scheduler slurm --cohort public-v4 --batch-size 200 --cpus 32 --mem-gb 128 --out run.sbatch
```

- **Node size:** without `--cpus` and `--mem-gb`, the script asks the scheduler (`sinfo`, `pbsnodes` or `qhost`) for the **smallest node** it could land on (give `--partition` to
  narrow it), asks for no more CPUs than one task's isolates can use, and keeps the memory within 95% of the node. When the scheduler cannot be asked it falls back to
  **8 CPUs and 24 GB**: then give both yourself. The script's header says where each figure came from.
- **A whole node is a bigger request** and can wait longer in the queue; give `--cpus` and `--mem-gb` to ask for less.
- **Parallelism inside a task:** with 32 CPUs and 128 GB it runs 8 isolates per task, going by its sizing rule (assembly slots of 10 GB, 4 threads).
- **Across nodes:** for `public-v4` this makes 37 array tasks and a consolidate job. The scheduler runs as many at once as it allows.
- **Heavy tools:** the script passes its number of parallel isolates to every stage, stage 4 included, so the per-tool memory table is not consulted. Plasmer alone needs about
  32 GB: ask for fewer CPUs per task or more memory if you switch it on.

## Seeing what happened

The run prints its plan for each stage and records it as `parallel_plan` events. `plasbench status` shows what runs now, and `plasbench profile-run --study NAME` shows where
the time went.

## When something runs out

- An assembly that runs out of memory is retried once with a budget based on what SPAdes says it needs. If that does not fit, the isolate is skipped and the others continue.
- A tool killed for memory is retried once with half the threads.
- Only resources are changed, never a scientific parameter.
- Disk space is checked before heavy stages and the run stops cleanly, so it can be resumed.
