# Independent review of 20 December 2026

An AI-assisted, read-only review of the whole repository against its claims (not peer review). It changed nothing. This page records
its findings and what became of them. Status as of 28 December 2026.

## Verdict by use

| Use | Judgement |
|---|---|
| Exploratory use | Ready |
| Descriptive scientific reporting | Ready, with the caveats below |
| Inferential comparisons between tools | Not ready: the real-data base is 10 isolates with 1 Tier-2 reference |
| Publication-level performance claims | Not ready |

No P0 finding came out of what was run. The review did not cover the web window, the adapter scripts, the metagenomics track, the
recommender or the aggregation internals, and does not claim to.

## Findings

| Id | Severity | Finding | Status |
|---|---|---|---|
| R-01 | P1 | 43 of the last 100 commits on main say `[skip ci]`, pushes bypass the hook, merges use `--admin`, and no human reviews code that changes scientific output. The full suite may not have run on most recent merges. | Open: a process decision for the maintainer |
| R-02 | P1 | The IS and AMR annotators were run for real but have no machine-readable record in the evidence register. | Open |
| R-03 | P1 | The real-data base is 10 isolates with 1 Tier-2 reference. | Open |
| R-04 | P2 | `build_html_report.main` is one function of about 1,270 lines. | Open: its own PR, no change of behaviour |
| R-05 | P2 | About 20 `read_tsv` copies; 14 of 15 compared returned a first column name with a byte-order mark. | Fixed in #316 (`test_reader_tolerance.py`) |
| R-06 | P3 | Truth feature rows without an integer start and end were dropped without a count. | Fixed in #316: named on stderr |
| R-07 | P3 | Three copies of `percentile`; one raised on empty input. | Fixed in #316: one shared function |
| R-08 | P3 | A report test fails with stale untracked files in `results_demo/`, without saying why. | Fixed in #316: the message names the leftover |
| R-09, R-11 | P3 | INSTALL did not name the supported platforms; the census families come from ISEScan only. | Fixed in #316 |
| R-10 | P2 | The repeat-aware module has never run on real assembler output. | Open: waits for the four-isolate trial |
| R-12 | P3 | Report tests rebuild the demo each time (3 to 6 minutes each). | Open |

## What the review found sound

Primary scoring and the statistics (t distribution, Holm, permutation, bootstrap) matched known values and are deterministic; the wiring is
close to complete (6 of 348 Python modules unreferenced by production code, all documentation builders; 575 of 576 test files registered);
on native Windows 560 of 575 tests pass and the 15 that fail pass on Linux.

## Tool evidence, by the review's count

Only 3 of 28 registered tool rows are `real_binary_checked` (MOB-recon, plasmidSPAdes, Platon); 16 are `adapter_tested`. See
[TOOL_COVERAGE.md](TOOL_COVERAGE.md).
