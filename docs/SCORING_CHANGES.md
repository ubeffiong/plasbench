# Scoring changes

`SCORING_VERSION` (`python/plasbench_common.py`, written to `run_manifest.json`) versions the scoring rules separately from
the software. Results are comparable only within one major version.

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
