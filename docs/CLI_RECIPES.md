# Command-line recipes: working with runs and result files directly

Things the window does not do. Every result is a tab-separated file, so a shell is enough: no browser, no extra software.
Set `R` to a results folder first (`studies/NAME/results`, or `results`). Columns are picked by name, so a recipe keeps working when a table gains columns.

```bash
R=studies/NAME/results
```

Read this beside [the command dictionary](COMMANDS.md), [troubleshooting](TROUBLESHOOTING.md) and [HPC](HPC.md).
These commands only read, except where a recipe says it writes a new file. Do not edit files inside a results folder: reuse and
consolidation trust them.

## Which tool runs failed, and why

<!-- recipe:failed -->
```bash
awk -F'\t' 'NR==1 {for (i=1;i<=NF;i++) c[$i]=i; next} $c["status"]!="completed" && $c["status"]!="reused" {print $c["sample"], $c["tool"], $c["status"], $c["reason"]}' OFS='\t' "$R/tool_status.tsv"
```

Count them by tool and status:

<!-- recipe:count -->
```bash
awk -F'\t' 'NR==1 {for (i=1;i<=NF;i++) c[$i]=i; next} {n[$c["tool"] "\t" $c["status"]]++} END {for (k in n) print k "\t" n[k]}' "$R/tool_status.tsv" | sort
```

## A sample sheet of only the isolates with a failed run

Writes `retry.tsv`; run it into its own study so the first results stay as they are.

<!-- recipe:retry -->
```bash
awk -F'\t' 'FNR==1 {for (i=1;i<=NF;i++) c[FILENAME, $i]=i; if (NR!=FNR) print; next}
NR==FNR {s=$c[FILENAME,"status"]; if (s=="failed" || s=="infrastructure_failure") bad[$c[FILENAME,"sample"]]=1; next}
$c[FILENAME,"sample_id"] in bad' "$R/tool_status.tsv" "$R/samples.tsv" > retry.tsv
```

```bash
plasbench run --samples retry.tsv --study retry --force-rerun-tools
```

## Worst isolates of one tool

<!-- recipe:worst -->
```bash
awk -F'\t' -v tool=mob_like 'NR==1 {for (i=1;i<=NF;i++) c[$i]=i; next} $c["tool"]==tool {print $c["sample"] "\t" $c["plasmid_recall"]}' "$R/scores.tsv" | sort -t "$(printf '\t')" -k2,2g | head -20
```

## The leaderboard, a few columns, per input track

<!-- recipe:leaderboard -->
```bash
awk -F'\t' 'NR==1 {for (i=1;i<=NF;i++) c[$i]=i; print "track", "rank", "tool", "precision", "recall", "completed", "failed"; next}
{print $c["analysis_track"], $c["rank"], $c["tool"], $c["mean_precision"], $c["mean_recall"], $c["n_completed"], $c["n_failed"]}' OFS='\t' "$R/benchmark.leaderboard.tsv"
```

Ranks restart in every track; never compare ranks between tracks.

## Slowest and most memory-hungry runs (for job requests)

<!-- recipe:resources -->
```bash
awk -F'\t' 'NR==1 {for (i=1;i<=NF;i++) c[$i]=i; next} {if ($c["runtime_seconds"]+0 > t[$c["tool"]]) t[$c["tool"]]=$c["runtime_seconds"]+0; if ($c["peak_rss_kb"]+0 > m[$c["tool"]]) m[$c["tool"]]=$c["peak_rss_kb"]+0}
END {for (k in t) printf "%s\tmax_seconds=%d\tmax_gb=%.1f\n", k, t[k], m[k]/1048576}' "$R/tool_status.tsv" | sort
```

## Compare two runs, score by score

<!-- recipe:compare -->
```bash
R2=${R2:-$R}
awk -F'\t' 'FNR==1 {for (i=1;i<=NF;i++) c[FILENAME, $i]=i; next}
{k=$c[FILENAME,"sample"] "\t" $c[FILENAME,"tool"]; v=$c[FILENAME,"plasmid_recall"]}
NR==FNR {a[k]=v; next}
(k in a) && a[k]!=v {print k "\t" a[k] " -> " v}' "$R/scores.tsv" "$R2/scores.tsv"
```

Check the two `run_manifest.json` files before reading anything into a difference: tool versions, databases and settings must match.

## Failed batches of a large run, resubmitted

```bash
plasbench batches status --study big --json \
  | python3 -c 'import json,sys; print(",".join(str(int(b["id"].lstrip("b"))) for b in json.load(sys.stdin)["batches"] if b["state"] not in ("done",)))'
```

Give the printed numbers to the same run command that made the plan:

```bash
plasbench run --cohort public-v4 --batch-size 1000 --batches 3,7 --study big
plasbench batches consolidate --study big
```

## Merge results made on several computers

Copy each results folder back, then:

```bash
plasbench batches consolidate --from node1/results --from node2/results --out merged --prefer latest
```

`merged/consolidation.json` lists every source, every duplicate and any difference in tool versions.

## Keep only what you need to move off a cluster

Reports and tables, without per-isolate predictions (writes `results-summary.tar.gz`):

```bash
tar -czf results-summary.tar.gz -C "$R" $(cd "$R" && ls *.tsv *.json *.md *.html 2>/dev/null)
```

## Free space during a long run

```bash
plasbench disk-usage --study big
plasbench clean --study big --policy reads
plasbench clean --study big --policy reads --apply --yes
```

## Watch a run from a script

```bash
until plasbench status --study big --exit-code; [ $? -ne 2 ]; do sleep 600; done
plasbench results show --study big --top 10
```

Exit codes of `status --exit-code`: 0 finished clean, 1 failed or finished with warnings, 2 running, 3 stale or unknown.

## Metagenomic communities

```bash
plasbench meta init-sheet --reads-dir reads/ --out meta_samples.tsv
plasbench meta validate -s meta_samples.tsv
plasbench run --mode meta -s meta_samples.tsv --meta-tools genomad --study meta-first
plasbench status --study meta-first
plasbench report --study meta-first
plasbench meta compare --first results_a --second results_b
```
