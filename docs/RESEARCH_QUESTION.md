# Research question, hypotheses and claims

## The question

> **When tools that reconstruct or classify plasmids from bacterial sequencing data are compared, how much of the apparent
> difference between them survives independent truth, accounting for failed runs, non-independent isolates, species balance
> and stricter scoring, and which conclusions can the evidence in a given run support?**

A second, practical question follows from it: *which tool recovers which plasmids, from which input?* PlasBench answers it
only where the first question says the evidence is sufficient.

## Where the project stands

PlasBench is a **benchmarking instrument**. It does not yet hold a benchmark result that supports a comparison between tools.

| Statement | Status |
|---|---|
| The pipeline runs end to end on real reads | Shown once, on 10 isolates with version 0.2.3 (`results_real_cohort1/`) |
| One tool is better than another | **Not supported** by any result in this repository |
| The safeguards change which conclusions can be drawn | **Hypothesised, not yet tested** on real data |
| Performance on a species, on resistance plasmids, or on plasmid-free isolates | **Not established** |

An external evaluation on a larger cohort is run separately from this repository. Nothing here anticipates its result.

## What each part of the benchmark is for

Words in the benchmark have been used loosely; this table fixes them. Each row is a question, a task that answers it and the endpoint that is ranked. Completeness,
accuracy and matching are metrics inside a task, not questions of their own. Robustness and generalisability are tested by strata and ladders, not scored.

| Question | Task in the registry | Endpoint ranked | What it does not say |
|---|---|---|---|
| Which contigs are plasmid? (detection) | `classification` | Base-level F1 | Nothing about which plasmid, or how many |
| Which contigs belong together? (grouping) | `binning_reconstruction` | Length-weighted binning F1 | Nothing about sequence that does not align, unless the strict value is read beside it |
| Was the plasmid produced whole and correct? (reconstruction) | `sequence_reassembly` | Isolate-level CPRR | Nothing about plasmids a tool did not attempt |
| What does the plasmid carry, and where? (characterisation) | AMR placement tables | Placement by gene class, with denominators | Not ranked; needs curated truth from two curators |
| What did it cost, and how often did it fail? (operations) | Status, runtime, memory | Failure rate and its causes; runtime and memory | Comparable only on one machine and one set of resource settings |

Detection, grouping and reconstruction are never ranked against each other. Operations are read beside every endpoint, not folded into it (the optional
composite, `RUN_COMPOSITE_VIEW=1`, is off by default because its weights are a proposal).

## Contribution claimed

The contribution is the **integration of evaluation safeguards** in one reproducible instrument, and a test of what they
change. It is not a new metric, dataset or finding. Length weighting of clustering metrics and repeat-aware bin
dissimilarity have prior publications ([prior work](PRIOR_WORK_ADOPTION.md)).

## Hypotheses

The table of record is [`config/research_hypotheses.tsv`](../config/research_hypotheses.tsv); stage 6 judges it into
`benchmark.hypothesis_outcomes.tsv`. H8 to H10 (tools, not safeguards) are rows with status `confirmed` (the owner confirmed their wording and thresholds on 29 December 2026), judged by `plasbench analysis hypothesis-tests` into `benchmark.hypothesis_tests.tsv`; they are not yet registered, so their outcomes stay exploratory.

| Id | Safeguard | Hypothesis | Judged supported when |
|---|---|---|---|
| H1 | Failed runs score zero | It changes the leader or the order | The leader changes, or Kendall's tau is below 0.8 |
| H2 | Independent, headline-tier references | It changes the leader or the order | As H1 |
| H3 | Species balance | It changes the leader or the order | As H1 |
| H4 | Resampling by study or clonal group | Paired intervals are wider | Median width is at least 10% larger |
| H5 | Resampling by study or clonal group | Fewer tool pairs are separated | The count of separated pairs falls |
| H6 | Strict scoring of unaligned sequence | It changes the leader or the order | As H1 |
| H7 | Repeats and other filtered sequence resolved (lower bound) | It changes the leader or the order | As H1 |

Rules that keep this honest:

* A hypothesis is judged only where the full protocol has at least 20 independent clusters and two tools. Otherwise the
  outcome is `not_assessable`, which is not evidence against it.
* All seven are **confirmed** by the project owner (2 December 2026) and **not yet registered**. They count as confirmatory only for data first examined **after** the project owner (and any
  panel) confirms them and registers them publicly with a date. For data already examined they are exploratory. Change
  `registration_status` only when that has happened.
* The thresholds (0.8, 10%, 20 clusters) are proposals and need the same confirmation.
* Pair counts are not corrected for multiplicity.
* These hypotheses do not change `config/prereg.tsv` or its lock.

## What a run may claim

`benchmark.evidence_status.md` is written for every run and lists each claim as `yes`, `no` or `not_assessable`, with the
numbers and what is missing. Quote a conclusion only if its claim is `yes`.

## Applying this to a finished run

No tool is rerun and no score changes.

```bash
plasbench analysis evidence-status    --results-dir results --sample-sheet samples.tsv --data-dir data
plasbench analysis safeguard-ablation --results-dir results --sample-sheet samples.tsv
plasbench analysis contig-clustering  --results-dir results --sample-sheet samples.tsv --data-dir data
```

For a cohort run in batches, point `--results-dir` at the consolidated `results/` folder. Outputs go beside the results
unless `--out-prefix` says otherwise; give another prefix to leave an evaluator's folder untouched.

## Never claimed

Resistance transmission, outbreak linkage, clinical validity, closure of a plasmid, or performance on isolates unlike those
benchmarked.

Also outside the scope until a real sequence set exists: archaeal plasmids, giant-virus episomes, and synthetic or engineered vectors. No sanity case is
shipped for them.

## Exploratory research questions (from the gold-standard plan, not registered)

These are the questions the plan in [GOLD_STANDARD_PLAN.md](GOLD_STANDARD_PLAN.md) is meant to answer once independent truth and a blind round exist. They are
exploratory: none is in `config/research_hypotheses.tsv` or the registration bundle, and no result answers any of them yet.

1. How much do rankings change under high-confidence, independent truth?
2. How often does exact-plasmid recovery disagree with base-level F1, and what does that mean for resistance-gene attribution?
3. Does database novelty matter more than species, depth and contiguity, and how do they interact?
4. What is the smallest number of independent studies that gives a stable ranking?
5. How much do reviewers disagree, field by field, and does that change a ranking?
6. Which rankings are artifacts of averaging or thresholds?
