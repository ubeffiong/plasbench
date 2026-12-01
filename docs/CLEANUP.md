# Freeing disk space: `plasbench disk-usage` and `plasbench clean`

A run keeps, for every isolate, files that are only needed to **re-run** something. Over thousands of isolates they add up to terabytes. `plasbench clean` deletes the ones you choose, only for isolates whose results are complete, and only after showing you exactly what it will do.

## Look first (read-only)

```bash
plasbench disk-usage --study my-cohort
plasbench disk-usage --results-dir results --data-dir data --json
```

It prints every category with its file count and size, what each policy would free for isolates that are complete, the largest isolates, and what is kept.

## What each category is

The table lives in `config/storage_catalogue.tsv` (category, pattern, description, what needs it again, protected yes/no, which policies include it). Anything it does not name is reported as **unclassified (kept)**.

| Category | What it is | Needed again for | Policies |
|---|---|---|---|
| `download_leftovers` | `.part` chunks and state files, SRA prefetch caches, `ncbi.zip`, `ncbi/`, partial trims, ended runs' temporary folders | nothing | minimal, reads, aggressive |
| `tool_intermediates` | each tool's own output folder (`mob_recon/`, `platon/`, `plasmidec_in/`, ...), minimap2 indexes, read alignments | re-running that tool (it re-creates them) | minimal, reads, aggressive |
| `raw_reads` | the downloaded `<run>_1/2.fastq.gz`, usually the biggest files | re-assembling, new assembler or trimming settings, tools that read reads (downloaded again when needed) | reads, aggressive |
| `trimmed_reads` | `<run>_1/2.trim.fastq.gz` | re-assembling, plasmidSPAdes | reads, aggressive |
| `long_reads` | long reads PlasBench downloaded itself (self-assembled hybrid truth) | rebuilding that truth | reads, aggressive |
| `assembly_intermediates` | the assembler's working folder (`assembly/`, `assemblies/*/work/`) | nothing after the contigs exist | aggressive |
| `logs` | per-isolate logs in the study's `logs/` older than `--log-days` (14) | diagnosing that run | aggressive |

## What is never deleted

Predictions (`pred_*`), scores and per-tool tables, truth, the reference, contigs and assembly graphs, `downloads.sha256`, run manifests, status tables, sample sheets, finished-step and finished-tool markers (`.*.complete`), tool databases, and the cleanup tombstone. **Reads you staged yourself** (not in the download manifest, so PlasBench cannot fetch them again) are never deleted. Links, junctions, other drives, paths that escape the isolate folder, and roots that look wrong (a drive root, your home folder, the PlasBench program folder) are refused.

## Choosing a policy

| Policy | Deletes | Use when |
|---|---|---|
| `minimal` | `download_leftovers`, `tool_intermediates` | always safe; you may still re-score or re-run tools |
| `reads` | minimal + `raw_reads`, `trimmed_reads`, `long_reads` | the study is finished and you only need the results (most of the space) |
| `aggressive` | reads + `assembly_intermediates`, old `logs` | disk is the limit and you will not re-assemble |

## Commands

```bash
plasbench clean --study my-cohort --policy reads                  # DRY RUN (the default): shows the plan, deletes nothing
plasbench clean --study my-cohort --policy reads --apply          # asks you to type yes after showing the byte total
plasbench clean --study my-cohort --policy reads --apply --yes    # no prompt (required when there is no terminal)
plasbench clean --study my-cohort --what raw_reads,trimmed_reads --samples some_isolates.tsv --apply
plasbench clean --study my-cohort --batch 3 --policy reads --apply --yes
plasbench run --cohort my-cohort --cleanup reads                  # after the whole run succeeds
```

Options: `--samples FILE` (a sheet or one id per line), `--batch K`, `--even-if-incomplete` (also clean isolates whose results are not complete), `--even-if-running`, `--log-days N`, `--json`. Exit codes: 0 done (or dry run), 1 some file could not be deleted or you answered no, 2 refused or bad request.

An isolate is **complete** when its tools have all finished, every completed tool has a score row, and at least one tool completed. Skipped isolates are listed with the reason.

## How deletion stays safe

Each chosen file or folder is first renamed into `<isolate>/.plasbench_deleting/` (one atomic step), a record `.plasbench_cleaned.json` (the tombstone: categories, bytes, date, version) is written, then the renamed files are removed. A crash leaves only the staging folder, and the next `plasbench clean` finishes it. A file that is locked (Windows: open in another program) is retried, then reported; the rest goes on. Every action is appended to `cleanup_log.tsv` in the study.

## Re-running after cleaning

The tombstone tells the pipeline the reads were removed on purpose. A later `plasbench run` of the same isolates with unchanged settings reuses the finished assembly and tool results and does **not** download the reads again. If you ask for something that needs the reads (`--force-rerun-tools`, a new tool, changed assembler settings, an isolate whose results are incomplete), the reads are downloaded again and the tombstone is cleared. Reads you staged yourself must be staged again by you. For script authors: `python3 -I python/cleanup_state.py needs-reads DATA_DIR/SAMPLE RESULTS_DIR` (see `docs/dev/CLEANUP_SCRIPT_HOOKS.md`).

## Planning disk for 7000 isolates

A short-read isolate typically holds about 0.3 to 2 GB of reads (more at high depth), trimmed copies of about the same size, and assembler and tool folders of a few hundred MB. Measure a 20-isolate pilot with `plasbench disk-usage` and multiply: if one isolate needs 3 GB before cleanup and 40 MB after `--policy reads`, 7000 isolates need about 21 TB if nothing is cleaned and about 0.3 TB if each batch is cleaned before the next starts. Run in batches and clean after each (`--cleanup reads` per run, or `plasbench clean --batch K` between batches), keep the data folder on the largest disk, and keep room for at least two batches.

## The window

The **Storage** page lists the study's categories with sizes and tick boxes, policy shortcuts, a preview, and a delete that needs you to type the exact byte total the preview shows. The run wizard has "Free disk space after the run".

## What cleanup cannot notice

- A finished assembly is reused as it is, also when you change `ASSEMBLER` or trimming settings after removing the reads. To reassemble, run with `CLEANUP_REFETCH_READS=1` and delete the isolate's `contigs.fasta` (or use a new data folder).
- When plasmidSPAdes or a long-read tool would need removed reads, its earlier prediction is kept and the tool status says so. `CLEANUP_REFETCH_READS=1` downloads the reads again.
- Switching on a tool that never ran for an isolate downloads that isolate's reads again.
