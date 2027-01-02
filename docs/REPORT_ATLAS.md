# The Evidence atlas

The Evidence atlas is one view of the HTML report (`#atlas`) that draws the analysis tables a run wrote, as linked, exportable cards in two themes: mobile elements and repeats, and consensus, bins and PEFR. The tables for truth, ranking, utility, difficulty, cost and the assembly graph are drawn by the separate *Evidence and robustness* view (`python/report_evidence*.py`); this view adds only what that view does not draw, and the coverage test lists the rest as drawn elsewhere or left to the Artifact explorer. It adds no score and no rank: every card is **descriptive**, and a card whose table was not written says `Not run: <reason>`.

Written by `python/report_atlas.py`; the charts are hand-drawn SVG (`python/report_gs.py`), the behaviour is plain JavaScript (`assets/report/gs_kit.html`); no chart library, no network request, so the page opens from `file://` and prints.

## How to read a card

* **Title, then the evidence chip.** The chip names the source table(s) and the script that wrote them, the *claim tier* from `config/claim_tiers.tsv` (what the numbers may be said to show), whether the card is *exploratory* or *registered*, the number of isolates and independent clusters when the run states them, and the scoring version.
* **The chart.** A blank is not drawn as zero: a row with no value is left out and the card says "n of N rows had no value". A matrix cell with no value is hatched "not available". A *derived arm* (a fused or consensus method, a baseline) is drawn hollow with a dashed outline and is in no ranking.
* **The table behind it** (collapsed) shows the rows that were drawn. The CSV button saves the rows the card holds (up to three times the table cap), with a first line naming the PlasBench version, scoring version, figure and source table; when the table is longer, that line says `rows N of M` and the card says the whole table is in the results folder.
* **Click a mark** to highlight that tool in every card; the bar at the top dims the tools you untick (only names the bar lists are tools; row labels such as a gene or a sample are never linked or dimmed); the URL hash remembers the choice. Buttons export SVG, PNG (the SVG rasterised in the browser) and CSV.

## What the page never does

It never recomputes a registered score or rank in the browser. The one what-if a card may offer re-reads a stored paired difference against a stated margin; each has a Python twin and a parity test. A fused method is a derived arm and moves no other tool's rank.

## Charts and what they are for

| Chart | Used for |
|---|---|
| Range / forest (dot, bar, optional second mark) | an estimate with an interval: identification intervals, rank intervals, paired differences, skill over a baseline, recovery rates |
| Bars and stacked bars | counts and shares: tiers, outcomes, ladder rungs, flags |
| Matrix (heat) | pairwise stability, P(A above B), Yule's Q, tool x transform audits, gene x tool placement; diverging colour for signed values |
| Scatter and bubble | fidelity, cost, difficulty, posterior margin, depth against length |
| Lines | coverage against nominal, flank sensitivity, generalisation, decoy FDR, perturbation |
| Alluvial (ribbons) | bin overlap between two tools, outcome to inferred cause |
| Layered graph | the provenance of a consensus call |
| Tiles | hypotheses H1 to H10, tool cards |

## Adding a card

Write a builder in one of the `python/report_fig_*.py` modules and register it with `@gs.figure(id, theme, title, tables, producer, command, requires, join_keys, how)`; run `python python/report_atlas.py --write-registry` to refresh `config/report_figures.tsv`. `test/test_report_atlas_coverage.py` fails if the file drifts from the code, a required column is not in `config/table_contracts.tsv`, a builder reads a table it did not register, or a plan output is neither drawn nor listed with a reason in `config/report_figures_explorer_only.tsv`.

## Size

Each section stays under `report_gs.SECTION_BUDGET` bytes; a larger run shrinks what is drawn (rows, points, table rows) rather than the data: the CSV carries what the chart does not, up to a stated number of rows. `test/test_report_atlas.py` checks this with 900 rows per table and `test/test_report_atlas_stress.py` with 1,800 isolates (build time, section and page size, the isolate count, and that a capped card says so).

## Tests that need a browser

`test/test_report_atlas_browser.py` opens the atlas in a real Chrome or Edge (`PLASBENCH_BROWSER_TESTS=1`, Node 22+) and checks linked highlighting, the tool filter and Clear, Compact, the URL hash, the SVG and CSV exports with their version stamp, no script error, no network request, and no sideways scroll at phone width.

## Join keys

`sample` / `sample_id` / `isolate_id` link per-isolate tables; `tool` (or `tool_id`, `tool_a` + `tool_b`) links tool-level tables to the tool cards and evidence families; `bin_id` + `tool` links bin tables; `contig` + `sample` links contig tables; `sample_id` + `replicon_id` links plasmid-level tables to the truth ledger and the lineage table. The per-card keys are in the `join_keys` column of `config/report_figures.tsv`.

## The cards

| Card | Theme | Title | Source tables | Producer | How to read it |
|---|---|---|---|---|---|
| `is_copy_recovery` | mge | Recovery of repeated IS copies | `benchmark.is_copy_recovery_summary.tsv` | `repeat_aware.py` | Share of reference insertion-sequence copies recovered in full, with the interval over studies. 'underpowered' rows are drawn but flagged in the table. |
| `arg_mge_linkage` | mge | Resistance genes kept with their mobile element | `benchmark.arg_mge_summary.tsv` | `repeat_aware.py` | Rate at which a resistance gene stays on the same molecule as its nearest insertion sequence in the reconstruction, with the interval. |
| `repeat_complexity` | mge | Performance by repeat complexity | `benchmark.repeat_complexity_performance.tsv` | `repeat_aware.py` | Tool x repeat-complexity stratum: the outcome (recovery) in plasmids of that stratum. Underpowered strata are marked in the table. |
| `is_retention_flank` | mge | IS retention as the flank widens | `benchmark.is_retention_sensitivity.tsv` | `is_retention.py` | Fraction of IS copies joined to both flanks as the required flank length grows; a steep fall means retention depends on the flank rule. |
| `mge_outcomes` | mge | What happened to each mobile-element copy | `benchmark.mge_recovery.tsv` | `is_retention.py` | Per tool, how many reference element copies were kept, split, collapsed, misplaced or missed. |
| `arg_placement` | mge | Where each resistance gene ended up | `benchmark.arg_recovery.tsv` | `repeat_aware.py` | Gene x tool. The word in a cell is the recovery class (recovered on the right plasmid, misplaced, missing ...); the first isolate is drawn, the table has all. |
| `is_retention_summary` | mge | IS copy outcomes by family | `benchmark.is_retention_summary.tsv` | `is_retention.py` | Per tool and insertion-sequence family: copies joined on both sides, truncated, unplaceable or missed. |
| `is_retention_pairs` | mge | Paired differences in IS retention between tools | `benchmark.is_retention_pairs.tsv`, `benchmark.arg_mge_pairs.tsv` | `is_retention.py` | Mean paired difference in the joined fraction between two tools per family; zero is the dashed line. Holm-adjusted p-values are in the table; an underpowered pair is flagged. |
| `repeat_resolution` | mge | Can the repeats be resolved at all? | `benchmark.repeat_resolution_ambiguity_summary.tsv`, `benchmark.is_region_fragmentation_summary.tsv` | `repeat_aware.py` | Per tool, how many repeat groups the evidence lets one reading win, and how many stay ambiguous. An ambiguous group is a limit of the data, not an error of the tool. |
| `consensus_tiers` | consensus | Contig tiers per isolate | `benchmark.consensus_contigs.tsv` | `consensus_evidence.py` | Per isolate, how many contigs are tier 1 (independent families agree, with a replicon in the agreed core), tier 2 (one family or no replicon) or tier 3 (conflict or likely chromosomal). A tier is a rule's output, not a measurement. |
| `consensus_matrix` | consensus | Contig by evidence family | `benchmark.consensus_contigs.tsv` | `consensus_evidence.py` | Rows are contigs of the first isolate (up to 300, longest first), columns the evidence families. P = called plasmid, C = called chromosome, blank = not called or not assessed. The tier and the rule that decided it are in the table. |
| `bin_overlap_flow` | consensus | How two tools' bins overlap | `benchmark.bin_overlap_edges.tsv`, `benchmark.consensus_bins.tsv` | `consensus_evidence.py` | Ribbons join a bin of one tool to a bin of another, as wide as the bases they share (largest 40 links of the first isolate). A bin that feeds several ribbons is split by the other tool; one fed by several is merged. |
| `derived_vs_parents` | consensus | A fused method beside its parents (derived arm) | `benchmark.derived_arm.tsv` | `consensus_fuse.py` | Mean difference (fused method minus the comparator) over isolates both ran on; zero is the dashed line. A derived arm is in no ranking and moves no other tool's rank. |
| `bin_checks` | consensus | Biological checks on each predicted bin | `benchmark.bin_checks.tsv` | `bin_scorecard.py` | Bin x check for the first isolate and tool: the word is the outcome of each truth-free check (replicon, relaxase, rRNA, core markers, depth, mapping). |
| `pefr_decoy_fdr` | consensus | Target-decoy false discovery on the PEFR posterior | `benchmark.pefr_decoy_fdr.tsv` | `pefr_posterior.py` | Observed false discovery rate and decoy pass rate against the posterior threshold. The posterior is not calibrated; this is a reading of it, not a guarantee. |
| `pefr_perturbation` | consensus | PEFR posterior as the reads are thinned | `benchmark.pefr_panel_perturbation.tsv` | `pefr_panel.py` | Mean p(plasmid) for true plasmid targets and for decoys as a fraction of the reads is kept. Targets should stay above decoys as reads fall; the gap closing is where the evidence runs out. |
| `bin_scorecard_validation` | consensus | Do the bin checks predict wrong bins? | `benchmark.bin_scorecard_validation.tsv`, `benchmark.bin_truth_outcomes.tsv` | `bin_scorecard_validation.py` | Sensitivity of each truth-free rule for flagging a bin the truth calls wrong, with its interval. A rule is a screen, not a verdict. |
| `bin_scorecard_flags` | consensus | Flags raised on predicted bins | `benchmark.bin_scorecard.tsv` | `bin_scorecard.py` | Per tool, how many bins carry each truth-free flag (conflicting replicons, contamination, size not matching the mobility class). |
| `pefr_posterior_margin` | consensus | How decisive the PEFR posterior is | `benchmark.pefr_posterior_summary.tsv` | `pefr_posterior.py` | Each point is one prediction: x = probability of the top hypothesis, y = margin over the second. Not calibrated; a high number is a strong reading of the evidence, not a probability of being right. |
| `pefr_walks` | consensus | Closed walks the PEFR structure stage found | `benchmark.pefr_walks.tsv` | `pefr_structure.py` | Each point is a candidate plasmid walk through the assembly graph: length against copy ratio, shape by state (locked or abstained). |
| `consensus_rules` | consensus | Which rule decided each contig's tier | `benchmark.consensus_contigs.tsv` | `consensus_tiers.py` | The tier rules in the order they are tested, with the number of contigs each decided. A rule with none is a rule that never fired on this run. |
| `consensus_depth` | consensus | Depth of each contig against the chromosome | `benchmark.consensus_contigs.tsv` | `consensus_evidence.py` | First isolate: contig length against its depth as a multiple of the chromosome's (dashed line = 1). Plasmid contigs sit at one steady depth, repeats rise above it; shape = tier. |
| `derived_bland_altman` | consensus | Fused method against the best single tool (Bland-Altman) | `benchmark.derived_arm.tsv` | `derived_arm.py` | One point per isolate: x = mean of the fused method's F1 and the best other tool's F1 on that isolate, y = their difference (fused minus best). The best tool is chosen after seeing the scores, so this is a ceiling, not a fair comparison. Derived arm: in no ranking. |
| `consensus_provenance` | consensus | Where each consensus call came from | `benchmark.contig_manifest.tsv` | `consensus_evidence.py` | Left to right: the assembly (and whether the graph is this assembly's), the tools that were read, the evidence family each belongs to. A tool in a dependent family adds no second vote. Left-out tools are listed in the table with the reason. |

The evaluation-side models have their own view, described in [REPORT_MODELS.md](REPORT_MODELS.md); every PEFR, posterior-graph and model table is listed, selectable and linked in the Evidence workbench, described in [REPORT_WORKBENCH.md](REPORT_WORKBENCH.md).
