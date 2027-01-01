# Decision record: when a comparison between tools may be called inferential

**Date:** 28 December 2026 · **Status:** decided by the project owner, reviewed by a peer, and confirmed by the owner on 1 January 2027. (An earlier version of this record said the decision was taken by an AI-assisted expert review on the owner's instruction; the owner corrected that on 1 January 2027: the decision is the owner's, not an AI's.) It adds to, and does not replace, [the decision of 4 December 2026](2026-12-04-repeat-scoring.md).

## Question

The [independent review of 20 December 2026](../reviews/INDEPENDENT_REVIEW_2026-12-20.md) found PlasBench ready for exploratory and descriptive use, not for inferential comparisons. Is it worth making inferential comparisons, and on what terms?

## Decision

**Yes, but only for the pre-registered primary comparisons, on the registered cohort, and only when every condition below holds.** Everything else is reported as descriptive, in those words.

A comparison of two tools is called **inferential** only when all of these hold:

1. **It was registered.** The endpoint, the comparison and the thresholds are in `config/prereg.tsv` (and the registration on OSF) before the registered cohort is run. A comparison chosen after seeing results is exploratory.
2. **It is on the registered cohort**, run after registration with the tool versions and databases named in the registration. Cohort 1 and any cohort that was looked at before registration are exploratory ([REGISTRATION_PLAN.md](../REGISTRATION_PLAN.md)).
3. **Enough independent clusters.** At least 5 independent studies for an interval (the existing minimum), and the comparison's paired differences are averaged within study, as the permutation test already does.
4. **It is adequately powered.** The cohort's minimum detectable difference (`benchmark.power.tsv`, Student t quantiles) is no larger than the smallest difference that matters (0.05). Column `adequately_powered` says `yes` or `no`. A comparison that is `no` cannot be called "no difference": it is "not distinguishable at this sample size".
5. **The result survives the registered checks.** The paired test on whole studies, adjusted for the number of comparisons (Holm), separates the two tools; the leader also leads under repeat-resolved strict scoring and the paired test separates them there too (decision of 4 December 2026).
6. **The truth is not the weak link.** The reference tier of the isolates is reported beside the result, and a conclusion is not extended to a taxon the cohort has no truth for (`plasbench coverage`).
7. **The tools were run for real.** Each tool in the comparison has a real-binary record at the version used (`validation_status = real_binary_checked`). A tool validated only on fixtures can appear in a descriptive table, not in an inferential claim.

## Reason

The existing machinery (paired permutation on whole studies, Holm, a practical-equivalence margin, a power analysis, the strict-scoring check) already makes most of a sound inference. What was missing was a written rule that joins them, a power analysis that did not understate its difficulty (it used normal quantiles with 5 to 15 clusters, now Student t), and the last two conditions. Without condition 7, a difference between two tools could rest on an adapter that has never seen a real output.

## What this does not do

- It does not make a result inferential by itself. Today none is: the registered cohort has not been run, and only 3 of 28 tool rows are real-binary checked.
- It does not change a score, a rank or a registered endpoint.
- The mobile element and repeat measures stay descriptive until a person has reviewed them and they have run on real assembler output; they are not registered endpoints.

## What blocks inferential claims today

| Condition | State on 28 December 2026 |
|---|---|
| 1 Registered | Registration plan written; not deposited on OSF |
| 2 Registered cohort run | Not run (140 isolates and 136 negative controls proposed) |
| 3 Clusters | The real cohorts hold about 10 isolates; the proposed cohort is larger |
| 4 Power | Computed per pair once a cohort exists (`adequately_powered`) |
| 5 Strict check | Implemented |
| 6 Truth tier | Reported; 1 Tier-2 reference in the real base |
| 7 Real-binary tools | 3 of 28 |
