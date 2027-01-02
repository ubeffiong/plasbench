# The "Evidence workbench" view of the report

The PEFR audit, the posterior-graph track and the evaluation-side models write about fifty tables. The Evidence workbench is one view of the existing `benchmark.report.html` (`#wb-overview`; there is no second page, file or command) that says which of them a run wrote, where each is drawn, and lets the reader pick an isolate, a tool or a record so that every panel of the view follows.

It is descriptive and exploratory. Nothing here scores or ranks a tool, no scorer, ranking or recommender reads it, and the browser never recomputes a number: it only selects, dims, hides and opens a drawer.

## What is built (package W0)

| Part | What it does | Source |
|---|---|---|
| Board of tables | One row per PEFR and posterior-graph table and per model table: its row count, its state, and where it is drawn. A table the run did not write is **not run**, never a blank read as zero. A table whose work package is not built yet is **planned Wn**. A model table is **drawn elsewhere** (the Reliability and models view). | `config/workbench_wiring.tsv`, `config/model_report_wiring.tsv`, the tables of the results folder |
| Counts | Isolates and predictions audited (from `benchmark.pefr_claims.tsv`, else the posterior summary, else the panel), tables written, tables still to draw, models withheld. "Not measured" when no such table exists. | the same tables |
| Selection bar | Isolate, tool and free text. Rows and marks that name another isolate or tool dim or hide; rows that name none stay. | `assets/report/workbench_kit.html` |
| Detail drawer | A click, or Enter on a focused row, shows the attributes of the record (isolate, tool, contig, claim, state, stratum, table) and its source table. Escape closes it. | the same kit |
| Selection bus | The selection is announced as a `pb:select` event with `{sample, tool, text, pick}` so later panels and the other views can follow it; `window.pbWorkbenchApi` reads and sets it. The bar of the Bins and Models views keeps its own `pb:filter`. | the same kit |
| Address | The selection is written after the section name, `#wb-overview?wb={"s":..,"t":..,"q":..}`, as the atlas and the models view do, and a reload of that address restores it. | the same kit |

## Rules the view keeps

- A page with none of these tables, cards or cohort batches comes back byte for byte: nothing is added.
- The view is injected once, before Recommendations, by `python/report_figures.py`; injecting twice changes nothing; no file is written beside the report.
- Every drawn element that stands for a row carries `data-source` (its table) so a click opens the exact source; a row the model withheld is drawn with its reason, never dropped.
- The output is deterministic (sorted iteration, fixed order of tables, no clock), offline, and readable without JavaScript (the bar and drawer are hidden until the script shows them).
- No status is called pass, correct or confirmed.

## Work packages still to come

| Package | Draws | Tables |
|---|---|---|
| W1 | Claim matrix, posterior ribbon, claim-flow alluvial | `pefr_claims`, `pefr_posterior`, `pefr_posterior_summary`, `pefr_alternatives`, `pefr_identifiability`, `pefr_next_steps`, `pefr_panel`, `pefr_panel_perturbation`, `posterior_graph`, `posterior_graph_status` |
| W2 | Circular evidence map, assembly-graph explorer, contact matrix and bridge arcs | walks, switches, bridges, Hi-C, junctions, masks, depth, graph identifiability, reconstruction, orthogonal evidence, posterior junctions, switches and plasmids |
| W3 | Depth strips, reliability board, tornado and waterfall, linked brushing into the Reliability and models cards | calibration, sensitivity, ablation, weights, decoy FDR, extra evidence, encoder |
| W4 | Lineage graph, recurrence, compare mode, saved views | cross-isolate, labels, exports |

`config/workbench_wiring.tsv` lists every column of those tables and the package that will draw it. `test/test_workbench_wiring.py` fails when a column has no row, when a row names a column that does not exist, when an element named is not in the rendered view, or when a package that `report_workbench.BUILT` says is built still has a column marked `not_drawn`.

Command: none. The view is built by the normal report step (`plasbench report`). The tables are written by `plasbench analysis <name>` (see [COMMANDS.md](COMMANDS.md)); the view for the models is [REPORT_MODELS.md](REPORT_MODELS.md) and the atlas is [REPORT_ATLAS.md](REPORT_ATLAS.md).
