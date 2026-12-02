# Running a large cohort in batches

A cohort of thousands of isolates (`public-v4` has 7,227) is too much for one run: the disk fills with reads, a crash costs the evening, and one results
folder is rewritten by every run. `--batch-size N` cuts the isolates into batches of N, runs them one at a time, remembers which are finished, and builds
**one** consolidated leaderboard and report from all of them.

## Concepts

- **Plan.** The isolates (after any filters, `--independent-truth-only` and `--max-isolates`) are cut into contiguous slices of N rows, in sheet order, or in
  the balanced order when `--isolate-order balanced` is in force (computed once over the whole sheet, never per batch). 7,227 isolates by 1,000 make 8
  batches, the last with 227. The plan is `<study>/batches/plan.json` (source sheet fingerprint, batch size, order, filters, per-batch rows, first and last
  isolate). Each batch has its own sheet, `<study>/batches/b0001/samples.tsv`, whose lines are the source sheet's own lines, byte for byte, behind one comment.
- **Stability.** If the sheet, batch size or order differs from the stored plan, PlasBench refuses: finished batches belong to the old split. `--replan`
  accepts a new plan and moves the old plan, state and batch folders to `batches/superseded/<stamp>/`. Nothing is ever deleted.
- **State.** `<study>/batches/state.json` holds `pending`, `running`, `done`, `failed` or `partial` for every batch, with counts and times, written atomically.
  A lock file stops two processes running the same batch. A batch left `running` by a process that died (crash, power loss, Ctrl-C) shows as
  `interrupted`, is marked `partial` and is run again; the pipeline reuses finished isolates.
- **Each batch** is the ordinary `plasbench run` on its own sheet, with its own results and logs (`<study>/batches/bNNNN/results`, `.../logs`) and the shared
  data folder, so nothing is downloaded twice. Every other option you gave is forwarded unchanged.
- **Consolidation** (`python/consolidate_results.py`) builds `<study>/results/`: sample folders are hard-linked (copied where links are impossible) from the
  batches, which are never changed; sample-keyed stage tables are concatenated with a strict header check; `samples.tsv` is the union sheet;
  `consolidation.json` records included and missing batches, duplicates and warnings. Stage 6 and the report then run on the union. Consolidating
  some batches is allowed: the report carries a banner "PARTIAL: k of n batches".

## Worked example: public-v4 in batches of 1000

```bash
plasbench batches plan --cohort public-v4 --batch-size 1000 --study v4     # the plan only, nothing runs
plasbench run --cohort public-v4 --batch-size 1000 --study v4 --cleanup reads
```

The second command runs batch 1 and prints what is left with the exact command to continue. To run everything:

```bash
plasbench run --cohort public-v4 --batch-size 1000 --study v4 --cleanup reads --all-batches
```

`--cleanup reads` (see the cleanup feature) frees each batch's reads after the batch succeeded and before the next starts, so 7,000 isolates never
need 7,000 isolates of reads on disk. A batch that fails is not cleaned. Other selections: `--batch 3`, `--batches 2-4,7`. `--keep-going` continues past a
failed batch (the exit status is still non-zero); `--no-consolidate` skips the automatic consolidation after the last batch.

Look at progress at any time:

```bash
plasbench batches status --study v4
```

## No isolate is run twice

The sheet is cut into contiguous slices, so every isolate is in exactly one batch. Two guards back that up:

- **Planning refuses a sheet that lists one `sample_id` twice** (or leaves one empty), naming the repeats: a cut by row would otherwise put that isolate in two batches.
- **`plasbench batches status` checks the batch sheets on disk** and prints `Coverage: checked from the batch sheets: all N isolates are in exactly one batch`, or `Coverage: PROBLEM` with the reason if a sheet was edited or deleted after planning, an isolate is in two batches, or the numbers differ from the plan. `--json` carries the same under `coverage`.

Batches run on separate computers must all use the same plan (same sheet, size and order); the plan's fingerprint is printed in the refusal if they differ.

## Resume after a crash

Run the same command again. Done batches are skipped, an interrupted batch is run again and reuses its finished isolates. If a lock is left by a process that
is gone for good on another computer, delete that batch's `.lock` file.

## Several computers

Run different batches on different computers (copy the plan folder first, or give every computer the same sheet and `--batch-size` so the plans agree), then
bring the results folders together:

```bash
plasbench batches consolidate --study v4 --from /mnt/pc2/v4/batches --from /mnt/pc3/b0005/results
```

`--from` takes a batches folder, a batch folder or a plain results folder (with its `samples.tsv` beside it, or `--sheet COHORT.tsv`). Different tool sets or
versions are warned about and recorded. An isolate present in two sources with different scores is refused unless you choose `--prefer latest` or `--prefer first`.

## Partial reports

`plasbench batches consolidate --study v4` with only some batches finished builds the report for those isolates, labelled PARTIAL. `--no-aggregate` only merges the tables.

## Limits

Tables that are not keyed by sample, and every `benchmark.*` table, are not copied: stage 6 regenerates them from the union. Rows of the batches' own
`run_manifest.json` are merged into one manifest with a `consolidation` section.
