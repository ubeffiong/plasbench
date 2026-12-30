# Draft registration text for hypotheses H1 to H10

**Status: H1 to H7 confirmed by the project owner on 2 December 2026 and H8 to H10 on 29 December 2026 (wording, thresholds and claim boundary as below); not yet registered.** The ten hypotheses in
`config/research_hypotheses.tsv` are `confirmed`; they become `registered` when a date and a registry link are recorded. This page is the text to confirm. Freezing means: set `registration_status` to `registered`, record the date and the commit, and deposit the table with the
protocol (steps in [PROTOCOL_REGISTRATION.md](PROTOCOL_REGISTRATION.md)).

## What the owner is asked to confirm

1. The ten statements and their rules (below).
2. The thresholds: Kendall tau under 0.8 for "the order changes", a 10 percent wider interval for H4, a median slope lower by at least 0.1 for H9, a fall below baseline larger by at least 0.1 for H10, and 20 independent clusters before a hypothesis is judged.
3. The claim boundary: H1 to H7 concern **what the evaluation safeguards change**; H8 to H10 concern **how classes of tool behave**. None says which tool is best.
4. The status of data already seen. Cohort 1 (10 isolates, software 0.2.3) was examined before registration, so its outcomes are exploratory. Only a cohort whose
   results nobody has looked at when the freeze is recorded can be confirmatory.

## The hypotheses

| Id | Plain statement | Comparison | Judged supported when | Judged not supported when | Not assessable when |
|---|---|---|---|---|---|
| H1 | Scoring a failed run as zero changes the result | the headline with failures scored zero against the headline with failures dropped | the leader changes, or Kendall tau is under 0.8 | the leader is the same and tau is at least 0.8 | under 20 independent clusters, or fewer than two tools, or no failed run |
| H2 | Restricting to independent, headline-tier references changes the result | restricted references against every reference | as H1 | as H1 | as H1 |
| H3 | Balancing species changes the result | species-balanced against pooled isolates | as H1 | as H1 | as H1 |
| H4 | Resampling by study or clonal group widens paired-difference intervals | cluster resampling against isolate resampling | the median interval is at least 10 percent wider | narrower than that | as H1 |
| H5 | Resampling by study or clonal group separates fewer tool pairs | the same two analyses | fewer pairs separated with the safeguard | the same or more | as H1 |
| H6 | Charging unaligned predicted sequence changes the result | strict scoring against the permissive endpoint | as H1 | as H1 | as H1 |
| H7 | Resolving repeats and other filtered predicted sequence changes the result | the lower bound with repeats resolved against the registered endpoint | as H1 | as H1 | as H1 |
| H8 | Tools merge two plasmids of one isolate more often when the plasmids share an insertion sequence | per study cluster, the merge rate of pairs that share an insertion sequence minus the rate of the other pairs, averaged over the tools; a pair is merged when one record holds at least the containment fraction of the k-mers of both | the 95% interval of those differences lies above 0 | the interval reaches 0 or below | under 20 clusters hold both kinds of pair, or no interval can be formed |
| H9 | Learned classifiers lose more recovery per unit of distance from the reference database than the other tools | the median slope of the generalisation table for learned classifiers against all other tools | the other tools' median slope exceeds the learned classifiers' by at least 0.1 | it does not | fewer tools than the minimum in either group; no interval is claimed, because tools are not independent draws, and "far from its training data" is read as "far from the public database" because training sets are not recorded |
| H10 | Under mixed-strain samples binning tools fall further below their own baseline than classification tools | the mean relative-to-baseline of classifiers against binners at the hardest tested mixed-strain value | the classifiers' mean exceeds the binners' by at least 0.1 | it does not | no mixed-strain rows, fewer genomes than 20, or fewer tools than the minimum in either group |

## Rules that go with them

- One analysis per hypothesis, as written in `python/safeguard_ablation.py` (H1 to H7) and `python/hypothesis_tests.py` (H8 to H10); no other comparison is called confirmatory.
- Pair counts are not corrected for multiplicity, so H5 is read as a count, not as a set of tests.
- Not assessable is not evidence against a hypothesis.
- A change to a threshold after freezing is a new registration with a new date; results made before it are not compared with results made after it.

## Questions that remain for the owner

- Confirm, change or drop each hypothesis.
- Confirm or change the three thresholds.
- Choose the freeze date and the registry (for example OSF Registries); the registry link is written in `PROTOCOL_REGISTRATION.md` once it exists.
