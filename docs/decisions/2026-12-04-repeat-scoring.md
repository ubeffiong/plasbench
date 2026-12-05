# Decision record: repeats and filtered sequence in the headline score

**Date:** 4 December 2026 · **Status:** approved by the project owner on 4 December 2026 (pull request 209) · **Condition 1** of [FEATURE_FREEZE.md](../FEATURE_FREEZE.md)

## Question

Predicted sequence that fails the alignment filters, including repeats found on both a chromosome and a plasmid, neither counts for nor against a tool in
the headline score. Should the headline penalise it?

## Decision (option A)

1. **The headline scores do not change.**
2. **A leader is named only when** it is separated from the runner-up by the paired test, it also leads under repeat-resolved strict scoring, **and the
   paired test separates it from the runner-up under that strict scoring too**. The same rule applies to classification and binning.
3. Smallest meaningful difference stays 0.05. An interval needs 5 independent clusters and a species result 20.
4. **Sequence reassembly:** isolate-level CPRR has no strict form. The gap is accepted and stated; no leader is confirmed under strict scoring for it.

## Reason

On simulated truth the registered score can ignore a chromosomal repeat or added foreign sequence ([table](../validation/simulated_truth.tsv)); the strict
score does not, so it is required as a check on any claim. Keeping the headline keeps the registered hypothesis about the effect of resolving repeats (H7)
meaningful. The alternatives (a repeat-resolved or strict headline, or a range) would each need a metric card, an independent check and review.

## Evidence looked at before deciding

Cohort 1 ([results_real_cohort1](../../results_real_cohort1/README.md): 10 isolates, PlasBench 0.2.3, run by the IHVN Bioinformatics Team) was examined, so it
is **exploratory** for this decision. With the mapping-quality filter off, or under strict base-level F1, the order of the tools did not change, while the gap
between the two leading tools grew from 0.014 to about 0.05. The two do different tasks and 9 of the 10 references are the weakest tier. Its predictions
and alignments were not kept, so repeat-resolved scores cannot be calculated for it.

## Who

| Part | By |
|---|---|
| Statistical advice and final decision | IHVN Bioinformatics Team |
| Desk review | Ubokobong Effiong, IHVN |

This records who decided. It does not state institutional endorsement ([ACKNOWLEDGMENTS.md](../../ACKNOWLEDGMENTS.md)).

## Related evaluation and conflict of interest

Julian Paganini (Utrecht University) was brought in as an **external evaluator for deep domain knowledge** of plasmid reconstruction, and is running an
evaluation of about 2,000 isolates with PlasBench. Paganini is also first author of PlasmidEC and gplas2
([Paganini et al. 2024](https://doi.org/10.1099/mgen.0.001193)), which PlasBench benchmarks. External to the project is not the same as independent of the
tools. Therefore:

* the evaluation is described as **external, expert-led**, with this declaration, not as independent;
* the **IHVN Bioinformatics Team**, which ran cohort 1, makes its own assessment of PlasmidEC and gplas2, including comparisons against them, and does not
  depend on Paganini's assessment. No claim about those tools is made without it. Each assessor first declares any interest in a compared tool. The team
  belongs to the project lead's institution, so this is independent of the tools' authors and not an assessment from outside the project;
* Paganini's knowledge of those two tools counts as tool-author review of their configuration only once it is recorded as such;
* the evaluation keeps the software commit it started with.

**Seen before this decision:** no results from that evaluation were seen (as reported by the project lead on 5 December 2026). The run was cancelled so that the registered isolates could be
separated from it. Cohort 1 results had been seen.

## What changes in the software

`leader_separated`, the report wording and the method selection now require the strict paired test. No score, rank or interval changes
([SCORING_CHANGES.md](../SCORING_CHANGES.md)).
