# Script hooks for `plasbench clean` (applied)

These hooks are applied in `scripts/01_download.sh`, `03_assemble.sh` and `04_run_tools.sh` and covered by `test/test_cleanup_script_hooks.sh`. `python/validate_local_inputs.py --results-dir` applies the same rule to `--local-inputs`. `python/cleanup_state.py` (standard library, call with `python3 -I`) is the contract. The tombstone is `DATA_DIR/<sample>/.plasbench_cleaned.json`, written by `plasbench clean`.

```
cleanup_state.py status        DATA_DIR/SAMPLE                      exit 0 + text if tombstoned, else exit 1
cleanup_state.py needs-reads   DATA_DIR/SAMPLE RESULTS_DIR [--tools a,b] [--force] [--quiet]
                               exit 0 = reads were removed on purpose AND results are complete: do NOT fetch or require reads
                               exit 1 = anything else: behave exactly as before
cleanup_state.py reads-removed DATA_DIR/SAMPLE                      exit 0 if the tombstone lists read categories
cleanup_state.py clear         DATA_DIR/SAMPLE [--what reads|all]   call after reads were fetched again
```
`needs-reads` also returns 1 when `FORCE_RERUN_TOOLS=1` or `CLEANUP_REFETCH_READS=1`.

## 1. scripts/01_download.sh, function `download_sample`

After section (a) (reference and sequence report) and before the reads download (section (b)), keeping the `LOCAL_INPUTS_ONLY` block ahead of it:

```bash
    # reads removed by `plasbench clean` and the results are complete: do not fetch them again (docs/CLEANUP.md)
    if [[ ! -s "$R1" && ! -s "$R2" ]] && python3 -I "$HERE/../python/cleanup_state.py" needs-reads "$SDIR" "$RESULTS_DIR" --quiet; then
        log "  reads were removed by plasbench clean and the results are complete; not downloading them again"
        record_download "$SAMPLE" "ok" "reads removed by cleanup"
        return 0
    fi
```

Just before `preserve_downloads "$SDIR" "$SRA"` at the end of the function (reads are on disk again):

```bash
    python3 -I "$HERE/../python/cleanup_state.py" clear "$SDIR" --what reads >/dev/null 2>&1 || true
```

`verify_downloads` / `download_stat_matches` must skip a manifest name whose file is missing when `cleanup_state.py reads-removed "$sdir"` exits 0 (the early return above normally avoids reaching them). `plasbench clean` never edits `downloads.sha256`, so removed reads stay listed there; that is intended (it proves which reads were used).

## 2. scripts/03_assemble.sh, function `assemble_sample_inner`

The first test is `if [[ ! -s "$R1" || ! -s "$R2" ]]; then ... record_assembly_status "$SAMPLE" "skipped" "" "reads unavailable"`. Change it to:

```bash
    if [[ ! -s "$R1" || ! -s "$R2" ]]; then
        if [[ -s "$SDIR/contigs.fasta" ]] && python3 -I "$HERE/../python/cleanup_state.py" reads-removed "$SDIR"; then
            record_assembly_status "$SAMPLE" "reused" "$SDIR/contigs.fasta" "completed assembly reused (reads removed by cleanup)"
            return 0
        fi
        note_missing reads "$SAMPLE"
        record_assembly_status "$SAMPLE" "skipped" "" "reads unavailable"
        return 0
    fi
```

This comes before the short-read QC gate and fastp, so neither re-runs. Removed trimmed reads with raw reads present are re-made by the existing "trimmed reads present, else trim again" logic, and the existing `-s "$CONTIGS"` branch skips assembly.

## 3. scripts/04_run_tools.sh, functions `tool_fingerprint` and `is_complete`

`tool_fingerprint` prints `reads=` from `stat` (size:mtime) of `T1`/`T2`. After cleaning those files are gone, the line becomes empty and every tool would re-run. In `is_complete`, replace the final comparison

```bash
    if [[ "$(cat "$1")" == "$(tool_fingerprint)" ]]; then
        return 0
    fi
```

with

```bash
    local fresh stored
    fresh="$(tool_fingerprint)"; stored="$(cat "$1")"
    if [[ ! -f "${T1:-}" ]] && python3 -I "$PROJECT_ROOT/python/cleanup_state.py" reads-removed "$(dirname "${T1:-/}")" 2>/dev/null; then
        fresh="$(grep -v '^reads=' <<<"$fresh")"; stored="$(grep -v '^reads=' <<<"$stored")"   # reads were removed on purpose: their stat is not an input change
    fi
    if [[ "$stored" == "$fresh" ]]; then
        return 0
    fi
```

A tool that needs reads (plasmidspades) and has no valid marker cannot run without them: in `process_sample`, when `T1` is missing and the tool is not complete, print "reads were removed by plasbench clean; run again with CLEANUP_REFETCH_READS=1 to download them" and record the tool as `skipped` with that reason, instead of failing opaquely. Stage 1 then fetches the reads because `needs-reads` returns 1 under `CLEANUP_REFETCH_READS=1`.

## 4. Nothing else

`scripts/run_all.sh` needs no change: `plasbench run --cleanup POLICY` runs after the script succeeds (in `plasbench/cli.py`).
