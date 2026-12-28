# Architecture

PlasBench is a staged file pipeline. Bash runs the stages and external programs; standard-library Python computes every
number; each stage communicates with the next only through files.

```text
cohort sheet ──> 1 download ──> 2 truth ──> 3 QC + assembly ──> 4 tools ──> 5 score ──> 6 aggregate ──> report
                     data/<isolate>/ reads, reference, truth, contigs   results/<isolate>/ predictions, alignments, per-tool tables
                                              7 long-read tools (separate track)      results/benchmark.* tables, manifest
```

| Layer | Where | Owns |
|---|---|---|
| Orchestration | `scripts/run_all.sh`, `scripts/0N_*.sh`, `scripts/lib.sh` | Order, locks, resume, retries, failure classes, resources |
| Tool integration | `adapters/`, `tools.d/`, `config/tool_*.tsv` | Native output to the prediction, bin and score contracts (`adapters/BINS.md`, `SCORES.md`) |
| Scoring | `python/score_plasmids.py`, `score_bins.py`, `repeat_resolution.py`, `matching.py` | Per isolate and tool numbers |
| Statistics and ranking | `python/aggregate_results.py`, `headline_design.py`, `resampling.py`, `strict_agreement.py` | Populations, ranks, intervals, tests |
| Mobile elements and repeats (descriptive; never changes a score) | `is_truth.py`, `is_retention.py`, `is_context.py`, `is_loci.py`, `is_curate.py`, `repeat_aware.py`, `mge_handcheck.py`, `report_mge_maps.py`; curated tables in `cohorts/curation/`, census results in `cohorts/census/` | Reference catalogue, what each tool keeps of insertion sequences, genes beside them and curated elements, and a hand check of those outcomes ([guide](INSERTION_SEQUENCES.md)) |
| Evidence | `evidence_status.py`, `safeguard_ablation.py`, `contig_clustering.py`, `validate_outputs.py` | What the numbers support; never changes them |
| Provenance | `write_manifest.py`, `archive_run.py`, `release_gate.py` | What ran, and rebuilding it |
| Interface | `plasbench/` (command line and local window) | Launches the same scripts; holds no science |

## Rules that keep it correct

1. Registries in `config/` are the single source of tool, setting, output and metric facts; tests compare code and documents with them.
2. A blank value means not measured or undefined. It is never zero.
3. Anything that can change a registered score or rank raises `SCORING_VERSION` and is listed in [SCORING_CHANGES](SCORING_CHANGES.md).
4. Advisory analyses may warn; they never change `scores.tsv` or a rank.

## Where to change things

| Change | Touch |
|---|---|
| Add a tool | A manifest folder ([ADDING_TOOLS](ADDING_TOOLS.md)); no core change |
| Add an output file | Its writer, `python/report_surfaces.py`, `config/report_inputs.tsv`, then rebuild the generated pages |
| Add a score column | The scorer, `report_surfaces.py` column groups, `merge_bin_metrics.py` for bin columns |
| Add a setting | `config/config.sh`, then `python python/build_reference_docs.py` |

Generated pages are rebuilt with `build_implementation_catalogue.py`, `build_guide_toc.py`, `build_reference_docs.py`,
`build_ai_kb.py`, `report_inputs.py --write-doc` and `plasbench commands --write docs/COMMANDS.md`.

## Known structural debt

`plasbench/data/ui.html`, `plasbench/webui.py`, `python/build_html_report.py` and `plasbench/cli.py` exceed 2,000 lines;
`scripts/04_run_tools.sh` repeats one block per built-in tool. Splitting them is open work, to be done without changing
behaviour and after the validation release. Measured on 20 December 2026: `build_html_report.main` is one function of about 1,270 lines; the report tests rebuild the demo each time (3 to 6 minutes each); about 20 modules had their own `read_tsv`, all now tolerate a byte-order mark and CRLF but are still copies. See [the 20 December review](reviews/INDEPENDENT_REVIEW_2026-12-20.md).

## The metagenomic track

| Piece | File |
|---|---|
| Command line (`meta` actions, `run --mode meta`) | `plasbench/cli_meta.py` |
| Workflow stages (reuses `scripts/lib.sh` locking, heartbeats and run events) | `scripts/meta/meta_run.sh`, `python/meta_workflow.py` |
| Schemas and declared standards | `python/meta_common.py`, `config/metagenomic_standards.tsv` |
| Metrics, statistics, report | `python/meta_score.py`, `python/meta_stats.py`, `python/meta_report.py` |
| Truth building and simulation | `python/meta_truth.py` |
| Native output to bins tables | `adapters/adapt_meta_*.sh`, `python/meta_adapters.py`, `python/meta_baselines.py` |
| Sheets, Bioboxes, comparison | `python/meta_formats.py` |
| Entry point of the scorer | `python/metagenomics.py` |
