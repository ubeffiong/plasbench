# Proposed cohort for the first real comparison

**Status: proposed, not run, not registered.** Nothing here has been downloaded or scored. The owner confirms the sheet before any run.

None of the 10 isolates of [cohort 1](../results_real_cohort1/README.md), the first real-data run, nor any of their studies, is in this sheet.

## What it is

`cohorts/proposed-independent-v1.tsv` has **140 isolates from 82 BioProjects**, picked from `public-v4` by `python python/propose_independent_cohort.py`:

- truth assembled from long reads alone and **not polished with any reads** (`long_read_only`, polish `none`), so it does not share errors with the short reads the tools are tested on. This is the "independent" class of the headline;
- read pre-check passed, a read run exists, at least one plasmid in the truth;
- only species with at least 20 independent studies, the headline's minimum for a species-level result, and at most two isolates per study so that no study dominates;
- the pick inside a study is a fixed hash of the sample id. Nothing was chosen by how any tool performs.

| Species | Isolates | Studies |
|---|---|---|
| Escherichia coli | 69 | 42 |
| Klebsiella pneumoniae | 42 | 30 |
| Salmonella enterica | 29 | 20 |

Salmonella sits exactly at the 20-study minimum, so losing one study to a failed download makes its species result not assessable.

## What it can and cannot support

- It can show how tools compare on three Enterobacterales species whose truth is independent of the reads. All three species are Gram-negative Enterobacterales, so it says nothing about other genera (the other 20-study threshold is not reached by any other species in `public-v4`).
- Truth grade is still B (public assemblies, not re-verified); the reference is a public assembly, not a reference built for this project.
- Read depth, sequencing year and technology vary across studies. `first_read_year` runs from 2013 to 2026, so the older isolates are more likely to be in tool databases; the database-overlap screen (on by default) drops those pairs once `config/tool_database_releases.tsv` has the dates.

## Isolation source

96 of the 140 are `Unclassified` in the sheet. `python python/biosample_source_lookup.py` read their NCBI BioSample records and wrote `cohorts/proposed-independent-v1.sources.tsv`: 53 could be classified by cautious keyword rules (23 human clinical, 19 animal, 9 food, 2 environmental), **43 stay unclassified** because the record says "missing", "not collected" or nothing. A human host with no stated source is not called clinical. The sheet itself is not changed; a person reviews the table first.

## How to run it (commands only; each is long)

```
plasbench check --samples cohorts/proposed-independent-v1.tsv --study independent-v1
plasbench run --samples cohorts/proposed-independent-v1.tsv --study independent-v1 --independent-truth-only --batch-size 20
plasbench hpc script --samples cohorts/proposed-independent-v1.tsv --study independent-v1 --batch-size 20 --scheduler slurm --out run_independent_v1.sh
plasbench batches consolidate --study independent-v1
plasbench report --study independent-v1
```

Before the run: fill the database dates (`config/tool_database_releases.tsv`), confirm the tool set (`config/tool_config_provenance.tsv`) and register the protocol (`docs/PROTOCOL_REGISTRATION.md`). The time limit is two days per tool per isolate by default. To measure repeat-run variability, run the same sheet a second time into a second study folder and compare the two with `plasbench analysis compare-runs`.
