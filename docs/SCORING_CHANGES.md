# Scoring changes

`SCORING_VERSION` (`python/plasbench_common.py`, written to `run_manifest.json`) versions the scoring rules separately from
the software. Results are comparable only within one major version.

## 3.0 (16 December 2026)

Not registered externally at this date ([PROTOCOL_REGISTRATION.md](PROTOCOL_REGISTRATION.md)), so no protocol amendment applies. The frozen
parameter values in `config/prereg.tsv` are unchanged.

| Change | Values affected | Action for earlier results |
|---|---|---|
| Query coverage is judged over all of a record's alignments to one reference sequence, not one alignment row at a time | Any score, rank or interval of a prediction with a record split into pieces under 20% of its length: base-level, binning, strict, per-plasmid, scorable-truth and ambiguity columns. Values can rise (rotated circular plasmids) or fall (small chromosomal pieces now counted) | Re-run stages 5 and 6 |
| Recommendations count a failed run as 0 | `benchmark.recommendations.tsv`, `benchmark.stratified.tsv`, the recommended tool. `scores.tsv` and the leaderboard do not change | Re-run stage 6 |
| Recommendation validation and the recommender evaluation judge one task at a time | `benchmark.recommendation_validation.tsv` (new column `task`), `benchmark.recommender_*`, `benchmark.leave_taxon_out.tsv` | Re-run stage 6 |

## 5 December 2026: how H2 is judged when nothing can be filtered

No number in `scores.tsv` and no rank changes. When every reference already qualifies, H2 is now `not_assessable` (it read `not_supported`).

## Metagenomic track in 0.6.1 (3 December 2026); `SCORING_VERSION` stays 2.0

`SCORING_VERSION` versions the isolate rules, which did not change. The separate, experimental metagenomic scorer did:

| Change | Values affected | Action for earlier results |
|---|---|---|
| Contigs of unknown or unlabelled class are left out of classification metrics; undefined values are blank, not 0 | per-class precision, recall, F1 and `macro_f1` in `metagenomics.classification_metrics.tsv` | Re-score |
| Reconstruction precision is blank when nothing was predicted | `bin_precision` | Re-score |
| A plasmid truth row with an empty `truth_bin_id` is refused (it could score F1 1.0) | any result built on such a table | Fix the truth table and re-score |

## Naming a leader (4 December 2026); `SCORING_VERSION` stays 2.0

No score, rank or interval changes. Decision: [docs/decisions/2026-12-04-repeat-scoring.md](decisions/2026-12-04-repeat-scoring.md).

| Change | Values affected | Action for earlier results |
|---|---|---|
| A leader is claimed only when the paired test on the strict endpoint also separates it from the runner-up | Claim `leader_separated`, report and selection wording. A leader named before may no longer be | Re-run stage 6 |
| The strict paired test compares the two best real tools, never a baseline | `strict_significant_vs_runner_up` when a baseline ranked in the first two under strict scoring | Re-run stage 6 |

## 2.0 (1 December 2026)

| Change | Registered values affected | Action for earlier results |
|---|---|---|
| Chromosome bases of a bin are united per chromosome sequence, not across sequences | `lw_bin_precision`, `lw_bin_f1`, bin purity, contamination and CPRR can fall, only on references with two or more chromosome sequences | Re-score from retained alignments |
| Repeat diagnostics no longer apply the MAPQ filter to the all-placements alignment | `ambiguously_mapped_pred_bp`, `repeat_ambiguity_bp` can become non-zero; the strict reference reconstruction label can change from yes to no. No ranking endpoint | Re-score |
| MOB-suite 3.1.x database dated 2023-12-08 (record 10304948) | Database-overlap flags and `mean_f1_after_database`. Ranks only if overlap rows are excluded | Re-run the overlap screen |
| RFPlasmid model chosen per organism | RFPlasmid predictions on mixed cohorts | Re-run RFPlasmid |
| Leader confirmation: `weak_strict` and `unconfirmed (tie)` states, resolved strict metric required; run_id content-derived; RFPlasmid skips organisms without a model by default | `leader_confirmed_strict`, `run_id`, RFPlasmid rows on organisms without a model. No ranking endpoint | Re-run stage 6; re-run RFPlasmid or set `RFPLASMID_UNSUPPORTED=generic` |
| Added: `multimap_*`, `noalignment_pred_bp`, `*_resolved_*` columns; leaderboard strict columns | None (added) | None |

## 1.x

Releases up to 0.5.8. The registered endpoints are those of `config/prereg.tsv`.

## Making a further change

State the change here with the values it affects, add a test that fails without it, raise the version, and, once the
protocol is registered, record a dated amendment. Never change the scorer of a running evaluation.
