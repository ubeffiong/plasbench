# Evaluation record: do the fused consensus methods beat the tools they are built from?

**Status: descriptive, exploratory. No claim.** Three isolates were scored, below the project's floor of five, so every row is marked exploratory and nothing here is a finding. This page records what was run, what came out, and why it cannot yet be read as "consensus is better".

## What was run

`plasbench analysis consensus-evaluate` ([python/consensus_evaluate.py](../../python/consensus_evaluate.py)) on a copy of the finished four-isolate registration trial ([trial record](../registration/trial-run-1-2026-12-28.md); code `633f36f`). The trial's own results were not changed. The three fused methods were made from the recorded outputs of the tools whose status was completed or reused, scored by the real stage 5, and compared with their parents by `python/derived_arm.py`. Stage 5 was re-run on the copy with the code at the time of this work; the other tools' rows of `scores.tsv` came out **identical** to the trial's (the command checks this and says so).

| Isolate | Parents that could vote | consensus_k | consensus_mob_gplas2 |
|---|---|---|---|
| *E. coli* SAMN21037614 | MOB-recon, Platon, geNomad | made | skipped: no `gplas2_external` run |
| *E. coli* SAMN39992786 | MOB-recon, Platon, geNomad, gplas2_mob | made | skipped |
| *Klebsiella* SAMN07609123 | MOB-recon, Platon, geNomad, gplas2_mob | made | skipped |
| *Salmonella* SAMN40557195 | none (not assembled in the trial) | skipped: 0 independent families | skipped |

`consensus_k_rules` was made for the same three isolates and is **identical to `consensus_k`** on all of them: no MOB-recon bin was flagged as an over-merge, so the one rule it adds never applied. `consensus_mob_gplas2` could not be evaluated: no `gplas2_external` seeded by a classifier other than MOB-recon was run in the trial, and the method says so instead of using `gplas2_mob` (seeded by MOB-recon's own labels).

## What came out

Base-level F1 per isolate (length-weighted bin F1 where the tool writes bins):

| Isolate | MOB-recon | Platon | geNomad | gplas2_mob | consensus_k |
|---|---|---|---|---|---|
| SAMN21037614 | 0.9981 | 0.9981 | 0.6672 | not run | **0.9981** |
| SAMN39992786 | 0.7842 | 0.7817 | 0.6271 | 0.7850 | **0.8317** |
| SAMN07609123 | 0.8812 | 0.9135 | 0.3671 | 0.8260 | **0.9135** |
| mean over the 3 | 0.8878 | 0.8978 | 0.5538 | 0.8055 (2) | 0.9144 |

Paired against each parent (wins, ties, losses over the isolates both ran on), from [consensus_derived_arm.tsv](consensus_derived_arm.tsv): against MOB-recon +0.027 F1 (2, 1, 0); against Platon +0.017 (1, 2, 0); against the best parent of each isolate (an oracle no real method can use) +0.016 (1, 2, 0). The length-weighted bin F1 against MOB-recon is +0.029 (2, 1, 0).

## Why this is not evidence that consensus helps

- **Three isolates.** The conditions in [the decision on inferential claims](../decisions/2026-12-28-inferential-claims.md) are not met: below five isolates, no interval is given and none would be trusted.
- **One isolate carries the gain.** On SAMN21037614 every method that works is already at 0.9981 and the fused one equals them; on SAMN07609123 the fused method equals Platon exactly (0.9135). The only isolate where it is above every parent is SAMN39992786 (0.8317 against 0.7850), by 0.047.
- **The parents are not independent evidence of its quality.** The fused method keeps contigs that two or more evidence families agree on, so on an isolate where Platon and MOB-recon agree it will reproduce them. It can only exceed the best parent where the parents' errors differ, and the diversity table says how far that is so: MOB-recon and Platon, the pair that carries most of the result, have a Yule's Q of 0.92 (they are right and wrong together), with 19% of true plasmid bases found by only one of the two ([consensus_tool_diversity.tsv](consensus_tool_diversity.tsv)). geNomad is the most complementary (Q 0.32 against MOB-recon, only 16% found by one) but is itself the weakest tool here (F1 0.55), and it adds votes more than it adds bases.
- **No threshold was tuned on these isolates, and none was fixed against them either.** `k = 2` and the rules in `config/consensus_rules.tsv` were set before the evaluation (the same values as in the report); there is no held-out cohort, so there is no check that they are not lucky on these three.
- **A fused prediction is built from the other tools' answers.** Comparing it with them on the same isolates is not a comparison of independent methods; this is why it is a labelled derived arm and sits in no ranking.
- **The status reasons in this run's record were generic** ("not applicable"). The evaluation command was changed afterwards to keep the real reason; the table above takes the reasons from the run's console output, which named them.

## What would make it a result

1. The registered cohort (or any cohort of at least five isolates with truth), run once with the fused methods on, the thresholds unchanged.
2. A `gplas2_external` seeded by PlasmidEC (`plasbench analysis classifier-for-gplas`), so `consensus_mob_gplas2` can be evaluated at all.
3. The paired, isolate-clustered comparison under the seven conditions of the decision record, with the diversity table read first: if the errors are as correlated as MOB-recon and Platon's, consensus is not expected to help and the report should say so.

## Files

[consensus_derived_arm.tsv](consensus_derived_arm.tsv) (the fused methods beside their parents), [consensus_scores_derived.tsv](consensus_scores_derived.tsv) (their scores, as stage 5 wrote them), [consensus_tool_diversity.tsv](consensus_tool_diversity.tsv) (do the tools make different mistakes).
