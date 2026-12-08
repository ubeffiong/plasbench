# Evaluation Study cohort (`evaluation-study-v1`)

**Status on 5 December 2026: prepared, not run on this sheet.** It is for the external, expert-led evaluation. It is not part of the registered comparison
([REGISTRATION_PLAN.md](REGISTRATION_PLAN.md)) and its results are never confirmatory for it.

## What it is

[`cohorts/evaluation-study-v1.tsv`](../cohorts/evaluation-study-v1.tsv): 2,000 isolates from 471 BioProjects and 315 species, taken from `public-v4`. All are tier B.

| First read year | Isolates |
|---|---|
| 2026 | 696 |
| 2025 | 1,014 |
| 2024, assembly released from July 2024 | 290 |

Largest species: *Escherichia coli* 403, *Klebsiella pneumoniae* 225, *Ralstonia pseudosolanacearum* 98, *Staphylococcus aureus* 86, *Xanthomonas citri* 76,
*Enterobacter hormaechei* 67, *Salmonella enterica* 64, *Listeria monocytogenes* 58, *Acinetobacter baumannii* 43.

## Where it came from

A contributed pool of more than 7,000 genomes was curated for the expert-led evaluation; the project lead added it to PlasBench and prepared `public-v4` from it.
An earlier selection of about 2,000 was made for the evaluation; **this sheet replaces it**, so that no isolate of the registered study is in it.

## How it was chosen

`python python/propose_evaluation_study.py` rebuilds it exactly:

1. remove the 140 registered isolates and the trial isolates, by sample id, assembly accession, BioSample and read run;
2. take every isolate whose reads first appeared in 2025 or 2026 (1,710);
3. add 290 of 2024 whose assembly was released from July 2024 (the sheet records no month for the reads);
4. both in the balance order of `public-v4`. Nothing was chosen by how any tool performs. The rule was set by the project owner on 5 December 2026.

## Truth and independence: read this before using it

| How the reference was built | Isolates |
|---|---|
| Long-read-first hybrid | 973 |
| Short-read-first hybrid | 723 |
| Long reads only | 162 |
| Unknown | 142 |

**1,696 references were polished or built with the same reads the tools are tested on**, 142 are unknown and 162 were not polished. Only **159** meet the
independent rule of the registered study. A headline restricted to independent truth therefore rests on those; results on the rest are sensitivity analyses.

## Other limits

* Read pre-check: 1,957 pass, 43 carry a warning.
* 1,418 isolation sources are unclassified (349 human clinical, 127 food, 102 environmental, 4 animal). Region: Western Europe 540, unknown 386, North America 259,
  Japan 184, Oceania 183, rest of Asia 119, Africa 96, China 85, others the remainder.
* 97 isolates share a BioProject with a registered isolate, though none is the same isolate.
* No verification lock of its own yet; the rows are those of `public-v4`.

## The reference plasmids: replicon types

The 2,000 isolates carry **5,527 reference plasmids**. They were typed with MOB-typer 3.1.9 on 8 December 2026: 5,464 typed, 4,130 (75.6%) with a replicon type, 373 distinct types; 63 sequences over 1 Mb were not typed. This describes the references only. It says nothing about how any tool performs, and no tool was scored. Tables, scripts and limits (MOB-typer's own database only; PlasmidFinder not run; species are first-two-word labels): [replicon typing](evaluation_study_replicon_types/README.md). A test checks the tables against this sheet.

## Interests and what had been seen

The evaluation is external and expert-led. The expert, Julian Paganini, is first author of PlasmidEC and gplas2, two tools PlasBench benchmarks. The run on the earlier
selection was cancelled to separate the registered isolates, and no results from it were seen (as reported by the project lead on 5 December 2026). External to the project is not the same as independent of the tools. The IHVN Bioinformatics Team makes its own assessment of those
two tools ([decision record](decisions/2026-12-04-repeat-scoring.md)). On 8 December 2026 the project lead typed the reference plasmid sequences of this sheet with MOB-typer (sequences only, no reads, no tool scored): [replicon typing](evaluation_study_replicon_types/README.md).

## How to run it

```
plasbench check --samples cohorts/evaluation-study-v1.tsv --study evaluation-study-v1
plasbench run --samples cohorts/evaluation-study-v1.tsv --study evaluation-study-v1 --batch-size 20
plasbench batches consolidate --study evaluation-study-v1
plasbench report --study evaluation-study-v1
```
