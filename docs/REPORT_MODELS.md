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

## The command bar

A bar at the top of the view (shown by JavaScript; without it the view is simply whole) filters the rows already on the page and recomputes nothing:

- **Find** hides rows whose text does not contain the words; **State** narrows the model board and the cards to one state.
- **Query** applies to table columns by header: `stratum = all and heldout_units >= 200`. Operators are `=`, `!=`, `<`, `<=`, `>`, `>=` and `~` (contains), joined by `and`. Numbers compare as numbers; a blank cell never passes a number test (a blank is not zero). `or` and `not` are refused with a reason, and nothing in the query is evaluated as code. The grammar lives in `python/report_query.py`; the browser runs its twin in `assets/report/models_kit.html`, and `test/test_report_query.py` requires the same answers from both.
- It hides table rows, dims the chart marks of the rows it hides (a mark carries `data-row`, the position of its row in the table behind the card; a curve or a cell that sums several rows has none, and the card says so), and folds away a card when none of its rows match. The axes do not move: nothing is recomputed. The text box is shared with the Bins search (each announces `pb:filter` with its source and the other follows), and **Figure pack (zip)** saves every visible card as SVG and CSV, stamped with the version line. The filter is in the address (`#...?rel=...`) so a link restores it, **Copy link** copies it, **Export rows (JSON)** saves the visible rows with the filter, and a `pb:filter` event lets other views follow.

Still to come in later packages: linked brushing across charts and the deeper Bins view. `config/model_report_wiring.tsv` records, for every column of the fifteen model tables and every key of the cards, the element that shows it or why it is not drawn yet; `test/test_model_report_wiring.py` fails when the register and the page disagree.

## Rules the view keeps

- A page with no model table, card or batch state comes back byte for byte: nothing is added.
- A count the card does not hold is "not measured", never an empty bar read as zero.
- A model below its gate is shown as withheld with its reason; the conformal gate counts held-out units, the others count clusters.
- No status is called pass, correct or confirmed. The chips are: withheld, in domain, ok, not run.
- The output is deterministic, offline, and needs no script to read.

Command: the view is built by the normal report step (`plasbench report`); there is no separate command. The models themselves are run with `plasbench analysis <name>` (see [COMMANDS.md](COMMANDS.md)) and their gates are in `config/model_gates.tsv`. Design notes are in [MODEL_VALIDATION.md](MODEL_VALIDATION.md) and [REPORT_ATLAS.md](REPORT_ATLAS.md).

## How it is tested

| Test | What it holds |
|---|---|
| `test/test_model_report_wiring.py` | every column of the fifteen model tables and every card key is on a card, and every element named is in the rendered page |
| `test/test_models_view.py` | nothing is added without model output, gates read `N of M`, a missing count is *not measured*, a damaged card is not a crash |
| `test/test_model_charts.py` | a planted miscalibration shows as a large gap from the diagonal, a withheld stratum draws no chart, a blank is left out and counted |
| `test/test_report_query.py` | the Python and JavaScript query grammars give the same answer on the same cases |
| `test/test_models_bar_browser.py`, `test/test_views_linked_browser.py` | the bar, the fold-away of cards, the address, the shared search and the figure pack in a headless browser (`PLASBENCH_BROWSER_TESTS=1`) |
| `test/test_chart_row_links.py` | every chart mark names its own row (also with the input reversed), a link is removed rather than left pointing at another row, the output is the same bytes twice |
| `test/test_figure_pack.py` | the zip opens in Python's `zipfile`, passes its checksums and packs only visible figures |
| `test/test_report_budget.py` | section size and build time, printed with their margin |

The browser tests skip, and say so, when no Chrome, Edge or Chromium is found (set `PLASBENCH_BROWSER` to choose one).

## Not built

The bar cannot dim a curve or a cell that sums several rows (the reliability curve, the isotonic fit); its card says so and the table under it is filtered. Brushing a region of a model chart to pick rows is not built (the Bins view has brushing). The conformal and feature-model charts are withheld on the shipped isolates until the independent-truth cohort run produces tables. 
