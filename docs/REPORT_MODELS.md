# The "Reliability and models" view of the report

The evaluation-side models (tier calibration, latent-class tool error rates, repeat multiplicity, conformal reliability, ablation, feature models, exact dissimilarity) write tables and one model card each. This view puts that evidence in the existing report, `benchmark.report.html`. It is not a second page and it changes no score, rank or recommendation.

## What is drawn

| Section | Shows | Source |
|---|---|---|
| `rel-overview` (What may be said yet) | One row per model: state chip, clusters or held-out units seen against the gate, the reason when withheld, and the command that runs it. A cohort-run panel counts batches from `batches/state.json` when a run was split. | model cards, `config/model_gates.tsv`, `batches/state.json` |
| `rel-cards` (Model cards) | Algorithm, version, parameters, seeds, iterations, convergence, strata, gates, and the SHA-256 of every input, with a copy button. | `benchmark.<name>.card.json` |

The charts of each table are drawn by `python/report_model_charts.py` in their own sections, each a card with its table, CSV and evidence chip:

| Section | Cards |
|---|---|
| `rel-calibration` | reliability of the calibrated probability (isotonic curve and ten bins, joined to the truth label), error before and after, precision by tier, raw score against calibrated probability |
| `rel-conformal` | observed against nominal coverage per stratum, reliability lower bound per unit |
| `rel-consensus` | evidence families in sensitivity / false-positive space, dependence between families, votes against estimated probability |
| `rel-repeats` | feasible copy number of each molecule, alternative assignments with relative likelihood |
| `rel-ablation` | F1 difference against the baseline, F1 of each arm in each genus |
| `rel-features` | AUC difference against ridge, ridge against boosted stumps per unit |
| `rel-exact` | registered against exact dissimilarity |

Still to come in later packages: the shared command bar, linked brushing and the deeper Bins view. `config/model_report_wiring.tsv` records, for every column of the fifteen model tables and every key of the cards, the element that shows it or why it is not drawn yet; `test/test_model_report_wiring.py` fails when the register and the page disagree.

## Rules the view keeps

- A page with no model table, card or batch state comes back byte for byte: nothing is added.
- A count the card does not hold is "not measured", never an empty bar read as zero.
- A model below its gate is shown as withheld with its reason; the conformal gate counts held-out units, the others count clusters.
- No status is called pass, correct or confirmed. The chips are: withheld, in domain, ok, not run.
- The output is deterministic, offline, and needs no script to read.

Command: the view is built by the normal report step (`plasbench report`); there is no separate command. The models themselves are run with `plasbench analysis <name>` (see [COMMANDS.md](COMMANDS.md)) and their gates are in `config/model_gates.tsv`. Design notes are in [MODEL_VALIDATION.md](MODEL_VALIDATION.md) and [REPORT_ATLAS.md](REPORT_ATLAS.md).
